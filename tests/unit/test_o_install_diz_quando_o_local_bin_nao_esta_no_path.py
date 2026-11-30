"""O-INSTALL-DIZ-QUANDO-O-LOCAL-BIN-NAO-ESTA-NO-PATH-01: o comando do fim abre na sessão.

O bloco final do `install.sh` e o recado do `hefesto-chave on` rodam aqui de verdade, num `bash`
com `HOME` em `tmp_path` e `PATH` controlado. MORDIDAS (a rodar em 30/11): trocar o corpo de
`_o_bin_esta_no_path` por `return 0` reprova os casos sem a pasta; trocar o `%/` do alvo e da parte
reprova a variante com barra no fim.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
FONTE = (RAIZ / "install.sh").read_text(encoding="utf-8")
GUI = "hefesto-dualsense4unix-gui"


def _funcoes() -> str:
    inicio = FONTE.index("_o_bin_esta_no_path() {")
    fim = FONTE.index("\n}\n", FONTE.index("_comando_a_digitar() {")) + 3
    return FONTE[inicio:fim]


def _bloco_final() -> str:
    marca = FONTE.index(" Hefesto - DualSense4Unix instalado\\n'\nprintf '─")
    inicio = FONTE.rindex("\nprintf '\\n'\n", 0, marca) + 1
    return FONTE[inicio:FONTE.index("\nAPP_ID_FLATPAK_ANTIGO", inicio)]


def _linha_da_chave() -> str:
    return next(x for x in FONTE.splitlines() if "para religar tudo como estava" in x)


def _rodar(tmp_path: Path, trecho: str, path: str) -> str:
    casa = tmp_path / "casa"
    casa.mkdir(exist_ok=True)
    roteiro = (f'set -euo pipefail\nBIN_DIR="{casa}/.local/bin"\nROOT_DIR="{casa}/clone"\n'
               f"{_funcoes()}\n{trecho}\n")
    feito = subprocess.run(
        ["bash", "-c", roteiro], capture_output=True, text=True, timeout=30, check=False,
        env={"PATH": path.replace("@CASA@", str(casa)), "HOME": str(casa)},
    )
    assert feito.returncode == 0, feito
    return feito.stdout


COM_A_PASTA = ["/usr/bin:@CASA@/.local/bin", "@CASA@/.local/bin:/usr/bin",
               "/usr/bin:@CASA@/.local/bin/:/bin", "/usr/bin:~/.local/bin"]
SEM_A_PASTA = ["/usr/bin:/bin", "/usr/bin:@CASA@/.local/binx", "/usr/bin::/bin",
               "@CASA@/.local:/usr/bin"]


@pytest.mark.parametrize("path", COM_A_PASTA)
def test_com_a_pasta_no_path_o_nome_curto_basta(tmp_path: Path, path: str) -> None:
    saida = _rodar(tmp_path, _bloco_final(), path)
    assert f" Abrir:       {GUI}\n" in saida, saida
    assert ".local/bin" not in saida
    assert "sair e entrar na sessão" not in saida
    assert " Desinstalar: hefesto-desinstalar\n" in saida


@pytest.mark.parametrize("path", SEM_A_PASTA)
def test_sem_a_pasta_no_path_o_fim_mostra_o_caminho_completo_e_o_login(
    tmp_path: Path, path: str
) -> None:
    saida = _rodar(tmp_path, _bloco_final(), path)
    casa = tmp_path / "casa"
    assert f" Abrir:       {casa}/.local/bin/{GUI}\n" in saida, saida
    assert "sair e entrar na sessão" in saida
    assert "Arch" in saida
    assert f" Desinstalar: {casa}/.local/bin/hefesto-desinstalar\n" in saida


@pytest.mark.parametrize("path", ["/usr/bin:@CASA@/.local/bin", "/usr/bin:/bin"])
def test_o_recado_da_chave_segue_a_mesma_regra(tmp_path: Path, path: str) -> None:
    saida = _rodar(tmp_path, _linha_da_chave(), path)
    casa = tmp_path / "casa"
    esperado = "hefesto-chave" if "@CASA@" in path else f"{casa}/.local/bin/hefesto-chave"
    assert saida.strip().endswith(f"{esperado} on"), saida


def test_a_conferencia_nao_depende_de_nome_de_usuario_nem_de_distribuicao() -> None:
    corpo = FONTE[FONTE.index("_o_bin_esta_no_path() {"):FONTE.index("_comando_a_digitar() {")]
    assert "/etc/os-release" not in corpo and "whoami" not in corpo and "$USER" not in corpo
