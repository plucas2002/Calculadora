"""Leitura segura de expressões matemáticas.

O texto digitado é normalizado, interpretado por uma árvore sintática (ast) com lista restrita de
nomes e operações, e só então convertido em objetos do SymPy. Nunca se usa eval() nem
parse_expr() sobre texto do usuário.
"""
import ast
import re

import sympy as sp

from .erros import ErroEntrada

X = sp.Symbol("x", real=True)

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
NOMES = sorted(set(FUNCOES) | set(CONSTANTES) | set(ALIASES) | {"x"}, key=len, reverse=True)
LOCAL = {"x": X, **FUNCOES, **CONSTANTES}

# Limites de complexidade (a entrada em si já é limitada em tamanho por MAX_CONTENT_LENGTH).
MAX_CARACTERES = 200
MAX_NOS_AST = 120
MAX_PROFUNDIDADE = 40
MAX_EXPOENTE = 1000
MAX_DIGITOS_INTEIRO = 30
MAX_OPERACOES = 600

# Constante de integração: aceita só no fim de uma primitiva (ver ler_primitiva).
_CONSTANTE_FINAL = re.compile(r"^(?P<corpo>.*\S)\s*(?P<sinal>[+\-−–])\s*c\s*$", re.IGNORECASE)


def normalizar(texto):
    t = (texto or "").strip().lower() if isinstance(texto, str) or texto is None else str(texto).strip().lower()
    if not t:
        raise ErroEntrada("Digite uma expressão.")
    if len(t) > MAX_CARACTERES:
        raise ErroEntrada("A expressão está muito longa.")
    for a, b in (("π", "pi"), ("∞", "oo"), ("−", "-"), ("–", "-"), ("·", "*"),
                 ("×", "*"), ("÷", "/"), (",", ".")):
        t = t.replace(a, b)
    if not re.fullmatch(r"[a-z0-9+\-*/^().\s]+", t):
        raise ErroEntrada(
            "A expressão tem caracteres que não consigo ler. "
            "Use números, x, + − * / ^, parênteses e funções como sin(x)."
        )
    t = re.sub(r"(?<=\d)\s*(?=[a-z(])", "*", t)

    def segmentar(m):
        corrida, i, partes = m.group(0), 0, []
        while i < len(corrida):
            for nome in NOMES:
                if corrida.startswith(nome, i):
                    partes.append(ALIASES.get(nome, nome))
                    i += len(nome)
                    break
            else:
                if corrida[i:] == "c":
                    raise ErroEntrada(
                        "A letra C é a constante de integração: ela só é aceita no fim de uma "
                        "primitiva (por exemplo x^2/2 + C), nunca dentro da função."
                    )
                raise ErroEntrada(
                    f"Não reconheci “{corrida[i:]}”. Use apenas a variável x e "
                    "funções como sin, cos, tan, ln, sqrt, exp."
                )
        resto = m.string[m.end():].lstrip()
        seguido_de_parenteses = resto.startswith("(")
        for k, p in enumerate(partes):
            if p in FUNCOES and not (k == len(partes) - 1 and seguido_de_parenteses):
                raise ErroEntrada(f"Use parênteses depois de “{p}”, por exemplo {p}(x).")
        saida = "*".join(partes)
        if seguido_de_parenteses and partes[-1] not in FUNCOES:
            saida += "*"
        return saida

    t = re.sub(r"[a-z]+", segmentar, t)
    t = re.sub(r"\)\s*(?=[a-z0-9(])", ")*", t)
    return t


def _ast_para_sympy(no, profundidade=0):
    if profundidade > MAX_PROFUNDIDADE:
        raise ErroEntrada("A expressão excede o limite de aninhamento.")
    if isinstance(no, ast.Constant) and type(no.value) in (int, float):
        if isinstance(no.value, int):
            if len(str(abs(no.value))) > MAX_DIGITOS_INTEIRO:
                raise ErroEntrada("Há um número com dígitos demais.")
            return sp.Integer(no.value)
        return sp.Float(no.value)
    if isinstance(no, ast.Name):
        nomes = {"x": X, "pi": sp.pi, "e": sp.E, "oo": sp.oo}
        if no.id not in nomes:
            raise ErroEntrada(f"Nome não permitido: {no.id}.")
        return nomes[no.id]
    if isinstance(no, ast.UnaryOp) and isinstance(no.op, (ast.UAdd, ast.USub)):
        v = _ast_para_sympy(no.operand, profundidade + 1)
        return v if isinstance(no.op, ast.UAdd) else -v
    if isinstance(no, ast.BinOp):
        a = _ast_para_sympy(no.left, profundidade + 1)
        b = _ast_para_sympy(no.right, profundidade + 1)
        if isinstance(no.op, ast.Add):
            return a + b
        if isinstance(no.op, ast.Sub):
            return a - b
        if isinstance(no.op, ast.Mult):
            return a * b
        if isinstance(no.op, ast.Div):
            return a / b
        if isinstance(no.op, ast.Pow):
            if b.is_number and b.is_real:
                try:
                    if abs(float(sp.N(b))) > MAX_EXPOENTE:
                        raise ErroEntrada("Expoente muito grande.")
                except (TypeError, OverflowError):
                    pass
            return a ** b
        raise ErroEntrada("Operador não permitido.")
    if isinstance(no, ast.Call) and isinstance(no.func, ast.Name) and not no.keywords:
        fn = FUNCOES.get(no.func.id)
        if fn is None or len(no.args) != 1:
            raise ErroEntrada("Função não permitida ou quantidade incorreta de argumentos.")
        return fn(_ast_para_sympy(no.args[0], profundidade + 1))
    raise ErroEntrada("A expressão contém uma construção não permitida.")


def ler(texto):
    """Texto digitado -> expressão do SymPy na variável x (ErroEntrada se inválido)."""
    t = normalizar(texto)
    try:
        arvore = ast.parse(t.replace("^", "**"), mode="eval")
        if sum(1 for _ in ast.walk(arvore)) > MAX_NOS_AST:
            raise ErroEntrada("A expressão contém operações demais.")
        e = _ast_para_sympy(arvore.body)
    except (SyntaxError, TypeError, ArithmeticError) as ex:
        raise ErroEntrada(f"Não consegui entender “{str(texto).strip()}”. Confira parênteses e operadores.") from ex
    if e.free_symbols - {X}:
        raise ErroEntrada("Use apenas a variável x.")
    if sp.count_ops(e) > MAX_OPERACOES:
        raise ErroEntrada("A expressão ficou complexa demais depois de interpretada.")
    return e


def ler_numero(texto):
    e = ler(texto)
    if e in (sp.oo, -sp.oo) or (e.is_number and e.is_real):
        return e
    raise ErroEntrada("Digite um número real (ex.: 2, -1, pi) ou oo para infinito.")


def separar_constante(texto):
    """Separa uma constante de integração no fim do texto: 'x^2/2 + C' -> ('x^2/2', 1).

    Devolve (texto_sem_constante, sinal) com sinal +1/−1, ou (texto, 0) se não houver constante.
    A letra C não vira variável: ela nunca chega ao SymPy.
    """
    if not isinstance(texto, str):
        return texto, 0
    m = _CONSTANTE_FINAL.match(texto.strip())
    if not m:
        return texto, 0
    return m.group("corpo"), (1 if m.group("sinal") == "+" else -1)


def ler_primitiva(texto):
    """Lê uma primitiva fornecida pelo usuário, aceitando '+ C' no final (modo controlado).

    Devolve (expressão, tem_constante).
    """
    corpo, sinal = separar_constante(texto)
    return ler(corpo), sinal != 0
