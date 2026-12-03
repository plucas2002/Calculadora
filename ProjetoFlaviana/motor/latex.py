"""Formatação em LaTeX (sympy.latex) com nomes em português e quebra em blocos coerentes.

As equações longas são divididas só em pontos seguros: entre termos de uma soma de nível mais
alto, nunca dentro de números, argumentos de funções, frações ou radicais.
"""
import re

import sympy as sp

ESPECIAIS = {
    "gamma": "gamma", "hyper": "hyper", "exp_polar": "exp_polar", "erf": "erf", "erfi": "erfi",
    "Ei": "Ei", "li": "li", "Si": "Si", "Ci": "Ci", "polylog": "polylog", "meijerg": "meijerg",
    "uppergamma": "uppergamma", "lowergamma": "lowergamma", "elliptic_f": "elliptic_f",
    "elliptic_e": "elliptic_e", "besselj": "besselj", "RootSum": "RootSum", "fresnels": "fresnels",
    "fresnelc": "fresnelc", "loggamma": "loggamma", "zeta": "zeta",
}
LARGURA_LINHA = 58


def tex(e):
    """LaTeX de uma expressão do SymPy, com sen/tg/arcsen em português."""
    try:
        s = sp.latex(e, ln_notation=True, inv_trig_style="full")
    except Exception:  # noqa: BLE001
        s = sp.latex(sp.sympify(str(e)))
    for velho, novo in ((r"\sin", r"\operatorname{sen}"), (r"\tan", r"\operatorname{tg}"),
                        (r"\cot", r"\operatorname{cotg}"), (r"\csc", r"\operatorname{cossec}"),
                        (r"\arcsin", r"\operatorname{arcsen}"), (r"\arctan", r"\operatorname{arctg}"),
                        (r"\arccos", r"\operatorname{arccos}")):
        s = re.sub(re.escape(velho) + r"(?![a-zA-Z])", lambda _m, n=novo: n, s)
    return s


def par(e):
    """LaTeX com parênteses automáticos quando a expressão não é um átomo."""
    if e.is_Atom or (e.is_Pow and e.exp.is_number and e.base.is_Atom) or isinstance(e, sp.Function):
        return tex(e)
    return rf"\left({tex(e)}\right)"


def fator(e):
    """Operando de um produto: só leva parênteses se for soma ou começar com sinal negativo.

    Um produto dentro de outro não precisa de parênteses, e assim pode ser quebrado em linhas.
    """
    t = tex(e)
    if e.is_Add or t.lstrip().startswith("-"):
        return rf"\left({t}\right)"
    return t


def funcoes_especiais(e):
    """Nomes das funções especiais presentes na expressão (gamma, hyper, exp_polar, erf…)."""
    achadas = []
    for no in sp.preorder_traversal(e):
        nome = getattr(getattr(no, "func", None), "__name__", "")
        if nome in ESPECIAIS and nome not in achadas:
            achadas.append(nome)
    return achadas


def _termos(e):
    try:
        return e.as_ordered_terms()
    except Exception:  # noqa: BLE001
        return list(sp.Add.make_args(e))


def alinhado(lhs, e, largura=LARGURA_LINHA, sufixo=""):
    """`lhs = e` em ambiente aligned, quebrando soma de nível mais alto em linhas curtas."""
    inteiro = tex(e) + sufixo
    if not e.is_Add or len(inteiro) <= largura:
        return f"{lhs} = {inteiro}"
    linhas, atual = [], ""
    for i, t in enumerate(_termos(e)):
        txt = tex(t)
        sinal = "-" if txt.startswith("-") else "+"
        txt = txt[1:].lstrip() if txt.startswith("-") else txt
        peca = (txt if sinal == "+" else f"- {txt}") if i == 0 else f"{sinal} {txt}"
        if atual and len(atual) + len(peca) > largura:
            linhas.append(atual)
            atual = peca
        else:
            atual = f"{atual} {peca}".strip()
    linhas.append(atual + sufixo)
    corpo = linhas[0]
    for linha in linhas[1:]:
        corpo += rf" \\ &\quad {linha}"
    return rf"\begin{{aligned}} {lhs} &= {corpo} \end{{aligned}}"


def alinhado_cadeia(lhs, expressoes_tex, largura=LARGURA_LINHA):
    """Cadeia de igualdades, uma por linha: lhs = a = b = c (cada '=' alinhado)."""
    if not expressoes_tex:
        return lhs
    corpo = rf"{lhs} &= {expressoes_tex[0]}"
    for outra in expressoes_tex[1:]:
        corpo += rf" \\ &= {outra}"
    return rf"\begin{{aligned}} {corpo} \end{{aligned}}"


_FRAC = re.compile(r"\\d?frac\{([^{}]*)\}\{([^{}]*)\}")
_RAIZ = re.compile(r"\\sqrt\{([^{}]*)\}")
_SIMPLES = (
    (r"\\left|\\right|\\middle", ""), (r"\\,|\\;|\\!|\\ ", " "), (r"\\cdot", "·"),
    (r"\\operatorname\{([A-Za-z]+)\}", r"\1"), (r"\\infty", "∞"), (r"\\pi", "π"), (r"\\ln", "ln"),
    (r"\\Gamma", "Γ"), (r"\\int", "∫"), (r"\\begin\{aligned\}|\\end\{aligned\}|&|\\quad", " "),
    (r"\\\\", "\n"), (r"\\", ""),
)


def texto_de(latex):
    """Alternativa em texto puro para uma fórmula (usada se a biblioteca matemática não carregar)."""
    s = latex
    for _ in range(12):  # frações e raízes aninhadas: de dentro para fora
        antes = s
        s = re.sub(r"\\operatorname\{([A-Za-z]+)\}", r"\1", s)
        s = re.sub(r"\{\\left\(([^{}]*?)\\right\)\}", r"(\1)", s)
        s = re.sub(r"([\^_])\{([^{}]*)\}", r"\1(\2)", s)
        s = _FRAC.sub(r"(\1)/(\2)", s)
        s = _RAIZ.sub(r"√(\1)", s)
        if s == antes:
            break
    for padrao, subst in _SIMPLES:
        s = re.sub(padrao, subst, s)
    s = s.replace("{", "(").replace("}", ")")
    return re.sub(r"[ \t]+", " ", s).strip()


# ---------------------------------------------------------------------------- quebra em linhas
COLUNAS = 40  # largura disponível em "colunas" (≈ 9,5 px); o navegador informa em cada requisição
_ESTRUTURAS = ("\\left(", "\\frac", "\\sqrt", "\\operatorname", "\\int", "\\cdot")


def definir_colunas(n):
    """Define a largura (em colunas) usada para quebrar fórmulas longas nesta requisição."""
    global COLUNAS
    try:
        COLUNAS = max(14, min(int(n), 90))
    except (TypeError, ValueError):
        COLUNAS = 40


_ENVOLTORIOS = (
    (re.compile(r"\\d?frac\{([^{}]*)\}\{([^{}]*)\}"), lambda m: max(m.group(1), m.group(2), key=len)),
    (re.compile(r"\\sqrt\{([^{}]*)\}"), lambda m: "√" + m.group(1)),
)


def _largura(tex_):
    """Estimativa da largura visual (em caracteres) de um trecho de LaTeX."""
    t = tex_
    for _ in range(12):
        antes = t
        for padrao, f in _ENVOLTORIOS:
            t = padrao.sub(f, t)
        if t == antes:
            break
    t = re.sub(r"\\(left|right|middle|,|;|!|quad|qquad|operatorname|text)", "", t)
    t = t.replace("\\cdot", "·").replace("\\", "")
    t = re.sub(r"[{}^_ &]", "", t)
    return len(t)


def _cortes(t, sinais):
    """Posições de corte no nível mais externo (fora de chaves e de \\left…\\right)."""
    prof, i, cortes = 0, 0, []
    while i < len(t):
        if t.startswith("\\left", i):
            prof += 1
            i += 5
            continue
        if t.startswith("\\right", i):
            prof -= 1
            i += 6
            continue
        c = t[i]
        if c == "{":
            prof += 1
        elif c == "}":
            prof -= 1
        elif c == " " and prof == 0 and i > 0:
            resto = t[i + 1:]
            anterior = t[:i].rstrip()
            if "op" in sinais and resto[:2] in ("+ ", "- ") and not anterior.endswith(("=", "(", ",", "&", "\\", "\\quad")):
                cortes.append((i + 1, "op"))
            elif "fator" in sinais and resto.startswith(_ESTRUTURAS) and not anterior.endswith(("\\cdot", "=", "&", "\\", "\\quad")):
                cortes.append((i + 1, "fator"))
            elif "igual" in sinais and resto.startswith("= "):
                cortes.append((i + 1, "igual"))
        i += 1
    return cortes


def _maior_grupo(t):
    r"""(início, fim) do maior grupo \left( … \right) no nível mais externo, ou None."""
    prof, i, ini, grupos = 0, 0, None, []
    while i < len(t):
        if t.startswith("\\left", i):
            if prof == 0 and t.startswith("\\left(", i):
                ini = i
            prof += 1
            i += 5
            continue
        if t.startswith("\\right", i):
            prof -= 1
            if prof == 0 and ini is not None and t.startswith("\\right)", i):
                grupos.append((ini, i + 7))
                ini = None
            i += 6
            continue
        if t[i] == "{":
            prof += 1
        elif t[i] == "}":
            prof -= 1
        i += 1
    return max(grupos, key=lambda g: g[1] - g[0], default=None)


def _linhas(t, orcamento, abertos=0):
    r"""Divide uma expressão em linhas que cabem no orçamento, só em cortes seguros.

    Se um grupo entre parênteses for largo demais, ele é "aberto": \\left(…\\right) vira
    \\bigl(…\\bigr), que podem ficar em linhas diferentes, e a quebra continua dentro dele.
    """
    t = re.sub(r"\\,(?=\\left\(|\\frac|\\sqrt|\\operatorname|\\bigl\()", " ", t.strip())
    if _largura(t) <= orcamento or t.startswith(("\\int", "\\lim")):
        return [t]  # integrais e limites não são separados do seu integrando/expressão
    cortes = _cortes(t, ("op", "fator"))
    linhas = []
    if cortes:
        pedacos, inicio = [], 0
        for pos, tipo in cortes:
            pedacos.append((t[inicio:pos].strip(), tipo))
            inicio = pos
        pedacos.append((t[inicio:].strip(), "fim"))
        atual = ""
        for k, (pc, _tipo) in enumerate(pedacos):
            tipo_anterior = pedacos[k - 1][1] if k else None
            sem_ponto = atual.rstrip().endswith(("\\;", "\\longrightarrow", "\\quad"))
            if atual and _largura(atual) + _largura(pc) > orcamento:
                linhas.append(atual)
                atual = (r"\cdot\," + pc) if (tipo_anterior == "fator" and not sem_ponto) else pc
            else:
                atual = (atual + " " + pc).strip() if atual else pc
        if atual:
            linhas.append(atual)
    else:
        linhas = [t]
    if abertos < 4 and any(_largura(ln) > orcamento for ln in linhas):
        g = _maior_grupo(t)
        # só abre um grupo que, sozinho, não cabe numa linha (nunca separa "(x − 2)" ao meio)
        if g and _largura(t[g[0]:g[1]]) > orcamento:
            ini, fim = g
            aberto = t[:ini] + r"\bigl(" + t[ini + 6:fim - 7] + r"\bigr)" + t[fim:]
            return _linhas(aberto, orcamento, abertos + 1)
    return linhas


def _corpo_aligned(t):
    m = re.fullmatch(r"\s*\\begin\{aligned\}(.*)\\end\{aligned\}\s*", t, re.S)
    return m.group(1) if m else None


def _separar_linhas(corpo):
    """Linhas de um aligned, separadas por \\\\ no nível mais externo."""
    prof, i, ini, linhas = 0, 0, 0, []
    while i < len(corpo):
        if corpo.startswith("\\left", i):
            prof += 1
            i += 5
            continue
        if corpo.startswith("\\right", i):
            prof -= 1
            i += 6
            continue
        if corpo[i] == "{":
            prof += 1
        elif corpo[i] == "}":
            prof -= 1
        elif corpo.startswith("\\\\", i) and prof == 0:
            linhas.append(corpo[ini:i])
            ini = i + 2
            i += 2
            continue
        i += 1
    linhas.append(corpo[ini:])
    return [x.strip() for x in linhas if x.strip()]


def formatar(t, colunas=None):
    """Quebra fórmulas largas em linhas (aligned), sem separar números, argumentos ou frações."""
    colunas = (colunas or COLUNAS) * 0.9  # margem: a estimativa de largura é aproximada
    corpo = _corpo_aligned(t)
    if corpo is None:
        if _largura(t) <= colunas:
            return t
        partes, ini = [], 0
        for pos, _ in _cortes(t, ("igual",)):
            partes.append(t[ini:pos].strip())
            ini = pos
        partes.append(t[ini:].strip())
        if len(partes) == 1:
            ls = _linhas(t, colunas)
            if len(ls) == 1:
                return t
            return r"\begin{aligned} " + r" \\ ".join(("& " if k else "") + ln for k, ln in enumerate(ls)) + r" \end{aligned}"
        lhs, resto = partes[0], partes[1:]
        corpo = (f"{lhs} &" + resto[0]) if _largura(lhs) <= colunas * 0.4 else (f"& {lhs} \\\\ &" + resto[0])
        for r in resto[1:]:
            corpo += r" \\ &" + r
    saida = []
    for linha in _separar_linhas(corpo):
        if "&" not in linha:
            saida.append(linha)
            continue
        lhs, rhs = linha.split("&", 1)
        if lhs.strip() and _largura(lhs) > colunas * 0.35:
            saida.append("& " + lhs.strip())  # lado esquerdo largo: vai para uma linha só dele
            lhs = ""
        orc = max(colunas - _largura(lhs) - 1, 8)
        ls = _linhas(rhs.replace(r"\quad", " ").strip() if rhs.strip().startswith(r"\quad") else rhs, orc)
        saida.append(f"{lhs}&{ls[0]}")
        for ln in ls[1:]:
            saida.append(r"&\quad " + ln)
    return r"\begin{aligned} " + r" \\ ".join(saida) + r" \end{aligned}"


def bloco(latex, alt=None):
    """Bloco matemático da resolução: LaTeX (já quebrado em linhas) + alternativa textual."""
    return {"tex": formatar(latex), "alt": alt if alt is not None else texto_de(latex)}
