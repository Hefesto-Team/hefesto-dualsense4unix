from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any, ClassVar

import pytest

from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager, player_led_pattern

MAC_P1 = "aabbcc001100"
MAC_P2 = "aabbcc001122"
MAC_P3 = "aabbcc001133"
MAC_P4 = "aabbcc001144"

PROFILE_LEDS = (False, False, False, False, True)


class _FakeReader:
    grab_ok: bool = True
    grab_result: str = "held"

    def __init__(self, device_path: Any = None, target_uniq: str | None = None) -> None:
        self.device_path = device_path
        self.target_uniq = target_uniq
        self.started = False
        self.grabbed: bool | None = None
        self.stopped = False
        self.grab_state = "off"
        self.snap = SimpleNamespace(
            lx=200, ly=50, rx=128, ry=128, l2_raw=10, r2_raw=20,
            buttons_pressed=frozenset({"cross"}),
        )

    def start(self) -> bool:
        self.started = True
        return True

    def set_grab(self, grab: bool) -> bool:
        self.grabbed = grab
        if grab and not type(self).grab_ok:
            self.grab_state = "failed"
            return False
        self.grab_state = type(self).grab_result if grab else "off"
        return True

    def stop(self) -> None:
        self.stopped = True

    def snapshot(self) -> Any:
        return self.snap


class _FakeVpad:
    created: ClassVar[list[_FakeVpad]] = []

    def __init__(self) -> None:
        self.started = False
        self.stopped = False
        self.flavor = ""
        self.analog: list[dict[str, int]] = []
        self.buttons: list[frozenset[str]] = []
        self.rumble_sink: Any = None
        self.ff_pumps = 0

    @classmethod
    def for_flavor(cls, flavor: str, *, rumble_sink: Any = None) -> _FakeVpad:
        inst = cls()
        inst.flavor = flavor
        inst.rumble_sink = rumble_sink
        cls.created.append(inst)
        return inst

    def start(self) -> bool:
        self.started = True
        return True

    def stop(self) -> None:
        self.stopped = True

    def forward_analog(self, **kw: int) -> None:
        self.analog.append(kw)

    def forward_buttons(self, pressed: frozenset[str]) -> None:
        self.buttons.append(pressed)

    def pump_ff(self) -> None:
        self.ff_pumps += 1


class _FakeLedNode:
    def __init__(self, ok: bool = True) -> None:
        self.ok = ok
        self.patterns: list[tuple[bool, bool, bool, bool, bool]] = []

    def set_players(self, bits: tuple[bool, bool, bool, bool, bool]) -> bool:
        self.patterns.append(bits)
        return self.ok


def _make_daemon(
    *,
    coop: bool = True,
    gamepad: bool = True,
    primary_uniq: str | None = MAC_P1,
    primary_path: str | None = "/dev/input/event5",
    desired_leds: tuple[bool, bool, bool, bool, bool] | None = None,
    slots: dict[str, int] | None = None,
) -> Any:
    evdev = SimpleNamespace(
        _device_path=Path(primary_path) if primary_path else None
    )
    led_calls: list[tuple[bool, bool, bool, bool, bool]] = []
    controller = SimpleNamespace(
        _evdev=evdev,
        primary_uniq=primary_uniq,
        _desired=SimpleNamespace(player_leds=desired_leds),
        set_player_leds=led_calls.append,
    )
    identity_registry = (
        SimpleNamespace(
            slot_for=lambda uniq, assign=True: (slots or {}).get(uniq)
        )
        if slots is not None
        else None
    )
    return SimpleNamespace(
        config=SimpleNamespace(coop_enabled=coop, gamepad_flavor="dualsense"),
        _gamepad_device=object() if gamepad else None,
        controller=controller,
        _coop_manager=None,
        led_calls=led_calls,
        identity_registry=identity_registry,
    )


@pytest.fixture
def patched(monkeypatch: pytest.MonkeyPatch) -> None:
    _FakeReader.grab_ok = True
    _FakeReader.grab_result = "held"
    _FakeVpad.created = []
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.evdev_reader.InputDirWatch.poll",
        lambda self: True,
    )
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.evdev_reader.EvdevReader", _FakeReader
    )
    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.uinput_gamepad.UinputGamepad", _FakeVpad
    )
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.sysfs_leds.discover", lambda: {}
    )


def _set_evdevs(monkeypatch: pytest.MonkeyPatch, mapping: dict[str, str]) -> None:
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.evdev_reader.discover_dualsense_evdevs",
        lambda: {mac: Path(p) for mac, p in mapping.items()},
    )


def _set_led_nodes(
    monkeypatch: pytest.MonkeyPatch, *macs: str
) -> dict[str, _FakeLedNode]:
    nodes = {mac: _FakeLedNode() for mac in macs}
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.sysfs_leds.discover", lambda: nodes
    )
    return nodes


def _watch_quiet(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.evdev_reader.InputDirWatch.poll",
        lambda self: False,
    )


def test_sync_cria_secundario_excluindo_o_primario(
    patched: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_evdevs(monkeypatch, {MAC_P1: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon(primary_uniq=MAC_P1))
    mgr.sync()

    assert mgr.player_count() == 2
    assert list(mgr._players) == [MAC_P2]
    player = mgr._players[MAC_P2]
    assert player.reader.started is True
    assert player.reader.grabbed is True
    assert player.reader.target_uniq == MAC_P2
    assert player.player_index == 2
    assert player.vpad is not None and player.vpad.started is True


def test_sync_exclui_primario_por_mac_mesmo_com_path_stale(
    patched: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_evdevs(monkeypatch, {MAC_P1: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon(primary_uniq=MAC_P1, primary_path=None))
    mgr.sync()

    assert list(mgr._players) == [MAC_P2]


def test_sync_terceiro_controle_vira_p3(
    patched: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_evdevs(monkeypatch, {MAC_P1: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon())
    mgr.sync()
    assert mgr.player_count() == 2

    _set_evdevs(
        monkeypatch,
        {
            MAC_P1: "/dev/input/event5",
            MAC_P2: "/dev/input/event7",
            MAC_P3: "/dev/input/event9",
        },
    )
    mgr.sync()
    assert mgr.player_count() == 3
    assert set(mgr._players) == {MAC_P2, MAC_P3}
    assert mgr._players[MAC_P3].player_index == 3


def test_sync_recria_quando_node_do_mesmo_mac_muda(
    patched: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_evdevs(monkeypatch, {MAC_P1: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon())
    mgr.sync()
    old = mgr._players[MAC_P2]

    _set_evdevs(monkeypatch, {MAC_P1: "/dev/input/event5", MAC_P2: "/dev/input/event25"})
    mgr.sync()

    assert old.reader.stopped is True
    assert old.vpad is not None and old.vpad.stopped is True
    assert mgr._players[MAC_P2].evdev_path == "/dev/input/event25"


def test_spawn_sem_grab_confirmado_nao_cria_vpad(
    patched: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    _FakeReader.grab_ok = False
    _set_evdevs(monkeypatch, {MAC_P1: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon())
    mgr.sync()

    assert mgr.player_count() == 1
    assert mgr._players == {}
    assert _FakeVpad.created == []

    _FakeReader.grab_ok = True
    mgr.sync()
    assert mgr.player_count() == 2


def test_grab_pendente_registra_jogador_sem_vpad(
    patched: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    _FakeReader.grab_result = "pending"
    _set_evdevs(monkeypatch, {MAC_P1: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon())
    mgr.sync()

    player = mgr._players[MAC_P2]
    assert player.vpad is None
    assert _FakeVpad.created == []
    mgr.forward_all()
    assert player.vpad is None


def test_grab_pendente_promovido_quando_held_no_forward_all(
    patched: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    _FakeReader.grab_result = "pending"
    _set_evdevs(monkeypatch, {MAC_P1: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon())
    mgr.sync()
    player = mgr._players[MAC_P2]
    assert player.vpad is None

    player.reader.grab_state = "held"
    mgr.forward_all()

    assert player.vpad is not None and player.vpad.started is True
    assert player.vpad.analog[-1] == {
        "lx": 200, "ly": 50, "rx": 128, "ry": 128, "l2": 10, "r2": 20
    }


def test_grab_pendente_promovido_no_sync_em_tick_quieto(
    patched: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    _FakeReader.grab_result = "pending"
    _set_evdevs(monkeypatch, {MAC_P1: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon())
    mgr.sync()
    player = mgr._players[MAC_P2]

    _watch_quiet(monkeypatch)
    player.reader.grab_state = "held"
    mgr.sync()

    assert player.vpad is not None and player.vpad.started is True


def test_grab_pendente_que_falha_nunca_cria_vpad_e_respawna(
    patched: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    _FakeReader.grab_result = "pending"
    _set_evdevs(monkeypatch, {MAC_P1: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon())
    mgr.sync()
    player = mgr._players[MAC_P2]

    player.reader.grab_state = "failed"
    mgr.forward_all()

    assert MAC_P2 not in mgr._players
    assert _FakeVpad.created == []
    assert player.reader.stopped is True

    _watch_quiet(monkeypatch)
    _FakeReader.grab_result = "held"
    mgr.sync()
    new = mgr._players[MAC_P2]
    assert new.vpad is not None and new.vpad.started is True


def test_sync_derruba_player_cujo_grab_degradou(
    patched: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_evdevs(monkeypatch, {MAC_P1: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon())
    mgr.sync()
    player = mgr._players[MAC_P2]

    player.reader.grab_state = "failed"
    mgr.sync()

    assert player.reader.stopped is True
    assert MAC_P2 in mgr._players and mgr._players[MAC_P2] is not player


def test_sync_derruba_e_respawna_player_com_vpad_morto(
    patched: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_evdevs(monkeypatch, {MAC_P1: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon())
    mgr.sync()
    player = mgr._players[MAC_P2]
    assert player.vpad is not None

    player.vpad._started = False
    _watch_quiet(monkeypatch)
    mgr.sync()

    assert player.vpad.stopped is True
    assert player.reader.stopped is True
    renascido = mgr._players.get(MAC_P2)
    assert renascido is not None and renascido is not player
    assert renascido.vpad is not None and renascido.vpad is not player.vpad


def test_forward_all_repassa_snapshot_ao_vpad(
    patched: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_evdevs(monkeypatch, {MAC_P1: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon())
    mgr.sync()
    mgr.forward_all()

    vpad = mgr._players[MAC_P2].vpad
    assert vpad is not None
    assert vpad.analog[-1] == {"lx": 200, "ly": 50, "rx": 128, "ry": 128, "l2": 10, "r2": 20}
    assert vpad.buttons[-1] == frozenset({"cross"})
    assert vpad.rumble_sink is not None
    assert vpad.ff_pumps == 1


def test_sync_remove_no_hotplug_out(
    patched: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_evdevs(monkeypatch, {MAC_P1: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon())
    mgr.sync()
    player = mgr._players[MAC_P2]

    _set_evdevs(monkeypatch, {MAC_P1: "/dev/input/event5"})
    mgr.sync()

    assert mgr.player_count() == 1
    assert player.reader.grabbed is False
    assert player.reader.stopped is True
    assert player.vpad is not None and player.vpad.stopped is True


def test_disable_desmonta_tudo_e_o_coop_volta_no_ciclo_seguinte(
    patched: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_evdevs(monkeypatch, {MAC_P1: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    daemon = _make_daemon(coop=True)
    mgr = CoopManager(daemon)
    mgr.sync()
    assert mgr.player_count() == 2

    mgr.disable()

    assert mgr.player_count() == 1
    assert mgr._players == {}
    assert daemon.config.coop_enabled is True, "a suspensão desligou a flag"

    mgr.sync(force=True)

    assert mgr.player_count() == 2, "o co-op não voltou quando o jogo saiu de cena"


def test_should_be_active_gates(patched: None) -> None:
    assert CoopManager(_make_daemon(coop=True, gamepad=True)).should_be_active() is True
    assert CoopManager(_make_daemon(coop=False, gamepad=True)).should_be_active() is False
    assert CoopManager(_make_daemon(coop=True, gamepad=False)).should_be_active() is False


def test_sync_sem_gamepad_nao_cria(
    patched: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_evdevs(monkeypatch, {MAC_P1: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon(gamepad=False))
    mgr.sync()
    assert mgr.player_count() == 1


def test_padroes_canonicos_por_indice() -> None:
    assert player_led_pattern(1) == (False, False, True, False, False)
    assert player_led_pattern(2) == (False, True, False, True, False)
    assert player_led_pattern(3) == (True, False, True, False, True)
    assert player_led_pattern(4) == (True, True, False, True, True)
    assert player_led_pattern(5) == (True, True, True, True, True)


def test_coop_aplica_padrao_canonico_por_jogador(
    patched: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    nodes = _set_led_nodes(monkeypatch, MAC_P1, MAC_P2, MAC_P3)
    _set_evdevs(
        monkeypatch,
        {
            MAC_P1: "/dev/input/event5",
            MAC_P2: "/dev/input/event7",
            MAC_P3: "/dev/input/event9",
        },
    )
    mgr = CoopManager(_make_daemon(primary_uniq=MAC_P1))
    mgr.sync()

    assert nodes[MAC_P1].patterns[-1] == player_led_pattern(1)
    assert nodes[MAC_P2].patterns[-1] == player_led_pattern(2)
    assert nodes[MAC_P3].patterns[-1] == player_led_pattern(3)


def test_indice_de_alocacao_do_vpad_e_estavel_e_reusado_apos_saida(
    patched: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_led_nodes(monkeypatch, MAC_P1, MAC_P2, MAC_P3, MAC_P4)
    _set_evdevs(
        monkeypatch,
        {
            MAC_P1: "/dev/input/event5",
            MAC_P2: "/dev/input/event7",
            MAC_P3: "/dev/input/event9",
        },
    )
    mgr = CoopManager(_make_daemon())
    mgr.sync()

    _set_evdevs(monkeypatch, {MAC_P1: "/dev/input/event5", MAC_P3: "/dev/input/event9"})
    mgr.sync()
    assert mgr._players[MAC_P3].player_index == 3

    _set_evdevs(
        monkeypatch,
        {
            MAC_P1: "/dev/input/event5",
            MAC_P3: "/dev/input/event9",
            MAC_P4: "/dev/input/event11",
        },
    )
    mgr.sync()
    assert mgr._players[MAC_P4].player_index == 2


def test_lampada_usa_o_espaco_de_numeracao_unico(
    patched: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    nodes = _set_led_nodes(monkeypatch, MAC_P1, MAC_P2, MAC_P3, MAC_P4)
    _set_evdevs(
        monkeypatch,
        {
            MAC_P1: "/dev/input/event5",
            MAC_P3: "/dev/input/event9",
            MAC_P4: "/dev/input/event11",
        },
    )
    slots = {MAC_P1: 1, MAC_P2: 2, MAC_P3: 3, MAC_P4: 4}
    mgr = CoopManager(_make_daemon(slots=slots))
    mgr.sync()

    assert mgr._players[MAC_P3].player_index == 2
    assert mgr._players[MAC_P4].player_index == 3
    assert nodes[MAC_P4].patterns[-1] == player_led_pattern(4), (
        "a barra mostra o Controle 4, não o índice de vpad 3"
    )
    assert nodes[MAC_P3].patterns[-1] == player_led_pattern(3)
    assert nodes[MAC_P1].patterns[-1] == player_led_pattern(1)


def test_primario_nao_crava_1_quando_o_registro_diz_outro_numero(
    patched: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    nodes = _set_led_nodes(monkeypatch, MAC_P1, MAC_P2)
    _set_evdevs(
        monkeypatch, {MAC_P1: "/dev/input/event5", MAC_P2: "/dev/input/event7"}
    )
    mgr = CoopManager(_make_daemon(slots={MAC_P1: 2, MAC_P2: 3}))
    mgr.sync()

    assert nodes[MAC_P1].patterns[-1] == player_led_pattern(2)
    assert nodes[MAC_P2].patterns[-1] == player_led_pattern(3)


def test_nunca_dois_controles_com_o_mesmo_padrao(
    patched: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    nodes = _set_led_nodes(monkeypatch, MAC_P1, MAC_P2, MAC_P3)
    _set_evdevs(
        monkeypatch,
        {
            MAC_P1: "/dev/input/event5",
            MAC_P2: "/dev/input/event7",
            MAC_P3: "/dev/input/event9",
        },
    )
    mgr = CoopManager(_make_daemon(slots={MAC_P1: 1, MAC_P2: 1, MAC_P3: 1}))
    mgr.sync()

    acesos = [nodes[m].patterns[-1] for m in (MAC_P1, MAC_P2, MAC_P3)]
    assert len(set(acesos)) == 3


def test_desligar_coop_reverte_player_leds_do_perfil(
    patched: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_led_nodes(monkeypatch, MAC_P1, MAC_P2)
    _set_evdevs(monkeypatch, {MAC_P1: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    daemon = _make_daemon(desired_leds=PROFILE_LEDS)
    mgr = CoopManager(daemon)
    mgr.sync()
    assert daemon.led_calls == []

    mgr.disable()
    daemon._gamepad_device = None

    assert daemon.led_calls == [PROFILE_LEDS]
    mgr.sync()
    assert daemon.led_calls == [PROFILE_LEDS]


def test_desligar_coop_sem_padrao_do_perfil_nao_emite_nada(
    patched: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_led_nodes(monkeypatch, MAC_P1, MAC_P2)
    _set_evdevs(monkeypatch, {MAC_P1: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    daemon = _make_daemon(desired_leds=None)
    mgr = CoopManager(daemon)
    mgr.sync()

    mgr.disable()
    daemon._gamepad_device = None
    mgr.sync()
    assert daemon.led_calls == []


def test_jogador_derrubado_tem_led_revertido_ao_padrao_do_perfil(
    patched: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    nodes = _set_led_nodes(monkeypatch, MAC_P1, MAC_P2)
    _set_evdevs(monkeypatch, {MAC_P1: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon(desired_leds=PROFILE_LEDS))
    mgr.sync()
    assert nodes[MAC_P2].patterns[-1] == player_led_pattern(2)

    mgr._players[MAC_P2].reader.grab_state = "failed"
    _FakeReader.grab_ok = False
    mgr.sync()

    assert MAC_P2 not in mgr._players
    assert nodes[MAC_P2].patterns[-1] == PROFILE_LEDS


def test_sysfs_indisponivel_nao_derruba_o_coop(
    patched: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _boom() -> dict[str, Any]:
        raise RuntimeError("sem /sys")

    monkeypatch.setattr("hefesto_dualsense4unix.core.sysfs_leds.discover", _boom)
    _set_evdevs(monkeypatch, {MAC_P1: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon(desired_leds=PROFILE_LEDS))
    mgr.sync()

    assert mgr.player_count() == 2
    player = mgr._players[MAC_P2]
    assert player.vpad is not None and player.vpad.started is True


class TestPlayerIndexes:
    def test_primario_e_p1_e_secundarios_seguem_o_indice_do_jogador(
        self, patched: None, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _set_evdevs(
            monkeypatch,
            {MAC_P1: "/dev/input/event5", MAC_P2: "/dev/input/event7",
             MAC_P3: "/dev/input/event9"},
        )
        mgr = CoopManager(_make_daemon(primary_uniq=MAC_P1))
        mgr.sync()

        assert mgr.player_indexes() == {MAC_P1: 1, MAC_P2: 2, MAC_P3: 3}

    def test_indice_reusado_diverge_da_ordem_da_lista(
        self, patched: None, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _set_evdevs(
            monkeypatch,
            {MAC_P1: "/dev/input/event5", MAC_P2: "/dev/input/event7",
             MAC_P3: "/dev/input/event9"},
        )
        mgr = CoopManager(_make_daemon(primary_uniq=MAC_P1))
        mgr.sync()
        assert mgr.player_indexes()[MAC_P2] == 2

        _set_evdevs(
            monkeypatch,
            {MAC_P1: "/dev/input/event5", MAC_P3: "/dev/input/event9",
             MAC_P4: "/dev/input/event11"},
        )
        mgr.sync()

        assert mgr.player_indexes() == {MAC_P1: 1, MAC_P3: 3, MAC_P4: 2}

    def test_jogador_aguardando_grab_ainda_nao_tem_numero(
        self, patched: None, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _FakeReader.grab_result = "pending"
        _set_evdevs(
            monkeypatch,
            {MAC_P1: "/dev/input/event5", MAC_P2: "/dev/input/event7"},
        )
        mgr = CoopManager(_make_daemon(primary_uniq=MAC_P1))
        mgr.sync()

        assert mgr._players[MAC_P2].vpad is None
        assert mgr.player_indexes() == {MAC_P1: 1}


class TestResolvePlayerNumbers:
    @staticmethod
    def _ctrl(uniq: str | None, connected: bool = True) -> dict[str, Any]:
        return {"uniq": uniq, "connected": connected}

    def test_sem_gamepad_virtual_ninguem_e_jogador(self) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.coop import resolve_player_numbers

        daemon = _make_daemon(gamepad=False)
        assert resolve_player_numbers(
            daemon, [self._ctrl(MAC_P1), self._ctrl(MAC_P2)]
        ) == [None, None]

    def test_coop_desligado_todos_sao_o_jogador_1(self) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.coop import resolve_player_numbers

        daemon = _make_daemon(coop=False)
        assert resolve_player_numbers(
            daemon, [self._ctrl(MAC_P1), self._ctrl(MAC_P2)]
        ) == [1, 1]

    def test_desconectado_nao_tem_numero(self) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.coop import resolve_player_numbers

        daemon = _make_daemon(coop=False)
        assert resolve_player_numbers(
            daemon, [self._ctrl(MAC_P1), self._ctrl(MAC_P2, connected=False)]
        ) == [1, None]

    def test_coop_ligado_usa_o_numero_do_daemon(
        self, patched: None, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.coop import resolve_player_numbers

        _set_evdevs(
            monkeypatch,
            {MAC_P1: "/dev/input/event5", MAC_P2: "/dev/input/event7"},
        )
        daemon = _make_daemon(primary_uniq=MAC_P1)
        mgr = CoopManager(daemon)
        daemon._coop_manager = mgr
        mgr.sync()

        assert resolve_player_numbers(
            daemon, [self._ctrl(MAC_P1), self._ctrl(MAC_P2)]
        ) == [1, 2]

    def test_controle_sem_mac_nao_recebe_numero_chutado(
        self, patched: None, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.coop import resolve_player_numbers

        _set_evdevs(monkeypatch, {MAC_P1: "/dev/input/event5"})
        daemon = _make_daemon(primary_uniq=MAC_P1)
        mgr = CoopManager(daemon)
        daemon._coop_manager = mgr
        mgr.sync()

        assert resolve_player_numbers(
            daemon, [self._ctrl(MAC_P1), self._ctrl(None)]
        ) == [1, None]


def _backend_real_com_handle() -> tuple[Any, Any]:
    from hefesto_dualsense4unix.core.backend_pydualsense import PyDualSenseController
    from hefesto_dualsense4unix.core.evdev_reader import EvdevReader

    reader = EvdevReader(device_path=None)
    reader._device_path = None
    backend = PyDualSenseController(evdev_reader=reader)
    handle = SimpleNamespace(
        connected=True,
        light=SimpleNamespace(playerNumber=None, setColorI=lambda *a: None),
    )
    backend._handles = {"AA:BB:CC:00:00:07": handle}
    backend._primary_key = "AA:BB:CC:00:00:07"
    return backend, handle


def test_profile_player_leds_le_o_default_do_backend_real() -> None:
    backend, _handle = _backend_real_com_handle()
    backend.set_player_leds(PROFILE_LEDS)

    daemon = SimpleNamespace(
        config=SimpleNamespace(coop_enabled=True, gamepad_flavor="dualsense"),
        _gamepad_device=object(),
        controller=backend,
        _coop_manager=None,
    )
    mgr = CoopManager(daemon)
    assert mgr._profile_player_leds() == PROFILE_LEDS


def test_profile_player_leds_ignora_override_por_uniq() -> None:
    from hefesto_dualsense4unix.core.controller import OutputSpec

    backend, _handle = _backend_real_com_handle()
    backend.set_player_leds(PROFILE_LEDS)
    backend.apply_output_for(
        "aabbcc000007", OutputSpec(player_leds=(True, True, True, True, True))
    )

    daemon = SimpleNamespace(
        config=SimpleNamespace(coop_enabled=True, gamepad_flavor="dualsense"),
        _gamepad_device=object(),
        controller=backend,
        _coop_manager=None,
    )
    mgr = CoopManager(daemon)
    assert mgr._profile_player_leds() == PROFILE_LEDS


def test_revert_do_coop_restaura_o_padrao_do_perfil_no_backend_real() -> None:
    from pydualsense.enums import PlayerID

    backend, handle = _backend_real_com_handle()
    backend.set_player_leds(PROFILE_LEDS)
    handle.light.playerNumber = "pisoteado-pelo-coop"

    daemon = SimpleNamespace(
        config=SimpleNamespace(coop_enabled=False, gamepad_flavor="dualsense"),
        _gamepad_device=None,
        controller=backend,
        _coop_manager=None,
    )
    mgr = CoopManager(daemon)
    mgr._leds_overridden = True
    mgr._revert_player_leds()

    bitmask = sum(1 << i for i, on in enumerate(PROFILE_LEDS) if on)
    assert handle.light.playerNumber == PlayerID(bitmask)


QUATRO = (MAC_P1, MAC_P2, MAC_P3, MAC_P4)


def _mesa_com_a_lampada_atrasada(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, quem_volta: int
) -> Any:
    from hefesto_dualsense4unix.daemon.subsystems import identity as id_mod
    from hefesto_dualsense4unix.utils import xdg_paths

    monkeypatch.setattr(xdg_paths, "config_dir", lambda ensure=False: tmp_path)
    monkeypatch.setattr(id_mod, "_read_boot_id", lambda: "boot-da-lampada-atrasada")
    relogio = SimpleNamespace(agora=1000.0)
    reg = id_mod.ControllerIdentityRegistry(clock=lambda: relogio.agora)
    for chegou in range(1, 5):
        reg.sync_connected(QUATRO[:chegou])
        relogio.agora += 1.0
    reg.liberar_as_lampadas()
    ficaram = [m for i, m in enumerate(QUATRO) if i != quem_volta]
    reg.sync_connected(ficaram)
    relogio.agora += id_mod.prazo_do_lugar_guardado() + 1.0
    reg.sync_connected(ficaram)
    reg.liberar_as_lampadas()
    reg.sync_connected(QUATRO)
    return reg


@pytest.mark.parametrize("quem_volta", [0, 1, 2, 3], ids=["p1", "p2", "p3", "p4"])
@pytest.mark.parametrize("volta_no_posto", [True, False], ids=["primario", "secundario"])
def test_a_carta_da_tela_nao_toma_o_numero_que_a_lampada_de_outro_mostra(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, quem_volta: int, volta_no_posto: bool
) -> None:
    reg = _mesa_com_a_lampada_atrasada(tmp_path, monkeypatch, quem_volta)
    lampadas = {m: n for m in QUATRO if (n := reg.numero_da_lampada(m, assign=False))}
    volta = QUATRO[quem_volta]
    ficaram = [m for m in QUATRO if m != volta]
    primario = volta if volta_no_posto else ficaram[0]
    resultados = []
    for secundarios in ([m for m in QUATRO if m != primario],
                        [m for m in reversed(QUATRO) if m != primario]):
        coop = CoopManager.__new__(CoopManager)
        coop._daemon = SimpleNamespace(
            identity_registry=reg, controller=SimpleNamespace(primary_uniq=primario)
        )
        coop._players = {
            m: SimpleNamespace(identity=m, player_index=i, vpad=object())
            for i, m in enumerate(secundarios, start=2)
        }
        coop._nos_vistos = ({m: Path(f"/dev/input/event{i}") for i, m in enumerate(QUATRO)}, {})
        numeros = coop.numeros_de_jogador()
        assert sorted(numeros.values()) == [1, 2, 3, 4], numeros
        assert {m: numeros[m] for m in lampadas} == lampadas, (
            "a luz de quem ficou andou para dar o número a quem voltou"
        )
        resultados.append(numeros)
    assert resultados[0] == resultados[1], "o número dependeu da ordem dos controles"
