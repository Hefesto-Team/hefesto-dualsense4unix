"""O Point and click do jogo mora no perfil do jogo (D-0112-O-POINT-AND-CLICK-DO-JOGO-MORA-NO-JOGO).

Com jogo ativo, o mapa abre no jogo e mostra a tabela que o aparelho usa nele; o Guardar grava no
jogo, sem perfil novo nem troca do ativo, a troca na peça de «Vale para», e a escolha do Point and
click passa a ser o próprio jogo. MORDIDAS: a âncora que lê a escolha com jogo ativo; o Guardar sem
a semente ou sem a escolha no jogo; o molde que vira perfil novo; a peça que ignora o molde.
"""

from __future__ import annotations

from tests.conftest import exigir_gi_real

exigir_gi_real("o pacote do mapa do controle carrega o GTK")

import hashlib
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from hefesto_dualsense4unix.core import acoes_de_botao as acoes
from hefesto_dualsense4unix.interface.pacotes import Contexto
from hefesto_dualsense4unix.interface.pacotes import a13_mapa_do_controle as a13
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_que_vale
from hefesto_dualsense4unix.profiles.schema import Profile
from hefesto_dualsense4unix.utils import maquina

JOGO = "Jogo de clicar"
SOLTO = "Mapa solto"
UM = "aa:bb:cc:00:00:01"
DOIS = "aa:bb:cc:00:00:02"


def _ctx(*, escolhido: str = "", dois: bool = False) -> Contexto:
    mesa = [{"pref": "p1", "uniq": UM, "nome": "Cosmic Red", "via": "USB", "jogador": 1,
             "cor": "cosmic-red"}]
    if dois:
        mesa.append({"pref": "p2", "uniq": DOIS, "nome": "White", "via": "BT", "jogador": 2,
                     "cor": "white"})
    return Contexto(state={"active_profile": JOGO, "mouse_emulation": {"enabled": True}},
                    mesa=mesa, conectados=[{"uniq": m["uniq"]} for m in mesa],
                    escolhido=escolhido)


@pytest.fixture(autouse=True)
def _edicao_limpa() -> Any:
    a13._largar()
    yield
    a13._largar()


def _o_jogo(*, estilo: str | None = "point_and_click", **extra: Any) -> None:
    corpo: dict[str, Any] = {"name": JOGO, "match": {"type": "manual"}, "priority": 80, **extra}
    if estilo:
        corpo["estilo"] = estilo
        corpo["mode"] = {"kind": "desktop", "arranjo": "point_and_click"}
    loader.save_profile(Profile.model_validate(corpo))


def _o_solto_no_computador() -> None:
    loader.save_profile(Profile.model_validate({
        "name": SOLTO, "match": {"type": "manual"},
        "button_actions": {"cross": "BTN_LEFT", "r2": "KEY_J"},
        "mouse": {"enabled": True}}))
    escolha = {"global": {"mouse": {"point_and_click": f"perfil:{SOLTO}"}}}
    assert maquina.gravar_o_computador(escolha)


def _ponte() -> Any:
    ponte = MagicMock()
    ponte.resultado.return_value = {"status": "ok"}
    return ponte


def _md5(nome: str) -> str:
    return hashlib.md5(loader._profile_path(loader.load_profile(nome)).read_bytes()).hexdigest()


def _nomes() -> list[str]:
    return sorted(p.name for p in loader.load_all_profiles())


def _escolhe(ctx: Contexto, ponte: Any, edita: dict[str, str]) -> None:
    for botao, valor in edita.items():
        a13.mapa_botao(ctx, {"b": botao}, ponte)
        a13.mapa_escolher(ctx, {"v": valor}, ponte)


def _o_aparelho(nome: str) -> Any:
    """A tabela que o serviço monta no arranjo Point and click com o jogo `nome` ativo."""
    from hefesto_dualsense4unix.daemon.lifecycle import Daemon

    eu: Any = SimpleNamespace(_arranjo_lido_no_arme=None)
    eu._vista_do_point_and_click = lambda n: Daemon._vista_do_point_and_click(eu, n)
    return Daemon._tabelas_do_arranjo(eu, "point_and_click", o_que_vale(loader.load_profile(nome)))


def test_com_jogo_ativo_a_ancora_do_point_and_click_abre_no_jogo() -> None:
    _o_jogo()
    _o_solto_no_computador()
    ctx = _ctx()
    assert a13._chave_do_point_and_click(ctx) == a13.NAV
    mesa = a13.pacote(ctx)["mesa"]
    assert mesa["nome"] == JOGO
    assert JOGO in mesa["usar-em"] and "+ Jogo" not in mesa["usar-em"]
    assert mesa["mc-fixo"] == "sim"


def test_a_tela_mostra_a_tabela_que_o_aparelho_usa_no_jogo() -> None:
    _o_jogo()
    _o_solto_no_computador()
    mesa = a13.pacote(_ctx())["mesa"]
    assert mesa["atual-r2"] == f"{a13.ACAO}:KEY_J"
    assert mesa["atual-cross"] == f"{a13.ACAO}:BTN_LEFT"
    assert _o_aparelho(JOGO).button_actions["r2"] == "KEY_J"


def test_guardar_grava_no_jogo_sem_perfil_novo_e_sem_trocar_o_ativo() -> None:
    """Prova da D-0112-O-POINT-AND-CLICK-DO-JOGO-MORA-NO-JOGO."""
    _o_jogo()
    _o_solto_no_computador()
    antes, solto = _nomes(), _md5(SOLTO)
    ctx, ponte = _ctx(), _ponte()
    _escolhe(ctx, ponte, {"l2": f"{a13.ACAO}:KEY_SPACE"})
    a13.mapa_guardar(ctx, {}, ponte)
    assert _nomes() == antes, "nenhum perfil novo nasce"
    assert _md5(SOLTO) == solto, "o perfil que a escolha apontava fica como estava"
    jogo = loader.load_profile(JOGO)
    assert (jogo.button_actions or {}) == {
        "cross": "BTN_LEFT", "r2": "KEY_J", "l2": "KEY_SPACE"}
    assert jogo.mouse is not None and jogo.mouse.point_and_click == f"perfil:{JOGO}"
    assert jogo.estilo == "point_and_click" and jogo.priority == 80
    nomes_chamados = {c.args[0] for c in ponte.chamar.call_args_list if c.args}
    assert "profile.switch" not in nomes_chamados
    ponte.profile_switch.assert_not_called()
    ponte.profile_reaplicar.assert_called_once_with(JOGO)
    assert maquina.carregar_maquina().computador.global_.mouse.point_and_click == (
        f"perfil:{SOLTO}"), "a escolha do computador fica para os outros jogos"


def test_o_que_se_guardou_ja_vai_no_relatorio_do_aparelho() -> None:
    _o_jogo()
    _o_solto_no_computador()
    ctx, ponte = _ctx(), _ponte()
    _escolhe(ctx, ponte, {"l2": f"{a13.ACAO}:KEY_SPACE"})
    a13.mapa_guardar(ctx, {}, ponte)
    tabela = _o_aparelho(JOGO)
    assert tabela.name == JOGO
    do_mouse, do_teclado, _ = acoes.resolver(tabela.button_actions, tabela.key_bindings)
    assert do_teclado.get("l2") == ("KEY_SPACE",)
    assert do_teclado.get("r2") == ("KEY_J",)
    assert do_mouse.get("cross") == "BTN_LEFT"


def test_o_segundo_guardar_edita_o_mesmo_jogo() -> None:
    _o_jogo()
    _o_solto_no_computador()
    ctx, ponte = _ctx(), _ponte()
    _escolhe(ctx, ponte, {"l2": f"{a13.ACAO}:KEY_SPACE"})
    a13.mapa_guardar(ctx, {}, ponte)
    a13._largar()
    assert a13._chave_do_point_and_click(ctx) == a13.NAV
    a13.mapa_perfil(ctx, {"valor": a13.NAV}, ponte)
    _escolhe(ctx, ponte, {"r2": f"{a13.ACAO}:KEY_E"})
    a13.mapa_guardar(ctx, {}, ponte)
    acoes_do_jogo = loader.load_profile(JOGO).button_actions or {}
    assert acoes_do_jogo["r2"] == "KEY_E" and acoes_do_jogo["l2"] == "KEY_SPACE"
    assert SOLTO in _nomes() and len(_nomes()) == 2


def test_o_molde_com_jogo_ativo_grava_no_jogo() -> None:
    _o_jogo()
    _o_solto_no_computador()
    antes = _nomes()
    ctx, ponte = _ctx(), _ponte()
    a13.mapa_perfil(ctx, {"valor": f"{a13.MOLDE}point_and_click"}, ponte)
    mesa = a13.pacote(ctx)["mesa"]
    assert mesa["nome"] == JOGO and mesa["mc-fixo"] == "sim"
    _escolhe(ctx, ponte, {"l2": f"{a13.ACAO}:KEY_SPACE"})
    a13.mapa_guardar(ctx, {}, ponte)
    assert _nomes() == antes
    molde = loader.MOLDE_POR_CHAVE["point_and_click"]
    acoes_do_jogo = loader.load_profile(JOGO).button_actions or {}
    assert acoes_do_jogo["l2"] == "KEY_SPACE"
    for botao, token in molde.button_actions.items():
        if botao != "l2":
            assert acoes_do_jogo.get(botao) == token, botao
    assert _o_aparelho(JOGO).button_actions["l2"] == "KEY_SPACE"
    assert a13._estado()["chave"] == a13.NAV


@pytest.mark.parametrize("chave", [a13.NAV, f"{a13.MOLDE}point_and_click"], ids=["topo", "molde"])
def test_a_troca_vai_a_peca_do_controle_de_vale_para(chave: str) -> None:
    _o_jogo()
    _o_solto_no_computador()
    ctx, ponte = _ctx(escolhido="p2", dois=True), _ponte()
    a13.mapa_perfil(ctx, {"valor": chave}, ponte)
    _escolhe(ctx, ponte, {"cross": "troca:circle"})
    a13.mapa_guardar(ctx, {}, ponte)
    jogo = loader.load_profile(JOGO)
    assert jogo.remapeamento is None
    pecas = {mac: cfg.remapeamento for mac, cfg in (jogo.controllers or {}).items()}
    assert pecas == {"aabbcc000002": {"cross": "circle"}}


def test_o_jogo_que_nao_e_de_clicar_guarda_as_linhas_dele_sem_mexer_na_escolha() -> None:
    _o_jogo(estilo=None, button_actions={"cross": "KEY_ENTER"})
    _o_solto_no_computador()
    ctx, ponte = _ctx(), _ponte()
    a13.mapa_perfil(ctx, {"valor": a13.NAV}, ponte)
    _escolhe(ctx, ponte, {"l2": f"{a13.ACAO}:KEY_SPACE"})
    a13.mapa_guardar(ctx, {}, ponte)
    jogo = loader.load_profile(JOGO)
    assert (jogo.button_actions or {}) == {"cross": "KEY_ENTER", "l2": "KEY_SPACE"}
    assert jogo.mouse is None


def test_o_jogo_de_navegacao_mostra_e_guarda_as_linhas_dele() -> None:
    """O Visual novel é `desktop` no arranjo da Navegação: o aparelho usa as linhas do jogo."""
    loader.save_profile(Profile.model_validate({
        "name": JOGO, "match": {"type": "criteria", "window_class": ["steam_app_1"]},
        "priority": 80, "estilo": "visual_novel", "button_actions": {"cross": "KEY_ENTER"}}))
    _o_solto_no_computador()
    ctx, ponte = _ctx(), _ponte()
    mesa = a13.pacote(ctx)["mesa"]
    assert mesa["atual-cross"] == f"{a13.ACAO}:KEY_ENTER"
    assert mesa.get("atual-r2") != f"{a13.ACAO}:KEY_J"
    _escolhe(ctx, ponte, {"l2": f"{a13.ACAO}:KEY_SPACE"})
    a13.mapa_guardar(ctx, {}, ponte)
    jogo = loader.load_profile(JOGO)
    assert (jogo.button_actions or {}) == {"cross": "KEY_ENTER", "l2": "KEY_SPACE"}
    assert jogo.mouse is None


def test_o_jogo_desktop_sem_arranjo_segue_o_da_sessao() -> None:
    from hefesto_dualsense4unix.utils.session import save_arranjo_do_desktop

    _o_jogo(estilo=None, mode={"kind": "desktop"})
    _o_solto_no_computador()
    assert save_arranjo_do_desktop("point_and_click")
    assert a13.pacote(_ctx())["mesa"]["atual-r2"] == f"{a13.ACAO}:KEY_J"
    assert save_arranjo_do_desktop("navegacao")
    assert a13.pacote(_ctx())["mesa"].get("atual-r2") != f"{a13.ACAO}:KEY_J"
