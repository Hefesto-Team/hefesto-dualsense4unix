"""A régua dos números dos reports morde (01/12/2026).

Só a mordida mora aqui: árvore de mentira em `tmp_path`, com a catraca
`scripts/check_numeros_dos_reports.py`. As asserções sobre a árvore de verdade moram em
`test_os_numeros_da_sony_na_arvore.py`, que o portão `numeros-da-sony-na-arvore` roda quando
`src/` muda.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "check_numeros_dos_reports.py"


def _carregar() -> Any:
    spec = importlib.util.spec_from_file_location("check_numeros_dos_reports", SCRIPT)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


catraca = _carregar()


def _arvore(tmp_path: Path, **arquivos: str) -> Path:
    base = tmp_path / "src" / "hefesto_dualsense4unix"
    base.mkdir(parents=True)
    for nome, texto in arquivos.items():
        (base / f"{nome}.py").write_text(texto, encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize(
    "linha",
    [
        "INPUT_REPORT_BT = 0x31",
        "INPUT_REPORT_BT_SIZE = 78",
        "AUDIO_OUTPUT_REPORT_LEN = 142",
        "_CALIBRATION_FEATURE_ID = 0x05",
        "_FIRMWARE_FEATURE_SIZE: int = 64",
        "_INPUT_PAYLOAD_SIZE = 63",
        "_STATUS_OFFSET = 52",
        "_STATUS1_OFFSET = 53",
        "_BUTTONS2_OFFSET = 9",
        "COMPRIMENTO_DO_REPORT = {1: 64, 2: 78}",
        "_FEATURE_SIZES = ((0x05, 41), (0x09, 20))",
    ],
)
def test_cada_numero_de_report_escrito_a_mao_conta(tmp_path: Path, linha: str) -> None:
    raiz = _arvore(tmp_path, modulo=f"{linha}\n")

    assert len(catraca.atribuicoes_com_o_inteiro(raiz)) == 1
    assert catraca.main(["--raiz", str(raiz), "--piso", "0"]) == 1
    assert catraca.main(["--raiz", str(raiz), "--piso", "1"]) == 0


def test_o_que_deriva_de_um_nome_importado_nao_conta(tmp_path: Path) -> None:
    raiz = _arvore(
        tmp_path,
        modulo=(
            "from x import CALIBRATION_FEATURE_ID, BT_REPORT_LEN\n"
            "_CALIBRATION_FEATURE_ID = CALIBRATION_FEATURE_ID\n"
            "COMPRIMENTO = {BT_REPORT_ID: BT_REPORT_LEN}\n"
            "COMPRIMENTO_DO_REPORT = {USB: BT_REPORT_LEN}\n"
        ),
    )

    assert catraca.atribuicoes_com_o_inteiro(raiz) == []


def test_o_dono_e_o_nome_que_nao_e_de_report_nao_contam(tmp_path: Path) -> None:
    raiz = _arvore(
        tmp_path, modulo="UHID_CREATE2 = 11\nGADGET_HID_READ_GET_REPORT_ID = 0x80016741\n"
    )
    pasta = raiz / "src" / "hefesto_dualsense4unix" / "core"
    pasta.mkdir()
    (pasta / "ds_output_report.py").write_text("BT_REPORT_LEN = 78\n", encoding="utf-8")
    (pasta / "physical_report_reader.py").write_text("INPUT_REPORT_BT = 0x31\n", encoding="utf-8")

    assert catraca.atribuicoes_com_o_inteiro(raiz) == []


def test_piso_folgado_tambem_reprova_porque_a_catraca_so_desce(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _arvore(tmp_path, modulo="_STATUS_OFFSET = 52\n")

    assert catraca.main(["--raiz", str(raiz), "--piso", "4"]) == 1
    assert "Baixe PISO para 1" in capsys.readouterr().out


def test_sem_src_a_catraca_diz_nao_medido(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert catraca.main(["--raiz", str(tmp_path)]) == 1
    assert capsys.readouterr().out.startswith("NÃO MEDIDO")
