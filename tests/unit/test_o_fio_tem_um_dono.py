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
RITMO = BASE + "core/ritmo_do_fio.py"


def _numero(no: ast.AST) -> float | None:
    if isinstance(no, ast.Constant) and isinstance(no.value, int | float):
        return None if isinstance(no.value, bool) else float(no.value)
    return None


def _constante(valor: float):
    return lambda no: _numero(no) == valor


def _razao(numerador: float, denominador: float):
    def casa(no: ast.AST) -> bool:
        return (
            isinstance(no, ast.BinOp)
            and isinstance(no.op, ast.Div)
            and _numero(no.left) == numerador
            and _numero(no.right) == denominador
        )

    return casa


REGRAS = {
    "taxa-da-haptica": (
        frozenset({HAPTICA, BASE + "integrations/dualsense_bt_audio.py"}),
        _constante(48000),
    ),
    "hz-da-ponte": (frozenset({HAPTICA}), _constante(93.75)),
    "teto-da-vibracao": (
        frozenset({RITMO, BASE + "daemon/subsystems/tato_vivo.py"}),
        _razao(1, 60),
    ),
    "teto-do-gatilho-e-da-haptica": (frozenset({RITMO}), _razao(1, 50)),
    "piso-da-volta": (frozenset({RITMO}), lambda no: _constante(0.004)(no) or _razao(1, 250)(no)),
}


def ocorrencias(raiz: Path) -> list[tuple[str, int, str]]:
    achados: list[tuple[str, int, str]] = []
    for arquivo in sorted((raiz / "src").rglob("*.py")):
        relativo = arquivo.relative_to(raiz).as_posix()
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        for no in ast.walk(arvore):
            for regra, (donos, casa) in REGRAS.items():
                if relativo not in donos and casa(no):
                    achados.append((relativo, no.lineno, regra))
    return achados


def _arvore(tmp_path: Path, **arquivos: str) -> Path:
    base = tmp_path / "src" / "hefesto_dualsense4unix"
    base.mkdir(parents=True)
    for nome, texto in arquivos.items():
        (base / f"{nome}.py").write_text(texto, encoding="utf-8")
    return tmp_path


def test_a_regua_acha_o_numero_do_fio_escrito_fora_do_dono(tmp_path: Path) -> None:
    raiz = _arvore(
        tmp_path,
        modulo=(
            "TAXA = 48_000\nHZ = 93.75\nOK = 4800\nA = 1.0 / 60.0\nB = 1.0 / 50.0\n"
            "C = 0.004\nD = 1.0 / 250.0\nE = 1.0 / 30.0\n"
        ),
    )

    assert [(linha, regra) for _, linha, regra in ocorrencias(raiz)] == [
        (1, "taxa-da-haptica"),
        (2, "hz-da-ponte"),
        (4, "teto-da-vibracao"),
        (5, "teto-do-gatilho-e-da-haptica"),
        (6, "piso-da-volta"),
        (7, "piso-da-volta"),
    ]


def test_a_arvore_nao_escreve_os_numeros_do_fio_fora_do_dono() -> None:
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


def test_o_ritmo_do_fio_chega_a_cada_modulo_pelo_dono() -> None:
    from hefesto_dualsense4unix.core import ritmo_do_fio
    from hefesto_dualsense4unix.core.backend_pydualsense import PISO_DE_ESCRITA_DO_CABO_SEC
    from hefesto_dualsense4unix.daemon import lifecycle, servidor_dsu
    from hefesto_dualsense4unix.daemon.subsystems import gatilho_do_jogo, vibracao_do_jogo
    from hefesto_dualsense4unix.integrations import envelope_da_haptica, uhid_gamepad

    assert ritmo_do_fio.TETO_DA_VIBRACAO_S == 1.0 / 60.0
    assert ritmo_do_fio.TETO_DO_GATILHO_E_DA_HAPTICA_S == 1.0 / 50.0
    assert ritmo_do_fio.PISO_DA_VOLTA_S == 0.004
    assert vibracao_do_jogo.INTERVALO_MINIMO_S == ritmo_do_fio.TETO_DA_VIBRACAO_S
    assert gatilho_do_jogo.INTERVALO_MINIMO_S == ritmo_do_fio.TETO_DO_GATILHO_E_DA_HAPTICA_S
    assert envelope_da_haptica.INTERVALO_MINIMO_S == ritmo_do_fio.TETO_DO_GATILHO_E_DA_HAPTICA_S
    assert servidor_dsu.INTERVALO_MINIMO_S == ritmo_do_fio.PISO_DA_VOLTA_S
    assert lifecycle.INTERVALO_MINIMO_DA_VOLTA_S == ritmo_do_fio.PISO_DA_VOLTA_S
    assert PISO_DE_ESCRITA_DO_CABO_SEC == ritmo_do_fio.PISO_DA_VOLTA_S
    assert uhid_gamepad._REPLICA_MIN_INTERVAL_S == ritmo_do_fio.PISO_DA_VOLTA_S


def test_o_piso_de_4_ms_e_o_periodo_do_cabo_de_250_hz() -> None:
    from hefesto_dualsense4unix.core import physical_report_reader, ritmo_do_fio

    assert ritmo_do_fio.PISO_DA_VOLTA_S == 1.0 / physical_report_reader.HZ_DO_CABO


@pytest.mark.parametrize("regra", sorted(REGRAS))
def test_cada_regra_tem_ao_menos_o_dono_que_existe(regra: str) -> None:
    donos, _ = REGRAS[regra]
    for dono in donos:
        assert (RAIZ / dono).is_file(), dono
