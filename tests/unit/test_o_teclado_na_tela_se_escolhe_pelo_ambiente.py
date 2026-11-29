"""O teclado na tela se escolhe pelo ambiente: GNOME e KDE usam o do próprio ambiente.

Decisão proposta, a validar: D-2911-O-TECLADO-NA-TELA-NO-GNOME-E-NO-KDE-E-O-DO-AMBIENTE
(no GNOME e no KDE vale o teclado do próprio ambiente, e o produto não instala outro; a frase de
ausência segue a D-1710-O-TECLADO-NA-TELA-AUSENTE-RESPONDE-NA-LINHA).

O ambiente gráfico de verdade nunca é tocado: o comando que fala com o GNOME e com o KWin é
trocado por um dublê que guarda o estado do teclado e anota cada pedido.
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.core.keyboard_mappings import TOKEN_CLOSE_OSK, TOKEN_TOGGLE_OSK
from hefesto_dualsense4unix.daemon.subsystems import keyboard as subsistema
from hefesto_dualsense4unix.daemon.subsystems.keyboard import _OSKController
from hefesto_dualsense4unix.integrations import desktop_notifications as avisos

RAIZ = Path(__file__).resolve().parents[2]
DONO = RAIZ / "scripts" / "install_osk.sh"
BASH = shutil.which("bash") or "/bin/bash"

CHAVE_GNOME = "org.gnome.desktop.a11y.applications"

AMBIENTES = {
    "gnome-wayland": {"XDG_CURRENT_DESKTOP": "ubuntu:GNOME", "WAYLAND_DISPLAY": "wayland-0"},
    "gnome-x11": {"XDG_CURRENT_DESKTOP": "GNOME", "DISPLAY": ":0", "XDG_SESSION_TYPE": "x11"},
    "kde-wayland": {"XDG_CURRENT_DESKTOP": "KDE", "WAYLAND_DISPLAY": "wayland-0"},
    "kde-x11": {"XDG_CURRENT_DESKTOP": "KDE", "DISPLAY": ":0", "XDG_SESSION_TYPE": "x11"},
    "cosmic": {"XDG_CURRENT_DESKTOP": "COSMIC", "WAYLAND_DISPLAY": "wayland-1"},
    "sway": {"XDG_CURRENT_DESKTOP": "sway", "WAYLAND_DISPLAY": "wayland-1"},
    "x11-puro": {"XDG_CURRENT_DESKTOP": "XFCE", "DISPLAY": ":0", "XDG_SESSION_TYPE": "x11"},
}

TODAS_AS_VARIAVEIS = (
    "XDG_CURRENT_DESKTOP",
    "XDG_SESSION_TYPE",
    "WAYLAND_DISPLAY",
    "DISPLAY",
)


def _ambiente(monkeypatch: pytest.MonkeyPatch, nome: str) -> None:
    for chave in TODAS_AS_VARIAVEIS:
        monkeypatch.delenv(chave, raising=False)
    for chave, valor in AMBIENTES[nome].items():
        monkeypatch.setenv(chave, valor)
    subsistema._OSK_SONDA[0] = (float("-inf"), False)
    subsistema._OSK_SESSAO_DO_GERENTE[0] = (float("-inf"), {})


def _tudo_instalado(monkeypatch: pytest.MonkeyPatch) -> None:
    presentes = {
        "wvkbd-mobintl",
        "onboard",
        "squeekboard",
        "maliit-keyboard",
        "gsettings",
        "busctl",
    }
    monkeypatch.setattr(shutil, "which", lambda n: f"/usr/bin/{n}" if n in presentes else None)


class AmbienteDeMentira:
    """O GNOME e o KWin de mentira: o estado do teclado e o diário dos pedidos."""

    def __init__(self, recusa: bool = False) -> None:
        self.gnome = False
        self.kde_visivel = False
        self.kde_ativo = False
        self.kde_disponivel = True
        self.sessao: dict[str, str] = {}
        self.pedidos: list[list[str]] = []
        self.recusa = recusa

    def __call__(self, argv: list[str]) -> subprocess.CompletedProcess[str]:
        self.pedidos.append(list(argv))
        if self.recusa:
            return subprocess.CompletedProcess(argv, 1, "", "recusado")
        saida = ""
        if argv[:3] == ["systemctl", "--user", "show-environment"]:
            saida = "".join(f"{k}={v}\n" for k, v in self.sessao.items())
        elif argv[0] == "gsettings":
            if argv[1] == "get":
                saida = "true\n" if self.gnome else "false\n"
            elif argv[1] == "set":
                self.gnome = argv[-1] == "true"
        elif argv[0] == "busctl":
            verbo = argv[2]
            if verbo == "get-property":
                valor = self.kde_disponivel if argv[-1] == "available" else self.kde_visivel
                saida = f"b {'true' if valor else 'false'}\n"
            elif verbo == "call" and argv[-1] == "forceActivate":
                self.kde_ativo = self.kde_visivel = True
            elif verbo == "set-property" and argv[-3] == "active":
                self.kde_ativo = argv[-1] == "true"
                self.kde_visivel = self.kde_ativo
        return subprocess.CompletedProcess(argv, 0, saida, "")

    def pedidos_de_escrita(self) -> list[list[str]]:
        return [
            p
            for p in self.pedidos
            if p[:2] == ["gsettings", "set"]
            or p[:3] == ["busctl", "--user", "set-property"]
            or p[:3] == ["busctl", "--user", "call"]
        ]


@pytest.fixture
def ambiente_de_mentira(monkeypatch: pytest.MonkeyPatch) -> AmbienteDeMentira:
    ambiente = AmbienteDeMentira()
    monkeypatch.setattr(subsistema, "_comando_do_ambiente", ambiente)
    _tudo_instalado(monkeypatch)
    monkeypatch.setattr(avisos, "notify", lambda **_k: True)
    return ambiente


@pytest.fixture
def avisos_dados(monkeypatch: pytest.MonkeyPatch) -> dict[str, list[Any]]:
    dados: dict[str, list[Any]] = {"ausente": [], "aberto": []}

    def ausente(candidatos: list[str]) -> bool:
        dados["ausente"].append(list(candidatos))
        return True

    def aberto() -> bool:
        dados["aberto"].append(True)
        return True

    monkeypatch.setattr(avisos, "notify_teclado_na_tela_ausente", ausente)
    monkeypatch.setattr(avisos, "notify_teclado_na_tela_aberto", aberto)
    return dados


@pytest.mark.parametrize(
    ("nome", "esperado"),
    [
        ("gnome-wayland", "gnome-shell"),
        ("gnome-x11", "gnome-shell"),
        ("kde-wayland", "kwin"),
        ("kde-x11", "onboard"),
        ("cosmic", "wvkbd-mobintl"),
        ("sway", "wvkbd-mobintl"),
        ("x11-puro", "onboard"),
    ],
)
def test_a_tabela_escolhe_pelo_ambiente_e_nao_pelo_que_esta_instalado(
    monkeypatch: pytest.MonkeyPatch, nome: str, esperado: str
) -> None:
    """D-2911-O-TECLADO-NA-TELA-NO-GNOME-E-NO-KDE-E-O-DO-AMBIENTE:
    com TODOS os programas instalados, quem decide é o ambiente, nunca o `shutil.which`."""
    _ambiente(monkeypatch, nome)
    _tudo_instalado(monkeypatch)
    assert subsistema._osk_candidatos()[0] == esperado
    assert _OSKController()._resolve() == esperado


def test_gnome_so_pede_o_wvkbd_se_o_ambiente_nao_tiver_caminho(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O GNOME sem a ferramenta dele fica SEM teclado: nunca cai no wvkbd que o Mutter recusa."""
    _ambiente(monkeypatch, "gnome-wayland")
    monkeypatch.setattr(
        shutil,
        "which",
        lambda n: "/usr/bin/wvkbd-mobintl" if n == "wvkbd-mobintl" else None,
    )
    assert _OSKController()._resolve() is None
    assert subsistema.osk_disponivel_no_sistema() is False


def test_o_gnome_abre_e_fecha_pela_chave_de_acessibilidade(
    monkeypatch: pytest.MonkeyPatch,
    ambiente_de_mentira: AmbienteDeMentira,
    avisos_dados: dict[str, list[Any]],
) -> None:
    _ambiente(monkeypatch, "gnome-wayland")
    controle = _OSKController()
    controle._atender(TOKEN_TOGGLE_OSK)
    assert ambiente_de_mentira.gnome is True
    assert [
        "gsettings",
        "set",
        CHAVE_GNOME,
        "screen-keyboard-enabled",
        "true",
    ] in ambiente_de_mentira.pedidos
    assert avisos_dados["aberto"] == [True]
    assert controle.aberto() is True
    controle._atender(TOKEN_TOGGLE_OSK)
    assert ambiente_de_mentira.gnome is False
    assert [
        "gsettings",
        "set",
        CHAVE_GNOME,
        "screen-keyboard-enabled",
        "false",
    ] in ambiente_de_mentira.pedidos
    assert controle.aberto() is False
    assert not any(p[0] == subsistema._OSK_BIN_WAYLAND for p in ambiente_de_mentira.pedidos)


def test_o_kde_abre_e_fecha_o_teclado_do_kwin_pelo_dbus(
    monkeypatch: pytest.MonkeyPatch,
    ambiente_de_mentira: AmbienteDeMentira,
    avisos_dados: dict[str, list[Any]],
) -> None:
    _ambiente(monkeypatch, "kde-wayland")
    controle = _OSKController()
    controle._atender(TOKEN_TOGGLE_OSK)
    escritas = ambiente_de_mentira.pedidos_de_escrita()
    assert any(
        p[-1] == "forceActivate" and "org.kde.KWin" in p and "/VirtualKeyboard" in p
        for p in escritas
    )
    assert ambiente_de_mentira.kde_visivel is True
    assert avisos_dados["aberto"] == [True]
    controle._atender(TOKEN_CLOSE_OSK)
    assert ambiente_de_mentira.kde_visivel is False
    assert any(p[-3:] == ["active", "b", "false"] for p in ambiente_de_mentira.pedidos_de_escrita())


def test_abrir_com_o_teclado_ja_aberto_nao_pede_de_novo(
    monkeypatch: pytest.MonkeyPatch,
    ambiente_de_mentira: AmbienteDeMentira,
    avisos_dados: dict[str, list[Any]],
) -> None:
    _ambiente(monkeypatch, "gnome-wayland")
    ambiente_de_mentira.gnome = True
    _OSKController().open()
    assert ambiente_de_mentira.pedidos_de_escrita() == []
    assert avisos_dados["aberto"] == []


def test_sem_a_ferramenta_do_ambiente_a_frase_de_ausencia_sai_e_nada_roda(
    monkeypatch: pytest.MonkeyPatch,
    ambiente_de_mentira: AmbienteDeMentira,
    avisos_dados: dict[str, list[Any]],
) -> None:
    _ambiente(monkeypatch, "gnome-wayland")
    monkeypatch.setattr(shutil, "which", lambda _n: None)
    _OSKController().open()
    assert ambiente_de_mentira.pedidos == []
    assert avisos_dados["ausente"] == [["gsettings"]]
    assert avisos_dados["aberto"] == []


def test_o_ambiente_que_recusa_vira_a_frase_de_ausencia_e_nao_silencio(
    monkeypatch: pytest.MonkeyPatch, avisos_dados: dict[str, list[Any]]
) -> None:
    _ambiente(monkeypatch, "kde-wayland")
    _tudo_instalado(monkeypatch)
    monkeypatch.setattr(subsistema, "_comando_do_ambiente", AmbienteDeMentira(recusa=True))
    _OSKController().open()
    assert avisos_dados["ausente"] == [["maliit-keyboard"]]
    assert avisos_dados["aberto"] == []


def test_parar_o_daemon_so_fecha_o_que_o_daemon_abriu(
    monkeypatch: pytest.MonkeyPatch,
    ambiente_de_mentira: AmbienteDeMentira,
    avisos_dados: dict[str, list[Any]],
) -> None:
    """A chave de acessibilidade pode ser de quem usa: o restart do serviço não a desliga."""
    _ambiente(monkeypatch, "gnome-wayland")
    ambiente_de_mentira.gnome = True
    _OSKController().close()
    assert ambiente_de_mentira.gnome is True
    assert ambiente_de_mentira.pedidos_de_escrita() == []

    controle = _OSKController()
    ambiente_de_mentira.gnome = False
    controle.open()
    assert ambiente_de_mentira.gnome is True
    controle.close()
    assert ambiente_de_mentira.gnome is False


def test_o_comando_do_ambiente_recusa_sob_a_suite() -> None:
    """Sem o dublê, a suíte nunca chega ao GNOME nem ao KWin de quem a roda."""
    with pytest.raises(OSError):
        subsistema._comando_do_ambiente(
            ["gsettings", "set", CHAVE_GNOME, "screen-keyboard-enabled", "true"]
        )


def _ferramentas_de_mentira(pasta: Path, nomes: tuple[str, ...]) -> Path:
    pasta.mkdir()
    for nome in nomes:
        alvo = pasta / nome
        alvo.write_text(f'#!/bin/sh\necho "{nome} $*" >> "{pasta}/chamadas"\n', encoding="utf-8")
        alvo.chmod(alvo.stat().st_mode | stat.S_IXUSR)
    return pasta


def _roda_o_dono(
    tmp_path: Path,
    ambiente: str,
    ferramentas: tuple[str, ...],
    instalado: str | None = None,
    pelo_desktop: dict[str, str] | None = None,
) -> tuple[dict[str, str], str]:
    falsas = _ferramentas_de_mentira(tmp_path / "bin", ("sudo", "apt-get", *ferramentas))
    sentinela = tmp_path / "teclado.conf"
    env = {k: v for k, v in os.environ.items() if k not in TODAS_AS_VARIAVEIS}
    env.update(
        {
            "PATH": f"{falsas}:/usr/bin:/bin",
            "HEFESTO_OSK_STATE": str(sentinela),
            "HEFESTO_OSK_AMBIENTE": ambiente,
            "HEFESTO_OSK_GERENCIADOR": "apt",
            "HEFESTO_OSK_SESSAO": "wayland",
        }
    )
    if pelo_desktop is not None:
        for chave in ("HEFESTO_OSK_AMBIENTE", "HEFESTO_OSK_SESSAO"):
            env.pop(chave)
        env.update(pelo_desktop)
    if instalado is not None:
        env["HEFESTO_OSK_INSTALADO"] = instalado
    feito = subprocess.run(
        [BASH, str(DONO), "--yes"], capture_output=True, text=True, env=env, timeout=60, check=False
    )
    assert feito.returncode == 0, feito.stderr
    chamadas = (
        (falsas / "chamadas").read_text(encoding="utf-8") if (falsas / "chamadas").exists() else ""
    )
    gravado = dict(
        linha.split("=", 1)
        for linha in sentinela.read_text(encoding="utf-8").splitlines()
        if "=" in linha and not linha.startswith("#")
    )
    return gravado, chamadas


@pytest.mark.parametrize(("ambiente", "ferramenta"), [("gnome", "gsettings"), ("kde", "busctl")])
def test_o_install_nao_instala_nada_no_gnome_nem_no_kde(
    tmp_path: Path, ambiente: str, ferramenta: str
) -> None:
    gravado, chamadas = _roda_o_dono(tmp_path, ambiente, (ferramenta,))
    assert chamadas == "", "o install chamou o gerenciador de pacotes onde o teclado é do ambiente"
    assert gravado["resultado"] == "do-ambiente"
    assert gravado["ambiente"] == ambiente
    assert gravado["binario"] == ferramenta  # (noqa-acento)
    assert gravado["pacote"] == ""


def test_o_install_do_gnome_sem_a_ferramenta_registra_a_falha_e_nao_instala(tmp_path: Path) -> None:
    gravado, chamadas = _roda_o_dono(tmp_path, "gnome", (), instalado="nenhum")
    assert chamadas == ""
    assert gravado["resultado"] == "falhou"
    assert gravado["motivo"] == "sem-ferramenta-do-ambiente"


def test_o_install_fora_do_gnome_e_do_kde_segue_pelo_pacote(tmp_path: Path) -> None:
    gravado, _ = _roda_o_dono(tmp_path, "outro", ())
    assert gravado["pacote"] == "wvkbd"
    assert gravado["ambiente"] == "outro"


@pytest.mark.parametrize(
    ("desktop", "ambiente", "ferramenta"),
    [
        (
            {"XDG_CURRENT_DESKTOP": "ubuntu:GNOME", "WAYLAND_DISPLAY": "wayland-0"},
            "gnome",
            "gsettings",
        ),
        ({"XDG_CURRENT_DESKTOP": "KDE", "WAYLAND_DISPLAY": "wayland-0"}, "kde", "busctl"),
    ],
)
def test_o_install_le_o_ambiente_da_sessao_quando_ninguem_o_forca(
    tmp_path: Path, desktop: dict[str, str], ambiente: str, ferramenta: str
) -> None:
    gravado, chamadas = _roda_o_dono(tmp_path, "", (ferramenta,), pelo_desktop=desktop)
    assert chamadas == ""
    assert gravado["ambiente"] == ambiente
    assert gravado["resultado"] == "do-ambiente"


def test_o_install_em_kde_x11_segue_pelo_pacote_como_o_daemon(tmp_path: Path) -> None:
    desktop = {"XDG_CURRENT_DESKTOP": "KDE", "DISPLAY": ":0", "XDG_SESSION_TYPE": "x11"}
    gravado, _ = _roda_o_dono(tmp_path, "", ("busctl",), instalado="nenhum", pelo_desktop=desktop)
    assert gravado["ambiente"] == "outro"
    assert gravado["pacote"] == "onboard"


@pytest.mark.parametrize("desktop", ["Budgie:GNOME", "GNOME-Flashback:GNOME"])
def test_quem_se_diz_gnome_sem_o_shell_segue_pelo_programa(
    monkeypatch: pytest.MonkeyPatch, desktop: str
) -> None:
    """Budgie e GNOME Flashback declaram GNOME, mas não rodam o gnome-shell que lê a chave."""
    _ambiente(monkeypatch, "sway")
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", desktop)
    _tudo_instalado(monkeypatch)
    assert _OSKController()._resolve() == "wvkbd-mobintl"


@pytest.mark.parametrize("desktop", ["Budgie:GNOME", "GNOME-Flashback:GNOME"])
def test_o_install_de_quem_se_diz_gnome_sem_o_shell_segue_pelo_pacote(
    tmp_path: Path, desktop: str
) -> None:
    pelo_desktop = {"XDG_CURRENT_DESKTOP": desktop, "WAYLAND_DISPLAY": "wayland-0"}
    gravado, _ = _roda_o_dono(
        tmp_path, "", ("gsettings",), instalado="nenhum", pelo_desktop=pelo_desktop
    )
    assert gravado["ambiente"] == "outro"
    assert gravado["pacote"] == "wvkbd"


@pytest.mark.parametrize(
    ("exportado", "esperado"),
    [
        ({"XDG_CURRENT_DESKTOP": "ubuntu:GNOME", "WAYLAND_DISPLAY": "wayland-0"}, "gnome-shell"),
        ({"XDG_CURRENT_DESKTOP": "KDE", "WAYLAND_DISPLAY": "wayland-0"}, "kwin"),
    ],
)
def test_o_daemon_que_subiu_antes_da_sessao_le_o_ambiente_exportado_depois(
    monkeypatch: pytest.MonkeyPatch,
    ambiente_de_mentira: AmbienteDeMentira,
    exportado: dict[str, str],
    esperado: str,
) -> None:
    """O serviço nasce em `default.target` sem `XDG_CURRENT_DESKTOP`: a sessão o exporta depois."""
    for chave in TODAS_AS_VARIAVEIS:
        monkeypatch.delenv(chave, raising=False)
    subsistema._OSK_SESSAO_DO_GERENTE[0] = (float("-inf"), {})
    ambiente_de_mentira.sessao = dict(exportado)
    assert _OSKController()._resolve() == esperado


def test_o_kwin_sem_metodo_de_entrada_vira_a_frase_de_ausencia(
    monkeypatch: pytest.MonkeyPatch,
    ambiente_de_mentira: AmbienteDeMentira,
    avisos_dados: dict[str, list[Any]],
) -> None:
    """Sem teclado virtual escolhido no KWin, o `forceActivate` não mostraria nada."""
    _ambiente(monkeypatch, "kde-wayland")
    ambiente_de_mentira.kde_disponivel = False
    _OSKController().open()
    assert not any(p[-1] == "forceActivate" for p in ambiente_de_mentira.pedidos)
    assert avisos_dados["ausente"] == [["maliit-keyboard"]]
    assert avisos_dados["aberto"] == []


DOCTOR = RAIZ / "scripts" / "doctor.sh"


def _roda_o_doctor(tmp_path: Path, desktop: str, ferramentas: tuple[str, ...]) -> str:
    lar = tmp_path / "lar"
    estado = lar / ".local" / "state" / "hefesto-dualsense4unix"
    estado.mkdir(parents=True)
    (estado / "teclado-na-tela.conf").write_text(
        "resultado=do-ambiente\npacote=\n", encoding="utf-8"
    )
    pasta = tmp_path / "bin"
    pasta.mkdir()
    for nome in ("sed", "head"):
        alvo = shutil.which(nome)
        if alvo:
            (pasta / nome).symlink_to(alvo)
    for nome in ferramentas:
        falso = pasta / nome
        falso.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        falso.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if k not in TODAS_AS_VARIAVEIS}
    env.update(
        {
            "HOME": str(lar),
            "PATH": str(pasta),
            "XDG_CURRENT_DESKTOP": desktop,
            "WAYLAND_DISPLAY": "wayland-0",
        }
    )
    feito = subprocess.run(
        [BASH, "-c", f"source '{DOCTOR}'; check_teclado_na_tela"],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
        check=False,
    )
    return feito.stdout


@pytest.mark.parametrize(
    ("desktop", "ferramentas"),
    [("ubuntu:GNOME", ("gsettings",)), ("KDE", ("busctl", "maliit-keyboard"))],
)
def test_o_doctor_aceita_o_teclado_do_ambiente_que_o_install_registrou(
    tmp_path: Path, desktop: str, ferramentas: tuple[str, ...]
) -> None:
    """O install grava `resultado=do-ambiente` e não instala nada: o doctor não acusa falta."""
    saida = _roda_o_doctor(tmp_path, desktop, ferramentas)
    assert "[ OK ]" in saida, saida
    assert "AUSENTE" not in saida and "nunca passou" not in saida


def test_o_doctor_do_gnome_sem_a_ferramenta_diz_qual_falta(tmp_path: Path) -> None:
    saida = _roda_o_doctor(tmp_path, "GNOME", ())
    assert "gsettings" in saida and "[ OK ]" not in saida, saida
