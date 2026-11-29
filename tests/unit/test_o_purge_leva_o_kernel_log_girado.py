"""O `uninstall.sh --purge-config` leva o `kernel.log` e o girado que a vigia deixa ao lado.

A vigia (`scripts/storm_watch.sh`) gira o `kernel.log` em `kernel.log.1` ao passar do teto, e o
purge apaga o girado pelo mesmo nome. O teste faz a vigia girar de verdade e roda o bloco do
purge numa casa de mentira.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

BASH = shutil.which("bash") or "/bin/bash"
RAIZ = Path(__file__).resolve().parents[2]
UNINSTALL = (RAIZ / "uninstall.sh").read_text(encoding="utf-8")
VIGIA = RAIZ / "scripts" / "storm_watch.sh"


def _bloco_do_purge() -> str:
    corpo = UNINSTALL.index("    for _kw in ")
    inicio = UNINSTALL.rindex('if [[ "${KEEP_CONFIG}" -eq 0 ]]; then\n', 0, corpo)
    fim = UNINSTALL.index('rm -f "${ESTADO_DO_RADIO}/install-pendente"', corpo)
    return UNINSTALL[inicio:fim]


BLOCO_DO_PURGE = _bloco_do_purge()


def _casa_com_o_log_girado(tmp_path: Path) -> Path:
    estado = tmp_path / "estado"
    estado.mkdir()
    log = estado / "kernel.log"
    log.write_text("a" * 900 + "\n", encoding="utf-8")
    r = subprocess.run(
        [BASH, str(VIGIA), "--test-girar", str(log), "100"],
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)},
    )
    assert r.returncode == 0, r.stderr
    return estado


def _purgar(
    estado: Path, keep_config: int, bloco: str = BLOCO_DO_PURGE
) -> subprocess.CompletedProcess[str]:
    roteiro = (
        "set -euo pipefail\n"
        "log() { printf '[uninstall] %s\\n' \"$*\"; }\n"
        f'KEEP_CONFIG={keep_config}\nESTADO_DO_RADIO="{estado}"\n' + bloco
    )
    return subprocess.run(
        [BASH, "-c", roteiro],
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": "/usr/bin:/bin"},
    )


def test_a_vigia_gira_o_log_no_nome_que_o_purge_conhece(tmp_path: Path) -> None:
    estado = _casa_com_o_log_girado(tmp_path)
    assert sorted(p.name for p in estado.iterdir()) == ["kernel.log", "kernel.log.1"]


def test_o_purge_leva_o_kernel_log_e_o_girado(tmp_path: Path) -> None:
    estado = _casa_com_o_log_girado(tmp_path)
    (estado / "kernel-watch.boot").write_text("boot\n", encoding="utf-8")
    r = _purgar(estado, keep_config=0)
    assert r.returncode == 0, r.stderr
    assert sorted(estado.iterdir()) == []
    assert "kernel.log.1" in r.stdout


def test_sem_o_purge_o_historico_fica_com_o_girado(tmp_path: Path) -> None:
    estado = _casa_com_o_log_girado(tmp_path)
    r = _purgar(estado, keep_config=1)
    assert r.returncode == 0, r.stderr
    assert sorted(p.name for p in estado.iterdir()) == ["kernel.log", "kernel.log.1"]


def test_o_girado_fora_do_purge_reprova(tmp_path: Path) -> None:
    """Mordida: o bloco sem o nome do girado deixa `kernel.log.1` de pé."""
    sem = BLOCO_DO_PURGE.replace(' "${_kernel_log}.1"', "")
    assert sem != BLOCO_DO_PURGE
    estado = _casa_com_o_log_girado(tmp_path)
    _purgar(estado, keep_config=0, bloco=sem)
    assert [p.name for p in estado.iterdir()] == ["kernel.log.1"]
