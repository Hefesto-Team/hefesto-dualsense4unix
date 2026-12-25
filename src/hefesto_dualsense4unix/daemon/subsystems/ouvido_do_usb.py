from __future__ import annotations

import asyncio
import contextlib
import errno
import socket
import time
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.core.relogio_da_conexao import RELOGIO
from hefesto_dualsense4unix.daemon.subsystems.identity import _read_boot_id
from hefesto_dualsense4unix.integrations import diario_do_usb
from hefesto_dualsense4unix.integrations.censo_do_barramento import Censo, ler_o_barramento
from hefesto_dualsense4unix.utils.escrita_inteira import gravar_sem_parar_o_laco
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.prazo import no_prazo

logger = get_logger(__name__)

NETLINK_KOBJECT_UEVENT = 15
GRUPO_DO_KERNEL = 1
RELEITURA_SEM_NETLINK_S = 2.0
RECUO_INICIAL_S = 2.0
RECUO_MAXIMO_S = 60.0
ACOMODAR_S = 0.5
PRAZO_DA_ESPERA_S = 5.0
_TAMANHO_DA_MENSAGEM = 1 << 16
_ACOES = frozenset({"add", "remove"})
_ACOES_DO_HID = frozenset({"add", "remove", "bind", "unbind"})
PRODUTO_DA_SONY = "54c/"


def abrir_o_netlink() -> socket.socket | None:
    try:
        sock = socket.socket(
            socket.AF_NETLINK, socket.SOCK_RAW | socket.SOCK_NONBLOCK | socket.SOCK_CLOEXEC,
            NETLINK_KOBJECT_UEVENT)
    except (OSError, AttributeError) as erro:
        logger.info("ouvido_do_usb_sem_netlink", erro=str(erro))
        return None
    try:
        sock.bind((0, GRUPO_DO_KERNEL))
    except OSError:
        sock.close()
        return None
    return sock


def eventos_de(dado: bytes) -> dict[str, str]:
    campos: dict[str, str] = {}
    for parte in dado.split(b"\0")[1:]:
        chave, igual, valor = parte.partition(b"=")
        if igual:
            campos[chave.decode("ascii", "replace")] = valor.decode("utf-8", "replace")
    return campos


def interessa(dado: bytes) -> bool:
    campos = eventos_de(dado)
    return (
        campos.get("SUBSYSTEM") == "usb"
        and campos.get("DEVTYPE") == "usb_device"
        and campos.get("ACTION") in _ACOES
    )


def a_volta_quer_saber(dado: bytes) -> bool:
    campos = eventos_de(dado)
    return interessa(dado) or (
        campos.get("SUBSYSTEM") == "hid" and campos.get("ACTION") in _ACOES_DO_HID
    )


_ASSINANTES: list[Callable[[bytes], None]] = []


def _avisar_a_volta(daemon: Any, dado: bytes) -> None:
    for assinante in tuple(_ASSINANTES):
        assinante(dado)
    if not a_volta_quer_saber(dado):
        return
    from hefesto_dualsense4unix.daemon.connection import acordar_a_volta

    campos = eventos_de(dado)
    if (
        campos.get("ACTION") == "add"
        and campos.get("DEVTYPE") == "usb_device"
        and campos.get("PRODUCT", "").startswith(PRODUTO_DA_SONY)
    ):
        RELOGIO.usb_entrou(campos.get("DEVPATH", "").rsplit("/", 1)[-1])
    acordar_a_volta(daemon, "netlink")


def _drenar(sock: socket.socket, daemon: Any = None) -> bool:
    algum = False
    while True:
        try:
            dado = sock.recv(_TAMANHO_DA_MENSAGEM)
        except (BlockingIOError, InterruptedError):
            return algum
        except OSError:
            return algum
        if not dado:
            return algum
        if daemon is not None:
            _avisar_a_volta(daemon, dado)
        algum = algum or interessa(dado)


class Ouvido:
    def __init__(
        self,
        *,
        ler_censo: Callable[[], Censo] = ler_o_barramento,
        diario: Path | None = None,
        boot_id: str | None = None,
        relogio: Callable[[], float] = time.monotonic,
        agora: Callable[[], float] = time.time,
    ) -> None:
        self._ler_censo = ler_censo
        self.diario = diario or diario_do_usb.caminho_do_diario()
        self._vistos_em = diario_do_usb.caminho_dos_vistos(self.diario)
        self.boot_id = (_read_boot_id() or "") if boot_id is None else boot_id
        self._agora = agora
        self.comparador = diario_do_usb.Comparador(
            boot_id=self.boot_id,
            vistos=diario_do_usb.carregar_os_vistos(self._vistos_em),
            registro=self._registrar,
            subiu_em=relogio(),
            relogio=relogio,
            agora=agora,
            reset_da_porta=self._o_ultimo_reset_da,
            queda_da_porta=self._a_ultima_queda_da,
        )
        self._gravado: dict[str, Any] = {}

    def _o_ultimo_reset_da(self, porta: str) -> float | None:
        return diario_do_usb.ultimo_reset_da_porta(diario_do_usb.ler(self.diario), porta)

    def _a_ultima_queda_da(self, porta: str) -> float | None:
        return diario_do_usb.ultima_queda_da_porta(diario_do_usb.ler(self.diario), porta)

    def ouviu(self, dado: bytes) -> None:
        if not interessa(dado):
            return
        campos = eventos_de(dado)
        caminho = campos.get("DEVPATH", "").rsplit("/", 1)[-1]
        if not caminho:
            return
        if campos["ACTION"] == "add":
            self.comparador.chegou(caminho)
        else:
            self.comparador.partiu(caminho)

    def _registrar(
        self, o_que: str, campos: dict[str, Any], *, agora: float | None = None, **extras: Any
    ) -> None:
        diario_do_usb.registrar(
            o_que, campos, boot_id=self.boot_id, caminho=self.diario,
            agora=self._agora() if agora is None else agora, **extras)

    def _gravar_os_vistos(self) -> None:
        if self.comparador.vistos != self._gravado:
            diario_do_usb.gravar_os_vistos(self._vistos_em, self.comparador.vistos)
            self._gravado = {k: dict(v) for k, v in self.comparador.vistos.items()}

    def comecar(self, *, com_netlink: bool) -> None:
        como = "netlink" if com_netlink else f"releitura a cada {RELEITURA_SEM_NETLINK_S:g} s"
        self._registrar(diario_do_usb.COMECOU_A_OUVIR, {"como": como})
        try:
            self.reler()
        except Exception:
            logger.warning("ouvido_do_usb_releitura_falhou", exc_info=True)

    def reler(self) -> list[tuple[str, diario_do_usb.Foto]]:
        eventos = self.comparador.observar(diario_do_usb.fotos_do_censo(self._ler_censo()))
        self._gravar_os_vistos()
        return eventos

    def conferir_ausentes(self) -> list[tuple[str, diario_do_usb.Foto]]:
        eventos = self.comparador.conferir_ausentes()
        if eventos:
            self._gravar_os_vistos()
        return eventos

    def passo(self, *, mudou: bool) -> None:
        try:
            if mudou:
                self.reler()
            self.conferir_ausentes()
        except Exception:
            logger.warning("ouvido_do_usb_releitura_falhou", exc_info=True)

    def parar(self) -> None:
        gravar_sem_parar_o_laco(f"usb-diario:{self.diario}", partial(
            self._registrar, diario_do_usb.PAROU_DE_OUVIR, {}, agora=self._agora()))


async def _esperar_evento(sock: socket.socket, prazo: float, daemon: Any = None) -> bool:
    loop = asyncio.get_running_loop()
    try:
        dado = await no_prazo(loop.sock_recv(sock, _TAMANHO_DA_MENSAGEM), prazo)
    except (TimeoutError, asyncio.TimeoutError):
        return False
    if daemon is not None:
        _avisar_a_volta(daemon, dado)
    return interessa(dado)


async def _ouvir(
    sock: socket.socket, prazo: float, daemon: Any = None
) -> tuple[bool, socket.socket | None]:
    try:
        return await _esperar_evento(sock, prazo, daemon), sock
    except OSError as erro:
        if erro.errno == errno.ENOBUFS:
            logger.info("ouvido_do_usb_eventos_perdidos")
            return True, sock
        logger.warning("ouvido_do_usb_netlink_caiu", erro=str(erro))
        sock.close()
        return True, None


def _abrir_sem_cair(abrir: Callable[[], socket.socket | None]) -> socket.socket | None:
    try:
        return abrir()
    except Exception:
        logger.warning("ouvido_do_usb_abrir_falhou", exc_info=True)
        return None


async def ouvido_do_usb_loop(
    daemon: Any,
    ouvido: Ouvido,
    *,
    abrir: Callable[[], socket.socket | None] = abrir_o_netlink,
    intervalo: float = RELEITURA_SEM_NETLINK_S,
    acomodar: float = ACOMODAR_S,
    prazo: float = PRAZO_DA_ESPERA_S,
    recuo_inicial: float = RECUO_INICIAL_S,
    recuo_maximo: float = RECUO_MAXIMO_S,
    relogio: Callable[[], float] = time.monotonic,
) -> None:
    sock = _abrir_sem_cair(abrir)
    recuo = recuo_inicial
    tentar_em = relogio() + recuo
    _ASSINANTES.append(ouvido.ouviu)
    try:
        await asyncio.to_thread(ouvido.comecar, com_netlink=sock is not None)
        while not daemon._is_stopping():
            caiu = False
            if sock is None:
                await asyncio.sleep(intervalo)
                mudou = True
            else:
                mudou, sock = await _ouvir(sock, prazo, daemon)
                caiu = sock is None
                if mudou and sock is not None:
                    await asyncio.sleep(acomodar)
                    _drenar(sock, daemon)
            await asyncio.to_thread(ouvido.passo, mudou=mudou)
            if caiu:
                recuo = recuo_inicial
                tentar_em = relogio() + recuo
            elif sock is None and relogio() >= tentar_em:
                sock = _abrir_sem_cair(abrir)
                if sock is None:
                    recuo = min(recuo * 2, recuo_maximo)
                    tentar_em = relogio() + recuo
                else:
                    logger.info("ouvido_do_usb_netlink_reaberto")
                    recuo = recuo_inicial
    finally:
        with contextlib.suppress(ValueError):
            _ASSINANTES.remove(ouvido.ouviu)
        if sock is not None:
            sock.close()
        try:
            ouvido.parar()
        except Exception:
            logger.warning("ouvido_do_usb_parar_falhou", exc_info=True)


def start_ouvido_do_usb(daemon: Any) -> None:
    ouvido = Ouvido()
    task = asyncio.create_task(ouvido_do_usb_loop(daemon, ouvido), name="ouvido_do_usb_loop")
    daemon._tasks.append(task)
    logger.info("ouvido_do_usb_iniciado", diario=str(ouvido.diario))


__all__ = [
    "NETLINK_KOBJECT_UEVENT",
    "RECUO_INICIAL_S",
    "RECUO_MAXIMO_S",
    "Ouvido",
    "a_volta_quer_saber",
    "abrir_o_netlink",
    "eventos_de",
    "interessa",
    "ouvido_do_usb_loop",
    "start_ouvido_do_usb",
]
