"""O guarda da Steam só escreve no diário o que mudou.

O ``hefesto-steam-input-guard.service`` acorda a cada escrita da Steam e rodava os passos dizendo
tudo: o «já desligado» de cada jogo, a contagem do censo, o «nada a avisar» e o «reparo:
nada_a_fazer». O diário do guarda virava cem vezes o do serviço em repouso e escondia a linha que
importa. O ``--apply-quiet`` do roteiro e o ``--reparar`` quando a saída é o diário dizem só o que
fizeram, adiaram ou falharam; o relatório de quem roda à mão segue inteiro.

TUDO É DE MENTIRA: ``HOME``, XDG e os processos (``HEFESTO_RAIZ_PROC``) num lar em ``tmp_path``,
``pgrep``/``steam``/``sleep`` dublês; o vdf é sempre o de mentira.

A MORDIDA: com a linha por jogo (``_o_que_se_diz`` devolvendo o detalhe inteiro), o ``nada_a_fazer``
dito, o censo contado ou o ``nada a avisar`` de volta, a segunda rodada passa de uma linha e a
régua reprova.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import steam_launch_options as slo

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "disable_steam_input.sh"
SENTINELA = RAIZ / "src" / "hefesto_dualsense4unix" / "integrations" / "sentinela_do_wrapper.py"
BASH = shutil.which("bash") or "/bin/bash"
JOGOS = ("9906335", "9942223", "9967153")
CONTA = "10"


def _vdf() -> str:
    linhas = ['"UserLocalConfigStore"', "{", '\t"apps"', "\t{"]
    for appid in JOGOS:
        linhas += [f'\t\t"{appid}"', "\t\t{", '\t\t\t"UseSteamControllerConfig"\t\t"0"', "\t\t}"]
    linhas += ["\t}", '\t"SteamController_PSSupport"\t\t"0"', "}", ""]
    return "\n".join(linhas)


def _vdf_canonico() -> str:
    """O ``localconfig.vdf`` do layout real, com os três jogos já com o wrapper."""
    tab = "\t"
    blocos = "".join(
        f'{tab * 5}"{appid}"\n{tab * 5}{{\n{tab * 6}"LaunchOptions"{tab * 2}'
        f'"{slo._vdf_escape(slo.WRAPPER_LAUNCH)}"\n{tab * 5}}}\n'
        for appid in JOGOS
    )
    return (
        '"UserLocalConfigStore"\n{\n'
        f'{tab}"Software"\n{tab}{{\n{tab * 2}"Valve"\n{tab * 2}{{\n'
        f'{tab * 3}"Steam"\n{tab * 3}{{\n{tab * 4}"apps"\n{tab * 4}{{\n{blocos}'
        f"{tab * 4}}}\n{tab * 3}}}\n{tab * 2}}}\n{tab}}}\n}}\n"
    )


@pytest.fixture()
def lar(tmp_path: Path) -> dict[str, Any]:
    casa = tmp_path / "lar"
    vdf = casa / f".steam/steam/userdata/{CONTA}/config/localconfig.vdf"
    vdf.parent.mkdir(parents=True)
    vdf.write_text(_vdf(), encoding="utf-8")
    configs = casa / f".steam/steam/steamapps/common/Steam Controller Configs/{CONTA}/config"
    for appid in JOGOS:
        (configs / appid).mkdir(parents=True)
    (casa / ".config").mkdir()
    (tmp_path / "proc").mkdir()
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    for nome, corpo in (("pgrep", "exit 1"), ("steam", "exit 0"), ("sleep", "exit 0")):
        alvo = stubs / nome
        alvo.write_text(f"#!/bin/sh\n{corpo}\n", encoding="utf-8")
        alvo.chmod(0o755)
    return {"casa": casa, "vdf": vdf, "stubs": stubs, "tmp": tmp_path}


def _ambiente(lar: dict[str, Any], **extra: str) -> dict[str, str]:
    casa = lar["casa"]
    assert casa.resolve() != Path(os.path.expanduser("~")).resolve()
    return {
        "HOME": str(casa),
        "XDG_CONFIG_HOME": str(casa / ".config"),
        "XDG_STATE_HOME": str(casa / ".local" / "state"),
        "XDG_RUNTIME_DIR": str(lar["tmp"] / "run"),
        "PATH": f"{lar['stubs']}:/usr/bin:/bin",
        "LC_ALL": "C.UTF-8",
        "PYTHONPATH": str(RAIZ / "src"),
        "HEFESTO_RAIZ_PROC": str(lar["tmp"] / "proc"),
        **extra,
    }


def _guarda(lar: dict[str, Any], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [BASH, str(SCRIPT), *args], env=_ambiente(lar), capture_output=True, text=True,
        check=False, timeout=60)


def _linhas(proc: subprocess.CompletedProcess[str]) -> list[str]:
    return [linha for linha in (proc.stdout + proc.stderr).splitlines() if linha.strip()]


def test_o_guarda_duas_vezes_sobre_tres_jogos_ja_desligados_escreve_no_maximo_uma_linha(
    lar: dict[str, Any],
) -> None:
    primeira = _guarda(lar, "--apply-quiet")
    segunda = _guarda(lar, "--apply-quiet")
    assert primeira.returncode == 0 and segunda.returncode == 0, _linhas(segunda)
    assert len(_linhas(segunda)) <= 1, _linhas(segunda)
    texto = "\n".join(_linhas(primeira) + _linhas(segunda))
    assert "ja_desligado" not in texto and "nada_a_fazer" not in texto
    assert all(appid not in texto for appid in JOGOS)


def test_o_relatorio_de_quem_roda_a_mao_segue_dizendo_tudo(lar: dict[str, Any]) -> None:
    proc = _guarda(lar, "--status")
    assert proc.returncode == 0, _linhas(proc)
    ponte = RAIZ / "src" / "hefesto_dualsense4unix" / "integrations" / "steam_input_ponte.py"
    mudo = subprocess.run(
        [sys.executable, str(ponte), "--desligar-fora-da-lista"], env=_ambiente(lar),
        capture_output=True, text=True, check=False, timeout=60)
    assert mudo.returncode == 0, mudo.stderr
    assert "resultado=nada_a_fazer" in mudo.stdout
    assert all(f"{appid}: ja_desligado" in mudo.stdout for appid in JOGOS), mudo.stdout


def test_o_que_mudou_continua_dito_no_modo_silencioso(lar: dict[str, Any]) -> None:
    lar["vdf"].write_text(_vdf().replace('"UseSteamControllerConfig"\t\t"0"',
                                         '"UseSteamControllerConfig"\t\t"2"', 1),
                          encoding="utf-8")
    proc = _guarda(lar, "--apply-quiet")
    assert proc.returncode == 0, _linhas(proc)
    assert "[steam-input-fora-da-lista] resultado=desligado" in proc.stdout
    assert "ja_desligado" not in proc.stdout


def test_o_jogo_aberto_que_o_guarda_ve_e_o_do_lar_de_mentira(lar: dict[str, Any]) -> None:
    lar["vdf"].write_text(_vdf().replace('"UseSteamControllerConfig"\t\t"0"',
                                         '"UseSteamControllerConfig"\t\t"2"', 1),
                          encoding="utf-8")
    reaper = lar["tmp"] / "proc" / "4242" / "cmdline"
    reaper.parent.mkdir()
    reaper.write_bytes(b"reaper\0SteamLaunch\0AppId=9906335\0--\0jogo.exe\0")
    proc = _guarda(lar, "--apply-quiet")
    assert proc.returncode == 0, _linhas(proc)
    assert "[steam-input-fora-da-lista] resultado=adiado_jogo_aberto" in proc.stdout


def _reparar(lar: dict[str, Any], *args: str, diario: bool) -> str:
    canonico = lar["tmp"] / "canonico.vdf"
    canonico.write_text(_vdf_canonico(), encoding="utf-8")
    saida: Path = lar["tmp"] / "saida.txt"
    with saida.open("w", encoding="utf-8") as arquivo:
        marca = os.fstat(arquivo.fileno())
        extra = {"JOURNAL_STREAM": f"{marca.st_dev}:{marca.st_ino}"} if diario else {}
        proc = subprocess.run(
            [sys.executable, str(SENTINELA), "--reparar", "--vdf", str(canonico), *args],
            env=_ambiente(lar, **extra), stdout=arquivo, stderr=subprocess.STDOUT,
            check=False, timeout=60)
    assert proc.returncode == 0, saida.read_text(encoding="utf-8")
    return saida.read_text(encoding="utf-8")


def test_o_reparar_do_guarda_nao_diz_o_censo_nem_o_nada_a_fazer(lar: dict[str, Any]) -> None:
    assert _reparar(lar, diario=True).strip() == ""


def test_o_reparar_no_terminal_segue_dizendo_tudo(lar: dict[str, Any]) -> None:
    texto = _reparar(lar, diario=False)
    assert "jogos COM o wrapper: 3" in texto
    assert "nada a avisar" in texto
    assert "reparo: nada_a_fazer" in texto
    assert "vigia do jogo novo:" in texto


def test_a_flag_cala_o_reparar_fora_do_diario(lar: dict[str, Any]) -> None:
    assert _reparar(lar, "--so-o-que-mudou", diario=False).strip() == ""
