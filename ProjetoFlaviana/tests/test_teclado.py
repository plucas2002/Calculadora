"""Teclado matemático: testes em Node (se disponível) e conferência com o servidor.

O teclado só converte o texto digitado para a sintaxe que o servidor já aceita;
aqui conferimos que essa saída continua sendo calculada corretamente pelo app.
"""
import shutil
import subprocess
import unittest
from pathlib import Path

import app

RAIZ = Path(__file__).resolve().parent.parent


@unittest.skipUnless(shutil.which("node"), "Node.js não encontrado")
class TecladoNodeTests(unittest.TestCase):
    def test_suite_node(self):
        r = subprocess.run(
            ["node", "--test", str(RAIZ / "tests" / "teclado.test.js")],
            capture_output=True, text=True, cwd=RAIZ,
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class SaidaDoTecladoNoServidor(unittest.TestCase):
    """Textos que o teclado gera (já convertidos) precisam ser aceitos pelo app."""

    def setUp(self):
        self.client = app.app.test_client()

    def test_limite_com_seno(self):
        r = self.client.post("/api/limites", json={"expr": "sin(x)/x", "ponto": "0", "direcao": "ambos"})
        self.assertEqual(r.json["valor"], "1")

    def test_limite_no_infinito(self):
        r = self.client.post("/api/limites", json={"expr": "(2*x+1)/(x-3)", "ponto": "oo", "direcao": "ambos"})
        self.assertEqual(r.json["valor"], "2")

    def test_integral_indefinida(self):
        r = self.client.post("/api/integrais", json={"expr": "3*x^2+2*x+1", "tipo": "indefinida"})
        self.assertTrue(r.json["ok"])

    def test_derivada_polinomial(self):
        r = self.client.post("/api/derivadas", json={"expr": "x^3+2*x^2-5*x", "ordem": 1, "ponto": ""})
        self.assertTrue(r.json["ok"])
        self.assertEqual(r.json["ordens"][0]["texto"], "3·x^2 + 4·x - 5")

    def test_somatorio_expandido(self):
        r = self.client.post("/api/derivadas", json={"expr": "1*x^1+2*x^2+3*x^3", "ordem": 1, "ponto": "1"})
        self.assertTrue(r.json["ok"])

    def test_raiz_enesima_e_log_outra_base(self):
        for expr in ("x^(1/3)", "log(x)/log(10)", "(x+1)^(1/2)", "50/100*x"):
            with self.subTest(expr=expr):
                r = self.client.post("/api/funcoes", json={"funcoes": [expr]})
                self.assertEqual(r.status_code, 200, r.json)


if __name__ == "__main__":
    unittest.main()
