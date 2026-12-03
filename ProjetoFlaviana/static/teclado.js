/* Teclado matemático visual
 *
 * Este arquivo só cuida da DIGITAÇÃO e da APRESENTAÇÃO das expressões.
 * O cálculo continua inteiro no servidor (app.py): aqui o texto digitado é
 * convertido para a mesma sintaxe linear que o servidor já entende.
 *
 *  - léxico + parser  : lê o texto do campo (x^2, (a)/(b), lim_(x→0) …)
 *  - renderização     : desenha frações, expoentes, raízes, ∫, Σ… (HTML + CSS)
 *  - paraBackend      : texto do campo -> texto aceito pelo servidor
 *  - interpretar      : reconhece lim, ∫ e d/dx para levar ao módulo certo
 *  - teclado          : botões que inserem no campo, na posição do cursor
 *
 * Sem dependências externas. Também roda no Node (testes em tests/).
 */
(function (global) {
  "use strict";

  const PH = "□"; // espaço a preencher

  /* ======================================================================
     1. Léxico
     ====================================================================== */
  const FUNCOES = {
    sen: "sin", sin: "sin", cos: "cos", tg: "tan", tan: "tan", sec: "sec",
    cossec: "csc", csc: "csc", cotg: "cot", cot: "cot",
    arcsen: "asin", arcsin: "asin", asin: "asin", arccos: "acos", acos: "acos",
    arctg: "atan", arctan: "atan", atan: "atan",
    sinh: "sinh", cosh: "cosh", tanh: "tanh", asinh: "asinh", acosh: "acosh", atanh: "atanh",
    exp: "exp", ln: "log", log: "log", sqrt: "sqrt", raiz: "sqrt",
    abs: "abs", modulo: "abs", sign: "sign", gamma: "gamma",
    erf: "erf", erfi: "erfi", ei: "ei", li: "li", si: "si", ci: "ci",
  };
  const SO_COM_PARENTESE = new Set(["erf", "erfi", "ei", "li", "si", "ci"]);
  const NOME_EXIBIDO = {
    sin: "sen", tan: "tg", cot: "cotg", csc: "cossec", asin: "arcsen",
    acos: "arccos", atan: "arctg", log: "ln",
  };
  const PALAVRAS = [
    ...Object.keys(FUNCOES), "pi", "oo", "inf", "lim", "sum", "prod", "int", "root", "dx",
  ].sort((a, b) => b.length - a.length);

  const SUP = { "⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4", "⁵": "5", "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9" };
  const RE_DERIV = /^d(?:\^\(?(\d+)\)?|([²³⁴⁵⁶⁷⁸⁹]))?\s*\/\s*dx(?:\^\(?\d+\)?|[²³⁴⁵⁶⁷⁸⁹])?/i;
  const RE_NUM = /^(\d+(?:[.,]\d+)?|[.,]\d+)/;

  function erro(msg) { return new Error(msg); }

  function tokenizar(src) {
    const s = String(src);
    const toks = [];
    let i = 0;
    const add = (t, v, raw, extra) => toks.push(Object.assign({ t, v, raw: raw ?? String(v), pos: i }, extra));

    while (i < s.length) {
      const c = s[i];
      if (/\s/.test(c)) { i++; continue; }

      let m = RE_DERIV.exec(s.slice(i));
      if (m) {
        const n = m[1] ? Number(m[1]) : m[2] ? Number(SUP[m[2]] || { "⁴": 4, "⁵": 5 }[m[2]] || 1) : 1;
        add("ddx", n, m[0]);
        i += m[0].length;
        continue;
      }

      m = RE_NUM.exec(s.slice(i));
      if (m) {
        add("num", m[1].replace(",", "."), m[1]);
        i += m[1].length;
        continue;
      }

      if (SUP[c] !== undefined) {
        let d = "";
        const ini = i;
        while (i < s.length && SUP[s[i]] !== undefined) d += SUP[s[i++]];
        i = ini;
        add("op", "^", "^");
        add("num", d, d);
        i = ini + d.length;
        continue;
      }
      if (c === "⁺" || c === "⁻") { add("op", "^", "^"); add("op", c === "⁺" ? "+" : "-", c); i++; continue; }

      m = /^[A-Za-z]+/.exec(s.slice(i));
      if (m) {
        const corrida = m[0].toLowerCase();
        let j = 0, extra = 0;
        while (j < corrida.length) {
          const resto = corrida.slice(j);
          const fim = i + j;
          const nome = PALAVRAS.find((p) =>
            resto.startsWith(p) && (!SO_COM_PARENTESE.has(p) || s[fim + p.length] === "("));
          if (!nome) {
            const letra = resto[0];
            if (letra === "e") add("const", "e", "e");
            else add("var", letra, letra);
            j++;
            continue;
          }
          const ehFim = j + nome.length === corrida.length;
          if (nome === "log" && ehFim) {
            const mm = /^(\d+)(?=\()/.exec(s.slice(i + corrida.length));
            if (mm) { add("logb", Number(mm[1]), "log" + mm[1]); extra = mm[1].length; j += nome.length; continue; }
          }
          if (nome === "pi") add("const", "pi", "pi");
          else if (nome === "oo" || nome === "inf") add("const", "oo", nome);
          else if (nome === "lim") add("lim", "lim", nome);
          else if (nome === "sum") add("sum", "sum", nome);
          else if (nome === "prod") add("prod", "prod", nome);
          else if (nome === "int") add("int", "int", nome);
          else if (nome === "root") add("root", "root", nome);
          else if (nome === "dx") add("dx", "dx", nome);
          else add("func", FUNCOES[nome], nome);
          j += nome.length;
        }
        i += corrida.length + extra;
        continue;
      }

      if (c === "π") { add("const", "pi", c); i++; continue; }
      if (c === "∞") { add("const", "oo", c); i++; continue; }
      if (c === "Σ" || c === "∑") { add("sum", "sum", c); i++; continue; }
      if (c === "Π" || c === "∏") { add("prod", "prod", c); i++; continue; }
      if (c === "∫") { add("int", "int", c); i++; continue; }
      if (c === "√") { add("func", "sqrt", c); i++; continue; }
      if (c === "→") { add("arrow", "→", c); i++; continue; }
      if (c === "-" && s[i + 1] === ">") { add("arrow", "→", "->"); i += 2; continue; }
      if (c === "−" || c === "–" || c === "-") { add("op", "-", c); i++; continue; }
      if (c === "×" || c === "·" || c === "⋅" || c === "*") { add("op", "*", c); i++; continue; }
      if (c === "÷" || c === "/") { add("op", "/", c); i++; continue; }
      if ("+^()[]|=%_".includes(c)) { add("op", c, c); i++; continue; }
      if (c === PH) { add("ph", PH, PH); i++; continue; }
      throw erro(`Não reconheço o símbolo “${c}”.`);
    }
    return toks;
  }

  /* ======================================================================
     2. Parser (descida recursiva) -> árvore
     ====================================================================== */
  const num = (v) => ({ k: "num", v: String(v), raw: String(v) });
  const bin = (op, a, b, imp) => ({ k: "bin", op, a, b, imp: !!imp });
  const chamada = (f, a) => ({ k: "call", f, a });

  function parse(texto) {
    const toks = tokenizar(texto);
    let i = 0;
    let barras = 0;

    const olhar = () => toks[i];
    const proximo = () => toks[i++];
    const ehOp = (t, v) => !!t && t.t === "op" && t.v === v;
    const inesperado = (t) => {
      if (!t) return erro("A expressão está incompleta.");
      if (t.t === "op" && (t.v === ")" || t.v === "]")) return erro(`Há um “${t.v}” sobrando.`);
      if (t.t === "dx") return erro("O “dx” só aparece no fim de uma integral.");
      return erro(`Não entendi “${t.raw}” neste ponto.`);
    };
    const esperar = (v, msg) => {
      const t = olhar();
      if (!ehOp(t, v)) throw msg ? erro(msg) : (t ? inesperado(t) : erro(`Falta fechar com “${v}”.`));
      i++;
    };
    const esperarTipo = (tipo, msg) => {
      const t = olhar();
      if (!t || t.t !== tipo) throw erro(msg);
      i++;
      return t;
    };

    function comecaFator(t) {
      if (!t) return false;
      if (["num", "var", "const", "func", "logb", "root", "ph", "sum", "prod", "int", "ddx", "lim"].includes(t.t)) return true;
      if (t.t === "op") return t.v === "(" || t.v === "[" || (t.v === "|" && barras === 0);
      return false;
    }

    function expr() {
      let a = termo();
      for (;;) {
        const t = olhar();
        if (ehOp(t, "+") || ehOp(t, "-")) { i++; a = bin(t.v, a, termo()); } else break;
      }
      return a;
    }

    function termo() {
      let a = unario();
      for (;;) {
        const t = olhar();
        if (ehOp(t, "*")) { i++; a = bin("*", a, unario()); }
        else if (ehOp(t, "/")) { i++; a = bin("/", a, unario()); }
        else if (comecaFator(t)) a = bin("*", a, potencia(), true);
        else break;
      }
      return a;
    }

    function unario() {
      const t = olhar();
      if (ehOp(t, "-")) { i++; return { k: "neg", a: unario() }; }
      if (ehOp(t, "+")) { i++; return unario(); }
      return potencia();
    }

    function potencia() {
      const base = pos();
      if (ehOp(olhar(), "^")) { i++; return bin("^", base, expoente()); }
      return base;
    }

    function expoente() {
      const t = olhar();
      if (ehOp(t, "-")) { i++; return { k: "neg", a: expoente() }; }
      if (ehOp(t, "+")) { i++; return expoente(); }
      return potencia();
    }

    function pos() {
      let a = atomo();
      while (ehOp(olhar(), "%")) { i++; a = { k: "pct", a }; }
      return a;
    }

    function grupo() {
      const abre = proximo().v;
      const fecha = abre === "(" ? ")" : "]";
      if (ehOp(olhar(), fecha)) throw erro(`Há “${abre}${fecha}” vazio.`);
      const guardado = barras;
      barras = 0;
      const a = expr();
      if (!ehOp(olhar(), fecha)) throw olhar() ? inesperado(olhar()) : erro(`Falta fechar o “${abre}”.`);
      i++;
      barras = guardado;
      return { k: "group", a, br: abre };
    }

    // argumento simples de índice/limite: (expr) ou um átomo
    function argumentoCurto() {
      const t = olhar();
      if (ehOp(t, "(")) return grupo().a;
      return atomo();
    }

    function argumentoDeFuncao(nome) {
      if (!ehOp(olhar(), "(")) {
        throw erro(`Use parênteses depois de “${nome}”, por exemplo ${nome}(x).`);
      }
      return grupo().a;
    }

    function atomo() {
      const t = olhar();
      if (!t) throw erro("A expressão está incompleta.");
      switch (t.t) {
        case "num": i++; return { k: "num", v: t.v, raw: t.raw };
        case "var": i++; return { k: "var", v: t.v };
        case "const": i++; return { k: "const", v: t.v };
        case "ph": i++; return { k: "ph" };
        case "func": {
          i++;
          if (t.raw === "√" && !ehOp(olhar(), "(")) return chamada("sqrt", pos());
          if (t.v === "log" && ehOp(olhar(), "_")) {
            i++;
            const b = argumentoCurto();
            return { k: "logb", b, a: argumentoDeFuncao("log") };
          }
          return chamada(t.v, argumentoDeFuncao(t.raw));
        }
        case "logb": i++; return { k: "logb", b: num(t.v), a: argumentoDeFuncao("log" + t.v) };
        case "root": {
          i++;
          esperar("_", "Escreva a raiz assim: root_(n)(x).");
          const n = argumentoCurto();
          return { k: "root", n, a: argumentoDeFuncao("root_(n)") };
        }
        case "lim": return limite();
        case "sum":
        case "prod": return somatorio();
        case "int": return integral();
        case "ddx": return derivada();
        case "dx": throw inesperado(t);
        case "op":
          if (t.v === "(" || t.v === "[") return grupo();
          if (t.v === "|") {
            i++;
            barras++;
            const a = expr();
            if (!ehOp(olhar(), "|")) throw erro("Falta fechar o valor absoluto com “|”.");
            i++;
            barras--;
            return { k: "call", f: "abs", bars: true, a };
          }
          throw inesperado(t);
        default: throw inesperado(t);
      }
    }

    function limite() {
      i++; // lim
      esperar("_", "Escreva o limite assim: lim_(x→0) f(x).");
      esperar("(", "Escreva o limite assim: lim_(x→0) f(x).");
      const v = esperarTipo("var", "Escreva o limite assim: lim_(x→0) f(x).");
      esperarTipo("arrow", "Falta a seta (→) em lim_(x→a).");
      // procura o ")" que fecha o subscrito para detectar o lado (0+ / 0-)
      let j = i, prof = 1;
      for (; j < toks.length; j++) {
        if (ehOp(toks[j], "(") || ehOp(toks[j], "[")) prof++;
        else if (ehOp(toks[j], ")") || ehOp(toks[j], "]")) { prof--; if (prof === 0) break; }
      }
      if (j >= toks.length) throw erro("Falta fechar o parêntese do limite.");
      let dir = 0;
      const ult = toks[j - 1], pen = toks[j - 2];
      if (j - 1 >= i && (ehOp(ult, "+") || ehOp(ult, "-"))) {
        if (pen && j - 2 >= i && ehOp(pen, "^")) { dir = ult.v === "+" ? 1 : -1; toks.splice(j - 2, 2); }
        else if (pen && j - 2 >= i && ["num", "var", "const", "ph"].includes(pen.t)) { dir = ult.v === "+" ? 1 : -1; toks.splice(j - 1, 1); }
        else if (pen && j - 2 >= i && (ehOp(pen, ")") || ehOp(pen, "]"))) { dir = ult.v === "+" ? 1 : -1; toks.splice(j - 1, 1); }
      }
      const para = expr();
      esperar(")", "Falta fechar o parêntese do limite.");
      return { k: "lim", v: v.v, to: para, dir, a: expr() };
    }

    function somatorio() {
      const t = proximo();
      const sim = t.v;
      const ajuda = `Escreva assim: ${sim === "sum" ? "Σ" : "Π"}_(k=1)^(5) k`;
      esperar("_", ajuda);
      esperar("(", ajuda);
      const idx = esperarTipo("var", ajuda);
      esperar("=", ajuda);
      const lo = expr();
      esperar(")", ajuda);
      esperar("^", ajuda);
      const hi = argumentoCurto();
      return { k: sim, idx: idx.v, lo, hi, a: termo() };
    }

    function integral() {
      i++; // ∫
      let lo = null, hi = null;
      if (ehOp(olhar(), "_")) {
        i++;
        lo = argumentoCurto();
        esperar("^", "A integral definida é escrita assim: ∫_(a)^(b) f dx.");
        hi = argumentoCurto();
      }
      const a = expr();
      if (!olhar() || olhar().t !== "dx") throw erro("Falta o “dx” no fim da integral.");
      i++;
      return { k: "int", lo, hi, a };
    }

    function derivada() {
      const t = proximo();
      let corpo;
      if (ehOp(olhar(), "(") || ehOp(olhar(), "[")) corpo = grupo().a;
      else corpo = termo();
      return { k: "deriv", n: t.v, a: corpo };
    }

    if (!toks.length) throw erro("Digite uma expressão.");
    let raiz = expr();
    if (ehOp(olhar(), "=")) { i++; raiz = { k: "eq", a: raiz, b: expr() }; }
    if (i < toks.length) throw inesperado(olhar());
    return raiz;
  }

  /* ======================================================================
     3. Apresentação (HTML + CSS)
     ====================================================================== */
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const sinalMenos = "−";

  function alto(n) {
    switch (n.k) {
      case "bin": return n.op === "/" || (n.op === "^" ? alto(n.a) : alto(n.a) || alto(n.b));
      case "group": case "neg": case "pct": return alto(n.a);
      case "call": return n.f === "sqrt" || alto(n.a);
      case "root": case "sum": case "prod": case "int": case "lim": case "deriv": case "logb": return true;
      case "eq": return alto(n.a) || alto(n.b);
      default: return false;
    }
  }

  function par(interno, br, tall) {
    const [a, f] = br === "[" ? ["[", "]"] : ["(", ")"];
    const cls = tall ? "m-par m-alta" : "m-par";
    return `<span class="${cls}">${a}</span>${interno}<span class="${cls}">${f}</span>`;
  }
  const sem = (n) => (n.k === "group" ? n.a : n); // tira parênteses externos
  const sup = (h) => `<span class="m-sup">${h}</span>`;
  const sub = (h) => `<span class="m-sub">${h}</span>`;

  function html(n) {
    switch (n.k) {
      case "num": return `<span class="m-n">${esc(n.raw)}</span>`;
      case "var": return `<i class="m-v">${esc(n.v)}</i>`;
      case "const":
        return n.v === "pi" ? '<span class="m-c">π</span>' : n.v === "oo" ? '<span class="m-c">∞</span>' : '<i class="m-v">e</i>';
      case "ph": return `<span class="m-ph">${PH}</span>`;
      case "neg": return `<span class="m-op m-un">${sinalMenos}</span>${html(n.a)}`;
      case "group": return par(html(n.a), n.br, alto(n.a));
      case "pct": return `${html(n.a)}<span class="m-op">%</span>`;
      case "eq": return `${html(n.a)}<span class="m-op m-eq">=</span>${html(n.b)}`;
      case "bin":
        if (n.op === "+") return `${html(n.a)}<span class="m-op m-bi">+</span>${html(n.b)}`;
        if (n.op === "-") return `${html(n.a)}<span class="m-op m-bi">${sinalMenos}</span>${html(n.b)}`;
        if (n.op === "*") return n.imp ? html(n.a) + html(n.b) : `${html(n.a)}<span class="m-op">·</span>${html(n.b)}`;
        if (n.op === "/") {
          return `<span class="m-frac"><span class="m-num">${html(sem(n.a))}</span><span class="m-den">${html(sem(n.b))}</span></span>`;
        }
        return `${html(n.a)}${sup(html(sem(n.b)))}`;
      case "call":
        if (n.f === "abs") {
          const t = alto(n.a);
          return `<span class="m-bar${t ? " m-alta" : ""}">|</span>${html(n.a)}<span class="m-bar${t ? " m-alta" : ""}">|</span>`;
        }
        if (n.f === "sqrt") return `<span class="m-rad"><span class="m-rs">√</span><span class="m-rb">${html(n.a)}</span></span>`;
        return `<span class="m-fn">${esc(NOME_EXIBIDO[n.f] || n.f)}</span>${par(html(n.a), "(", alto(n.a))}`;
      case "logb":
        return `<span class="m-fn">log</span>${sub(html(sem(n.b)))}${par(html(n.a), "(", alto(n.a))}`;
      case "root":
        return `<span class="m-rad"><span class="m-ri">${html(n.n)}</span><span class="m-rs">√</span><span class="m-rb">${html(n.a)}</span></span>`;
      case "lim": {
        const lado = n.dir === 1 ? "<sup>+</sup>" : n.dir === -1 ? `<sup>${sinalMenos}</sup>` : "";
        return `<span class="m-lim"><span class="m-lim-nome">lim</span><span class="m-lim-sub"><i class="m-v">${esc(n.v)}</i>→${html(n.to)}${lado}</span></span><span class="m-corpo">${html(n.a)}</span>`;
      }
      case "sum":
      case "prod":
        return `<span class="m-big"><span class="m-big-top">${html(n.hi)}</span><span class="m-big-sym">${n.k === "sum" ? "Σ" : "Π"}</span><span class="m-big-bot"><i class="m-v">${esc(n.idx)}</i>=${html(n.lo)}</span></span><span class="m-corpo">${html(n.a)}</span>`;
      case "int": {
        const lim = n.lo ? `<span class="m-int-lim"><span>${html(n.hi)}</span><span>${html(n.lo)}</span></span>` : "";
        return `<span class="m-int"><span class="m-int-sym">∫</span>${lim}</span><span class="m-corpo">${html(n.a)}</span><span class="m-dx"><i class="m-v">d</i><i class="m-v">x</i></span>`;
      }
      case "deriv": {
        const o = n.n > 1 ? sup(String(n.n)) : "";
        return `<span class="m-frac"><span class="m-num"><i class="m-v">d</i>${o}</span><span class="m-den"><i class="m-v">dx</i>${o}</span></span>${par(html(n.a), "(", alto(n.a))}`;
      }
      default: return "";
    }
  }

  // { html } quando a expressão é legível; { erro } enquanto estiver incompleta
  function renderizar(texto) {
    const t = String(texto ?? "");
    if (!t.trim()) return { vazio: true };
    try {
      return { html: html(parse(t)) };
    } catch (e) {
      return { erro: e.message };
    }
  }

  /* ======================================================================
     4. Texto do campo -> texto que o servidor entende
     ====================================================================== */
  const MSG_ESTRUTURA =
    "O limite (lim), a integral (∫) e a derivada (d/dx) precisam ocupar a expressão inteira: " +
    "digite só eles no campo e use Calcular.";
  const MSG_IGUAL =
    "O sinal = não é usado aqui: digite apenas a função, por exemplo x^2+1 (ou y = x^2+1).";
  const MAX_TERMOS = 60;

  const RE_ESPECIAL = /[[\]|=%□∑Σ∫Π∏√→_⁺⁻⁰¹²³⁴⁵⁶⁷⁸⁹]|->|(?:^|[^a-z])(?:lim|sum|prod|int|root|dx)(?![a-z])|log\d/i;
  const RE_DERIV_SOLTO = /d(?:\^\(?\d+\)?)?\s*\/\s*dx/i;
  function precisaConverter(t) {
    return RE_ESPECIAL.test(t) || RE_DERIV_SOLTO.test(t);
  }

  function avaliarInteiro(n) {
    const v = (function ev(x) {
      switch (x.k) {
        case "num": return Number(x.v);
        case "group": return ev(x.a);
        case "neg": return -ev(x.a);
        case "bin": {
          const a = ev(x.a), b = ev(x.b);
          if (x.op === "+") return a + b;
          if (x.op === "-") return a - b;
          if (x.op === "*") return a * b;
          if (x.op === "/") return a / b;
          return Math.pow(a, b);
        }
        default: throw new Error("x");
      }
    })(n);
    if (!Number.isFinite(v) || Math.abs(v) > 1e6 || Math.round(v) !== v) throw new Error("x");
    return v;
  }

  function substituir(n, nome, valor) {
    if (n === null || typeof n !== "object") return n;
    if (n.k === "var" && n.v === nome) {
      return valor < 0 ? { k: "neg", a: num(-valor) } : num(valor);
    }
    const copia = Array.isArray(n) ? [] : {};
    for (const k of Object.keys(n)) copia[k] = substituir(n[k], nome, valor);
    return copia;
  }

  function expandir(n) {
    const sim = n.k === "sum" ? "Σ" : "Π";
    if (n.idx === "x") throw erro(`No ${sim}, use outra letra para o índice (por exemplo k), pois x é a variável da função.`);
    let lo, hi;
    try { lo = avaliarInteiro(n.lo); hi = avaliarInteiro(n.hi); }
    catch { throw erro(`Os limites do ${sim} precisam ser números inteiros finitos (por exemplo, de 1 até 5).`); }
    if (hi - lo + 1 > MAX_TERMOS) throw erro(`O ${sim} pode ter no máximo ${MAX_TERMOS} termos.`);
    if (hi < lo) return num(n.k === "sum" ? 0 : 1);
    let acc = null;
    for (let k = lo; k <= hi; k++) {
      const termo = { k: "group", a: substituir(n.a, n.idx, k), br: "(" };
      acc = acc === null ? termo : bin(n.k === "sum" ? "+" : "*", acc, termo);
    }
    return acc;
  }

  const enc = (s, p, min) => (p < min ? `(${s})` : s);
  const negativo = (s) => s[0] === "-";

  function emitir(n) {
    switch (n.k) {
      case "num": return [n.v, 5];
      case "var": return [n.v, 5];
      case "const": return [n.v, 5];
      case "ph": throw erro(`Preencha todos os espaços ${PH} antes de calcular.`);
      case "group": return emitir(n.a);
      case "neg": { const [s, p] = emitir(n.a); return ["-" + enc(s, p, 4), 3]; }
      case "call": return [`${n.f}(${emitir(n.a)[0]})`, 5];
      case "logb": return emitir(bin("/", chamada("log", n.a), chamada("log", n.b)));
      case "root": return emitir(bin("^", n.a, bin("/", num(1), n.n)));
      case "pct": return emitir(bin("/", n.a, num(100)));
      case "sum": case "prod": return emitir(expandir(n));
      case "lim": case "int": case "deriv": throw erro(MSG_ESTRUTURA);
      case "eq": throw erro(MSG_IGUAL);
      case "bin": {
        const [a, pa] = emitir(n.a), [b, pb] = emitir(n.b);
        const dir = (min) => (pb < min || negativo(b) ? `(${b})` : b);
        if (n.op === "+") return [`${a}+${dir(1)}`, 1];
        if (n.op === "-") return [`${a}-${dir(2)}`, 1];
        if (n.op === "*") return [`${enc(a, pa, 2)}*${dir(3)}`, 2];
        if (n.op === "/") return [`${enc(a, pa, 2)}/${dir(3)}`, 2];
        return [`${enc(a, pa, 5)}^${pb < 4 || negativo(b) ? `(${b})` : b}`, 4];
      }
      default: throw erro("Expressão não reconhecida.");
    }
  }

  function paraBackend(texto) {
    const t = String(texto ?? "");
    if (!t.trim() || !precisaConverter(t)) return t; // álgebra comum segue direto
    let arv = parse(t);
    if (arv.k === "eq") {
      const e = arv.a;
      const nomeF = e.k === "var" && (e.v === "y" || e.v === "f")
        || (e.k === "bin" && e.imp && e.a.k === "var" && "fgh".includes(e.a.v) && e.b.k === "group"
            && e.b.a.k === "var" && e.b.a.v === "x");
      if (!nomeF) throw erro(MSG_IGUAL);
      arv = arv.b;
    }
    return emitir(arv)[0];
  }

  // Se a expressão é lim, ∫ ou d/dx, diz para qual módulo ela vai
  function interpretar(texto) {
    const t = String(texto ?? "");
    if (!t.trim() || !precisaConverter(t)) return null;
    const n = parse(t);
    if (n.k === "lim") {
      if (n.v !== "x") throw erro("Use a variável x no limite: lim_(x→a).");
      return {
        tipo: "limites", expr: emitir(n.a)[0], ponto: emitir(n.to)[0],
        direcao: n.dir === 1 ? "direita" : n.dir === -1 ? "esquerda" : "ambos",
      };
    }
    if (n.k === "int") {
      const r = { tipo: "integrais", expr: emitir(n.a)[0], definida: !!n.lo };
      if (n.lo) { r.a = emitir(n.lo)[0]; r.b = emitir(n.hi)[0]; }
      return r;
    }
    if (n.k === "deriv") {
      if (n.n > 5) throw erro("A derivada pode ter ordem de 1 a 5.");
      return { tipo: "derivadas", expr: emitir(n.a)[0], ordem: n.n };
    }
    return null;
  }

  /* ======================================================================
     5. Inserção no campo (funções puras, testáveis)
     ====================================================================== */
  // modelo: { t: texto sem seleção, ts: texto quando há seleção ({s} = trecho selecionado) }
  function inserir(valor, ini, fim, modelo) {
    const sel = valor.slice(ini, fim);
    const texto = sel && modelo.ts ? modelo.ts.replace("{s}", sel) : modelo.t;
    const novo = valor.slice(0, ini) + texto + valor.slice(fim);
    const k = texto.indexOf(PH);
    return k >= 0
      ? { valor: novo, ini: ini + k, fim: ini + k + 1 }
      : { valor: novo, ini: ini + texto.length, fim: ini + texto.length };
  }

  function apagar(valor, ini, fim) {
    if (ini !== fim) return { valor: valor.slice(0, ini) + valor.slice(fim), ini, fim: ini };
    if (ini === 0) return { valor, ini, fim };
    const par = valor[ini - 1] === "(" && valor[ini] === ")" || valor[ini - 1] === "[" && valor[ini] === "]";
    const de = ini - 1, ate = par ? ini + 1 : ini;
    return { valor: valor.slice(0, de) + valor.slice(ate), ini: de, fim: de };
  }

  function avancar(valor, ini, fim) {
    const k = valor.indexOf(PH, fim);
    if (k >= 0) return { ini: k, fim: k + 1 };
    // sem espaço a preencher: sai da estrutura atual (passa do próximo fecha-parêntese)
    const m = /[)\]]/.exec(valor.slice(fim));
    const p = m ? fim + m.index + 1 : valor.length;
    return { ini: p, fim: p };
  }

  function mover(valor, ini, fim, passo) {
    if (ini !== fim) { const p = passo < 0 ? ini : fim; return { ini: p, fim: p }; }
    const p = Math.max(0, Math.min(valor.length, ini + passo));
    return { ini: p, fim: p };
  }

  /* ======================================================================
     6. Teclado na página
     ====================================================================== */
  const ph = `<span class="m-ph">${PH}</span>`;
  const I = (s) => `<i class="m-v">${s}</i>`;
  const F = (a, b) => `<span class="m-frac"><span class="m-num">${a}</span><span class="m-den">${b}</span></span>`;
  const RAD = (idx, c) => `<span class="m-rad">${idx ? `<span class="m-ri">${idx}</span>` : ""}<span class="m-rs">√</span><span class="m-rb">${c}</span></span>`;

  const ins = (id, rotulo, aria, t, ts, cls) => ({ id, rotulo, aria, t, ts, cls });
  const acao = (id, rotulo, aria, a, cls) => ({ id, rotulo, aria, acao: a, cls });

  const ESTRUTURAS = [
    ins("frac", F(ph, ph), "Fração", "(□)/(□)", "({s})/(□)"),
    ins("pot", `${I("x")}${sup(I("n"))}`, "Potência", "^(□)", "({s})^(□)"),
    ins("quad", `${I("x")}${sup("2")}`, "Ao quadrado", "^2", "({s})^2"),
    ins("raiz", RAD("", ph), "Raiz quadrada", "sqrt(□)", "sqrt({s})"),
    ins("raizn", RAD(I("n"), ph), "Raiz de índice n", "root_(□)(□)", "root_(□)({s})"),
    ins("abs", `|${I("x")}|`, "Valor absoluto", "abs(□)", "abs({s})"),

    ins("par", `(${ph})`, "Parênteses", "(□)", "({s})"),
    ins("col", `[${ph}]`, "Colchetes", "[□]", "[{s}]"),
    ins("exp", `e${sup(I("x"))}`, "Exponencial", "e^(□)", "e^({s})"),
    ins("ln", "ln", "Logaritmo natural", "ln(□)", "ln({s})"),
    ins("log", "log", "Logaritmo na base 10", "log10(□)", "log10({s})"),
    ins("logb", `log${sub(I("a"))}`, "Logaritmo em outra base", "log_(□)(□)", "log_(□)({s})"),

    ins("sen", "sen", "Seno", "sen(□)", "sen({s})"),
    ins("cos", "cos", "Cosseno", "cos(□)", "cos({s})"),
    ins("tg", "tg", "Tangente", "tg(□)", "tg({s})"),
    ins("sec", "sec", "Secante", "sec(□)", "sec({s})"),
    ins("cossec", "cossec", "Cossecante", "cossec(□)", "cossec({s})"),
    ins("cotg", "cotg", "Cotangente", "cotg(□)", "cotg({s})"),

    ins("asen", `sen${sup("−1")}`, "Arco seno", "arcsen(□)", "arcsen({s})"),
    ins("acos", `cos${sup("−1")}`, "Arco cosseno", "arccos(□)", "arccos({s})"),
    ins("atg", `tg${sup("−1")}`, "Arco tangente", "arctg(□)", "arctg({s})"),
    ins("pi", "π", "Pi", "pi"),
    ins("e", I("e"), "Número de Euler", "e"),
    ins("inf", "∞", "Infinito", "oo"),

    ins("lim", `<span class="m-lim"><span class="m-lim-nome">lim</span><span class="m-lim-sub">${I("x")}→${I("a")}</span></span>`, "Limite", "lim_(x→□) (□)", "lim_(x→□) ({s})", "larga"),
    ins("int", '<span class="m-int-sym">∫</span>', "Integral indefinida", "∫(□) dx", "∫({s}) dx"),
    ins("intd", `<span class="m-int"><span class="m-int-sym">∫</span><span class="m-int-lim"><span>${I("b")}</span><span>${I("a")}</span></span></span>`, "Integral definida", "∫_(□)^(□) (□) dx", "∫_(□)^(□) ({s}) dx"),
    ins("ddx", F(I("d"), I("dx")), "Derivada", "d/dx(□)", "d/dx({s})"),
    ins("d2", F(`${I("d")}${sup("2")}`, `${I("dx")}${sup("2")}`), "Derivada segunda", "d^2/dx^2(□)", "d^2/dx^2({s})"),
    ins("dx", I("dx"), "Diferencial dx", "dx"),

    ins("soma", "Σ", "Somatório", "Σ_(k=□)^(□) (□)", "Σ_(k=□)^(□) ({s})"),
    ins("prod", "Π", "Produtório", "Π_(k=□)^(□) (□)", "Π_(k=□)^(□) ({s})"),
    ins("seta", "→", "Seta", "→"),
    acao("esq", "◀", "Mover o cursor para a esquerda", "esq", "nav"),
    acao("dir", "▶", "Mover o cursor para a direita", "dir", "nav"),
    acao("prox", "⇥", "Ir para o próximo espaço a preencher", "prox", "nav"),
  ];

  const op = "op";
  const NUMERICO = [
    ins("7", "7", "7", "7", null, "dig"), ins("8", "8", "8", "8", null, "dig"), ins("9", "9", "9", "9", null, "dig"),
    ins("div", "÷", "Dividir", "/", null, op), acao("apaga", "⌫", "Apagar", "apagar", "ctl"),
    ins("4", "4", "4", "4", null, "dig"), ins("5", "5", "5", "5", null, "dig"), ins("6", "6", "6", "6", null, "dig"),
    ins("mul", "×", "Multiplicar", "*", null, op), acao("limpa", "AC", "Limpar tudo", "limpar", "ctl"),
    ins("1", "1", "1", "1", null, "dig"), ins("2", "2", "2", "2", null, "dig"), ins("3", "3", "3", "3", null, "dig"),
    ins("sub", "−", "Subtrair", "-", null, op), ins("ap", "(", "Abre parêntese", "(", null),
    ins("0", "0", "0", "0", null, "dig"), ins("vir", ",", "Vírgula", ",", null), ins("pto", ".", "Ponto", ".", null),
    ins("som", "+", "Somar", "+", null, op), ins("fp", ")", "Fecha parêntese", ")", null),
    ins("x", I("x"), "Variável x", "x"), ins("y", I("y"), "Variável y", "y"), ins("z", I("z"), "Variável z", "z"),
    ins("ig", "=", "Igual", "=", null, op), ins("pct", "%", "Porcentagem", "%", null, op),
    acao("ok", "Calcular ⏎", "Calcular", "calcular", "ok"),
  ];

  function iniciarTeclado() {
    const montagem = document.getElementById("mk");
    if (!montagem) return;

    let ultimoCampo = null;
    let semTecladoNativo = false;
    const ativoForm = () => document.querySelector(".painel:not([hidden]) form");
    const campos = () => [...document.querySelectorAll("input[data-math]")];

    function campoAlvo() {
      if (ultimoCampo && ultimoCampo.offsetParent) return ultimoCampo;
      const f = ativoForm();
      return f ? f.querySelector("input[data-math]") : null;
    }

    function botao(t) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "mk-tecla" + (t.cls ? " " + t.cls : "");
      b.dataset.tecla = t.id;
      b.setAttribute("aria-label", t.aria);
      b.title = t.aria;
      b.innerHTML = t.rotulo;
      return b;
    }
    function bloco(titulo, classe, teclas) {
      const d = document.createElement("div");
      d.className = "mk-bloco " + classe;
      d.setAttribute("role", "group");
      d.setAttribute("aria-label", titulo);
      teclas.forEach((t) => d.append(botao(t)));
      return d;
    }

    montagem.innerHTML = `
      <div class="mk-previa" id="mk-previa" aria-live="polite" aria-label="Expressão escrita em notação matemática"></div>
      <div class="mk-barra">
        <span class="mk-dica">Clique nos botões ou use o teclado do computador. <kbd>Tab</kbd> pula para o próximo <span class="m-ph">${PH}</span>.</span>
        <button type="button" class="mk-nativo" id="mk-nativo" aria-pressed="false" title="Em celulares e tablets: esconde o teclado do aparelho para usar só este teclado">Teclado do aparelho: ligado</button>
      </div>
      <div class="mk-corpo"></div>`;
    const corpo = montagem.querySelector(".mk-corpo");
    corpo.append(
      bloco("Estruturas e funções", "mk-estruturas", ESTRUTURAS),
      bloco("Números e operações", "mk-numeros", NUMERICO),
    );

    const previa = montagem.querySelector("#mk-previa");
    function atualizarPrevia() {
      const campo = campoAlvo();
      const r = renderizar(campo ? campo.value : "");
      if (r.vazio) previa.innerHTML = '<span class="mk-vazio">Sua expressão aparece aqui, com frações, expoentes e raízes.</span>';
      else if (r.html) previa.innerHTML = `<span class="mk-math">${r.html}</span>`;
      else {
        previa.innerHTML = `<span class="mk-math mk-cru">${esc(campo.value)}</span><span class="mk-aviso">${esc(r.erro)}</span>`;
      }
    }

    function aplicar(campo, r, comValor) {
      if (comValor !== undefined) campo.value = comValor;
      campo.focus({ preventScroll: true });
      campo.setSelectionRange(r.ini, r.fim);
      campo.dispatchEvent(new Event("input", { bubbles: true }));
    }

    montagem.addEventListener("mousedown", (e) => {
      if (e.target.closest(".mk-tecla")) e.preventDefault(); // mantém o foco no campo
    });
    montagem.addEventListener("click", (e) => {
      const b = e.target.closest(".mk-tecla");
      if (!b) return;
      const campo = campoAlvo();
      if (!campo) return;
      const def = [...ESTRUTURAS, ...NUMERICO].find((t) => t.id === b.dataset.tecla);
      const v = campo.value;
      const ini = campo.selectionStart ?? v.length, fim = campo.selectionEnd ?? ini;
      if (def.acao === "calcular") {
        const f = campo.closest("form");
        if (f) f.requestSubmit();
        return;
      }
      if (def.acao === "limpar") return aplicar(campo, { ini: 0, fim: 0 }, "");
      if (def.acao === "apagar") { const r = apagar(v, ini, fim); return aplicar(campo, r, r.valor); }
      if (def.acao === "prox") return aplicar(campo, avancar(v, ini, fim));
      if (def.acao === "esq") return aplicar(campo, mover(v, ini, fim, -1));
      if (def.acao === "dir") return aplicar(campo, mover(v, ini, fim, 1));
      const r = inserir(v, ini, fim, def);
      aplicar(campo, r, r.valor);
    });

    // teclado físico: Tab pula para o próximo espaço a preencher
    document.addEventListener("keydown", (e) => {
      if (e.key !== "Tab" || e.shiftKey || !e.target.matches || !e.target.matches("input[data-math]")) return;
      const c = e.target, k = c.value.indexOf(PH, c.selectionEnd ?? 0);
      if (k >= 0) { e.preventDefault(); c.setSelectionRange(k, k + 1); }
    });

    document.addEventListener("focusin", (e) => {
      if (e.target.matches && e.target.matches("input[data-math]")) {
        ultimoCampo = e.target;
        if (semTecladoNativo) e.target.setAttribute("inputmode", "none");
        atualizarPrevia();
      }
    });
    document.addEventListener("input", (e) => {
      if (e.target.matches && e.target.matches("input[data-math]")) { ultimoCampo = e.target; atualizarPrevia(); }
    });
    document.addEventListener("click", (e) => {
      if (e.target.closest && e.target.closest(".exemplos")) setTimeout(atualizarPrevia, 0);
    });

    // alternar o teclado do aparelho (celular/tablet)
    const nativo = montagem.querySelector("#mk-nativo");
    nativo.addEventListener("click", () => {
      semTecladoNativo = !semTecladoNativo;
      nativo.setAttribute("aria-pressed", String(semTecladoNativo));
      nativo.textContent = `Teclado do aparelho: ${semTecladoNativo ? "desligado" : "ligado"}`;
      campos().forEach((c) => (semTecladoNativo ? c.setAttribute("inputmode", "none") : c.removeAttribute("inputmode")));
      const c = campoAlvo();
      if (c) { c.blur(); c.focus({ preventScroll: true }); }
    });

    // o teclado fica fixo ao lado do gráfico; ao trocar de módulo só reiniciamos o campo-alvo
    function posicionar() {
      ultimoCampo = null;
      atualizarPrevia();
    }
    document.querySelectorAll(".abas button").forEach((b) =>
      b.addEventListener("click", () => posicionar()));
    posicionar();

    /* ---- lim, ∫ e d/dx: leva a expressão ao módulo certo ---- */
    function mostrarErro(mod, msg) {
      const saida = document.getElementById(`saida-${mod}`);
      if (!saida) return;
      const d = document.createElement("div");
      d.className = "erro";
      d.setAttribute("role", "alert");
      d.textContent = msg;
      saida.replaceChildren(d);
    }
    const definir = (sel, valor) => {
      const el = document.querySelector(sel);
      el.value = valor;
      el.dispatchEvent(new Event("input", { bubbles: true }));
    };

    document.addEventListener("submit", (ev) => {
      const form = ev.target;
      if (!form.id || !form.id.startsWith("form-")) return;
      const mod = form.id.slice(5);
      let textos;
      if (mod === "funcoes") textos = [...form.querySelectorAll("#lista-funcoes input")].map((c) => c.value).filter((v) => v.trim());
      else textos = [(form.querySelector("input[data-math]") || {}).value || ""];
      const unico = textos.length === 1;
      try {
        const rotas = textos.map(interpretar);
        if (!rotas.some(Boolean)) return;
        ev.preventDefault();
        ev.stopImmediatePropagation();
        if (!unico) {
          mostrarErro(mod, "Limite, integral e derivada são calculados um de cada vez: deixe só uma expressão na lista.");
          return;
        }
        const r = rotas[0];
        document.getElementById(`aba-${r.tipo}`).click();
        if (r.tipo === "limites") {
          definir("#l-expr", r.expr); definir("#l-ponto", r.ponto);
          document.getElementById("l-dir").value = r.direcao;
        } else if (r.tipo === "integrais") {
          definir("#i-expr", r.expr);
          const radio = document.querySelector(`input[name='i-tipo'][value='${r.definida ? "definida" : "indefinida"}']`);
          radio.checked = true;
          radio.dispatchEvent(new Event("change", { bubbles: true }));
          if (r.definida) { definir("#i-a", r.a); definir("#i-b", r.b); }
        } else {
          definir("#d-expr", r.expr);
          document.getElementById("d-ordem").value = r.ordem;
        }
        document.getElementById(`form-${r.tipo}`).requestSubmit();
      } catch (e) {
        ev.preventDefault();
        ev.stopImmediatePropagation();
        mostrarErro(mod, e.message);
      }
    }, true);
  }

  /* ====================================================================== */
  const API = {
    PH, tokenizar, parse, renderizar, paraBackend, interpretar, precisaConverter,
    inserir, apagar, avancar, mover, ESTRUTURAS, NUMERICO,
  };

  if (typeof module !== "undefined" && module.exports) module.exports = API;
  else {
    global.TecladoMat = API;
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", iniciarTeclado);
    else iniciarTeclado();
  }
})(typeof window !== "undefined" ? window : globalThis);
