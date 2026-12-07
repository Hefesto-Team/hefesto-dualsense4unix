"""O guarda da Steam não sobe Python para ouvir «adiado»: com a Steam viva, os passos nem partem.

Medido em 06/12/2026 (fundo-10): 170 partidas do hefesto-steam-input-guard.service num dia, cada
uma com 2,94 a 3,30 s de CPU, todas adiando porque a Steam estava aberta. Cada passo subia um
Python para descobrir isso sozinho.

MORDIDAS: o passo sem o portão roda o programa com a Steam viva; o portão que pula com a Steam
morta não roda o programa; o passo 3 sem a marca faz a parte da Steam; o critério do
disable_steam_input.sh que se afasta do steam_viva.sh reprova a régua; o pgrep sem `-u` conta a
Steam de outro usuário da máquina.
"""
from __future__ import annotations

import argparse
import os
import re
import shlex
import subprocess
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import opcoes_por_jogo, proton_pin
from hefesto_dualsense4unix.integrations import sentinela_do_wrapper as sentinela

RAIZ = Path(__file__).resolve().parents[2]
UNIDADE = RAIZ / "assets" / "hefesto-steam-input-guard.service"
STEAM_VIVA = RAIZ / "scripts" / "steam_viva.sh"
DISABLE = RAIZ / "scripts" / "disable_steam_input.sh"

PASSOS_QUE_SO_ADIAM = ("__SCRIPT__ --apply-quiet", "__SENTINELA__ --reparar",
                       "__OPCOES_POR_JOGO__ --aplicar")


def _passos() -> list[str]:
    return [linha.removeprefix("ExecStart=") for linha in UNIDADE.read_text().splitlines()
            if linha.startswith("ExecStart=") and "falhas" in linha and "case" in linha]


def _passo(marca: str) -> str:
    (achado,) = [p for p in _passos() if marca in p]
    return achado


@pytest.fixture
def pgrep(tmp_path: Path) -> dict[str, Any]:
    """Um pgrep de mentira na frente do PATH: `viva` diz se a Steam aparece."""
    pasta = tmp_path / "bin"
    pasta.mkdir()
    estado = tmp_path / "steam-viva"
    falso = pasta / "pgrep"
    falso.write_text(f'#!/bin/sh\n[ -e "{estado}" ]\n')
    falso.chmod(0o755)
    return {"path": f"{pasta}:{os.environ['PATH']}", "estado": estado}


def _rodar_o_passo(passo: str, tmp_path: Path, pgrep: dict[str, Any], viva: bool) -> Path:
    """Roda a linha da unidade com o programa trocado por um que grava `rodou` (e a marca)."""
    if viva:
        pgrep["estado"].touch()
    else:
        pgrep["estado"].unlink(missing_ok=True)
    rodou = tmp_path / "rodou"
    rodou.unlink(missing_ok=True)
    programa = tmp_path / "programa.sh"
    programa.write_text(f'#!/bin/sh\necho "${{HEFESTO_STEAM_VIVA:-}}" > "{rodou}"\n')
    programa.chmod(0o755)
    palavras = shlex.split(passo.replace("$$", "$"))
    gate = palavras.index("__STEAM_VIVA__")
    palavras = [*palavras[:gate], str(STEAM_VIVA), palavras[gate + 1], str(programa)]
    execucao = tmp_path / "run"
    execucao.mkdir(exist_ok=True)
    (execucao / "falhas").unlink(missing_ok=True)
    feito = subprocess.run(palavras, env={**os.environ, "PATH": pgrep["path"],
                                          "RUNTIME_DIRECTORY": str(execucao)},
                           capture_output=True, text=True, timeout=30)
    assert feito.returncode == 0, feito.stderr
    assert not (execucao / "falhas").exists(), (execucao / "falhas").read_text()
    return rodou


@pytest.mark.parametrize("marca", PASSOS_QUE_SO_ADIAM)
def test_com_a_steam_viva_o_passo_adia_sem_subir_o_programa(
    marca: str, tmp_path: Path, pgrep: dict[str, Any],
) -> None:
    passo = _passo(marca)
    assert "__STEAM_VIVA__ --senao" in passo
    assert not _rodar_o_passo(passo, tmp_path, pgrep, viva=True).exists()
    assert _rodar_o_passo(passo, tmp_path, pgrep, viva=False).exists()


def test_o_passo_do_pino_roda_sempre_e_leva_a_marca(tmp_path: Path, pgrep: dict[str, Any]) -> None:
    passo = _passo("__PROTON_PIN__ --manter")
    assert "__STEAM_VIVA__ --marcar" in passo
    assert _rodar_o_passo(passo, tmp_path, pgrep, viva=True).read_text().strip() == "1"
    assert _rodar_o_passo(passo, tmp_path, pgrep, viva=False).read_text().strip() == ""


def test_o_manter_com_a_marca_so_faz_os_lancadores(monkeypatch: pytest.MonkeyPatch) -> None:
    feitos: list[str] = []
    monkeypatch.setattr(proton_pin, "_conf_ou_rc", lambda _a: {})
    monkeypatch.setattr(proton_pin, "escreve_no_diario", lambda: True)
    monkeypatch.setattr(proton_pin, "_atualizar_o_proton",
                        lambda *_a, **_k: feitos.append("proton"))
    def steam(*_a: Any, **_k: Any) -> int:
        feitos.append("steam")
        return 0

    monkeypatch.setattr(proton_pin, "_manter_a_steam", steam)
    monkeypatch.setattr(proton_pin, "_manter_os_lancadores",
                        lambda *_a, **_k: feitos.append("lancadores"))
    monkeypatch.setattr(proton_pin, "_apagar_e_dizer", lambda _o: feitos.append("apagar"))
    monkeypatch.setenv("HEFESTO_STEAM_VIVA", "1")
    assert proton_pin._cmd_manter(argparse.Namespace()) == 3
    assert feitos == ["proton", "lancadores"]
    feitos.clear()
    monkeypatch.delenv("HEFESTO_STEAM_VIVA")
    assert proton_pin._cmd_manter(argparse.Namespace()) == 0
    assert feitos == ["proton", "steam", "lancadores", "apagar"]


def test_o_disable_steam_input_le_o_criterio_do_steam_viva() -> None:
    texto = DISABLE.read_text()
    assert 'steam_viva.sh"' in texto and "steam_viva" in texto
    criterio = re.search(r"steam_viva\(\) \{\n(.*?)\n\}", STEAM_VIVA.read_text(), re.S)
    assert criterio is not None
    assert criterio.group(1).strip() in texto, "o recuo do disable_steam_input.sh se afastou"


def test_a_steam_de_outro_usuario_nao_conta(tmp_path: Path) -> None:
    """O pgrep só vê a Steam do dono: a de outro usuário da máquina não adia o guarda deste."""
    pasta = tmp_path / "bin"
    pasta.mkdir()
    dono = tmp_path / "dono"
    falso = pasta / "pgrep"
    falso.write_text(f'#!/bin/sh\n[ "$1" = "-u" ] && [ "$2" = "$(cat "{dono}")" ] && exit 0\n'
                     f'[ "$1" = "-u" ] && exit 1\nexit 0\n')
    falso.chmod(0o755)
    env = {**os.environ, "PATH": f"{pasta}:{os.environ['PATH']}"}
    for uid, viva in ((os.getuid() + 1, False), (os.getuid(), True)):
        dono.write_text(str(uid))
        feito = subprocess.run(["bash", str(STEAM_VIVA)], env=env, timeout=30)
        assert (feito.returncode == 0) is viva, (
            f"a Steam do usuário {uid} {'não ' if viva else ''}contou para o usuário {os.getuid()}")


def test_o_disable_steam_input_adia_com_a_steam_viva(tmp_path: Path, pgrep: dict[str, Any]) -> None:
    """A equivalência do passo 1: o pgrep que diz «viva» faz o programa de verdade adiar."""
    pgrep["estado"].touch()
    casa = tmp_path / "casa"
    vdf = casa / ".local/share/Steam/userdata/1/config/localconfig.vdf"
    vdf.parent.mkdir(parents=True)
    vdf.write_text('"UserLocalConfigStore"\n{\n\t"SteamController_PSSupport"\t\t"2"\n}\n')
    antes = vdf.read_bytes()
    feito = subprocess.run(["bash", str(DISABLE), "--apply-quiet"], capture_output=True, text=True,
                           env={**os.environ, "PATH": pgrep["path"], "HOME": str(casa)},
                           timeout=60)
    assert "resultado=adiado-steam-aberta" in feito.stdout, feito.stdout + feito.stderr
    assert feito.returncode in (0, 3) and vdf.read_bytes() == antes


def test_os_passos_2_e_4_adiam_com_a_steam_viva(monkeypatch: pytest.MonkeyPatch) -> None:
    """A equivalência dos passos 2 e 4: com trabalho a fazer e a Steam viva, os dois adiam."""
    monkeypatch.setattr(sentinela, "steam_running", lambda: True, raising=True)
    monkeypatch.setattr(opcoes_por_jogo, "steam_running", lambda: True)
    monkeypatch.setattr(opcoes_por_jogo, "steam_game_running", lambda: False)
    monkeypatch.setattr(opcoes_por_jogo, "ler", lambda *_a, **_k: {"10": "-novid"})
    assert opcoes_por_jogo.aplicar()["status"] == opcoes_por_jogo.ADIADO_STEAM
    monkeypatch.setattr(sentinela, "jogos_novos_a_receber", lambda *_a, **_k: [])
    monkeypatch.setattr(sentinela, "censo_do_wrapper", lambda *_a, **_k: sentinela.Censo(
        sem_bloco=["10"], steam_aberta=sentinela.steam_running(),  # type: ignore[attr-defined]
        jogo_aberto=False))
    status, _, _ = sentinela.reparar_ou_adiar(vdfs=[])
    assert status == sentinela.REPARO_ADIADO_STEAM
