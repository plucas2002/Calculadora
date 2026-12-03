"""Verificação matemática independente dos resultados.

Três estados, nunca confundidos:
  verificado   - equivalência confirmada simbolicamente (a diferença se reduz a 0);
  falhou       - há uma diferença comprovada (contraexemplo calculado com 50 dígitos e resíduo não nulo);
  inconclusivo - o mecanismo não conseguiu decidir (por exemplo, funções especiais que o SymPy não
                 sabe simplificar). Amostragem numérica sozinha NUNCA declara "verificado".

Igualdade estrutural (==) não é usada para decidir equivalência: a diferença passa por uma
sequência de simplificações (expand, together/cancel, trigsimp, radsimp, simplify, expand_func,
hyperexpand) antes de qualquer conclusão (ver SymPy "Gotchas": == compara a estrutura, não o valor).
"""
import mpmath
import sympy as sp

from .entrada import X
from .execucao import com_limite_tempo
from .erros import TimeoutCalculo

VERIFICADO, FALHOU, INCONCLUSIVO = "verificado", "falhou", "inconclusivo"

PONTOS_AMOSTRA = [sp.Rational(p, q) for p, q in (
    (1, 2), (3, 2), (1, 3), (2, 1), (-1, 2), (-3, 2), (5, 2), (1, 5), (7, 4), (3, 1),
    (-7, 3), (2, 3), (9, 2), (4, 1), (-5, 4), (6, 1))]
ZERO_REL, CONTRA_REL = sp.Rational(1, 10**25), sp.Rational(1, 10**10)


def _zero_simbolico(d, segundos=4):
    """Tenta reduzir d a 0 por uma sequência de métodos. Devolve (nome_do_método | None, resíduo)."""
    if d == 0:
        return "diferença nula", sp.Integer(0)
    tentativas = (
        ("expansão", lambda e: sp.expand(e)),
        ("fração comum", lambda e: sp.cancel(sp.together(e))),
        ("identidades trigonométricas", lambda e: sp.trigsimp(e)),
        ("racionalização", lambda e: sp.radsimp(e)),
        ("simplificação", lambda e: sp.simplify(e)),
        ("funções especiais", lambda e: sp.simplify(sp.expand_func(e))),
        ("hipergeométricas", lambda e: sp.simplify(sp.hyperexpand(e))),
    )
    residuo = d
    for nome, passo in tentativas:
        try:
            r = com_limite_tempo(lambda p=passo: p(d), segundos)
        except TimeoutCalculo:
            continue
        except Exception:  # noqa: BLE001 - método não se aplica; tenta o próximo
            continue
        if r == 0:
            return nome, sp.Integer(0)
        if isinstance(r, sp.Expr) and sp.count_ops(r) < sp.count_ops(residuo):
            residuo = r
    return None, residuo


def _numero_real(e, precisao=50):
    """Valor numérico real de e, ou None se for complexo/infinito/indeterminado."""
    try:
        v = sp.N(e, precisao)
        if v.has(sp.nan, sp.zoo, sp.oo, -sp.oo):
            return None
        re_, im_ = v.as_real_imag()
        if abs(im_) > sp.Float(10) ** (-(precisao // 2)) * (1 + abs(re_)):
            return None
        return sp.Float(re_, precisao)
    except Exception:  # noqa: BLE001
        return None


def _amostrar(d, ref, minimo=4, maximo=14):
    """Avalia d (que deveria ser 0) em pontos racionais. Devolve lista de (x, |d|, escala)."""
    colhidos = []
    for p in PONTOS_AMOSTRA:
        if len(colhidos) >= maximo:
            break
        try:
            dv = _numero_real(d.subs(X, p))
            if dv is None:
                continue
            esc = 1
            if ref is not None:
                rv = _numero_real(ref.subs(X, p))
                if rv is None:
                    continue
                esc = 1 + abs(rv)
            colhidos.append((p, abs(dv), esc))
        except Exception:  # noqa: BLE001
            continue
    return colhidos


def estado_de_zero(d, ref=None):
    """Decide se a expressão d é identicamente nula. Devolve dict com estado, método e detalhe."""
    metodo, residuo = _zero_simbolico(d)
    if metodo:
        detalhe = ("A derivada do resultado coincide exatamente com a função."
                   if metodo == "diferença nula" else f"A diferença se reduz a 0 por {metodo}.")
        return {"estado": VERIFICADO, "metodo": metodo, "detalhe": detalhe}
    pontos = _amostrar(d, ref)
    contra = [(p, v, e) for p, v, e in pontos if v > CONTRA_REL * e]
    if contra:
        p, v, _ = contra[0]
        return {"estado": FALHOU, "metodo": "contraexemplo",
                "detalhe": (f"A diferença não é nula: em x = {p} vale aproximadamente "
                            f"{sp.N(v, 8)}."),
                "contraexemplo": {"x": str(p), "diferenca": str(sp.N(v, 10))},
                "residuo": residuo}
    if len(pontos) >= 4 and all(v < ZERO_REL * e for _, v, e in pontos):
        return {"estado": INCONCLUSIVO, "metodo": "numerico",
                "detalhe": (f"A diferença é numericamente nula (precisão de 50 dígitos) em {len(pontos)} "
                            "pontos, mas o SymPy não conseguiu simplificá-la simbolicamente a 0. "
                            "Isso é comum com funções especiais (gamma, hyper…): a equivalência "
                            "não está certificada."),
                "residuo": residuo}
    return {"estado": INCONCLUSIVO, "metodo": "nenhum",
            "detalhe": "Não foi possível decidir: faltaram pontos de teste válidos ou o resultado ficou ambíguo.",
            "residuo": residuo}


def verificar_primitiva(F, f):
    """Confere se F'(x) − f(x) ≡ 0."""
    if F.has(sp.Integral):
        return {"estado": INCONCLUSIVO, "metodo": "nenhum",
                "detalhe": "O resultado ainda contém uma integral não resolvida."}
    try:
        d = sp.diff(F, X) - f
    except Exception:  # noqa: BLE001
        return {"estado": INCONCLUSIVO, "metodo": "nenhum", "detalhe": "Não foi possível derivar o resultado."}
    return estado_de_zero(d, ref=f)


def comparar_primitivas(F1, F2):
    """Duas primitivas da mesma função diferem por uma constante? (F1 − F2)' ≡ 0."""
    d = sp.diff(F1 - F2, X)
    r = estado_de_zero(d, ref=F1)
    if r["estado"] == VERIFICADO:
        try:
            c = sp.simplify(F1 - F2)
            if not c.has(X):
                r["constante"] = str(c)
                r["detalhe"] = f"As funções diferem apenas pela constante {c}."
        except Exception:  # noqa: BLE001
            pass
    return r


def conferencia_numerica_derivada(f, resultado, ordem=1):
    """Referência independente: derivada numérica de f (mpmath.diff) contra o resultado simbólico.

    Só informa concordância ou discordância numérica; a certificação simbólica é feita à parte.
    Devolve {"numerico": "concorda" | "discorda" | "indisponivel", "pontos": n}.
    """
    try:
        fn = sp.lambdify(X, f, modules="mpmath")
        mpmath.mp.dps = 40
        bateu = diferiu = 0
        for p in PONTOS_AMOSTRA:
            if bateu + diferiu >= 5:
                break
            try:
                ref = mpmath.diff(fn, mpmath.mpf(p.p) / p.q, ordem)
                val = _numero_real(resultado.subs(X, p), 30)
                if val is None or isinstance(ref, mpmath.mpc):
                    continue
                if abs(ref - mpmath.mpf(str(val))) <= mpmath.mpf(10) ** -10 * (1 + abs(ref)):
                    bateu += 1
                else:
                    diferiu += 1
            except Exception:  # noqa: BLE001
                continue
        if diferiu:
            return {"numerico": "discorda", "pontos": bateu + diferiu}
        if bateu >= 3:
            return {"numerico": "concorda", "pontos": bateu}
    except Exception:  # noqa: BLE001
        pass
    return {"numerico": "indisponivel", "pontos": 0}
