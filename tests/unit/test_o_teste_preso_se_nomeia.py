"""O teste preso se nomeia: a parte que passa de três vezes o previsto sai vermelha com o nome dele.

Seis corridas de 12 a 21/10/2026 morreram em «timed out after 95 minutes» sem o nome de nenhum
teste: o `[tool.pytest.ini_options]` não tinha `faulthandler_timeout` e o `rodar_pytest` do
`scripts/rodar-a-suite.sh` não tinha teto. Agora o `pyproject.toml` pede a pilha de um teste que
passa de 300 s, e cada chamada do pytest da suíte roda sob `timeout -s ABRT` com três vezes o
previsto do `docs/data/tempos-da-suite.csv` (piso de 120 s): o aborto faz o `faulthandler` escrever
a pilha, e o script declara a parte vermelha com o teste em que a parte parou.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "rodar-a-suite.sh"


def test_o_pytest_da_casa_pede_a_pilha_do_teste_que_passa_de_cinco_minutos() -> None:
    ini = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["pytest"][
        "ini_options"
    ]
    assert ini.get("faulthandler_timeout") == 300


def _tree(tmp_path: Path, testes: dict[str, str], csv: str = "") -> Path:
    raiz = tmp_path / "arvore"
    (raiz / "scripts").mkdir(parents=True)
    (raiz / "tests" / "unit").mkdir(parents=True)
    (raiz / "docs" / "data").mkdir(parents=True)
    shutil.copy(SCRIPT, raiz / "scripts" / SCRIPT.name)
    (raiz / "docs" / "data" / "tempos-da-suite.csv").write_text(
        "arquivo,milissegundos,fonte\n" + csv, encoding="utf-8"
    )
    for nome, corpo in testes.items():
        (raiz / "tests" / "unit" / nome).write_text(corpo, encoding="utf-8")
    return raiz


def _corre(raiz: Path, *arquivos: str, **ambiente: str) -> tuple[int, str, float]:
    lista = raiz / "lote.txt"
    lista.write_text("\n".join(f"tests/unit/{a}" for a in arquivos) + "\n", encoding="utf-8")
    assert lista.read_text().strip(), "lista vazia roda a suíte inteira"
    env = {
        **os.environ,
        "PY": sys.executable,
        "SAIDA": str(raiz / "saida"),
        "TETO_DA_PARTE_PISO_S": "3",
        **ambiente,
    }
    for fora in ("PYTEST_ADDOPTS", "SUITE_PYTEST_ARGS", "LD_PRELOAD", "PARTES", "PARTIDO", "LOTE"):
        env.pop(fora, None)
    inicio = time.monotonic()
    feito = subprocess.run(
        ["bash", str(raiz / "scripts" / SCRIPT.name), "--lote", str(lista)],
        capture_output=True,
        text=True,
        env=env,
        cwd=raiz,
        timeout=120,
        check=False,
    )
    return feito.returncode, feito.stdout + feito.stderr, time.monotonic() - inicio


def test_a_parte_com_teste_preso_sai_vermelha_com_o_nome_dele(tmp_path: Path) -> None:
    raiz = _tree(
        tmp_path,
        {
            "test_dorme.py": (
                "import time\n\n\ndef test_o_que_dorme():\n    time.sleep(40)\n"
            )
        },
    )
    rc, saida, gasto = _corre(raiz, "test_dorme.py")
    assert rc == 1, saida
    assert "ESTOUROU O TETO DA PARTE" in saida
    assert "tests/unit/test_dorme.py::test_o_que_dorme" in saida
    assert gasto < 30, f"o teto não cortou: {gasto:.0f} s"


def test_o_teste_preso_se_nomeia_tambem_com_a_pilha_nativa_carregada(tmp_path: Path) -> None:
    """A suíte de verdade roda com a `pilha_nativa.so` no LD_PRELOAD, que também trata o SIGABRT:
    a pilha Python do aborto tem de sair do mesmo jeito, e a parte, com o nome do teste."""
    if shutil.which("cc") is None:
        pytest.skip("sem compilador C: o script também roda sem a pilha nativa")
    raiz = _tree(
        tmp_path,
        {"test_dorme.py": "import time\n\n\ndef test_o_que_dorme():\n    time.sleep(40)\n"},
    )
    shutil.copy(RAIZ / "scripts" / "pilha_nativa.c", raiz / "scripts" / "pilha_nativa.c")
    rc, saida, gasto = _corre(raiz, "test_dorme.py", HEFESTO_EU_STACK="")
    assert "pilha nativa: sem compilador" not in saida, saida
    assert rc == 1, saida
    assert "tests/unit/test_dorme.py::test_o_que_dorme" in saida, saida
    assert gasto < 30, f"o teto não cortou: {gasto:.0f} s"


def test_o_nome_sai_mesmo_quando_o_aborto_cai_fora_da_linha_do_teste(tmp_path: Path) -> None:
    texto = SCRIPT.read_text(encoding="utf-8")
    achou = re.search(r"^o_teste_que_parou\(\) \{.*?^\}", texto, re.S | re.M)
    assert achou, "o script não declara mais o_teste_que_parou"
    log = tmp_path / "parte.log"
    log.write_text(
        "Fatal Python error: Aborted\n\n"
        "Thread 0x00007f (most recent call first):\n"
        '  File "/x/tests/unit/test_fila.py", line 9 in test_espera\n\n'
        "Current thread 0x00007e (most recent call first):\n"
        '  File "/usr/lib/python3/threading.py", line 1 in wait\n',
        encoding="utf-8",
    )
    feito = subprocess.run(
        ["bash", "-c", f"{achou.group(0)}\no_teste_que_parou \"$1\"", "x", str(log)],
        capture_output=True, text=True, check=True,
    )
    assert feito.stdout.strip() == "tests/unit/test_fila.py::test_espera"


def test_a_parte_que_cabe_no_teto_segue_verde(tmp_path: Path) -> None:
    raiz = _tree(tmp_path, {"test_leve.py": "def test_leve():\n    assert True\n"})
    rc, saida, _ = _corre(raiz, "test_leve.py")
    assert rc == 0, saida
    assert "ESTOUROU" not in saida


def test_o_teto_desligado_nao_corta(tmp_path: Path) -> None:
    raiz = _tree(
        tmp_path,
        {"test_cochila.py": "import time\n\n\ndef test_cochila():\n    time.sleep(5)\n"},
    )
    rc, saida, _ = _corre(raiz, "test_cochila.py", TETO_DA_PARTE_FATOR="0")
    assert rc == 0, saida


def _teto(tmp_path: Path, csv: str, *arquivos: str, **ambiente: str) -> int:
    texto = SCRIPT.read_text(encoding="utf-8")
    achou = re.search(r"^TETO_FATOR=.*?(?=^o_teste_que_parou\(\))", texto, re.S | re.M)
    assert achou, "o script não declara mais o teto da parte"
    (tmp_path / "tempos.csv").write_text("arquivo,milissegundos,fonte\n" + csv, encoding="utf-8")
    programa = f'CSV_DOS_TEMPOS="{tmp_path}/tempos.csv"\n{achou.group(0)}\nteto_da_parte "$@"'
    feito = subprocess.run(
        ["bash", "-c", programa, "x", *arquivos],
        capture_output=True,
        text=True,
        env={**os.environ, **ambiente},
        check=True,
    )
    return int(feito.stdout.strip())


def test_o_teto_e_tres_vezes_o_previsto_do_csv_com_piso(tmp_path: Path) -> None:
    csv = "tests/unit/test_a.py,100000,medido\ntests/unit/test_b.py,50000,medido\n"
    assert _teto(tmp_path, csv, "tests/unit/test_a.py", "tests/unit/test_b.py") == 450
    assert _teto(tmp_path, csv, "tests/unit/test_b.py") == 150
    assert _teto(tmp_path, "tests/unit/test_a.py,1000,medido\n", "tests/unit/test_a.py") == 120
    assert _teto(tmp_path, csv, "tests/unit/test_b.py", TETO_DA_PARTE_FATOR="4") == 200
    assert _teto(tmp_path, csv, "tests/unit/test_b.py", TETO_DA_PARTE_FATOR="0") == 0


def test_o_arquivo_sem_linha_pesa_a_mediana_dos_medidos(tmp_path: Path) -> None:
    csv = (
        "tests/unit/test_a.py,30000,medido\ntests/unit/test_b.py,60000,medido\n"
        "tests/unit/test_c.py,90000,medido\n"
    )
    assert _teto(tmp_path, csv, "tests/unit/test_novo.py") == 180
