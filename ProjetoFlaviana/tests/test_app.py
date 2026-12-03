import unittest

import sympy as sp
import app


class ParserTests(unittest.TestCase):
    def test_portuguese_aliases_and_implicit_multiplication(self):
        self.assertEqual(app.ler("2x + sen(x)"), 2 * app.X + sp.sin(app.X))
        self.assertEqual(app.ler("raiz(x^2)"), sp.sqrt(app.X**2))

    def test_constants(self):
        self.assertEqual(app.ler("pi"), sp.pi)
        self.assertEqual(app.ler("e^x"), sp.exp(app.X))

    def test_rejects_python_code_and_attributes(self):
        for expr in ("__import__(x)", "x.__class__", "open(x)", "[x]"):
            with self.subTest(expr=expr), self.assertRaises(ValueError):
                app.ler(expr)


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()

    def test_limit_sin_x_over_x(self):
        r = self.client.post("/api/limites", json={
            "expr": "sen(x)/x", "ponto": "0", "direcao": "ambos"
        })
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json["valor"], "1")

    def test_derivative_polynomial(self):
        r = self.client.post("/api/derivadas", json={
            "expr": "x^3", "ordem": 2, "ponto": "2"
        })
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json["ordens"][1]["texto"], "6·x")

    def test_definite_integral(self):
        r = self.client.post("/api/integrais", json={
            "expr": "x^2", "tipo": "definida", "a": "0", "b": "3"
        })
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json["valor"], "9")

    def test_function_analysis_has_image_and_curvature(self):
        r = self.client.post("/api/funcoes", json={"funcoes": ["x^2"]})
        self.assertEqual(r.status_code, 200)
        a = r.json["analises"][0]
        self.assertIn("imagem", a)
        self.assertIn("concavidade_para_cima", a)


if __name__ == "__main__":
    unittest.main()
