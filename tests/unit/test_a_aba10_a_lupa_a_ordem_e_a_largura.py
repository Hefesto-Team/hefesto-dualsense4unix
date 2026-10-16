"""A lupa, o duplo clique e a coluna que ela arrasta — PERFIS-LIMPA-01."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import exigir_gi_real

exigir_gi_real("importa `interface.pacotes`, que carrega o GTK")

from hefesto_dualsense4unix.app import gui_prefs
from hefesto_dualsense4unix.interface import onde
from hefesto_dualsense4unix.interface.pacotes import Contexto, a10_perfis

TABELA = a10_perfis.TABELA_DA_LISTA


def _gerador() -> Any:
    """O `aba10.py` importado como o gerador se importa — só no TESTE."""
    pasta = Path(onde.__file__).parent
    if str(pasta) not in sys.path:
        sys.path.insert(0, str(pasta))
    import aba10  # type: ignore[import-not-found]

    return aba10


@pytest.fixture(autouse=True)
def _sem_estado_herdado(monkeypatch: pytest.MonkeyPatch) -> None:
    """O termo da lupa é estado de MÓDULO — sem isto um teste herda o anterior."""
    monkeypatch.setattr(a10_perfis, "_PROCURA", "", raising=False)


LISTA = [
    {"nome": "Ficticio01", "prioridade": "90", "quando": "Jogo · ficticio02.exe",
     "ativo": True, "dica": ""},
    {"nome": "Ação", "prioridade": "9", "quando": "Todos — quando nenhum casa",
     "ativo": False, "dica": ""},
    {"nome": "Elden Ring", "prioridade": "85", "quando": "Jogo da Steam · 1245620",
     "ativo": False, "dica": "disputa este jogo com outro perfil"},
]


def test_a_lupa_acha_o_nome_do_jogo_sem_acento_e_sem_caixa(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """A busca acha o jogo, e é o `Quando usar` que o guarda."""
    monkeypatch.setattr(a10_perfis, "_PROCURA", "MORTAL")
    assert [x["nome"] for x in a10_perfis._filtrada(LISTA)] == ["Ficticio01"]

    # sem acento: `acao` tem de achar `Ação`  (noqa-acento) o termo SEM acento
    monkeypatch.setattr(a10_perfis, "_PROCURA", "acao")  # (noqa-acento) dado
    assert [x["nome"] for x in a10_perfis._filtrada(LISTA)] == ["Ação"]

    monkeypatch.setattr(a10_perfis, "_PROCURA", "1245620")
    assert [x["nome"] for x in a10_perfis._filtrada(LISTA)] == ["Elden Ring"]

    monkeypatch.setattr(a10_perfis, "_PROCURA", "disputa")
    assert [x["nome"] for x in a10_perfis._filtrada(LISTA)] == ["Elden Ring"]


def test_o_campo_vazio_devolve_as_linhas_todas(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """Esvaziar o campo devolve a lista inteira — e um termo sem letra também."""
    for termo in ("", "   ", "—", "!!!"):
        monkeypatch.setattr(a10_perfis, "_PROCURA", termo)
        assert len(a10_perfis._filtrada(LISTA)) == 3, f"o termo {termo!r} filtrou"


DATAS = [
    {"nome": "Velho", "criado_iso": "2026-09-30T09:00:00-03:00", "modificado_iso": ""},
    {"nome": "Sem data", "criado_iso": "", "modificado_iso": ""},
    {"nome": "Novo", "criado_iso": "2026-10-12T09:00:00-03:00",
     "modificado_iso": "2026-10-14T09:00:00-03:00"},
    {"nome": "Meio", "criado_iso": "2026-10-02T09:00:00-03:00",
     "modificado_iso": "2026-10-03T09:00:00-03:00"},
]


def test_a_data_ordena_como_data_e_o_perfil_sem_data_fica_embaixo(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Ordenar a data como texto (ou pôr o «—» no topo) é o defeito clássico.

    MORDIDA: tirar o `sem_data` do fim de `_ordenada` põe o «—» no meio da lista.
    """
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    gui_prefs.guardar_ordem_da_tabela(TABELA, "criado", "asc")
    assert [x["nome"] for x in a10_perfis._ordenada(DATAS)] == [
        "Novo", "Meio", "Velho", "Sem data"]
    gui_prefs.guardar_ordem_da_tabela(TABELA, "criado", "desc")
    assert [x["nome"] for x in a10_perfis._ordenada(DATAS)] == [
        "Velho", "Meio", "Novo", "Sem data"], "o «—» fica embaixo nos dois sentidos"
    gui_prefs.guardar_ordem_da_tabela(TABELA, "modificado", "asc")
    assert [x["nome"] for x in a10_perfis._ordenada(DATAS)] == [
        "Novo", "Meio", "Velho", "Sem data"], "quem nunca foi modificado desce"


def test_o_ciclo_do_duplo_clique_tem_tres_estados(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """↑ → ↓ → nenhuma. O terceiro é o caminho de volta pela TELA."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    ctx = Contexto(state={"active_profile": "régua"}, mesa=[], conectados=[],
                   estados={})
    monkeypatch.setattr(a10_perfis, "pacote", lambda _c: {})

    a10_perfis.ordenar(ctx, {"coluna": "nome"}, None)
    assert gui_prefs.ordem_da_tabela(TABELA) == ("nome", "asc")
    a10_perfis.ordenar(ctx, {"coluna": "nome"}, None)
    assert gui_prefs.ordem_da_tabela(TABELA) == ("nome", "desc")
    a10_perfis.ordenar(ctx, {"coluna": "nome"}, None)
    assert gui_prefs.ordem_da_tabela(TABELA)[0] == "", (
        "o terceiro duplo clique tem de DESLIGAR a ordem — sem ele não há "
        "caminho de volta pela tela")
    assert a10_perfis._ordenada(LISTA) == LISTA, (
        "com a ordem desligada a lista sai como o produto a montou")


def test_o_duplo_clique_recusa_uma_coluna_que_nao_ordena(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Um clique sem coluna, ou com coluna inventada, RECUSA dizendo."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    ctx = Contexto(state={}, mesa=[], conectados=[], estados={})
    for bruto in ({}, {"coluna": ""}, {"coluna": "plastico"}):
        with pytest.raises(ValueError, match="coluna"):
            a10_perfis.ordenar(ctx, bruto, None)


def test_a_seta_acende_so_na_coluna_escolhida(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Uma seta acesa por vez, e o valor dela diz o SENTIDO."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    gui_prefs.guardar_ordem_da_tabela(TABELA, "modificado", "desc")
    assert a10_perfis._seta_da_coluna("modificado") == "↓"
    assert a10_perfis._seta_da_coluna("nome") == ""
    assert a10_perfis._seta_da_coluna("criado") == ""


def test_a_largura_volta_depois_de_fechar_e_reabrir(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Ela arrasta, a janela fecha, a janela abre — e a coluna está onde ela deixou.

    O `load_gui_prefs` de uma SEGUNDA leitura é o que representa a reabertura: o
    valor não está em memória de módulo nenhuma, ele está no disco.
    """
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    gui_prefs.guardar_largura_de_coluna(TABELA, "nome", 315)
    assert (tmp_path / "hefesto-dualsense4unix" / "gui_preferences.json").exists()
    assert gui_prefs.larguras_da_tabela(TABELA) == {"nome": 315}
    assert a10_perfis._larguras_em_texto(TABELA) == "nome:315"


def test_o_piso_da_coluna_impede_que_ela_suma(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Uma coluna arrastada a 3px some, e ela não tem onde pegar de novo."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert gui_prefs.guardar_largura_de_coluna(TABELA, "nome", 3) == gui_prefs.PISO_DA_COLUNA
    assert gui_prefs.guardar_largura_de_coluna(TABELA, "nome", 9999) == gui_prefs.TETO_DA_COLUNA


def test_o_gesto_da_largura_recusa_tabela_e_numero_que_nao_existem(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    ctx = Contexto(state={}, mesa=[], conectados=[], estados={})
    with pytest.raises(ValueError, match="tabela"):
        a10_perfis.largura_da_coluna(
            ctx, {"tabela": "a-de-outra-aba", "coluna": "nome", "px": "200"}, None)
    with pytest.raises(ValueError, match="coluna"):
        a10_perfis.largura_da_coluna(ctx, {"tabela": TABELA, "px": "200"}, None)
    with pytest.raises(ValueError, match="pixels"):
        a10_perfis.largura_da_coluna(
            ctx, {"tabela": TABELA, "coluna": "nome", "px": "larguinho"}, None)


def test_mordida_1_arrancar_a_gravacao_da_largura_reprova(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """ARRANQUE a gravação e veja a régua reprovar.

    A cura arrancada é `save_gui_prefs` — o gesto passa a fazer tudo o que fazia
    (aparar, devolver o número, pintar) MENOS gravar. É o defeito mais caro
    desta família, porque a tela continua certa: a coluna fica onde ela a
    deixou, e só na próxima abertura ela descobre que nada foi lembrado.
    """
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(gui_prefs, "save_gui_prefs", lambda _p: None)
    gui_prefs.guardar_largura_de_coluna(TABELA, "nome", 315)
    assert gui_prefs.larguras_da_tabela(TABELA) == {}, (
        "com a gravação arrancada a largura NÃO pode voltar — se este `assert` "
        "falhar, a régua está lendo uma memória de processo e não o disco")


def test_mordida_2_devolver_ajuste_proprio_no_th_reprova() -> None:
    """DEVOLVA `Ajuste próprio` ao `<th>` e veja o gerador RECUSAR de escrever."""
    aba10 = _gerador()
    html = onde.pagina("10-perfis.html").read_text(encoding="utf-8")
    aba10._conferir(html)

    torto = html.replace(">Status<span class=\"puxador\"",
                         ">Ajuste próprio<span class=\"puxador\"", 1)
    assert torto != html, "a mordida não mordeu — o rótulo mudou de forma"
    with pytest.raises(SystemExit, match="Status"):
        aba10._conferir(torto)


def test_mordida_3_trocar_o_duplo_clique_por_clique_simples_reprova() -> None:
    """ARRANQUE o `pointer-events:none` da seta e veja reprovar."""
    aba10 = _gerador()
    html = onde.pagina("10-perfis.html").read_text(encoding="utf-8")
    regra = re.search(r"\.ordena\{[^}]*\}", html)
    assert regra is not None
    torto = html.replace(regra.group(0),
                         regra.group(0).replace("pointer-events:none;", ""), 1)
    assert torto != html, "a mordida não mordeu — a regra mudou de forma"
    with pytest.raises(SystemExit, match="pointer-events"):
        aba10._conferir(torto)


def test_os_dois_gestos_nao_perderam_o_nome_ao_virar_icone() -> None:
    """Troca de invólucro não troca o nome do gesto — e há dono dos dois lados."""
    html = onde.pagina("10-perfis.html").read_text(encoding="utf-8")
    from hefesto_dualsense4unix.interface import pacotes

    assert 'class="icone-rot" data-hef-gesto="recarregar"' in html, (
        "o gesto `recarregar` não é mais um ícone do rótulo")
    assert 'data-hef-gesto="voltar-a-de-ontem"' not in html, (
        "o `voltar-a-de-ontem` voltou à página 10")
    for nome in ("recarregar", "voltar-a-de-ontem"):
        assert pacotes.gesto_da_pagina(a10_perfis.PAGINA, nome) is not None, (
            f"o gesto `{nome}` perdeu o dono no pacote")


def test_os_tres_gestos_novos_tem_dono() -> None:
    """Um `data-hef-gesto` sem `@gesto` atrás responde CALADO no stdout dela."""
    from hefesto_dualsense4unix.interface import pacotes

    for nome in ("procurar", "ordenar", "largura-da-coluna"):
        assert pacotes.gesto_da_pagina(a10_perfis.PAGINA, nome) is not None, (
            f"o gesto `{nome}` está na página e não tem dono")


def test_a_lupa_nao_manda_gesto_nenhum_ao_python() -> None:
    """Abrir o campo é `classList.toggle` — e endereçar por `data-papel` custava."""
    html = onde.pagina("10-perfis.html").read_text(encoding="utf-8")
    assert 'data-papel="abrir-a-lupa"' not in html
    assert 'class="icone-rot lupa"' in html


def test_o_blocos_e_as_tres_listas_saem_da_mesma_lista(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """O `<tbody>` pronto e as três colunas não podem discordar de ordem."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    from hefesto_dualsense4unix.profiles import loader
    from hefesto_dualsense4unix.profiles.schema import MatchAny, Profile

    perfis = [Profile(name=n, match=MatchAny()) for n in ("Zelda", "Ação", "Mario")]
    monkeypatch.setattr(loader, "load_all_profiles", lambda *a, **k: perfis)
    monkeypatch.setattr(a10_perfis, "_ESCOLHIDO", "", raising=False)
    gui_prefs.guardar_ordem_da_tabela(TABELA, "nome", "asc")

    ctx = Contexto(state={"active_profile": "Zelda"}, mesa=[], conectados=[],
                   estados={})
    carga = a10_perfis.pacote(ctx)
    do_blocos = re.findall(
        r'data-hef="perfis\.linha\.nome"[^>]*>([^<]*)</td>',
        carga["blocos"][a10_perfis.SELETOR_DA_LISTA])
    assert do_blocos == carga["perfis.linha.nome"], (
        "o `<tbody>` e a lista `perfis.linha.nome` saíram em ordens "
        "diferentes — no tique seguinte a tela escreve o nome de um perfil na "
        "linha de outro, e o realce fica no errado")
    assert do_blocos == ["Ação", "Mario", "Zelda"], (
        f"a ordem escolhida não chegou à tela: {do_blocos}")
