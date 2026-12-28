from __future__ import annotations

import asyncio
import contextlib
import faulthandler
import functools
import inspect
import json
import os
import re
import sys
import threading
import time
from collections import deque
from collections.abc import Awaitable, Callable
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from types import FrameType
from typing import Any, TextIO, TypeVar

from hefesto_dualsense4unix.core.formas_do_endereco import mascarar
from hefesto_dualsense4unix.utils import sd_notify
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.paginas_no_lugar import PaginasNoLugar
from hefesto_dualsense4unix.utils.xdg_paths import runtime_dir, state_dir

logger = get_logger(__name__)

LIMITE_S = 0.5
PASSO_S = 0.05
VOLTA_LENTA_S = 0.1
ESPERA_LENTA_S = 0.1
RETRATO_S = 1.0
TETO_DAS_PILHAS_BYTES = 256 * 1024
TETO_DE_NOMES = 32
LINHAS_DA_PILHA = 6
LINHAS_DA_CADEIA = 4
ARQUIVO_DAS_PILHAS = "vigia-do-laco.pilhas"
ARQUIVO_DOS_NUMEROS = "vigia-do-laco.json"
SEM_AMOSTRA = "sem_amostra"
DEMAIS_NOMES = "outras"
RAIZ_DOS_GRUPOS = "/sys/fs/cgroup"
GRUPO_DO_PROCESSO = "/proc/self/cgroup"
DISCO_DA_MAQUINA = "/proc/pressure/io"
DA_MAQUINA = "maquina"
_TOTAL_DA_ESPERA = r"^some .*\btotal=(\d+)"
CONTAS_DO_GRUPO: tuple[tuple[str, str, str, int], ...] = (
    ("espera_de_memoria_ms", "memory.pressure", _TOTAL_DA_ESPERA, 1000),
    ("espera_de_disco_ms", "io.pressure", _TOTAL_DA_ESPERA, 1000),
    ("espera_de_processador_ms", "cpu.pressure", _TOTAL_DA_ESPERA, 1000),
    ("processador_no_nucleo_ms", "cpu.stat", r"^system_usec (\d+)", 1000),
    ("processador_no_codigo_ms", "cpu.stat", r"^user_usec (\d+)", 1000),
    ("paginas_vindas_da_troca", "memory.stat", r"^pswpin (\d+)", 1),
    ("paginas_lidas_do_disco", "memory.stat", r"^pgmajfault (\d+)", 1),
    ("espera_de_disco_da_maquina_ms", DA_MAQUINA, r"^full .*\btotal=(\d+)", 1000),
)

T = TypeVar("T")

_RAIZ_DO_PACOTE = str(Path(__file__).resolve().parents[2]) + os.sep
_TAREFA_SEM_NOME = re.compile(r"Task-\d+")
_ativo: VigiaDoLaco | None = None
_linhas_do_pool: deque[dict[str, Any]] = deque(maxlen=64)
_linhas_do_trabalho: deque[dict[str, Any]] = deque(maxlen=64)


def _no_diario(evento: str, **campos: Any) -> None:
    logger.warning(evento, **campos)


def nome_do_chamavel(chamavel: Any) -> str:
    while isinstance(chamavel, functools.partial):
        chamavel = chamavel.func
    return getattr(chamavel, "__qualname__", None) or type(chamavel).__name__


def _nome_da_tarefa(tarefa: asyncio.Task[Any]) -> str:
    nome = tarefa.get_name()
    if _TAREFA_SEM_NOME.fullmatch(nome) is None:
        return nome
    return getattr(tarefa.get_coro(), "__qualname__", nome)


def _callback_em_curso(quadro: FrameType | None) -> str | None:
    atual = quadro
    while atual is not None:
        codigo = atual.f_code
        if codigo.co_name == "_run" and codigo.co_filename.endswith(f"asyncio{os.sep}events.py"):
            handle = atual.f_locals.get("self")
            return nome_do_chamavel(getattr(handle, "_callback", None))
        atual = atual.f_back
    return None


def _linha(quadro: FrameType) -> str:
    arquivo = quadro.f_code.co_filename
    if arquivo.startswith(_RAIZ_DO_PACOTE):
        arquivo = arquivo[len(_RAIZ_DO_PACOTE):]
    else:
        arquivo = os.path.basename(arquivo)
    return f"{arquivo}:{quadro.f_lineno} {quadro.f_code.co_name}"


def _onde(quadro: FrameType | None) -> str:
    atual = quadro
    while atual is not None:
        arquivo = atual.f_code.co_filename
        if arquivo.startswith(_RAIZ_DO_PACOTE) and arquivo != __file__:
            return _linha(atual)
        atual = atual.f_back
    return "" if quadro is None else _linha(quadro)


def pilha_do_fio(fio: int, linhas: int = LINHAS_DA_PILHA) -> list[str]:
    quadro = sys._current_frames().get(fio)
    do_produto: list[str] = []
    todas: list[str] = []
    atual = quadro
    while atual is not None and len(do_produto) < linhas:
        arquivo = atual.f_code.co_filename
        if arquivo.startswith(_RAIZ_DO_PACOTE) and arquivo != __file__:
            do_produto.append(_linha(atual))
        elif len(todas) < linhas:
            todas.append(_linha(atual))
        atual = atual.f_back
    return do_produto or todas


def quem_prende(laco: asyncio.AbstractEventLoop, fio: int) -> tuple[str, str]:
    quadro = sys._current_frames().get(fio)
    tarefa = asyncio.current_task(laco)
    nome = _nome_da_tarefa(tarefa) if tarefa is not None else _callback_em_curso(quadro)
    return nome or SEM_AMOSTRA, _onde(quadro)


def caminho_das_pilhas(*, ensure: bool = False) -> Path:
    pasta = state_dir(ensure=ensure) / "pilhas"
    if ensure:
        pasta.mkdir(mode=0o700, exist_ok=True)
    return pasta / ARQUIVO_DAS_PILHAS


def pasta_do_grupo() -> Path | None:
    with contextlib.suppress(OSError):
        for linha in Path(GRUPO_DO_PROCESSO).read_text(encoding="utf-8").splitlines():
            if linha.startswith("0::"):
                return Path(RAIZ_DOS_GRUPOS) / linha[3:].strip().lstrip("/")
    return None


def conta_do_grupo(pasta: Path | None) -> dict[str, int]:
    conta: dict[str, int] = {}
    if pasta is None:
        return conta
    lidos: dict[str, str] = {}
    for campo, arquivo, padrao, divisor in CONTAS_DO_GRUPO:
        with contextlib.suppress(OSError, ValueError):
            if arquivo not in lidos:
                origem = Path(DISCO_DA_MAQUINA) if arquivo == DA_MAQUINA else pasta / arquivo
                lidos[arquivo] = origem.read_text(encoding="ascii")
            achado = re.search(padrao, lidos[arquivo], re.MULTILINE)
            if achado is not None:
                conta[campo] = int(achado[1]) // divisor
    return conta


POOL_DA_ENTRADA = "entrada"
POOL_DE_FUNDO = "fundo"


class PoolQueDizQuem(ThreadPoolExecutor):
    def __init__(self, max_workers: int, *, rotulo: str = POOL_DA_ENTRADA, **ajustes: Any) -> None:
        super().__init__(max_workers=max_workers, **ajustes)
        self.rotulo = rotulo
        self._vagas = max_workers
        self._ocupantes: dict[int, str] = {}
        self._trava_da_medida = threading.Lock()
        self._pior_da_janela = 0.0
        self._lentas = 0
        self._por_ocupante: dict[str, float] = {}

    def submit(self, fn: Callable[..., T], /, *args: Any, **kwargs: Any) -> Future[T]:
        ocupantes = list(self._ocupantes.values())
        if len(ocupantes) < self._vagas:
            ocupantes = []
        return super().submit(
            self._rodar, nome_do_chamavel(fn), time.monotonic(), ocupantes, fn, *args, **kwargs
        )

    def _medir_a_fila(self, nome: str, espera: float, ocupantes: list[str]) -> None:
        with self._trava_da_medida:
            self._pior_da_janela = max(self._pior_da_janela, espera)
            if espera <= ESPERA_LENTA_S:
                return
            self._lentas += 1
            for ocupante in ocupantes:
                chave = ocupante
                if chave not in self._por_ocupante and len(self._por_ocupante) >= TETO_DE_NOMES:
                    chave = DEMAIS_NOMES
                self._por_ocupante[chave] = max(self._por_ocupante.get(chave, 0.0), espera)
        _linhas_do_pool.append({"ms": round(espera * 1000), "esperou": nome,
                                "ocupado_por": sorted(set(ocupantes)), "pool": self.rotulo})

    def _medir_a_demora(self, nome: str, demora: float) -> None:
        if demora <= ESPERA_LENTA_S:
            return
        _linhas_do_trabalho.append(
            {"ms": round(demora * 1000), "trabalho": nome, "pool": self.rotulo})

    def _rodar(
        self, nome: str, chegou: float, ocupantes: list[str], fn: Callable[..., T], /,
        *args: Any, **kwargs: Any,
    ) -> T:
        self._medir_a_fila(nome, time.monotonic() - chegou, ocupantes)
        fio = threading.get_ident()
        self._ocupantes[fio] = nome
        comecou = time.monotonic()
        try:
            return fn(*args, **kwargs)
        finally:
            self._ocupantes.pop(fio, None)
            self._medir_a_demora(nome, time.monotonic() - comecou)

    def colher_a_janela(self) -> dict[str, int]:
        espera, prefixo = (
            ("poll.tique.espera_pool_pior_us", "poll.pool")
            if self.rotulo == POOL_DA_ENTRADA
            else (f"poll.tique.espera_{self.rotulo}_pior_us", f"poll.{self.rotulo}")
        )
        with self._trava_da_medida:
            pior, self._pior_da_janela = self._pior_da_janela, 0.0
            medidas = {espera: round(pior * 1e6), f"{prefixo}.lentas": self._lentas}
            for nome, demora in self._por_ocupante.items():
                medidas[f"{prefixo}.ocupante.{nome}"] = round(demora * 1e6)
        return medidas


async def rodar_no_fundo(daemon: Any, fn: Callable[..., T], *args: Any) -> T:
    rodar = getattr(daemon, "_run_fundo", None)
    if not inspect.iscoroutinefunction(rodar):
        rodar = daemon._run_blocking
    resultado: T = await rodar(fn, *args)
    return resultado


class VigiaDoLaco:
    def __init__(
        self,
        *,
        limite_s: float = LIMITE_S,
        passo_s: float = PASSO_S,
        volta_s: float = VOLTA_LENTA_S,
        avisar: Callable[..., None] = _no_diario,
        saida: TextIO | None = None,
        relogio: Callable[[], float] = time.monotonic,
        conta: Callable[[], dict[str, int]] | None = None,
    ) -> None:
        self.limite_s = float(limite_s)
        self.passo_s = float(passo_s)
        self.volta_s = max(float(volta_s), self.passo_s * 1.5)
        self._avisar = avisar
        self._saida = saida
        self._pilhas: TextIO | None = None
        self._relogio = relogio
        self._batida = relogio()
        self._parado_desde: float | None = None
        self._parar = threading.Event()
        self._fio: threading.Thread | None = None
        self._fio_do_watchdog: threading.Thread | None = None
        self._tarefa: asyncio.Task[None] | None = None
        self._laco: asyncio.AbstractEventLoop | None = None
        self._fio_do_laco: int | None = None
        self._amostra: tuple[Any, ...] | None = None
        self._vistas: dict[tuple[str, str, str], int] = {}
        self._vistas_da_batida: float | None = None
        self._voltas: deque[tuple[float, float]] = deque(maxlen=64)
        self._lentas = 0
        self._pior_volta_s = 0.0
        self._por_tarefa: dict[str, float] = {}
        self._do_tique: dict[str, int] = {}
        self._numeros: Path | None = None
        self._retrato_em = 0.0
        self._ultimo_tique = self._batida
        self._watchdog_em = float("-inf")
        self._ler_a_conta = conta
        self._conta: dict[str, int] = {}
        self._conta_em = float("-inf")
        self._dita = (float("inf"), float("-inf"))
        self._olhos: dict[str, Callable[[], None]] = {}


    def _abrir_as_pilhas(self) -> None:
        if self._saida is not None:
            return
        with contextlib.suppress(OSError):
            self._pilhas = caminho_das_pilhas(ensure=True).open("a", encoding="utf-8")
            self._saida = self._pilhas


    def _girar_as_pilhas(self) -> None:
        velho = self._pilhas
        if velho is None:
            return
        with contextlib.suppress(OSError, ValueError):
            if os.fstat(velho.fileno()).st_size < TETO_DAS_PILHAS_BYTES:
                return
            caminho = Path(velho.name)
            os.replace(caminho, caminho.with_name(caminho.name + ".1"))
            self._pilhas = caminho.open("a", encoding="utf-8")
            self._saida = self._pilhas
            velho.close()


    async def _bater(self) -> None:
        while not self._parar.is_set():
            agora = self._relogio()
            intervalo = agora - self._batida
            if intervalo > self.volta_s:
                self._voltas.append((self._batida, agora))
            self._batida = agora
            await asyncio.sleep(self.passo_s)


    def olhar(self) -> None:
        agora = self._relogio()
        idade = agora - self._batida
        if idade > self.passo_s * 1.1 and self._laco is not None:
            assert self._fio_do_laco is not None
            cadeia = " <- ".join(pilha_do_fio(self._fio_do_laco, LINHAS_DA_CADEIA))
            if self._vistas_da_batida != self._batida:
                self._vistas, self._vistas_da_batida = {}, self._batida
            vista = (*quem_prende(self._laco, self._fio_do_laco), cadeia)
            if vista in self._vistas or len(self._vistas) < TETO_DE_NOMES:
                self._vistas[vista] = self._vistas.get(vista, 0) + 1
            self._amostra = (agora, *max(self._vistas, key=self._vistas.__getitem__))
        if idade > self.limite_s:
            if self._parado_desde is None:
                self._parado_desde = self._batida
                self._dizer_a_parada(idade)
            return
        if self._parado_desde is not None:
            desde, self._parado_desde = self._parado_desde, None
            self._dizer_a_volta(desde, self._batida)


    def _dizer_a_volta(self, desde: float, ate: float) -> None:
        self._dita = (desde, ate)
        self._avisar("laco_voltou", parado_s=round(ate - desde, 1), **self._conta_da_parada())


    def _volta_ja_dita(self, comeco: float, fim: float) -> bool:
        if self._parado_desde is not None and comeco >= self._parado_desde:
            return True
        return self._dita[0] <= comeco and fim <= self._dita[1]


    def _conta_da_parada(self) -> dict[str, int]:
        if self._ler_a_conta is None:
            return {}
        antes, self._conta = self._conta, self._ler_a_conta()
        return {campo: max(total - antes[campo], 0)
                for campo, total in self._conta.items() if campo in antes}


    def renovar_a_conta(self, agora: float) -> None:
        if self._ler_a_conta is None or agora - self._conta_em < RETRATO_S:
            return
        if self._parado_desde is not None or self._voltas:
            return
        if agora - self._batida > self.volta_s:
            return
        self._conta_em = agora
        self._conta = self._ler_a_conta()


    def _dizer_a_parada(self, idade: float) -> None:
        hora = datetime.now().astimezone().isoformat(timespec="milliseconds")
        tarefa, onde, pilha = SEM_AMOSTRA, "", []
        if self._laco is not None and self._fio_do_laco is not None:
            tarefa, onde = quem_prende(self._laco, self._fio_do_laco)
            pilha = pilha_do_fio(self._fio_do_laco)
        self._girar_as_pilhas()
        saida = self._saida
        if saida is not None:
            with contextlib.suppress(OSError, ValueError):
                saida.write(mascarar("".join(
                    [f"# o laço parou às {hora} pid={os.getpid()} tarefa={tarefa}\n"]
                    + [f"#   {linha}\n" for linha in pilha])))
                saida.flush()
                faulthandler.dump_traceback(file=saida, all_threads=True)
        self._avisar("laco_parado", segundos=round(idade, 1), hora=hora, tarefa=tarefa,
                     onde=onde, pilha=pilha)


    def _dizer_as_voltas(self) -> None:
        while self._voltas:
            comeco, fim = self._voltas.popleft()
            amostra = self._amostra
            tarefa, onde, cadeia = SEM_AMOSTRA, "", ""
            if amostra is not None and comeco <= amostra[0] <= fim:
                _, tarefa, onde, *resto = amostra
                cadeia = resto[0] if resto else ""
            intervalo = fim - comeco
            self._lentas += 1
            self._pior_volta_s = max(self._pior_volta_s, intervalo)
            chave = tarefa
            if chave not in self._por_tarefa and len(self._por_tarefa) >= TETO_DE_NOMES:
                chave = DEMAIS_NOMES
            self._por_tarefa[chave] = max(self._por_tarefa.get(chave, 0.0), intervalo)
            self._avisar("laco_lento", ms=round(intervalo * 1000), tarefa=tarefa, onde=onde,
                         cadeia=cadeia)
            if intervalo > self.limite_s and not self._volta_ja_dita(comeco, fim):
                self._dizer_a_volta(comeco, fim)


    def _dizer_o_pool(self) -> None:
        while _linhas_do_pool:
            self._avisar("pool_lento", **_linhas_do_pool.popleft())
        while _linhas_do_trabalho:
            self._avisar("trabalho_lento", **_linhas_do_trabalho.popleft())


    def medidas(self) -> dict[str, int]:
        medidas = {"poll.laco.lentas": self._lentas,
                   "poll.laco.pior_us": round(self._pior_volta_s * 1e6)}
        for tarefa, intervalo in dict(self._por_tarefa).items():
            medidas[f"poll.laco.lenta.{tarefa}"] = round(intervalo * 1e6)
        return medidas


    def publicar(self, do_tique: dict[str, int]) -> None:
        self._do_tique = do_tique


    def _escrever_os_numeros(self, agora: float) -> None:
        if self._numeros is None or agora - self._retrato_em < RETRATO_S:
            return
        self._retrato_em = agora
        retrato = {
            "pid": os.getpid(),
            "instante": round(time.time(), 1),
            "laco_parado_ha_s": round(max(agora - self._batida, 0.0), 3),
            "contadores": {**self._do_tique, **self.medidas()},
        }
        provisorio = self._numeros.with_name(f"{self._numeros.name}.{os.getpid()}")
        try:
            provisorio.write_text(json.dumps(retrato, sort_keys=True), encoding="utf-8")
            os.replace(provisorio, self._numeros)
        except OSError as erro:
            self._numeros = None
            logger.warning("vigia_do_laco_sem_arquivo", err=str(erro))


    def tique(self) -> None:
        self._ultimo_tique = self._relogio()


    def alimentar_o_watchdog(self, agora: float) -> None:
        prazo = sd_notify.prazo_do_watchdog()
        if prazo is None:
            return
        metade = prazo / 2
        if agora - self._watchdog_em < metade:
            return
        if agora - self._batida > metade or agora - self._ultimo_tique > metade:
            return
        if sd_notify.vivo():
            self._watchdog_em = agora


    def _olhar_sempre(self) -> None:
        while not self._parar.wait(self.passo_s / 2):
            try:
                self.olhar()
                for olho in tuple(self._olhos.values()):
                    olho()
                self._dizer_as_voltas()
                self._dizer_o_pool()
                agora = self._relogio()
                self._escrever_os_numeros(agora)
                self.renovar_a_conta(agora)
            except Exception:
                logger.warning("vigia_do_laco_levantou", exc_info=True)


    def olhar_tambem(self, nome: str, olho: Callable[[], None]) -> None:
        self._olhos[nome] = olho

    def _ate_o_watchdog(self, agora: float) -> float:
        prazo = sd_notify.prazo_do_watchdog()
        falta = RETRATO_S if prazo is None else self._watchdog_em + prazo / 2 - agora
        return max(falta, self.passo_s / 2)

    def _bater_o_watchdog(self) -> None:
        while not self._parar.wait(self._ate_o_watchdog(self._relogio())):
            self.alimentar_o_watchdog(self._relogio())


    def ligar(self) -> None:
        global _ativo
        self._laco = asyncio.get_running_loop()
        self._fio_do_laco = threading.get_ident()
        self._abrir_as_pilhas()
        if self._ler_a_conta is None:
            self._ler_a_conta = functools.partial(conta_do_grupo, pasta_do_grupo())
        with contextlib.suppress(OSError):
            self._numeros = runtime_dir(ensure=True) / ARQUIVO_DOS_NUMEROS
        self._batida = self._relogio()
        self._ultimo_tique = self._batida
        self._tarefa = self._laco.create_task(self._bater(), name="vigia_do_laco")
        self._fio = threading.Thread(target=self._olhar_sempre, name="hefesto-vigia-do-laco",
                                     daemon=True)
        self._fio.start()
        self._fio_do_watchdog = threading.Thread(target=self._bater_o_watchdog,
                                                 name="hefesto-watchdog", daemon=True)
        self._fio_do_watchdog.start()
        _ativo = self

    def desligar(self) -> None:
        global _ativo
        if _ativo is self:
            _ativo = None
        self._parar.set()
        if self._tarefa is not None:
            self._tarefa.cancel()
        for fio in (self._fio, self._fio_do_watchdog):
            if fio is not None and fio is not threading.current_thread():
                fio.join(timeout=self.passo_s * 2)
        if self._pilhas is not None:
            with contextlib.suppress(OSError):
                self._pilhas.close()
            self._pilhas = None
            self._saida = None


def vigia_ativo() -> VigiaDoLaco | None:
    return _ativo


async def vigiado(corrotina: Awaitable[T], **ajustes: Any) -> T:
    vigia = VigiaDoLaco(**ajustes)
    vigia.ligar()
    vigia.olhar_tambem("paginas", PaginasNoLugar().olhar)
    try:
        return await corrotina
    finally:
        vigia.desligar()


__all__ = [
    "ARQUIVO_DAS_PILHAS",
    "ARQUIVO_DOS_NUMEROS",
    "ESPERA_LENTA_S",
    "LIMITE_S",
    "PASSO_S",
    "POOL_DA_ENTRADA",
    "POOL_DE_FUNDO",
    "SEM_AMOSTRA",
    "VOLTA_LENTA_S",
    "PoolQueDizQuem",
    "VigiaDoLaco",
    "caminho_das_pilhas",
    "conta_do_grupo",
    "nome_do_chamavel",
    "pasta_do_grupo",
    "pilha_do_fio",
    "quem_prende",
    "rodar_no_fundo",
    "vigia_ativo",
    "vigiado",
]
