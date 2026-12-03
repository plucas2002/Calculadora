// Testes do gerador de expressões dos tipos de função (sem navegador): node --test tests/tipos.test.js
const test = require("node:test");
const assert = require("node:assert");
const T = require("../static/tipos.js");

const g = (id, v, c) => T.gerar(id, v, c);

test("quadrática: exemplo do enunciado (a=1, b=-4, c=3)", () => {
  assert.strictEqual(g("quadratica", { a: "1", b: "-4", c: "3" }).expr, "x^2 - 4x + 3");
  assert.strictEqual(T.exemploExpr("quadratica"), "x^2 - 4x + 3");
});

test("coeficientes: zero some, 1 e -1 não aparecem, vírgula decimal e fração", () => {
  assert.strictEqual(g("quadratica", { a: "-1", b: "0", c: "2,5" }).expr, "-x^2 + 2.5");
  assert.strictEqual(g("quadratica", { a: "1/2", b: "0", c: "0" }).expr, "(1/2)x^2");
  assert.strictEqual(g("afim", { a: "-3", b: "-1" }).expr, "-3x - 1");
  assert.strictEqual(g("linear", { a: "1" }).expr, "x");
});

test("todos os tipos têm exemplo válido", () => {
  const esperado = {
    linear: "2x", afim: "2x + 1", quadratica: "x^2 - 4x + 3", polinomial: "x^3 - 2x^2 - 5x + 6",
    racional: "(x + 1)/(x - 2)", raiz: "sqrt(x)", exponencial: "2^x", logaritmica: "ln(x)/ln(2)",
    trigonometrica: "sen(x)",
  };
  assert.deepStrictEqual(T.TIPOS.map((t) => t.id), Object.keys(esperado));
  for (const [id, expr] of Object.entries(esperado)) assert.strictEqual(T.exemploExpr(id), expr, id);
});

test("polinomial respeita o grau escolhido", () => {
  const v = { c6: "9", c5: "9", c4: "1", c3: "0", c2: "0", c1: "0", c0: "-16" };
  assert.strictEqual(g("polinomial", v, { grau: "4" }).expr, "x^4 - 16");
  assert.strictEqual(g("polinomial", { ...v, c3: "2" }, { grau: "3" }).expr, "2x^3 - 16");
});

test("racional: parênteses certos e denominador nulo é recusado", () => {
  assert.strictEqual(g("racional", { p2: "0", p1: "0", p0: "1", q2: "0", q1: "1", q0: "0" }).expr, "1/(x)");
  assert.strictEqual(g("racional", { p2: "1", p1: "0", p0: "-1", q2: "0", q1: "1", q0: "-1" }).expr, "(x^2 - 1)/(x - 1)");
  const r = g("racional", { p2: "0", p1: "1", p0: "1", q2: "0", q1: "0", q0: "0" });
  assert.strictEqual(r.expr, null);
  assert.match(r.erro, /denominador/);
});

test("raiz, exponencial, logarítmica e trigonométricas", () => {
  assert.strictEqual(g("raiz", { a: "2", b: "1", c: "-3", d: "1" }).expr, "2*sqrt(x - 3) + 1");
  assert.strictEqual(g("exponencial", { a: "e" }).expr, "e^x");
  assert.strictEqual(g("exponencial", { a: "1/2" }).expr, "(1/2)^x");
  assert.strictEqual(g("logaritmica", { a: "10" }).expr, "ln(x)/ln(10)");
  assert.strictEqual(g("logaritmica", { a: "e" }).expr, "ln(x)");
  assert.strictEqual(g("trigonometrica", { a: "2", b: "3", c: "-1", d: "1" }, { fn: "cos" }).expr, "2*cos(3x - 1) + 1");
  for (const fn of ["sen", "cos", "tan"]) assert.strictEqual(g("trigonometrica", { a: "1", b: "1", c: "0", d: "0" }, { fn }).expr, `${fn}(x)`);
});

test("entradas inválidas não geram expressão", () => {
  assert.match(g("quadratica", { a: "x", b: "1", c: "1" }).erro, /Coeficiente a/);
  assert.match(g("exponencial", { a: "1" }).erro, /base/);
  assert.match(g("exponencial", { a: "-2" }).erro, /base/);
  assert.match(g("logaritmica", { a: "0" }).erro, /base/);
  assert.strictEqual(g("quadratica", { a: "", b: "1", c: "1" }).expr, null);
});

test("avisos quando o tipo degenera", () => {
  assert.ok(g("quadratica", { a: "0", b: "1", c: "1" }).aviso.length > 0);
  assert.ok(g("linear", { a: "0" }).aviso.length > 0);
  assert.strictEqual(g("quadratica", { a: "1", b: "0", c: "0" }).aviso.length, 0);
});
