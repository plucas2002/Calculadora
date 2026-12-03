// Testes do teclado matemático (sem navegador):  node --test tests/
const test = require("node:test");
const assert = require("node:assert/strict");
const T = require("../static/teclado.js");

const pb = T.paraBackend;
const tem = (html, trecho) => assert.ok(html.includes(trecho), `esperava “${trecho}” em ${html}`);

test("álgebra comum passa direto, sem nenhuma alteração", () => {
  for (const s of ["x^2+3x+5", "(x^2-9)/(x-3)", "sqrt(x^2+4)", "e^(2x)+3x^2", "sen(x)/x", "2x", "3(x+1)", "1,5*x", "oo", "-oo", "", "y+1"]) {
    assert.equal(pb(s), s);
  }
});

test("apresentação: fração, expoente e raiz", () => {
  let h = T.renderizar("(x^2-9)/(x-3)").html;
  tem(h, 'class="m-frac"'); tem(h, 'class="m-num"'); tem(h, 'class="m-den"'); tem(h, "m-sup");
  h = T.renderizar("sqrt(x^2+4)").html;
  tem(h, "m-rad"); tem(h, "m-rb");
  h = T.renderizar("e^(2x)+3x^2").html;
  assert.equal((h.match(/m-sup/g) || []).length, 2);
  tem(T.renderizar("sen(x)").html, "sen");
  tem(T.renderizar("pi").html, "π");
  tem(T.renderizar("(□)/(□)").html, "m-ph");
});

test("apresentação: lim, integral, derivada, somatório", () => {
  tem(T.renderizar("lim_(x→0) (sen(x)/x)").html, "m-lim");
  const i = T.renderizar("∫(3x^2+2x+1) dx").html;
  tem(i, "m-int"); tem(i, "m-dx");
  tem(T.renderizar("d/dx(x^3+2x^2-5x)").html, "m-frac");
  tem(T.renderizar("Σ_(k=1)^(5) k").html, "m-big");
});

test("expressão incompleta não quebra a prévia", () => {
  for (const s of ["(x+", "sen(", "lim_(x→", "x^", "sen x"]) {
    const r = T.renderizar(s);
    assert.ok(r.erro, s);
  }
  assert.ok(T.renderizar("").vazio);
});

test("conversão: colchetes, módulo, porcentagem, igual", () => {
  assert.equal(pb("[x+1]*2"), "(x+1)*2");
  assert.equal(pb("|x-2|"), "abs(x-2)");
  assert.equal(pb("50%"), "50/100");
  assert.equal(pb("y = x^2+1"), "x^2+1");
  assert.equal(pb("f(x)=2x"), "2*x");
  assert.throws(() => pb("x^2 = 4"), /não é usado aqui/);
});

test("conversão: raízes e logaritmos", () => {
  assert.equal(pb("root_(3)(x)"), "x^(1/3)");
  assert.equal(pb("root_(2)(x+1)"), "(x+1)^(1/2)");
  assert.equal(pb("log10(x)"), "log(x)/log(10)");
  assert.equal(pb("log_(2)(x)"), "log(x)/log(2)");
  assert.equal(pb("log_2(x)"), "log(x)/log(2)");
  assert.equal(pb("ln(x)+log(x)"), "ln(x)+log(x)"); // álgebra comum: o servidor já entende
  assert.equal(pb("ln(x)+log10(x)"), "log(x)+log(x)/log(10)");
  assert.equal(pb("arcsen(x)"), "arcsen(x)");            // álgebra comum: passa direto
  assert.equal(pb("arcsen(x)+log10(x)"), "asin(x)+log(x)/log(10)");
});

test("conversão: somatório e produtório (expandidos)", () => {
  assert.equal(pb("Σ_(k=1)^(3) k*x^k"), "1*x^1+2*x^2+3*x^3");
  assert.equal(pb("Π_(k=1)^(3) (x+k)"), "(x+1)*(x+2)*(x+3)");
  assert.equal(pb("2*Σ_(k=1)^(2) k"), "2*(1+2)");
  assert.throws(() => pb("Σ_(k=1)^(oo) k"), /inteiros finitos/);
  assert.throws(() => pb("Σ_(k=1)^(1000) k"), /no máximo/);
  assert.throws(() => pb("Σ_(x=1)^(3) x"), /outra letra/);
});

test("conversão: espaços □ por preencher são recusados", () => {
  assert.throws(() => pb("(□)/(x)"), /Preencha todos/);
});

test("conversão: lim, ∫ e d/dx só valem sozinhos", () => {
  assert.throws(() => pb("1+d/dx(x^2)"), /expressão inteira/);
  assert.throws(() => pb("2*∫(x) dx"), /expressão inteira/);
});

test("roteamento: os testes pedidos", () => {
  assert.equal(T.interpretar("x^2+3x+5"), null);
  assert.deepEqual(T.interpretar("lim_(x→0) (sen(x)/x)"),
    { tipo: "limites", expr: "sin(x)/x", ponto: "0", direcao: "ambos" });
  assert.deepEqual(T.interpretar("lim_(x->0) sen(x)/x"),
    { tipo: "limites", expr: "sin(x)/x", ponto: "0", direcao: "ambos" });
  assert.deepEqual(T.interpretar("∫(3x^2+2x+1) dx"),
    { tipo: "integrais", expr: "3*x^2+2*x+1", definida: false });
  assert.deepEqual(T.interpretar("d/dx(x^3+2x^2-5x)"),
    { tipo: "derivadas", expr: "x^3+2*x^2-5*x", ordem: 1 });
});

test("roteamento: lados do limite, infinito, integral definida, ordem", () => {
  assert.equal(T.interpretar("lim_(x→0+) (1/x)").direcao, "direita");
  assert.equal(T.interpretar("lim_(x→2-) (1/(x-2))").direcao, "esquerda");
  assert.equal(T.interpretar("lim_(x→0^+) 1/x").direcao, "direita");
  assert.equal(T.interpretar("lim_(x→-1) (x^2)").ponto, "-1");
  assert.equal(T.interpretar("lim_(x→∞) (2x+1)/(x-3)").ponto, "oo");
  assert.equal(T.interpretar("lim_(x→-∞) (1/x)").ponto, "-oo");
  assert.deepEqual(T.interpretar("∫_(0)^(3) x^2 dx"),
    { tipo: "integrais", expr: "x^2", definida: true, a: "0", b: "3" });
  assert.deepEqual(T.interpretar("∫_(0)^(pi) sen(x) dx"),
    { tipo: "integrais", expr: "sin(x)", definida: true, a: "0", b: "pi" });
  assert.equal(T.interpretar("d^2/dx^2(x^4)").ordem, 2);
  assert.equal(T.interpretar("d²/dx²(x^4)").ordem, 2);
  assert.throws(() => T.interpretar("d^6/dx^6(x^8)"), /ordem de 1 a 5/);
  assert.throws(() => T.interpretar("∫(x^2)"), /dx/);
  assert.throws(() => T.interpretar("lim_(y→0) (y)"), /variável x/);
});

test("teclado: fração, potência, raiz e seleção", () => {
  const frac = T.ESTRUTURAS.find((t) => t.id === "frac");
  let r = T.inserir("", 0, 0, frac);
  assert.deepEqual(r, { valor: "(□)/(□)", ini: 1, fim: 2 });
  // com seleção, o trecho vira numerador
  r = T.inserir("x^2-9", 0, 5, frac);
  assert.equal(r.valor, "(x^2-9)/(□)");
  assert.equal(r.valor.slice(r.ini, r.fim), "□");
  // respeita a posição do cursor
  const pot = T.ESTRUTURAS.find((t) => t.id === "pot");
  r = T.inserir("3x+5", 2, 2, pot);
  assert.equal(r.valor, "3x^(□)+5");
  const raiz = T.ESTRUTURAS.find((t) => t.id === "raiz");
  assert.equal(T.inserir("x+4", 0, 3, raiz).valor, "sqrt(x+4)");
  // sem espaço a preencher, o cursor fica depois do que entrou
  const pi = T.ESTRUTURAS.find((t) => t.id === "pi");
  assert.deepEqual(T.inserir("2", 1, 1, pi), { valor: "2pi", ini: 3, fim: 3 });
});

test("teclado: apagar, avançar e mover", () => {
  assert.equal(T.apagar("x^2", 3, 3).valor, "x^");
  assert.equal(T.apagar("sen()", 4, 4).valor, "sen");        // apaga o par vazio
  assert.equal(T.apagar("abc", 0, 0).valor, "abc");
  assert.equal(T.apagar("abcd", 1, 3).valor, "ad");           // seleção
  assert.deepEqual(T.avancar("(□)/(□)", 1, 2), { ini: 5, fim: 6 });
  assert.deepEqual(T.avancar("(□)/(x)", 1, 2), { ini: 3, fim: 3 });   // sai do parêntese
  assert.deepEqual(T.avancar("x^(3)+1", 4, 4), { ini: 5, fim: 5 });
  assert.deepEqual(T.avancar("2x+1", 1, 1), { ini: 4, fim: 4 });       // nada pela frente: vai ao fim
  assert.deepEqual(T.mover("abc", 1, 1, 1), { ini: 2, fim: 2 });
  assert.deepEqual(T.mover("abc", 0, 0, -1), { ini: 0, fim: 0 });
});

test("todas as teclas têm função definida", () => {
  for (const t of [...T.ESTRUTURAS, ...T.NUMERICO]) {
    assert.ok(t.acao || typeof t.t === "string", t.id);
    assert.ok(t.aria, t.id);
  }
  const ids = [...T.ESTRUTURAS, ...T.NUMERICO].map((t) => t.id);
  assert.equal(new Set(ids).size, ids.length, "ids repetidos");
});

test("todo modelo de inserção gera texto que o leitor entende (ou só tem □ a preencher)", () => {
  for (const t of T.ESTRUTURAS) {
    if (!t.t) continue;
    for (const modelo of [t.t, t.ts && t.ts.replace("{s}", "x")].filter(Boolean)) {
      // o preenchimento dos □ por um valor simples deve resultar em expressão válida
      const preenchido = modelo.replace(/□/g, "1");
      if (/^(dx|→|\^|\))/.test(preenchido)) continue; // fragmentos que só fazem sentido dentro de outra estrutura
      const r = T.renderizar(`x${preenchido === "^2" || preenchido.startsWith("^") ? "" : "+"}${preenchido}`);
      assert.ok(r.html, `${t.id}: ${modelo} -> ${r.erro}`);
    }
  }
});
