"""Execução dos cálculos em processos separados, com tempo limite que realmente encerra o cálculo.

Problema da versão anterior: uma thread daemon com join(timeout) não é interrompida quando o tempo
acaba; o cálculo continua consumindo CPU e vários cálculos lentos se acumulam.

Solução: um pequeno conjunto de processos de trabalho (padrão: 2), criados com "spawn" (seguro com
threads e igual em Windows, Linux e macOS). Cada requisição usa um processo livre; se o tempo
acabar, o processo é encerrado (terminate) e substituído. Não há fila ilimitada: se todos
estiverem ocupados e nenhum liberar a tempo, a resposta é "servidor ocupado" (HTTP 503).

Dentro do processo de trabalho, `com_limite_tempo` usa um alarme do sistema (POSIX) para limitar
etapas opcionais sem derrubar o cálculo inteiro; onde o alarme não existe (Windows) só vale o
tempo total da requisição.
"""
import atexit
import multiprocessing
import os
import queue
import signal
import sys
import threading
import traceback

from .erros import ErroCalculo, ErroEntrada, ErroInterno, ServidorOcupado, TimeoutCalculo

_CTX = multiprocessing.get_context("spawn")
NUM_TRABALHADORES = max(1, int(os.environ.get("CALCULO_TRABALHADORES", "2")))


class _Estouro(BaseException):
    """BaseException de propósito: bibliotecas com 'except Exception' não conseguem engolir o alarme."""


def com_limite_tempo(fn, segundos=12):
    """Executa fn() limitando o tempo (apenas na thread principal de um sistema com SIGALRM)."""
    pode = (hasattr(signal, "setitimer")
            and threading.current_thread() is threading.main_thread())
    if not pode:
        return fn()

    def ao_estourar(_sig, _frame):
        raise _Estouro()

    anterior = signal.signal(signal.SIGALRM, ao_estourar)
    signal.setitimer(signal.ITIMER_REAL, float(segundos))
    try:
        return fn()
    except _Estouro:
        raise TimeoutCalculo("O cálculo demorou demais. Tente uma função mais simples.") from None
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, anterior)


# --------------------------------------------------------------------------- lado do trabalhador
def _origem_sympy(exc):
    """True se o erro nasceu dentro do SymPy/mpmath (limitação do cálculo) e não no nosso código."""
    tb = exc.__traceback__
    ultimo = None
    while tb is not None:
        ultimo = tb.tb_frame.f_code.co_filename
        tb = tb.tb_next
    return bool(ultimo) and ("sympy" in ultimo or "mpmath" in ultimo)


def _classificar(exc):
    if isinstance(exc, ErroEntrada):
        return "entrada", str(exc)
    if isinstance(exc, TimeoutError):
        return "tempo", str(exc)
    if isinstance(exc, ErroCalculo):
        return "calculo", str(exc)
    matematicos = (NotImplementedError, ZeroDivisionError, OverflowError, RecursionError, ArithmeticError)
    if isinstance(exc, matematicos) or _origem_sympy(exc):
        return "calculo", ("Não consegui calcular isso com segurança. "
                           "Tente reescrever a expressão ou use uma função mais simples.")
    return "interno", "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))


def _laco_trabalhador(conn):
    sys.setrecursionlimit(3000)
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if raiz not in sys.path:
        sys.path.insert(0, raiz)
    import app  # noqa: WPS433  (importado só no processo de trabalho)
    while True:
        try:
            op, dados = conn.recv()
        except (EOFError, OSError):
            break
        try:
            from motor import latex
            latex.definir_colunas(dados.get("colunas"))
            conn.send(("ok", app.OPERACOES[op](dados)))
        except BaseException as exc:  # noqa: BLE001 - tudo precisa virar resposta, senão o pai espera até o limite
            try:
                conn.send(_classificar(exc))
            except Exception:  # noqa: BLE001
                conn.send(("interno", "falha ao enviar resposta do trabalhador"))


# --------------------------------------------------------------------------- lado do servidor
class _Trabalhador:
    def __init__(self):
        pai, filho = _CTX.Pipe()
        self.conn = pai
        self.proc = _CTX.Process(target=_laco_trabalhador, args=(filho,), daemon=True)
        # Com "spawn", o filho reexecutaria o script principal (perigoso se ele não tiver o
        # `if __name__ == "__main__"`). O trabalhador só precisa importar `app`, então escondemos
        # o script principal durante a criação do processo.
        principal = sys.modules.get("__main__")
        arquivo = principal.__dict__.pop("__file__", None) if principal else None
        spec = principal.__dict__.get("__spec__") if principal else None
        if principal:
            principal.__spec__ = None
        try:
            self.proc.start()
        finally:
            if principal:
                principal.__spec__ = spec
                if arquivo is not None:
                    principal.__file__ = arquivo
        filho.close()

    def matar(self):
        try:
            self.proc.terminate()
            self.proc.join(2)
            if self.proc.is_alive():
                self.proc.kill()
                self.proc.join(2)
        except Exception:  # noqa: BLE001
            pass
        try:
            self.conn.close()
        except Exception:  # noqa: BLE001
            pass


class Piscina:
    def __init__(self, tamanho=NUM_TRABALHADORES):
        self.tamanho = tamanho
        self.livres = queue.Queue()
        self.todos = []
        self._trava = threading.Lock()
        self._iniciada = False

    def _iniciar(self):
        with self._trava:
            if self._iniciada:
                return
            for _ in range(self.tamanho):
                t = _Trabalhador()
                self.todos.append(t)
                self.livres.put(t)
            self._iniciada = True
            atexit.register(self.encerrar)

    def aquecer(self):
        """Cria os processos antes da primeira requisição (chamado na inicialização do servidor)."""
        threading.Thread(target=self._iniciar, daemon=True).start()

    def encerrar(self):
        for t in list(self.todos):
            t.matar()
        self.todos.clear()

    def _substituir(self, velho):
        velho.matar()
        with self._trava:
            if velho in self.todos:
                self.todos.remove(velho)
            novo = _Trabalhador()
            self.todos.append(novo)
        return novo

    def executar(self, operacao, dados, limite):
        self._iniciar()
        try:
            t = self.livres.get(timeout=min(limite, 10))
        except queue.Empty:
            raise ServidorOcupado("O servidor está ocupado com outros cálculos. Tente de novo em instantes.") from None
        devolver = t
        try:
            try:
                t.conn.send((operacao, dados))
                chegou = t.conn.poll(limite)
            except (BrokenPipeError, OSError, EOFError):
                devolver = self._substituir(t)
                raise ErroInterno("O processo de cálculo parou de responder.") from None
            if not chegou:
                devolver = self._substituir(t)
                raise TimeoutCalculo("O cálculo demorou demais e foi interrompido. Tente uma função mais simples.")
            try:
                tipo, carga = t.conn.recv()
            except (EOFError, OSError):
                devolver = self._substituir(t)
                raise ErroInterno("O processo de cálculo foi encerrado inesperadamente.") from None
        finally:
            self.livres.put(devolver)
        if tipo == "ok":
            return carga
        if tipo == "entrada":
            raise ErroEntrada(carga)
        if tipo == "calculo":
            raise ErroCalculo(carga)
        if tipo == "tempo":
            raise TimeoutCalculo(carga)
        raise ErroInterno(carga)


PISCINA = Piscina()


def executar(operacao, dados, limite):
    return PISCINA.executar(operacao, dados, limite)
