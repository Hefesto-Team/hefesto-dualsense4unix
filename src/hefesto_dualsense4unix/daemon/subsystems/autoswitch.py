"""Subsystem Autoswitch — gerencia troca automática de perfis por janela ativa."""
from __future__ import annotations

import asyncio
import os
import time
from typing import TYPE_CHECKING, Any

from hefesto_dualsense4unix.core.events import EventTopic
from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:
    from collections.abc import Callable

    from hefesto_dualsense4unix.core.events import EventBus
    from hefesto_dualsense4unix.daemon.protocols import DaemonProtocol
    from hefesto_dualsense4unix.daemon.state_store import StateStore

logger = get_logger(__name__)


_VARIAVEIS_DO_DISPLAY: tuple[str, ...] = ("WAYLAND_DISPLAY", "DISPLAY", "XAUTHORITY")


def _ensure_display_env() -> None:
    """Completa o que faltar de DISPLAY/WAYLAND_DISPLAY/XAUTHORITY pelo `systemctl --user`.

    Só pergunta ao `systemctl` quando alguma das três falta, e importa só a que falta: o resgate
    de 15 s traz a autorização que chegou depois do display.
    """
    if all(os.environ.get(chave) for chave in _VARIAVEIS_DO_DISPLAY):
        return
    import shutil
    import subprocess

    systemctl = shutil.which("systemctl")
    if systemctl is None:
        return
    try:
        result = subprocess.run(
            [systemctl, "--user", "show-environment"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
    except Exception as exc:
        logger.debug("autoswitch_display_env_probe_failed", err=str(exc))
        return
    for line in result.stdout.splitlines():
        key, _, value = line.partition("=")
        if key in _VARIAVEIS_DO_DISPLAY and value and not os.environ.get(key):
            os.environ[key] = value
            logger.info("autoswitch_display_env_imported", var=key)


_TIQUES_DO_SINAL_DEPOIS_DO_ARME_SEC = 10.0


def _appid_valido(appid: object) -> int | None:
    return appid if isinstance(appid, int) and not isinstance(appid, bool) and appid > 0 else None


def _o_jogo_em_cena_do_servico(daemon: object) -> Callable[[], int | None]:
    """O leitor do jogo em cena, lido a cada tique (memória).

    O jogo do lançamento que trava o pad vale primeiro enquanto o sinal ainda não teve tempo de
    vê-lo: o arme grava a trava na hora, e o `appid_em_cena` do sinal só o vê no tique seguinte
    (até 2 s depois), com o jogo de antes no lugar. O prazo conta do `epoch` do lançamento: o arme
    (`LAUNCH_ARM_WINDOW_SEC`) e alguns tiques do sinal. Depois dele vale o `appid_em_cena`, porque
    a trava dura enquanto a autoridade fica em `game`, e o jogo que entra pela janela nesse meio é
    o que está em cena.
    """
    from hefesto_dualsense4unix.daemon.launch_env import LAUNCH_ARM_WINDOW_SEC

    prazo = LAUNCH_ARM_WINDOW_SEC + _TIQUES_DO_SINAL_DEPOIS_DO_ARME_SEC

    def _ler() -> int | None:
        travado = getattr(daemon, "_pad_travado_pelo_lancamento", None)
        if isinstance(travado, tuple) and len(travado) == 2:
            lancado = _appid_valido(travado[0])
            epoch = travado[1]
            if (
                lancado is not None
                and isinstance(epoch, (int, float))
                and not isinstance(epoch, bool)
                and time.time() - epoch <= prazo
            ):
                return lancado
        return _appid_valido(getattr(daemon, "appid_em_cena", None))

    return _ler


class AnunciadorDoJogo:
    """Diz no barramento o perfil que mudou (`perfil.trocou`) e o jogo que fechou (`jogo.fechou`).

    O `perfil.trocou` diz QUAL jogo é, e nunca leva marca: `perfil`, `jogo` (`steam_app_<N>`,
    ou `None` fora de jogo e no jogo sem appid), `em_cena` (a pergunta do modo, `ha_jogo_em_cena`:
    há jogo aberto, com appid ou sem), `estilo` e `controles` (jogador, perfil, jogo, `em_cena` e
    estilo de cada um).
    Publica só quando o dito muda; a primeira leitura é a carga inicial, que o barramento guarda.
    Quando o jogo fecha, sai o zero de quem vibrava, depois `jogo.fechou`, depois o perfil sem jogo.
    `jogo_de(uniq)` dá o appid de UM controle; sem ele, todos estão no jogo em cena do serviço.
    """

    _NUNCA: object = object()

    def __init__(
        self,
        bus: EventBus,
        store: Any,
        daemon: Any,
        jogo_de: Callable[[str], int | None] | None = None,
    ) -> None:
        self._bus = bus
        self._store = store
        self._daemon = daemon
        self._jogo_de = jogo_de
        self._perfil: object = self._NUNCA
        self._arquivo: object = self._NUNCA
        self._estilo: str | None = None
        self._appid: int | None = None

    def ver(self) -> None:
        """Compara com o que disse da última vez e diz a diferença. Nunca levanta."""
        for passo in (self._ver_o_jogo, self._ver_o_perfil):
            try:
                passo()
            except Exception as exc:
                logger.debug("anunciador_do_jogo_falhou", passo=passo.__name__, err=str(exc))

    def _ver_o_perfil(self) -> None:
        nome = getattr(self._store, "active_profile", None)
        nome = nome if isinstance(nome, str) and nome else None
        arquivo = (nome, _carimbo_do_perfil(nome))
        if arquivo != self._arquivo:
            self._estilo = _estilo_do_perfil(nome)
            self._arquivo = arquivo
        em_cena = self._ha_jogo()
        controles = self._controles(nome, em_cena)
        jogo = _chave_do_jogo(self._em_cena())
        dito = (nome, self._estilo, jogo, controles, _memoria_ligada(jogo), em_cena)
        if dito == self._perfil:
            return
        self._perfil = dito
        self._bus.publish(
            EventTopic.PERFIL_TROCOU,
            {
                "perfil": dito[0],
                "estilo": dito[1],
                "jogo": dito[2],
                "controles": [dict(c) for c in controles],
                "memoria": dito[4],
                "em_cena": dito[5],
                "t": time.monotonic(),
            },
        )

    def _em_cena(self) -> int | None:
        appid = getattr(self._daemon, "appid_em_cena", None)
        return appid if isinstance(appid, int) and not isinstance(appid, bool) else None

    def _ha_jogo(self) -> bool:
        from hefesto_dualsense4unix.daemon.lifecycle import ha_jogo_em_cena

        return ha_jogo_em_cena(self._daemon)

    def _controles(
        self, nome: str | None, em_cena: bool
    ) -> tuple[tuple[tuple[str, Any], ...], ...]:
        """Um item por controle, na ordem do serviço; cada item é um mapa congelado (comparável).

        Sem `jogo_de`, todo controle está no jogo em cena do serviço. Com ele, o controle está em
        cena pelo appid dele; o jogo sem appid, que nenhum controle reclama, é de todos.
        """
        from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import controles_do_daemon
        from hefesto_dualsense4unix.daemon.subsystems.vibracao_do_jogo import _jogador_de

        sem_appid = em_cena and _appid_valido(self._em_cena()) is None
        itens = []
        for controle in controles_do_daemon(self._daemon):
            if self._jogo_de is None:
                appid, no_jogo = self._em_cena(), em_cena
            else:
                appid = self._jogo_de(controle.uniq)
                no_jogo = _appid_valido(appid) is not None or sem_appid
            itens.append((
                ("jogador", _jogador_de(self._daemon, controle.uniq)),
                ("perfil", nome),
                ("jogo", _chave_do_jogo(appid)),
                ("em_cena", no_jogo),
                ("estilo", self._estilo),
            ))
        return tuple(itens)

    def _ver_o_jogo(self) -> None:
        appid = self._em_cena()
        anterior, self._appid = self._appid, appid
        if anterior is None or appid == anterior:
            return
        from hefesto_dualsense4unix.daemon.subsystems.vibracao_do_jogo import (
            esquecer_a_vibracao,
        )

        esquecer_a_vibracao(self._daemon)
        self._bus.publish(
            EventTopic.JOGO_FECHOU, {"appid": anterior, "t": time.monotonic()}
        )


def _carimbo_do_perfil(nome: str | None) -> int | None:
    """O `st_mtime_ns` do arquivo do perfil: um `stat` por leitura, sem decodificar o JSON.

    O arquivo que some entre o `exists` e o `stat` levanta, e o `ver` do anunciador o registra e
    tenta de novo na leitura seguinte.
    """
    if nome is None:
        return None
    from hefesto_dualsense4unix.profiles.slug import slugify
    from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir

    alvo = profiles_dir() / f"{slugify(nome)}.json"
    return alvo.stat().st_mtime_ns if alvo.exists() else None


def _estilo_do_perfil(nome: str | None) -> str | None:
    """O estilo que o arquivo do perfil guarda agora, sem semear nem varrer o disco."""
    if nome is None:
        return None
    from hefesto_dualsense4unix.profiles.loader import perfil_em_disco

    estilo = getattr(perfil_em_disco(nome), "estilo", None)
    return estilo if isinstance(estilo, str) and estilo else None


def _chave_do_jogo(appid: int | None) -> str | None:
    """A chave do jogo no evento: a classe de janela da Steam, ou `None` fora de jogo."""
    return f"steam_app_{appid}" if appid is not None and appid > 0 else None


def _memoria_ligada(jogo: str | None) -> bool:
    """A chave «Memória» do jogo em cena, a mesma que o leitor lê; fora de jogo, desligada."""
    if not jogo:
        return False
    from hefesto_dualsense4unix.integrations.leitor_do_estado import (
        ChavesDaMemoria,
        arquivo_das_chaves,
    )

    return ChavesDaMemoria(arquivo_das_chaves()).ligada(jogo)


def _anunciador_do(bus: object, store: Any, daemon: object) -> AnunciadorDoJogo | None:
    """O anunciador do serviço, ou `None` sem barramento (um dublê enxuto de teste)."""
    publicar = getattr(bus, "publish", None)
    return AnunciadorDoJogo(bus, store, daemon) if callable(publicar) else None  # type: ignore[arg-type]


def _anunciando(
    leitor: Callable[[], dict[str, Any]], anunciador: AnunciadorDoJogo | None
) -> Callable[[], dict[str, Any]]:
    """O leitor de janela do autoswitch, que a cada leitura deixa o anunciador olhar o serviço."""
    if anunciador is None:
        return leitor

    def _le() -> dict[str, Any]:
        info = leitor()
        anunciador.ver()
        return info

    return _le


class _LeitorDaJanela:
    """O leitor da janela com diagnóstico e os avisos do backend."""

    def __init__(self, ler: Callable[[], dict[str, Any]], reader: Any) -> None:
        self._ler = ler
        self._reader = reader

    def __call__(self) -> dict[str, Any]:
        return self._ler()

    def fds(self) -> list[int] | None:
        from hefesto_dualsense4unix.integrations.window_detect import fds_de

        precisa = getattr(self._reader, "precisa_de_resgate", None)
        if callable(precisa) and precisa():
            return None
        return fds_de(self._reader)

    def drenar(self) -> bool:
        from hefesto_dualsense4unix.integrations.window_detect import drenar_o

        return drenar_o(self._reader)


def _build_diag_window_reader(store: StateStore) -> _LeitorDaJanela:
    """Constrói o window reader e o instrumenta com diagnóstico no store."""
    from hefesto_dualsense4unix.integrations.window_detect import build_window_reader

    reader = build_window_reader()

    def _backend_name() -> str | None:
        name = getattr(reader, "backend_name", None)
        return name if isinstance(name, str) else None

    def _saude_com_prova(backend: str | None) -> bool:
        """`healthy` inicial de um backend recém-escolhido, com PROVA."""
        if backend != "xlib":
            return False
        reader()
        conexao_provada = getattr(reader, "conexao_provada", None)
        return callable(conexao_provada) and conexao_provada() is True

    initial_backend = _backend_name()
    initial_healthy = _saude_com_prova(initial_backend)
    store.set_window_detect_backend(initial_backend, healthy=initial_healthy)
    logger.info(
        "window_detect_diag_seeded",
        backend=initial_backend,
        healthy=initial_healthy,
    )

    _recover_next = [0.0]

    def _read() -> dict[str, Any]:
        recover = getattr(reader, "maybe_recover", None)
        precisa = getattr(reader, "precisa_de_resgate", None)
        cego = precisa() if callable(precisa) else (_backend_name() == "null")
        if callable(recover) and cego:
            import time

            agora = time.monotonic()
            if agora >= _recover_next[0]:
                _recover_next[0] = agora + 15.0
                _ensure_display_env()
                if recover():
                    nome = _backend_name()
                    store.set_window_detect_backend(
                        nome, healthy=_saude_com_prova(nome)
                    )
                    logger.info(
                        "window_detect_backend_recuperado", backend=nome
                    )
        info = reader()
        wm_class = info.get("wm_class")
        store.record_window_detect_read(
            _backend_name(),
            wm_class if isinstance(wm_class, str) else None,
            reason=getattr(reader, "last_reason", None),
        )
        return info

    return _LeitorDaJanela(_read, reader)


def _o_que_o_tique_le_do_servico(daemon: Any, jogo_em_cena: Callable[[], int | None]) -> object:
    """A memória do serviço que o `_tick` e o anunciador leem; mudou, a troca automática acorda."""
    from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import controles_do_daemon
    from hefesto_dualsense4unix.daemon.subsystems.vibracao_do_jogo import _jogador_de

    store = daemon.store
    controles = tuple((c.uniq, _jogador_de(daemon, c.uniq)) for c in controles_do_daemon(daemon))
    return (
        store.active_profile, store.freestyle_ligado, store.native_mode_active,
        store.native_mode_origin, store.manual_profile_lock_active(time.monotonic()),
        jogo_em_cena(), getattr(daemon, "display_authority", None), controles,
    )


def _avisar_a_troca_automatica(daemon: Any, autoswitch: Any) -> None:
    from functools import partial

    from hefesto_dualsense4unix.daemon.caderno_do_tique import avisar_quem_espera

    leitor = autoswitch.jogo_em_cena_reader or (lambda: None)
    daemon._tirar_o_aviso_do_autoswitch = avisar_quem_espera(
        daemon, "autoswitch", autoswitch.acordar,
        partial(_o_que_o_tique_le_do_servico, daemon, leitor))


async def start_autoswitch(daemon: DaemonProtocol) -> None:
    """Inicia o AutoSwitcher; a prova da primeira conexão da janela (o Xlib frio) corre num fio."""
    from hefesto_dualsense4unix.integrations import lista_de_exclusao
    from hefesto_dualsense4unix.profiles.autoswitch import AutoSwitcher
    from hefesto_dualsense4unix.profiles.manager import gerente_do_daemon

    await asyncio.to_thread(_ensure_display_env)
    leitor_da_janela = await asyncio.to_thread(_build_diag_window_reader, daemon.store)
    manager = gerente_do_daemon(daemon, store=daemon.store)
    daemon._autoswitch = AutoSwitcher(
        manager=manager,
        window_reader=_anunciando(
            leitor_da_janela,
            _anunciador_do(getattr(daemon, "bus", None), daemon.store, daemon),
        ),
        store=daemon.store,
        modo_jogo_padrao_applier=getattr(daemon, "aplicar_modo_jogo_padrao", None),
        modo_jogo_padrao_reverter=getattr(daemon, "reverter_modo_jogo_padrao", None),
        exclusao_applier=getattr(daemon, "aplicar_a_exclusao", None),
        exclusao_reverter=getattr(daemon, "reverter_a_exclusao", None),
        exclusao_reader=lista_de_exclusao.contem,
        jogo_em_cena_reader=_o_jogo_em_cena_do_servico(daemon),
        despertar=leitor_da_janela,
    )
    if not daemon._autoswitch.disabled():
        daemon._autoswitch.start()
        _avisar_a_troca_automatica(daemon, daemon._autoswitch)


__all__ = ["AnunciadorDoJogo", "start_autoswitch"]
