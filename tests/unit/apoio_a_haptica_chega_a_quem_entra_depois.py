from __future__ import annotations

import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar

import pytest

from hefesto_dualsense4unix.daemon.subsystems import alto_falante as mod
from hefesto_dualsense4unix.integrations import alto_falante_bt as af
from hefesto_dualsense4unix.integrations import audio_ks_dualsense as ks
from hefesto_dualsense4unix.integrations import endpoint_de_haptica as eh
from hefesto_dualsense4unix.integrations import usb_pai
from hefesto_dualsense4unix.integrations.haptica_do_cabo import (
    HapticaDoCabo,
    chave_do_aparelho,
)
from tests.unit import pactl_json_de_mentira as pj
from tests.unit import porta_de_mentira as porta
from tests.unit.udev_de_mentira import usec_pela_pasta

RAIZ = Path(__file__).resolve().parents[2]

_P1, _P2, _P3, _P4 = (f"aa:bb:cc:00:00:0{n}" for n in (1, 2, 3, 4))

_SONY = {"device.bus": "usb", "device.vendor.id": "054c", "device.product.id": "0ce6"}


def _aparelho(
    sysfs: Path, nome: str, *, vid: str, pid: str, devnum: int, placa: bool = False,
    onde: str = "pci0000:00",
) -> Path:
    real = sysfs / "devices" / onde / "usb3" / nome
    interface = real / f"{nome}:1.0"
    interface.mkdir(parents=True)
    (interface / "uevent").write_text("DEVTYPE=usb_interface\n", encoding="utf-8")
    if placa:
        (interface / "sound" / "card2").mkdir(parents=True)
    for arquivo, valor in (
        ("idVendor", vid), ("idProduct", pid), ("busnum", "3"), ("devnum", str(devnum)),
    ):
        (real / arquivo).write_text(f"{valor}\n", encoding="utf-8")
    atalhos = sysfs / "bus" / "usb" / "devices"
    atalhos.mkdir(parents=True, exist_ok=True)
    (atalhos / nome).symlink_to(real)
    return real


def _sysfs(tmp_path: Path, *, portas: int, no_cabo: int = 0) -> Path:
    sysfs = tmp_path / "sys"
    for i in range(portas):
        _aparelho(
            sysfs, f"3-{i + 1}", vid="054c", pid="0ce6", devnum=10 + i, onde="platform/vhci_hcd.0"
        )
    for i in range(no_cabo):
        _aparelho(sysfs, f"3-{8 - i}", vid="054c", pid="0ce6", devnum=28 + i, placa=True)
    return sysfs


def _caminho_da_placa(nome_do_aparelho: str) -> str:
    return f"/devices/pci0000:00/usb3/{nome_do_aparelho}/{nome_do_aparelho}:1.0/sound/card2"


_PLACA = (
    "alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Wireless_Controller"
    "-00{n}.HiFi__Speaker__sink"
)


def _props_do_argumento(argumento: str) -> dict[str, str]:
    valor = argumento.split("=", 1)[1]
    miolo = valor[1:-1] if valor.startswith('"') and valor.endswith('"') else valor.split(" ", 1)[0]
    campos: dict[str, str] = {}
    for pedaco in shlex.split(miolo):
        chave, igual, resto = pedaco.partition("=")
        if igual:
            campos[chave] = resto
    return campos


class _Servidor:
    def __init__(self) -> None:
        self.sinks: dict[int, dict[str, Any]] = {}
        self.modulos: dict[str, str] = {}
        self.fluxos: dict[int, dict[str, Any]] = {}
        self.volumes: dict[int, list[str]] = {}
        self.jogo_em: set[str] = set()
        self.cargas: list[str] = []
        self.quedas: list[str] = []
        self._n = 100

    def _proximo(self) -> int:
        self._n += 1
        return self._n


    def placa(self, nome: str, caminho: str) -> int:
        indice = self._proximo()
        self.sinks[indice] = {
            "nome": nome, "props": {**_SONY, "sysfs.path": caminho}, "canais": 4, "mid": None,
        }
        return indice

    def modulo_herdado(self, nome: str, caminho: str) -> str:
        props = " ".join(f"{k}={v}" for k, v in {**_SONY, "sysfs.path": caminho}.items())
        resposta = self(["pactl", "load-module", "module-null-sink", f"sink_name={nome}",
                         "channels=4", f'sink_properties="{props}"'])
        assert resposta
        self.cargas.clear()
        return resposta.strip()


    def laco_toca(self, chave: str, destino: str) -> None:
        self.fluxos[self._proximo()] = {
            "sink": int(destino), "nome": f"output.hefesto-haptica-do-cabo-{chave}",
        }

    def laco_sai(self, chave: str) -> None:
        self.fluxos = {
            i: f for i, f in self.fluxos.items()
            if f["nome"] != f"output.hefesto-haptica-do-cabo-{chave}"
        }

    def fluxo_do_laco(self, uniq: str) -> int:
        (indice,) = [
            i for i, f in self.fluxos.items()
            if f["nome"] == f"output.hefesto-haptica-do-cabo-{_chave(uniq)}"
        ]
        return indice


    def do_nome(self, nome: str) -> list[dict[str, Any]]:
        return [s for s in self.sinks.values() if s["nome"] == nome]

    def indice(self, nome: str) -> int:
        (achado,) = [i for i, s in self.sinks.items() if s["nome"] == nome]
        return achado

    def nossos(self) -> list[str]:
        return sorted(s["nome"] for s in self.sinks.values() if eh.MARCA_DO_NOME in s["nome"])


    def __call__(self, argv: list[str]) -> str | None:
        a = list(argv)
        if a[:2] == ["pactl", "info"]:
            return "Server Name: PulseAudio (on PipeWire 1.2.7)\n"
        if a[:2] == ["pactl", "load-module"]:
            nome = next((x.split("=", 1)[1] for x in a if x.startswith("sink_name=")), "")
            if not nome or len(nome) > eh.MAX_NOME:
                return None
            canais = int(next((x.split("=", 1)[1] for x in a if x.startswith("channels=")), "2"))
            props = next(
                (_props_do_argumento(x) for x in a if x.startswith("sink_properties=")), {}
            )
            mid = str(self._proximo())
            self.modulos[mid] = " ".join(a[3:])
            self.sinks[self._proximo()] = {
                "nome": nome, "props": props, "canais": canais, "mid": mid,
            }
            self.cargas.append(nome)
            return f"{mid}\n"
        if a[:2] == ["pactl", "unload-module"]:
            mid = a[2]
            if mid not in self.modulos:
                return None
            del self.modulos[mid]
            saem = {i for i, s in self.sinks.items() if s["mid"] == mid}
            self.sinks = {i: s for i, s in self.sinks.items() if i not in saem}
            self.fluxos = {i: f for i, f in self.fluxos.items() if f["sink"] not in saem}
            self.quedas.append(mid)
            return ""
        if a[:4] == ["pactl", "list", "short", "modules"]:
            return "\n".join(f"{m}\tmodule-null-sink\t{arg}\t" for m, arg in self.modulos.items())
        if a[:4] in (["pactl", "list", "short", "sinks"], ["pactl", "list", "sinks", "short"]):
            return "\n".join(
                f"{i}\t{s['nome']}\tPipeWire\tfloat32le {s['canais']}ch 48000Hz\tIDLE"
                for i, s in self.sinks.items()
            )
        if pj.e_lista_json(a, "sinks"):
            return pj.texto(*(
                pj.no(i, s["nome"], estado="IDLE", formato=f"float32le {s['canais']}ch 48000Hz",
                      props=s["props"])
                for i, s in self.sinks.items()))
        if a[:4] in (
            ["pactl", "list", "short", "sink-inputs"], ["pactl", "list", "sink-inputs", "short"]
        ):
            linhas = [
                f"9{i}\t{i}\t42\tprotocol-native.c\tfloat32le 4ch 48000Hz"
                for i, s in self.sinks.items() if s["nome"] in self.jogo_em
            ]
            linhas += [
                f"{i}\t{f['sink']}\t77\tPipeWire\tfloat32le 4ch 48000Hz"
                for i, f in self.fluxos.items()
            ]
            return "\n".join(linhas)
        if pj.e_lista_json(a, "sink-inputs"):
            jogo = [
                pj.fluxo(int(f"9{i}"), i, props={"application.name": "jogo"}, cliente="42")
                for i, s in self.sinks.items() if s["nome"] in self.jogo_em
            ]
            return pj.texto(*jogo, *(
                pj.fluxo(i, f["sink"], props={"node.name": f["nome"]})
                for i, f in self.fluxos.items()))
        if a[:4] == ["pactl", "list", "short", "clients"]:
            return "42\tprotocol-native.c\tjogo\n77\tPipeWire\tpw-loopback\n"
        if a[:2] == ["pactl", "set-sink-input-volume"]:
            indice = int(a[2])
            if indice not in self.fluxos or not pj.o_pactl_aceita_os_volumes(a[3:]):
                return None
            self.volumes[indice] = a[3:]
            return ""
        return ""


class _Lacos:
    def __init__(self, servidor: _Servidor) -> None:
        self.servidor = servidor
        self.vivos: dict[str, dict[str, Any]] = {}
        self.ligacoes: list[tuple[str, str, str, int, str]] = []

    def esta_ligado(self, chave: str) -> bool:
        return chave in self.vivos

    def ligar(self, chave: str, *, captura: str, destino: str = "", canais: int = 1,
              mapa: str = "[ MONO ]") -> bool:
        if chave in self.vivos:
            return True
        self.vivos[chave] = {"captura": captura, "destino": destino}
        self.ligacoes.append((chave, captura, destino, canais, mapa))
        self.servidor.laco_toca(chave, destino)
        return True

    def desligar(self, chave: str) -> bool:
        if self.vivos.pop(chave, None) is None:
            return False
        self.servidor.laco_sai(chave)
        return True


class _PonteDeMentira:
    criadas: ClassVar[list[Any]] = []

    def __init__(self, **kw: Any) -> None:
        self.uniq = kw["uniq"]
        self.kw = kw
        self.motivo = ""
        self.desceu = False
        self.saiu = False
        _PonteDeMentira.criadas.append(self)

    def subir(self) -> bool:
        return True

    def descer(self, **_: Any) -> bool:
        self.desceu = True
        return True

    def esta_de_pe(self) -> bool:
        return not self.desceu

    def a_haptica_saiu(self) -> bool:
        self.saiu = self.esta_de_pe() and (
            self.saiu or (self.leva and self.kw["pede_vibracao"]())
        )
        return self.saiu

    @property
    def leva(self) -> bool:
        leva = self.kw.get("leva_a_haptica", False)
        return bool(leva() if callable(leva) else leva)


@dataclass
class _Controle:
    uniq: str
    transporte: str
    caminho: str = "/dev/hidraw9"


@dataclass
class _Mesa:
    sub: Any
    servidor: _Servidor
    lacos: _Lacos
    sysfs: Path
    assentos: dict[str, int] = field(default_factory=dict)
    placas: dict[str, str] = field(default_factory=dict)
    lidos: list[tuple[str, str]] = field(default_factory=list)

    def volta(self, *controles: _Controle) -> None:
        self.sub._casar_as_pontes(list(controles))

    def registro(self) -> list[ks.Controle]:
        udev = usec_pela_pasta(self.sysfs / "udev")
        return ks.controles_do_registro(self.sysfs, udev, self.servidor)


@pytest.fixture
def mesa(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> _Mesa:
    from hefesto_dualsense4unix.integrations import haptica_do_cabo
    from hefesto_dualsense4unix.integrations import hidraw_broker_client as broker

    _PonteDeMentira.criadas = []
    servidor = _Servidor()
    lacos = _Lacos(servidor)
    sysfs = _sysfs(tmp_path, portas=4)
    sub = mod.AltoFalanteSubsystem(gerenciador=None, fonte_de_controles=list)
    sub._cabo = HapticaDoCabo(lacos=lacos, conferir=lambda _no: None)
    m = _Mesa(sub=sub, servidor=servidor, lacos=lacos, sysfs=sysfs)
    monkeypatch.setattr(af, "_rodar", servidor)
    monkeypatch.setattr(haptica_do_cabo, "PASSAGEM_DO_PORTAO_S", 0.0)
    (sysfs / "class" / "hidraw").mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(usb_pai, "RAIZ_HIDRAW", str(sysfs / "class" / "hidraw"))
    porta.todo_pad_tem_porta(monkeypatch)
    monkeypatch.setattr(af, "PonteDeSomPorRadio", _PonteDeMentira)
    monkeypatch.setattr(af, "garantir_a_placa_cheia", lambda *_a, **_k: False)
    monkeypatch.setattr(af, "sink_do_controle", lambda uniq, *_a, **_k: m.placas.get(uniq, ""))

    def _fonte(no: str, **kw: Any) -> tuple[Any, Any, str]:
        m.lidos.append((no, str(kw.get("papel", ""))))
        return (lambda _n: b""), f"gravador:{no}", ""

    monkeypatch.setattr(af, "fonte_do_monitor_do_no", _fonte)
    monkeypatch.setattr(broker, "abrir_hidraw", lambda no, **_: type("N", (), {"fd": 7})())
    monkeypatch.setattr(mod.AltoFalanteSubsystem, "_ha_jogo_aberto", lambda self: False)
    monkeypatch.setattr(
        mod.AltoFalanteSubsystem, "numero_do_assento", lambda self, u: m.assentos.get(u)
    )
    return m


def _chave(uniq: str) -> str:
    return chave_do_aparelho(eh.marca_do_aparelho(uniq))


def _ancora_do_aparelho(servidor: _Servidor, uniq: str) -> str:
    (no,) = servidor.do_nome(eh.nome_do_endpoint(uniq))
    return str(no["props"]["sysfs.path"])


def _instancias(controles: list[ks.Controle]) -> set[str]:
    texto = ks.texto_novo("WINE REGISTRY Version 2\n", controles, 1)
    return set(re.findall(r"HEFESTOKS&\d{3}&\d{3}&\d", texto))


def _hidraw_do_cabo(sysfs: Path, uniq: str, aparelho: str, pid: str = "0ce6") -> None:
    real = sysfs / "devices" / "pci0000:00" / "usb3" / aparelho
    hid = real / f"{aparelho}:1.3" / f"0003:054C:{pid.upper()}.{len(uniq):04X}"
    hid.mkdir(parents=True, exist_ok=True)
    (hid / "uevent").write_text(
        f"HID_ID=0003:0000054C:0000{pid.upper()}\nHID_UNIQ={uniq}\n"
        f"HID_PHYS=usb-0000:00:14.0-{aparelho}/input3\n",
        encoding="utf-8",
    )
    classe = sysfs / "class" / "hidraw"
    classe.mkdir(parents=True, exist_ok=True)
    if any((no / "device").resolve() == hid.resolve() for no in classe.iterdir()):
        return
    no = classe / f"hidraw{len(list(classe.iterdir())) + 20}"
    no.mkdir()
    (no / "device").symlink_to(hid)


def _no_cabo(mesa: _Mesa, uniq: str, lugar: int, aparelho: str, devnum: int) -> _Controle:
    if not (mesa.sysfs / "bus" / "usb" / "devices" / aparelho).exists():
        _aparelho(mesa.sysfs, aparelho, vid="054c", pid="0ce6", devnum=devnum, placa=True)
    _hidraw_do_cabo(mesa.sysfs, uniq, aparelho)
    placa = _PLACA.format(n="" if lugar == 1 else f".{lugar}")
    mesa.servidor.placa(placa, _caminho_da_placa(aparelho))
    mesa.placas[uniq] = placa
    mesa.assentos[uniq] = lugar
    return _Controle(uniq, "usb")


@dataclass
class _Partida:
    vaga: Any
    aberto: bool = True


@pytest.fixture
def partida(mesa: _Mesa, monkeypatch: pytest.MonkeyPatch) -> _Partida:
    from hefesto_dualsense4unix.integrations import pad_usb, uhid_gamepad

    jogo = _Partida(vaga=uhid_gamepad._GadgetsEstacionados())
    monkeypatch.setattr(pad_usb, "_INTERFACE_DO_APARELHO", {})
    monkeypatch.setattr(uhid_gamepad, "_GADGETS_ESTACIONADOS", jogo.vaga)
    monkeypatch.setattr(uhid_gamepad, "_GADGET_VARRE_S", 3600.0)
    monkeypatch.setattr(uhid_gamepad, "JOGO_ABERTO", lambda: jogo.aberto)
    monkeypatch.setattr(mod.AltoFalanteSubsystem, "_ha_jogo_aberto", lambda self: jogo.aberto)
    return jogo


