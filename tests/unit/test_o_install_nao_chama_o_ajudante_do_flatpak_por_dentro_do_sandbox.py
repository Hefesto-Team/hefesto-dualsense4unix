"""O install não chama o ajudante do Flatpak por dentro do sandbox.

O-INSTALL-NAO-CHAMA-O-AJUDANTE-DO-FLATPAK-POR-DENTRO-DO-SANDBOX-01: de dentro do sandbox o
`install-host-udev.sh` só imprime o comando de fora e sai 1, e o install avisava «falhou» em toda
máquina com o Flatpak do Hefesto. As regras do host são do `install_udev_host`, em todo formato.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from tests.unit.test_o_ensaio_do_install_nao_escreve import INSTALL_PATH, _roda_ensaio

FLATPAK_ID = "io.github.hefesto_team.hefesto_dualsense4unix"


def test_o_install_nao_roda_o_ajudante_pelo_flatpak() -> None:
    """MORDIDA: devolva o bloco `flatpak run --command=install-host-udev.sh` ao `install.sh`."""
    texto = INSTALL_PATH.read_text(encoding="utf-8")
    assert "--command=install-host-udev" not in texto
    assert not re.search(r"flatpak\s+run\b[^\n]*install-host-udev", texto)


def test_o_ensaio_com_o_flatpak_instalado_planeja_as_regras_sem_o_bundle(tmp_path: Path) -> None:
    """Com o `flatpak` respondendo 0 (o app «instalado»), o plano traz o passo das regras udev do
    host e nenhuma linha do bundle; MORDIDA: a mesma do caso de cima."""
    resultado, _lar, diario = _roda_ensaio(tmp_path)
    assert resultado.returncode == 0, resultado.stdout[-2000:] + resultado.stderr[-2000:]
    instalado = subprocess.run(
        [str(tmp_path / "dubles" / "flatpak"), "info", FLATPAK_ID], check=False, timeout=30)
    assert instalado.returncode == 0, "o dublê do flatpak deixou de dizer que o app está instalado"
    assert "repassar as regras udev pelo bundle" not in resultado.stdout
    assert "sincronizando regras via bundle" not in resultado.stdout
    assert "copiar as regras udev canônicas de assets/*.rules para /etc/udev/rules.d/" in (
        resultado.stdout), resultado.stdout[-2500:]
    chamadas = diario.read_text(encoding="utf-8").splitlines() if diario.exists() else []
    assert not [linha for linha in chamadas if linha.startswith("flatpak run")], chamadas
