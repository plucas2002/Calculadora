# Calculadora

Aplicação web de Cálculo Diferencial e Integral: **Funções, Limites, Derivadas e Integrais**, com teclado
matemático, gráficos interativos, histórico e **resolução passo a passo em uma coluna vertical**.
Python + Flask + SymPy no servidor; HTML/CSS/JavaScript puros no navegador.

> A pasta `calculo_app/` é uma cópia antiga, mantida sem alterações. Nada a importa nem depende dela
> (verificado por busca em todo o projeto); foi preservada para não perder histórico.

## Requisitos
- Python 3.9 ou mais novo (testado com Python 3.12, Flask 3.1, SymPy 1.14).
- Um navegador atual. **Não precisa de internet**: KaTeX (renderização matemática) está em `static/vendor/katex`.
- Opcional, só para os testes de navegador: Node.js 18+ e `playwright`.

## Instalação e inicialização
```
pip install -r requirements.txt
python app.py
```
Abra http://127.0.0.1:5000. Ao iniciar, o servidor já cria os processos de cálculo.

## Testes
```
python -m unittest discover -s tests -v                       # Python (59 testes)
node --test tests/teclado.test.js tests/tipos.test.js         # JavaScript (23 testes)

# navegador (com o servidor rodando em outro terminal: python app.py)
node tests/e2e_teclado.js   http://127.0.0.1:5000
node tests/e2e_funcoes.js   http://127.0.0.1:5000
node tests/e2e_resolucao.js http://127.0.0.1:5000 [pasta-das-capturas]
node tests/capturas.js      http://127.0.0.1:5000 docs/capturas depois
```
Os testes de navegador usam Playwright (`npm i playwright && npx playwright install chromium`; se estiver
instalado em outra pasta, defina `PLAYWRIGHT_PATH`).

## Estrutura
```
app.py                  rotas Flask e operações de cálculo (funções, limites, derivadas, integrais)
motor/entrada.py        leitura segura de expressões (AST, lista restrita, constante C separada)
motor/execucao.py       processos de cálculo isolados com tempo limite real
motor/verificacao.py    verificação em três estados, comparação de primitivas, conferência numérica
motor/latex.py          LaTeX em português e quebra de fórmulas longas em linhas
motor/passos_derivada.py / passos_integral.py   explicações passo a passo (sem inventar passos)
motor/erros.py          tipos de erro -> códigos HTTP
templates/index.html    página; static/app.js, matematica.js, teclado.js, tipos.js, style.css
static/vendor/katex     KaTeX 0.16 local (MIT)
tests/                  testes Python, JavaScript e de navegador
docs/                   relatório técnico e capturas de tela (antes/depois)
```

## Renderização matemática (KaTeX local, MathJax 4 opcional)
O motor padrão é o **KaTeX local** (offline, testado). Se o MathJax 4 estiver em
`static/vendor/mathjax/tex-chtml.js` ele passa a ser usado automaticamente, com
`displayOverflow: 'linebreak'` e `linebreaks.width: '100%'`. Para instalá-lo: `npm pack mathjax@4`, extrair
e copiar a pasta `es5` para `static/vendor/mathjax`. **Atenção:** este caminho foi implementado conforme a
documentação oficial, mas **não foi testado** (o ambiente de desenvolvimento não tinha rede). Se nenhuma
biblioteca carregar, as fórmulas aparecem em texto. Para forçar um motor: `MOTOR_MATEMATICO=katex` ou `mathjax`.
Independentemente do motor, o servidor já quebra equações longas em linhas, de acordo com a largura da tela.

## Limitações conhecidas
- Servidor de desenvolvimento do Flask: use para estudo local, não como servidor público.
- O limite de tempo de etapas opcionais dentro de um cálculo usa alarme POSIX (Linux/macOS); no Windows só
  vale o tempo total da requisição (o processo é encerrado do mesmo jeito). Não testado no Windows.
- Passos detalhados de integrais dependem do `integral_steps` do SymPy: integrais por partes cíclicas
  (`e^x sen x`), substituições trigonométricas e primitivas especiais mostram só o resultado verificado.
- Equações com infinitos pontos críticos listam os do intervalo [−10, 10]; potências fracionárias usam a raiz
  principal (domínio real), então pontos de fronteira do domínio saem como "inconclusivo".
- Integral imprópria com singularidade interna que não converge é dada como divergente (o valor principal de
  Cauchy não é calculado).
- "Verificado" em integrais significa que a derivada do resultado foi reduzida a zero pelo SymPy; "Inconclusivo"
  não significa que o resultado esteja errado.
