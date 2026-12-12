from __future__ import annotations

import struct
from typing import Any


from hefesto_dualsense4unix.integrations import alto_falante_bt as af


def _bloco_de_pcm(*, canais_com_sinal: tuple[int, ...] = (), amplitude: int = 20000) -> bytes:
    quadro = [0, 0, 0, 0]
    for canal in canais_com_sinal:
        quadro[canal - 1] = amplitude
    return struct.pack("<4h", *quadro) * af.QUADROS_POR_BLOCO_HAPTICO


MOTOR = _bloco_de_pcm(canais_com_sinal=(3, 4))


def _fonte(blocos: list[bytes]) -> Any:
    fila = list(blocos)

    def _ler(_quantos: int) -> bytes:
        return fila.pop(0) if fila else b""

    return _ler


class ServidorDeSom:
    def __init__(self) -> None:
        self._indices: dict[str, int] = {}
        self.fluxos: list[tuple[str, str]] = []
        self.clientes: set[str] = set()
        self.mudo = False
        self.perguntas: list[tuple[str, ...]] = []

    def _indice(self, sink: str) -> int:
        return self._indices.setdefault(sink, 700 + len(self._indices))

    def tocar(self, sink: str, cliente: str) -> None:
        self._indice(sink)
        self.fluxos.append((sink, cliente))
        if cliente != "-":
            self.clientes.add(cliente)

    def calar(self, cliente: str) -> None:
        self.fluxos = [(s, c) for s, c in self.fluxos if c != cliente]

    def desconectar(self, cliente: str) -> None:
        self.calar(cliente)
        self.clientes.discard(cliente)

    def __call__(self, argv: list[str]) -> str | None:
        self.perguntas.append(tuple(argv))
        if self.mudo:
            return None
        if argv == ["pactl", "list", "short", "sinks"]:
            return "".join(
                f"{i}\t{nome}\tPipeWire\tfloat32le 4ch 48000Hz\tRUNNING\n"
                for nome, i in self._indices.items()
            )
        if argv == ["pactl", "list", "short", "sink-inputs"]:
            return "".join(
                f"{900 + k}\t{self._indices[sink]}\t{cliente}\tPipeWire\tfloat32le 4ch 48000Hz\n"
                for k, (sink, cliente) in enumerate(self.fluxos)
            )
        if argv == ["pactl", "list", "short", "clients"]:
            return "".join(f"{c}\tPipeWire\twine64-preloader\n" for c in sorted(self.clientes))
        return None


P1, P2, P3, P4 = (f"aa:bb:cc:00:00:0{i}" for i in range(1, 5))
MESA = (P1, P2, P3, P4)


def no_do(uniq: str) -> str:
    return f"endpoint::{uniq}"


