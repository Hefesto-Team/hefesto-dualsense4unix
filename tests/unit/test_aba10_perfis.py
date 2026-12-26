from __future__ import annotations

import contextlib
import os
import re
from collections import Counter
from html import unescape
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.app import gui_prefs
from hefesto_dualsense4unix.integrations import jogos_locais
from hefesto_dualsense4unix.interface import gerar, onde, pacotes
from hefesto_dualsense4unix.interface.pacotes import Contexto, a10_perfis
from hefesto_dualsense4unix.profiles import estilos_de_jogo, jogo_desinstalado, loader
from hefesto_dualsense4unix.profiles.schema import (
    PRIORIDADE_MAXIMA,
    MatchAny,
    MatchCriteria,
    Profile,
)
from hefesto_dualsense4unix.profiles.simple_match import simple_extra
from hefesto_dualsense4unix.utils import session
from hefesto_dualsense4unix.utils.maquina import comando_do_evento
from tests.unit.test_aba02_controles import CHROME, _bootstrap_do_piloto
from tests.unit import apoio_a_conexoes_cabe_na_tela as tela
from tests.unit.apoio_a_conexoes_cabe_na_tela import _no_webkit


@pytest.fixture(autouse=True)
def _memoria_limpa(monkeypatch: pytest.MonkeyPatch) -> None:
    for atributo, valor in (("_ESCOLHIDO", ""), ("_ARMADO", None), ("_PROCURA", ""),
                            ("_PINTADO_PARA", ""), ("_ULTIMO_TIQUE", 0.0)):
        monkeypatch.setattr(a10_perfis, atributo, valor, raising=False)


def _desenho(pagina: str = a10_perfis.PAGINA) -> str:
    html = onde.pagina(pagina).read_text(encoding="utf-8")
    html = re.sub(r"<!--.*?-->", "", html, flags=re.S)
    return re.sub(r"<(style|script)\b.*?</\1>", "", html, flags=re.S)


class Ponte:
    def __init__(self, estado: dict[str, Any]) -> None:
        self.estado = estado
        self.trocas: list[str] = []

    def resultado(self, metodo: str, *a: Any, **kw: Any) -> Any:
        if metodo == "profile.switch":
            self.trocas.append(str(kw["name"]))
            self.estado["active_profile"] = str(kw["name"])
        return {}

    def profile_reaplicar(self, nome: str, *, prender: bool = False) -> bool:
        return True

    def profile_switch(self, nome: str) -> bool:
        return True

    def chamar(self, metodo: str, *a: Any, **kw: Any) -> Any:
        return True


@pytest.fixture
def lar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    alvo = tmp_path / "profiles"
    alvo.mkdir()

    def _falso(ensure: bool = False) -> Path:
        if ensure:
            alvo.mkdir(parents=True, exist_ok=True)
        return alvo

    monkeypatch.setattr(loader, "profiles_dir", _falso)
    return alvo


def _ctx(ativo: str = "Elden Ring") -> Contexto:
    return Contexto(state={"active_profile": ativo}, mesa=[], conectados=[], estados={})


def _guardar(nome: str, prioridade: int = 10, classe: str | None = None) -> None:
    regra = MatchCriteria(window_class=[classe]) if classe else MatchAny()
    loader.save_profile(Profile(name=nome, match=regra, priority=prioridade), origem="régua")


def _linhas(ctx: Contexto) -> list[str]:
    html = a10_perfis.pacote(ctx)["blocos"][a10_perfis.SELETOR_DA_LISTA]
    return [x for x in html.splitlines() if "<tr" in x]


def test_o_clique_deixa_o_cabecalho_e_o_editor_no_mesmo_perfil(lar: Path) -> None:
    _guardar("Elden Ring", 40, "steam_app_9924912")
    _guardar("Ficticio03", 30, "steam_app_9967153")
    ctx = _ctx("Elden Ring")
    ponte = Ponte(ctx.state)

    a10_perfis.selecionar(ctx, {"hefPerfil": "Ficticio03"}, ponte)

    assert ctx.state["active_profile"] == "Ficticio03" and ponte.trocas == ["Ficticio03"]
    linhas = _linhas(ctx)
    abertas = [x for x in linhas if 'aria-selected="true"' in x]
    valendo = [x for x in linhas if 'class="ativo"' in x]
    assert len(abertas) == 1 and len(valendo) == 1
    assert abertas == valendo, "a linha aberta no editor é a linha do perfil que vale"
    assert 'data-hef-perfil="Ficticio03"' in abertas[0]


def _aberto(nome: str) -> None:
    a10_perfis._ESCOLHIDO = nome


def test_o_aplicar_em_grava_o_alvo_e_o_pacote_acende_o_botao(lar: Path) -> None:
    _guardar("Menu do PC")
    _aberto("Menu do PC")
    ctx = _ctx("Menu do PC")
    fora = a10_perfis.pacote(ctx)
    assert fora["editor.alvo.navegacao"] == "sim", "sem escolha, o perfil sem jogo é de Navegação"

    a10_perfis.editor_alvo(ctx, {"v": "programas", "texto": "Jogos"}, Ponte(ctx.state))

    assert loader.load_profile("Menu do PC").alvo == "programas"
    fora = a10_perfis.pacote(ctx)
    assert fora["editor.alvo.programas"] == "sim" and fora["editor.alvo.navegacao"] == ""


@pytest.mark.parametrize("alvo", sorted(a10_perfis.ALVOS_DO_PERFIL))
def test_cada_lugar_da_lista_grava_e_acende_so_o_seu_botao(lar: Path, alvo: str) -> None:
    _guardar("Menu do PC")
    _aberto("Menu do PC")
    ctx = _ctx("Menu do PC")
    a10_perfis.editor_alvo(ctx, {"v": alvo}, Ponte(ctx.state))
    assert loader.load_profile("Menu do PC").alvo == alvo
    fora = a10_perfis.pacote(ctx)
    acesos = [a for a in a10_perfis.ALVOS_DO_PERFIL if fora[f"editor.alvo.{a}"] == "sim"]
    assert acesos == [alvo]


@pytest.mark.parametrize("momento", sorted(a10_perfis.EVENTOS_DO_PERFIL))
def test_cada_momento_da_lista_grava_no_perfil_de_eventos(lar: Path, momento: str) -> None:
    _guardar("Ao pausar")
    _aberto("Ao pausar")
    ctx, ponte = _ctx("Ao pausar"), Ponte({})
    a10_perfis.editor_alvo(ctx, {"v": "eventos"}, ponte)
    relato = a10_perfis.editor_quando(ctx, {"valor": momento, "evento": "change"}, ponte)["relato"]
    assert loader.load_profile("Ao pausar").evento == momento
    assert relato.endswith(f"· quando: {a10_perfis.ROTULO_DO_MOMENTO[momento]}")


def test_um_alvo_que_nao_existe_recusa_sem_gravar(lar: Path) -> None:
    _guardar("Menu do PC")
    _aberto("Menu do PC")
    with pytest.raises(RuntimeError, match="não é um lugar onde o perfil vale"):
        a10_perfis.editor_alvo(_ctx("Menu do PC"), {"v": "lua"}, Ponte({}))
    assert loader.load_profile("Menu do PC").alvo is None


def test_sair_de_eventos_leva_o_momento_e_o_comando(lar: Path) -> None:
    _guardar("Ao pausar")
    _aberto("Ao pausar")
    ctx, ponte = _ctx("Ao pausar"), Ponte({})
    a10_perfis.editor_alvo(ctx, {"v": "eventos"}, ponte)
    a10_perfis.editor_quando(ctx, {"valor": "pausa", "evento": "change"}, ponte)
    a10_perfis.editor_quando(
        ctx, {"valor": "~/pausa.sh", "que": "comando", "evento": "change"}, ponte)
    perfil = loader.load_profile("Ao pausar")
    assert (perfil.alvo, perfil.evento, comando_do_evento("Ao pausar")) == (
        "eventos", "pausa", "~/pausa.sh")

    fora = a10_perfis.pacote(ctx)
    assert fora["editor.alvo.eventos"] == "sim"

    a10_perfis.editor_alvo(ctx, {"v": "jogos"}, ponte)
    perfil = loader.load_profile("Ao pausar")
    assert (perfil.alvo, perfil.evento, comando_do_evento("Ao pausar")) == ("jogos", None, "")


def test_o_quando_so_aceita_os_momentos_da_lista_e_o_clique_solto_nao_grava(lar: Path) -> None:
    _guardar("Ao pausar")
    _aberto("Ao pausar")
    ctx, ponte = _ctx("Ao pausar"), Ponte({})
    with pytest.raises(RuntimeError, match="não é um momento que o perfil conhece"):
        a10_perfis.editor_quando(ctx, {"valor": "sempre", "evento": "change"}, ponte)
    assert a10_perfis.editor_quando(ctx, {"valor": "menu", "evento": "click"}, ponte) is None
    assert loader.load_profile("Ao pausar").evento is None


def test_o_relato_do_alvo_e_do_momento_diz_o_rotulo_e_nao_o_valor_gravado(lar: Path) -> None:
    _guardar("Ao conectar")
    _aberto("Ao conectar")
    ctx, ponte = _ctx("Ao conectar"), Ponte({})
    relato = a10_perfis.editor_alvo(ctx, {"v": "navegacao"}, ponte)["relato"]
    assert relato.endswith("· aplica em Navegação")
    a10_perfis.editor_alvo(ctx, {"v": "eventos"}, ponte)
    relato = a10_perfis.editor_quando(
        ctx, {"valor": "controle_conectado", "evento": "change"}, ponte)["relato"]
    assert relato.endswith("· quando: Controle conectado")
    assert set(a10_perfis.ROTULO_DO_ALVO) == set(a10_perfis.ALVOS_DO_PERFIL)
    assert set(a10_perfis.ROTULO_DO_MOMENTO) == set(a10_perfis.EVENTOS_DO_PERFIL)


def test_o_nome_do_jogo_mostra_o_nome_e_grava_o_numero(
        lar: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(a10_perfis, "_nomes_dos_jogos", lambda: {"9967153": "Ficticio03"})
    monkeypatch.setattr(a10_perfis, "_ofertas_de_jogos", lambda *a, **k: [])
    _guardar("Ficticio03", 30, "steam_app_9967153")
    _guardar("Meu jogo", 20)
    _aberto("Ficticio03")
    ctx = _ctx("Ficticio03")
    assert a10_perfis.pacote(ctx)["editor.jogo"] == "Ficticio03"

    _aberto("Meu jogo")
    resposta = a10_perfis.editor_jogo(
        _ctx("Meu jogo"), {"valor": "ficticio03", "evento": "change"}, Ponte({}))
    assert simple_extra(loader.load_profile("Meu jogo").match) == "9967153"
    assert resposta["mesa"]["editor.jogo"] == "Ficticio03"
    assert a10_perfis.pacote(_ctx("Meu jogo"))["editor.jogo"] == "Ficticio03"


def test_qual_vale_primeiro_aparece_so_com_dois_perfis_do_jogo(lar: Path) -> None:
    _guardar("Ficticio03", 30, "steam_app_9967153")
    _guardar("Navegar", 0)
    _aberto("Ficticio03")
    ctx = _ctx("Ficticio03")
    assert a10_perfis.pacote(ctx)["editor.ordem.ha"] == ""
    _guardar("Ficticio03 online", 20, "steam_app_9967153")
    fora = a10_perfis.pacote(ctx)
    assert fora["editor.ordem.ha"] == "sim"
    assert fora["blocos"][a10_perfis.SELETOR_DA_ORDEM].count("<li") == 2
    assert ":has(ol:empty)" not in _desenho()


def test_os_valores_da_nova_ordem_nunca_empatam_e_respeitam_o_teto() -> None:
    f = a10_perfis._valores_da_nova_ordem
    assert f([30, 20, 10], PRIORIDADE_MAXIMA) == [30, 20, 10], "reaproveita o que o grupo já tem"
    assert f([10, 10, 10], PRIORIDADE_MAXIMA) == [12, 11, 10], "o empate abre degraus"
    teto = PRIORIDADE_MAXIMA
    assert f([teto, teto, teto], teto) == [teto, teto - 1, teto - 2]
    assert f([0, 0], teto) == [1, 0]
    assert f([5], teto) == [5]


def test_arrastar_regrava_a_ordem_do_mesmo_jogo(lar: Path) -> None:
    for nome, prioridade in (("Souls A", 30), ("Souls B", 20), ("Souls C", 10)):
        _guardar(nome, prioridade, "steam_app_9924912")
    _guardar("Outro jogo", 99, "steam_app_9967153")
    _aberto("Souls A")
    ctx, ponte = _ctx("Souls A"), Ponte({})

    resposta = a10_perfis.editor_ordem(ctx, {"hefPerfil": "Souls C", "posNova": "1"}, ponte)

    assert resposta is not None and "Souls C vale primeiro" in str(resposta)
    prioridades = {p.name: p.priority for p in loader.load_all_profiles()}
    assert prioridades["Souls C"] == 30 and prioridades["Souls A"] == 20
    assert prioridades["Souls B"] == 10, "os valores do grupo são reaproveitados, não inventados"
    assert prioridades["Outro jogo"] == 99, "o perfil de OUTRO jogo não é tocado"
    html = a10_perfis.pacote(ctx)["blocos"][a10_perfis.SELETOR_DA_ORDEM]
    assert [m for m in re.findall(r'data-hef-perfil="([^"]+)"', html)] == [
        "Souls C", "Souls A", "Souls B"]


def test_arrastar_para_onde_ja_esta_nao_grava_nada(lar: Path) -> None:
    for nome, prioridade in (("Souls A", 30), ("Souls B", 20)):
        _guardar(nome, prioridade, "steam_app_9924912")
    _aberto("Souls A")
    antes = {p.name: p.model_dump_json() for p in loader.load_all_profiles()}
    resposta = a10_perfis.editor_ordem(
        _ctx("Souls A"), {"hefPerfil": "Souls A", "posNova": "1"}, Ponte({}))
    assert resposta is None
    assert {p.name: p.model_dump_json() for p in loader.load_all_profiles()} == antes


@pytest.mark.parametrize("pedido", [
    {"hefPerfil": "Souls B"},
    {"hefPerfil": "Souls B", "posNova": ""},
])
def test_o_clique_solto_num_item_da_ordem_nao_e_arrasto(lar: Path, pedido: dict[str, str]) -> None:
    for nome, prioridade in (("Souls A", 30), ("Souls B", 20)):
        _guardar(nome, prioridade, "steam_app_9924912")
    _aberto("Souls A")
    antes = {p.name: p.model_dump_json() for p in loader.load_all_profiles()}
    assert a10_perfis.editor_ordem(_ctx("Souls A"), pedido, Ponte({})) is None
    assert {p.name: p.model_dump_json() for p in loader.load_all_profiles()} == antes


@pytest.mark.parametrize("pedido", [
    {"hefPerfil": "Souls A", "posNova": "x"},
    {"hefPerfil": "Souls A", "posNova": "9"},
    {"hefPerfil": "Outro jogo", "posNova": "1"},
])
def test_arrastar_para_lugar_nenhum_recusa_sem_gravar(lar: Path, pedido: dict[str, str]) -> None:
    for nome, prioridade in (("Souls A", 30), ("Souls B", 20)):
        _guardar(nome, prioridade, "steam_app_9924912")
    _guardar("Outro jogo", 99, "steam_app_9967153")
    _aberto("Souls A")
    with pytest.raises(RuntimeError, match="Nada foi salvo"):
        a10_perfis.editor_ordem(_ctx("Souls A"), pedido, Ponte({}))
    assert {p.name: p.priority for p in loader.load_all_profiles()} == {
        "Souls A": 30, "Souls B": 20, "Outro jogo": 99}


TABELA = a10_perfis.TABELA_DA_LISTA


LISTA = [
    {"nome": "Ficticio01", "prioridade": "90", "quando": "Jogo · ficticio02.exe",
     "ativo": True, "dica": ""},
    {"nome": "Ação", "prioridade": "9", "quando": "Todos — quando nenhum casa",
     "ativo": False, "dica": ""},
    {"nome": "Elden Ring", "prioridade": "85", "quando": "Jogo da Steam · 9924912",
     "ativo": False, "dica": "disputa este jogo com outro perfil"},
]


def test_a_lupa_acha_o_nome_do_jogo_sem_acento_e_sem_caixa(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(a10_perfis, "_PROCURA", "FICTICIO01")
    assert [x["nome"] for x in a10_perfis._filtrada(LISTA)] == ["Ficticio01"]

    monkeypatch.setattr(a10_perfis, "_PROCURA", "acao")
    assert [x["nome"] for x in a10_perfis._filtrada(LISTA)] == ["Ação"]

    monkeypatch.setattr(a10_perfis, "_PROCURA", "9924912")
    assert [x["nome"] for x in a10_perfis._filtrada(LISTA)] == ["Elden Ring"]

    monkeypatch.setattr(a10_perfis, "_PROCURA", "disputa")
    assert [x["nome"] for x in a10_perfis._filtrada(LISTA)] == ["Elden Ring"]


def test_o_campo_vazio_devolve_as_linhas_todas(
        monkeypatch: pytest.MonkeyPatch) -> None:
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
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    ctx = Contexto(state={}, mesa=[], conectados=[], estados={})
    for bruto in ({}, {"coluna": ""}, {"coluna": "plastico"}):
        with pytest.raises(ValueError, match="coluna"):
            a10_perfis.ordenar(ctx, bruto, None)


def test_a_seta_acende_so_na_coluna_escolhida(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    gui_prefs.guardar_ordem_da_tabela(TABELA, "modificado", "desc")
    assert a10_perfis._seta_da_coluna("modificado") == "↓"
    assert a10_perfis._seta_da_coluna("nome") == ""
    assert a10_perfis._seta_da_coluna("criado") == ""


def test_a_largura_volta_depois_de_fechar_e_reabrir(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    gui_prefs.guardar_largura_de_coluna(TABELA, "nome", 315)
    assert (tmp_path / "hefesto-dualsense4unix" / "gui_preferences.json").exists()
    assert gui_prefs.larguras_da_tabela(TABELA) == {"nome": 315}
    assert a10_perfis._larguras_em_texto(TABELA) == "nome:315"


def test_o_piso_da_coluna_impede_que_o_usuario_suma(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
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


def test_a_largura_se_le_do_disco_e_nao_da_memoria_do_processo(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(gui_prefs, "save_gui_prefs", lambda _p: None)
    gui_prefs.guardar_largura_de_coluna(TABELA, "nome", 315)
    assert gui_prefs.larguras_da_tabela(TABELA) == {}, (
        "com a gravação arrancada a largura NÃO pode voltar — se este `assert` "
        "falhar, a régua está lendo uma memória de processo e não o disco")


AS_COLUNAS = r"""(function(){
  var tab = document.querySelector('table[data-tabela="10-perfis.lista"]');
  function larguras(){ return Array.prototype.map.call(tab.querySelectorAll('th'), function(t){
    return Math.round(t.getBoundingClientRect().width); }); }
  var aberta = larguras();
  tab.querySelector('col[data-coluna="modificado"]').style.width = '154px';
  var presa = larguras();
  dispatchEvent(new Event('resize'));
  return JSON.stringify({aberta: aberta, presa: presa, depois: larguras()});
})()"""
A_ESCOLHIDA = """document.querySelector('table[data-tabela="10-perfis.lista"]').dataset.larguras = 'criado:200'"""


def test_a_janela_que_muda_de_tamanho_refaz_as_colunas_e_guarda_a_escolhida() -> None:
    gerar.garantir()
    solta, _, escolhida = _no_webkit(onde.PUBLICADO / "10-perfis.html", (1212, 809),
                                     [AS_COLUNAS, A_ESCOLHIDA, AS_COLUNAS])
    assert solta["depois"] == solta["aberta"] != solta["presa"]
    assert escolhida["depois"] == escolhida["aberta"] != escolhida["presa"]
    assert escolhida["depois"][1] == 200


A_LETRA_ATRASADA = """<style>.chegou table[data-tabela] th{font-size:18px !important}</style><script>
  Object.defineProperty(document, 'fonts', {value: {ready: new Promise(function(chegou){
    addEventListener('load', function(){ document.documentElement.classList.add('chegou'); chegou(); }); })}});
</script>"""
A_LETRA_CHEGOU_TARDE = r"""(function(){
  var ths = document.querySelectorAll('table[data-tabela] th');
  function ler(){ return Array.prototype.map.call(ths, function(t){ var p = t.querySelector('.puxador');
    var l = Math.round(t.getBoundingClientRect().width); return [l, p ? Number(p.dataset.px) : l]; }); }
  var aberta = ler();
  dispatchEvent(new Event('resize'));
  return JSON.stringify({aberta: aberta, refeita: ler()});
})()"""


def test_a_coluna_se_mede_com_a_letra_da_tela_e_a_borda_guarda_a_largura_que_se_ve(
        tmp_path: Path) -> None:
    gerar.garantir()
    no_piso = tmp_path / "10-perfis.html"
    no_piso.write_text((onde.PUBLICADO / "10-perfis.html").read_text(encoding="utf-8").replace(
        "</head>", A_LETRA_ATRASADA + "</head>", 1), encoding="utf-8")
    lido = _no_webkit(no_piso, (1212, 809), [A_LETRA_CHEGOU_TARDE])[0]
    assert lido["aberta"] == lido["refeita"]
    assert all(abs(vista - guardada) <= 1 for vista, guardada in lido["aberta"]), lido


O_QUE_PASSA_DA_BORDA = r"""(function(){
  function caixa(e){ return e.getBoundingClientRect(); }
  function texto(e){ var g = document.createRange(); g.selectNodeContents(e); return caixa(g); }
  function dentro(a, b){ return a.left >= b.left - 1 && a.right <= b.right + 1; }
  var fora = [], botoes = 0, nomes = 0;
  document.querySelectorAll('.quadro button, .quadro .btn').forEach(function(b){
    if(!caixa(b).width || b.closest('.escolha-gesto')) return;
    botoes++;
    if(!dentro(texto(b), caixa(b)) || b.scrollWidth > b.clientWidth + 1 || !dentro(caixa(b), caixa(b.parentElement))
       || !dentro(caixa(b), caixa(b.closest('.quadro')))
       || (b.closest('.sr-log') && document.elementFromPoint(caixa(b).left + 20, caixa(b).bottom - .5) !== b)) fora.push(b.textContent.trim()); });
  document.querySelectorAll('.tab.bt2 td.b, .campo > span:first-child').forEach(function(n){
    if(!caixa(n).width) return;
    nomes++;
    if(texto(n).right > caixa(n.nextElementSibling.querySelector('select, input, button')).left) fora.push(n.textContent.trim()); });
  document.querySelectorAll('.saude .selo').forEach(function(p){
    nomes++;
    var risco = getComputedStyle(p, '::after');
    var lados = ['Top', 'Right', 'Bottom', 'Left'].map(function(l){ return parseFloat(risco['border' + l + 'Width']) || 0; });
    if(caixa(p).height > caixa(p.parentElement).height
       || (p.classList.contains('ok') && Math.min.apply(null, lados) < 2)) fora.push(p.textContent.trim()); });
  document.querySelectorAll('.quadro-topo .cadeado .p').forEach(function(p){
    if(caixa(p).left - caixa(p.parentElement).left < 9) fora.push('ponto: ' + p.parentElement.textContent.trim()); });
  return JSON.stringify({largura: innerWidth, botoes: botoes, nomes: nomes, fora: fora});
})()"""


@pytest.mark.parametrize(("pagina", "botoes", "nomes"), [
    ("05-vibracao.html", 6, 0), ("06-navegacao.html", 10, 22), ("09-sistema.html", 14, 7), ("10-perfis.html", 8, 3)])
def test_na_menor_janela_os_textos_cabem_nos_botoes_e_os_nomes_nao_entram_nos_campos(
        monkeypatch: pytest.MonkeyPatch, pagina: str, botoes: int, nomes: int) -> None:
    gerar.garantir()
    abrir = tela._a_view_de

    def a_metade(tamanho: tuple[int, int]) -> tuple[Any, Any, bool]:
        view, janela, destruir = abrir(tamanho)
        view.set_zoom_level(0.5)
        return view, janela, destruir

    monkeypatch.setattr(tela, "_a_view_de", a_metade)
    lido = _no_webkit(onde.PUBLICADO / pagina, (606, 404), [O_QUE_PASSA_DA_BORDA])[0]
    assert lido["largura"] == 1212 and lido["botoes"] >= botoes and lido["nomes"] >= nomes, lido
    assert lido["fora"] == []


def test_os_dois_gestos_nao_perderam_o_nome_ao_virar_icone() -> None:
    html = onde.pagina(a10_perfis.PAGINA).read_text(encoding="utf-8")
    assert 'class="icone-rot" data-hef-gesto="recarregar"' in html, (
        "o gesto `recarregar` não é mais um ícone do rótulo")
    assert 'data-hef-gesto="voltar-a-de-ontem"' not in html, (
        "o `voltar-a-de-ontem` voltou à página 10")
    for nome in ("recarregar", "voltar-a-de-ontem"):
        assert pacotes.gesto_da_pagina(a10_perfis.PAGINA, nome) is not None, (
            f"o gesto `{nome}` perdeu o dono no pacote")


def test_os_tres_gestos_novos_tem_dono() -> None:
    for nome in ("procurar", "ordenar", "largura-da-coluna"):
        assert pacotes.gesto_da_pagina(a10_perfis.PAGINA, nome) is not None, (
            f"o gesto `{nome}` está na página e não tem dono")


def test_a_lupa_nao_manda_gesto_nenhum_ao_python() -> None:
    html = onde.pagina(a10_perfis.PAGINA).read_text(encoding="utf-8")
    assert 'data-papel="abrir-a-lupa"' not in html
    assert 'class="icone-rot lupa"' in html


def test_o_blocos_e_as_tres_listas_saem_da_mesma_lista(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    perfis = [Profile(name=n, match=MatchAny()) for n in ("Zelda", "Ação", "Mario")]
    monkeypatch.setattr(loader, "load_all_profiles", lambda *a, **k: perfis)
    monkeypatch.setattr(loader, "perfis_para_consulta", lambda *a, **k: perfis)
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


FREESTYLE = loader.NOME_DO_PADRAO
CORRIDA = "Corrida"
AVATAR = "Avatar Legends"


class PonteDeMentira:
    def __init__(self) -> None:
        self.chamadas: list[str] = []

    def profile_switch(self, nome: str) -> bool:
        self.chamadas.append(f"profile_switch:{nome}")
        return True

    def profile_reaplicar(self, nome: str, *, prender: bool = False) -> bool:
        self.chamadas.append(f"profile_reaplicar:{nome}")
        return True

    def chamar(self, metodo: str, *a: Any, **kw: Any) -> Any:
        self.chamadas.append(f"chamar:{metodo}")
        return True

    def resultado(self, metodo: str, *a: Any, **kw: Any) -> Any:
        self.chamadas.append(f"resultado:{metodo}")
        return {}


def _o_disco(*, so_o_freestyle: bool = False) -> Path:
    loader.save_profile(Profile(name=FREESTYLE, match=MatchAny()), origem="régua")
    if not so_o_freestyle:
        for prioridade in (59, 60):
            loader.save_profile(
                Profile(name=CORRIDA, match=MatchCriteria(window_class=["corrida"]),
                        priority=prioridade), origem="régua")
    session.save_freestyle_ligado(True)
    return loader.profiles_dir() / f"{loader.SLUG_DO_PADRAO}.json"


def _ctx_do_freestyle() -> Contexto:
    state = {"active_profile": FREESTYLE, "freestyle_ligado": True,
             "window_detect_last_class": "corrida_jogo"}
    return Contexto(state=state, mesa=[], conectados=[], estados={})


def _estilo_que_grava() -> str:
    return next(e.chave for e in estilos_de_jogo.ESTILOS if e.chave not in estilos_de_jogo.SEM_COR)


def _aberto_no_editor() -> str:
    html = a10_perfis.pacote(_ctx_do_freestyle())["blocos"].get(a10_perfis.SELETOR_DA_LISTA, "")
    marcadas = [x.split('data-hef-perfil="')[1].split('"')[0]
                for x in html.splitlines() if 'aria-selected="true"' in x]
    assert len(marcadas) == 1, f"o editor deve abrir numa linha só: {marcadas!r}"
    return marcadas[0]


GESTOS_DO_EDITOR: dict[str, tuple[Any, dict[str, Any]]] = {
    "perfis.renomear": (a10_perfis.perfis_renomear, {"valor": "Corrida 2"}),
    "editor.estilo": (a10_perfis.editor_estilo, {"valor": _estilo_que_grava()}),
    "editor.jogo": (a10_perfis.editor_jogo, {"valor": "corrida.exe"}),
    "duplicar": (a10_perfis.duplicar, {}),
    "voltar-a-de-ontem": (a10_perfis.voltar_a_de_ontem, {}),
}


@pytest.fixture
def alvos(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    lidos: list[str] = []
    ler, restaurar = loader.load_profile, loader.restaurar_do_historico

    def _ler(nome: str, *a: Any, **kw: Any) -> Any:
        lidos.append(nome)
        return ler(nome, *a, **kw)

    def _restaurar(nome: str, *a: Any, **kw: Any) -> Any:
        lidos.append(nome)
        return restaurar(nome, *a, **kw)

    monkeypatch.setattr(loader, "load_profile", _ler)
    monkeypatch.setattr(loader, "restaurar_do_historico", _restaurar)
    return lidos


@pytest.mark.parametrize("gesto", list(GESTOS_DO_EDITOR))
def test_o_gesto_mira_o_perfil_que_o_editor_pinta(gesto: str, alvos: list[str]) -> None:
    arquivo = _o_disco()
    antes = arquivo.read_bytes()
    pintado = _aberto_no_editor()
    assert pintado == CORRIDA, f"o editor abriu em {pintado!r}, e a lista só tem a Corrida"

    funcao, o = GESTOS_DO_EDITOR[gesto]
    alvos.clear()
    with contextlib.suppress(RuntimeError):
        funcao(_ctx_do_freestyle(), dict(o), PonteDeMentira())

    assert alvos, f"{gesto}: o gesto não leu perfil nenhum do disco"
    releitura_do_novo = {o["valor"]} if gesto == "perfis.renomear" else set()
    assert set(alvos) - releitura_do_novo == {pintado}, (
        f"{gesto}: o editor mostra {pintado!r} e o gesto leu {alvos!r} do disco")
    assert arquivo.is_file(), f"{gesto}: o freestyle.json sumiu do disco"
    assert arquivo.read_bytes() == antes, f"{gesto}: o freestyle.json mudou"


def test_renomear_renomeia_a_corrida_e_o_freestyle_fica() -> None:
    arquivo = _o_disco()
    antes = arquivo.read_bytes()

    resposta = a10_perfis.perfis_renomear(_ctx_do_freestyle(), {"valor": "Corrida 2"}, PonteDeMentira())

    nomes = {p.name for p in loader.load_all_profiles()}
    assert nomes == {FREESTYLE, "Corrida 2"}, f"o disco ficou com {sorted(nomes)}"
    assert arquivo.read_bytes() == antes
    assert resposta is not None
    assert FREESTYLE not in str(resposta), f"a frase fala do Freestyle: {resposta!r}"


def test_a_linha_clicada_continua_sendo_o_alvo(alvos: list[str]) -> None:
    _o_disco()
    loader.save_profile(Profile(name=AVATAR, match=MatchCriteria(window_class=["avatar"])),
                        origem="régua")
    a10_perfis.selecionar(_ctx_do_freestyle(), {"hefPerfil": AVATAR}, PonteDeMentira())

    assert _aberto_no_editor() == AVATAR
    alvos.clear()
    a10_perfis.editor_estilo(_ctx_do_freestyle(), {"valor": _estilo_que_grava()}, PonteDeMentira())
    assert alvos == [AVATAR]
    assert loader.load_profile(AVATAR).estilo is not None


def _na_lingua_falsa(html: str) -> str:
    return re.sub(r">([^<>]*\w[^<>]*)<", lambda m: f">«{m.group(1)}»<", html)


def _o_que_cada_opcao_manda(html: str) -> list[str]:
    return [unescape(valor[0]) if (valor := re.findall(r'\bvalue="([^"]*)"', atributos)) else texto.strip()
            for atributos, texto in re.findall(r"<option([^>]*)>([^<]*)", html)]


def _sem_identificador(html: str) -> list[str]:
    opcoes = [texto for atributos, texto in re.findall(r"<option([^>]*)>([^<]*)", html)
              if "value=" not in atributos]
    botoes = [valor[0] for atributos, miolo in re.findall(r"<button([^>]*)>(.*?)</button>", html, re.S)
              if re.search(r"data-(hef-)?gesto=", atributos)
              and (valor := re.findall(r'\bvalue="([^"]+)"', atributos))
              and unescape(valor[0]) == unescape(re.sub(r"<[^>]+>", "", miolo)).strip()]
    return opcoes + botoes


def test_a_pagina_nao_tem_opcao_sem_identificador_nem_botao_que_manda_o_texto() -> None:
    assert _sem_identificador(_desenho()) == []


def test_o_estilo_viaja_pelo_identificador_com_o_texto_da_lista_trocado() -> None:
    _o_disco()
    loader.save_profile(Profile(name=AVATAR, match=MatchCriteria(window_class=["avatar"]),
                                estilo="corrida"), origem="régua")
    a10_perfis.selecionar(_ctx_do_freestyle(), {"hefPerfil": AVATAR}, PonteDeMentira())
    carga = a10_perfis.pacote(_ctx_do_freestyle())
    lista = carga["blocos"][a10_perfis.SELETOR_DOS_ESTILOS]
    assert carga["editor.estilo"] == "corrida" and '<option value="corrida" selected>' in lista
    falsa = _na_lingua_falsa(lista)
    assert falsa.count("«") == lista.count("<option") - 1 and _sem_identificador(falsa) == []
    mandados = _o_que_cada_opcao_manda(falsa)
    assert mandados == ["-", *(e.chave for e in estilos_de_jogo.estilos_a_vista())]
    for chave in mandados[1:]:
        a10_perfis.editor_estilo(_ctx_do_freestyle(), {"valor": chave, "rotulo": "«»"},
                                 PonteDeMentira())
        assert loader.load_profile(AVATAR).estilo == chave
    a10_perfis.editor_estilo(_ctx_do_freestyle(), {"valor": mandados[0]}, PonteDeMentira())
    assert loader.load_profile(AVATAR).estilo is None
    with pytest.raises(RuntimeError, match="não é um dos estilos"):
        a10_perfis.editor_estilo(_ctx_do_freestyle(), {"valor": "Corrida"}, PonteDeMentira())


def test_so_o_freestyle_no_disco_e_recusa(alvos: list[str]) -> None:
    arquivo = _o_disco(so_o_freestyle=True)
    antes = arquivo.read_bytes()

    with pytest.raises(RuntimeError, match="escolha um perfil"):
        a10_perfis.perfis_renomear(_ctx_do_freestyle(), {"valor": "Outro"}, PonteDeMentira())
    with pytest.raises(RuntimeError, match="escolha um perfil"):
        a10_perfis.voltar_a_de_ontem(_ctx_do_freestyle(), {}, PonteDeMentira())

    assert alvos == []
    assert arquivo.read_bytes() == antes


VIAS_DA_MESA = [vias for n in range(5) for vias in ((("usb", "bt") * 2)[:n], (("bt", "usb") * 2)[:n])]
LER_A_TABELA = """() => {
  const linhas = [...document.querySelectorAll('.tab.miuda tbody tr')];
  return {altura: document.querySelector('.tab.miuda').getBoundingClientRect().height,
    linhas: linhas.map(l => {
      const faixa = l.querySelector('.pl');
      const seVe = e => getComputedStyle(e).visibility !== 'hidden';
      return {nome: l.querySelector('[data-hef="guarda.nome"]').textContent.trim(),
        faixa: getComputedStyle(faixa).backgroundColor,
        icones: [...l.querySelectorAll('.gr')].filter(seVe).length,
        pontos: [...l.querySelectorAll('.gp')].filter(seVe).length,
        dicas: [l, ...l.querySelectorAll('*')].filter(e => e.hasAttribute('data-dica') || e.title).length};
    })};
}"""


def _ctx_com(vias: tuple[str, ...]) -> Contexto:
    mesa = [{"uniq": f"aa:bb:cc:00:00:0{n}", "pref": f"p{n}", "jogador": n, "nome": f"Controle {n}",
             "via": {"usb": "USB", "bt": "BT"}[via], "cor": "white"} for n, via in enumerate(vias, 1)]
    vivos = [{"uniq": c["uniq"], "transport": via, "connected": True, "lightbar_on": True}
             for c, via in zip(mesa, vias, strict=True)]
    return Contexto(state={"active_profile": AVATAR}, mesa=mesa, conectados=vivos, estados={})


@pytest.mark.skipif(not CHROME.exists(), reason="sem o Chrome do sistema: a régua não tem motor")
def test_a_tabela_por_controle_mostra_so_quem_esta_ligado(
    lar: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from playwright.sync_api import sync_playwright

    from hefesto_dualsense4unix.interface.monta import MESA

    def carga(vias: tuple[str, ...]) -> dict[str, Any]:
        return pacotes.normalizar(a10_perfis.pacote(_ctx_com(vias)), {})

    _guardar(AVATAR)
    idas = [*VIAS_DA_MESA, ("usb", "bt"), ("usb",), ("usb", "bt")]
    with sync_playwright() as pw:
        nav = pw.chromium.launch(executable_path=str(CHROME), args=["--no-sandbox"])
        pg = nav.new_page(viewport={"width": 1212, "height": 809})
        pg.goto(onde.pagina(a10_perfis.PAGINA, publicado=True).as_uri())
        nascenca = pg.evaluate(LER_A_TABELA)
        pg.evaluate(_bootstrap_do_piloto())
        lidas = []
        for vias in idas:
            pg.evaluate("p => window.__hef.pintar(p)", carga(vias))
            lidas.append((vias, pg.evaluate(LER_A_TABELA)))
        with monkeypatch.context() as m:
            m.setattr(a10_perfis._tela, "pacote_da_aba", lambda *a, **kw: 1 / 0)
            pg.evaluate("p => window.__hef.pintar(p)", carga(("usb", "bt")))
        lidas.append(((), pg.evaluate(LER_A_TABELA)))
        nav.close()
    vazia = {"nome": "", "faixa": "rgba(0, 0, 0, 0)", "icones": 0, "pontos": 0, "dicas": 0}
    ligados = [c for c in MESA if c["conectado"]]
    assert nascenca["linhas"][len(ligados):] == [vazia] * (len(MESA) - len(ligados)), (
        f"a página nasce com controle inventado no lugar vazio: {nascenca['linhas']}")
    for vias, lida in lidas:
        cheias, vagas = lida["linhas"][:len(vias)], lida["linhas"][len(vias):]
        assert vagas == [vazia] * (len(MESA) - len(vias)), f"com {vias} o lugar vazio mostra {vagas}"
        assert [x["nome"] for x in cheias] == [
            f"Controle {n} • {'USB' if via == 'usb' else 'BT'}" for n, via in enumerate(vias, 1)], cheias
        assert all(x["icones"] and x["faixa"] != vazia["faixa"] for x in cheias), cheias
        assert abs(lida["altura"] - lidas[0][1]["altura"]) < 1, f"com {vias} a tabela muda de altura"


def test_a_primeira_visita_le_cada_atalho_uma_vez_e_ve_o_novo(
        lar: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    menu = tmp_path / "dados" / "applications"
    menu.mkdir(parents=True)
    monkeypatch.setattr(jogos_locais, "pastas_de_atalhos", lambda: [menu])
    lidos: Counter[str] = Counter()
    ler = Path.read_text

    def contar(arquivo: Path, *a: Any, **kw: Any) -> str:
        lidos[arquivo.name] += arquivo.parent == menu
        return ler(arquivo, *a, **kw)

    monkeypatch.setattr(Path, "read_text", contar)
    monkeypatch.setattr(jogos_locais, "_ATALHOS_LIDOS", None)

    def instalar(nome: str, resto: str) -> None:
        (menu / f"{nome}.desktop").write_text(
            f"[Desktop Entry]\nType=Application\nName={nome}\nCategories=Game;\n{resto}\n",
            encoding="utf-8")
        os.utime(menu, ns=(0, len(os.listdir(menu))))

    def visitar() -> str:
        lidos.clear()
        monkeypatch.setattr(jogos_locais, "_NOMES_DAS_JANELAS", None)
        monkeypatch.setattr(jogo_desinstalado, "_NOMES_DOS_JOGOS", None)
        loader.semear_perfis_dos_jogos()
        a10_perfis.pacote(_ctx())
        return a10_perfis._html_dos_jogos()

    (menu / "Quebrado.desktop").symlink_to(tmp_path / "saiu.desktop")
    instalar("Ficticio01", "Exec=steam steam://rungameid/9912345")
    instalar("Ficticio02", "Exec=ficticio02\nStartupWMClass=ficticio02")
    tela = visitar()
    assert "Ficticio01" in tela and "Ficticio02" in tela
    assert lidos.pop("Quebrado.desktop")
    assert +lidos == {"Ficticio01.desktop": 1, "Ficticio02.desktop": 1}

    instalar("Ficticio03", "Exec=ficticio03\nStartupWMClass=ficticio03")
    assert "Ficticio03" in visitar()
    assert lidos.pop("Quebrado.desktop")
    assert +lidos == {f"Ficticio0{n}.desktop": 1 for n in (1, 2, 3)}
