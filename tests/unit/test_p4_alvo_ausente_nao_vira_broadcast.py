from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from hefesto_dualsense4unix.core.backend_pydualsense import PyDualSenseController
from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.core.evdev_reader import EvdevReader
from hefesto_dualsense4unix.core.trigger_effects import rigid
from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
from hefesto_dualsense4unix.daemon.lifecycle import DaemonConfig
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems.gamepad import apply_game_rumble
from hefesto_dualsense4unix.daemon.subsystems.rumble import reassert_rumble
from hefesto_dualsense4unix.profiles.manager import ProfileManager

FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "state_full_quatro_controles.json"
)


def _uniqs_da_mesa_cheia() -> list[str]:
    dados = json.loads(FIXTURE.read_text(encoding="utf-8"))
    uniqs = [c["uniq"] for c in dados["controllers"]]
    assert len(uniqs) == 4, "a mesa cheia tem quatro; o fixture mudou"
    return uniqs


def _key_de(uniq: str) -> str:
    return ":".join(uniq[i : i + 2] for i in range(0, 12, 2)).upper()


class _FakeLight:
    def __init__(self) -> None:
        self.colors: list[tuple[int, int, int]] = []

    def setColorI(self, r: int, g: int, b: int) -> None:  # noqa: N802
        self.colors.append((r, g, b))
        self.TouchpadColor = (r, g, b)


class _FakeTrigger:
    def __init__(self) -> None:
        self.mode: object | None = None
        self.forces: list[int] = []

    def setForce(self, idx: int, value: int) -> None:  # noqa: N802
        self.forces.append(value)


class _FakeHandle:
    def __init__(self) -> None:
        self.connected = True
        self.conType = type("CT", (), {"name": "USB"})()
        self.motors: list[tuple[str, int]] = []
        self.light = _FakeLight()
        self.mic: list[bool] = []
        self.audio = SimpleNamespace(setMicrophoneLED=self.mic.append)
        self.triggerL = _FakeTrigger()
        self.triggerR = _FakeTrigger()

    def setLeftMotor(self, intensity: int) -> None:  # noqa: N802
        self.motors.append(("left", intensity))

    def setRightMotor(self, intensity: int) -> None:  # noqa: N802
        self.motors.append(("right", intensity))


def _null_evdev() -> EvdevReader:
    reader = EvdevReader(device_path=None)
    reader._device_path = None
    return reader


class _Mesa:
    def __init__(self, tmp_path: Path) -> None:
        self.uniqs = _uniqs_da_mesa_cheia()
        self.backend = PyDualSenseController(evdev_reader=_null_evdev())
        self.handles = {u: _FakeHandle() for u in self.uniqs}
        self.backend._handles = {  # type: ignore[assignment]
            _key_de(u): h for u, h in self.handles.items()
        }
        self.backend._primary_key = _key_de(self.uniqs[0])

        self.store = StateStore()
        self.store.update_controller_state(
            ControllerState(
                battery_pct=100, l2_raw=0, r2_raw=0, connected=True, transport="usb"
            )
        )
        self.config = DaemonConfig()
        self.config.rumble_policy = "balanceado"

        self.daemon = MagicMock()
        self.daemon.config = self.config
        self.daemon.store = self.store
        self.daemon.controller = self.backend
        self.daemon._rumble_engine = None
        self.daemon._last_auto_mult = 1.0
        self.daemon._last_auto_change_at = 0.0

        self.server = IpcServer(
            controller=self.backend,
            store=self.store,
            profile_manager=ProfileManager(controller=self.backend, store=self.store),
            socket_path=tmp_path / "p4_alvo_ausente.sock",
            daemon=self.daemon,
        )

    def indice_de(self, uniq: str) -> int:
        return self.uniqs.index(uniq)

    def motores_de(self, uniq: str) -> list[tuple[str, int]]:
        return self.handles[uniq].motors

    def cores_de(self, uniq: str) -> list[tuple[int, int, int]]:
        return self.handles[uniq].light.colors

    def desligar(self, uniq: str) -> None:
        del self.backend._handles[_key_de(uniq)]

    def limpar(self) -> None:
        for handle in self.handles.values():
            handle.motors.clear()
            handle.light.colors.clear()
            handle.mic.clear()
            handle.triggerL.forces.clear()
            handle.triggerR.forces.clear()

    def ticks(self, quantos: int = 3) -> None:
        for i in range(quantos):
            reassert_rumble(self.daemon, float(i))

    def quem_recebeu_motor(self) -> dict[str, list[tuple[str, int]]]:
        return {u: h.motors for u, h in self.handles.items() if h.motors}

    def gatilho_tocou(self, uniq: str) -> bool:
        h = self.handles[uniq]
        return bool(h.triggerL.forces) or bool(h.triggerR.forces)


@pytest.fixture
def mesa(tmp_path: Path) -> _Mesa:
    return _Mesa(tmp_path)


class TestOExemplar:
    @pytest.mark.asyncio
    async def test_o_rumble_nao_vai_para_os_outros_tres(self, mesa: _Mesa) -> None:
        dois = mesa.uniqs[1]
        await mesa.server._handle_controller_target_set({"index": mesa.indice_de(dois)})
        mesa.desligar(dois)
        mesa.limpar()

        await mesa.server._handle_rumble_set({"weak": 160, "strong": 220})

        recebeu = mesa.quem_recebeu_motor()
        assert recebeu == {}, (
            "o alvo saiu da mesa e a vibração foi para quem ficou — em co-op "
            f"isso é a mão de outra pessoa. Receberam: {recebeu}"
        )

    def test_o_backend_sabe_dizer_que_o_alvo_sumiu(self, mesa: _Mesa) -> None:
        dois = mesa.uniqs[1]
        mesa.backend.set_output_target(mesa.indice_de(dois))
        assert mesa.backend.alvo_de_output_ausente() is None
        mesa.desligar(dois)
        assert mesa.backend.alvo_de_output_ausente() == dois
        mesa.backend.set_output_target(None)
        assert mesa.backend.alvo_de_output_ausente() is None


class TestAInsistencia:
    @pytest.mark.asyncio
    async def test_tres_reasserts_depois_continua_ninguem(self, mesa: _Mesa) -> None:
        dois = mesa.uniqs[1]
        await mesa.server._handle_controller_target_set({"index": mesa.indice_de(dois)})
        mesa.desligar(dois)
        mesa.limpar()

        await mesa.server._handle_rumble_set({"weak": 160, "strong": 220})
        mesa.limpar()
        mesa.ticks(3)

        recebeu = mesa.quem_recebeu_motor()
        assert recebeu == {}, (
            "o clique virou insistência: o poll loop repinta o valor de um "
            f"controle ausente nos presentes a cada tick. Receberam: {recebeu}"
        )


class TestOsOutrosSetores:
    def test_a_cor_nao_vai_para_os_outros(self, mesa: _Mesa) -> None:
        dois = mesa.uniqs[1]
        mesa.backend.set_output_target(mesa.indice_de(dois))
        mesa.desligar(dois)
        mesa.limpar()

        mesa.backend.set_led((0, 255, 0))

        pintados = {u: c for u, c in ((x, mesa.cores_de(x)) for x in mesa.uniqs) if c}
        assert pintados == {}, f"a barra dos outros mudou de cor: {pintados}"

    def test_o_led_do_mic_nao_vai_para_os_outros(self, mesa: _Mesa) -> None:
        dois = mesa.uniqs[1]
        mesa.backend.set_output_target(mesa.indice_de(dois))
        mesa.desligar(dois)
        mesa.limpar()

        mesa.backend.set_mic_led(True)

        acesos = {u: h.mic for u, h in mesa.handles.items() if h.mic}
        assert acesos == {}, f"o LED de mic dos outros mudou: {acesos}"

    def test_o_gatilho_nao_vai_para_os_outros(self, mesa: _Mesa) -> None:
        dois = mesa.uniqs[1]
        mesa.backend.set_output_target(mesa.indice_de(dois))
        mesa.desligar(dois)
        mesa.limpar()

        mesa.backend.set_trigger("left", rigid(0, 128))

        tocaram = {u for u in mesa.uniqs if mesa.gatilho_tocou(u)}
        assert tocaram == set(), f"o gatilho dos outros mexeu: {tocaram}"

    def test_o_valor_fica_guardado_no_alvo_que_voltou(self, mesa: _Mesa) -> None:
        um, dois = mesa.uniqs[0], mesa.uniqs[1]
        mesa.backend.set_output_target(mesa.indice_de(dois))
        mesa.desligar(dois)

        mesa.backend.set_led((0, 255, 0))

        assert mesa.backend._desired_by_uniq[dois].led == (0, 255, 0)
        assert mesa.backend._desired_default.led != (0, 255, 0), (
            "a cor mirada num controle ausente virou o PADRÃO do perfil"
        )
        assert um not in mesa.backend._desired_by_uniq


class TestAMiraContinuaMirando:
    @pytest.mark.asyncio
    async def test_rumble_chega_no_alvo_e_so_nele(self, mesa: _Mesa) -> None:
        dois = mesa.uniqs[1]
        await mesa.server._handle_controller_target_set({"index": mesa.indice_de(dois)})
        mesa.limpar()

        await mesa.server._handle_rumble_set({"weak": 160, "strong": 220})

        assert mesa.motores_de(dois) == [("left", 220), ("right", 160)]
        for outro in mesa.uniqs:
            if outro == dois:
                continue
            assert mesa.motores_de(outro) == [], f"{outro} recebeu sem ser o alvo"

    def test_cor_chega_no_alvo_e_so_nele(self, mesa: _Mesa) -> None:
        tres = mesa.uniqs[2]
        mesa.backend.set_output_target(mesa.indice_de(tres))
        mesa.limpar()

        mesa.backend.set_led((9, 9, 9))

        assert mesa.cores_de(tres) == [(9, 9, 9)]
        for outro in mesa.uniqs:
            if outro == tres:
                continue
            assert mesa.cores_de(outro) == [], f"{outro} foi pintado sem ser o alvo"


class TestOBroadcastLegitimoContinua:
    @pytest.mark.asyncio
    async def test_sem_alvo_o_rumble_vai_para_os_quatro(self, mesa: _Mesa) -> None:
        await mesa.server._handle_controller_target_set({"index": None})
        mesa.limpar()

        await mesa.server._handle_rumble_set({"weak": 160, "strong": 220})

        for u in mesa.uniqs:
            assert mesa.motores_de(u) == [("left", 220), ("right", 160)], (
                f'"Todos" deixou {u} de fora'
            )

    def test_sem_alvo_a_cor_vai_para_os_quatro(self, mesa: _Mesa) -> None:
        mesa.backend.set_output_target(None)
        mesa.limpar()

        mesa.backend.set_led((1, 2, 3))

        for u in mesa.uniqs:
            assert mesa.cores_de(u) == [(1, 2, 3)], f'"Todos" deixou {u} de fora'

    def test_o_perfil_continua_ignorando_o_seletor(self, mesa: _Mesa) -> None:
        from hefesto_dualsense4unix.core.backend_pydualsense import OutputSpec

        dois = mesa.uniqs[1]
        mesa.backend.set_output_target(mesa.indice_de(dois))
        mesa.desligar(dois)
        mesa.limpar()

        mesa.backend.apply_output_defaults(OutputSpec(led=(4, 5, 6)))

        for u in mesa.uniqs:
            if u == dois:
                continue
            assert mesa.cores_de(u) == [(4, 5, 6)], f"o perfil não pintou {u}"


class TestAReplicaDoJogoContinuaChegando:
    def test_mac_casado_vai_so_naquele_motor(self, mesa: _Mesa) -> None:
        tres = mesa.uniqs[2]
        mesa.limpar()

        efetivo = apply_game_rumble(mesa.daemon, 200, 180, target_uniq=tres)

        assert efetivo == (200, 180)
        assert mesa.motores_de(tres) == [("left", 180), ("right", 200)]
        for outro in mesa.uniqs:
            if outro == tres:
                continue
            assert mesa.motores_de(outro) == [], (
                f"{outro} recebeu a réplica do jogo sem ser o alvo escolhido"
            )

    def test_mesa_de_um_controle_so_continua_vibrando(self, mesa: _Mesa) -> None:
        sobrevivente = mesa.uniqs[0]
        for outro in mesa.uniqs[1:]:
            mesa.desligar(outro)
        mesa.limpar()

        efetivo = apply_game_rumble(mesa.daemon, 100, 50, target_uniq=None)

        assert efetivo == (100, 50)
        assert mesa.motores_de(sobrevivente) == [("left", 50), ("right", 100)]


class TestOReleaseLedsAchaOAlvoPeloMac:
    def test_uniq_12_hex_casa_o_handle(self, mesa: _Mesa, monkeypatch) -> None:  # type: ignore[no-untyped-def]
        import hefesto_dualsense4unix.core.lightbar_reset as reset

        monkeypatch.setattr(reset, "send_release_leds", lambda handle: True)
        dois = mesa.uniqs[1]

        resultado = mesa.backend.enviar_release_leds(uniq=dois)

        assert resultado == {_key_de(dois): True}, (
            "o MAC 12-hex que o IPC repassa não casou o handle do controle "
            f"CONECTADO — devolveu {resultado}"
        )

    def test_key_no_formato_mac_continua_casando(
        self, mesa: _Mesa, monkeypatch  # type: ignore[no-untyped-def]
    ) -> None:
        import hefesto_dualsense4unix.core.lightbar_reset as reset

        monkeypatch.setattr(reset, "send_release_leds", lambda handle: True)
        key = _key_de(mesa.uniqs[1])

        assert mesa.backend.enviar_release_leds(uniq=key) == {key: True}

    def test_mac_de_quem_nao_esta_na_mesa_devolve_vazio(
        self, mesa: _Mesa, monkeypatch  # type: ignore[no-untyped-def]
    ) -> None:
        import hefesto_dualsense4unix.core.lightbar_reset as reset

        monkeypatch.setattr(reset, "send_release_leds", lambda handle: True)
        dois = mesa.uniqs[1]
        mesa.desligar(dois)

        assert mesa.backend.enviar_release_leds(uniq=dois) == {}
