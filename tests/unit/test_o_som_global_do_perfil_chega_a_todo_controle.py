"""O som e o microfone globais do perfil chegam a todo controle da mesa, e não só a um.

A seção `speaker` e a `mic` globais valem para todos os controles, como a luz e o gatilho. Sem
endereço, o backend escolhia o controle da fita ou o primário: só um recebia o volume, e qual
dependia da ordem de ligar. O volume do microfone ia à primeira fonte; o ganho, a ninguém.

A mesa é o backend do produto com handles de mentira (DualSense e Edge, cabo e rádio, P1 a P4, em
qualquer ordem, com e sem controle escolhido na fita); o applier é o do daemon.
"""
from __future__ import annotations

import itertools
from types import SimpleNamespace
from typing import Any

import pytest
from pydualsense.pydualsense import DSAudio, DSLight, DSTrigger

from hefesto_dualsense4unix.core import backend_pydualsense as bp
from hefesto_dualsense4unix.core import evdev_reader
from hefesto_dualsense4unix.daemon.lifecycle import Daemon
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.profiles import manager as mg
from hefesto_dualsense4unix.profiles.schema import (
    ControllerMicOverride,
    ControllerOverrides,
    MatchCriteria,
    Profile,
    ProfileMicConfig,
    ProfileSpeakerConfig,
)

MACS = ("AA:BB:CC:00:00:01", "AA:BB:CC:00:00:02", "AA:BB:CC:00:00:03", "AA:BB:CC:00:00:04")
UNIQS = tuple(m.replace(":", "").lower() for m in MACS)
MODELOS = {"dualsense": False, "edge": True}
VIAS = ("usb", "bt")


@pytest.fixture(autouse=True)
def _sem_os_nos_da_maquina(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(evdev_reader, "find_dualsense_evdev", lambda: None)


def _handle(via: str, edge: bool) -> SimpleNamespace:
    handle = SimpleNamespace(
        conType=SimpleNamespace(name="BT_31" if via == "bt" else "USB_01"),
        triggerL=DSTrigger(), triggerR=DSTrigger(), light=DSLight(), audio=DSAudio(),
        _raw_trigger_left=None, _raw_trigger_right=None, _output_muted=False,
        connected=True, is_edge=edge, _speaker_volume_pref=None,
    )
    handle.writeReport = lambda report: len(report)
    handle.set_audio_volumes = lambda **_kw: None
    return handle


def _mesa(
    pecas: list[tuple[int, str, bool]], escolhido: int | None
) -> tuple[bp.PyDualSenseController, dict[int, SimpleNamespace]]:
    ctl = bp.PyDualSenseController()
    handles = {i: _handle(via, edge) for i, via, edge in pecas}
    ctl._handles = {MACS[i]: handles[i] for i, _via, _edge in pecas}
    ctl._sysfs = {}
    ctl._primary_key = MACS[pecas[0][0]]
    ctl._output_target_key = None if escolhido is None else MACS[escolhido]
    return ctl, handles


def _gerente(
    ctl: bp.PyDualSenseController, perfis: dict[str, Profile], monkeypatch: pytest.MonkeyPatch
) -> mg.ProfileManager:
    monkeypatch.setattr(mg, "_o_perfil_lido", lambda nome: (perfis[nome], perfis[nome]))
    daemon = SimpleNamespace(controller=ctl)
    return mg.ProfileManager(
        controller=ctl,
        store=StateStore(),
        speaker_applier=lambda *a, **k: Daemon.apply_profile_speaker(daemon, *a, **k),
        mic_applier=lambda *a, **k: Daemon.apply_profile_mic(daemon, *a, **k),
    )


def _perfil(nome: str, volume: int, **extra: Any) -> Profile:
    return Profile(
        name=nome, match=MatchCriteria(window_class=[nome.lower()]), priority=10,
        speaker=ProfileSpeakerConfig(volume=volume), **extra,
    )


def _mesas_de_dois() -> list[Any]:
    casos = []
    for (ma, mb), (va, vb) in itertools.product(
        itertools.product(MODELOS, repeat=2), itertools.product(VIAS, repeat=2)
    ):
        for ordem in ("a_primeiro", "b_primeiro"):
            pecas = [(0, va, MODELOS[ma]), (1, vb, MODELOS[mb])]
            if ordem == "b_primeiro":
                pecas.reverse()
            for escolhido in (None, 0, 1):
                casos.append(pytest.param(
                    pecas, escolhido,
                    id=f"{ma}-{va}+{mb}-{vb}-{ordem}-fita_{escolhido}",
                ))
    return casos


@pytest.mark.parametrize(("pecas", "escolhido"), _mesas_de_dois())
def test_o_volume_global_chega_aos_dois_e_o_da_peca_vence(
    pecas: list[tuple[int, str, bool]], escolhido: int | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    perfis = {
        "Jogo": _perfil("Jogo", 120, controllers={
            UNIQS[1]: ControllerOverrides(speaker=ProfileSpeakerConfig(volume=40))}),
        "Outro": _perfil("Outro", 200),
    }
    ctl, handles = _mesa(pecas, escolhido)
    gerente = _gerente(ctl, perfis, monkeypatch)

    gerente.activate("Jogo", origin="autoswitch")
    assert handles[0]._speaker_volume_pref == 120
    assert handles[1]._speaker_volume_pref == 40

    gerente.activate("Outro", origin="autoswitch")
    assert handles[0]._speaker_volume_pref == 200
    assert handles[1]._speaker_volume_pref == 200, "o volume do perfil anterior ficou no B"


@pytest.mark.parametrize("ordem", ["p1_primeiro", "p4_primeiro"])
@pytest.mark.parametrize("escolhido", [None, 2])
def test_a_mesa_de_quatro_misturada_recebe_o_volume_global(
    ordem: str, escolhido: int | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    pecas = [(0, "usb", False), (1, "bt", True), (2, "bt", False), (3, "usb", True)]
    if ordem == "p4_primeiro":
        pecas.reverse()
    ctl, handles = _mesa(pecas, escolhido)
    gerente = _gerente(ctl, {"Jogo": _perfil("Jogo", 150)}, monkeypatch)
    relatorio: dict[str, str] = {}

    gerente.activate("Jogo", origin="autoswitch", relatorio=relatorio)

    assert {i: h._speaker_volume_pref for i, h in handles.items()} == dict.fromkeys(handles, 150)
    assert relatorio["speaker"] == "aplicado"


def test_o_controle_que_sai_nao_recebe_e_o_que_volta_recebe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctl, handles = _mesa([(0, "usb", False), (1, "bt", True)], None)
    gerente = _gerente(ctl, {"Jogo": _perfil("Jogo", 90)}, monkeypatch)
    ctl._handles[MACS[1]].connected = False

    gerente.activate("Jogo", origin="autoswitch")
    assert handles[0]._speaker_volume_pref == 90
    assert handles[1]._speaker_volume_pref is None

    volta = _handle("usb", True)
    ctl._handles[MACS[1]] = volta
    gerente.store.set_active_profile("Jogo")
    monkeypatch.setattr(mg, "load_profile", lambda _nome: _perfil("Jogo", 90))
    gerente.reapply_speaker_on_connect(UNIQS[1])
    assert volta._speaker_volume_pref == 90


def test_o_microfone_global_pede_o_volume_e_o_ganho_de_cada_controle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    volumes: dict[str, int] = {}
    ganhos: dict[str, int] = {}
    monkeypatch.setattr(
        mg.PEDIDOS_DO_VOLUME_DO_MIC, "pedir",
        lambda chave, pedido: volumes.__setitem__(pedido[2] or "", pedido[1]))
    monkeypatch.setattr(
        mg.PEDIDOS_DO_GANHO, "pedir", lambda chave, pedido: ganhos.__setitem__(chave, pedido))
    perfil = _perfil(
        "Jogo", 100,
        mic=ProfileMicConfig(button_toggles_system=False, volume=70, gain=50),
        controllers={UNIQS[1]: ControllerOverrides(mic=ControllerMicOverride(gain=20))},
    )
    ctl, _handles = _mesa([(1, "bt", True), (0, "usb", False)], 1)
    gerente = _gerente(ctl, {"Jogo": perfil}, monkeypatch)

    gerente.activate("Jogo", origin="autoswitch")

    assert volumes == {UNIQS[0]: 70, UNIQS[1]: 70}
    assert ganhos == {UNIQS[0]: 50, UNIQS[1]: 20}


def test_sem_a_lista_da_mesa_o_global_segue_sem_endereco(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chamadas: list[Any] = []
    gerente = mg.ProfileManager(
        controller=SimpleNamespace(),  # type: ignore[arg-type]
        store=StateStore(),
        speaker_applier=lambda volume, muted, **kw: chamadas.append(kw.get("uniq")) or "aplicado",
    )
    gerente.apply_speaker(_perfil("Jogo", 80))
    assert chamadas == [None]


SEM_ENDERECO = "/dev/hidraw97"


def _mesa_com_um_sem_endereco(
    primeiro: str, escolhido: str | None
) -> tuple[bp.PyDualSenseController, SimpleNamespace, SimpleNamespace]:
    com, sem = _handle("bt", False), _handle("usb", True)
    ctl = bp.PyDualSenseController()
    pares = [(MACS[0], com), (SEM_ENDERECO, sem)]
    if primeiro == "sem":
        pares.reverse()
    ctl._handles = dict(pares)
    ctl._sysfs = {}
    ctl._primary_key = pares[0][0]
    ctl._output_target_key = {None: None, "com": MACS[0], "sem": SEM_ENDERECO}[escolhido]
    return ctl, com, sem


def _o_sem_endereco_e_o_alvo(primeiro: str, escolhido: str | None) -> bool:
    return (escolhido or primeiro) == "sem"


def _sem_os_pedidos_do_mic(monkeypatch: pytest.MonkeyPatch) -> dict[str, int]:
    ganhos: dict[str, int] = {}
    monkeypatch.setattr(mg.PEDIDOS_DO_VOLUME_DO_MIC, "pedir", lambda chave, pedido: None)
    monkeypatch.setattr(
        mg.PEDIDOS_DO_GANHO, "pedir", lambda chave, pedido: ganhos.__setitem__(chave, pedido))
    return ganhos


def _jogo_com_a_peca() -> Profile:
    return _perfil(
        "Jogo", 120,
        mic=ProfileMicConfig(button_toggles_system=False, volume=70, gain=50),
        controllers={UNIQS[0]: ControllerOverrides(
            speaker=ProfileSpeakerConfig(volume=40), mic=ControllerMicOverride(gain=20))},
    )


@pytest.mark.parametrize("primeiro", ["com", "sem"])
@pytest.mark.parametrize("escolhido", [None, "com", "sem"])
def test_o_controle_sem_endereco_nao_perde_o_som_que_tinha(
    primeiro: str, escolhido: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    _sem_os_pedidos_do_mic(monkeypatch)
    ctl, com, sem = _mesa_com_um_sem_endereco(primeiro, escolhido)
    gerente = _gerente(ctl, {"Jogo": _jogo_com_a_peca()}, monkeypatch)

    gerente.activate("Jogo", origin="autoswitch")

    assert com._speaker_volume_pref == 40
    if _o_sem_endereco_e_o_alvo(primeiro, escolhido):
        assert sem._speaker_volume_pref == 120, "o controle sem endereço perdeu o volume do perfil"


@pytest.mark.parametrize("primeiro", ["com", "sem"])
@pytest.mark.parametrize("escolhido", [None, "com", "sem"])
def test_a_volta_da_mesa_com_um_sem_endereco_nao_pisa_a_peca(
    primeiro: str, escolhido: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio

    from hefesto_dualsense4unix.daemon import connection as cx

    ganhos = _sem_os_pedidos_do_mic(monkeypatch)
    monkeypatch.setattr(cx, "nascer_o_microfone_ao_conectar", lambda *_a, **_k: None)
    ctl, com, sem = _mesa_com_um_sem_endereco(primeiro, escolhido)
    perfil = _jogo_com_a_peca()
    monkeypatch.setattr(mg, "load_profile", lambda _nome: perfil)
    gerente = _gerente(ctl, {"Jogo": perfil}, monkeypatch)
    monkeypatch.setattr(mg.ProfileManager, "_mudo_do_controle", lambda _self, _uniq: None)
    gerente.store.set_active_profile("Jogo")
    daemon = SimpleNamespace(controller=ctl, store=gerente.store)
    daemon.apply_profile_speaker = lambda *a, **k: Daemon.apply_profile_speaker(daemon, *a, **k)
    daemon.apply_profile_mic = lambda *a, **k: Daemon.apply_profile_mic(daemon, *a, **k)

    async def _na_hora(funcao: Any) -> Any:
        return funcao()

    daemon._run_blocking = _na_hora

    asyncio.run(cx.reaplicar_som_em_todos_os_alvos(daemon))

    assert com._speaker_volume_pref == 40, "a volta da mesa pisou o volume da peça"
    assert ganhos[UNIQS[0]] == 20, "a volta da mesa pisou o ganho da peça"
    if _o_sem_endereco_e_o_alvo(primeiro, escolhido):
        assert sem._speaker_volume_pref == 120
