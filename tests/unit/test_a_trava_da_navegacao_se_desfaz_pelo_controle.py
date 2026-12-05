"""A trava da navegação se desfaz pelo controle (A-TRAVA-DA-NAVEGACAO-SE-DESFAZ-PELO-CONTROLE-01).

``D-0512-A-TRAVA-SE-DESFAZ-PELO-GESTO-DO-PS``: o ato «Travar a navegação» nasce no
PS + Triângulo (ou, se a pessoa já o ocupa, no primeiro gesto novo livre) e inverte a ``ligada``
com a janela na frente, de qualquer controle, P1 a P4, em todo modo; a dica do cadeado diz o combo.
MORDIDAS (05/12/2026): sem o ramo da trava no ``_AtosDoGesto.fazer``, 1, 3, 4 e 6; sem o
``de_fabrica`` do ``gestos_ativos``, 1 e 8; com a saída cedo do ``_declarar``, 5; sem o
``combos_do_ato`` na dica, 7; sem o ``_ocupado`` no ``onde_nasce_a_trava``, 9; sem o filtro
da janela no ``_os_combos_da_maquina``, 10.
"""
from __future__ import annotations

import asyncio
import pathlib
import re
import sys
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core import acoes_do_gesto as ag
from hefesto_dualsense4unix.daemon.subsystems import hotkey
from hefesto_dualsense4unix.daemon.subsystems import navegacao_interna as dono
from hefesto_dualsense4unix.integrations.hotkey_daemon import HotkeyManager
from hefesto_dualsense4unix.utils import maquina as mq
from hefesto_dualsense4unix.utils import session

RAIZ = pathlib.Path(__file__).resolve().parents[2]
INTERFACE = RAIZ / "src/hefesto_dualsense4unix/interface"
sys.path.insert(0, str(INTERFACE))

P1_NO_CABO = "aa:bb:cc:00:00:01"
P2_NO_RADIO = "aa:bb:cc:00:00:02"
P3_NO_RADIO = "aa:bb:cc:00:00:03"
P4_NO_CABO = "aa:bb:cc:00:00:04"
QUATRO = (P1_NO_CABO, P2_NO_RADIO, P3_NO_RADIO, P4_NO_CABO)


class _Relogio:
    def __init__(self) -> None:
        self.agora = 100.0

    def __call__(self) -> float:
        return self.agora


def _daemon(relogio: _Relogio, *, gestos: dict[str, Any] | None = None,
            nativo: bool = False) -> Any:
    """O serviço com a Interna real travada e a janela na frente, no modo Xbox."""
    nav = dono.NavegacaoInterna(ligada=False, relogio=relogio)
    nav.declarar_foco(True)
    d = SimpleNamespace(
        config=SimpleNamespace(ps_button_action="steam", ps_button_command="",
                               gamepad_emulation="xbox"),
        _emulation_suppressed=False, store=None, controller=None,
        _keyboard_device=None, display_authority="daemon", _native_mode=nativo,
        _maquina=mq.MaquinaConfig.model_validate({"gestos": gestos or {}}),
        _hotkey_manager=None, _navegacao_interna=nav, chamados=[])
    d.set_emulation_suppressed = lambda *a: d.chamados.append(("suspender", a))
    return d


def _apertar(mgr: HotkeyManager, botoes: tuple[str, ...], *, de: str) -> None:
    async def _cena() -> None:
        mgr.observe(list(botoes), now=0.0, de=de)
        mgr.observe(list(botoes), now=0.2, de=de)
        mgr.observe([], now=0.3, de=de)
        atual = asyncio.current_task()
        pendentes = [t for t in asyncio.all_tasks() if t is not atual]
        if pendentes:
            await asyncio.gather(*pendentes)

    asyncio.run(_cena())


def _o_gerente(d: Any) -> HotkeyManager:
    hotkey.start_hotkey_manager(d)
    return d._hotkey_manager


def test_1_o_p3_pelo_radio_no_xbox_destrava_e_a_escolha_fica_guardada() -> None:
    """D-0512-A-TRAVA-SE-DESFAZ-PELO-GESTO-DO-PS: o PS + Triângulo de fábrica destrava e trava."""
    relogio = _Relogio()
    d = _daemon(relogio)
    mgr = _o_gerente(d)
    _apertar(mgr, ("ps", "triangle"), de=P3_NO_RADIO)
    assert d._navegacao_interna.ligada is True, "o PS + Triângulo do P3 não destravou"
    assert session.load_navegacao_interna()[0] is True, "a flag não guardou a destrava"
    assert "triangle" in mgr.combo_buttons_active(["ps", "triangle"], de=P3_NO_RADIO), (
        "o Triângulo do gesto chegou ao jogo")
    relogio.agora += 0.5
    d._navegacao_interna.declarar_foco(True)
    _apertar(mgr, ("ps", "triangle"), de=P3_NO_RADIO)
    assert d._navegacao_interna.ligada is False, "o mesmo gesto não travou de novo"


def test_2_travada_os_outros_toques_nao_se_contam() -> None:
    d = _daemon(_Relogio())
    nav = d._navegacao_interna
    nav.contar({P3_NO_RADIO: {"cross": 0, "dpad_down": 0}})
    nav.contar({P3_NO_RADIO: {"cross": 3, "dpad_down": 2, "triangle": 1}})
    assert not any(nav.toques()[P3_NO_RADIO].values()), nav.toques()
    assert nav.roubar(frozenset({"cross", "r1"})) == frozenset({"cross", "r1"})


def test_3_com_a_janela_atras_nada_destrava() -> None:
    relogio = _Relogio()
    d = _daemon(relogio)
    mgr = _o_gerente(d)
    relogio.agora += dono.PRAZO_DO_FOCO_S + 0.1
    _apertar(mgr, ("ps", "triangle"), de=P3_NO_RADIO)
    assert d._navegacao_interna.ligada is False, "destravou com a janela atrás"
    relogio.agora += 0.1
    d._navegacao_interna.declarar_foco(True)
    _apertar(mgr, ("ps", "triangle"), de=P3_NO_RADIO)
    assert d._navegacao_interna.ligada is True


@pytest.mark.parametrize("nativo", [False, True], ids=["pad", "nativo"])
@pytest.mark.parametrize("quem", QUATRO, ids=["p1-cabo", "p2-radio", "p3-radio", "p4-cabo"])
def test_4_qualquer_controle_destrava_em_todo_modo(quem: str, nativo: bool) -> None:
    d = _daemon(_Relogio(), nativo=nativo)
    _apertar(_o_gerente(d), ("ps", "triangle"), de=quem)
    assert d._navegacao_interna.ligada is True, (quem, nativo)


def test_5_a_janela_travada_ainda_diz_que_esta_na_frente() -> None:
    from hefesto_dualsense4unix.interface import hefesto_vivo as hv

    declarados: list[bool] = []
    leitor = hv.LeitorDoEstado(
        lambda: {}, declarar_foco=lambda ativa: declarados.append(ativa) or {"toques": {}})
    leitor.definir_ativa(True)
    leitor._declarar({"navegacao": {"interna_ligada": False, "tipo": "interna"}})
    assert declarados == [True], "travada, a janela parou de declarar o foco"
    leitor._declarar({})
    assert declarados == [True], "sem o bloco da navegação, nada vai ao daemon"


def test_6_o_ps_sozinho_com_a_trava_vai_ao_laco() -> None:
    d = _daemon(_Relogio(), gestos={"ps": {"faz": ag.TRAVAR_A_NAVEGACAO}})
    atos = hotkey._AtosDoGesto(d)
    escolha = ag.tabela(d._maquina)[ag.GESTO_DO_PS]
    atos.fazer_pelo_ps(escolha.faz, escolha, P2_NO_RADIO, None, None)
    assert d._navegacao_interna.ligada is True


def _dica_do_topo() -> str:
    topo = (INTERFACE / "topo.html").read_text(encoding="utf-8")
    achado = re.search(r'data-campo="navegacao-trava-dica"[^>]*data-dica="([^"]*)"', topo, re.S)
    assert achado, "o topo perdeu a dica do cadeado com endereço"
    return achado.group(1)


def test_7_a_dica_do_cadeado_diz_o_combo_pela_tabela() -> None:
    """D-0512-A-TRAVA-SE-DESFAZ-PELO-GESTO-DO-PS: o combo da dica sai da tabela dos gestos."""
    import pacotes
    from pacotes import a06_navegacao as a06

    assert _dica_do_topo() == a06.dica_da_trava(None), "o desenho e a tabela divergem"
    assert "PS + Triângulo trava e destrava" in a06.dica_da_trava(None)
    sem = mq.MaquinaConfig.model_validate(
        {"gestos": {"ps_triangle": {"faz": ag.TRAVAR_A_NAVEGACAO, "removido": True}}})
    assert a06.dica_da_trava(sem) == a06.DICA_DA_TRAVA
    outro = mq.MaquinaConfig.model_validate({"gestos": {
        "ps_triangle": {"faz": ag.NADA}, "ps_square": {"faz": ag.TRAVAR_A_NAVEGACAO}}})
    assert a06.dica_da_trava(outro).endswith("PS + Quadrado trava e destrava")
    pacotes._carregar_tudo()
    ctx = pacotes.Contexto(state={}, mesa=[], conectados=[], estados={})
    assert pacotes.topo(ctx)["navegacao-trava-dica"].startswith(a06.DICA_DA_TRAVA)


def test_8_a_lista_dos_gestos_oferece_o_ato_e_o_triangulo_nasce_ocupado() -> None:
    assert ag.rotulo(ag.TRAVAR_A_NAVEGACAO) == "Travar a navegação"
    assert ag.PADRAO["ps_triangle"] == ag.TRAVAR_A_NAVEGACAO
    assert "ps_triangle" in ag.gestos_ativos(None)
    assert not ag.botao_livre(None, "triangle")
    pagina = (RAIZ / "mockup/06-navegacao.html").read_text(encoding="utf-8")
    assert 'data-vale="sim" data-campo="vale-ps_triangle"' in pagina
    assert re.search(r'data-b="triangle" data-livre="nao"', pagina)


def test_9_o_ps_triangulo_da_pessoa_vence_e_a_trava_nasce_no_primeiro_livre() -> None:
    """D-0512-A-TRAVA-SE-DESFAZ-PELO-GESTO-DO-PS: o gesto que a pessoa já gravou fica valendo."""
    import structlog

    gestos = {"ps_triangle": {"faz": ag.ABRIR_A_STEAM}, "ps_cross": {"faz": ag.PARAR_O_SERVICO}}
    d = _daemon(_Relogio(), gestos=gestos)
    tabela = ag.tabela(d._maquina)
    assert tabela["ps_triangle"].faz == ag.ABRIR_A_STEAM, "o gesto gravado perdeu para a trava"
    assert ag.onde_nasce_a_trava(d._maquina) == "ps_circle"
    assert tabela["ps_circle"].faz == ag.TRAVAR_A_NAVEGACAO
    assert not ag.botao_livre(d._maquina, "circle")
    assert ag.combos_do_ato(d._maquina, ag.TRAVAR_A_NAVEGACAO) == [("ps", "circle")]
    with structlog.testing.capture_logs() as logs:
        mgr = _o_gerente(d)
        _apertar(mgr, ("ps", "circle"), de=P2_NO_RADIO)
    assert d._navegacao_interna.ligada is True, "o PS + Círculo não destravou"
    assert any(e.get("event") == "trava_da_navegacao_noutro_gesto" and e.get("gesto") == "ps_circle"
               for e in logs), logs
    mq.MaquinaConfig.model_validate({"gestos": {**gestos, "ps_circle": {
        "faz": ag.TRAVAR_A_NAVEGACAO, "removido": True}}})
    sem = {**gestos, "ps_circle": {"faz": ag.NADA}}
    assert ag.onde_nasce_a_trava({"gestos": sem}) == "ps_circle", "a trava pulou de novo"
    assert ag.combos_do_ato({"gestos": sem}, ag.TRAVAR_A_NAVEGACAO) == []


@pytest.mark.parametrize("quem", QUATRO, ids=["p1-cabo", "p2-radio", "p3-radio", "p4-cabo"])
def test_10_com_a_janela_atras_o_ps_e_o_triangulo_seguem_para_o_jogo(quem: str) -> None:
    """D-0512-A-TRAVA-SE-DESFAZ-PELO-GESTO-DO-PS: com a janela atrás a trava não age e nada cala."""
    relogio = _Relogio()
    d = _daemon(relogio)
    mgr = _o_gerente(d)
    relogio.agora += dono.PRAZO_DO_FOCO_S + 0.1
    mgr.observe(["ps", "triangle"], now=0.0, de=quem)
    mgr.observe(["ps", "triangle"], now=0.2, de=quem)
    assert "triangle" not in mgr.combo_buttons_active(["ps", "triangle"], de=quem), (
        "com a janela atrás, o jogo perdeu o Triângulo sob o PS")
    relogio.agora += 0.1
    d._navegacao_interna.declarar_foco(True)
    assert "triangle" in mgr.combo_buttons_active(["ps", "triangle"], de=quem), (
        "com a janela na frente, o Triângulo do gesto chegou ao jogo")

