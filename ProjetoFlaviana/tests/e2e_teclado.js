// Teste de ponta a ponta no navegador (opcional; precisa de Playwright e do servidor rodando).
//   python app.py            (em outro terminal)
//   node tests/e2e_teclado.js [http://127.0.0.1:5000] [pasta-das-capturas]
const { chromium } = require(process.env.PLAYWRIGHT_PATH || "playwright");

const URL = process.argv[2] || "http://127.0.0.1:5000";
const SHOTS = process.argv[3] || null;
const falhas = [];
const ok = (cond, msg) => { console.log(`${cond ? "  ok " : "  FALHOU"}  ${msg}`); if (!cond) falhas.push(msg); };

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 1000 } });
  const page = await ctx.newPage();
  const erros = [];
  page.on("pageerror", (e) => erros.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") erros.push(m.text()); });
  await page.goto(URL);
  await page.waitForSelector(".mk-tecla");

  const teclas = async (...ids) => { for (const id of ids) await page.click(`.mk-tecla[data-tecla="${id}"]`); };
  const campo = () => page.locator("input[data-math]:visible").first();
  const valor = async () => campo().inputValue();
  const prévia = () => page.locator("#mk-previa").innerHTML();
  const limpar = async () => { await campo().focus(); await teclas("limpa"); };
  const aba = async (mod) => { await page.click(`#aba-${mod}`); };
  const saida = (mod) => page.locator(`#saida-${mod}`);
  const esperarResultado = async (mod) => {
    await page.waitForFunction((m) => {
      const s = document.querySelector(`#saida-${m}`);
      return s && s.textContent.trim().length > 0 && !document.querySelector("button.principal:disabled");
    }, mod, { timeout: 30000 });
  };
  const botaoCalcular = () => teclas("ok");

  console.log("\n== Teclado visual ==");

  // 1) x^2+3x+5
  await aba("funcoes"); await limpar();
  await campo().focus();
  await teclas("x", "pot", "2", "prox", "som", "3", "x", "som", "5");
  ok(await valor() === "x^(2)+3x+5", `1) x²+3x+5 -> "${await valor()}"`);
  ok((await prévia()).includes("m-sup"), "1) prévia mostra expoente");
  await botaoCalcular(); await esperarResultado("funcoes");
  ok(/x\^2 \+ 3·x \+ 5|x\^2/.test(await saida("funcoes").innerText()), "1) a análise da função aparece");

  // 2) (x²-9)/(x-3)
  await limpar();
  await teclas("frac", "x", "quad", "sub", "9", "prox", "x", "sub", "3");
  ok(await valor() === "(x^2-9)/(x-3)", `2) fração -> "${await valor()}"`);
  const p2 = await prévia();
  ok(p2.includes("m-frac") && p2.includes("m-num") && p2.includes("m-den"), "2) prévia mostra fração vertical");
  await botaoCalcular(); await esperarResultado("funcoes");
  ok((await saida("funcoes").innerText()).includes("x"), "2) calcula normalmente");

  // 3) raiz
  await limpar();
  await teclas("raiz", "x", "quad", "som", "4");
  ok(await valor() === "sqrt(x^2+4)", `3) raiz -> "${await valor()}"`);
  ok((await prévia()).includes("m-rad"), "3) prévia mostra radical");

  // 4) e^(2x)+3x^2
  await limpar();
  await teclas("exp", "2", "x", "prox", "som", "3", "x", "quad");
  ok(await valor() === "e^(2x)+3x^2", `4) exponencial -> "${await valor()}"`);

  // 5) limite
  await limpar();
  await teclas("lim", "0", "prox", "frac", "sen", "x", "prox", "x");
  ok(await valor() === "lim_(x→0) ((sen(x))/(x))", `5) limite -> "${await valor()}"`);
  ok((await prévia()).includes("m-lim"), "5) prévia mostra lim com a variável embaixo");
  await botaoCalcular();
  await page.waitForSelector("#aba-limites[aria-selected='true']");
  await esperarResultado("limites");
  const l = await saida("limites").innerText();
  ok(/1/.test(l) && !/erro/i.test(l), `5) vai ao módulo Limites e dá 1`);
  ok(await page.inputValue("#l-expr") === "sin(x)/x" && await page.inputValue("#l-ponto") === "0", "5) campos do módulo foram preenchidos");

  // 6) integral
  await aba("funcoes"); await limpar();
  await teclas("int", "3", "x", "quad", "som", "2", "x", "som", "1");
  ok(await valor() === "∫(3x^2+2x+1) dx", `6) integral -> "${await valor()}"`);
  ok((await prévia()).includes("m-int"), "6) prévia mostra ∫ … dx");
  await botaoCalcular();
  await page.waitForSelector("#aba-integrais[aria-selected='true']");
  await esperarResultado("integrais");
  // o resultado agora é fórmula renderizada; o texto linear fica na alternativa textual (Matematica.textoDe)
  const it = await saida("integrais").evaluate((el) => Matematica.textoDe(el));
  ok(/x\^3/.test(it) && /x\^2/.test(it), "6) integral = x³ + x² + x + C");

  // 7) derivada
  await aba("funcoes"); await limpar();
  await teclas("ddx", "x", "pot", "3", "prox", "som", "2", "x", "quad", "sub", "5", "x");
  ok(await valor() === "d/dx(x^(3)+2x^2-5x)", `7) derivada -> "${await valor()}"`);
  await botaoCalcular();
  await page.waitForSelector("#aba-derivadas[aria-selected='true']");
  await esperarResultado("derivadas");
  ok(/3·x\^2 \+ 4·x - 5/.test(await saida("derivadas").evaluate((el) => Matematica.textoDe(el))), "7) derivada = 3x² + 4x − 5");

  console.log("\n== Teclado físico ==");
  const digitar = async (mod, texto) => {
    await aba(mod);
    const c = campo(); await c.fill(""); await c.focus(); await page.keyboard.type(texto);
  };
  await digitar("funcoes", "x^2+3x+5");
  ok(await valor() === "x^2+3x+5", "digitar x^2+3x+5");
  await page.keyboard.press("Enter"); await esperarResultado("funcoes");
  ok(true, "Enter calcula");
  await digitar("funcoes", "lim_(x->0) sen(x)/x");
  await page.keyboard.press("Enter");
  await page.waitForSelector("#aba-limites[aria-selected='true']"); await esperarResultado("limites");
  ok(/1/.test(await saida("limites").innerText()), "limite digitado à mão vai ao módulo Limites");
  await digitar("funcoes", "∫_(0)^(3) x^2 dx");
  await page.keyboard.press("Enter");
  await page.waitForSelector("#aba-integrais[aria-selected='true']"); await esperarResultado("integrais");
  ok(/9/.test(await saida("integrais").innerText()), "integral definida de 0 a 3 de x² = 9");

  console.log("\n== Edição ==");
  await aba("funcoes");
  const c = campo(); await c.fill(""); await c.focus(); await page.keyboard.type("3x+5");
  await page.evaluate(() => { const i = document.querySelector("input[data-math]:not([hidden])"); i.setSelectionRange(2, 2); });
  await teclas("pot");
  ok(await valor() === "3x^(□)+5", `inserção no meio, no cursor -> "${await valor()}"`);
  await page.keyboard.type("2");
  ok(await valor() === "3x^(2)+5", "o □ selecionado é substituído ao digitar");
  await teclas("dir", "dir", "apaga");
  ok((await valor()).length === 7, `apagar um símbolo -> "${await valor()}"`);
  await c.fill("(□)/(□)"); await c.focus(); await c.evaluate((i) => i.setSelectionRange(1, 2));
  await page.keyboard.press("Tab");
  ok(await c.evaluate((i) => i.value.slice(i.selectionStart, i.selectionEnd)) === "□" && await c.evaluate((i) => i.selectionStart) === 5, "Tab pula para o próximo □");
  await c.fill("x^2-9"); await c.evaluate((i) => i.setSelectionRange(0, 5));
  await teclas("frac");
  ok(await valor() === "(x^2-9)/(□)", "selecionar e tocar em fração põe o trecho no numerador");
  await teclas("limpa");
  ok(await valor() === "", "AC limpa tudo");

  console.log("\n== Outros botões ==");
  await c.fill(""); await c.focus();
  await teclas("quad", "col", "abs", "ln", "log", "logb", "asen", "intd", "soma", "prod");
  ok((await prévia()).length > 0, "botões estruturais inserem sem erro");
  await c.fill(""); await c.focus();
  await teclas("soma", "1", "prox", "3", "prox", "x", "pot", "prox");
  await c.fill("Σ_(k=1)^(3) k*x^k");
  await botaoCalcular(); await esperarResultado("funcoes");
  ok(/x\^3/.test(await saida("funcoes").innerText()), "somatório Σ k·x^k (k de 1 a 3) é calculado");
  await c.fill("log10(x)"); await botaoCalcular(); await esperarResultado("funcoes");
  ok(/log/.test(await saida("funcoes").innerText()), "log na base 10 é calculado");
  await c.fill("[x+1]/2"); await botaoCalcular(); await esperarResultado("funcoes");
  ok(!/Não consigo|erro/i.test(await saida("funcoes").innerText()), "colchetes viram parênteses");
  await c.fill("x^2 = 4"); await botaoCalcular();
  await page.waitForSelector("#saida-funcoes .erro");
  ok(/não é usado aqui/.test(await saida("funcoes").innerText()), "igual solto dá mensagem clara");
  await c.fill("lim_(x→"); await botaoCalcular();
  await page.waitForSelector("#saida-funcoes .erro");
  ok(true, "estrutura incompleta mostra erro, sem travar");

  console.log("\n== Funcionalidades existentes ==");
  await c.fill("x^2 - 4"); await botaoCalcular(); await esperarResultado("funcoes");
  ok(await page.locator("#plano").isVisible(), "gráfico continua sendo traçado");
  ok((await page.locator("#lista-historico li").count()) >= 3, "histórico de cálculos continua registrando");
  await aba("limites");
  await page.fill("#l-expr", "sen(x)/x"); await page.fill("#l-ponto", "0");
  await page.click("#form-limites button.principal"); await esperarResultado("limites");
  ok(/1/.test(await saida("limites").innerText()), "limites pelo formulário continuam funcionando");
  await aba("derivadas");
  await page.fill("#d-expr", "x*e^x"); await page.fill("#d-ponto", "1"); await page.click("#form-derivadas button.principal");
  await esperarResultado("derivadas");
  ok(/reta tangente|tangente/i.test(await saida("derivadas").innerText()), "derivada com reta tangente continua igual");

  console.log("\n== Layout ==");
  if (SHOTS) {
    await aba("funcoes"); await c.fill("(x^2-9)/(x-3)"); await c.focus(); await page.waitForTimeout(150);
    await page.screenshot({ path: `${SHOTS}/desktop.png`, fullPage: false });
    await aba("limites"); await page.fill("#l-expr", "lim_(x→0) ((sen(x))/(x))"); await page.focus("#l-expr");
    await page.waitForTimeout(150);
    await page.locator(".mk-previa").screenshot({ path: `${SHOTS}/previa-lim.png` });
    const m = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, hasTouch: true, isMobile: true });
    const mp = await m.newPage();
    await mp.goto(URL); await mp.waitForSelector(".mk-tecla");
    await mp.fill("input[data-math]", "(x^2-9)/(x-3)");
    await mp.locator("#mk").scrollIntoViewIfNeeded();
    await mp.screenshot({ path: `${SHOTS}/mobile.png`, fullPage: false });
    const larguraPagina = await mp.evaluate(() => document.documentElement.scrollWidth);
    ok(larguraPagina <= 392, `celular: sem rolagem horizontal (largura ${larguraPagina}px)`);
    const menor = await mp.evaluate(() => Math.min(...[...document.querySelectorAll(".mk-tecla")].map((b) => b.getBoundingClientRect().height)));
    ok(menor >= 44, `celular: teclas com pelo menos 44px de altura (${Math.round(menor)}px)`);
    const t = await browser.newContext({ viewport: { width: 820, height: 1100 } });
    const tp = await t.newPage(); await tp.goto(URL); await tp.waitForSelector(".mk-tecla");
    await tp.locator("#mk").scrollIntoViewIfNeeded();
    await tp.screenshot({ path: `${SHOTS}/tablet.png`, fullPage: false });
  }

  ok(erros.length === 0, `sem erros no console do navegador ${erros.length ? JSON.stringify(erros) : ""}`);
  await browser.close();
  console.log(falhas.length ? `\n${falhas.length} falha(s)` : "\nTodos os testes de navegador passaram.");
  process.exit(falhas.length ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
