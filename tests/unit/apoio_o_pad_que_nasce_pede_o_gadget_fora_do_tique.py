from __future__ import annotations

import time
from typing import Any


from tests.unit.apoio_o_pad_recusado_pelo_broker_tenta_de_novo import Mesa

TETO_DO_TIQUE_S = 0.05
MESAS = [((1, 2), 2), ((1, 2), 1), ((1, 2, 3, 4), 4), ((1, 2, 3, 4), 3), ((1,), 1),
         ((2, 4), 2), ((1, 3), 3)]
IDS = ["p2-bt-volta", "p1-usb-volta", "quatro-p4-volta", "quatro-p3-volta", "um-so",
       "todos-bt", "todos-usb"]
QUEDAS = ("caiu", "nao_enumerou")


def _guardar_o_lado_do_jogo(m: Mesa) -> None:
    lados = m.__dict__.setdefault("lados_do_jogo", [])
    if m.b.jogo is not None and m.b.jogo not in lados:
        lados.append(m.b.jogo)


def _tique(m: Mesa, pads: list[Any], segundos: float) -> float:
    m.relogio[0] += segundos
    antes = time.perf_counter()
    for pad in pads:
        pad.pump_ff()
        _guardar_o_lado_do_jogo(m)
        assert pad.send_report(m.ug._report_neutro(pad)), f"o P{pad.player} parou de ler"
        pedido = getattr(pad, "_pedido_ao_broker", None)
        if pedido is not None and pedido not in m.pedidos_vistos:
            m.pedidos_vistos.append(pedido)
    return time.perf_counter() - antes


def _fechar(m: Mesa, pads: list[Any]) -> None:
    m.broker.fechar()
    for pad in pads:
        pad.stop()
    for pedido in m.pedidos_vistos:
        pedido.esperar(5.0)
    for lado in m.__dict__.get("lados_do_jogo", []):
        lado.close()


