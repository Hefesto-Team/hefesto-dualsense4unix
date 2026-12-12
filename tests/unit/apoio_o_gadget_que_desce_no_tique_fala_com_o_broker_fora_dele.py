from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import hidraw_broker_client as hbc
from tests.unit.test_o_pad_nasce_no_mesmo_usb_do_som import INTERFACE_DO_GADGET
from tests.unit.apoio_o_pad_que_nasce_pede_o_gadget_fora_do_tique import (
    _guardar_o_lado_do_jogo,
)
from tests.unit.apoio_o_pad_recusado_pelo_broker_tenta_de_novo import Mesa

PRESO_S = 2 * hbc._TIMEOUT_S


class ClienteLento:
    def __init__(self, solta: threading.Event) -> None:
        self.solta = solta
        self.desmontados: list[str] = []
        self.fechado = False

    def desmontar_pad_usb(self, gadget: str) -> bool:
        self.solta.wait(PRESO_S)
        self.desmontados.append(gadget)
        return True

    def close(self) -> None:
        self.fechado = True


def _a_descida(m: Mesa) -> Any:
    return m.ug.__dict__.get("_DESCIDA_AO_BROKER")


def _ate_a_queda(m: Mesa, jogadores: tuple[int, ...], quem_volta: int, queda: str) -> list[Any]:
    m.sessao_aberta = True
    pads = [m.pad(j) for j in jogadores]
    for pad in pads:
        assert pad.start() and pad._gadget is not None
        _guardar_o_lado_do_jogo(m)
    volta = pads[jogadores.index(quem_volta)]
    for pad in pads:
        if pad is not volta or queda == "caiu":
            m.enumerados[m.serial(pad)] = (f"hidraw{pad.player}", INTERFACE_DO_GADGET)
    assert m.b.esperar(lambda: all(p.is_bound for p in pads if p is not volta or
                                   queda == "caiu"))
    if queda == "caiu":
        gadget = volta._gadget
        m.enumerados.pop(m.serial(volta))
        gadget.falhas_seguidas = 1
        m.ug._o_gadget_caiu(volta, gadget)
        assert volta._gadget_caiu
    else:
        m.relogio[0] = volta._gadget_prazo + 1.0
        assert m.b.esperar(lambda: volta._gadget_falhou)
    return pads


def _fechar(m: Mesa, pads: list[Any]) -> None:
    m.broker.fechar()
    descida = _a_descida(m)
    if descida is not None:
        assert descida.esperar_tudo(2 * PRESO_S), "a descida não terminou com o broker fechado"
    for pad in pads:
        pad.stop()
    for pedido in m.pedidos_vistos:
        pedido.esperar(5.0)
    for lado in m.__dict__.get("lados_do_jogo", []):
        lado.close()


def _mesa(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Mesa:
    m = Mesa(monkeypatch, tmp_path, "sem_sessao_ativa")
    if hasattr(m.ug, "_DescidaAoBroker"):
        monkeypatch.setattr(m.ug, "_DESCIDA_AO_BROKER", m.ug._DescidaAoBroker())
    return m


