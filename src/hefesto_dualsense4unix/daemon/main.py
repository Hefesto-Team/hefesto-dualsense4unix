from __future__ import annotations

import contextlib
import ctypes
import os
import re
import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.core.controller import IController
from hefesto_dualsense4unix.daemon.lifecycle import (
    DEFAULT_POLL_HZ,
    Daemon,
    DaemonConfig,
    IpcIndisponivel,
)
from hefesto_dualsense4unix.utils.logging_config import (
    configure_logging,
    get_logger,
    guardar_o_registro_do_servico,
    ligar_a_pilha_da_queda_nativa,
)
from hefesto_dualsense4unix.utils.xdg_paths import fake_mode_enabled


def build_controller() -> IController:
    if fake_mode_enabled():
        from hefesto_dualsense4unix.testing import FakeController

        transport = os.getenv("HEFESTO_DUALSENSE4UNIX_FAKE_TRANSPORT", "usb")
        if transport not in ("usb", "bt"):
            transport = "usb"
        fc = FakeController(transport=transport)  # type: ignore[arg-type]
        return fc

    from hefesto_dualsense4unix.core.backend_pydualsense import PyDualSenseController

    return PyDualSenseController()


def single_instance_name() -> str:
    from hefesto_dualsense4unix.utils.xdg_paths import (
        IPC_SOCKET_DEFAULT_NAME,
        ipc_socket_name,
    )

    sock = ipc_socket_name()
    if sock == IPC_SOCKET_DEFAULT_NAME:
        return "daemon"
    return "daemon-" + sock.removesuffix(".sock")


VEZ_DO_GIL_S = 0.0005


def ajustar_a_vez_do_gil() -> None:
    sys.setswitchinterval(VEZ_DO_GIL_S)


M_ARENA_MAX = -8
ARENAS_DO_SERVICO = 2


def juntar_a_memoria_dos_fios() -> bool:
    with contextlib.suppress(AttributeError, OSError):
        return bool(ctypes.CDLL(None).mallopt(M_ARENA_MAX, ARENAS_DO_SERVICO))
    return False


def o_que_a_foto_ve(daemon: Any) -> dict[str, Any]:
    leituras: dict[str, Callable[[], Any]] = {
        "controles": lambda: _os_controles(daemon),
        "de_fora": lambda: len(daemon.external_registry.snapshot_connected()),
        "modo": lambda: _o_modo(daemon),
        "perfil": lambda: _o_rotulo_do_perfil(daemon.store.active_profile),
        "saida": lambda: _o_tipo_do_padrao("sink"),
        "fonte": lambda: _o_tipo_do_padrao("source"),
        "escolhas": _as_escolhas_de_saida,
        "versao": lambda: sys.modules["hefesto_dualsense4unix"].__version__,
    }
    visto: dict[str, Any] = {}
    for campo, ler in leituras.items():
        with contextlib.suppress(Exception):
            visto[campo] = ler()
    return visto


def _os_controles(daemon: Any) -> list[dict[str, Any]]:
    from hefesto_dualsense4unix.daemon.subsystems.coop import resolve_player_numbers

    descritos = daemon.controller.describe_controllers()
    return [
        {"uniq": c.get("uniq"), "transporte": c.get("transport"), "jogador": jogador,
         "modelo": "edge" if c.get("edge") else "dualsense"}
        for c, jogador in zip(descritos, resolve_player_numbers(daemon, descritos), strict=True)
    ]


def _o_modo(daemon: Any) -> str:
    from hefesto_dualsense4unix.daemon.subsystems import hotkey

    modo = hotkey.modo_vigente(daemon)
    if modo == hotkey.PONTE_MOUSE_TECLADO and daemon.config.gamepad_emulation_enabled:
        return hotkey.mascara_atual(daemon)
    return modo


def _o_rotulo_do_perfil(nome: str | None) -> str:
    from hefesto_dualsense4unix.profiles.loader import NOME_DO_PADRAO, load_profile
    from hefesto_dualsense4unix.profiles.schema import MatchAny

    if not nome or nome == NOME_DO_PADRAO:
        return "padrao" if nome else "nenhum"
    return "geral" if isinstance(load_profile(nome).match, MatchAny) else "jogo"


def _o_tipo_do_no(nome: str) -> str:
    from hefesto_dualsense4unix.daemon.subsystems.ouvinte_do_som import _tipo_da_saida
    from hefesto_dualsense4unix.integrations.porta_do_som import NoDeSom
    from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

    na_maquina = {no.nome: no for no in RETRATO.nos("sinks") or ()}
    de_nome = NoDeSom(0, nome.replace("alsa_input.", "alsa_output.", 1))
    return _tipo_da_saida(na_maquina.get(nome, de_nome))


def _o_tipo_do_padrao(de: str) -> str | None:
    from hefesto_dualsense4unix.integrations import retrato_do_som as retrato

    nome = retrato.RETRATO.padrao(de)
    if nome is None:
        servidor = retrato.campos_do_servidor(retrato.ler_do_servidor(("pactl", "info")) or "")
        nome = servidor.get(f"Default {de.capitalize()}")
    return _o_tipo_do_no(nome) if nome else None


_ESCOLHA = re.compile(r"^default\.configured\.audio\.sink\.(\d+)=(.+)$", re.MULTILINE)


def _as_escolhas_de_saida() -> list[str]:
    estado = Path(os.getenv("XDG_STATE_HOME") or Path.home() / ".local/state")
    gravadas = (estado / "wireplumber/default-nodes").read_text(encoding="utf-8", errors="replace")
    escolhas = sorted((int(n), nome) for n, nome in _ESCOLHA.findall(gravadas))
    return [_o_tipo_do_no(nome) for _n, nome in escolhas]


def run_daemon(poll_hz: int | None = None) -> int:
    from hefesto_dualsense4unix.utils import nome_do_fio

    nome_do_fio.instalar()
    ligar_a_pilha_da_queda_nativa()
    ajustar_a_vez_do_gil()
    juntar_a_memoria_dos_fios()
    from hefesto_dualsense4unix.utils import sd_notify

    sd_notify.guardar_o_soquete()
    configure_logging()
    sd_notify.abrir_a_fase("a_casa")
    logger = get_logger(__name__)

    from hefesto_dualsense4unix.utils import chave

    try:
        motivo = chave.motivo_do_desligamento()
    except chave.PastaIlegivel as exc:
        logger.error("daemon_pasta_ilegivel", pasta=str(exc.pasta), err=str(exc.erro))
        print(exc.recado(), file=sys.stderr)
        return 1
    if motivo is not None:
        logger.warning("daemon_recusado_pela_chave", motivo=motivo)
        print(chave.recado_da_recusa(motivo), file=sys.stderr)
        return 0

    from hefesto_dualsense4unix.utils.migrate_legacy_paths import migrate_legacy_paths

    migrate_legacy_paths()

    from hefesto_dualsense4unix.utils.single_instance import acquire_or_takeover

    instancia = single_instance_name()
    acquire_or_takeover(instancia)
    if instancia == "daemon":
        guardar_o_registro_do_servico()

    controller = build_controller()
    config = montar_a_configuracao(poll_hz)
    daemon = Daemon(controller=controller, config=config)
    if instancia == "daemon":
        from hefesto_dualsense4unix.utils import estimulos

        estimulos.REGISTRO.fotografo = partial(o_que_a_foto_ve, daemon)

    logger.info("daemon_main", fake=fake_mode_enabled())
    from hefesto_dualsense4unix.daemon.laco_do_servico import rodar_no_laco_do_servico
    from hefesto_dualsense4unix.daemon.subsystems.vigia_do_laco import vigiado

    try:
        rodar_no_laco_do_servico(vigiado(daemon.run()))
        return 0
    except IpcIndisponivel as exc:
        print(exc.recado(), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        logger.info("daemon_interrupted")
        return 130


def montar_a_configuracao(poll_hz: int | None = None) -> DaemonConfig:
    from hefesto_dualsense4unix.utils import session
    from hefesto_dualsense4unix.utils.maquina import servidor_dsu_declarado

    servidor_dsu = servidor_dsu_declarado()
    config = DaemonConfig(
        poll_hz=poll_hz or DEFAULT_POLL_HZ,
        keyboard_emulation_enabled=(
            os.getenv("HEFESTO_DUALSENSE4UNIX_KEYBOARD_EMULATION", "1") != "0"
        ),
        metrics_enabled=session.load_metrics_enabled(),
    )
    if session.load_plugins_enabled() and (sobraram := session.plugins_de_antes()):
        get_logger(__name__).warning(
            "plugins_de_antes_nao_carregam", arquivos=sobraram,
            guia="docs/usage/criar-extensao.md")
    config.dsu_enabled = servidor_dsu.ligado
    config.dsu_port = servidor_dsu.porta
    return config


__all__ = [
    "ajustar_a_vez_do_gil",
    "build_controller",
    "juntar_a_memoria_dos_fios",
    "montar_a_configuracao",
    "o_que_a_foto_ve",
    "run_daemon",
    "single_instance_name",
]
