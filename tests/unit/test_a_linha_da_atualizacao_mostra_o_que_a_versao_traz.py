"""A versão da linha abre a página da versão (A-LINHA-DA-ATUALIZACAO-MOSTRA-O-QUE-A-VERSAO-TRAZ-01).

D-0512-A-VERSAO-DA-LINHA-ABRE-A-PAGINA-DA-VERSAO: nada abre dentro da janela. A versão «de → para»
vira link com a dica «Ver o que muda», e o clique abre no navegador a página que o motor gravou na
conferência (a tag do Hefesto, a release da peça de fora). Sem página, a versão fica texto. TUDO É
DE MENTIRA: o lar é ``tmp_path``, a release e o git são dublês, e o navegador não abre.
MORDIDAS (05/12/2026): sem o link na `_versao_a_vista`, sem a `url` no `conferir` e o gesto que
abre o `href` do clique reprovam; e também a `pagina_oficial` que aceita outro domínio, a tela que
só confere o `https://` e o motor que não confere o repositório da peça.
"""
from __future__ import annotations

import socket
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.app.actions import atualizador as at
from hefesto_dualsense4unix.app.actions import pecas_do_atualizador as pa
from hefesto_dualsense4unix.interface import atualizacoes as tela
from hefesto_dualsense4unix.interface import pacotes
from hefesto_dualsense4unix.interface.pacotes import atualizacoes as gestos

TAG = "https://github.com/Hefesto-Team/hefesto-dualsense4unix/releases/tag/v0.9.6"
GE = "https://github.com/GloriousEggroll/proton-ge-custom/releases/tag/GE-Proton11-12"


@pytest.fixture(autouse=True)
def lar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    casa = tmp_path / "casa"
    for var, sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_STATE_HOME", ".local/state"),
                     ("XDG_CACHE_HOME", ".cache"), ("XDG_DATA_HOME", ".local/share"),
                     ("XDG_RUNTIME_DIR", "run")):
        (casa / sub).mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(var, str(casa / sub))
    monkeypatch.setenv("HOME", str(casa))

    def _sem_rede(host: object, *_a: object, **_k: object) -> list[object]:
        raise OSError(f"o teste foi à rede: {host}")

    monkeypatch.setattr(socket, "getaddrinfo", _sem_rede)
    return casa


def _item(**mais: Any) -> dict[str, Any]:
    return {"id": "hefesto", "nome": "Hefesto", "de": "0.9.5.4", "para": "0.9.6",
            "estado": "nova", "volta": 1, "marcada": True, "url": TAG, **mais}


def test_a_versao_nova_vira_link_para_a_pagina_da_versao() -> None:
    """A prova da D-0512-A-VERSAO-DA-LINHA-ABRE-A-PAGINA-DA-VERSAO: a versão da linha é o link."""
    mapa = tela.html_do_mapa({"pecas": [_item()]})
    assert (f'<a class="mp-pg" href="{TAG}" data-gesto="{tela.GESTO_DA_PAGINA}" '
            f'data-v="hefesto" data-dica="Ver o que muda">0.9.5.4<span class="seta">→</span>'
            f'<span class="nv">0.9.6</span></a>') in mapa
    assert mapa.count("<a ") == 1
    for de_fora in ("<ul", "<ol", "<li", "<details", "<pre"):
        assert de_fora not in mapa, "nada se abre nem se lista dentro da janela"


@pytest.mark.parametrize("item", [
    _item(estado="em_dia", para="0.9.5.4"),
    _item(url=""),
    _item(url="http://exemplo.invalid/v0.9.6"),
    _item(url="javascript:alert(1)"),
    _item(rotulo="2 pacotes"),
    _item(de="", para="0.9.6"),
], ids=["em-dia", "vazia", "sem-https", "javascript", "rotulo", "sem-par"])
def test_sem_pagina_ou_sem_par_de_versoes_a_versao_fica_texto(item: dict[str, Any]) -> None:
    mapa = tela.html_do_mapa({"pecas": [item]})
    assert "<a " not in mapa and tela.DICA_DA_PAGINA not in mapa
    assert tela.pagina_da_versao(item) == ""


def test_o_clique_abre_so_a_pagina_que_a_conferencia_traz(monkeypatch: pytest.MonkeyPatch) -> None:
    abertas: list[str] = []
    monkeypatch.setattr(gestos, "abrir_no_navegador", abertas.append)
    monkeypatch.setattr(gestos, "conferencia_vista", lambda: {"pecas": [
        _item(), _item(id="proton", nome="GE-Proton", de="11-7", para="11-12", url=GE),
        _item(id="som", nome="Som", estado="em_dia", para="0.9.5.4")]})
    fazer = gestos.abrir_a_pagina
    fazer(None, {"v": "proton", "href": "https://exemplo.invalid/forjada"}, None)
    fazer(None, {"v": "hefesto"}, None)
    assert abertas == [GE, TAG], "o endereço sai da conferência, nunca do clique"
    for sem_pagina in ("som", "nenhuma", ""):
        with pytest.raises(RuntimeError):
            fazer(None, {"v": sem_pagina}, None)
    assert abertas == [GE, TAG]


def test_o_gesto_abre_o_navegador_sem_esperar(monkeypatch: pytest.MonkeyPatch) -> None:
    chamadas: list[tuple[list[str], dict[str, Any]]] = []
    monkeypatch.setattr(gestos.subprocess, "Popen",
                        lambda argv, **kw: chamadas.append((argv, kw)))
    gestos.abrir_no_navegador(TAG)
    assert chamadas[0][0] == ["xdg-open", TAG]
    assert chamadas[0][1]["start_new_session"] is True
    assert ("*", tela.GESTO_DA_PAGINA) in pacotes.GESTOS_QUE_MEXEM, (
        "abrir o navegador muda a tela de quem usa: a prova botão a botão não o clica sozinha")


def test_a_pagina_vem_da_release_e_a_do_clone_so_da_tag_do_commit() -> None:
    repo_do_ge = "GloriousEggroll/proton-ge-custom"
    assert pa.pagina_da_release({"html_url": GE}, repo_do_ge) == GE
    assert pa.pagina_da_release({"html_url": "http://exemplo.invalid"}, repo_do_ge) == ""
    assert pa.pagina_da_release({}, repo_do_ge) == ""

    class Vao:
        def __init__(self, tags: str) -> None:
            self.tags = tags

        def _git(self, _raiz: Path, *args: str) -> str:
            assert args[:2] == ("tag", "--points-at")
            return self.tags

    raiz = Path("/opt/hefesto")
    assert pa.pagina_da_tag_do_hefesto(Vao("v0.9.6\noutra\n"), raiz, "abc", "0.9.6") == TAG
    assert pa.pagina_da_tag_do_hefesto(Vao(""), raiz, "abc", "0.9.5.4+abc1234") == ""
    assert pa.pagina_da_tag_do_hefesto(Vao("v0.9.5\n"), raiz, "abc", "0.9.6") == ""


@pytest.mark.parametrize("url", [
    "https://exemplo.invalid/v0.9.6",
    "https://github.com.exemplo.invalid/Hefesto-Team/hefesto-dualsense4unix/releases/tag/v0.9.6",
    "https://alguem@github.com/Hefesto-Team/hefesto-dualsense4unix/releases/tag/v0.9.6",
    "https://github.com:8443/Hefesto-Team/hefesto-dualsense4unix/releases/tag/v0.9.6",
    "https://github.com/Hefesto-Team/hefesto-dualsense4unix/archive/v0.9.6.tar.gz",
    "https://github.com/Hefesto-Team/hefesto-dualsense4unix/releases/tag/v0.9.6?x=1",
    "https://github.com/Hefesto-Team/hefesto-dualsense4unix/releases/tag/v0.9.6/../../../x",
    "https://github.com/Hefesto-Team/hefesto-dualsense4unix/releases/tag/v0.9.6\n-x",
], ids=["outro-dominio", "dominio-parecido", "com-usuario", "com-porta", "fora-da-tag",
        "com-consulta", "sobe-pastas", "quebra-de-linha"])
def test_so_a_pagina_oficial_da_versao_vira_link_e_abre(
    url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A conferência é um arquivo do lar: o endereço que não é a página da tag no GitHub não vira
    link, não abre o navegador e não entra na conferência pelo motor."""
    item = _item(url=url)
    assert tela.pagina_da_versao(item) == ""
    assert "<a " not in tela.html_do_mapa({"pecas": [item]})
    abertas: list[str] = []
    monkeypatch.setattr(gestos, "abrir_no_navegador", abertas.append)
    monkeypatch.setattr(gestos, "conferencia_vista", lambda: {"pecas": [item]})
    with pytest.raises(RuntimeError):
        gestos.abrir_a_pagina(None, {"v": "hefesto"}, None)
    assert abertas == []
    assert pa.pagina_da_release({"html_url": url}, pa.REPO_DO_PRODUTO) == ""


def test_a_release_de_outro_repositorio_nao_vira_a_pagina_da_peca() -> None:
    assert pa.pagina_da_release({"html_url": GE}, pa.REPO_DO_MANGOHUD) == ""
    assert pa.pagina_da_release({"html_url": TAG}, pa.REPO_DO_PRODUTO) == TAG


def test_o_conferir_leva_a_pagina_da_peca_de_fora_ao_item(monkeypatch: pytest.MonkeyPatch) -> None:
    pagina = "https://github.com/flightlessmango/MangoHud/releases/tag/v0.8.5"
    umu = "https://github.com/Open-Wine-Components/umu-launcher/releases/tag/1.4.5"
    releases = {pa.REPO_DO_MANGOHUD: {"tag_name": "v0.8.5", "html_url": pagina,
                                      "published_at": ""},
                pa.REPO_DO_UMU: {"tag_name": "1.4.5", "html_url": umu, "published_at": ""}}
    monkeypatch.setattr(pa, "_release", releases.__getitem__)
    monkeypatch.setattr(pa.shutil, "which", lambda _nome: None)
    pecas = [at.Peca("mangohud", "MangoHud", "dica", "todos", pa.versoes_do_mangohud),
             at.Peca("umu", "umu", "dica", "todos", pa.versoes_do_umu)]
    itens = {i["id"]: i for i in at.conferir(rede=True, lista=pecas)["pecas"]}
    assert itens["mangohud"]["url"] == pagina
    assert itens["umu"]["url"] == umu
    assert tela.pagina_da_versao({**itens["mangohud"], "de": "0.8.4"}) == pagina
    sem_rede = at.conferir(rede=False, lista=pecas[:1])["pecas"][0]
    assert sem_rede["url"] == ""
