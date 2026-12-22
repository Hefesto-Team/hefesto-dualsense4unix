from __future__ import annotations

import contextlib
import fcntl
import os
import re
import socket
import struct
import threading
import time
from collections.abc import Iterator

PRAZOS_DAS_FASES: dict[str, float] = {
    "imports": 15.0,
    "a_casa": 10.0,
    "imports_da_subida": 10.0,
    "perfis_e_estado": 15.0,
    "acl": 10.0,
    "ipc": 10.0,
}

FOLGA_DA_FASE_S = 5.0

PRAZO_DA_PARTIDA_S = sum(prazo + FOLGA_DA_FASE_S for prazo in PRAZOS_DAS_FASES.values())

PRAZO_DOS_HERDADOS_S = 20.0

PRIMEIRO_DESCRITOR_HERDADO = 3

VARIAVEIS_DO_PRINCIPAL: tuple[str, ...] = (
    "NOTIFY_SOCKET", "WATCHDOG_PID", "WATCHDOG_USEC", "LISTEN_PID", "LISTEN_FDS",
    "LISTEN_FDNAMES",
)

_guardadas: dict[str, str] = {}
_herdados: dict[str, int] = {}
_no_deposito: set[str] = set()
_trava = threading.Lock()
_estado = {"parando": False}
_FORA_DO_NOME = re.compile(r"[^A-Za-z0-9_.-]")
_relogio = time.monotonic
_fase_aberta: list[tuple[str, float]] = []


def guardar_as_variaveis() -> None:
    for nome in VARIAVEIS_DO_PRINCIPAL:
        valor = os.environ.pop(nome, None)
        if valor:
            _guardadas[nome] = valor


def guardar_o_soquete() -> None:
    guardar_as_variaveis()
    herdados = ler_os_herdados(
        {nome: _guardadas.pop(nome) for nome in ("LISTEN_PID", "LISTEN_FDS", "LISTEN_FDNAMES")
         if nome in _guardadas}
    )
    if herdados:
        with _trava:
            _herdados.update(herdados)
            _no_deposito.update(herdados)
        vigia = threading.Timer(PRAZO_DOS_HERDADOS_S, fechar_os_herdados_que_sobraram)
        vigia.daemon = True
        vigia.name = "hefesto-herdados-do-deposito"
        vigia.start()


def ler_os_herdados(
    ambiente: dict[str, str], primeiro: int = PRIMEIRO_DESCRITOR_HERDADO
) -> dict[str, int]:
    if ambiente.get("LISTEN_PID") != str(os.getpid()):
        return {}
    try:
        quantos = int(ambiente.get("LISTEN_FDS", "0"))
    except ValueError:
        return {}
    nomes = ambiente.get("LISTEN_FDNAMES", "").split(":")
    herdados: dict[str, int] = {}
    for i in range(max(0, quantos)):
        fd = primeiro + i
        with contextlib.suppress(OSError):
            fcntl.fcntl(fd, fcntl.F_SETFD, fcntl.fcntl(fd, fcntl.F_GETFD) | fcntl.FD_CLOEXEC)
        nome = nomes[i] if i < len(nomes) else ""
        if not nome or nome in herdados:
            with contextlib.suppress(OSError):
                os.close(fd)
            continue
        herdados[nome] = fd
    return herdados


def nome_no_deposito(*partes: object) -> str:
    return _FORA_DO_NOME.sub("", "-".join(str(p) for p in partes))[:255]


def guardar_descritor(fd: int, nome: str) -> bool:
    alvo = _soquete()
    if not alvo or not nome:
        return False
    if alvo.startswith("@"):
        alvo = "\0" + alvo[1:]
    mensagem = f"FDSTORE=1\nFDNAME={nome}".encode()
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as soquete:
            soquete.sendmsg(
                [mensagem], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, struct.pack("i", fd))],
                0, alvo,
            )
    except OSError:
        return False
    with _trava:
        _no_deposito.add(nome)
    return True


def soltar_descritor(nome: str) -> bool:
    with _trava:
        estava = nome in _no_deposito
        _no_deposito.discard(nome)
    return estava and notificar(f"FDSTOREREMOVE=1\nFDNAME={nome}")


def no_deposito(nome: str | None) -> bool:
    with _trava:
        return bool(nome) and nome in _no_deposito


def tomar_herdado(nome: str | None) -> int | None:
    if not nome:
        return None
    with _trava:
        return _herdados.pop(nome, None)


def herdados_com_prefixo(prefixo: str) -> list[str]:
    with _trava:
        return sorted(nome for nome in _herdados if nome.startswith(prefixo))


def fechar_os_herdados_que_sobraram() -> list[str]:
    with _trava:
        sobras = dict(_herdados)
        _herdados.clear()
    for nome, fd in sobras.items():
        soltar_descritor(nome)
        with contextlib.suppress(OSError):
            os.close(fd)
    return sorted(sobras)


def esta_parando() -> bool:
    return _estado["parando"] and _soquete() is not None


def _soquete() -> str | None:
    return os.environ.get("NOTIFY_SOCKET") or _guardadas.get("NOTIFY_SOCKET")


def notificar(mensagem: str) -> bool:
    alvo = _soquete()
    if not alvo:
        return False
    if alvo.startswith("@"):
        alvo = "\0" + alvo[1:]
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as soquete:
            soquete.sendto(mensagem.encode("utf-8"), alvo)
    except OSError:
        return False
    return True


def pronto() -> bool:
    return notificar("READY=1")


def parando() -> bool:
    _estado["parando"] = True
    return notificar("STOPPING=1")


def vivo() -> bool:
    return notificar("WATCHDOG=1")


def abrir_a_fase(nome: str) -> None:
    prazo = PRAZOS_DAS_FASES[nome] + FOLGA_DA_FASE_S
    fechar_a_fase()
    with _trava:
        _fase_aberta.append((nome, _relogio()))
    notificar(f"EXTEND_TIMEOUT_USEC={int(prazo * 1_000_000)}")


def fechar_a_fase(nome: str | None = None) -> None:
    with _trava:
        if not _fase_aberta or nome not in (None, _fase_aberta[0][0]):
            return
        aberta, inicio = _fase_aberta.pop()
    ms = round((_relogio() - inicio) * 1000)
    from hefesto_dualsense4unix.utils.logging_config import get_logger

    get_logger(__name__).info("partida_fase", nome=aberta, ms=ms)


@contextlib.contextmanager
def fase(nome: str) -> Iterator[None]:
    abrir_a_fase(nome)
    try:
        yield
    finally:
        fechar_a_fase(nome)


def prazo_do_watchdog() -> float | None:
    pid = _guardadas.get("WATCHDOG_PID") or os.environ.get("WATCHDOG_PID")
    micros = _guardadas.get("WATCHDOG_USEC") or os.environ.get("WATCHDOG_USEC")
    if not micros or not micros.isdigit() or int(micros) == 0:
        return None
    if pid and pid != str(os.getpid()):
        return None
    return int(micros) / 1e6


__all__ = [
    "FOLGA_DA_FASE_S",
    "PRAZOS_DAS_FASES",
    "PRAZO_DA_PARTIDA_S",
    "PRAZO_DOS_HERDADOS_S",
    "VARIAVEIS_DO_PRINCIPAL",
    "abrir_a_fase",
    "esta_parando",
    "fase",
    "fechar_a_fase",
    "fechar_os_herdados_que_sobraram",
    "guardar_as_variaveis",
    "guardar_descritor",
    "guardar_o_soquete",
    "ler_os_herdados",
    "no_deposito",
    "nome_no_deposito",
    "notificar",
    "parando",
    "prazo_do_watchdog",
    "pronto",
    "soltar_descritor",
    "tomar_herdado",
    "vivo",
]
