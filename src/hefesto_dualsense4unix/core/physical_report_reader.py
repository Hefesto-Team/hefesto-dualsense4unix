from __future__ import annotations

import contextlib
import os
import threading
import time
import weakref
from collections.abc import Callable
from typing import Any

from hefesto_dualsense4unix.core.ds_output_report import BT_INPUT_CRC_SEED, bt_crc32
from hefesto_dualsense4unix.core.evdev_reader import NascimentoDoFio
from hefesto_dualsense4unix.core.relogio_da_conexao import MOVIMENTO, RELOGIO
from hefesto_dualsense4unix.core.ritmo_do_fio import TETO_DA_VOLTA_DO_LEITOR_S
from hefesto_dualsense4unix.core.roteador_de_movimento import a_janela_sai_inteira, janela_que_sai
from hefesto_dualsense4unix.core.virtual_motion import DESTINO_JOGO, REGISTRO
from hefesto_dualsense4unix.integrations import usb_pai
from hefesto_dualsense4unix.utils.escrita_inteira import juntar_sem_parar_o_laco
from hefesto_dualsense4unix.utils.espera import prontos_ou_acordado
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)
INPUT_REPORT_USB = 0x01
INPUT_REPORT_BT = 0x31
INPUT_REPORT_BT_SIZE = 78
INPUT_PAYLOAD_USB_SIZE = 63

CALIBRATION_FEATURE_ID = 0x05
CALIBRATION_FEATURE_SIZE = 41
MAC_FEATURE_ID = 0x09
MAC_FEATURE_SIZE = 20
FIRMWARE_FEATURE_ID = 0x20
FIRMWARE_FEATURE_SIZE = 64
_USB_STRUCT_BASE = 1
_BT_STRUCT_BASE = 2

INPUT_FLAG_AUDIO = 0x02

MOTION_WINDOW_OFFSET = 15
CONTADOR_DE_REPORT_OFFSET = 11
MOTION_WINDOW_LEN = 25

BUTTONS2_OFFSET = 9
TOUCHPAD_CLICK_BIT = 0x02

MIC_BUTTON_BIT = 0x04

JACK_STATUS_OFFSET = 53

BATTERY_STATUS_OFFSET = 52

TRIGGER_R2_STATUS_OFFSET = 41
TRIGGER_L2_STATUS_OFFSET = 42
TRIGGER_STATE_SHIFT = 4
TRIGGER_ESTADO_DISPAROU = 2

_CARGA_DESCARREGANDO = 0x0
_CARGA_CARREGANDO = 0x1
_CARGA_CHEIO = 0x2

HZ_DO_CABO = 250.0
_CARIMBO_NA_JANELA = slice(12, 16)

_READ_LEN = 128

_SELECT_TIMEOUT_S = 0.25

_SILENCE_REOPEN_USB_S = 1.0
_SILENCE_REOPEN_BT_S = 30.0

REPOUSO_DO_MUDO_S = 0.4
_ESPERA_MINIMA_S = 0.005

_BUS_USB = 0x03
_BUS_BLUETOOTH = 0x05

ENTREGA_DE_NOVO_S = 1.0
_BACKOFF_START_S = 0.5
_BACKOFF_MAX_S = 5.0

_HZ_EMA_ALPHA = 0.25
_HZ_STALE_S = 1.0


_RAIZ_HIDRAW = usb_pai.RAIZ_HIDRAW

_LEITORES: weakref.WeakSet[PhysicalReportReader] = weakref.WeakSet()
_LEITORES_TRAVA = threading.Lock()
_ACORDAR: list[int] = [0]


LIMITE_DO_LOTE_S = 16 * TETO_DA_VOLTA_DO_LEITOR_S
PRAZO_DA_VIRADA_S = 3 * TETO_DA_VOLTA_DO_LEITOR_S
_DO_FD = "fd"
_DO_LOTE = "lote"

Assinante = Callable[[list[bytes] | None, float], None]


class FonteDoLote:
    def __init__(self, caminho: str, acordar: Callable[[], None] | None = None) -> None:
        self.caminho = caminho
        self._acordar = acordar
        self._trava = threading.Lock()
        self._assinantes: tuple[Assinante, ...] = ()
        self.viva = True
        self.volta_em = float("-inf")
        self.voltas = 0

    @property
    def assinantes(self) -> int:
        return len(self._assinantes)

    def fresca(self, agora: float) -> bool:
        return self.viva and (agora - self.volta_em) < LIMITE_DO_LOTE_S

    def publicar(self) -> FonteDoLote:
        with _FONTES_TRAVA:
            _FONTES[self.caminho] = self
        return self

    def assinar(self, assinante: Assinante) -> None:
        with self._trava:
            if assinante not in self._assinantes:
                self._assinantes += (assinante,)

    def largar(self, assinante: Assinante) -> None:
        with self._trava:
            self._assinantes = tuple(a for a in self._assinantes if a is not assinante)

    def acordar(self) -> None:
        if self._acordar is not None:
            with contextlib.suppress(Exception):
                self._acordar()

    def entregar(self, relatos: Any, comecou_em: float) -> None:
        self.volta_em = time.monotonic()
        self.voltas += 1
        assinantes = self._assinantes
        if not assinantes:
            return
        crus: list[bytes] = []
        for relato in relatos:
            with contextlib.suppress(TypeError, ValueError):
                crus.append(bytes(relato))
        for assinante in assinantes:
            try:
                assinante(crus, comecou_em)
            except Exception as exc:
                logger.warning("lote_assinante_falhou", path=self.caminho, err=str(exc))

    def encerrar(self) -> None:
        self.viva = False
        with _FONTES_TRAVA:
            if _FONTES.get(self.caminho) is self:
                del _FONTES[self.caminho]
        with self._trava:
            assinantes, self._assinantes = self._assinantes, ()
        for assinante in assinantes:
            with contextlib.suppress(Exception):
                assinante(None, time.monotonic())


_FONTES: dict[str, FonteDoLote] = {}
_FONTES_TRAVA = threading.Lock()


def fonte_do_lote(caminho: str | None) -> FonteDoLote | None:
    if not caminho:
        return None
    with _FONTES_TRAVA:
        return _FONTES.get(caminho)


def _chamadas_do_acordar() -> int:
    return _ACORDAR[0]


def acordar_quem_recua() -> None:
    with _LEITORES_TRAVA:
        _ACORDAR[0] += 1
        leitores = list(_LEITORES)
    for leitor in leitores:
        leitor.cortar_o_recuo()


def avisar_que_o_jogo_mudou() -> None:
    with _LEITORES_TRAVA:
        leitores = list(_LEITORES)
    for leitor in leitores:
        leitor.acordar_no_lote()


def uniq_do_hidraw(path: str) -> str | None:
    nome = os.path.basename(str(path or "").rstrip("/"))
    if not nome.startswith("hidraw"):
        return None
    try:
        with open(
            os.path.join(_RAIZ_HIDRAW, nome, "device", "uevent"),
            encoding="utf-8",
            errors="replace",
        ) as arquivo:
            texto = arquivo.read()
    except OSError:
        return None
    for linha in texto.splitlines():
        if linha.startswith("HID_UNIQ="):
            valor = linha[len("HID_UNIQ=") :].strip().lower()
            return valor or None
    return None


def a_peca_calou(leitor: Any) -> bool:
    return bool(getattr(leitor, "mudo", False))


def soltar_o_pad_da_peca_muda(pad: Any) -> None:
    if pad is None or callable(getattr(pad, "soltar_por_mudo", None)):
        return
    try:
        pad.forward_analog(lx=128, ly=128, rx=128, ry=128, l2=0, r2=0)
        pad.forward_buttons(frozenset())
    except Exception as exc:
        logger.warning("pad_da_peca_muda_soltar_falhou", err=str(exc))


def _open_por_caminho(path: str) -> int:
    return os.open(path, os.O_RDONLY)


def _novo_wake_pipe() -> tuple[int, int]:
    lado_r, lado_w = os.pipe()
    os.set_blocking(lado_r, False)
    os.set_blocking(lado_w, False)
    return lado_r, lado_w


def silence_budget_for(path: str | None) -> float:
    if not path:
        return _SILENCE_REOPEN_BT_S
    nome = os.path.basename(path)
    if not nome.startswith("hidraw"):
        return _SILENCE_REOPEN_BT_S
    try:
        with open(os.path.join(_RAIZ_HIDRAW, nome, "device", "uevent"), encoding="utf-8") as fh:
            for linha in fh:
                if not linha.startswith("HID_ID="):
                    continue
                bus = int(linha.split("=", 1)[1].split(":", 1)[0], 16)
                if bus == _BUS_USB:
                    return _SILENCE_REOPEN_USB_S
                return _SILENCE_REOPEN_BT_S
    except (OSError, ValueError) as exc:
        logger.debug("motion_reader_bus_indeterminado", path=path, err=str(exc))
    return _SILENCE_REOPEN_BT_S


def _struct_base(report: bytes) -> int | None:
    if not report:
        return None
    if report[0] == INPUT_REPORT_USB:
        if len(report) <= _USB_STRUCT_BASE + JACK_STATUS_OFFSET:
            return None
        return _USB_STRUCT_BASE
    if report[0] == INPUT_REPORT_BT:
        if len(report) != INPUT_REPORT_BT_SIZE:
            return None
        if report[1] & INPUT_FLAG_AUDIO:
            return None
        crc = int.from_bytes(report[-4:], "little")
        if bt_crc32(report[:-4], seed=BT_INPUT_CRC_SEED) != crc:
            return None
        return _BT_STRUCT_BASE
    return None


def _contador_com_base(report: bytes, base: int) -> int | None:
    inicio = base + CONTADOR_DE_REPORT_OFFSET
    if len(report) < inicio + 4:
        return None
    return int.from_bytes(report[inicio : inicio + 4], "little")


def _janela_com_base(report: bytes, base: int) -> bytes | None:
    start = base + MOTION_WINDOW_OFFSET
    end = start + MOTION_WINDOW_LEN
    if len(report) < end:
        return None
    return bytes(report[start:end])


def _clique_com_base(report: bytes, base: int) -> bool | None:
    idx = base + BUTTONS2_OFFSET
    if len(report) <= idx:
        return None
    return bool(report[idx] & TOUCHPAD_CLICK_BIT)


def _botao_do_mic_com_base(report: bytes, base: int) -> bool | None:
    idx = base + BUTTONS2_OFFSET
    if len(report) <= idx:
        return None
    return bool(report[idx] & MIC_BUTTON_BIT)


def _jack_com_base(report: bytes, base: int) -> int | None:
    idx = base + JACK_STATUS_OFFSET
    if len(report) <= idx:
        return None
    return int(report[idx])


def _bateria_com_base(report: bytes, base: int) -> int | None:
    idx = base + BATTERY_STATUS_OFFSET
    if len(report) <= idx:
        return None
    return int(report[idx])


def _estado_do_gatilho_com_base(report: bytes, base: int) -> tuple[int, int] | None:
    r2 = base + TRIGGER_R2_STATUS_OFFSET
    l2 = base + TRIGGER_L2_STATUS_OFFSET
    if len(report) <= max(r2, l2):
        return None
    return (
        int(report[l2]) >> TRIGGER_STATE_SHIFT,
        int(report[r2]) >> TRIGGER_STATE_SHIFT,
    )


def extract_estado_do_gatilho(report: bytes) -> tuple[int, int] | None:
    base = _struct_base(report)
    if base is None:
        return None
    return _estado_do_gatilho_com_base(report, base)


def extract_touchpad_click(report: bytes) -> bool | None:
    base = _struct_base(report)
    if base is None:
        return None
    return _clique_com_base(report, base)


def extract_jack_status(report: bytes) -> int | None:
    base = _struct_base(report)
    if base is None:
        return None
    idx = base + JACK_STATUS_OFFSET
    if len(report) <= idx:
        return None
    return int(report[idx])


def extract_estado_do_mic(report: bytes) -> tuple[int, bool] | None:
    base = _struct_base(report)
    if base is None:
        return None
    jack = _jack_com_base(report, base)
    idx = base + BUTTONS2_OFFSET
    if jack is None or len(report) <= idx:
        return None
    return jack, bool(report[idx] & MIC_BUTTON_BIT)


def extract_battery_status(report: bytes) -> int | None:
    base = _struct_base(report)
    if base is None:
        return None
    idx = base + BATTERY_STATUS_OFFSET
    if len(report) <= idx:
        return None
    return int(report[idx])


def decodificar_bateria(status0: int) -> tuple[int | None, bool]:
    nivel = status0 & 0x0F
    carga = (status0 & 0xF0) >> 4
    if carga in (_CARGA_DESCARREGANDO, _CARGA_CARREGANDO):
        return (min(nivel * 10 + 5, 100), carga == _CARGA_CARREGANDO)
    if carga == _CARGA_CHEIO:
        return (100, True)
    return (None, False)


class PhysicalReportReader:
    def __init__(
        self,
        path_provider: Callable[[], str | None],
        vpad: Any,
        *,
        jogo_aberto: Callable[[], bool],
        pad_lido: Callable[[], bool] | None = None,
        time_fn: Callable[[], float] = time.monotonic,
        opener: Callable[[str], int] | None = None,
    ) -> None:
        self._path_provider = path_provider
        self._vpad = vpad
        self._jogo_aberto = jogo_aberto
        self._pad_lido = pad_lido
        self._repassando: bool | None = None
        self._time_fn = time_fn
        self._opener: Callable[[str], int] = (
            opener if opener is not None else _open_por_caminho
        )
        self._stop_flag = threading.Event()
        self._em_recuo = False
        self._thread: threading.Thread | None = None
        self._nascimento = NascimentoDoFio()
        self._fd: int | None = None
        self._fd_lock = threading.Lock()
        self._uniq_aberto: str | None = None
        self._reopen_flag = threading.Event()
        self._wake_lock = threading.Lock()
        self._wake_r, self._wake_w = -1, -1
        self._last_window: bytes | None = None
        self._last_carimbo: bytes | None = None
        self._last_emit_at = float("-inf")
        self._lidos = 0
        self._duplicados = 0
        self._sessao_de_jogo: dict[str, int] | None = None
        self._touchpad_click: bool | None = None
        self._touchpad_clicks = 0
        self._mic_button: bool | None = None
        self._mic_button_forwards = 0
        self._jack_status: int | None = None
        self._jack_forwards = 0
        self._battery_status: int | None = None
        self._battery_forwards = 0
        self._gatilho: tuple[int, int] | None = None
        self._gatilho_desde = float("-inf")
        self._disparos: dict[str, int] = {"L2": 0, "R2": 0}
        self._disparou_em: dict[str, float] = {}
        self._gatilho_ouvinte: Callable[[str, int, int, float], None] | None = None
        with _LEITORES_TRAVA:
            _LEITORES.add(self)
        self._reports_seen = 0
        self._windows_emitted = 0
        self._bt_drops = 0
        self._reports_estragados = 0
        self._contador_anterior: int | None = None
        self._ilegiveis_no_meio = 0
        self._reports_perdidos = 0
        self._emit_hz_ema = 0.0
        self._valido_em: float | None = None
        self._mudo = False
        self._mudos = 0
        self._mudo_desde = 0.0
        self._entrada = threading.Lock()
        self._fonte: FonteDoLote | None = None
        self._assinatura: Assinante | None = None
        self._lote_alcancou = float("-inf")
        self._no_lote = False
        self._pedir_o_fd = False
        self._origem: str | None = None
        self._ultimo_contador: int | None = None
        self._movido_ate: int | None = None
        self._repetidos_na_virada = 0
        self._quedas_do_lote = 0

    @property
    def no_lote(self) -> bool:
        return self._no_lote

    @property
    def quedas_do_lote(self) -> int:
        return self._quedas_do_lote

    @property
    def repetidos_na_virada(self) -> int:
        return self._repetidos_na_virada

    @property
    def mudo(self) -> bool:
        return self._mudo

    @property
    def mudos(self) -> int:
        return self._mudos

    @property
    def is_running(self) -> bool:
        thread = self._thread
        return thread is not None and (thread.is_alive() or self._nascimento.espera(thread))

    @property
    def reports_seen(self) -> int:
        return self._reports_seen

    @property
    def windows_emitted(self) -> int:
        return self._windows_emitted

    @property
    def bt_drops(self) -> int:
        return self._bt_drops

    @property
    def reports_estragados(self) -> int:
        return self._reports_estragados

    @property
    def reports_perdidos(self) -> int:
        return self._reports_perdidos

    @property
    def touchpad_clicks(self) -> int:
        return self._touchpad_clicks

    @property
    def mic_button_forwards(self) -> int:
        return self._mic_button_forwards

    @property
    def jack_forwards(self) -> int:
        return self._jack_forwards

    @property
    def battery_forwards(self) -> int:
        return self._battery_forwards

    @property
    def amostras(self) -> dict[str, int]:
        return {
            "lidos": self._lidos,
            "pulados_no_ar": self._reports_perdidos,
            "duplicados": self._duplicados,
            "entregues": self._windows_emitted,
        }

    @property
    def emit_hz(self) -> float:
        if self._emit_hz_ema <= 0.0:
            return 0.0
        if (self._time_fn() - self._last_emit_at) > _HZ_STALE_S:
            return 0.0
        return round(self._emit_hz_ema, 1)


    @property
    def estado_do_gatilho(self) -> tuple[int, int] | None:
        return self._gatilho

    @property
    def gatilho_desde(self) -> float:
        return self._gatilho_desde

    @property
    def disparos_do_gatilho(self) -> dict[str, int]:
        return dict(self._disparos)

    @property
    def disparou_em(self) -> dict[str, float]:
        return dict(self._disparou_em)

    def ouvir_gatilho(
        self, ouvinte: Callable[[str, int, int, float], None] | None
    ) -> None:
        self._gatilho_ouvinte = ouvinte

    def start(self) -> bool:
        if self.is_running:
            return True
        self._stop_flag.clear()
        self._reopen_flag.clear()
        if self._wake_r < 0 or self._wake_w < 0:
            self._wake_r, self._wake_w = _novo_wake_pipe()
        player = getattr(self._vpad, "player", "?")
        self._thread = threading.Thread(
            target=lambda: self._nascimento.viver(self._run),
            name=f"hefesto-motion-p{player}",
            daemon=True,
        )
        self._nascimento.nascer(self._thread)
        return True

    def stop(self) -> None:
        self._stop_flag.set()
        self._wake()
        thread, self._thread = self._thread, None
        if self._nascimento.largar(thread):
            thread = None
        if not juntar_sem_parar_o_laco(thread, lambda: self._juntar(thread)):
            self._juntar(thread)
        self._largar_a_fonte()
        self._recolher_a_entrega()
        self._reset_touchpad_click()
        self._reset_mic_button()
        self._reset_jack()
        self._reset_battery()
        self._reset_gatilho()
        self._voltar_do_mudo(self._time_fn(), motivo="leitor_parou")
        self._fechar_a_sessao_de_jogo(motivo="leitor_parou")
        self._largar_o_repasse()

    def _juntar(self, thread: threading.Thread | None) -> None:
        if thread is not None:
            thread.join(timeout=2.0)
            if thread.is_alive():
                return
        if self._thread is None:
            self._close_wake_pipe()

    def acordar_no_lote(self) -> None:
        if self._no_lote:
            self._wake()

    def request_reopen(self, reason: str = "retarget") -> None:
        logger.info("motion_reader_reopen_requested", reason=reason)
        self._reopen_flag.set()
        self._wake()

    def _wake(self) -> None:
        with self._wake_lock:
            if self._wake_w >= 0:
                with contextlib.suppress(OSError):
                    os.write(self._wake_w, b"w")

    def _drain_wake(self) -> None:
        with contextlib.suppress(OSError):
            while os.read(self._wake_r, 64):
                pass

    def _close_wake_pipe(self) -> None:
        with self._wake_lock:
            for attr in ("_wake_r", "_wake_w"):
                fd = getattr(self, attr)
                if fd >= 0:
                    with contextlib.suppress(OSError):
                        os.close(fd)
                    setattr(self, attr, -1)

    def _close_fd(self, _reason: str) -> None:
        with self._fd_lock:
            fd, self._fd = self._fd, None
        if fd is not None:
            with contextlib.suppress(OSError):
                os.close(fd)


    def _esperar_o_recuo(self, backoff: float, marca: int) -> float | None:
        self._em_recuo = True
        try:
            if marca != _chamadas_do_acordar():
                return _BACKOFF_START_S
            pronto = prontos_ou_acordado(self._wake_r, -1, backoff)
        except (OSError, ValueError):
            return None if self._stop_flag.wait(backoff) else min(backoff * 2, _BACKOFF_MAX_S)
        finally:
            self._em_recuo = False
        if pronto:
            self._drain_wake()
        if self._stop_flag.is_set():
            return None
        if self._reopen_flag.is_set() or marca != _chamadas_do_acordar():
            return _BACKOFF_START_S
        return min(backoff * 2, _BACKOFF_MAX_S)

    def cortar_o_recuo(self) -> None:
        if self._em_recuo:
            self._wake()

    def _run(self) -> None:
        try:
            self._girar()
        finally:
            self._largar_a_fonte()

    def _girar(self) -> None:
        backoff: float | None = _BACKOFF_START_S
        while backoff is not None and not self._stop_flag.is_set():
            self._reopen_flag.clear()
            self._pedir_o_fd = False
            marca = _chamadas_do_acordar()
            path = self._resolve_path()
            if path is None:
                self._largar_a_fonte()
                backoff = self._esperar_o_recuo(backoff, marca)
                continue
            fonte = self._fonte_que_serve(path)
            if fonte is not None:
                backoff = _BACKOFF_START_S
                if self._fonte is not fonte:
                    self._esquecer_o_contador()
                self._seguir_pelo_lote(path, fonte)
                continue
            virando = self._fonte is not None and self._fonte.caminho == path
            if not virando:
                self._largar_a_fonte()
                self._esquecer_o_contador()
            else:
                with self._entrada:
                    self._movido_ate = None
                    self._seguir_o_jogo()
            aberto_em = time.monotonic()
            try:
                fd = self._opener(path)
            except OSError as exc:
                logger.warning("motion_reader_open_failed", path=path, err=str(exc))
                self._largar_a_fonte()
                if virando:
                    with self._entrada:
                        self._largar_o_repasse()
                backoff = self._esperar_o_recuo(backoff, marca)
                continue
            with self._fd_lock:
                self._fd = fd
            backoff = _BACKOFF_START_S
            self._uniq_aberto = uniq_do_hidraw(path)
            logger.info("motion_reader_started", path=path)
            RELOGIO.marcar(self._uniq_aberto, MOVIMENTO)
            self._entregar_em = 0.0
            with self._entrada:
                self._seguir_o_jogo()
            fim: str | None = None
            try:
                self._alcancar_o_lote(fd, aberto_em)
                fim = self._read_until_lost(fd, silence_budget_for(path), path)
            finally:
                self._close_fd("read_lost")
                if fim != _DO_LOTE:
                    self._largar_a_fonte()
                    with self._entrada:
                        self._reset_touchpad_click()
                        self._reset_mic_button()
                        self._reset_jack()
                        self._reset_battery()
                        self._reset_gatilho()
                        self._largar_o_repasse()
            if fim != _DO_LOTE and not self._stop_flag.is_set():
                time.sleep(0.1)

    def _esquecer_o_contador(self) -> None:
        with self._entrada:
            self._ultimo_contador = None
            self._origem = None
            self._movido_ate = None

    def _jogo_agora(self) -> bool:
        try:
            return bool(self._jogo_aberto())
        except Exception as exc:
            logger.debug("motion_reader_jogo_nao_respondeu", err=str(exc))
            return True

    def _alguem_le(self) -> bool:
        if self._pad_lido is None:
            return True
        try:
            return bool(self._pad_lido())
        except Exception as exc:
            logger.debug("motion_reader_leitor_nao_respondeu", err=str(exc))
            return True

    def _repasse_pedido(self) -> bool:
        return self._jogo_agora() and self._alguem_le()

    def _fonte_que_serve(self, path: str) -> FonteDoLote | None:
        if self._repasse_pedido():
            return None
        fonte = fonte_do_lote(path)
        if fonte is None or not fonte.fresca(time.monotonic()):
            return None
        return fonte

    def _assinar(self, fonte: FonteDoLote) -> None:
        if self._fonte is fonte:
            return
        self._largar_a_fonte()

        def receber(relatos: list[bytes] | None, comecou_em: float) -> None:
            self._receber_o_lote(fonte, relatos, comecou_em)

        with self._entrada:
            self._fonte, self._assinatura = fonte, receber
        fonte.assinar(receber)

    def _largar_a_fonte(self) -> None:
        with self._entrada:
            fonte, self._fonte = self._fonte, None
            assinatura, self._assinatura = self._assinatura, None
        if fonte is not None and assinatura is not None:
            fonte.largar(assinatura)

    def _receber_o_lote(
        self, fonte: FonteDoLote, relatos: list[bytes] | None, comecou_em: float
    ) -> None:
        if relatos is None:
            self._wake()
            return
        agora = self._time_fn()
        with self._entrada:
            if self._fonte is not fonte:
                return
            for data in relatos:
                if data:
                    self._processar(data, agora, movimento=False, origem=_DO_LOTE)
            if not relatos:
                self._conferir_o_mudo(agora)
            elif self._repassando:
                self._mover_o_mais_novo(relatos, agora)
            self._lote_alcancou = comecou_em
        if not self._no_lote:
            self._wake()
        elif self._repasse_pedido():
            self._pedir_o_fd = True
            self._wake()

    def _seguir_pelo_lote(self, path: str, fonte: FonteDoLote) -> None:
        self._assinar(fonte)
        self._uniq_aberto = uniq_do_hidraw(path)
        with self._entrada:
            self._seguir_o_jogo()
        self._no_lote = True
        logger.info(
            "motion_reader_no_lote", path=path, player=getattr(self._vpad, "player", "?")
        )
        try:
            while not self._stop_flag.is_set() and not self._reopen_flag.is_set():
                if self._pedir_o_fd or self._repasse_pedido():
                    return
                self._entregar_a_parte(path)
                if not fonte.viva or self._fonte is not fonte:
                    logger.info("motion_reader_lote_caiu", path=path)
                    self._largar_a_fonte()
                    return
                parado = time.monotonic() - fonte.volta_em
                if parado >= LIMITE_DO_LOTE_S:
                    self._quedas_do_lote += 1
                    logger.warning(
                        "motion_reader_lote_parou",
                        path=path,
                        player=getattr(self._vpad, "player", "?"),
                        parado_s=round(parado, 3),
                        detalhe="o fio do controle parou; o leitor volta ao próprio descritor",
                    )
                    self._largar_a_fonte()
                    return
                try:
                    pronto = prontos_ou_acordado(self._wake_r, -1, LIMITE_DO_LOTE_S - parado)
                except (OSError, ValueError):
                    self._stop_flag.wait(LIMITE_DO_LOTE_S - parado)
                    continue
                if pronto:
                    self._drain_wake()
        finally:
            self._no_lote = False

    def _alcancar_o_lote(self, fd: int, aberto_em: float) -> None:
        fonte = self._fonte
        if fonte is None:
            return
        fonte.acordar()
        prazo = aberto_em + PRAZO_DA_VIRADA_S
        pendentes: list[tuple[bytes, float]] = []
        while not self._stop_flag.is_set() and fonte.viva and self._fonte is fonte:
            if self._lote_alcancou >= aberto_em:
                break
            falta = prazo - time.monotonic()
            if falta <= 0:
                logger.info("motion_reader_virada_sem_o_lote", path=fonte.caminho)
                break
            try:
                pronto = prontos_ou_acordado(fd, self._wake_r, falta)
            except (OSError, ValueError):
                break
            if self._wake_r in pronto:
                self._drain_wake()
            if fd not in pronto:
                continue
            try:
                data = os.read(fd, _READ_LEN)
            except OSError:
                break
            if not data:
                break
            agora = self._time_fn()
            pendentes.append((data, agora))
            with self._entrada:
                self._so_o_movimento(data, agora)
        self._largar_a_fonte()
        with self._entrada:
            for data, agora in pendentes:
                self._processar(data, agora, movimento=False, origem=_DO_FD)

    def _mudar_para_o_lote(self, fd: int, fonte: FonteDoLote) -> str:
        self._assinar(fonte)
        while True:
            try:
                pronto = prontos_ou_acordado(fd, -1, 0)
            except (OSError, ValueError):
                break
            if not pronto:
                break
            try:
                data = os.read(fd, _READ_LEN)
            except OSError:
                break
            if not data:
                break
            with self._entrada:
                self._processar(data, self._time_fn(), origem=_DO_FD)
        return _DO_LOTE

    def _resolve_path(self) -> str | None:
        try:
            path = self._path_provider()
        except Exception as exc:
            logger.debug("motion_reader_provider_failed", err=str(exc))
            return None
        return path if isinstance(path, str) and path else None

    def _read_until_lost(
        self, fd: int, silencio_max: float = _SILENCE_REOPEN_BT_S, path: str | None = None
    ) -> str | None:
        silencio = 0.0
        self._contador_anterior = None
        self._ilegiveis_no_meio = 0
        self._valido_em = self._time_fn()
        while not self._stop_flag.is_set():
            if self._reopen_flag.is_set():
                self._reopen_flag.clear()
                return None
            espera = self._espera_ate_o_mudo()
            try:
                pronto = prontos_ou_acordado(fd, self._wake_r, espera)
            except (OSError, ValueError):
                return None
            if self._wake_r in pronto:
                self._drain_wake()
                if self._stop_flag.is_set():
                    return None
                if self._reopen_flag.is_set():
                    self._reopen_flag.clear()
                    return None
                continue
            if not pronto:
                silencio += espera
                with self._entrada:
                    self._conferir_o_mudo(self._time_fn())
                fonte = self._fonte_sem_o_repasse(path)
                if fonte is not None:
                    return self._mudar_para_o_lote(fd, fonte)
                if silencio >= silencio_max:
                    logger.info(
                        "motion_reader_silencio_reabrindo", limite_s=silencio_max
                    )
                    return None
                continue
            silencio = 0.0
            try:
                data = os.read(fd, _READ_LEN)
            except OSError:
                return None
            if not data:
                return None
            with self._entrada:
                self._processar(data, self._time_fn())
            if path is not None:
                self._entregar_a_parte(path)
            fonte = self._fonte_sem_o_repasse(path)
            if fonte is not None:
                return self._mudar_para_o_lote(fd, fonte)
        return None

    def _fonte_sem_o_repasse(self, path: str | None) -> FonteDoLote | None:
        if path is None or self._repassando is not False:
            return None
        return self._fonte_que_serve(path)

    def _novo(self, data: bytes, base: int, origem: str) -> bool:
        contador = _contador_com_base(data, base)
        if not contador:
            return True
        ultimo = self._ultimo_contador
        if origem != self._origem and ultimo is not None:
            passo = (contador - ultimo) & 0xFFFFFFFF
            if not 0 < passo < 0x80000000:
                return False
        self._ultimo_contador, self._origem = contador, origem
        return True

    def _mover_o_mais_novo(self, relatos: list[bytes], agora: float) -> None:
        for data in reversed(relatos):
            base = _struct_base(data) if data else None
            if base is None:
                continue
            if _contador_com_base(data, base):
                self._so_o_movimento(data, agora)
            return

    def _so_o_movimento(self, data: bytes, agora: float) -> None:
        base = _struct_base(data)
        if base is None or not self._repassando:
            return
        if not callable(getattr(self._vpad, "forward_motion", None)):
            return
        contador = _contador_com_base(data, base)
        if contador:
            ultimo = self._movido_ate
            if ultimo is not None and not 0 < (contador - ultimo) & 0xFFFFFFFF < 0x80000000:
                return
            self._movido_ate = contador
        window = _janela_com_base(data, base)
        if window is None:
            return
        self._acompanhar_a_sessao_de_jogo()
        self._lidos += 1
        self._maybe_emit(window, agora)

    def _processar(
        self, data: bytes, agora: float, *, movimento: bool = True, origem: str = _DO_FD
    ) -> None:
        self._reports_seen += 1
        base = _struct_base(data)
        if base is None:
            if data[0] == INPUT_REPORT_BT:
                self._bt_drops += 1
                self._ilegiveis_no_meio += 1
                de_audio = len(data) == INPUT_REPORT_BT_SIZE and bool(
                    data[1] & INPUT_FLAG_AUDIO
                )
                if not de_audio:
                    self._reports_estragados += 1
            self._conferir_o_mudo(agora)
            return
        self._voltar_do_mudo(agora)
        self._valido_em = agora
        repassa = self._seguir_o_jogo() if movimento else False
        novo = self._novo(data, base, origem)
        if novo:
            self._observe_contador(data, base)
            self._observe_touchpad_click(data, base)
            self._observe_mic_button(data, base)
            self._observe_jack(data, base)
            self._observe_battery(data, base)
            self._observe_gatilho(data, base)
        else:
            self._repetidos_na_virada += 1
        if not novo or not repassa or not callable(getattr(self._vpad, "forward_motion", None)):
            return
        window = _janela_com_base(data, base)
        if window is None:
            return
        self._acompanhar_a_sessao_de_jogo()
        self._lidos += 1
        self._maybe_emit(window)

    def _seguir_o_jogo(self) -> bool:
        jogo = self._repasse_pedido()
        if jogo == self._repassando:
            return jogo
        self._repassando = jogo
        self._last_window = None
        self._last_carimbo = None
        self._reset_touchpad_click()
        self._reset_mic_button()
        self._reset_jack()
        self._reset_battery()
        if not jogo:
            self._fechar_a_sessao_de_jogo(motivo="ninguem_le")
        with contextlib.suppress(Exception):
            self._vpad.set_motion_streaming(jogo)
        logger.info(
            "motion_reader_repasse",
            player=getattr(self._vpad, "player", "?"),
            repassa=jogo,
            jogo_aberto=self._jogo_agora(),
            lido=self._alguem_le(),
        )
        return jogo

    _entregar_em: float = 0.0

    def _entregar_a_parte(self, caminho: str) -> None:
        agora = self._time_fn()
        ligar = getattr(self._vpad, "ligar_a_entrega", None)
        if agora < self._entregar_em or ligar is None:
            return
        self._entregar_em = agora + ENTREGA_DE_NOVO_S
        if self._mudo or not self._jogo_agora():
            self._recolher_a_entrega()
        elif not self._vpad.entrega_viva(caminho):
            ligar(caminho, self._opener)
        else:
            self._vpad.conferir_a_entrega(
                self._valido_em is not None and agora - self._valido_em < ENTREGA_DE_NOVO_S / 2)

    def _recolher_a_entrega(self) -> None:
        with contextlib.suppress(Exception):
            self._vpad.recolher_a_entrega()

    def _largar_o_repasse(self) -> None:
        self._recolher_a_entrega()
        self._repassando = None
        with contextlib.suppress(Exception):
            self._vpad.set_motion_streaming(False)

    def _espera_ate_o_mudo(self) -> float:
        if self._mudo or self._valido_em is None:
            return _SELECT_TIMEOUT_S
        falta = self._valido_em + REPOUSO_DO_MUDO_S - self._time_fn()
        return min(_SELECT_TIMEOUT_S, max(_ESPERA_MINIMA_S, falta))

    def _conferir_o_mudo(self, agora: float) -> None:
        if self._mudo or self._valido_em is None:
            return
        silencio = agora - self._valido_em
        if silencio < REPOUSO_DO_MUDO_S:
            return
        self._mudo = True
        self._mudos += 1
        self._mudo_desde = self._valido_em
        self._last_window = None
        self._last_carimbo = None
        self._touchpad_click = None
        self._mic_button = None
        logger.info(
            "motion_reader_peca_muda",
            player=getattr(self._vpad, "player", "?"),
            silencio_s=round(silencio, 3),
        )
        soltar = getattr(self._vpad, "soltar_por_mudo", None)
        if not callable(soltar):
            return
        try:
            soltar()
        except Exception as exc:
            logger.warning("motion_reader_repouso_falhou", err=str(exc))

    def _voltar_do_mudo(self, agora: float, motivo: str = "report_valido") -> None:
        if not self._mudo:
            return
        self._mudo = False
        logger.info(
            "motion_reader_peca_voltou",
            player=getattr(self._vpad, "player", "?"),
            segundos=round(agora - self._mudo_desde, 3),
            motivo=motivo,
        )
        voltar = getattr(self._vpad, "voltar_do_mudo", None)
        if not callable(voltar):
            return
        try:
            voltar()
        except Exception as exc:
            logger.warning("motion_reader_volta_falhou", err=str(exc))


    def _observe_contador(self, report: bytes, base: int) -> None:
        inicio = base + CONTADOR_DE_REPORT_OFFSET
        if len(report) < inicio + 4:
            return
        valor = int.from_bytes(report[inicio : inicio + 4], "little")
        anterior, self._contador_anterior = self._contador_anterior, valor
        ilegiveis, self._ilegiveis_no_meio = self._ilegiveis_no_meio, 0
        if anterior is None:
            return
        passo = (valor - anterior) & 0xFFFFFFFF
        if passo >= 0x80000000:
            return
        self._reports_perdidos += max(0, passo - 1 - ilegiveis)

    def _observe_touchpad_click(self, report: bytes, base: int | None = None) -> None:
        pressed = (
            _clique_com_base(report, base)
            if base is not None
            else extract_touchpad_click(report)
        )
        if REGISTRO.destino_do_toque(self._uniq_aberto) != DESTINO_JOGO:
            pressed = False if self._touchpad_click else None
        if pressed is None or pressed == self._touchpad_click:
            return
        forward = getattr(self._vpad, "forward_touchpad_click", None)
        if forward is None:
            return
        self._touchpad_click = pressed
        try:
            forward(pressed)
            if pressed:
                self._touchpad_clicks += 1
        except Exception as exc:
            logger.warning("motion_reader_touchpad_click_failed", err=str(exc))

    def _reset_touchpad_click(self) -> None:
        self._touchpad_click = None


    def _observe_mic_button(self, report: bytes, base: int | None = None) -> None:
        if base is None:
            base = _struct_base(report)
            if base is None:
                return
        pressed = _botao_do_mic_com_base(report, base)
        if pressed is None or pressed == self._mic_button:
            return
        forward = getattr(self._vpad, "forward_mic_button", None)
        if forward is None:
            return
        self._mic_button = pressed
        try:
            forward(pressed)
            if pressed:
                self._mic_button_forwards += 1
        except Exception as exc:
            logger.warning("motion_reader_mic_button_failed", err=str(exc))

    def _reset_mic_button(self) -> None:
        self._mic_button = None


    def _observe_jack(self, report: bytes, base: int | None = None) -> None:
        status = (
            _jack_com_base(report, base)
            if base is not None
            else extract_jack_status(report)
        )
        if status is None or status == self._jack_status:
            return
        forward = getattr(self._vpad, "forward_jack", None)
        if forward is None:
            return
        self._jack_status = status
        try:
            forward(status)
            self._jack_forwards += 1
        except Exception as exc:
            logger.warning("motion_reader_jack_failed", err=str(exc))

    def _reset_jack(self) -> None:
        self._jack_status = None


    def _observe_battery(self, report: bytes, base: int | None = None) -> None:
        status = (
            _bateria_com_base(report, base)
            if base is not None
            else extract_battery_status(report)
        )
        if status is None or status == self._battery_status:
            return
        forward = getattr(self._vpad, "forward_battery", None)
        if forward is None:
            return
        self._battery_status = status
        percentual, carregando = decodificar_bateria(status)
        try:
            forward(percentual, charging=carregando, from_reader=True)
            self._battery_forwards += 1
        except Exception as exc:
            logger.warning("motion_reader_battery_failed", err=str(exc))

    def _reset_battery(self) -> None:
        self._battery_status = None


    def _observe_gatilho(self, report: bytes, base: int | None = None) -> None:
        atual = (
            _estado_do_gatilho_com_base(report, base)
            if base is not None
            else extract_estado_do_gatilho(report)
        )
        if atual is None or atual == self._gatilho:
            return
        antes = self._gatilho
        agora = self._time_fn()
        self._gatilho = atual
        self._gatilho_desde = agora
        if antes is None:
            return
        for lado, ant, novo in (("L2", antes[0], atual[0]), ("R2", antes[1], atual[1])):
            if ant == novo:
                continue
            if novo == TRIGGER_ESTADO_DISPAROU:
                self._disparos[lado] += 1
                self._disparou_em[lado] = agora
            ouvinte = self._gatilho_ouvinte
            if ouvinte is None:
                continue
            try:
                ouvinte(lado, ant, novo, agora)
            except Exception as exc:
                logger.warning("motion_reader_gatilho_failed", err=str(exc))

    def _reset_gatilho(self) -> None:
        self._gatilho = None
        self._gatilho_desde = float("-inf")

    def _maybe_emit(self, window: bytes, now: float | None = None) -> None:
        carimbo = window[_CARIMBO_NA_JANELA]
        if window == self._last_window or (
            carimbo == self._last_carimbo and any(carimbo)
        ):
            self._duplicados += 1
            return
        self._emit(window, self._time_fn() if now is None else now)

    def _emit(self, window: bytes, now: float) -> None:
        intervalo = now - self._last_emit_at
        if 0.0 < intervalo < _HZ_STALE_S:
            inst = 1.0 / intervalo
            self._emit_hz_ema = (
                inst
                if self._emit_hz_ema <= 0.0
                else _HZ_EMA_ALPHA * inst + (1.0 - _HZ_EMA_ALPHA) * self._emit_hz_ema
            )
        elif intervalo >= _HZ_STALE_S:
            self._emit_hz_ema = 0.0
        self._last_emit_at = now
        self._last_window = window
        self._last_carimbo = window[_CARIMBO_NA_JANELA]
        try:
            self._vpad.forward_motion(
                janela_que_sai(self._uniq_aberto, window),
                direta=a_janela_sai_inteira(self._uniq_aberto))
            self._windows_emitted += 1
        except Exception as exc:
            logger.warning("motion_reader_forward_failed", err=str(exc))

    def _acompanhar_a_sessao_de_jogo(self) -> None:
        aberto = getattr(self._vpad, "game_open", False) is True
        if aberto and self._sessao_de_jogo is None:
            self._sessao_de_jogo = self.amostras
        elif not aberto:
            self._fechar_a_sessao_de_jogo(motivo="jogo_largou")

    def _fechar_a_sessao_de_jogo(self, *, motivo: str) -> None:
        inicio, self._sessao_de_jogo = self._sessao_de_jogo, None
        if inicio is None:
            return
        agora = self.amostras
        logger.info(
            "motion_reader_amostras_da_sessao",
            player=getattr(self._vpad, "player", "?"),
            motivo=motivo,
            **{nome: agora[nome] - inicio[nome] for nome in agora},
        )

__all__ = [
    "BATTERY_STATUS_OFFSET",
    "BUTTONS2_OFFSET",
    "HZ_DO_CABO",
    "INPUT_REPORT_BT",
    "INPUT_REPORT_BT_SIZE",
    "INPUT_REPORT_USB",
    "JACK_STATUS_OFFSET",
    "LIMITE_DO_LOTE_S",
    "MIC_BUTTON_BIT",
    "MOTION_WINDOW_LEN",
    "MOTION_WINDOW_OFFSET",
    "PRAZO_DA_VIRADA_S",
    "REPOUSO_DO_MUDO_S",
    "TOUCHPAD_CLICK_BIT",
    "TRIGGER_ESTADO_DISPAROU",
    "TRIGGER_L2_STATUS_OFFSET",
    "TRIGGER_R2_STATUS_OFFSET",
    "TRIGGER_STATE_SHIFT",
    "FonteDoLote",
    "PhysicalReportReader",
    "a_peca_calou",
    "acordar_quem_recua",
    "avisar_que_o_jogo_mudou",
    "decodificar_bateria",
    "extract_battery_status",
    "extract_estado_do_gatilho",
    "extract_estado_do_mic",
    "extract_jack_status",
    "extract_touchpad_click",
    "fonte_do_lote",
    "soltar_o_pad_da_peca_muda",
    "uniq_do_hidraw",
]
