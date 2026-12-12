from __future__ import annotations

from pathlib import Path
from typing import Any, ClassVar

import pytest

from hefesto_dualsense4unix.core.controller import Transport
from hefesto_dualsense4unix.core.numeros_da_sony import (
    ROUPA_COMUM,
    ROUPA_PADRAO,
    roupa_normalizada,
)
from hefesto_dualsense4unix.daemon import launch_env as le
from hefesto_dualsense4unix.daemon import lifecycle as lc
from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
from hefesto_dualsense4unix.daemon.subsystems import coop as coop_mod
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.daemon.subsystems.game_signal import (
    GameSignal,
    classify,
)
from hefesto_dualsense4unix.integrations import virtual_pad as vp
from hefesto_dualsense4unix.profiles.schema import (
    MascaraDeGamepad,
    MatchCriteria,
    Profile,
    ProfileModeConfig,
)
from hefesto_dualsense4unix.testing.fake_controller import FakeController
from hefesto_dualsense4unix.utils import session as session_mod

MAC_P1 = "aa:bb:cc:00:00:01"
SECUNDARIOS = ("aa:bb:cc:00:00:02", "aa:bb:cc:00:00:03", "aa:bb:cc:00:00:04")
NOS = {
    MAC_P1: "/dev/input/event5",
    SECUNDARIOS[0]: "/dev/input/event7",
    SECUNDARIOS[1]: "/dev/input/event9",
    SECUNDARIOS[2]: "/dev/input/event11",
}
EDGE = ROUPA_PADRAO
COMUM = ROUPA_COMUM

JOGO_A = 9922360
JOGO_B = 9932554
EPOCH_A = 900
EPOCH_B = 1000


class _Pad:
    def __init__(
        self, flavor: str | None, identity: str | None, roupa: object, caminho: str | None,
    ) -> None:
        self.flavor = flavor or "dualsense"
        self.identity = identity
        self.product = roupa_normalizada(roupa)
        self.caminho = vp.caminho_resolvido(caminho, self.flavor)
        self.backend = "uhid" if vp.quer_uhid(caminho, self.flavor) else "uinput"
        self.parado = False

    def start(self) -> bool:
        return True

    def stop(self) -> None:
        self.parado = True

    def forward_analog(self, **_kw: int) -> None:
        return None

    def forward_buttons(self, _pressed: Any) -> None:
        return None

    def pump_ff(self) -> None:
        return None


class _Leitor:
    def __init__(self, device_path: Any = None, target_uniq: str | None = None) -> None:
        self.device_path = device_path
        self.target_uniq = target_uniq
        self.grab_state = "off"

    def start(self) -> bool:
        return True

    def set_grab(self, grab: bool) -> bool:
        self.grab_state = "held" if grab else "off"
        return True

    def stop(self) -> None:
        return None

    def snapshot(self) -> Any:
        return None


class _Nascidos:
    todos: ClassVar[list[_Pad]] = []


class _Relogio:
    def __init__(self) -> None:
        self.agora = 5000.0

    def __call__(self) -> float:
        return self.agora


@pytest.fixture(autouse=True)
def _hermetico(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    from hefesto_dualsense4unix.utils import xdg_paths

    alvo = tmp_path / "config"

    def _config_dir(ensure: bool = False) -> Path:
        if ensure:
            alvo.mkdir(parents=True, exist_ok=True)
        return alvo

    monkeypatch.setattr(xdg_paths, "config_dir", _config_dir)
    monkeypatch.setattr(session_mod, "config_dir", _config_dir)

    def _fabrica(
        flavor: Any, *, identity: Any = None, roupa: Any = None, caminho: Any = None, **_kw: Any,
    ) -> _Pad:
        pad = _Pad(flavor, identity, roupa, caminho)
        _Nascidos.todos.append(pad)
        return pad

    _Nascidos.todos = []
    monkeypatch.setattr(vp, "make_virtual_pad", _fabrica)
    monkeypatch.setattr(le, "materialize_launch_env", lambda _d: None)
    monkeypatch.setattr(le, "launch_env_dir", lambda ensure=False: tmp_path)
    monkeypatch.setattr(le, "steam_input_appids", lambda path=None: set())
    (tmp_path / "proc").mkdir()
    monkeypatch.setenv("HEFESTO_RAIZ_PROC", str(tmp_path / "proc"))
    monkeypatch.setattr(gp, "_set_controller_grab", lambda *_a: None)
    monkeypatch.setattr(gp, "controller_allows_uhid", lambda _d: True)
    monkeypatch.setattr(gp, "_o_broker_atende", lambda _d: True)
    monkeypatch.setattr("hefesto_dualsense4unix.core.evdev_reader.EvdevReader", _Leitor)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.evdev_reader.InputDirWatch.poll", lambda self: True
    )
    monkeypatch.setattr("hefesto_dualsense4unix.core.sysfs_leds.discover", lambda: {})
    yield


def _na_mesa(monkeypatch: pytest.MonkeyPatch, secundarios: int) -> None:
    macs = (MAC_P1, *SECUNDARIOS[:secundarios])
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.evdev_reader.discover_dualsense_evdevs",
        lambda: {mac: Path(NOS[mac]) for mac in macs},
    )


class _Mesa:
    def __init__(
        self, monkeypatch: pytest.MonkeyPatch, transporte: Transport, secundarios: int
    ) -> None:
        self.relogio = _Relogio()
        d = Daemon(
            controller=FakeController(transport=transporte),
            config=DaemonConfig(ipc_enabled=False, udp_enabled=False),
        )
        monkeypatch.setattr(d.controller, "primary_uniq", MAC_P1, raising=False)
        d._game_signal = GameSignal(time_fn=self.relogio)
        self.d = d
        self.varredura: dict[str, Any] = {}
        self.sessao_aberta = True
        monkeypatch.setattr(d, "_gather_game_signal_inputs", self._ler)
        self.mesa: Any = None
        gp.start_gamepad_emulation_desfecho(
            d, "dualsense", origin="profile", caminho=vp.CAMINHO_DUALSENSE
        )
        if secundarios:
            _na_mesa(monkeypatch, secundarios)
            self.mesa = coop_mod.get_coop_manager(d)
            self.mesa.sync()
            assert len([p for p in self.mesa._players.values() if p.vpad]) == secundarios, (
                "premissa: os secundários de pé")

    def _ler(self) -> dict[str, Any]:
        base: dict[str, Any] = {
            "window_healthy": True, "window_class_current": None, "window_seen_age": None,
            "profile_rule_match": False, "marker": None, "marker_pid_alive": False,
            "marker_pid": None, "exit_marker": None, "exit_pid": None,
            "appid_de_jogo_vivo": None, "session_open": self.sessao_aberta,
            "now": self.relogio.agora,
        }
        base.update(self.varredura)
        return base

    def tique(self) -> str:
        inputs = self._ler()
        self.d._game_signal.evaluate(
            classify(**inputs),
            session_open=bool(inputs["session_open"]),
            appid=lc._o_appid_da_evidencia(inputs),
        )
        return str(self.d.display_authority)

    def abrir_o_jogo(self, appid: int, epoch: float, roupa: int) -> None:
        gp.vestir_a_roupa(self.d, roupa)
        assert set(self.roupas().values()) == {roupa}, "premissa: os pads vestem a roupa do jogo"
        self.varredura = {"appid_de_jogo_vivo": appid}
        assert self.tique() == "game"
        self.d._pad_travado_pelo_lancamento = (appid, epoch)

    def fechar_o_jogo(self, segundos_ate_o_proximo: float) -> None:
        self.varredura = {}
        assert self.tique() == "game", "premissa: a histerese segura o jogo que fechou"
        self.relogio.agora += segundos_ate_o_proximo

    def lancar(self, pasta: Path, appid: int, epoch: float) -> None:
        (pasta / "last_run").write_text(
            f"appid={appid}\nepoch={int(epoch)}\npid=4242\n", encoding="utf-8"
        )
        _processo(pasta, 4242, appid)

    def roupas(self) -> dict[str, int]:
        p1 = self.d._gamepad_device
        todas = {"p1": int(p1.product)}
        if self.mesa is not None:
            for chave, jogador in self.mesa._players.items():
                if jogador.vpad is not None:
                    todas[chave] = int(jogador.vpad.product)
        return todas


def _processo(pasta: Path, pid: int, appid: int, *, install: bool = False) -> None:
    extra = ["Install=1"] if install else []
    argv = ["/lar/.steam/ubuntu12_32/reaper", "SteamLaunch", f"AppId={appid}", *extra,
            "--", "/lar/jogo/jogo.exe"]
    (pasta / "proc" / str(pid)).mkdir()
    (pasta / "proc" / str(pid) / "cmdline").write_bytes("\0".join(argv).encode() + b"\0")


def _perfil(
    appid: int, flavor: MascaraDeGamepad = "dualsense", caminho: Any = None
) -> Profile:
    return Profile(
        name=f"jogo_{appid}",
        match=MatchCriteria(window_class=[f"steam_app_{appid}"]),
        priority=80,
        mode=ProfileModeConfig(kind="gamepad", gamepad_flavor=flavor, caminho=caminho),
    )


def _roupa_do_jogo_novo(monkeypatch: pytest.MonkeyPatch, roupa: int) -> None:
    monkeypatch.setattr(le, "roupa_gravada", lambda appid, base_dir=None, lido_ate=None: roupa)


def _arme(mesa: _Mesa, pasta: Path, *, depois_s: float = 10.0) -> dict[str, Any] | None:
    resultado: dict[str, Any] | None = le.arm_launch_profile(
        mesa.d, base_dir=pasta, now=float(EPOCH_B) + depois_s / 10
    )
    return resultado


def _linhas(diario: Any, evento: str) -> list[dict[str, Any]]:
    return [x for x in diario if x.get("event") == evento]


