"""O runtime do caso sai depois do `monkeypatch`, em qualquer ordem de fixture automática.

O-RUNTIME-DO-CASO-SAI-DEPOIS-DO-MONKEYPATCH-EM-QUALQUER-ORDEM-01: o `rmtree` do runtime corria com o
`os.open` do teste trocado (EBADF na desmontagem). Cada caso roda uma suíte de mentira com o
conftest da suíte e um automático que pede o `monkeypatch`, antes ou depois do `_hefesto_fake_env`.

MORDIDA: sem a redefinição do `monkeypatch` os dois reprovam (a vitrine já o pede antes); com a
vitrine de antes, sem `monkeypatch`, só o `antes` reprova: o instrumento mede a ordem.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
DA_SUITE = "tests.conftest"
DE_MENTIRA = "a_primeira_de_mentira"

_PLUGIN = '''
import os
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def NOME_DO_AUTOMATICO(monkeypatch):
    yield


def pytest_runtest_logreport(report):
    anotado = Path(os.environ["ONDE_O_CASO_ANOTA"])
    if report.when == "teardown" and anotado.is_file():
        runtime = Path(anotado.read_text(encoding="utf-8"))
        veredito = "de-pe" if runtime.exists() else "apagado"
        Path(os.environ["ONDE_FICA_O_VEREDITO"]).write_text(veredito, encoding="utf-8")
'''

_ALVO = '''
import os
from pathlib import Path


def test_troca_o_open_do_processo_inteiro(monkeypatch):
    runtime = Path(os.environ["XDG_RUNTIME_DIR"])
    assert runtime.is_dir()
    Path(os.environ["ONDE_O_CASO_ANOTA"]).write_text(str(runtime), encoding="utf-8")
    monkeypatch.setattr(os, "open", lambda *_a, **_k: 4242)
'''


def _rodar(tmp_path: Path, nome_do_automático: str, plugins: tuple[str, str]) -> tuple[str, str]:
    plugin = tmp_path / "plugin"
    plugin.mkdir()
    (plugin / f"{DE_MENTIRA}.py").write_text(
        _PLUGIN.replace("NOME_DO_AUTOMATICO", nome_do_automático), encoding="utf-8")
    alvo = tmp_path / "test_alvo.py"
    alvo.write_text(_ALVO, encoding="utf-8")
    veredito = tmp_path / "veredito"
    ambiente = dict(os.environ)
    ambiente["PYTHONPATH"] = os.pathsep.join([str(plugin), str(RAIZ / "src"), str(RAIZ)])
    ambiente["ONDE_O_CASO_ANOTA"] = str(tmp_path / "runtime-do-caso")
    ambiente["ONDE_FICA_O_VEREDITO"] = str(veredito)
    r = subprocess.run(
        [
            sys.executable, "-m", "pytest", str(alvo), "-q",
            "-p", "no:cacheprovider", "-p", plugins[0], "-p", plugins[1],
        ],
        capture_output=True,
        text=True,
        cwd=RAIZ,
        env=ambiente,
        timeout=180,
    )
    return r.stdout + r.stderr, veredito.read_text(encoding="utf-8") if veredito.is_file() else ""


@pytest.mark.parametrize(
    ("nome_do_automático", "plugins"),
    [("_a_primeiro", (DE_MENTIRA, DA_SUITE)), ("_z_depois", (DA_SUITE, DE_MENTIRA))],
    ids=["antes", "depois"],
)
def test_o_runtime_sai_com_o_os_de_verdade(
    tmp_path: Path, nome_do_automático: str, plugins: tuple[str, str]
) -> None:
    saida, veredito = _rodar(tmp_path, nome_do_automático, plugins)
    resumo = saida.strip().splitlines()[-1] if saida.strip() else ""
    assert "1 passed" in resumo and "error" not in resumo, saida[-1500:]
    assert veredito == "apagado", f"o runtime do caso ficou {veredito or 'sem veredito'}"
