"""A PÍLULA DO ALTO-FALANTE DIZ MUDO NO VOLUME 0 (28/11/2026).

D-2811-A-PILULA-DIZ-MUDO-NO-VOLUME-ZERO, escolhida por quem usa nas escolhas do chat em 28/11
(opção A): com o volume em 0 a pílula fica cinza, com o alto-falante cortado, e diz MUDO; volta a
ATIVO quando o volume sobe. O DESLIGADO do firmware segue como está e vence o MUDO. A rota não
muda a pílula (D-2409-A-PILULA-FALA-DO-CANAL).

Vale de P1 a P4, cabo e rádio, em qualquer combinação.

MORDIDAS: tire o `sem_volume` da chamada em `a02_controles.py` e o volume 0 volta a dizer ATIVO;
tire `alto-canal-corte` do pacote e o glifo fica inteiro sob o MUDO.
"""

from __future__ import annotations

import itertools
import re
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.app import audio_saida
from hefesto_dualsense4unix.interface import aba02, mesa_viva
from hefesto_dualsense4unix.interface import pacotes as pacotes_da_tela
from hefesto_dualsense4unix.interface.pacotes import a02_controles as a02

MESA = (
    ("aa:bb:cc:00:00:01", 1, "usb"),
    ("aa:bb:cc:00:00:02", 2, "bluetooth"),
    ("aa:bb:cc:00:00:03", 3, "usb"),
    ("aa:bb:cc:00:00:04", 4, "bluetooth"),
)
REGISTRADOR_ZERO = 0
REGISTRADOR_AUDIVEL = 70


def _entrada(uniq: str, slot: int, transporte: str, *, volume: int, calado: bool = False,
             rota: int = 0) -> dict[str, Any]:
    return {
        "uniq": uniq, "player": slot, "player_slot": slot, "index": slot - 1,
        "connected": True, "is_primary": slot == 1, "battery_pct": 80,
        "transport": transporte, "inputs": {},
        "audio": {"mic_mudo": False, "mic_mudo_desejado": None},
        "speaker": {"volume": volume, "muted": calado, "rota": rota},
    }


DESENHO = Path(__file__).resolve().parents[2] / "mockup" / "01-jogar.html"


@pytest.fixture(autouse=True)
def canal_acordado(monkeypatch: pytest.MonkeyPatch) -> None:
    """O pacote só emite o campo que a página tem onde pôr: aqui a página é o desenho, que é o
    que o `--publicar` leva ao produto."""
    enderecos = frozenset(re.findall(r'data-campo="([^"]+)"', DESENHO.read_text("utf-8")))
    monkeypatch.setattr(a02, "_ENDERECOS", enderecos)
    monkeypatch.setattr(a02, "_CAMADA_1_QUANDO", [float("inf")])
    monkeypatch.setattr(a02, "_CAMADA_1_SELO", [a02._CAMADA_1_SELO[0] + 1])
    monkeypatch.setattr(a02, "_SONO", {u: audio_saida.CANAL_DORMINDO for u, _, _ in MESA})


def _cartoes(volumes: dict[str, int], *, calados: frozenset[str] = frozenset(),
             rota: int = 0) -> dict[str, dict[str, Any]]:
    entradas = [_entrada(u, s, t, volume=volumes[u], calado=u in calados, rota=rota)
                for u, s, t in MESA]
    estado = {"controllers": entradas}
    mesa = mesa_viva.mesa_do_estado(estado, {})
    bruto = a02.pacote(pacotes_da_tela.Contexto(state=estado, mesa=mesa, conectados=entradas))
    return pacotes_da_tela.normalizar(bruto, {m["uniq"]: m["pref"] for m in mesa})["colunas"]


@pytest.mark.parametrize("zerados", [
    c for n in range(1, 5) for c in itertools.combinations(range(4), n)
])
def test_so_o_controle_em_zero_diz_mudo_em_qualquer_combinacao(zerados: tuple[int, ...]) -> None:
    """D-2811-A-PILULA-DIZ-MUDO-NO-VOLUME-ZERO:
    cabo e rádio, P1 a P4: o MUDO é do cartão de volume 0, e só dele."""
    volumes = {u: REGISTRADOR_ZERO if i in zerados else REGISTRADOR_AUDIVEL
               for i, (u, _, _) in enumerate(MESA)}
    cartoes = _cartoes(volumes)
    for i, (_, slot, _) in enumerate(MESA):
        cartao = cartoes[f"p{slot}"]
        if i in zerados:
            assert cartao["alto-canal"] == "MUDO", f"p{slot}: {cartao['alto-canal']!r}"
            assert cartao["alto-canal-corte"] == "sim", f"p{slot}: o glifo ficou inteiro"
        else:
            assert cartao["alto-canal"] == mesa_viva.ATIVO, f"p{slot}: {cartao['alto-canal']!r}"
            assert cartao["alto-canal-corte"] == "", f"p{slot}: o glifo cortou sem mudo"


def test_o_volume_que_sobe_volta_a_ativo() -> None:
    zero = {u: REGISTRADOR_ZERO for u, _, _ in MESA}
    assert {c["alto-canal"] for c in _cartoes(zero).values()} == {"MUDO"}
    voltou = {u: REGISTRADOR_AUDIVEL for u, _, _ in MESA}
    assert {c["alto-canal"] for c in _cartoes(voltou).values()} == {mesa_viva.ATIVO}


def test_o_desligado_do_firmware_vence_o_mudo_do_volume() -> None:
    volumes = {u: REGISTRADOR_ZERO for u, _, _ in MESA}
    cartoes = _cartoes(volumes, calados=frozenset({MESA[1][0]}))
    assert cartoes["p2"]["alto-canal"] == mesa_viva.DESLIGADO
    assert cartoes["p2"]["alto-canal-corte"] == "sim"
    assert cartoes["p1"]["alto-canal"] == "MUDO"


@pytest.mark.parametrize("rota", [0, 1, 2])
def test_a_rota_nao_muda_a_pilula(rota: int) -> None:
    """D-2409-A-PILULA-FALA-DO-CANAL: com volume, a rota qualquer segue ATIVO."""
    volumes = {u: REGISTRADOR_AUDIVEL for u, _, _ in MESA}
    cartoes = _cartoes(volumes, rota=rota)
    assert {c["alto-canal"] for c in cartoes.values()} == {mesa_viva.ATIVO}


def test_o_glifo_do_desenho_corta_pelo_campo_proprio() -> None:
    """O glifo corta pelo `alto-canal-corte`, não pela palavra: DESLIGADO e MUDO cortam igual."""
    chip = aba02.sufixo_do_canal({"conectado": True})
    glifo = re.search(r'<span class="mic-glifo"([^>]*)>', chip)
    assert glifo is not None
    assert 'data-campo="alto-canal-corte"' in glifo.group(1)
    assert 'data-hef-classe="cortado"' in glifo.group(1)
    assert "data-hef-quando" not in glifo.group(1)
    assert mesa_viva.alto_falante_calado(mesa_viva.DESLIGADO)
    assert mesa_viva.alto_falante_calado("MUDO")
    assert not mesa_viva.alto_falante_calado(mesa_viva.ATIVO)
