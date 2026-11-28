"""O-NOME-LIVRE-NO-CABECALHO-DA-GATILHOS-E-NA-FITA-01: o nome que quem usa escreve sai como texto.

Com `Sala "2" <TV>` no controle de P1 (cabo) e P2 no rádio, o cabeçalho da coluna da Gatilhos e a
fita não têm tag viva nem aspas soltas, e a fita diz o nome dado (a mesa leva o `nome_declarado`).

Mordidas: tirar o `html.escape` do miolo ou da dica do `chip_do_controle`, e tirar o
`nome_declarado` da linha da mesa, reprovam.
"""
from __future__ import annotations

import pathlib
import sys
from html.parser import HTMLParser
from typing import Any

import pytest

_INTERFACE = str(pathlib.Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix"
                 / "interface")
if _INTERFACE not in sys.path:
    sys.path.insert(0, _INTERFACE)

from hefesto_dualsense4unix.interface import mesa_viva, monta
from hefesto_dualsense4unix.interface.pacotes import Contexto
from hefesto_dualsense4unix.interface.pacotes import a03_gatilhos as a03

NOME = 'Sala "2" <TV>'


class _Marcacao(HTMLParser):
    """As tags que de fato abriram e o texto que o navegador mostraria."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: list[str] = []
        self.atributos: list[dict[str, str | None]] = []
        self.texto = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append(tag)
        self.atributos.append(dict(attrs))

    def handle_data(self, data: str) -> None:
        self.texto += data


def _le(trecho: str) -> _Marcacao:
    p = _Marcacao()
    p.feed(trecho)
    p.close()
    return p


def _estado() -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    entradas = [
        {"uniq": "aabbcc000011", "connected": True, "player": 1, "player_slot": 1,
         "transport": "usb", "nome_declarado": NOME},
        {"uniq": "aabbcc000012", "connected": True, "player": 2, "player_slot": 2,
         "transport": "bt"},
    ]
    estado = {"active_profile": "x", "connected": True, "controllers": entradas}
    return estado, mesa_viva.mesa_do_estado(estado, {}), entradas


def test_o_cabecalho_da_gatilhos_escapa_o_nome_no_texto_e_na_dica() -> None:
    estado, mesa, entradas = _estado()
    ctx = Contexto(state=estado, mesa=mesa, conectados=entradas, estados={})

    chip, _ = a03._cabecalho_vivo(ctx, entradas[0])

    lido = _le(chip)
    assert lido.tags == ["span", "span", "span"], f"tag viva no cabeçalho: {chip}"
    assert lido.atributos[0]["title"] == NOME
    assert " ".join(lido.texto.split()) == f"P1 • {NOME} • USB"


@pytest.mark.parametrize("plastico", ["#e4e0d8", "", "gradiente"])
def test_a_dica_escapada_vale_nas_tres_dicas_do_chip(plastico: str) -> None:
    lido = _le(a03.chip_do_controle(1, NOME, "USB", plastico))

    assert lido.tags == ["span", "span", "span"]
    assert lido.atributos[0]["title"].startswith(NOME)


def test_o_nome_sem_marcacao_sai_como_sempre() -> None:
    chip = a03.chip_do_controle(1, "White", "USB", "#e4e0d8")

    assert 'title="White — a borda é a cor do plástico"' in chip
    assert "&" not in chip


def test_a_fita_diz_o_nome_dado_sem_tag_viva_nem_aspas_soltas() -> None:
    _, mesa, _ = _estado()

    fita = monta.fita(ativo="p1", mesa=mesa)

    lido = _le(fita)
    assert "tv" not in lido.tags, f"tag viva na fita: {fita}"
    chips = [a for a in lido.atributos if a.get("data-campo") == "fita-chip"]
    assert next(c.get("title") for c in chips) == NOME
    assert f"P1 • {NOME} • USB" in " ".join(lido.texto.split())


def test_a_mesa_leva_o_nome_declarado_so_quando_ha() -> None:
    _, mesa, _ = _estado()

    assert mesa[0]["nome_declarado"] == NOME
    assert "nome_declarado" not in mesa[1]
    em_branco = {"active_profile": "x", "connected": True, "controllers": [
        {"uniq": "aabbcc000011", "connected": True, "player": 1, "transport": "usb",
         "nome_declarado": "   "}]}
    assert "nome_declarado" not in mesa_viva.mesa_do_estado(em_branco, {})[0]


@pytest.mark.parametrize("posicao,via", [(2, "bt"), (3, "usb"), (4, "bt")])
def test_o_nome_dado_vale_no_radio_e_de_p2_a_p4(posicao: int, via: str) -> None:
    entradas = [
        {"uniq": f"aabbcc00001{n}", "connected": True, "player": n, "player_slot": n,
         "transport": "usb" if n % 2 else "bt",
         **({"nome_declarado": NOME} if n == posicao else {})}
        for n in range(1, 5)
    ]
    estado = {"active_profile": "x", "connected": True, "controllers": entradas}
    mesa = mesa_viva.mesa_do_estado(estado, {})
    ctx = Contexto(state=estado, mesa=mesa, conectados=entradas, estados={})

    chip, _ = a03._cabecalho_vivo(ctx, entradas[posicao - 1])
    fita = _le(monta.fita(ativo=f"p{posicao}", mesa=mesa))

    lido = _le(chip)
    rotulo = {"usb": "USB", "bt": "BT"}[via]
    assert lido.tags == ["span", "span", "span"], chip
    assert " ".join(lido.texto.split()) == f"P{posicao} • {NOME} • {rotulo}"
    assert "tv" not in fita.tags
    assert f"P{posicao} • {NOME} • {rotulo}" in " ".join(fita.texto.split())
