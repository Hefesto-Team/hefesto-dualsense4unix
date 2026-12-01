"""O kernel que assina módulo se lê do config de toda distro, não só do ``/boot``.

O-INSTALL-LE-O-CONFIG-DO-KERNEL-DE-TODA-DISTRO-01: sem a pasta ``build`` (sem cabeçalhos), o
``dkms_kernel_assina_modulo`` olhava só ``/boot/config-<kernel>``; no Arch o config do kernel que
roda está em ``/proc/config.gz`` (ou em ``/lib/modules/<kernel>/config``) e a resposta caía em
«não sei». O ``/proc/config.gz`` só vale para o kernel que roda.

A MORDIDA: tire a leitura de ``/proc/config.gz`` ou de ``/lib/modules/<kernel>/config`` e os casos
reprovam.
"""
from __future__ import annotations

import gzip
import subprocess
from pathlib import Path

import pytest

from tests.unit.test_dkms_lib import (
    CONFIG_QUE_ASSINA,
    CONFIG_QUE_NAO_ASSINA,
    KERNEL_DO_TESTE,
    _roda,
)

RODANDO = subprocess.run(["uname", "-r"], capture_output=True, text=True, check=True).stdout.strip()


def _pergunta(tmp: Path, kernel: str, *, proc: str | None = None, boot: str | None = None,
              modulos: str | None = None) -> int:
    ambiente = {
        "HEFESTO_DKMS_MODULES_ROOT": str(tmp / "modules"),
        "HEFESTO_DKMS_BOOT_ROOT": str(tmp / "boot"),
        "HEFESTO_DKMS_PROC_CONFIG": str(tmp / "proc-config.gz"),
    }
    if proc is not None:
        (tmp / "proc-config.gz").write_bytes(gzip.compress(proc.encode()))
    if boot is not None:
        (tmp / "boot").mkdir(exist_ok=True)
        (tmp / "boot" / f"config-{kernel}").write_text(boot, encoding="utf-8")
    if modulos is not None:
        (tmp / "modules" / kernel).mkdir(parents=True, exist_ok=True)
        (tmp / "modules" / kernel / "config").write_text(modulos, encoding="utf-8")
    return _roda(f"dkms_kernel_assina_modulo {kernel}", "/usr/bin:/bin", ambiente).returncode


CASOS = pytest.mark.parametrize(
    ("config", "esperado"),
    [(CONFIG_QUE_ASSINA, 0), (CONFIG_QUE_NAO_ASSINA, 1)],
    ids=["assina", "nao-assina"],
)


@CASOS
def test_o_proc_config_gz_diz_do_kernel_que_roda(
        tmp_path: Path, config: str, esperado: int) -> None:
    assert _pergunta(tmp_path, RODANDO, proc=config) == esperado


def test_o_proc_config_gz_nao_vale_para_outro_kernel(tmp_path: Path) -> None:
    assert _pergunta(tmp_path, KERNEL_DO_TESTE, proc=CONFIG_QUE_ASSINA) == 2


@CASOS
def test_o_config_ao_lado_dos_modulos_diz_de_qualquer_kernel(
        tmp_path: Path, config: str, esperado: int) -> None:
    assert _pergunta(tmp_path, KERNEL_DO_TESTE, modulos=config) == esperado


def test_o_boot_vence_o_proc(tmp_path: Path) -> None:
    assert _pergunta(tmp_path, RODANDO, proc=CONFIG_QUE_ASSINA, boot=CONFIG_QUE_NAO_ASSINA) == 1


def test_sem_fonte_nenhuma_e_nao_sei(tmp_path: Path) -> None:
    assert _pergunta(tmp_path, RODANDO) == 2
