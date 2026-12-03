// Gera capturas de tela do resultado de cada módulo em vários tamanhos.
//   node tests/capturas.js http://127.0.0.1:5000 pasta [prefixo]
const { chromium } = require(process.env.PLAYWRIGHT_PATH || "playwright");
const URL = process.argv[2] || "http://127.0.0.1:5000";
const PASTA = process.argv[3] || ".";
const PREF = process.argv[4] || "depois";
const TAM = [["desktop", 1440, 900], ["tablet", 1024, 768], ["celular", 390, 844], ["pequena", 320, 700]];
const CASOS = [
  ["derivadas", { "#d-expr": "(2*x^3-5*x^2+4)^4", "#d-ordem": "1", "#d-ponto": "2" }, "#form-derivadas"],
  ["integrais", { "#i-expr": "x^3*sqrt(x^4+5)" }, "#form-integrais"],
  ["integrais_especial", { "#i-expr": "(x^4+5)^(3/2)/6" }, "#form-integrais"],
  ["limites", { "#l-expr": "(x^2-1)/(x-1)", "#l-ponto": "1" }, "#form-limites"],
];
(async () => {
  const b = await chromium.launch();
  for (const [nome, w, h] of TAM) {
    const ctx = await b.newContext({ viewport: { width: w, height: h } });
    const p = await ctx.newPage();
    await p.goto(URL); await p.waitForSelector(".mk-tecla");
    for (const [caso, campos, form] of CASOS) {
      const mod = caso.split("_")[0];
      await p.click(`#aba-${mod}`);
      for (const [sel, v] of Object.entries(campos)) await p.fill(sel, v);
      await p.click(`${form} button.principal`);
      await p.waitForFunction((m) => document.querySelector(`#saida-${m}`).children.length > 0 && !document.querySelector(`#saida-${m}`).textContent.includes("Calculando"), mod, { timeout: 60000 });
      await p.waitForLoadState("networkidle"); await p.waitForTimeout(1200);
      await p.evaluate(() => { const r = document.querySelector("#resultados-toggle"); if (r && r.getAttribute("aria-expanded") !== "true") r.click(); });
      await p.waitForTimeout(400);
      const alvo = await p.$(`#saida-${mod}`);
      await alvo.scrollIntoViewIfNeeded();
      await alvo.screenshot({ path: `${PASTA}/${PREF}_${caso}_${nome}.png` });
    }
    await ctx.close();
  }
  await b.close();
  console.log("capturas geradas em", PASTA);
})();
