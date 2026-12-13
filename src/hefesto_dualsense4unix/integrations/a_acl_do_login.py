from __future__ import annotations

import asyncio
import contextlib
import ctypes
import os
import select
import stat
import time
from collections.abc import Awaitable, Callable, Iterable
from typing import Any

from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

NOS_DO_LOGIN: tuple[str, ...] = ("/dev/uinput", "/dev/uhid")

PRAZO_DA_ACL_DO_LOGIN_S = 10.0

ESTADOS_COM_SESSAO = frozenset({"opening", "online", "active"})
_BIBLIOTECAS_DO_LOGIN = ("libsystemd.so.0", "libelogind.so.0")

IN_ATTRIB = 0x00000004
IN_CREATE = 0x00000100
IN_MOVED_TO = 0x00000080
_MASCARA = IN_ATTRIB | IN_CREATE | IN_MOVED_TO
_LEITURA = 4096
SEM_OLHAR_A_CADA_S = 2.0


def _libc() -> Any:
    return ctypes.CDLL(None, use_errno=True)


def _a_biblioteca_do_login() -> Any | None:
    ultimo: OSError | None = None
    for nome in _BIBLIOTECAS_DO_LOGIN:
        try:
            return ctypes.CDLL(nome, use_errno=True)
        except OSError as erro:
            ultimo = erro
    logger.info("acl_do_login_sem_logind", erro=str(ultimo))
    return None


def _estado_da_conta(uid: int) -> str | None:
    perguntar = getattr(_a_biblioteca_do_login(), "sd_uid_get_state", None)
    if perguntar is None:
        return None
    perguntar.argtypes = [ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p)]
    perguntar.restype = ctypes.c_int
    resposta = ctypes.c_void_p()
    if perguntar(uid, ctypes.byref(resposta)) < 0 or not resposta.value:
        return None
    try:
        return ctypes.string_at(resposta.value).decode("ascii", "replace")
    finally:
        libc = _libc()
        libc.free.argtypes = [ctypes.c_void_p]
        libc.free(resposta)


def _abrir_o_olhar(nos: Iterable[str]) -> int:
    libc = _libc()
    fd = int(libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC))
    if fd < 0:
        return -1
    olhares = 0
    for pasta in dict.fromkeys(os.path.dirname(no) or "." for no in nos):
        if int(libc.inotify_add_watch(fd, os.fsencode(pasta), _MASCARA)) >= 0:
            olhares += 1
    if olhares == 0:
        os.close(fd)
        return -1
    return fd


def _os_que_faltam(nos: Iterable[str]) -> list[str]:
    return [no for no in nos if os.path.exists(no) and not os.access(no, os.W_OK)]


def esperar_a_acl_do_login(nos: Iterable[str], prazo_s: float) -> bool:
    nos = tuple(nos)
    faltam = _os_que_faltam(nos)
    if not faltam:
        return True
    estado = _estado_da_conta(os.getuid())
    if estado not in ESTADOS_COM_SESSAO:
        logger.info("acl_do_login_sem_sessao", nos=faltam, estado=estado)
        return False
    comeco = time.monotonic()
    try:
        fd = _abrir_o_olhar(faltam)
    except Exception:
        fd = -1
    if fd < 0:
        logger.warning("acl_do_login_sem_olhar", nos=faltam)
        return False
    try:
        faltam = _os_que_faltam(faltam)
        while faltam:
            resta = prazo_s - (time.monotonic() - comeco)
            if resta <= 0:
                break
            prontos, _, _ = select.select([fd], [], [], resta)
            if prontos:
                with contextlib.suppress(BlockingIOError, InterruptedError):
                    while os.read(fd, _LEITURA):
                        pass
            faltam = _os_que_faltam(faltam)
    finally:
        os.close(fd)
    esperou_s = round(time.monotonic() - comeco, 3)
    if faltam:
        logger.warning("acl_do_login_nao_chegou", nos=faltam, prazo_s=prazo_s)
        return False
    logger.info("acl_do_login_chegou", esperou_s=esperou_s)
    return True


async def olhar_a_frente(
    nos: Iterable[str],
    parada: asyncio.Event,
    na_borda: Callable[[bool], Awaitable[None]],
    *,
    estava_na_frente: bool,
) -> None:
    nos = tuple(nos)
    pelo_grupo = _os_que_o_grupo_abre(nos)
    if pelo_grupo:
        logger.info("acl_do_login_o_grupo_abre_o_no", nos=pelo_grupo)

    async def _seguir(na_frente: bool) -> bool:
        try:
            await na_borda(na_frente)
        except Exception as exc:
            logger.warning("acl_do_login_borda_falhou", na_frente=na_frente, err=str(exc))
        return True

    await _olhar(nos, parada, _seguir, na_frente=estava_na_frente)


async def _olhar(
    nos: tuple[str, ...],
    parada: asyncio.Event,
    na_borda: Callable[[bool], Awaitable[bool]],
    *,
    na_frente: bool,
) -> None:
    fd = _abrir_o_olhar(nos)
    loop = asyncio.get_running_loop()
    acordou = asyncio.Event()
    if fd < 0:
        logger.warning("acl_do_login_sem_olhar", nos=nos, a_cada_s=SEM_OLHAR_A_CADA_S)
    else:
        loop.add_reader(fd, _drenar, fd, acordou)
    try:
        while not parada.is_set():
            acordou.clear()
            agora = not _os_que_faltam(nos)
            if agora != na_frente:
                na_frente = agora
                logger.info("acl_do_login_borda", na_frente=agora)
                if not await _ate_a_parada(na_borda(agora), parada):
                    return
                continue
            espera = acordou.wait() if fd >= 0 else asyncio.sleep(SEM_OLHAR_A_CADA_S)
            await _ate_a_parada(espera, parada)
    finally:
        if fd >= 0:
            loop.remove_reader(fd)
            os.close(fd)


async def _ate_a_parada(espera: Awaitable[Any], parada: asyncio.Event) -> Any:
    tarefa = asyncio.ensure_future(espera)
    vigia = asyncio.ensure_future(parada.wait())
    try:
        await asyncio.wait({tarefa, vigia}, return_when=asyncio.FIRST_COMPLETED)
    finally:
        vigia.cancel()
        if not tarefa.done():
            tarefa.cancel()
            await asyncio.wait({tarefa})
    return None if tarefa.cancelled() else tarefa.result()


def _os_que_o_grupo_abre(
    nos: Iterable[str], estado: Callable[[str], os.stat_result] = os.stat
) -> list[str]:
    grupos = set(os.getgroups()) | {os.getegid()}
    abertos: list[str] = []
    for no in nos:
        try:
            dados = estado(no)
        except OSError as erro:
            logger.debug("acl_do_login_no_sem_stat", no=no, erro=str(erro))
            continue
        if (
            dados.st_uid != os.geteuid()
            and dados.st_mode & stat.S_IWGRP
            and dados.st_gid in grupos
        ):
            abertos.append(no)
    return abertos


def _drenar(fd: int, acordou: asyncio.Event) -> None:
    with contextlib.suppress(BlockingIOError, InterruptedError):
        while os.read(fd, _LEITURA):
            pass
    acordou.set()


__all__ = [
    "ESTADOS_COM_SESSAO",
    "NOS_DO_LOGIN",
    "PRAZO_DA_ACL_DO_LOGIN_S",
    "esperar_a_acl_do_login",
    "olhar_a_frente",
]
