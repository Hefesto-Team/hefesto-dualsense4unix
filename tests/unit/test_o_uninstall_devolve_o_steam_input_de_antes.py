"""O uninstall devolve o Steam Input de antes do Hefesto, em vez de desligá-lo.

O passo do uninstall rodava `disable_steam_input.sh --apply`, o mesmo gesto do install: quem usava o
Steam Input com o DualSense antes do Hefesto terminava a desinstalação com ele desligado. Agora o
uninstall chama `--restore --de-antes`, que devolve em cada `localconfig.vdf` só as chaves do Steam
Input da cópia MAIS ANTIGA da família do roteiro (a que o primeiro install guardou), pelo dono dos
arquivos de terceiro; o resto do arquivo, que a Steam regravou depois, fica. O vdf de agora fica
numa cópia nova e o `--restore` de hoje o desfaz. As famílias `ponte` e `fora-da-lista`, que o
produto tira no meio do uso, nunca entram na escolha.

O roteiro roda de verdade num lar de mentira (`HOME` desviado, `pgrep`/`steam`/`sleep` dublês); o
uninstall roda no lar de mentira da casa, onde o `bash` é dublê que só anota a chamada.

Prova D-2911-O-UNINSTALL-DEVOLVE-O-STEAM-INPUT-DE-ANTES.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from tests.unit.test_o_guarda_do_steam_input_escreve_o_vdf_pelo_dono import (
    PONTE,
    SCRIPT,
    _copias,
    _roda,
    _vdf,
)
from tests.unit.test_o_uninstall_nao_deixa_rastro import (
    UNINSTALL,
    _casa_de_mentira,
    _desinstalar,
)

@pytest.fixture
def lar(tmp_path: Path) -> dict[str, Any]:
    casa = tmp_path / "lar"
    vdf = casa / ".steam" / "steam" / "userdata" / "1234" / "config" / "localconfig.vdf"
    vdf.parent.mkdir(parents=True)
    vdf.write_text(_vdf(0), encoding="utf-8")
    for pasta in ("estado", "run", "stubs"):
        (tmp_path / pasta).mkdir()
    for nome, corpo in (("pgrep", "exit 1"), ("steam", "exit 0"), ("pkill", "exit 0"),
                        ("sleep", "exit 0")):
        dublo = tmp_path / "stubs" / nome
        dublo.write_text(f"#!/bin/sh\n{corpo}\n", encoding="utf-8")
        dublo.chmod(0o755)
    return {"casa": casa, "vdf": vdf, "stubs": tmp_path / "stubs", "tmp": tmp_path}


LIGADO = '"SteamController_PSSupport"\t\t"2"'
DESLIGADO = '"SteamController_PSSupport"\t\t"0"'


def _dois_installs(lar: dict[str, Any]) -> Path:
    """O primeiro install sobre o vdf do usuário e outro depois de a Steam o regravar ligado."""
    vdf: Path = lar["vdf"]
    for rodada in (0, 1):
        vdf.write_text(_vdf(rodada), encoding="utf-8")
        feito = _roda(lar, "--apply")
        assert feito.returncode == 0, feito.stdout + feito.stderr
        assert DESLIGADO in vdf.read_text(encoding="utf-8")
    return vdf


def test_o_de_antes_devolve_o_vdf_do_primeiro_install(lar: dict[str, Any]) -> None:
    """D-2911-O-UNINSTALL-DEVOLVE-O-STEAM-INPUT-DE-ANTES."""
    vdf: Path = lar["vdf"]
    inicial = vdf.read_bytes()
    for _rodada in (0, 1):
        vdf.write_bytes(inicial)
        assert _roda(lar, "--apply").returncode == 0
        assert DESLIGADO in vdf.read_text(encoding="utf-8")
    feito = _roda(lar, "--restore", "--de-antes")
    assert feito.returncode == 0, feito.stdout + feito.stderr
    assert vdf.read_bytes() == inicial
    assert "devolvido o Steam Input de antes do Hefesto" in feito.stdout


def test_o_de_antes_devolve_as_chaves_da_primeira_copia_e_guarda_o_resto(
    lar: dict[str, Any],
) -> None:
    vdf = _dois_installs(lar)
    assert [c.read_text(encoding="utf-8") for c in _copias(vdf)] == [_vdf(0), _vdf(1)]
    feito = _roda(lar, "--restore", "--de-antes")
    assert feito.returncode == 0, feito.stdout + feito.stderr
    assert vdf.read_text(encoding="utf-8") == _vdf(1)
    assert LIGADO in vdf.read_text(encoding="utf-8")


def test_o_que_a_steam_gravou_depois_do_install_fica(lar: dict[str, Any]) -> None:
    vdf = _dois_installs(lar)
    depois = vdf.read_text(encoding="utf-8").replace(
        '\t\t"Rodada"', '\t\t"LaunchOptions"\t\t"gamemoderun %command%"\n\t\t"Rodada"', 1)
    vdf.write_text(depois, encoding="utf-8")
    feito = _roda(lar, "--restore", "--de-antes")
    assert feito.returncode == 0, feito.stdout + feito.stderr
    texto = vdf.read_text(encoding="utf-8")
    assert '"LaunchOptions"\t\t"gamemoderun %command%"' in texto
    assert '"Rodada"\t\t"1"' in texto
    assert LIGADO in texto and '"SteamController_SwitchSupport"\t\t"2"' in texto


def test_a_copia_inteira_devolvida_reprova(lar: dict[str, Any]) -> None:
    """Mordida: devolver o arquivo inteiro da primeira cópia apaga o que a Steam gravou depois."""
    texto = SCRIPT.read_text(encoding="utf-8")
    pedido = '_chaves_de_antes "$primeira" "$vdf" > "$tmp"'
    assert pedido in texto
    roteiro = lar["tmp"] / "scripts" / SCRIPT.name
    roteiro.parent.mkdir()
    roteiro.write_text(texto.replace(pedido, 'cp -- "$primeira" "$tmp"', 1), encoding="utf-8")
    vdf = _dois_installs(lar)
    _roda(lar, "--restore", "--de-antes", roteiro=roteiro, PONTE_PY=str(PONTE))
    assert vdf.read_text(encoding="utf-8") != _vdf(1)
    assert vdf.read_text(encoding="utf-8") == _vdf(0)


def test_o_restore_de_hoje_segue_pegando_a_copia_mais_nova(lar: dict[str, Any]) -> None:
    vdf = _dois_installs(lar)
    feito = _roda(lar, "--restore")
    assert feito.returncode == 0, feito.stdout + feito.stderr
    assert vdf.read_text(encoding="utf-8") == _vdf(1)


def test_o_vdf_de_agora_fica_numa_copia_e_o_restore_o_desfaz(lar: dict[str, Any]) -> None:
    vdf = _dois_installs(lar)
    de_agora = vdf.read_text(encoding="utf-8")
    _roda(lar, "--restore", "--de-antes")
    assert _copias(vdf)[-1].read_text(encoding="utf-8") == de_agora
    _roda(lar, "--restore")
    assert vdf.read_text(encoding="utf-8") == de_agora


def test_as_familias_da_ponte_e_da_fora_da_lista_nao_entram_na_escolha(
    lar: dict[str, Any],
) -> None:
    vdf = _dois_installs(lar)
    vizinhas = (("steam-input-ponte-5", "da-ponte"), ("steam-input-fora-da-lista-7", "fora"))
    for nome, texto in vizinhas:
        vdf.with_name(f"{vdf.name}.bak.{nome}").write_text(
            _vdf(texto).replace('"2"', '"1"'), encoding="utf-8")
    feito = _roda(lar, "--restore", "--de-antes")
    assert feito.returncode == 0, feito.stdout + feito.stderr
    assert vdf.read_text(encoding="utf-8") == _vdf(1)


def test_sem_copia_de_antes_nada_muda_e_o_roteiro_diz(lar: dict[str, Any]) -> None:
    vdf: Path = lar["vdf"]
    antes = vdf.read_bytes()
    feito = _roda(lar, "--restore", "--de-antes")
    assert feito.returncode == 0, feito.stdout + feito.stderr
    assert vdf.read_bytes() == antes
    assert "sem cópia de antes do Hefesto" in feito.stdout
    assert _copias(vdf) == []


def test_vdf_ja_como_antes_nao_ganha_copia_nova(lar: dict[str, Any]) -> None:
    vdf = _dois_installs(lar)
    _roda(lar, "--restore", "--de-antes")
    copias = len(_copias(vdf))
    feito = _roda(lar, "--restore", "--de-antes")
    assert feito.returncode == 0, feito.stdout + feito.stderr
    assert "já está como antes do Hefesto" in feito.stdout
    assert len(_copias(vdf)) == copias


def test_sem_o_dono_dos_arquivos_o_roteiro_recusa_escrever(lar: dict[str, Any]) -> None:
    vdf = _dois_installs(lar)
    de_agora = vdf.read_bytes()
    instalado = lar["tmp"] / "so-o-roteiro"
    instalado.mkdir()
    roteiro = instalado / SCRIPT.name
    roteiro.write_bytes(SCRIPT.read_bytes())
    feito = _roda(lar, "--restore", "--de-antes", roteiro=roteiro, PYTHONPATH="")
    assert feito.returncode != 0
    assert vdf.read_bytes() == de_agora
    assert "sem o dono dos arquivos de terceiro" in feito.stdout


def _chamadas_ao_roteiro(diario: str) -> list[str]:
    return [linha for linha in diario.splitlines() if "disable_steam_input.sh" in linha]


def _desinstalar_de_mentira(
    tmp_path: Path, flags: str, texto: str | None = None
) -> tuple[subprocess.CompletedProcess[str], str]:
    r, repo = _casa_de_mentira(tmp_path, xdg_fora=False)
    saiu, diario = _desinstalar(
        tmp_path, r, repo, texto if texto is not None else UNINSTALL.read_text(encoding="utf-8"),
        xdg_fora=False, flags=flags)
    assert saiu.returncode == 0, saiu.stdout[-3000:] + saiu.stderr[-3000:]
    return saiu, diario


def test_o_uninstall_pede_o_de_antes_e_nao_desliga(tmp_path: Path) -> None:
    saiu, diario = _desinstalar_de_mentira(tmp_path, "--yes")
    chamadas = _chamadas_ao_roteiro(diario)
    assert len(chamadas) == 1, chamadas
    assert chamadas[0].endswith("--restore --de-antes"), chamadas
    assert "--apply" not in chamadas[0]
    assert "devolvendo o Steam Input como estava antes do Hefesto" in saiu.stdout


def test_o_keep_steam_input_nao_chama_o_roteiro(tmp_path: Path) -> None:
    saiu, diario = _desinstalar_de_mentira(tmp_path, "--yes --keep-steam-input")
    assert _chamadas_ao_roteiro(diario) == []
    assert "Steam Input PSSupport preservado" in saiu.stdout


def test_o_apply_devolvido_ao_uninstall_reprova(tmp_path: Path) -> None:
    """Mordida: o gesto de desligar de volta no uninstall aparece na chamada anotada."""
    texto = UNINSTALL.read_text(encoding="utf-8")
    pedido = '"${DISABLE_STEAM_INPUT_SCRIPT}" --restore --de-antes'
    assert pedido in texto
    _saiu, diario = _desinstalar_de_mentira(
        tmp_path, "--yes", texto.replace(pedido, '"${DISABLE_STEAM_INPUT_SCRIPT}" --apply', 1))
    chamadas = _chamadas_ao_roteiro(diario)
    assert chamadas
    assert chamadas[0].endswith("--apply")
    assert not chamadas[0].endswith("--restore --de-antes")


def _ensina_a_desligar(texto: str) -> bool:
    return "disable_steam_input.sh --apply" in texto


def test_nenhum_recado_do_uninstall_ensina_a_desligar() -> None:
    texto = UNINSTALL.read_text(encoding="utf-8")
    assert not _ensina_a_desligar(texto)
    assert _ensina_a_desligar(texto.replace(
        "disable_steam_input.sh --restore --de-antes)", "disable_steam_input.sh --apply)", 1))
