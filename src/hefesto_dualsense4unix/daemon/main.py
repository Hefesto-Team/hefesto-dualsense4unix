from __future__ import annotations

import contextlib
import ctypes
import os
import sys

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
    "run_daemon",
    "single_instance_name",
]
