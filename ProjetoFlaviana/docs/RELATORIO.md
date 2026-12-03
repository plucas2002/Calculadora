# Relatório técnico — ProjetoFlaviana (Prompt 3)

## 1. Síntese da pesquisa e decisões

Foram **consultadas** estas documentações oficiais (leitura da página):

| Fonte | O que sustentou |
|---|---|
| SymPy — Integrals (1.14) | `integrate(risch=True)` só prova "não elementar" quando devolve `NonElementaryIntegral`; uma `Integral` não avaliada **não** prova isso → mensagens distintas ("comprovadamente não elementar" × "não encontrei"). `integral_steps`/`manualintegrate` são um mecanismo separado do `integrate` → mantidos separados: `integrate` garante a resposta, `integral_steps` só explica, e só é exibido se o resultado dos passos passar na verificação. Integrais indefinidas não trazem a constante → `C` fica fora da expressão simbólica. |
| SymPy — Gotchas | `==` compara estrutura, não valor; `C` é nome reservado do SymPy; avaliação numérica com racionais → equivalência por diferença simbólica em cascata (expand, together/cancel, trigsimp, radsimp, simplify, expand_func, hyperexpand) e amostras racionais com 50 dígitos; nunca `==`. |
| MathJax 4 — Automatic Line Breaking | `displayOverflow: "linebreak"` e `linebreaks.width`; ambientes `aligned`. Implementado como motor opcional (não testado, ver pendências); a quebra em linhas do servidor garante o layout vertical com qualquer motor. |
| W3C WAI-ARIA APG — Tabs | `tablist/tab/tabpanel`, `aria-selected`, `aria-controls`, tabindex móvel, setas, Home e End, ativação automática. |

**Não consultadas nesta sessão** (decisões nessas áreas vieram de conhecimento prévio, sem citação): Flask (testes e segurança),
SymPy (calculus, parsing, assumptions), MDN `white-space`, Playwright (snapshots). KaTeX foi escolhido como motor padrão por estar disponível localmente
(o ambiente não tinha rede para baixar o MathJax) e funcionar offline.

## 2. Tabela de problemas

| # | Problema encontrado | Arquivo | Causa | Alteração | Teste |
|---|---|---|---|---|---|
| 1 | Ordem de derivada inválida convertida em silêncio (0, −3, 9, 2,5…) | `app.py` (`api_derivadas`) | conversão com limites (`max/min`) sem validar | `validar_ordem`: só inteiro de 1 a 5; senão HTTP 400 com mensagem | `test_ordem_invalida_nao_vira_1_nem_5`, `test_ordem_valida` |
| 2 | Campo opcional `d-ponto` vinha com `1` | `templates/index.html` | `value="1"` | vazio + placeholder + texto de ajuda | `test_ponto_opcional_vazio`, e2e |
| 3 | Gráfico sempre com f e f′, qualquer ordem | `app.py` | séries fixas | f + derivada da ordem pedida + tangente (1ª derivada, rotulada à parte) | `test_grafico_corresponde_a_ordem_pedida` |
| 4 | Pontos críticos sem tratar domínio, não-diferenciabilidade e casos inconclusivos | `app.py` | classificação simplificada | `pontos_criticos` reescrita: f′=0, f′ inexistente com f definida, 2ª derivada, mudança de sinal, "não é extremo", "inconclusivo" | `test_pontos_criticos_classificacao` |
| 5 | Primitiva com `hyper`/`gamma` marcada como falha (`verificada: False`) | `app.py` | `simplify(F′−f)==0` falso tratado como erro | três estados; numérico só detecta contraexemplo; "inconclusivo" quando coerente mas não certificável | `test_G_...`, `test_E_por_partes` |
| 6 | Letra `C` rejeitada ("variável desconhecida") | `app.py` | parser só aceita `x` | `C` separada da expressão (`separar_constante`/`ler_primitiva`), mensagem específica no campo comum | `test_I_constante_C` |
| 7 | Tempo limite não interrompia o cálculo | `app.py` (`com_limite_tempo`) | thread daemon + `join(timeout)` | processos de trabalho isolados, `terminate()` no estouro, substituição do processo, limite de concorrência | `test_tempo_limite_encerra_o_processo_e_nao_acumula` |
| 8 | Qualquer exceção virava HTTP 400 | `app.py` (`api`) | `except Exception` único | `ErroEntrada` 400, `ErroCalculo` 422, tempo 504, ocupado 503, interno 500 (sem vazar detalhes) | `test_erro_de_entrada_400_falha_interna_500` |
| 9 | Fórmulas longas em uma linha, rolagem horizontal | `static/style.css`, `app.js` | `<pre>` + `white-space: pre` + `pretty()` | LaTeX (`sympy.latex`) renderizado, `aligned`, quebra por termos/fatores/`=` conforme a largura | `TestFormatacaoLatex`, `e2e_resolucao` (5 tamanhos) |
| 10 | Limites: laterais iguais a ±∞ e diferentes não explicados | `app.py` | veredito genérico | classificação (finito, ±∞, laterais diferentes, oscila, fora do domínio, não determinado) e checagem de domínio real | `TestLimites` |
| 11 | Integral definida sem tratar divergência/impropriedade | `app.py` | valor do `integrate` aceito às cegas | limites de F, singularidades, conferência numérica independente, estados | `test_definidas` |
| 12 | Abas sem `aria-controls`, sem setas/Home/End | `index.html`, `app.js` | — | padrão APG de abas | `e2e_resolucao` |
| 13 | Gráfico/histórico/teclado | — | — | **sem alteração no desenho do gráfico** (já tinha curvas de 2,6 px, legenda, tangente tracejada, zoom e arraste); só a lógica das séries (item 3) | `e2e_funcoes` (passa) |

## 3. Relatório matemático (gerado por execuções reais da API)

Equivalência esperado × obtido conferida por **diferença simbólica** (`simplify(a − b) == 0`), nunca por texto.
No Teste A, a etapa "Desenvolvimento" exibe literalmente `4(2x³−5x²+4)³(6x²−10x)`; o resultado final aparece fatorado
(`8x(3x−5)(2x³−5x²+4)³`), equivalente.

### Derivadas

| Entrada | Ordem / ponto | Esperado | Obtido | Equivalente | Verificação |
|---|---|---|---|---|---|
| `(2*x^3-5*x^2+4)^4` | 1 / x=2 | `4*(2*x^3-5*x^2+4)^3*(6*x^2-10*x)  [f′(2) = 0]` | `8·x·(3·x - 5)·(2·x^3 - 5·x^2 + 4)^3` (f′(2) obtido = 0) | sim | verificado |
| `exp(x)*sin(x)` | 1 | `exp(x)*(sin(x)+cos(x))` | `(sin(x) + cos(x))·exp(x)` | sim | verificado |
| `x^4` | 2 | `12*x^2` | `12·x^2` | sim | verificado |
| `sin(x)/x` | 1 | `(x*cos(x)-sin(x))/x^2` | `cos(x)/x - sin(x)/x^2` | sim | verificado |
| `sqrt(x^2+1)` | 1 | `x/sqrt(x^2+1)` | `x/sqrt(x^2 + 1)` | sim | verificado |
| `x^x` | 1 | `x^x*(log(x)+1)` | `x^x·(log(x) + 1)` | sim | verificado |
| `atan(x^2)` | 1 | `2*x/(x^4+1)` | `2·x/(x^4 + 1)` | sim | verificado |

### Integrais indefinidas

| Entrada | Esperado | Obtido | Equivalente | Verificação (F′ − f) |
|---|---|---|---|---|
| `x^3*sqrt(x^4+5)` | `(x^4+5)^(3/2)/6 + C` | `(x^4 + 5)^(3/2)/6 + C` | sim (a menos de constante: confirmado por derivação) | verificado |
| `x*exp(2*x)` | `exp(2*x)*(2*x-1)/4 + C` | `(2·x - 1)·exp(2·x)/4 + C` | sim (a menos de constante: confirmado por derivação) | verificado |
| `(3*x^2+4*x-5)^3*(6*x+4)` | `(3*x^2+4*x-5)^4/4 + C` | `(3·x^2 + 4·x - 5)^4/4 + C` | sim (a menos de constante: confirmado por derivação) | verificado |
| `sin(x)*cos(x)` | `sin(x)^2/2 + C` | `sin(x)^2/2 + C` | sim (a menos de constante: confirmado por derivação) | verificado |
| `1/(x^2+1)` | `atan(x) + C` | `atan(x) + C` | sim (a menos de constante: confirmado por derivação) | verificado |
| `(x^4+5)^(3/2)/6` (Teste G) | primitiva não elementar (hipergeométrica) | `5·sqrt(5)·x·gamma(1/4)·hyper((-3/2, 1/4), (5/4,), x^4·exp_polar(I·pi)/5)/(24·gamma(5/4)) +…` | — | **inconclusivo** (funções especiais: gamma, hyper, exp_polar) |

### Conferência de respostas (Testes E, H, I)

| Integrando | Resposta digitada | Resultado | Detalhe |
|---|---|---|---|
| `x*exp(2*x)` | `(2*x-1)*exp(2*x)/4+C` | **verificado** | A diferença se reduz a 0 por expansão. |
| `x*exp(2*x)` | `(x-1)*exp(2*x)/4+C` | **falhou** | A diferença não é nula: em x = 1/2 vale aproximadamente 1.3591409. |
| `2*x` | `x^2 + C` | **verificado** | A derivada do resultado coincide exatamente com a função. |
| `sin(x)*cos(x)` | `sin(x)^2/2 + C` vs `-cos(2*x)/4 + C` | **verificado** | As funções diferem apenas pela constante 1/4. |
| `x` | `x^2/2` vs `x^2/3` | **falhou** | A diferença não é nula: em x = 1/2 vale aproximadamente 0.16666667. |

### Integrais definidas e impróprias

| Integral | Valor obtido | Estado | Observação |
|---|---|---|---|
| ∫ de 0 até 3 de `x^2` | `9` | verificado (numérico: concorda) |  |
| ∫ de 0 até 1 de `1/sqrt(x)` | `2` | verificado (numérico: concorda) | Integral imprópria: calculada por limites de F nos extremos problemáticos. |
| ∫ de 0 até oo de `exp(-x)` | `1` | verificado (numérico: concorda) | Integral imprópria: calculada por limites de F nos extremos problemáticos. |
| ∫ de -oo até oo de `1/(x^2+1)` | `pi ≈ 3,1415927` | verificado (numérico: concorda) | Integral imprópria: calculada por limites de F nos extremos problemáticos. |
| ∫ de -1 até 1 de `1/x^2` | `diverge` | verificado (numérico: indisponivel) | Integral imprópria divergente: F tende a +∞ em x = 0. |
| ∫ de 1 até oo de `1/x` | `diverge` | verificado (numérico: indisponivel) | Integral imprópria divergente: F tende a +∞ em x = ∞. |
| ∫ de 3 até 0 de `sin(x)` | `-1 + cos(3) ≈ -1,9899925` | verificado (numérico: concorda) | Os limites estão invertidos (a > b): a integral é o oposto da integral de b até a. |

### Limites

| Expressão | Ponto / lado | Classificação | Valor | Veredito |
|---|---|---|---|---|
| `sin(x)/x` | 0 (ambos) | finito | `1` | O limite existe e vale 1. |
| `(x^2-1)/(x-1)` | 1 (ambos) | finito | `2` | O limite existe e vale 2. |
| `(sqrt(x+4)-2)/x` | 0 (ambos) | finito | `1/4 ≈ 0,25` | O limite existe e vale 1/4 ≈ 0,25. |
| `1/x` | 0 (ambos) | laterais_diferentes | `não existe` | Os limites laterais são diferentes (pela esquerda: −∞; pela direita: +∞), então o limite bilateral n |
| `1/x` | 0 (direita) | mais_infinito | `+∞` | O limite é infinito: a função cresce sem parar (para cima). |
| `1/x^2` | 0 (ambos) | mais_infinito | `+∞` | O limite é infinito: a função cresce sem parar (para cima). |
| `abs(x)/x` | 0 (ambos) | laterais_diferentes | `não existe` | Os limites laterais são diferentes (pela esquerda: -1; pela direita: 1), então o limite bilateral nã |
| `sin(1/x)` | 0 (ambos) | oscila | `não existe` | O limite não existe: a função oscila sem se aproximar de um valor. |
| `(3*x^2+1)/(x^2-5)` | oo (ambos) | finito | `3` | O limite existe e vale 3. |
| `exp(x)` | oo (ambos) | mais_infinito | `+∞` | O limite é infinito: a função cresce sem parar (para cima). |
| `sqrt(x)` | 0 (ambos) | fora_do_dominio | `não existe` | A função não assume valores reais em um dos lados de a, então o limite bilateral não existe; só exis |

## 4. Relatório visual

Capturas em `docs/capturas/` (`antes_*` = ZIP original, `depois_*` = versão entregue) para derivadas, integrais (substituição e
caso especial) e limites, em 1440×900, 1024×768, 390×844 e 320×700. O teste `tests/e2e_resolucao.js` mede, nos **cinco**
tamanhos pedidos (1440×900, 1280×800, 1024×768, 390×844, 320×700): ausência de rolagem horizontal na página, nenhuma fórmula
cortada, etapas empilhadas em uma coluna (mesmo x, y crescente) e nenhum erro de console.
Não há comparação automatizada de imagens (`toHaveScreenshot` não foi configurado).

## 5. Histórico das alterações

Novos: `motor/` (7 arquivos), `static/matematica.js`, `static/vendor/katex/`, `tests/test_matematica.py`,
`tests/e2e_resolucao.js`, `tests/capturas.js`, `docs/`.
Modificados: `app.py` (rotas e operações reescritas; análise de funções preservada), `templates/index.html`, `static/app.js`
(renderizadores, abas, conferência de resposta, largura em colunas), `static/style.css` (bloco final "v3"), `README.md`,
`requirements.txt`, `tests/e2e_teclado.js` (duas asserções passaram a ler a alternativa textual das fórmulas, pois o resultado
agora é fórmula renderizada e não um `<pre>`; o que é verificado não mudou).
Preservados sem mudança: `static/teclado.js`, `static/tipos.js`, testes JS, `calculo_app/`.

## 6. Resultado dos testes (executados nesta entrega)

| Conjunto | Resultado |
|---|---|
| `python -m unittest discover -s tests` | 59 testes, OK (28 antigos + 31 novos) |
| `node --test tests/teclado.test.js tests/tipos.test.js` | 23 de 23 |
| `e2e_teclado.js`, `e2e_funcoes.js`, `e2e_resolucao.js` | todos passam (Chromium headless, Linux) |

## 7. Pendências e o que não foi validado

1. **MathJax 4 não foi testado**: o ambiente não tinha rede nem a biblioteca. O carregador existe e só ativa se a pasta
   `static/vendor/mathjax` for criada; o motor validado é o KaTeX local. A quebra automática nativa do MathJax não foi verificada.
2. **Windows não foi testado** (ambiente Linux). O design (`spawn`, pipes) é portátil, mas o limite de tempo de etapas
   opcionais usa alarme POSIX; no Windows vale só o limite total (o processo é morto).
3. Pesquisa: não foram consultadas as páginas de Flask, SymPy (calculus/parsing/assumptions), MDN e Playwright (ver seção 1).
4. Passos detalhados indisponíveis para integrais por partes cíclicas, substituição trigonométrica e primitivas especiais
   (a interface informa isso e mostra só o resultado verificado). Limites mostram forma, simplificação (quando verificável) e laterais,
   sem inventar técnica.
5. Sem comparação automatizada de capturas de tela; revisão visual feita olhando as imagens geradas.
6. Pontos críticos de funções periódicas: apenas [−10, 10]. Valor principal de Cauchy não implementado.
7. Fórmulas com um único fator indivisível maior que a largura da tela (ex.: um polinômio gigante entre parênteses em 320 px)
   são quebradas abrindo o parêntese; não há garantia para qualquer expressão imaginável. O contêiner da fórmula rola
   internamente como último recurso, sem rolagem da página.
8. Servidor de desenvolvimento do Flask; sem limitação de taxa por usuário.
