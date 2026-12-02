"""O quadro e a taxa da háptica, o ritmo do fio e os jogadores da mesa têm um dono só (01/12/2026).

A régua lê a árvore (`src/`) por sintaxe e reprova a constante escrita à mão fora do dono; a
mordida roda sobre uma árvore de mentira em `tmp_path`. Nenhum aparelho, nenhum daemon.
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
BASE = "src/hefesto_dualsense4unix/"

HAPTICA = BASE + "integrations/haptica_bt.py"

REGRAS: dict[str, tuple[frozenset[str], object]] = {
    "taxa-da-haptica": (frozenset({HAPTICA, BASE + "integrations/dualsense_bt_audio.py"}), 48000),
    "hz-da-ponte": (frozenset({HAPTICA}), 93.75),
}


def ocorrencias(raiz: Path) -> list[tuple[str, int, str]]:
    achados: list[tuple[str, int, str]] = []
    for arquivo in sorted((raiz / "src").rglob("*.py")):
        relativo = arquivo.relative_to(raiz).as_posix()
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        for no in ast.walk(arvore):
            if not isinstance(no, ast.Constant) or isinstance(no.value, bool):
                continue
            for regra, (donos, valor) in REGRAS.items():
                escrita = isinstance(no.value, int | float) and no.value == valor
                if relativo not in donos and escrita:
                    achados.append((relativo, no.lineno, regra))
    return achados


def _arvore(tmp_path: Path, **arquivos: str) -> Path:
    base = tmp_path / "src" / "hefesto_dualsense4unix"
    base.mkdir(parents=True)
    for nome, texto in arquivos.items():
        (base / f"{nome}.py").write_text(texto, encoding="utf-8")
    return tmp_path


def test_a_regua_acha_a_taxa_e_o_hz_da_ponte_escritos_fora_do_dono(tmp_path: Path) -> None:
    raiz = _arvore(tmp_path, modulo="TAXA = 48_000\nHZ = 93.75\nOK = 4800\n")

    assert ocorrencias(raiz) == [
        ("src/hefesto_dualsense4unix/modulo.py", 1, "taxa-da-haptica"),
        ("src/hefesto_dualsense4unix/modulo.py", 2, "hz-da-ponte"),
    ]


def test_a_arvore_nao_escreve_a_taxa_nem_o_hz_da_ponte_fora_do_dono() -> None:
    assert ocorrencias(RAIZ) == []


def test_o_hz_da_ponte_deriva_do_quadro_e_da_taxa_do_dono() -> None:
    from hefesto_dualsense4unix.integrations import haptica_bt, radio_da_mesa

    assert haptica_bt.HZ_DA_PONTE == haptica_bt.TAXA_DE_ENTRADA / haptica_bt.QUADROS_POR_BLOCO
    assert radio_da_mesa.HZ_DA_PONTE is haptica_bt.HZ_DA_PONTE
    assert haptica_bt.HZ_DA_PONTE == 93.75


def test_o_quadro_e_a_taxa_chegam_ao_alto_falante_e_ao_tato_vivo_pelo_dono() -> None:
    from hefesto_dualsense4unix.daemon.subsystems import tato_vivo
    from hefesto_dualsense4unix.integrations import (
        alto_falante_bt,
        endpoint_de_haptica,
        haptica_bt,
        transiente_do_jogo,
    )
    from hefesto_dualsense4unix.profiles import formas_de_haptica

    taxa = haptica_bt.TAXA_DE_ENTRADA
    assert alto_falante_bt.QUADROS_POR_BLOCO_HAPTICO == haptica_bt.QUADROS_POR_BLOCO
    assert haptica_bt.QUADROS_POR_BLOCO / taxa == alto_falante_bt.INTERVALO_DE_ENVIO_035
    assert taxa == alto_falante_bt.TAXA_DA_CAIXA_NO_CABO
    assert taxa == transiente_do_jogo.TAXA
    assert taxa == endpoint_de_haptica.TAXA_DO_ENDPOINT
    assert taxa == tato_vivo.TAXA_DE_FORA
    assert taxa == formas_de_haptica.TAXA


@pytest.mark.parametrize("regra", sorted(REGRAS))
def test_cada_regra_tem_ao_menos_o_dono_que_existe(regra: str) -> None:
    donos, _ = REGRAS[regra]
    for dono in donos:
        assert (RAIZ / dono).is_file(), dono
