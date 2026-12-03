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

/* Quantas "colunas" de fórmula cabem na área de resultados: o servidor quebra equações longas em
   linhas de acordo com esse número (fórmulas nunca ficam cortadas nem exigem rolagem lateral). */
function colunasAtuais() {
  const el = document.querySelector(`#saida-${ativo}`);
  let largura = el ? el.getBoundingClientRect().width : 0;
  if (!largura) largura = window.innerWidth <= 900 ? window.innerWidth - 40 : 470;
  return Math.max(14, Math.min(90, Math.floor((largura - 126) / 11.5)));
}
let colunasUsadas = {};

async function post(url, corpo) {
  corpo = { ...corpo, colunas: colunasAtuais() };
  colunasUsadas[ativo] = corpo.colunas;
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
    this.nBuscado = 0;
    new ResizeObserver(() => {
      if (this.W < 2) return; // área minimizada (oculta): nada a redesenhar
      this.ajustarTamanho();
      this.desenhar();
      if (this.spec && Math.abs(Math.max(200, Math.round(this.W)) - this.nBuscado) > 40) this.agendar();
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
    this.nBuscado = n;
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
  // Chamado ao reexpandir o gráfico: reajusta a tela de desenho sem apagar nada.
  redimensionar() {
    if (this.W < 2) return;
    this.ajustarTamanho();
    this.desenhar();
    if (this.spec) this.agendar();
  }

  desenhar() {
    if (this.W < 2 || this.H < 2) return; // oculto: os dados continuam guardados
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

// innerText só mantém as quebras de linha se o elemento estiver visível; os painéis minimizados
// ficam ocultos, então mostramos o corpo por um instante só para ler o texto formatado.
function textoVisivel(el) {
  return window.Matematica ? Matematica.textoDe(el) : el.textContent;
}
function atualizarResultadosVazio() {
  const s = $(`#saida-${ativo}`), v = $("#resultados-vazio");
  if (s && v) v.hidden = s.childElementCount > 0;
}
let primeiroCalculo = true; // o cálculo automático da abertura não muda o painel aberto
function autoAbrir(destino) {
  if (primeiroCalculo) { primeiroCalculo = false; return; }
  if (window.abrirBloco) window.abrirBloco(destino);
}

function mostrarAba(mod, focar = false) {
  ativo = mod;
  $("#area").dataset.mod = mod;
  $$(".abas button").forEach((b) => {
    const sel = b.dataset.mod === mod;
    b.setAttribute("aria-selected", String(sel));
    b.tabIndex = sel ? 0 : -1;
    if (sel && focar) b.focus();
  });
  $$(".painel").forEach((p) => { p.hidden = p.id !== `painel-${mod}`; });
  $$(".saida").forEach((x) => { if (x.id.startsWith("saida-") && x.id !== "saida-conferir") x.hidden = x.id !== `saida-${mod}`; });
  atualizarResultadosVazio();
  plano.definir(especs[mod] || null);
}
$$(".abas button").forEach((b) => b.addEventListener("click", () => mostrarAba(b.dataset.mod)));
$(".abas").addEventListener("keydown", (ev) => {
  const abas = $$(".abas button");
  const i = abas.indexOf(document.activeElement);
  if (i < 0) return;
  let alvo = null;
  if (ev.key === "ArrowRight") alvo = (i + 1) % abas.length;
  else if (ev.key === "ArrowLeft") alvo = (i - 1 + abas.length) % abas.length;
  else if (ev.key === "Home") alvo = 0;
  else if (ev.key === "End") alvo = abas.length - 1;
  if (alvo === null) return;
  ev.preventDefault();
  mostrarAba(abas[alvo].dataset.mod, true);
});

// O teclado matemático visual vive em teclado.js; aqui só convertemos o texto dos campos
// para a sintaxe que o servidor já entende (álgebra comum passa direto, sem alteração).
const mat = (valor) => TecladoMat.paraBackend(valor);

function erro(saida, msg) { saida.replaceChildren(h("div", { class: "erro", role: "alert" }, msg)); }

/* Resultado em notação matemática (LaTeX renderizado) com alternativa em texto. */
function destaque(rotulo, tex, alt, extra) {
  return h("div", { class: "resultado" },
    rotulo ? h("p", { class: "rotulo" }, rotulo) : null,
    tex ? Matematica.bloco(tex, alt) : h("pre", { class: "matematica" }, alt),
    extra);
}

const SELOS = {
  verificado: ["✔", "Verificado"], falhou: ["✖", "Falhou"], inconclusivo: ["?", "Inconclusivo"],
};
/* Selo de verificação: ícone + texto (nunca só cor). */
function selo(estado, detalhe) {
  const [icone, nome] = SELOS[estado] || SELOS.inconclusivo;
  return h("p", { class: `selo selo-${estado}` },
    h("span", { class: "selo-icone", "aria-hidden": "true" }, icone),
    h("span", {}, h("strong", {}, nome + ". "), detalhe || ""));
}

/* Resolução vertical, em etapas, uma abaixo da outra (nunca em colunas). */
function resolucao(etapas, titulo = "Resolução passo a passo", aberta = true) {
  if (!etapas || !etapas.length) return null;
  const lista = h("ol", { class: "etapas" }, etapas.map((e) => {
    const corpo = [];
    if (e.texto) corpo.push(h("p", { class: "etapa-texto" }, e.texto));
    (e.blocos || []).forEach((b) => corpo.push(Matematica.bloco(b.tex, b.alt)));
    (e.passos || []).forEach((p) => {
      corpo.push(h("div", { class: "subpasso" },
        p.texto ? h("p", { class: "etapa-texto" }, p.texto) : null,
        (p.blocos || []).map((b) => Matematica.bloco(b.tex, b.alt))));
    });
    return h("li", { class: "etapa" }, h("h4", { class: "etapa-titulo" }, e.titulo), corpo);
  }));
  const det = h("details", { class: "resolucao" }, h("summary", {}, titulo), lista);
  if (aberta) det.open = true;
  return det;
}

function avisos(lista) {
  return lista && lista.length
    ? h("ul", { class: "avisos" }, lista.map((a) => h("li", {}, a))) : null;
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
      atualizarResultadosVazio();
      salvarHistorico(mod, textoVisivel(saida));
      especs[mod] = j.grafico;
      if (ativo === mod) await plano.definir(j.grafico);
      autoAbrir(mod === "funcoes" ? "plano" : "resultados");
    } catch (e) {
      erro(saida, e.message);
      atualizarResultadosVazio();
      autoAbrir("resultados");
    } finally {
      botao.disabled = false; botao.textContent = rotulo;
    }
  });
}

let temporizadorLargura = null;
window.addEventListener("resize", () => {
  clearTimeout(temporizadorLargura);
  temporizadorLargura = setTimeout(() => {
    if (ativo === "funcoes" || !colunasUsadas[ativo]) return;
    if (Math.abs(colunasAtuais() - colunasUsadas[ativo]) <= 5) return;
    const saida = $(`#saida-${ativo}`), form = $(`#form-${ativo}`);
    if (saida && form && saida.querySelector(".etapas")) form.requestSubmit();
  }, 500);
});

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
    funcoes: $$("input", lista).map((i) => mat(i.value)),
    x0: $("#f-x0").value, x1: $("#f-x1").value,
  }),
  (j) => j.analises.map((a) => {
    const pre = (v, alt = "—") => h("pre", {}, Array.isArray(v) ? v.join("\n") : v || alt);
    return h("div", { class: "analise", style: `--c:${a.cor}` },
      h("h3", {}, `${a.nome} = ${a.expr}`, a.tipo ? h("span", { class: "badge-tipo" }, a.tipo) : null),
      h("dl", {},
        h("dt", {}, "Domínio"), h("dd", {}, pre(a.dominio)),
        h("dt", {}, "Imagem"), h("dd", {}, pre(a.imagem, "não determinada")),
        h("dt", {}, "Raízes"), h("dd", {}, pre(a.raizes)),
        h("dt", {}, "Interseção com o eixo y"), h("dd", {}, a.interseccao_y || a.f0),
        h("dt", {}, "Paridade"), h("dd", {}, a.paridade),
        h("dt", {}, "Crescente em"), h("dd", {}, pre(a.crescimento)),
        h("dt", {}, "Decrescente em"), h("dd", {}, pre(a.decrescimento)),
        h("dt", {}, "Derivada"), h("dd", {}, a.derivada || "—"),
        h("dt", {}, "Segunda derivada"), h("dd", {}, a.segunda_derivada || "—"),
        h("dt", {}, "Pontos críticos"), h("dd", {}, pre(a.pontos_criticos)),
        h("dt", {}, "Extremos locais"), h("dd", {}, pre(a.extremos_locais)),
        h("dt", {}, "Concavidade para cima"), h("dd", {}, pre(a.concavidade_para_cima)),
        h("dt", {}, "Concavidade para baixo"), h("dd", {}, pre(a.concavidade_para_baixo)),
        h("dt", {}, "Candidatos a inflexão"), h("dd", {}, pre(a.candidatos_inflexao)),
        h("dt", {}, "Singularidades"), h("dd", {}, pre(a.singularidades)),
        h("dt", {}, "Assíntotas"), h("dd", {}, Array.isArray(a.assintotas) ? a.assintotas.join(", ") : a.assintotas || "—")),
      a.pontos_importantes && a.pontos_importantes.length
        ? h("div", { class: "bloco-analise" }, h("h4", {}, "Pontos importantes do gráfico"),
          h("ul", { class: "lista-carac" }, a.pontos_importantes.map((p) => h("li", {}, p)))) : null,
      a.caracteristicas && a.caracteristicas.length
        ? h("div", { class: "bloco-analise" }, h("h4", {}, `Características: ${a.tipo}`),
          h("ul", { class: "lista-carac" }, a.caracteristicas.map((p) => h("li", {}, p)))) : null);
  }));

/* ---------- Limites ---------- */
ligar("limites",
  () => post("/api/limites", { expr: mat($("#l-expr").value), ponto: mat($("#l-ponto").value), direcao: $("#l-dir").value }),
  (j) => {
    const itens = [destaque(j.titulo + " f(x) =", j.latex, j.valor)];
    itens.push(h("p", { class: `veredito tipo-${j.tipo_resultado}` }, j.veredito));
    if (j.esquerda !== null && j.direita !== null) {
      itens.push(h("dl", {},
        h("dt", {}, "Pela esquerda"), h("dd", {}, j.esquerda),
        h("dt", {}, "Pela direita"), h("dd", {}, j.direita)));
    }
    itens.push(resolucao(j.resolucao));
    const t = j.tabela;
    if (t.unica) {
      itens.push(tabela("Valores de f(x) quando x cresce", ["x", "f(x)"], t.unica.map((r) => [r.x, r.fx])));
    } else {
      itens.push(tabela("Aproximando de x pelos dois lados", ["x (esquerda)", "f(x)", "x (direita)", "f(x)"],
        t.esquerda.map((r, i) => [r.x, r.fx, t.direita[i].x, t.direita[i].fx])));
    }
    return itens.filter(Boolean);
  });

/* ---------- Derivadas ---------- */
ligar("derivadas",
  () => post("/api/derivadas", { expr: mat($("#d-expr").value), ordem: $("#d-ordem").value, ponto: mat($("#d-ponto").value) }),
  (j) => {
    const itens = [];
    j.ordens.forEach((o) => {
      itens.push(destaque(`${o.rotulo} =`, o.latex, `${o.rotulo} = ${o.texto}`,
        selo(o.estado, o.estado === "verificado" ? `Método: ${o.regra}.` : "Resultado do mecanismo simbólico.")));
    });
    if (j.ponto) {
      const p = j.ponto;
      itens.push(h("div", { class: "resultado" },
        h("p", { class: "rotulo" }, `No ponto x = ${p.a}`),
        h("dl", {},
          h("dt", {}, "f(a)"), h("dd", {}, p.fa),
          h("dt", {}, "f′(a)"), h("dd", {}, p.dfa),
          p.enesima ? h("dt", {}, `${p.rotulo_n.replace("(x)", "(a)")}`) : null, p.enesima ? h("dd", {}, p.enesima) : null,
          h("dt", {}, "Reta tangente"), h("dd", {}, `y = ${p.tangente}`)),
        h("p", { class: "linear" }, p.nota_tangente)));
    }
    if (j.criticos.length || (j.notas_criticos || []).length) {
      itens.push(h("div", { class: "resultado" },
        h("p", { class: "rotulo" }, "Pontos críticos de f"),
        j.criticos.length ? h("ul", { class: "lista-criticos" },
          j.criticos.map((c) => h("li", {}, h("strong", {}, `x = ${c.x}`), `, y = ${c.y}: ${c.tipo}`,
            h("span", { class: "motivo" }, ` — ${c.motivo}`)))) : h("p", { class: "linear" }, "Nenhum ponto crítico encontrado."),
        avisos(j.notas_criticos)));
    }
    j.ordens.forEach((o, i) => itens.push(resolucao(o.etapas, `Resolução de ${o.rotulo}`, i === j.ordens.length - 1)));
    return itens.filter(Boolean);
  });

/* ---------- Integrais ---------- */
$$("input[name='i-tipo']").forEach((r) => r.addEventListener("change", () => {
  $("#i-limites").hidden = $("input[name='i-tipo']:checked").value !== "definida";
}));
ligar("integrais",
  () => post("/api/integrais", {
    expr: mat($("#i-expr").value), tipo: $("input[name='i-tipo']:checked").value,
    a: mat($("#i-a").value), b: mat($("#i-b").value),
  }),
  (j) => {
    const entrada = h("p", { class: "linear" }, "Função interpretada: ", Matematica.inline(j.entrada.latex, j.entrada.texto));
    if (j.tipo === "indefinida") {
      const ver = j.verificacao;
      return [
        destaque("", j.latex, `∫ f(x) dx = ${j.valor}`, selo(ver.estado, ver.detalhe)),
        avisos(j.avisos),
        entrada,
        resolucao(j.resolucao),
      ].filter(Boolean);
    }
    const itens = [destaque(`${j.titulo} =`, j.latex, j.valor)];
    itens.push(selo(j.verificacao.estado, j.verificacao.detalhe));
    if (j.diverge) itens.push(h("p", { class: "veredito" }, "A integral diverge."));
    else if (j.aproximado) itens.push(h("p", { class: "linear" }, `Valor decimal: ${j.aproximado}`));
    itens.push(avisos(j.avisos), entrada);
    itens.push(resolucao(j.resolucao));
    return itens.filter(Boolean);
  });

/* ---------- Conferir a resposta do aluno ---------- */
(function conferirResposta() {
  const form = $("#form-conferir"), saida = $("#saida-conferir");
  if (!form) return;
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const botao = $("button.principal", form), rotulo = botao.textContent;
    botao.disabled = true; botao.textContent = "Conferindo…";
    try {
      const corpo = { expr: mat($("#i-expr").value), resposta: mat($("#c-resp").value) };
      if ($("#c-resp2").value.trim()) corpo.resposta2 = mat($("#c-resp2").value);
      const j = await post("/api/integrais/verificar", corpo);
      const v = j.verificacao;
      const linhas = [
        selo(v.estado, v.detalhe),
        j.modo === "primitiva" ? destaque("Derivada da sua resposta F(x)", j.derivada.bloco, "derivada da resposta") : null,
        j.modo === "primitiva" && !j.resposta.tem_constante
          ? h("p", { class: "linear" }, "Lembrete: uma primitiva completa termina com + C.") : null,
      ];
      saida.replaceChildren(...linhas.filter(Boolean));
    } catch (e) {
      erro(saida, e.message);
    } finally {
      botao.disabled = false; botao.textContent = rotulo;
    }
  });
})();

/* ---------- Botões do plano ---------- */
$("#z-mais").addEventListener("click", () => plano.zoom(0.5, 0.5, 0.75));
$("#z-menos").addEventListener("click", () => plano.zoom(0.5, 0.5, 1.33));
$("#z-reset").addEventListener("click", () => plano.reiniciar());

$("#form-funcoes").requestSubmit();


/* ---------- Tipos de função ---------- */
(function tiposDeFuncao() {
  const T = window.TiposFuncao;
  const grade = $("#tipos-grade"), det = $("#tipo-detalhe");
  if (!T || !grade) return;
  let tipoAtual = null, alvoLinha = 0;

  T.TIPOS.forEach((t) => {
    const b = h("button", { type: "button", class: "tipo-chip", "data-tipo": t.id, "aria-pressed": "false" },
      h("b", {}, t.nome), h("i", {}, t.resumo));
    b.addEventListener("click", () => escolher(t.id));
    grade.append(b);
  });

  const linhas = () => $$(".linha-func", lista);
  function atualizarAlvos() {
    const sel = $("#tipo-alvo"); if (!sel) return;
    const n = linhas().length;
    sel.replaceChildren(...Array.from({ length: n }, (_, i) => h("option", { value: String(i) }, `f${SUB[i]}(x)`)),
      ...(n < 4 ? [h("option", { value: "nova" }, "Nova função")] : []));
    sel.value = alvoLinha < n ? String(alvoLinha) : "0";
  }
  new MutationObserver(atualizarAlvos).observe(lista, { childList: true });

  function escolher(id) {
    tipoAtual = id;
    $$(".tipo-chip", grade).forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.tipo === id)));
    montar(id);
    gerar(true);
  }

  function montar(id) {
    const t = T.porId(id), cfg = T.configPadrao(id), val = T.valoresPadrao(id);
    det.hidden = false;
    const extras = (t.extras || []).map((e) => h("label", { class: "tipo-extra" }, e.rot,
      h("select", { "data-extra": e.id }, e.opcoes.map(([v, r]) => h("option", { value: v }, r)))));
    const params = t.params.map((p) => h("label", { "data-param": p.id }, p.rot,
      h("input", { type: "text", inputmode: "decimal", autocomplete: "off", spellcheck: "false",
        "data-param-input": p.id, value: val[p.id] })));
    det.replaceChildren(
      h("h3", {}, t.nome),
      h("p", { class: "tipo-formula" }, t.formula),
      h("p", { class: "tipo-desc" }, t.descricao),
      ...extras,
      h("div", { class: "tipo-params", role: "group", "aria-label": "Coeficientes" }, params),
      h("p", { class: "tipo-erro", id: "tipo-erro", role: "alert", hidden: "" }),
      h("p", { class: "tipo-aviso", id: "tipo-aviso", hidden: "" }),
      h("div", { class: "tipo-gerada" }, "Expressão gerada:", h("code", { id: "tipo-expr" }, "—")),
      h("label", { class: "tipo-alvo" }, "Escrever em", h("select", { id: "tipo-alvo" })),
      h("p", { class: "tipo-desc" }, "A expressão é escrita na linha escolhida da lista de funções, onde você ainda pode editá-la livremente."),
      h("div", { class: "tipo-acoes" },
        h("button", { type: "button", class: "principal", id: "tipo-tracar" }, "Calcular e traçar gráfico")));
    $$("[data-extra]", det).forEach((el) => { el.value = cfg[el.dataset.extra]; el.addEventListener("change", () => { atualizarVisiveis(); gerar(true); }); });
    $$("[data-param-input]", det).forEach((el) => el.addEventListener("input", () => gerar(true)));
    $("#tipo-alvo").addEventListener("change", (e) => { alvoLinha = e.target.value === "nova" ? linhas().length : +e.target.value; gerar(true); });
    $("#tipo-tracar").addEventListener("click", () => { if (gerar(true)) $("#form-funcoes").requestSubmit(); });
    atualizarAlvos();
    atualizarVisiveis();
  }

  function config() {
    const c = {};
    $$("[data-extra]", det).forEach((el) => { c[el.dataset.extra] = el.value; });
    return c;
  }
  function atualizarVisiveis() {
    const t = T.porId(tipoAtual), c = { ...T.configPadrao(tipoAtual), ...config() };
    t.params.forEach((p) => {
      const l = $(`[data-param="${p.id}"]`, det);
      if (l) l.hidden = !!(p.visivel && !p.visivel(c));
    });
  }

  // Escreve a expressão na linha escolhida. Devolve true se havia expressão válida.
  function gerar(escrever) {
    if (!tipoAtual) return false;
    const val = {};
    $$("[data-param-input]", det).forEach((el) => { val[el.dataset.paramInput] = el.value; });
    const r = T.gerar(tipoAtual, val, config());
    const e = $("#tipo-erro"), a = $("#tipo-aviso");
    e.hidden = !r.erro; e.textContent = r.erro || "";
    a.hidden = !r.aviso.length; a.textContent = r.aviso.join(" ");
    $("#tipo-expr").textContent = r.expr ?? "—";
    if (!r.expr || !escrever) return !!r.expr;
    let campos = linhas().map((l) => $("input", l));
    let alvo = $("#tipo-alvo").value;
    let campo;
    if (alvo === "nova" || !campos.length) { campo = novaLinha(); atualizarAlvos(); $("#tipo-alvo").value = String(linhas().length - 1); alvoLinha = linhas().length - 1; }
    else campo = campos[Math.min(+alvo, campos.length - 1)];
    campo.value = r.expr;
    campo.dispatchEvent(new Event("input", { bubbles: true }));
    return true;
  }
})();

/* ---------- Histórico, cópia e relatório imprimível ---------- */
const HIST_KEY = "calculo-historico-v1";
function lerHistorico() {
  try { return JSON.parse(localStorage.getItem(HIST_KEY) || "[]").slice(0, 20); }
  catch { return []; }
}
function desenharHistorico() {
  const ol = $("#lista-historico");
  if (!ol) return;
  const itens = lerHistorico();
  ol.replaceChildren();
  if (!itens.length) {
    ol.append(h("li", {}, "Nenhum cálculo salvo."));
    return;
  }
  itens.forEach((item) => ol.append(h("li", {},
    h("strong", {}, `${item.modulo} · ${item.data}`),
    h("p", {}, item.resumo))));
}
function salvarHistorico(modulo, resumo) {
  const itens = lerHistorico();
  itens.unshift({ modulo, data: new Date().toLocaleString("pt-BR"), resumo: resumo.slice(0, 1200) });
  try { localStorage.setItem(HIST_KEY, JSON.stringify(itens.slice(0, 20))); }
  catch { /* armazenamento indisponível: cálculo continua normalmente */ }
  desenharHistorico();
}
$("#limpar-historico")?.addEventListener("click", () => {
  try { localStorage.removeItem(HIST_KEY); } catch {}
  desenharHistorico();
});
$("#copiar-resultados")?.addEventListener("click", async () => {
  const ativoSaida = $(`#saida-${ativo}`);
  const texto = (ativoSaida ? textoVisivel(ativoSaida) : "").trim();
  if (!texto) return;
  try {
    await navigator.clipboard.writeText(texto);
    $("#copiar-resultados").textContent = "Copiado!";
    setTimeout(() => $("#copiar-resultados").textContent = "Copiar resultados", 1600);
  } catch {
    $("#copiar-resultados").textContent = "Cópia indisponível";
  }
});
$("#imprimir-relatorio")?.addEventListener("click", () => window.print());
desenharHistorico();

/* ---------- Painéis da direita: gráfico, resultados e histórico (um aberto por vez) ---------- */
(function paineisDaDireita() {
  const NOMES = ["plano", "resultados", "historico"];
  const ROT = { plano: "gráfico", resultados: "resultados", historico: "histórico" };
  const MODULOS = { funcoes: "Funções", limites: "Limites", derivadas: "Derivadas", integrais: "Integrais" };
  const CHAVE = "calculo-painel-aberto-v1";
  const el = (n) => ({ bloco: $(`#bloco-${n}`), corpo: $(`#${n}-corpo`), btn: $(`#${n}-toggle`), resumo: $(`#${n}-resumo`) });
  let aberto = "plano";

  function aplicar(n, min) {
    const { bloco, corpo, btn } = el(n);
    bloco.classList.toggle("minimizado", min);
    corpo.hidden = min;
    btn.setAttribute("aria-expanded", String(!min));
    const texto = `${min ? "Expandir" : "Minimizar"} ${ROT[n]}`;
    $(".rot", btn).textContent = texto;
    btn.title = texto;
  }
  // resumo curto, mostrado só no painel minimizado, para não esconder que os dados continuam lá
  function resumos() {
    const nCurvas = plano.spec && plano.spec.series ? plano.spec.series.length : 0;
    const temRes = $(`#saida-${ativo}`)?.childElementCount > 0;
    const nHist = lerHistorico().length;
    const textos = {
      plano: nCurvas ? `${nCurvas} curva${nCurvas > 1 ? "s" : ""} guardada${nCurvas > 1 ? "s" : ""}` : "sem curvas",
      resultados: temRes ? `${MODULOS[ativo]} · pronto` : "vazio",
      historico: `${nHist} cálculo${nHist === 1 ? "" : "s"}`,
    };
    NOMES.forEach((n) => { el(n).resumo.textContent = n === aberto ? "" : `· ${textos[n]}`; });
  }
  function abrir(n, salvar = true) {
    aberto = n;
    NOMES.forEach((x) => aplicar(x, x !== n));
    resumos();
    if (salvar) { try { localStorage.setItem(CHAVE, n || "nenhum"); } catch { /* sem armazenamento */ } }
    if (n === "plano") requestAnimationFrame(() => plano.redimensionar());
  }
  NOMES.forEach((n) => el(n).btn.addEventListener("click", () => abrir(aberto === n ? null : n)));
  window.abrirBloco = abrir;

  const definirOriginal = plano.definir.bind(plano);
  plano.definir = async (spec) => { await definirOriginal(spec); resumos(); };
  new MutationObserver(resumos).observe($("#resultados-corpo"), { childList: true, subtree: true });
  new MutationObserver(resumos).observe($("#lista-historico"), { childList: true });
  $$(".abas button").forEach((b) => b.addEventListener("click", resumos));

  // impressão: mostra gráfico e resultados mesmo se estiverem minimizados
  let antes;
  window.addEventListener("beforeprint", () => {
    antes = aberto; aplicar("plano", false); aplicar("resultados", false); plano.redimensionar();
  });
  window.addEventListener("afterprint", () => { if (antes !== undefined) { abrir(antes, false); antes = undefined; } });

  let inicial = "plano";
  try { inicial = localStorage.getItem(CHAVE) || "plano"; } catch { /* ignora */ }
  abrir(NOMES.includes(inicial) ? inicial : inicial === "nenhum" ? null : "plano", false);
})();

/* ---------- No computador, o painel da direita tem a mesma altura do teclado ---------- */
(function igualarAoTeclado() {
  const mk = $("#mk"), dir = $("#direita"), q = window.matchMedia("(min-width: 1240px)");
  const ajustar = () => { dir.style.height = q.matches && mk.offsetHeight > 0 ? `${mk.offsetHeight}px` : ""; };
  new ResizeObserver(ajustar).observe(mk);
  q.addEventListener("change", ajustar);
  ajustar();
})();
