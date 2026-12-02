"""FEAT-HOTKEY-PONTE-CYCLE-01: o gesto PS + R3 é o PRÓXIMO MODO da barra da aba Jogar.

DESPACHO: o `_fire` era uma cadeia de ifs terminada em `else: cb = self.on_prev`, e um combo novo
trocaria o perfil para trás no meio da partida; os testes daqui mordem essa cadeia. CICLO: o
callback do gesto usa origin="manual" (a única que atravessa o gate R-04 com o jogo aberto), gira a
barra inteira na ordem da barra (o Nativo e o Steam Input entram desde 01/12/2026) e avisa o risco
pela lightbar ANTES de aplicar.
"""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.daemon.subsystems import hotkey as hotkey_sub
from hefesto_dualsense4unix.daemon.subsystems.hotkey import (
    CICLO_DE_PONTES,
    PONTE_DUALSENSE,
    PONTE_MOUSE_TECLADO,
    PONTE_XBOX,
    build_next_bridge_callback,
    ponte_atual,
    proxima_ponte,
    start_hotkey_manager,
)
from hefesto_dualsense4unix.integrations.hotkey_daemon import (
    DEFAULT_COMBO_GAMEMODE,
    DEFAULT_COMBO_PONTE,
    HotkeyConfig,
    HotkeyManager,
)


def test_combo_da_ponte_nao_dispara_o_perfil_anterior() -> None:
    """MORDE a cadeia de ifs do `_fire`."""
    eventos: list[str] = []
    mgr = HotkeyManager(
        on_next=lambda: eventos.append("next"),
        on_prev=lambda: eventos.append("prev"),
        on_next_bridge=lambda: eventos.append("ponte"),
    )
    mgr.observe(["ps", "r3"], now=0.0)
    assert mgr.observe(["ps", "r3"], now=0.2) == "ponte"
    assert eventos == ["ponte"], "o combo da ponte não pode disparar next/prev"


def test_combo_desconhecido_nao_dispara_callback_nenhum() -> None:
    """Nome sem entrada no despacho não pode virar `on_prev` por descuido."""
    eventos: list[str] = []
    mgr = HotkeyManager(
        on_next=lambda: eventos.append("next"),
        on_prev=lambda: eventos.append("prev"),
        on_next_bridge=lambda: eventos.append("ponte"),
    )
    assert mgr._callback_do_combo("combo_que_nao_existe") == (False, None)
    mgr._fire("combo_que_nao_existe", frozenset({"ps", "l3"}))
    assert eventos == []


def test_todo_combo_configurado_tem_despacho() -> None:
    """Rede para o próximo combo: registrar em `_combos_configurados` sem"""
    mgr = HotkeyManager()
    for nome in mgr._combos_configurados():
        conhecido, _cb = mgr._callback_do_combo(nome)
        assert conhecido, f"combo {nome!r} não tem entrada no despacho"


def test_default_do_combo_da_ponte() -> None:
    """Pedido, 19/08/2026: o gesto é `PS + R3`."""
    assert DEFAULT_COMBO_PONTE == ("ps", "r3")
    assert HotkeyConfig().next_bridge == ("ps", "r3")
    assert DEFAULT_COMBO_PONTE != DEFAULT_COMBO_GAMEMODE, "colide com o modo jogo"


def test_ponte_nao_vaza_para_o_desktop() -> None:
    """FEAT-HOTKEY-COMBO-NO-LEAK: sem isto o 'r3' do gesto vira clique do meio"""
    mgr = HotkeyManager()
    assert "r3" in mgr.combo_buttons_active(["ps", "r3"])
    pad = gp.sem_o_gesto_do_ps(
        SimpleNamespace(_hotkey_manager=mgr), None, frozenset({"ps", "r3"})
    )
    assert pad == {"ps"}, "o r3 do gesto chegou ao jogo"


def test_tupla_vazia_desliga_o_gesto_da_ponte() -> None:
    eventos: list[str] = []
    mgr = HotkeyManager(
        on_next_bridge=lambda: eventos.append("ponte"),
        config=HotkeyConfig(next_bridge=()),
    )
    mgr.observe(["ps", "r3"], now=0.0)
    assert mgr.observe(["ps", "r3"], now=0.2) is None
    assert eventos == []


def test_combo_vazio_nao_dispara_com_nenhum_botao() -> None:
    """MORDE: `frozenset()` vazio é subconjunto de tudo. Antes só o `gamemode`"""
    eventos: list[str] = []
    mgr = HotkeyManager(
        on_next=lambda: eventos.append("next"),
        config=HotkeyConfig(next_profile=()),
    )
    mgr.observe([], now=0.0)
    assert mgr.observe([], now=0.5) is None
    assert eventos == []


class _FakeDevice:
    def __init__(self, flavor: str) -> None:
        self.flavor = flavor


class _FakeController:
    def __init__(self, trilha: list[Any]) -> None:
        self._trilha = trilha

    def pintar_lightbar_sem_lembrar(self, color: tuple[int, int, int]) -> int:
        self._trilha.append(("led", color))
        return 1

    def set_led(self, color: tuple[int, int, int]) -> None:
        self._trilha.append(("led_gravado", color))

    def restaurar_lightbar_do_perfil(self) -> int:
        self._trilha.append(("devolve", None))
        return 1

    def reassert_resolved_outputs(self) -> None:
        self._trilha.append(("reassert", None))


class _FakeStore:
    def __init__(self, native: bool = False) -> None:
        self.native_mode_active = native
        self.bumps: list[str] = []

    def bump(self, chave: str) -> None:
        self.bumps.append(chave)


class _FakeDaemon:
    """Daemon dublado: registra a TRILHA (ordem) de LEDs e de chamadas."""

    def __init__(
        self,
        *,
        flavor: str | None = PONTE_DUALSENSE,
        authority: str = "unknown",
        native: bool = False,
        aplica: bool = True,
    ) -> None:
        self.trilha: list[Any] = []
        self.controller = _FakeController(self.trilha)
        self.store = _FakeStore(native)
        self.display_authority = authority
        self._gamepad_device: Any = None if flavor is None else _FakeDevice(flavor)
        self._aplica = aplica
        self.mouse: list[bool] = []
        self.mouse_origem: list[str] = []
        self.teclado: list[bool] = []
        self.supressao: list[bool | None] = []
        self.arranjo: list[dict[str, Any]] = []
        self.grava_o_modo: list[Any] = []
        self.config = SimpleNamespace(gamepad_caminho=None)
        self.modo_unico: list[tuple[str, Any]] = []

    def is_native_mode(self) -> bool:
        return bool(self.store.native_mode_active)

    def set_native_mode(self, enabled: bool, *, origin: str, grava_o_modo: Any = False,
                        **_: Any) -> bool:
        self.trilha.append(("nativo", enabled, origin, grava_o_modo))
        self.store.native_mode_active = enabled
        if enabled:
            self._gamepad_device = None
        return enabled

    def escolher_o_modo_unico(self, modo: str, *, porta: Any) -> str:
        self.trilha.append(("modo_unico", modo, porta))
        self.modo_unico.append((modo, porta))
        self.store.native_mode_active = False
        self._gamepad_device = _FakeDevice(modo)
        self.config.gamepad_flavor = modo
        return gp.EMU_APLICADO

    async def _run_blocking(self, fn: Any, *args: Any) -> Any:
        return fn(*args)

    def set_gamepad_emulation(
        self,
        enabled: bool,
        flavor: str | None = None,
        *,
        origin: str = "manual",
        caminho: str | None = None,
        grava_o_modo: Any = False,
    ) -> bool:
        self.trilha.append(("gamepad", enabled, flavor, origin, caminho))
        self.grava_o_modo.append(grava_o_modo)
        if not self._aplica:
            return False
        if not enabled:
            self._gamepad_device = None
            return True
        if self._gamepad_device is None or flavor:
            self._gamepad_device = _FakeDevice(flavor or PONTE_DUALSENSE)
        if caminho:
            self.config.gamepad_caminho = caminho
        return True

    def set_mouse_emulation(
        self, enabled: bool, *, origin: str = "profile"
    ) -> bool:
        self.mouse.append(enabled)
        self.mouse_origem.append(origin)
        return enabled

    def set_keyboard_emulation(self, enabled: bool) -> bool:
        self.teclado.append(enabled)
        return enabled

    def set_emulation_suppressed(self, value: bool | None = None) -> bool:
        self.supressao.append(value)
        return bool(value)

    def aplicar_o_arranjo_do_desktop(
        self,
        *,
        origin: str = "manual",
        grava_o_modo: Any = False,
        arranjo: str | None = None,
    ) -> dict[str, str]:
        self.arranjo.append(
            {"origin": origin, "grava_o_modo": grava_o_modo, "arranjo": arranjo})
        return {"mouse": "aplicado"}


LISTA_DO_STEAM_INPUT: set[str] = set()


@pytest.fixture(autouse=True)
def _sem_espera(monkeypatch: pytest.MonkeyPatch) -> None:
    """Zera as durações da lightbar — o teste mede ORDEM, não relógio — e tira o disco do gesto."""
    monkeypatch.setattr(hotkey_sub, "PULSO_SEG", 0.0)
    monkeypatch.setattr(hotkey_sub, "_appid_do_jogo_do_wrapper", lambda: None)
    LISTA_DO_STEAM_INPUT.clear()
    monkeypatch.setattr(
        hotkey_sub, "_o_jogo_na_lista_do_steam_input",
        lambda appid: appid is not None and str(appid) in LISTA_DO_STEAM_INPUT)

    def _vontade(daemon: Any, appid: Any, alvo: str) -> None:
        if appid is None:
            return
        if alvo == hotkey_sub.MODO_STEAM_INPUT:
            LISTA_DO_STEAM_INPUT.add(str(appid))
        else:
            LISTA_DO_STEAM_INPUT.discard(str(appid))

    monkeypatch.setattr(hotkey_sub, "_a_steam_segue_o_modo", _vontade)


def test_ponte_atual_le_o_estado_vivo() -> None:
    """Lê o vpad, não a config: foi o papel dizer `xbox` e o vivo dizer"""
    assert ponte_atual(_FakeDaemon(flavor="xbox")) == PONTE_XBOX  # type: ignore[arg-type]
    assert ponte_atual(_FakeDaemon(flavor=None)) == PONTE_MOUSE_TECLADO  # type: ignore[arg-type]


def test_proxima_ponte_da_a_volta_pela_barra_inteira() -> None:
    assert proxima_ponte(PONTE_DUALSENSE) == PONTE_XBOX
    assert proxima_ponte(PONTE_XBOX) == PONTE_MOUSE_TECLADO
    assert proxima_ponte(PONTE_MOUSE_TECLADO) == hotkey_sub.MODO_NATIVO
    assert proxima_ponte(hotkey_sub.MODO_NATIVO) == hotkey_sub.MODO_STEAM_INPUT
    assert proxima_ponte(hotkey_sub.MODO_STEAM_INPUT) == hotkey_sub.MODO_NINTENDO
    assert proxima_ponte(hotkey_sub.MODO_NINTENDO) == PONTE_DUALSENSE
    assert proxima_ponte("coisa_nenhuma") == CICLO_DE_PONTES[0]


@pytest.mark.asyncio
async def test_gesto_troca_a_mascara_com_origin_manual() -> None:
    """MORDE o item 3: só `origin="manual"` atravessa o gate R-04 com o jogo"""
    d = _FakeDaemon(flavor=PONTE_DUALSENSE)
    await build_next_bridge_callback(d)()  # type: ignore[arg-type]
    chamadas = [t for t in d.trilha if t[0] == "gamepad"]
    assert chamadas == [("gamepad", True, PONTE_XBOX, "manual", PONTE_XBOX)]
    assert d._gamepad_device.flavor == PONTE_XBOX, (
        "o modo único (D-2710, 27/10/2026) anda com a máscara do par")
    assert d.grava_o_modo == ["controle"], (
        f"o gesto não disse a porta ao setter: {d.grava_o_modo}")


@pytest.mark.asyncio
async def test_gesto_avisa_pela_lightbar_antes_de_derrubar_o_jogo() -> None:
    """HONESTIDADE (item 5): com o jogo na autoridade, a troca recria o vpad e"""
    d = _FakeDaemon(flavor=PONTE_DUALSENSE, authority="game")
    await build_next_bridge_callback(d)()  # type: ignore[arg-type]

    indice_vermelho = next(
        i
        for i, t in enumerate(d.trilha)
        if t[0] == "led" and t[1] == hotkey_sub.COR_AVISO_RISCO
    )
    indice_troca = next(i for i, t in enumerate(d.trilha) if t[0] == "gamepad")
    assert indice_vermelho < indice_troca, "o aviso saiu depois da troca"
    assert ("led", hotkey_sub.CORES_DO_MODO[PONTE_XBOX]) not in d.trilha


@pytest.mark.asyncio
async def test_sem_jogo_na_autoridade_nao_ha_aviso_vermelho() -> None:
    """Aviso é para risco real. No desktop a troca não derruba nada, e piscar"""
    d = _FakeDaemon(flavor=PONTE_DUALSENSE, authority="daemon")
    await build_next_bridge_callback(d)()  # type: ignore[arg-type]
    assert ("led", hotkey_sub.COR_AVISO_RISCO) not in d.trilha


@pytest.mark.asyncio
async def test_ponte_mouse_teclado_derruba_o_vpad_e_carrega_o_arranjo() -> None:
    """A ponte de point-and-click sobe MUDA se o modo jogo continuar ligado —"""
    d = _FakeDaemon(flavor=PONTE_XBOX)
    await build_next_bridge_callback(d)()  # type: ignore[arg-type]
    assert ("gamepad", False, None, "manual", None) in d.trilha
    assert d.arranjo == [
        {"origin": "manual", "grava_o_modo": "controle", "arranjo": "navegacao"}], (
        f"o gesto não pediu o arranjo do desktop como o chip pede: {d.arranjo}"
    )
    assert d.mouse == [] and d.teclado == [] and d.supressao == [], (
        "o gesto voltou a escrever as chamadas à mão, ao lado do arranjo — o "
        f"modo com dois donos de novo. mouse={d.mouse} teclado={d.teclado} "
        f"supressao={d.supressao}"
    )


@pytest.mark.asyncio
async def test_da_navegacao_o_gesto_entra_no_nativo() -> None:
    """O chip à direita da Navegação é o Nativo: o gesto liga o Modo Nativo com origem manual
    e grava pelo controle. MORDE: o ciclo de antes voltava ao Sony DualSense."""
    d = _FakeDaemon(flavor=None)
    await build_next_bridge_callback(d)()  # type: ignore[arg-type]
    assert ("nativo", True, "manual", "controle") in d.trilha, d.trilha
    assert not [t for t in d.trilha if t[0] == "gamepad"], d.trilha


@pytest.mark.asyncio
async def test_no_nativo_o_gesto_vai_ao_steam_input_com_o_jogo_e_volta(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """Do Nativo o gesto sai: com jogo da vez vai ao Steam Input (o jogo entra na lista), dali
    ao Nintendo Pro (o jogo sai), e do Nintendo Pro ao Sony DualSense."""
    monkeypatch.setattr(hotkey_sub, "_appid_do_jogo_do_wrapper", lambda: 4242)
    d = _FakeDaemon(flavor=None, native=True)
    gesto = build_next_bridge_callback(d)  # type: ignore[arg-type]
    await gesto()
    assert "4242" in LISTA_DO_STEAM_INPUT
    assert hotkey_sub.modo_da_barra(d, 4242) == hotkey_sub.MODO_STEAM_INPUT  # type: ignore[arg-type]
    await gesto()
    assert d.modo_unico == [(hotkey_sub.MODO_NINTENDO, "controle")], d.trilha
    assert "4242" not in LISTA_DO_STEAM_INPUT
    assert d.is_native_mode() is False
    await gesto()
    assert ("gamepad", True, PONTE_DUALSENSE, "manual", PONTE_DUALSENSE) in d.trilha


@pytest.mark.asyncio
async def test_sem_jogo_o_steam_input_e_pulado_e_o_gesto_nao_prende() -> None:
    """Sem jogo da vez o Steam Input não tem para quem valer: pisca como pulado e segue."""
    d = _FakeDaemon(flavor=None, native=True)
    await build_next_bridge_callback(d)()  # type: ignore[arg-type]
    assert d.modo_unico == [(hotkey_sub.MODO_NINTENDO, "controle")], d.trilha
    assert ("led", hotkey_sub.CORES_DO_MODO[hotkey_sub.MODO_STEAM_INPUT]) in d.trilha


@pytest.mark.asyncio
async def test_ponte_que_nao_sobe_avisa_em_vez_de_mentir() -> None:
    """`set_gamepad_emulation` devolve True para três desfechos diferentes"""
    d = _FakeDaemon(flavor=PONTE_DUALSENSE, aplica=False)
    await build_next_bridge_callback(d)()  # type: ignore[arg-type]
    assert ("led", hotkey_sub.CORES_DO_MODO[PONTE_XBOX]) not in d.trilha
    assert ("led", hotkey_sub.COR_AVISO_RISCO) in d.trilha


@pytest.mark.asyncio
async def test_gesto_deixa_rastro_no_store() -> None:
    d = _FakeDaemon(flavor=PONTE_DUALSENSE)
    await build_next_bridge_callback(d)()  # type: ignore[arg-type]
    assert "hotkey.ponte.cycled" in d.store.bumps


class _Cfg:
    ps_button_action = "steam"


class _WireDaemon:
    config = _Cfg()
    controller = None
    store = None
    _keyboard_device = None
    _hotkey_manager: Any = None


def test_start_hotkey_manager_liga_o_gesto_da_ponte() -> None:
    d = _WireDaemon()
    start_hotkey_manager(d)  # type: ignore[arg-type]
    mgr = d._hotkey_manager
    assert mgr.config.next_bridge == DEFAULT_COMBO_PONTE
    assert mgr.on_next_bridge is not None
    assert mgr._callback_do_combo("ponte")[1] is mgr.on_next_bridge
