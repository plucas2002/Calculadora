"""Resolução passo a passo de derivadas, em seis etapas verticais.

As regras são reconhecidas pela estrutura da expressão (soma, produto, quociente, potência,
exponencial, cadeia…). A expressão montada aplicando a regra é conferida contra sp.diff(): se
não coincidir, a explicação é descartada em vez de exibir algo errado.
"""
import sympy as sp

from .entrada import X
from .execucao import com_limite_tempo
from .erros import TimeoutCalculo
from . import latex
from .latex import _largura, alinhado, alinhado_cadeia, bloco, fator, par, tex
from .verificacao import VERIFICADO, estado_de_zero, conferencia_numerica_derivada

ROTULO_TEX = {0: "f(x)", 1: "f'(x)", 2: "f''(x)", 3: "f'''(x)"}
NOMES_FUNCAO = {
    "sin": "seno", "cos": "cosseno", "tan": "tangente", "sec": "secante", "csc": "cossecante",
    "cot": "cotangente", "exp": "exponencial", "log": "logaritmo natural", "asin": "arco seno",
    "acos": "arco cosseno", "atan": "arco tangente", "sinh": "seno hiperbólico",
    "cosh": "cosseno hiperbólico", "tanh": "tangente hiperbólica", "Abs": "módulo",
}


def rotulo_tex(k):
    return ROTULO_TEX.get(k, rf"f^{{({k})}}(x)")


def dx(e):
    t = tex(e)
    if _largura(t) > latex.COLUNAS * 0.3:  # lado esquerdo curto: a expressão já foi mostrada na etapa 1
        t = "f(x)"
    return rf"\frac{{d}}{{dx}}\left[{t}\right]"


def etapa(n, nome, texto="", blocos=None):
    return {"n": n, "titulo": f"Etapa {n} — {nome}", "texto": texto, "blocos": blocos or []}


def melhor_forma(e):
    """Menor forma equivalente entre a original, simplify() e factor()."""
    candidatas = [e]
    for fn in (sp.simplify, sp.factor, lambda z: sp.simplify(sp.factor(z))):
        try:
            candidatas.append(com_limite_tempo(lambda f=fn: f(e), 6))
        except (TimeoutCalculo, Exception):  # noqa: BLE001
            continue
    return min(candidatas, key=lambda c: (sp.count_ops(c), len(str(c))))


def _aplicacao(*pares):
    """Bloco vertical com pares (lhs_tex, expressão)."""
    linhas = r" \\ ".join(rf"{lhs} &= {tex(v)}" for lhs, v in pares)
    return bloco(rf"\begin{{aligned}} {linhas} \end{{aligned}}")


def _identificar(f):
    """Reconhece a regra aplicável ao nível mais externo de f.

    Devolve dict: nome, texto, formula (LaTeX), aplicacao (blocos), primeira (LaTeX do 1º desenvolvimento),
    montada (expressão equivalente a f').
    """
    u = sp.Dummy("u")
    if not f.has(X):
        return dict(nome="Derivada de uma constante", texto="A derivada de uma constante é zero.",
                    formula=r"(c)' = 0", aplicacao=[bloco(rf"f(x) = {tex(f)} \quad(\text{{constante}})")],
                    primeira="0", montada=sp.Integer(0))
    if f == X:
        return dict(nome="Derivada de x", texto="A derivada de x em relação a x é 1.",
                    formula=r"(x)' = 1", aplicacao=[bloco(r"f(x) = x")], primeira="1", montada=sp.Integer(1))
    if f.is_Add:
        termos = f.as_ordered_terms()
        derivs = [sp.diff(t, X) for t in termos]
        pares = [(rf"\left({tex(t)}\right)'", d) for t, d in zip(termos, derivs)]
        primeira = " + ".join(par(d) for d in derivs)
        return dict(nome="Regra da soma",
                    texto="A derivada de uma soma (ou diferença) é a soma (ou diferença) das derivadas de cada parcela.",
                    formula=r"(u + v)' = u' + v'", aplicacao=[_aplicacao(*pares)],
                    primeira=primeira, montada=sp.Add(*derivs))
    if f.is_Mul:
        c, resto = f.as_independent(X, as_Add=False)
        if c != 1:
            dr = sp.diff(resto, X)
            return dict(nome="Constante multiplicando uma função",
                        texto="Uma constante que multiplica a função pode sair da derivada.",
                        formula=r"(c\,g)' = c\,g'",
                        aplicacao=[_aplicacao(("c", c), ("g", resto), ("g'", dr))],
                        primeira=rf"{fator(c)}\cdot {fator(dr)}", montada=c * dr)
        num, den = sp.fraction(f)
        if den.has(X):
            du, dv = sp.diff(num, X), sp.diff(den, X)
            return dict(nome="Regra do quociente",
                        texto="A derivada de u/v é (u′·v − u·v′) dividido por v².",
                        formula=r"\left(\dfrac{u}{v}\right)' = \dfrac{u'\,v - u\,v'}{v^{2}}",
                        aplicacao=[_aplicacao(("u", num), ("v", den), ("u'", du), ("v'", dv))],
                        primeira=rf"\frac{{{fator(du)}\,{fator(den)} - {fator(num)}\,{fator(dv)}}}{{{par(den)}^{{2}}}}",
                        montada=(du * den - num * dv) / den**2)
        fatores = f.as_ordered_factors()
        a, b = fatores[0], sp.Mul(*fatores[1:])
        da, db = sp.diff(a, X), sp.diff(b, X)
        extra = ("" if len(fatores) == 2 else
                 " Como há mais de dois fatores, agrupa-se o primeiro fator como u e o restante como v.")
        return dict(nome="Regra do produto",
                    texto="A derivada de u·v é u′·v + u·v′." + extra,
                    formula=r"(u\,v)' = u'\,v + u\,v'",
                    aplicacao=[_aplicacao(("u", a), ("v", b), ("u'", da), ("v'", db))],
                    primeira=rf"{fator(da)}\,{fator(b)} + {fator(a)}\,{fator(db)}", montada=da * b + a * db)
    if f.is_Pow:
        b, p = f.as_base_exp()
        if b.has(X) and not p.has(X):
            if b == X:
                return dict(nome="Regra da potência", texto="Para xⁿ, a derivada é n·xⁿ⁻¹.",
                            formula=r"(x^{n})' = n\,x^{n-1}",
                            aplicacao=[_aplicacao(("n", p))],
                            primeira=rf"{par(p)}\,x^{{{tex(p - 1)}}}", montada=p * X ** (p - 1))
            db = sp.diff(b, X)
            return dict(nome="Regra da potência com a regra da cadeia",
                        texto=("Para gⁿ, a derivada é n·gⁿ⁻¹·g′: deriva-se a potência como se g fosse a "
                               "variável e multiplica-se pela derivada de g (regra da cadeia)."),
                        formula=r"\left(g^{n}\right)' = n\,g^{n-1}\,g'",
                        aplicacao=[_aplicacao(("n", p), ("g", b), ("g'", db))],
                        primeira=rf"{fator(p)}\,{par(b)}^{{{tex(p - 1)}}}\,{fator(db)}", montada=p * b ** (p - 1) * db)
        if p.has(X) and not b.has(X):
            dp = sp.diff(p, X)
            return dict(nome="Derivada da função exponencial",
                        texto="Para aᵍ, a derivada é aᵍ·ln(a)·g′ (a regra da cadeia multiplica por g′).",
                        formula=r"\left(a^{g}\right)' = a^{g}\,\ln a\,g'",
                        aplicacao=[_aplicacao(("a", b), ("g", p), ("g'", dp))],
                        primeira=rf"{tex(f)}\,\ln\left({tex(b)}\right)\,{par(dp)}", montada=f * sp.log(b) * dp)
        if p.has(X) and b.has(X):
            db, dp = sp.diff(b, X), sp.diff(p, X)
            return dict(nome="Derivação logarítmica",
                        texto="Para gʰ com g e h dependendo de x, usa-se (gʰ)′ = gʰ·(h′·ln g + h·g′/g).",
                        formula=r"\left(g^{h}\right)' = g^{h}\left(h'\ln g + \dfrac{h\,g'}{g}\right)",
                        aplicacao=[_aplicacao(("g", b), ("h", p), ("g'", db), ("h'", dp))],
                        primeira=rf"{tex(f)}\left({par(dp)}\ln\left({tex(b)}\right) + \frac{{{par(p)}\,{par(db)}}}{{{par(b)}}}\right)",
                        montada=f * (dp * sp.log(b) + p * db / b))
    if isinstance(f, sp.Function) and len(f.args) == 1 and f.func.__name__ in NOMES_FUNCAO:
        g = f.args[0]
        nome_f = NOMES_FUNCAO[f.func.__name__]
        h_linha = sp.diff(f.func(u), u)
        if g == X:
            return dict(nome=f"Derivada do {nome_f}" if nome_f != "exponencial" else "Derivada da exponencial",
                        texto=f"Derivada imediata da função {nome_f}.",
                        formula=rf"\left({tex(f.func(u)).replace('u', 'x')}\right)' = {tex(h_linha).replace('u', 'x')}",
                        aplicacao=[bloco(rf"f(x) = {tex(f)}")], primeira=tex(sp.diff(f, X)), montada=sp.diff(f, X))
        h_em_g = h_linha.subs(u, g)
        dg = sp.diff(g, X)
        return dict(nome="Regra da cadeia",
                    texto=(f"A função {nome_f} está aplicada a g(x). A derivada é a derivada da função de fora, "
                           "calculada em g(x), multiplicada pela derivada de g(x)."),
                    formula=r"\left(h(g)\right)' = h'(g)\,g'",
                    aplicacao=[_aplicacao(("g", g), ("g'", dg), ("h'(g)", h_em_g))],
                    primeira=rf"{fator(h_em_g)}\,{fator(dg)}", montada=h_em_g * dg)
    d = sp.diff(f, X)
    return dict(nome="Derivada pelo mecanismo simbólico",
                texto="Não há uma regra didática específica para esta forma; o resultado vem do mecanismo simbólico do SymPy.",
                formula=r"f'(x)", aplicacao=[], primeira=tex(d), montada=d)


def resolver_derivada(f, k=1, anterior_tex=None):
    """Resolve uma derivada (de f para f′) em seis etapas. Devolve dict com etapas e resultado."""
    info = _identificar(f)
    montada, direta = info["montada"], sp.diff(f, X)
    simples = melhor_forma(direta)
    # Conferência: a expressão montada pela regra equivale à derivada calculada pelo SymPy?
    coer = estado_de_zero(montada - direta, ref=direta)
    explicacao_ok = coer["estado"] == VERIFICADO
    lhs_original = tex(f)
    rot_in, rot_out = rotulo_tex(k - 1), rotulo_tex(k)

    etapas = [etapa(1, "Expressão original",
                    "Função a ser derivada." if k == 1 else f"Resultado da derivada anterior, que agora será derivado de novo.",
                    [bloco(alinhado(rot_in, f), alt=None)])]
    if explicacao_ok:
        etapas.append(etapa(2, "Regra utilizada", f"{info['nome']}. {info['texto']}", [bloco(info["formula"])]))
        etapas.append(etapa(3, "Aplicação", "Identificação das partes da expressão e de suas derivadas.",
                            info["aplicacao"] or [bloco(rf"f(x) = {tex(f)}")]))
        cadeia = [info["primeira"]]
        mont_tex = tex(montada)
        if mont_tex != cadeia[0]:
            cadeia.append(mont_tex)
        exp_ = sp.expand(montada)
        if exp_ != montada and len(tex(exp_)) <= 180 and tex(exp_) not in cadeia:
            cadeia.append(tex(exp_))
        etapas.append(etapa(4, "Desenvolvimento",
                            "Substituição das partes na fórmula e operações intermediárias, uma abaixo da outra.",
                            [bloco(alinhado_cadeia(dx(f), cadeia))]))
    else:
        etapas.append(etapa(2, "Regra utilizada",
                            "As etapas detalhadas não foram disponibilizadas para esta expressão: o resultado "
                            "vem do mecanismo simbólico e foi conferido numericamente.", []))
        etapas.append(etapa(3, "Aplicação", "", []))
        etapas.append(etapa(4, "Desenvolvimento", "", []))
    etapas.append(etapa(5, "Simplificação", "Forma simplificada do resultado.",
                        [bloco(alinhado(rot_out, simples))]))
    num = conferencia_numerica_derivada(f, simples)
    if explicacao_ok:
        selo, texto_final = "verificado", "Conferido: a expressão obtida pela regra coincide com a derivada calculada pelo SymPy."
    else:
        selo, texto_final = "inconclusivo", "Resultado calculado pelo SymPy; a explicação detalhada não pôde ser conferida."
    if num["numerico"] == "concorda":
        texto_final += f" Conferência numérica independente em {num['pontos']} pontos: concorda."
    elif num["numerico"] == "discorda":
        selo, texto_final = "falhou", "A conferência numérica discorda do resultado simbólico."
    etapas.append(etapa(6, "Resultado final", texto_final, [bloco(alinhado(rot_out, simples))]))
    return {"ordem": k, "rotulo": rotulo_tex(k), "regra": info["nome"], "etapas": etapas, "resultado": simples,
            "bruta": direta, "estado": selo, "explicada": explicacao_ok}
