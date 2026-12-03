"""Cálculo Diferencial e Integral: aplicação web com Flask + SymPy.

Rode com:  python app.py   e abra  http://127.0.0.1:5000
"""
import functools
import math
import re
import threading

import sympy as sp
from flask import Flask, jsonify, render_template, request
from sympy.calculus.util import continuous_domain
from sympy.parsing.sympy_parser import (
    convert_xor,
    parse_expr,
    rationalize,
    standard_transformations,
)

app = Flask(__name__)

X = sp.Symbol("x", real=True)

# --------------------------------------------------------------------------
# Leitura segura das expressões digitadas
# --------------------------------------------------------------------------
FUNCOES = {
    "sin": sp.sin, "cos": sp.cos, "tan": sp.tan, "sec": sp.sec, "csc": sp.csc,
    "cot": sp.cot, "asin": sp.asin, "acos": sp.acos, "atan": sp.atan,
    "sinh": sp.sinh, "cosh": sp.cosh, "tanh": sp.tanh, "asinh": sp.asinh,
    "acosh": sp.acosh, "atanh": sp.atanh, "exp": sp.exp, "log": sp.log,
    "sqrt": sp.sqrt, "abs": sp.Abs, "sign": sp.sign, "erf": sp.erf,
    "erfi": sp.erfi, "gamma": sp.gamma, "ei": sp.Ei, "li": sp.li,
    "si": sp.Si, "ci": sp.Ci,
}
CONSTANTES = {"e": sp.E, "pi": sp.pi, "oo": sp.oo}
ALIASES = {
    "sen": "sin", "tg": "tan", "cotg": "cot", "cossec": "csc",
    "arcsen": "asin", "arcsin": "asin", "arccos": "acos", "arctg": "atan",
    "arctan": "atan", "ln": "log", "raiz": "sqrt", "inf": "oo", "modulo": "abs",
}
NOMES = sorted(
    set(FUNCOES) | set(CONSTANTES) | set(ALIASES) | {"x"}, key=len, reverse=True
)
LOCAL = {"x": X, **FUNCOES, **CONSTANTES}
GLOBAL = {
    "Integer": sp.Integer, "Float": sp.Float, "Rational": sp.Rational,
    "Symbol": sp.Symbol, "Function": sp.Function,
}
TRANSF = standard_transformations + (rationalize, convert_xor)


def normalizar(texto):
    t = (texto or "").strip().lower()
    if not t:
        raise ValueError("Digite uma expressão.")
    if len(t) > 200:
        raise ValueError("A expressão está muito longa.")
    for a, b in (("π", "pi"), ("∞", "oo"), ("−", "-"), ("–", "-"), ("·", "*"),
                 ("×", "*"), ("÷", "/"), (",", ".")):
        t = t.replace(a, b)
    if not re.fullmatch(r"[a-z0-9+\-*/^().\s]+", t):
        raise ValueError(
            "A expressão tem caracteres que não consigo ler. "
            "Use números, x, + − * / ^, parênteses e funções como sin(x)."
        )
    t = re.sub(r"(?<=\d)\s*(?=[a-z(])", "*", t)  # 2x -> 2*x, 2(x+1) -> 2*(x+1)

    def segmentar(m):
        corrida, i, partes = m.group(0), 0, []
        while i < len(corrida):
            for nome in NOMES:
                if corrida.startswith(nome, i):
                    partes.append(ALIASES.get(nome, nome))
                    i += len(nome)
                    break
            else:
                raise ValueError(
                    f"Não reconheci “{corrida[i:]}”. Use apenas a variável x e "
                    "funções como sin, cos, tan, ln, sqrt, exp."
                )
        resto = m.string[m.end():].lstrip()
        seguido_de_parenteses = resto.startswith("(")
        for k, p in enumerate(partes):
            if p in FUNCOES and not (k == len(partes) - 1 and seguido_de_parenteses):
                raise ValueError(f"Use parênteses depois de “{p}”, por exemplo {p}(x).")
        saida = "*".join(partes)
        if seguido_de_parenteses and partes[-1] not in FUNCOES:
            saida += "*"
        return saida

    t = re.sub(r"[a-z]+", segmentar, t)
    t = re.sub(r"\)\s*(?=[a-z0-9(])", ")*", t)
    return t


def ler(texto):
    t = normalizar(texto)
    try:
        e = sp.sympify(parse_expr(t, local_dict=LOCAL, global_dict=GLOBAL,
                                  transformations=TRANSF))
    except Exception:
        raise ValueError(
            f"Não consegui entender “{str(texto).strip()}”. "
            "Confira parênteses e operadores."
        )
    if e.free_symbols - {X}:
        raise ValueError("Use apenas a variável x.")
    return e


def ler_numero(texto):
    e = ler(texto)
    if e in (sp.oo, -sp.oo) or (e.is_number and e.is_real):
        return e
    raise ValueError("Digite um número real (ex.: 2, -1, pi) ou oo para infinito.")


# --------------------------------------------------------------------------
# Formatação
# --------------------------------------------------------------------------
def texto(e):
    s = str(e).replace("**", "^").replace("*", "·")
    s = re.sub(r"\bzoo\b", "∞", s)
    return re.sub(r"\boo\b", "∞", s)


def bonito(e):
    return sp.pretty(e, use_unicode=True, wrap_line=False)


def numero(e, casas=8):
    try:
        v = complex(sp.N(e, 15))
        if abs(v.imag) > 1e-12:
            return None
        v = v.real
        if not math.isfinite(v):
            return None
        return f"{v:.{casas}g}".replace(".", ",")
    except Exception:
        return None


def com_aproximacao(e):
    """Texto exato e, se útil, valor decimal."""
    t = texto(e)
    n = numero(e)
    if n is not None and not e.is_Integer and not e.is_Float and e.is_number:
        return f"{t} ≈ {n}"
    return t


def com_limite_tempo(fn, segundos=12):
    res = {}

    def alvo():
        try:
            res["v"] = fn()
        except Exception as ex:  # noqa: BLE001
            res["e"] = ex

    th = threading.Thread(target=alvo, daemon=True)
    th.start()
    th.join(segundos)
    if th.is_alive():
        raise TimeoutError("O cálculo demorou demais. Tente uma função mais simples.")
    if "e" in res:
        raise res["e"]
    return res["v"]


def indefinido(v):
    return v.has(sp.zoo, sp.nan, sp.oo, -sp.oo)


def x_fmt(valor):
    try:
        v = float(sp.N(valor, 15))
        t = f"{v:.10f}".rstrip("0").rstrip(".")
        return (t if t not in ("", "-0") else "0").replace(".", ",")
    except Exception:
        return "?"


def avaliar(e, valor):
    try:
        r = e.subs(X, valor)
        if r.has(sp.zoo, sp.nan):
            return "indefinido"
        if r in (sp.oo, -sp.oo):
            return "∞" if r == sp.oo else "−∞"
        return numero(r, 8) or "indefinido"
    except Exception:
        return "indefinido"


# --------------------------------------------------------------------------
# Amostragem para os gráficos
# --------------------------------------------------------------------------
def amostrar(e, x0, x1, n):
    xs = [x0 + (x1 - x0) * i / (n - 1) for i in range(n)]
    melhor = [None] * n
    for modulo in ("math", "mpmath"):
        try:
            f = sp.lambdify(X, e, modules=[modulo])
        except Exception:
            continue
        ys = []
        for x in xs:
            try:
                v = complex(f(x))
                if abs(v.imag) > 1e-9 * max(1.0, abs(v.real)):
                    ys.append(None)
                    continue
                v = v.real
                ys.append(float(f"{v:.8g}") if math.isfinite(v) and abs(v) < 1e8 else None)
            except Exception:
                ys.append(None)
        if any(y is not None for y in ys):
            return ys
        melhor = ys
    return melhor


def janela(d, padrao_a, padrao_b):
    try:
        x0 = float(str(d.get("x0", padrao_a)).replace(",", "."))
        x1 = float(str(d.get("x1", padrao_b)).replace(",", "."))
    except ValueError:
        raise ValueError("Os limites de x precisam ser números.")
    if not (math.isfinite(x0) and math.isfinite(x1)) or x0 >= x1:
        raise ValueError("O valor mínimo de x precisa ser menor que o máximo.")
    return x0, x1


def api(fn):
    @functools.wraps(fn)
    def wrapper():
        dados = request.get_json(force=True, silent=True) or {}
        try:
            return jsonify(ok=True, **fn(dados))
        except (ValueError, TimeoutError) as ex:
            return jsonify(ok=False, erro=str(ex)), 400
        except Exception:  # noqa: BLE001
            app.logger.exception("erro no cálculo")
            return jsonify(
                ok=False,
                erro="Não consegui calcular isso. Tente reescrever a expressão.",
            ), 400

    return wrapper


CORES = ["#1F4FD8", "#D9482B", "#0E9384", "#B7791F"]
SUB = "₁₂₃₄"


# --------------------------------------------------------------------------
# Rotas
# --------------------------------------------------------------------------
@app.get("/")
def pagina():
    return render_template("index.html")


@app.post("/api/amostras")
def api_amostras():
    d = request.get_json(force=True, silent=True) or {}
    try:
        x0, x1, n = float(d["x0"]), float(d["x1"]), int(d.get("n", 600))
        if not (math.isfinite(x0) and math.isfinite(x1)) or x0 >= x1:
            raise ValueError
    except (KeyError, ValueError, TypeError):
        return jsonify(ok=False, erro="Janela inválida."), 400
    n = max(50, min(n, 1500))
    series, avisos = [], []
    for s in list(d.get("series", []))[:8]:
        try:
            series.append(amostrar(ler(str(s)), x0, x1, n))
        except Exception:  # noqa: BLE001
            series.append([None] * n)
            avisos.append("Uma das curvas não pôde ser desenhada.")
    return jsonify(ok=True, series=series, avisos=sorted(set(avisos)))


@app.post("/api/funcoes")
@api
def api_funcoes(d):
    textos = [str(t).strip() for t in d.get("funcoes", []) if str(t).strip()][:4]
    if not textos:
        raise ValueError("Digite pelo menos uma função.")
    x0, x1 = janela(d, -6, 6)
    series, analises, marcas = [], [], []
    for i, t in enumerate(textos):
        e = ler(t)
        nome, cor = f"f{SUB[i]}(x)", CORES[i]
        series.append({"expr": str(e), "cor": cor, "rotulo": f"{nome} = {texto(e)}"[:40]})
        a = {"nome": nome, "expr": texto(e), "cor": cor}

        v0 = e.subs(X, 0)
        a["f0"] = "indefinida" if indefinido(v0) else com_aproximacao(v0)

        try:
            par = com_limite_tempo(lambda: sp.simplify(e.subs(X, -X) - e) == 0, 4)
            impar = False if par else com_limite_tempo(
                lambda: sp.simplify(e.subs(X, -X) + e) == 0, 4)
            a["paridade"] = ("par (simétrica em relação ao eixo y)" if par else
                             "ímpar (simétrica em relação à origem)" if impar else
                             "nem par nem ímpar")
        except Exception:  # noqa: BLE001
            a["paridade"] = "não determinada"

        try:
            dom = com_limite_tempo(lambda: continuous_domain(e, X, sp.Reals), 4)
            a["dominio"] = sp.pretty(dom, use_unicode=True)
        except Exception:  # noqa: BLE001
            a["dominio"] = "não determinado"

        try:
            raizes = com_limite_tempo(lambda: sp.solveset(e, X, sp.Reals), 5)
            if isinstance(raizes, sp.FiniteSet):
                a["raizes"] = (", ".join(f"x = {com_aproximacao(r)}" for r in raizes)
                               if len(raizes) else "nenhuma raiz real")
                for r in list(raizes)[:8]:
                    nr = numero(r, 10)
                    if nr is not None:
                        marcas.append({"x": float(nr.replace(",", ".")), "y": 0,
                                       "cor": cor, "rotulo": f"x = {nr}"})
            elif raizes == sp.EmptySet:
                a["raizes"] = "nenhuma raiz real"
            else:
                a["raizes"] = sp.pretty(raizes, use_unicode=True)[:160]
        except Exception:  # noqa: BLE001
            a["raizes"] = "não encontrei algebricamente"
        analises.append(a)
    return {"grafico": {"series": series, "x0": x0, "x1": x1, "marcas": marcas},
            "analises": analises}


def tabela_aproximacao(e, p, infinito):
    if infinito:
        sinal = 1 if p == sp.oo else -1
        linhas = []
        for k in range(1, 7):
            v = sinal * 10 ** k
            linhas.append({"x": f"{'' if sinal > 0 else '−'}{10 ** k:,}".replace(",", "."),
                           "fx": avaliar(e, v)})
        return {"unica": linhas}
    esq, dr = [], []
    for k in range(0, 6):
        h = sp.Rational(1, 10 ** k)
        esq.append({"x": x_fmt(p - h), "fx": avaliar(e, p - h)})
        dr.append({"x": x_fmt(p + h), "fx": avaliar(e, p + h)})
    return {"esquerda": esq, "direita": dr}


def descrever(v):
    if v == sp.oo:
        return "+∞"
    if v == -sp.oo:
        return "−∞"
    return com_aproximacao(v)


@app.post("/api/limites")
@api
def api_limites(d):
    e = ler(d.get("expr"))
    p = ler_numero(d.get("ponto", "0"))
    direcao = d.get("direcao", "ambos")
    infinito = p in (sp.oo, -sp.oo)
    esq = dr = L = None
    oscila = False

    if infinito:
        L = com_limite_tempo(lambda: sp.limit(e, X, p), 15)
        oscila = L.has(sp.AccumBounds)
        existe = not oscila
    else:
        esq = com_limite_tempo(lambda: sp.limit(e, X, p, "-"), 15)
        dr = com_limite_tempo(lambda: sp.limit(e, X, p, "+"), 15)
        oscila = esq.has(sp.AccumBounds) or dr.has(sp.AccumBounds)
        if direcao == "esquerda":
            L, existe = esq, not oscila
        elif direcao == "direita":
            L, existe = dr, not oscila
        else:
            existe = (not oscila) and sp.simplify(esq - dr) == 0 if (
                esq.is_finite and dr.is_finite) else (not oscila and esq == dr)
            L = esq if existe else None
    if isinstance(L, sp.Limit):
        raise ValueError("Não consegui calcular esse limite.")

    pt = "∞" if p == sp.oo else "−∞" if p == -sp.oo else texto(p)
    sufixo = {"esquerda": "⁻", "direita": "⁺"}.get(direcao, "") if not infinito else ""
    if oscila:
        veredito = "O limite não existe: a função oscila sem se aproximar de um valor."
        valor, valor_b = "não existe", "não existe"
    elif not existe:
        veredito = ("Os limites laterais são diferentes, então o limite não existe.")
        valor, valor_b = "não existe", "não existe"
    else:
        valor, valor_b = descrever(L), bonito(L) if L.is_finite else descrever(L)
        if L.is_finite:
            veredito = f"O limite existe e vale {valor}."
        else:
            veredito = ("O limite é infinito: a função cresce sem parar "
                        f"({'para cima' if L == sp.oo else 'para baixo'}).")
    titulo = f"lim x→{pt}{sufixo}"

    marcas, verticais, horizontais = [], [], []
    if infinito:
        x0, x1 = (-2, 20) if p == sp.oo else (-20, 2)
        if existe and L.is_finite:
            horizontais.append(float(sp.N(L)))
    else:
        pf = float(sp.N(p))
        x0, x1 = pf - 4, pf + 4
        for lado in (esq, dr):
            if lado is not None and lado.is_finite and not lado.has(sp.AccumBounds):
                y = float(sp.N(lado))
                if not any(abs(m["y"] - y) < 1e-9 for m in marcas):
                    marcas.append({"x": pf, "y": y, "aberto": True, "cor": "#7B3FC4",
                                   "rotulo": f"y = {numero(lado)}"})
        if any(v is not None and (v in (sp.oo, -sp.oo)) for v in (esq, dr)):
            verticais.append(pf)
    series = [{"expr": str(e), "cor": "#1F4FD8", "rotulo": f"f(x) = {texto(e)}"[:40]}]
    return {
        "titulo": titulo, "valor": valor, "valor_bonito": valor_b,
        "veredito": veredito,
        "esquerda": None if infinito or esq is None else descrever(esq),
        "direita": None if infinito or dr is None else descrever(dr),
        "tabela": tabela_aproximacao(e, p, infinito),
        "grafico": {"series": series, "x0": x0, "x1": x1, "marcas": marcas,
                    "verticais": verticais, "horizontais": horizontais},
    }


def rotulo_derivada(k):
    return "f" + {1: "′", 2: "″", 3: "‴"}.get(k, f"⁽{k}⁾") + "(x)"


@app.post("/api/derivadas")
@api
def api_derivadas(d):
    e = ler(d.get("expr"))
    try:
        n = max(1, min(int(d.get("ordem", 1)), 5))
    except (TypeError, ValueError):
        raise ValueError("A ordem da derivada precisa ser um número de 1 a 5.")
    ponto = str(d.get("ponto", "")).strip()
    a = ler_numero(ponto) if ponto else None
    if a is not None and a in (sp.oo, -sp.oo):
        raise ValueError("Escolha um ponto finito para a derivada.")

    derivs, atual = [], e
    for _ in range(n):
        atual = com_limite_tempo(lambda a_=atual: sp.simplify(sp.diff(a_, X)), 12)
        derivs.append(atual)
    ordens = [{"rotulo": rotulo_derivada(k + 1), "texto": texto(v), "bonito": bonito(v)}
              for k, v in enumerate(derivs)]
    d1 = derivs[0]

    series = [{"expr": str(e), "cor": "#1F4FD8", "rotulo": f"f(x) = {texto(e)}"[:40]},
              {"expr": str(d1), "cor": "#0E9384", "rotulo": f"f′(x) = {texto(d1)}"[:40]}]
    marcas, ponto_info = [], None
    if a is not None:
        fa, dfa = e.subs(X, a), d1.subs(X, a)
        if indefinido(fa) or indefinido(dfa):
            raise ValueError("A função (ou sua derivada) não está definida nesse ponto.")
        reta = sp.expand(fa + dfa * (X - a))
        ponto_info = {
            "a": texto(a), "fa": com_aproximacao(fa), "dfa": com_aproximacao(dfa),
            "enesima": (com_aproximacao(derivs[-1].subs(X, a)) if n > 1 else None),
            "rotulo_n": rotulo_derivada(n), "tangente": texto(reta),
        }
        series.append({"expr": str(reta), "cor": "#D9482B", "tracejado": True,
                       "rotulo": f"tangente: y = {texto(reta)}"[:40]})
        marcas.append({"x": float(sp.N(a)), "y": float(sp.N(fa)), "cor": "#D9482B",
                       "rotulo": f"({numero(a, 5)}; {numero(fa, 5)})"})

    criticos = []
    try:
        S = com_limite_tempo(lambda: sp.solveset(d1, X, sp.Reals), 8)
        if isinstance(S, sp.FiniteSet) and len(S) <= 8:
            d2 = sp.diff(d1, X)
            for r in sorted(S, key=lambda q: float(sp.N(q))):
                y = e.subs(X, r)
                if indefinido(y) or numero(r) is None or numero(y) is None:
                    continue
                s2 = d2.subs(X, r)
                try:
                    sv = float(sp.N(s2))
                    tipo = ("mínimo local" if sv > 1e-12 else
                            "máximo local" if sv < -1e-12 else "teste inconclusivo")
                except Exception:  # noqa: BLE001
                    tipo = "teste inconclusivo"
                criticos.append({"x": com_aproximacao(r), "y": com_aproximacao(y), "tipo": tipo})
                marcas.append({"x": float(sp.N(r)), "y": float(sp.N(y)), "cor": "#B7791F",
                               "rotulo": tipo.split()[0] if tipo != "teste inconclusivo" else ""})
    except Exception:  # noqa: BLE001
        pass

    x0, x1 = ((float(sp.N(a)) - 4, float(sp.N(a)) + 4) if a is not None else (-6, 6))
    return {"ordens": ordens, "ponto": ponto_info, "criticos": criticos,
            "grafico": {"series": series, "x0": x0, "x1": x1, "marcas": marcas}}


@app.post("/api/integrais")
@api
def api_integrais(d):
    e = ler(d.get("expr"))
    tipo = d.get("tipo", "indefinida")
    serie_f = {"expr": str(e), "cor": "#1F4FD8", "rotulo": f"f(x) = {texto(e)}"[:40]}

    if tipo == "definida":
        a = ler_numero(d.get("a", "0"))
        b = ler_numero(d.get("b", "1"))
        v = com_limite_tempo(lambda: sp.integrate(e, (X, a, b)), 20)
        exato = True
        if v.has(sp.Integral):
            exato = False
            v = com_limite_tempo(lambda: sp.N(sp.Integral(e, (X, a, b))), 20)
        if v.has(sp.nan, sp.zoo):
            raise ValueError("Essa integral não converge.")
        primitiva = None
        try:
            F = com_limite_tempo(lambda: sp.integrate(e, X), 8)
            if not F.has(sp.Integral) and a.is_finite and b.is_finite:
                primitiva = {"F": texto(F),
                             "conta": f"F({texto(b)}) − F({texto(a)})"}
        except Exception:  # noqa: BLE001
            pass
        finitos = a.is_finite and b.is_finite
        if finitos:
            lo, hi = sorted((float(sp.N(a)), float(sp.N(b))))
            folga = max(1.0, (hi - lo) * 0.4)
            x0, x1 = lo - folga, hi + folga
            area = {"a": float(sp.N(a)), "b": float(sp.N(b))}
        else:
            x0, x1, area = -6, 6, None
        diverge = v in (sp.oo, -sp.oo)
        return {
            "tipo": "definida",
            "titulo": f"∫ de {texto(a)} até {texto(b)}",
            "valor": descrever(v) if exato or diverge else (numero(v, 10) or texto(v)),
            "valor_bonito": bonito(v) if (exato and v.is_finite) else descrever(v),
            "aproximado": None if diverge else numero(v, 10),
            "exato": exato and not diverge,
            "diverge": diverge, "primitiva": primitiva,
            "grafico": {"series": [serie_f], "x0": x0, "x1": x1, "area": area},
        }

    F = com_limite_tempo(lambda: sp.integrate(e, X), 20)
    if F.has(sp.Integral):
        raise ValueError("Não encontrei uma primitiva em forma fechada para essa função.")
    try:
        verificada = bool(com_limite_tempo(lambda: sp.simplify(sp.diff(F, X) - e) == 0, 8))
    except Exception:  # noqa: BLE001
        verificada = None
    C = sp.Symbol("C")
    try:
        bonito_F = bonito(sp.Add(F, C, evaluate=False))
    except Exception:  # noqa: BLE001
        bonito_F = bonito(F) + " + C"
    return {
        "tipo": "indefinida",
        "titulo": "∫ f(x) dx",
        "valor": texto(F) + " + C", "valor_bonito": bonito_F,
        "verificada": verificada,
        "grafico": {"series": [serie_f, {"expr": str(F), "cor": "#0E9384",
                                         "rotulo": f"F(x), com C = 0"}],
                    "x0": -6, "x1": 6},
    }


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
