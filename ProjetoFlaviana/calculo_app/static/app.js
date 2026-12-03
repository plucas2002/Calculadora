"use strict";

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const fmt = (v, d = 4) => v.toLocaleString("pt-BR", { maximumFractionDigits: d });
const SUB = ["₁", "₂", "₃", "₄"];
const CORES = ["#1F4FD8", "#D9482B", "#0E9384", "#B7791F"];

function h(tag, attrs = {}, ...filhos) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v;
    else if (k === "style") n.setAttribute("style", v);
    else n.setAttribute(k, v);
  }
  for (const f of filhos.flat()) {
    if (f == null) continue;
    n.append(f.nodeType ? f : document.createTextNode(f));
  }
  return n;
}

async function post(url, corpo) {
  const r = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(corpo),
  });
  const j = await r.json().catch(() => ({ ok: false, erro: "Resposta inesperada do servidor." }));
  if (!j.ok) throw new Error(j.erro || "Não foi possível calcular.");
  return j;
}

/* ======================================================================
   Plano cartesiano
   ====================================================================== */
class Plano {
  constructor(canvas, leitura) {
    this.c = canvas;
    this.ctx = canvas.getContext("2d");
    this.leitura = leitura;
    this.textoPadrao = leitura.textContent;
    this.spec = null;
    this.amostras = null;
    this.vista = { x0: -6, x1: 6, y0: -4, y1: 4 };
    this.token = 0;
    this.hover = null;
    this.arraste = null;
    this.avisos = [];
    this.temporizador = null;
    this.ligarEventos();
    this.ajustarTamanho();
    new ResizeObserver(() => {
      const w = this.W;
      this.ajustarTamanho();
      this.desenhar();
      if (this.spec && Math.abs(w - this.W) > 8) this.agendar();
    }).observe(this.c);
  }

  get W() { return this.c.clientWidth; }
  get H() { return this.c.clientHeight; }

  ajustarTamanho() {
    const dpr = window.devicePixelRatio || 1;
    this.c.width = Math.max(1, Math.round(this.W * dpr));
    this.c.height = Math.max(1, Math.round(this.H * dpr));
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  async definir(spec) {
    this.spec = spec || null;
    this.amostras = null;
    this.hover = null;
    this.avisos = [];
    this.vista = spec ? { x0: spec.x0, x1: spec.x1, y0: -1, y1: 1 } : { x0: -6, x1: 6, y0: -4, y1: 4 };
    this.rotularCanvas();
    this.mostrarLeitura();
    if (!spec) return this.desenhar();
    await this.buscar(true);
  }

  rotularCanvas() {
    const nomes = this.spec ? this.spec.series.map((s) => s.rotulo).join("; ") : "";
    this.c.setAttribute("aria-label", nomes ? `Plano cartesiano com: ${nomes}` : "Plano cartesiano vazio");
  }

  async buscar(ajustar) {
    if (!this.spec) return;
    const t = ++this.token;
    const n = Math.max(200, Math.round(this.W));
    try {
      const j = await post("/api/amostras", {
        series: this.spec.series.map((s) => s.expr),
        x0: this.vista.x0, x1: this.vista.x1, n,
      });
      if (t !== this.token) return;
      this.amostras = { x0: this.vista.x0, x1: this.vista.x1, n, ys: j.series };
      this.avisos = j.avisos || [];
      if (ajustar) this.ajustarY();
      this.mostrarLeitura();
    } catch (e) {
      this.avisos = ["Não foi possível atualizar o gráfico."];
      this.mostrarLeitura();
    }
    this.desenhar();
  }

  agendar() {
    clearTimeout(this.temporizador);
    this.temporizador = setTimeout(() => this.buscar(false), 160);
  }

  mostrarLeitura(texto) {
    this.leitura.textContent = texto || this.avisos[0] || this.textoPadrao;
  }

  ajustarY() {
    const vals = [];
    if (this.amostras) for (const ys of this.amostras.ys) for (const y of ys) if (y !== null) vals.push(y);
    for (const m of (this.spec && this.spec.marcas) || []) vals.push(m.y);
    for (const hz of (this.spec && this.spec.horizontais) || []) vals.push(hz);
    if (!vals.length) { this.vista.y0 = -4; this.vista.y1 = 4; return; }
    vals.sort((a, b) => a - b);
    const q = (p) => vals[Math.min(vals.length - 1, Math.max(0, Math.floor(p * (vals.length - 1))))];
    let lo = Math.min(q(0.03), 0), hi = Math.max(q(0.97), 0);
    if (hi - lo < 1e-6) { lo -= 1; hi += 1; }
    const folga = (hi - lo) * 0.14;
    this.vista.y0 = lo - folga;
    this.vista.y1 = hi + folga;
  }

  reiniciar() {
    if (!this.spec) { this.vista = { x0: -6, x1: 6, y0: -4, y1: 4 }; return this.desenhar(); }
    this.vista.x0 = this.spec.x0;
    this.vista.x1 = this.spec.x1;
    this.buscar(true);
  }

  zoom(fx, fy, fator) {
    const v = this.vista;
    const cx = v.x0 + (v.x1 - v.x0) * fx, cy = v.y1 - (v.y1 - v.y0) * fy;
    v.x0 = cx - (cx - v.x0) * fator; v.x1 = cx + (v.x1 - cx) * fator;
    v.y0 = cy - (cy - v.y0) * fator; v.y1 = cy + (v.y1 - cy) * fator;
    this.hover = null;
    this.desenhar();
    this.agendar();
  }

  ligarEventos() {
    const c = this.c;
    c.addEventListener("pointerdown", (e) => {
      c.setPointerCapture(e.pointerId);
      this.arraste = { x: e.clientX, y: e.clientY };
      c.classList.add("arrastando");
    });
    c.addEventListener("pointermove", (e) => {
      const r = c.getBoundingClientRect(), v = this.vista;
      if (this.arraste) {
        const dx = ((e.clientX - this.arraste.x) / r.width) * (v.x1 - v.x0);
        const dy = ((e.clientY - this.arraste.y) / r.height) * (v.y1 - v.y0);
        v.x0 -= dx; v.x1 -= dx; v.y0 += dy; v.y1 += dy;
        this.arraste = { x: e.clientX, y: e.clientY };
        this.hover = null;
        this.desenhar();
      } else {
        this.atualizarHover(e.clientX - r.left);
      }
    });
    const soltar = () => {
      if (!this.arraste) return;
      this.arraste = null;
      c.classList.remove("arrastando");
      this.agendar();
    };
    c.addEventListener("pointerup", soltar);
    c.addEventListener("pointercancel", soltar);
    c.addEventListener("pointerleave", () => { this.hover = null; this.mostrarLeitura(); this.desenhar(); });
    c.addEventListener("wheel", (e) => {
      e.preventDefault();
      const r = c.getBoundingClientRect();
      this.zoom((e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height, e.deltaY < 0 ? 0.85 : 1.18);
    }, { passive: false });
    c.addEventListener("dblclick", () => this.reiniciar());
  }

  atualizarHover(px) {
    const a = this.amostras;
    if (!a || !this.spec) return;
    const v = this.vista;
    const x = v.x0 + (px / this.W) * (v.x1 - v.x0);
    const i = Math.round(((x - a.x0) / (a.x1 - a.x0)) * (a.n - 1));
    const y = a.ys[0] && i >= 0 && i < a.n ? a.ys[0][i] : null;
    if (y === null || y === undefined) {
      this.hover = null;
      this.mostrarLeitura(`x = ${fmt(x)}`);
    } else {
      const xs = a.x0 + ((a.x1 - a.x0) * i) / (a.n - 1);
      this.hover = { x: xs, y };
      this.mostrarLeitura(`x = ${fmt(xs)}   y = ${fmt(y)}`);
    }
    this.desenhar();
  }

  /* ---------- desenho ---------- */
  desenhar() {
    const ctx = this.ctx, W = this.W, H = this.H, v = this.vista;
    const X = (x) => ((x - v.x0) / (v.x1 - v.x0)) * W;
    const Y = (y) => H - ((y - v.y0) / (v.y1 - v.y0)) * H;
    ctx.clearRect(0, 0, W, H);
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, W, H);
    this.grade(ctx, W, H, v, X, Y);

    const spec = this.spec;
    if (!spec) {
      ctx.fillStyle = "#55677a";
      ctx.font = "15px system-ui, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("O gráfico aparece aqui.", W / 2, H / 2 - 24);
      ctx.textAlign = "start";
      return;
    }

    // linhas auxiliares (assíntotas)
    ctx.save();
    ctx.setLineDash([6, 5]);
    ctx.strokeStyle = "#8aa0ad";
    ctx.lineWidth = 1.4;
    for (const vx of spec.verticais || []) { ctx.beginPath(); ctx.moveTo(X(vx), 0); ctx.lineTo(X(vx), H); ctx.stroke(); }
    for (const hy of spec.horizontais || []) { ctx.beginPath(); ctx.moveTo(0, Y(hy)); ctx.lineTo(W, Y(hy)); ctx.stroke(); }
    ctx.restore();

    const a = this.amostras;
    if (a) {
      const xi = (i) => a.x0 + ((a.x1 - a.x0) * i) / (a.n - 1);
      if (spec.area && a.ys[0]) this.area(ctx, a, xi, X, Y, spec.area, W, H);
      ctx.save();
      ctx.beginPath(); ctx.rect(0, 0, W, H); ctx.clip();
      spec.series.forEach((s, k) => {
        const ys = a.ys[k];
        if (!ys) return;
        ctx.beginPath();
        ctx.lineWidth = 2.6; ctx.lineJoin = "round";
        ctx.strokeStyle = s.cor;
        ctx.setLineDash(s.tracejado ? [8, 6] : []);
        let levantada = true, py0 = 0;
        for (let i = 0; i < a.n; i++) {
          const y = ys[i];
          if (y === null) { levantada = true; continue; }
          const px = X(xi(i)), py = Y(y);
          if (!levantada && Math.abs(py - py0) > H * 1.5) levantada = true; // assíntota
          if (levantada) ctx.moveTo(px, py); else ctx.lineTo(px, py);
          levantada = false; py0 = py;
        }
        ctx.stroke();
      });
      ctx.restore();
    }

    for (const m of spec.marcas || []) this.marca(ctx, m, X, Y, W, H);
    if (this.hover) {
      const px = X(this.hover.x), py = Y(this.hover.y);
      ctx.fillStyle = "#13233b";
      ctx.beginPath(); ctx.arc(px, py, 4.5, 0, 7); ctx.fill();
    }
    this.legenda(ctx, spec);
  }

  grade(ctx, W, H, v, X, Y) {
    const passo = (r) => {
      const b = r / 8, p = Math.pow(10, Math.floor(Math.log10(b))), f = b / p;
      return (f < 1.5 ? 1 : f < 3.5 ? 2 : f < 7.5 ? 5 : 10) * p;
    };
    const sx = passo(v.x1 - v.x0), sy = passo(v.y1 - v.y0);
    const casas = (s) => Math.max(0, -Math.floor(Math.log10(s) + 1e-9));
    const rot = (n, s) => {
      if (Math.abs(n) >= 1e6 || (n !== 0 && Math.abs(n) < 1e-4)) return n.toExponential(0);
      return fmt(Math.abs(n) < s / 1000 ? 0 : n, casas(s));
    };
    ctx.lineWidth = 1;
    ctx.strokeStyle = "#e3ebf0";
    ctx.beginPath();
    for (let x = Math.ceil(v.x0 / sx) * sx; x <= v.x1; x += sx) { ctx.moveTo(Math.round(X(x)) + .5, 0); ctx.lineTo(Math.round(X(x)) + .5, H); }
    for (let y = Math.ceil(v.y0 / sy) * sy; y <= v.y1; y += sy) { ctx.moveTo(0, Math.round(Y(y)) + .5); ctx.lineTo(W, Math.round(Y(y)) + .5); }
    ctx.stroke();

    const ex = Math.min(Math.max(Y(0), 0), H), ey = Math.min(Math.max(X(0), 0), W);
    ctx.strokeStyle = "#13233b"; ctx.lineWidth = 1.6;
    ctx.beginPath(); ctx.moveTo(0, ex); ctx.lineTo(W, ex); ctx.moveTo(ey, 0); ctx.lineTo(ey, H); ctx.stroke();

    ctx.fillStyle = "#55677a";
    ctx.font = "11.5px ui-monospace, Consolas, monospace";
    ctx.textAlign = "center";
    const baseY = ex > H - 18 ? ex - 6 : ex + 15;
    for (let x = Math.ceil(v.x0 / sx) * sx; x <= v.x1; x += sx) {
      if (Math.abs(x) < sx / 1000) continue;
      ctx.fillText(rot(x, sx), X(x), baseY);
    }
    const dir = ey > W - 46;
    ctx.textAlign = dir ? "right" : "left";
    for (let y = Math.ceil(v.y0 / sy) * sy; y <= v.y1; y += sy) {
      if (Math.abs(y) < sy / 1000) continue;
      ctx.fillText(rot(y, sy), dir ? ey - 6 : ey + 6, Y(y) - 4);
    }
    ctx.textAlign = "start";
    ctx.font = "italic 600 14px Georgia, serif";
    ctx.fillStyle = "#13233b";
    ctx.fillText("x", W - 14, Math.min(Math.max(ex - 7, 14), H - 6));
    ctx.fillText("y", Math.min(Math.max(ey + 8, 4), W - 12), 14);
  }

  area(ctx, a, xi, X, Y, ar, W, H) {
    const ys = a.ys[0], pts = [];
    for (let i = 0; i < a.n; i++) {
      const x = xi(i);
      if (x >= ar.a && x <= ar.b && ys[i] !== null) pts.push([X(x), Y(ys[i])]);
    }
    if (pts.length < 2) return;
    const zero = Y(0);
    [[1, "rgba(31,79,216,.20)", 0, zero], [-1, "rgba(217,72,43,.20)", zero, H]].forEach(([, cor, topo, base]) => {
      ctx.save();
      ctx.beginPath(); ctx.rect(0, topo, W, base - topo); ctx.clip();
      ctx.beginPath();
      ctx.moveTo(pts[0][0], zero);
      pts.forEach(([px, py]) => ctx.lineTo(px, py));
      ctx.lineTo(pts[pts.length - 1][0], zero);
      ctx.closePath();
      ctx.fillStyle = cor; ctx.fill();
      ctx.restore();
    });
    ctx.save();
    ctx.setLineDash([3, 4]); ctx.strokeStyle = "#1f4fd8"; ctx.lineWidth = 1.2;
    for (const x of [ar.a, ar.b]) { ctx.beginPath(); ctx.moveTo(X(x), zero); ctx.lineTo(X(x), Y(ys[Math.min(a.n - 1, Math.max(0, Math.round(((x - a.x0) / (a.x1 - a.x0)) * (a.n - 1))))] ?? 0)); ctx.stroke(); }
    ctx.restore();
  }

  marca(ctx, m, X, Y, W, H) {
    const px = X(m.x), py = Y(m.y);
    if (px < -10 || px > W + 10 || py < -10 || py > H + 10) return;
    ctx.beginPath(); ctx.arc(px, py, 5.5, 0, 7);
    ctx.fillStyle = m.aberto ? "#fff" : m.cor; ctx.fill();
    ctx.lineWidth = 2.4; ctx.strokeStyle = m.cor; ctx.stroke();
    if (m.rotulo) {
      ctx.font = "600 12.5px ui-monospace, Consolas, monospace";
      ctx.lineWidth = 4; ctx.strokeStyle = "rgba(255,255,255,.92)"; ctx.lineJoin = "round";
      const tx = Math.min(px + 9, W - ctx.measureText(m.rotulo).width - 4), ty = Math.max(py - 9, 14);
      ctx.strokeText(m.rotulo, tx, ty);
      ctx.fillStyle = "#13233b"; ctx.fillText(m.rotulo, tx, ty);
    }
  }

  legenda(ctx, spec) {
    ctx.font = "12.5px system-ui, sans-serif";
    const itens = spec.series;
    const larg = Math.min(this.W - 20, Math.max(...itens.map((s) => ctx.measureText(s.rotulo).width)) + 40);
    ctx.fillStyle = "rgba(255,255,255,.88)";
    ctx.fillRect(10, 10, larg, itens.length * 20 + 8);
    itens.forEach((s, k) => {
      const y = 25 + k * 20;
      ctx.strokeStyle = s.cor; ctx.lineWidth = 3; ctx.setLineDash(s.tracejado ? [5, 3] : []);
      ctx.beginPath(); ctx.moveTo(18, y - 4); ctx.lineTo(34, y - 4); ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = "#13233b";
      ctx.fillText(s.rotulo, 40, y);
    });
  }
}

/* ======================================================================
   Interface
   ====================================================================== */
const plano = new Plano($("#plano"), $("#leitura"));
const especs = {};
let ativo = "funcoes";
let ultimoCampo = null;

function mostrarAba(mod) {
  ativo = mod;
  $$(".abas button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.mod === mod)));
  $$(".painel").forEach((p) => { p.hidden = p.id !== `painel-${mod}`; });
  plano.definir(especs[mod] || null);
}
$$(".abas button").forEach((b) => b.addEventListener("click", () => mostrarAba(b.dataset.mod)));

// teclado de atalhos
document.addEventListener("focusin", (e) => { if (e.target.matches("input[data-math]")) ultimoCampo = e.target; });
$$(".teclado button").forEach((b) => {
  b.addEventListener("mousedown", (e) => e.preventDefault());
  b.addEventListener("click", () => {
    const campo = ultimoCampo && ultimoCampo.offsetParent ? ultimoCampo : $(`#painel-${ativo} input[data-math]`);
    if (!campo) return;
    campo.focus();
    const ins = b.dataset.ins, ini = campo.selectionStart ?? campo.value.length, fim = campo.selectionEnd ?? ini;
    campo.value = campo.value.slice(0, ini) + ins + campo.value.slice(fim);
    const pos = ins.endsWith(")") ? ini + ins.length - 1 : ini + ins.length;
    campo.setSelectionRange(pos, pos);
  });
});

function erro(saida, msg) { saida.replaceChildren(h("div", { class: "erro", role: "alert" }, msg)); }

function destaque(rotulo, bonito, linear, extra) {
  return h("div", { class: "resultado" },
    h("p", { class: "rotulo" }, rotulo),
    h("pre", { class: "matematica" }, bonito),
    linear && linear !== bonito ? h("p", { class: "linear" }, linear) : null,
    extra);
}

function tabela(titulo, cab, linhas) {
  return h("div", { class: "tabela-rolagem" },
    h("table", {},
      h("caption", {}, titulo),
      h("thead", {}, h("tr", {}, cab.map((c) => h("th", { scope: "col" }, c)))),
      h("tbody", {}, linhas.map((l) => h("tr", {}, l.map((c) => h("td", {}, c)))))));
}

function ligar(mod, executar, renderizar) {
  const form = $(`#form-${mod}`), saida = $(`#saida-${mod}`), botao = $("button.principal", form);
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const rotulo = botao.textContent;
    botao.disabled = true; botao.textContent = "Calculando…";
    try {
      const j = await executar();
      saida.replaceChildren(...renderizar(j));
      especs[mod] = j.grafico;
      if (ativo === mod) await plano.definir(j.grafico);
    } catch (e) {
      erro(saida, e.message);
    } finally {
      botao.disabled = false; botao.textContent = rotulo;
    }
  });
}

/* ---------- Funções ---------- */
const lista = $("#lista-funcoes");
function atualizarLinhas() {
  const linhas = $$(".linha-func", lista);
  linhas.forEach((l, i) => {
    l.style.setProperty("--c", CORES[i]);
    $(".nome", l).textContent = `f${SUB[i]}(x) =`;
    const rm = $(".remover", l);
    rm.hidden = linhas.length === 1;
    rm.setAttribute("aria-label", `Remover função ${i + 1}`);
  });
  $("#add-func").disabled = linhas.length >= 4;
}
function novaLinha(valor = "") {
  const campo = h("input", { type: "text", "data-math": "", autocomplete: "off", spellcheck: "false", value: valor, "aria-label": "Função" });
  const rm = h("button", { type: "button", class: "remover", title: "Remover" }, "×");
  const linha = h("div", { class: "linha-func" }, h("span", { class: "nome" }), campo, rm);
  rm.addEventListener("click", () => { linha.remove(); atualizarLinhas(); });
  lista.append(linha);
  atualizarLinhas();
  return campo;
}
$("#add-func").addEventListener("click", () => novaLinha().focus());
novaLinha("x^2 - 4");

ligar("funcoes",
  () => post("/api/funcoes", {
    funcoes: $$("input", lista).map((i) => i.value),
    x0: $("#f-x0").value, x1: $("#f-x1").value,
  }),
  (j) => j.analises.map((a) => h("div", { class: "analise", style: `--c:${a.cor}` },
    h("h3", {}, `${a.nome} = ${a.expr}`),
    h("dl", {},
      h("dt", {}, "Domínio"), h("dd", {}, h("pre", {}, a.dominio)),
      h("dt", {}, "Raízes"), h("dd", {}, h("pre", {}, a.raizes)),
      h("dt", {}, "f(0)"), h("dd", {}, a.f0),
      h("dt", {}, "Paridade"), h("dd", {}, a.paridade)))));

/* ---------- Limites ---------- */
ligar("limites",
  () => post("/api/limites", { expr: $("#l-expr").value, ponto: $("#l-ponto").value, direcao: $("#l-dir").value }),
  (j) => {
    const itens = [destaque(j.titulo + " f(x) =", j.valor_bonito, j.valor)];
    itens.push(h("p", { class: "veredito" }, j.veredito));
    if (j.esquerda !== null && j.direita !== null) {
      itens.push(h("dl", {},
        h("dt", {}, "Pela esquerda"), h("dd", {}, j.esquerda),
        h("dt", {}, "Pela direita"), h("dd", {}, j.direita)));
    }
    const t = j.tabela;
    if (t.unica) {
      itens.push(tabela("Valores de f(x) quando x cresce", ["x", "f(x)"], t.unica.map((r) => [r.x, r.fx])));
    } else {
      itens.push(tabela("Aproximando de x pelos dois lados", ["x (esquerda)", "f(x)", "x (direita)", "f(x)"],
        t.esquerda.map((r, i) => [r.x, r.fx, t.direita[i].x, t.direita[i].fx])));
    }
    return itens;
  });

/* ---------- Derivadas ---------- */
ligar("derivadas",
  () => post("/api/derivadas", { expr: $("#d-expr").value, ordem: $("#d-ordem").value, ponto: $("#d-ponto").value }),
  (j) => {
    const itens = j.ordens.map((o) => destaque(`${o.rotulo} =`, o.bonito, o.texto));
    if (j.ponto) {
      const p = j.ponto;
      itens.push(h("div", { class: "resultado" },
        h("p", { class: "rotulo" }, `No ponto x = ${p.a}`),
        h("dl", {},
          h("dt", {}, "f(a)"), h("dd", {}, p.fa),
          h("dt", {}, "f′(a)"), h("dd", {}, p.dfa),
          p.enesima ? h("dt", {}, `${p.rotulo_n.replace("(x)", "(a)")}`) : null, p.enesima ? h("dd", {}, p.enesima) : null,
          h("dt", {}, "Reta tangente"), h("dd", {}, `y = ${p.tangente}`))));
    }
    if (j.criticos.length) {
      itens.push(h("div", { class: "resultado" },
        h("p", { class: "rotulo" }, "Pontos críticos (f′(x) = 0)"),
        h("ul", { class: "lista-criticos" },
          j.criticos.map((c) => h("li", {}, `x = ${c.x}, y = ${c.y}: ${c.tipo}`)))));
    }
    return itens;
  });

/* ---------- Integrais ---------- */
$$("input[name='i-tipo']").forEach((r) => r.addEventListener("change", () => {
  $("#i-limites").hidden = $("input[name='i-tipo']:checked").value !== "definida";
}));
ligar("integrais",
  () => post("/api/integrais", {
    expr: $("#i-expr").value, tipo: $("input[name='i-tipo']:checked").value,
    a: $("#i-a").value, b: $("#i-b").value,
  }),
  (j) => {
    if (j.tipo === "indefinida") {
      return [
        destaque("∫ f(x) dx =", j.valor_bonito, j.valor),
        h("p", { class: j.verificada === false ? "linear" : "veredito" },
          j.verificada === true ? "Conferido: a derivada do resultado devolve f(x)."
            : "Não consegui conferir automaticamente; derive o resultado para checar."),
      ];
    }
    const itens = [destaque(`${j.titulo} =`, j.valor_bonito, j.valor)];
    if (j.diverge) itens.push(h("p", { class: "veredito" }, "A integral diverge."));
    else if (!j.exato) itens.push(h("p", { class: "veredito" }, "Valor calculado numericamente (aproximado)."));
    else if (j.aproximado) itens.push(h("p", { class: "linear" }, `Valor decimal: ${j.aproximado}`));
    if (j.primitiva) {
      itens.push(h("div", { class: "resultado" },
        h("p", { class: "rotulo" }, "Pelo Teorema Fundamental do Cálculo"),
        h("dl", {}, h("dt", {}, "Primitiva F(x)"), h("dd", {}, j.primitiva.F),
          h("dt", {}, "Conta"), h("dd", {}, j.primitiva.conta))));
    }
    return itens;
  });

/* ---------- Exemplos e botões do plano ---------- */
$$(".exemplos").forEach((bloco) => {
  $$("button", bloco).forEach((b) => b.addEventListener("click", () => {
    const dados = JSON.parse(b.dataset.ex), id = bloco.dataset.form;
    if (id === "form-funcoes") {
      lista.replaceChildren();
      dados.forEach((d) => novaLinha(d));
    } else if (id === "form-limites") {
      $("#l-expr").value = dados[0]; $("#l-ponto").value = dados[1]; $("#l-dir").value = "ambos";
    } else if (id === "form-derivadas") {
      $("#d-expr").value = dados[0]; $("#d-ordem").value = dados[1]; $("#d-ponto").value = dados[2];
    } else {
      $("#i-expr").value = dados[0];
      $(`input[name='i-tipo'][value='${dados[1]}']`).checked = true;
      $("#i-limites").hidden = dados[1] !== "definida";
      $("#i-a").value = dados[2]; $("#i-b").value = dados[3];
    }
    $(`#${id}`).requestSubmit();
  }));
});
$("#z-mais").addEventListener("click", () => plano.zoom(0.5, 0.5, 0.75));
$("#z-menos").addEventListener("click", () => plano.zoom(0.5, 0.5, 1.33));
$("#z-reset").addEventListener("click", () => plano.reiniciar());

$("#form-funcoes").requestSubmit();
