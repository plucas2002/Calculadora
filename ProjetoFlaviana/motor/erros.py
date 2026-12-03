"""Tipos de erro da API. Cada tipo vira um código HTTP diferente (ver app.py)."""


class ErroEntrada(ValueError):
    """A entrada do usuário é inválida (expressão ilegível, ordem fora do intervalo etc.). HTTP 400."""


class ErroCalculo(Exception):
    """A entrada é válida, mas o cálculo não pôde ser concluído ou certificado. HTTP 422."""


class TimeoutCalculo(TimeoutError):
    """O cálculo excedeu o tempo máximo e o processo que o executava foi encerrado. HTTP 504."""


class ServidorOcupado(Exception):
    """Todos os processos de cálculo estão ocupados. HTTP 503."""


class ErroInterno(Exception):
    """Falha inesperada de programação. HTTP 500 (a mensagem técnica vai só para o log)."""
