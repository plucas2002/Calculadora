// Teste de ponta a ponta: resolução vertical, verificação, ARIA/teclado e responsividade.
//   python app.py            (em outro terminal)
//   node tests/e2e_resolucao.js [http://127.0.0.1:5000] [pasta-das-capturas]
const { chromium } = require(process.env.PLAYWRIGHT_PATH || "playwright");

const URL = process.argv[2] || "http://127.0.0.1:5000";
const SHOTS = process.argv[3] || null;
const falhas = [];
const ok = (cond, msg) => { console.log(`${cond ? "  ok " : "  FALHOU"}  ${msg}`); if (!cond) falhas.push(msg); };
const TAMANHOS = [["desktop", 1440, 900], ["notebook", 1280, 800], ["tablet", 1024, 768], ["celular", 390, 844], ["pequena", 320, 700]];

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  const erros = [];
  page.on("pageerror", (e) => erros.push(e.message));
  // o 400 do teste de "ordem 9" é esperado (entrada inválida de propósito)
  page.on("console", (m) => { if (m.type() === "error" && !/status of 400/.test(m.text())) erros.push(m.text()); });
  await page.goto(URL);
  await page.waitForSelector(".mk-tecla");

  const aba = (m) => page.click(`#aba-${m}`);
  const esperar = (mod, sel) => page.waitForSelector(`#saida-${mod} ${sel}`, { timeout: 60000 });
  const calcular = (form) => page.click(`#form-${form} button.principal`);

  console.log("\n== Abas (WAI-ARIA Tabs) ==");
  await page.focus("#aba-funcoes");
  await page.keyboard.press("ArrowRight");
  ok(await page.getAttribute("#aba-limites", "aria-selected") === "true", "seta → ativa a aba seguinte");
  ok(await page.getAttribute("#aba-limites", "tabindex") === "0" && await page.getAttribute("#aba-funcoes", "tabindex") === "-1", "roving tabindex");
  await page.keyboard.press("End");
  ok(await page.getAttribute("#aba-integrais", "aria-selected") === "true", "End vai para a última aba");
  await page.keyboard.press("Home");
  ok(await page.getAttribute("#aba-funcoes", "aria-selected") === "true", "Home vai para a primeira aba");

  console.log("\n== Derivadas ==");
  await aba("derivadas");
  ok(await page.inputValue("#d-ponto") === "", "campo opcional d-ponto começa vazio");
  await page.fill("#d-expr", "(2*x^3-5*x^2+4)^4");
  await page.fill("#d-ordem", "1");
  await calcular("derivadas");
  await esperar("derivadas", ".etapa");
  ok(await page.locator("#saida-derivadas .etapa").count() === 6, "seis etapas de resolução");
  await page.waitForSelector("#saida-derivadas .eq-ok", { timeout: 20000 });
  ok(await page.locator("#saida-derivadas .selo-verificado").count() >= 1, "selo Verificado com ícone e texto");
  const caixas = await page.$$eval("#saida-derivadas .etapa", (els) => els.map((e) => { const r = e.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.top)]; }));
  ok(caixas.every((c, i) => i === 0 || (c[1] > caixas[i - 1][1] && Math.abs(c[0] - caixas[0][0]) <= 1)), "etapas empilhadas em uma única coluna (mesmo x, y crescente)");
  ok(await page.locator("#saida-derivadas .katex").count() > 0, "fórmulas renderizadas (frações/expoentes) com KaTeX local");
  ok(await page.locator("#saida-derivadas .katex .mfrac, #saida-derivadas .katex .msupsub").count() > 0, "frações/expoentes presentes na renderização");
  // ordem 3 com ponto
  await page.fill("#d-expr", "x^4"); await page.fill("#d-ordem", "3"); await page.fill("#d-ponto", "2");
  await calcular("derivadas");
  await page.waitForFunction(() => /Reta tangente/.test(document.querySelector("#saida-derivadas").textContent), null, { timeout: 60000 });
  const t3 = await page.locator("#saida-derivadas").textContent();
  ok(/f‴\(x\) =/.test(t3) && /24/.test(t3), "terceira derivada de x⁴ (24x) exibida");
  ok(/sempre calculada com a 1ª derivada/.test(t3), "reta tangente diferenciada da derivada de ordem n");
  // ordem inválida
  await page.fill("#d-ordem", "9"); await page.fill("#d-ponto", "");
  await calcular("derivadas");
  await page.waitForSelector("#saida-derivadas .erro");
  ok(/entre 1 e 5/.test(await page.locator("#saida-derivadas .erro").textContent()), "ordem 9 gera mensagem clara (não vira 5)");

  console.log("\n== Integrais ==");
  await aba("integrais");
  await page.fill("#i-expr", "x^3*sqrt(x^4+5)");
  await calcular("integrais");
  await esperar("integrais", ".selo");
  ok(await page.locator("#saida-integrais .selo-verificado").count() >= 1, "integral por substituição: Verificado");
  ok(/\+ C/.test(await page.locator("#saida-integrais .eq-alt").first().textContent()), "constante C exibida");
  await page.fill("#i-expr", "(x^4+5)^(3/2)/6");
  await calcular("integrais");
  await page.waitForFunction(() => /hyper/.test(document.querySelector("#saida-integrais").textContent), null, { timeout: 60000 });
  ok(await page.locator("#saida-integrais .selo-inconclusivo").count() >= 1, "resultado com hyper: Inconclusivo (não 'falhou')");
  ok(await page.locator("#saida-integrais .selo-falhou").count() === 0, "resultado especial não é marcado como erro");
  // conferir resposta
  await page.fill("#i-expr", "x*exp(2*x)");
  await page.click("#conferir > summary");
  await page.fill("#c-resp", "(x-1)*exp(2*x)/4+C");
  await page.click("#form-conferir button.principal");
  await page.waitForSelector("#saida-conferir .selo");
  ok(await page.locator("#saida-conferir .selo-falhou").count() === 1, "resposta errada rejeitada (Falhou)");
  await page.fill("#c-resp", "(2*x-1)*exp(2*x)/4+C");
  await page.click("#form-conferir button.principal");
  await page.waitForSelector("#saida-conferir .selo-verificado");
  ok(true, "resposta correta com +C aceita (Verificado)");

  console.log("\n== Limites ==");
  await aba("limites");
  await page.fill("#l-expr", "1/x"); await page.fill("#l-ponto", "0");
  await calcular("limites");
  await page.waitForFunction(() => /laterais são diferentes/.test(document.querySelector("#saida-limites").textContent), null, { timeout: 60000 });
  ok(/−∞/.test(await page.locator("#saida-limites").textContent()), "1/x em 0: laterais −∞ e +∞ explicados");

  console.log("\n== Responsividade (derivadas e integrais) ==");
  await aba("derivadas"); await page.fill("#d-expr", "(2*x^3-5*x^2+4)^4"); await page.fill("#d-ordem", "2"); await page.fill("#d-ponto", "");
  await calcular("derivadas");
  await page.evaluate(() => { const r = document.querySelector("#resultados-toggle"); if (r.getAttribute("aria-expanded") !== "true") r.click(); });
  await page.waitForSelector("#saida-derivadas details[open] .etapa .eq-ok", { timeout: 60000 });
  for (const [nome, w, h] of TAMANHOS) {
    await page.setViewportSize({ width: w, height: h });
    await calcular("derivadas"); // as quebras de linha das fórmulas dependem da largura disponível
    await page.waitForLoadState("networkidle");
    await page.waitForSelector("#saida-derivadas details[open] .etapa .eq-ok", { timeout: 60000 });
    await page.waitForTimeout(700);
    const m = await page.evaluate(() => ({
      pagina: document.documentElement.scrollWidth - window.innerWidth,
      cortadas: [...document.querySelectorAll("#saida-derivadas .eq")].filter((e) => e.scrollWidth > e.clientWidth + 1).length,
      total: document.querySelectorAll("#saida-derivadas .eq").length,
    }));
    ok(m.pagina <= 0, `${nome} ${w}×${h}: sem rolagem horizontal na página`);
    ok(m.cortadas === 0, `${nome} ${w}×${h}: nenhuma das ${m.total} fórmulas cortada ou rolando`);
    if (SHOTS) {
      await page.evaluate(() => { const r = document.querySelector("#resultados-toggle"); if (r.getAttribute("aria-expanded") !== "true") r.click(); });
      await page.screenshot({ path: `${SHOTS}/derivadas_${nome}.png`, fullPage: false });
    }
  }

  ok(erros.length === 0, `nenhum erro no console${erros.length ? ": " + erros.slice(0, 3).join(" | ") : ""}`);
  await browser.close();
  console.log(falhas.length ? `\n${falhas.length} falha(s)` : "\nTudo certo.");
  process.exit(falhas.length ? 1 : 0);
})();
