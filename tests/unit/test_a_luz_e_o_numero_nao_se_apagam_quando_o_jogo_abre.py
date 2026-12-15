from __future__ import annotations

import os
import pathlib
import select
import struct
from types import SimpleNamespace
from typing import Any

import pytest
from pydualsense.pydualsense import DSAudio, DSLight, DSTrigger

from hefesto_dualsense4unix.core import backend_pydualsense as bp
from hefesto_dualsense4unix.core import evdev_reader, external_leds
from hefesto_dualsense4unix.core.controller import OutputSpec
from hefesto_dualsense4unix.core.led_control import player_led_pattern
from hefesto_dualsense4unix.daemon.subsystems import gamepad
from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager
from hefesto_dualsense4unix.integrations import uhid_gamepad
from hefesto_dualsense4unix.integrations.uhid_gamepad import (
    _GAME_REPLICA_GRACE_S,
    HID_MAX_DESCRIPTOR_SIZE,
    UHID_CLOSE,
    UHID_OPEN,
    UHID_OUTPUT,
    UHID_START,
    UhidDualSense,
    _GadgetDoPad,
)
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.profiles.schema import Profile
from tests.unit.apoio_steam_no_fisico_01_o_jogo_ve_p1_a_p4 import P1 as M1
from tests.unit.apoio_steam_no_fisico_01_o_jogo_ve_p1_a_p4 import P2 as M2
from tests.unit.apoio_steam_no_fisico_01_o_jogo_ve_p1_a_p4 import P3 as M3
from tests.unit.apoio_steam_no_fisico_01_o_jogo_ve_p1_a_p4 import P4 as M4
from tests.unit.apoio_steam_no_fisico_01_o_jogo_ve_p1_a_p4 import nascimentos  # noqa: F401

JOGADORES = (1, 2, 3, 4)
MACS = {n: f"AA:BB:CC:00:00:0{n}" for n in JOGADORES}
UNIQS = {n: f"aabbcc00000{n}" for n in JOGADORES}
CORES = {1: (255, 255, 255), 2: (255, 0, 0), 3: (128, 0, 255), 4: (255, 128, 0)}
NENHUMA = (False, False, False, False, False)
PRODUTO = {"dualsense": 0x0CE6, "edge": 0x0DF2}
VIA_DA_MESA_MISTURADA = {1: "cabo", 2: "radio", 3: "cabo", 4: "radio"}
EXTENSAO = "extensao:imersao"


class _No:
    def __init__(self) -> None:
        self.cores: list[tuple[int, int, int]] = []
        self.numeros: list[tuple[bool, ...]] = []

    def set_rgb(self, r: int, g: int, b: int, verify: bool = False) -> bool:
        self.cores.append((r, g, b))
        return True

    def set_players(self, bits: tuple[bool, ...]) -> bool:
        self.numeros.append(tuple(bits))
        return True

    def invalidate_cache(self) -> None:
        return None


def _handle(via: str, produto: int = PRODUTO["dualsense"]) -> SimpleNamespace:
    handle = SimpleNamespace(
        triggerL=DSTrigger(), triggerR=DSTrigger(), light=DSLight(), audio=DSAudio(),
        _raw_trigger_left=None, _raw_trigger_right=None,
        is_edge=produto == PRODUTO["edge"], connected=True, escritos=[],
    )
    if via == "radio":
        handle.conType = SimpleNamespace(name="BT")
        handle.writeReport = handle.escritos.append
    return handle


@pytest.fixture(autouse=True)
def _sem_os_nos_de_entrada_da_maquina(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(evdev_reader, "find_dualsense_evdev", lambda: None)


@pytest.fixture
def registro(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    from hefesto_dualsense4unix.daemon.subsystems import identity as id_mod
    from hefesto_dualsense4unix.integrations import cor_do_plastico as cp
    from hefesto_dualsense4unix.utils import xdg_paths

    def config_de_mentira(ensure: bool = False) -> pathlib.Path:
        tmp_path.mkdir(parents=True, exist_ok=True)
        return tmp_path

    monkeypatch.setattr(xdg_paths, "config_dir", config_de_mentira)
    monkeypatch.setattr(id_mod, "_read_boot_id", lambda: "boot-da-luz")
    monkeypatch.setattr(
        cp, "ler_identidade_pelo_cabo",
        lambda uniq: cp.IdentidadeDeFabrica(serial="DUBLE01##########", cor=None))
    return id_mod.ControllerIdentityRegistry()


def _perfil_do_diario(jogadores: tuple[int, ...] = (1,), *, modo_da_luz: str | None = "personalizado"
                      ) -> Profile:
    return Profile.model_validate({
        "name": "Jogo do diário",
        "match": {"type": "criteria", "window_class": ["steam_app_1"]},
        "priority": 80,
        "triggers": {"left": {"mode": "Rigid", "params": [5, 200]},
                     "right": {"mode": "Rigid", "params": [5, 200]},
                     "modo": EXTENSAO},
        "leds": {"lightbar": [0, 0, 0], "player_leds": [False] * 5,
                 "lightbar_brightness": 1.0, "auto_player_colors": True,
                 "player_led_brightness": "fraco", "modo": modo_da_luz},
        "controllers": {
            UNIQS[n]: {"leds": {"lightbar": list(CORES[n]), "lightbar_para_o_numero": n,
                                "player_led_brightness": "forte"}}
            for n in jogadores
        },
        "controles_modo": "personalizado",
    })


class _Mesa:
    def __init__(self, registro: Any, jogadores: tuple[int, ...] = (1,),
                 vias: dict[int, str] | None = None, produto: int = PRODUTO["dualsense"]) -> None:
        from hefesto_dualsense4unix.daemon.subsystems import identity as id_mod

        self.sinal = SimpleNamespace(valor="daemon")
        self.ctl = bp.PyDualSenseController()
        self.nos = {n: _No() for n in jogadores}
        vias = vias or {}
        self.handles = {n: _handle(vias.get(n, "cabo"), produto) for n in jogadores}
        self.ctl._handles = {MACS[n]: self.handles[n] for n in jogadores}
        self.ctl._sysfs = {MACS[n]: self.nos[n] for n in jogadores}
        self.ctl._primary_key = MACS[jogadores[0]]
        self.ctl.set_game_authority_provider(lambda: self.sinal.valor)
        self.provider: Any = id_mod.make_auto_output_provider(registro)
        registro.sync_connected([UNIQS[n] for n in jogadores])
        registro.liberar_as_lampadas()
        self.ctl.set_auto_output_provider(self.provider)
        self.daemon = SimpleNamespace(
            controller=self.ctl, identity_registry=registro, display_authority="daemon",
            sinal=self.sinal)

    def autoridade(self, para: str) -> None:
        self.sinal.valor = para
        self.daemon.display_authority = para

    def lancar(self, perfil: Profile) -> None:
        ProfileManager(controller=self.ctl).apply(perfil, origin="launch")

    def o_jogo_acende(self, bits: tuple[bool, ...], n: int = 1) -> None:
        gamepad.apply_game_player_leds(self.daemon, bits, target_uniq=MACS[n])  # type: ignore[arg-type]

    def resolvido(self, n: int = 1) -> bp._DesiredOutput:
        with self.ctl._io_lock:
            return self.ctl._merged_desired_for_key(MACS[n])

    def numero(self, n: int = 1) -> tuple[bool, ...]:
        return player_led_pattern(int(self.provider.numero_do_slot(UNIQS[n])))


def _o_que_o_controle_mostra(mesa: _Mesa, n: int = 1) -> tuple[Any, Any]:
    r = mesa.resolvido(n)
    return r.led, r.player_leds


def test_a_sequencia_do_diario_deixa_a_cor_e_o_numero_do_controle(registro: Any) -> None:
    mesa = _Mesa(registro)
    mesa.lancar(_perfil_do_diario())
    assert _o_que_o_controle_mostra(mesa) == (CORES[1], player_led_pattern(1))

    mesa.autoridade("game")
    marca = len(mesa.nos[1].numeros)
    mesa.o_jogo_acende(NENHUMA)
    assert _o_que_o_controle_mostra(mesa) == (CORES[1], player_led_pattern(1))
    mesa.autoridade("daemon")
    mesa.ctl.reassert_resolved_outputs()
    mesa.autoridade("game")
    mesa.ctl.reassert_resolved_outputs()
    assert NENHUMA not in mesa.nos[1].numeros[marca:]
    mesa.lancar(_perfil_do_diario())

    assert _o_que_o_controle_mostra(mesa) == (CORES[1], player_led_pattern(1))
    assert mesa.nos[1].numeros[-1] == player_led_pattern(1)
    assert mesa.nos[1].cores[-1] == CORES[1]
    assert UNIQS[1] not in mesa.ctl._game_output_by_uniq


def test_o_zero_com_o_hefesto_na_autoridade_nao_fica_retido(registro: Any) -> None:
    mesa = _Mesa(registro)
    mesa.lancar(_perfil_do_diario())

    mesa.o_jogo_acende(NENHUMA)

    assert UNIQS[1] not in mesa.ctl._retained_game_outputs
    mesa.autoridade("game")
    mesa.ctl.replay_retained_game_outputs()
    assert _o_que_o_controle_mostra(mesa) == (CORES[1], player_led_pattern(1))


def test_o_numero_que_o_jogo_escreve_nao_vence_o_da_tela_e_o_zero_depois_nao_o_apaga(
    registro: Any,
) -> None:
    mesa = _Mesa(registro)
    mesa.lancar(_perfil_do_diario())
    mesa.autoridade("game")
    marca = len(mesa.nos[1].numeros)

    mesa.o_jogo_acende(player_led_pattern(2))
    assert mesa.resolvido().player_leds == player_led_pattern(1), "o jogo venceu o número da tela"
    mesa.o_jogo_acende(NENHUMA)
    mesa.ctl.reassert_resolved_outputs()

    assert mesa.resolvido().player_leds == player_led_pattern(1)
    assert mesa.nos[1].numeros[-1] == player_led_pattern(1)
    assert NENHUMA not in mesa.nos[1].numeros[marca:]


def test_o_modo_da_extensao_sem_a_extensao_acende_a_luz_do_controle(
    registro: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.mods import porta

    monkeypatch.setattr(porta, "extensoes_vivas", lambda: frozenset())
    mesa = _Mesa(registro)
    mesa.autoridade("game")
    mesa.lancar(_perfil_do_diario(modo_da_luz=EXTENSAO))

    assert _o_que_o_controle_mostra(mesa) == (CORES[1], player_led_pattern(1))


def test_a_extensao_viva_e_dona_da_luz_pinta_a_barra_e_nunca_o_escuro(
    registro: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.mods import porta

    monkeypatch.setattr(porta, "extensoes_vivas", lambda: frozenset({"imersao"}))
    mesa = _Mesa(registro)
    mesa.autoridade("game")
    mesa.lancar(_perfil_do_diario(modo_da_luz=EXTENSAO))

    led, numero = _o_que_o_controle_mostra(mesa)
    assert led not in (None, (0, 0, 0))
    assert numero == player_led_pattern(1)
    mesa.ctl.apply_extension_output_for(MACS[1], OutputSpec(led=(0, 200, 0)))
    assert _o_que_o_controle_mostra(mesa) == ((0, 200, 0), player_led_pattern(1))


def _report_do_jogo(bits: tuple[bool, ...], cor: tuple[int, int, int]) -> bytes:
    corpo = bytearray(47)
    corpo[1] = uhid_gamepad._PLAYER_INDICATOR_CONTROL_ENABLE | uhid_gamepad._LIGHTBAR_CONTROL_ENABLE
    corpo[43] = sum(1 << i for i, b in enumerate(bits) if b)
    corpo[44:47] = bytes(cor)
    return bytes([0x02]) + bytes(corpo)


class _Relogio:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


def _pad_em_sessao(mesa: _Mesa, player: int, modo: str, caminho: str) -> UhidDualSense:
    relogio = _Relogio()
    ralos = (gamepad.make_primary_replica_sinks(mesa.daemon)
             if player == 1 else CoopManager(mesa.daemon)._make_player_replica_sinks(MACS[player]))
    pad = UhidDualSense(player=player, identity=MACS[player], product=PRODUTO[modo],
                        time_fn=relogio, sleep_fn=lambda _s: None, **ralos)
    if caminho == "gadget":
        pad._gadget = _GadgetDoPad(cliente=None, fd=-1, gadget="g", serial=f"hefesto-pad-{player}")
    pad._handle_event(struct.pack("<I", UHID_START))
    pad._handle_event(struct.pack("<I", UHID_OPEN))
    relogio.t = _GAME_REPLICA_GRACE_S + 0.5
    return pad


def _o_jogo_escreve(pad: UhidDualSense, caminho: str, report: bytes) -> None:
    if caminho == "uhid":
        pad._handle_event(
            struct.pack("<I", UHID_OUTPUT)
            + report.ljust(HID_MAX_DESCRIPTOR_SIZE, b"\0")[:HID_MAX_DESCRIPTOR_SIZE]
            + struct.pack("<HB", len(report), 1))
        return
    leitura, escrita = os.pipe()
    try:
        os.set_blocking(leitura, False)
        os.write(escrita, report)
        uhid_gamepad._drenar_o_gadget(pad, leitura, select.POLLIN)
    finally:
        os.close(leitura)
        os.close(escrita)


@pytest.mark.parametrize("caminho", ["uhid", "gadget"])
@pytest.mark.parametrize("modo", ["dualsense", "edge"])
@pytest.mark.parametrize("aparelho", ["dualsense", "edge"])
def test_quatro_controles_no_cabo_e_no_radio_seguem_cada_um_com_o_seu(
    registro: Any, aparelho: str, modo: str, caminho: str
) -> None:
    mesa = _Mesa(registro, JOGADORES, VIA_DA_MESA_MISTURADA, PRODUTO[aparelho])
    mesa.lancar(_perfil_do_diario(JOGADORES))
    mesa.autoridade("game")
    pads = {n: _pad_em_sessao(mesa, n, modo, caminho) for n in JOGADORES}
    marcas = {n: len(mesa.nos[n].numeros) for n in JOGADORES}

    for pad in pads.values():
        _o_jogo_escreve(pad, caminho, _report_do_jogo(NENHUMA, (0, 0, 0)))
    mesa.ctl.reassert_resolved_outputs()

    for n in JOGADORES:
        assert _o_que_o_controle_mostra(mesa, n) == (CORES[n], mesa.numero(n)), n
        assert NENHUMA not in mesa.nos[n].numeros[marcas[n]:], n
        if VIA_DA_MESA_MISTURADA[n] == "radio":
            assert mesa.handles[n]._quadro_da_luz[1] == mesa.numero(n), n
    assert len({mesa.numero(n) for n in JOGADORES}) == 4
    for pad in pads.values():
        pad._handle_event(struct.pack("<I", UHID_CLOSE))
    for n in JOGADORES:
        assert _o_que_o_controle_mostra(mesa, n) == (CORES[n], mesa.numero(n)), n


def test_o_controle_sai_e_volta_com_o_jogo_aberto_e_o_jogo_reabre(registro: Any) -> None:
    mesa = _Mesa(registro, (1, 2), {1: "cabo", 2: "radio"})
    mesa.lancar(_perfil_do_diario((1, 2)))
    mesa.autoridade("game")
    marcas = {n: len(mesa.nos[n].numeros) for n in (1, 2)}

    handle, no = mesa.ctl._handles.pop(MACS[2]), mesa.ctl._sysfs.pop(MACS[2])
    mesa.o_jogo_acende(NENHUMA, 2)
    mesa.ctl._handles[MACS[2]], mesa.ctl._sysfs[MACS[2]] = handle, no
    mesa.ctl.reassert_resolved_outputs()
    assert _o_que_o_controle_mostra(mesa, 2) == (CORES[2], mesa.numero(2))

    for _vez in range(2):
        pad = _pad_em_sessao(mesa, 1, "dualsense", "uhid")
        _o_jogo_escreve(pad, "uhid", _report_do_jogo(NENHUMA, (0, 0, 0)))
        assert _o_que_o_controle_mostra(mesa, 1) == (CORES[1], mesa.numero(1))
        pad._handle_event(struct.pack("<I", UHID_CLOSE))
        assert _o_que_o_controle_mostra(mesa, 1) == (CORES[1], mesa.numero(1))
    assert NENHUMA not in mesa.nos[1].numeros[marcas[1]:]
    assert NENHUMA not in mesa.nos[2].numeros[marcas[2]:]


def test_o_controle_de_fora_nao_recebe_o_numero_do_jogo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    escritos: list[Any] = []
    monkeypatch.setattr(external_leds, "hidraw_do_uniq", lambda _u: "/dev/hidraw99", raising=False)
    monkeypatch.setattr(external_leds, "luzes_do_externo", lambda *_a: ["luz"], raising=False)
    monkeypatch.setattr(external_leds, "retrato_das_luzes", lambda _c: {}, raising=False)
    monkeypatch.setattr(external_leds, "resolve_external_leds", lambda *_a: ("nintendo", "x"))
    monkeypatch.setattr(external_leds, "apply_player_number", lambda *a, **_k: escritos.append(a))
    monkeypatch.setattr(external_leds, "_set_brightness", lambda *a, **_k: escritos.append(a))
    daemon = SimpleNamespace(controller=SimpleNamespace(), display_authority="game")

    gamepad.apply_game_player_leds(daemon, player_led_pattern(2), target_uniq=MACS[2])
    gamepad.apply_game_player_leds(daemon, NENHUMA, target_uniq=MACS[2])

    assert escritos == [], "o número do jogo acendeu o controle de fora"


def _a_autoridade_cruza_a_borda(mesa: _Mesa, para: str) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.game_signal import GameSignal

    anterior = mesa.sinal.valor
    mesa.autoridade(para)
    GameSignal().na_borda(mesa.daemon, anterior, para)


AUTOMATICO = "automatico"
COR_DO_JOGO = (0, 200, 0)


@pytest.mark.parametrize("vias", [(("cabo", "radio")), (("radio", "cabo"))])
def test_a_barra_preta_do_jogo_que_saiu_nao_vence_no_jogo_seguinte(
    registro: Any, vias: tuple[str, str]
) -> None:
    mesa = _Mesa(registro, (1, 2), {1: vias[0], 2: vias[1]})
    mesa.lancar(_perfil_do_diario((1, 2), modo_da_luz=AUTOMATICO))
    _a_autoridade_cruza_a_borda(mesa, "game")
    da_tela = {n: mesa.resolvido(n).led for n in (1, 2)}
    for n in (1, 2):
        mesa.ctl.set_game_output_for(MACS[n], led=COR_DO_JOGO)
        mesa.ctl.set_game_output_for(MACS[n], led=(0, 0, 0))
        mesa.o_jogo_acende(NENHUMA, n)
        assert mesa.resolvido(n).led == (0, 0, 0), n

    _a_autoridade_cruza_a_borda(mesa, "daemon")
    _a_autoridade_cruza_a_borda(mesa, "game")
    mesa.lancar(_perfil_do_diario((1, 2), modo_da_luz=AUTOMATICO))

    for n in (1, 2):
        assert _o_que_o_controle_mostra(mesa, n) == (da_tela[n], mesa.numero(n)), n
        assert mesa.nos[n].cores[-1] == da_tela[n], n
        assert UNIQS[n] not in mesa.ctl._game_output_by_uniq, n
        assert UNIQS[n] not in mesa.ctl._jogo_provou_a_luz, n
    mesa.ctl.set_game_output_for(MACS[1], led=(0, 0, 0))
    assert mesa.resolvido(1).led == da_tela[1]


def test_o_jogo_aberto_segue_mandando_na_barra_que_pintou(registro: Any) -> None:
    mesa = _Mesa(registro)
    mesa.lancar(_perfil_do_diario(modo_da_luz=AUTOMATICO))
    _a_autoridade_cruza_a_borda(mesa, "game")
    mesa.ctl.set_game_output_for(MACS[1], led=COR_DO_JOGO)
    mesa.lancar(_perfil_do_diario(modo_da_luz=AUTOMATICO))

    assert mesa.resolvido().led == COR_DO_JOGO
    assert UNIQS[1] in mesa.ctl._jogo_provou_a_luz


PALETA_DO_SDL = ((0, 0, 64), (64, 0, 0), (0, 64, 0), (32, 0, 32))


def _o_jogo_pinta(pad: UhidDualSense, caminho: str, cor: tuple[int, int, int]) -> None:
    pad.time_fn.t += 1.0  # type: ignore[attr-defined]
    _o_jogo_escreve(pad, caminho, _report_do_jogo(NENHUMA, cor))
    pad._flush_replicas()


@pytest.mark.parametrize("modo_da_luz", [AUTOMATICO, "personalizado"])
@pytest.mark.parametrize("caminho", ["uhid", "gadget"])
def test_a_cor_automatica_do_sdl_e_o_preto_depois_nao_apagam_a_barra(
    registro: Any, caminho: str, modo_da_luz: str
) -> None:
    mesa = _Mesa(registro, JOGADORES, VIA_DA_MESA_MISTURADA)
    mesa.lancar(_perfil_do_diario(JOGADORES, modo_da_luz=modo_da_luz))
    mesa.autoridade("game")
    da_tela = {n: mesa.resolvido(n).led for n in JOGADORES}
    pads = {n: _pad_em_sessao(mesa, n, "dualsense", caminho) for n in JOGADORES}

    import structlog

    with structlog.testing.capture_logs() as linhas:
        for n, pad in pads.items():
            _o_jogo_pinta(pad, caminho, PALETA_DO_SDL[n - 1])
            _o_jogo_pinta(pad, caminho, (0, 0, 0))
    mesa.ctl.reassert_resolved_outputs()

    esperado = "cor_automatica_do_sdl" if modo_da_luz == AUTOMATICO else "a_tela_manda_na_luz"
    chegou = {(x["uniq"], x["cor"]): x["veredito"] for x in linhas if x["event"] == "luz_de_fora"}
    for n in JOGADORES:
        assert chegou[(UNIQS[n], PALETA_DO_SDL[n - 1])] == esperado, n
        assert (UNIQS[n], (0, 0, 0)) in chegou, n
    for n in JOGADORES:
        assert da_tela[n] not in (None, (0, 0, 0)), n
        assert mesa.resolvido(n).led == da_tela[n], n
        assert mesa.nos[n].cores[-1] == da_tela[n], n
        assert UNIQS[n] not in mesa.ctl._jogo_provou_a_luz, n


@pytest.mark.parametrize("vias", [(("cabo", "radio")), (("radio", "cabo"))])
def test_so_o_modo_automatico_deixa_o_jogo_mudar_a_barra(
    registro: Any, vias: tuple[str, str]
) -> None:
    mesa = _Mesa(registro, (1, 2), {1: vias[0], 2: vias[1]})
    mesa.lancar(_perfil_do_diario((1, 2)))
    mesa.autoridade("game")
    pad = _pad_em_sessao(mesa, 2, "dualsense", "uhid")

    mesa.ctl.set_game_output_for(MACS[1], led=COR_DO_JOGO)
    _o_jogo_pinta(pad, "uhid", COR_DO_JOGO)
    for n in (1, 2):
        assert mesa.resolvido(n).led == CORES[n], n
        assert mesa.nos[n].cores[-1] == CORES[n], n

    mesa.lancar(_perfil_do_diario((1, 2), modo_da_luz=AUTOMATICO))
    outra = (0, 0, 200)
    mesa.ctl.set_game_output_for(MACS[1], led=outra)
    _o_jogo_pinta(pad, "uhid", outra)
    for n in (1, 2):
        assert mesa.resolvido(n).led == outra, n
    _o_jogo_pinta(pad, "uhid", (0, 0, 0))
    assert mesa.resolvido(2).led == (0, 0, 0)

    mesa.lancar(_perfil_do_diario((1, 2)))
    for n in (1, 2):
        assert mesa.resolvido(n).led == CORES[n], n
        assert mesa.nos[n].cores[-1] == CORES[n], n


def test_a_extensao_ligada_na_tela_pinta_e_o_jogo_nao_cobre(
    registro: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.mods import porta

    monkeypatch.setattr(porta, "extensoes_vivas", lambda: frozenset({"imersao"}))
    mesa = _Mesa(registro)
    mesa.autoridade("game")
    mesa.lancar(_perfil_do_diario(modo_da_luz=EXTENSAO))

    for cor in (PALETA_DO_SDL[0], COR_DO_JOGO, (0, 0, 0)):
        mesa.ctl.set_game_output_for(MACS[1], led=cor)
    assert getattr(mesa.ctl._game_output_by_uniq.get(UNIQS[1]), "led", None) is None
    mesa.ctl.apply_extension_output_for(MACS[1], OutputSpec(led=(10, 20, 30)))
    mesa.ctl.set_game_output_for(MACS[1], led=COR_DO_JOGO)
    assert _o_que_o_controle_mostra(mesa) == ((10, 20, 30), player_led_pattern(1))


def test_a_luz_do_proprio_hefesto_pinta_em_todo_modo_e_nao_prova_o_jogo(
    registro: Any,
) -> None:
    mesa = _Mesa(registro)
    mesa.lancar(_perfil_do_diario())
    mesa.autoridade("game")

    mesa.ctl.set_game_output_for(MACS[1], led=(250, 250, 250), de_fora=False)

    assert mesa.resolvido().led == (250, 250, 250)
    assert UNIQS[1] not in mesa.ctl._jogo_provou_a_luz


def test_toda_luz_de_fora_vai_ao_diario_com_teto(registro: Any) -> None:
    import structlog

    mesa = _Mesa(registro, (1, 2))
    mesa.lancar(_perfil_do_diario((1, 2), modo_da_luz=AUTOMATICO))
    mesa.autoridade("game")
    with structlog.testing.capture_logs() as linhas:
        mesa.ctl.set_game_output_for(MACS[1], led=PALETA_DO_SDL[0])
        mesa.ctl.set_game_output_for(MACS[1], led=PALETA_DO_SDL[0])
        mesa.ctl.set_game_output_for(MACS[2], led=COR_DO_JOGO)
        mesa.ctl.set_game_output_for(MACS[2], led=(0, 0, 0))
        for vez in range(20):
            mesa.ctl.set_game_output_for(MACS[2], led=(vez, 100, 100))
    luz = [(x["uniq"], x["cor"], x["veredito"]) for x in linhas if x["event"] == "luz_de_fora"]

    assert luz[:2] == [(UNIQS[1], PALETA_DO_SDL[0], "cor_automatica_do_sdl"),
                       (UNIQS[2], COR_DO_JOGO, "aceita")]
    assert len([u for u, _c, _v in luz if u == UNIQS[2]]) == bp.TETO_DO_DIARIO_DA_LUZ


def test_o_rgb_do_dsx_so_vale_no_modo_automatico(registro: Any) -> None:
    mesa = _Mesa(registro, (1, 2))
    mesa.lancar(_perfil_do_diario((1, 2)))
    assert mesa.ctl.a_luz_de_fora_vale(MACS[1], COR_DO_JOGO) is False
    assert mesa.ctl.a_luz_de_fora_vale(None, COR_DO_JOGO) is False
    mesa.lancar(_perfil_do_diario((1, 2), modo_da_luz=AUTOMATICO))
    assert mesa.ctl.a_luz_de_fora_vale(MACS[2], COR_DO_JOGO) is True


def test_sem_modo_escrito_a_cor_de_um_controle_e_o_personalizado_que_a_tela_mostra(
    registro: Any,
) -> None:
    from hefesto_dualsense4unix.interface.pacotes.a04_iluminacao import modo_da_luz_do_perfil

    com_cor = _perfil_do_diario((1, 2), modo_da_luz=None)
    sem_cor = _perfil_do_diario((), modo_da_luz=None)
    assert modo_da_luz_do_perfil(com_cor.model_dump(mode="json")) == "personalizado"
    assert modo_da_luz_do_perfil(sem_cor.model_dump(mode="json")) == AUTOMATICO

    mesa = _Mesa(registro, (1, 2))
    mesa.lancar(com_cor)
    mesa.autoridade("game")
    for n in (1, 2):
        mesa.ctl.set_game_output_for(MACS[n], led=COR_DO_JOGO)
        assert mesa.resolvido(n).led == CORES[n], n

    mesa.lancar(sem_cor)
    for n in (1, 2):
        mesa.ctl.set_game_output_for(MACS[n], led=COR_DO_JOGO)
        assert mesa.resolvido(n).led == COR_DO_JOGO, n


def test_com_a_autoridade_desconhecida_nada_de_fora_pinta_e_o_jogo_que_abre_reaplica(
    registro: Any,
) -> None:
    import threading

    cor_de_fora = (0, 120, 200)
    for reinicio in range(3):
        mesa = _Mesa(registro, JOGADORES, VIA_DA_MESA_MISTURADA)
        mesa.lancar(_perfil_do_diario(JOGADORES, modo_da_luz=AUTOMATICO))
        mesa.autoridade("unknown")
        da_tela = {n: mesa.resolvido(n).led for n in JOGADORES}
        mesa.ctl._quem_segura_o_pad = lambda: {}
        mesa.ctl._fio_dos_autores = threading.Thread()
        for n in JOGADORES:
            mesa.ctl.set_game_output_for(MACS[n], led=cor_de_fora)
        mesa.ctl.reassert_resolved_outputs()
        for n in JOGADORES:
            assert da_tela[n] not in (None, cor_de_fora), (reinicio, n)
            assert mesa.resolvido(n).led == da_tela[n], (reinicio, n)
            assert mesa.nos[n].cores[-1] == da_tela[n], (reinicio, n)
            assert UNIQS[n] not in mesa.ctl._jogo_provou_a_luz, (reinicio, n)

    mesa.ctl._jogo_por_alvo = {UNIQS[n]: (500, "Jogo.exe") for n in JOGADORES}
    _a_autoridade_cruza_a_borda(mesa, "game")
    for n in JOGADORES:
        assert mesa.resolvido(n).led == cor_de_fora, n


@pytest.mark.parametrize("autoridade", ["game", "automatico", "daemon"])
@pytest.mark.parametrize("escrito", [{M2: 1}, {M2: 3}, {M1: 2, M2: 1}, {M3: 4, M4: 3}])
def test_o_numero_que_o_jogo_escreve_so_vai_ao_diario(
    nascimentos: list[str], monkeypatch: pytest.MonkeyPatch,
    autoridade: str, escrito: dict[str, int],
) -> None:
    import structlog

    from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
    from tests.unit.apoio_o_numero_do_jogo_vira_o_do_hefesto import (
        _daemon as _daemon_do_coop,
    )
    from tests.unit.apoio_o_numero_do_jogo_vira_o_do_hefesto import (
        _Registro as _RegistroDoCoop,
    )

    trocas: list[tuple[Any, ...]] = []

    def _anotar(*args: Any, **_kw: Any) -> dict[str, int]:
        trocas.append(args)
        return {}

    monkeypatch.setattr(IpcHandlersMixin, "_set_number_locked", staticmethod(_anotar))
    monkeypatch.setattr(
        "hefesto_dualsense4unix.daemon.connection.armar_gatilho_da_cor_por_evento",
        lambda _d, _e: None,
    )
    reg = _RegistroDoCoop()
    daemon = _daemon_do_coop(reg)
    gerente = CoopManager(daemon)
    daemon._coop_manager = gerente
    gerente.sync()
    daemon.display_authority = autoridade
    antes = dict(reg.numeros)

    with structlog.testing.capture_logs() as registros:
        for _ in range(3):
            for mac, numero in escrito.items():
                gamepad.apply_game_player_leds(daemon, player_led_pattern(numero), target_uniq=mac)
            gerente.sync(force=True)

    assert trocas == [], f"o número do jogo trocou o da tela: {trocas}"
    assert reg.numeros == antes
    eventos = [r["event"] for r in registros]
    assert "o_numero_que_o_jogo_escreveu" in eventos
    assert "o_numero_do_jogo_adotado" not in eventos


def test_so_o_pedido_da_tela_troca_o_numero_no_servico() -> None:
    servico = pathlib.Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix" / "daemon"
    quem_troca = sorted(
        str(f.relative_to(servico)) for f in servico.rglob("*.py")
        if "_set_number_locked" in f.read_text(encoding="utf-8")
    )
    assert quem_troca == ["ipc_handlers.py"], quem_troca
