/* Renderização matemática.
 *
 * Ordem de preferência (ver README):
 *   1. MathJax 4 local (static/vendor/mathjax/tex-chtml.js), se existir: tem quebra automática de
 *      linhas em equações longas (output.displayOverflow = "linebreak", linebreaks.width = "100%").
 *   2. KaTeX local (static/vendor/katex): funciona offline, sem conexão. É o motor padrão testado.
 *   3. Texto puro (alternativa `alt` de cada fórmula) se nenhuma biblioteca carregar.
 *
 * Nunca se usa innerHTML com conteúdo vindo do servidor ou do usuário: o LaTeX é sempre passado à
 * biblioteca como texto, e a alternativa textual é inserida com textContent.
 */
(function (global) {
  "use strict";

  const escolha = (document.documentElement.dataset.motorMath || "auto").toLowerCase();
  let motor = null; // "mathjax" | "katex" | null
  const ouvintes = [];

  function definir(m) {
    motor = m;
    document.documentElement.dataset.motorAtivo = m || "texto";
    ouvintes.splice(0).forEach((f) => f(m));
  }

  function usarKatex() {
    definir(global.katex && typeof global.katex.render === "function" ? "katex" : null);
  }

  function tentarMathJax() {
    global.MathJax = {
      loader: { load: ["[tex]/ams"] },
      tex: { packages: { "[+]": ["ams"] } },
      options: { enableMenu: false },
      output: {
        displayOverflow: "linebreak", // quebra automática de equações longas
        linebreaks: { inline: true, width: "100%", lineleading: 0.2 },
      },
      startup: { typeset: false },
    };
    const s = document.createElement("script");
    s.src = document.documentElement.dataset.mathjaxSrc || "/static/vendor/mathjax/tex-chtml.js";
    s.async = true;
    s.onerror = usarKatex;
    s.onload = () => {
      const pronto = global.MathJax && global.MathJax.startup && global.MathJax.startup.promise;
      if (pronto) pronto.then(() => definir("mathjax"), usarKatex);
      else usarKatex();
    };
    document.head.append(s);
  }

  if (escolha === "mathjax" || escolha === "auto") tentarMathJax();
  else usarKatex();

  function pronto() {
    return motor !== null || document.documentElement.dataset.motorAtivo
      ? Promise.resolve(motor)
      : new Promise((ok) => ouvintes.push(ok));
  }

  /** Cria o contêiner de uma fórmula (bloco). A renderização acontece quando o motor estiver pronto. */
  function bloco(tex, alt) {
    const el = document.createElement("div");
    el.className = "eq";
    el.dataset.alt = alt || "";
    const m = document.createElement("div");
    m.className = "eq-math";
    const a = document.createElement("code");
    a.className = "eq-alt";
    a.textContent = alt || tex;
    el.append(m, a);
    pronto().then((qual) => desenhar(el, m, tex, alt, qual));
    return el;
  }

  function desenhar(el, m, tex, alt, qual) {
    try {
      if (qual === "katex") {
        global.katex.render(tex, m, {
          displayMode: true, throwOnError: true, strict: "ignore", trust: false,
          output: "htmlAndMathml", maxExpand: 1000,
        });
      } else if (qual === "mathjax") {
        global.MathJax.tex2chtmlPromise(tex, { display: true }).then((n) => {
          m.replaceChildren(n);
          el.classList.add("eq-ok");
        }).catch(() => el.classList.add("eq-falhou"));
        return;
      } else {
        el.classList.add("eq-falhou");
        return;
      }
      el.classList.add("eq-ok");
    } catch (e) {
      el.classList.add("eq-falhou"); // mostra a alternativa textual
      m.textContent = "";
    }
  }

  /** Fórmula em linha (rótulos curtos). */
  function inline(tex, alt) {
    const sp = document.createElement("span");
    sp.className = "eq-inline";
    sp.textContent = alt || tex;
    pronto().then((qual) => {
      try {
        if (qual === "katex") {
          const t = document.createElement("span");
          global.katex.render(tex, t, { displayMode: false, throwOnError: true, strict: "ignore", trust: false });
          sp.replaceChildren(t);
        }
      } catch (e) { /* mantém o texto */ }
    });
    return sp;
  }

  /** Texto puro de um trecho da página, usando a alternativa textual das fórmulas. */
  function textoDe(raiz) {
    const partes = [];
    const andar = (n) => {
      if (n.nodeType === 3) { partes.push(n.nodeValue); return; }
      if (n.nodeType !== 1 || n.hidden) return;
      if (n.classList.contains("eq")) { partes.push("\n" + (n.dataset.alt || "") + "\n"); return; }
      if (n.classList.contains("eq-inline")) { partes.push(n.textContent); return; }
      const bloco = /^(DIV|P|LI|H[1-6]|DT|DD|TR|SECTION|OL|UL|DL|TABLE|FIELDSET)$/.test(n.tagName);
      if (bloco) partes.push("\n");
      n.childNodes.forEach(andar);
      if (bloco) partes.push("\n");
    };
    raiz.childNodes.forEach(andar);
    return partes.join("").replace(/[ \t]+\n/g, "\n").replace(/\n{3,}/g, "\n\n").trim();
  }

  global.Matematica = { bloco, inline, pronto, textoDe, motor: () => motor };
})(window);
