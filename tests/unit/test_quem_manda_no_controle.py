"""D-0112-QUEM-MANDA-NO-CONTROLE: a ordem de quem manda no controle, de cima para baixo.

O Freestyle ligado sobrepõe tudo; o modo escolhido na aba Jogar vence o do perfil do jogo até
quem usa escolher outro; o perfil do jogo vence o padrão do computador; sem perfil ativo vale o
computador, e é nele que o Salvar grava.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon import launch_env as le
from hefesto_dualsense4unix.profiles import o_padrao_do_computador as opc
from hefesto_dualsense4unix.profiles.loader import load_profile, save_profile
from hefesto_dualsense4unix.profiles.schema import Profile
from hefesto_dualsense4unix.utils import maquina as m

APPID = 9931994
XBOX = {"kind": "gamepad", "gamepad_flavor": "xbox", "caminho": "xbox"}
DUALSENSE = {"kind": "gamepad", "gamepad_flavor": "dualsense", "caminho": "dualsense"}


def _jogo(nome: str = "Jogo X", mode: dict[str, Any] | None = None) -> Profile:
    cru: dict[str, Any] = {"name": nome, "priority": 97, "match": {
        "type": "criteria", "window_class": [f"steam_app_{APPID}"]}}
    if mode is not None:
        cru["mode"] = mode
    return Profile.model_validate(cru)


def _computador_com_o_modo(modo: dict[str, Any]) -> Any:
    assert m.gravar_o_computador({"global": {"mode": modo}})
    return opc.o_computador()


def test_o_modo_escolhido_vence_o_do_jogo_e_o_freestyle_vence_os_dois() -> None:
    """D-0112-QUEM-MANDA-NO-CONTROLE: Freestyle > modo da aba Jogar > modo do jogo.

    MORDIDA: tire o `o_modo_que_vale` do `perfil_que_vale` e o jogo volta a desfazer a escolha.
    """
    computador = _computador_com_o_modo(XBOX)
    vale = opc.perfil_que_vale(_jogo(mode=DUALSENSE), computador)
    assert vale.mode is not None and vale.mode.gamepad_flavor == "xbox"
    assert opc.perfil_que_vale(_jogo(mode=None), computador).mode.kind == "gamepad"
    freestyle = Profile.model_validate({"name": "Freestyle", "match": {"type": "any"},
                                        "mode": DUALSENSE})
    assert opc.perfil_que_vale(freestyle, computador).mode.gamepad_flavor == "dualsense"
    sem_escolha = m.ComputadorDeclarado()
    assert opc.perfil_que_vale(_jogo(mode=DUALSENSE), sem_escolha).mode.gamepad_flavor == (
        "dualsense")


def test_o_escritor_do_modo_grava_no_computador_e_com_o_freestyle_so_nele() -> None:
    """D-0112-QUEM-MANDA-NO-CONTROLE: o escritor único do modo leva a escolha ao computador.

    MORDIDA: tire a chamada de `gravar_o_modo_escolhido_no_computador` do escritor do daemon e
    o computador fica sem a escolha.
    """
    from hefesto_dualsense4unix.daemon.lifecycle import _gravar_o_modo_sob_a_trava

    save_profile(_jogo(mode=DUALSENSE))
    _gravar_o_modo_sob_a_trava("Jogo X", kind="gamepad", caminho="xbox", mascara="xbox",
                               porta="ipc")
    assert opc.o_computador().global_.mode.gamepad_flavor == "xbox"
    vista = opc.o_que_vale(load_profile("Jogo X"))
    assert vista.mode.gamepad_flavor == "xbox"

    save_profile(Profile.model_validate({"name": "Freestyle", "match": {"type": "any"}}))
    _gravar_o_modo_sob_a_trava("Freestyle", kind="native", porta="ipc")
    assert opc.o_computador().global_.mode.gamepad_flavor == "xbox", (
        "com o Freestyle ligado o modo fica só nele")
    assert load_profile("Freestyle").mode.kind == "native"


class _DaemonFalso:
    def __init__(self) -> None:
        self.aplicados: list[Any] = []
        self.config = SimpleNamespace(gamepad_emulation_enabled=True, gamepad_flavor="xbox")
        self._gamepad_device = SimpleNamespace(backend="uinput")
        self._coop_manager = None
        self.controller = SimpleNamespace()

    def is_native_mode(self) -> bool:
        return False

    def apply_profile_mode(self, mode: Any, *, profile: Any = None,
                           origin: str = "autoswitch") -> str:
        self.aplicados.append(mode)
        return "aplicado"

    def apply_profile_suppression(self, desired: bool, *, profile: Any = None,
                                  origin: str = "autoswitch") -> str:
        return "aplicado"


@pytest.mark.parametrize("escolhido,esperado", [(XBOX, "xbox"), (None, "dualsense")])
def test_o_jogo_nao_desfaz_ao_abrir_o_modo_escolhido(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, escolhido: Any, esperado: str
) -> None:
    """D-0112-QUEM-MANDA-NO-CONTROLE: o arme do lançamento aplica o modo escolhido, não o do jogo.

    MORDIDA: devolva ao `_armar_o_jogo` o `leitura.perfil` cru e o Xbox vira DualSense ao abrir.
    """
    from hefesto_dualsense4unix.profiles import manager

    if escolhido is not None:
        _computador_com_o_modo(escolhido)
    (tmp_path / "last_run").write_text(f"appid={APPID}\nepoch=1000\npid=1\n", encoding="utf-8")
    monkeypatch.setattr(le, "launch_env_dir", lambda ensure=False: tmp_path)
    perfil = _jogo(mode=DUALSENSE)
    monkeypatch.setattr(le, "_steam_profiles", lambda daemon: [(APPID, perfil)])
    monkeypatch.setattr(le, "steam_input_appids", lambda: set())
    monkeypatch.setattr(manager, "gerente_do_daemon",
                        lambda daemon, **kw: SimpleNamespace(activate=lambda *a, **k: None))
    daemon = _DaemonFalso()
    resultado = le.arm_launch_profile(daemon, base_dir=tmp_path, now=1001.0)
    assert resultado is not None and resultado["armado"] is True
    assert [getattr(modo, "gamepad_flavor", None) for modo in daemon.aplicados] == [esperado]


def _foto_do_lancamento(computador: Any, freestyle: bool = False) -> Any:
    vivo = le.ModoAntecipado(False, True, "dualsense", ("uhid",), "vivo", 1)
    return le._FotoDoLancamento(
        ordem=0, native=False, enabled=True, flavor="dualsense", backends=("uhid",), fisicos=1,
        modo_vivo=vivo, em_cena=frozenset(), identidade=None, permite_uhid=True,
        vpads_previstos=1, leitor=le._OQueOFioLe(freestyle), publicar=lambda _d: None,
        carimbar=lambda: None, foto_ms=0.0, computador=computador)


@pytest.mark.parametrize("jogadores", [1, 2, 4])
def test_o_ambiente_do_jogo_sai_do_modo_escolhido_e_o_do_freestyle_vence(jogadores: int) -> None:
    """D-0112-QUEM-MANDA-NO-CONTROLE: o ambiente do lançamento (o `steam_app_<id>.env` e o do
    `daemon.status {appid}`) sai do modo que o arme aplica, não do `mode` cru do jogo.

    MORDIDA: devolva ao `_o_modo_do_jogo` o perfil do jogo cru e o ambiente diz DualSense ao
    jogo enquanto o arme veste o Xbox.
    """
    computador = _computador_com_o_modo(XBOX)
    jogo = _jogo(mode=DUALSENSE)
    foto = _foto_do_lancamento(computador)
    foto = replace(foto, fisicos=jogadores, vpads_previstos=jogadores)
    modo = le._o_modo_do_jogo(foto, APPID, jogo, None)
    assert modo is not None and modo.mascara == "xbox"
    freestyle = Profile.model_validate({"name": "Freestyle", "match": {"type": "any"},
                                        "mode": DUALSENSE})
    assert le._o_modo_do_jogo(foto, APPID, jogo, freestyle).mascara == "dualsense"
    sem_escolha = replace(foto, computador=m.ComputadorDeclarado())
    assert le._o_modo_do_jogo(sem_escolha, APPID, jogo, None).mascara == "dualsense"


SOLTO = {"cross": "BTN_LEFT", "circle": "BTN_RIGHT", "triangle": "KEY_ESC",
         "l3_direcao": "__CURSOR__", "r3_direcao": "__ROLAGEM__", "r2": "BTN_LEFT",
         "l2": "BTN_RIGHT"}


def _solto_apontado_pelo_computador() -> Path:
    caminho = Path(save_profile(Profile.model_validate({
        "name": "Point and click 2", "match": {"type": "manual"}, "priority": 10,
        "button_actions": SOLTO, "mouse": {"enabled": True, "speed": 8, "scroll_speed": 1}})))
    assert m.gravar_o_computador({"global": {
        "button_actions": {"l2": "BTN_RIGHT", "r2": "BTN_LEFT"},
        "mouse": {"point_and_click": "perfil:Point and click 2", "speed": 12}}})
    return caminho


def test_o_solto_que_o_computador_aponta_vira_o_arranjo_do_computador() -> None:
    """D-0112-QUEM-MANDA-NO-CONTROLE: o ponteiro do computador para um solto vira o próprio arranjo.

    O solto sai (com a cópia no histórico e a do `maquina.json`), o computador guarda os botões
    dele num arranjo próprio e passa a apontá-lo; a tabela da Navegação do computador fica.
    MORDIDA: tire a chamada da `migrar_uma_vez` e o solto fica, com o computador apontando-o.
    """
    from hefesto_dualsense4unix.profiles.schema import ESCOLHA_DO_COMPUTADOR

    caminho = _solto_apontado_pelo_computador()
    opc.migrar_uma_vez()
    computador = opc.o_computador()
    assert not caminho.exists(), "o solto ficou no disco"
    assert computador.global_.mouse.point_and_click == ESCOLHA_DO_COMPUTADOR
    assert computador.global_.mouse.speed == 12
    assert computador.global_.arranjo_do_point_and_click.button_actions == SOLTO
    assert computador.global_.button_actions == {"l2": "BTN_RIGHT", "r2": "BTN_LEFT"}
    maquina = m.caminho_da_maquina()
    assert maquina.with_name(maquina.name + ".antes-do-point-and-click-solto").is_file()
    assert opc.o_arranjo_do_point_and_click().button_actions == SOLTO
    assert opc.o_point_and_click_solto_vai_ao_computador() is None, "a migração é uma vez só"


def test_o_solto_que_um_perfil_tambem_aponta_fica() -> None:
    """D-0112-QUEM-MANDA-NO-CONTROLE: o solto que um jogo também aponta não sai pelo computador."""
    caminho = _solto_apontado_pelo_computador()
    save_profile(Profile.model_validate({
        "name": "Jogo de clicar", "match": {"type": "manual"},
        "mouse": {"enabled": True, "point_and_click": "perfil:Point and click 2"}}))
    assert opc.o_point_and_click_solto_vai_ao_computador() is None
    assert caminho.exists()
    assert opc.o_computador().global_.mouse.point_and_click == "perfil:Point and click 2"


def test_o_arranjo_do_computador_e_o_que_o_aparelho_e_as_telas_leem() -> None:
    """D-0112-QUEM-MANDA-NO-CONTROLE: o serviço, a 13 e a 06 leem o arranjo do computador.

    MORDIDA: tire o ramo `computador` do `_tabelas_do_arranjo` e o serviço aplica o molde.
    """
    import sys

    from hefesto_dualsense4unix.daemon.lifecycle import Daemon
    from hefesto_dualsense4unix.profiles.schema import ESCOLHA_DO_COMPUTADOR

    _solto_apontado_pelo_computador()
    opc.o_point_and_click_solto_vai_ao_computador()
    tabelas = Daemon._tabelas_do_arranjo(
        SimpleNamespace(_arranjo_lido_no_arme=None), "point_and_click", None)
    assert tabelas is not None and tabelas.button_actions == SOLTO

    interface = Path(opc.__file__).resolve().parents[1] / "interface"
    if str(interface) not in sys.path:
        sys.path.insert(0, str(interface))
    from pacotes import Contexto, a06_navegacao, a13_mapa_do_controle

    assert a13_mapa_do_controle._tabela_da_escolha(ESCOLHA_DO_COMPUTADOR)["button_actions"] == (
        SOLTO)
    ctx = Contexto(state={"active_profile": ""}, mesa=[], conectados=[], estados={})
    opcoes = a06_navegacao._opcoes_dos_meus_perfis(ctx, ESCOLHA_DO_COMPUTADOR)
    assert f'value="{ESCOLHA_DO_COMPUTADOR}"' in opcoes
    assert a06_navegacao.ROTULO_DO_ARRANJO_DO_COMPUTADOR in opcoes


def _a13() -> Any:
    import sys

    interface = Path(opc.__file__).resolve().parents[1] / "interface"
    if str(interface) not in sys.path:
        sys.path.insert(0, str(interface))
    from pacotes import a13_mapa_do_controle

    a13_mapa_do_controle._largar()
    return a13_mapa_do_controle


def _sem_perfil() -> Any:
    from unittest.mock import MagicMock

    from pacotes import Contexto

    mesa = [{"pref": "p1", "uniq": "aa:bb:cc:00:00:01", "nome": "Cosmic Red", "via": "USB",
             "jogador": 1, "cor": "cosmic-red"}]
    ctx = Contexto(state={"active_profile": ""}, mesa=mesa,
                   conectados=[{"uniq": "aa:bb:cc:00:00:01", "inputs": {"buttons": []}}])
    ponte = MagicMock()
    ponte.resultado.return_value = {"status": "ok"}
    return ctx, ponte


def test_sem_perfil_o_mapa_mostra_e_guarda_o_padrao_do_computador() -> None:
    """D-0112-QUEM-MANDA-NO-CONTROLE: sem perfil ativo, o topo do mapa é o padrão do computador.

    A linha mostra o que o computador faz (e não o de fábrica), e o Guardar grava no computador,
    sem recado e sem perfil novo. MORDIDAS: devolva ao `_cru_da_chave` o `perfil.ativo` cru e a
    linha volta ao de fábrica; devolva a recusa do topo sem perfil e o Guardar levanta.
    """
    from hefesto_dualsense4unix.profiles import loader

    a13 = _a13()
    assert m.gravar_o_computador({"global": {"button_actions": {"square": "KEY_F5"}}})
    ctx, ponte = _sem_perfil()
    assert a13._base(ctx, a13.NAV)["square"] == (a13.ACAO, "KEY_F5")
    perfis = sorted(p.name for p in loader.load_all_profiles())

    a13.mapa_botao(ctx, {"b": "square"}, ponte)
    a13.mapa_escolher(ctx, {"v": f"{a13.ACAO}:KEY_F6"}, ponte)
    resposta = a13.mapa_guardar(ctx, {}, ponte)

    assert not resposta.get("recado")
    assert opc.o_computador().global_.button_actions["square"] == "KEY_F6"
    assert sorted(p.name for p in loader.load_all_profiles()) == perfis
    a13._largar()
