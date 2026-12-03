"""Resolução passo a passo de integrais a partir de sympy.integrals.manualintegrate.integral_steps.

O mecanismo geral (sp.integrate) garante a resposta; este módulo só EXPLICA, e apenas quando
integral_steps devolve regras que sabemos traduzir. Regra desconhecida, DontKnowRule ou resultado que
não passa pela verificação por derivação: nenhuma explicação é exibida (nunca inventamos passos).
"""
import sympy as sp
from sympy.integrals import manualintegrate as mi

from .entrada import X
from .latex import alinhado, bloco, tex
from .passos_derivada import etapa
from .verificacao import INCONCLUSIVO, VERIFICADO, estado_de_zero, verificar_primitiva

NOMES_U = ["u", "v", "w", "t"]
FORMULAS = {
    "Constante": r"\int k\,dx = k\,x",
    "Constante multiplicando": r"\int c\,g(x)\,dx = c\int g(x)\,dx",
    "Regra da potência": r"\int x^{n}\,dx = \dfrac{x^{n+1}}{n+1}\quad (n \neq -1)",
    "Soma": r"\int \left(f + g\right)dx = \int f\,dx + \int g\,dx",
    "Substituição": r"\int f\left(g(x)\right)g'(x)\,dx = \int f(u)\,du \quad \left(u = g(x)\right)",
    "Integração por partes": r"\int u\,dv = u\,v - \int v\,du",
    "Reescrita do integrando": r"\int f(x)\,dx = \int \tilde f(x)\,dx \quad (\text{com } f = \tilde f)",
    "Integral de tabela": r"\int f(x)\,dx = F(x) \quad (F' = f)",
}


class SemPassos(Exception):
    """Alguma regra não é suportada: não exibir etapas."""


def _int(integrando, var):
    corpo = rf"\left({tex(integrando)}\right)" if integrando.is_Add else tex(integrando)
    return rf"\int {corpo}\,d{tex(var)}"


class _Contexto:
    def __init__(self):
        self.nomes = {}
        self.movimentos = []

    def novo_nome(self, dummy):
        if dummy not in self.nomes:
            self.nomes[dummy] = sp.Symbol(NOMES_U[min(len(self.nomes), len(NOMES_U) - 1)])
        return self.nomes[dummy]

    def r(self, e):
        """Renomeia variáveis internas (_u) para u, v, w na exibição."""
        return e.subs(self.nomes) if self.nomes and isinstance(e, sp.Basic) else e

    def v(self, var):
        return self.nomes.get(var, var)

    def mov(self, regra, texto, blocos=(), aplicacao=()):
        self.movimentos.append({"regra": regra, "texto": texto,
                                "blocos": list(blocos), "aplicacao": list(aplicacao)})


def _vertical(*pares):
    linhas = r" \\ ".join(rf"{lhs} &= {rhs}" for lhs, rhs in pares)
    return bloco(rf"\begin{{aligned}} {linhas} \end{{aligned}}")


def _caminhar(r, ctx):
    """Percorre a árvore de regras. Devolve a primitiva (na variável da própria regra)."""
    if isinstance(r, mi.DontKnowRule) or r.contains_dont_know():
        raise SemPassos("regra desconhecida")
    var = r.variable
    f = r.integrand
    if isinstance(r, mi.AlternativeRule):
        return _caminhar(r.alternatives[0], ctx)
    if isinstance(r, mi.ConstantRule):
        res = r.eval()
        ctx.mov("Constante", "Integral de uma constante.",
                [bloco(rf"{_int(ctx.r(f), ctx.v(var))} = {tex(ctx.r(res))}")])
        return res
    if isinstance(r, mi.ConstantTimesRule):
        ctx.mov("Constante multiplicando",
                "A constante sai da integral e multiplica o resultado.",
                [bloco(rf"{_int(ctx.r(f), ctx.v(var))} = {tex(ctx.r(r.constant))}\,{_int(ctx.r(r.other), ctx.v(var))}")])
        interno = _caminhar(r.substep, ctx)
        res = r.constant * interno
        ctx.mov("Constante multiplicando", "Multiplicando pela constante:",
                [bloco(rf"{tex(ctx.r(r.constant))}\,\left({tex(ctx.r(interno))}\right) = {tex(ctx.r(res))}")])
        return res
    if isinstance(r, mi.PowerRule):
        res = r.eval()
        ctx.mov("Regra da potência", "Regra da potência.",
                [bloco(rf"{_int(ctx.r(f), ctx.v(var))} = {tex(ctx.r(res))}")])
        return res
    if isinstance(r, mi.AddRule):
        partes = [s.integrand for s in r.substeps]
        soma = " + ".join(_int(ctx.r(p), ctx.v(var)) for p in partes)
        ctx.mov("Soma", "A integral da soma é a soma das integrais: integra-se termo a termo.",
                [bloco(rf"{_int(ctx.r(f), ctx.v(var))} = {soma}")])
        total = 0
        for s in r.substeps:
            total += _caminhar(s, ctx)
        return total
    if isinstance(r, mi.RewriteRule):
        ctx.mov("Reescrita do integrando", "O integrando é reescrito antes de integrar.",
                [bloco(rf"{_int(ctx.r(f), ctx.v(var))} = {_int(ctx.r(r.rewritten), ctx.v(var))}")])
        return _caminhar(r.substep, ctx)
    if isinstance(r, mi.URule):
        u = ctx.novo_nome(r.u_var)
        du = sp.diff(r.u_func, X)
        ap = _vertical((tex(u), tex(r.u_func)), (rf"d{tex(u)}", rf"{tex(du)}\,dx"))
        ctx.mov("Substituição", "Troca de variável.",
                [bloco(rf"{_int(ctx.r(f), X)} = {_int(ctx.r(r.substep.integrand), u)}")], [ap])
        interno = _caminhar(r.substep, ctx)
        res = interno.subs(r.u_var, r.u_func)
        if r.u_func.is_Pow and r.u_func.as_base_exp()[1] == -1:
            res = interno.subs(sp.log(r.u_var), -sp.log(r.u_func.as_base_exp()[0])).subs(r.u_var, r.u_func)
        ctx.mov("Substituição", f"Voltando à variável original (u = g(x)).",
                [bloco(rf"{tex(ctx.r(interno))} \;\longrightarrow\; {tex(res)}")])
        return res
    if isinstance(r, mi.PartsRule):
        if r.second_step is None:
            raise SemPassos("partes cíclicas")
        v = r.v_step.eval()
        du = sp.diff(r.u, X)
        ap = _vertical(("u", tex(r.u)), (r"dv", rf"{tex(r.dv)}\,dx"), (r"du", rf"{tex(du)}\,dx"), ("v", tex(v)))
        ctx.mov("Integração por partes", "Escolha de u e dv.",
                [bloco(rf"{_int(ctx.r(f), X)} = u\,v - \int v\,du = {tex(r.u * v)} - {_int(ctx.r(r.second_step.integrand), X)}")],
                [ap])
        interno = _caminhar(r.second_step, ctx)
        res = r.u * v - interno
        ctx.mov("Integração por partes", "Resolvendo a integral que restou e combinando:",
                [bloco(rf"{tex(r.u * v)} - \left({tex(ctx.r(interno))}\right) = {tex(res)}")])
        return res
    if isinstance(r, mi.AtomicRule):
        res = r.eval()
        ctx.mov("Integral de tabela", "Integral imediata, de tabela.",
                [bloco(rf"{_int(ctx.r(f), ctx.v(var))} = {tex(ctx.r(res))}")])
        return res
    raise SemPassos(type(r).__name__)


def passos_da_integral(f):
    """Devolve (movimentos, primitiva_dos_passos) ou None se não houver passos confiáveis."""
    try:
        regra = mi.integral_steps(f, X)
        ctx = _Contexto()
        res = _caminhar(regra, ctx)
    except SemPassos:
        return None
    except Exception:  # noqa: BLE001 - qualquer falha do gerador de passos = sem passos
        return None
    if res.has(sp.Integral):
        return None
    # só exibimos passos cujo resultado final passa pela verificação por derivação
    if verificar_primitiva(res, f)["estado"] != VERIFICADO:
        return None
    return ctx.movimentos, res


def resolucao_indefinida(f, F, verif, passos):
    """Seis etapas verticais (ou três, se não houver passos detalhados)."""
    original = bloco(rf"{_int(f, X)}")
    final = bloco(alinhado(rf"{_int(f, X)}", F, sufixo=" + C"))
    selo = {"verificado": "Conferido: a derivada do resultado devolve a função original.",
            "falhou": "Atenção: a verificação encontrou diferença entre a derivada do resultado e a função.",
            "inconclusivo": "Verificação inconclusiva: não foi possível certificar simbolicamente."}[verif["estado"]]
    if passos is None:
        return [
            etapa(1, "Expressão original", "Integral a ser calculada.", [original]),
            etapa(2, "Etapas detalhadas",
                  "As etapas detalhadas não foram disponibilizadas para esta integral. O resultado foi obtido pelo "
                  "mecanismo simbólico geral e passou pela verificação abaixo.", []),
            etapa(3, "Resultado final", selo, [final]),
        ]
    movimentos, res = passos
    regras = []
    for m in movimentos:
        if m["regra"] not in regras:
            regras.append(m["regra"])
    etapas = [
        etapa(1, "Expressão original", "Integral a ser calculada.", [original]),
        etapa(2, "Regra utilizada", "Regras usadas na resolução: " + "; ".join(regras) + ".",
              [bloco(FORMULAS[r]) for r in regras if r in FORMULAS]),
    ]
    primeira = movimentos[0]
    etapas.append(etapa(3, "Aplicação", primeira["texto"], primeira["aplicacao"] or primeira["blocos"][:1]))
    corpo = []
    for m in movimentos:
        corpo.append({"texto": m["texto"], "blocos": m["blocos"]})
    desenv = etapa(4, "Desenvolvimento", "Cada transformação aparece em uma linha, de cima para baixo.", [])
    desenv["passos"] = corpo
    etapas.append(desenv)
    if res != F:
        equiv = estado_de_zero(sp.diff(res - F, X), ref=F)
        extra = ("Forma equivalente simplificada." if equiv["estado"] == VERIFICADO
                 else "Forma simplificada pelo mecanismo geral.")
        etapas.append(etapa(5, "Simplificação", extra,
                            [bloco(alinhado(r"\text{resultado dos passos}", res)),
                             bloco(alinhado(r"\text{forma simplificada}", F))]))
    else:
        etapas.append(etapa(5, "Simplificação", "O resultado já está na forma mais simples encontrada.",
                            [bloco(alinhado(r"F(x)", F))]))
    etapas.append(etapa(6, "Resultado final", selo, [final]))
    return etapas
