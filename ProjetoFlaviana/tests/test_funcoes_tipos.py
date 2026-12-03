"""Classificação e análise do módulo Funções, e integração com o gerador de expressões (tipos.js)."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

import app

RAIZ = Path(__file__).resolve().parent.parent


class Base(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()

    def analise(self, expr):
        r = self.client.post("/api/funcoes", json={"funcoes": [expr]})
        self.assertEqual(r.status_code, 200, r.json)
        return r.json["analises"][0]


class Classificacao(Base):
    CASOS = {
        "3x": "linear", "2x+1": "afim", "x^2-4x+3": "quadratica", "x^3-3x": "polinomial",
        "(x+1)/(x-2)": "racional", "1/x": "racional", "sqrt(x)": "raiz", "sqrt(x^2+4)": "raiz",
        "2^x": "exponencial", "e^(-x)": "exponencial", "ln(x)": "logaritmica",
        "log(x)/log(2)": "logaritmica", "sin(x)": "trigonometrica", "2cos(3x+1)+1": "trigonometrica",
        "tan(x)": "trigonometrica", "5": "constante", "sen(x)/x": "composta", "x*e^x": "composta",
    }

    def test_tipo_identificado(self):
        for expr, tipo in self.CASOS.items():
            with self.subTest(expr=expr):
                self.assertEqual(self.analise(expr)["tipo_id"], tipo)


class AnaliseMatematica(Base):
    def test_quadratica(self):
        a = self.analise("x^2-4x+3")
        self.assertEqual(a["raizes"], "x = 1, x = 3")
        self.assertEqual(a["interseccao_y"], "(0, 3)")
        self.assertEqual(a["imagem"], "[-1, ∞)")
        self.assertEqual(a["crescimento"], "(2, ∞)")
        self.assertEqual(a["decrescimento"], "(-∞, 2)")
        texto = " ".join(a["caracteristicas"])
        self.assertIn("V = (2, -1)", texto)
        self.assertIn("Δ = b² − 4ac = 4", texto)
        self.assertIn("duas raízes reais distintas", texto)

    def test_paridade(self):
        self.assertIn("par", self.analise("x^2")["paridade"])
        self.assertIn("ímpar", self.analise("x^3")["paridade"])
        self.assertIn("nem par nem ímpar", self.analise("x^2+x")["paridade"])

    def test_dominio_racional_e_raiz(self):
        self.assertEqual(self.analise("1/x")["dominio"], "(-∞, 0) ∪ (0, ∞)")
        self.assertEqual(self.analise("sqrt(x)")["dominio"], "[0, ∞)")

    def test_raiz_cubica_coerente_com_o_grafico(self):
        # o programa usa a raiz principal: o domínio não pode dizer ℝ se o gráfico só existe para x ≥ 0
        self.assertEqual(self.analise("x^(1/3)")["dominio"], "[0, ∞)")

    def test_imagem_exponencial_nao_e_inventada(self):
        # o SymPy devolve conjunto vazio para 2^x; a análise não pode repetir esse erro
        a = self.analise("2^x")
        self.assertEqual(a["imagem"], "(0, ∞)")

    def test_crescimento_polinomio(self):
        a = self.analise("x^3-3x")
        self.assertEqual(a["crescimento"], "(-∞, -1) ∪ (1, ∞)")
        self.assertEqual(a["decrescimento"], "(-1, 1)")

    def test_pontos_importantes(self):
        pts = " | ".join(self.analise("x^3-3x")["pontos_importantes"])
        self.assertIn("Máximo local em (-1, 2)", pts)
        self.assertIn("Mínimo local em (1, -2)", pts)
        self.assertIn("Ponto de inflexão em (0, 0)", pts)

    def test_racional_buraco_e_assintotas(self):
        carac = " ".join(self.analise("(x^2-1)/(x-1)")["caracteristicas"])
        self.assertIn("buraco", carac)
        carac = " ".join(self.analise("(x+1)/(x-2)")["caracteristicas"])
        self.assertIn("x = 2", carac)
        self.assertIn("y = 1", carac)

    def test_trigonometrica_periodo(self):
        carac = " ".join(self.analise("2cos(3x+1)+1")["caracteristicas"])
        self.assertIn("2·π/3", carac)
        self.assertIn("[-1, 3]", carac)

    def test_propriedade_indeterminavel_nao_e_inventada(self):
        a = self.analise("sen(x)/x")
        self.assertIn("não determinado", a["crescimento"])
        self.assertEqual(a["caracteristicas"], [])

    def test_funcao_sem_valor_em_zero(self):
        self.assertIn("não há", self.analise("1/x")["interseccao_y"])


@unittest.skipUnless(shutil.which("node"), "Node.js não encontrado")
class GeradorComServidor(Base):
    """Toda expressão gerada pelo tipos.js precisa ser aceita pelo servidor e ter o tipo esperado."""

    def test_exemplos_de_cada_tipo(self):
        saida = subprocess.run(
            ["node", "-e",
             "const T=require('./static/tipos.js');"
             "console.log(JSON.stringify(T.TIPOS.map(t=>[t.id,T.exemploExpr(t.id)])))"],
            capture_output=True, text=True, cwd=RAIZ, check=True).stdout
        esperado = {"linear": "linear", "afim": "afim", "quadratica": "quadratica",
                    "polinomial": "polinomial", "racional": "racional", "raiz": "raiz",
                    "exponencial": "exponencial", "logaritmica": "logaritmica",
                    "trigonometrica": "trigonometrica"}
        pares = json.loads(saida)
        self.assertEqual(len(pares), 9)
        for tid, expr in pares:
            with self.subTest(tipo=tid, expr=expr):
                self.assertEqual(self.analise(expr)["tipo_id"], esperado[tid])


@unittest.skipUnless(shutil.which("node"), "Node.js não encontrado")
class TiposNode(unittest.TestCase):
    def test_suite_node(self):
        r = subprocess.run(["node", "--test", str(RAIZ / "tests" / "tipos.test.js")],
                           capture_output=True, text=True, cwd=RAIZ)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
