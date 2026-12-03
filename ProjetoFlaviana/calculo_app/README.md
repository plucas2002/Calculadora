# Cálculo: funções, limites, derivadas e integrais

Aplicação web em Python (Flask + SymPy). Você digita a função e ela mostra o cálculo
e o gráfico no plano cartesiano.

## Como rodar

```bash
python -m venv .venv
# Windows:  .venv\Scripts\activate      Linux/Mac:  source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Abra **http://127.0.0.1:5000** no navegador.

## Módulos

| Módulo | O que faz |
|---|---|
| Funções | Traça até 4 funções ao mesmo tempo; mostra domínio, raízes, f(0) e paridade |
| Limites | Limite bilateral ou lateral, em um ponto ou no infinito, com tabela de aproximação |
| Derivadas | Derivadas de 1ª a 5ª ordem, reta tangente em um ponto e pontos críticos |
| Integrais | Indefinida (com conferência) e definida (com área sombreada no gráfico) |

## Como escrever as funções

- Potência: `x^2`, raiz: `raiz(x)` ou `sqrt(x)`, multiplicação pode ser omitida: `2x`, `3(x+1)`
- Trigonometria: `sen(x)`, `cos(x)`, `tg(x)`, `arcsen(x)`, `arctg(x)`
- Logaritmo natural: `ln(x)`, exponencial: `e^x` ou `exp(x)`, módulo: `abs(x)`
- Constantes: `pi`, `e`; infinito: `oo` e `-oo`
- Decimais com vírgula ou ponto; a única variável é `x`

## No gráfico

Arraste para mover, role o mouse para ampliar, dois cliques para reiniciar.
Passe o mouse sobre a curva para ler as coordenadas.

## Estrutura

```
app.py              servidor Flask e cálculos (SymPy)
templates/index.html
static/style.css
static/app.js       interface e desenho do plano cartesiano (canvas)
requirements.txt
```
