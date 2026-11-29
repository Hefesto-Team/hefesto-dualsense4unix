"""O Flatpak só fala, no barramento de sessão, com os nomes que o produto chama.

O `--socket=session-bus` dava ao app na caixa o barramento de sessão inteiro (o systemd do usuário
incluído), e a caixa deixava de proteger. Os nomes que o produto chama saem do código, lidos de
cada módulo que abre a sessão: as notificações, o vigia da bandeja, o KWin e os portais; o que fica
fora de propósito tem o motivo no manifesto. O `--device=all` fica, com o motivo no manifesto.

Prova D-2911-O-FLATPAK-FALA-SO-COM-OS-NOMES-QUE-USA.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from hefesto_dualsense4unix.daemon.subsystems import keyboard
from hefesto_dualsense4unix.integrations import desktop_notifications as dn

RAIZ = Path(__file__).resolve().parents[2]
MANIFESTO = RAIZ / "flatpak" / "io.github.hefesto_team.hefesto_dualsense4unix.yml"
PAGINA = RAIZ / "docs" / "usage" / "flatpak.md"
VIGIA_DA_BANDEJA = "org.kde.StatusNotifierWatcher"
SRC = RAIZ / "src" / "hefesto_dualsense4unix"
AJUDANTE_DA_SESSAO = SRC / "integrations" / "barramento_do_sistema.py"
FORA_DE_PROPOSITO = {
    "org.freedesktop.DBus": "o próprio barramento, que o Flatpak sempre responde",
    "org.freedesktop.systemd1": "sem ele a sessão de pé se lê do ambiente do processo",
    "org.freedesktop.impl.portal.PermissionStore": "dele o app daria permissão a si mesmo",
}


def _doc(texto: str | None = None) -> dict[str, Any]:
    doc: dict[str, Any] = yaml.safe_load(texto or MANIFESTO.read_text(encoding="utf-8"))
    return doc


def _finish_args(texto: str | None = None) -> list[str]:
    return [str(a) for a in _doc(texto)["finish-args"]]


def _sem_barramento_inteiro(args: list[str]) -> bool:
    return not any(a.startswith("--socket=session-bus") for a in args)


def test_o_manifesto_nao_pede_o_barramento_de_sessao_inteiro() -> None:
    """D-2911-O-FLATPAK-FALA-SO-COM-OS-NOMES-QUE-USA."""
    assert _sem_barramento_inteiro(_finish_args())


def test_o_manifesto_pede_so_os_nomes_que_o_produto_chama() -> None:
    args = _finish_args()
    assert f"--talk-name={dn._NOTIFICATIONS_BUS}" in args
    assert f"--talk-name={VIGIA_DA_BANDEJA}" in args
    assert "--talk-name=org.freedesktop.portal.*" in args
    nomes = {a.split("=", 1)[1] for a in args if a.startswith("--talk-name=")}
    assert not any(n.startswith("org.freedesktop.systemd1") for n in nomes)
    assert not any(n == "org.freedesktop.Flatpak" for n in nomes)


def _quem_fala_na_sessao() -> list[Path]:
    return [arq for arq in sorted(SRC.rglob("*.py"))
            if 'bus="SESSION"' in (t := arq.read_text(encoding="utf-8"))
            or '"busctl", "--user"' in t] + [AJUDANTE_DA_SESSAO]


def _nomes_chamados(arquivos: list[Path]) -> set[str]:
    nomes: set[str] = set()
    for arq in arquivos:
        texto = arq.read_text(encoding="utf-8")
        constantes = dict(re.findall(r'^(_?[A-Z][A-Z_]*)\s*=\s*"([^"]+)"', texto, re.M))
        for literal, constante in re.findall(r'bus_name=(?:"([^"]+)"|([A-Za-z_]+))', texto):
            nomes.add(literal or constantes[constante])
    nomes.add(keyboard._KWIN_TECLADO[0])
    return nomes


def _cobre(nome: str, falados: set[str]) -> bool:
    return any(nome == f or (f.endswith(".*") and nome.startswith(f[:-1])) for f in falados)


def _faltam(texto: str | None = None) -> set[str]:
    falados = {a.split("=", 1)[1] for a in _finish_args(texto) if a.startswith("--talk-name=")}
    return {n for n in _nomes_chamados(_quem_fala_na_sessao())
            if n not in FORA_DE_PROPOSITO and not _cobre(n, falados)}


def test_todo_nome_que_o_codigo_chama_na_sessao_vai_no_manifesto_ou_fica_fora_com_motivo() -> None:
    assert _faltam() == set()
    chamados = _nomes_chamados(_quem_fala_na_sessao())
    assert set(FORA_DE_PROPOSITO) <= chamados
    texto = MANIFESTO.read_text(encoding="utf-8")
    for nome in set(FORA_DE_PROPOSITO) - {"org.freedesktop.DBus"}:
        assert f"`{nome}`" in texto, nome


def test_o_kwin_tirado_do_manifesto_reprova() -> None:
    """Mordida: sem o KWin, a janela ativa e o teclado na tela do Plasma ficam sem resposta."""
    texto = MANIFESTO.read_text(encoding="utf-8")
    sem = texto.replace("  - --talk-name=org.kde.KWin\n", "", 1)
    assert sem != texto
    assert _faltam(sem) == {"org.kde.KWin"}


def test_o_codigo_so_chama_o_vigia_da_bandeja_que_o_manifesto_declara() -> None:
    codigo = (RAIZ / "src/hefesto_dualsense4unix/integrations/desktop_notifications.py").read_text(
        encoding="utf-8")
    assert VIGIA_DA_BANDEJA in codigo


def test_o_device_all_fica_com_o_motivo_no_manifesto() -> None:
    texto = MANIFESTO.read_text(encoding="utf-8")
    assert "--device=all" in _finish_args(texto)
    assert "não tem permissão mais fina para" in texto


def test_a_pagina_do_flatpak_diz_os_nomes_e_nao_o_barramento_inteiro() -> None:
    texto = PAGINA.read_text(encoding="utf-8")
    assert "--socket=session-bus" not in texto
    assert "--talk-name=org.freedesktop.Notifications" in texto
    assert f"--talk-name={VIGIA_DA_BANDEJA}" in texto
    assert "--talk-name=org.kde.KWin" in texto


def test_o_session_bus_devolvido_ao_manifesto_reprova() -> None:
    """Mordida: o `--socket=session-bus` de volta aparece como barramento inteiro."""
    texto = MANIFESTO.read_text(encoding="utf-8")
    devolvido = texto.replace(
        "  - --talk-name=org.freedesktop.Notifications\n",
        "  - --socket=session-bus\n  - --talk-name=org.freedesktop.Notifications\n", 1)
    assert devolvido != texto
    assert _sem_barramento_inteiro(_finish_args(texto))
    assert not _sem_barramento_inteiro(_finish_args(devolvido))
