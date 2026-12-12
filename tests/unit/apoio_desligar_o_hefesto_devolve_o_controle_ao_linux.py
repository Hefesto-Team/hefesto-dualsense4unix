from __future__ import annotations

from pathlib import Path


from hefesto_dualsense4unix.broker import hidraw_broker as hb
from tests.unit import apoio_o_broker_esquece_o_controle_que_saiu as _mesa_de_mentira
from tests.unit.apoio_o_broker_esquece_o_controle_que_saiu import (
    Mesa,
    _retrato,
)

mesa = _mesa_de_mentira.mesa

GRACA = hb.GRACA_DA_ENTREGA_S

OS_SEIS = (
    ("hidraw5", "radio"),
    ("hidraw6", "radio"),
    ("hidraw7", "radio"),
    ("hidraw8", "radio"),
    ("hidraw9", "cabo"),
    ("hidraw10", "edge"),
)


class Relogio:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t

    def passa(self, segundos: float) -> None:
        self.t += segundos


def _aberto_para_a_sessao(caminho: Path) -> bool:
    modo, acl = _retrato(caminho)
    return modo == 0o660 and acl is not None and len(acl) > 28


def _fechado(caminho: Path) -> bool:
    modo, acl = _retrato(caminho)
    return modo == 0o600 and acl is None


def _tudo_do_aparelho(mesa: Mesa, base: str) -> list[Path]:
    entradas = [
        n for n in mesa.aparelhos[base].entradas
        if not (n.name.startswith("js") and n.name.endswith("1"))
    ]
    return [mesa.dev / base, *entradas]


