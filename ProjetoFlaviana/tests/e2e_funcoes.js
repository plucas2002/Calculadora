// Teste de ponta a ponta (opcional): tipos de função, disposição da tela e painéis da direita.
//   python app.py            (em outro terminal)
//   node tests/e2e_funcoes.js [http://127.0.0.1:5000] [pasta-das-capturas]
const { chromium } = require(process.env.PLAYWRIGHT_PATH || "playwright");

const URL = process.argv[2] || "http://127.0.0.1:5000";
const SHOTS = process.argv[3] || null;
const falhas = [];
const ok = (cond, msg) => { console.log(`${cond ? "  ok " : "  FALHOU"}  ${msg}`); if (!cond) falhas.push(msg); };

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const page = await ctx.newPage();
  const erros = [];
  page.on("pageerror", (e) => erros.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") erros.push(m.text()); });
  await page.goto(URL);
  await page.waitForSelector(".mk-tecla");

  const txt = (mod) => page.locator(`#saida-${mod}`).textContent();
  const esperarTexto = (mod, re) => page.waitForFunction(([m, r]) =>
    new RegExp(r).test(document.querySelector(`#saida-${m}`).textContent), [mod, re.source], { timeout: 30000 });
  const linha = (i = 0) => page.locator("#lista-funcoes input").nth(i);
  const caixa = (sel) => page.locator(sel).boundingBox();
  const aberto = () => page.evaluate(() => ["plano", "resultados", "historico"]
    .filter((n) => document.getElementById(`${n}-toggle`).getAttribute("aria-expanded") === "true"));
  const pixels = () => page.evaluate(() => {
    const c = document.getElementById("plano"), d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data;
    let n = 0; for (let i = 0; i < d.length; i += 4) if (d[i] < 200 && d[i + 2] > 150 && d[i + 1] < 160) n++;
    return n;
  });
  const calcular = (form) => page.click(`#form-${form} button.principal`);

  console.log("\n== Tipos de função ==");
  ok(await page.locator(".tipo-chip").count() === 9, "9 tipos disponíveis (linear … trigonométricas)");
  await page.click('.tipo-chip[data-tipo="quadratica"]');
  ok(await page.locator(".tipo-formula").innerText() === "f(x) = ax² + bx + c", "mostra a fórmula geral da quadrática");
  ok(await page.inputValue('[data-param-input="a"]') === "1" && await page.inputValue('[data-param-input="b"]') === "-4"
    && await page.inputValue('[data-param-input="c"]') === "3", "coeficientes de exemplo a=1, b=-4, c=3");
  ok(await linha().inputValue() === "x^2 - 4x + 3", `expressão gerada -> "${await linha().inputValue()}"`);
  await page.fill('[data-param-input="b"]', "-5");
  ok(await linha().inputValue() === "x^2 - 5x + 3", "mudar o coeficiente regenera a expressão");
  await page.fill('[data-param-input="b"]', "-4");
  await page.click("#tipo-tracar");
  await esperarTexto("funcoes", /4·x \+ 3/);
  let t = await txt("funcoes");
  ok(/Função quadrática/.test(t) && /x = 1, x = 3/.test(t), "calcula e identifica a função quadrática com raízes 1 e 3");
  ok(/Crescente em/.test(t) && /Decrescente em/.test(t) && /Pontos importantes/.test(t) && /Vértice/.test(t), "análise mostra crescimento, pontos importantes e vértice");
  ok(await pixels() > 200, "gráfico foi desenhado");
  await page.fill('[data-param-input="a"]', "x");
  ok(/digite um número/.test(await page.locator("#tipo-erro").innerText()) && await linha().inputValue() === "x^2 - 4x + 3",
    "coeficiente inválido mostra erro e não altera a expressão");
  await page.fill('[data-param-input="a"]', "1");
  await page.click('.tipo-chip[data-tipo="polinomial"]');
  await page.selectOption('[data-extra="grau"]', "4");
  ok(await page.locator('[data-param="c4"]').isVisible() && !(await page.locator('[data-param="c5"]').isVisible()), "polinomial mostra só os coeficientes do grau escolhido");
  await page.click('.tipo-chip[data-tipo="trigonometrica"]');
  await page.selectOption('[data-extra="fn"]', "cos");
  await page.fill('[data-param-input="a"]', "2");
  ok(await linha().inputValue() === "2*cos(x)", `trigonométrica -> "${await linha().inputValue()}"`);
  await page.click('.tipo-chip[data-tipo="exponencial"]');
  await page.selectOption("#tipo-alvo", "nova");
  ok(await page.locator("#lista-funcoes input").count() === 2 && await linha(1).inputValue() === "2^x", "‘Nova função’ cria outra linha");

  console.log("\n== Entrada manual preservada ==");
  for (const expr of ["x² - 4", "sen(x)/x", "e^(-x)", "1/x", "√(x² + 4)"]) {
    await page.click("#lista-funcoes .remover >> nth=1").catch(() => {});
    await linha().fill(expr);
    await calcular("funcoes"); await page.waitForTimeout(500);
    await page.waitForFunction(() => !document.querySelector("#form-funcoes button.principal").disabled);
    const r = await txt("funcoes");
    ok(!/não consigo|erro/i.test(r) && r.length > 50, `digitar "${expr}" continua funcionando`);
  }
  await linha().fill("e^(-x)"); await calcular("funcoes"); await esperarTexto("funcoes", /exponencial/i);
  ok(true, "tipo identificado automaticamente para e^(-x)");

  console.log("\n== Disposição: teclado à esquerda, painéis à direita ==");
  ok(await page.locator(".exemplos").count() === 0, "botões de exemplos removidos");
  const k = await caixa("#mk"), co = await caixa(".coluna"), d = await caixa("#direita");
  ok(k.x < co.x && co.x < d.x && k.x + k.width <= co.x + 2 && co.x + co.width <= d.x + 2, `teclado (x=${Math.round(k.x)}) | entradas (x=${Math.round(co.x)}) | painéis (x=${Math.round(d.x)})`);
  ok(d.x + d.width >= 1440 - 40, "painéis ocupam o lado direito até a borda");
  ok(await page.locator(".tipo-exemplo").count() === 0 && await page.locator("#tipo-usar-exemplo").count() === 0, "linha de exemplo removida do seletor de tipos");
  ok(Math.abs(k.width - d.width) <= 2 && co.width > k.width + 20, `em Funções só a coluna do meio é maior (${Math.round(k.width)} / ${Math.round(co.width)} / ${Math.round(d.width)}px)`);
  await page.click("#aba-limites"); await page.waitForTimeout(150);
  const [k2, c2, d2] = await Promise.all([caixa("#mk"), caixa(".coluna"), caixa("#direita")]);
  ok(Math.abs(k2.width - c2.width) <= 2 && Math.abs(c2.width - d2.width) <= 2, `nos outros módulos as três colunas têm a mesma largura (${Math.round(k2.width)} / ${Math.round(c2.width)} / ${Math.round(d2.width)}px)`);
  await page.click("#aba-funcoes"); await page.waitForTimeout(150);
  ok(k.height <= 560, `teclado e painéis mais compactos (altura ${Math.round(k.height)}px)`);
  ok(Math.abs(k.height - d.height) <= 2 && Math.abs(k.y - d.y) <= 2, `painéis com a mesma altura e posição do teclado (${Math.round(k.height)} / ${Math.round(d.height)}px)`);
  ok(k.y + k.height <= 1000 && d.y + d.height <= 1000, `teclado e painéis cabem na tela sem rolar (teclado até y=${Math.round(k.y + k.height)})`);
  const teclaMin = await page.evaluate(() => Math.min(...[...document.querySelectorAll(".mk-tecla")].map((e) => e.getBoundingClientRect().height)));
  ok(teclaMin >= 28, `teclas menores, mas ainda clicáveis (${Math.round(teclaMin)}px)`);
  await linha().fill("3x+5"); await linha().focus();
  await page.evaluate(() => document.querySelector("#lista-funcoes input").setSelectionRange(2, 2));
  await page.click('.mk-tecla[data-tecla="pot"]');
  ok(await linha().inputValue() === "3x^(□)+5", "teclado insere na posição do cursor");
  await page.keyboard.type("2");
  ok(await linha().inputValue() === "3x^(2)+5", "o espaço □ é preenchido normalmente");
  ok((await page.locator("#mk-previa").innerHTML()).includes("m-sup"), "pré-visualização continua mostrando o expoente");

  console.log("\n== Título e abas lado a lado ==");
  ok((await page.locator("h1").innerText()) === "Calculadora" && /^Calculadora/.test(await page.title()), "título da página é Calculadora");
  ok(await page.locator(".dica").count() === 0, "texto de dica ‘Escreva como no caderno…’ removido");
  const ab = await Promise.all(["plano", "resultados", "historico"].map((n) => caixa(`#bloco-${n} .bloco-cab`)));
  ok(Math.abs(ab[0].y - ab[1].y) <= 2 && Math.abs(ab[1].y - ab[2].y) <= 2 && ab[0].x < ab[1].x && ab[1].x < ab[2].x,
    `Gráfico, Resultados e Histórico lado a lado na horizontal (y=${Math.round(ab[0].y)}, ${Math.round(ab[1].y)}, ${Math.round(ab[2].y)})`);

  console.log("\n== Painéis: um aberto, os outros minimizados ==");
  await linha().fill("x^2 - 4"); await calcular("funcoes"); await page.waitForTimeout(800);
  ok(JSON.stringify(await aberto()) === '["plano"]', "gráfico aberto; resultados e histórico minimizados");
  const alturaPlano = (await caixa("#plano-corpo")).height;
  await page.click("#resultados-toggle");
  ok(JSON.stringify(await aberto()) === '["resultados"]', "abrir Resultados minimiza os outros dois");
  ok(!(await page.locator("#plano").isVisible()) && await page.locator("#saida-funcoes").isVisible(), "gráfico oculto e resultados visíveis");
  const alturaRes = (await caixa("#resultados-corpo")).height;
  await page.click("#historico-toggle");
  ok(JSON.stringify(await aberto()) === '["historico"]' && await page.locator("#lista-historico li").count() >= 3, "abrir Histórico minimiza os outros dois e lista os cálculos");
  const alturaHist = (await caixa("#historico-corpo")).height;
  ok(Math.abs(alturaPlano - alturaRes) <= 2 && Math.abs(alturaRes - alturaHist) <= 2, `painel aberto sempre do mesmo tamanho (${Math.round(alturaPlano)} / ${Math.round(alturaRes)} / ${Math.round(alturaHist)}px)`);
  ok(await page.evaluate(() => plano.spec.series.length >= 1), "dados do gráfico preservados enquanto minimizado");
  await page.click("#historico-toggle");
  ok((await aberto()).length === 0, "clicar no painel aberto minimiza; pode ficar tudo recolhido");
  ok((await caixa("#bloco-plano .bloco-cab")).height < 90 && /Gráfico/.test(await page.locator("#bloco-plano .bloco-titulo").innerText()), "painel minimizado ocupa pouco espaço e mantém o título");
  await page.click("#plano-toggle"); await page.waitForTimeout(600);
  const dim = await page.evaluate(() => { const c = document.getElementById("plano"); return [c.width / (window.devicePixelRatio || 1), c.clientWidth]; });
  ok(await pixels() > 200 && Math.abs(dim[0] - dim[1]) <= 1, `gráfico volta redimensionado, sem distorção (${Math.round(dim[1])}px)`);
  await page.click("#resultados-toggle");
  await page.reload(); await page.waitForSelector(".mk-tecla");
  ok(JSON.stringify(await aberto()) === '["resultados"]', "painel aberto é lembrado ao recarregar");
  await page.click("#plano-toggle"); await page.waitForTimeout(700);
  ok(await pixels() > 200, "após recarregar e abrir o gráfico, a curva aparece inteira");

  console.log("\n== Resultados: mesma fonte e tamanho, fundo na cor do sistema ==");
  const est = await page.evaluate(() => {
    const dt = getComputedStyle(document.querySelector("#saida-funcoes dt")), dd = getComputedStyle(document.querySelector("#saida-funcoes dd"));
    const li = getComputedStyle(document.querySelector("#saida-funcoes .lista-carac li"));
    return { dt: [dt.fontSize, dt.fontFamily], dd: [dd.fontSize, dd.fontFamily], li: li.fontSize,
      bg: getComputedStyle(document.getElementById("resultados-corpo")).backgroundColor };
  });
  ok(est.dt[0] === est.dd[0] && est.dt[1] === est.dd[1] && est.li === est.dd[0], `rótulos, valores e listas com a mesma fonte e tamanho (${est.dd[0]})`);
  ok(est.bg !== "rgb(255, 255, 255)" && est.bg !== "rgba(0, 0, 0, 0)", `painéis com cor de fundo própria (${est.bg})`);

  console.log("\n== Outros módulos e recursos ==");
  await page.click("#aba-limites"); await page.fill("#l-expr", "sen(x)/x"); await page.fill("#l-ponto", "0");
  await calcular("limites"); await esperarTexto("limites", /1/); await page.waitForTimeout(300);
  ok(JSON.stringify(await aberto()) === '["resultados"]', "após calcular um limite, os Resultados abrem sozinhos");
  ok(await page.locator("#mk").isVisible(), "teclado continua visível no módulo Limites");
  await page.click("#aba-derivadas"); await page.fill("#d-expr", "x^3 - 3x"); await page.fill("#d-ordem", "2"); await page.fill("#d-ponto", "1");
  await calcular("derivadas"); await esperarTexto("derivadas", /tangente/i);
  ok(/6·x/.test(await txt("derivadas")), "derivadas: 2ª ordem e reta tangente");
  await page.click("#aba-integrais"); await page.fill("#i-expr", "x^2"); await page.check("input[name='i-tipo'][value='definida']");
  await page.fill("#i-a", "0"); await page.fill("#i-b", "3"); await calcular("integrais"); await esperarTexto("integrais", /9/);
  ok(true, "integrais: ∫ x² de 0 a 3 = 9");
  await page.click("#aba-funcoes"); await calcular("funcoes"); await page.waitForTimeout(800);
  ok(JSON.stringify(await aberto()) === '["plano"]', "após traçar uma função, o gráfico abre sozinho");
  ok(await page.locator("#copiar-resultados").isVisible() && await page.locator("#imprimir-relatorio").isVisible(), "botões de copiar e imprimir presentes");
  await page.click("#aba-limites");
  ok(await page.locator("#saida-limites").isVisible() === false && (await aberto()).length === 1, "cada módulo mostra só a própria saída");
  await page.click("#aba-funcoes");
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/f-desktop.png` });

  console.log("\n== Responsividade ==");
  for (const [w, h, nome] of [[1000, 900, "tablet"], [390, 844, "celular"]]) {
    const cx = await browser.newContext({ viewport: { width: w, height: h }, hasTouch: w < 600, isMobile: w < 600 });
    const pg = await cx.newPage(); await pg.goto(URL); await pg.waitForSelector(".mk-tecla");
    await pg.evaluate(() => localStorage.clear()); await pg.reload(); await pg.waitForSelector(".mk-tecla");
    const kb = await pg.locator("#mk").boundingBox(), cb = await pg.locator(".coluna").boundingBox(), db = await pg.locator("#direita").boundingBox();
    if (w < 900) ok(cb.y < kb.y && kb.y < db.y, `${nome}: ordem vertical entradas → teclado → painéis`);
    else ok(db.x >= kb.x + kb.width - 2 && kb.y >= cb.y + cb.height - 2, `${nome}: teclado sob as entradas, painéis à direita`);
    const larg = await pg.evaluate(() => document.documentElement.scrollWidth);
    ok(larg <= w + 2, `${nome}: sem rolagem horizontal (${larg}px)`);
    await pg.locator('.tipo-chip[data-tipo="quadratica"]').scrollIntoViewIfNeeded();
    await pg.click('.tipo-chip[data-tipo="quadratica"]');
    ok(await pg.locator("#lista-funcoes input").first().inputValue() === "x^2 - 4x + 3", `${nome}: seleção de tipo funciona`);
    await pg.click("#resultados-toggle");
    ok(await pg.locator("#resultados-corpo").isVisible() && !(await pg.locator("#plano").isVisible()), `${nome}: painéis alternam`);
    if (SHOTS) await pg.screenshot({ path: `${SHOTS}/f-${nome}.png`, fullPage: false });
    await cx.close();
  }

  ok(erros.length === 0, `sem erros no console ${erros.length ? JSON.stringify(erros) : ""}`);
  await browser.close();
  console.log(falhas.length ? `\n${falhas.length} falha(s)` : "\nTodos os testes de navegador passaram.");
  process.exit(falhas.length ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
