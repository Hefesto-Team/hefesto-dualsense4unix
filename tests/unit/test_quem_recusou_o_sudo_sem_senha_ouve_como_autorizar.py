"""Quem instalou sem a regra do sudo ouve como autorizar, e não «rode o install».

QUEM-RECUSOU-O-SUDO-SEM-SENHA-NAO-OUVE-RODE-O-INSTALL-01 (29/11/2026).
D-2911-QUEM-RECUSOU-O-SUDO-SEM-SENHA-OUVE-COMO-AUTORIZAR: o install guarda as opções da linha em
`install-escolhas`; com `--sem-sudo-sem-senha` (ou `--no-udev`, que também pula as regras) ali, o
ajudante do atualizador e a ponte do rádio dizem como autorizar e o que fica de fora, pelo dono
único `repo_files.conselho_de_quem_recusou_o_sudo`. Sem a marca, vale a frase de sempre. Tudo de
mentira: o state é `tmp_path`, o `sudo` e o ajudante são dublês.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from hefesto_dualsense4unix.app.actions import atualizador as at
from hefesto_dualsense4unix.app.actions import pecas_do_atualizador as pa
from hefesto_dualsense4unix.integrations import conexao_zumbi as cz
from hefesto_dualsense4unix.utils import repo_files


@pytest.fixture
def estado(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    pasta = tmp_path / "estado"
    pasta.mkdir()
    monkeypatch.setattr(repo_files.xdg_paths, "state_dir", lambda ensure=False: pasta)
    return pasta


def _o_ajudante_recusa(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    ajudante = tmp_path / "atualizador-raiz"
    ajudante.write_text("", encoding="utf-8")
    monkeypatch.setattr(pa, "AJUDANTE", ajudante)
    monkeypatch.setattr(pa, "_comando", lambda argv, **_k: (1, "sudo: a password is required"))


@pytest.mark.parametrize("flag", ["--sem-sudo-sem-senha", "--no-udev"])
def test_o_atualizador_diz_como_autorizar_a_quem_pulou_a_regra(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, estado: Path, flag: str) -> None:
    """D-2911-QUEM-RECUSOU-O-SUDO-SEM-SENHA-OUVE-COMO-AUTORIZAR:
    MORDIDA: tirar `conselho_de_quem_recusou_o_sudo` da `_resposta_da_raiz` — a frase volta a
    ser «rode o install»."""
    (estado / repo_files.ESCOLHAS_DO_INSTALL).write_text(
        f"--format=native\n--yes {flag}\n", encoding="utf-8")
    _o_ajudante_recusa(monkeypatch, tmp_path)
    frase = pa._pergunta_da_raiz("backport-reinstalavel", "bluez")
    assert flag in frase and "para autorizar" in frase and "até lá" in frase, frase
    assert frase.count("sem a regra") == 0 and frase.count(flag) == 1, frase
    assert not frase.endswith("rode o install"), frase


def test_o_ajudante_ausente_tambem_diz_como_autorizar(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, estado: Path) -> None:
    """MORDIDA: tirar o dono do ramo do ajudante ausente em `_raiz`."""
    (estado / repo_files.ESCOLHAS_DO_INSTALL).write_text(
        "--format=native\n--sem-sudo-sem-senha\n", encoding="utf-8")
    monkeypatch.setattr(pa, "AJUDANTE", tmp_path / "nao-existe")
    with pytest.raises(at.EtapaFalhouError, match=r"--sem-sudo-sem-senha.*para autorizar"):
        pa._raiz("apt-lista")


def _a_ponte_recusada(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[str]:
    ponte = tmp_path / "ponte"
    ponte.write_text("", encoding="utf-8")
    monkeypatch.setattr(cz.shutil, "which", lambda _nome: "/opt/da-maquina/sudo")
    monkeypatch.setattr(cz.PontePrivilegiada, "_sudo_sem_senha", lambda _s, _p: False)
    return cz.PontePrivilegiada(caminho=str(ponte)).impedimentos()


def test_a_ponte_diz_como_autorizar_a_quem_pulou_a_regra(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, estado: Path) -> None:
    """MORDIDA: tirar o dono do `impedimentos_do_pedido` da ponte."""
    (estado / repo_files.ESCOLHAS_DO_INSTALL).write_text(
        "--format=native\n--sem-sudo-sem-senha\n", encoding="utf-8")
    motivos = _a_ponte_recusada(monkeypatch, tmp_path)
    assert len(motivos) == 1
    assert "--sem-sudo-sem-senha" in motivos[0] and "para autorizar" in motivos[0], motivos
    assert "o controle não muda de adaptador sozinho" in motivos[0], motivos


def test_sem_a_marca_as_duas_frases_ficam_como_eram(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, estado: Path) -> None:
    """Sem arquivo, ou com opções que não pulam a regra (install velho), nada muda."""
    _o_ajudante_recusa(monkeypatch, tmp_path)
    for escolhas in (None, "--format=native\n--yes\n"):
        if escolhas is not None:
            (estado / repo_files.ESCOLHAS_DO_INSTALL).write_text(escolhas, encoding="utf-8")
        assert pa._pergunta_da_raiz("backport-reinstalavel", "bluez") == (
            "a regra do sudo não traz a reinstalação: rode o install")
        motivos = _a_ponte_recusada(monkeypatch, tmp_path)
        assert motivos and motivos[0].endswith(repo_files.como_atualizar_esta_instalacao()), motivos
