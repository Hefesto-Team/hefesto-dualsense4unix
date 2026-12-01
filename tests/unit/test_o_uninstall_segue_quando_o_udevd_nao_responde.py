"""O uninstall segue quando o udevd não responde e diz o que ficou.

O-UNINSTALL-SEGUE-QUANDO-O-UDEVD-NAO-RESPONDE-01: com `set -e`, o `udevadm control --reload-rules`
que falha (o udevd parado, a máquina sem systemd-udevd) matava o uninstall no meio da remoção das
regras e deixava a máquina meio desinstalada, sem o resumo. Agora o uninstall registra a recarga
e o disparo que reaplica as regras nas pendências, segue até o fim e o resumo diz os comandos.

A MORDIDA: devolva o `sudo udevadm control --reload-rules` solto ao uninstall e o roteiro morre
antes do resumo.
"""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
UNINSTALL = (RAIZ / "uninstall.sh").read_text(encoding="utf-8")
DONO = RAIZ / "scripts" / "disparo_do_udev.sh"
LEITOR = RAIZ / "src" / "hefesto_dualsense4unix" / "integrations" / "quem_o_jogo_le.py"


def _o_trecho_da_recarga() -> str:
    inicio = UNINSTALL.rindex("\n", 0, UNINSTALL.index("udevadm control --reload-rules")) + 1
    fim = UNINSTALL.index("\n        fi\n", UNINSTALL.index('--pode-reenumerar; then', inicio))
    return UNINSTALL[inicio:fim + len("\n        fi\n")]


def _o_trecho_do_resumo() -> str:
    ponto = 'if [[ "${DRY_RUN}" -eq 1 ]]; then\n    printf \' Hefesto - DualSense4Unix: ENSAIO'
    inicio = UNINSTALL.index(ponto)
    fim = UNINSTALL.index('    printf \'   %s\\n\' "${_pendencias_do_udev[@]}"', inicio)
    return UNINSTALL[inicio:UNINSTALL.index("\nfi\n", fim) + 4]


def _o_uninstall(raiz: Path, *, udevd_responde: bool) -> subprocess.CompletedProcess[str]:
    arvore = raiz / "arvore"
    (arvore / "scripts").mkdir(parents=True)
    shutil.copy2(DONO, arvore / "scripts" / DONO.name)
    shutil.copy2(LEITOR, arvore / "scripts" / LEITOR.name)
    bin_ = raiz / "bin"
    bin_.mkdir()
    falso = bin_ / "udevadm"
    controle = "exit 0" if udevd_responde else (
        'echo "Failed to send reload request: No such file or directory" >&2; exit 1')
    falso.write_text(
        f'#!/bin/sh\n[ "$1" = control ] && {{ {controle}; }}\nexit 0\n', encoding="utf-8")
    falso.chmod(falso.stat().st_mode | stat.S_IEXEC)
    ambiente = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}",
                "HEFESTO_RAIZ_PROC": str(raiz / "proc")}
    (raiz / "proc" / "self").mkdir(parents=True)
    roteiro = "\n".join([
        "set -euo pipefail",
        f'ROOT_DIR="{arvore}"',
        'DISPARO_DO_UDEV="${ROOT_DIR}/scripts/disparo_do_udev.sh"',
        'log() { printf "%s\\n" "$*"; }',
        "_pendencias_do_udev=()",
        "_pendencias_da_steam=()",
        "_udevd_calado=0",
        'sudo() { "$@"; }',
        _o_trecho_da_recarga(),
        'echo "SEGUIU"',
        "DRY_RUN=0",
        _o_trecho_do_resumo(),
    ])
    return subprocess.run(["bash", "-c", roteiro], env=ambiente, capture_output=True, text=True,
                          check=False, timeout=30)


def test_o_udevd_que_nao_responde_nao_mata_o_uninstall(tmp_path: Path) -> None:
    feito = _o_uninstall(tmp_path, udevd_responde=False)
    assert feito.returncode == 0, feito.stderr
    assert "SEGUIU" in feito.stdout
    assert "com pendência nas regras do controle" in feito.stdout
    assert "o udev não respondeu" in feito.stdout
    pendencias = feito.stdout.split("rode:")[-1]
    assert "sudo udevadm control --reload-rules" in pendencias
    assert pendencias.index("--reload-rules") < pendencias.index("disparo_do_udev.sh")


def test_o_udevd_que_responde_nao_deixa_pendencia(tmp_path: Path) -> None:
    feito = _o_uninstall(tmp_path, udevd_responde=True)
    assert feito.returncode == 0, feito.stderr
    assert "SEGUIU" in feito.stdout
    assert "wipe completo" in feito.stdout
    assert "regras do controle" not in feito.stdout
