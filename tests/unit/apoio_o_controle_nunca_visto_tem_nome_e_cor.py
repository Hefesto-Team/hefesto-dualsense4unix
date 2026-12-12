from __future__ import annotations

import pathlib
import sys
import zlib
from typing import Any


RAIZ = pathlib.Path(__file__).resolve().parents[2]
INTERFACE = RAIZ / "src" / "hefesto_dualsense4unix" / "interface"


for _caminho in (str(RAIZ / "src"), str(INTERFACE)):
    if _caminho not in sys.path:
        sys.path.insert(0, _caminho)

from hefesto_dualsense4unix.integrations import cor_do_plastico as cp
from hefesto_dualsense4unix.interface import mesa_viva


_SEMENTE_DO_APARELHO = 0x53

_BUS = {"usb": "0003", "bt": "0005"}
_PID = {"ds": "0CE6", "edge": "0DF2"}

NAO_SEI = mesa_viva.COR_DESCONHECIDA

_LER_DE_VERDADE = cp.ler_identidade_pelo_cabo


class Aparelhos:
    def __init__(self, controles: list[tuple[str, str, str, str]]) -> None:
        self.controles = controles
        self.nos: dict[str, dict[str, str]] = {}
        self.pais: dict[str, str] = {}
        self.por_caminho: dict[str, tuple[str, str]] = {}
        self.bytes_enviados: list[tuple[str, bytes]] = []
        for i, (uniq, transporte, modelo, codigo) in enumerate(controles):
            no = f"hidraw{i}"
            self.nos[no] = {
                "HID_ID": f"{_BUS[transporte]}:0000054C:0000{_PID[modelo]}",
                "HID_UNIQ": uniq,
                "HID_PHYS": uniq if transporte == "bt" else "usb-0000:00:14.0-3/input3",
            }
            self.pais[no] = (
                f"/sys/devices/virtual/misc/uhid/0005:054C:{_PID[modelo]}.00{i}"
                if transporte == "bt"
                else f"/sys/devices/pci0000:00/0000:00:14.0/usb3/3-3/3-3:1.3/"
                f"0003:054C:{_PID[modelo]}.00{i}"
            )
            self.por_caminho[f"/dev/{no}"] = (transporte, codigo)
        vpad = f"hidraw{len(controles)}"
        self.nos[vpad] = {"HID_ID": "0003:0000054C:00000DF2",
                          "HID_UNIQ": "02:fe:00:00:00:01", "HID_PHYS": "hefesto-vpad"}
        self.pais[vpad] = "/sys/devices/virtual/misc/uhid/0003:054C:0DF2.0099"

    def listar(self, _raiz: str) -> list[str]:
        return sorted(self.nos)

    def ler(self, caminho: str) -> str:
        no = pathlib.Path(caminho).parts[-3]
        return "\n".join(f"{k}={v}" for k, v in self.nos.get(no, {}).items())

    def resolver(self, caminho: str) -> str:
        return self.pais[pathlib.Path(caminho).parts[-2]]

    def perguntar(self, caminho: str, pedido: bytes) -> bytes | None:
        cp.conferir_pedido(pedido)
        self.bytes_enviados.append((caminho, pedido))
        transporte, codigo = self.por_caminho[caminho]
        corte = len(pedido) - cp.TAMANHO_DO_CRC
        assinado = any(pedido[corte:])
        if transporte == "bt":
            crc = zlib.crc32(bytes([_SEMENTE_DO_APARELHO]) + pedido[:corte]) & 0xFFFFFFFF
            if not assinado or pedido[corte:] != crc.to_bytes(4, "little"):
                return None
        elif assinado:
            return None
        serial = f"AB1C{codigo}Q0000000000"
        resposta = bytearray(cp.TAMANHO_DO_FEATURE)
        resposta[0:4] = bytes([cp.FEATURE_RESPOSTA, 1, 19, 2])
        resposta[4:4 + 17] = serial.encode("ascii")
        return bytes(resposta)

    def identidade(self, uniq: str) -> cp.IdentidadeDeFabrica:
        return _LER_DE_VERDADE(
            uniq, raiz="/sys/class/hidraw", listar=self.listar, ler=self.ler,
            perguntar=self.perguntar, resolver=self.resolver)


def _estado(controles: list[tuple[str, str, str, str]]) -> dict[str, Any]:
    return {"controllers": [
        {"uniq": uniq, "player": i, "player_slot": i, "index": i - 1, "connected": True,
         "is_primary": i == 1, "battery_pct": 80, "transport": transporte,
         "vpad_backend": "uhid", "lightbar_rgb": [0, 0, 255], "lightbar_on": True,
         "lightbar_source": "perfil",
         "inputs": {"lx": 128, "ly": 128, "rx": 128, "ry": 128, "l2_raw": 0,
                    "r2_raw": 0, "buttons": []}}
        for i, (uniq, transporte, _modelo, _codigo) in enumerate(controles, start=1)
    ], "output_target_index": None}


def _mesa(aparelhos: Aparelhos) -> list[dict[str, Any]]:
    estado = _estado(aparelhos.controles)
    leitor = mesa_viva.LeitorDeCor(leitor=aparelhos.identidade)
    leitor.esquecer_ausentes({c["uniq"] for c in estado["controllers"]})
    for uniq in leitor.pendentes(estado["controllers"]):
        leitor.perguntar(uniq)
    return mesa_viva.mesa_do_estado(estado, leitor.conhecidos())


_VIZINHOS = [("ds", "02"), ("ds", "05"), ("ds", "04")]


def _mesa_com(caso_modelo: str, caso_codigo: str, transporte: str, posicao: int) -> Aparelhos:
    controles: list[tuple[str, str, str, str]] = []
    vizinhos = iter(_VIZINHOS)
    for p in range(1, 5):
        uniq = f"aa:bb:cc:00:00:0{p}"
        if p == posicao:
            controles.append((uniq, transporte, caso_modelo, caso_codigo))
        else:
            modelo, codigo = next(vizinhos)
            outro = "bt" if transporte == "usb" else "usb"
            controles.append((uniq, outro, modelo, codigo))
    return Aparelhos(controles)


def _strings(valor: Any) -> list[str]:
    if isinstance(valor, dict):
        return [s for v in valor.values() for s in _strings(v)]
    if isinstance(valor, (list, tuple)):
        return [s for v in valor for s in _strings(v)]
    return [valor] if isinstance(valor, str) else []


