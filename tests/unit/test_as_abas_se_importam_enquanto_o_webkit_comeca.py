"""As abas se importam enquanto o WebKit começa a página, e não antes nem depois (01/12/2026).

Medido no piloto oculto no lar de mentira (`[abertura]`, quatro voltas): as abas se importavam
depois do `committed`, 1,0 a 2,9 s parados com o WebKit pronto; o lançador do produto as importava
antes da janela (`trazer_o_servico`, ~0,4 s), e a página só começava depois. As abas vão a um fio
durante a espera do WebKit, e o lançador as importa no fio que traz o serviço.

MORDIDA: sem o fio `hefesto-abas`, a aba lenta se importa no fio principal; com o import de volta
ao corpo de `trazer_o_servico`, o pacote das abas entra no processo antes da janela.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from tests.conftest import exigir_gi_real

exigir_gi_real("importa `interface.hefesto_vivo`, que carrega o GTK")

from hefesto_dualsense4unix.interface import hefesto_vivo

ESPERA_S = 0.5
RAIZ = Path(__file__).resolve().parents[2]


def test_a_aba_se_importa_no_fio_durante_a_espera_do_webkit(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Uma aba de 0,5 s e uma espera de 0,5 s custam juntas menos que a soma."""
    nome = "aba_lenta_da_regua_do_webkit"
    (tmp_path / f"{nome}.py").write_text(
        "import threading\nimport time\n\nFIO = threading.current_thread().name\n"
        f"time.sleep({ESPERA_S})\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.delitem(sys.modules, nome, raising=False)
    monkeypatch.setattr(hefesto_vivo, "MODULOS_DAS_ABAS", (nome,))
    monkeypatch.setattr(hefesto_vivo, "_AS_ABAS_CHEGARAM", False)
    monkeypatch.setattr(hefesto_vivo, "_ligar_as_abas", lambda: None)
    monkeypatch.setattr(hefesto_vivo, "_esperar_o_webkit_comecar",
                        lambda _tela: time.sleep(ESPERA_S))
    t0 = time.perf_counter()
    hefesto_vivo._importar_as_abas(object())
    gasto = time.perf_counter() - t0
    aba = __import__(nome)
    assert aba.FIO == "hefesto-abas", f"a aba se importou no fio {aba.FIO}"
    assert gasto < 1.7 * ESPERA_S, f"a espera e o import somaram: {gasto * 1000:.0f} ms"


def test_o_lancador_nao_importa_as_abas_antes_da_janela(tmp_path: Path) -> None:
    """`trazer_o_servico` volta sem o pacote das abas no processo; o import fica no fio."""
    codigo = (
        "import json, sys, threading\n"
        "from pathlib import Path\n"
        "from hefesto_dualsense4unix.interface import abrir\n"
        "soltos = []\n"
        "class Fio:\n"
        "    def __init__(self, target=None, name='', daemon=None, **_k):\n"
        "        soltos.append(name)\n"
        "    def start(self):\n"
        "        pass\n"
        "threading.Thread = Fio\n"
        f"abrir.marca_do_parar = lambda: Path({str(tmp_path / 'sem-marca')!r})\n"
        "tentou = abrir.trazer_o_servico()\n"
        "print(json.dumps([tentou, soltos,\n"
        "    'hefesto_dualsense4unix.interface.pacotes' in sys.modules]))\n")
    ambiente = {**os.environ, "PYTHONPATH": str(RAIZ / "src"), "HOME": str(tmp_path),
                "XDG_CONFIG_HOME": str(tmp_path / ".config"),
                "XDG_STATE_HOME": str(tmp_path / ".local/state")}
    feito = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True,
                           env=ambiente, cwd=str(tmp_path), timeout=60)
    assert feito.returncode == 0, feito.stderr[-2000:]
    tentou, soltos, com_as_abas = json.loads(feito.stdout.strip().splitlines()[-1])
    assert tentou is True and soltos == ["trazer-o-servico"], (tentou, soltos)
    assert not com_as_abas, "o lançador importou as abas no fio de quem abre a janela"
