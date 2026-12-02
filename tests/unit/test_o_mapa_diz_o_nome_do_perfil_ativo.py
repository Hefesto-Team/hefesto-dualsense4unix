"""O Mapa diz o perfil que o «Guardar» grava, para qualquer controle da fila.

O cabeçalho do Mapa diz onde guarda (D-0212-O-MAPA-DO-CONTROLE-E-UMA-TELA-SO): com um perfil de
jogo ativo, o nome do perfil, e o tipo da tela é o modo do jogo (o estilo de clicar é `pac`, a
troca de botão é `troca`); fora do jogo, o Freestyle ou o computador, e o tipo é a Navegação. O
perfil ativo é um para todos os controles: o destino não muda com o chip escolhido no «Vale
para», com o cabo ou o rádio, nem com a posição do jogador.

MORDIDAS: devolver um destino fixo ao `guarda_em` reprova o nome do jogo; devolver o `nav` fixo
ao tipo reprova o modo do jogo.
"""

from __future__ import annotations

from tests.conftest import exigir_gi_real

exigir_gi_real("o pacote do mapa do controle carrega o GTK")

from typing import Any

import pytest

from hefesto_dualsense4unix.interface.pacotes import Contexto, pacote_da_pagina, perfil
from hefesto_dualsense4unix.interface.pacotes import a13_mapa_do_controle as a13

CLICAR = "Thicc Magic"
TROCAR = "Luta de Rua"
DISCO: dict[str, dict[str, Any]] = {
    CLICAR: {"name": CLICAR, "estilo": "point_and_click"},
    TROCAR: {"name": TROCAR, "remapeamento": {"cross": "circle"}},
    "freestyle": {"name": "freestyle"},
}

CORES = ("cosmic-red", "white", "starlight-blue", "galactic-purple")
MESAS = {
    "4 cabos": ("USB", "USB", "USB", "USB"),
    "3 cabos e 1 rádio": ("USB", "BT", "USB", "USB"),
    "2 e 2": ("BT", "USB", "USB", "BT"),
    "1 cabo e 3 rádios": ("BT", "BT", "USB", "BT"),
    "4 rádios": ("BT", "BT", "BT", "BT"),
    "1 rádio só": ("BT",),
}


def _mesa_de(vias: tuple[str, ...]) -> list[dict[str, Any]]:
    return [{"pref": f"p{i}", "uniq": f"aa:bb:cc:00:00:0{i}", "nome": CORES[i - 1].title(),
             "via": via, "jogador": i, "cor": CORES[i - 1]}
            for i, via in enumerate(vias, start=1)]


def _ctx(ativo: str | None, vias: tuple[str, ...], escolhido: str = "") -> Contexto:
    mesa = _mesa_de(vias)
    return Contexto(state={"active_profile": ativo}, mesa=mesa, escolhido=escolhido,
                    conectados=[{"uniq": m["uniq"], "inputs": {"buttons": []}} for m in mesa])


@pytest.fixture(autouse=True)
def _disco(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Os perfis do disco, sem tocar o disco do usuário; a edição limpa antes e depois."""
    monkeypatch.setattr(perfil, "lista", lambda: [{"nome": n} for n in DISCO])
    monkeypatch.setattr(perfil, "ativo", lambda nome=None: dict(DISCO.get(str(nome), {})))
    a13._largar()
    yield
    a13._largar()


def _tela(ctx: Contexto) -> dict[str, Any]:
    pacote = pacote_da_pagina(a13.PAGINA, ctx) or {}
    return dict(pacote["mesa"])


def _escolhas(vias: tuple[str, ...]) -> list[str]:
    return [""] + [f"p{i}" for i in range(1, len(vias) + 1)]


@pytest.mark.parametrize("mesa", MESAS, ids=list(MESAS))
@pytest.mark.parametrize(("ativo", "tipo"), [(CLICAR, "pac"), (TROCAR, "troca")])
def test_com_o_perfil_do_jogo_ativo_o_mapa_diz_o_nome_e_o_modo_do_jogo(
        mesa: str, ativo: str, tipo: str) -> None:
    vias = MESAS[mesa]
    for escolhido in _escolhas(vias):
        a13._largar()
        tela = _tela(_ctx(ativo, vias, escolhido))
        assert tela["perfil"] == a13.NAV
        assert tela["guarda-em"] == ativo, (escolhido, tela["guarda-em"])
        assert tela["mc-tipo"] == tipo, escolhido
        assert tipo in a13.ROTULO_DO_TIPO


@pytest.mark.parametrize("mesa", MESAS, ids=list(MESAS))
@pytest.mark.parametrize(("ativo", "destino"), [
    ("freestyle", a13.GUARDA_NO_FREESTYLE), (None, a13.GUARDA_NO_COMPUTADOR)])
def test_fora_do_jogo_o_mapa_diz_a_navegacao(mesa: str, ativo: str | None, destino: str) -> None:
    vias = MESAS[mesa]
    for escolhido in _escolhas(vias):
        a13._largar()
        tela = _tela(_ctx(ativo, vias, escolhido))
        assert tela["guarda-em"] == destino, (escolhido, tela["guarda-em"])
        assert tela["mc-tipo"] == "nav"


def test_o_jogo_que_sai_devolve_a_navegacao_e_o_que_entra_devolve_o_nome() -> None:
    vias = MESAS["2 e 2"]
    ordem = [(CLICAR, CLICAR), ("freestyle", a13.GUARDA_NO_FREESTYLE), (TROCAR, TROCAR),
             (CLICAR, CLICAR)]
    for ativo, esperado in ordem:
        assert _tela(_ctx(ativo, vias, "p2"))["guarda-em"] == esperado, ativo


def test_o_nome_do_jogo_vai_cru_ao_campo_de_texto() -> None:
    """O destino é texto na página (`data-hef-alvo="texto"`): o nome vai cru e não vira marcação."""
    from hefesto_dualsense4unix.interface import onde

    DISCO["A & B <x>"] = {"name": "A & B <x>", "remapeamento": {"cross": "circle"}}
    try:
        assert _tela(_ctx("A & B <x>", MESAS["4 cabos"]))["guarda-em"] == "A & B <x>"
    finally:
        DISCO.pop("A & B <x>")
    desenho = onde.pagina(a13.PAGINA, publicado=False).read_text(encoding="utf-8")
    assert 'data-campo="guarda-em" data-hef-alvo="texto"' in desenho
