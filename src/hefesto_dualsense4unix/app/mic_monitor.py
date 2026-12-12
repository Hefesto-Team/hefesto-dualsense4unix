from __future__ import annotations

import array
import contextlib
import math
import os
import shutil
import subprocess
import sys
import threading
from dataclasses import dataclass, replace
from typing import Any, ClassVar

from hefesto_dualsense4unix.core.formas_do_endereco import mascarar
from hefesto_dualsense4unix.integrations import porta_do_som
from hefesto_dualsense4unix.integrations.fontes_de_captura import (  # noqa: F401
    MARCADORES_DUALSENSE as _MARCADORES_DUALSENSE,
)
from hefesto_dualsense4unix.integrations.fontes_de_captura import (  # noqa: F401
    MIN_HEX_SUFIXO_BT as _MIN_HEX_SUFIXO_BT,
)
from hefesto_dualsense4unix.integrations.fontes_de_captura import (  # noqa: F401
    PREFIXO_SOURCE_PONTE_BT as _PREFIXO_SOURCE_PONTE_BT,
)
from hefesto_dualsense4unix.integrations.fontes_de_captura import (
    CasamentoUSB,
    escolher_fonte,
    escolher_sink,
    fontes_dualsense,
    sinks_dualsense,
    sufixo_da_ponte_bt,
)
from hefesto_dualsense4unix.integrations.fontes_de_captura import (  # noqa: F401
    so_hex as _so_hex,
)
from hefesto_dualsense4unix.integrations.porta_do_som import muted_de_saida
from hefesto_dualsense4unix.integrations.usb_pai import (
    usb_pai_por_no,
    usb_pai_por_uniq,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

_TAXA_HZ = 16000
_BYTES_POR_AMOSTRA = 2
_BLOCO_MS = 100
_BLOCO_BYTES = int(_TAXA_HZ * _BYTES_POR_AMOSTRA * _BLOCO_MS / 1000)

_PISO_DBFS = -60.0

_TIMEOUT_SUBPROCESS_S = 2.0


@dataclass(frozen=True)
class LeituraMic:
    nivel: float | None = 0.0
    muted: bool | None = None
    fonte: str = ""
    saida_muda: bool | None = None
    sink: str = ""


def rms_de_pcm_s16le(bloco: bytes) -> float:
    if len(bloco) < 2:
        return 0.0
    amostras = array.array("h")
    amostras.frombytes(bloco[: len(bloco) - (len(bloco) % 2)])
    if not amostras:
        return 0.0
    if sys.byteorder == "big":
        amostras.byteswap()
    soma = sum(float(a) * float(a) for a in amostras)
    return math.sqrt(soma / len(amostras)) / 32768.0


def nivel_para_fracao(rms: float) -> float:
    if rms <= 0.0:
        return 0.0
    dbfs = 20.0 * math.log10(min(1.0, rms))
    if dbfs <= _PISO_DBFS:
        return 0.0
    return min(1.0, (dbfs - _PISO_DBFS) / (-_PISO_DBFS))


class MicMonitor:
    _SUPERVISAO_S: ClassVar[float] = 3.0
    _MUTE_S: ClassVar[float] = 1.0

    def __init__(
        self,
        *,
        runner: Any = None,
        capturador: Any = None,
        auto_supervisao: bool = True,
    ) -> None:
        self._runner = runner or _rodar
        self._capturador = capturador or _abrir_captura
        self._auto_supervisao = auto_supervisao
        self._lock = threading.RLock()
        self._ativo = False
        self._controles: tuple[str, ...] = ()
        self._leituras: dict[str, LeituraMic] = {}
        self._saidas_mudas: dict[str, bool] = {}
        self._sinks: dict[str, str] = {}
        self._capturas: dict[str, _Captura] = {}
        self._acordar = threading.Event()
        self._parar = threading.Event()
        self._supervisora: threading.Thread | None = None


    def set_ativo(self, ativo: bool) -> None:
        with self._lock:
            if ativo == self._ativo:
                return
            self._ativo = ativo
        if ativo:
            self._garantir_supervisora()
        self._acordar.set()

    def set_controles(self, uniqs: tuple[str, ...]) -> None:
        with self._lock:
            if uniqs == self._controles:
                return
            self._controles = uniqs
        self._acordar.set()

    def leitura(self, uniq: str) -> LeituraMic | None:
        with self._lock:
            base = self._leituras.get(uniq)
            saida_muda = self._saidas_mudas.get(uniq)
            sink = self._sinks.get(uniq, "")
        if base is not None:
            if base.saida_muda is saida_muda and base.sink == sink:
                return base
            return replace(base, saida_muda=saida_muda, sink=sink)
        if saida_muda is True:
            return LeituraMic(
                nivel=None, muted=None, fonte="", saida_muda=True, sink=sink
            )
        return None


    def stop(self) -> None:
        self._parar.set()
        self._acordar.set()
        thread = self._supervisora
        self._supervisora = None
        if thread is not None:
            thread.join(timeout=2.0)
        self._derrubar_capturas(set())


    def _garantir_supervisora(self) -> None:
        if self._parar.is_set() or not self._auto_supervisao:
            return
        with self._lock:
            atual = self._supervisora
            if atual is not None and atual.is_alive():
                return
            self._supervisora = threading.Thread(
                target=self._loop_supervisao, name="hefesto-mic-monitor", daemon=True
            )
            self._supervisora.start()

    def _loop_supervisao(self) -> None:
        while not self._parar.is_set():
            try:
                self.reconciliar()
            except Exception as exc:
                logger.debug("mic_monitor_reconciliacao_falhou", err=str(exc))
            self._acordar.wait(self._SUPERVISAO_S)
            self._acordar.clear()

    def reconciliar(self) -> None:
        with self._lock:
            ativo = self._ativo
            controles = self._controles
        if not ativo or not controles:
            self._derrubar_capturas(set())
            with self._lock:
                self._leituras = {}
                self._saidas_mudas = {}
                self._sinks = {}
            return

        fontes = self._descobrir_fontes()
        usb_por_uniq = usb_pai_por_uniq(controles)
        casamento = self._casar_por_usb("sources", fontes, usb_por_uniq)
        alvos: dict[str, str] = {}
        for uniq in controles:
            fonte = escolher_fonte(fontes, uniq, list(controles), casamento)
            if fonte is not None:
                alvos[uniq] = fonte
        self._derrubar_capturas(set(alvos))
        with self._lock:
            self._leituras = {
                u: leitura for u, leitura in self._leituras.items() if u in alvos
            }
        for uniq, fonte in alvos.items():
            self._garantir_captura(uniq, fonte)
        saidas, nomes = self._descobrir_saidas(controles, usb_por_uniq)
        with self._lock:
            self._saidas_mudas = saidas
            self._sinks = nomes

    def _descobrir_fontes(self) -> list[str]:
        saida = self._runner(["pactl", "list", "sources", "short"])
        return fontes_dualsense(saida or "")

    def _casar_por_usb(
        self, tipo: str, nomes: list[str], usb_por_uniq: dict[str, str]
    ) -> CasamentoUSB | None:
        if not nomes:
            return None
        sysfs = porta_do_som.sysfs_por_no(tipo, self._runner)
        if not sysfs:
            return None
        return CasamentoUSB(
            por_uniq=dict(usb_por_uniq),
            por_no=usb_pai_por_no(sysfs),
        )

    def _descobrir_saidas(
        self, controles: tuple[str, ...], usb_por_uniq: dict[str, str] | None = None
    ) -> tuple[dict[str, bool], dict[str, str]]:
        saida = self._runner(["pactl", "list", "sinks", "short"])
        sinks = sinks_dualsense(saida or "")
        if not sinks:
            return {}, {}
        if usb_por_uniq is None:
            usb_por_uniq = usb_pai_por_uniq(controles)
        casamento = self._casar_por_usb("sinks", sinks, usb_por_uniq)
        mudos: dict[str, bool] = {}
        nomes: dict[str, str] = {}
        for uniq in controles:
            sink = escolher_sink(sinks, uniq, list(controles), casamento)
            if sink is None:
                continue
            nomes[uniq] = sink
            muda = muted_de_saida(self._runner(["pactl", "get-sink-mute", sink]) or "")
            if muda is not None:
                mudos[uniq] = muda
        return mudos, nomes

    def _derrubar_capturas(self, manter: set[str]) -> None:
        with self._lock:
            mortas = [u for u in self._capturas if u not in manter]
            capturas = [self._capturas.pop(u) for u in mortas]
        for captura in capturas:
            captura.parar()

    def _garantir_captura(self, uniq: str, fonte: str) -> None:
        with self._lock:
            atual = self._capturas.get(uniq)
            if atual is not None and atual.fonte == fonte and atual.viva():
                return
            if atual is not None:
                self._capturas.pop(uniq, None)
        if atual is not None:
            atual.parar()
        captura = _Captura(
            uniq=uniq,
            fonte=fonte,
            publicar=self._publicar,
            runner=self._runner,
            capturador=self._capturador,
            parar_global=self._parar,
            mute_intervalo_s=self._MUTE_S,
        )
        with self._lock:
            self._capturas[uniq] = captura
        captura.iniciar()

    def _publicar(self, uniq: str, leitura: LeituraMic) -> None:
        with self._lock:
            self._leituras[uniq] = leitura


class _Captura:
    def __init__(
        self,
        *,
        uniq: str,
        fonte: str,
        publicar: Any,
        runner: Any,
        capturador: Any,
        parar_global: threading.Event,
        mute_intervalo_s: float,
    ) -> None:
        self.uniq = uniq
        self.fonte = fonte
        self._publicar = publicar
        self._runner = runner
        self._capturador = capturador
        self._parar_global = parar_global
        self._mute_intervalo_s = mute_intervalo_s
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None
        self._proc: Any = None

    def viva(self) -> bool:
        thread = self._thread
        return thread is not None and thread.is_alive()

    def iniciar(self) -> None:
        if self.viva():
            return
        self._thread = threading.Thread(
            target=self._loop, name=mascarar(f"hefesto-mic-{self.uniq}"), daemon=True
        )
        self._thread.start()

    def parar(self) -> None:
        self._parar.set()
        proc = self._proc
        if proc is not None:
            with contextlib.suppress(Exception):
                proc.terminate()
        thread = self._thread
        self._thread = None
        if thread is not None:
            thread.join(timeout=2.0)

    def _loop(self) -> None:
        proc = None
        try:
            proc = self._capturador(self.fonte)
        except Exception as exc:
            logger.debug("mic_captura_nao_abriu", fonte=self.fonte, err=str(exc))
        if proc is None or proc.stdout is None:
            return
        self._proc = proc
        muted: bool | None = None
        blocos_por_leitura_de_mute = max(
            1, int(self._mute_intervalo_s * 1000 / _BLOCO_MS)
        )
        contador = 0
        try:
            while not self._parar.is_set() and not self._parar_global.is_set():
                bloco = proc.stdout.read(_BLOCO_BYTES)
                if not bloco:
                    break
                if contador % blocos_por_leitura_de_mute == 0:
                    muted = self._ler_mute()
                contador += 1
                self._publicar(
                    self.uniq,
                    LeituraMic(
                        nivel=nivel_para_fracao(rms_de_pcm_s16le(bloco)),
                        muted=muted,
                        fonte=self.fonte,
                    ),
                )
        except Exception as exc:
            logger.debug("mic_captura_interrompida", fonte=self.fonte, err=str(exc))
        finally:
            self._proc = None
            with contextlib.suppress(Exception):
                proc.terminate()
            with contextlib.suppress(Exception):
                proc.wait(timeout=1.0)

    def _ler_mute(self) -> bool | None:
        saida = self._runner(["pactl", "get-source-mute", self.fonte])
        return muted_de_saida(saida or "")


def _ambiente_c() -> dict[str, str]:
    env = dict(os.environ)
    env["LC_ALL"] = "C"
    env["LANG"] = "C"
    return env


def _rodar(argv: list[str]) -> str:
    from hefesto_dualsense4unix.integrations import retrato_do_som

    resposta = retrato_do_som.responder(argv)
    if resposta is not None:
        return resposta if isinstance(resposta, str) else ""
    if shutil.which(argv[0]) is None:
        return ""
    try:
        proc = subprocess.run(
            argv,
            timeout=_TIMEOUT_SUBPROCESS_S,
            check=False,
            capture_output=True,
            text=True,
            env=_ambiente_c(),
        )
    except Exception as exc:
        logger.debug("mic_comando_falhou", argv=argv[0], err=str(exc))
        return ""
    finally:
        retrato_do_som.escreveu(argv)
    return proc.stdout or ""


def _abrir_captura(fonte: str) -> Any:
    if shutil.which("parec") is None:
        return None
    from hefesto_dualsense4unix.integrations.filho_de_som import lancar_filho

    return lancar_filho(
        [
            "parec",
            f"--device={fonte}",
            "--format=s16le",
            f"--rate={_TAXA_HZ}",
            "--channels=1",
            f"--latency-msec={_BLOCO_MS}",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=_ambiente_c(),
    )


__all__ = [
    "LeituraMic",
    "MicMonitor",
    "escolher_fonte",
    "escolher_sink",
    "fontes_dualsense",
    "muted_de_saida",
    "nivel_para_fracao",
    "rms_de_pcm_s16le",
    "sinks_dualsense",
    "sufixo_da_ponte_bt",
]
