from __future__ import annotations

import contextlib
import enum
import errno
import os
import select
from time import monotonic
from typing import Any

from pydualsense.enums import ConnectionType
from pydualsense.pydualsense import DSState

from hefesto_dualsense4unix.core.evdev_reader import _acordar_quem_entrega_ao_jogo

CAMPOS_QUE_SE_GUARDAM = ("L4", "R4", "L5", "R5", "micBtn")
PRAZO_DO_APERTO_S = 0.25
LEITURAS_POR_VOLTA: int = 64
VAGAS_POR_IDA = 8


class EstadoDoControle(DSState):  # type: ignore[misc]
    def __deepcopy__(self, memo: dict[int, Any]) -> EstadoDoControle:
        copia = object.__new__(type(self))
        campos = dict(self.__dict__)
        for nome, valor in campos.items():
            if hasattr(valor, "__dict__") and not isinstance(valor, enum.Enum):
                peca = object.__new__(type(valor))
                peca.__dict__.update(valor.__dict__)
                campos[nome] = peca
        copia.__dict__ = campos
        return copia


def chave_da_saida(handle: Any) -> tuple[Any, ...]:
    return (
        handle.conType, handle.leftMotor, handle.rightMotor,
        handle._rumble_active, handle._rumble_stop_pending,
        handle._haptica_de_audio, handle._vibracao_v2,
        getattr(handle, "_escala_da_vibracao", 1.0), getattr(handle, "_escala_do_gatilho", 1.0),
        getattr(handle, "_reducao_escrita", 0),
        getattr(handle, "_suppress_leds", False), handle._brilho_das_luzes,
        tuple(getattr(handle, "_volumes_audio", None) or ()),
        getattr(handle, "_preamp_audio", None),
        getattr(handle, "_mic_mute_desejado", None), getattr(handle, "_mic_led_desejado", None),
        getattr(handle, "_raw_trigger_right", None), getattr(handle, "_raw_trigger_left", None),
        handle.triggerR.mode, tuple(handle.triggerR.forces),
        handle.triggerL.mode, tuple(handle.triggerL.forces),
        handle.light.ledOption, handle.light.pulseOptions, handle.light.playerNumber,
        tuple(handle.light.TouchpadColor),
    )


def bordas_do_relato(cru: bytes, radio: bool) -> bytes:
    base = 1 if radio else 0
    if len(cru) < 38 + base:
        return cru
    return bytes((cru[base + 5] > 0, cru[base + 6] > 0, *cru[base + 8:base + 11],
                  cru[base + 33] & 0x80, cru[base + 37] & 0x80))


def ler_o_toque_do_radio(estado: Any, relato: Any) -> None:
    for ponto, i in ((estado.trackPadTouch0, 34), (estado.trackPadTouch1, 38)):
        ponto.ID = relato[i] & 0x7F
        ponto.isActive = (relato[i] & 0x80) == 0
        ponto.X = ((relato[i + 2] & 0x0F) << 8) | relato[i + 1]
        ponto.Y = (relato[i + 3] << 4) | ((relato[i + 2] & 0xF0) >> 4)


class NoSaiuError(OSError):
    ...


class DispositivoPorFd:
    def __init__(self, fd: int) -> None:
        self._fd: int | None = fd
        self._bloqueante = True
        self._vagas: list[memoryview] = []

    def _vivo(self) -> int:
        fd = self._fd
        if fd is None:
            raise OSError("Trying to perform action on closed device.")
        return fd

    def set_nonblocking(self, ligado: bool) -> None:
        os.set_blocking(self._vivo(), not ligado)
        self._bloqueante = not ligado

    def read(self, length: int, timeout_ms: int = 0, blocking: bool = False) -> bytes | None:
        fd = self._vivo()
        espera = timeout_ms or (-1 if blocking or self._bloqueante else 0)
        if espera >= 0 or not self._bloqueante:
            sondagem = select.poll()
            sondagem.register(fd, select.POLLIN)
            eventos = sondagem.poll(espera)
            if not eventos:
                return None
            if eventos[0][1] & (select.POLLERR | select.POLLHUP | select.POLLNVAL):
                raise NoSaiuError("Failed to read from HID device: o nó saiu")
        return os.read(fd, length) or None

    def ler_a_fila(self, tamanho: int) -> list[Any]:
        fd = self._vivo()
        if not self._vagas or len(self._vagas[0]) != tamanho:
            tudo = memoryview(bytearray(VAGAS_POR_IDA * tamanho))
            self._vagas = [tudo[i:i + tamanho] for i in range(0, len(tudo), tamanho)]
        lidos: list[Any] = []
        sobrou = False
        while not sobrou and len(lidos) < LEITURAS_POR_VOLTA:
            try:
                falta = os.readv(fd, self._vagas)
            except BlockingIOError:
                break
            except OSError as exc:
                if exc.errno not in (errno.EIO, errno.ENODEV):
                    raise
                raise NoSaiuError(exc.errno, "o nó saiu") from exc
            if not falta:
                raise NoSaiuError("Failed to read from HID device: o nó saiu")
            sobrou = falta % tamanho == 0 and tamanho < falta < tamanho * VAGAS_POR_IDA
            for vaga in self._vagas[:-(-falta // tamanho)]:
                lidos.append(bytes(vaga[:falta]))
                falta -= tamanho
        return lidos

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


def ler_o_lote(handle: Any, aceitos: list[tuple[Any, bytes]]) -> None:
    radio = getattr(handle, "conType", None) == ConnectionType.BT
    ultimo = len(aceitos) - 1
    for n, (relato, cru) in enumerate(aceitos):
        bordas = bordas_do_relato(cru, radio)
        if bordas != getattr(handle, "_bordas_lidas", None):
            estado = getattr(handle, "state", None)
            antes = _apertados(estado)
            handle._bordas_lidas = bordas
            handle.readInput(relato)
            _contar_os_apertos(estado, antes)
        elif n == ultimo:
            handle.readInput(relato)


def _apertados(estado: Any) -> frozenset[str]:
    return frozenset(c for c in CAMPOS_QUE_SE_GUARDAM if getattr(estado, c, None) is True)


def _contar_os_apertos(estado: Any, antes: frozenset[str]) -> None:
    depois = _apertados(estado)
    if depois == antes:
        return
    contados = getattr(estado, "_apertos_contados", None) or {}
    agora = monotonic()
    contados = {
        **contados, **{c: (contados.get(c, (0, agora))[0] + 1, agora) for c in depois - antes}}
    estado._apertos_contados = contados
    estado._apertos_no_relato = depois, contados
    _acordar_quem_entrega_ao_jogo()


def apertados_e_contagem(
    handle: Any, nomes: dict[str, str]
) -> tuple[frozenset[str], dict[str, int]]:
    estado = getattr(handle, "state", None)
    no_relato: tuple[frozenset[str], dict[str, tuple[int, float]]] = (
        getattr(estado, "_apertos_no_relato", None) or (_apertados(estado), {}))
    apertados, contados = no_relato
    return (frozenset(n for c, n in nomes.items() if c in apertados),
            {n: contados[c][0] for c, n in nomes.items() if c in contados})


def apertados_desde_a_leitura(handle: Any, nomes: dict[str, str]) -> frozenset[str]:
    estado: Any = getattr(handle, "state", None)
    contados = getattr(estado, "_apertos_contados", None) or {}
    colhidos = getattr(estado, "_apertos_colhidos", None) or {}
    pendentes = {c: contados[c] for c in nomes if contados.get(c, (0,))[0] != colhidos.get(c, 0)}
    vistos: set[str] = set()
    if pendentes:
        estado._apertos_colhidos = {**colhidos, **{c: n for c, (n, _) in pendentes.items()}}
        limite = monotonic() - PRAZO_DO_APERTO_S
        vistos = {c for c, (_, quando) in pendentes.items() if quando >= limite}
    return frozenset(n for c, n in nomes.items() if c in vistos or getattr(estado, c, None) is True)


__all__ = [
    "CAMPOS_QUE_SE_GUARDAM", "LEITURAS_POR_VOLTA", "PRAZO_DO_APERTO_S", "DispositivoPorFd",
    "EstadoDoControle", "NoSaiuError", "apertados_desde_a_leitura",
    "apertados_e_contagem", "bordas_do_relato", "chave_da_saida", "ler_o_lote",
    "ler_o_toque_do_radio",
]
