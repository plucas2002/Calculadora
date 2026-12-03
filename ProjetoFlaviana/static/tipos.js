/* Tipos de função: fórmula geral, exemplo, coeficientes e geração da expressão.
 *
 * Este arquivo só monta o TEXTO da expressão (na sintaxe que o servidor já entende);
 * quem calcula, classifica e analisa continua sendo o app.py. Funciona no navegador
 * (window.TiposFuncao) e no Node (module.exports), para poder ser testado sem navegador.
 */
(function (global) {
  "use strict";

  const SUBS = "₀₁₂₃₄₅₆₇₈₉";
  const sub = (n) => String(n).split("").map((d) => SUBS[+d]).join("");

  /* ---------- leitura de números digitados ---------- */
  // Aceita 2, -1,5, .5, 1/2, e, pi (π). Devolve null se não for um desses.
  function lerNumero(texto) {
    const t = String(texto ?? "").trim().replace(/\s+/g, "").replace(/−/g, "-").replace(/,/g, ".");
    if (!t) return null;
    let m = /^([+-]?)(e|pi|π)$/i.exec(t);
    if (m) {
      const nome = m[2].toLowerCase() === "e" ? "e" : "pi";
      const v = nome === "e" ? Math.E : Math.PI;
      return montar(m[1] === "-" ? -v : v, nome, nome, false);
    }
    m = /^([+-]?)(\d+(?:\.\d+)?|\.\d+)$/.exec(t);
    if (m) {
      const abs = parseFloat(m[2]);
      const txt = String(abs);
      return montar(m[1] === "-" ? -abs : abs, txt, txt, true);
    }
    m = /^([+-]?)(\d+(?:\.\d+)?)\/(\d+(?:\.\d+)?)$/.exec(t);
    if (m) {
      const num = parseFloat(m[2]), den = parseFloat(m[3]);
      if (den === 0) return null;
      const inner = `${num}/${den}`;
      return montar(m[1] === "-" ? -(num / den) : num / den, `(${inner})`, inner, true);
    }
    return null;
  }
  function montar(valor, absTxt, inner, simples) {
    const v = Object.is(valor, -0) ? 0 : valor;
    return { valor: v, neg: v < 0, abs: Math.abs(v), absTxt, inner, simples };
  }

  /* ---------- montagem de texto ---------- */
  function monomio(n, pot) {
    if (pot === 0) return n.absTxt;
    const x = pot === 1 ? "x" : `x^${pot}`;
    const c = n.abs === 1 ? "" : n.absTxt + (n.simples ? "" : "*");
    return c + x;
  }
  // pares = [[número, potência], ...] do maior para o menor grau; coeficiente 0 some.
  function poli(pares) {
    const partes = pares.filter(([n]) => n.valor !== 0).map(([n, p]) => ({ neg: n.neg, txt: monomio(n, p) }));
    if (!partes.length) return "0";
    return partes.map((p, i) => (i === 0 ? (p.neg ? "-" : "") : p.neg ? " - " : " + ") + p.txt).join("");
  }
  function escala(a, corpo) {
    const s = a.neg ? "-" : "";
    return a.abs === 1 ? s + corpo : `${s}${a.absTxt}*${corpo}`;
  }
  function somaConst(expr, d) {
    return d.valor === 0 ? expr : expr + (d.neg ? " - " : " + ") + d.absTxt;
  }
  const entre = (p) => (/[\s]|^-/.test(p) ? `(${p})` : p);

  /* ---------- definição dos tipos ---------- */
  const P = (id, rot, def, extra = {}) => ({ id, rot, def: String(def), ...extra });

  const TIPOS = [
    {
      id: "linear", nome: "Linear", resumo: "ax",
      formula: "f(x) = ax", descricao: "Reta que passa pela origem (a ≠ 0).",
      params: [P("a", "a", 2)],
      expr: (N) => poli([[N.a, 1]]),
      avisos: (N) => (N.a.valor === 0 ? ["Com a = 0 a função deixa de ser linear: vira a constante 0."] : []),
    },
    {
      id: "afim", nome: "Afim", resumo: "ax + b",
      formula: "f(x) = ax + b", descricao: "Reta de coeficiente angular a e coeficiente linear b (a ≠ 0).",
      params: [P("a", "a", 2), P("b", "b", 1)],
      expr: (N) => poli([[N.a, 1], [N.b, 0]]),
      avisos: (N) => (N.a.valor === 0 ? ["Com a = 0 a função deixa de ser afim: vira uma constante."] : []),
    },
    {
      id: "quadratica", nome: "Quadrática", resumo: "ax² + bx + c",
      formula: "f(x) = ax² + bx + c", descricao: "Parábola (a ≠ 0).",
      params: [P("a", "a", 1), P("b", "b", -4), P("c", "c", 3)],
      expr: (N) => poli([[N.a, 2], [N.b, 1], [N.c, 0]]),
      avisos: (N) => (N.a.valor === 0 ? ["Com a = 0 a função deixa de ser quadrática: vira afim ou constante."] : []),
    },
    {
      id: "polinomial", nome: "Polinomial", resumo: "aₙxⁿ + … + a₀",
      formula: "f(x) = aₙxⁿ + … + a₁x + a₀", descricao: "Polinômio de grau n escolhido abaixo (aₙ ≠ 0).",
      extras: [{ id: "grau", rot: "Grau n", def: "3", opcoes: [["3", "3"], ["4", "4"], ["5", "5"], ["6", "6"]] }],
      params: [6, 5, 4, 3, 2, 1, 0].map((k) =>
        P(`c${k}`, `a${sub(k)}`, { 3: 1, 2: -2, 1: -5, 0: 6 }[k] ?? 0, { pot: k, visivel: (cfg) => k <= +cfg.grau })),
      expr: (N, cfg) => poli([6, 5, 4, 3, 2, 1, 0].filter((k) => k <= +cfg.grau).map((k) => [N[`c${k}`], k])),
      avisos: (N, cfg) => (N[`c${cfg.grau}`].valor === 0
        ? [`Com a${sub(cfg.grau)} = 0 o grau efetivo é menor que ${cfg.grau}.`] : []),
    },
    {
      id: "racional", nome: "Racional", resumo: "P(x)/Q(x)",
      formula: "f(x) = P(x) / Q(x)", descricao: "Razão de dois polinômios; Q(x) ≠ 0. P = p₂x² + p₁x + p₀ e Q = q₂x² + q₁x + q₀.",
      params: [P("p2", "p₂", 0), P("p1", "p₁", 1), P("p0", "p₀", 1), P("q2", "q₂", 0), P("q1", "q₁", 1), P("q0", "q₀", -2)],
      erros: (N) => (poli([[N.q2, 2], [N.q1, 1], [N.q0, 0]]) === "0"
        ? ["O denominador Q(x) não pode ser zero: informe pelo menos um coeficiente q diferente de 0."] : []),
      expr: (N) => {
        const num = poli([[N.p2, 2], [N.p1, 1], [N.p0, 0]]);
        const den = poli([[N.q2, 2], [N.q1, 1], [N.q0, 0]]);
        return `${entre(num)}/(${den})`;
      },
      avisos: (N) => {
        const a = [];
        if (poli([[N.p2, 2], [N.p1, 1], [N.p0, 0]]) === "0") a.push("O numerador P(x) é zero: a função é a constante 0.");
        if (N.q2.valor === 0 && N.q1.valor === 0) a.push("Q(x) é constante: a função é, na verdade, um polinômio.");
        return a;
      },
    },
    {
      id: "raiz", nome: "Raiz", resumo: "√x",
      formula: "f(x) = √x", descricao: "Forma geral usada aqui: a·√(bx + c) + d. Com a = b = 1 e c = d = 0 é exatamente √x.",
      params: [P("a", "a", 1), P("b", "b", 1), P("c", "c", 0), P("d", "d", 0)],
      expr: (N) => somaConst(escala(N.a, `sqrt(${poli([[N.b, 1], [N.c, 0]])})`), N.d),
      avisos: (N) => (N.a.valor === 0 || N.b.valor === 0
        ? ["Com a = 0 ou b = 0 a função deixa de ser uma raiz de x: vira uma constante."] : []),
    },
    {
      id: "exponencial", nome: "Exponencial", resumo: "aˣ",
      formula: "f(x) = aˣ", descricao: "Base a positiva e diferente de 1. Aceita também e e π (digite e ou pi).",
      params: [P("a", "a (base)", 2)],
      erros: (N) => (N.a.valor <= 0 || N.a.valor === 1
        ? ["A base a precisa ser positiva e diferente de 1."] : []),
      expr: (N) => `${N.a.absTxt}^x`,
    },
    {
      id: "logaritmica", nome: "Logarítmica", resumo: "logₐ(x)",
      formula: "f(x) = logₐ(x)", descricao: "Base a positiva e diferente de 1; definida para x > 0. Gerada como ln(x)/ln(a).",
      params: [P("a", "a (base)", 2)],
      erros: (N) => (N.a.valor <= 0 || N.a.valor === 1
        ? ["A base a precisa ser positiva e diferente de 1."] : []),
      expr: (N) => (N.a.absTxt === "e" ? "ln(x)" : `ln(x)/ln(${N.a.inner})`),
    },
    {
      id: "trigonometrica", nome: "Trigonométricas", resumo: "sen · cos · tan",
      formula: "f(x) = sen(x), cos(x) ou tan(x)", descricao: "Forma geral usada aqui: a·sen(bx + c) + d (o mesmo vale para cos e tan). Com a = b = 1 e c = d = 0 é a função básica.",
      extras: [{ id: "fn", rot: "Função", def: "sen", opcoes: [["sen", "Seno"], ["cos", "Cosseno"], ["tan", "Tangente"]] }],
      params: [P("a", "a (amplitude)", 1), P("b", "b", 1), P("c", "c", 0), P("d", "d", 0)],
      expr: (N, cfg) => somaConst(escala(N.a, `${cfg.fn}(${poli([[N.b, 1], [N.c, 0]])})`), N.d),
      avisos: (N) => (N.a.valor === 0 || N.b.valor === 0
        ? ["Com a = 0 ou b = 0 a função deixa de ser trigonométrica: vira uma constante."] : []),
    },
  ];

  const porId = (id) => TIPOS.find((t) => t.id === id) || null;

  function configPadrao(id) {
    const t = porId(id);
    const cfg = {};
    (t.extras || []).forEach((e) => { cfg[e.id] = e.def; });
    return cfg;
  }
  function valoresPadrao(id) {
    const v = {};
    porId(id).params.forEach((p) => { v[p.id] = p.def; });
    return v;
  }

  /* Gera a expressão. `valores`: { a: "1", b: "-4" ... } (texto, como digitado).
     Devolve { expr, erro, aviso }: com `erro`, `expr` fica null e nada deve ser escrito no campo. */
  function gerar(id, valores, cfg) {
    const t = porId(id);
    if (!t) return { expr: null, erro: "Tipo de função desconhecido.", aviso: [] };
    cfg = { ...configPadrao(id), ...(cfg || {}) };
    const N = {};
    for (const p of t.params) {
      if (p.visivel && !p.visivel(cfg)) { N[p.id] = lerNumero("0"); continue; }
      const n = lerNumero((valores || {})[p.id]);
      if (!n) return { expr: null, erro: `Coeficiente ${p.rot}: digite um número (ex.: 2, -1,5 ou 1/2).`, aviso: [] };
      N[p.id] = n;
    }
    const erros = t.erros ? t.erros(N, cfg) : [];
    if (erros.length) return { expr: null, erro: erros[0], aviso: [] };
    return { expr: t.expr(N, cfg), erro: null, aviso: t.avisos ? t.avisos(N, cfg) : [] };
  }

  const exemploExpr = (id) => gerar(id, valoresPadrao(id), configPadrao(id)).expr;

  const API = { TIPOS, porId, lerNumero, gerar, configPadrao, valoresPadrao, exemploExpr };
  if (typeof module !== "undefined" && module.exports) module.exports = API;
  else global.TiposFuncao = API;
})(typeof window !== "undefined" ? window : globalThis);
