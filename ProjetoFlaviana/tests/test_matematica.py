"""Regressão matemática, validação de entrada, segurança, códigos HTTP e tempo limite.

Rodar:  python -m unittest discover -s tests -v
Os cálculos passam pelo mesmo caminho da aplicação (processos de trabalho isolados).
"""
import os
import re
import sys
import time
import unittest
from unittest import mock

os.environ["CALCULO_TESTE"] = "1"  # habilita as operações de teste em app.py (herdado pelos processos)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sympy as sp  # noqa: E402

import app as A  # noqa: E402
from motor import execucao, latex  # noqa: E402
from motor.entrada import X, ler  # noqa: E402
from motor.erros import ErroEntrada, TimeoutCalculo  # noqa: E402


def equivalentes(a, b):
    """Equivalência por diferença simbólica (nunca por comparação de texto)."""
    d = ler(a) - ler(b) if isinstance(a, str) else a - b
    return sp.simplify(d) == 0


def tirar_c(valor):
    return re.sub(r"\s*\+\s*C\s*$", "", valor)


def exato(valor):
    """Parte exata de um valor exibido ('-1 + cos(3) ≈ -1,99' -> '-1 + cos(3)'), com * no lugar de ·."""
    return valor.split(" ≈")[0].replace("·", "*")


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = A.app.test_client()

    def post(self, rota, **kw):
        r = self.c.post(rota, json=kw)
        return r.status_code, r.get_json()


class TestDerivadas(Base):
    def test_A_composta_e_valor_no_ponto(self):
        s, j = self.post("/api/derivadas", expr="(2*x^3-5*x^2+4)^4", ordem=1, ponto="2")
        self.assertEqual(s, 200)
        self.assertTrue(equivalentes(j["ordens"][0]["texto"].replace("·", "*"), "4*(2*x^3-5*x^2+4)^3*(6*x^2-10*x)"))
        self.assertEqual(j["ponto"]["dfa"], "0")
        self.assertEqual(j["ordens"][0]["estado"], "verificado")
        self.assertEqual(len(j["ordens"][0]["etapas"]), 6)

    def test_B_trigonometrica_e_exponencial(self):
        s, j = self.post("/api/derivadas", expr="exp(x)*sin(x)")
        self.assertTrue(equivalentes(j["ordens"][0]["texto"].replace("·", "*"), "exp(x)*(sin(x)+cos(x))"))

    def test_C_segunda_derivada(self):
        s, j = self.post("/api/derivadas", expr="x^4", ordem=2)
        self.assertEqual(len(j["ordens"]), 2)
        self.assertTrue(equivalentes(j["ordens"][1]["texto"].replace("·", "*"), "12*x^2"))

    def test_regras_basicas_conferem_com_sympy(self):
        for ex in ("sin(x)/x", "sqrt(x^2+1)", "x^x", "2^x+x^3", "1/(x+1)", "log(x)*cos(x)", "atan(x^2)", "x^3-3x+7"):
            with self.subTest(ex):
                s, j = self.post("/api/derivadas", expr=ex)
                self.assertEqual(s, 200, j)
                esperado = sp.diff(ler(ex), X)
                self.assertTrue(equivalentes(j["ordens"][0]["texto"].replace("·", "*"), esperado), ex)
                self.assertNotEqual(j["ordens"][0]["estado"], "falhou")

    def test_ordem_invalida_nao_vira_1_nem_5(self):
        for o in (0, -3, 6, 9, "abc", 2.5, "2.5", "", True, [1]):
            with self.subTest(ordem=o):
                s, j = self.post("/api/derivadas", expr="x^4", ordem=o)
                self.assertEqual(s, 400, o)
                self.assertIn("ordem", j["erro"].lower())

    def test_ordem_valida(self):
        for o, n in ((1, 1), ("3", 3), (5, 5), (2.0, 2)):
            s, j = self.post("/api/derivadas", expr="x^6", ordem=o)
            self.assertEqual((s, j["ordem"], len(j["ordens"])), (200, n, n))

    def test_ponto_opcional_vazio(self):
        s, j = self.post("/api/derivadas", expr="x^2", ponto="")
        self.assertIsNone(j["ponto"])
        self.assertNotIn("tangente", [x["rotulo"].split(":")[0] for x in j["grafico"]["series"]])
        self.assertIn('id="d-ponto" data-math value=""', self.c.get("/").get_data(as_text=True))

    def test_grafico_corresponde_a_ordem_pedida(self):
        s, j = self.post("/api/derivadas", expr="x^4", ordem=3)
        rotulos = [x["rotulo"] for x in j["grafico"]["series"]]
        self.assertEqual(len(rotulos), 2)  # f e f‴ — não f′
        self.assertTrue(rotulos[1].startswith("f‴"))
        s, j = self.post("/api/derivadas", expr="x^4", ordem=3, ponto="1")
        self.assertEqual(len(j["grafico"]["series"]), 3)  # f, f‴ e a tangente
        self.assertEqual(j["ponto"]["tangente"].replace("·", "*"), "4*x - 3")  # tangente usa a 1ª derivada
        self.assertEqual(j["ponto"]["enesima"], "24")

    def test_ponto_fora_do_dominio_e_sem_derivada(self):
        s, j = self.post("/api/derivadas", expr="1/x", ponto="0")
        self.assertEqual(s, 400)
        s, j = self.post("/api/derivadas", expr="abs(x)", ponto="0")
        self.assertEqual(s, 400)
        self.assertIn("não existe", j["erro"])

    def test_pontos_criticos_classificacao(self):
        crit = lambda ex: {c["x"]: c for c in self.post("/api/derivadas", expr=ex)[1]["criticos"]}  # noqa: E731
        c = crit("x^3-3*x")
        self.assertEqual(c["-1"]["tipo"], "máximo local")
        self.assertEqual(c["1"]["tipo"], "mínimo local")
        self.assertEqual(crit("x^3")["0"]["tipo"], "não é extremo")
        self.assertEqual(crit("x^4")["0"]["tipo"], "mínimo local")
        self.assertEqual(crit("abs(x)")["0"]["tipo"], "mínimo local")
        self.assertFalse(crit("abs(x)")["0"]["derivada_existe"])
        self.assertEqual(self.post("/api/derivadas", expr="1/x")[1]["criticos"], [])  # 0 fora do domínio
        self.assertEqual(crit("x^(1/3)")["0"]["tipo"], "inconclusivo")  # fronteira do domínio real

    def test_constante_c_aceita_na_derivada(self):
        s, j = self.post("/api/derivadas", expr="x^2/2 + C")
        self.assertEqual(s, 200)
        self.assertEqual(j["ordens"][0]["texto"], "x")


class TestIntegrais(Base):
    def integrar(self, ex, **kw):
        s, j = self.post("/api/integrais", expr=ex, tipo="indefinida", **kw)
        self.assertEqual(s, 200, j)
        return j

    def test_D_substituicao(self):
        j = self.integrar("x^3*sqrt(x^4+5)")
        self.assertTrue(equivalentes(tirar_c(j["valor"]), "(x^4+5)^(3/2)/6"))
        self.assertTrue(j["valor"].endswith("+ C"))
        self.assertEqual(j["verificacao"]["estado"], "verificado")
        self.assertTrue(j["verificada"])
        self.assertIn("Substituição", j["resolucao"][1]["texto"])
        self.assertEqual(len(j["resolucao"]), 6)

    def test_E_por_partes(self):
        j = self.integrar("x*exp(2*x)")
        self.assertTrue(equivalentes(tirar_c(j["valor"]), "exp(2*x)*(2*x-1)/4"))
        self.assertIn("partes", j["resolucao"][1]["texto"])
        s, v = self.post("/api/integrais/verificar", expr="x*exp(2*x)", resposta="(x-1)*exp(2*x)/4+C")
        self.assertEqual(v["verificacao"]["estado"], "falhou")
        self.assertIn("contraexemplo", v["verificacao"]["metodo"])
        s, v = self.post("/api/integrais/verificar", expr="x*exp(2*x)", resposta="exp(2*x)*(2*x-1)/4 + C")
        self.assertEqual(v["verificacao"]["estado"], "verificado")

    def test_F_substituicao_composta(self):
        j = self.integrar("(3*x^2+4*x-5)^3*(6*x+4)")
        self.assertTrue(equivalentes(tirar_c(j["valor"]), "(3*x^2+4*x-5)^4/4"))
        self.assertEqual(j["verificacao"]["estado"], "verificado")

    def test_G_resultado_especial_e_identificacao_do_integrando(self):
        # o integrando que chega à API é exatamente o digitado (e é interpretado como esperado)
        j = self.integrar("(x^4+5)^(3/2)/6")
        self.assertTrue(equivalentes(j["entrada"]["texto"], "(x^4+5)^(3/2)/6"))
        self.assertIn("hyper", j["funcoes_especiais"])
        self.assertIn("hyper", j["valor"])          # a expressão não se perde na serialização
        self.assertIn("F_{1}", j["latex"])          # nem na conversão para LaTeX
        self.assertEqual(j["verificacao"]["estado"], "inconclusivo")  # nunca "falhou"
        self.assertIsNone(j["verificada"])
        # já o integrando do teste D (x³·√(x⁴+5)) tem primitiva elementar, sem funções especiais
        d = self.integrar("x^3*sqrt(x^4+5)")
        self.assertEqual(d["funcoes_especiais"], [])
        self.assertNotIn("hyper", d["valor"])

    def test_H_primitivas_equivalentes(self):
        s, v = self.post("/api/integrais/verificar", expr="sin(x)*cos(x)",
                         resposta="sin(x)^2/2 + C", resposta2="-cos(2*x)/4 + C")
        self.assertEqual(v["modo"], "comparar")
        self.assertEqual(v["verificacao"]["estado"], "verificado")
        s, v = self.post("/api/integrais/verificar", expr="x", resposta="x^2/2", resposta2="x^2/3")
        self.assertEqual(v["verificacao"]["estado"], "falhou")

    def test_I_constante_C(self):
        j = self.integrar("2*x")
        self.assertEqual(j["constante"], "C")
        self.assertTrue(tirar_c(j["valor"]) != j["valor"])
        s, v = self.post("/api/integrais/verificar", expr="2*x", resposta="x^2 + C")
        self.assertEqual((s, v["verificacao"]["estado"], v["resposta"]["tem_constante"]), (200, "verificado", True))
        self.assertIn("2 x", v["derivada"]["latex"])  # derivada da resposta com constante: a constante some
        s, v = self.post("/api/integrais/verificar", expr="2*x", resposta="x^2 - C")
        self.assertEqual(v["verificacao"]["estado"], "verificado")
        # C no campo comum não vira variável livre: mensagem específica, não "variável desconhecida"
        s, j = self.post("/api/integrais", expr="x*c", tipo="indefinida")
        self.assertEqual(s, 400)
        self.assertIn("constante de integração", j["erro"])

    def test_nao_elementar_versus_nao_encontrada(self):
        s, j = self.post("/api/integrais", expr="x^x", tipo="indefinida")
        self.assertEqual(s, 422)
        self.assertIn("não elementar", j["erro"])  # comprovado por Risch

    def test_verificacao_independente_por_derivacao(self):
        for ex in ("x^2+3*x+1", "sin(x)*cos(x)", "1/(x^2+1)", "log(x)", "exp(x)*sin(x)", "x*sin(x)", "1/sqrt(1-x^2)"):
            with self.subTest(ex):
                j = self.integrar(ex)
                F = ler(tirar_c(j["valor"]).replace("·", "*"))
                self.assertTrue(equivalentes(sp.diff(F, X), ler(ex)), ex)
                self.assertEqual(j["verificacao"]["estado"], "verificado", ex)

    def test_definidas(self):
        def d(ex, a, b):
            s, j = self.post("/api/integrais", expr=ex, tipo="definida", a=a, b=b)
            self.assertEqual(s, 200, j)
            return j
        self.assertEqual(exato(d("x^2", "0", "3")["valor"]), "9")
        self.assertEqual(d("x^2", "0", "3")["verificacao"]["estado"], "verificado")
        self.assertEqual(exato(d("1/sqrt(x)", "0", "1")["valor"]), "2")            # imprópria convergente
        self.assertEqual(exato(d("exp(-x)", "0", "oo")["valor"]), "1")             # intervalo infinito
        self.assertTrue(d("1/x^2", "-1", "1")["diverge"])                   # singularidade interna
        self.assertTrue(d("1/x", "-1", "1")["diverge"])
        self.assertTrue(d("1/x", "1", "oo")["diverge"])
        inv = d("sin(x)", "3", "0")                                          # limites invertidos
        self.assertTrue(equivalentes(exato(inv["valor"]), "-1+cos(3)"))
        self.assertTrue(any("invertidos" in a for a in inv["avisos"]))
        self.assertEqual(d("x", "2", "2")["valor"], "0")


class TestLimites(Base):
    def lim(self, ex, p, direcao="ambos"):
        s, j = self.post("/api/limites", expr=ex, ponto=p, direcao=direcao)
        self.assertEqual(s, 200, j)
        return j

    def test_classificacao(self):
        casos = [
            ("sin(x)/x", "0", "ambos", "finito", "1"),
            ("(x^2-1)/(x-1)", "1", "ambos", "finito", "2"),
            ("(sqrt(x+4)-2)/x", "0", "ambos", "finito", "1/4"),
            ("1/x", "0", "ambos", "laterais_diferentes", None),
            ("1/x", "0", "direita", "mais_infinito", None),
            ("1/x", "0", "esquerda", "menos_infinito", None),
            ("1/x^2", "0", "ambos", "mais_infinito", None),
            ("abs(x)/x", "0", "ambos", "laterais_diferentes", None),
            ("sin(1/x)", "0", "ambos", "oscila", None),
            ("sin(x)", "oo", "ambos", "oscila", None),
            ("exp(x)", "oo", "ambos", "mais_infinito", None),
            ("(3*x^2+1)/(x^2-5)", "oo", "ambos", "finito", "3"),
            ("sqrt(x)", "0", "esquerda", "fora_do_dominio", None),
        ]
        for ex, p, dr, tipo, valor in casos:
            with self.subTest(f"{ex} em {p} ({dr})"):
                j = self.lim(ex, p, dr)
                self.assertEqual(j["tipo_resultado"], tipo, j["veredito"])
                if valor:
                    self.assertEqual(exato(j["valor"]), valor)
        j = self.lim("1/x", "0")
        self.assertEqual((j["esquerda"], j["direita"]), ("−∞", "+∞"))
        self.assertIn("laterais são diferentes", j["veredito"])

    def test_resolucao_em_etapas(self):
        j = self.lim("(x^2-1)/(x-1)", "1")
        self.assertEqual(len(j["resolucao"]), 6)
        self.assertIn("0/0", j["resolucao"][1]["texto"])


class TestSegurancaErrosETempo(Base):
    def test_parser_rejeita_entradas_perigosas(self):
        for ex in ("__import__('os').system('ls')", "x.__class__", "lambda: 1", "x**x**x**9999999", "9"*40,
                   "x^2000", "open('a')", "x;y", "[1,2]", "x"*300, "sin(x, 2)", "foo(x)"):
            with self.subTest(ex[:30]):
                s, j = self.post("/api/derivadas", expr=ex)
                self.assertEqual(s, 400)
        with self.assertRaises(ErroEntrada):
            ler("exp(" * 60 + "x" + ")" * 60)

    def test_erro_de_entrada_400_falha_interna_500(self):
        s, _ = self.post("/api/derivadas", expr="")
        self.assertEqual(s, 400)
        with mock.patch.object(A.execucao, "executar", side_effect=RuntimeError("bug")):
            s, j = self.post("/api/derivadas", expr="x")
        self.assertEqual(s, 500)
        self.assertEqual(j["tipo"], "interno")
        self.assertNotIn("bug", j["erro"])  # detalhes técnicos não vazam para o usuário

    def test_erro_de_programacao_no_trabalhador_vira_500(self):
        with self.assertRaises(Exception) as cm:
            execucao.executar("_quebrar", {}, 10)
        self.assertEqual(type(cm.exception).__name__, "ErroInterno")

    def test_tempo_limite_encerra_o_processo_e_nao_acumula(self):
        t = time.time()
        with self.assertRaises(TimeoutCalculo):
            execucao.executar("_dormir", {"s": 60}, 2)
        self.assertLess(time.time() - t, 8)
        for _ in range(3):
            with self.assertRaises(TimeoutCalculo):
                execucao.executar("_dormir", {"s": 60}, 1)
        # os processos "estourados" foram mortos e substituídos: o total de trabalhadores não cresce
        vivos = [t_ for t_ in execucao.PISCINA.todos if t_.proc.is_alive()]
        self.assertEqual(len(vivos), execucao.PISCINA.tamanho)
        s, j = self.post("/api/derivadas", expr="x^3")  # e a aplicação continua respondendo
        self.assertEqual(s, 200)

    def test_http_504_no_limite(self):
        with mock.patch.dict(A.LIMITES_TEMPO, {"derivadas": 0.01}):
            s, j = self.post("/api/derivadas", expr="(2*x^3-5*x^2+4)^4", ordem=5)
        self.assertIn(s, (200, 504))  # 504 se o limite estourar antes da resposta
        if s == 504:
            self.assertEqual(j["tipo"], "tempo")


class TestFormatacaoLatex(unittest.TestCase):
    def linhas(self, t):
        corpo = latex._corpo_aligned(t)
        return latex._separar_linhas(corpo) if corpo is not None else [t]

    def test_produto_longo_quebra_por_fatores(self):
        e = sp.factor(sp.diff(ler("(2*x^3-5*x^2+4)^4"), X, 2))
        for cols in (14, 22, 33, 60):
            latex.definir_colunas(cols)
            t = latex.bloco(latex.alinhado("f''(x)", e))["tex"]
            self.assertTrue(t.count(r"\left(") == t.count(r"\right)"), "parênteses balanceados")
            for ln in self.linhas(t):
                self.assertLessEqual(latex._largura(ln), max(cols, 24) * 1.25, (cols, ln))
        latex.definir_colunas(40)

    def test_nao_separa_numeros_nem_parenteses_pequenos(self):
        latex.definir_colunas(33)
        e = sp.factor(sp.diff(ler("(2*x^3-5*x^2+4)^4"), X, 2))
        t = latex.bloco(latex.alinhado("f''(x)", e))["tex"]
        self.assertIn(r"\left(x - 2\right)^{2}", t)
        self.assertNotRegex(t, r"\d\s*\\\\\s*&\\quad\s*\d")
        latex.definir_colunas(40)

    def test_integral_nao_e_separada_do_integrando(self):
        latex.definir_colunas(14)
        t = latex.bloco(r"\int x^{3} \sqrt{x^{4} + 5}\,dx = 1")["tex"]
        self.assertIn(r"\int x^{3} \sqrt{x^{4} + 5}\,dx", t)
        latex.definir_colunas(40)

    def test_constante_vem_no_fim(self):
        t = latex.alinhado(r"\int f", ler("x^2/2"), sufixo=" + C")
        self.assertTrue(t.rstrip().endswith("+ C"))


if __name__ == "__main__":
    unittest.main()
