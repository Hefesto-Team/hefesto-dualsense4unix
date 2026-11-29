"""O broker deixa a pilha no diário quando cai por queda nativa.

O-BROKER-DEIXA-A-PILHA-NO-DIARIO-QUANDO-CAI-01 (29/11/2026). O serviço da casa já escreve a pilha
de cada fio na queda nativa (`logging_config.ligar_a_pilha_da_queda_nativa`); o broker, que roda
como root só com a biblioteca padrão, caía só com o código de saída. O `main()` dele liga o
`faulthandler` no descritor 2, o stderr que a unit manda ao diário. Tudo de mentira: o processo é
um filho com o `SIGSEGV` mandado por ele mesmo, sem arquivo de core e sem tocar a máquina.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]

_CAI = r"""
import os, resource, signal, sys
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
from hefesto_dualsense4unix.broker import hidraw_broker as b
b.PadUsbOps = lambda: os.kill(os.getpid(), signal.SIGSEGV)
b.main(["--restore-all-and-exit", "--allowed-uid", "1000"])
"""


def _cai(extra: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    ambiente = {**os.environ, "PYTHONPATH": str(RAIZ / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
    ambiente.pop("PYTHONFAULTHANDLER", None)
    ambiente.update(extra or {})
    return subprocess.run([sys.executable, "-c", _CAI], env=ambiente, capture_output=True,
                          text=True, timeout=60, check=False)


def test_o_broker_que_cai_por_queda_nativa_escreve_a_pilha_no_stderr() -> None:
    """MORDIDA: tirar `ligar_a_pilha_da_queda_nativa()` do começo do `main()` — o stderr fica
    vazio e o diário só traz o código de saída."""
    feito = _cai()
    assert feito.returncode == -signal.SIGSEGV, (feito.returncode, feito.stderr[-800:])
    assert "Fatal Python error: Segmentation fault" in feito.stderr, feito.stderr[-800:]
    assert "hidraw_broker.py" in feito.stderr and "in main" in feito.stderr, feito.stderr[-800:]


def test_o_broker_respeita_o_faulthandler_que_ja_estava_ligado() -> None:
    """Quem ligou antes (`PYTHONFAULTHANDLER`) fica com o destino dele: a pilha sai uma vez só."""
    feito = _cai({"PYTHONFAULTHANDLER": "1"})
    assert feito.stderr.count("Fatal Python error") == 1, feito.stderr[-800:]
