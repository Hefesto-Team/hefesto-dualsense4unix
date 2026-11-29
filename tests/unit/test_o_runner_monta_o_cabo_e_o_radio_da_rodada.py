"""O runner monta o cabo e o rádio da rodada: o `usbipd` exporta o UDC e o apt tem índice novo.

O-RUNNER-MONTA-O-CABO-E-O-RADIO-DA-RODADA-01. Na rodada `43122491627` o `usbip attach -b
usbip-vudc.0` deu `Device not found` (o `usbipd` subiu sem `--device`, no modo de host) e o install
do produto morreu no apt (índice velho: 404 num pacote do gstreamer). O `sonda.sh` roda aqui,
num PATH que só tem os binários de apoio e os dublês de `sudo`, `timeout`, `systemctl` e do
produto: nada toca o sistema, o `install.sh` nem o aparelho; o que o dublê anota, em ordem, é o que
se confere.

Prova da D-2911-A-RODADA-MONTA-O-CABO-E-O-RADIO-NO-RUNNER.

A MORDIDA: tire o `--device` do `usbipd`, ou o `apt_em_dia` do `o_hefesto`, e os testes reprovam.
"""

from __future__ import annotations

import shutil
import stat
import subprocess
import sys
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[2]
SONDA = RAIZ / "scripts" / "banco_de_prova" / "sonda.sh"
FLUXO = RAIZ / ".github" / "workflows" / "rodada-do-proton.yml"

_DE_APOIO = (
    "bash",
    "basename",
    "cat",
    "cut",
    "dirname",
    "grep",
    "head",
    "mkdir",
    "seq",
    "sed",
    "tail",
    "tee",
    "uname",
)
_DUBLES = {
    "sudo": 'echo "sudo $*" >> "$LOG"',
    "timeout": 'echo "timeout $*" >> "$LOG"',
    "sleep": "true",
    "systemctl": "echo inactive",
    "systemd-detect-virt": "echo none",
    "ls": "true",
    "id": "true",
    "hefesto-dualsense4unix": 'echo "produto $*" >> "$LOG"',
}
_MODULOS = ("libcomposite", "usb_f_hid", "usbip_vudc", "vhci_hcd", "uhid", "hid_playstation")


def _ferramentas(tmp: Path, *, com_usbip: bool) -> dict[str, str]:
    bin_ = tmp / "bin"
    bin_.mkdir()
    for nome in _DE_APOIO:
        (bin_ / nome).symlink_to(shutil.which(nome) or "/nada")
    (bin_ / "python3").symlink_to(sys.executable)
    for nome, corpo in _DUBLES.items():
        dub = bin_ / nome
        dub.write_text(f"#!/bin/bash\n{corpo}\nexit 0\n", encoding="utf-8")
        dub.chmod(dub.stat().st_mode | stat.S_IXUSR)
    sys_, dev, kt = tmp / "sys", tmp / "dev", tmp / "linux-tools"
    for modulo in _MODULOS:
        (sys_ / "module" / modulo).mkdir(parents=True)
    (sys_ / "class" / "udc" / "usbip-vudc.0").mkdir(parents=True)
    (sys_ / "kernel" / "config" / "usb_gadget" / "sonda" / "functions" / "hid.usb0").mkdir(
        parents=True
    )
    (sys_ / "bus" / "hid" / "drivers" / "playstation" / "0003:054C:0CE6.0001").mkdir(parents=True)
    dev.mkdir()
    (dev / "uhid").write_text("", encoding="utf-8")
    (dev / "hidg0").write_text("", encoding="utf-8")
    kt.mkdir()
    if com_usbip:
        (kt / "6.8").mkdir()
        (kt / "6.8" / "usbip").write_text("", encoding="utf-8")
        (kt / "6.8" / "usbipd").write_text("", encoding="utf-8")
    log = tmp / "chamadas.log"
    log.write_text("", encoding="utf-8")
    return {
        "PATH": str(bin_),
        "HOME": str(tmp / "casa"),
        "LOG": str(log),
        "SONDA_PASTA": str(tmp / "saida"),
        "SONDA_SYS": str(sys_),
        "SONDA_DEV": str(dev),
        "SONDA_LINUX_TOOLS": str(kt),
    }


def _rodar(tmp: Path, *, com_usbip: bool = True, script: Path = SONDA) -> tuple[list[str], str]:
    ambiente = _ferramentas(tmp, com_usbip=com_usbip)
    copia = tmp / "raiz" / "scripts" / "banco_de_prova" / "sonda.sh"
    copia.parent.mkdir(parents=True)
    shutil.copy(script, copia)
    saida = subprocess.run(
        ["/bin/bash", str(copia)], env=ambiente, capture_output=True, text=True, timeout=120
    )
    assert "sudo: " not in saida.stderr, saida.stderr
    chamadas = Path(ambiente["LOG"]).read_text(encoding="utf-8").splitlines()
    sonda = (tmp / "saida" / "sonda.txt").read_text(encoding="utf-8")
    return chamadas, sonda


def _indice(chamadas: list[str], trecho: str) -> int:
    achados = [i for i, linha in enumerate(chamadas) if trecho in linha]
    assert achados, f"{trecho!r} não foi chamado: {chamadas}"
    return achados[0]


def test_o_usbipd_do_banco_sobe_em_modo_de_dispositivo_e_o_attach_vem_depois(
    tmp_path: Path,
) -> None:
    """Prova da D-2911-A-RODADA-MONTA-O-CABO-E-O-RADIO-NO-RUNNER."""
    chamadas, sonda = _rodar(tmp_path)
    sobe = _indice(chamadas, "linux-tools/6.8/usbipd")
    assert chamadas[sobe].endswith("linux-tools/6.8/usbipd --device"), chamadas[sobe]
    assert sobe < _indice(chamadas, "linux-tools/6.8/usbip attach")
    assert "casa_cabo=no_runner" in sonda


def test_o_apt_ganha_indice_novo_antes_do_install_do_produto(tmp_path: Path) -> None:
    chamadas, _ = _rodar(tmp_path)
    assert chamadas.count("sudo -n apt-get update") == 1
    assert _indice(chamadas, "apt-get update") < _indice(chamadas, "timeout 1500 ./install.sh")
    assert "timeout 1500 ./install.sh --yes --no-proton-pin" in chamadas


def test_o_apt_atualiza_uma_vez_so_antes_de_todo_apt_get_install(tmp_path: Path) -> None:
    chamadas, _ = _rodar(tmp_path, com_usbip=False)
    assert chamadas.count("sudo -n apt-get update") == 1
    instala = [i for i, c in enumerate(chamadas) if "apt-get install" in c]
    assert instala, chamadas
    assert _indice(chamadas, "apt-get update") < min(instala)
    assert _indice(chamadas, "apt-get update") < _indice(chamadas, "timeout 1500 ./install.sh")


def test_o_banco_so_enxerga_os_binarios_de_apoio_e_os_dubles(tmp_path: Path) -> None:
    ambiente = _ferramentas(tmp_path, com_usbip=True)
    assert ambiente["PATH"] == str(tmp_path / "bin")
    esperado = {*_DE_APOIO, *_DUBLES, "python3"}
    assert {p.name for p in (tmp_path / "bin").iterdir()} == esperado
    assert {"sudo", "systemctl"} <= set(_DUBLES), "os que tocam o sistema são dublês"


def test_o_apt_do_fluxo_tem_o_prazo_antes_do_banco_de_prova() -> None:
    passos = yaml.safe_load(FLUXO.read_text(encoding="utf-8"))["jobs"]["rodada"]["steps"]
    nomes = [str(p.get("name", "")) for p in passos]
    prazo = next(i for i, n in enumerate(nomes) if n.startswith("Prazo do apt"))
    banco = next(i for i, n in enumerate(nomes) if n.startswith("O banco de prova"))
    assert prazo < banco
    assert "80-prazo" in passos[prazo]["run"]
    assert "scripts/banco_de_prova/sonda.sh" in passos[banco]["run"]


def test_o_script_diz_o_device_e_um_update_so() -> None:
    fonte = SONDA.read_text(encoding="utf-8")
    assert '"${usbipd}" --device' in fonte
    assert fonte.count("apt-get update") == 1
