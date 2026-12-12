from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest


from hefesto_dualsense4unix.interface.pacotes import Contexto, a10_perfis
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.schema import (
    PRIORIDADE_MAXIMA,
    MatchAny,
    MatchCriteria,
    Profile,
)
from hefesto_dualsense4unix.utils.maquina import comando_do_evento


RAIZ = Path(__file__).resolve().parents[2]


def _desenho() -> str:
    html = (RAIZ / "src/hefesto_dualsense4unix/interface/paginas" / "10-perfis.html").read_text(encoding="utf-8")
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
    for atributo, valor in (("_ESCOLHIDO", ""), ("_ARMADO", None), ("_PROCURA", ""),
                            ("_PINTADO_PARA", ""), ("_ULTIMO_TIQUE", 0.0)):
        monkeypatch.setattr(a10_perfis, atributo, valor, raising=False)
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
    from hefesto_dualsense4unix.profiles.simple_match import simple_extra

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


