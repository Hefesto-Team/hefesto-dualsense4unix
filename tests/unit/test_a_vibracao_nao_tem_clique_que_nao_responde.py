#!/usr/bin/env python3
from __future__ import annotations

import pathlib
import sys

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))

from hefesto_dualsense4unix.interface import regua_do_mockup as _regua

PAGINA = "05-vibracao.html"

ENDERECOS_QUE_SO_PINTAM = ("desenho", "identidade")


@pytest.fixture(scope="module")
def ensaio() -> str:
    import onde

    arq = onde.pagina(PAGINA)
    assert arq.exists(), f"o ensaio não tem {PAGINA} — rode `python3 aba05.py`"
    return arq.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def gerador(tmp_path_factory: pytest.TempPathFactory):
    import importlib
    import os

    destino = tmp_path_factory.mktemp("ensaio-da-regua")
    antes = os.environ.get("HEFESTO_ENSAIO")
    os.environ["HEFESTO_ENSAIO"] = str(destino)
    try:
        mod = importlib.import_module("aba05")
        yield mod
    finally:
        if antes is None:
            os.environ.pop("HEFESTO_ENSAIO", None)
        else:
            os.environ["HEFESTO_ENSAIO"] = antes


def _gestos_registrados() -> set[str]:
    import pacotes

    return {nome for pagina, nome in pacotes.GESTOS if pagina in (PAGINA, "*")}


def test_nenhum_papel_desta_aba_fica_sem_gesto(ensaio: str) -> None:
    papeis = {g.nome for g in _regua._papeis_cravados(ensaio)}
    assert papeis, ("o ensaio não tem `data-papel` nenhum — ou o desenho mudou "
                    "de vocabulário, ou esta régua virou vácuo")
    orfaos = papeis - _gestos_registrados()
    assert not orfaos, (
        f"`data-papel` sem gesto que atenda: {sorted(orfaos)}. O ouvinte do "
        f"piloto lê todo `data-papel` como nome de gesto, e um nome que nenhum "
        f"pacote registra vira `[gesto sem dono]` no terminal e SILÊNCIO na "
        f"tela. Endereço que é só pintura sai em `data-hef`")


def test_o_gerador_reprova_um_papel_orfao(gerador, ensaio: str) -> None:
    envenenado = ensaio.replace(
        'data-hef="identidade"', 'data-papel="identidade"', 1)
    assert envenenado != ensaio, (
        'o desenho não tem mais `data-hef="identidade"`')
    with pytest.raises(SystemExit):
        gerador._conferir(envenenado)
    gerador._conferir(ensaio)


def test_os_quatro_enderecos_continuam_existindo(ensaio: str) -> None:
    sombreados = {"desenho"}
    campos = {c.chave for c in _regua._campos_cravados(ensaio)}
    assert "plastico" in campos, (
        "a moldura perdeu o `data-campo=\"plastico\"` — sem ele a cor do "
        "aparelho volta a não ter onde pousar, e o `desenho` volta a ser o "
        "nome de um endereço morto")
    for nome in ENDERECOS_QUE_SO_PINTAM:
        if nome in sombreados:
            continue
        assert nome in campos, (
            f"o endereço `{nome}` sumiu do desenho — a régua do mockup deixou "
            f"de contá-lo, e um campo a menos não é um defeito a menos")


def test_o_atributo_que_sobrou_e_o_que_nao_dispara_clique(ensaio: str) -> None:
    for nome in ENDERECOS_QUE_SO_PINTAM:
        assert f'data-hef="{nome}"' in ensaio, (
            f"`{nome}` não sai em `data-hef` — ver a razão no cabeçalho")
        assert f'data-papel="{nome}"' not in ensaio, (
            f"`{nome}` voltou a ser `data-papel` e volta a ser clique sem dono")


def test_os_dois_botoes_de_verdade_continuam_clicaveis(ensaio: str) -> None:
    import onde

    publicado = onde.pagina(PAGINA, publicado=True).read_text(encoding="utf-8")
    assert 'data-papel="forca"' not in publicado, (
        "os botões da Força voltaram ao publicado, e o gesto deles saiu")
    assert 'data-papel="forca"' not in ensaio, (
        "os botões da Força voltaram ao ensaio — o desenho de 18/10 os tirou")
    for nome in ("testar", "parar"):
        assert f'data-papel="{nome}"' in ensaio, (
            f"`{nome}` perdeu o `data-papel` — ele TEM gesto, e sem o atributo o "
            f"clique para de chegar ao daemon")
        assert nome in _gestos_registrados(), (
            f"`{nome}` está no desenho como clique e o pacote não o registra — "
            f"esta régua acabou de virar do avesso")
