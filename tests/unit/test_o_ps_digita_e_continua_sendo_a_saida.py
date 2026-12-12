from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core import acoes_de_botao as acoes
from hefesto_dualsense4unix.daemon.subsystems import hotkey
from hefesto_dualsense4unix.integrations import steam_launcher
from hefesto_dualsense4unix.integrations.hotkey_daemon import (
    DEFAULT_COMBO_NEXT,
    HotkeyConfig,
    HotkeyManager,
)
from hefesto_dualsense4unix.integrations.uinput_keyboard import UinputKeyboardDevice
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.profiles.schema import Profile


class _UinputDeMentira:
    def __getattr__(self, nome: str) -> Any:
        if not nome.startswith("KEY_"):
            raise AttributeError(nome)
        return ("evento", nome)


class _DeviceDeMentira:
    def __init__(self) -> None:
        self.emitidos: list[tuple[str, int]] = []
        self.syns = 0

    def emit(self, ev: Any, valor: int, syn: bool = True) -> None:
        self.emitidos.append((ev[1], valor))

    def syn(self) -> None:
        self.syns += 1


def _teclado() -> tuple[UinputKeyboardDevice, _DeviceDeMentira]:
    dev = _DeviceDeMentira()
    teclado = UinputKeyboardDevice()
    teclado._device = dev
    teclado._uinput_mod = _UinputDeMentira()
    return teclado, dev


def _daemon(
    *,
    acao_da_maquina: str = "steam",
    comando: Any = None,
    suprimido: bool = False,
    nativo: bool = False,
    teclado: Any = None,
    escolha_do_perfil: str | None = None,
) -> Any:
    d = SimpleNamespace(
        config=SimpleNamespace(
            ps_button_action=acao_da_maquina, ps_button_command=comando or []
        ),
        _emulation_suppressed=suprimido,
        store=SimpleNamespace(native_mode_active=nativo),
        _keyboard_device=teclado,
    )
    hotkey.definir_acao_do_ps(d, escolha_do_perfil)
    return d


@pytest.fixture
def steam(monkeypatch) -> list[str]:
    abriu: list[str] = []
    monkeypatch.setattr(
        steam_launcher, "open_or_focus_steam", lambda: abriu.append("steam") or True
    )
    return abriu


def _perfil(**campos: Any) -> Profile:
    return Profile(name="regua", match={"type": "manual"}, **campos)


class _Gerente(ProfileManager):
    ...


def _gerente(**campos: Any) -> ProfileManager:
    return _Gerente(controller=None, **campos)  # type: ignore[arg-type]


def test_o_ps_entrou_na_lista_do_produto_no_lugar_do_aparelho():
    assert acoes.BOTAO_PS in acoes.BOTOES, (
        "o `ps` saiu da lista do produto: a decisão da 06-Q3 é que ele "
        "ganha a mesma lista das outras 21 linhas.")
    assert len(acoes.BOTOES) == 22, (
        f"a lista tem {len(acoes.BOTOES)} linhas e devia ter 22 — as 21 de "
        f"sempre mais o PS.")
    posicao = acoes.BOTOES.index(acoes.BOTAO_PS)
    assert acoes.BOTOES[posicao - 1] == "create"
    assert acoes.BOTOES[posicao + 1] == "touchpad_left_press"


def test_o_perfil_aceita_o_ps_sem_ninguem_editar_o_validador():
    perfil = _perfil(button_actions={"ps": "KEY_F11"})
    assert perfil.button_actions == {"ps": "KEY_F11"}

    with pytest.raises(ValueError, match="não é uma ação conhecida"):
        _perfil(button_actions={"ps": "__NAO_EXISTE__"})
    with pytest.raises(ValueError, match="não é um dos botões da tela"):
        _perfil(button_actions={"botao_que_nao_existe": "KEY_F11"})


def test_o_de_fabrica_da_linha_do_ps_e_nenhuma_tecla():
    assert acoes.padrao()["ps"] == acoes.TOKEN_SEM_TECLA, (
        f"o de fábrica da linha do PS saiu {acoes.rotulo(acoes.padrao()['ps'])!r}")
    assert acoes.rotulo(acoes.padrao()["ps"]) == "— Sem tecla —"


def test_o_ps_nao_cai_na_terceira_sacola():
    for escolhas in (None, {"ps": acoes.TOKEN_STEAM}, {"ps": "KEY_F11"}):
        do_mouse, do_teclado, sem_dono = acoes.resolver(escolhas)
        assert "ps" not in sem_dono, (
            f"com {escolhas!r} o PS foi listado como sem dono — ele TEM dono, "
            f"e o dono é o callback do `ps_solo`.")
        assert "ps" not in do_mouse
        assert "ps" not in do_teclado, (
            "o PS entrou na sacola do teclado: o device de teclado emitiria a "
            "tecla no `dispatch()` também, e o toque digitaria duas vezes no "
            "dia em que o latch do combo deixar o PS passar.")


def test_as_outras_vinte_e_uma_linhas_continuam_como_eram():
    _m, _t, sem_dono = acoes.resolver({"cross": acoes.TOKEN_WASD})
    assert "cross" in sem_dono, (
        "a ação de analógico escolhida para o X deixou de ir para a terceira sacola: "
        "a saída do PS vazou para os outros vinte e um.")
    _m, _t, sem_dono = acoes.resolver({"cross": acoes.TOKEN_PROGRAMA})
    assert "cross" not in sem_dono
    assert "cross" in acoes.botoes_calados({"cross": acoes.TOKEN_PROGRAMA})
    _m, teclado, sem_dono = acoes.resolver({"l2": "KEY_ESC"})
    assert "l2" not in sem_dono
    assert teclado.get("l2") == ("KEY_ESC",)


def test_a_porta_do_ps_distingue_o_calado_do_nada():
    assert acoes.acao_do_ps(None) is None
    assert acoes.acao_do_ps({}) is None
    assert acoes.acao_do_ps({"cross": "KEY_ESC"}) is None
    assert acoes.acao_do_ps({"ps": acoes.TOKEN_NADA}) == acoes.TOKEN_NADA
    assert acoes.acao_do_ps({"ps": "KEY_F11"}) == "KEY_F11"


def test_o_perfil_empurra_a_escolha_do_ps():
    recebidos: list[str | None] = []
    gerente = _gerente(ps_action_sink=recebidos.append)
    gerente.apply_button_actions(_perfil(button_actions={"ps": "KEY_F11"}))
    assert recebidos == ["KEY_F11"], (
        f"o perfil guardava `KEY_F11` no PS e o canal recebeu {recebidos!r} — "
        f"a escolha ficou no disco e não chegou a quem a atende.")


def test_o_perfil_sem_opiniao_apaga_a_escolha_de_ontem():
    recebidos: list[str | None] = []
    gerente = _gerente(ps_action_sink=recebidos.append)
    gerente.apply_button_actions(_perfil(button_actions={"ps": "KEY_F11"}))
    gerente.apply_button_actions(_perfil())
    assert recebidos == ["KEY_F11", None], (
        f"o canal recebeu {recebidos!r}: o perfil sem opinião não devolveu o "
        f"PS ao degrau da máquina.")


def test_o_empurrao_do_ps_nao_espera_device_de_mouse():
    recebidos: list[str | None] = []
    relatorio: dict[str, str] = {}
    gerente = _gerente(ps_action_sink=recebidos.append, mouse_device_provider=lambda: None)
    gerente.apply_button_actions(
        _perfil(button_actions={"ps": "KEY_F11"}), relatorio=relatorio)
    assert relatorio["button_actions"] == "ignorado_sem_device"
    assert recebidos == ["KEY_F11"], (
        "o mouse virtual estava de pé? Não — e mesmo assim o PS tinha de "
        "receber a escolha, porque quem o atende é o `ps_solo`.")


def test_o_canal_quebrado_nao_derruba_a_ativacao():
    def _explode(_token: str | None) -> None:
        raise RuntimeError("o canal caiu")

    gerente = _gerente(ps_action_sink=_explode)
    gerente.apply_button_actions(_perfil(button_actions={"ps": "KEY_F11"}))


def test_o_canal_do_ps_chega_pela_fabrica_do_gerente():
    from hefesto_dualsense4unix.profiles.manager import gerente_do_daemon

    daemon = _daemon()
    gerente = gerente_do_daemon(
        daemon, controller=SimpleNamespace(), store=SimpleNamespace())
    assert gerente.ps_action_sink is not None
    gerente.ps_action_sink("KEY_F11")
    assert hotkey.acao_do_ps_do_perfil(daemon) == "KEY_F11", (
        "a fábrica entregou um canal que não chega ao subsistema de hotkey.")


def test_o_ps_digita_de_verdade_pelo_teclado_virtual(steam):
    teclado, dev = _teclado()
    daemon = _daemon(teclado=teclado, escolha_do_perfil="KEY_F11")
    gesto = hotkey.build_ps_solo_callback(daemon)
    gesto()
    assert gesto.esperar(5.0)
    assert dev.emitidos == [("KEY_F11", 1), ("KEY_F11", 0)], (
        f"o device recebeu {dev.emitidos!r} — o toque no PS tinha de emitir "
        f"F11 e soltá-lo.")
    assert steam == ["steam"], "e sem parar de abrir a Steam, como o produto decide."


def test_o_ps_digita_combo(steam):
    teclado, dev = _teclado()
    daemon = _daemon(teclado=teclado, escolha_do_perfil="KEY_LEFTALT+KEY_TAB")
    gesto = hotkey.build_ps_solo_callback(daemon)
    gesto()
    assert gesto.esperar(5.0)
    assert dev.emitidos == [
        ("KEY_LEFTALT", 1), ("KEY_TAB", 1), ("KEY_TAB", 0), ("KEY_LEFTALT", 0)]


def test_o_perfil_vence_a_maquina_calada(steam):
    teclado, dev = _teclado()
    daemon = _daemon(
        acao_da_maquina="none", teclado=teclado, escolha_do_perfil="KEY_F11")
    gesto = hotkey.build_ps_solo_callback(daemon)
    gesto()
    assert gesto.esperar(5.0)
    assert dev.emitidos == [("KEY_F11", 1), ("KEY_F11", 0)], (
        "a máquina calada calou o perfil: a escolha de quem usa na linha do PS não "
        "chegou ao teclado.")
    assert steam == [], "e a máquina em `none` continua sem abrir a Steam."


def test_a_maquina_calada_continua_calando_o_ps_sem_perfil(steam):
    teclado, dev = _teclado()
    daemon = _daemon(acao_da_maquina="none", teclado=teclado)
    gesto = hotkey.build_ps_solo_callback(daemon)
    gesto()
    assert gesto.esperar(5.0)
    assert dev.emitidos == []
    assert steam == []


def test_o_nada_antigo_do_perfil_nao_cala_o_sexto(steam):
    teclado, dev = _teclado()
    daemon = _daemon(teclado=teclado, escolha_do_perfil=acoes.TOKEN_NADA)
    gesto = hotkey.build_ps_solo_callback(daemon)
    gesto()
    assert gesto.esperar(5.0)
    assert dev.emitidos == []
    assert steam == ["steam"]


def test_o_steam_antigo_do_perfil_nao_vence_o_sexto(steam):
    daemon = _daemon(acao_da_maquina="none", escolha_do_perfil=acoes.TOKEN_STEAM)
    gesto = hotkey.build_ps_solo_callback(daemon)
    gesto()
    assert gesto.esperar(5.0)
    assert steam == []


def test_a_escolha_sem_atendente_nao_digita_e_nao_cala_a_maquina(steam):
    teclado, dev = _teclado()
    daemon = _daemon(teclado=teclado, escolha_do_perfil=acoes.TOKEN_PROGRAMA)
    gesto = hotkey.build_ps_solo_callback(daemon)
    gesto()
    assert gesto.esperar(5.0)
    assert dev.emitidos == [], "`__PROGRAMA__` não é tecla e não pode ir ao device."
    assert steam == ["steam"], "e o degrau da máquina continua de pé."


def test_o_modo_jogo_pula_as_duas_metades(steam):
    teclado, dev = _teclado()
    daemon = _daemon(teclado=teclado, escolha_do_perfil="KEY_F11", suprimido=True)
    gesto = hotkey.build_ps_solo_callback(daemon)
    gesto()
    assert gesto.esperar(5.0)
    assert dev.emitidos == []
    assert steam == []


def test_o_modo_nativo_pula_as_duas_metades(steam):
    teclado, dev = _teclado()
    daemon = _daemon(teclado=teclado, escolha_do_perfil="KEY_F11", nativo=True)
    gesto = hotkey.build_ps_solo_callback(daemon)
    gesto()
    assert gesto.esperar(5.0)
    assert dev.emitidos == []
    assert steam == []


def test_o_combo_continua_ganhando_do_solo(steam):
    teclado, dev = _teclado()
    daemon = _daemon(teclado=teclado, escolha_do_perfil="KEY_F11")
    trocou: list[str] = []
    gesto = hotkey.build_ps_solo_callback(daemon)
    mgr = HotkeyManager(
        on_next=lambda: trocou.append("next"),
        on_ps_solo=gesto,
        config=HotkeyConfig(buffer_ms=0),
    )
    mgr.observe(list(DEFAULT_COMBO_NEXT), now=0.0)
    mgr.observe([], now=0.20)
    assert gesto.esperar(5.0)
    assert trocou == ["next"], "o combo PS+↑ tinha de trocar de perfil."
    assert dev.emitidos == [], (
        "o PS+↑ DIGITOU: o combo passou a digitar a tecla do PS além de trocar "
        "de perfil.")
    assert steam == []


def test_segurar_para_religar_continua_nao_digitando(steam):
    teclado, dev = _teclado()
    daemon = _daemon(teclado=teclado, escolha_do_perfil="KEY_F11")
    gesto = hotkey.build_ps_solo_callback(daemon)
    mgr = HotkeyManager(
        on_ps_solo=gesto,
        config=HotkeyConfig(buffer_ms=0, ps_toque_curto_teto_ms=1000),
    )
    mgr.observe(["ps"], now=0.0)
    mgr.observe([], now=5.0382)
    assert gesto.esperar(5.0)
    assert dev.emitidos == []
    assert steam == []


def test_sem_teclado_virtual_o_ps_nao_digita_e_a_steam_continua(steam):
    daemon = _daemon(teclado=None, escolha_do_perfil="KEY_F11")
    gesto = hotkey.build_ps_solo_callback(daemon)
    gesto()
    assert gesto.esperar(5.0)
    assert steam == ["steam"]


def test_o_teclado_parado_nao_conta_como_digitado(steam):
    teclado, dev = _teclado()
    teclado._device = None
    teclado._uinput_mod = None
    daemon = _daemon(teclado=teclado, escolha_do_perfil="KEY_F11")
    assert hotkey._digitar_o_ps(daemon, "KEY_F11") is False
    assert dev.emitidos == []


def test_a_tecla_sai_antes_da_steam(steam, monkeypatch):
    teclado, _dev = _teclado()
    ordem = steam

    def _anota_press(botao: str) -> None:
        ordem.append("tecla")

    monkeypatch.setattr(
        UinputKeyboardDevice, "_emit_sequence_press", lambda _self, b: _anota_press(b))
    monkeypatch.setattr(
        UinputKeyboardDevice, "_emit_sequence_release", lambda _self, b: None)

    daemon = _daemon(teclado=teclado, escolha_do_perfil="KEY_F11")
    gesto = hotkey.build_ps_solo_callback(daemon)
    gesto()
    assert gesto.esperar(5.0)
    assert ordem == ["tecla", "steam"], (
        f"a ordem medida foi {ordem!r}: a Steam roubou o foco antes de a tecla "
        f"sair, e a tecla chegou à Steam em vez de chegar ao que estava na "
        f"frente de quem joga.")


def test_o_toque_nao_solta_o_que_estava_segurado(steam):
    teclado, dev = _teclado()
    teclado.bindings = {"circle": ("KEY_ENTER",)}
    teclado.dispatch(frozenset({"circle"}))
    assert dev.emitidos == [("KEY_ENTER", 1)]

    daemon = _daemon(teclado=teclado, escolha_do_perfil="KEY_F11")
    gesto = hotkey.build_ps_solo_callback(daemon)
    gesto()
    assert gesto.esperar(5.0)

    assert dev.emitidos == [
        ("KEY_ENTER", 1), ("KEY_F11", 1), ("KEY_F11", 0)], (
        f"o device recebeu {dev.emitidos!r}: o toque no PS mexeu no que estava "
        f"segurado.")
    assert teclado._pressed_buttons == frozenset({"circle"})


def test_o_binding_do_ps_nao_fica_no_device(steam):
    teclado, _dev = _teclado()
    antes = dict(teclado.bindings)
    daemon = _daemon(teclado=teclado, escolha_do_perfil="KEY_F11")
    gesto = hotkey.build_ps_solo_callback(daemon)
    gesto()
    assert gesto.esperar(5.0)
    assert "ps" not in teclado.bindings
    assert teclado.bindings == antes
