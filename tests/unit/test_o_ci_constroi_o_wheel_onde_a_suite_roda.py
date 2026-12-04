"""O CI constrói o wheel onde a suíte roda.

O-CI-CONSTROI-O-WHEEL-ONDE-A-SUITE-RODA-01: os três testes que constroem o pacote com `uv build`
pulavam calados onde o `uv` não está no PATH (o CI instala o `.[dev]` numa venv cujo `bin` fica
fora dele). O `uv` entra no extra `dev`, os três perguntam ao `o_uv_da_suite`, e o censo dos pulos
ganha a sonda `sem-uv`, com a mesma regra: o pulo por «sem uv» onde há `uv` reprova a corrida.
"""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path
from typing import Any

import pytest

from tests.unit import o_uv_da_suite as dono

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

RAIZ = Path(__file__).resolve().parents[2]
RAZAO = "sem uv neste ambiente"
OS_TRES = (
    "test_a_tabela_das_cores_viaja_no_pacote.py",
    "test_o_pacote_do_hefesto_declara_os_tipos.py",
    "test_o_recibo_do_proton_viaja_em_todo_formato.py",
)


def _censo() -> Any:
    spec = importlib.util.spec_from_file_location(
        "_o_censo_dos_pulos_do_uv", RAIZ / "scripts" / "check_pulos_esperados.py")
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_o_extra_dev_declara_o_uv_pinado() -> None:
    """MORDIDA: tire o `uv` do extra `dev` do `pyproject.toml`, ou troque o `==` por `>=`."""
    projeto = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))
    dev = projeto["project"]["optional-dependencies"]["dev"]
    do_uv = [d for d in dev if re.match(r"uv\b", d)]
    assert len(do_uv) == 1 and re.fullmatch(r"uv==\d+\.\d+\.\d+", do_uv[0]), do_uv


@pytest.mark.parametrize("arquivo", OS_TRES)
def test_os_tres_perguntam_ao_uv_da_suite(arquivo: str) -> None:
    """MORDIDA: devolva o `shutil.which("uv")` e o `"uv"` cru a um dos três."""
    fonte = (RAIZ / "tests" / "unit" / arquivo).read_text(encoding="utf-8")
    assert 'which("uv")' not in fonte and '["uv"' not in fonte, arquivo
    assert "from tests.unit.o_uv_da_suite import o_uv_da_suite" in fonte, arquivo
    assert '[*uv, "build"' in fonte, arquivo
    assert f'pytest.skip("{RAZAO}")' in fonte, arquivo


@pytest.mark.parametrize("arquivo", OS_TRES)
def test_o_dono_do_pulo_sem_uv_e_a_sonda_sem_uv(arquivo: str) -> None:
    """A primeira linha do censo que casa é a dona. MORDIDA: troque o ambiente da linha do censo
    por `sem-modulo-python`, ou ponha a linha depois das genéricas."""
    censo = _censo()
    linhas, erros = censo.ler_o_censo()
    assert erros == [], erros
    dona = next(linha for linha in linhas if linha.casa(f"tests/unit/{arquivo}", RAZAO))
    assert dona.ambiente == "sem-uv", (dona.numero, dona.ambiente)
    assert "sem-uv" in censo.JUSTIFICA and "sem-uv" not in censo.SEM_SONDA


def test_o_uv_do_interpretador_vale_com_o_path_vazio_e_as_duas_regras_concordam(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """O venv com o `bin` fora do PATH. MORDIDA: a sonda `sem-uv` que só olha o PATH
    (`shutil.which("uv") is None`), ou o `o_uv_da_suite` que só olha o PATH."""
    censo = _censo()
    de_verdade = importlib.util.find_spec
    ha_pacote = [True]

    def achar(nome: str, *args: Any, **kwargs: Any) -> Any:
        if nome == "uv":
            return object() if ha_pacote[0] else None
        return de_verdade(nome, *args, **kwargs)

    monkeypatch.setattr(importlib.util, "find_spec", achar)
    monkeypatch.setenv("PATH", "")
    assert dono.o_uv_da_suite() == [sys.executable, "-m", "uv"]
    assert censo.JUSTIFICA["sem-uv"]() is False, "o pulo por «sem uv» passaria com o uv no venv"

    ha_pacote[0] = False
    assert dono.o_uv_da_suite() is None
    assert censo.JUSTIFICA["sem-uv"]() is True

    do_path = tmp_path / "bin" / "uv"
    do_path.parent.mkdir()
    do_path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    do_path.chmod(0o755)
    monkeypatch.setenv("PATH", str(do_path.parent))
    assert dono.o_uv_da_suite() == [str(do_path)]
    assert censo.JUSTIFICA["sem-uv"]() is False
