from __future__ import annotations

import os
import sys
from collections.abc import Sequence

from hefesto_dualsense4unix.utils import sd_notify


def _e_a_partida_do_servico(argv: Sequence[str]) -> bool:
    return [a for a in argv[1:] if not a.startswith("-")][:2] == ["daemon", "start"]


if _e_a_partida_do_servico(sys.argv):
    sd_notify.guardar_as_variaveis()
    sd_notify.abrir_a_fase("imports")

import typer  # noqa: E402

_NIVEL_DO_TERMINAL = "WARNING"
_VARIAVEL_DO_NIVEL = "HEFESTO_DUALSENSE4UNIX_LOG_LEVEL"


def _nivel_do_diario_do_terminal(argv: Sequence[str]) -> str | None:
    if _e_a_partida_do_servico(argv):
        return None
    return os.getenv(_VARIAVEL_DO_NIVEL) or _NIVEL_DO_TERMINAL


def _e_a_entrada_do_terminal(argv: Sequence[str]) -> bool:
    return __name__ == "__main__" or os.path.basename(argv[0] if argv else "") in (
        "hefesto-dualsense4unix",
    )


def _configurar_o_diario_do_terminal(argv: Sequence[str]) -> None:
    nivel = _nivel_do_diario_do_terminal(argv)
    if nivel is None or not _e_a_entrada_do_terminal(argv):
        return
    from hefesto_dualsense4unix.utils.logging_config import configure_logging

    configure_logging(level=nivel)


_configurar_o_diario_do_terminal(sys.argv)

app = typer.Typer(
    name="hefesto-dualsense4unix",
    help="Gerenciador para controles DualSense no Linux.",
    add_completion=True,
    no_args_is_help=True,
)


def _version_callback(value: bool) -> None:
    if value:
        from hefesto_dualsense4unix import __version__
        typer.echo(__version__)
        raise typer.Exit()


@app.callback()
def main_callback(
    _version: bool = typer.Option(
        False,
        "--version",
        callback=_version_callback,
        is_eager=True,
        help="Mostra a versão e sai.",
    ),
) -> None:
    """Callback global para flags root (`--version`)."""

daemon_app = typer.Typer(
    name="daemon",
    help="Controle do daemon de background.",
    no_args_is_help=True,
)
app.add_typer(daemon_app, name="daemon")

from hefesto_dualsense4unix.cli.cmd_controller import app as controller_app  # noqa: E402
from hefesto_dualsense4unix.cli.cmd_coop import app as coop_app  # noqa: E402
from hefesto_dualsense4unix.cli.cmd_freestyle import app as freestyle_app  # noqa: E402
from hefesto_dualsense4unix.cli.cmd_gamepad import app as gamepad_app  # noqa: E402
from hefesto_dualsense4unix.cli.cmd_metrics import app as metrics_app  # noqa: E402
from hefesto_dualsense4unix.cli.cmd_mod import app as mod_app  # noqa: E402
from hefesto_dualsense4unix.cli.cmd_mouse import app as mouse_app  # noqa: E402
from hefesto_dualsense4unix.cli.cmd_native import app as native_app  # noqa: E402
from hefesto_dualsense4unix.cli.cmd_profile import app as profile_app  # noqa: E402
from hefesto_dualsense4unix.cli.cmd_rumble import app as rumble_app  # noqa: E402
from hefesto_dualsense4unix.cli.cmd_test import app as test_app  # noqa: E402
from hefesto_dualsense4unix.cli.cmd_tripode import app as tripode_app  # noqa: E402

app.add_typer(profile_app, name="profile")
app.add_typer(test_app, name="test")
app.add_typer(mouse_app, name="mouse")
app.add_typer(native_app, name="native")
app.add_typer(gamepad_app, name="gamepad")
app.add_typer(coop_app, name="coop")
app.add_typer(controller_app, name="controller")
app.add_typer(mod_app, name="mod")
app.add_typer(metrics_app, name="metrics")
app.add_typer(freestyle_app, name="freestyle")
app.add_typer(rumble_app, name="rumble")
app.add_typer(tripode_app, name="tripode")


@app.command()
def status(
    como_json: bool = typer.Option(False, "--json", help="Saída como JSON (scripts)."),
) -> None:
    """Mostra o perfil em vigor e uma linha por controle conectado."""
    from hefesto_dualsense4unix.cli.cmd_status import status_cmd

    status_cmd(como_json=como_json)


@app.command()
def doctor(
    fix: bool = typer.Option(False, "--fix", help="Aplica correções seguras (udev + WirePlumber)."),
    quiet: bool = typer.Option(False, "--quiet", help="Só mostra FAIL/WARN."),
    fix_safe: bool = typer.Option(
        False,
        "--fix-safe",
        help="Anti-storm SEGURO (sem sudo): Steam Input OFF + WirePlumber + cura de raiz.",
    ),
    perfis: bool = typer.Option(
        False,
        "--perfis",
        help="SÓ a coerência dos perfis entre si (rápido, sem daemon). Sai 1 se houver erro.",
    ),
    como_json: bool = typer.Option(
        False, "--json", help="Os blocos em Python como lista JSON (sem o doctor.sh)."
    ),
    para_colar: bool = typer.Option(
        False,
        "--para-colar",
        help="A saída para um relato público: sem endereço de controle, sem o nome da conta.",
    ),
) -> None:
    """Diagnóstico de saúde: daemon, udev, applet, áudio, anti-storm + checks via IPC."""
    from hefesto_dualsense4unix.cli.cmd_doctor import doctor_cmd

    doctor_cmd(
        fix=fix,
        quiet=quiet,
        fix_safe=fix_safe,
        perfis=perfis,
        como_json=como_json,
        para_colar=para_colar,
    )


@app.command()
def battery(
    como_json: bool = typer.Option(False, "--json", help="Saída como JSON (scripts)."),
) -> None:
    """Percentual de bateria de cada controle conectado."""
    from hefesto_dualsense4unix.cli.cmd_status import battery_cmd

    battery_cmd(como_json=como_json)


@app.command()
def led(
    color: str = typer.Option(..., help="Hex (#RRGGBB) ou CSV R,G,B."),
    brightness: int | None = typer.Option(
        None, "--brightness", min=0, max=100,
        help="Luminosidade, de 0 a 100%.",
    ),
) -> None:
    """Define a cor (e, opcionalmente, luminosidade) da lightbar."""
    from hefesto_dualsense4unix.cli.cmd_test import cmd_led

    cmd_led(color=color, brightness=brightness)


@app.command("lightbar-reset")
def lightbar_reset(
    uniq: str | None = typer.Option(
        None, "--uniq", help="Só neste controle (o MAC/uniq). Sem isto, todos."
    ),
) -> None:
    """Devolve ao host o claim da lightbar (Reset LED state, 0x08).
    """
    from hefesto_dualsense4unix.cli.cmd_lightbar_reset import cmd_lightbar_reset

    cmd_lightbar_reset(uniq=uniq)


@app.command("player-leds")
def player_leds(
    acao: str = typer.Argument(
        ..., help="'off' suprime a escrita do LED de jogador; 'on' devolve."
    ),
) -> None:
    """Liga/desliga a escrita do LED de JOGADOR — instrumento de eliminação."""
    from hefesto_dualsense4unix.cli.cmd_lightbar_reset import cmd_player_leds

    cmd_player_leds(acao=acao)


@app.command()
def tui() -> None:
    """Abre a TUI Textual do Hefesto - DualSense4Unix."""
    from hefesto_dualsense4unix.tui.app import run_tui

    run_tui()


@app.command()
def tray() -> None:
    """Abre o ícone do Hefesto na bandeja do sistema — o menu do produto."""
    from hefesto_dualsense4unix.cli.cmd_tray import tray_cmd

    tray_cmd()


@app.command()
def mic(
    action: str = typer.Argument(
        "status",
        help=(
            "on | off | status | promote | demote | mute | unmute | release | "
            "bt | bt-status | canal on|off | volume <0-100> — mic embutido do DualSense."
        ),
    ),
    valor: str | None = typer.Argument(
        None, help="`on`/`off` para `canal`; a porcentagem 0-100 para `volume`."
    ),
    uniq: str = typer.Option(
        "",
        "--uniq",
        help="MAC normalizado do controle nas ações mute/unmute/release/canal/volume.",
    ),
) -> None:
    """Liga/desliga o microfone embutido do DualSense.
    """
    from hefesto_dualsense4unix.cli.cmd_mic import mic_cmd

    mic_cmd(action, uniq=uniq or None, valor=valor)


@app.command()
def speaker(
    action: str = typer.Argument(
        "status",
        help=(
            "status | volume <0-100> | mute | unmute | release — alto-falante "
            "e fone do DualSense."
        ),
    ),
    value: int = typer.Argument(
        None, help="Porcentagem 0-100, só para `volume`."
    ),
    uniq: str = typer.Option(
        "", "--uniq", help="MAC normalizado do controle (omitido = o primário)."
    ),
) -> None:
    """Volume, mudo e DEVOLUÇÃO da posse do alto-falante do controle (SOM-02)."""
    from hefesto_dualsense4unix.cli.cmd_speaker import speaker_cmd

    speaker_cmd(action, value=value, uniq=uniq or None)


@app.command("esquecer-controles")
def esquecer_controles(
    restaurar: bool = typer.Option(
        False, "--restaurar",
        help="Devolve o que foi guardado (a mais nova ainda não devolvida, se não disser qual).",
    ),
    pasta: str | None = typer.Argument(
        None, help="Com --restaurar: o nome (ou o caminho) da pasta guardada."
    ),
    seco: bool = typer.Option(False, "--seco", help="Mostra o que faria, sem mexer em nada."),
) -> None:
    """Faz o produto esquecer os controles, como numa máquina nova — e os devolve.
    """
    from hefesto_dualsense4unix.cli.cmd_esquecer import esquecer_cmd

    esquecer_cmd(restaurar=restaurar, pasta=pasta, seco=seco)


@app.command("limpar")
def limpar(
    seco: bool = typer.Option(False, "--seco", help="Mostra o que sairia, sem apagar nada."),
) -> None:
    """Mostra e apaga o que o produto baixou e não usa mais."""
    from hefesto_dualsense4unix.cli.cmd_limpar import limpar_cmd

    limpar_cmd(seco=seco)


@app.command()
def version() -> None:
    """Mostra a versão instalada."""
    from hefesto_dualsense4unix import __version__
    typer.echo(__version__)


@daemon_app.command("start")
def daemon_start(
    poll_hz: int | None = typer.Option(None, "--poll-hz", help="Frequência de poll HID em Hz."),
    foreground: bool = typer.Option(
        True, "--foreground/--no-foreground", help="Rodar em primeiro plano."
    ),
    headless: bool = typer.Option(
        False, "--headless", help="Desliga auto-switch X11 (set HEFESTO_DUALSENSE4UNIX_NO_WINDOW_DETECT=1)."  # noqa: E501
    ),
    reconnect: bool | None = typer.Option(
        None, "--reconnect/--no-reconnect", hidden=True
    ),
) -> None:
    """Inicia o daemon no processo atual."""
    if reconnect is not None:
        typer.echo(
            "aviso: --reconnect/--no-reconnect saiu e foi ignorada; "
            "o daemon sempre reconecta o controle que cai.",
            err=True,
        )
    if headless:
        os.environ["HEFESTO_DUALSENSE4UNIX_NO_WINDOW_DETECT"] = "1"

    from hefesto_dualsense4unix.daemon.main import run_daemon

    exit_code = run_daemon(poll_hz=poll_hz)
    raise typer.Exit(code=exit_code)


@daemon_app.command("install-service")
def daemon_install_service(
    enable: bool = typer.Option(
        False,
        "--enable",
        help="Habilitar auto-start no boot (WantedBy=default.target).",
    ),
) -> None:
    """Copia a unit systemd --user `hefesto-dualsense4unix.service`."""
    from hefesto_dualsense4unix.daemon.service_install import (
        ServiceInstaller,
        UnitNaoInstalavelError,
    )

    installer = ServiceInstaller()
    try:
        dst = installer.install(enable=enable)
    except UnitNaoInstalavelError as exc:
        typer.echo(f"unit não instalada: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(f"unit instalada: {dst}")
    if enable:
        typer.echo("auto-start habilitado (systemctl --user enable hefesto-dualsense4unix.service)")
    else:
        typer.echo(
            "auto-start NÃO habilitado — use "
            "'systemctl --user enable hefesto-dualsense4unix.service' se desejar"
        )


@daemon_app.command("uninstall-service")
def daemon_uninstall_service() -> None:
    """Remove a unidade `hefesto-dualsense4unix.service` de ~/.config/systemd/user/."""
    from hefesto_dualsense4unix.daemon.service_install import ServiceInstaller

    installer = ServiceInstaller()
    removed = installer.uninstall()
    if not removed:
        typer.echo("nenhuma unit instalada.")
        return
    for p in removed:
        typer.echo(f"removido: {p}")


@daemon_app.command("stop")
def daemon_stop() -> None:
    """Para o daemon gerenciado pelo systemd --user."""
    from hefesto_dualsense4unix.daemon.service_install import ServiceInstaller

    ServiceInstaller(quem="linha-de-comando", motivo="daemon stop").stop()


@daemon_app.command("restart")
def daemon_restart() -> None:
    """Reinicia o daemon gerenciado pelo systemd --user."""
    from hefesto_dualsense4unix.daemon.service_install import ServiceInstaller

    ServiceInstaller(quem="linha-de-comando", motivo="daemon restart").restart()


@daemon_app.command("status")
def daemon_status() -> None:
    """Mostra status do daemon via systemctl."""
    from hefesto_dualsense4unix.daemon.service_install import ServiceInstaller

    text = ServiceInstaller().status_text()
    typer.echo(text)


def _toggle_pause(method: str, label: str) -> None:
    from hefesto_dualsense4unix.cli.chamada_ao_servico import chamar

    chamar(method)
    typer.echo(f"daemon {label}")


@daemon_app.command("pause")
def daemon_pause() -> None:
    """Pausa o despacho de input — o daemon segue vivo, mas para de afetar o sistema."""
    _toggle_pause("daemon.pause", "pausado")


@daemon_app.command("resume")
def daemon_resume() -> None:
    """Retoma o despacho de input previamente pausado."""
    _toggle_pause("daemon.resume", "retomado")


@daemon_app.command("disable")
def daemon_disable() -> None:
    """Desliga: para o daemon e desabilita o auto-start (mantém instalado)."""
    from hefesto_dualsense4unix.daemon.service_install import ServiceInstaller

    ServiceInstaller(quem="linha-de-comando", motivo="daemon disable").disable()
    typer.echo(
        "daemon parado e auto-start desabilitado — religue com "
        "'hefesto-dualsense4unix daemon enable'"
    )


@daemon_app.command("enable")
def daemon_enable() -> None:
    """Habilita o auto-start no boot e inicia o daemon."""
    from hefesto_dualsense4unix.daemon.service_install import ServiceInstaller

    ServiceInstaller(quem="linha-de-comando", motivo="daemon enable").enable()
    typer.echo("auto-start habilitado e daemon iniciado")


@app.command(
    "basico",
    context_settings={
        "allow_extra_args": True,
        "ignore_unknown_options": True,
        "help_option_names": [],
    },
)
def basico(ctx: typer.Context) -> None:
    """O protocolo do básico, medido: retrato, sessão, eixos, entrada, saídas, som."""
    from hefesto_dualsense4unix.cli.cmd_basico import basico_cmd

    raise typer.Exit(basico_cmd(list(ctx.args)))


def main() -> None:
    from hefesto_dualsense4unix.integrations.ambiente_do_jogo import ver_todo_o_som
    from hefesto_dualsense4unix.utils.i18n import init_locale

    init_locale()
    ver_todo_o_som(os.environ)
    app()


if __name__ == "__main__":
    main()
