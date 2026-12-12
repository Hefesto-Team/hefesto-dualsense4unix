from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import bluez_dbus as bd
from hefesto_dualsense4unix.integrations import diario_do_radio
from tests.unit.apoio_a_captura_nao_acorda_o_portal_antes_da_sessao import (
    _ATIVADOR,
    _CONFIG,
    _SERVICO,
    Atendente,
)

RAIZ = Path(__file__).resolve().parents[2]

_ADAPTADOR = "/org/bluez/hci9"
_ENDERECO = "AA:BB:CC:00:00:11"
_FILHOS = {"/": "org", "/org": "bluez", "/org/bluez": "hci9"}

_ha_o_barramento = pytest.mark.skipif(
    shutil.which("dbus-daemon") is None or shutil.which("busctl") is None,
    reason="sem dbus-daemon ou sem busctl, não há barramento particular")


def _executavel(arquivo: Path, corpo: str) -> None:
    arquivo.write_text(f"#!/usr/bin/env bash\n{corpo}", encoding="utf-8")
    arquivo.chmod(0o755)


class Banca:
    def __init__(self, pasta: Path) -> None:
        self.pasta = pasta
        servicos = pasta / "ativaveis"
        servicos.mkdir()
        self.marca = pasta / "ativacoes"
        ativador = pasta / "ativador.sh"
        ativador.write_text(_ATIVADOR.format(contagem=self.marca), encoding="utf-8")
        (servicos / "org.bluez.service").write_text(
            _SERVICO.format(nome=bd.SERVICO, ativador=ativador), encoding="utf-8")
        config = pasta / "barramento.conf"
        config.write_text(_CONFIG.format(soquete=pasta / "barramento", servicos=servicos),
                          encoding="utf-8")
        self._processo = subprocess.Popen(
            ["dbus-daemon", "--config-file", str(config), "--print-address", "--nofork",
             "--nopidfile"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        assert self._processo.stdout is not None
        self.endereco = self._processo.stdout.readline().strip()
        assert self.endereco, "o dbus-daemon particular não disse o endereço"
        self.binarios = pasta / "bin"
        self.binarios.mkdir()
        real = shutil.which("busctl")
        _executavel(self.binarios / "busctl", f'exec "{real}" --address="{self.endereco}" "$@"\n')
        _executavel(self.binarios / "id", "echo 0\n")
        _executavel(self.binarios / "logger", "exit 0\n")
        _executavel(self.binarios / "sleep", "exit 0\n")
        _executavel(self.binarios / "journalctl", "exit 0\n")
        _executavel(self.binarios / "systemctl", "exit 0\n")
        for ausente in ("btmgmt", "hciconfig", "hcitool", "bluetoothctl"):
            _executavel(self.binarios / ausente, "exit 1\n")
        for nome in ("sys/hci9", "hid", "usb", "hdrv", "udrv", "rebind", "lib/AA:BB:CC:00:00:11"):
            (pasta / nome).mkdir(parents=True)
        bond = pasta / "lib" / _ENDERECO / "AA:BB:CC:00:00:22"
        bond.mkdir()
        (bond / "info").write_text(
            "[General]\nName=Pro Controller\n"
            "Services=00001124-0000-1000-8000-00805f9b34fb;\n", encoding="utf-8")

    def ativacoes(self) -> int:
        if not self.marca.exists():
            return 0
        return len(self.marca.read_text(encoding="utf-8").splitlines())

    def ambiente(self) -> dict[str, str]:
        pasta = self.pasta
        ambiente = {
            **os.environ,
            "PATH": f"{self.binarios}{os.pathsep}{os.environ['PATH']}",
            "HEFESTO_BT_BIN": str(self.binarios),
            "HEFESTO_BT_LOG_DEST": "none",
            "HEFESTO_BT_SRC": str(pasta / "lib"),
            "HEFESTO_BT_LIB": str(pasta / "lib"),
            "HEFESTO_BT_STAMP_DIR": str(pasta / "stamps"),
            "HEFESTO_SYS_BLUETOOTH": str(pasta / "sys"),
            "HEFESTO_HIDRAW_ROOT": str(pasta / "hid"),
            "HEFESTO_HID_DEVICES_DIR": str(pasta / "hid"),
            "HEFESTO_HID_DRIVERS_DIR": str(pasta / "hdrv"),
            "HEFESTO_USB_DEVICES_DIR": str(pasta / "usb"),
            "HEFESTO_USB_DRIVERS_DIR": str(pasta / "udrv"),
            "HEFESTO_REBIND_STAMP_DIR": str(pasta / "rebind"),
            "HEFESTO_RADIO_TRAVA": str(pasta / "radio.lock"),
            "HEFESTO_RADIO_DIARIO_ROOT": str(pasta / "diario.jsonl"),
        }
        ambiente.pop("SUDO_UID", None)
        ambiente.pop("SUDO_USER", None)
        return ambiente

    def rodar(
        self, script: Path, *argumentos: str, entrada: str = ""
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["bash", str(script), *argumentos], capture_output=True, text=True,
                              input=entrada, timeout=60, check=False, env=self.ambiente())

    def fechar(self) -> None:
        self._processo.terminate()
        self._processo.wait(timeout=5)


class BluezDePe(Atendente):
    def __init__(self, endereco: str) -> None:
        super().__init__(endereco, bd.SERVICO)

    def responder(self, mensagem: Any) -> None:
        from jeepney import HeaderFields, new_method_return

        campos = mensagem.header.fields
        metodo = campos.get(HeaderFields.member)
        if metodo == "Introspect":
            filho = _FILHOS.get(campos.get(HeaderFields.path, ""), "")
            no = f'<node name="{filho}"/>' if filho else ""
            self._conexao.send(new_method_return(mensagem, "s", (f"<node>{no}</node>",)))
        elif metodo == "Get":
            self._conexao.send(new_method_return(mensagem, "v", (("s", _ENDERECO),)))
        else:
            objetos = {_ADAPTADOR: {bd.ADAPTADOR: {"Address": ("s", _ENDERECO)}}}
            self._conexao.send(new_method_return(mensagem, "a{oa{sa{sv}}}", (objetos,)))


@pytest.fixture
def banca(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Banca]:
    monkeypatch.setenv(diario_do_radio.ENV_TRAVA, str(tmp_path / "radio.lock"))
    monkeypatch.setenv(diario_do_radio.ENV_DIARIO, str(tmp_path / "radio-diario.jsonl"))
    viva = Banca(tmp_path)
    monkeypatch.setenv("PATH", f"{viva.binarios}{os.pathsep}{os.environ['PATH']}")
    try:
        yield viva
    finally:
        viva.fechar()


