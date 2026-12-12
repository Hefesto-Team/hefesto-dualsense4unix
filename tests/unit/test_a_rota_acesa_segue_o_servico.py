from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))

from pacotes import a02_controles as tela


def test_o_byte_da_rota_que_muda_pede_leitura_nova(monkeypatch: pytest.MonkeyPatch) -> None:
    lidas: list[Any] = []

    def ler(entradas: Any, na_mesa: Any) -> dict[str, Any]:
        lidas.append(entradas)
        return dict(entradas)

    monkeypatch.setattr(tela, "_ler_a_camada_1", ler)
    monkeypatch.setattr(tela, "_ler_o_sono", lambda novo: {})
    monkeypatch.setattr(tela.audio_saida, "regra_nunca_dorme_instalada", lambda: True)
    monkeypatch.setattr(tela.fios, "soltar", lambda nome, fazer: fazer())
    monkeypatch.setattr(tela, "_CAMADA_1_LIDA_DE", [None])
    monkeypatch.setattr(tela, "_CAMADA_1", {})
    mesa = ("p1", "p2")
    tela.reler_o_som_na_proxima_pintura()

    tela._camada_1((("p1", 0), ("p2", 0)), mesa, 7)
    tela._camada_1((("p1", 0), ("p2", 0)), mesa, 7)
    assert len(lidas) == 1

    assert tela._camada_1((("p1", 0), ("p2", 2)), mesa, 7)["p2"] == 2
    assert len(lidas) == 2
