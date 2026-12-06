"""Backend real sobre `pydualsense`: adapta o HID do DualSense à `IController` (ADR-001).

Thin adapter, sem lógica de negócio. FEAT-DSX-MULTI-CONTROLLER-01: N controles abertos por `path`
hidraw (`_PinnedPyDualSense`); a saída vai a todos (fan-out) com o perfil guardado POR CONTROLE
(PERFIL-01/4P-01), e a entrada/emulação fica só no primário.
"""
from __future__ import annotations

import contextlib
import errno
import fcntl
import itertools
import os
import select
import sys
import threading
import time
from concurrent.futures import Future
from dataclasses import dataclass, field, replace
from functools import partial
from typing import TYPE_CHECKING, Any

from pydualsense import pydualsense
from pydualsense.enums import ConnectionType
from pydualsense.pydualsense import DSAudio, DSBattery, DSLight, DSState, DSTrigger

from hefesto_dualsense4unix.core import ds_output_report as rep
from hefesto_dualsense4unix.core.controller import (
    ControllerState,
    IController,
    OutputSpec,
    ResultadoDeSaida,
    Side,
    Transport,
    TriggerEffect,
)
from hefesto_dualsense4unix.core.ds_output_report import BT_REPORT_ID, BT_REPORT_LEN, USB_REPORT_LEN
from hefesto_dualsense4unix.core.evdev_reader import (
    BOTOES_DO_EDGE,
    DUALSENSE_PIDS,
    DUALSENSE_VENDOR,
    EvdevReader,
)
from hefesto_dualsense4unix.core.formas_do_endereco import mascarar
from hefesto_dualsense4unix.core.led_control import (
    DA_MAO,
    DA_PALETA,
    DO_BROADCAST,
    DO_GLOBAL,
    LEGADO,
    LedSettings,
    PecaDaMesa,
    cores_sem_colisao,
    degrau_do_brilho_das_luzes,
    reescalar,
)
from hefesto_dualsense4unix.core.numeros_da_sony import (
    HID_PHYS_DO_PAD,
    PID_DUALSENSE_EDGE,
    PREFIXO_DO_UNIQ_DO_PAD,
)
from hefesto_dualsense4unix.core.physical_report_reader import (
    CALIBRATION_FEATURE_ID,
    CALIBRATION_FEATURE_SIZE,
    FIRMWARE_FEATURE_ID,
    FIRMWARE_FEATURE_SIZE,
)
from hefesto_dualsense4unix.core.relogio_da_conexao import ABERTO, RELOGIO, TENTATIVA_FALHOU
from hefesto_dualsense4unix.core.ritmo_do_fio import PISO_DA_VOLTA_S
from hefesto_dualsense4unix.core.speaker_scale import volume_do_percentual
from hefesto_dualsense4unix.core.trigger_effects import (
    TAMANHO_DO_BLOCO_DO_GATILHO,
    bloco_do_gatilho,
)
from hefesto_dualsense4unix.integrations import usb_pai

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence

from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.numero_do_ambiente import numero_do_ambiente

logger = get_logger(__name__)
_SEQUENCIA_DO_LED = itertools.count()
DUALSENSE_EDGE_PID = PID_DUALSENSE_EDGE

KERNEL_DEFAULT_BLUE: tuple[int, int, int] = (0, 0, 128)

AVISO_PISCADAS = 3
AVISO_ACESO_S = 0.15
AVISO_APAGADO_S = 0.12
AVISO_APAGADO: tuple[int, int, int] = (0, 0, 0)

GAME_TRIGGER_BLOCK_LEN = TAMANHO_DO_BLOCO_DO_GATILHO

DEFEND_DISPLAY_MIN_INTERVAL_S = 30.0

_CALIBRATION_FEATURE_ID = CALIBRATION_FEATURE_ID
_CALIBRATION_FEATURE_SIZE = CALIBRATION_FEATURE_SIZE

_FIRMWARE_FEATURE_ID = FIRMWARE_FEATURE_ID
_FIRMWARE_FEATURE_SIZE = FIRMWARE_FEATURE_SIZE
_FIRMWARE_UPDATE_VERSION_OFFSET = 44

LIMITE_DA_VIBRACAO_V2 = 0x0224


def _acordar_a_volta_de(handle: Any) -> None:
    """Acorda a volta do handle depois de mudar um objeto por dentro (gatilho, luz); dublê sem a API
    fica como estava.

    A-VIBRACAO-DO-JOGO-NAO-ESPERA-O-SONO-DA-VOLTA-01.
    """
    acordar = getattr(handle, "acordar_a_volta", None)
    if callable(acordar):
        acordar()


@dataclass
class _PedidoDeLuz:
    """Um pedido de escrita de luz na fila de UM controle; junta com o vizinho do mesmo tipo."""

    tipo: str
    dados: dict[str, Any]
    executar: Callable[[dict[str, Any]], Any]
    futuros: list[Future[Any]] = field(default_factory=list)


class _EscritorDaLuz:
    """O fio que escreve a luz de UM controle, fora do fio de quem pinta.

    Quem pinta deixa o pedido e volta; o sysfs do LED, a leitura do brilho e o report direto do
    rádio correm aqui. O pedido novo se junta ao último da fila quando é do mesmo tipo (o mais novo
    vence, campo a campo); entre tipos a ordem é a da chegada. Quem precisa do resultado deixa um
    `Future` no pedido e o recebe quando a escrita sai; quem chama do laço asyncio nunca usa
    :meth:`agora`, que escoa a fila e escreve no fio de quem chama. O handle sem escritor (dublê,
    CLI) escreve na hora. A-LUZ-DO-CONTROLE-SE-ESCREVE-FORA-DO-FIO-DO-LACO-01 e
    O-PEDIDO-DE-LUZ-DO-UDP-E-DA-EXTENSAO-NAO-ESCREVE-NO-FIO-DO-LACO-01.
    """

    def __init__(self, nome: str) -> None:
        self._nome = nome
        self._trava = threading.RLock()
        self._fila_trava = threading.Condition()
        self._fila: list[_PedidoDeLuz] = []
        self._acorda = threading.Event()
        self._fechado = False
        self._rodando = False
        self._fio: threading.Thread | None = None

    def pedir(
        self,
        tipo: str,
        dados: dict[str, Any],
        executar: Callable[[dict[str, Any]], Any],
        juntar: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]],
        futuro: Future[Any] | None = None,
    ) -> None:
        """Deixa o pedido na fila e acorda o fio; junta ao último se ele é do mesmo tipo.

        ``futuro`` recebe o que ``executar`` devolver (ou a exceção dele) quando o pedido sai; no
        pedido juntado, recebe o da escrita juntada. O escritor fechado o resolve com ``None``.
        """
        with self._fila_trava:
            if self._fechado:
                if futuro is not None:
                    futuro.set_result(None)
                return
            if self._fila and self._fila[-1].tipo == tipo:
                ultimo = self._fila[-1]
                ultimo.dados = juntar(ultimo.dados, dados)
                if futuro is not None:
                    ultimo.futuros.append(futuro)
            else:
                self._fila.append(
                    _PedidoDeLuz(tipo, dados, executar, [futuro] if futuro is not None else [])
                )
            if self._fio is None or not self._fio.is_alive():
                self._fio = threading.Thread(target=self._girar, daemon=True, name=self._nome)
                self._fio.start()
        self._acorda.set()

    def agora(self, escrever: Callable[[], Any]) -> Any:
        """Escoa a fila na ordem e roda `escrever` no fio de quem chama, sob a mesma trava."""
        with self._trava:
            while self._tirar_o_proximo() is not None:
                pass
            return escrever()

    def fechar(self) -> None:
        """O handle fechou: a fila se perde e o fio sai na próxima passada."""
        with self._fila_trava:
            self._fechado = True
            perdidos = [f for pedido in self._fila for f in pedido.futuros]
            self._fila.clear()
        for futuro in perdidos:
            futuro.set_result(None)
        self._acorda.set()

    def ocioso(self) -> bool:
        """Fila vazia e nada em escrita."""
        with self._fila_trava:
            return not self._fila and not self._rodando

    def esperar(self, prazo: float) -> bool:
        """Espera a fila esvaziar até `prazo` segundos; devolve se esvaziou."""
        with self._fila_trava:
            return self._fila_trava.wait_for(lambda: not self._fila and not self._rodando, prazo)

    def _tirar_o_proximo(self) -> bool | None:
        """Tira o pedido mais velho e o roda, sob a trava; `None` sem pedido."""
        with self._fila_trava:
            if self._fechado or not self._fila:
                return None
            pedido = self._fila.pop(0)
            self._rodando = True
        try:
            resultado = pedido.executar(pedido.dados)
        except Exception as exc:
            logger.warning("luz_do_controle_falhou", tipo=pedido.tipo, err=str(exc))
            for futuro in pedido.futuros:
                futuro.set_exception(exc)
        else:
            for futuro in pedido.futuros:
                futuro.set_result(resultado)
        finally:
            with self._fila_trava:
                self._rodando = False
                self._fila_trava.notify_all()
        return True

    def _girar(self) -> None:
        while True:
            self._acorda.wait()
            self._acorda.clear()
            if self._fechado:
                return
            with self._trava:
                while self._tirar_o_proximo() is not None:
                    pass


def _escritor_da_luz_de(handle: Any) -> _EscritorDaLuz | None:
    """O escritor da luz do handle, ou None (dublê e CLI escrevem na hora)."""
    escritor = getattr(handle, "_escritor_da_luz", None)
    return escritor if isinstance(escritor, _EscritorDaLuz) else None


def _na_vez_da_luz(handle: Any, escrever: Callable[[], Any]) -> Any:
    """Roda `escrever` na ordem do escritor do handle (escoa o que está na fila antes); sem
    escritor, direto."""
    escritor = _escritor_da_luz_de(handle)
    return escrever() if escritor is None else escritor.agora(escrever)


def _futuro_pronto(valor: Any) -> Future[Any]:
    """Um `Future` já resolvido com `valor` (o handle sem escritor escreve na hora)."""
    futuro: Future[Any] = Future()
    futuro.set_result(valor)
    return futuro


def _quando_sair(origem: Future[Any], montar: Callable[[Any], Any]) -> Future[Any]:
    """O `Future` de `montar(resultado de origem)`; exceção de `origem` vira `montar(False)`."""
    destino: Future[Any] = Future()

    def _pronto(feito: Future[Any]) -> None:
        try:
            valor = feito.result()
        except Exception:
            valor = False
        try:
            destino.set_result(montar(valor))
        except Exception as exc:
            destino.set_exception(exc)

    origem.add_done_callback(_pronto)
    return destino


def _rodar_o_quadro(dados: dict[str, Any]) -> bool:
    """A passada do escritor da luz para um quadro de luz; devolve se deu certo."""
    return _escrever_a_luz_do_quadro(
        dados["backend"], dados["handle"], dados["node"], dados["luz"], dados["what"]
    )


def _escrever_a_luz_do_quadro(
    backend: Any, handle: Any, node: Any, out: _DesiredOutput, what: str
) -> bool:
    """A luz de `out` num handle: o nó do kernel, o número, o brilho e o report do rádio."""
    from pydualsense.enums import PlayerID

    try:
        if out.led is not None and not (
            node is not None and _a_cor_saiu(handle, out.led, node.set_rgb(*out.led), False)
        ):
            handle.light.setColorI(*out.led)
        if (
            out.player_leds is not None
            and backend._pode_escrever_player_leds()
            and not (node is not None and node.set_players(out.player_leds))
        ):
            mask = sum(1 << i for i, b in enumerate(out.player_leds) if b)
            handle.light.playerNumber = PlayerID(mask)
        pode_player = backend._pode_escrever_player_leds()
        brilho = out.player_led_brightness if pode_player else None
        backend._levar_o_brilho_das_luzes(
            None, handle, brilho, what=what, o_radio_ja_leva=True
        )
        backend._pintar_por_hidraw_bt(
            None,
            handle,
            rgb=out.led,
            players=out.player_leds if pode_player else None,
            what=what,
            brilho_das_luzes=brilho,
        )
    except Exception as exc:
        logger.warning("reapply_perfil_no_hotplug_falhou", op=what, err=str(exc))
        return False
    finally:
        _acordar_a_volta_de(handle)
    return True


def _led_de_um(
    backend: Any,
    key: str,
    handle: Any,
    node: Any,
    sysfs_op: Callable[[Any], bool],
    pydual_op: Callable[[pydualsense], None],
    what: str,
    rgb: tuple[int, int, int] | None,
    players: tuple[bool, bool, bool, bool, bool] | None,
) -> None:
    """O LED de UM controle pela rota do kernel, com o report do rádio e o fluxo da lib."""
    escreveu_sysfs = False
    if node is not None:
        try:
            escreveu_sysfs = _a_cor_saiu(handle, rgb, bool(sysfs_op(node)), False)
        except Exception as exc:
            logger.debug("sysfs_led_falhou_fallback_pydual", op=what, key=key, err=str(exc))
    backend._pintar_por_hidraw_bt(key, handle, rgb=rgb, players=players, what=what)
    if escreveu_sysfs:
        return
    try:
        pydual_op(handle)
    except Exception as exc:
        logger.warning("output_handle_failed", op=what, key=key, err=str(exc))
    _acordar_a_volta_de(handle)


def _rodar_o_led(dados: dict[str, Any]) -> None:
    """A passada do escritor da luz para o LED de UM controle: cada pedido que esperava."""
    for pedido in dados["pedidos"].values():
        _led_de_um(
            pedido["backend"], pedido["key"], pedido["handle"], pedido["node"],
            pedido["sysfs_op"], pedido["pydual_op"], pedido["what"], pedido["rgb"],
            pedido["players"],
        )


def _juntar_os_leds(velho: dict[str, Any], novo: dict[str, Any]) -> dict[str, Any]:
    """Dois pedidos de LED do mesmo controle viram um: a cor e o número têm um lugar cada, e o
    pedido novo de cada um vence o velho (a fila não cresce com cor e número alternados)."""
    return {"pedidos": {**velho["pedidos"], **novo["pedidos"]}}


def _led_pela_fila(
    backend: Any,
    key: str,
    handle: Any,
    node: Any,
    sysfs_op: Callable[[Any], bool],
    pydual_op: Callable[[pydualsense], None],
    what: str,
    rgb: tuple[int, int, int] | None,
    players: tuple[bool, bool, bool, bool, bool] | None,
    *,
    juntar: bool = True,
) -> None:
    """O LED de UM controle na fila do escritor da luz dele: o pedido volta antes da escrita, e o
    pedido novo de cor (ou de número) vence o que espera do mesmo tipo. Sem escritor (dublê, CLI),
    escreve na hora. ``juntar=False`` guarda cada pedido (o aviso de modo pisca aceso e apagado).
    O-LED-DE-TODOS-DO-BACKEND-PEDE-PELA-FILA-DO-CONTROLE-01."""
    escritor = _escritor_da_luz_de(handle)
    if escritor is None:
        _led_de_um(backend, key, handle, node, sysfs_op, pydual_op, what, rgb, players)
        return
    tipo = "led"
    tipo_do_pedido = "".join(
        ("cor" if rgb is not None else "", "numero" if players is not None else ""))
    if not juntar:
        tipo += f":{next(_SEQUENCIA_DO_LED)}"
    escritor.pedir(
        tipo,
        {"pedidos": {tipo_do_pedido or what: {
            "backend": backend, "key": key, "handle": handle, "node": node,
            "sysfs_op": sysfs_op, "pydual_op": pydual_op, "what": what, "rgb": rgb,
            "players": players,
        }}},
        _rodar_o_led,
        _juntar_os_leds,
    )


def _barra_e_numero_na_vez(
    backend: Any,
    key: str,
    handle: Any,
    desired: _DesiredOutput,
    *,
    pode_player: bool,
    nome: str,
) -> tuple[bool, tuple[int, int, int], tuple[bool, ...] | None]:
    """O `0x31` mínimo de UM controle na ordem do escritor da luz dele: o que está na fila sai
    antes, e o resultado é do aparelho."""
    resultado: tuple[bool, tuple[int, int, int], tuple[bool, ...] | None] = _na_vez_da_luz(
        handle,
        partial(
            backend._escrever_barra_e_numero_bt,
            key, handle, desired, pode_player=pode_player, nome=nome,
        ),
    )
    return resultado


def _repintar_agora(
    backend: Any,
    key: str,
    handle: Any,
    no: Any,
    desired: _DesiredOutput,
    *,
    pode_player: bool,
    what: str,
    verify: bool,
    forcar: bool,
    apesar_do_mudo: bool,
) -> tuple[bool, tuple[int, int, int] | None, tuple[bool, ...] | None]:
    """O corpo da repintura resolvida de UM controle, no fio de quem o roda."""
    return PyDualSenseController._repintar_a_luz_de_um_agora(
        backend, key, handle, no, desired, pode_player=pode_player, what=what,
        verify=verify, forcar=forcar, apesar_do_mudo=apesar_do_mudo,
    )


def _rodar_a_repintura(
    dados: dict[str, Any],
) -> tuple[bool, tuple[int, int, int] | None, tuple[bool, ...] | None]:
    """A passada do escritor da luz para uma repintura resolvida."""
    return _repintar_agora(
        dados["backend"], dados["key"], dados["handle"], dados["no"], dados["desired"],
        pode_player=dados["pode_player"], what=dados["what"], verify=dados["verify"],
        forcar=dados["forcar"], apesar_do_mudo=dados["apesar_do_mudo"],
    )


def _juntar_os_quadros(velho: dict[str, Any], novo: dict[str, Any]) -> dict[str, Any]:
    """Dois quadros de luz do mesmo controle viram um: o campo que o novo traz vence."""
    antigo: _DesiredOutput = velho["luz"]
    recente: _DesiredOutput = novo["luz"]
    campos = {
        nome: getattr(recente, nome)
        for nome in ("led", "player_leds", "player_led_brightness")
        if getattr(recente, nome) is not None
    }
    return {**novo, "luz": replace(antigo, **campos)}


def _juntar_as_repinturas(velho: dict[str, Any], novo: dict[str, Any]) -> dict[str, Any]:
    """Duas repinturas resolvidas do mesmo controle viram uma: a nova, sem perder o `forcar`, o
    `verify` nem o `apesar_do_mudo` que a velha pedia."""
    return {
        **novo,
        "forcar": bool(velho["forcar"] or novo["forcar"]),
        "verify": bool(velho["verify"] or novo["verify"]),
        "apesar_do_mudo": bool(velho["apesar_do_mudo"] or novo["apesar_do_mudo"]),
    }


def versao_do_firmware(feature: bytes | None) -> int | None:
    """O `update_version` (u16 LE no byte 44) da feature 0x20, ou None se não cabe."""
    if feature is None or len(feature) < _FIRMWARE_UPDATE_VERSION_OFFSET + 2:
        return None
    return int.from_bytes(
        feature[_FIRMWARE_UPDATE_VERSION_OFFSET : _FIRMWARE_UPDATE_VERSION_OFFSET + 2],
        "little",
    )


def fala_a_vibracao_v2(versao: int | None, *, edge: bool) -> bool:
    """O controle vibra no modo v2? O Edge sempre; o DualSense comum, pelo firmware lido (sem
    leitura, v1)."""
    if edge:
        return True
    return versao is not None and versao >= LIMITE_DA_VIBRACAO_V2


def _read_feature_via_hidraw(
    path: str,
    report_id: int,
    size: int,
    opener: Callable[[str], int] | None = None,
) -> bytes:
    """GET_REPORT de feature via HIDIOCGFEATURE num fd efêmero (GYRO-01)."""
    fd = opener(path) if opener is not None else os.open(path, os.O_RDWR)
    try:
        buf = bytearray(size)
        buf[0] = report_id
        request = (3 << 30) | (size << 16) | (ord("H") << 8) | 0x07
        ret = fcntl.ioctl(fd, request, buf, True)
        return bytes(buf[:ret]) if ret > 0 else b""
    finally:
        os.close(fd)


class _QuadroNaoMontadoError(Exception):
    """O ``prepareReport`` não montou o quadro: a volta não escreve nada neste tique."""


class NoDeOutroControleError(OSError):
    """O nó hidraw aberto pelo caminho copiado é de OUTRO controle (o número foi reusado)."""

    def __init__(self, caminho: str) -> None:
        super().__init__(errno.ENXIO, "o nó pertence a outro controle", caminho)


_HIDIOCGRAWUNIQ_TAMANHO = 64


def _uniq_do_no_aberto(fd: int, caminho: str) -> str | None:
    """O endereço do controle dono do nó que o `fd` abriu, ou None (ilegível).

    `HIDIOCGRAWUNIQ` lê do próprio fd, imune a troca de número. Onde o kernel não o conhece
    (ENOTTY/EINVAL), o uevent do hidraw lê o mesmo dado: o kernel segura o número enquanto o fd
    está aberto, e o nó que some deixa o uevent ilegível (None, que recusa).
    """
    pedido = (2 << 30) | (_HIDIOCGRAWUNIQ_TAMANHO << 16) | (ord("H") << 8) | 0x08
    buf = bytearray(_HIDIOCGRAWUNIQ_TAMANHO)
    try:
        fcntl.ioctl(fd, pedido, buf, True)
    except OSError as exc:
        if exc.errno not in (errno.ENOTTY, errno.EINVAL, errno.ENOSYS):
            return None
        return _hidraw_uevent(os.path.basename(caminho)).get("HID_UNIQ") or None
    texto = bytes(buf).split(b"\0", 1)[0].decode("ascii", "replace")
    return texto or None


def _opener_que_confere(
    opener: Callable[[str], int] | None, esperado: str
) -> Callable[[str], int]:
    """O opener que só entrega o fd se o nó aberto for do controle `esperado` (12 hex).

    Quem abre por caminho copiado confere o aparelho DEPOIS do `open` e antes de ler ou escrever:
    a identidade do alvo é o controle, não o `/dev/hidrawN`. Nó de outro controle, ou sem
    endereço legível, fecha o fd e levanta `NoDeOutroControleError`.
    """
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    def _abrir(caminho: str) -> int:
        fd = opener(caminho) if opener is not None else os.open(caminho, os.O_RDWR)
        try:
            achado = _uniq_do_no_aberto(fd, caminho)
            if achado is None or norm_mac(achado) != esperado:
                raise NoDeOutroControleError(caminho)
        except BaseException:
            with contextlib.suppress(OSError):
                os.close(fd)
            raise
        return fd

    return _abrir


_VPAD_PHYS = HID_PHYS_DO_PAD
_VPAD_UNIQ_PREFIX = PREFIXO_DO_UNIQ_DO_PAD


def _hidraw_uevent(node: str) -> dict[str, str]:
    """Pares chave=valor do uevent do device HID pai do hidraw ({} se ilegível)."""
    try:
        with open(
            os.path.join(RAIZ_CLASS_HIDRAW, node, "device", "uevent"),
            encoding="utf-8",
            errors="replace",
        ) as fh:
            raw = fh.read()
    except OSError:
        return {}
    pares: dict[str, str] = {}
    for linha in raw.splitlines():
        chave, sep, valor = linha.partition("=")
        if sep:
            pares[chave] = valor
    return pares


def _is_virtual_hidraw(path: bytes) -> bool:
    """True se o hidraw é do NOSSO vpad uhid, não de controle físico.

    Critério: a identidade do vpad no uevent do pai HID (HID_PHYS `hefesto-vpad` ou HID_UNIQ 02:fe),
    nunca a topologia (SPRINT-UHID-VPAD-01, BLUEZ-UHID-01). Uevent ilegível sob o subtree virtual →
    True: o risco maior é adotar o próprio vpad.
    """
    node = os.path.basename(path.decode("utf-8", "replace"))
    if not node.startswith("hidraw"):
        return False
    try:
        destino = os.path.realpath(os.path.join(RAIZ_CLASS_HIDRAW, node, "device"))
    except OSError:  # pragma: no cover
        return False
    from hefesto_dualsense4unix.integrations import pad_usb

    sob_o_vhci = pad_usb.sob_o_vhci(destino)
    if "/devices/virtual/" not in destino and not sob_o_vhci:
        return False
    uevent = _hidraw_uevent(node)
    if not uevent:
        return not sob_o_vhci
    return pad_usb.e_pad_nosso(
        destino,
        phys=uevent.get("HID_PHYS", ""),
        uniq=uevent.get("HID_UNIQ", ""),
        bus=pad_usb.bus_do_hid_id(uevent.get("HID_ID", "")),
    )

INIT_TIMEOUT_SEC: float = numero_do_ambiente(
    "HEFESTO_DUALSENSE4UNIX_INIT_TIMEOUT_SEC", 5.0, piso=0.0)

TETO_DA_ABERTURA_NA_VOLTA_SEC: float = 1.0
JUNTA_AS_ABERTURAS_SEC: float = 0.1
FOLGA_DA_ABERTURA_SEM_VOLTA_SEC: float = 1.0


@dataclass
class _Abertura:
    """A abertura de um controle em fio próprio: o que a volta colhe quando termina."""

    key: str
    path: bytes
    pronta: threading.Event = field(default_factory=threading.Event)
    handle: Any = None
    erro: Exception | None = None
    abandonada: bool = False
    deixada_em_voo: bool = False


def _o_kernel_ainda_cria(path: bytes | str) -> bool:
    """O `hid-playstation` está no meio da probe deste nó: o endereço ainda não chegou.

    Quem abrir agora abre um controle sem identidade, que a volta seguinte fecharia.
    """
    nome = os.path.basename(os.fsdecode(path))
    aparelho = os.path.join(usb_pai.RAIZ_HIDRAW, nome, "device")
    try:
        driver = os.path.basename(os.readlink(os.path.join(aparelho, "driver")))
        with open(os.path.join(aparelho, "uevent"), encoding="utf-8", errors="replace") as arquivo:
            linhas = arquivo.read().splitlines()
    except OSError:
        return False
    return driver == "playstation" and "HID_UNIQ=" in linhas


def _fechar_ou_dizer(handle: Any) -> None:
    """Fecha o handle; o erro de quem já foi embora fica no diário."""
    try:
        handle.close()
    except Exception as exc:
        logger.debug("handle_nao_fechou", err=str(exc))


def _porta_usb_do_no(path: bytes | str) -> str | None:
    """A porta USB (`3-4.1.3`) de um `/dev/hidrawN`, ou `None` fora do cabo."""
    nome = os.path.basename(os.fsdecode(path))
    if not nome.startswith("hidraw"):
        return None
    pai = usb_pai.dispositivo_usb_pai(os.path.join(usb_pai.RAIZ_HIDRAW, nome, "device"))
    return os.path.basename(pai) or None


REPORT_THREAD_THROTTLE_SEC: float = numero_do_ambiente(
    "HEFESTO_DUALSENSE4UNIX_REPORT_THROTTLE_SEC", 0.008, piso=0.0)

REPORT_THREAD_THROTTLE_MAX_SEC: float = 0.032

PISO_DE_ESCRITA_DO_CABO_SEC: float = PISO_DA_VOLTA_S

COMPRIMENTO_DO_REPORT: dict[ConnectionType, int] = {
    ConnectionType.USB: USB_REPORT_LEN,
    ConnectionType.BT: BT_REPORT_LEN,
}

PRAZO_DA_LEITURA_DO_TRANSPORTE_SEC: float = 2.0

LEITURAS_POR_VOLTA: int = 64

ESPERA_DA_VOLTA_VAZIA_SEM_THROTTLE_SEC: float = 0.001

OUT_REPORT_KEEPALIVE_SEC: float = 0.5

OUT_REPORT_KEEPALIVE_CONFIRMACAO_SEC: float = 2.0

LEITURA_VAZIA_AVISO_SEC: float = 1.0

CLOSE_JOIN_TIMEOUT_SEC = 0.5

PRIMARIO_RESERVA_SEC: float = 30.0


_AUDIO_FLAG0_BITS = (0x10, 0x20, 0x40, 0x80)
_AUDIO_COMMON_OFFSETS = (4, 5, 6, 7)


_AUDIO_TETOS = (
    rep.TETO_HEADPHONE_VOLUME,
    rep.TETO_SPEAKER_VOLUME,
    rep.TETO_MIC_VOLUME,
    0xFF,
)


VOLUME_PADRAO_DO_SOM: int = volume_do_percentual(100)

ROTA_PADRAO_DO_SOM: int = rep.SAIDA_L_FONE_R_ALTO_FALANTE


def byte_do_volume_do_microfone(percentual: Any) -> int:
    """Porcentagem da tela (0-100) -> `common[6]`, o ganho de captura do aparelho (MIC-VOLUME-02).

    Conta LINEAR sobre `rep.TETO_MIC_VOLUME` (a curva do microfone ninguém levantou); 0 % é zero e
    acima de 0 % sai ao menos 1. A régua mora só aqui.
    """
    try:
        p = int(percentual)
    except (TypeError, ValueError):
        p = 0
    p = max(0, min(100, p))
    if p == 0:
        return 0
    return max(1, round(p * rep.TETO_MIC_VOLUME / 100))


def _escrever_led_do_mic(handle: pydualsense, aceso: bool) -> None:
    """Acende/apaga o LED do mudo tomando a posse do byte (AUDIO-OWNER-01); sem a posse o bit de
    autorização não liga."""
    tomar = getattr(handle, "set_microphone_led", None)
    if callable(tomar):
        tomar(bool(aceso))
        return
    handle.audio.setMicrophoneLED(bool(aceso))


def _byte_da_rota(handle: Any, rota: int | None) -> int | None:
    """O `common[7]` com a rota nova, preservando o caminho do microfone (SOM-ROTA-01).

    `None` devolve `None` (não tomar a posse do byte); com rota, a base é o valor vigente se há
    dono, senão zero.
    """
    if rota is None:
        return None
    vigente = rep.AUDIO_CONTROL_BASE_SEGURA
    volumes = getattr(handle, "_volumes_audio", None)
    if isinstance(volumes, list) and len(volumes) > 3 and volumes[3] is not None:
        vigente = int(volumes[3])
    limpo = vigente & ~rep.OUTPUT_PATH_SEL_MASK
    return limpo | ((int(rota) << rep.OUTPUT_PATH_SEL_SHIFT) & rep.OUTPUT_PATH_SEL_MASK)


def _clamp_u8(valor: Any, default: int) -> int:
    """Coerção defensiva para byte de report: 0..255, ou `default` se None/lixo."""
    if valor is None:
        return int(default) & 0xFF
    try:
        return max(0, min(255, int(valor)))
    except (TypeError, ValueError):
        return int(default) & 0xFF


def _bytes_que_sairam(escrito: Any) -> int | None:
    """Quantos bytes o fio disse ter escrito; `None` = ele não disse (ESCRITA-QUE-NAO-MEDE-01).

    Só `int` é prova (não `bool`, não dublê): ausência de dado não acusa escrita curta.
    """
    if isinstance(escrito, bool) or not isinstance(escrito, int):
        return None
    return int(escrito)


def _escrita_completa(escrito: Any, pedidos: int) -> bool:
    """A escrita entregou os `pedidos` bytes inteiros?"""
    saidos = _bytes_que_sairam(escrito)
    return saidos is None or saidos == int(pedidos)


@dataclass
class _DesiredOutput:
    """Último output aplicado = "perfil ativo" materializado em HID."""

    trigger_left: TriggerEffect | None = None
    trigger_right: TriggerEffect | None = None
    led: tuple[int, int, int] | None = None
    player_leds: tuple[bool, bool, bool, bool, bool] | None = None
    mic_led: bool | None = None
    player_led_brightness: int | None = None


@dataclass(frozen=True)
class _ResolvidoDoDaemon:
    """O que `_resolvido_do_daemon` devolve: a saída e as três respostas que"""

    saida: _DesiredOutput
    cor_do_numero: tuple[int, int, int] | None
    procedencia: object
    numero: int | None
    cor_do_plastico: tuple[int, int, int] | None = None


_SEM_NUMERO = 1 << 30

_OUTPUT_FIELDS = (
    "trigger_left", "trigger_right", "led", "player_leds", "mic_led",
    "player_led_brightness",
)

_LAYER_PROFILE = "perfil"

_ESPERA_DA_RAJADA_S = 0.05
_LAYER_USER = "usuaria"

_COOP_LAYER_FIELDS = ("player_leds",)

_CAMPOS_QUE_O_NATIVO_ESCREVE: frozenset[str] = frozenset(
    {"led", "player_leds", "player_led_brightness"}
)

_MODOS_DE_GATILHO_SEM_EFEITO = frozenset({0x00, 0x05})


def gatilho_do_jogo_sem_efeito(bloco: bytes) -> bool:
    """O bloco cru de gatilho do jogo não faz nada: modo «sem efeito» (`0x00`/`0x05`) ou os dez
    parâmetros em zero."""
    if not bloco:
        return False
    return bloco[0] in _MODOS_DE_GATILHO_SEM_EFEITO or not any(bloco[1:])


def _spec_fields(spec: OutputSpec) -> dict[str, Any]:
    """Campos NÃO-None de um `OutputSpec` (o vocabulário parcial do PERFIL-01)."""
    return {
        name: getattr(spec, name)
        for name in _OUTPUT_FIELDS
        if getattr(spec, name) is not None
    }


def _rgb_do_perfil(cru: Sequence[int] | None) -> tuple[int, int, int] | None:
    """A cor global do perfil como tom (três bytes), ou `None` quando não é cor."""
    if cru is None:
        return None
    try:
        r, g, b = (int(c) for c in cru)
    except (TypeError, ValueError):
        return None
    if not all(0 <= c <= 255 for c in (r, g, b)) or (r, g, b) == (0, 0, 0):
        return None
    return (r, g, b)


def _merge_desired(default: _DesiredOutput, override: _DesiredOutput | None) -> _DesiredOutput:
    """MERGE POR CAMPO (PERFIL-01): campo do override quando não-None, senão o default."""
    if override is None:
        return default
    return _DesiredOutput(
        **{
            name: (
                getattr(override, name)
                if getattr(override, name) is not None
                else getattr(default, name)
            )
            for name in _OUTPUT_FIELDS
        }
    )


def _sem_os_campos(
    desired: _DesiredOutput, campos: frozenset[str]
) -> _DesiredOutput | None:
    """Cópia de `desired` sem os campos defendidos; `None` se não sobrou campo (o merge é pulado,
    pois roda sob o `_io_lock`)."""
    if not campos:
        return desired
    restantes = {
        nome: getattr(desired, nome)
        for nome in _OUTPUT_FIELDS
        if nome not in campos and getattr(desired, nome) is not None
    }
    if not restantes:
        return None
    return _DesiredOutput(**restantes)


def _centered_stick_to_raw(value: Any) -> int:
    """Converte um eixo de stick da pydualsense (centrado em 0) para cru 0-255."""
    return max(0, min(255, int(value) + 128))


def _resolver_escopo(
    handles: dict[str, Any], alvo: str | None, *, broadcast: bool
) -> tuple[str | None, list[tuple[str, Any]], str | None]:
    """Resolve o escopo de UMA escrita de output, sob o `_io_lock`: `(escopo_do_registro,
    handles_a_escrever, alvo_ausente)`.

    Sem alvo ou `broadcast=True`: escopo `None` e todos os handles. Alvo presente: a key dele e um
    handle. Alvo AUSENTE: a key dele (override guardado) e nenhum handle; ausência de destinatário
    não é «todo mundo» (P4; FEAT-DSX-CONTROLLER-SELECTOR-01). Função de módulo, não método: os
    dublês de LED tomam emprestados os métodos reais.
    """
    if broadcast or alvo is None:
        return None, list(handles.items()), None
    handle = handles.get(alvo)
    if handle is None:
        return alvo, [], alvo
    return alvo, [(alvo, handle)], None


def _casar_key(handles: dict[str, Any], uniq: str) -> str | None:
    """Key do handle por `uniq`: o MAC 12-hex (do IPC) OU a própria key (do ensaio). P4."""
    if uniq in handles:
        return uniq
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    procurado = norm_mac(uniq)
    if procurado is None or len(procurado) != 12:
        return None
    for key in handles:
        normalizada = norm_mac(key)
        if normalizada is not None and normalizada == procurado:
            return key
    return None


def _relogio_da_borda() -> float:
    """O relógio que carimba o aperto do botão do microfone. UM ponto, por régua."""
    return time.monotonic()


def _hid_set_nonblocking(dispositivo: Any) -> None:
    """`hid_set_nonblocking(dev, 1)`: o `read` do handle deixa de esperar o próximo report.

    Chamado uma vez na thread do handle, depois do `init()`, que precisa da espera para descobrir o
    transporte. O-BOTAO-DO-MIC-CHEGA-NA-HORA-01.
    """
    cdata = getattr(dispositivo, "_device", None)
    if cdata is None:
        raise OSError("Trying to perform action on closed device.")
    import hidapi

    hidapi.hidapi.hid_set_nonblocking(cdata, 1)


def _onde_a_thread_esta(thread: threading.Thread, quadros: int = 4) -> str | None:
    """Os quadros de cima da pilha de `thread`: `função (arquivo:linha) < …`."""
    quadro = sys._current_frames().get(thread.ident) if thread.ident else None
    pedacos: list[str] = []
    while quadro is not None and len(pedacos) < quadros:
        codigo = quadro.f_code
        pedacos.append(
            f"{codigo.co_name} ({os.path.basename(codigo.co_filename)}:{quadro.f_lineno})"
        )
        quadro = quadro.f_back
    return " < ".join(pedacos) or None


def _fechar_os_handles_juntos(handles: Iterable[Any]) -> None:
    """Fecha muitos handles pagando UM teto: baixa o sinal em todos antes do primeiro `join`, e os
    `join` dividem um prazo só.

    Dublê que só sabe `close()` fecha por ele. A-REPORT-THREAD-SAI-ANTES-DO-HANDLE-FECHAR-01.
    """
    lista = list(handles)
    prazo = time.monotonic() + CLOSE_JOIN_TIMEOUT_SEC
    for handle in lista:
        if isinstance(handle, _PinnedPyDualSense):
            with contextlib.suppress(Exception):
                handle._baixar_o_sinal()
    for handle in lista:
        with contextlib.suppress(Exception):
            if isinstance(handle, _PinnedPyDualSense):
                handle._terminar_de_fechar(prazo)
            else:
                handle.close()


_CAMPOS_QUE_MEXEM_NA_SAIDA: frozenset[str] = frozenset(
    {
        "leftMotor",
        "rightMotor",
        "_rumble_active",
        "_rumble_stop_pending",
        "_raw_trigger_right",
        "_raw_trigger_left",
        "_haptica_de_audio",
        "_vibracao_v2", "_escala_da_vibracao", "_escala_do_gatilho",
        "_mic_mute_desejado",
        "_mic_led_desejado",
        "_volumes_audio",
        "_preamp_audio",
        "_suppress_leds",
        "_brilho_das_luzes",
        "_output_muted",
        "ds_thread",
    }
)


class _PinnedPyDualSense(pydualsense):  # type: ignore[misc]
    """`pydualsense` pinada a um hidraw `path` (pelo fd do broker, `_DispositivoPorFd`, ou pelo
    `hidapi.Device`), para manter N instâncias, uma por controle."""

    _write_lock: threading.Lock = threading.Lock()

    _leitura_vazia_desde: float | None = None

    _leitura_vazia_avisada: bool = False

    _saida_adiada_pelo_silencio: bool = False

    _geracao_da_saida: int = 0

    _reports_aceitos: int = 0
    _reports_recusados: int = 0
    _recusa_avisada: bool = False

    _brilho_das_luzes: int = degrau_do_brilho_das_luzes(None)

    _haptica_de_audio: bool = False

    _vibracao_v2: bool = False

    _acordar: threading.Event | None = None
    _piso_de_escrita_sec: float = 0.0

    _entrega: threading.Lock = threading.Lock()
    _dentro_do_c: int = 0
    _fechando: bool = False
    _entregue: bool = False
    _fechado: bool = False
    _sinal_em: float | None = None
    _descartados_depois_do_sinal: int = 0

    _dispositivo: _DispositivoPorFd | None = None

    _escritor_da_luz: _EscritorDaLuz | None = None

    def __init__(
        self, path: bytes, *, is_edge: bool, dispositivo: _DispositivoPorFd | None = None
    ) -> None:
        super().__init__()
        self._pinned_path = path
        self._pinned_is_edge = is_edge
        self._dispositivo = dispositivo
        self._write_lock = threading.Lock()
        self._entrega = threading.Lock()
        self._suppress_leds = True
        self._throttle_sec = REPORT_THREAD_THROTTLE_SEC
        self._piso_de_escrita_sec = REPORT_THREAD_THROTTLE_SEC
        self._acordar = threading.Event()
        self._last_out_report: list[int] | None = None
        self._last_write_at = 0.0
        self._last_change_at = float("-inf")
        self._output_muted = False
        self._rumble_active = False
        self._rumble_stop_pending = False
        self._bt_seq = 0
        self._raw_trigger_right: bytes | None = None
        self._raw_trigger_left: bytes | None = None
        self._mic_mute_desejado: bool | None = None
        self._mic_led_desejado: int | bool | None = None
        self._volumes_audio: list[int | None] = [None, None, None, None]
        self._preamp_audio: int | None = None
        self._audio_status: int | None = None
        self.zerar_estado_da_borda_do_mic()

    def _garantir_estado_da_borda_do_mic(self) -> None:
        """Zera o estado do botão do mic UMA vez, se ninguém o zerou.

        Os dublês da suíte constroem o handle por `__new__`: o dono único se garante sozinho (o
        `__init__` o chama, custo zero no caminho vivo) em vez de cada dublê redigitar o campo.
        Sentinela: `_mic_botao`.
        """
        if "_mic_botao" not in self.__dict__:
            self.zerar_estado_da_borda_do_mic()

    def zerar_estado_da_borda_do_mic(self) -> None:
        """TODO o estado do botão do mic, num lugar só — e o motivo é medido."""
        self._mic_mudo: bool | None = None
        self._mic_botao: bool | None = None
        self._mic_mudo_seq: int = 0
        self._mic_mudo_pedido: bool | None = None
        self._mic_mudo_em_voo: bool = False
        self._mic_mudo_em: float | None = None
        self._mic_posse_solta_pela_mao: bool = False

    def __setattr__(self, nome: str, valor: Any) -> None:
        """Mudar um campo que entra no report acorda a volta: a saída não espera o sono.

        Dono único do «a réplica mudou» (motor, blocos crus do gatilho, bits de posse do áudio e do
        mic, modo da vibração, brilho, sinal de fechar). O que muda por dentro de um objeto acorda
        por :meth:`acordar_a_volta`.
        """
        super().__setattr__(nome, valor)
        if nome in _CAMPOS_QUE_MEXEM_NA_SAIDA:
            self.acordar_a_volta()

    def acordar_a_volta(self) -> None:
        """Arma o evento da volta: a próxima passada começa agora, não no fim do sono."""
        acordar = self._acordar
        if acordar is not None:
            acordar.set()

    def init(self) -> None:
        """O `init()` do upstream, mas a `report_thread` é daemon e diz de quem é."""
        self.device, self.is_edge = self._pydualsense__find_device()
        self.light = DSLight()
        self.audio = DSAudio()
        self.triggerL = DSTrigger()
        self.triggerR = DSTrigger()
        self.state = DSState()
        if self.is_edge:
            self.state.L4, self.state.L5, self.state.R4, self.state.R5 = (
                False,
                False,
                False,
                False,
            )
            (
                self.l4_changed.available,
                self.l5_changed.available,
                self.r4_changed.available,
                self.r5_changed.available,
            ) = True, True, True, True
        self.battery = DSBattery()
        self.conType = self.determineConnectionType()
        if self.conType is ConnectionType.ERROR:
            raise Exception("Couldn't determine connection type")
        self._escritor_da_luz = _EscritorDaLuz(self._nome_da_thread().replace("report", "luz", 1))
        self.soltar_o_motor_preso()
        self.ds_thread = True
        self.connected = True
        self.report_thread = threading.Thread(
            target=self.sendReport, daemon=True, name=self._nome_da_thread()
        )
        self.report_thread.start()
        self.states = None

    def determineConnectionType(self) -> ConnectionType:  # noqa: N802
        """O transporte do nó, sem esperar report do aparelho.

        O `HID_ID` do uevent diz o barramento (`0003` cabo, `0005` rádio) e os comprimentos de
        report são os da tabela do upstream (64 no cabo, 78 no rádio). Nó sem `HID_ID` legível
        (dublê, caminho sem `/sys`) cai na leitura do upstream, com prazo: o `read` sem prazo
        segurava a abertura do rádio calado até o primeiro report
        (O-CONTROLE-ABRE-SEM-ESPERAR-O-PRIMEIRO-REPORT-01).
        """
        caminho = getattr(self, "_pinned_path", b"") or b""
        barramento = _barramento_do_hidraw(caminho) if isinstance(caminho, bytes) else None
        tipo = {"usb": ConnectionType.USB, "bt": ConnectionType.BT}.get(barramento or "")
        if tipo is None:
            return self._tipo_pela_leitura_com_prazo()
        return self._fixar_o_transporte(tipo)

    def _fixar_o_transporte(self, tipo: ConnectionType) -> ConnectionType:
        """Grava os comprimentos de report do transporte e o devolve."""
        comprimento = COMPRIMENTO_DO_REPORT[tipo]
        self.input_report_length = comprimento
        self.output_report_length = comprimento
        return tipo

    def _tipo_pela_leitura_com_prazo(self) -> ConnectionType:
        """O `determineConnectionType` do upstream com prazo menor que o do guarda do `init`."""
        prazo = min(PRAZO_DA_LEITURA_DO_TRANSPORTE_SEC, INIT_TIMEOUT_SEC * 0.8)
        prazo_ms = max(1, int(prazo * 1000))
        lido = self.device.read(100, timeout_ms=prazo_ms)
        for tipo, comprimento in COMPRIMENTO_DO_REPORT.items():
            if lido is not None and len(lido) == comprimento:
                return self._fixar_o_transporte(tipo)
        return ConnectionType.ERROR

    def soltar_o_motor_preso(self) -> None:
        """No cabo, escreve a soltura ao abrir o hidraw: um report com todos os flags a 0.

        A-VIBRACAO-DO-CABO-ACORDA-O-MOTOR-E-DEVOLVE-A-HAPTICA-01, item 3. Medido em 26/10/2026: o
        `HAPTICS_SELECT` que outro processo deixou (o kernel ao parar o rumble com `02 02 00 00`,
        o `cosmic-osk`) cala o PCM da háptica até chegar um report sem `COMPATIBLE_VIBRATION` e
        sem `HAPTICS_SELECT`. A soltura não muda estado nenhum do controle (nenhum flag válido) e
        desfaz o bit preso antes de a volta escrever o primeiro report. No rádio a ponte do `0x36`
        faz isso a cada quadro, e nada se escreve. Nunca levanta.
        """
        if getattr(self, "conType", None) != ConnectionType.USB:
            return
        from hefesto_dualsense4unix.core import ds_output_report as rep

        try:
            self.writeReport(list(rep.build_usb_report(bytearray(rep.COMMON_LEN))))
        except Exception as exc:
            logger.debug("soltura_do_motor_preso_falhou", err=str(exc))

    def _nome_da_thread(self) -> str:
        """`hefesto-report-hidrawN`: o nó, nunca o endereço do controle."""
        caminho = getattr(self, "_pinned_path", b"") or b""
        if isinstance(caminho, bytes):
            caminho = caminho.decode("utf-8", "replace")
        return f"hefesto-report-{os.path.basename(str(caminho)) or 'sem-no'}"

    def _pydualsense__find_device(self) -> tuple[Any, bool]:
        import hidapi
        dispositivo = self._dispositivo or hidapi.Device(path=self._pinned_path)
        return dispositivo, self._pinned_is_edge

    def sendReport(self) -> None:  # noqa: N802
        """O laço do upstream, com throttle por volta e a fila esvaziada em cada uma.

        Dorme `_throttle_sec` por volta (BUG-MULTI-CONTROLLER-BT-CRC-CONTENTION-01). A volta lê com
        prazo zero até a fila esvaziar e entrega à pydualsense só o report mais novo
        (O-BOTAO-DO-MIC-CHEGA-NA-HORA-01); leitura `None` segue direto para a saída, não é erro
        (LACO-DE-ESCRITA-02); depois do sinal nada vai ao aparelho e quem sai do C por último fecha
        o handle (A-REPORT-THREAD-SAI-ANTES-DO-HANDLE-FECHAR-01).
        """
        try:
            self._girar_a_volta()
        finally:
            self._sair_e_fechar_se_for_o_ultimo()

    def _girar_a_volta(self) -> None:
        """O laço do `sendReport`."""
        sem_espera = False
        while self.ds_thread:
            try:
                acordar = self._acordar
                if acordar is not None:
                    acordar.clear()
                if not sem_espera:
                    with self._no_c():
                        _ler_sem_espera(self.device)
                    sem_espera = True
                lidos = self._esvaziar_a_fila()
                if not self.ds_thread:
                    self._descartados_depois_do_sinal += len(lidos)
                    break
                if _o_buraco_da_volta(self, lidos):
                    self._consumir_lote(lidos)
                else:
                    self._registrar_leitura_vazia()
                if not self._output_muted:
                    dono_do_rumble = self._rumble_active or self._rumble_stop_pending
                    geracao = self._geracao_da_saida
                    try:
                        out: list[int] | None = self.prepareReport()
                    except _QuadroNaoMontadoError:
                        out = None
                    if out is not None:
                        now = time.monotonic()
                        mudou = out != self._last_out_report
                        if mudou:
                            self._last_change_at = now
                        confirmando = (
                            now - self._last_change_at
                        ) < OUT_REPORT_KEEPALIVE_CONFIRMACAO_SEC
                        vencido = (now - self._last_write_at) >= OUT_REPORT_KEEPALIVE_SEC
                        deve_escrever = mudou or (
                            vencido and (dono_do_rumble or confirmando)
                        )
                        if deve_escrever and self._a_saida_espera_a_entrada(now):
                            self._saida_adiada_pelo_silencio = True
                            deve_escrever = False
                        elif (
                            self._saida_adiada_pelo_silencio
                            and not self._a_saida_espera_a_entrada(now)
                        ):
                            deve_escrever = True
                            self._saida_adiada_pelo_silencio = False
                        if deve_escrever:
                            escrito = self.writeReport(out, geracao=geracao)
                            self._last_out_report, self._last_write_at = out, now
                            _o_quadro_saiu(self, out, escrito)
                self._dormir_a_volta(acordar, lidos=bool(lidos))
            except (OSError, AttributeError) as exc:
                self.connected = False
                self._dizer_a_saida_da_volta(exc)
                break
            except Exception as exc:
                self.connected = False
                logger.error(
                    "report_thread_morreu_por_excecao",
                    path=getattr(self, "_pinned_path", None),
                    tipo=type(exc).__name__,
                    err=str(exc),
                )
                break

    def _dizer_a_saida_da_volta(self, exc: BaseException) -> None:
        """A volta que sai por erro, com o nó no disco e sem fecho, diz ``report_thread_saiu``.

        O fecho (o sinal baixado, o ``_no_c`` recusado) e o nó que saiu (``POLLHUP``, o nó fora
        do disco) seguem calados: a volta seguinte do ``connect()`` reabre o controle.
        """
        caminho = getattr(self, "_pinned_path", None)
        if (
            self._fechando
            or isinstance(exc, _NoSaiuError)
            or not isinstance(caminho, bytes)
            or not os.path.exists(caminho)
        ):
            return
        logger.warning(
            "report_thread_saiu",
            path=caminho,
            tipo=type(exc).__name__,
            errno=getattr(exc, "errno", None),
        )

    def _dormir_a_volta(self, acordar: threading.Event | None, *, lidos: bool) -> None:
        """O fim da passada: espera o prazo da volta OU a mudança da saída.

        O prazo segue como teto (leitura e keepalive no ritmo de sempre); mudança de saída o
        interrompe e só o que sobra do piso de escrita é dormido. Sem o evento (dublê), dorme o sono
        inteiro. A-VIBRACAO-DO-JOGO-NAO-ESPERA-O-SONO-DA-VOLTA-01.
        """
        throttle = self._throttle_sec
        if acordar is None:
            if throttle > 0:
                time.sleep(throttle)
            elif not lidos:
                time.sleep(ESPERA_DA_VOLTA_VAZIA_SEM_THROTTLE_SEC)
            return
        if throttle <= 0:
            if not lidos and not acordar.is_set():
                acordar.wait(ESPERA_DA_VOLTA_VAZIA_SEM_THROTTLE_SEC)
            return
        if not acordar.is_set() and not acordar.wait(throttle):
            return
        falta = self._piso_de_escrita_sec - (time.monotonic() - self._last_write_at)
        if falta > 0:
            time.sleep(min(falta, throttle))

    def _a_saida_espera_a_entrada(self, agora: float) -> bool:
        """No rádio, não escrever enquanto a entrada está muda há tempo demais."""
        if getattr(self, "conType", None) != ConnectionType.BT:
            return False
        desde = self._leitura_vazia_desde
        if desde is None:
            return False
        return (agora - desde) >= LEITURA_VAZIA_AVISO_SEC

    def _registrar_leitura_vazia(self) -> None:
        """Contabiliza um `read` sem dado (LACO-DE-ESCRITA-02): um aviso por EPISÓDIO de silêncio,
        nunca um por ciclo."""
        agora = time.monotonic()
        if self._leitura_vazia_desde is None:
            self._leitura_vazia_desde = agora
            return
        if self._leitura_vazia_avisada:
            return
        mudo_ha = agora - self._leitura_vazia_desde
        if mudo_ha >= LEITURA_VAZIA_AVISO_SEC:
            self._leitura_vazia_avisada = True
            logger.warning(
                "report_thread_entrada_muda",
                path=getattr(self, "_pinned_path", None),
                segundos=round(mudo_ha, 3),
                detalhe="o aparelho parou de entregar report; a SAÍDA segue viva",
            )

    def _registrar_leitura_viva(self) -> None:
        """Fecha o episódio de silêncio, se houver um aberto (LACO-DE-ESCRITA-02)."""
        if self._leitura_vazia_desde is None:
            return
        mudo_por = time.monotonic() - self._leitura_vazia_desde
        avisado = self._leitura_vazia_avisada
        self._leitura_vazia_desde = None
        self._leitura_vazia_avisada = False
        if avisado:
            logger.info(
                "report_thread_entrada_voltou",
                path=getattr(self, "_pinned_path", None),
                segundos=round(mudo_por, 3),
            )

    def _esvaziar_a_fila(self) -> list[Any]:
        """Lê TODO report pendente no fd deste handle, do mais velho ao mais novo, até
        `LEITURAS_POR_VOLTA`.

        A fila do hidraw é por fd e o kernel descarta o report novo com a fila cheia: um por volta
        deixava cada um com 63 voltas de idade (O-BOTAO-DO-MIC-CHEGA-NA-HORA-01). A leitura viva
        conta antes da guarda de «entrada muda».
        """
        lidos: list[Any] = []
        for _ in range(LEITURAS_POR_VOLTA):
            with self._no_c():
                in_report = self.device.read(self.input_report_length)
            if in_report is None:
                break
            self._registrar_leitura_viva()
            lidos.append(in_report)
            if not self.ds_thread:
                break
        return lidos

    def _consumir_report(self, in_report: Any) -> None:
        """A porta de UM report: o `_consumir_lote` de um só."""
        self._consumir_lote((in_report,))

    def _consumir_lote(self, reports: Sequence[Any]) -> None:
        """Entrega os reports crus de UMA volta aos dois consumidores, e SÓ os de ESTADO.

        Cada report de estado conta o botão do mic e o `status[1]` em ordem
        (`_captura_status_audio`, a própria guarda); a pydualsense recebe só o mais novo, uma vez
        por volta. O `readInput` da lib não confere id, tamanho, CRC nem o bit de áudio: Opus no
        `0x31` virava bateria e `micBtn` falsos (BATERIA-QUE-PULA-01); `readInput` tem UM chamador
        no `src/`.
        """
        mais_novo: Any = None
        for in_report in reports:
            try:
                cru = bytes(in_report)
            except (TypeError, ValueError):
                continue
            if not self._captura_status_audio(cru):
                self._recusar_report(cru)
                continue
            self._reports_aceitos += 1
            mais_novo = in_report
        if mais_novo is not None:
            self.readInput(mais_novo)

    def _recusar_report(self, cru: bytes) -> None:
        """DESCARTA o report que não é estado, e CONTA.

        Nunca "consertar": o payload de áudio é inteiro Opus. `_reports_aceitos` subindo prova que a
        guarda não congelou o controle; avisa uma vez por HANDLE, não por report.
        """
        self._reports_recusados += 1
        if self._recusa_avisada:
            return
        self._recusa_avisada = True
        logger.info(
            "report_recusado_nao_e_estado",
            path=getattr(self, "_pinned_path", None),
            report_id=cru[0] if cru else None,
            tamanho=len(cru),
            detalhe=(
                "áudio ou pacote corrompido; não vai ao `readInput` "
                "(BATERIA-QUE-PULA-01)"
            ),
        )

    def close(self) -> None:
        """O `close()` do upstream com teto, e sem fechar por cima de ninguém."""
        self._baixar_o_sinal()
        self._terminar_de_fechar(time.monotonic() + CLOSE_JOIN_TIMEOUT_SEC)

    @contextlib.contextmanager
    def _no_c(self) -> Iterator[None]:
        """Uma chamada ao C deste handle, contada — e recusada se ele está fechando."""
        with self._entrega:
            if self._fechando:
                raise OSError("handle fechando: nada mais vai ao aparelho")
            self._dentro_do_c += 1
        fecho_eu = False
        try:
            yield
        finally:
            with self._entrega:
                self._dentro_do_c -= 1
                if (
                    self._entregue
                    and self._dentro_do_c == 0
                    and not self._fechado
                    and threading.current_thread() is not getattr(self, "report_thread", None)
                ):
                    self._fechado = True
                    fecho_eu = True
            if fecho_eu:
                self._fechar_o_device()
                logger.info(
                    "escrita_avulsa_saiu_e_fechou",
                    path=getattr(self, "_pinned_path", None),
                    segundos=self._segundos_desde_o_sinal(),
                )

    def _baixar_o_sinal(self) -> None:
        """Marca o handle: a thread para, e nada novo entra no C."""
        with self._entrega:
            self._fechando = True
            self.ds_thread = False
            if self._sinal_em is None:
                self._sinal_em = time.monotonic()
        escritor = self._escritor_da_luz
        if escritor is not None:
            escritor.fechar()

    def _terminar_de_fechar(self, prazo: float) -> None:
        """Espera a thread até `prazo` e fecha — ou deixa o handle com quem está no C."""
        thread = getattr(self, "report_thread", None)
        propria = thread is threading.current_thread()
        if thread is not None and not propria and thread.is_alive():
            thread.join(timeout=max(0.0, prazo - time.monotonic()))
        with self._entrega:
            dentro = self._dentro_do_c
            fecho_eu = dentro == 0 and not self._fechado
            if fecho_eu:
                self._fechado = True
            elif not self._fechado:
                self._entregue = True
        if fecho_eu:
            self._fechar_o_device()
            return
        if thread is not None and not propria and thread.is_alive():
            logger.warning(
                "report_thread_nao_encerrou",
                path=getattr(self, "_pinned_path", None),
                segundos=self._segundos_desde_o_sinal(),
                onde=_onde_a_thread_esta(thread),
                detalhe=(
                    "a thread segue dentro do C, segurando o handle: "
                    "quem sair por último fecha o hid_device"
                ),
            )
        elif dentro:
            logger.info(
                "handle_ficou_com_a_escrita_avulsa",
                path=getattr(self, "_pinned_path", None),
                dentro=dentro,
            )

    def _sair_e_fechar_se_for_o_ultimo(self) -> None:
        """O `finally` da `report_thread`: fecha se o `close()` lhe entregou o handle."""
        with self._entrega:
            fecho_eu = self._entregue and self._dentro_do_c == 0 and not self._fechado
            if fecho_eu:
                self._fechado = True
        if not fecho_eu:
            return
        self._fechar_o_device()
        logger.info(
            "report_thread_saiu_e_fechou",
            path=getattr(self, "_pinned_path", None),
            segundos=self._segundos_desde_o_sinal(),
            descartados=self._descartados_depois_do_sinal,
        )

    def _fechar_o_device(self) -> None:
        with contextlib.suppress(Exception):
            self.device.close()

    def _segundos_desde_o_sinal(self) -> float | None:
        sinal = self._sinal_em
        return None if sinal is None else round(time.monotonic() - sinal, 3)


    def _captura_status_audio(self, in_report: Any) -> bool:
        """Guarda o byte de estado de áudio do report CRU e diz se ele era ESTADO.

        `True` = era estado de input e foi lido; `False` = o extrator recusou (a guarda do
        `_consumir_lote`, um CRC por report). `None` do extrator NÃO mexe no cache (`0x00` é
        "íntegro, sem fone nem mic mudo"). Lê o cru por `core/physical_report_reader.py` e não
        `states[54]`: o `readInput` da pydualsense não confere nada, e Opus elegeria microfone
        sozinho (MIC-DA-MESA-ELEICAO-01, PS-PRESO-01).
        """
        from hefesto_dualsense4unix.core.physical_report_reader import (
            extract_estado_do_mic,
        )

        try:
            cru = bytes(in_report)
        except (TypeError, ValueError):
            return False
        lido = extract_estado_do_mic(cru)
        if lido is None:
            return False
        status, botao = lido
        self._audio_status = status & 0xFF
        self._registrar_borda_do_mic(status & 0xFF, botao)
        return True

    def _registrar_borda_do_mic(self, status: int, botao: bool) -> None:
        """Conta os APERTOS do botão do microfone deste controle (MIC-DA-MESA-ELEICAO-01).

        CONTADOR, não estado, e a identidade vem do fd. O gesto é o BOTÃO (`buttons[2]` bit 2), não
        o bit de mudo, que muda com qualquer escritor (O-BOTAO-DO-MIC-SO-OBEDECE-A-MAO-01). O `mudo`
        do aperto é o que ele PEDE: com a posse nossa e a escrita viva a referência é a posse
        (O-ECO-DO-ATO-SEM-OBJETO-01), senão o bit do report. A mão devolve a posse do mudo, solta
        aqui na thread do report; o mapa por-uniq acompanha em `bordas_do_mic`. O aperto e o bit
        de mudo que muda (o primeiro report inclusive) tocam o sino do microfone.
        """
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
            STATUS_MIC_MUDO,
        )

        self._garantir_estado_da_borda_do_mic()
        mudo = bool(status & STATUS_MIC_MUDO)
        mudou = self._mic_mudo is not mudo
        self._mic_mudo = mudo
        anterior = self._mic_botao
        self._mic_botao = bool(botao)
        if anterior is None or anterior or not botao:
            if mudou:
                _tocar_o_sino_do_mic()
            return
        self._mic_mudo_seq += 1
        posse = getattr(self, "_mic_mute_desejado", None)
        escreve = isinstance(posse, bool) and not getattr(self, "_output_muted", False)
        referencia = posse if escreve else mudo
        self._mic_mudo_pedido = not referencia
        self._mic_mudo_em_voo = bool(escreve and posse != mudo)
        self._mic_mudo_em = _relogio_da_borda()
        if posse is not None:
            self._mic_mute_desejado = None
            self._mic_posse_solta_pela_mao = True
        _tocar_o_sino_do_mic()

    def set_microphone_mute(self, muted: bool | None) -> None:
        """Assume (ou devolve) a POSSE do mudo de microfone do firmware.

        `True`/`False`: mandamos `common[9]` com `MIC_MUTE` e `POWER_SAVE_CONTROL_ENABLE`. `None`
        (fábrica) devolve a posse ao kernel. O firmware não devolve o registrador: "não somos donos"
        é `None`, nunca `False` (que é a ordem "desmuta").
        """
        self._mic_mute_desejado = None if muted is None else bool(muted)

    def set_microphone_led(self, aceso: bool | int | None) -> None:
        """Assume (ou devolve) a POSSE do LED do botão de mudo (`common[8]`); irmão do
        `set_microphone_mute`.

        `True`/`False` autorizam `MIC_MUTE_LED_CONTROL_ENABLE` e escrevem o byte; `None` devolve o
        campo ao kernel. Espelha em `self.audio.microphone_led` o que foi pedido.
        """
        self._mic_led_desejado = (
            None if aceso is None else aceso if isinstance(aceso, int) else bool(aceso)
        )
        if aceso is not None:
            with contextlib.suppress(Exception):
                self.audio.setMicrophoneLED(bool(aceso))

    def set_haptica_de_audio(self, ativa: bool) -> None:
        """A háptica por áudio passou a tocar (ou parou) NESTE controle.

        O motor só obedece ao report com o `HAPTICS_SELECT`, que cala o PCM (medido 26/10/2026).
        Com a háptica tocando, a vibração do jogo vira áudio no endpoint e o report sai SEM os
        dois bits; sem a háptica, o motor vai pelo report. Quem diz é o `AltoFalanteSubsystem`.
        """
        self._haptica_de_audio = bool(ativa)

    def set_vibracao_v2(self, ativa: bool) -> None:
        """O firmware deste controle fala a vibração v2 (ou só a v1); `_build_common` pede o modo
        que ele entende.

        O-CONTROLE-VIBRA-NO-MODO-DO-FIRMWARE-DELE-01.
        """
        self._vibracao_v2 = bool(ativa)

    def set_audio_volumes(
        self,
        *,
        headphone: int | None = None,
        speaker: int | None = None,
        microphone: int | None = None,
        audio_path: int | None = None,
        preamp: int | None = None,
    ) -> None:
        """Assume a posse dos bytes de volume que forem passados (common[4..7])."""
        for pos, valor in enumerate((headphone, speaker, microphone, audio_path)):
            if valor is not None:
                self._volumes_audio[pos] = min(
                    _clamp_u8(valor, 0), _AUDIO_TETOS[pos]
                )
        if preamp is not None:
            self._preamp_audio = int(preamp) & rep.SP_PREAMP_GAIN_MASK

    def release_audio_volumes(self, *, microfone: bool = True) -> None:
        """Devolve a posse dos bytes de áudio (volta ao neutro). Idempotente; devolve o CONTROLE,
        nunca o número.

        `microfone=False` poupa o `common[6]` (MIC-VOLUME-02): o "Devolver" do alto-falante não leva
        o ganho do mic. O padrão `True` devolve tudo; o pré-amplificador `common[37]` entra junto
        (SOM-ROTA-01).
        """
        guardado = self._volumes_audio[2] if not microfone else None
        self._volumes_audio = [None, None, guardado, None]
        self._preamp_audio = None

    def soltar_volume_do_microfone(self) -> None:
        """Devolve ao firmware SÓ o `common[6]`. MIC-VOLUME-02."""
        self._volumes_audio[2] = None

    def escrever_so_o_som(self, *, radio: bool) -> bool:
        """Escreve o report MÍNIMO do som: os bytes de áudio com dono, o pré-amp e mais nada.

        É o caminho do Modo Nativo, em que o laço não escreve (FEAT-NATIVE-OUTPUT-MUTE-01) e o
        deslizante ficava só na memória. Vibração, gatilhos e luzes saem sem autorização, e o
        firmware conserva o que o jogo escreveu neles; envelope `0x02` no cabo, `0x31` no rádio
        (`radio`, do `_detect_transport` do backend).
        """
        common = bytearray(rep.COMMON_LEN)
        flag0 = 0
        for bit, offset, valor in zip(
            _AUDIO_FLAG0_BITS, _AUDIO_COMMON_OFFSETS, self._volumes_audio, strict=False
        ):
            if valor is not None:
                flag0 |= bit
                common[offset] = int(valor) & 0xFF
        if self._preamp_audio is not None:
            common[1] = rep.VALID_FLAG1_AUDIO_CONTROL2_ENABLE
            common[rep.COMMON_AUDIO_CONTROL2] = int(self._preamp_audio) & rep.SP_PREAMP_GAIN_MASK
        common[0] = flag0
        if not flag0 and not common[1]:
            return False
        report = rep.build_bt_report(common, seq=0) if radio else rep.build_usb_report(common)
        return _escrita_completa(self.writeReport(list(report)), len(report))

    def setLeftMotor(self, intensity: int) -> None:  # noqa: N802
        super().setLeftMotor(intensity)
        self._track_rumble_transition()

    def setRightMotor(self, intensity: int) -> None:  # noqa: N802
        super().setRightMotor(intensity)
        self._track_rumble_transition()

    def _track_rumble_transition(self) -> None:
        """GUERRA-01 item 2: rastreia rumble NOSSO ativo e a transição ativa→0."""
        active = bool(self.leftMotor or self.rightMotor)
        if active:
            self._rumble_active = True
        elif self._rumble_active:
            self._rumble_active = False
            self._rumble_stop_pending = True

    def _build_common(self, *, rumble_asserted: bool) -> bytearray:
        """Payload "common" (47 bytes) a partir do estado da pydualsense, com as políticas nossas
        aplicadas na origem.

        - Keepalive neutro (GUERRA-01 item 2): sem rumble nosso ativo, os bits de vibração saem
          desligados; o rumble de terceiros sobrevive pelo keepalive limitado do `sendReport`
          (RUMBLE-SEM-DONO-01).
        - Supressão de LED (FEAT-DSX-LIGHTBAR-SYSFS-01): `_suppress_leds` limpa lightbar e player do
          flag1; no flag2 saem zerados SETUP/BRILHO (0x02|0x01), senão a exibição trava no firmware
          (LIGHTBAR-BT-KEEPALIVE-01).
        - AUDIO-OWNER-01: volumes, mudo e LED do mudo só ganham autorização quando alguém do projeto
          escreveu o valor; sem dono, os bits saem zerados e o firmware conserva o que tinha.
        """
        from hefesto_dualsense4unix.core import ds_output_report as rep

        common = bytearray(rep.COMMON_LEN)
        suppress_leds = bool(getattr(self, "_suppress_leds", False))
        volumes = getattr(self, "_volumes_audio", None) or [None, None, None, None]
        mic_mute = getattr(self, "_mic_mute_desejado", None)
        mic_led = getattr(self, "_mic_led_desejado", None)
        flag0 = 0xFF
        flag1 = 0x01 | 0x02 | 0x04 | 0x10 | 0x40
        flag2 = int(self.light.ledOption.value)
        flag2 &= ~rep.VALID_FLAG2_LED_BRIGHTNESS_CONTROL_ENABLE
        brilho_das_luzes = int(self._brilho_das_luzes)
        if not suppress_leds:
            flag2 |= rep.VALID_FLAG2_LED_BRIGHTNESS_CONTROL_ENABLE
        flag0 &= ~rep.VALID_FLAG0_AUDIO_MASK
        for bit, valor in zip(_AUDIO_FLAG0_BITS, volumes, strict=False):
            if valor is not None:
                flag0 |= bit
        if mic_mute is None:
            flag1 &= ~rep.VALID_FLAG1_POWER_SAVE_CONTROL_ENABLE
        if mic_led is None:
            flag1 &= ~rep.VALID_FLAG1_MIC_MUTE_LED_CONTROL_ENABLE
        vibra_pelo_audio = bool(
            self._haptica_de_audio and (self.leftMotor or self.rightMotor)
        )
        if not rumble_asserted or vibra_pelo_audio:
            flag0 &= ~(
                rep.VALID_FLAG0_COMPATIBLE_VIBRATION | rep.VALID_FLAG0_HAPTICS_SELECT
            )
            flag1 &= ~(0 if _a_reducao_pede_o_bit(self) else rep.VALID_FLAG1_MOTOR_POWER)
            flag2 &= ~rep.VALID_FLAG2_COMPATIBLE_VIBRATION2
        else:
            if self._vibracao_v2:
                flag0 &= ~rep.VALID_FLAG0_COMPATIBLE_VIBRATION
                flag2 |= rep.VALID_FLAG2_COMPATIBLE_VIBRATION2
        if suppress_leds:
            flag1 &= ~(
                rep.VALID_FLAG1_LIGHTBAR_CONTROL_ENABLE
                | rep.VALID_FLAG1_PLAYER_INDICATOR_CONTROL_ENABLE
            )
            flag2 &= ~(
                rep.VALID_FLAG2_LIGHTBAR_SETUP_CONTROL_ENABLE
                | rep.VALID_FLAG2_LED_BRIGHTNESS_CONTROL_ENABLE
            )
        common[2] = _motor_com_a_reducao(self, self.rightMotor)
        common[3] = _motor_com_a_reducao(self, self.leftMotor)
        for offset, valor in zip(_AUDIO_COMMON_OFFSETS, volumes, strict=False):
            if valor is not None:
                common[offset] = int(valor) & 0xFF
        preamp = getattr(self, "_preamp_audio", None)
        if preamp is None:
            flag1 &= ~rep.VALID_FLAG1_AUDIO_CONTROL2_ENABLE
        else:
            flag1 |= rep.VALID_FLAG1_AUDIO_CONTROL2_ENABLE
            common[rep.COMMON_AUDIO_CONTROL2] = int(preamp) & rep.SP_PREAMP_GAIN_MASK
        common[0] = flag0
        common[1] = _carimbar_a_reducao(self, common, flag1)
        if mic_led is not None:
            common[8] = int(mic_led) & 0xFF
        if mic_mute is not None:
            self.audio.microphone_mute = mic_mute
            common[9] = rep.POWER_SAVE_MIC_MUTE if mic_mute else 0x00
        raw_r = getattr(self, "_raw_trigger_right", None)
        if raw_r is not None and len(raw_r) == GAME_TRIGGER_BLOCK_LEN:
            common[10 : 10 + GAME_TRIGGER_BLOCK_LEN] = _forca_do_gatilho(self, raw_r)
        else:
            common[10 : 10 + GAME_TRIGGER_BLOCK_LEN] = _forca_do_gatilho(self, bloco_do_gatilho(
                int(self.triggerR.mode.value), self.triggerR.forces
            ))
        raw_l = getattr(self, "_raw_trigger_left", None)
        if raw_l is not None and len(raw_l) == GAME_TRIGGER_BLOCK_LEN:
            common[21 : 21 + GAME_TRIGGER_BLOCK_LEN] = _forca_do_gatilho(self, raw_l)
        else:
            common[21 : 21 + GAME_TRIGGER_BLOCK_LEN] = _forca_do_gatilho(self, bloco_do_gatilho(
                int(self.triggerL.mode.value), self.triggerL.forces
            ))
        common[rep.COMMON_VALID_FLAG2] = flag2
        if not suppress_leds:
            common[41] = int(self.light.pulseOptions.value) & 0xFF
            common[42] = brilho_das_luzes & 0xFF
            common[43] = int(self.light.playerNumber.value) & 0xFF
            common[44] = int(self.light.TouchpadColor[0]) & 0xFF
            common[45] = int(self.light.TouchpadColor[1]) & 0xFF
            common[46] = int(self.light.TouchpadColor[2]) & 0xFF
        return common

    def prepareReport(self) -> list[int]:  # noqa: N802
        """Monta o report pelo builder comum (BTREPORT-02) — não usa o upstream."""
        try:
            from pydualsense.enums import ConnectionType

            from hefesto_dualsense4unix.core import ds_output_report as rep

            stop_pending = self._rumble_stop_pending
            common = self._build_common(
                rumble_asserted=self._rumble_active or stop_pending
            )
            if self.conType == ConnectionType.BT:
                report = list(rep.build_bt_report(common, seq=0))
            else:
                report = list(rep.build_usb_report(common))
            if stop_pending:
                self._rumble_stop_pending = False
        except Exception as exc:
            self._dizer_o_quadro_que_nao_montou(exc)
            raise _QuadroNaoMontadoError(type(exc).__name__) from exc
        self._dizer_o_quadro_que_voltou()
        return report

    def _dizer_o_quadro_que_nao_montou(self, exc: BaseException) -> None:
        """O primeiro quadro de cada tipo que não monta sai em ``error``; a volta não escreve."""
        contagem = getattr(self, "_quadros_nao_montados", None)
        if contagem is None:
            contagem = {}
            self._quadros_nao_montados = contagem
        tipo = type(exc).__name__
        contagem[tipo] = contagem.get(tipo, 0) + 1
        if contagem[tipo] == 1:
            logger.error(
                "quadro_nao_montado",
                tipo=tipo,
                err=str(exc),
                path=getattr(self, "_pinned_path", None),
            )

    def _dizer_o_quadro_que_voltou(self) -> None:
        contagem = getattr(self, "_quadros_nao_montados", None)
        if contagem:
            logger.info(
                "quadro_voltou_a_montar",
                quadros_perdidos=dict(contagem),
                path=getattr(self, "_pinned_path", None),
            )
            self._quadros_nao_montados = {}

    def writeReport(  # noqa: N802
        self, outReport: list[int], geracao: int | None = None  # noqa: N803
    ) -> int | None:
        """Write com carimbo de sequência BT (BTREPORT-02), SERIALIZADO; devolve quantos bytes
        saíram (`None` = o fio não disse).

        Reports 0x31 ganham o contador por handle (wrap 0-15) e CRC NUMA CÓPIA; o buffer de
        `sendReport` fica com seq 0 (o dedup depende disso). O `_write_lock` (por handle, sem chamar
        o backend, sem ciclo com o `_io_lock`) entrega um quadro inteiro por vez, na ordem do
        carimbo (LACO-DE-ESCRITA-02); se o firmware aceita o número repetido, quem mede é o ensaio
        `a_sequencia_do_radio.py`. A entrega ao C é contada (`_no_c`); o `close()` nunca toma o
        `_write_lock` (QUEDA-QUE-PENDURA-01, A-REPORT-THREAD-SAI-ANTES-DO-HANDLE-FECHAR-01).
        """
        with self._write_lock, self._no_c():
            if geracao is not None and geracao != self._geracao_da_saida:
                return 0
            if len(outReport) == BT_REPORT_LEN and outReport[0] == BT_REPORT_ID:
                from hefesto_dualsense4unix.core import ds_output_report as rep

                stamped = list(outReport)
                rep.stamp_bt_seq(stamped, self._bt_seq)
                self._bt_seq = (self._bt_seq + 1) & 0x0F
                return self._escrever_conferindo(bytes(stamped))
            return self._escrever_conferindo(bytes(outReport))

    def _escrever_conferindo(self, quadro: bytes) -> int | None:
        """Escreve `quadro` no fio e DEVOLVE o que o fio respondeu."""
        escrito = self.device.write(quadro)
        saidos = _bytes_que_sairam(escrito)
        if saidos is not None and saidos != len(quadro):
            logger.warning(
                "escrita_curta_no_hidraw",
                pedidos=len(quadro),
                saidos=saidos,
            )
        return saidos


class PyDualSenseController(IController):
    """Implementação de `IController` baseada em `pydualsense` (multi-controle)."""

    _abridor_do_handle: Callable[[str], int | None] | None = None

    _brilho_do_perfil: float | None = None
    _cor_do_perfil: tuple[int, int, int] | None = None

    def __init__(self, evdev_reader: EvdevReader | None = None) -> None:
        self._handles: dict[str, pydualsense] = {}
        self._primary_key: str | None = None
        self._transport: Transport = "usb"
        self._offline: bool = False
        self._desired_default = _DesiredOutput()
        self._desired_by_uniq: dict[str, _DesiredOutput] = {}
        self._desired_owner_by_uniq: dict[str, dict[str, str]] = {}
        self._procedencia_da_cor: dict[str, object] = {}
        self._brilho_da_cor: dict[str, tuple[tuple[int, int, int], float]] = {}
        self._desired_coop_by_uniq: dict[str, _DesiredOutput] = {}
        self._mic_mute_by_uniq: dict[str, bool] = {}
        self._haptica_de_audio_por_uniq: set[str] = set()
        self._firmware_por_uniq: dict[str, int | None] = {}
        self._led_scale_by_uniq: dict[str, float] = {}
        self._rumble_scale_by_uniq: dict[str, float] = {}
        self._auto_output_provider: Callable[[str], _DesiredOutput | None] | None = None
        self._mesa_apresentada: frozenset[str] = frozenset()
        self._feature_opener: Callable[[str], int] | None = None
        self._abridor_do_handle = None
        self._game_output_by_uniq: dict[str, _DesiredOutput] = {}
        self._game_triggers_by_uniq: dict[str, dict[str, bytes]] = {}
        self._extensao_by_uniq: dict[str, _DesiredOutput] = {}
        self._jogo_provou_o_gatilho: set[str] = set()
        self._jogo_provou_a_luz: set[str] = set()
        self._game_authority_provider: Callable[[], str] | None = None
        self._retained_game_outputs: dict[str, dict[str, Any]] = {}
        self._retido_por_autor: dict[str, dict[int | None, dict[str, Any]]] = {}
        self._retido_sem_autor: dict[str, list[dict[str, Any]]] = {}
        self._jogo_por_alvo: dict[str, tuple[int, str]] = {}
        self._fio_dos_autores: threading.Thread | None = None
        self._espera_da_rajada_s = _ESPERA_DA_RAJADA_S
        self._quem_segura_o_pad: Callable[[], Any] | None = None
        self._retained_log_armed = True
        self._defend_last_at: float | None = None
        self._recusa_ao_jogo_logada: dict[str, set[str]] = {}
        self._sysfs: dict[str, Any] = {}
        self._sysfs_donos: dict[str, Any] = {}
        self._suprimir_player_leds = False
        self._sysfs_written: dict[str, tuple[int, int, int]] = {}
        self._output_target_key: str | None = None
        self._output_mute = False
        self._conexoes_bt_novas = 0
        self._pinturas_de_lightbar = 0
        self._io_lock = threading.RLock()
        self._opening: set[str] = set()
        self._abrindo: dict[str, _Abertura] = {}
        self._ouvinte_das_aberturas: Callable[[], None] | None = None
        self._falta_abrir = False
        self._falhas_da_abertura: dict[str, tuple[str, int]] = {}
        self._evdev = evdev_reader if evdev_reader is not None else EvdevReader()
        self._motion_reader: Any | None = None
        self._primary_change_observer: Callable[[str | None, str | None], None] | None = None
        self._primario_deposto: tuple[str, float] | None = None
        self._relogio: Callable[[], float] = relogio_do_prazo


    def hidraw_path(self, uniq: str | None = None) -> str | None:
        """Nó hidraw do controle `uniq` (None = primário), ou None."""
        with self._io_lock:
            key = self._primary_key if uniq is None else self._key_for_uniq(uniq)
            handle = self._handles.get(key) if key is not None else None
        path = getattr(handle, "_pinned_path", None)
        if not isinstance(path, bytes):
            return None
        texto = path.decode("utf-8", "replace")
        return texto if texto.startswith("/dev/hidraw") else None

    def botoes_do_edge(self, uniq: str | None = None) -> frozenset[str]:
        """As traseiras e os Fn apertados no Edge `uniq` (None = primário), lidos do hidraw dele."""
        with self._io_lock:
            key = self._primary_key if uniq is None else self._key_for_uniq(uniq)
            handle = self._handles.get(key) if key is not None else None
        return _botoes_do_edge(handle)

    def _key_for_uniq(self, uniq: str) -> str | None:
        """Key do handle cujo MAC normalizado é `uniq` (None se não achar)."""
        for key in self._handles:
            if self._key_to_uniq(key) == uniq:
                return key
        return None

    def attach_motion_reader(self, reader: Any | None) -> None:
        """Registra (ou remove, com None) o reader de motion do P1 (GYRO-01)."""
        with self._io_lock:
            self._motion_reader = reader

    def read_calibration(self, uniq: str | None = None) -> bytes | None:
        """Feature 0x05 (calibração da IMU) do controle `uniq` (None = primário), ou None
        (fail-safe) (GYRO-01).

        É o report que o vpad carimba no blueprint para o motion espelhado calibrar com a unidade
        real. Lê por HIDIOCGFEATURE no hidraw do handle (fd efêmero), NÃO pelo `get_feature_report`
        da hidapi, que descarta o byte do report id; no BT valida o CRC-32 (seed 0xA3). Qualquer
        falha devolve None e o chamador fica no 0x05 canônico.
        """
        with self._io_lock:
            key = self._primary_key if uniq is None else self._key_for_uniq(uniq)
        if key is None:
            return None
        return self._ler_a_feature(
            key, _CALIBRATION_FEATURE_ID, _CALIBRATION_FEATURE_SIZE, "calibration"
        )

    def _ler_a_feature(
        self, key: str, feature_id: int, size: int, rotulo: str
    ) -> bytes | None:
        """Uma feature do controle `key` pelo hidraw dele, ou None (fail-safe).

        Dono único da leitura (calibração 0x05 e firmware 0x20): mesmo fd efêmero, mesmo opener do
        broker, mesma conferência (tamanho, id e, no rádio, CRC-32). O `_io_lock` só copia handle,
        transporte e caminho; o `ioctl` corre fora dele e o resultado só vale se o handle de `key`
        ainda for o mesmo ao voltar (senão None): a leitura de um controle não prende os outros.
        O fd só serve se o nó aberto for o do controle de `key` (o número do hidraw pode ter sido
        reusado).
        """
        from hefesto_dualsense4unix.core.ds_output_report import (
            BT_FEATURE_CRC_SEED,
            bt_crc32,
        )

        with self._io_lock:
            handle = self._handles.get(key)
            if handle is None:
                return None
            transporte = self._detect_transport(handle)
            caminho = getattr(handle, "_pinned_path", None)
            opener = self._feature_opener
        path = caminho.decode("utf-8", "replace") if isinstance(caminho, bytes) else ""
        if not path.startswith("/dev/hidraw"):
            return None
        esperado = self._key_to_uniq(key)
        if esperado is not None:
            opener = _opener_que_confere(opener, esperado)
        try:
            data = _read_feature_via_hidraw(path, feature_id, size, opener=opener)
        except NoDeOutroControleError:
            logger.info(f"{rotulo}_no_de_outro_controle", uniq=_endereco_mascarado(esperado))
            return None
        except OSError as exc:
            logger.info(f"{rotulo}_read_failed", key=key, err=str(exc))
            return None
        with self._io_lock:
            if self._handles.get(key) is not handle:
                logger.info(f"{rotulo}_handle_trocado", key=key)
                return None
        if len(data) != size or data[0] != feature_id:
            logger.warning(f"{rotulo}_report_invalido", key=key, tamanho=len(data))
            return None
        if transporte == "bt":
            crc = int.from_bytes(data[-4:], "little")
            if bt_crc32(data[:-4], seed=BT_FEATURE_CRC_SEED) != crc:
                logger.warning(f"{rotulo}_crc_invalido", key=key)
                return None
        return data

    def read_update_version(self, uniq: str | None = None) -> int | None:
        """O `update_version` do firmware do controle `uniq` (None = primário): u16 LE do byte 44 da
        feature 0x20, ou None."""
        with self._io_lock:
            key = self._primary_key if uniq is None else self._key_for_uniq(uniq)
        if key is None:
            return None
        return versao_do_firmware(
            self._ler_a_feature(
                key, _FIRMWARE_FEATURE_ID, _FIRMWARE_FEATURE_SIZE, "firmware"
            )
        )

    def _conhecer_o_firmware(self, key: str, handle: pydualsense) -> None:
        """Na conexão: lê o firmware do controle e põe o handle no modo dele; quem chama não segura
        o `_io_lock`, e aqui ele só copia o handle e guarda a versão (o `ioctl` corre fora dele).
        O-CONTROLE-VIBRA-NO-MODO-DO-FIRMWARE-DELE-01. Vale para todo handle novo (conexão,
        reconexão, troca de nó).
        """
        uniq = self._key_to_uniq(key)
        versao = versao_do_firmware(
            self._ler_a_feature(
                key, _FIRMWARE_FEATURE_ID, _FIRMWARE_FEATURE_SIZE, "firmware"
            )
        )
        if uniq is not None:
            with self._io_lock:
                if versao is None:
                    versao = self._firmware_por_uniq.get(uniq)
                self._firmware_por_uniq[uniq] = versao
        edge = bool(getattr(handle, "is_edge", False))
        v2 = fala_a_vibracao_v2(versao, edge=edge)
        definir = getattr(handle, "set_vibracao_v2", None)
        if callable(definir):
            definir(v2)
        logger.info(
            "firmware_do_controle_lido",
            uniq=_endereco_mascarado(uniq),
            update_version=None if versao is None else f"0x{versao:04x}",
            edge=edge,
            vibracao="v2" if v2 else "v1",
        )

    @property
    def primary_uniq(self) -> str | None:
        """MAC do dono do posto de P1: o primário, ou quem a vaga espera (None sem serial)
        (FEAT-DSX-CONTROLLER-IDENTITY-01).

        Delega a `_key_to_uniq`, cuja guarda de 12 dígitos hex evita o pseudo-MAC de path furar o
        guard anti-input-dobrado do co-op (M3).
        """
        return self._uniq_do_dono_do_posto()


    @property
    def _ds(self) -> pydualsense | None:
        """Handle do controle PRIMÁRIO (ou None se nenhum conectado)."""
        key = self._primary_key
        return self._handles.get(key) if key is not None else None

    @_ds.setter
    def _ds(self, value: pydualsense | None) -> None:
        with self._io_lock:
            if value is None:
                self._handles.clear()
                self._primary_key = None
            else:
                self._handles = {"_primary": value}
                self._primary_key = "_primary"


    @property
    def _desired(self) -> _DesiredOutput:
        """Alias de compatibilidade → `_desired_default` (padrão broadcast)."""
        return self._desired_default

    def set_auto_output_provider(
        self, fn: Callable[[str], _DesiredOutput | None] | None
    ) -> None:
        """Injeta (ou remove, com None) o provider da camada AUTOMÁTICA (COR-03)."""
        with self._io_lock:
            self._auto_output_provider = fn
        avisar = getattr(fn, "avisar_quando_a_automatica_mudar", None)
        if callable(avisar):
            avisar(self.reassert_resolved_outputs)

    def set_feature_opener(self, fn: Callable[[str], int] | None) -> None:
        """Injeta (ou remove, com None) o opener broker-aware da feature 0x05."""
        with self._io_lock:
            self._feature_opener = fn

    def set_abridor_do_handle(
        self, fn: Callable[[str], int | None] | None
    ) -> None:
        """Injeta (ou remove, com None) o abridor do handle: `fn(no)` é o fd `O_RDWR` do broker.

        O nó não se expõe: o fd vem do `open` do broker. `None` do `fn` = sem fd do broker
        (O-FISICO-NUNCA-SE-EXPOE-AO-JOGO-QUE-VESTE-O-COMUM-01). Consultada por `_open_one`.
        """
        with self._io_lock:
            self._abridor_do_handle = fn

    def set_primary_change_observer(
        self, fn: Callable[[str | None, str | None], None] | None
    ) -> None:
        """Injeta (ou remove, com None) quem é AVISADO da troca de primário."""
        with self._io_lock:
            self._primary_change_observer = fn

    def _avisar_troca_de_primario(self, anterior: str | None, novo: str | None) -> None:
        """Chama o observador de troca de primário. Nunca propaga exceção."""
        fn = self._primary_change_observer
        if fn is None:
            return
        try:
            fn(anterior, novo)
        except Exception as exc:
            logger.warning(
                "primary_change_observer_falhou",
                anterior=anterior,
                novo=novo,
                err=str(exc),
            )

    def set_game_authority_provider(
        self, fn: Callable[[], str] | None
    ) -> None:
        """Injeta (ou remove, com None) o provider da autoridade de exibição."""
        with self._io_lock:
            self._game_authority_provider = fn

    def set_quem_segura_o_pad(self, fn: Callable[[], Any] | None) -> None:
        """Injeta (ou remove, com None) o leitor de ``{uniq do físico: jogo}`` (uma varredura)."""
        with self._io_lock:
            self._quem_segura_o_pad = fn

    def set_jogos_nos_pads(self, resposta: dict[str, Any]) -> None:
        """Guarda a resposta por pad da varredura do tique do sinal de jogo, que a abertura usa."""
        jogos = self._jogos_por_alvo(resposta)
        with self._io_lock:
            self._jogo_por_alvo = jogos

    def _jogos_por_alvo(self, resposta: Any) -> dict[str, tuple[int, str]]:
        """``{alvo: (pid, nome)}`` de uma resposta do leitor, com o alvo normalizado."""
        jogos: dict[str, tuple[int, str]] = {}
        if not isinstance(resposta, dict):
            return jogos
        for chave, segurador in resposta.items():
            alvo = self._key_to_uniq(chave) if isinstance(chave, str) else None
            pid = getattr(segurador, "pid", None)
            if alvo is None or not isinstance(pid, int) or pid <= 0:
                continue
            jogos[alvo] = (pid, str(getattr(segurador, "nome", "") or pid))
        return jogos

    def _os_jogos_nos_pads(self) -> dict[str, tuple[int, str]]:
        """Uma varredura do leitor; ``{}`` sem leitor ou quando ele falha."""
        leitor = self._quem_segura_o_pad
        if leitor is None:
            return {}
        try:
            return self._jogos_por_alvo(leitor())
        except Exception as exc:
            logger.debug("quem_segura_o_pad_falhou", err=str(exc))
            return {}

    def _anotar_sem_autor_locked(self, alvo: str, mudou: dict[str, Any]) -> None:
        """A escrita retida espera o autor, que o fio de fundo resolve, nunca o fio que escreveu."""
        self._retido_sem_autor.setdefault(alvo, []).append(dict(mudou))
        if self._fio_dos_autores is not None:
            return
        fio = threading.Thread(
            target=self._resolver_os_autores_em_fundo,
            name="hefesto-autor-da-escrita",
            daemon=True,
        )
        self._fio_dos_autores = fio
        fio.start()

    def _resolver_os_autores_em_fundo(self) -> None:
        """Uma varredura por rajada para todos os pads, fora do laço que entrega a entrada."""
        time.sleep(self._espera_da_rajada_s)
        jogos = self._os_jogos_nos_pads()
        with self._io_lock:
            self._juntar_os_sem_autor_locked(jogos)
            self._fio_dos_autores = None

    def _juntar_os_sem_autor_locked(self, jogos: dict[str, tuple[int, str]]) -> None:
        """Dá a cada escrita que espera o autor o jogo que segura o pad do mesmo alvo."""
        pendentes = self._retido_sem_autor
        self._retido_sem_autor = {}
        for alvo, escritas in pendentes.items():
            if alvo not in self._retained_game_outputs:
                continue
            jogo = jogos.get(alvo)
            pid = jogo[0] if jogo is not None else None
            do_autor = self._retido_por_autor.setdefault(alvo, {}).setdefault(pid, {})
            for escrita in escritas:
                do_autor.update(escrita)

    def _game_wins(self) -> bool:
        """True quando a camada GAME participa do merge (autoridade ≠ 'daemon')."""
        provider = self._game_authority_provider
        if provider is None:
            return True
        try:
            return provider() != "daemon"
        except Exception as exc:
            logger.debug("game_authority_provider_falhou", err=str(exc))
            return True

    def _resolvido_do_daemon(
        self, key: str, *, incluir_coop: bool = True
    ) -> _ResolvidoDoDaemon:
        """As camadas do DAEMON de `key`, sem a GAME e sem a regra de cor única."""
        return self._resolvido_do_uniq(
            self._key_to_uniq(key), incluir_coop=incluir_coop
        )

    def _resolvido_do_uniq(
        self, uniq: str | None, *, incluir_coop: bool = True
    ) -> _ResolvidoDoDaemon:
        """As camadas do DAEMON de `uniq`, sem a GAME e sem a regra de cor única."""
        override = self._desired_by_uniq.get(uniq) if uniq is not None else None
        base = self._desired_default
        self._assentar_mesa_locked()
        auto: _DesiredOutput | None = None
        provider = self._auto_output_provider
        if provider is not None and uniq is not None:
            try:
                auto = provider(uniq)
            except Exception as exc:
                logger.debug(
                    "auto_output_provider_falhou", uniq=uniq, err=str(exc)
                )
                auto = None
            if auto is not None:
                base = _merge_desired(base, auto)
        if uniq is not None:
            base = self._scaled_led(uniq, base)
        resolved = _merge_desired(base, override)
        coop: _DesiredOutput | None = None
        cor_do_numero: tuple[int, int, int] | None = None
        cor_do_plastico: tuple[int, int, int] | None = None
        if uniq is not None:
            if incluir_coop:
                coop = self._desired_coop_by_uniq.get(uniq)
                resolved = _merge_desired(resolved, coop)
            if auto is not None and auto.led is not None:
                automatica = self._scaled_led(uniq, _DesiredOutput(led=auto.led)).led
                do_numero = self._cor_do_numero_do_provider(uniq)
                if self._tom_do_plastico(uniq) is not None and do_numero is not None:
                    cor_do_plastico = automatica
                    cor_do_numero = self._scaled_led(
                        uniq, _DesiredOutput(led=do_numero)
                    ).led
                else:
                    cor_do_numero = automatica
        procedencia: object = DO_GLOBAL
        if auto is not None and auto.led is not None:
            procedencia = DA_PALETA
        if override is not None and override.led is not None:
            procedencia = getattr(self, "_procedencia_da_cor", {}).get(uniq, LEGADO)
        if coop is not None and coop.led is not None:
            procedencia = DA_MAO
        return _ResolvidoDoDaemon(
            resolved, cor_do_numero, procedencia, self._numero_do_slot(uniq),
            cor_do_plastico,
        )

    def _tom_do_plastico(self, uniq: str | None) -> tuple[int, int, int] | None:
        """O tom do plástico de `uniq`, pela companheira do provider — ou None."""
        consulta = getattr(self._auto_output_provider, "tom_do_plastico", None)
        if uniq is None or not callable(consulta):
            return None
        with contextlib.suppress(Exception):
            tom = consulta(uniq)
            if isinstance(tom, tuple) and len(tom) == 3:
                return (int(tom[0]), int(tom[1]), int(tom[2]))
        return None

    def _cor_do_numero_do_provider(self, uniq: str) -> tuple[int, int, int] | None:
        """A cor do número de `uniq` no brilho do perfil, pela companheira."""
        consulta = getattr(self._auto_output_provider, "cor_do_numero", None)
        if not callable(consulta):
            return None
        with contextlib.suppress(Exception):
            cor = consulta(uniq)
            if isinstance(cor, tuple) and len(cor) == 3:
                return (int(cor[0]), int(cor[1]), int(cor[2]))
        return None

    def _numero_do_slot(self, uniq: str | None) -> int | None:
        """O número que `uniq` acende AGORA — ou `None` quando não há resposta."""
        if uniq is None:
            return None
        consulta = getattr(self._auto_output_provider, "numero_do_slot", None)
        if not callable(consulta):
            return None
        with contextlib.suppress(Exception):
            n = consulta(uniq)
            if isinstance(n, int) and not isinstance(n, bool):
                return n
        return None

    def _uniqs_da_mesa_locked(self) -> list[str]:
        """Quem está na mesa da regra de cor única, sem repetir."""
        vistos: list[str] = []

        def _juntar(candidato: object) -> None:
            if isinstance(candidato, str) and candidato and candidato not in vistos:
                vistos.append(candidato)

        fonte = getattr(self._auto_output_provider, "uniqs_da_mesa", None)
        if callable(fonte):
            with contextlib.suppress(Exception):
                for uniq in fonte():
                    _juntar(uniq)
        for uniq in list(self._desired_by_uniq):
            _juntar(uniq)
        for uniq in list(self._desired_coop_by_uniq):
            _juntar(uniq)
        for chave in list(getattr(self, "_handles", {})):
            _juntar(self._key_to_uniq(chave))
        return vistos

    def _mesa_de_cores_locked(self, *, incluir_coop: bool) -> list[PecaDaMesa]:
        """A mesa que a regra de cor única resolve, JÁ NA ORDEM QUE DECIDE: o número do controle
        (`rank` da identidade).

        Sem número, a peça vai ao FIM e a ordem cai no `uniq` (estável). Ordem de `_handles` seria a
        do hotplug e a cor mudaria a cada religada. A cor GLOBAL entra na mesa (`DO_GLOBAL`): cede a
        quem tem identidade, não à irmã também global (D4).
        """
        pecas: list[tuple[int, str, PecaDaMesa]] = []
        for uniq in self._uniqs_da_mesa_locked():
            r = self._resolvido_do_uniq(uniq, incluir_coop=incluir_coop)
            pecas.append((
                _SEM_NUMERO if r.numero is None else r.numero,
                uniq,
                PecaDaMesa(
                    uniq=uniq,
                    pedida=r.saida.led,
                    do_numero=r.cor_do_numero,
                    procedencia=r.procedencia,
                    numero=r.numero,
                    brilho=self._brilho_da_peca_locked(uniq),
                    do_plastico=r.cor_do_plastico,
                ),
            ))
        pecas.sort(key=lambda peca: (peca[0], peca[1]))
        return [peca for _, _, peca in pecas]

    def _com_cor_unica_locked(
        self, key: str, r: _ResolvidoDoDaemon, *, incluir_coop: bool
    ) -> _DesiredOutput:
        """Aplica a regra de cor única (`led_control.cores_sem_colisao`) à saída de `key`.

        Mora no resolvedor, por onde passam todos os escritores de cor e a TELA
        (`resolved_led_for`); a regra `D-DUAS-PECAS-NUNCA-TEM-A-MESMA-COR` foi revogada pela
        D-0909-X (a recusa mora no gesto), sobra o fóssil e o salto ao tom livre. Fica ABAIXO da
        camada GAME (R-20 item 2): deslocar a cor pedida pelo jogo seria mentir.
        """
        if r.saida.led is None:
            return r.saida
        uniq = self._key_to_uniq(key)
        if uniq is None:
            return r.saida
        mesa = self._mesa_de_cores_locked(incluir_coop=incluir_coop)
        cor = cores_sem_colisao(mesa).get(uniq)
        if cor is None or cor == r.saida.led:
            return r.saida
        return replace(r.saida, led=cor)

    def _merged_desired_for_key(
        self, key: str, *, incluir_coop: bool = True
    ) -> _DesiredOutput:
        """Desired efetivo do controle `key`: MERGE POR CAMPO em 5 camadas."""
        uniq = self._key_to_uniq(key)
        resolved = self._com_cor_unica_locked(
            key,
            self._resolvido_do_daemon(key, incluir_coop=incluir_coop),
            incluir_coop=incluir_coop,
        )
        extensao = self._camadas_da_extensao().get(uniq) if uniq is not None else None
        if extensao is not None:
            resolved = _merge_desired(resolved, extensao)
        game = self._game_output_by_uniq.get(uniq) if uniq is not None else None
        if game is not None and self._game_wins():
            resolved = _merge_desired(resolved, game)
        return resolved

    def _assentar_mesa_locked(self) -> None:
        """Apresenta a mesa INTEIRA ao provider antes de numerar alguém (MESA-NO-MEIO-DO-LOTE-01).

        Todo lote resolve várias chaves sob o mesmo `_io_lock` e o provider ADMITE na mesa quem
        pergunta: sem apresentar todos antes, um controle que volta entre dois batimentos era
        numerado com a mesa de três e dois ficavam com o padrão do 1. Barato (sem I/O), uma vez por
        composição de `_handles`; a marca grava ANTES do laço. A ordem é a de `_handles` (primário
        primeiro), nunca a do `frozenset` (R-24).
        """
        atual = frozenset(self._handles)
        if atual == self._mesa_apresentada:
            return
        self._mesa_apresentada = atual
        provider = self._auto_output_provider
        if provider is None:
            return
        for chave in list(self._handles):
            uniq = self._key_to_uniq(chave)
            if uniq is None:
                continue
            with contextlib.suppress(Exception):
                provider(uniq)

    def _scaled_led(self, uniq: str, desired: _DesiredOutput) -> _DesiredOutput:
        """Aplica a escala de brilho por-uniq (R-20 item 2), sob `_io_lock`; devolve SEMPRE um
        objeto novo ao escalar.

        Só sobre a BASE, nunca sobre a cor resolvida (A-BARRA-NAO-ESCURECE-AO-REAPLICAR-01): o fator
        é relativo ao brilho do perfil e o override já chega no brilho dele. Mutar o
        `_desired_default` corromperia o padrão de todo mundo.
        """
        fator = self._led_scale_by_uniq.get(uniq)
        if fator is None or desired.led is None:
            return desired
        base = self._brilho_do_perfil
        para = self._brilho_da_peca_locked(uniq)
        if base is not None and para is not None:
            r, g, b = desired.led
            extras = tuple(
                tom for tom in (self._cor_do_perfil, self._tom_do_plastico(uniq))
                if tom is not None
            )
            return replace(
                desired,
                led=reescalar((int(r), int(g), int(b)), base, para, extras),
            )
        r, g, b = desired.led
        return replace(
            desired,
            led=LedSettings(lightbar=(int(r), int(g), int(b))).apply_brightness(
                fator
            ).lightbar,
        )

    def _clear_layer_locked(self, layer: str) -> None:
        """Solta os campos cuja procedência é `layer`, sob `_io_lock` (R-20): cada camada é limpa
        pelo SEU dono."""
        for uniq, donos in list(self._desired_owner_by_uniq.items()):
            override = self._desired_by_uniq.get(uniq)
            for campo, dono in list(donos.items()):
                if dono != layer:
                    continue
                del donos[campo]
                if override is not None:
                    setattr(override, campo, None)
        self._prune_overrides_locked()

    def _stamp_owner_locked(self, uniq: str, campos: Any, layer: str) -> None:
        """Carimba a procedência dos campos escritos, sob `_io_lock` (R-20).

        O perfil carimbado não tira o que o jogo pintou; o GESTO do usuário (`usuaria`) é a ordem
        mais nova e solta o que o jogo pintou NAQUELES campos até ele pintar de novo (decisão de
        03/10/2026, revoga PERFIL-MANDA-01).
        """
        donos = self._desired_owner_by_uniq.setdefault(uniq, {})
        for campo in campos:
            donos[campo] = layer
        if layer == _LAYER_USER:
            self._o_gesto_solta_o_que_o_jogo_pintou_locked(uniq, tuple(campos))

    def _o_gesto_solta_o_que_o_jogo_pintou_locked(
        self, uniq: str, campos: tuple[str, ...]
    ) -> None:
        """Tira da camada do jogo os campos que o gesto do usuário acabou de escrever."""
        game = self._game_output_by_uniq.get(uniq)
        if game is not None:
            restante = _sem_os_campos(game, frozenset(campos))
            if restante is None:
                self._game_output_by_uniq.pop(uniq, None)
            else:
                self._game_output_by_uniq[uniq] = restante
        lados = [
            ("left" if campo == "trigger_left" else "right")
            for campo in campos
            if campo in ("trigger_left", "trigger_right")
        ]
        if not lados:
            return
        do_jogo = self._game_triggers_by_uniq.get(uniq)
        key = self._key_for_uniq(uniq)
        handle = self._handles.get(key) if key is not None else None
        for lado in lados:
            if do_jogo is not None:
                do_jogo.pop(lado, None)
            if handle is not None:
                atributo = "_raw_trigger_left" if lado == "left" else "_raw_trigger_right"
                with contextlib.suppress(Exception):
                    setattr(handle, atributo, None)
        if do_jogo is not None and not do_jogo:
            self._game_triggers_by_uniq.pop(uniq, None)

    def _pode_defender_locked(self) -> bool:
        """A defesa de exibição (NUMA-03) já pode repintar? Sob `_io_lock`.

        Rate-limit de `DEFEND_DISPLAY_MIN_INTERVAL_S`, em função própria para haver uma conta só do
        relógio.
        """
        agora = time.monotonic()
        return (
            self._defend_last_at is None
            or (agora - self._defend_last_at) >= DEFEND_DISPLAY_MIN_INTERVAL_S
        )

    def _carimbar_procedencia_locked(
        self,
        uniq: str,
        cor: Any,
        declarada: object,
        *,
        deduzir_todos: bool = False,
    ) -> None:
        """Grava PARA QUAL NÚMERO esta cor foi escolhida. Sob `_io_lock`."""
        carimbos = getattr(self, "_procedencia_da_cor", None)
        if carimbos is None:
            carimbos = self._procedencia_da_cor = {}
        if declarada is not None:
            carimbos[uniq] = declarada
            return
        if deduzir_todos and cor is not None and cor == self._desired_default.led:
            carimbos[uniq] = DO_BROADCAST
            return
        numero = self._numero_do_slot(uniq)
        carimbos[uniq] = DA_MAO if numero is None else numero

    def _prune_overrides_locked(self) -> None:
        """Poda overrides/carimbos que ficaram vazios. Sob `_io_lock`."""
        self._desired_by_uniq = {
            uniq: override
            for uniq, override in self._desired_by_uniq.items()
            if any(getattr(override, name) is not None for name in _OUTPUT_FIELDS)
        }
        self._desired_owner_by_uniq = {
            uniq: donos for uniq, donos in self._desired_owner_by_uniq.items() if donos
        }
        self._procedencia_da_cor = {
            uniq: proc
            for uniq, proc in getattr(self, "_procedencia_da_cor", {}).items()
            if getattr(self._desired_by_uniq.get(uniq), "led", None) is not None
        }
        self._brilho_da_cor = {
            uniq: (cor, brilho)
            for uniq, (cor, brilho) in getattr(self, "_brilho_da_cor", {}).items()
            if getattr(self._desired_by_uniq.get(uniq), "led", None) == cor
        }

    def _carimbar_o_brilho_locked(
        self, uniq: str, cor: Any, brilho: float | None
    ) -> None:
        """Guarda o brilho em que a cor da mão do usuário foi mandada. Sob `_io_lock`."""
        carimbos = getattr(self, "_brilho_da_cor", None)
        if carimbos is None:
            carimbos = self._brilho_da_cor = {}
        if brilho is None or cor is None:
            carimbos.pop(uniq, None)
            return
        r, g, b = (int(c) for c in tuple(cor)[:3])
        carimbos[uniq] = ((r, g, b), max(0.0, min(1.0, float(brilho))))

    def _record_desired_locked(self, target_key: str | None, fields: dict[str, Any]) -> None:
        """Grava campos do estado desejado no escopo CERTO. Chamar sob `_io_lock`."""
        if target_key is not None:
            uniq = self._key_to_uniq(target_key)
            if uniq is None:
                logger.debug(
                    "desired_por_controle_sem_mac",
                    key=target_key,
                    campos=sorted(fields),
                )
                return
            override = self._desired_by_uniq.setdefault(uniq, _DesiredOutput())
            for name, value in fields.items():
                setattr(override, name, value)
            self._stamp_owner_locked(uniq, fields, _LAYER_USER)
            if "led" in fields:
                self._carimbar_procedencia_locked(uniq, fields["led"], None)
            return
        for name, value in fields.items():
            setattr(self._desired_default, name, value)
            for override in self._desired_by_uniq.values():
                setattr(override, name, None)
            for donos in self._desired_owner_by_uniq.values():
                donos.pop(name, None)
        self._prune_overrides_locked()


    @staticmethod
    def _enumerate_device_keys() -> list[tuple[str, bytes, bool]]:
        """Retorna `[(key, path, is_edge)]` de TODOS os DualSense plugados, sem duplicar o device
        (seam de teste).

        `key` é o `serial_number` (== MAC) ou, sem serial em USB, o `path`. O mesmo controle em dois
        nós é uma key: vence o cabo (vibração por áudio, som, menos atraso), para a escolha nunca
        ser do sorteio (O-CABO-ASSUME-DO-RADIO-01). A lista vem de `_hidraws_da_sony`, que não
        espera a trava do aparelho USB (a probe do som de um DualSense no cabo a segura por cerca
        de 10 s, medido em 20/11/2026).
        """
        out: list[tuple[str, bytes, bool]] = []
        posicao: dict[str, int] = {}
        for info in _hidraws_da_sony():
            if info.product_id not in DUALSENSE_PIDS:
                continue
            if _is_virtual_hidraw(info.path):
                continue
            serial = info.serial_number
            if not serial and _o_kernel_ainda_cria(info.path):
                continue
            key = serial if serial else info.path.decode("utf-8", "replace")
            entrada = (key, info.path, info.product_id == DUALSENSE_EDGE_PID)
            if key in posicao:
                if _o_cabo_vence(info.path, out[posicao[key]][1]):
                    out[posicao[key]] = entrada
                continue
            posicao[key] = len(out)
            out.append(entrada)
        return out

    def _open_one(self, path: bytes, *, is_edge: bool) -> pydualsense | None:
        """Abre UM controle pelo fd que o broker abriu, sem tocar na permissão do nó do `/dev`.

        O-FISICO-NUNCA-SE-EXPOE-AO-JOGO-QUE-VESTE-O-COMUM-01: a ACL de usuário por milissegundos
        era o `IN_ATTRIB` que dava o físico ao `winebus` do jogo aberto (sessão G2, 23/10/2026).
        Sem fd do broker (CLI, dublê, máquina sem a cura, nó recusado), abre por caminho."""
        fd = _fd_do_broker(self._abridor_do_handle, path.decode("utf-8", "replace"))
        if fd is None:
            return self._abrir_handle_pinado(path, is_edge=is_edge)
        dispositivo = _DispositivoPorFd(fd)
        try:
            return self._abrir_handle_pinado(path, is_edge=is_edge, dispositivo=dispositivo)
        except BaseException:
            with contextlib.suppress(OSError):
                dispositivo.close()
            raise

    def _abrir_handle_pinado(
        self, path: bytes, *, is_edge: bool, dispositivo: _DispositivoPorFd | None = None
    ) -> pydualsense | None:
        """Abre UM controle (pelo `dispositivo` ou por `path`), com a guarda de timeout do init."""
        ds = _PinnedPyDualSense(path, is_edge=is_edge, dispositivo=dispositivo)
        result: list[Exception | None] = []
        entrega = threading.Lock()
        estado = {"terminou": False, "desistido": False}

        def _runner() -> None:
            erro: Exception | None = None
            try:
                ds.init()
            except Exception as exc:
                erro = exc
            with entrega:
                orfao = estado["desistido"]
                if not orfao:
                    estado["terminou"] = True
                    result.append(erro)
            if orfao:
                with contextlib.suppress(Exception):
                    ds.close()
                logger.warning(
                    "pydualsense_init_orfao_fechado — o handle do init que "
                    "estourou o timeout foi fechado pela própria thread",
                    path=path,
                )

        t = threading.Thread(target=_runner, daemon=True, name="hefesto-ds-init")
        t.start()
        t.join(timeout=INIT_TIMEOUT_SEC)
        with entrega:
            desistiu = not estado["terminou"]
            if desistiu:
                estado["desistido"] = True
        if desistiu:
            logger.warning(
                "pydualsense_init_timeout — o init não terminou no prazo "
                "(a abertura do nó ou a soltura do cabo não voltaram)",
                path=path,
                timeout_sec=INIT_TIMEOUT_SEC,
            )
            return None
        exc = result[0] if result else None
        if exc is not None:
            if "No device detected" in str(exc):
                return None
            raise exc
        return ds

    def ouvir_as_aberturas(self, ouvinte: Callable[[], None] | None) -> None:
        """Chama `ouvinte`, de qualquer fio, quando a abertura que a volta deixou em voo abre o
        controle. A que falha e a que o próprio `connect` colhe não chamam: a falha espera o recuo.
        """
        self._ouvinte_das_aberturas = ouvinte

    def falta_abrir_alguem(self) -> bool:
        """Algum controle no disco não abriu na última volta, ou ainda está abrindo?"""
        return self._falta_abrir

    def _abrir_em_fundo(self, abertura: _Abertura, is_edge: bool) -> None:
        try:
            abertura.handle = self._open_one(abertura.path, is_edge=is_edge)
        except Exception as exc:
            abertura.erro = exc
        with self._io_lock:
            abandonada = abertura.abandonada
            deixada_em_voo = abertura.deixada_em_voo
            abertura.pronta.set()
        if abandonada:
            if abertura.handle is not None:
                _fechar_ou_dizer(abertura.handle)
            return
        if not deixada_em_voo or abertura.handle is None:
            return
        ouvinte = self._ouvinte_das_aberturas
        if ouvinte is not None:
            try:
                ouvinte()
            except Exception as exc:
                logger.debug("ouvinte_das_aberturas_falhou", err=str(exc))

    def _abrir_cada_um_no_seu_fio(
        self, pedidos: list[tuple[str, bytes, bool]], trocar: set[str]
    ) -> list[_Abertura]:
        """Abre cada controle no próprio fio e devolve quem já terminou.

        Um `init` preso não segura os outros: quem demora segue em voo, e a que termina depois da
        colheita com o controle aberto toca a volta seguinte. A espera só existe quando há
        abertura nova, e tem teto.
        """
        lancadas = False
        for key, path, is_edge in pedidos:
            with self._io_lock:
                if key in self._opening or (key in self._handles and key not in trocar):
                    continue
                self._opening.add(key)
                abertura = _Abertura(key, path)
                self._abrindo[key] = abertura
            lancadas = True
            threading.Thread(
                target=self._abrir_em_fundo,
                args=(abertura, is_edge),
                name="hefesto-ds-abrir",
                daemon=True,
            ).start()
        if lancadas:
            self._esperar_as_aberturas()
        with self._io_lock:
            return self._colher_as_prontas_locked()

    def _colher_as_prontas_locked(self) -> list[_Abertura]:
        colhidas = [a for a in self._abrindo.values() if a.pronta.is_set()]
        for abertura in colhidas:
            self._abrindo.pop(abertura.key, None)
            self._opening.discard(abertura.key)
        for abertura in self._abrindo.values():
            abertura.deixada_em_voo = True
        return colhidas

    def _dizer_a_falha_da_abertura(self, key: str, erro: str) -> None:
        """Uma linha por chave e por erro novo; a repetição só conta, e a contagem sai na troca."""
        anterior, repeticoes = self._falhas_da_abertura.get(key, ("", 0))
        if erro == anterior:
            self._falhas_da_abertura[key] = (erro, repeticoes + 1)
            return
        self._falhas_da_abertura[key] = (erro, 1)
        logger.info("backend_open_one_failed", key=key, err=erro, repeticoes=repeticoes)

    def _abandonar_as_aberturas_locked(self) -> list[Any]:
        """Ninguém mais colhe o que está em voo. Devolve os handles prontos, a fechar fora."""
        prontos = [a.handle for a in self._colher_as_prontas_locked() if a.handle is not None]
        for abertura in self._abrindo.values():
            abertura.abandonada = True
            self._opening.discard(abertura.key)
        self._abrindo.clear()
        return prontos

    def _esperar_as_aberturas(self) -> None:
        """Até a primeira abertura terminar e as vizinhas assentarem, ou até o teto da volta.

        Sem volta ouvindo (a CLI, o boot), ninguém colhe depois: a espera vai até o fim de cada
        abertura, que o `INIT_TIMEOUT_SEC` limita.
        """
        com_volta = self._ouvinte_das_aberturas is not None
        teto = (
            TETO_DA_ABERTURA_NA_VOLTA_SEC
            if com_volta
            else INIT_TIMEOUT_SEC + FOLGA_DA_ABERTURA_SEM_VOLTA_SEC
        )
        fim = time.monotonic() + teto
        while True:
            with self._io_lock:
                em_voo = list(self._abrindo.values())
            faltam = [a for a in em_voo if not a.pronta.is_set()]
            if not faltam:
                return
            if com_volta and len(faltam) < len(em_voo):
                fim = min(fim, time.monotonic() + JUNTA_AS_ABERTURAS_SEC)
            falta = fim - time.monotonic()
            if falta <= 0:
                return
            faltam[0].pronta.wait(min(falta, JUNTA_AS_ABERTURAS_SEC))

    def connect(self) -> None:
        """Reconcilia os handles abertos com os controles fisicamente plugados; idempotente, é o
        TICK DE HOTPLUG do `reconnect_loop`.

        Controle novo: abre e re-aplica o PERFIL ATIVO; removido: fecha sem vazar e promove o
        próximo a primário; presente por OUTRO nó: troca o handle no mesmo lugar
        (O-CABO-ASSUME-DO-RADIO-01, `_o_no_mudou_locked`).
        """
        self._falta_abrir = False
        want = self._enumerate_device_keys()
        if not want:
            self._falhas_da_abertura.clear()
            with self._io_lock:
                self._close_handles(keep=set())
                self._recompute_primary()
                self._offline = True
                sobras = self._abandonar_as_aberturas_locked()
            for sobra in sobras:
                _fechar_ou_dizer(sobra)
            return

        want_keys = {key for key, _, _ in want}
        caminho_pedido = {key: path for key, path, _ in want}
        for sumiu in set(self._falhas_da_abertura) - want_keys:
            del self._falhas_da_abertura[sumiu]
        with self._io_lock:
            self._close_handles(keep=want_keys)
            existing = set(self._handles)
            trocar = {
                key for key in existing if self._o_handle_se_troca_locked(key, caminho_pedido[key])
            }

        pedidos = [
            (key, path, is_edge)
            for key, path, is_edge in want
            if key not in existing or key in trocar
        ]
        colhidas = self._abrir_cada_um_no_seu_fio(pedidos, trocar)
        new_handles: list[tuple[str, pydualsense]] = []
        trocados: dict[str, str] = {}
        for abertura in colhidas:
            key = abertura.key
            if abertura.erro is not None:
                self._falta_abrir = True
                self._dizer_a_falha_da_abertura(key, str(abertura.erro))
                RELOGIO.marcar(self._key_to_uniq(key), TENTATIVA_FALHOU)
                continue
            handle = abertura.handle
            if handle is None:
                self._falta_abrir = True
                continue
            if caminho_pedido.get(key) != abertura.path:
                self._falta_abrir = self._falta_abrir or key in caminho_pedido
                _fechar_ou_dizer(handle)
                continue
            dup: pydualsense | None = None
            antigo: pydualsense | None = None
            with self._io_lock:
                if key in trocar and self._o_handle_se_troca_locked(key, abertura.path):
                    antigo = self._handles[key]
                    self._handles[key] = handle
                elif key in self._handles:
                    dup = handle
                else:
                    self._handles[key] = handle
            if dup is not None:
                _fechar_ou_dizer(dup)
                continue
            _tocar_o_sino_do_mic()
            if antigo is not None:
                trocados[key] = self._detect_transport(antigo)
                _fechar_ou_dizer(antigo)
                self._levar_ao_mapa_a_posse_que_a_mao_soltou(key, antigo)
                logger.info(
                    "handle_trocado_de_no",
                    uniq=_endereco_mascarado(self._key_to_uniq(key)),
                    antes=trocados[key],
                    agora=self._detect_transport(handle),
                )
            RELOGIO.marcar(
                self._key_to_uniq(key),
                ABERTO,
                transporte=self._detect_transport(handle),
                no=_porta_usb_do_no(abertura.path),
            )
            self._falhas_da_abertura.pop(key, None)
            new_handles.append((key, handle))

        with self._io_lock:
            self._falta_abrir = self._falta_abrir or bool(self._abrindo)

        with self._io_lock:
            self._recompute_primary()
            if self._primary_key in trocados:
                self._religar_o_primario_trocado_locked()
            self._anotar_os_transportes_locked(new_handles, trocados)
            self._offline = not self._handles
            n = max(1, len(self._handles))
            throttle = min(
                REPORT_THREAD_THROTTLE_SEC * n, REPORT_THREAD_THROTTLE_MAX_SEC
            )
            for handle in self._handles.values():
                with contextlib.suppress(Exception):
                    handle._throttle_sec = throttle
                    handle._output_muted = self._output_mute
            self._aplicar_os_pisos_de_escrita_locked()
        novas_bt = 0
        for _key, handle in new_handles:
            with contextlib.suppress(Exception):
                if self._detect_transport(handle) == "bt":
                    novas_bt += 1
        if novas_bt:
            with self._io_lock:
                self._conexoes_bt_novas += novas_bt

        new_keys = {k for k, _ in new_handles}
        with self._io_lock:
            reclaim_candidates = [
                (
                    key,
                    handle,
                    self._sysfs.get(key),
                    self._merged_desired_for_key(key),
                    self._detect_transport(handle),
                )
                for key, handle in self._handles.items()
                if key not in new_keys
            ]
        for key, handle, node, desired, transport in reclaim_candidates:
            with contextlib.suppress(Exception):
                self._esquecer_a_luz_que_o_kernel_perdeu(key, handle, node, desired.led, transport)

        self._refresh_sysfs_leds()
        for key, handle in new_handles:
            with contextlib.suppress(Exception):
                self.assumir_volume_padrao_na_adocao(key, handle)
            _vigiar_o_ps_segurado(self, key, handle)
            self._conhecer_o_firmware(key, handle)
            self._reaplicar_com_as_intensidades(key, handle)
        self.reassert_resolved_outputs()

    def _esquecer_a_luz_que_o_kernel_perdeu(
        self,
        key: str,
        handle: Any,
        node: Any,
        cor: tuple[int, int, int] | None,
        transport: str,
    ) -> bool:
        """A cor lida no nó diverge da resolvida: o nó, o quadro do rádio e o brilho do cabo
        esquecem, e o reassert do mesmo tique repinta. Devolve se esqueceu.

        Nó ilegível ou sem cor resolvida não afirma nada. `should_reclaim_on_wake` só classifica o
        episódio no diário: o wake (o azul do kernel no rádio) ou um escritor de fora.
        """
        from hefesto_dualsense4unix.core.lightbar_reset import should_reclaim_on_wake

        if node is None or cor is None:
            return False
        lida = node.cor_perdida(cor)
        if lida is None:
            return False
        node.invalidate_cache()
        with contextlib.suppress(AttributeError):
            handle._quadro_da_luz = None
            handle._brilho_do_cabo = None
        logger.info(
            "lightbar_perdida_repintada",
            key=key,
            transport=transport,
            lida=lida,
            resolvida=cor,
            wake=should_reclaim_on_wake(transport, cor, lida, KERNEL_DEFAULT_BLUE),
        )
        return True

    def _aplicar_os_pisos_de_escrita_locked(self) -> None:
        """O espaçamento mínimo entre duas escritas de cada controle, por transporte, sob `_io_lock`
        a cada `connect`.

        Cabo: `PISO_DE_ESCRITA_DO_CABO_SEC`, igual para um ou quatro. Rádio:
        `REPORT_THREAD_THROTTLE_SEC x n`, com `n` só os controles do MESMO adaptador, no teto de
        `REPORT_THREAD_THROTTLE_MAX_SEC`. A-VIBRACAO-DO-JOGO-NAO-ESPERA-O-SONO-DA-VOLTA-01.
        """
        radio: dict[str, str] = {}
        for key, handle in self._handles.items():
            if self._detect_transport(handle) == "bt":
                radio[key] = self._key_to_uniq(key) or key
        adaptadores: dict[str, str] = {}
        if radio:
            try:
                from hefesto_dualsense4unix.integrations import radio_da_mesa

                adaptadores = radio_da_mesa.adaptador_por_uniq(sorted(set(radio.values())))
            except Exception as exc:
                logger.debug("adaptador_do_radio_ilegivel", err=str(exc))
        no_adaptador: dict[str, int] = {}
        for uniq in radio.values():
            grupo = adaptadores.get(uniq, "")
            no_adaptador[grupo] = no_adaptador.get(grupo, 0) + 1
        for key, handle in self._handles.items():
            if key in radio:
                grupo = adaptadores.get(radio[key], "")
                piso = min(
                    REPORT_THREAD_THROTTLE_SEC * max(1, no_adaptador[grupo]),
                    REPORT_THREAD_THROTTLE_MAX_SEC,
                )
            else:
                piso = PISO_DE_ESCRITA_DO_CABO_SEC
            handle._piso_de_escrita_sec = piso

    def _close_handles(self, keep: set[str]) -> None:
        """Fecha (e remove) os handles cujas chaves não estão em `keep`."""
        saindo: list[tuple[str, Any]] = []
        for key in [k for k in self._handles if k not in keep]:
            handle = self._handles.pop(key)
            self._segurar_a_volta_pelo_radio_locked(key, handle)
            self._largar_a_camada_da_extensao_locked(self._key_to_uniq(key))
            saindo.append((key, handle))
        _fechar_os_handles_juntos(handle for _key, handle in saindo)
        for key, handle in saindo:
            self._levar_ao_mapa_a_posse_que_a_mao_soltou(key, handle)
        if saindo:
            _tocar_o_sino_do_mic()
        if self._primary_key is not None and self._primary_key not in self._handles:
            self._reservar_o_posto_de_primario(self._primary_key)
            self._primary_key = None


    def _reservar_o_posto_de_primario(self, key: str) -> None:
        """Guarda o posto de primário para `key`, que acabou de cair."""
        self._primario_deposto = (key, self._relogio())
        logger.info("primario_deposto_reservado", key=key, transporte=self._transport)

    def _posto_reservado_de_volta(self) -> str | None:
        """A key do primário deposto, se ele VOLTOU dentro da janela. Senão None.

        Aqui a reserva CADUCA (passou de `PRIMARIO_RESERVA_SEC`, é esquecida); a caducidade é `info`
        para o journal medir o desfecho alternativo. A constante só se decide depois do ensaio.
        """
        reserva = self._primario_deposto
        if reserva is None:
            return None
        key, quando = reserva
        if (
            self._relogio() - quando >= PRIMARIO_RESERVA_SEC
            and not self._o_lugar_do_deposto_espera_locked(key)
        ):
            self._primario_deposto = None
            logger.info("primario_reserva_caducou", key=key)
            return None
        if key not in self._handles or key == self._primary_key:
            return None
        return key

    def _o_lugar_do_deposto_espera_locked(self, key: str) -> bool:
        """A reserva do posto passa dos 30 s enquanto a pergunta da vaga diz que espera.

        `D-3009-COM-O-JOGO-O-LUGAR-GUARDADO-ESPERA`: com o jogo na autoridade o posto do P1 espera
        como o lugar guardado; caducar no relógio próprio punha o P2 no vpad do jogador 1. Quem
        decide é `set_espera_do_posto`; ele de volta na mesa também conta.
        """
        pergunta = self._espera_do_posto
        uniq = self._key_to_uniq(key)
        if pergunta is None or uniq is None:
            return False
        try:
            return bool(pergunta(uniq))
        except Exception as exc:
            logger.warning("posto_do_p1_pergunta_falhou", err=str(exc))
            return False

    def _recompute_primary(self) -> None:
        """(Re)elege o primário e re-atrela evdev/transport SÓ quando ele muda. Chamado sob
        `_io_lock`.

        Primário = o controle da CARTA MENOR na mesa (`_quem_senta_no_posto`), sem carta a 1ª chave
        de inserção (O-MODO-XBOX-NAO-E-QUEDA-02). Exceção (COOP-QUE-NAO-DESMONTA-01 / E2a): quem era
        o primário e voltou dentro de `PRIMARIO_RESERVA_SEC` RETOMA o posto, pelo MESMO caminho da
        promoção (refaz `_detect_transport` e o `retarget`). O AVISO sai daqui, antes do `retarget`
        (E1). O deposto que segue na mesa sai com o motor parado: o pad do P1 não fala mais com
        ele, e o zero do jogo iria ao primário novo.
        """
        prev = self._primary_key
        retomada = self._posto_reservado_de_volta()
        if retomada is not None and not self._o_posto_segue_com_o_de_fora_locked():
            self._primary_key, self._posto_vago_de = retomada, None
            self._primario_deposto = None
            logger.info("primario_retomou_o_posto", key=retomada)
        else:
            self._primary_key = self._quem_senta_no_posto(sentado=self._primary_key)
        if self._primary_key is None or self._primary_key == prev:
            return
        self._avisar_troca_de_primario(
            self._key_to_uniq(prev) if prev else None, self.primary_uniq
        )
        if prev is not None and prev in self._handles:
            self.force_rumble_stop(prev)
        self._transport = self._detect_transport(self._handles[self._primary_key])
        self._evdev.retarget(self.primary_uniq)
        self._evdev.refresh_device()
        if self._motion_reader is not None:
            with contextlib.suppress(Exception):
                self._motion_reader.request_reopen("primary_changed")
        if self._evdev.is_available():
            self._evdev.start()
            logger.info("controller_primary_bound", transport=self._transport, with_evdev=True)
        else:
            logger.info(
                "controller_primary_bound",
                transport=self._transport,
                with_evdev=False,
                hint="input pode ficar zerado se kernel hid_playstation capturar evdev",
            )

    def disconnect(self) -> None:
        with contextlib.suppress(Exception):
            self._evdev.stop()
        with self._io_lock:
            sobras = self._abandonar_as_aberturas_locked()
            saindo = [(key, self._handles.pop(key)) for key in list(self._handles)]
            for key, _handle in saindo:
                self._largar_a_camada_da_extensao_locked(self._key_to_uniq(key))
            _fechar_os_handles_juntos([*sobras, *(handle for _key, handle in saindo)])
            for key, handle in saindo:
                self._levar_ao_mapa_a_posse_que_a_mao_soltou(key, handle)
            if self._primary_key is not None:
                self._reservar_o_posto_de_primario(self._primary_key)
            self._primary_key = None
            self._sysfs = {}
        if saindo:
            _tocar_o_sino_do_mic()

    def _refresh_sysfs_leds(self) -> None:
        """(Re)mapeia cada handle ao seu nó LED do kernel (FEAT-DSX-LIGHTBAR-SYSFS-01)."""
        from hefesto_dualsense4unix.core import sysfs_leds

        try:
            by_mac = sysfs_leds.discover()
        except Exception as exc:
            logger.debug("sysfs_leds_discover_falhou", err=str(exc))
            by_mac = {}

        with self._io_lock:
            keys = list(self._handles)
            handles = dict(self._handles)
            prev = self._sysfs
            donos = getattr(self, "_sysfs_donos", {})

        mapping: dict[str, Any] = {}
        for key in keys:
            nk = sysfs_leds.norm_mac(key)
            node = by_mac.get(nk) if nk else None
            if node is not None and node.writable():
                mapping[key] = self._o_mesmo_no(prev.get(key), node, donos.get(key), handles[key])

        uncovered = sorted(k for k in keys if k not in mapping)
        if set(mapping) != set(prev) or uncovered != getattr(
            self, "_led_uncovered_prev", None
        ):
            logger.info(
                "sysfs_led_cobertura",
                cobertos=sorted(mapping),
                sem_no_sysfs=uncovered,
            )
        self._led_uncovered_prev = uncovered

        for key, handle in handles.items():
            with contextlib.suppress(Exception):
                handle._suppress_leds = (
                    key in mapping or self._detect_transport(handle) == "bt"
                )

        def _node_dir(node: Any) -> Any:
            return getattr(node, "indicator_dir", None)

        new_keys = [
            k
            for k in mapping
            if k not in prev or _node_dir(prev[k]) != _node_dir(mapping[k])
        ]
        if new_keys:
            with self._io_lock:
                pode_player = self._pode_escrever_player_leds()
                reasserts = [
                    (key, mapping[key], self._merged_desired_for_key(key))
                    for key in new_keys
                ]
            for key, node, desired in reasserts:
                if desired.led is None:
                    desired = replace(desired, led=KERNEL_DEFAULT_BLUE)
                with contextlib.suppress(Exception):
                    self._repintar_a_luz_de_um(
                        key,
                        handles[key],
                        node,
                        desired,
                        pode_player=pode_player,
                        what="sysfs_no_novo",
                        forcar=True,
                    )

        with self._io_lock:
            self._sysfs = mapping
            self._sysfs_donos = {key: handles[key] for key in mapping}
            self._sysfs_written = {
                key: rgb for key, rgb in self._sysfs_written.items() if key in mapping
            }

    @staticmethod
    def _o_mesmo_no(anterior: Any, novo: Any, dono_anterior: Any, handle: Any) -> Any:
        """O nó do tique anterior quando o handle e os diretórios são os mesmos: a memória dele
        (cor e número) atravessa o tique. Handle novo (a reconexão) ganha o nó novo, sem memória.
        """
        if anterior is None or dono_anterior is not handle:
            return novo
        mesmo = getattr(anterior, "indicator_dir", None) == getattr(
            novo, "indicator_dir", None
        ) and list(getattr(anterior, "player_dirs", ())) == list(getattr(novo, "player_dirs", ()))
        return anterior if mesmo else novo

    def record_sysfs_write(self, key: str, rgb: tuple[int, int, int]) -> None:
        """Registra que NÓS escrevemos `rgb` na classe LED do controle `key`."""
        with self._io_lock:
            self._sysfs_written[key] = (int(rgb[0]), int(rgb[1]), int(rgb[2]))

    def is_connected(self) -> bool:
        with self._io_lock:
            handles = list(self._handles.values())
        return any(bool(getattr(h, "connected", False)) for h in handles)

    def alvos_conectados(self) -> dict[str, str | None]:
        """Os controles conectados AGORA, um por handle: `{key: uniq|None}`."""
        with self._io_lock:
            items = list(self._handles.items())
        return {
            key: self._key_to_uniq(key)
            for key, handle in items
            if bool(getattr(handle, "connected", False))
        }

    def heal_evdev_if_stale(self) -> bool:
        """Watchdog HID x evdev: se o evdev reader ficou preso num node OBSOLETO"""
        if not self._evdev.is_available():
            return False
        if self._evdev.is_stale():
            self._evdev.request_reopen("hid_connected_but_evdev_node_changed")
            return True
        return False

    def read_state(self) -> ControllerState:
        ds = self._ds if self._posto_vago_de is None else self._ds_depois_da_vaga()
        if ds is None:
            return ControllerState(
                **self._carga_do_posto_vago(),
                l2_raw=0,
                r2_raw=0,
                connected=self._posto_vago_de is not None or self._posto_com_o_de_fora,
                transport=self._transport,
                raw_lx=128,
                raw_ly=128,
                raw_rx=128,
                raw_ry=128,
                buttons_pressed=frozenset(),
            )
        self._transport = self._detect_transport(ds)
        battery, carga = self._ler_a_carga_do_posto(ds)
        if self._evdev.is_available():
            snap = self._evdev.snapshot()
            buttons = set(snap.buttons_pressed) | _botoes_do_edge(ds)
            try:
                if bool(getattr(ds.state, "micBtn", False)):
                    buttons.add("mic_btn")
            except AttributeError:
                logger.debug("ds_state_mic_btn_indisponivel_evdev_path", exc_info=True)
            buttons_pressed = frozenset(buttons)
            return ControllerState(
                battery_pct=battery, battery_state=carga,
                l2_raw=snap.l2_raw,
                r2_raw=snap.r2_raw,
                connected=self.is_connected(),
                transport=self._transport,
                raw_lx=snap.lx,
                raw_ly=snap.ly,
                raw_rx=snap.rx,
                raw_ry=snap.ry,
                buttons_pressed=buttons_pressed,
            )
        state = ds.state
        l2_raw = int(getattr(state, "L2_value", 0)) & 0xFF
        r2_raw = int(getattr(state, "R2_value", 0)) & 0xFF
        buttons_fallback = _botoes_do_edge(ds)
        try:
            if bool(getattr(state, "micBtn", False)):
                buttons_fallback = buttons_fallback | {"mic_btn"}
        except AttributeError:
            logger.debug("ds_state_mic_btn_indisponivel_fallback_path", exc_info=True)
        return ControllerState(
            battery_pct=battery, battery_state=carga,
            l2_raw=l2_raw,
            r2_raw=r2_raw,
            connected=self.is_connected(),
            transport=self._transport,
            raw_lx=_centered_stick_to_raw(state.LX),
            raw_ly=_centered_stick_to_raw(state.LY),
            raw_rx=_centered_stick_to_raw(state.RX),
            raw_ry=_centered_stick_to_raw(state.RY),
            buttons_pressed=buttons_fallback,
        )


    def alvo_de_output_ausente(self) -> str | None:
        """MAC (ou key) do alvo de output APONTADO mas fora da mesa; `None` se o alvo é "Todos" ou
        está presente.

        Existe porque `get_output_target_index/uniq` mascaram esse estado e o `_handle_rumble_set`
        precisa recusar com `MOTIVO_ALVO_FORA_DA_MESA` antes de `set_rumble`, no molde da
        NATIVO-RUMBLE-01 (BROADCAST-PROIBIDO-01, Z3-5; redação provisória, a validar pelo usuário).
        Led/gatilho/player guardam o valor no override por-uniq e respondem `"registrado"`
        (MESA-CHEIA-09).
        """
        with self._io_lock:
            alvo = self._output_target_key
            if alvo is None or alvo in self._handles:
                return None
        return self._key_to_uniq(alvo) or alvo

    def _for_each(
        self,
        op: Callable[[pydualsense], None],
        *,
        what: str,
        broadcast: bool = False,
        record: dict[str, Any] | None = None,
    ) -> None:
        """Aplica `op` ao ALVO de output (ou a cada handle aberto, em broadcast)."""
        with self._io_lock:
            target, handles, ausente = _resolver_escopo(
                self._handles, self._output_target_key, broadcast=broadcast
            )
            if record:
                self._record_desired_locked(target, record)
        if ausente is not None:
            logger.info(
                "output_alvo_ausente_noop", op=what, alvo=ausente, guardado=bool(record)
            )
            return
        if not handles:
            logger.debug("output_offline_noop", op=what)
            return
        for key, handle in handles:
            try:
                op(handle)
            except Exception as exc:
                logger.warning("output_handle_failed", op=what, key=key, err=str(exc))
            _acordar_a_volta_de(handle)

    def _for_each_com_key(
        self,
        op: Callable[[pydualsense, str], None],
        *,
        what: str,
        broadcast: bool = False,
    ) -> None:
        """`_for_each` cuja `op` recebe a KEY do handle junto (POR-UNIDADE-01)."""
        with self._io_lock:
            _target, handles, ausente = _resolver_escopo(
                self._handles, self._output_target_key, broadcast=broadcast
            )
        if ausente is not None:
            logger.info("output_alvo_ausente_noop", op=what, alvo=ausente, guardado=False)
            return
        if not handles:
            logger.debug("output_offline_noop", op=what)
            return
        for key, handle in handles:
            try:
                op(handle, key)
            except Exception as exc:
                logger.warning("output_handle_failed", op=what, key=key, err=str(exc))
            _acordar_a_volta_de(handle)

    def suprimir_player_leds(self, ativo: bool) -> bool:
        """Liga/desliga a escrita dos LEDs de JOGADOR. Instrumento de eliminação."""
        self._suprimir_player_leds = bool(ativo)
        logger.info("player_leds_suprimidos", ativo=self._suprimir_player_leds)
        return self._suprimir_player_leds

    def _pode_escrever_player_leds(self) -> bool:
        """False enquanto o instrumento de eliminação estiver ligado."""
        return not getattr(self, "_suprimir_player_leds", False)

    def enviar_release_leds(self, *, uniq: str | None = None) -> dict[str, bool]:
        """Manda o Reset LED state (0x08) SOB DEMANDA. É um INSTRUMENTO (LIGHTBAR-MEDIR-O-0X08-01).

        Escreve pelo handle que o daemon já tem aberto, sem disputar o hidraw. `uniq` restringe a um
        controle; devolve `{key: enviou?}` (vazio = nenhum handle). Fora do caminho automático
        desde 04/08 (LIGHTBAR-BT-CULPADO-01: 7/7 travas dentro da janela de ~3,4 s pós-conexão;
        depois não não trava); a hipótese aberta é que o 0x08 devolve o claim se não vier em cima
        da conexão. Nenhum caminho automático o chama.
        """
        from hefesto_dualsense4unix.core.lightbar_reset import send_release_leds

        with self._io_lock:
            if uniq is not None:
                key = _casar_key(self._handles, uniq)
                alvos = [(key, self._handles[key])] if key is not None else []
            else:
                alvos = list(self._handles.items())
        resultado: dict[str, bool] = {}
        for key, handle in alvos:
            ok = send_release_leds(handle)
            resultado[key] = ok
            logger.info("lightbar_reset_sob_demanda", key=key, enviado=ok)
            if not ok:
                continue
            no = self._sysfs.get(key) if isinstance(self._sysfs, dict) else None
            invalidar = getattr(no, "invalidate_cache", None)
            if callable(invalidar):
                invalidar()
        return resultado

    def repintar_o_cabo_por_sysfs(self) -> dict[str, bool]:
        """Repinta a barra dos DualSense do CABO, ignorando o cache
        (LIGHTBAR-O-CABO-FICOU-DE-FORA-01).

        O irmão `reescrever_lightbar_por_hidraw` só conhece o rádio; o cabo é pintado pela classe
        LED e ninguém o repintava ao renumerar a mesa. O cache do `SysfsLeds` mede a COR e não o
        NÚMERO, por isso é invalidado antes. Devolve `{key: repintado?}` (vazio = nenhum no cabo);
        vale no Modo Nativo (`D-2309-NO-NATIVO-A-LUZ-E-O-NUMERO-SAO-DO-HEFESTO`).
        """
        with self._io_lock:
            do_cabo = [
                key for key, handle in self._handles.items()
                if self._detect_transport(handle) != "bt"
            ]
            for key in do_cabo:
                no = self._sysfs.get(key) if isinstance(self._sysfs, dict) else None
                invalidar = getattr(no, "invalidate_cache", None)
                if callable(invalidar):
                    invalidar()
        if not do_cabo:
            return {}
        self.reassert_resolved_outputs()
        logger.info("repintar_o_cabo_feito", quantos=len(do_cabo), keys=do_cabo)
        return dict.fromkeys(do_cabo, True)

    def consumir_conexoes_bt_novas(self) -> int:
        """Quantas conexões novas pelo RÁDIO desde a última leitura, e zera."""
        with self._io_lock:
            n = self._conexoes_bt_novas
            self._conexoes_bt_novas = 0
            return n

    def consumir_pinturas_de_lightbar(self) -> int:
        """Quantas vezes o produto pintou a barra pelo rádio, e zera."""
        with self._io_lock:
            n = self._pinturas_de_lightbar
            self._pinturas_de_lightbar = 0
            return n

    def nos_hidraw_por_uniq(self) -> dict[str, str]:
        """`{uniq: /dev/hidrawN}` dos DualSense abertos AGORA (só leitura), o endereço da sonda de
        `/proc` (ESCRITOR-CRU-01).

        Handle sem MAC ou com path de libusb fica de fora.
        """
        with self._io_lock:
            keys = list(self._handles)
        saida: dict[str, str] = {}
        for key in keys:
            uniq = self._key_to_uniq(key)
            if uniq is None:
                continue
            no = self.hidraw_path(uniq)
            if no:
                saida[uniq] = no
        return saida

    def reescrever_lightbar_por_hidraw(self) -> dict[str, bool]:
        """Repinta cor E número de jogador em TODOS os DualSense do rádio (GATILHO-DA-COR-01);
        `{key: escreveu?}`, best-effort por handle.

        Escrita AVULSA com report montado por nós (sem `RELEASE_LEDS`, sem SETUP/BRILHO, vibração
        nem áudio), então `_suppress_leds` segue True e o keepalive LED-neutro
        (LIGHTBAR-BT-NEVER-01). Em TODOS, porque a rajada da Steam repinta todo mundo. O Modo Nativo
        ESCREVE (`D-2309-NO-NATIVO-A-LUZ-E-O-NUMERO-SAO-DO-HEFESTO`, STEAM-NO-FISICO-01).
        INCONDICIONAL: o `multi_intensity` mostra o valor pedido, não o aceso, então sem cache nem
        dedup. Cor e número vêm do `_merged_desired_for_key`; sem cor, o azul-default do kernel.
        """
        with self._io_lock:
            pode_player = self._pode_escrever_player_leds()
            alvos = [
                (key, handle, self._merged_desired_for_key(key))
                for key, handle in self._handles.items()
                if self._detect_transport(handle) == "bt"
            ]
        resultado: dict[str, bool] = {}
        for key, handle, desired in alvos:
            ok, cor, players = _barra_e_numero_na_vez(
                self, key, handle, desired, pode_player=pode_player, nome="gatilho_da_cor"
            )
            resultado[key] = ok
            logger.info(
                "gatilho_da_cor_escrito",
                key=key,
                cor=cor,
                players=players,
                numero=numero_do_desenho(players) if players is not None else None,
                enviado=ok,
            )
        return resultado

    def _escrever_barra_e_numero_bt(
        self,
        key: str,
        handle: Any,
        desired: _DesiredOutput,
        *,
        pode_player: bool,
        nome: str,
    ) -> tuple[bool, tuple[int, int, int], tuple[bool, ...] | None]:
        """Escreve o `0x31` MÍNIMO (cor, número e brilho dele) num handle do rádio.

        Corpo comum ao gatilho do fim da sequência e à vigia do sequestro
        (`reafirmar_barra_e_numero`); `nome` prefixa os avisos. Não loga o sucesso (quem chama
        decide a cadência). O quadro inteiro fica em `_quadro_da_luz`, memória do
        `_repintar_a_luz_de_um`.
        """
        from hefesto_dualsense4unix.core.lightbar_gatilho import (
            build_bt_lightbar_report,
        )

        cor = desired.led if desired.led is not None else KERNEL_DEFAULT_BLUE
        players = desired.player_leds if pode_player else None
        brilho = desired.player_led_brightness if pode_player else None
        if brilho is not None:
            with contextlib.suppress(Exception):
                handle._brilho_das_luzes = int(brilho)
        ok = False
        try:
            report = build_bt_lightbar_report(cor, players, brilho_das_luzes=brilho)
            escritor = getattr(handle, "writeReport", None)
            if callable(escritor):
                escrito = escritor(list(report))
            else:
                device = getattr(handle, "device", handle)
                escrito = device.write(report)
            ok = _a_cor_saiu(handle, cor, _escrita_completa(escrito, len(report)), True)
            with contextlib.suppress(Exception):
                handle._quadro_da_luz = (cor, players, brilho) if ok else None
            if not ok:
                logger.warning(
                    f"{nome}_escrita_curta",
                    key=key,
                    pedidos=len(report),
                    saidos=_bytes_que_sairam(escrito),
                )
        except Exception as exc:
            logger.warning(f"{nome}_falhou", key=key, err=str(exc))
        return ok, cor, players

    def reafirmar_barra_e_numero(self, uniqs: Iterable[str]) -> dict[str, bool]:
        """Reescreve a BARRA e o NÚMERO destes controles, e só isso: o vigia do sequestro, que
        escreve SEMPRE (`forcar`).

        No rádio não passa o nó: com a Steam no hidraw a classe LED não muda a barra.
        """
        alvos_uniq = {u for u in (self._key_to_uniq(x) for x in uniqs) if u}
        with self._io_lock:
            pode_player = self._pode_escrever_player_leds()
            alvos = []
            for key, handle in self._handles.items():
                if self._key_to_uniq(key) not in alvos_uniq:
                    continue
                radio = self._detect_transport(handle) == "bt"
                no = (
                    self._sysfs.get(key)
                    if isinstance(self._sysfs, dict) and not radio
                    else None
                )
                alvos.append(
                    (key, handle, no, radio, self._merged_desired_for_key(key))
                )
        resultado: dict[str, bool] = {}
        pedidos = [
            (key, radio, self._repintar_a_luz_de_um_em_futuro(
                key,
                handle,
                no,
                desired,
                pode_player=pode_player,
                what="vigia_do_sequestro",
                forcar=True,
                apesar_do_mudo=True,
            ))
            for key, handle, no, radio, desired in alvos
        ]
        for key, radio, futuro in pedidos:
            try:
                repintada = futuro.result()
            except Exception:
                repintada = None
            ok, cor, players = repintada if repintada else (False, None, None)
            resultado[key] = ok
            logger.debug(
                "vigia_do_sequestro_reafirmou",
                key=key,
                transporte="bt" if radio else "cabo",
                cor=cor,
                players=players,
                enviado=ok,
            )
        return resultado

    def _repintar_a_luz_de_um(
        self,
        key: str,
        handle: Any,
        no: Any,
        desired: _DesiredOutput,
        *,
        pode_player: bool,
        what: str,
        verify: bool = False,
        forcar: bool = False,
        apesar_do_mudo: bool = False,
        agora: bool = False,
    ) -> tuple[bool, tuple[int, int, int] | None, tuple[bool, ...] | None]:
        """A cor e o número RESOLVIDOS de UM controle, pela rota que o alcança
        (A-COR-E-O-NUMERO-DO-PERFIL-CHEGAM-POR-TODA-ROTA-01).

        Dono único da repintura (vigia, `reassert_resolved_outputs`, `set_output_mute(False)`, nó
        novo). Com o escritor da luz do handle vai para a fila dele e devolve `(True, cor, número)`
        do pedido; `agora` é de quem usa o que o aparelho aceitou (o vigia). Cabo: o nó (`verify`
        quando pedido) ou o fluxo do pydualsense, mais o brilho das luzes. Rádio: o nó, se houver, e
        o `0x31` estreito (brilho no mesmo quadro); quadro igual ao último inteiro não sai de novo,
        e `forcar` ignora a memória. Modo Nativo: sem `0x31`, salvo `apesar_do_mudo`.
        """
        agora_ou_depois = partial(
            _repintar_agora, self, key, handle, no, desired,
            pode_player=pode_player, what=what, verify=verify, forcar=forcar,
            apesar_do_mudo=apesar_do_mudo,
        )
        escritor = _escritor_da_luz_de(handle)
        if escritor is None:
            repintada: tuple[bool, tuple[int, int, int] | None, tuple[bool, ...] | None]
            repintada = agora_ou_depois()
            return repintada
        if agora:
            repintada = escritor.agora(agora_ou_depois)
            return repintada
        escritor.pedir(
            "repintar",
            {
                "backend": self, "key": key, "handle": handle, "no": no, "desired": desired,
                "pode_player": pode_player, "what": what, "verify": verify,
                "forcar": forcar, "apesar_do_mudo": apesar_do_mudo,
            },
            _rodar_a_repintura,
            _juntar_as_repinturas,
        )
        return True, desired.led, desired.player_leds if pode_player else None

    def _repintar_a_luz_de_um_em_futuro(
        self,
        key: str,
        handle: Any,
        no: Any,
        desired: _DesiredOutput,
        *,
        pode_player: bool,
        what: str,
        forcar: bool = False,
        apesar_do_mudo: bool = False,
    ) -> Future[Any]:
        """A repintura de :meth:`_repintar_a_luz_de_um` pela fila do controle, com o resultado
        `(ok, cor, número)` num `Future` que se resolve quando a escrita sai (``None``: o
        escritor fechou). Sem escritor, escreve na hora."""
        escritor = _escritor_da_luz_de(handle)
        if escritor is None:
            return _futuro_pronto(_repintar_agora(
                self, key, handle, no, desired, pode_player=pode_player, what=what,
                verify=False, forcar=forcar, apesar_do_mudo=apesar_do_mudo,
            ))
        futuro: Future[Any] = Future()
        escritor.pedir(
            "repintar",
            {
                "backend": self, "key": key, "handle": handle, "no": no, "desired": desired,
                "pode_player": pode_player, "what": what, "verify": False,
                "forcar": forcar, "apesar_do_mudo": apesar_do_mudo,
            },
            _rodar_a_repintura,
            _juntar_as_repinturas,
            futuro,
        )
        return futuro

    def _repintar_a_luz_de_um_agora(
        self,
        key: str,
        handle: Any,
        no: Any,
        desired: _DesiredOutput,
        *,
        pode_player: bool,
        what: str,
        verify: bool,
        forcar: bool,
        apesar_do_mudo: bool,
    ) -> tuple[bool, tuple[int, int, int] | None, tuple[bool, ...] | None]:
        """O corpo da repintura, no fio de quem o roda (o escritor ou quem pediu `agora`)."""
        self._repinturas_da_luz += 1
        if forcar and no is not None:
            with contextlib.suppress(Exception):
                no.invalidate_cache()
        if forcar:
            with contextlib.suppress(AttributeError):
                handle._brilho_do_cabo = None
        players = desired.player_leds if pode_player else None
        if self._detect_transport(handle) == "bt":
            cor_do_radio = desired.led if desired.led is not None else KERNEL_DEFAULT_BLUE
            brilho = desired.player_led_brightness if pode_player else None
            if not forcar and getattr(handle, "_quadro_da_luz", None) == (
                cor_do_radio,
                players,
                brilho,
            ):
                return True, cor_do_radio, players
            if no is not None:
                ok_no = self._escrever_a_luz_no_no(
                    key, no, desired.led, players, verify=verify, what=what
                )
            else:
                ok_no = False
            mudo = self._output_mute or getattr(handle, "_output_muted", False)
            if mudo and not apesar_do_mudo:
                return ok_no, cor_do_radio, players
            return self._escrever_barra_e_numero_bt(
                key, handle, desired, pode_player=pode_player, nome=what
            )
        if no is not None:
            ok = self._escrever_a_luz_no_no(
                key, no, desired.led, players, verify=verify, what=what
            )
        else:
            ok = self._escrever_a_luz_no_fluxo(key, handle, desired.led, players, what=what)
        self._levar_o_brilho_das_luzes(key, handle, desired.player_led_brightness, what=what)
        return ok, desired.led, players

    def _escrever_a_luz_no_no(
        self,
        key: str,
        no: Any,
        cor: tuple[int, int, int] | None,
        players: tuple[bool, ...] | None,
        *,
        verify: bool,
        what: str,
    ) -> bool:
        """Cor e número pela classe LED do kernel; `verify` relê antes de pular."""
        ok = True
        try:
            if cor is not None:
                escreveu = no.set_rgb(*cor, verify=True) if verify else no.set_rgb(*cor)
                if _a_cor_saiu(self._handles.get(key), cor, bool(escreveu), False):
                    self.record_sysfs_write(key, cor)
                ok = bool(escreveu) and ok
            if players is not None:
                verificado = getattr(no, "set_players_verified", None) if verify else None
                escreveu = (
                    verificado(players) if callable(verificado) else no.set_players(players)
                )
                ok = bool(escreveu) and ok
        except Exception as exc:
            logger.warning(f"{what}_no_falhou", key=key, err=str(exc))
            ok = False
        return ok

    @staticmethod
    def _escrever_a_luz_no_fluxo(
        key: str,
        handle: Any,
        cor: tuple[int, int, int] | None,
        players: tuple[bool, ...] | None,
        *,
        what: str,
    ) -> bool:
        """Cor e número no estado do pydualsense: a rota do cabo sem nó gravável; o que o handle já
        tem não se reescreve."""
        from pydualsense.enums import PlayerID

        try:
            luz = handle.light
            if cor is not None and getattr(luz, "TouchpadColor", None) != tuple(cor):
                luz.setColorI(*cor)
            if players is not None:
                numero = PlayerID(sum(1 << i for i, b in enumerate(players) if b))
                if getattr(luz, "playerNumber", None) != numero:
                    luz.playerNumber = numero
        except Exception as exc:
            logger.warning(f"{what}_fluxo_falhou", key=key, err=str(exc))
            return False
        return True


    def pintar_lightbar_sem_lembrar(self, rgb: tuple[int, int, int]) -> int:
        """Pinta `rgb` em TODOS os controles SEM tocar no estado desejado."""
        with self._io_lock:
            quantos = len(self._handles)
        if not quantos:
            return 0
        r, g, b = rgb
        self._for_each_led(
            sysfs_op=lambda node: node.set_rgb(r, g, b),
            pydual_op=lambda h: h.light.setColorI(r, g, b),
            what="aviso_de_modo",
            broadcast=True,
            rgb=(r, g, b),
            juntar=False,
        )
        return quantos

    def restaurar_lightbar_do_perfil(self) -> int:
        """Devolve a TODOS os controles a cor que o perfil resolve. AVISO-DE-MODO-01."""
        with self._io_lock:
            itens = [
                (key, handle, self._sysfs.get(key), self._merged_desired_for_key(key).led)
                for key, handle in self._handles.items()
            ]
        devolvidos = 0
        for key, handle, node, cor in itens:
            alvo = cor if cor is not None else KERNEL_DEFAULT_BLUE
            try:
                ok = self._write_partial_output(
                    handle,
                    node,
                    _DesiredOutput(led=alvo),
                    what="aviso_de_modo_devolve",
                )
            except Exception as exc:
                logger.warning("aviso_de_modo_devolve_falhou", key=key, err=str(exc))
                continue
            if ok:
                devolvidos += 1
        logger.debug("aviso_de_modo_devolvido", controles=devolvidos, de=len(itens))
        return devolvidos

    def piscar_aviso_de_modo(
        self,
        rgb: tuple[int, int, int],
        *,
        vezes: int = AVISO_PISCADAS,
        aceso_s: float = AVISO_ACESO_S,
        apagado_s: float = AVISO_APAGADO_S,
    ) -> int:
        """Pisca `vezes` rápido na cor do modo novo e DEVOLVE a cor anterior."""
        alcancados = 0
        try:
            for volta in range(max(1, vezes)):
                escritas = self.pintar_lightbar_sem_lembrar(rgb)
                if volta == 0:
                    alcancados = escritas
                if not escritas:
                    break
                time.sleep(aceso_s)
                self.pintar_lightbar_sem_lembrar(AVISO_APAGADO)
                time.sleep(apagado_s)
        finally:
            self.restaurar_lightbar_do_perfil()
        return alcancados

    def _for_each_led(
        self,
        *,
        sysfs_op: Callable[[Any], bool],
        pydual_op: Callable[[pydualsense], None],
        what: str,
        broadcast: bool = False,
        record: dict[str, Any] | None = None,
        rgb: tuple[int, int, int] | None = None,
        players: tuple[bool, bool, bool, bool, bool] | None = None,
        juntar: bool = True,
    ) -> None:
        """Aplica um output de LED ao ALVO, preferindo a rota sysfs do kernel. Cada controle recebe
        o pedido na fila da luz dele e o chamador volta sem esperar a escrita; quem lê o nó logo
        depois espera a fila (`_EscritorDaLuz.esperar`)."""
        with self._io_lock:
            target, items, ausente = _resolver_escopo(
                self._handles, self._output_target_key, broadcast=broadcast
            )
            if record:
                self._record_desired_locked(target, record)
            sysfs_map = dict(self._sysfs)
        if ausente is not None:
            logger.info(
                "output_alvo_ausente_noop", op=what, alvo=ausente, guardado=bool(record)
            )
            return
        if not items:
            logger.debug("output_offline_noop", op=what)
            return
        for key, handle in items:
            _led_pela_fila(
                self, key, handle, sysfs_map.get(key), sysfs_op, pydual_op, what, rgb, players,
                juntar=juntar,
            )


    @staticmethod
    def _apply_trigger(handle: pydualsense, side: Side, effect: TriggerEffect) -> None:
        trigger = handle.triggerL if side == "left" else handle.triggerR
        trigger.mode = PyDualSenseController._coerce_mode(effect.mode)
        for idx, value in enumerate(effect.forces):
            trigger.setForce(idx, value)
        _acordar_a_volta_de(handle)

    def _reapply_desired(self, key: str, handle: pydualsense) -> None:
        """Re-aplica o estado desejado DESTE controle num handle recém-aberto (PERFIL-01 / 4P-01).

        Aplica o MERGE POR CAMPO do default com o override por-uniq da `key` certa. Reconexão no
        meio do jogo (REPLICA-03): a camada game e os blocos crus de gatilho são re-pendurados. O
        mudo do mic também (MIC-BT-DONO-01), FORA do `_write_partial_output`, onde `None` é "herda"
        e aqui é "devolvo ao kernel".
        """
        with self._io_lock:
            node = self._sysfs.get(key)
            desired = self._merged_desired_for_key(key)
            uniq = self._key_to_uniq(key)
            game_triggers = (
                dict(self._game_triggers_by_uniq.get(uniq, {}))
                if uniq is not None
                else {}
            )
            mic_mudo = self._mic_mute_by_uniq.get(uniq) if uniq is not None else None
            haptica_de_audio = uniq is not None and uniq in self._haptica_de_audio_por_uniq
        definir_a_haptica = getattr(handle, "set_haptica_de_audio", None)
        if callable(definir_a_haptica):
            with contextlib.suppress(Exception):
                definir_a_haptica(haptica_de_audio)
        for side, block in game_triggers.items():
            attr = "_raw_trigger_left" if side == "left" else "_raw_trigger_right"
            with contextlib.suppress(Exception):
                setattr(handle, attr, block)
        if mic_mudo is not None:
            tomar = getattr(handle, "set_microphone_mute", None)
            if callable(tomar):
                try:
                    tomar(mic_mudo)
                except Exception as exc:
                    logger.warning(
                        "mic_posse_no_hotplug_falhou", key=key, err=str(exc)
                    )
                else:
                    logger.info("mic_posse_rependurada", key=key, mudo=mic_mudo)
            else:
                logger.debug("mic_posse_handle_sem_api", key=key)
        self._write_partial_output(
            handle, node, desired, what="reapply_perfil_no_hotplug"
        )

    def _pintar_por_hidraw_bt(
        self,
        key: str | None,
        handle: pydualsense,
        *,
        rgb: tuple[int, int, int] | None,
        players: tuple[bool, bool, bool, bool, bool] | None,
        what: str,
        brilho_das_luzes: int | None = None,
    ) -> bool:
        """A SEGUNDA rota da lightbar por rádio, em regime (ROTA-BT-EM-REGIME-01); True se escreveu,
        False fora do rádio/sem valor/sem `seq`.

        Com a Steam viva o `sysfs` não muda a barra e o `0x31` no hidraw sim; é o
        `build_bt_lightbar_report` avulso e estreito do GATILHO-DA-COR-01, nunca religar o LED no
        `report_thread` (LIGHTBAR-BT-KEEPALIVE-01). `_suppress_leds` não muda; cabo não muda. O
        brilho das luzes de número vai no MESMO quadro
        (`D-2409-AS-LUZES-DE-NUMERO-TEM-TRES-BRILHOS`), pois cada report no rádio custa duas fatias.
        """
        if rgb is None and players is None and brilho_das_luzes is None:
            return False
        if self._detect_transport(handle) != "bt":
            return False
        escritor = getattr(handle, "writeReport", None)
        if not callable(escritor):
            return False
        from hefesto_dualsense4unix.core.lightbar_gatilho import (
            build_bt_lightbar_report,
        )

        try:
            _a_cor_saiu(handle, rgb, _escreveu_inteiro(escritor, build_bt_lightbar_report(
                rgb, players, brilho_das_luzes=brilho_das_luzes)), True)
        except Exception as exc:
            logger.debug("lightbar_hidraw_bt_falhou", op=what, key=key, err=str(exc))
            return False
        quadro = None
        if rgb is not None and players is not None:
            quadro = (tuple(rgb), tuple(players), brilho_das_luzes)
        with contextlib.suppress(Exception):
            handle._quadro_da_luz = quadro
        with self._io_lock:
            self._pinturas_de_lightbar += 1
        logger.debug(
            "lightbar_hidraw_bt_escrito",
            op=what,
            key=key,
            cor=rgb,
            player=players,
            brilho_das_luzes=brilho_das_luzes,
        )
        return True

    def _levar_o_brilho_das_luzes(
        self,
        key: str | None,
        handle: Any,
        degrau: int | None,
        *,
        what: str,
        o_radio_ja_leva: bool = False,
    ) -> bool:
        """Leva o brilho das luzes de número a UM controle, no cabo e no rádio."""
        if degrau is None or not self._pode_escrever_player_leds():
            return False
        with contextlib.suppress(Exception):
            handle._brilho_das_luzes = int(degrau)
        radio = self._detect_transport(handle) == "bt"
        if radio and o_radio_ja_leva:
            return False
        if radio:
            return self._pintar_por_hidraw_bt(
                key, handle, rgb=None, players=None, what=what,
                brilho_das_luzes=degrau,
            )
        escritor = getattr(handle, "writeReport", None)
        if not callable(escritor):
            return False
        if getattr(handle, "_brilho_do_cabo", None) == int(degrau):
            return True
        from hefesto_dualsense4unix.core.lightbar_gatilho import (
            build_usb_lightbar_report,
        )

        report = build_usb_lightbar_report(None, None, brilho_das_luzes=degrau)
        try:
            escrito = escritor(list(report))
        except Exception as exc:
            logger.debug("brilho_das_luzes_cabo_falhou", op=what, key=key, err=str(exc))
            return False
        ok = _escrita_completa(escrito, len(report))
        with contextlib.suppress(AttributeError):
            handle._brilho_do_cabo = int(degrau) if ok else None
        logger.debug(
            "brilho_das_luzes_cabo_escrito", op=what, key=key, degrau=degrau, ok=ok
        )
        return ok

    def _write_partial_output(
        self,
        handle: pydualsense,
        node: Any,
        out: _DesiredOutput,
        *,
        what: str,
        agora: bool = False,
    ) -> bool:
        """Escreve os campos NÃO-None de `out` em UM handle. Devolve se DEU CERTO.

        Gatilho e LED do mic só mexem no estado do handle e saem aqui. A luz (cor, número, brilho:
        o sysfs do LED, o `brightness` lido e o report direto do rádio) vai ao escritor do handle,
        fora do fio de quem chama, e este devolve `True` quando o pedido foi aceito. `agora` é de
        quem usa o resultado fora do laço asyncio: escoa a fila do controle e escreve no fio de quem
        chama. Do laço, o resultado vem por :meth:`_write_partial_output_em_futuro`.
        """
        luz = self._preparar_a_saida(handle, out, what=what)
        if isinstance(luz, bool):
            return luz
        escritor = _escritor_da_luz_de(handle)
        if escritor is None or agora:
            return bool(
                _na_vez_da_luz(
                    handle, partial(_escrever_a_luz_do_quadro, self, handle, node, luz, what)
                )
            )
        escritor.pedir(
            "quadro",
            {"backend": self, "handle": handle, "node": node, "luz": luz, "what": what},
            _rodar_o_quadro,
            _juntar_os_quadros,
        )
        _acordar_a_volta_de(handle)
        return True

    def _preparar_a_saida(
        self, handle: pydualsense, out: _DesiredOutput, *, what: str
    ) -> _DesiredOutput | bool:
        """O gatilho e o LED do mic de `out` no estado do handle; devolve a luz que falta escrever,
        ou o desfecho (`False` falhou, `True` sem luz a escrever)."""
        try:
            if out.trigger_left is not None:
                self._apply_trigger(handle, "left", out.trigger_left)
            if out.trigger_right is not None:
                self._apply_trigger(handle, "right", out.trigger_right)
            if out.mic_led is not None:
                _escrever_led_do_mic(handle, out.mic_led)
        except Exception as exc:
            logger.warning("reapply_perfil_no_hotplug_falhou", op=what, err=str(exc))
            _acordar_a_volta_de(handle)
            return False
        if out.led is None and out.player_leds is None and out.player_led_brightness is None:
            _acordar_a_volta_de(handle)
            return True
        return _DesiredOutput(
            led=out.led,
            player_leds=out.player_leds,
            player_led_brightness=out.player_led_brightness,
        )

    def _write_partial_output_em_futuro(
        self, handle: pydualsense, node: Any, out: _DesiredOutput, *, what: str
    ) -> Future[Any]:
        """:meth:`_write_partial_output` sem escrever no fio de quem chama: a luz vai à fila do
        controle (junta ao quadro que espera) e o `Future` recebe se deu certo quando a escrita sai.
        Sem escritor, escreve na hora.
        O-PEDIDO-DE-LUZ-DO-UDP-E-DA-EXTENSAO-NAO-ESCREVE-NO-FIO-DO-LACO-01.
        """
        luz = self._preparar_a_saida(handle, out, what=what)
        if isinstance(luz, bool):
            return _futuro_pronto(luz)
        escritor = _escritor_da_luz_de(handle)
        if escritor is None:
            return _futuro_pronto(_escrever_a_luz_do_quadro(self, handle, node, luz, what))
        futuro: Future[Any] = Future()
        escritor.pedir(
            "quadro",
            {"backend": self, "handle": handle, "node": node, "luz": luz, "what": what},
            _rodar_o_quadro,
            _juntar_os_quadros,
            futuro,
        )
        _acordar_a_volta_de(handle)
        return futuro

    def set_trigger(self, side: Side, effect: TriggerEffect) -> None:
        campo = "trigger_left" if side == "left" else "trigger_right"
        self._for_each(
            lambda h: self._apply_trigger(h, side, effect),
            what="set_trigger",
            record={campo: effect},
        )

    def set_trigger_em_todos(
        self, side: Side, effect: TriggerEffect
    ) -> dict[str, ResultadoDeSaida]:
        """O «Em todos» da aba Gatilhos: o efeito em CADA controle aberto
        (O-EM-TODOS-DO-GATILHO-CHEGA-A-CADA-CONTROLE-DA-MESA-01).

        Escreve em todos os handles (ignora o destino da aba Conexões), grava o padrão e nivela os
        overrides, e solta o que o jogo pintou naquele lado. Devolve `{mac:
        "escreveu"|"registrado"|"falhou"}`; handle sem MAC escreve e não entra.
        """
        campo = "trigger_left" if side == "left" else "trigger_right"
        with self._io_lock:
            _alvo, handles, _ausente = _resolver_escopo(
                self._handles, self._output_target_key, broadcast=True
            )
            self._record_desired_locked(None, {campo: effect})
            alvos: list[tuple[str, Any, str | None]] = []
            for key, handle in handles:
                uniq = self._key_to_uniq(key)
                if uniq is not None:
                    self._o_gesto_solta_o_que_o_jogo_pintou_locked(uniq, (campo,))
                alvos.append((key, handle, uniq))
            muted = self._output_mute
        palavras: dict[str, ResultadoDeSaida] = {}
        for key, handle, uniq in alvos:
            palavra: ResultadoDeSaida = "registrado" if muted else "escreveu"
            try:
                self._apply_trigger(handle, side, effect)
            except Exception as exc:
                logger.warning(
                    "output_handle_failed", op="set_trigger_em_todos", key=key, err=str(exc)
                )
                palavra = "falhou"
            if uniq is not None:
                palavras[uniq] = palavra
        return palavras

    @staticmethod
    def _quadro_que_solta_os_gatilhos(desligado: TriggerEffect, *, radio: bool) -> bytearray:
        """O report que só solta os dois gatilhos: `flag0` `0x04|0x08` e os dois blocos em Off; o
        resto sai sem autorização, e o firmware conserva a luz, o som e a vibração que tinha."""
        common = bytearray(rep.COMMON_LEN)
        common[0] = rep.VALID_FLAG0_RIGHT_TRIGGER_FFB | rep.VALID_FLAG0_LEFT_TRIGGER_FFB
        bloco = bloco_do_gatilho(int(desligado.mode), desligado.forces)
        common[10 : 10 + GAME_TRIGGER_BLOCK_LEN] = bloco
        common[21 : 21 + GAME_TRIGGER_BLOCK_LEN] = bloco
        return rep.build_bt_report(common, seq=0) if radio else rep.build_usb_report(common)

    def soltar_os_gatilhos(self) -> dict[str, bool]:
        """Quem solta o controle solta o gatilho de TODOS
        (QUEM-SOLTA-O-CONTROLE-SOLTA-O-GATILHO-DE-TODOS-01).

        Em cada handle aberto, sem olhar o destino da aba Conexões: tira o bloco cru do jogo, arma
        Off nos dois lados e escreve na hora o report só dos gatilhos pelo escritor do próprio
        handle (o `writeReport` carimba o `seq` e o CRC do rádio). Não grava desejo nem override:
        soltar não é escolha de ninguém. Sob o mudo do Modo Nativo não escreve: o jogo é o dono.
        Devolve `{key: o quadro saiu inteiro}`.
        """
        from hefesto_dualsense4unix.core.trigger_effects import build_from_name

        desligado = build_from_name("Off", [])
        with self._io_lock:
            if self._output_mute:
                logger.info("gatilhos_nao_soltos_sob_o_mudo", controles=len(self._handles))
                return {}
            alvos = list(self._handles.items())
        resultado: dict[str, bool] = {}
        for key, handle in alvos:
            ok = False
            try:
                handle._raw_trigger_left = None
                handle._raw_trigger_right = None
                self._apply_trigger(handle, "left", desligado)
                self._apply_trigger(handle, "right", desligado)
                handle._geracao_da_saida = getattr(handle, "_geracao_da_saida", 0) + 1
                quadro = self._quadro_que_solta_os_gatilhos(
                    desligado, radio=self._detect_transport(handle) == "bt"
                )
                escritor = getattr(handle, "writeReport", None)
                if callable(escritor):
                    escrito = escritor(list(quadro))
                else:
                    escrito = getattr(handle, "device", handle).write(bytes(quadro))
                ok = _escrita_completa(escrito, len(quadro))
            except Exception as exc:
                logger.warning("gatilho_solto_falhou", key=key, err=str(exc))
            resultado[key] = ok
        logger.info(
            "gatilhos_soltos", controles=len(resultado), escritos=sum(resultado.values())
        )
        return resultado

    def set_led(self, color: tuple[int, int, int]) -> None:
        r, g, b = color
        self._for_each_led(
            sysfs_op=lambda node: node.set_rgb(r, g, b),
            pydual_op=lambda h: h.light.setColorI(r, g, b),
            what="set_led",
            record={"led": color},
            rgb=(r, g, b),
        )

    def set_rumble(self, weak: int, strong: int) -> None:
        """O par, como veio, no alvo de output (ou em todos); o fator da peça já veio pelo funil
        `core.rumble.forca_do_controle`."""
        def _do(handle: pydualsense, _key: str) -> None:
            handle.setLeftMotor(strong)
            handle.setRightMotor(weak)

        self._for_each_com_key(_do, what="set_rumble")

    def escala_de(self, uniq: str) -> float | None:
        """O fator de vibração da peça ``uniq`` (POR-UNIDADE-01), ou ``None``; leitura do mapa de
        :meth:`set_rumble_scales`."""
        alvo = self._key_to_uniq(uniq)
        return self._rumble_scale_by_uniq.get(alvo) if alvo is not None else None

    def bateria_de(self, uniq: str) -> int | None:
        """A bateria 0-100 do controle ``uniq``, da memória do handle, sem I/O; ``None`` sem handle
        ou sem report (:meth:`_read_battery_opt`)."""
        alvo = self._key_to_uniq(uniq)
        if alvo is None:
            return None
        with self._io_lock:
            key = self._key_for_uniq(alvo)
            handle = self._handles.get(key) if key is not None else None
        return self._read_battery_opt(handle) if handle is not None else None

    def set_rumble_scales(self, scales: Mapping[str, float] | None = None) -> None:
        """SUBSTITUI o mapa de escala de VIBRAÇÃO por-uniq (POR-UNIDADE-01)."""
        novo: dict[str, float] = {}
        for uniq, fator in (scales or {}).items():
            alvo = self._key_to_uniq(uniq)
            if alvo is None:
                logger.warning("escala_de_vibracao_sem_mac_ignorada", uniq=uniq)
                continue
            novo[alvo] = float(fator)
        with self._io_lock:
            self._trocar_o_mapa_das_intensidades("_rumble_scale_by_uniq", novo)

    def force_rumble_stop(self, uniq: str | None = None) -> None:
        """Para os motores com um report de stop (HARM-16) — todos, ou UM (`uniq`,
        BORDA-DE-QUEDA-01).

        Força `_rumble_stop_pending` em cada handle: o `set_rumble(0, 0)` 0→0 não muda o report e
        não é escrito (dedup, RUMBLE-SEM-DONO-01), mas a saída de modo precisa parar o motor que o
        JOGO deixou vibrando. `uniq` restringe a um controle (queda de um jogador do co-op não para
        a mesa), via `_casar_key`; alvo que não casa é NO-OP.
        """
        with self._io_lock:
            if uniq is not None:
                key = _casar_key(self._handles, uniq)
                handles = [(key, self._handles[key])] if key is not None else []
            else:
                handles = list(self._handles.items())
        for key, handle in handles:
            try:
                handle.setLeftMotor(0)
                handle.setRightMotor(0)
                handle._rumble_stop_pending = True
            except Exception as exc:
                logger.warning(
                    "output_handle_failed", op="force_rumble_stop", key=key,
                    err=str(exc),
                )

    def set_mic_led(self, aceso: bool, *, uniq: str | None = None) -> None:
        """Acende/apaga o LED do microfone no ALVO, ou no controle `uniq` (MIC-DA-MESA-ELEICAO-01).

        Chama `ds.audio.setMicrophoneLED`; toma a posse de `common[8]` (`_escrever_led_do_mic`,
        AUDIO-OWNER-01): report[9] no cabo, report[11] no rádio. CORRIGIDO em 15/08/2026: a
        pydualsense 0.7.5 diz outReport[10] no BT, errado por um. Com `uniq` escreve só naquele
        handle e no override dele (sem ele, o `record` zeraria o `mic_led` de todos). `aceso` = mic
        VIVO (inversão de 01/09/2026); quem decide é o chamador (`mic_da_mesa.py`).
        """
        flag = bool(aceso)
        if uniq is not None:
            self._set_mic_led_em(uniq, flag)
            return
        self._for_each(
            lambda h: _escrever_led_do_mic(h, flag),
            what="set_mic_led",
            record={"mic_led": flag},
        )

    def _set_mic_led_em(self, uniq: str, aceso: bool) -> bool:
        """Escreve o LED do mic SÓ no handle de `uniq`, e grava SÓ no override dele."""
        from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

        alvo = norm_mac(uniq)
        with self._io_lock:
            escolhido: tuple[str, Any] | None = None
            for key, handle in self._handles.items():
                if self._key_to_uniq(key) == alvo:
                    escolhido = (key, handle)
                    break
            if escolhido is not None:
                self._record_desired_locked(escolhido[0], {"mic_led": aceso})
        if escolhido is None:
            logger.info("output_alvo_ausente_noop", op="set_mic_led", alvo=uniq)
            return False
        key, handle = escolhido
        try:
            _escrever_led_do_mic(handle, aceso)
        except Exception as exc:
            logger.warning(
                "output_handle_failed", op="set_mic_led", key=key, err=str(exc)
            )
            return False
        return True


    def audio_status_for(self, uniq: str | None = None) -> dict[str, bool] | None:
        """Estado de áudio LIDO do controle, ou None se ainda não foi visto."""
        status = self._audio_status_byte(uniq)
        if status is None:
            return None
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
            STATUS_FONE_PLUGADO,
            STATUS_MIC_EXTERNO,
            STATUS_MIC_MUDO,
        )

        return {
            "fone_plugado": bool(status & STATUS_FONE_PLUGADO),
            "mic_externo": bool(status & STATUS_MIC_EXTERNO),
            "mic_mudo": bool(status & STATUS_MIC_MUDO),
        }

    def speaker_state_for(self, uniq: str | None = None) -> dict[str, Any] | None:
        """`{"volume": 0-255, "muted": bool}` do alto-falante, ou None (AUDIO-OWNER-01).

        O DualSense não devolve o volume: só se sabe o que NÓS mandamos. Sem `set_speaker_volume`,
        None e a chave `speaker` nem entra. `muted` = volume efetivo 0. A chave `rota` (SOM-ROTA-01)
        é opcional pelo mesmo motivo: só existe quando somos donos do `common[7]`; sem isso quem lê
        diz «não dá para saber».
        """
        handle = self._handle_for(uniq)
        if handle is None:
            return None
        volumes = getattr(handle, "_volumes_audio", None)
        if not volumes or volumes[1] is None:
            return None
        preferido = getattr(handle, "_speaker_volume_pref", None)
        efetivo = int(volumes[1])
        base = int(preferido) if isinstance(preferido, int) else efetivo
        estado: dict[str, Any] = {
            "volume": max(0, min(255, base)),
            "muted": efetivo == 0,
        }
        if len(volumes) > 3 and volumes[3] is not None:
            estado["rota"] = (
                int(volumes[3]) & rep.OUTPUT_PATH_SEL_MASK
            ) >> rep.OUTPUT_PATH_SEL_SHIFT
        return estado

    def set_speaker_volume(
        self,
        volume: int | None = None,
        *,
        muted: bool | None = None,
        uniq: str | None = None,
        rota: int | None = None,
    ) -> bool:
        """Assume a posse do volume de alto-falante/fone e o aplica."""
        alvo = self._handle_for(uniq)
        if alvo is None:
            logger.debug("output_offline_noop", op="set_speaker_volume")
            return False
        ok = self._escrever_volume_no_handle(
            alvo, volume=volume, muted=muted, rota=rota, op="set_speaker_volume"
        )
        dono = next((self._key_to_uniq(k) for k, h in list(self._handles.items()) if h is alvo), "")
        logger.info("speaker_volume_set", uniq=dono or uniq or "", volume=volume,
                    muted=bool(muted), ok=ok)
        return ok

    def _escrever_volume_no_handle(
        self,
        handle: Any,
        *,
        volume: int | None,
        muted: bool | None,
        rota: int | None,
        op: str,
    ) -> bool:
        """A escrita de volume num handle JÁ escolhido. A conta mora aqui, só aqui."""
        try:
            pref = getattr(handle, "_speaker_volume_pref", None)
            if volume is not None:
                pref = max(0, min(255, int(volume)))
            if pref is None and muted is not None:
                logger.info("speaker_mute_sem_volume_recusado", op=op, muted=muted)
                return False
            if pref is None:
                vigente = getattr(handle, "_speaker_volume_pref", None)
                pref = int(vigente) if isinstance(vigente, int) else 0
            handle._speaker_volume_pref = pref
            cabo = self._detect_transport(handle) != "bt"
            efetivo = 0 if muted else pref
            handle.set_audio_volumes(
                headphone=efetivo,
                speaker=efetivo,
                preamp=rep.SP_PREAMP_GAIN_PADRAO,
                audio_path=_byte_da_rota(handle, rota),
            )
            if getattr(self, "_output_mute", False) or getattr(handle, "_output_muted", False):
                escrever = getattr(handle, "escrever_so_o_som", None)
                if callable(escrever) and not escrever(radio=not cabo):
                    logger.warning("som_no_nativo_nao_saiu", op=op)
                    return False
        except Exception as exc:
            logger.warning("output_handle_failed", op=op, err=str(exc))
            return False
        return True

    def release_speaker_volume(self, *, uniq: str | None = None) -> bool:
        """DEVOLVE a posse dos bytes de volume — o irmão do `mic release` (SOM-02, E3). True se o
        handle de `uniq` recebeu; idempotente.

        Os quatro bytes `common[4..7]` voltam a «sem dono» e os bits do flag0 saem zerados; NÃO há
        restauração de valor (o firmware conserva o último). A PREFERÊNCIA (`_speaker_volume_pref`)
        morre junto, ou um `muted=False` retomaria a posse sem pedido.
        """
        alvo = self._handle_for(uniq)
        if alvo is None:
            logger.debug("output_offline_noop", op="release_speaker_volume")
            return False
        ok = False
        try:
            alvo.release_audio_volumes(microfone=False)
            alvo._speaker_volume_pref = None
            ok = True
        except Exception as exc:
            logger.warning(
                "output_handle_failed", op="release_speaker_volume", err=str(exc)
            )
        logger.info("speaker_volume_released", uniq=uniq, ok=ok)
        return ok

    def assumir_volume_padrao_na_adocao(self, key: str, handle: Any) -> bool:
        """Toma a posse do volume e o põe em 100% assim que o controle é ADOTADO (SOM-SEMPRE-01);
        best-effort, False deixa tudo como estava.

        Na adoção porque a posse morre com o handle e é o ponto universal (1º ou 7º, cabo ou rádio,
        boot ou hotplug). Sem a posse o alto-falante nascia mudo. A rota nasce em
        `ROTA_PADRAO_DO_SOM` (SOM-ROTA-02: não escrever a rota É escolher o fone), preservando os
        bits do mic por `OUTPUT_PATH_SEL_MASK`. Fone e alto-falante vão ao mesmo valor. Fica de fora
        o ganho do MICROFONE (`D-0909-O-VOLUME-DO-MIC-LIGA-O-BYTE-DO-APARELHO`: quem o liga é
        `set_microphone_volume`). O preço, irreversível até `speaker release` ou desconectar, está
        aceito. Modo Nativo: só memória; o `report_thread` não escreve com `_output_muted`
        (FEAT-NATIVE-OUTPUT-MUTE-01). O gancho de perfil cobre o replug por peça (SOM-ROTA-03,
        `reapply_speaker_on_connect`).
        """
        escreveu = self._escrever_volume_no_handle(
            handle,
            volume=VOLUME_PADRAO_DO_SOM,
            muted=None,
            rota=ROTA_PADRAO_DO_SOM,
            op="volume_padrao_na_adocao",
        )
        logger.info(
            "volume_padrao_na_adocao",
            key=key,
            volume=VOLUME_PADRAO_DO_SOM,
            rota=ROTA_PADRAO_DO_SOM,
            ok=escreveu,
        )
        return escreveu

    def set_microphone_mute(
        self, muted: bool | None, *, uniq: str | None = None
    ) -> bool:
        """Assume (ou devolve) a posse do mudo de microfone do FIRMWARE."""
        alvo = self._handle_for(uniq)
        handles = [alvo] if alvo is not None else []
        if not handles:
            logger.debug("output_offline_noop", op="set_microphone_mute")
            return False
        ok = False
        for handle in handles:
            try:
                handle.set_microphone_mute(muted)
                ok = True
            except Exception as exc:
                logger.warning(
                    "output_handle_failed", op="set_microphone_mute", err=str(exc)
                )
        if ok:
            self._registrar_posse_do_mudo(uniq, muted)
        logger.info("microphone_mute_set", muted=muted, uniq=uniq, ok=ok)
        return ok

    def _registrar_posse_do_mudo(
        self, uniq: str | None, muted: bool | None
    ) -> str | None:
        """Grava (ou solta) a posse do mudo no mapa por-uniq. MIC-BT-DONO-01."""
        from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

        alvo = (norm_mac(uniq) if uniq else self.primary_uniq) or None
        if alvo is None or len(alvo) != 12:
            logger.debug("mic_posse_sem_endereco", uniq=uniq, muted=muted)
            return None
        with self._io_lock:
            if muted is None:
                self._mic_mute_by_uniq.pop(alvo, None)
            else:
                self._mic_mute_by_uniq[alvo] = bool(muted)
        return alvo

    def set_microphone_volume(
        self, percentual: int, *, uniq: str | None = None
    ) -> bool:
        """Assume a posse do `common[6]` — o GANHO DE CAPTURA do aparelho (MIC-VOLUME-02); True se o
        handle de `uniq` recebeu.

        `D-0909-O-VOLUME-DO-MIC-LIGA-O-BYTE-DO-APARELHO`: o ensaio provou que o byte age (cabo,
        09/09/2026), e ele é o SEGUNDO degrau (o primeiro é o ganho da FONTE no PipeWire). Não
        medido: onde fica mudo/satura (ver :func:`byte_do_volume_do_microfone`) e o rádio (sem
        microfone publicado, MIC-OS-QUATRO-01). Irreversível até `release_microphone_volume` ou
        desconectar; o applier de perfil restaura. `percentual` é 0-100.
        """
        alvo = self._handle_for(uniq)
        if alvo is None:
            logger.debug("output_offline_noop", op="set_microphone_volume")
            return False
        bruto = byte_do_volume_do_microfone(percentual)
        escritor = getattr(alvo, "set_audio_volumes", None)
        if not callable(escritor):
            logger.debug("output_handle_sem_porta", op="set_microphone_volume")
            return False
        try:
            escritor(microphone=bruto)
        except Exception as exc:
            logger.warning(
                "output_handle_failed", op="set_microphone_volume", err=str(exc)
            )
            return False
        logger.info(
            "microphone_volume_set",
            percentual=percentual,
            bruto=bruto,
            uniq=uniq,
            ok=True,
        )
        return True

    def release_microphone_volume(self, *, uniq: str | None = None) -> bool:
        """Devolve ao firmware a posse do `common[6]`, e SÓ dele (MIC-VOLUME-02); devolve o
        CONTROLE, nunca o número."""
        alvo = self._handle_for(uniq)
        if alvo is None:
            logger.debug("output_offline_noop", op="release_microphone_volume")
            return False
        soltar = getattr(alvo, "soltar_volume_do_microfone", None)
        if not callable(soltar):
            logger.debug("output_handle_sem_porta", op="release_microphone_volume")
            return False
        try:
            soltar()
        except Exception as exc:
            logger.warning(
                "output_handle_failed", op="release_microphone_volume", err=str(exc)
            )
            return False
        logger.info("microphone_volume_released", uniq=uniq, ok=True)
        return True

    def set_microphone_led(
        self, aceso: bool | int | None, *, uniq: str | None = None
    ) -> bool:
        """Assume (`True`/`False`) ou DEVOLVE (`None`) a posse do `common[8]`
        (MIC-DA-MESA-ELEICAO-01).

        A porta de emergência da devolução por-byte. Não é o `RELEASE_LEDS` (só rádio): cai só o bit
        `0x01` do flag1, nos dois transportes. A devolução REPINTA ANTES DE SOLTAR (LUZ-DO-MIC-01
        §2, `_repintar_antes_de_soltar`), senão a luz fica presa no último valor. Vale para
        `mic.led.set {aceso: null}`, `mic led-release` e o desligamento do daemon.
        """
        alvo = self._handle_for(uniq)
        if alvo is None:
            logger.debug("output_offline_noop", op="set_microphone_led")
            return False
        tomar = getattr(alvo, "set_microphone_led", None)
        if not callable(tomar):
            logger.warning("output_handle_failed", op="set_microphone_led", err="sem_api")
            return False
        repintado = self._repintar_antes_de_soltar(alvo, uniq) if aceso is None else None
        try:
            tomar(aceso)
            if aceso is not None and _no_modo_nativo(self, alvo):
                _entregar_a_luz_do_mic_no_nativo(self, alvo)
        except Exception as exc:
            logger.warning(
                "output_handle_failed", op="set_microphone_led", err=str(exc)
            )
            return False
        logger.info("microphone_led_set", aceso=aceso, uniq=uniq, repintado=repintado)
        return True

    def _repintar_antes_de_soltar(self, handle: Any, uniq: str | None) -> int | None:
        """Escreve o mudo REAL no `common[8]` e ENTREGA o report, antes de soltar."""
        if getattr(handle, "_mic_led_desejado", None) is None:
            logger.debug("microphone_led_repintura_no_op_sem_posse", uniq=uniq)
            return None
        nativo = _no_modo_nativo(self, handle)
        montar = getattr(handle, "prepareReport", None)
        escrever = getattr(handle, "writeReport", None)
        tomar = getattr(handle, "set_microphone_led", None)
        if not (callable(montar) and callable(escrever) and callable(tomar)):
            logger.warning(
                "microphone_led_repintura_sem_api",
                uniq=uniq,
                detalhe="handle sem prepareReport/writeReport",
            )
            return None
        estado: Any = None
        with contextlib.suppress(Exception):
            estado = self.audio_status_for(uniq)
        mudo = estado.get("mic_mudo") if isinstance(estado, dict) else None
        valor = 1 if mudo else 0
        try:
            tomar(valor)
            _entregar_a_luz_do_mic_no_nativo(self, handle) if nativo else escrever(montar())
        except Exception as exc:
            logger.warning("microphone_led_repintura_falhou", uniq=uniq, err=str(exc))
            return None
        logger.info(
            "microphone_led_repintado",
            uniq=uniq,
            valor=valor,
            mudo=mudo,
            no_escuro=mudo is None,
        )
        return valor

    def microphone_mute_for(self, uniq: str | None = None) -> bool | None:
        """Valor de mudo que o HEFESTO afirma no firmware, ou None (MIC-USB-01).

        `True`/`False` = mandamos mudo/não-mudo em todo report; `None` = não somos donos (o
        `hid-playstation` manda). `False` é ORDEM, não «não mexer» (AUDIO-OWNER-01). O estado lido é
        o `mic_mudo` do `audio_status_for`; este diz quem MANDA. A fonte é o MAPA por-uniq
        (MIC-BT-DONO-01), pois o atributo do handle novo é `None` até o `_reapply_desired`. Sem
        handle, None.
        """
        from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

        with self._io_lock:
            items = list(self._handles.items())
        for key, handle_da_mesa in items:
            self._levar_ao_mapa_a_posse_que_a_mao_soltou(key, handle_da_mesa)
        alvo = (norm_mac(uniq) if uniq else self.primary_uniq) or None
        if alvo is not None and len(alvo) == 12:
            with self._io_lock:
                if alvo in self._mic_mute_by_uniq:
                    return self._mic_mute_by_uniq[alvo]
        handle = self._handle_for(uniq)
        if handle is None:
            return None
        valor = getattr(handle, "_mic_mute_desejado", None)
        return bool(valor) if isinstance(valor, bool) else None

    def _audio_status_byte(self, uniq: str | None) -> int | None:
        """Byte cru de estado de áudio do handle escolhido (ou None)."""
        handle = self._handle_for(uniq)
        if handle is None:
            return None
        valor = getattr(handle, "_audio_status", None)
        return valor if isinstance(valor, int) else None

    def _handle_for(self, uniq: str | None) -> Any:
        """Handle do controle `uniq`; sem endereço, o ALVO DE SAÍDA — e só então o primário.

        Os nove atos de áudio por controle caíam no primário enquanto
        `led.set`/`rumble.set`/`trigger.*` obedeciam ao seletor; a ordem é a de
        `ipc_handlers._uniq_do_primario`. As leituras do `state_full` passam `uniq` explícito. O
        `_output_target_key` é lido DENTRO do `_io_lock` já aberto (não reentrante).
        """
        from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

        alvo = norm_mac(uniq) if uniq else None
        with self._io_lock:
            if alvo is None:
                escolhido = self._output_target_key
                if escolhido is not None and escolhido in self._handles:
                    return self._handles[escolhido]
                key = self._primary_key
                return self._handles.get(key) if key is not None else None
            for key, handle in self._handles.items():
                if self._key_to_uniq(key) == alvo:
                    return handle
        return None

    def set_player_leds(self, bits: tuple[bool, bool, bool, bool, bool]) -> None:
        """Aplica bitmask de 5 LEDs de player em TODOS os controles.

        `DSLight.playerNumber` é `PlayerID` (`IntFlag`) e aceita qualquer inteiro; bit0 = LED 1
        (esquerdo) … bit4 = LED 5 (direito), bit2 o central do Player 1 canônico. Referência:
        outReport[44] USB / [45] BT em `pydualsense/pydualsense.py:572/636`.
        """
        from pydualsense.enums import PlayerID

        if not self._pode_escrever_player_leds():
            logger.info("player_leds_suprimidos_noop", op="set_player_leds")
            return
        bitmask = sum(1 << i for i, b in enumerate(bits) if b)
        self._for_each_led(
            sysfs_op=lambda node: node.set_players(bits),
            pydual_op=lambda h: setattr(h.light, "playerNumber", PlayerID(bitmask)),
            what="set_player_leds",
            record={"player_leds": bits},
            players=bits,
        )
        logger.debug("player_leds_aplicados bits=%s bitmask=%s", list(bits), bitmask)


    def apply_output_defaults(self, spec: OutputSpec) -> ResultadoDeSaida:
        """Aplica `spec` como PADRÃO do perfil em TODOS os controles."""
        fields = _spec_fields(spec)
        if not fields:
            return "nada_a_fazer"
        with self._io_lock:
            havia_alguem_na_mesa = bool(self._handles)
            for name, value in fields.items():
                setattr(self._desired_default, name, value)
        if spec.trigger_left is not None:
            efeito_l = spec.trigger_left
            self._for_each(
                lambda h: self._apply_trigger(h, "left", efeito_l),
                what="apply_output_defaults",
                broadcast=True,
            )
        if spec.trigger_right is not None:
            efeito_r = spec.trigger_right
            self._for_each(
                lambda h: self._apply_trigger(h, "right", efeito_r),
                what="apply_output_defaults",
                broadcast=True,
            )
        if spec.led is not None:
            r, g, b = spec.led
            self._for_each_led(
                sysfs_op=lambda node: node.set_rgb(r, g, b),
                pydual_op=lambda h: h.light.setColorI(r, g, b),
                what="apply_output_defaults",
                broadcast=True,
                rgb=(r, g, b),
            )
        if spec.player_leds is not None and self._pode_escrever_player_leds():
            from pydualsense.enums import PlayerID

            bits = spec.player_leds
            bitmask = sum(1 << i for i, b in enumerate(bits) if b)
            self._for_each_led(
                sysfs_op=lambda node: node.set_players(bits),
                pydual_op=lambda h: setattr(h.light, "playerNumber", PlayerID(bitmask)),
                what="apply_output_defaults",
                broadcast=True,
                players=bits,
            )
        if spec.player_led_brightness is not None and self._pode_escrever_player_leds():
            degrau_global = spec.player_led_brightness
            with self._io_lock:
                todos = list(self._handles.items())
            for key, handle in todos:
                self._levar_o_brilho_das_luzes(
                    key, handle, degrau_global, what="apply_output_defaults"
                )
        if spec.mic_led is not None:
            flag = spec.mic_led
            self._for_each(
                lambda h: _escrever_led_do_mic(h, flag),
                what="apply_output_defaults",
                broadcast=True,
            )
        return "escreveu" if havia_alguem_na_mesa else "registrado"

    def apply_output_for(
        self,
        uniq: str,
        spec: OutputSpec,
        *,
        procedencia_da_cor: object = None,
        brilho_da_cor: float | None = None,
    ) -> ResultadoDeSaida:
        """Aplica `spec` SÓ no controle de MAC `uniq` e registra o override dele.

        Espera a escrita: fora do laço asyncio. Do laço, :meth:`apply_output_for_em_futuro`.
        """
        resultado: ResultadoDeSaida = self.apply_output_for_em_futuro(
            uniq, spec, procedencia_da_cor=procedencia_da_cor, brilho_da_cor=brilho_da_cor
        ).result()
        return resultado

    def apply_output_for_em_futuro(
        self,
        uniq: str,
        spec: OutputSpec,
        *,
        procedencia_da_cor: object = None,
        brilho_da_cor: float | None = None,
    ) -> Future[Any]:
        """:meth:`apply_output_for` sem esperar a escrita: o override se registra aqui, a luz vai
        à fila do controle e o `Future` recebe a palavra (`ResultadoDeSaida`) quando a escrita sai.
        O-PEDIDO-DE-LUZ-DO-UDP-E-DA-EXTENSAO-NAO-ESCREVE-NO-FIO-DO-LACO-01."""
        fields = _spec_fields(spec)
        if not fields:
            return _futuro_pronto("nada_a_fazer")
        alvo = self._key_to_uniq(uniq)
        if alvo is None:
            logger.warning("apply_output_for_sem_mac_ignorado", uniq=uniq)
            return _futuro_pronto("sem_alvo")
        with self._io_lock:
            override = self._desired_by_uniq.setdefault(alvo, _DesiredOutput())
            for name, value in fields.items():
                setattr(override, name, value)
            self._stamp_owner_locked(alvo, fields, _LAYER_USER)
            if "led" in fields:
                self._carimbar_procedencia_locked(
                    alvo, fields["led"], procedencia_da_cor, deduzir_todos=True
                )
                self._carimbar_o_brilho_locked(alvo, fields["led"], brilho_da_cor)
            key = self._key_for_uniq(alvo)
            handle = self._handles.get(key) if key is not None else None
            node = self._sysfs.get(key) if key is not None else None
            muted = self._output_mute
            por_fora = handle is not None and (
                node is not None or self._detect_transport(handle) == "bt"
            )
        if handle is None:
            logger.debug(
                "apply_output_for_desconectado_registrado",
                uniq=alvo,
                campos=sorted(fields),
            )
            return _futuro_pronto("registrado")
        sairam = _CAMPOS_QUE_O_NATIVO_ESCREVE if por_fora else frozenset(
            {"player_led_brightness"}
        )
        guardados = sorted(set(fields) - sairam)

        def _palavra(escreveu: Any) -> ResultadoDeSaida:
            if not escreveu:
                return "falhou"
            if muted and guardados:
                logger.debug(
                    "apply_output_for_modo_nativo_registrado",
                    uniq=alvo,
                    campos=guardados,
                )
                return "registrado"
            return "escreveu"

        return _quando_sair(
            self._write_partial_output_em_futuro(
                handle, node, _DesiredOutput(**fields), what="apply_output_for"
            ),
            _palavra,
        )

    def _camadas_da_extensao(self) -> dict[str, _DesiredOutput]:
        camadas: dict[str, _DesiredOutput] = self.__dict__.setdefault("_extensao_by_uniq", {})
        return camadas

    def _largar_a_camada_da_extensao_locked(self, uniq: str | None) -> None:
        """O controle que saiu de verdade leva o que a extensão tomou; a troca de transporte, que
        não é saída, mantém. Sob `_io_lock`."""
        if uniq is not None and not self._troca_valida_locked(uniq):
            self._camadas_da_extensao().pop(uniq, None)

    def apply_extension_output_for(self, uniq: str, spec: OutputSpec) -> ResultadoDeSaida:
        """Aplica `spec` SÓ em `uniq`, na camada da extensão: acima do perfil e da escolha de quem
        usa, abaixo do jogo. Só sai por `release_extension_output_for` ou pela saída do
        controle. Espera a escrita: do laço, :meth:`apply_extension_output_for_em_futuro`."""
        resultado: ResultadoDeSaida = self.apply_extension_output_for_em_futuro(
            uniq, spec
        ).result()
        return resultado

    def apply_extension_output_for_em_futuro(self, uniq: str, spec: OutputSpec) -> Future[Any]:
        """:meth:`apply_extension_output_for` sem esperar a escrita; a palavra vem no `Future`."""
        fields = _spec_fields(spec)
        if not fields:
            return _futuro_pronto("nada_a_fazer")
        alvo = self._key_to_uniq(uniq)
        if alvo is None:
            logger.warning("apply_extension_output_for_sem_mac_ignorado", uniq=uniq)
            return _futuro_pronto("sem_alvo")
        with self._io_lock:
            key = self._key_for_uniq(alvo)
            handle = self._handles.get(key) if key is not None else None
            node = self._sysfs.get(key) if key is not None else None
            if handle is None and not self._troca_valida_locked(alvo):
                return _futuro_pronto("sem_alvo")
            camada = self._camadas_da_extensao().setdefault(alvo, _DesiredOutput())
            for name, value in fields.items():
                setattr(camada, name, value)
            por_fora = handle is not None and (
                node is not None or self._detect_transport(handle) == "bt"
            )
            muted = self._output_mute
        if handle is None:
            return _futuro_pronto("registrado")
        sairam = _CAMPOS_QUE_O_NATIVO_ESCREVE if por_fora else frozenset(
            {"player_led_brightness"}
        )
        guardados = bool(muted and set(fields) - sairam)

        def _palavra(escreveu: Any) -> ResultadoDeSaida:
            if not escreveu:
                return "falhou"
            return "registrado" if guardados else "escreveu"

        return _quando_sair(
            self._write_partial_output_em_futuro(
                handle, node, _DesiredOutput(**fields), what="apply_extension_output_for"
            ),
            _palavra,
        )

    def release_extension_output_for(
        self, uniq: str, campos: Iterable[str]
    ) -> ResultadoDeSaida:
        """Solta da camada da extensão os `campos` de `uniq` e devolve ao controle o valor
        resolvido sem a camada (o perfil, ou a escolha da aba). Campo que a extensão não tem não
        escreve nada: soltar duas vezes devolve uma. Espera a escrita: do laço,
        :meth:`release_extension_output_for_em_futuro`."""
        resultado: ResultadoDeSaida = self.release_extension_output_for_em_futuro(
            uniq, campos
        ).result()
        return resultado

    def release_extension_output_for_em_futuro(
        self, uniq: str, campos: Iterable[str]
    ) -> Future[Any]:
        """:meth:`release_extension_output_for` sem esperar a escrita; a palavra vem no
        `Future`."""
        alvo = self._key_to_uniq(uniq)
        if alvo is None:
            return _futuro_pronto("sem_alvo")
        with self._io_lock:
            camada = self._camadas_da_extensao().get(alvo)
            soltos = [
                nome for nome in dict.fromkeys(campos)
                if camada is not None and getattr(camada, nome, None) is not None
            ]
            if camada is None or not soltos:
                return _futuro_pronto("nada_a_fazer")
            for nome in soltos:
                setattr(camada, nome, None)
            if all(getattr(camada, nome) is None for nome in _OUTPUT_FIELDS):
                del self._camadas_da_extensao()[alvo]
            key = self._key_for_uniq(alvo)
            handle = self._handles.get(key) if key is not None else None
            node = self._sysfs.get(key) if key is not None else None
            desired = self._merged_desired_for_key(key) if key is not None else None
        if handle is None or desired is None:
            return _futuro_pronto("registrado")
        try:
            lados: tuple[Side, ...] = ("left", "right")
            gatilhos_soltos = [lado for lado in lados if f"trigger_{lado}" in soltos]
            for lado in gatilhos_soltos:
                efeito = getattr(desired, f"trigger_{lado}")
                if efeito is not None:
                    self._apply_trigger(handle, lado, efeito)
                else:
                    self._reset_trigger(handle, lado)
        except Exception as exc:
            logger.warning("output_handle_failed", op="release_extension_output_for",
                           key=key, err=str(exc))
            return _futuro_pronto("falhou")
        if "led" not in soltos or desired.led is None:
            return _futuro_pronto("escreveu")
        return _quando_sair(
            self._write_partial_output_em_futuro(
                handle, node, _DesiredOutput(led=desired.led),
                what="release_extension_output_for",
            ),
            lambda escreveu: "escreveu" if escreveu else "falhou",
        )

    def reset_output_overrides(
        self,
        overrides: Mapping[str, OutputSpec] | None = None,
        *,
        procedencias: Mapping[str, object] | None = None,
    ) -> None:
        """SUBSTITUI o mapa de overrides por-uniq inteiro (gesto da usuária)."""
        novo: dict[str, _DesiredOutput] = {}
        donos: dict[str, dict[str, str]] = {}
        carimbos: dict[str, object] = {}
        for uniq, spec in (overrides or {}).items():
            alvo = self._key_to_uniq(uniq)
            if alvo is None:
                logger.warning("override_por_controle_sem_mac_ignorado", uniq=uniq)
                continue
            campos = _spec_fields(spec)
            novo[alvo] = _DesiredOutput(**campos)
            if campos:
                donos[alvo] = dict.fromkeys(campos, _LAYER_USER)
            if campos.get("led") is not None:
                carimbos[alvo] = (procedencias or {}).get(uniq, LEGADO)
        with self._io_lock:
            self._desired_by_uniq = novo
            self._desired_owner_by_uniq = donos
            self._procedencia_da_cor = carimbos
            self._brilho_da_cor = {}

    def reset_profile_overrides(
        self,
        overrides: Mapping[str, OutputSpec] | None = None,
        *,
        procedencias: Mapping[str, object] | None = None,
    ) -> None:
        """Republica a camada do PERFIL e escreve nos conectados (R-20)."""
        novo: dict[str, dict[str, Any]] = {}
        for uniq, spec in (overrides or {}).items():
            alvo = self._key_to_uniq(uniq)
            if alvo is None:
                logger.warning("override_por_controle_sem_mac_ignorado", uniq=uniq)
                continue
            campos = _spec_fields(spec)
            if campos:
                novo[alvo] = campos
        escritas: list[tuple[Any, Any, _DesiredOutput]] = []
        adiados: dict[str, list[str]] = {}
        with self._io_lock:
            self._clear_layer_locked(_LAYER_PROFILE)
            for alvo, campos in novo.items():
                override = self._desired_by_uniq.setdefault(alvo, _DesiredOutput())
                for nome, valor in campos.items():
                    if getattr(override, nome) is not None:
                        adiados.setdefault(alvo, []).append(nome)
                        continue
                    setattr(override, nome, valor)
                    self._stamp_owner_locked(alvo, (nome,), _LAYER_PROFILE)
                    if nome == "led":
                        self._carimbar_procedencia_locked(
                            alvo, valor, (procedencias or {}).get(alvo, LEGADO)
                        )
            self._prune_overrides_locked()
            for alvo in list(self._desired_by_uniq):
                key = self._key_for_uniq(alvo)
                if key is None:
                    continue
                handle = self._handles.get(key)
                if handle is None:
                    continue
                escritas.append(
                    (handle, self._sysfs.get(key), self._merged_desired_for_key(key))
                )
        for handle, node, out in escritas:
            self._write_partial_output(
                handle, node, out, what="reset_profile_overrides"
            )
        if adiados:
            logger.info(
                "override_do_perfil_cedeu_ao_ajuste_manual",
                controles={uniq: sorted(campos) for uniq, campos in adiados.items()},
            )

    def clear_user_output_overrides(self) -> None:
        """Solta a camada da USUÁRIA no mapa por-uniq (R-20)."""
        with self._io_lock:
            self._clear_layer_locked(_LAYER_USER)

    def set_led_scales(
        self,
        scales: Mapping[str, float] | None = None,
        *,
        brilho_do_perfil: float | None = None,
        cor_do_perfil: Sequence[int] | None = None,
    ) -> None:
        """SUBSTITUI o mapa de escala de brilho por-uniq (R-20 item 2), camada do PERFIL.

        Aplicada sobre a BASE do merge (global e automática), nunca sobre o override, que já traz o
        brilho dele (`_scaled_led`). Fator ≤ 0 apaga a barra; ausência = sem opinião; sem escrita de
        hardware (o `reassert_resolved_outputs` converge). `brilho_do_perfil` é o brilho a que os
        fatores são RELATIVOS (`None` guarda o anterior; A-BARRA-NAO-ESCURECE-AO-REAPLICAR-01).
        `cor_do_perfil` é a cor GLOBAL antes do brilho (`None` se não há) e vai sempre com ele; o
        fator entra numa conta só também no global (`led_control.reescalar`).
        """
        novo: dict[str, float] = {}
        for uniq, fator in (scales or {}).items():
            alvo = self._key_to_uniq(uniq)
            if alvo is None:
                logger.warning("escala_de_brilho_sem_mac_ignorada", uniq=uniq)
                continue
            novo[alvo] = float(fator)
        with self._io_lock:
            self._led_scale_by_uniq = novo
            if brilho_do_perfil is not None:
                self._brilho_do_perfil = max(0.0, min(1.0, float(brilho_do_perfil)))
                self._cor_do_perfil = _rgb_do_perfil(cor_do_perfil)

    def _brilho_da_peca_locked(self, uniq: str) -> float | None:
        """O brilho em que `uniq` acende: o do perfil vezes o fator dele. Sob `_io_lock`."""
        base = self._brilho_do_perfil
        if base is None:
            return None
        fator = self._led_scale_by_uniq.get(uniq, 1.0)
        return round(max(0.0, min(1.0, base * fator)), 9)

    def brilho_da_barra_para(self, uniq: str) -> float | None:
        """O brilho em que a barra de `uniq` acende AGORA (leitura pura)."""
        alvo = self._key_to_uniq(uniq)
        if alvo is None:
            return None
        with self._io_lock:
            override = self._desired_by_uniq.get(alvo)
            cor = getattr(override, "led", None)
            if cor is not None:
                carimbo = getattr(self, "_brilho_da_cor", {}).get(alvo)
                if carimbo is not None and carimbo[0] == tuple(cor):
                    return float(carimbo[1])
                dono = self._desired_owner_by_uniq.get(alvo, {}).get("led")
                if dono != _LAYER_PROFILE or not self._brilho_do_perfil:
                    return None
            return self._brilho_da_peca_locked(alvo)

    def brilho_das_luzes_para(self, uniq: str) -> int | None:
        """O degrau das luzes de número de `uniq`, RESOLVIDO (leitura pura)."""
        if self._key_to_uniq(uniq) is None:
            return None
        with self._io_lock:
            return self._merged_desired_for_key(uniq).player_led_brightness

    def set_coop_outputs(
        self, outputs: Mapping[str, OutputSpec] | None = None, *, escrever: bool = True
    ) -> None:
        """SUBSTITUI a camada do CO-OP e converge os controles afetados (R-13)."""
        novo: dict[str, _DesiredOutput] = {}
        for uniq, spec in (outputs or {}).items():
            alvo = self._key_to_uniq(uniq)
            if alvo is None:
                logger.debug("coop_output_sem_mac_ignorado", uniq=uniq)
                continue
            campos = {
                nome: valor
                for nome, valor in _spec_fields(spec).items()
                if nome in _COOP_LAYER_FIELDS
            }
            if not campos:
                logger.debug("coop_output_sem_campo_valido", uniq=alvo)
                continue
            novo[alvo] = _DesiredOutput(**campos)
        escritas: list[tuple[Any, Any, _DesiredOutput]] = []
        with self._io_lock:
            antigo = self._desired_coop_by_uniq
            if antigo == novo:
                return
            self._desired_coop_by_uniq = novo
            for alvo in set(antigo) | set(novo):
                key = self._key_for_uniq(alvo)
                handle = self._handles.get(key) if key is not None else None
                if key is None or handle is None:
                    continue
                if not escrever and (key in self._sysfs or self._detect_transport(handle) == "bt"):
                    continue
                bits = self._merged_desired_for_key(key).player_leds
                if bits is None:
                    continue
                escritas.append(
                    (handle, self._sysfs.get(key), _DesiredOutput(player_leds=bits))
                )
        for handle, node, out in escritas:
            self._write_partial_output(
                handle, node, out, what="set_coop_outputs"
            )
        if escritas:
            logger.info(
                "camada_do_coop_escrita",
                numeros={
                    _endereco_mascarado(u) or "?": numero_do_desenho(d.player_leds)
                    for u, d in novo.items()
                },
            )

    def set_rumble_for(self, uniq: str, weak: int, strong: int) -> bool:
        """Rumble mirado no controle de MAC `uniq`, SEM tocar no seletor global (PERFIL-01).

        Substitui o flip do `_output_target_key`, que corria com o executor multi-thread.
        Transitório (nunca entra no desejado); False se o MAC não casa (o chamador decide o fallback
        broadcast).
        """
        alvo = self._key_to_uniq(uniq)
        if alvo is None:
            return False
        with self._io_lock:
            key = self._key_for_uniq(alvo)
            handle = self._handles.get(key) if key is not None else None
        if handle is None:
            return False
        try:
            handle.setLeftMotor(strong)
            handle.setRightMotor(weak)
        except Exception as exc:
            logger.warning("output_handle_failed", op="set_rumble_for", key=key, err=str(exc))
        return True


    def set_haptica_de_audio_for(self, uniq: str, ativa: bool) -> bool:
        """A háptica por áudio tocando (ou não) no controle de MAC `uniq`
        (A-VIBRACAO-NAO-DESLIGA-A-HAPTICA-01).

        Vale nos dois transportes; guarda no mapa por MAC, e o handle novo recebe em
        :meth:`_reapply_desired`. False se o MAC não casa.
        """
        alvo = self._key_to_uniq(uniq)
        if alvo is None:
            return False
        with self._io_lock:
            mudou = (alvo in self._haptica_de_audio_por_uniq) is not bool(ativa)
            if ativa:
                self._haptica_de_audio_por_uniq.add(alvo)
            else:
                self._haptica_de_audio_por_uniq.discard(alvo)
            key = self._key_for_uniq(alvo)
            handle = self._handles.get(key) if key is not None else None
        if mudou:
            logger.info(
                "haptics_select_borda",
                uniq=alvo,
                haptica_de_audio=bool(ativa),
                haptics_select="fora" if ativa else "com_o_rumble",
            )
        definir = getattr(handle, "set_haptica_de_audio", None)
        if not callable(definir):
            return False
        definir(bool(ativa))
        return True

    def set_game_trigger_for(self, uniq: str, side: Side, block: bytes) -> bool:
        """Aplica no físico `uniq` o trigger effect CRU que o jogo mandou ao vpad."""
        alvo = self._key_to_uniq(uniq)
        if alvo is None:
            return False
        block_b = bytes(block)
        if len(block_b) != GAME_TRIGGER_BLOCK_LEN:
            logger.warning(
                "game_trigger_bloco_invalido", uniq=alvo, tamanho=len(block_b)
            )
            return False
        lado = "left" if side == "left" else "right"
        with self._io_lock:
            if alvo not in self._jogo_provou_o_gatilho:
                if gatilho_do_jogo_sem_efeito(block_b):
                    ja_dito = self._recusa_ao_jogo_logada.setdefault(alvo, set())
                    if "ausência:gatilho" not in ja_dito:
                        ja_dito.add("ausência:gatilho")
                        logger.info(
                            "game_trigger_sem_efeito_e_ausencia_o_perfil_vale",
                            uniq=alvo,
                            lado=lado,
                        )
                    return True
                self._jogo_provou_o_gatilho.add(alvo)
                logger.info("game_trigger_provou", uniq=alvo, lado=lado)
            self._game_triggers_by_uniq.setdefault(alvo, {})[lado] = block_b
            key = self._key_for_uniq(alvo)
            handle = self._handles.get(key) if key is not None else None
        if handle is None:
            return True
        attr = "_raw_trigger_left" if lado == "left" else "_raw_trigger_right"
        try:
            setattr(handle, attr, block_b)
        except Exception as exc:
            logger.warning(
                "output_handle_failed", op="set_game_trigger_for", key=key,
                err=str(exc),
            )
        return True

    def set_game_output_for(
        self,
        uniq: str,
        *,
        led: tuple[int, int, int] | None = None,
        player_leds: tuple[bool, bool, bool, bool, bool] | None = None,
    ) -> bool:
        """Aplica no físico `uniq` a lightbar que o jogo pintou no vpad."""
        alvo = self._key_to_uniq(uniq)
        if alvo is None:
            return False
        fields: dict[str, Any] = {}
        if led is not None:
            r, g, b = led
            fields["led"] = (int(r) & 0xFF, int(g) & 0xFF, int(b) & 0xFF)
        if player_leds is not None:
            fields["player_leds"] = tuple(bool(x) for x in player_leds)
        if not fields:
            return True
        defender = False
        with self._io_lock:
            if (
                fields.get("led") == (0, 0, 0)
                and alvo not in self._jogo_provou_a_luz
            ):
                fields.pop("led")
                ja_dito = self._recusa_ao_jogo_logada.setdefault(alvo, set())
                if "ausência:luz" not in ja_dito:
                    ja_dito.add("ausência:luz")
                    logger.info(
                        "game_output_preto_e_ausencia_o_perfil_vale", uniq=alvo
                    )
                if not fields:
                    return True
            wins = bool(fields) and self._game_wins()
            if wins and fields.get("led") is not None:
                self._jogo_provou_a_luz.add(alvo)
            if fields and not wins:
                retido = self._retained_game_outputs.setdefault(alvo, {})
                mudou = {k: v for k, v in fields.items() if retido.get(k) != v}
                retido.update(fields)
                if mudou and self._quem_segura_o_pad is not None:
                    self._anotar_sem_autor_locked(alvo, mudou)
                elif mudou:
                    por_autor = self._retido_por_autor.setdefault(alvo, {})
                    por_autor.setdefault(None, {}).update(mudou)
                if self._retained_log_armed:
                    logger.info(
                        "game_output_retido_sem_jogo",
                        uniq=alvo,
                        campos=sorted(fields),
                        **self._luz_para_o_journal(fields),
                    )
                    self._retained_log_armed = False
                defender = self._pode_defender_locked()
        if not wins:
            if defender:
                self.defend_display()
            return True
        with self._io_lock:
            layer = self._game_output_by_uniq.setdefault(alvo, _DesiredOutput())
            novas = sorted(name for name in fields if getattr(layer, name) is None)
            for name, value in fields.items():
                setattr(layer, name, value)
            if novas:
                logger.info(
                    "game_output_replicado",
                    uniq=alvo,
                    campos=novas,
                    **self._luz_para_o_journal(fields),
                )
            key = self._key_for_uniq(alvo)
            handle = self._handles.get(key) if key is not None else None
            node = self._sysfs.get(key) if key is not None else None
        if handle is None:
            return True
        self._write_partial_output(
            handle, node, _DesiredOutput(**fields), what="game_output_replica"
        )
        return True

    def replay_retained_game_outputs(self) -> None:
        """Abertura do gate (NUMA-02): em cada alvo chega o retido do jogo que segura o pad dele.

        Quem segura cada pad é a resposta da varredura do tique (`set_jogos_nos_pads`): a abertura
        não varre. O retido de qualquer outro processo (o cliente da Steam, a mesa) é DESCARTADO.
        """
        with self._io_lock:
            jogos = dict(self._jogo_por_alvo)
            self._juntar_os_sem_autor_locked(jogos)
            retidos = self._retained_game_outputs
            por_autor = self._retido_por_autor
            self._retained_game_outputs = {}
            self._retido_por_autor = {}
            self._retained_log_armed = True
            reaplicar: list[tuple[str, dict[str, Any], str]] = []
            descartes: list[tuple[str, list[str], dict[str, Any]]] = []
            for alvo, campos in retidos.items():
                autores = por_autor.get(alvo, {})
                jogo = jogos.get(alvo)
                do_jogo = autores.get(jogo[0]) if jogo is not None else None
                if do_jogo and jogo is not None:
                    reaplicar.append((alvo, dict(do_jogo), jogo[1]))
                fora = {
                    k: v
                    for pid, escritos in autores.items()
                    if jogo is None or pid != jogo[0]
                    for k, v in escritos.items()
                }
                if fora or not do_jogo:
                    resto = fora or campos
                    descartes.append(
                        (alvo, sorted(resto), self._luz_para_o_journal(resto))
                    )
        for alvo, nomes, luz in descartes:
            logger.info(
                "game_output_retido_descartado_na_abertura",
                uniq=alvo,
                campos=nomes,
                **luz,
            )
        for alvo, escritos, processo in reaplicar:
            logger.info(
                "game_output_retido_do_jogo_chega_na_abertura",
                uniq=alvo,
                campos=sorted(escritos),
                processo=processo,
                **self._luz_para_o_journal(escritos),
            )
            self.set_game_output_for(
                alvo,
                led=escritos.get("led"),
                player_leds=escritos.get("player_leds"),
            )

    def _autoridade_de_exibicao(self) -> str:
        """A autoridade de exibição como o journal a escreve — não decide nada."""
        provider = self._game_authority_provider
        if provider is None:
            return "sem_provider"
        try:
            return str(provider())
        except Exception:
            return "provider_falhou"

    def _luz_para_o_journal(self, campos: dict[str, Any]) -> dict[str, Any]:
        """`cor`, `players` e `autoridade` de uma réplica de exibição, para o log."""
        return {
            "cor": campos.get("led"),
            "players": campos.get("player_leds"),
            "autoridade": self._autoridade_de_exibicao(),
        }

    def end_game_sessions_on_exit(self) -> list[str]:
        """O jogo saiu (a autoridade voltou ao Hefesto): encerra a saída dele em todo controle.

        D-0410-PERFIL-ATE-O-JOGO-PROVAR: a saída do jogo zera a camada dele (barra, número e
        gatilhos) e a prova da luz e do gatilho, em todo controle, de P1 a P4. A sessão do pad
        virtual não serve de fim: o cliente da Steam a mantém aberta depois do jogo. Devolve os
        controles encerrados.
        """
        with self._io_lock:
            alvos = sorted(
                set(self._game_output_by_uniq)
                | set(self._game_triggers_by_uniq)
                | self._jogo_provou_a_luz
                | self._jogo_provou_o_gatilho
            )
        for alvo in alvos:
            try:
                self.end_game_session_for(alvo)
            except Exception as exc:
                logger.warning("game_session_nao_encerrou_na_saida", uniq=alvo, err=str(exc))
        if alvos:
            logger.info("game_session_encerrada_na_saida_do_jogo", quantos=len(alvos))
        return alvos

    def end_game_session_for(self, uniq: str) -> bool:
        """Fim da sessão de jogo do controle `uniq`: devolve perfil/paleta/co-op."""
        alvo = self._key_to_uniq(uniq)
        if alvo is None:
            return False
        with self._io_lock:
            game = self._game_output_by_uniq.pop(alvo, None)
            triggers = self._game_triggers_by_uniq.pop(alvo, None)
            retido = self._retained_game_outputs.pop(alvo, None)
            self._retido_por_autor.pop(alvo, None)
            self._retido_sem_autor.pop(alvo, None)
            self._recusa_ao_jogo_logada.pop(alvo, None)
            self._jogo_provou_o_gatilho.discard(alvo)
            self._jogo_provou_a_luz.discard(alvo)
            key = self._key_for_uniq(alvo)
            handle = self._handles.get(key) if key is not None else None
            node = self._sysfs.get(key) if key is not None else None
            desired = (
                self._merged_desired_for_key(key) if key is not None else None
            )
        if game is None and triggers is None:
            if retido:
                logger.info(
                    "game_output_retido_descartado_no_close",
                    uniq=alvo,
                    campos=sorted(retido),
                    **self._luz_para_o_journal(retido),
                )
            return True
        logger.info(
            "game_session_devolvida",
            uniq=alvo,
            lightbar=bool(game is not None and game.led is not None),
            player_leds=bool(game is not None and game.player_leds is not None),
            triggers=sorted(triggers) if triggers else [],
        )
        if handle is None or desired is None:
            return True
        if triggers:
            self._devolver_os_gatilhos(
                handle, key, desired, triggers, what="end_game_session_trigger"
            )
        restore = _DesiredOutput()
        if game is not None and game.led is not None:
            if node is not None:
                with contextlib.suppress(Exception):
                    node.invalidate_cache()
            restore.led = desired.led
        if game is not None and game.player_leds is not None:
            restore.player_leds = desired.player_leds
        self._write_partial_output(
            handle, node, restore, what="game_session_close"
        )
        return True

    def _devolver_os_gatilhos(
        self,
        handle: pydualsense,
        key: str | None,
        desired: _DesiredOutput,
        lados: Iterable[str],
        *,
        what: str,
    ) -> None:
        """Tira o bloco do jogo dos `lados` do handle e devolve o efeito do perfil (ou Off)."""
        campos: dict[str, tuple[Side, str, str]] = {
            "left": ("left", "trigger_left", "_raw_trigger_left"),
            "right": ("right", "trigger_right", "_raw_trigger_right"),
        }
        for lado in lados:
            side, campo, atributo = campos[lado]
            with contextlib.suppress(Exception):
                setattr(handle, atributo, None)
            effect = getattr(desired, campo)
            try:
                if effect is not None:
                    self._apply_trigger(handle, side, effect)
                else:
                    self._reset_trigger(handle, side)
            except Exception as exc:
                logger.warning("output_handle_failed", op=what, key=key, err=str(exc))

    def soltar_o_gatilho_do_jogo_for(self, uniq: str, side: Side, bloco: bytes) -> bool:
        """Solta o lado `side` da camada do jogo de `uniq` se ele ainda é o `bloco` dado; devolve se
        soltou.

        Volta de quem pintou só o gatilho (servidor DSX): a luz e o outro lado ficam. Se outro dono
        repintou o lado, nada sai.
        """
        alvo = self._key_to_uniq(uniq)
        if alvo is None:
            return False
        lado = "left" if side == "left" else "right"
        with self._io_lock:
            do_jogo = self._game_triggers_by_uniq.get(alvo)
            if do_jogo is None or do_jogo.get(lado) != bytes(bloco):
                return False
            del do_jogo[lado]
            if not do_jogo:
                self._game_triggers_by_uniq.pop(alvo, None)
                self._jogo_provou_o_gatilho.discard(alvo)
            key = self._key_for_uniq(alvo)
            handle = self._handles.get(key) if key is not None else None
            desired = self._merged_desired_for_key(key) if key is not None else None
        logger.info("game_trigger_solto", uniq=alvo, lado=lado)
        if handle is not None and desired is not None:
            self._devolver_os_gatilhos(
                handle, key, desired, (lado,), what="soltar_o_gatilho_do_jogo"
            )
        return True

    def uniqs_do_destino(self) -> list[str]:
        """Os MACs que uma escrita sem endereço alcança agora: o do destino da aba Conexões
        (presente ou guardado) ou, em «Todos», o de cada controle aberto; handle sem MAC estável não
        entra.
        """
        with self._io_lock:
            _alvo, handles, ausente = _resolver_escopo(
                self._handles, self._output_target_key, broadcast=False
            )
        if ausente is not None:
            uniq = self._key_to_uniq(ausente)
            return [uniq] if uniq is not None else []
        destinos: list[str] = []
        for key, _handle in handles:
            uniq = self._key_to_uniq(key)
            if uniq is not None and uniq not in destinos:
                destinos.append(uniq)
        return destinos

    @staticmethod
    def _reset_trigger(handle: pydualsense, side: Side) -> None:
        """Volta um gatilho a Off (sem efeito) — o estado de fábrica do firmware."""
        from pydualsense.enums import TriggerModes

        trigger = handle.triggerL if side == "left" else handle.triggerR
        trigger.mode = TriggerModes.Off
        for idx in range(7):
            trigger.setForce(idx, 0)
        _acordar_a_volta_de(handle)

    def resolved_player_leds_for(
        self, uniq: str, *, incluir_coop: bool = False
    ) -> tuple[bool, bool, bool, bool, bool] | None:
        """Padrão de player-LED RESOLVIDO do controle `uniq` (leitura pura).

        `incluir_coop` soma a camada do co-op: é o que o controle MOSTRA, e o que o medidor do
        gesto devolve quando fecha.
        """
        with self._io_lock:
            return self._merged_desired_for_key(uniq, incluir_coop=incluir_coop).player_leds

    def resolved_led_for(self, uniq: str) -> tuple[int, int, int] | None:
        """Cor de lightbar RESOLVIDA do controle `uniq` (leitura pura; None = ninguém setou cor
        ainda).

        STATUS-01/COR-05: o MERGE POR CAMPO pelo mesmo resolvedor dos reasserts; fonte do
        `lightbar_source == "desired"` quando o nó sysfs não é gravável. O valor é PÓS-escala de
        brilho (D8: a cor pré-brilho exigiria refatorar o desejado; o contraste do traço se ajusta
        na borda da GUI).
        """
        with self._io_lock:
            return self._merged_desired_for_key(uniq).led


    def ouvir_o_mic(self, aviso: Callable[[], object]) -> Callable[[], None]:
        """Inscreve ``aviso()`` no sino do microfone (``IController.ouvir_o_mic``); devolve quem
        desfaz. O aviso roda no fio do report: só agenda, nunca espera."""
        with _TRAVA_DOS_SINOS:
            _SINOS_DO_MIC.append(aviso)

        def _desfazer() -> None:
            with _TRAVA_DOS_SINOS, contextlib.suppress(ValueError):
                _SINOS_DO_MIC.remove(aviso)

        return _desfazer

    def bordas_do_mic(self) -> dict[str, tuple[int, bool, float | None, bool]]:
        """Contador de APERTOS do botão do microfone, por `uniq`: `{uniq: (seq, mudo, quando,
        em_voo)}`.

        `seq` sobe quando o DEDO desce (O-BOTAO-DO-MIC-SO-OBEDECE-A-MAO-01); `mudo` é o que o último
        aperto PEDE; `quando` é o `time.monotonic()`; `em_voo` avisa que uma escrita nossa ainda não
        confirmou no bit (O-ECO-DO-ATO-SEM-OBJETO-01). Único lugar que vê todo report de todo
        controle COM identidade (`BUTTON_DOWN` não carrega `uniq` e `read_state()` só vê o
        primário); sem `uniq` resolvível fica de fora. O mapa da posse solta junto, por
        `_levar_ao_mapa_a_posse_que_a_mao_soltou`.
        """
        with self._io_lock:
            items = list(self._handles.items())
        out: dict[str, tuple[int, bool, float | None, bool]] = {}
        for key, handle in items:
            self._levar_ao_mapa_a_posse_que_a_mao_soltou(key, handle)
            uniq = self._key_to_uniq(key)
            if uniq is None:
                continue
            seq = getattr(handle, "_mic_mudo_seq", None)
            lido = getattr(handle, "_mic_mudo", None)
            if not isinstance(seq, int) or not isinstance(lido, bool):
                continue
            pedido = getattr(handle, "_mic_mudo_pedido", None)
            mudo = pedido if isinstance(pedido, bool) else lido
            quando = getattr(handle, "_mic_mudo_em", None)
            em_voo = bool(getattr(handle, "_mic_mudo_em_voo", False))
            out[uniq] = (seq, mudo, quando if isinstance(quando, float) else None, em_voo)
        return out

    def _levar_ao_mapa_a_posse_que_a_mao_soltou(self, key: str, handle: Any) -> None:
        """Leva ao mapa por-uniq a posse do mudo que o aperto soltou no handle
        (O-BOTAO-DO-MIC-SO-OBEDECE-A-MAO-01).

        Consome a marca `_mic_posse_solta_pela_mao` e é chamada de todo lugar que lê o mapa ou perde
        o handle (bordas, quem manda, saída do handle): o laço das bordas sozinho não bastava, o
        handle que sai leva a marca. Só solta se ninguém retomou a posse depois do aperto.
        """
        if not getattr(handle, "_mic_posse_solta_pela_mao", False):
            return
        handle._mic_posse_solta_pela_mao = False
        if getattr(handle, "_mic_mute_desejado", None) is not None:
            return
        uniq = self._key_to_uniq(key)
        if uniq is None:
            return
        self._registrar_posse_do_mudo(uniq, None)
        logger.info("mic_posse_solta_pela_mao", uniq=uniq)


    def describe_controllers(self) -> list[dict[str, object]]:
        """Descreve cada controle conectado (IPC `controller.list`): `{index, connected, transport,
        is_primary, uniq, battery_pct, battery_state, firmware, edge}`.

        `index` é a POSIÇÃO em `list(self._handles)` (0 = primário), o número do seletor
        (FEAT-DSX-CONTROLLER-SELECTOR-01); `uniq` é o MAC normalizado e `battery_pct` a bateria por
        controle (None sem dado; FEAT-STATE-PER-CONTROLLER-01). Sem nenhum conectado, devolve uma
        entrada offline (contrato "ao menos um item").
        """
        with self._io_lock:
            items = list(self._handles.items())
            primary = self._primary_key
        if not items:
            return [{"connected": False, "transport": None, "is_primary": False}]
        out: list[dict[str, object]] = []
        for idx, (key, handle) in enumerate(items):
            connected = bool(getattr(handle, "connected", False))
            out.append(
                {
                    "index": idx, "connected": connected,
                    "transport": self._detect_transport(handle) if connected else None,
                    "is_primary": key == primary,
                    "uniq": self._key_to_uniq(key),
                    "camada_da_usuaria": self.camada_da_usuaria_de(key),
                    **self._carga(handle, connected), **self._o_firmware_de(key, handle),
                }
            )
        return out

    @staticmethod
    def _key_to_uniq(key: str) -> str | None:
        """MAC normalizado da key de um handle, ou None quando a key é um path
        (FEAT-STATE-PER-CONTROLLER-01).

        Guarda de 12 dígitos hex: o path "/dev/hidrawN" viraria um pseudo-MAC ("deda4") no card da
        GUI.
        """
        from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

        normalized = norm_mac(key)
        if normalized is None or len(normalized) != 12:
            return None
        return normalized

    def _carga(self, handle: pydualsense, connected: bool) -> dict[str, object]:
        """As DUAS metades da bateria de um handle, num par que não se separa (BATERIA-PARADA-01
        B1).

        `battery_pct` e `battery_state` vêm do MESMO byte (`states[53]`: nibble baixo = nível, alto
        = carga). Desconectado devolve os dois `None`.
        """
        if not connected:
            return {"battery_pct": None, "battery_state": None}
        return {
            "battery_pct": self._read_battery_opt(handle),
            "battery_state": self._read_battery_state_opt(handle),
        }

    def reassert_resolved_outputs(self, *, verify: bool = False) -> None:
        """Re-aplica o desired RESOLVIDO de cada controle, pela rota que o alcança; percorre os
        HANDLES, não os nós (sem a regra do udev nenhum nó é gravável). O que cada um recebe é do
        `_repintar_a_luz_de_um`.
        """
        with self._io_lock:
            check = verify and not self._game_wins()
            posse = set(self._sysfs_written) if check else set()
            pode_player = self._pode_escrever_player_leds()
            nos = self._sysfs if isinstance(self._sysfs, dict) else {}
            alvos = [
                (key, handle, nos.get(key), self._merged_desired_for_key(key))
                for key, handle in self._handles.items()
            ]
        for key, handle, no, desired in alvos:
            with contextlib.suppress(Exception):
                self._repintar_a_luz_de_um(
                    key,
                    handle,
                    no,
                    desired,
                    pode_player=pode_player,
                    what="reassert_resolved_outputs",
                    verify=check and key in posse,
                )

    def defend_display(self) -> None:
        """Defesa de exibição: invalida os caches sysfs + reassert verificado."""
        with self._io_lock:
            self._defend_last_at = time.monotonic()
            nodes = list(self._sysfs.values())
            handles = list(self._handles.values())
        for node in nodes:
            with contextlib.suppress(Exception):
                node.invalidate_cache()
        for handle in handles:
            with contextlib.suppress(Exception):
                handle._quadro_da_luz = None
                handle._brilho_do_cabo = None
        self.reassert_resolved_outputs(verify=True)

    def set_output_mute(self, muted: bool) -> None:
        """Muta/desmuta TODA escrita de output HID (FEAT-NATIVE-OUTPUT-MUTE-01)."""
        with self._io_lock:
            self._output_mute = bool(muted)
            for handle in self._handles.values():
                with contextlib.suppress(Exception):
                    handle._output_muted = _esquecer_o_fio(handle, self._output_mute)
                    if not self._output_mute:
                        handle._last_out_report = None
                        handle._quadro_da_luz = None
            pode_player = self._pode_escrever_player_leds()
            nos = self._sysfs if isinstance(self._sysfs, dict) else {}
            reasserts = (
                [
                    (key, handle, nos.get(key), self._merged_desired_for_key(key))
                    for key, handle in self._handles.items()
                ]
                if not muted
                else []
            )
        for key, handle, no, desired in reasserts:
            with contextlib.suppress(Exception):
                self._repintar_a_luz_de_um(
                    key,
                    handle,
                    no,
                    desired,
                    pode_player=pode_player,
                    what="set_output_mute",
                )
        logger.info("backend_output_mute", muted=bool(muted))

    def set_output_target(self, index: int | None) -> int | None:
        """Define o ALVO das ações de output (FEAT-DSX-CONTROLLER-SELECTOR-01)."""
        with self._io_lock:
            if index is None:
                self._output_target_key = None
                return None
            keys = list(self._handles)
            if not (0 <= index < len(keys)):
                self._output_target_key = None
                return None
            self._output_target_key = keys[index]
            return index

    def get_output_target_index(self) -> int | None:
        """Posição atual do alvo de output, ou None (FEAT-DSX-CONTROLLER-SELECTOR-01)."""
        with self._io_lock:
            key = self._output_target_key
            if key is None or key not in self._handles:
                return None
            return list(self._handles).index(key)

    def get_output_target_uniq(self) -> str | None:
        """MAC do alvo de output de AGORA, ou None quando o alvo é "todos"."""
        with self._io_lock:
            key = self._output_target_key
            if key is None or key not in self._handles:
                return None
        return self._key_to_uniq(key)

    def get_battery(self) -> int:
        ds = self._ds
        if ds is None:
            return 0
        return self._read_battery_raw(ds)

    def get_transport(self) -> Transport:
        return self._transport

    def _require(self) -> pydualsense:
        ds = self._ds
        if ds is None:
            raise RuntimeError("pydualsense não inicializado — chamar connect() antes")
        return ds

    @staticmethod
    def _detect_transport(ds: pydualsense) -> Transport:
        con = getattr(ds, "conType", None)
        if con is None:
            return "usb"
        name = str(getattr(con, "name", con)).lower()
        return "usb" if "usb" in name else "bt"

    @staticmethod
    def _read_battery_opt(ds: pydualsense) -> int | None:
        """Bateria 0-100 de UM handle, ou None se indisponível (BATERIA-QUE-PULA-01, 16/09/2026).

        Só getattrs no `DSBattery` (sem HID I/O; seguro fora do `_io_lock`). `Level` nasce 0, então
        0 é «ninguém reportou»: devolve None, nunca «0%» na reconexão (um DualSense real reporta ao
        menos 5). `_read_battery_raw` segue convertendo None em 0 (contrato legado de
        `core/controller.py`); quem quer saber se HÁ dado pergunta aqui.
        """
        battery = getattr(ds, "battery", None)
        level = getattr(battery, "Level", None) if battery is not None else None
        if level is None:
            return None
        try:
            value = int(level)
        except (TypeError, ValueError):
            return None
        if value <= 0:
            return None
        return max(0, min(100, value))

    @staticmethod
    def _read_battery_state_opt(ds: pydualsense) -> str | None:
        """Estado de carga de UM handle (:data:`ESTADO_DE_CARGA`), ou None."""
        battery = getattr(ds, "battery", None)
        if battery is None:
            return None
        level = getattr(battery, "Level", None)
        estado = getattr(battery, "State", None)
        if level is None or estado is None:
            return None
        try:
            if int(level) <= 0:
                return None
            nibble = int(estado)
        except (TypeError, ValueError):
            return None
        return ESTADO_DE_CARGA.get(nibble & 0x0F)

    @staticmethod
    def _read_battery_raw(ds: pydualsense) -> int:
        value = PyDualSenseController._read_battery_opt(ds)
        return 0 if value is None else value

    @staticmethod
    def _coerce_mode(mode: int) -> object:
        from pydualsense.enums import TriggerModes
        try:
            return TriggerModes(mode)
        except ValueError:
            logger.warning("trigger_mode_fora_do_enum_mantendo_raw", mode=mode)
            return mode


    _posto_vago_de: str | None = None
    _espera_do_posto: Callable[[str], bool] | None = None

    def set_espera_do_posto(self, pergunta: Callable[[str], bool] | None) -> None:
        """Pendura quem decide se o posto do primário que caiu ESPERA por ele."""
        with self._io_lock:
            self._espera_do_posto = pergunta

    _posto_fica_no_jogo: Callable[[], bool] | None = None
    _carta_menor_esperando: str | None = None
    _voltou_com_o_jogo: frozenset[str] = frozenset()
    _mesa_da_carta: frozenset[str] = frozenset()

    def set_o_posto_fica_no_jogo(self, pergunta: Callable[[], bool] | None) -> None:
        """Pendura quem decide se o posto ocupado fica com quem joga nele, mesmo com carta menor."""
        with self._io_lock:
            self._posto_fica_no_jogo = pergunta

    def _quem_voltou_com_o_jogo_locked(self, chaves: list[str]) -> frozenset[str]:
        """Quem entrou na mesa com o jogo segurando o boneco 1: a carta dele não leva o posto."""
        mesa = frozenset(chaves)
        if self._o_posto_fica_no_jogo_locked():
            chegaram = mesa - self._mesa_da_carta
            self._voltou_com_o_jogo = (self._voltou_com_o_jogo | chegaram) & mesa
        else:
            self._voltou_com_o_jogo = frozenset()
        self._mesa_da_carta = mesa
        return self._voltou_com_o_jogo

    def _o_posto_fica_no_jogo_locked(self) -> bool:
        """O jogo segura o boneco 1 com quem está no posto (D-2409, D-3009)."""
        pergunta = self._posto_fica_no_jogo
        if pergunta is None:
            return False
        try:
            return bool(pergunta())
        except Exception as exc:
            logger.warning("posto_do_p1_pergunta_falhou", err=str(exc))
            return False

    _p1_com_o_de_fora: Callable[[], bool] | None = None
    _posto_com_o_de_fora: bool = False

    def set_o_p1_com_o_de_fora(self, pergunta: Callable[[], bool] | None) -> None:
        """Pendura quem decide se o controle de fora segue no boneco 1 quando um DualSense chega."""
        with self._io_lock:
            self._p1_com_o_de_fora = pergunta

    def _o_posto_segue_com_o_de_fora_locked(self) -> bool:
        """Com o jogo segurando o boneco 1 com um controle de fora, quem chega não senta no posto.

        O assento é do jogador, não do tipo de controle (D-3009-COM-O-JOGO-O-LUGAR-GUARDADO-ESPERA):
        o posto fica sem primário, o DualSense que chega (o deposto na reserva também) senta no
        primeiro lugar livre do co-op, e o ``read_state`` diz o posto ocupado, como na vaga.
        """
        pergunta = self._p1_com_o_de_fora
        segue = False
        if pergunta is not None and self._handles:
            try:
                segue = bool(pergunta())
            except Exception as exc:
                logger.warning("posto_do_p1_pergunta_falhou", err=str(exc))
        if segue != self._posto_com_o_de_fora:
            logger.info("posto_do_p1_com_o_de_fora", segue=segue)
        self._posto_com_o_de_fora = segue
        return segue

    def _uniq_do_dono_do_posto(self) -> str | None:
        """O MAC do dono do posto de P1: o primário, ou quem a vaga espera (o que o `primary_uniq`
        responde).

        Durante a vaga o vpad do P1 segue sendo DO P1: rumble e cor do jogo miram o P1 ausente e são
        descartados com log (BROADCAST-PROIBIDO-01); a máscara segue com ele e o co-op não o senta
        como secundário.
        """
        chave = self._primary_key or self._posto_vago_de
        return self._key_to_uniq(chave) if chave else None

    def _quem_senta_no_posto(self, sentado: str | None = None) -> str | None:
        """Quem ocupa o posto de P1 que ficou vazio — ou None, se ele ESPERA. Chamado pelo
        `_recompute_primary`, sob o `_io_lock`.

        Com o primário `sentado`, a pergunta é se a carta menor chegou (`_a_carta_menor_locked`,
        O-MODO-XBOX-NAO-E-QUEDA-02 item 4); com o posto vazio, senta quem tem a carta menor.
        `D-2409-O-JOGO-ESPERA-O-LUGAR-GUARDADO`: o posto fica VAGO (vpad do P1 de pé e parado)
        quando a reserva do posto (`_primario_deposto`, `PRIMARIO_RESERVA_SEC`, `relogio_do_prazo`)
        e a pergunta pendurada (`set_espera_do_posto`: co-op, jogo com a autoridade e lugar
        guardado) dizem sim. Sem handle nenhum não há vaga.
        """
        if sentado is not None and sentado in self._handles:
            return self._a_carta_menor_locked(sentado)
        if self._o_posto_segue_com_o_de_fora_locked():
            return None
        reserva = self._primario_deposto
        pergunta = self._espera_do_posto
        if reserva is not None and self._handles and self._a_troca_espera_locked(reserva[0]):
            if self._posto_vago_de != reserva[0]:
                self._posto_vago_de = reserva[0]
                logger.info(
                    "posto_do_p1_espera",
                    key=reserva[0],
                    transporte=self._transport,
                    motivo="troca_de_transporte",
                )
            return None
        if reserva is not None and pergunta is not None and self._handles:
            chave = reserva[0]
            uniq = self._key_to_uniq(chave)
            if uniq is not None and chave not in self._handles:
                try:
                    espera = bool(pergunta(uniq))
                except Exception as exc:
                    logger.warning("posto_do_p1_pergunta_falhou", err=str(exc))
                    espera = False
                if espera:
                    if self._posto_vago_de != chave:
                        self._posto_vago_de = chave
                        logger.info(
                            "posto_do_p1_espera", key=chave, transporte=self._transport
                        )
                    return None
        if self._posto_vago_de is not None:
            logger.info("posto_do_p1_liberado", key=self._posto_vago_de)
            self._posto_vago_de = None
        return next(iter(self._na_ordem_da_carta_locked(list(self._handles))), None)

    def _ds_depois_da_vaga(self) -> pydualsense | None:
        """O handle do P1 para o `read_state` enquanto o posto está vago."""
        with self._io_lock:
            if self._primary_key is None and self._posto_vago_de is not None:
                self._recompute_primary()
            elif self._primary_key is not None:
                self._posto_vago_de = None
            return self._ds

    _carga_do_posto: tuple[int, str | None] = (0, None)

    def _ler_a_carga_do_posto(self, ds: pydualsense) -> tuple[int, str | None]:
        """A carga do primário, lida no tique do `read_state` e guardada para a vaga
        (BATERIA-PARADA-01); `battery_pct` sempre `int`, 0 enquanto não reportou.
        """
        carga = (self._read_battery_raw(ds), self._read_battery_state_opt(ds))
        self._carga_do_posto = carga
        return carga

    def _carga_do_posto_vago(self) -> dict[str, Any]:
        """A carga do topo quando o `read_state` não tem primário."""
        if self._posto_vago_de is None:
            return {"battery_pct": 0, "battery_state": None}
        battery, carga = self._carga_do_posto
        return {"battery_pct": battery, "battery_state": carga}


    _trocas_de_transporte: dict[str, float] | None = None
    _transportes_da_sessao: dict[str, set[str]] | None = None

    def iniciar_troca_de_transporte(self, uniq: str, *, motivo: str) -> bool:
        """Segura o lugar do controle `uniq` enquanto ele troca de transporte."""
        from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

        alvo = norm_mac(uniq)
        if not alvo or len(alvo) != 12:
            return False
        with self._io_lock:
            trocas = self._trocas_de_transporte
            if trocas is None:
                trocas = self._trocas_de_transporte = {}
            trocas[alvo] = self._relogio() + PRAZO_DA_TROCA_DE_TRANSPORTE_S
        logger.info(
            "troca_de_transporte_iniciada",
            uniq=_endereco_mascarado(alvo),
            motivo=motivo,
            prazo_s=PRAZO_DA_TROCA_DE_TRANSPORTE_S,
        )
        return True

    def cancelar_troca_de_transporte(self, uniq: str, *, motivo: str) -> None:
        """Solta a marca — a troca não vai acontecer (o rádio não caiu)."""
        from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

        alvo = norm_mac(uniq)
        with self._io_lock:
            trocas = self._trocas_de_transporte
            if not trocas or not alvo or trocas.pop(alvo, None) is None:
                return
        logger.info(
            "troca_de_transporte_cancelada", uniq=_endereco_mascarado(alvo), motivo=motivo
        )

    def em_troca_de_transporte(self, uniq: str | None) -> bool:
        """O controle `uniq` está trocando de transporte (ou acabou de trocar)?"""
        from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

        alvo = norm_mac(uniq) if uniq else None
        with self._io_lock:
            return self._troca_valida_locked(alvo) or self._a_volta_ja_comecou_locked(alvo)

    def trocas_de_transporte_pendentes(self) -> frozenset[str]:
        """Os MACs que estão FORA da mesa por estarem trocando de transporte."""
        with self._io_lock:
            presentes = {
                self._key_to_uniq(key)
                for key, handle in self._handles.items()
                if bool(getattr(handle, "connected", False))
            }
            trocas = dict(self._trocas_de_transporte or {})
            return frozenset(
                uniq
                for uniq in trocas
                if uniq not in presentes and self._troca_valida_locked(uniq)
            )

    def transportes_dos_alvos(self) -> dict[str, str]:
        """`{key: 'usb' | 'bt'}` dos controles conectados AGORA."""
        with self._io_lock:
            items = list(self._handles.items())
        return {
            key: self._detect_transport(handle)
            for key, handle in items
            if bool(getattr(handle, "connected", False))
        }

    def _troca_valida_locked(self, uniq: str | None) -> bool:
        """A marca de `uniq` ainda vale? Vencida, sai (com uma linha). Sob `_io_lock`."""
        trocas = self._trocas_de_transporte
        if not uniq or not trocas or uniq not in trocas:
            return False
        if self._relogio() < trocas[uniq]:
            return True
        del trocas[uniq]
        logger.info("troca_de_transporte_venceu", uniq=_endereco_mascarado(uniq))
        return False

    def _a_troca_espera_locked(self, key: str) -> bool:
        """O posto de `key` espera pela peça porque a peça está trocando de transporte?"""
        return key not in self._handles and self._troca_valida_locked(self._key_to_uniq(key))

    def _o_handle_se_troca_locked(self, key: str, pedido: bytes) -> bool:
        """O handle de `key` se troca na volta: o nó mudou, ou a leitura dele morreu sem fecho."""
        return self._o_no_mudou_locked(key, pedido) or self._a_leitura_morreu_locked(key)

    def _a_leitura_morreu_locked(self, key: str) -> bool:
        """A volta do handle de `key` saiu (``connected`` falso) sem ninguém o estar fechando."""
        handle = self._handles.get(key)
        return (
            handle is not None
            and getattr(handle, "connected", True) is False
            and not getattr(handle, "_fechando", False)
        )

    def _o_no_mudou_locked(self, key: str, pedido: bytes) -> bool:
        """A key segue na mesa, mas por OUTRO nó — o handle aberto é de um nó morto."""
        atual = getattr(self._handles.get(key), "_pinned_path", None)
        return isinstance(atual, bytes) and isinstance(pedido, bytes) and atual != pedido

    def _religar_o_primario_trocado_locked(self) -> None:
        """O primário trocou de nó sem trocar de key: o transporte e os leitores seguem."""
        chave = self._primary_key
        if chave is None or chave not in self._handles:
            return
        self._transport = self._detect_transport(self._handles[chave])
        with contextlib.suppress(Exception):
            self._evdev.request_reopen(reason="troca_de_transporte")
        if self._motion_reader is not None:
            with contextlib.suppress(Exception):
                self._motion_reader.request_reopen("troca_de_transporte")
        logger.info("controller_primary_bound", transport=self._transport, motivo="troca_de_no")

    def _anotar_os_transportes_locked(
        self, novos: list[tuple[str, pydualsense]], trocados: Mapping[str, str]
    ) -> None:
        """Guarda por onde cada controle esteve, e fecha a troca de quem voltou."""
        if not novos:
            return
        sessao = self._transportes_da_sessao
        if sessao is None:
            sessao = self._transportes_da_sessao = {}
        agora = self._relogio()
        for key, handle in novos:
            try:
                transporte = self._detect_transport(handle)
            except Exception:
                continue
            sessao.setdefault(key, set()).add(transporte)
            uniq = self._key_to_uniq(key)
            if uniq is None:
                continue
            trocas = self._trocas_de_transporte
            if trocas is None:
                trocas = self._trocas_de_transporte = {}
            if self._troca_valida_locked(uniq):
                trocas[uniq] = min(trocas[uniq], agora + FOLGA_DEPOIS_DA_TROCA_S)
                logger.info(
                    "troca_de_transporte_concluida",
                    uniq=_endereco_mascarado(uniq),
                    transporte=transporte,
                )
            elif key in trocados and trocados[key] != transporte:
                trocas[uniq] = agora + FOLGA_DEPOIS_DA_TROCA_S
                logger.info(
                    "troca_de_transporte_concluida",
                    uniq=_endereco_mascarado(uniq),
                    transporte=transporte,
                    motivo="no_trocado_no_mesmo_tique",
                )

    def _quem_volta_pelo_radio_locked(self, key: str, handle: Any) -> str | None:
        """O MAC de `key` se o handle que sai é o CABO de quem já esteve no rádio."""
        uniq = self._key_to_uniq(key)
        if uniq is None:
            return None
        try:
            transporte = self._detect_transport(handle)
        except Exception:
            return None
        if transporte != "usb" or "bt" not in (self._transportes_da_sessao or {}).get(key, ()):
            return None
        return uniq

    def _a_volta_ja_comecou_locked(self, uniq: str | None) -> bool:
        """O cabo de `uniq` saiu e o `connect()` ainda não podou o handle dele."""
        if not uniq:
            return False
        for key, handle in self._handles.items():
            if self._key_to_uniq(key) != uniq:
                continue
            if bool(getattr(handle, "connected", False)):
                return False
            return self._quem_volta_pelo_radio_locked(key, handle) is not None
        return False

    def _segurar_a_volta_pelo_radio_locked(self, key: str, handle: Any) -> None:
        """O cabo saiu de um controle que veio do rádio: o lugar espera ele voltar."""
        uniq = self._quem_volta_pelo_radio_locked(key, handle)
        if uniq is None:
            return
        trocas = self._trocas_de_transporte
        if trocas is None:
            trocas = self._trocas_de_transporte = {}
        trocas[uniq] = self._relogio() + PRAZO_DA_TROCA_DE_TRANSPORTE_S
        logger.info(
            "troca_de_transporte_iniciada",
            uniq=_endereco_mascarado(uniq),
            motivo="o_cabo_saiu",
            prazo_s=PRAZO_DA_TROCA_DE_TRANSPORTE_S,
        )

    def clear_user_output_fields(
        self,
        uniqs: Iterable[str] | None,
        campos: Iterable[str],
    ) -> None:
        """Solta da camada da USUÁRIA só os `campos` dos controles `uniqs`."""
        with self._io_lock:
            alvos = (None if uniqs is None
                     else {a for u in uniqs if (a := self._key_to_uniq(u)) is not None})
            quais = set(campos)
            for uniq, donos in list(self._desired_owner_by_uniq.items()):
                if alvos is not None and uniq not in alvos:
                    continue
                override = self._desired_by_uniq.get(uniq)
                for campo, dono in list(donos.items()):
                    if dono != _LAYER_USER or campo not in quais:
                        continue
                    del donos[campo]
                    if override is not None:
                        setattr(override, campo, None)
            self._prune_overrides_locked()

    def camada_da_usuaria_de(self, uniq: str) -> list[str]:
        """Os campos de saída que a usuária fixou em `uniq` e que ainda valem (leitura pura).

        A camada da usuária sobrevive a hotplug e vence todo perfil automático, e o `led.set`, o
        `trigger.*` e o `led.player_set` com `uniq` entram ali. É a memória que o estado completo
        publica por controle (`controllers[].camada_da_usuaria`): sem a lista a volta de um ajuste
        pelo IPC seria invisível. Lista vazia = o controle não tem ajuste próprio; os nomes são os
        campos de `_OUTPUT_FIELDS`, em ordem.
        """
        alvo = self._key_to_uniq(uniq)
        if alvo is None:
            return []
        with self._io_lock:
            donos = self._desired_owner_by_uniq.get(alvo, {})
            override = self._desired_by_uniq.get(alvo)
            return [
                campo
                for campo in _OUTPUT_FIELDS
                if donos.get(campo) == _LAYER_USER
                and getattr(override, campo, None) is not None
            ]

    def _cartas_locked(self, chaves: list[str]) -> dict[str, int]:
        """A carta de cada key de `chaves` — vazio quando a mesa não tem carta.

        Com lâmpada acesa para todos, a lâmpada é a carta. Sem lâmpada para todos,
        a carta de TODOS é a mesa que vai sentar (``numeros_ao_sentar`` do
        registro, o dono do número que a lâmpada acende no tique seguinte);
        sem a resposta dele, quem não tem lâmpada fica DEPOIS de quem tem, na
        ordem da fila. O porquê (OS-QUATRO-EM-HARMONIA-01 e a MAC-DA-VOLTA):
        docs/research/o-porque-dos-modulos.md, «A carta de quem não tem lâmpada».
        """
        uniqs = {k: self._key_to_uniq(k) for k in chaves}
        lampadas = {k: self._numero_do_slot(u) for k, u in uniqs.items()}
        acesas = {k: n for k, n in lampadas.items() if n is not None}
        if chaves and len(acesas) == len(chaves):
            return acesas
        vai_sentar = self._mesa_que_vai_sentar(uniqs)
        if chaves and len(vai_sentar) == len(chaves):
            return vai_sentar
        consulta = getattr(self._auto_output_provider, "posto_na_fila", None)
        if not callable(consulta):
            return self._depois_das_acesas(chaves, acesas, {})
        postos: dict[str, int | None] = {}
        for chave, uniq in uniqs.items():
            posto: int | None = None
            if uniq is not None:
                with contextlib.suppress(Exception):
                    bruto = consulta(uniq)
                    if isinstance(bruto, int) and not isinstance(bruto, bool):
                        posto = bruto
            postos[chave] = posto
        if acesas:
            return self._depois_das_acesas(chaves, acesas, postos)
        conhecidos = [p for p in postos.values() if p is not None]
        if not conhecidos:
            return {}
        fim = max(conhecidos) + 1
        return {k: (p if p is not None else fim) for k, p in postos.items()}

    def _mesa_que_vai_sentar(self, uniqs: dict[str, str | None]) -> dict[str, int]:
        """Key -> o número de quando todos estiverem na mesa; vazio sem a resposta do registro."""
        consulta = getattr(self._auto_output_provider, "numeros_ao_sentar", None)
        if not callable(consulta):
            return {}
        bruto = consulta([u for u in uniqs.values() if u is not None])
        if not isinstance(bruto, dict):
            return {}
        return {
            k: n
            for k, u in uniqs.items()
            if u is not None and isinstance(n := bruto.get(u), int) and not isinstance(n, bool)
        }

    @staticmethod
    def _depois_das_acesas(
        chaves: list[str], acesas: dict[str, int], postos: dict[str, int | None]
    ) -> dict[str, int]:
        """As lâmpadas acesas ficam; quem não tem lâmpada vem depois, na ordem da fila."""
        if not acesas:
            return {}
        faltam = [k for k in chaves if k not in acesas]
        na_fila = sorted(
            faltam,
            key=lambda k: (postos.get(k) is None, postos.get(k) or 0, faltam.index(k)),
        )
        fim = max(acesas.values()) + 1
        return {**acesas, **{k: fim + i for i, k in enumerate(na_fila)}}

    def _na_ordem_da_carta_locked(self, chaves: list[str]) -> list[str]:
        """`chaves` na ordem da carta; o empate e a falta de carta ficam na de entrada."""
        cartas = self._cartas_locked(chaves)
        if not cartas:
            return list(chaves)
        return sorted(chaves, key=cartas.__getitem__)

    def _a_carta_menor_locked(self, sentado: str) -> str:
        """O primário `sentado` fica — a não ser que a carta MENOR esteja na mesa."""
        chaves = list(self._handles)
        cartas = self._cartas_locked(chaves)
        if sentado not in cartas:
            return sentado
        voltaram = self._quem_voltou_com_o_jogo_locked(chaves)
        melhor = min(chaves, key=cartas.__getitem__)
        if cartas[melhor] >= cartas[sentado]:
            self._carta_menor_esperando = None
            return sentado
        if melhor in voltaram:
            if self._carta_menor_esperando != melhor:
                self._carta_menor_esperando = melhor
                logger.info(
                    "primario_fica_no_jogo",
                    uniq=_endereco_mascarado(self._key_to_uniq(sentado)),
                    carta_menor=_endereco_mascarado(self._key_to_uniq(melhor)),
                )
            return sentado
        self._carta_menor_esperando = None
        logger.info(
            "primario_segue_a_carta",
            uniq=_endereco_mascarado(self._key_to_uniq(melhor)),
            antes=_endereco_mascarado(self._key_to_uniq(sentado)),
            carta=cartas[melhor],
            carta_de_antes=cartas[sentado],
        )
        return melhor

    def seguir_a_carta(self) -> bool:
        """O posto de P1 segue a carta 1 sem esperar hotplug. Devolve se ele andou."""
        with self._io_lock:
            antes = self._primary_key
            self._recompute_primary()
            return self._primary_key != antes

    def seguir_o_numero_pedido(self, uniqs: Iterable[str]) -> bool:
        """O pedido de número da tela reelege o primário na hora, pela regra do tique.

        D-2311-O-NUMERO-DO-JOGADOR-TROCA-PELA-TELA-COM-O-JOGO-ABERTO: quem a tela pediu deixa de
        contar como quem voltou com o jogo segurando o boneco 1 (`_quem_voltou_com_o_jogo_locked`),
        e o `_recompute_primary` elege a carta menor como no `seguir_a_carta`. Devolve se o posto
        andou.
        """
        from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

        pedidos = {u for u in (norm_mac(str(c)) for c in uniqs) if u}
        with self._io_lock:
            chaves = frozenset(k for k in self._handles if self._key_to_uniq(k) in pedidos)
            self._voltou_com_o_jogo = self._voltou_com_o_jogo - chaves
            if self._carta_menor_esperando in chaves:
                self._carta_menor_esperando = None
            antes = self._primary_key
            self._recompute_primary()
            return self._primary_key != antes

    def _o_firmware_de(self, key: str, handle: object) -> dict[str, object]:
        """`{firmware, edge}` de um controle, para o `controller.list` (e o doctor).

        `firmware` é o `update_version` que a conexão leu (None antes disso). Lê um dict que só a
        conexão escreve, sem o `_io_lock` que a leitura da feature segura: o tique de estado não
        espera pela leitura.
        """
        uniq = self._key_to_uniq(key)
        return {
            "firmware": self._firmware_por_uniq.get(uniq) if uniq is not None else None,
            "edge": bool(getattr(handle, "is_edge", False)),
        }

    def pintar_a_barra_sem_lembrar(self, uniq: str, rgb: tuple[int, int, int]) -> bool:
        """Pinta `rgb` na barra SÓ do controle `uniq`, SEM tocar no estado desejado.

        É o quadro do efeito da luz (`luz_animada`): o desejado continua o do perfil, o do gesto
        e o do jogo, e o `reassert_resolved_outputs` devolve a barra a ele quando o efeito para.
        Devolve se o quadro saiu.
        """
        alvo = self._key_to_uniq(uniq)
        if alvo is None:
            return False
        with self._io_lock:
            key = self._key_for_uniq(alvo)
            handle = self._handles.get(key) if key is not None else None
            node = self._sysfs.get(key) if key is not None else None
        if handle is None:
            return False
        return self._write_partial_output(
            handle, node, _DesiredOutput(led=rgb), what="efeito_da_luz"
        )

    def pintar_as_luzinhas_sem_lembrar(
        self, uniq: str, bits: tuple[bool, bool, bool, bool, bool], degrau: int
    ) -> bool:
        """Acende `bits` nas luzinhas de número SÓ do controle `uniq`, SEM tocar no desejado.

        É o quadro do medidor do gesto (`volta_dos_acessorios`), irmão de
        `pintar_a_barra_sem_lembrar`: o número do jogador (o do perfil, o da troca automática e o
        do co-op) continua no desejado, e o próximo aplicar o devolve. Devolve se o quadro saiu.
        """
        alvo = self._key_to_uniq(uniq)
        if alvo is None:
            return False
        with self._io_lock:
            key = self._key_for_uniq(alvo)
            handle = self._handles.get(key) if key is not None else None
            node = self._sysfs.get(key) if key is not None else None
        if handle is None:
            return False
        return self._write_partial_output(
            handle, node,
            _DesiredOutput(player_leds=tuple(bits), player_led_brightness=degrau),  # type: ignore[arg-type]
            what="medidor_das_luzinhas",
        )

    def pintar_o_quadro_da_luz_sem_lembrar(
        self,
        uniq: str,
        rgb: tuple[int, int, int],
        luzinhas: tuple[bool, bool, bool, bool, bool] | None,
    ) -> bool:
        """Barra e luzinhas do controle `uniq` NUM quadro só, SEM tocar no estado desejado.

        É o quadro das Estrelas (`luz_animada`): a cor da barra e as luzinhas que cintilam saem
        juntas, então no rádio é UM report 0x31 (cada report custa duas fatias) e no cabo a cor e o
        número vão pelo nó e o degrau pelo report USB. `luzinhas` `None` mostra o número que o
        controle tem (o do perfil, o da troca automática e o do co-op), no degrau resolvido dele.
        """
        alvo = self._key_to_uniq(uniq)
        if alvo is None:
            return False
        with self._io_lock:
            key = self._key_for_uniq(alvo)
            handle = self._handles.get(key) if key is not None else None
            node = self._sysfs.get(key) if key is not None else None
            if handle is None:
                return False
            resolvido = self._merged_desired_for_key(alvo, incluir_coop=True)
        bits = luzinhas if luzinhas is not None else resolvido.player_leds
        return self._write_partial_output(
            handle, node,
            _DesiredOutput(
                led=rgb, player_leds=bits, player_led_brightness=resolvido.player_led_brightness),
            what="estrelas_da_luz",
        )

    _repinturas_da_luz: int = 0

    @property
    def repinturas_da_luz(self) -> int:
        """O contador das repinturas da luz resolvida; só sobe, e o ``luz_animada`` o lê."""
        return self._repinturas_da_luz

    def desligar_o_controle(self, uniq: str) -> bool:
        """Desliga UM controle, pelo endereço dele, sem tocar nos outros do mesmo adaptador.

        O-CONTROLE-SE-DESLIGA-PELO-BOTAO-PELO-GESTO-E-PELA-OCIOSIDADE-01: o SET_FEATURE `0x08`
        («Set Bluetooth Control», 47 B, `buf[1] = 2`) sai no hidraw DESTE controle, assinado com a
        semente `0x53`, fora do `_io_lock`. Só pelo rádio: no cabo a energia vem do fio e o efeito
        do `0x08` não foi medido: recusa. Devolve se o pedido saiu inteiro, no nó que a conferência
        do endereço provou ser DESTE controle, e o handle não trocou.
        """
        mascarado = _endereco_mascarado(uniq)
        with self._io_lock:
            key = self._key_for_uniq(uniq)
            handle = self._handles.get(key) if key is not None else None
            caminho = getattr(handle, "_pinned_path", None)
            if key is None or handle is None or not isinstance(caminho, bytes):
                logger.info("controle_desligar_recusado", uniq=mascarado, motivo="sem_controle")
                return False
            if self._detect_transport(handle) != "bt":
                logger.info("controle_desligar_recusado", uniq=mascarado, motivo="cabo")
                return False
            pedido, opener, path = pedido_de_desligar(), self._feature_opener, os.fsdecode(caminho)
        esperado = self._key_to_uniq(key)
        if esperado is not None:
            opener = _opener_que_confere(opener, esperado)
        try:
            escritos = _write_feature_via_hidraw(path, pedido, opener=opener)
        except NoDeOutroControleError:
            logger.info("controle_desligar_recusado", uniq=mascarado, motivo="no_de_outro_controle")
            return False
        except OSError as exc:
            logger.warning("controle_desligar_falhou", uniq=mascarado, err=str(exc))
            return False
        with self._io_lock:
            trocado = self._handles.get(key) is not handle
        logger.info("controle_desligado", uniq=mascarado, escritos=escritos, trocado=trocado)
        return not trocado and escritos == len(pedido)

    def set_trigger_scales(self, scales: Mapping[str, float] | None = None) -> None:
        """SUBSTITUI o mapa da «Intensidade do gatilho» por-uniq (1,0 = 100% do trilho).

        Abaixo de 100% vira o nibble alto do `common[36]`; acima, o reforço das forças do bloco
        (`_forca_do_gatilho`). Irmão de :meth:`set_rumble_scales`; ausente = 100%.
        """
        novo: dict[str, float] = {}
        for uniq, fator in (scales or {}).items():
            alvo = self._key_to_uniq(uniq)
            if alvo is None:
                logger.warning("escala_do_gatilho_sem_mac_ignorada", uniq=uniq)
                continue
            novo[alvo] = max(0.0, float(fator))
        with self._io_lock:
            self._trigger_scale_by_uniq: dict[str, float] = novo
            self._empurrar_as_intensidades()

    def set_rumble_base(self, base: float | None = None) -> None:
        """A força do perfil global (1,0 = 100%), por baixo do fator RELATIVO de cada peça.

        O mapa de :meth:`set_rumble_scales` guarda ``peça / global`` (`fator_da_unidade`), e o funil
        multiplica a política global por ele; o firmware precisa da força ABSOLUTA, a que a 05
        mostra. ``None`` (o ``auto``, que muda com a bateria) = 100%: o software segue sozinho.
        """
        valor = 1.0 if base is None else max(0.0, float(base))
        with self._io_lock:
            self._rumble_base: float = valor
            self._empurrar_as_intensidades()

    def escala_do_gatilho_de(self, uniq: str) -> float | None:
        """A «Intensidade do gatilho» da peça ``uniq``, ou ``None`` (100%)."""
        alvo = self._key_to_uniq(uniq)
        mapa = getattr(self, "_trigger_scale_by_uniq", None) or {}
        return mapa.get(alvo) if alvo is not None else None

    def _trocar_o_mapa_das_intensidades(self, nome: str, novo: dict[str, float]) -> None:
        """Troca o mapa ``nome`` (vibração ou gatilho) e põe a escala nova em cada handle."""
        with self._io_lock:
            setattr(self, nome, novo)
            self._empurrar_as_intensidades()

    def _reaplicar_com_as_intensidades(self, key: str, handle: Any) -> None:
        """O handle novo nasce com a intensidade do controle dele, antes do `_reapply_desired`."""
        self._empurrar_as_intensidades(so=key)
        self._reapply_desired(key, handle)

    def _empurrar_as_intensidades(self, so: str | None = None) -> None:
        """Põe em cada handle (ou só no ``so``) a escala da vibração e a do gatilho dele.

        A da vibração é a força ABSOLUTA da peça: o fator do mapa de :meth:`set_rumble_scales`
        vezes a base do global (:meth:`set_rumble_base`), a MESMA conta do funil que já pôs a força
        no byte do motor. Com a conta o firmware só tira o que o software já tirou, e o resto nunca
        satura; com o fator relativo sozinho, um global acima de 100% fazia o firmware tirar mais
        que o funil. A volta lê as duas no `_build_common`, nos dois transportes e nos quatro
        controles.
        """
        with self._io_lock:
            handles = getattr(self, "_handles", None) or {}
            alvos = [(k, h) for k, h in handles.items() if so is None or k == so]
            vibracao = dict(getattr(self, "_rumble_scale_by_uniq", None) or {})
            gatilho = dict(getattr(self, "_trigger_scale_by_uniq", None) or {})
            base = float(getattr(self, "_rumble_base", 1.0))
        for key, handle in alvos:
            uniq = self._key_to_uniq(key)
            escala_vib = (vibracao.get(uniq, 1.0) if uniq is not None else 1.0) * base
            escala_gat = gatilho.get(uniq, 1.0) if uniq is not None else 1.0
            if getattr(handle, "_escala_da_vibracao", 1.0) != escala_vib:
                handle._escala_da_vibracao = escala_vib
            if getattr(handle, "_escala_do_gatilho", 1.0) != escala_gat:
                handle._escala_do_gatilho = escala_gat


ESTADO_DE_CARGA: dict[int, str] = {
    0x0: "descarregando",
    0x1: "carregando",
    0x2: "cheio",
    0xA: "fora_de_faixa",
    0xB: "fora_de_faixa",
    0xF: "erro",
}


_RELOGIO_DOS_PRAZOS: int = getattr(time, "CLOCK_BOOTTIME", time.CLOCK_MONOTONIC)


def relogio_do_prazo() -> float:
    """Segundos no relógio dos dois prazos — o dono ÚNICO (O-ASSENTO-GUARDADO-NAO-ANDA-02).

    Posto de primário (`PyDualSenseController._relogio`) e lugar guardado
    (`identity.relogio_do_lugar_guardado`) perguntam AQUI, para os dois prazos vencerem juntos
    depois de uma suspensão.
    """
    return time.clock_gettime(_RELOGIO_DOS_PRAZOS)


PRAZO_DA_TROCA_DE_TRANSPORTE_S: float = PRIMARIO_RESERVA_SEC

FOLGA_DEPOIS_DA_TROCA_S: float = 10.0


def _endereco_mascarado(uniq: object) -> str | None:
    """A chave do controle na máscara da casa, para o diário (dono: `core/formas_do_endereco`);
    `None` só para o que não é texto.

    Aceita qualquer grafia (colada, sysfs), o virtual sai sem o hash; o que não é endereço passa
    pelo mesmo dono, nunca cru.
    """
    if not isinstance(uniq, str):
        return None
    return mascarar(uniq)


def _barramento_do_hidraw(path: bytes) -> str | None:
    """`usb` ou `bt` pelo `HID_ID` do nó (``0003:`` é o cabo, ``0005:`` o rádio)."""
    no = os.path.basename(path.decode("utf-8", "replace"))
    barramento = _hidraw_uevent(no).get("HID_ID", "")[:4]
    return {"0003": "usb", "0005": "bt"}.get(barramento)


def _o_cabo_vence(novo: bytes, guardado: bytes) -> bool:
    """O nó `novo` do mesmo controle toma o lugar do `guardado`? Só se for o cabo."""
    return _barramento_do_hidraw(novo) == "usb" and _barramento_do_hidraw(guardado) != "usb"


RAIZ_CLASS_HIDRAW = usb_pai.RAIZ_HIDRAW


def numero_do_desenho(bits: object) -> int | None:
    """O número que o desenho das cinco lâmpadas de jogador diz. O tradutor ÚNICO."""
    from hefesto_dualsense4unix.core.led_control import player_led_pattern

    try:
        desenho = tuple(bool(b) for b in bits)  # type: ignore[attr-defined]
    except TypeError:
        return None
    if len(desenho) != 5:
        return None
    if not any(desenho):
        return 0
    for numero in range(1, 9):
        if player_led_pattern(numero) == desenho:
            return numero
    return None


_SINOS_DO_MIC: list[Callable[[], object]] = []
_TRAVA_DOS_SINOS = threading.Lock()


def _tocar_o_sino_do_mic() -> None:
    """Avisa quem ouve o microfone (o botão, o bit de mudo, o controle que entra ou sai). Nunca
    levanta: roda no fio do report."""
    with _TRAVA_DOS_SINOS:
        avisos = list(_SINOS_DO_MIC)
    for aviso in avisos:
        try:
            aviso()
        except Exception as exc:
            logger.debug("sino_do_mic_falhou", err=str(exc))


__all__ = [
    "ESTADO_DE_CARGA",
    "FOLGA_DEPOIS_DA_TROCA_S",
    "PRAZO_DA_TROCA_DE_TRANSPORTE_S",
    "PyDualSenseController",
    "numero_do_desenho",
    "relogio_do_prazo",
]


def escrever_so_a_luz_do_mic(handle: Any, *, radio: bool) -> bool:
    """Escreve o report MÍNIMO da luz do botão de mudo: o bit `0x01` do flag1 e o `common[8]`.

    É o caminho do Modo Nativo, em que o laço não escreve e a luz do microfone ficava presa no
    último valor (O-MICROFONE-GANHA-O-MODO-E-A-LUZ-QUE-PULSA-01): como o `escrever_so_o_som`, o
    resto do report sai sem autorização e o firmware conserva o que o jogo escreveu. Sem posse do
    byte (`None`) não há o que escrever. Envelope `0x02` no cabo, `0x31` no rádio, com o seq e o
    CRC do `writeReport` do handle.
    """
    nivel = getattr(handle, "_mic_led_desejado", None)
    if nivel is None:
        return False
    common = bytearray(rep.COMMON_LEN)
    common[1] = rep.VALID_FLAG1_MIC_MUTE_LED_CONTROL_ENABLE
    common[8] = int(nivel) & 0xFF
    report = rep.build_bt_report(common, seq=0) if radio else rep.build_usb_report(common)
    return _escrita_completa(handle.writeReport(list(report)), len(report))


def _no_modo_nativo(controle: Any, handle: Any) -> bool:
    """O laço de escrita está calado neste handle (Modo Nativo, FEAT-NATIVE-OUTPUT-MUTE-01)."""
    return bool(getattr(controle, "_output_mute", False) or getattr(handle, "_output_muted", False))


def _entregar_a_luz_do_mic_no_nativo(controle: Any, handle: Any) -> None:
    """Entrega a luz do microfone pelo report mínimo; levanta se o fio não a levou inteira."""
    radio = PyDualSenseController._detect_transport(handle) == "bt"
    if not escrever_so_a_luz_do_mic(handle, radio=radio):
        raise RuntimeError("a luz do microfone não saiu no report mínimo do Modo Nativo")


def _botoes_do_edge(handle: Any) -> frozenset[str]:
    """As traseiras e os Fn que o relatório do Edge traz e o evdev do kernel não mapeia."""
    if getattr(handle, "is_edge", False) is not True:
        return frozenset()
    estado = getattr(handle, "state", None)
    return frozenset(
        nome for campo, nome in BOTOES_DO_EDGE.items() if getattr(estado, campo, None) is True
    )


_FEATURE_DO_RADIO_ID = 0x08
_FEATURE_DO_RADIO_TAMANHO = 47
_DESLIGAR_O_RADIO = 0x02

SEGUNDOS_DO_PS_QUE_DESLIGA: float = 10.0
_TEMPORIZADOR_DO_PS: Callable[..., Any] = threading.Timer

_OS_OUTROS_BOTOES = (
    "triangle_pressed", "circle_pressed", "cross_pressed", "square_pressed",
    "dpad_up", "dpad_down", "dpad_left", "dpad_right", "r1_changed", "r2_changed", "r3_changed",
    "l1_changed", "l2_changed", "l3_changed", "touch_pressed", "microphone_pressed",
    "share_pressed", "option_pressed", "l4_changed", "l5_changed", "r4_changed", "r5_changed",
)


def pedido_de_desligar() -> bytes:
    """O `0x08` com `buf[1] = 2`, assinado para o rádio pelo dono da assinatura de escrita."""
    from hefesto_dualsense4unix.integrations.cor_do_plastico import envelope_de_radio

    pedido = bytearray(_FEATURE_DO_RADIO_TAMANHO)
    pedido[0] = _FEATURE_DO_RADIO_ID
    pedido[1] = _DESLIGAR_O_RADIO
    return envelope_de_radio(bytes(pedido))


def _write_feature_via_hidraw(
    path: str, data: bytes, opener: Callable[[str], int] | None = None
) -> int:
    """SET_REPORT de feature (HIDIOCSFEATURE) num fd efêmero; irmã de `_read_feature_via_hidraw`."""
    fd = opener(path) if opener is not None else os.open(path, os.O_RDWR)
    try:
        buf = bytearray(data)
        request = (3 << 30) | (len(buf) << 16) | (ord("H") << 8) | 0x06
        return int(fcntl.ioctl(fd, request, buf, True))
    finally:
        os.close(fd)


class _VigiaDoPs:
    """Segurar o PS SOZINHO por 10 s desliga ESTE controle; soltar antes, ou apertar outro botão
    junto, cancela.

    Assina a borda `ps_pressed` da pydualsense, que dispara no `readInput` de todo handle, em todo
    modo e nos dois transportes. O prazo corre num `threading.Timer` próprio, fora da thread de
    report; ao vencer, só desliga se o handle ainda é o do controle (o controle que caiu e voltou
    no meio não herda o gesto).
    """

    def __init__(self, controle: PyDualSenseController, key: str, handle: Any) -> None:
        self._controle = controle
        self._key = key
        self._handle = handle
        self._lock = threading.Lock()
        self._prazo: Any = None

    def borda(self, apertado: object) -> None:
        with self._lock:
            if self._prazo is not None:
                self._prazo.cancel()
                self._prazo = None
            if apertado:
                prazo = _TEMPORIZADOR_DO_PS(SEGUNDOS_DO_PS_QUE_DESLIGA, self._disparar)
                prazo.daemon = True
                prazo.start()
                self._prazo = prazo

    def outro_botao(self, apertado: object) -> None:
        if apertado:
            with self._lock:
                if self._prazo is not None:
                    self._prazo.cancel()
                    self._prazo = None

    def _disparar(self) -> None:
        with self._lock:
            self._prazo = None
        uniq = PyDualSenseController._key_to_uniq(self._key)
        with self._controle._io_lock:
            vivo = self._controle._handles.get(self._key) is self._handle
        if not vivo or uniq is None:
            logger.info("controle_desligar_pelo_ps_sem_alvo", vivo=vivo)
            return
        logger.info("controle_desligar_pelo_ps", uniq=_endereco_mascarado(uniq))
        self._controle.desligar_o_controle(uniq)


def _vigiar_o_ps_segurado(controle: PyDualSenseController, key: str, handle: Any) -> None:
    """Na adoção do handle: assina a borda do PS, e a dos outros botões, uma vez por handle."""
    evento: Any = getattr(handle, "ps_pressed", None)
    if not getattr(evento, "available", False) or getattr(handle, "_vigia_do_ps", None):
        return
    vigia = _VigiaDoPs(controle, key, handle)
    handle._vigia_do_ps = vigia
    evento += vigia.borda
    for nome in _OS_OUTROS_BOTOES:
        outro: Any = getattr(handle, nome, None)
        if getattr(outro, "available", False):
            outro += vigia.outro_botao


def microfone_chega_sem_ponte(transporte: object) -> bool:
    """O microfone deste transporte captura sem ponte: no cabo o canal já existe; no rádio ele só
    captura com a ponte de pé, e abrir a ponte põe o áudio do controle no adaptador.

    O ramo por transporte mora aqui, no dono do eixo (`docs/data/donos-de-comportamento.csv`,
    `eixo.transporte/backend`); a luz do microfone pergunta. Transporte desconhecido conta como
    rádio: na dúvida, não se abre nada.
    """
    return transporte == "usb"


def _reducao_do_handle(handle: Any) -> int:
    """O `common[36]` que a escala de agora do ``handle`` pede."""
    return rep.byte_de_reducao(
        getattr(handle, "_escala_da_vibracao", 1.0), getattr(handle, "_escala_do_gatilho", 1.0)
    )


def _a_reducao_pede_o_bit(handle: Any) -> bool:
    """Sem vibração nossa, o `0x40` só sai se há redução ou se a última escrita ainda a carrega."""
    return bool(_reducao_do_handle(handle) or getattr(handle, "_reducao_escrita", 0))


def _carimbar_a_reducao(handle: Any, common: bytearray, flag1: int) -> int:
    """Escreve o `common[36]` quando o flag1 leva o `0x40`, e lembra o que saiu; devolve o flag1."""
    if flag1 & rep.VALID_FLAG1_MOTOR_POWER:
        reducao = _reducao_do_handle(handle)
        common[rep.COMMON_REDUCE_MOTOR_POWER] = reducao
        if getattr(handle, "_reducao_escrita", 0) != reducao:
            handle._reducao_escrita = reducao
    return flag1


def _motor_com_a_reducao(handle: Any, motor: Any) -> int:
    """O byte do motor já chega com a força do controle (o funil `forca_do_controle`); o firmware
    tira os passos dele, e o byte leva o que falta, com o teto de 255."""
    passos = _reducao_do_handle(handle) & rep.REDUCAO_DA_VIBRACAO_MASK
    valor: int = int(motor) & 0xFF
    if not passos:
        return valor
    return min(255, round(valor / rep.fracao_do_firmware(passos)))


def _forca_do_gatilho(handle: Any, bloco: bytes | bytearray | list[int]) -> bytes:
    """O bloco do gatilho (do jogo ou do Hefesto) com o resto da intensidade que o firmware não
    cobre: a sobra abaixo de 100% e o reforço acima, até a força 8 do efeito."""
    escala = getattr(handle, "_escala_do_gatilho", 1.0)
    return rep.escalar_o_bloco_do_gatilho(bytes(bloco), rep.resto_do_software(escala))


class _NoSaiuError(OSError):
    """O nó do controle saiu do disco (``POLLERR``, ``POLLHUP``, ``POLLNVAL`` na leitura)."""


class _DispositivoPorFd:
    """O `hidapi.Device` do handle de controle sobre o fd que o broker passou por SCM_RIGHTS.

    O nó do físico nasce `0600 root` e fica assim: a ACL de usuário por milissegundos era o
    `IN_ATTRIB` que dava o físico ao `winebus` do jogo aberto. `read`, `write`, `close` e o modo
    do `read` são os do backend hidraw do hidapi: bloqueante, um `read(2)` direto; sem espera,
    `poll` de prazo zero, e `POLLERR`/`POLLHUP`/`POLLNVAL` é erro.
    """

    def __init__(self, fd: int) -> None:
        self._fd: int | None = fd
        self._bloqueante = True

    def _vivo(self) -> int:
        fd = self._fd
        if fd is None:
            raise OSError("Trying to perform action on closed device.")
        return fd

    def set_nonblocking(self, ligado: bool) -> None:
        self._vivo()
        self._bloqueante = not ligado

    def read(self, length: int, timeout_ms: int = 0, blocking: bool = False) -> bytes | None:
        fd = self._vivo()
        espera = timeout_ms or (-1 if blocking or self._bloqueante else 0)
        if espera >= 0:
            sondagem = select.poll()
            sondagem.register(fd, select.POLLIN)
            eventos = sondagem.poll(espera)
            if not eventos:
                return None
            if eventos[0][1] & (select.POLLERR | select.POLLHUP | select.POLLNVAL):
                raise _NoSaiuError("Failed to read from HID device: o nó saiu")
        return os.read(fd, length) or None

    def write(self, data: bytes) -> int:
        return os.write(self._vivo(), bytes(data))

    def close(self) -> None:
        fd = self._vivo()
        self._fd = None
        os.close(fd)

    def __del__(self) -> None:
        if self._fd is not None:
            with contextlib.suppress(OSError):
                self.close()


def _ler_sem_espera(dispositivo: Any) -> None:
    """O `read` do handle deixa de esperar o próximo report, no fd do broker ou no `hidapi`."""
    if isinstance(dispositivo, _DispositivoPorFd):
        dispositivo.set_nonblocking(True)
        return
    _hid_set_nonblocking(dispositivo)


def _fd_do_broker(abridor: Callable[[str], int | None] | None, no: str) -> int | None:
    """O fd `O_RDWR` que o broker abriu para `no`, ou None (sem abridor, sem broker, recusa)."""
    if abridor is None or not no.startswith("/dev/hidraw"):
        return None
    try:
        fd = abridor(no)
    except Exception as exc:
        logger.warning("abridor_do_handle_falhou", path=no, err=str(exc))
        return None
    return fd if isinstance(fd, int) and not isinstance(fd, bool) else None


def _o_quadro_saiu(handle: Any, out: list[int], escrito: Any) -> None:
    """Guarda em `_no_fio` o report que o fio aceitou inteiro; o curto ou descartado não."""
    if _escrita_completa(escrito, len(out)):
        handle._no_fio = out


def _escreveu_inteiro(escritor: Callable[[list[int]], Any], quadro: Any) -> bool:
    """Escreve `quadro` por `escritor` e diz se os bytes saíram inteiros."""
    bytes_do_quadro = list(quadro)
    return _escrita_completa(escritor(bytes_do_quadro), len(bytes_do_quadro))


def _a_cor_saiu(handle: Any, cor: Any, aceita: Any = True, pelo_radio: bool = False) -> bool:
    """Guarda em `_cor_no_fio` a cor da barra que o controle aceitou, pela rota que o alcança.

    No cabo vale o nó do kernel; no rádio só o `0x31` no hidraw (com a Steam no hidraw o nó não
    muda a barra). A rota que não alcança aquele transporte não vira recibo. Devolve `aceita`.
    """
    aceitou = bool(aceita)
    if not aceitou or handle is None or not isinstance(cor, tuple | list) or len(cor) != 3:
        return aceitou
    if not all(isinstance(v, int) for v in cor):
        return aceitou
    if (PyDualSenseController._detect_transport(handle) == "bt") == pelo_radio:
        handle._cor_no_fio = (cor[0] & 0xFF, cor[1] & 0xFF, cor[2] & 0xFF)
    return aceitou


def _esquecer_o_fio(handle: Any, mudo: bool) -> bool:
    """Apaga o recibo do fio na troca do mudo, nos dois sentidos, e devolve `mudo`."""
    handle._no_fio = None
    handle._cor_no_fio = None
    return mudo


@dataclass(frozen=True)
class _NoHid:
    """Um hidraw da Sony como o kernel o descreve no uevent do HID pai."""

    product_id: int
    path: bytes
    serial_number: str


def _hexa(texto: str) -> int | None:
    return int(texto, 16) if texto and all(c in "0123456789abcdefABCDEF" for c in texto) else None


def _numero_do_hidraw(nome: str) -> int | None:
    sufixo = nome.removeprefix("hidraw")
    return int(sufixo) if nome.startswith("hidraw") and sufixo.isdigit() else None


_BARRAMENTOS_DO_HIDAPI = frozenset({0x03, 0x05, 0x18, 0x1C})


def _hidraws_da_sony() -> list[_NoHid]:
    """Os hidraw da Sony, lidos só do uevent do HID pai, na lista e na ordem do `hid_enumerate`.

    Nunca lê as strings do aparelho USB (`manufacturer`, `product`): o kernel as serve sob a trava
    do aparelho, que a probe do som de um DualSense no cabo segura por cerca de 10 s. Lidas pelo
    `hidapi.enumerate`, seguravam a volta de todos os controles, em qualquer transporte (medido em
    20/11/2026: três ligações, e o `connect` voltou 0,3 s depois do `snd-usb-audio` terminar).
    Fica o resto do `linux/hid.c` do hidapi 0.14: só os barramentos USB, Bluetooth, I2C e SPI, e
    a ordem do caminho no `/sys`, componente a componente, que é a da enumeração da libudev (o
    cabo antes do rádio; entre cabos, a porta).
    """
    try:
        nomes = os.listdir(RAIZ_CLASS_HIDRAW)
    except OSError:
        return []
    achados: list[tuple[list[str], int, _NoHid]] = []
    for nome in nomes:
        numero = _numero_do_hidraw(nome)
        if numero is None:
            continue
        uevent = _hidraw_uevent(nome)
        partes = uevent.get("HID_ID", "").split(":")
        barramento, vendor, produto = (
            (_hexa(partes[0]), _hexa(partes[1]), _hexa(partes[2]))
            if len(partes) == 3
            else (None, None, None)
        )
        if barramento not in _BARRAMENTOS_DO_HIDAPI or vendor != DUALSENSE_VENDOR:
            continue
        if produto is None:
            continue
        no_do_sys = os.path.realpath(os.path.join(RAIZ_CLASS_HIDRAW, nome, "device"))
        caminho = os.fsencode(f"/dev/hidraw{numero}")
        no_hid = _NoHid(produto, caminho, uevent.get("HID_UNIQ", ""))
        achados.append((no_do_sys.split("/"), numero, no_hid))
    return [no_hid for _ordem, _numero, no_hid in sorted(achados, key=lambda a: (a[0], a[1]))]


BURACO_DA_ENTRADA_PISO_SEC: float = 0.05

BURACO_DA_ENTRADA_JANELA_SEC: float = 60.0


@dataclass
class _BuracoDaEntrada:
    """A conta dos silêncios da entrada de UM leitor, na janela de um minuto."""

    janela_em: float | None = None
    mudo_desde: float | None = None
    voltas: int = 0
    vezes: int = 0
    pior_sec: float = 0.0
    pior_voltas: int = 0


def _o_buraco_da_volta(leitor: Any, lidos: list[Any]) -> list[Any]:
    """Mede o silêncio da entrada numa volta do leitor; devolve os próprios ``lidos``.

    D-2511-O-DIARIO-MEDE-O-BURACO-DA-ENTRADA-POR-CONTROLE: a volta vazia abre (ou alonga) o
    silêncio, a volta com relatório o fecha e o guarda se passou do piso. O pior da janela
    leva quantas voltas vazias o leitor deu dentro dele: muitas, o leitor rodava e o aparelho
    calou (o enlace); uma só, quem parou foi o leitor. Uma linha por janela que teve silêncio
    acima do piso, com o transporte; a janela limpa não escreve nada.
    """
    conta = getattr(leitor, "_buraco_da_entrada", None)
    if not isinstance(conta, _BuracoDaEntrada):
        conta = leitor._buraco_da_entrada = _BuracoDaEntrada()
    agora = time.monotonic()
    if conta.janela_em is None:
        conta.janela_em = agora
    if not lidos:
        conta.voltas += 1
        if conta.mudo_desde is None:
            conta.mudo_desde = agora
    elif conta.mudo_desde is not None:
        mudo_por = agora - conta.mudo_desde
        voltas, conta.voltas, conta.mudo_desde = conta.voltas, 0, None
        if mudo_por >= BURACO_DA_ENTRADA_PISO_SEC:
            conta.vezes += 1
            if mudo_por > conta.pior_sec:
                conta.pior_sec, conta.pior_voltas = mudo_por, voltas
    if agora - conta.janela_em >= BURACO_DA_ENTRADA_JANELA_SEC:
        _fechar_a_janela_do_buraco(leitor, conta, agora)
    return lidos


def _fechar_a_janela_do_buraco(leitor: Any, conta: _BuracoDaEntrada, agora: float) -> None:
    desde = conta.janela_em if conta.janela_em is not None else agora
    vezes, pior, voltas = conta.vezes, conta.pior_sec, conta.pior_voltas
    conta.janela_em = agora
    conta.vezes = conta.pior_voltas = 0
    conta.pior_sec = 0.0
    if not vezes:
        return
    logger.info(
        "entrada_buraco_minuto",
        path=getattr(leitor, "_pinned_path", None),
        transporte="bt" if getattr(leitor, "conType", None) == ConnectionType.BT else "usb",
        vezes=vezes,
        pior_ms=round(pior * 1000),
        voltas_vazias_no_pior=voltas,
        janela_s=round(agora - desde),
    )


def conselho_do_firmware(versao: int | None, *, edge: bool) -> str | None:
    """O conselho para firmware abaixo do limite da vibração v2; o doctor e o teste o dizem."""
    if versao is None or fala_a_vibracao_v2(versao, edge=edge):
        return None
    return (
        f"firmware 0x{versao:04x}, anterior ao 0x{LIMITE_DA_VIBRACAO_V2:04x}: o controle vibra "
        "no modo antigo e o SDL o trata de outro jeito. Atualize pelo PS5 ou pelo aplicativo da "
        "Sony no Windows; o Hefesto nunca atualiza firmware"
    )
