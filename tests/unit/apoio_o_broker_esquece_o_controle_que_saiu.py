from __future__ import annotations

import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from hefesto_dualsense4unix.broker import hidraw_broker as hb
from hefesto_dualsense4unix.broker.hidraw_broker import (
    BrokerState,
    FsAclOps,
    encode_access_acl,
)

UID = os.getuid()
ACL = "system.posix_acl_access"
MAC_DO_ADAPTADOR = "aa:bb:cc:00:00:01"


@dataclass
class Aparelho:
    base: str
    hid: str
    hid_dir: Path
    entradas: list[Path]


class Mesa:
    def __init__(self, raiz: Path) -> None:
        self.raiz = raiz
        self.dev = raiz / "dev"
        self.dev_input = self.dev / "input"
        self.sys_hidraw = raiz / "sys" / "class" / "hidraw"
        self.sys_input = raiz / "sys" / "class" / "input"
        self.bluetooth = raiz / "sys" / "class" / "bluetooth"
        for pasta in (self.dev_input, self.sys_hidraw, self.sys_input):
            pasta.mkdir(parents=True, exist_ok=True)
        (self.bluetooth / "hci0").mkdir(parents=True)
        (self.bluetooth / "hci0" / "address").write_text(
            MAC_DO_ADAPTADOR + "\n", encoding="ascii"
        )
        self._seq = 0x06
        self.aparelhos: dict[str, Aparelho] = {}

    def no(self, base: str) -> str:
        return str(self.dev / base)

    def nascer(self, base: str, tipo: str, n: int, *, aberto: bool = False) -> Aparelho:
        seq = self._seq
        self._seq += 1
        uhid = self.raiz / "sys" / "devices" / "virtual" / "misc" / "uhid"
        usb = self.raiz / "sys" / "devices" / "pci0000:00" / "usb1" / f"1-{n}" / f"1-{n}:1.3"
        if tipo == "radio":
            bus, vendor, produto, topo = "0005", "054C", "0CE6", uhid
            extra = f"HID_PHYS={MAC_DO_ADAPTADOR}\nHID_UNIQ=e8:47:3a:00:00:{n:02x}\n"
        elif tipo == "cabo":
            bus, vendor, produto, topo, extra = "0003", "054C", "0CE6", usb, ""
        elif tipo == "edge":
            bus, vendor, produto, topo, extra = "0003", "054C", "0DF2", usb, ""
        elif tipo == "pad":
            bus, vendor, produto, topo = "0003", "054C", "0DF2", uhid
            extra = f"HID_PHYS=hefesto-vpad-p{n}\nHID_UNIQ=02:fe:00:00:00:{n:02x}\n"
        elif tipo == "teclado":
            bus, vendor, produto, topo = "0005", "3554", "FA09", uhid
            extra = f"HID_PHYS={MAC_DO_ADAPTADOR}\nHID_UNIQ=e8:47:3a:00:01:{n:02x}\n"
        else:  # pragma: no cover
            raise ValueError(tipo)
        hid = f"{bus}:{vendor}:{produto}.{seq:04X}"
        hid_dir = topo / hid
        hid_dir.mkdir(parents=True)
        (hid_dir / "uevent").write_text(
            f"DRIVER=x\nHID_ID={bus}:0000{vendor}:0000{produto}\nHID_NAME=x\n{extra}",
            encoding="ascii",
        )
        classe = self.sys_hidraw / base
        classe.mkdir()
        (classe / "dev").write_text("0:0\n", encoding="ascii")
        (classe / "device").symlink_to(hid_dir)
        do_jogo = tipo in ("pad", "teclado")
        self._criar_no(self.dev / base, aberto=aberto or do_jogo)
        inputs: list[tuple[str, tuple[str, ...]]]
        if tipo == "teclado":
            inputs = [("Teclado", (f"event{seq}0",))]
        else:
            nome = "DualSense Wireless Controller"
            if tipo == "pad":
                nome = f"{nome} (Hefesto P{n})"
            inputs = [
                (nome, (f"event{seq}0", f"js{seq}0")),
                (f"{nome} Motion Sensors", (f"event{seq}1", f"js{seq}1")),
                (f"{nome} Touchpad", (f"event{seq}2",)),
                (f"{nome} Headset Jack", (f"event{seq}3",)),
            ]
        entradas: list[Path] = []
        for i, (nome_do_input, filhos) in enumerate(inputs):
            d = hid_dir / "input" / f"input{seq}{i}"
            d.mkdir(parents=True)
            (d / "name").write_text(nome_do_input + "\n", encoding="utf-8")
            for filho in filhos:
                (d / filho).mkdir()
                (d / filho / "dev").write_text("0:0\n", encoding="ascii")
                (self.sys_input / filho).symlink_to(d / filho)
                no = self.dev_input / filho
                self._criar_no(no, aberto=aberto or do_jogo)
                entradas.append(no)
        aparelho = Aparelho(base, hid, hid_dir, entradas)
        self.aparelhos[base] = aparelho
        return aparelho

    @staticmethod
    def _criar_no(caminho: Path, *, aberto: bool) -> None:
        caminho.write_text("", encoding="ascii")
        if aberto:
            caminho.chmod(0o660)
            os.setxattr(caminho, ACL, encode_access_acl(UID))
        else:
            caminho.chmod(0o600)

    def sair(self, base: str) -> None:
        aparelho = self.aparelhos.pop(base)
        shutil.rmtree(self.sys_hidraw / base)
        (self.dev / base).unlink()
        for no in aparelho.entradas:
            (self.sys_input / no.name).unlink()
            no.unlink()
        shutil.rmtree(aparelho.hid_dir)

    def trocar(self, base: str, tipo: str, n: int, *, aberto: bool = False) -> Aparelho:
        self.sair(base)
        return self.nascer(base, tipo, n, aberto=aberto)

    def emudecer(self, base: str) -> None:
        enlace = self.sys_hidraw / base / "device"
        enlace.unlink()
        enlace.write_text("", encoding="ascii")

    def ops(self) -> _Gravador:
        return _Gravador(
            sys_class_hidraw=str(self.sys_hidraw),
            dev_input_root=str(self.dev_input),
            sys_class_input=str(self.sys_input),
            sys_class_bluetooth=str(self.bluetooth),
        )


class _StatQueAceitaArquivo(ModuleType):
    def __init__(self) -> None:
        super().__init__("stat")

    def __getattr__(self, nome: str) -> Any:
        return getattr(stat, nome)

    @staticmethod
    def S_ISCHR(modo: int) -> bool:  # noqa: N802
        return stat.S_ISCHR(modo) or stat.S_ISREG(modo)


class _Gravador(FsAclOps):
    _e_char_device = staticmethod(stat.S_ISREG)

    def __init__(self, **kw: Any) -> None:
        super().__init__(**kw)
        self.chamadas: list[tuple[str, str]] = []

    def hide(self, node: str, base: str) -> None:
        self.chamadas.append(("hide", base))
        super().hide(node, base)

    def restore(self, node: str, base: str, uid: int) -> None:
        self.chamadas.append(("restore", base))
        super().restore(node, base, uid)

    def fechar_entradas(self, base: str) -> tuple[list[str], list[str]]:
        self.chamadas.append(("fechar_entradas", base))
        return super().fechar_entradas(base)

    def abrir_entradas(self, base: str, uid: int) -> tuple[list[str], list[str]]:
        self.chamadas.append(("abrir_entradas", base))
        return super().abrir_entradas(base, uid)


@pytest.fixture
def mesa(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Mesa:
    sonda = tmp_path / "sonda-de-acl"
    sonda.write_text("", encoding="ascii")
    try:
        os.setxattr(sonda, ACL, encode_access_acl(UID))
    except OSError as exc:  # pragma: no cover
        pytest.skip(f"o fs de teste não guarda ACL POSIX: {exc}")
    finally:
        sonda.unlink()
    monkeypatch.setattr(hb, "stat_mod", _StatQueAceitaArquivo())
    return Mesa(tmp_path)


Diario = list[tuple[str, dict[str, Any]]]


def _estado(
    mesa: Mesa, *, ops: Any | None = None, no_nasce_fechado: bool = True
) -> tuple[BrokerState, Any, Diario]:
    diario: Diario = []
    ops = mesa.ops() if ops is None else ops
    st = BrokerState(
        allowed_uid=UID,
        ops=ops,
        dev_root=str(mesa.dev),
        sys_class_hidraw=str(mesa.sys_hidraw),
        sys_class_bluetooth=str(mesa.bluetooth),
        dev_input_root=str(mesa.dev_input),
        sys_class_input=str(mesa.sys_input),
        log=lambda evento, **campos: diario.append((evento, campos)),
        sleep_fn=lambda _s: None,
        no_nasce_fechado=no_nasce_fechado,
    )
    return st, ops, diario


def _retrato(caminho: Path) -> tuple[int, bytes | None]:
    modo = stat.S_IMODE(caminho.stat().st_mode)
    try:
        acl: bytes | None = os.getxattr(caminho, ACL)
    except OSError:
        acl = None
    return modo, acl


