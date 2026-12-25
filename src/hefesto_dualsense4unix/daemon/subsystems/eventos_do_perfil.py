from __future__ import annotations

import asyncio
import contextlib
import functools
import os
import shlex
import signal
import time
from collections.abc import Awaitable, Callable, Iterable, Mapping
from typing import Any

from hefesto_dualsense4unix.core.events import EventTopic
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.maquina import carregar_maquina, chave_do_comando
from hefesto_dualsense4unix.utils.prazo import no_prazo

logger = get_logger(__name__)

INTERVALO_DO_COMANDO_S = 15.0
PRAZO_DO_COMANDO_S = 5.0
CONTROLE_CONECTADO = "controle_conectado"
MEU_COMANDO = "meu_comando"


def perfis_do_momento(momento: str, perfis: Iterable[Any]) -> list[Any]:
    achados = [p for p in perfis
               if getattr(p, "alvo", None) == "eventos" and getattr(p, "evento", None) == momento]
    return sorted(achados, key=lambda p: (-int(getattr(p, "priority", 0) or 0), p.name))


def argv_do_comando(texto: str) -> list[str]:
    partes = shlex.split(texto or "")
    if partes and os.path.isabs(partes[0]) and partes[0].endswith(".sh"):
        return ["bash", *partes]
    return partes


async def rodar_o_comando(texto: str, prazo: float = PRAZO_DO_COMANDO_S) -> tuple[bool, str]:
    try:
        argv = argv_do_comando(texto)
    except ValueError as exc:
        return False, f"aspas abertas: {exc}"
    if not argv:
        return False, "comando vazio"
    try:
        proc = await asyncio.create_subprocess_exec(
            *argv,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            start_new_session=True,
        )
    except (OSError, ValueError) as exc:
        return False, f"não abriu: {exc}"
    try:
        saida, _ = await no_prazo(proc.communicate(), prazo)
    except asyncio.TimeoutError:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)
        await proc.wait()
        return False, f"passou do prazo de {prazo:g} s"
    fim = (saida or b"").decode("utf-8", "replace").strip().splitlines()[-1:] or [""]
    return proc.returncode == 0, f"saiu com {proc.returncode}: {fim[0][:200]}".rstrip(": ")


def comandos_do_computador() -> Mapping[str, str]:
    return carregar_maquina().comandos_dos_eventos


class EventosDoPerfil:
    def __init__(
        self,
        daemon: Any,
        ativar: Callable[[str], Awaitable[Any]],
        ler_perfis: Callable[[], Iterable[Any]],
        rodar: Callable[[str], Awaitable[tuple[bool, str]]] = rodar_o_comando,
        relogio: Callable[[], float] = time.monotonic,
        ler_comandos: Callable[[], Mapping[str, str]] = comandos_do_computador,
    ) -> None:
        self._daemon = daemon
        self._ativar = ativar
        self._ler_perfis = ler_perfis
        self._ler_comandos = ler_comandos
        self._rodar = rodar
        self._relogio = relogio
        self._comandos: dict[tuple[str, str], tuple[bool, str]] = {}

    def _recusa(self) -> str | None:
        appid = getattr(self._daemon, "appid_em_cena", None)
        if isinstance(appid, int) and not isinstance(appid, bool) and appid > 0:
            return "jogo_em_cena"
        store = getattr(self._daemon, "store", None)
        if store is not None and getattr(store, "native_mode_active", False):
            return "modo_nativo"
        trava = getattr(store, "manual_profile_lock_active", None)
        if callable(trava) and trava(self._relogio()):
            return "escolha_do_usuario_recente"
        return None

    def pode_entrar(self, nome: str) -> bool:
        ativo = getattr(getattr(self._daemon, "store", None), "active_profile", None)
        return ativo != nome and self._recusa() is None

    async def _entrar(self, perfil: Any, momento: str) -> bool:
        from hefesto_dualsense4unix.profiles.manager import OutraAtivacaoEntrouError

        ativo = getattr(getattr(self._daemon, "store", None), "active_profile", None)
        if ativo == perfil.name:
            return False
        recusa = self._recusa()
        if recusa is not None:
            logger.info("perfil_de_evento_recusado", perfil=perfil.name, momento=momento,
                        porque=recusa)
            return False
        try:
            await self._ativar(perfil.name)
        except OutraAtivacaoEntrouError:
            logger.info("perfil_de_evento_outra_ativacao_entrou", perfil=perfil.name,
                        momento=momento)
            return False
        except Exception as exc:
            logger.warning("perfil_de_evento_falhou", perfil=perfil.name, momento=momento,
                           err=str(exc))
            return False
        logger.info("perfil_de_evento_entrou", perfil=perfil.name, momento=momento)
        return True

    def _perfis_do(self, momento: str) -> list[Any]:
        try:
            return perfis_do_momento(momento, self._ler_perfis())
        except Exception as exc:
            logger.warning("perfil_de_evento_sem_perfis", momento=momento, err=str(exc))
            return []

    def _perfis_com_comando(self) -> list[tuple[Any, str]]:
        perfis = self._perfis_do(MEU_COMANDO)
        if not perfis:
            return []
        comandos = self._ler_comandos()
        com_comando = ((p, comandos.get(chave_do_comando(p.name) or "", "")) for p in perfis)
        return [(p, comando) for p, comando in com_comando if comando]

    async def ao_conectar(self) -> bool:
        perfis = await asyncio.to_thread(self._perfis_do, CONTROLE_CONECTADO)
        return bool(perfis) and await self._entrar(perfis[0], CONTROLE_CONECTADO)

    async def ver_os_comandos(self) -> list[str]:
        perfis = await asyncio.to_thread(self._perfis_com_comando)
        vistos: set[tuple[str, str]] = set()
        entraram: list[str] = []
        for perfil, comando in perfis:
            chave = (perfil.name, comando)
            if chave in vistos:
                continue
            vistos.add(chave)
            certo, porque = await self._rodar(chave[1])
            antes = self._comandos.get(chave)
            self._comandos[chave] = (certo, porque)
            if antes is None or antes[0] != certo:
                logger.info("perfil_de_evento_comando", perfil=perfil.name, deu_certo=certo,
                            porque=porque)
            passou = certo and (antes is None or not antes[0])
            if passou and not entraram and await self._entrar(perfil, MEU_COMANDO):
                entraram.append(perfil.name)
        for chave in set(self._comandos) - vistos:
            del self._comandos[chave]
        return entraram

    async def ouvir_as_conexoes(self) -> None:
        bus = self._daemon.bus
        fila = bus.subscribe(EventTopic.CONTROLLER_CONNECTED)
        try:
            while True:
                await fila.get()
                await self.ao_conectar()
        finally:
            bus.unsubscribe(EventTopic.CONTROLLER_CONNECTED, fila)

    async def perguntar_os_comandos(self, intervalo: float = INTERVALO_DO_COMANDO_S) -> None:
        while True:
            await self.ver_os_comandos()
            await asyncio.sleep(intervalo)


def start_eventos_do_perfil(daemon: Any) -> None:
    from hefesto_dualsense4unix.profiles.loader import perfis_para_consulta
    from hefesto_dualsense4unix.profiles.manager import gerente_do_daemon

    manager = gerente_do_daemon(daemon, store=daemon.store)

    async def ativar(nome: str) -> Any:
        return await daemon._run_blocking(
            functools.partial(manager.activate, nome, origin="autoswitch",
                              so_se=lambda: motor.pode_entrar(nome)))

    motor = EventosDoPerfil(daemon, ativar, perfis_para_consulta)
    daemon._eventos_do_perfil = motor
    for laco, nome in ((motor.ouvir_as_conexoes(), "eventos_do_perfil_conexoes"),
                       (motor.perguntar_os_comandos(), "eventos_do_perfil_comandos")):
        daemon._tasks.append(asyncio.create_task(laco, name=nome))
    logger.info("eventos_do_perfil_iniciado")


__all__ = [
    "INTERVALO_DO_COMANDO_S",
    "PRAZO_DO_COMANDO_S",
    "EventosDoPerfil",
    "argv_do_comando",
    "comandos_do_computador",
    "perfis_do_momento",
    "rodar_o_comando",
    "start_eventos_do_perfil",
]
