"""Cálculo Diferencial e Integral: aplicação web com Flask + SymPy.

Rode com:  python app.py   e abra  http://127.0.0.1:5000

Organização:
  motor/entrada.py          leitura segura de expressões (AST, lista restrita de nomes)
  motor/execucao.py         cálculos em processos isolados, com tempo limite que encerra o cálculo
  motor/verificacao.py      verificação em três estados (verificado / falhou / inconclusivo)
  motor/latex.py            formatação LaTeX e blocos matemáticos
  motor/passos_*.py         resolução passo a passo (derivadas, integrais)
  app.py                    rotas Flask e operações de cálculo
"""
import functools
import math
import os
import re

import sympy as sp
from flask import Flask, jsonify, render_template, request
from sympy.calculus.util import continuous_domain, function_range

from motor import execucao, verificacao
from motor.entrada import (ALIASES, CONSTANTES, FUNCOES, LOCAL, NOMES, X, ler, ler_numero,  # noqa: F401
                           ler_primitiva, normalizar, separar_constante)
from motor.erros import (ErroCalculo, ErroEntrada, ErroInterno, ServidorOcupado,  # noqa: F401
                         TimeoutCalculo)
from motor.execucao import com_limite_tempo
from motor.latex import alinhado, bloco, formatar, funcoes_especiais, par, tex
from motor.passos_derivada import etapa, melhor_forma, resolver_derivada
from motor.passos_integral import passos_da_integral, resolucao_indefinida

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024

OPERACOES = {}


def operacao(nome):
    """Registra uma função de cálculo (dict -> dict) que roda no processo de trabalho."""
    def deco(fn):
        OPERACOES[nome] = fn
        return fn
    return deco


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
        raise ErroEntrada("Os limites de x precisam ser números.")
    if not (math.isfinite(x0) and math.isfinite(x1)) or x0 >= x1:
        raise ErroEntrada("O valor mínimo de x precisa ser menor que o máximo.")
    return x0, x1


CORES = ["#1F4FD8", "#D9482B", "#0E9384", "#B7791F"]
SUB = "₁₂₃₄"



def _motor_matematico():
    """MathJax 4 só é usado se estiver instalado em static/vendor/mathjax; senão, KaTeX (local, offline)."""
    preferencia = os.environ.get("MOTOR_MATEMATICO", "auto").lower()
    local = os.path.exists(os.path.join(app.static_folder, "vendor", "mathjax", "tex-chtml.js"))
    return "mathjax" if (preferencia in ("auto", "mathjax") and local) else "katex"


@app.get("/")
def pagina():
    return render_template("index.html", motor_matematico=_motor_matematico())


@operacao("amostras")
def calcular_amostras(d):
    try:
        x0, x1, n = float(d["x0"]), float(d["x1"]), int(d.get("n", 600))
        if not (math.isfinite(x0) and math.isfinite(x1)) or x0 >= x1:
            raise ValueError
    except (KeyError, ValueError, TypeError):
        raise ErroEntrada("Janela inválida.") from None
    n = max(50, min(n, 1500))
    series, avisos = [], []
    for s_ in list(d.get("series", []))[:8]:
        try:
            series.append(amostrar(ler(str(s_)), x0, x1, n))
        except Exception:  # noqa: BLE001
            series.append([None] * n)
            avisos.append("Uma das curvas não pôde ser desenhada.")
    return {"series": series, "avisos": sorted(set(avisos))}


PERIODICAS = (sp.sin, sp.cos, sp.tan, sp.sec, sp.csc, sp.cot)
FUNCS_TRIG = (sp.sin, sp.cos, sp.tan)
K_INT = sp.Symbol("k", integer=True)


def _sinal(v):
    """+1, -1 ou 0; None quando o sinal de um número real não pode ser decidido."""
    try:
        if v.is_zero:
            return 0
        if not v.is_number:
            return None
        n = complex(sp.N(v, 15))
        if abs(n.imag) > 1e-12:
            return None
        n = n.real
        return 0 if abs(n) < 1e-13 else (1 if n > 0 else -1)
    except Exception:  # noqa: BLE001
        return None


def _racional(v):
    """Troca decimais por racionais exatos, para decisões como Δ = 0 não dependerem de arredondamento."""
    try:
        return sp.nsimplify(v, rational=True) if v.has(sp.Float) else v
    except Exception:  # noqa: BLE001
        return v


def _pi(s):
    return s.replace("pi", "π")


def _linear(arg):
    """(m, n) se arg = m·x + n (grau exatamente 1); senão None."""
    try:
        if not arg.is_polynomial(X):
            return None
        p = sp.Poly(arg, X)
        if p.degree() != 1:
            return None
        return p.coeff_monomial(X), p.coeff_monomial(1)
    except Exception:  # noqa: BLE001
        return None


def _nucleo(e):
    """Separa e = a·núcleo(x) + d, com a e d constantes."""
    d, resto = e.as_independent(X, as_Add=True)
    a, f = resto.as_independent(X, as_Add=False)
    return a, f, d


def classificar(e):
    """Identifica o tipo da função. Devolve (id, nome); 'composta' quando não é nenhum dos tipos básicos."""
    try:
        if e.is_polynomial(X):
            p = sp.Poly(e, X)
            g = 0 if p.is_zero else p.degree()
            if g == 0:
                return "constante", "Função constante"
            if g == 1:
                return (("linear", "Função linear") if p.coeff_monomial(1) == 0
                        else ("afim", "Função afim"))
            if g == 2:
                return "quadratica", "Função quadrática"
            return "polinomial", f"Função polinomial (grau {g})"
        if e.is_rational_function(X):
            return "racional", "Função racional"
        a, f, d = _nucleo(e)
        if (f.is_Pow and f.exp.is_Rational and not f.exp.is_Integer
                and f.base.is_polynomial(X) and sp.Poly(f.base, X).degree() >= 1):
            return "raiz", "Função raiz (potência de expoente fracionário)"
        base = arg = None
        if isinstance(f, sp.exp):
            base, arg = sp.E, f.args[0]
        elif f.is_Pow and not f.base.has(X) and f.exp.has(X):
            base, arg = f.base, f.exp
        if arg is not None and _linear(arg) and _sinal(base) == 1 and _sinal(base - 1) != 0:
            return "exponencial", "Função exponencial"
        if isinstance(f, sp.log) and _linear(f.args[0]):
            return "logaritmica", "Função logarítmica"
        if isinstance(f, FUNCS_TRIG) and _linear(f.args[0]):
            nome = {sp.sin: "seno", sp.cos: "cosseno", sp.tan: "tangente"}[f.func]
            return "trigonometrica", f"Função trigonométrica ({nome})"
    except Exception:  # noqa: BLE001
        pass
    return "composta", "Função composta ou combinação de funções (não é um dos tipos básicos)"


def _intervalo_txt(conj):
    return sp.pretty(conj, use_unicode=True)


def caracteristicas(tid, e):
    """Propriedades próprias de cada tipo. Só afirma o que decorre exatamente da forma da função."""
    c = []
    num = com_aproximacao
    try:
        if tid in ("linear", "afim"):
            p = sp.Poly(e, X)
            a, b = p.coeff_monomial(X), p.coeff_monomial(1)
            c.append(f"Coeficiente angular a = {num(a)}; coeficiente linear b = {num(b)}.")
            c.append("Estritamente crescente (a > 0)." if _sinal(a) == 1
                     else "Estritamente decrescente (a < 0).")
            c.append("O gráfico é uma reta que passa pela origem." if tid == "linear"
                     else f"O gráfico é uma reta que corta o eixo y em (0, {num(b)}).")
            c.append(f"Raiz: x = {num(-b / a)}.")
            c.append("Domínio e imagem: todos os números reais; injetora e sobrejetora em ℝ.")
        elif tid == "quadratica":
            p = sp.Poly(e, X)
            a, b, cc = p.coeff_monomial(X ** 2), p.coeff_monomial(X), p.coeff_monomial(1)
            ar, br, cr = _racional(a), _racional(b), _racional(cc)
            delta = sp.simplify(br ** 2 - 4 * ar * cr)
            xv = sp.simplify(-br / (2 * ar))
            yv = sp.simplify(-delta / (4 * ar))
            c.append(f"a = {num(a)}, b = {num(b)}, c = {num(cc)}; discriminante Δ = b² − 4ac = {num(delta)}.")
            up = _sinal(a) == 1
            c.append("Parábola com concavidade para cima (a > 0): tem ponto de mínimo." if up
                     else "Parábola com concavidade para baixo (a < 0): tem ponto de máximo.")
            c.append(f"Vértice: V = ({num(xv)}, {num(yv)}); eixo de simetria: x = {num(xv)}.")
            c.append(f"Imagem: [{num(yv)}, ∞)." if up
                     else f"Imagem: (−∞, {num(yv)}].")
            s = _sinal(delta)
            c.append({1: "Δ > 0: duas raízes reais distintas.",
                      0: "Δ = 0: uma raiz real (dupla); o vértice está sobre o eixo x.",
                      -1: "Δ < 0: nenhuma raiz real; a parábola não toca o eixo x."}.get(s, "")
                     or "Sinal de Δ não determinado.")
        elif tid == "polinomial":
            p = sp.Poly(e, X)
            n, lead = p.degree(), p.LC()
            s = _sinal(lead)
            pos, neg = (("+∞", "+∞") if n % 2 == 0 else ("+∞", "−∞")) if s == 1 else \
                       (("−∞", "−∞") if n % 2 == 0 else ("−∞", "+∞"))
            c.append(f"Grau {n}; coeficiente dominante {num(lead)}.")
            c.append(f"Comportamento nas extremidades: f(x) → {pos} quando x → +∞ e f(x) → {neg} quando x → −∞.")
            c.append(f"Definida e contínua em todos os reais; no máximo {n} raízes reais "
                     f"e no máximo {n - 1} extremos locais.")
            c.append("Grau ímpar: a imagem é todo ℝ, logo existe ao menos uma raiz real." if n % 2
                     else "Grau par: a imagem é limitada de um lado (há mínimo ou máximo global).")
        elif tid == "racional":
            n0, d0 = sp.fraction(sp.together(e))
            n2, d2 = sp.fraction(sp.cancel(e))
            c.append(f"Numerador P(x) = {texto(n2)}; denominador Q(x) = {texto(d2)} (forma simplificada).")
            zeros = com_limite_tempo(lambda: sp.solveset(d0, X, sp.Reals), 5)
            if isinstance(zeros, sp.FiniteSet):
                polos, buracos = [], []
                for r in zeros:
                    if d2.subs(X, r) == 0:
                        polos.append(f"x = {num(r)}")
                    else:
                        buracos.append(f"({num(r)}, {num(sp.cancel(e).subs(X, r))})")
                c.append("Assíntotas verticais: " + (", ".join(polos) if polos else "nenhuma") + ".")
                if buracos:
                    c.append("Descontinuidade removível (buraco) em: " + ", ".join(buracos) + ".")
            else:
                c.append("Zeros do denominador não determinados algebricamente.")
            gn, gd = sp.Poly(n2, X).degree(), sp.Poly(d2, X).degree()
            if gd == 0:
                c.append("Depois de simplificar, a expressão coincide com o polinômio "
                         f"{texto(sp.expand(n2 / d2))}, exceto nos pontos em que o denominador original se anula.")
            elif gn < gd:
                c.append("Assíntota horizontal: y = 0 (grau de P menor que o de Q).")
            elif gn == gd:
                c.append(f"Assíntota horizontal: y = {num(sp.Poly(n2, X).LC() / sp.Poly(d2, X).LC())} "
                         "(graus iguais: razão dos coeficientes dominantes).")
            elif gn == gd + 1:
                q, _ = sp.div(sp.Poly(n2, X), sp.Poly(d2, X))
                c.append(f"Assíntota oblíqua: y = {texto(q.as_expr())} (grau de P = grau de Q + 1).")
            else:
                c.append("Sem assíntota horizontal nem oblíqua (grau de P ≥ grau de Q + 2).")
        elif tid == "raiz":
            a, f, d = _nucleo(e)
            g, r = f.base, f.exp
            c.append(f"Expoente fracionário {num(r)}; radicando g(x) = {texto(g)}.")
            cond = com_limite_tempo(lambda: sp.solve_univariate_inequality(
                g >= 0 if r > 0 else g > 0, X, relational=False), 5)
            c.append(f"Condição de existência no conjunto dos reais "
                     f"({'g(x) ≥ 0' if r > 0 else 'g(x) > 0'}): x ∈ {_intervalo_txt(cond)}.")
            if r.q % 2 == 1:
                c.append("Observação: a plataforma usa a raiz principal; para radicando negativo a potência "
                         "não é real, por isso o gráfico existe só onde a condição acima vale.")
            if _linear(g) and _sinal(a) in (1, -1):
                m, n = _linear(g)
                x0 = sp.simplify(-n / m)
                lado = ("[" if r > 0 else "(")
                if r > 0:
                    c.append(f"Ponto inicial: ({num(x0)}, {num(d)}).")
                imagem = (f"{lado}{num(d)}, ∞)" if _sinal(a) == 1 else f"(−∞, {num(d)}{']' if r > 0 else ')'}")
                c.append(f"Imagem: {imagem}.")
        elif tid == "exponencial":
            a, f, d = _nucleo(e)
            base, arg = (sp.E, f.args[0]) if isinstance(f, sp.exp) else (f.base, f.exp)
            m, n = _linear(arg)
            nome_base = "e" if base == sp.E else texto(base)
            sg = _sinal(a) * _sinal(m) * _sinal(sp.log(base))
            c.append(f"Base {nome_base} (positiva e diferente de 1); domínio: todos os reais.")
            c.append("Estritamente crescente." if sg == 1 else "Estritamente decrescente.")
            lado = "−∞" if _sinal(m) * _sinal(sp.log(base)) == 1 else "+∞"
            c.append(f"Assíntota horizontal: y = {num(d)} (quando x → {lado}).")
            c.append(f"Imagem: ({num(d)}, ∞)." if _sinal(a) == 1 else f"Imagem: (−∞, {num(d)}).")
            if d == 0:
                c.append("Nunca se anula: não há raízes reais.")
        elif tid == "logaritmica":
            a, f, d = _nucleo(e)
            m, n = _linear(f.args[0])
            cond = sp.solve_univariate_inequality(f.args[0] > 0, X, relational=False)
            x0 = sp.simplify(-n / m)
            c.append(f"Condição de existência: {texto(f.args[0])} > 0, ou seja, x ∈ {_intervalo_txt(cond)}.")
            c.append(f"Assíntota vertical: x = {num(x0)}.")
            c.append("Imagem: todos os reais.")
            c.append("Estritamente crescente em todo o domínio." if _sinal(a) * _sinal(m) == 1
                     else "Estritamente decrescente em todo o domínio.")
            if d == 0 and n == 0 and m == 1:
                b = sp.simplify(sp.exp(1 / a))
                if b == sp.E:
                    c.append("Logaritmo natural (base e).")
                elif b.is_Rational and b > 0 and b != 1:
                    c.append(f"Logaritmo na base {num(b)}.")
        elif tid == "trigonometrica":
            a, f, d = _nucleo(e)
            m, n = _linear(f.args[0])
            periodo = sp.simplify((sp.pi if f.func == sp.tan else 2 * sp.pi) / abs(m))
            c.append(f"Período: {_pi(texto(periodo))}.")
            if f.func in (sp.sin, sp.cos):
                amp = abs(a)
                c.append(f"Amplitude: {num(amp)}; imagem: [{num(d - amp)}, {num(d + amp)}] (função limitada).")
                c.append("Domínio: todos os reais.")
            else:
                c.append("Imagem: todos os reais; ilimitada.")
                pos = sp.simplify((sp.pi / 2 - n) / m)
                c.append(f"Assíntotas verticais: x = {_pi(texto(pos))} + k·{_pi(texto(periodo))}, k ∈ ℤ "
                         "(o domínio exclui esses pontos).")
            c.append(f"Deslocamento horizontal: {_pi(texto(sp.simplify(-n / m)))}; deslocamento vertical: {num(d)}.")
        elif tid == "constante":
            c.append("Função constante: o gráfico é uma reta horizontal; nem crescente nem decrescente.")
    except Exception:  # noqa: BLE001
        pass
    return [x for x in c if x]


def _pi_k(v):
    return _pi(texto(sp.simplify(v)))


def _crescimento_trig(e):
    """Intervalos de crescimento/decrescimento de a·trig(m·x + c) + d, em cada período (k ∈ ℤ)."""
    a, f, d = _nucleo(e)
    m, c = _linear(f.args[0])
    sm = _sinal(m)
    if sm not in (1, -1):
        return None

    def faixa(lo, hi):
        x1, x2 = (lo - c) / m, (hi - c) / m
        if sm < 0:
            x1, x2 = x2, x1
        return f"({_pi_k(x1)}, {_pi_k(x2)})"

    k, p = K_INT, sp.pi
    if f.func is sp.tan:
        s = _sinal(a * m)
        if s not in (1, -1):
            return None
        todos = ("em cada intervalo do domínio, k ∈ ℤ: x ∈ "
                 + faixa(-p / 2 + k * p, p / 2 + k * p))
        return (todos, "nenhum intervalo") if s == 1 else ("nenhum intervalo", todos)
    if f.func is sp.sin:
        s = _sinal(a * m)
        pos = faixa(-p / 2 + 2 * k * p, p / 2 + 2 * k * p)      # cos > 0
        neg = faixa(p / 2 + 2 * k * p, 3 * p / 2 + 2 * k * p)   # cos < 0
    else:
        s = _sinal(-a * m)
        pos = faixa(2 * k * p, p + 2 * k * p)                   # sen > 0
        neg = faixa(p + 2 * k * p, 2 * p + 2 * k * p)           # sen < 0
    if s not in (1, -1):
        return None
    cresc, decresc = (pos, neg) if s == 1 else (neg, pos)
    return (f"x ∈ {cresc}, k ∈ ℤ", f"x ∈ {decresc}, k ∈ ℤ")


def _conferir_conjunto(d1, conj, sinal):
    """Confere numericamente se o sinal de f′ nos pontos de teste bate com o conjunto encontrado."""
    try:
        f = sp.lambdify(X, d1, modules=["math"])
    except Exception:  # noqa: BLE001
        return True
    for i in range(-40, 41):
        x = i * 0.37 + 0.011
        try:
            if conj.contains(sp.Float(x)) != sp.true:
                continue
            v = complex(f(x))
            if abs(v.imag) > 1e-9 or v.real * sinal <= -1e-9:
                return False
        except Exception:  # noqa: BLE001
            continue
    return True


def crescimento(e, d1, dom, tid):
    """(crescente, decrescente) em texto; None quando não dá para determinar com segurança."""
    if e.has(*PERIODICAS):
        return _crescimento_trig(e) if tid == "trigonometrica" else None
    if tid == "constante":
        return ("nenhum intervalo (função constante)", "nenhum intervalo (função constante)")
    inc = com_limite_tempo(lambda: sp.solve_univariate_inequality(d1 > 0, X, relational=False), 6)
    dec = com_limite_tempo(lambda: sp.solve_univariate_inequality(d1 < 0, X, relational=False), 6)
    if isinstance(dom, sp.Set):
        inc, dec = inc.intersect(dom), dec.intersect(dom)
    if not (isinstance(inc, sp.Set) and isinstance(dec, sp.Set)):
        return None
    if not (_conferir_conjunto(d1, inc, 1) and _conferir_conjunto(d1, dec, -1)):
        return None
    txt = lambda s: "nenhum intervalo" if s == sp.EmptySet else _intervalo_txt(s)  # noqa: E731
    return txt(inc), txt(dec)


def _dominio_confiavel(e, dom):
    """Rejeita o domínio se, em pontos que ele inclui, a função dá valor não real."""
    if not isinstance(dom, sp.Set):
        return False
    try:
        f = sp.lambdify(X, e, modules=["math"])
    except Exception:  # noqa: BLE001
        return True
    for i in range(-60, 61):
        x = i * 0.33 + 0.017
        try:
            if dom.contains(sp.Float(x)) != sp.true:
                continue
            v = complex(f(x))
        except OverflowError:
            continue
        except Exception:  # noqa: BLE001
            return False
        if abs(v.imag) > 1e-9 * max(1.0, abs(v.real)):
            return False
    return True


def _dominio_raiz(e):
    """Domínio real de a·g(x)^r + d com r fracionário: g(x) ≥ 0 (raiz principal), g(x) > 0 se r < 0."""
    _, f, _ = _nucleo(e)
    g, r = f.base, f.exp
    return sp.solve_univariate_inequality(g >= 0 if r > 0 else g > 0, X, relational=False)


def _imagem_do_tipo(tid, e):
    """Imagem decorrente da forma da função (usada quando o SymPy não a devolve com segurança)."""
    try:
        a, f, d = _nucleo(e)
        sa = _sinal(a)
        if tid == "exponencial" and sa in (1, -1):
            return f"({com_aproximacao(d)}, ∞)" if sa == 1 else f"(−∞, {com_aproximacao(d)})"
        if tid == "raiz" and _linear(f.base) and f.exp > 0 and sa in (1, -1):
            return f"[{com_aproximacao(d)}, ∞)" if sa == 1 else f"(−∞, {com_aproximacao(d)}]"
    except Exception:  # noqa: BLE001
        pass
    return None


def _imagem_confiavel(e, imagem):
    """Rejeita a imagem se algum valor realmente calculado de f(x) ficar fora dela."""
    try:
        f = sp.lambdify(X, e, modules=["math"])
    except Exception:  # noqa: BLE001
        return False
    for i in range(-60, 61):
        x = i * 0.33 + 0.017
        try:
            v = complex(f(x))
        except Exception:  # noqa: BLE001
            continue
        if abs(v.imag) > 1e-9 * max(1.0, abs(v.real)) or not math.isfinite(v.real):
            continue
        y = v.real
        if not any(imagem.contains(sp.Float(y + t)) == sp.true for t in (0, 1e-9, -1e-9)):
            return False
    return True


def _marca(marcas, m):
    """Acrescenta uma marca no gráfico, substituindo outra que esteja exatamente no mesmo ponto."""
    marcas[:] = [k for k in marcas
                 if not (abs(k["x"] - m["x"]) < 1e-9 and abs(k["y"] - m["y"]) < 1e-9)]
    marcas.append(m)


@operacao("funcoes")
def calcular_funcoes(d):
    textos = [str(t).strip() for t in d.get("funcoes", []) if str(t).strip()][:4]
    if not textos:
        raise ErroEntrada("Digite pelo menos uma função.")
    x0, x1 = janela(d, -6, 6)
    series, analises, marcas = [], [], []
    for i, t in enumerate(textos):
        e = ler(t)
        nome, cor = f"f{SUB[i]}(x)", CORES[i]
        series.append({"expr": str(e), "cor": cor, "rotulo": f"{nome} = {texto(e)}"[:40]})
        a = {"nome": nome, "expr": texto(e), "cor": cor}
        tid, tnome = classificar(e)
        a["tipo_id"], a["tipo"] = tid, tnome
        raizes = crit = d1 = d2 = dom = None
        pontos, ext_pts = [], []

        v0 = e.subs(X, 0)
        a["f0"] = "indefinida" if indefinido(v0) else com_aproximacao(v0)
        if not indefinido(v0):
            a["interseccao_y"] = f"(0, {com_aproximacao(v0)})"
            pontos.append(f"Interseção com o eixo y: (0, {com_aproximacao(v0)})")
            try:
                _marca(marcas, {"x": 0, "y": float(sp.N(v0)), "cor": cor,
                               "rotulo": f"(0; {numero(v0, 5)})"})
            except Exception:  # noqa: BLE001
                pass
        else:
            a["interseccao_y"] = "não há (a função não está definida em x = 0)"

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
            if not _dominio_confiavel(e, dom):
                dom = com_limite_tempo(lambda: _dominio_raiz(e), 4) if tid == "raiz" else None
            a["dominio"] = (sp.pretty(dom, use_unicode=True) if dom is not None
                            else "não determinado com segurança")
        except Exception:  # noqa: BLE001
            a["dominio"] = "não determinado"

        try:
            raizes = com_limite_tempo(lambda: sp.solveset(e, X, sp.Reals), 5)
            if isinstance(raizes, sp.FiniteSet):
                a["raizes"] = (", ".join(f"x = {com_aproximacao(r)}" for r in raizes)
                               if len(raizes) else "nenhuma raiz real")
                if len(raizes):
                    pontos.append("Interseções com o eixo x: "
                                  + ", ".join(f"({com_aproximacao(r)}, 0)" for r in raizes))
                for r in list(raizes)[:8]:
                    nr = numero(r, 10)
                    if nr is not None:
                        _marca(marcas, {"x": float(nr.replace(",", ".")), "y": 0,
                                       "cor": cor, "rotulo": f"x = {nr}"})
            elif raizes == sp.EmptySet:
                a["raizes"] = "nenhuma raiz real"
            else:
                a["raizes"] = sp.pretty(raizes, use_unicode=True)[:160]
        except Exception:
            a["raizes"] = "não encontrei algebricamente"
        if a["raizes"] == "nenhuma raiz real":
            pontos.append("O gráfico não intercepta o eixo x.")

        try:
            imagem = com_limite_tempo(lambda: function_range(e, X, sp.Reals), 6)
            if _imagem_confiavel(e, imagem):
                a["imagem"] = sp.pretty(imagem, use_unicode=True)
            else:
                a["imagem"] = _imagem_do_tipo(tid, e) or "não determinada com segurança"
        except Exception:
            a["imagem"] = _imagem_do_tipo(tid, e) or "não determinada simbolicamente"

        try:
            d1 = com_limite_tempo(lambda: sp.diff(e, X), 5)
            d2 = com_limite_tempo(lambda: sp.diff(d1, X), 5)
            crit = com_limite_tempo(lambda: sp.solveset(d1, X, domain=sp.Reals), 5)
            a["derivada"] = texto(d1)
            a["segunda_derivada"] = texto(d2)
            a["pontos_criticos"] = sp.pretty(crit, use_unicode=True)
            extremos = []
            if isinstance(crit, sp.FiniteSet):
                for r in list(crit)[:20]:
                    y = e.subs(X, r)
                    teste = d2.subs(X, r)
                    if teste.is_positive:
                        tipo_ext = "mínimo local"
                    elif teste.is_negative:
                        tipo_ext = "máximo local"
                    else:
                        tipo_ext = "teste inconclusivo"
                    extremos.append(f"x={texto(r)}, f(x)={texto(y)}: {tipo_ext}")
                    if tipo_ext != "teste inconclusivo" and not indefinido(y):
                        ext_pts.append((r, y, tipo_ext))
            a["extremos_locais"] = extremos or ["não classificados simbolicamente"]
        except Exception:
            a["derivada"] = a["segunda_derivada"] = "não determinada"
            a["pontos_criticos"] = a["extremos_locais"] = "não determinados"

        for r, y, tipo_ext in ext_pts[:8]:
            pontos.append(f"{tipo_ext.capitalize()} em ({com_aproximacao(r)}, {com_aproximacao(y)})")
            try:
                _marca(marcas, {"x": float(sp.N(r)), "y": float(sp.N(y)), "cor": cor,
                               "rotulo": tipo_ext.split()[0]})
            except Exception:  # noqa: BLE001
                pass

        try:
            conc = com_limite_tempo(
                lambda: sp.solve_univariate_inequality(d2 > 0, X, relational=False), 5)
            conv = com_limite_tempo(
                lambda: sp.solve_univariate_inequality(d2 < 0, X, relational=False), 5)
            inflexoes = com_limite_tempo(
                lambda: sp.solveset(d2, X, domain=sp.Reals), 5)
            a["candidatos_inflexao"] = sp.pretty(inflexoes, use_unicode=True)
            a["concavidade_para_cima"] = sp.pretty(conc, use_unicode=True)
            a["concavidade_para_baixo"] = sp.pretty(conv, use_unicode=True)
            if isinstance(inflexoes, sp.FiniteSet):
                for r in list(inflexoes)[:8]:
                    y = e.subs(X, r)
                    if indefinido(y):
                        continue
                    h = 1e-4
                    s1 = _sinal(d2.subs(X, r - h))
                    s2 = _sinal(d2.subs(X, r + h))
                    if s1 and s2 and s1 != s2:
                        pontos.append(f"Ponto de inflexão em ({com_aproximacao(r)}, {com_aproximacao(y)})")
                        _marca(marcas, {"x": float(sp.N(r)), "y": float(sp.N(y)), "cor": cor,
                                       "rotulo": "inflexão"})
        except Exception:
            a["concavidade_para_cima"] = a["concavidade_para_baixo"] = "não determinada"
            a["candidatos_inflexao"] = "não determinados"

        try:
            if d1 is None:
                raise ValueError
            cr = crescimento(e, d1, dom, tid)
            if cr:
                a["crescimento"], a["decrescimento"] = cr
            else:
                a["crescimento"] = a["decrescimento"] = "não determinado com segurança"
        except Exception:  # noqa: BLE001
            a["crescimento"] = a["decrescimento"] = "não determinado"

        try:
            sing = com_limite_tempo(lambda: sp.singularities(e, X), 5)
            a["singularidades"] = sp.pretty(sing, use_unicode=True)
            assintotas = []
            if isinstance(sing, sp.FiniteSet):
                for q in list(sing)[:12]:
                    if q.is_real:
                        lim_esq = sp.limit(e, X, q, dir="-")
                        lim_dir = sp.limit(e, X, q, dir="+")
                        if lim_esq in (sp.oo, -sp.oo) or lim_dir in (sp.oo, -sp.oo):
                            assintotas.append(f"x = {texto(q)}")
            for direcao in (sp.oo, -sp.oo):
                lim = sp.limit(e, X, direcao)
                if lim.is_finite:
                    assintotas.append(f"y = {texto(lim)}")
                m = sp.limit(e / X, X, direcao)
                if m.is_finite and m != 0:
                    b0 = sp.limit(e - m * X, X, direcao)
                    if b0.is_finite:
                        assintotas.append(f"y = {texto(m)}·x + {texto(b0)}")
            a["assintotas"] = sorted(set(assintotas)) or ["não identificadas"]
        except Exception:
            a["assintotas"] = "não determinadas"

        a["caracteristicas"] = caracteristicas(tid, e)
        a["pontos_importantes"] = pontos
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



# ====================================================================== LIMITES
def _eh_complexo(v):
    return v is not None and (v.has(sp.I) or (v.is_finite and v.is_real is False))


def _real_perto(e, p, lado):
    """False se f não assume valores reais ao lado de p (ex.: sqrt(x) à esquerda de 0)."""
    achou = False
    for h in (sp.Rational(1, 10**4), sp.Rational(1, 10**6), sp.Rational(1, 10**8)):
        try:
            v = verificacao._numero_real(e.subs(X, p + lado * h), 30)
        except Exception:  # noqa: BLE001
            v = None
        if v is not None or e.subs(X, p + lado * h) in (sp.oo, -sp.oo):
            achou = True
            break
    return achou


def _classificar_lado(v):
    """Rótulo matemático de um limite lateral/no infinito."""
    if v is None:
        return "indeterminado"
    if isinstance(v, sp.Limit):
        return "indeterminado"
    if v.has(sp.AccumBounds):
        return "oscila"
    if _eh_complexo(v):
        return "fora_do_dominio"
    if v == sp.oo:
        return "mais_infinito"
    if v == -sp.oo:
        return "menos_infinito"
    if v.has(sp.nan, sp.zoo):
        return "indeterminado"
    return "finito"


def _conferir_limite_numerico(e, p, L):
    """Avalia f perto de p (50 dígitos) e compara com o limite finito L. 'concorda'|'discorda'|None."""
    try:
        alvo = verificacao._numero_real(L, 30)
        if alvo is None:
            return None
        ok = 0
        for h in (sp.Rational(1, 10**6), sp.Rational(1, 10**8)):
            for lado in (-1, 1):
                v = verificacao._numero_real(e.subs(X, p + lado * h), 40)
                if v is None:
                    continue
                if abs(v - alvo) > sp.Rational(1, 10**3) * (1 + abs(alvo)):
                    return "discorda"
                ok += 1
        return "concorda" if ok >= 2 else None
    except Exception:  # noqa: BLE001
        return None


def _resolucao_limite(e, p, direcao, esq, dr, L, tipo, infinito, numerico):
    pt = r"\infty" if p == sp.oo else r"-\infty" if p == -sp.oo else tex(p)
    sufixo = "" if infinito else {"esquerda": "^{-}", "direita": "^{+}"}.get(direcao, "")
    alvo = rf"\lim_{{x \to {pt}{sufixo}}}"
    etapas = [etapa(1, "Expressão original", "Limite a calcular.", [bloco(rf"{alvo} {par(e)}")])]
    # técnica: forma obtida por substituição direta
    forma, aplic, desenv = "", [], []
    if infinito:
        forma = "Como x tende ao infinito, analisa-se o comportamento dominante da função (termos de maior crescimento)."
    else:
        num, den = sp.fraction(sp.together(e))
        try:
            nv, dv, ev = num.subs(X, p), den.subs(X, p), e.subs(X, p)
        except Exception:  # noqa: BLE001
            nv = dv = ev = sp.nan
        if nv == 0 and dv == 0:
            forma = "Substituindo x = a, o numerador e o denominador se anulam: forma indeterminada 0/0. É preciso simplificar a expressão."
            try:
                c = sp.cancel(sp.together(e))
                if c != e and not c.subs(X, p).has(sp.zoo, sp.nan) and \
                        verificacao.estado_de_zero(e - c, ref=e)["estado"] == verificacao.VERIFICADO:
                    aplic.append(bloco(rf"f(x) = {tex(e)} = {tex(c)}"))
                    forma += " Cancelando o fator comum (válido para x ≠ a):"
                    desenv.append(bloco(rf"{alvo} {par(e)} = {alvo} {par(c)} = {tex(c.subs(X, p))}"))
            except Exception:  # noqa: BLE001
                pass
        elif dv == 0 and nv != 0 and not sp.simplify(nv).has(sp.nan):
            forma = "Substituindo x = a, o denominador se anula e o numerador não: a função cresce sem limite em módulo; o sinal de cada lado decide."
        elif not ev.has(sp.zoo, sp.nan, sp.oo, -sp.oo) and ev.is_number:
            forma = ("A substituição direta dá um valor finito; ela só vale se a função for contínua em a, "
                     "por isso o resultado abaixo vem do cálculo dos limites laterais.")
            aplic.append(bloco(rf"f({pt}) = {tex(ev)}"))
        else:
            forma = "A substituição direta não decide o limite; usa-se o mecanismo simbólico (limites laterais)."
    etapas.append(etapa(2, "Regra utilizada", forma))
    etapas.append(etapa(3, "Aplicação", "Resultado da tentativa de substituição direta." if aplic else "—", aplic))
    linhas = list(desenv)
    if not infinito:
        linhas.append(bloco(rf"\lim_{{x \to {pt}^{{-}}}} f(x) = {tex(esq)} \qquad \lim_{{x \to {pt}^{{+}}}} f(x) = {tex(dr)}"))
    etapas.append(etapa(4, "Desenvolvimento", "Limites laterais calculados pelo mecanismo simbólico." if not infinito
                        else "Limite no infinito calculado pelo mecanismo simbólico.", linhas or [bloco(rf"{alvo} f(x) = {tex(L) if L is not None else '?'}")]))
    veredito = {
        "finito": "O limite é um número real.", "mais_infinito": "O limite é +∞.", "menos_infinito": "O limite é −∞.",
        "laterais_diferentes": "Os limites laterais são diferentes: o limite não existe.",
        "oscila": "A função oscila: o limite não existe.", "indeterminado": "Resultado não determinado.",
        "fora_do_dominio": "A função não é real em um dos lados.",
    }[tipo]
    etapas.append(etapa(5, "Simplificação", veredito, []))
    final = tex(L) if L is not None and tipo in ("finito", "mais_infinito", "menos_infinito") else r"\text{não existe / não determinado}"
    extra = " Conferência numérica perto de a: concorda." if numerico == "concorda" else (
        " A conferência numérica perto de a discorda do resultado simbólico." if numerico == "discorda" else "")
    etapas.append(etapa(6, "Resultado final", veredito + extra, [bloco(rf"{alvo} f(x) = {final}")]))
    return etapas


@operacao("limites")
def calcular_limites(d):
    e = ler(d.get("expr"))
    p = ler_numero(d.get("ponto", "0"))
    direcao = d.get("direcao", "ambos")
    if direcao not in ("ambos", "esquerda", "direita"):
        raise ErroEntrada("Direção inválida: use ambos, esquerda ou direita.")
    infinito = p in (sp.oo, -sp.oo)
    esq = dr = L = None
    if infinito:
        L = com_limite_tempo(lambda: sp.limit(e, X, p), 15)
        tipo = _classificar_lado(L)
    else:
        esq = com_limite_tempo(lambda: sp.limit(e, X, p, "-"), 15)
        dr = com_limite_tempo(lambda: sp.limit(e, X, p, "+"), 15)
        ce, cd = _classificar_lado(esq), _classificar_lado(dr)
        if not _real_perto(e, p, -1):
            ce = "fora_do_dominio"
        if not _real_perto(e, p, 1):
            cd = "fora_do_dominio"
        if direcao == "esquerda":
            L, tipo = (None, ce) if ce == "fora_do_dominio" else (esq, ce)
        elif direcao == "direita":
            L, tipo = (None, cd) if cd == "fora_do_dominio" else (dr, cd)
        elif "indeterminado" in (ce, cd):
            L, tipo = None, "indeterminado"
        elif "oscila" in (ce, cd):
            L, tipo = None, "oscila"
        elif "fora_do_dominio" in (ce, cd):
            L, tipo = None, "fora_do_dominio"
        elif ce == cd and ce == "finito":
            iguais = sp.simplify(esq - dr) == 0
            L, tipo = (esq, "finito") if iguais else (None, "laterais_diferentes")
        elif ce == cd:
            L, tipo = esq, ce
        else:
            L, tipo = None, "laterais_diferentes"

    pt = "∞" if p == sp.oo else "−∞" if p == -sp.oo else texto(p)
    sufixo = {"esquerda": "⁻", "direita": "⁺"}.get(direcao, "") if not infinito else ""
    desc = lambda v: "indeterminado" if v is None else ("não existe (oscila)" if v.has(sp.AccumBounds) else descrever(v))  # noqa: E731
    if tipo == "finito":
        valor, valor_b = descrever(L), bonito(L)
        veredito = f"O limite existe e vale {valor}."
    elif tipo in ("mais_infinito", "menos_infinito"):
        valor, valor_b = descrever(L), descrever(L)
        veredito = ("O limite é infinito: a função cresce sem parar "
                    f"({'para cima' if L == sp.oo else 'para baixo'}).")
    elif tipo == "laterais_diferentes":
        valor = valor_b = "não existe"
        veredito = (f"Os limites laterais são diferentes (pela esquerda: {desc(esq)}; pela direita: {desc(dr)}), "
                    "então o limite bilateral não existe.")
    elif tipo == "oscila":
        valor = valor_b = "não existe"
        veredito = "O limite não existe: a função oscila sem se aproximar de um valor."
    elif tipo == "fora_do_dominio":
        valor = valor_b = "não existe"
        if infinito or esq is None:
            veredito = "A função não assume valores reais nessa região."
        elif direcao == "esquerda":
            veredito = "A função não assume valores reais à esquerda de a: não há limite lateral esquerdo."
        elif direcao == "direita":
            veredito = "A função não assume valores reais à direita de a: não há limite lateral direito."
        else:
            existe_dr = _classificar_lado(dr) != "fora_do_dominio" and _real_perto(e, p, 1)
            outro, rot = (dr, "direita") if existe_dr else (esq, "esquerda")
            veredito = ("A função não assume valores reais em um dos lados de a, então o limite bilateral não existe; "
                        f"só existe o limite lateral pela {rot}, que vale {desc(outro)}.")
    else:
        valor = valor_b = "não determinado"
        veredito = ("O mecanismo simbólico não conseguiu determinar este limite. "
                    "Isso não prova que ele não exista.")
    titulo = f"lim x→{pt}{sufixo}"
    existe = tipo in ("finito", "mais_infinito", "menos_infinito")

    marcas, verticais, horizontais = [], [], []
    if infinito:
        x0, x1 = (-2, 20) if p == sp.oo else (-20, 2)
        if tipo == "finito":
            horizontais.append(float(sp.N(L)))
    else:
        pf = float(sp.N(p))
        x0, x1 = pf - 4, pf + 4
        for lado in (esq, dr):
            if lado is not None and _classificar_lado(lado) == "finito":
                y = float(sp.N(lado))
                if not any(abs(m["y"] - y) < 1e-9 for m in marcas):
                    marcas.append({"x": pf, "y": y, "aberto": True, "cor": "#7B3FC4",
                                   "rotulo": f"y = {numero(lado)}"})
        if any(v is not None and v in (sp.oo, -sp.oo) for v in (esq, dr)):
            verticais.append(pf)
    numerico = _conferir_limite_numerico(e, p, L) if (tipo == "finito" and not infinito) else None
    series = [{"expr": str(e), "cor": "#1F4FD8", "rotulo": f"f(x) = {texto(e)}"[:40]}]
    return {
        "titulo": titulo, "valor": valor, "valor_bonito": valor_b, "veredito": veredito,
        "tipo_resultado": tipo, "existe": existe,
        "latex": tex(L) if existe else None,
        "esquerda": None if infinito or esq is None else desc(esq),
        "direita": None if infinito or dr is None else desc(dr),
        "resolucao": _resolucao_limite(e, p, direcao, esq, dr, L, tipo, infinito, numerico),
        "tabela": tabela_aproximacao(e, p, infinito),
        "grafico": {"series": series, "x0": x0, "x1": x1, "marcas": marcas,
                    "verticais": verticais, "horizontais": horizontais},
    }


# ====================================================================== DERIVADAS
def rotulo_derivada(k):
    return "f" + {1: "′", 2: "″", 3: "‴"}.get(k, f"⁽{k}⁾") + "(x)"


def validar_ordem(valor):
    """Ordem inteira de 1 a 5. Nunca converte silenciosamente um valor inválido."""
    if valor is None:
        return 1
    if isinstance(valor, bool):
        raise ErroEntrada("A ordem da derivada precisa ser um número inteiro de 1 a 5.")
    if isinstance(valor, float):
        if not valor.is_integer():
            raise ErroEntrada(f"A ordem da derivada precisa ser um número inteiro de 1 a 5 (recebido: {valor}).")
        valor = int(valor)
    if isinstance(valor, str):
        t = valor.strip()
        if not re.fullmatch(r"[+-]?\d+", t):
            raise ErroEntrada(f"A ordem da derivada precisa ser um número inteiro de 1 a 5 (recebido: “{t}”).")
        valor = int(t)
    if not isinstance(valor, int):
        raise ErroEntrada("A ordem da derivada precisa ser um número inteiro de 1 a 5.")
    if not 1 <= valor <= 5:
        raise ErroEntrada(f"A ordem da derivada precisa estar entre 1 e 5 (recebido: {valor}).")
    return valor


def _definida_real(v):
    return v is not None and not v.has(sp.zoo, sp.nan, sp.oo, -sp.oo, sp.I) and v.is_number and v.is_real is not False


def _valor_em(expr, a, derivada_de=None):
    """Valor de expr em x = a, ou None se indefinido. Para |x|, sign e afins confere os limites laterais."""
    try:
        v = expr.subs(X, a)
    except Exception:  # noqa: BLE001
        return None
    precisa_lateral = (not _definida_real(v)) or (derivada_de is not None and derivada_de.has(sp.Abs, sp.sign))
    if not precisa_lateral:
        return v
    try:
        le = com_limite_tempo(lambda: sp.limit(expr, X, a, "-"), 8)
        ld = com_limite_tempo(lambda: sp.limit(expr, X, a, "+"), 8)
    except Exception:  # noqa: BLE001
        return None
    if _definida_real(le) and _definida_real(ld) and sp.simplify(le - ld) == 0:
        return le
    return None


def _status_critico(sg_esq, sg_dir):
    if sg_esq is None or sg_dir is None or 0 in (sg_esq, sg_dir):
        return "inconclusivo", "não foi possível decidir o sinal de f′ ao redor do ponto"
    if sg_esq < 0 < sg_dir:
        return "mínimo local", "f′ muda de negativa para positiva"
    if sg_esq > 0 > sg_dir:
        return "máximo local", "f′ muda de positiva para negativa"
    return "não é extremo", "f′ não muda de sinal (f continua crescendo ou decrescendo)"


def pontos_criticos(e, d1):
    """Pontos críticos: f′ = 0 ou f′ inexistente com f definida. Classificação só quando há evidência."""
    notas, d2 = [], sp.diff(d1, X)
    zeros = set()
    try:
        num_d1 = sp.fraction(sp.together(d1))[0]
        if not num_d1.has(X) and num_d1 != 0:
            S = sp.FiniteSet()  # numerador constante e não nulo: f′ nunca se anula
        else:
            S = com_limite_tempo(lambda: sp.solveset(d1, X, sp.Reals), 8)
        if S.is_empty:
            S = sp.FiniteSet()
        elif not isinstance(S, sp.FiniteSet) and any(isinstance(n_, sp.ImageSet) for n_ in sp.preorder_traversal(S)):
            S = com_limite_tempo(lambda: sp.solveset(d1, X, sp.Interval(-10, 10)), 8)
            notas.append("A equação f′(x) = 0 tem infinitas soluções; listadas apenas as do intervalo [−10, 10].")
        if isinstance(S, sp.FiniteSet):
            zeros = {r for r in S if r.is_real and numero(r) is not None}
        else:
            notas.append("Não foi possível resolver f′(x) = 0 de forma exata.")
    except Exception:  # noqa: BLE001
        notas.append("Não foi possível resolver f′(x) = 0 de forma exata.")
    nao_dif = set()
    try:
        for s_ in sp.singularities(d1, X):
            if s_.is_real and numero(s_) is not None:
                nao_dif.add(s_)
    except Exception:  # noqa: BLE001
        pass
    if e.has(sp.Abs, sp.sign):
        try:
            for no in sp.preorder_traversal(e):
                if isinstance(no, (sp.Abs, sp.sign)):
                    for r in sp.solveset(no.args[0], X, sp.Reals):
                        nao_dif.add(r)
        except Exception:  # noqa: BLE001
            pass
    candidatos = sorted(zeros | nao_dif, key=lambda q: float(sp.N(q)))
    candidatos = [r for r in candidatos if len(candidatos) <= 12]
    if not candidatos and (zeros or nao_dif):
        notas.append("Há pontos críticos demais para listar.")
    saida, marcas = [], []
    for i, r in enumerate(candidatos):
        y = e.subs(X, r)
        if not _definida_real(y):
            continue  # f não existe aí: não é ponto crítico (é ponto fora do domínio)
        existe_derivada = r in zeros and _valor_em(d1, r, derivada_de=e) is not None
        if existe_derivada:
            s2 = _sinal(d2.subs(X, r))
            if s2 is not None and s2 != 0:
                tipo = "mínimo local" if s2 > 0 else "máximo local"
                motivo = "f′(x) = 0 e f″(x) " + ("> 0" if s2 > 0 else "< 0") + " (teste da segunda derivada)"
            else:
                tipo = None
        else:
            tipo = None
        if tipo is None:
            pr = float(sp.N(r))
            viz_e = float(sp.N(candidatos[i - 1])) if i > 0 else pr - 2
            viz_d = float(sp.N(candidatos[i + 1])) if i + 1 < len(candidatos) else pr + 2
            h = max(min(pr - viz_e, viz_d - pr, 2.0) / 2, 1e-4)
            ptos = [sp.Rational(pr - h).limit_denominator(10**6), sp.Rational(pr + h).limit_denominator(10**6)]
            no_dominio = [_definida_real(e.subs(X, q)) for q in ptos]
            sg = [_sinal(d1.subs(X, q)) if ok_ else None for q, ok_ in zip(ptos, no_dominio)]
            tipo, motivo = _status_critico(*sg)
            if not all(no_dominio):
                tipo = "inconclusivo"
                motivo = ("o ponto está na fronteira do domínio de f (f não é real de um dos lados); "
                          "não há extremo local no sentido usual")
            if not all(no_dominio):
                pass
            elif not existe_derivada:
                motivo = "f′ não existe em x; pelo sinal de f′ ao redor: " + motivo
            else:
                motivo = "f′(x) = 0 e o teste da 2ª derivada é inconclusivo; pelo sinal de f′ ao redor: " + motivo
        saida.append({"x": com_aproximacao(r), "y": com_aproximacao(y), "tipo": tipo, "motivo": motivo,
                      "derivada_existe": bool(existe_derivada)})
        marcas.append({"x": float(sp.N(r)), "y": float(sp.N(y)), "cor": "#B7791F",
                       "rotulo": tipo.split()[0] if tipo in ("mínimo local", "máximo local") else ""})
    return saida, marcas, notas


def _tangente(e, d1, a):
    fa = _valor_em(e, a)
    if fa is None or not _definida_real(fa):
        raise ErroEntrada(f"A função não está definida (como número real) em x = {texto(a)}.")
    dfa = _valor_em(d1, a, derivada_de=e)
    if dfa is None or not _definida_real(dfa):
        raise ErroEntrada(f"A função está definida em x = {texto(a)}, mas a derivada não existe nesse ponto "
                          "(por exemplo, bico, tangente vertical ou descontinuidade).")
    return fa, dfa


@operacao("derivadas")
def calcular_derivadas(d):
    e = ler_primitiva(d.get("expr"))[0] if isinstance(d.get("expr"), str) else ler(d.get("expr"))
    n = validar_ordem(d.get("ordem", 1))
    ponto = str(d.get("ponto") if d.get("ponto") is not None else "").strip()
    a = ler_numero(ponto) if ponto else None
    if a is not None and a in (sp.oo, -sp.oo):
        raise ErroEntrada("Escolha um ponto finito para a derivada.")

    resolucoes, atual = [], e
    for k in range(1, n + 1):
        r = com_limite_tempo(lambda a_=atual, k_=k: resolver_derivada(a_, k_), 20)
        resolucoes.append(r)
        atual = r["resultado"]
    derivs = [r["resultado"] for r in resolucoes]
    ordens = [{"rotulo": rotulo_derivada(r["ordem"]), "texto": texto(r["resultado"]),
               "bonito": bonito(r["resultado"]), "latex": formatar(alinhado(r["rotulo"], r["resultado"])),
               "regra": r["regra"], "estado": r["estado"], "etapas": r["etapas"]} for r in resolucoes]
    d1 = derivs[0]
    enesima = derivs[-1]

    series = [{"expr": str(e), "cor": "#1F4FD8", "rotulo": f"f(x) = {texto(e)}"[:40]}]
    series.append({"expr": str(enesima), "cor": "#0E9384",
                   "rotulo": f"{rotulo_derivada(n)} = {texto(enesima)}"[:40]})
    marcas, ponto_info = [], None
    if a is not None:
        fa, dfa = _tangente(e, d1, a)
        reta = sp.expand(fa + dfa * (X - a))
        en_a = None
        if n > 1:
            vn = _valor_em(enesima, a)
            en_a = com_aproximacao(vn) if vn is not None and _definida_real(vn) else "indefinida"
        ponto_info = {
            "a": texto(a), "fa": com_aproximacao(fa), "dfa": com_aproximacao(dfa),
            "enesima": en_a, "rotulo_n": rotulo_derivada(n), "tangente": texto(reta),
            "tangente_latex": rf"y = {tex(reta)}",
            "nota_tangente": ("A reta tangente é sempre calculada com a 1ª derivada de f, "
                              "mesmo quando a ordem pedida é maior."),
        }
        series.append({"expr": str(reta), "cor": "#D9482B", "tracejado": True,
                       "rotulo": f"tangente: y = {texto(reta)}"[:40]})
        marcas.append({"x": float(sp.N(a)), "y": float(sp.N(fa)), "cor": "#D9482B",
                       "rotulo": f"({numero(a, 5)}; {numero(fa, 5)})"})

    criticos, notas_crit = [], []
    try:
        criticos, marcas_c, notas_crit = com_limite_tempo(lambda: pontos_criticos(e, d1), 20)
        marcas.extend(marcas_c)
    except TimeoutCalculo:
        notas_crit.append("A busca por pontos críticos excedeu o tempo e foi omitida.")

    x0, x1 = ((float(sp.N(a)) - 4, float(sp.N(a)) + 4) if a is not None else (-6, 6))
    return {"ordens": ordens, "ordem": n, "ponto": ponto_info, "criticos": criticos,
            "notas_criticos": notas_crit, "entrada": {"texto": texto(e), "latex": tex(e)},
            "grafico": {"series": series, "x0": x0, "x1": x1, "marcas": marcas}}


# ====================================================================== INTEGRAIS
def _sem_primitiva(e):
    """Mensagem correta: 'não achei' (não prova nada) ou 'comprovadamente não elementar' (Risch)."""
    try:
        r = com_limite_tempo(lambda: sp.integrate(e, X, risch=True), 10)
        if any(type(no).__name__ == "NonElementaryIntegral" for no in sp.preorder_traversal(r)):
            return ("Esta integral é comprovadamente não elementar (algoritmo de Risch): não existe primitiva "
                    "escrita com funções elementares.")
    except Exception:  # noqa: BLE001
        pass
    return ("O mecanismo não encontrou uma primitiva em forma fechada para esta função. "
            "Isso não prova que ela não exista.")


def _primitiva(e, limite=20):
    """Primitiva (verificada) pelo mecanismo geral, com a forma mais enxuta entre as candidatas.

    Devolve (F, verificacao, passos) ou levanta ErroCalculo se não houver primitiva fechada.
    """
    F = com_limite_tempo(lambda: sp.integrate(e, X), limite)
    if F.has(sp.Integral):
        raise ErroCalculo(_sem_primitiva(e))
    candidatas = [F]
    try:
        Fm = com_limite_tempo(lambda: sp.integrals.manualintegrate.manualintegrate(e, X), 6)
        if isinstance(Fm, sp.Expr) and not Fm.has(sp.Integral) and Fm != F:
            candidatas.append(Fm)
    except Exception:  # noqa: BLE001
        pass
    candidatas.sort(key=lambda c: (sp.count_ops(c), len(str(c))))
    escolhida, verif = None, None
    for c in candidatas:
        v = com_limite_tempo(lambda c_=c: verificacao.verificar_primitiva(c_, e), 15)
        if escolhida is None or (v["estado"] == verificacao.VERIFICADO and verif["estado"] != verificacao.VERIFICADO):
            escolhida, verif = c, v
        if v["estado"] == verificacao.VERIFICADO:
            escolhida, verif = c, v
            break
    passos = None
    if verif["estado"] == verificacao.VERIFICADO and not funcoes_especiais(escolhida):
        passos = com_limite_tempo(lambda: passos_da_integral(e), 10)
    return escolhida, verif, passos


def _erro_verificacao(v):
    return {"estado": v["estado"], "detalhe": v["detalhe"], "metodo": v.get("metodo"),
            "contraexemplo": v.get("contraexemplo")}


def _integral_indefinida(e, serie_f):
    F, verif, passos = _primitiva(e)
    esp = funcoes_especiais(F)
    avisos = []
    if esp:
        avisos.append("O resultado usa funções especiais (" + ", ".join(esp) + "). Isso é legítimo: a primitiva "
                      "não é elementar, mas pode ser escrita com essas funções.")
    if F.has(sp.log):
        avisos.append("Onde o argumento de um logaritmo for negativo, vale ln|…| no lugar de ln(…).")
    if verif["estado"] == verificacao.INCONCLUSIVO and esp:
        avisos.append("A equivalência não pôde ser certificada simbolicamente; veja a nota de verificação.")
    C = sp.Symbol("C")
    try:
        bonito_F = bonito(sp.Add(F, C, evaluate=False))
    except Exception:  # noqa: BLE001
        bonito_F = bonito(F) + " + C"
    estado = verif["estado"]
    return {
        "tipo": "indefinida", "titulo": "∫ f(x) dx",
        "valor": texto(F) + " + C", "valor_bonito": bonito_F,
        "latex": formatar(alinhado(r"\int f(x)\,dx", F, sufixo=" + C")),
        "constante": "C",
        "verificada": True if estado == "verificado" else (False if estado == "falhou" else None),
        "verificacao": _erro_verificacao(verif),
        "funcoes_especiais": esp, "avisos": avisos,
        "entrada": {"texto": texto(e), "latex": tex(e)},
        "resolucao": resolucao_indefinida(e, F, verif, passos),
        "grafico": {"series": [serie_f, {"expr": str(F), "cor": "#0E9384", "rotulo": "F(x), com C = 0"}],
                    "x0": -6, "x1": 6},
    }, F, verif


def _pontos_descontinuos(e, lo, hi):
    """Pontos de [lo, hi] onde f não é contínua (None se não for possível decidir)."""
    try:
        dom = com_limite_tempo(lambda: continuous_domain(e, X, sp.Interval(lo, hi)), 8)
        resto = sp.Interval(lo, hi) - dom
        if resto.is_empty:
            return []
        if isinstance(resto, sp.FiniteSet):
            return sorted(resto, key=lambda q: float(sp.N(q)))
    except Exception:  # noqa: BLE001
        pass
    return None


def _valor_extremo(F, p, lado, singular):
    """F no extremo p (por limite se p é infinito ou singular). Devolve (valor, descrição_do_problema)."""
    if p in (sp.oo, -sp.oo) or singular:
        v = com_limite_tempo(lambda: sp.limit(F, X, p, lado), 10)
    else:
        v = F.subs(X, p)
    if isinstance(v, sp.Limit) or v.has(sp.AccumBounds, sp.nan, sp.zoo):
        return None, f"o limite de F em x = {texto(p)} não existe"
    if v in (sp.oo, -sp.oo):
        return None, f"F tende a {'+∞' if v == sp.oo else '−∞'} em x = {texto(p)}"
    return v, None


def _conferir_integral_numerica(e, a, b, valor, pontos=()):
    """Integração numérica independente (mpmath.quad). 'concorda' | 'discorda' | 'indisponivel'."""
    try:
        import mpmath
        mpmath.mp.dps = 25
        fn = sp.lambdify(X, e, modules="mpmath")
        limites = [a] + [q for q in pontos if a < q < b] + [b]
        conv = lambda q: mpmath.inf if q == sp.oo else (-mpmath.inf if q == -sp.oo else mpmath.mpf(str(sp.N(q, 25))))  # noqa: E731
        total = mpmath.mpf(0)
        for lo, hi in zip(limites, limites[1:]):
            total += mpmath.quad(fn, [conv(lo), conv(hi)])
        alvo = complex(sp.N(valor, 20))
        if abs(alvo.imag) > 1e-12 or isinstance(total, mpmath.mpc):
            return "indisponivel"
        if abs(float(total) - alvo.real) <= 1e-6 * (1 + abs(alvo.real)):
            return "concorda"
        return "discorda"
    except Exception:  # noqa: BLE001
        return "indisponivel"


def _integral_definida(e, serie_f, d):
    a = ler_numero(d.get("a", "0"))
    b = ler_numero(d.get("b", "1"))
    avisos = []
    if a == b:
        v, via, verif_F, F = sp.Integer(0), "limites iguais", None, None
        diverge = False
    else:
        invertida = bool(sp.N(a) > sp.N(b))
        lo, hi = (b, a) if invertida else (a, b)
        if invertida:
            avisos.append("Os limites estão invertidos (a > b): a integral é o oposto da integral de b até a.")
        finitos = lo.is_finite and hi.is_finite
        singulares = _pontos_descontinuos(e, lo, hi) if finitos else []
        F = verif_F = None
        try:
            F, verif_F, _ = _primitiva(e, 12)
        except ErroCalculo:
            F = None
        v, via, diverge = None, "", False
        if F is not None and singulares is not None and verif_F["estado"] == verificacao.VERIFICADO:
            pts = [lo] + [q for q in singulares if lo < q < hi] + [hi]
            total, problema = sp.Integer(0), None
            for p0, p1 in zip(pts, pts[1:]):
                v0, pr0 = _valor_extremo(F, p0, "+", p0 in singulares or p0 in (sp.oo, -sp.oo))
                v1, pr1 = _valor_extremo(F, p1, "-", p1 in singulares or p1 in (sp.oo, -sp.oo))
                if v0 is None or v1 is None:
                    problema = pr0 or pr1
                    break
                total += v1 - v0
            if problema:
                diverge = True
                avisos.append("Integral imprópria divergente: " + problema + ".")
            else:
                v = sp.simplify(total)
                via = "Teorema Fundamental do Cálculo" if not (singulares or not finitos) else \
                    "Teorema Fundamental do Cálculo com limites (integral imprópria)"
                if singulares or not finitos:
                    avisos.append("Integral imprópria: calculada por limites de F nos extremos problemáticos.")
            if invertida and v is not None:
                v = -v
        if v is None and not diverge:
            v = com_limite_tempo(lambda: sp.integrate(e, (X, a, b)), 20)
            via = "mecanismo simbólico geral (integral definida direta)"
            if v.has(sp.Integral):
                raise ErroCalculo("Não foi possível calcular esta integral definida de forma exata.")
            if isinstance(v, sp.Piecewise) or v.has(sp.nan, sp.zoo):
                raise ErroCalculo("A integral não tem valor finito bem definido (divergência ou condições de convergência).")
            diverge = v in (sp.oo, -sp.oo)
    if diverge and v is None:
        v = None
    if v is not None and v in (sp.oo, -sp.oo):
        diverge = True

    primitiva, numerico = None, "indisponivel"
    if not diverge:
        if F is not None and a.is_finite and b.is_finite:
            primitiva = {"F": texto(F), "F_latex": tex(F), "conta": f"F({texto(b)}) − F({texto(a)})"}
        pts_num = _pontos_descontinuos(e, *sorted((a, b), key=lambda q: float(sp.N(q)))) if a.is_finite and b.is_finite and a != b else []
        numerico = "indisponivel" if a == b else _conferir_integral_numerica(
            e, *sorted((a, b), key=lambda q: float(sp.N(q))), v if a < b or a == b else -v, pts_num or ())
        if a != b and a > b:
            numerico = _conferir_integral_numerica(
                e, *sorted((a, b), key=lambda q: float(sp.N(q))), -v, pts_num or ())
    estado = "inconclusivo"
    if diverge:
        estado = "verificado" if (F is not None) else "inconclusivo"
    elif numerico == "discorda":
        estado = "falhou"
        avisos.append("Atenção: a integração numérica independente NÃO concorda com o valor simbólico.")
    elif F is not None and verif_F and verif_F["estado"] == verificacao.VERIFICADO and numerico == "concorda":
        estado = "verificado"
    elif a == b:
        estado = "verificado"
    finitos_ab = a.is_finite and b.is_finite
    if finitos_ab:
        lo_f, hi_f = sorted((float(sp.N(a)), float(sp.N(b))))
        folga = max(1.0, (hi_f - lo_f) * 0.4)
        x0, x1 = lo_f - folga, hi_f + folga
        area = {"a": float(sp.N(a)), "b": float(sp.N(b))}
    else:
        x0, x1, area = -6, 6, None

    etapas = _resolucao_definida(e, a, b, F, v, via, diverge, estado, numerico, avisos)
    return {
        "tipo": "definida", "titulo": f"∫ de {texto(a)} até {texto(b)}",
        "valor": ("diverge" if diverge else descrever(v)),
        "valor_bonito": ("diverge" if diverge else bonito(v) if v.is_finite else descrever(v)),
        "latex": None if diverge else tex(v),
        "aproximado": None if diverge or v is None else numero(v, 10),
        "exato": not diverge, "diverge": diverge, "primitiva": primitiva,
        "metodo": via, "conferencia_numerica": numerico, "avisos": avisos,
        "verificacao": {"estado": estado,
                        "detalhe": {"verificado": "Valor conferido: primitiva verificada por derivação e integração numérica independente concordam."
                                    if not diverge else "Divergência comprovada pelo limite da primitiva verificada.",
                                    "falhou": "O valor simbólico e a integração numérica discordam.",
                                    "inconclusivo": "Valor calculado, mas sem certificação completa (veja os avisos)."}[estado]},
        "entrada": {"texto": texto(e), "latex": tex(e)},
        "resolucao": etapas,
        "grafico": {"series": [serie_f], "x0": x0, "x1": x1, "area": area},
    }


def _resolucao_definida(e, a, b, F, v, via, diverge, estado, numerico, avisos):
    pa = r"-\infty" if a == -sp.oo else r"\infty" if a == sp.oo else tex(a)
    pb = r"-\infty" if b == -sp.oo else r"\infty" if b == sp.oo else tex(b)
    original = bloco(rf"\int_{{{pa}}}^{{{pb}}} {par(e)}\,dx")
    etapas = [etapa(1, "Expressão original", "Integral definida a calcular.", [original])]
    if F is not None and via.startswith("Teorema"):
        etapas.append(etapa(2, "Regra utilizada",
                            "Teorema Fundamental do Cálculo: se F′ = f, então ∫ de a até b de f = F(b) − F(a)."
                            + (" Como a integral é imprópria, F é avaliada por limites." if "limites" in via else ""),
                            [bloco(r"\int_{a}^{b} f(x)\,dx = F(b) - F(a)")]))
        etapas.append(etapa(3, "Aplicação", "Primitiva de f (verificada por derivação):", [bloco(rf"F(x) = {tex(F)}")]))
        if not diverge and a.is_finite and b.is_finite and "limites" not in via and a != b:
            fb, fa_ = F.subs(X, b), F.subs(X, a)
            etapas.append(etapa(4, "Desenvolvimento", "Substituição dos limites, uma linha por operação.",
                                [bloco(rf"\begin{{aligned}} F({pb}) - F({pa}) &= \left({tex(fb)}\right) - \left({tex(fa_)}\right) \\ &= {tex(sp.simplify(fb - fa_))} \end{{aligned}}")]))
        else:
            etapas.append(etapa(4, "Desenvolvimento", "Cálculo pelos limites de F nos extremos.",
                                [bloco(rf"\lim F(b^-) - \lim F(a^+)")]) if False else
                          etapa(4, "Desenvolvimento", "Cálculo pelos valores/limites de F nos extremos.", []))
    else:
        etapas.append(etapa(2, "Regra utilizada", f"Cálculo por {via}.", []))
        etapas.append(etapa(3, "Aplicação", "—", []))
        etapas.append(etapa(4, "Desenvolvimento", "As etapas intermediárias não foram disponibilizadas para esta integral.", []))
    if diverge:
        etapas.append(etapa(5, "Simplificação", "Pelo menos um dos limites de F é infinito ou não existe.", []))
        etapas.append(etapa(6, "Resultado final", "A integral diverge (não tem valor finito).",
                            [bloco(rf"\int_{{{pa}}}^{{{pb}}} {par(e)}\,dx \ \text{{diverge}}")]))
        return etapas
    etapas.append(etapa(5, "Simplificação", "Valor exato simplificado.", [bloco(rf"= {tex(v)}")]))
    dec = numero(v, 10)
    texto_final = {"verificado": "Valor verificado.", "falhou": "A verificação numérica discorda: não confie neste valor.",
                   "inconclusivo": "Valor calculado, sem certificação completa."}[estado]
    if numerico == "concorda":
        texto_final += " A integração numérica independente concorda."
    etapas.append(etapa(6, "Resultado final", texto_final + (f" Valor decimal: {dec}." if dec else ""),
                        [bloco(rf"\int_{{{pa}}}^{{{pb}}} {par(e)}\,dx = {tex(v)}")]))
    return etapas


@operacao("integrais")
def calcular_integrais(d):
    e = ler(d.get("expr"))
    tipo = d.get("tipo", "indefinida")
    serie_f = {"expr": str(e), "cor": "#1F4FD8", "rotulo": f"f(x) = {texto(e)}"[:40]}
    if tipo == "definida":
        return _integral_definida(e, serie_f, d)
    if tipo != "indefinida":
        raise ErroEntrada("Tipo de integral inválido.")
    resultado, _, _ = _integral_indefinida(e, serie_f)
    return resultado


@operacao("verificar_primitiva")
def verificar_resposta(d):
    """Confere uma primitiva digitada pelo usuário (aceita + C) contra o integrando, ou contra outra primitiva."""
    f = ler(d.get("expr"))
    F, tem_c = ler_primitiva(d.get("resposta"))
    dF = sp.diff(F, X)
    out = {"entrada": {"latex": tex(f)}, "resposta": {"latex": tex(F), "tem_constante": tem_c},
           "derivada": {"latex": tex(dF),
                        "bloco": formatar(rf"\frac{{d}}{{dx}}\left[F(x)\right] = {tex(dF)}")}}
    if d.get("resposta2"):
        G, _ = ler_primitiva(d.get("resposta2"))
        r = com_limite_tempo(lambda: verificacao.comparar_primitivas(F, G), 20)
        out["modo"] = "comparar"
    else:
        r = com_limite_tempo(lambda: verificacao.verificar_primitiva(F, f), 20)
        out["modo"] = "primitiva"
    out["verificacao"] = _erro_verificacao(r)
    out["verificacao"]["constante"] = r.get("constante")
    return out


# ====================================================================== ROTAS
if os.environ.get("CALCULO_TESTE"):  # operações usadas só pelos testes automatizados
    import time

    @operacao("_dormir")
    def _dormir(d):
        time.sleep(float(d["s"]))
        return {}

    @operacao("_quebrar")
    def _quebrar(d):
        raise RuntimeError("falha de programação simulada")


LIMITES_TEMPO = {"funcoes": 40, "limites": 30, "derivadas": 40, "integrais": 45,
                 "verificar_primitiva": 30, "amostras": 15}


def _servir(nome):
    dados = request.get_json(force=True, silent=True) or {}
    if not isinstance(dados, dict):
        return jsonify(ok=False, erro="O corpo da requisição deve ser um objeto JSON."), 400
    try:
        return jsonify(ok=True, **execucao.executar(nome, dados, LIMITES_TEMPO[nome]))
    except ErroEntrada as ex:
        return jsonify(ok=False, erro=str(ex), tipo="entrada"), 400
    except ErroCalculo as ex:
        return jsonify(ok=False, erro=str(ex), tipo="calculo"), 422
    except TimeoutError as ex:
        return jsonify(ok=False, erro=str(ex), tipo="tempo"), 504
    except ServidorOcupado as ex:
        return jsonify(ok=False, erro=str(ex), tipo="ocupado"), 503
    except Exception as ex:  # noqa: BLE001 - falha de programação: registrar e responder 500, nunca 400
        app.logger.error("erro interno em %s:\n%s", nome, ex)
        return jsonify(ok=False, erro="Ocorreu um erro interno ao calcular. O problema foi registrado no servidor.",
                       tipo="interno"), 500


for _nome, _url in (("funcoes", "/api/funcoes"), ("limites", "/api/limites"), ("derivadas", "/api/derivadas"),
                    ("integrais", "/api/integrais"), ("verificar_primitiva", "/api/integrais/verificar"),
                    ("amostras", "/api/amostras")):
    app.add_url_rule(_url, endpoint=f"api_{_nome}", view_func=functools.partial(_servir, _nome), methods=["POST"])


if __name__ == "__main__":
    execucao.PISCINA.aquecer()
    app.run(host="127.0.0.1", port=5000, debug=False)
