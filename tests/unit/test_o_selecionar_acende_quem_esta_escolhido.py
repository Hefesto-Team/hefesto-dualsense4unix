"""A barra «Selecionar» (O-SELECIONAR-ACENDE-QUEM-ESTA-ESCOLHIDO-01), fora das abas desde 02/12.

O desenho de nenhuma aba tem a barra: as réguas do desenho medem a ausência, no motor e no gerador.
As do piloto seguem medindo a barra viva, que ``hefesto_vivo._fita`` ainda pinta na página publicada
que a tiver: quem responde quem acende é ``monta.acesos_da_fita``, e o esperado vem sempre do
cenário escrito na régua, nunca da própria função.
"""
from __future__ import annotations

import pathlib
import re
import sys
from typing import Any

import pytest

from tests.conftest import exigir_gi_real
from tests.unit.pagina_pronta import abrir

exigir_gi_real("importa `interface.hefesto_vivo`, que carrega o GTK")

RAIZ = pathlib.Path(__file__).resolve().parents[2]
INTERFACE = RAIZ / "src" / "hefesto_dualsense4unix" / "interface"
for _caminho in (str(RAIZ / "src"), str(INTERFACE)):
    if _caminho not in sys.path:
        sys.path.insert(0, _caminho)

import monta

from hefesto_dualsense4unix.interface import hefesto_vivo, pacotes
from hefesto_dualsense4unix.interface.pacotes import a06_navegacao, a09_sistema

CHROME = pathlib.Path("/usr/bin/google-chrome")
DESENHO = RAIZ / "mockup"

ABAS = sorted(f"{a}.html" for a in {a for _, a in monta.ABAS} | set(monta.FORA_DA_TIRA))
ESCOLHEM = ["01-jogar.html", "02-controles.html", "08-conexoes.html"]
NAO_ESCOLHEM = [a for a in ABAS if a not in ESCOLHEM]
COM_FITA = [a for a in ABAS if a.removesuffix(".html") not in monta.ABAS_SEM_A_FITA]

SEM_A_BARRA = """() => ({
  fita: document.querySelectorAll('.fita, .fita .chip').length,
  rotulo: (document.body.innerText || '').includes('Selecionar:'),
})"""


@pytest.fixture(scope="module")
def navegador():
    if not CHROME.exists():
        pytest.skip("sem o Chrome do sistema — a régua não tem motor")
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        nav = pw.chromium.launch(executable_path=str(CHROME), args=["--no-sandbox"])
        try:
            yield nav
        finally:
            nav.close()


@pytest.fixture(scope="module")
def dez(navegador) -> dict[str, dict[str, Any]]:
    """O que o motor acha da barra em cada página do desenho (uma abertura para todas)."""
    fora: dict[str, dict[str, Any]] = {}
    pg = navegador.new_page(viewport={"width": 1600, "height": 900})
    for nome in ABAS:
        abrir(pg, (DESENHO / nome).as_uri())
        fora[nome] = pg.evaluate(SEM_A_BARRA)
    pg.close()
    return fora


@pytest.mark.parametrize("nome", ABAS)
def test_nenhuma_pagina_do_desenho_tem_a_barra_selecionar(dez: dict, nome: str) -> None:
    """02/12/2026: a barra «Selecionar: Todos · P1…P4» saiu de todas as abas.

    MORDIDA (02/12/2026): um ``<div class="fita">`` posto no corpo da 03 reprova a 03.
    """
    assert dez[nome] == {"fita": 0, "rotulo": False}, f"{nome}: a barra voltou ao desenho"


def test_todas_as_abas_estao_sem_a_fita_no_gerador() -> None:
    assert not COM_FITA, f"o gerador ainda desenha a barra em {COM_FITA}"


CORES = ["cosmic-red", "starlight-blue", "white", "galactic-purple"]
NOMES = ["Cosmic Red", "Starlight Blue", "White", "Galactic Purple"]


def _mesa(quantos: int) -> list[dict[str, Any]]:
    return [{"pref": f"p{i + 1}", "jogador": i + 1, "nome": NOMES[i], "cor": CORES[i],
             "via": "USB" if i == 0 else "BT", "transporte": "usb" if i == 0 else "bt",
             "uniq": f"02fe0000000{i + 1}"} for i in range(quantos)]


def _chips(html: str) -> list[tuple[str, bool]]:
    """`(pref ou posição, aceso)` de cada chip: o `on` na classe é o que o piloto escreve."""
    achados = re.findall(r'<label class="chip([^"]*)"([^>]*)>', html)
    fora = []
    for i, (classe, resto) in enumerate(achados):
        m = re.search(r'data-pref="([a-z0-9]+)"', resto)
        fora.append((m.group(1) if m else f"#{i}", re.search(r"\bon\b", classe) is not None))
    return fora


@pytest.fixture(autouse=True)
def escolha_limpa():
    antes = hefesto_vivo.ESCOLHA_DA_FITA.uniq
    hefesto_vivo.ESCOLHA_DA_FITA.uniq = ""
    yield
    hefesto_vivo.ESCOLHA_DA_FITA.uniq = antes


def _ctx(mesa):
    return pacotes.Contexto(state={}, mesa=mesa, conectados=mesa)


@pytest.mark.parametrize("quantos", [1, 2, 3, 4])
@pytest.mark.parametrize("aba", NAO_ESCOLHEM)
def test_o_piloto_acende_todos_nas_sete_qualquer_que_seja_a_escolha(
        quantos: int, aba: str) -> None:
    mesa = _mesa(quantos)
    esperados = quantos + (1 if quantos > 1 else 0)
    for escolha in (None, "p2", "todos"):
        if escolha == "p2" and quantos < 2:
            continue
        if escolha == "todos" and quantos < 2:
            continue
        if escolha:
            hefesto_vivo._escolher_na_fita(_ctx(mesa), {"pref": escolha}, None)
        chips = _chips(hefesto_vivo._fita(mesa, aba))
        assert len(chips) == esperados, (aba, quantos, chips)
        assert all(aceso for _, aceso in chips), (
            f"{aba} com {quantos} controle(s), escolha {escolha}: {chips} — numa aba que "
            f"vale para todos o piloto manda o P1 e a regra tem de acender todos mesmo assim")


@pytest.mark.parametrize("quantos", [2, 3, 4])
@pytest.mark.parametrize("aba", ESCOLHEM)
def test_o_piloto_nas_tres_que_escolhem_todos_acende_todos_e_p2_so_o_p2(
        quantos: int, aba: str) -> None:
    mesa = _mesa(quantos)
    hefesto_vivo._escolher_na_fita(_ctx(mesa), {"pref": "todos"}, None)
    chips = _chips(hefesto_vivo._fita(mesa, aba))
    assert [p for p, _ in chips][:1] == ["todos"] and len(chips) == quantos + 1
    assert all(aceso for _, aceso in chips), f"depois do gesto `todos`: {chips}"

    hefesto_vivo._escolher_na_fita(_ctx(mesa), {"pref": "p2"}, None)
    chips = _chips(hefesto_vivo._fita(mesa, aba))
    assert [p for p, aceso in chips if aceso] == ["p2"], f"depois do gesto `p2`: {chips}"


def test_com_um_controle_o_unico_chip_acende_nas_dez() -> None:
    mesa = _mesa(1)
    for pagina in ABAS:
        chips = _chips(hefesto_vivo._fita(mesa, pagina))
        assert len(chips) == 1 and chips[0][1], (pagina, chips)


def test_os_tres_escritores_perguntam_ao_dono(monkeypatch: pytest.MonkeyPatch) -> None:
    """Com um dublê que só devolve o P2, a fita de cada escritor acende só o P2.

    O esperado é o que o dublê devolve, e não o que a função real devolveria.
    """
    mesa = _mesa(2)
    for modulo in {id(m): m for m in (monta, a09_sistema._monta())}.values():
        monkeypatch.setattr(modulo, "acesos_da_fita", lambda *a, **k: frozenset({"p2"}))
    for nome, html in (("monta.fita", monta.fita(ativo="todos", mesa=mesa)),
                       ("a06.chips_da_fita", a06_navegacao.chips_da_fita(mesa)),
                       ("a09._html_da_fita", a09_sistema._html_da_fita(mesa))):
        chips = _chips(html)
        assert len(chips) == 3, (nome, chips)
        assert [i for i, (_, aceso) in enumerate(chips) if aceso] == [2], (
            f"{nome} não perguntou ao dono: acesos={chips}")


def test_a_regra_vale_o_que_o_pedido_do_usuario_diz() -> None:
    """A tabela da regra, escrita à mão (cenário → quem acende)."""
    dois = _mesa(2)
    um = _mesa(1)
    assert monta.acesos_da_fita("p2", dois, escolhe=True) == {"p2"}
    assert monta.acesos_da_fita("todos", dois, escolhe=True) == {"todos", "p1", "p2"}
    assert monta.acesos_da_fita("p1", dois, escolhe=False) == {"todos", "p1", "p2"}
    assert monta.acesos_da_fita("todos", um, escolhe=True) == {"p1"}
    assert monta.acesos_da_fita("todos", um, escolhe=False) == {"p1"}


def test_o_chip_acesso_da_02_vem_da_regra() -> None:
    import aba02

    todos = [r for r in aba02.CHIP_ACESO.split(",\n  ") if "#c-todos:checked" in r]
    assert len(todos) == len(aba02.MESA) + 1, (
        f"o rádio `c-todos` tem de acender o «Todos» e os controles: {todos}")
    so_p2 = [r for r in aba02.CHIP_ACESO.split(",\n  ") if "#c-p2:checked" in r]
    assert len(so_p2) == 1 and 'for="c-p2"' in so_p2[0], so_p2
