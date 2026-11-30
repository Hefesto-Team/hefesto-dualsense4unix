"""O perfil de evento entra quando o evento chega.

OS-EVENTOS-DO-PERFIL-ENTRAM-PELO-QUE-O-DAEMON-JA-SABE-01: «Controle conectado» entra ao
`controller.connected` (cabo ou rádio); «Programa aberto» é o `match` pelo autoswitch; «Meu
comando» entra quando o comando escrito passa a sair com 0 (sem shell, a cada 15 s, prazo de 5 s);
o comando é o que este computador guarda para o perfil (`maquina.comando_do_evento`), nunca o
que veio no arquivo do perfil.
Cena, Menu, Pausa e Hora marcada gravam sem motor: falta a fonte. Nenhum evento tira o perfil de
um jogo em cena, a escolha manual dos últimos 30 s nem o Modo Nativo; o motor sobe depois do
controle, e a conexão do boot é a da sessão restaurada.
"""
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

logger = get_logger(__name__)

INTERVALO_DO_COMANDO_S = 15.0
PRAZO_DO_COMANDO_S = 5.0
CONTROLE_CONECTADO = "controle_conectado"
MEU_COMANDO = "meu_comando"


def perfis_do_momento(momento: str, perfis: Iterable[Any]) -> list[Any]:
    """Os perfis de evento deste momento, do que vale primeiro (prioridade, depois o nome)."""
    achados = [p for p in perfis
               if getattr(p, "alvo", None) == "eventos" and getattr(p, "evento", None) == momento]
    return sorted(achados, key=lambda p: (-int(getattr(p, "priority", 0) or 0), p.name))


def argv_do_comando(texto: str) -> list[str]:
    """O comando do usuário em argumentos, sem shell; lista vazia quando nada foi escrito nada.

    Aspas abertas levantam o `ValueError` do `shlex`, e quem roda diz o porquê.
    """
    partes = shlex.split(texto or "")
    if partes and os.path.isabs(partes[0]) and partes[0].endswith(".sh"):
        return ["bash", *partes]
    return partes


async def rodar_o_comando(texto: str, prazo: float = PRAZO_DO_COMANDO_S) -> tuple[bool, str]:
    """Roda o comando uma vez: `(saiu com 0, o porquê)`. Nunca levanta."""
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
        saida, _ = await asyncio.wait_for(proc.communicate(), prazo)
    except asyncio.TimeoutError:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)
        await proc.wait()
        return False, f"passou do prazo de {prazo:g} s"
    fim = (saida or b"").decode("utf-8", "replace").strip().splitlines()[-1:] or [""]
    return proc.returncode == 0, f"saiu com {proc.returncode}: {fim[0][:200]}".rstrip(": ")


def comandos_do_computador() -> Mapping[str, str]:
    """``{slug do perfil: comando}`` que este computador guarda. Nunca levanta."""
    return carregar_maquina().comandos_dos_eventos


class EventosDoPerfil:
    """O motor: ouve o barramento, pergunta os comandos e ativa o perfil do evento."""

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
        """Por que um evento não pode trocar o perfil agora, ou `None`."""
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
        """O perfil `nome` ainda pode entrar: não é o que já vale e nenhuma recusa o segura."""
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
        """Os perfis deste momento; a leitura do disco que falha vale como nenhum, e diz por quê."""
        try:
            return perfis_do_momento(momento, self._ler_perfis())
        except Exception as exc:
            logger.warning("perfil_de_evento_sem_perfis", momento=momento, err=str(exc))
            return []

    def _perfis_com_comando(self) -> list[tuple[Any, str]]:
        """Os perfis do «Meu comando» que têm comando neste computador, com o comando."""
        perfis = self._perfis_do(MEU_COMANDO)
        if not perfis:
            return []
        comandos = self._ler_comandos()
        com_comando = ((p, comandos.get(chave_do_comando(p.name) or "", "")) for p in perfis)
        return [(p, comando) for p, comando in com_comando if comando]

    async def ao_conectar(self) -> bool:
        """Um controle conectou: entra o primeiro perfil de «Controle conectado»."""
        perfis = await asyncio.to_thread(self._perfis_do, CONTROLE_CONECTADO)
        return bool(perfis) and await self._entrar(perfis[0], CONTROLE_CONECTADO)

    async def ver_os_comandos(self) -> list[str]:
        """Pergunta cada «Meu comando»; entra o primeiro que PASSOU a sair com 0 (devolve quem).

        Nunca levanta: a leitura e a ativação dizem a própria falha, e o laço segue no tempo dele.
        """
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
    """Sobe os dois laços; as tarefas caem com as do serviço (`tarefas` na lista de parada)."""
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
