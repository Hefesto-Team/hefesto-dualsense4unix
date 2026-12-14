from __future__ import annotations

import faulthandler
import asyncio
import json
import os
import threading
import time
from collections.abc import Awaitable
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
from hefesto_dualsense4unix.daemon.subsystems import autoswitch as sub_autoswitch
from hefesto_dualsense4unix.daemon.subsystems.bt_mic import (
    BtMicSubsystem,
    RegistroDePedidosDeCanal,
)
from hefesto_dualsense4unix.daemon.subsystems.vigia_do_laco import VigiaDoLaco
from hefesto_dualsense4unix.integrations import canal_do_microfone, virtual_pad, window_detect
from hefesto_dualsense4unix.integrations import dualsense_bt_audio as entrada
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.manager import FIO_DO_PERFIL
from hefesto_dualsense4unix.profiles.schema import MatchAny, Profile
from hefesto_dualsense4unix.testing import FakeController
from hefesto_dualsense4unix.utils import escrita_inteira
from hefesto_dualsense4unix.utils.xdg_paths import ipc_socket_path
from tests.unit.apoio_o_jogo_seguinte_veste_a_propria_roupa import _Pad

BATIDA_S = 0.010
DEMORA_S = 0.5
TETO_DO_VAO_S = 0.10
TETO_DO_LACO_REAL_S = 0.15
PRAZO_DA_SUBIDA_S = 15.0
PRAZO_DA_FILA_S = 30.0
FSYNC_S = 0.3
UNIQ = "aabbcc0000a4"
_FSYNC = os.fsync


async def _maior_vao(corrotina: Awaitable[Any]) -> tuple[float, Any]:
    laco = asyncio.get_running_loop()
    maior = [0.0]

    async def _bater() -> None:
        anterior = laco.time()
        while True:
            await asyncio.sleep(BATIDA_S)
            agora = laco.time()
            maior[0] = max(maior[0], agora - anterior - BATIDA_S)
            anterior = agora

    batida = asyncio.create_task(_bater())
    await asyncio.sleep(BATIDA_S * 3)
    try:
        resultado = await corrotina
        await asyncio.sleep(BATIDA_S * 3)
    finally:
        batida.cancel()
    return maior[0], resultado


class _XlibFrio:
    backend_name = "xlib"

    def __init__(self) -> None:
        self.fios: list[str] = []
        self._conectou = False

    def __call__(self) -> dict[str, Any]:
        self.fios.append(threading.current_thread().name)
        time.sleep(DEMORA_S)
        self._conectou = True
        return {"wm_class": "unknown"}

    def conexao_provada(self) -> bool:
        return self._conectou


@pytest.fixture
def daemon(monkeypatch: pytest.MonkeyPatch) -> Daemon:
    monkeypatch.setenv("HEFESTO_DUALSENSE4UNIX_NO_WINDOW_DETECT", "1")
    monkeypatch.setattr(sub_autoswitch, "_ensure_display_env", lambda: None)
    return Daemon(
        controller=FakeController(),
        config=DaemonConfig(  # type: ignore[arg-type]
            poll_hz=120, ipc_enabled=False, udp_enabled=False, autoswitch_enabled=True,
        ),
    )


async def test_a_subida_do_autoswitch_nao_espera_o_xlib_conectar(
    daemon: Daemon, monkeypatch: pytest.MonkeyPatch
) -> None:
    leitor = _XlibFrio()
    monkeypatch.setattr(window_detect, "build_window_reader", lambda: leitor)

    vao, _ = await _maior_vao(sub_autoswitch.start_autoswitch(daemon))

    assert vao < TETO_DO_VAO_S, f"o laço parou {vao * 1000:.0f} ms na subida do autoswitch"
    assert leitor.fios, "a prova da conexão não rodou"
    assert threading.main_thread().name not in leitor.fios, "o Xlib conectou no fio do laço"
    assert daemon.store._window_detect_backend == "xlib"
    assert daemon.store._window_detect_healthy is True, "a prova voltou e o healthy não chegou"


class _PactlLento:
    def __init__(self) -> None:
        self.comandos: list[tuple[str, ...]] = []
        self.fios: list[str] = []

    def __call__(self, argv: list[str]) -> str | None:
        self.comandos.append(tuple(argv))
        self.fios.append(threading.current_thread().name)
        time.sleep(DEMORA_S)
        return ""


class _PontesDoRadio:
    def __init__(self, pactl: _PactlLento) -> None:
        self._pactl = pactl

    def parar(self) -> None:
        self._pactl(["pactl", "unload-module", "78"])


class _FilhoLento:
    pid = 77

    def __init__(self, pactl: _PactlLento) -> None:
        self._pactl = pactl
        self.codigo: int | None = None

    def poll(self) -> int | None:
        return self.codigo

    def terminate(self) -> None:
        self._pactl(["kill", str(self.pid)])
        self.codigo = 0

    def wait(self, timeout: float | None = None) -> int:
        return 0


@pytest.fixture
def canal_do_cabo(monkeypatch: pytest.MonkeyPatch) -> _PactlLento:
    pactl = _PactlLento()
    monkeypatch.setattr(entrada, "pactl_mudo", lambda: False)
    source = entrada.SourceVirtualPipeWire(
        nome="hefesto_mic_teste", descricao="Microfone do teste", runner=pactl
    )
    source._processo = _FilhoLento(pactl)
    monkeypatch.setitem(canal_do_microfone._DE_PE, UNIQ, source)
    return pactl


async def test_a_parada_do_microfone_nao_espera_o_pactl(canal_do_cabo: _PactlLento) -> None:
    subsistema = BtMicSubsystem(registro=RegistroDePedidosDeCanal())
    subsistema._canais_do_cabo[UNIQ] = "hefesto_mic_teste"
    subsistema._gerenciador = _PontesDoRadio(canal_do_cabo)

    vao, _ = await _maior_vao(subsistema.stop())

    assert vao < TETO_DO_VAO_S, f"o laço parou {vao * 1000:.0f} ms na parada do microfone"
    assert ("kill", "77") in canal_do_cabo.comandos, canal_do_cabo.comandos
    assert ("pactl", "unload-module", "78") in canal_do_cabo.comandos, canal_do_cabo.comandos
    assert threading.main_thread().name not in canal_do_cabo.fios, "o pactl rodou no laço"
    assert UNIQ not in canal_do_microfone._DE_PE
    assert not subsistema._canais_do_cabo


async def test_a_parada_que_passa_do_prazo_segue_sem_prender_o_laco(
    canal_do_cabo: _PactlLento, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.daemon.subsystems import bt_mic

    monkeypatch.setattr(bt_mic, "PRAZO_DA_PARADA_S", DEMORA_S / 5)
    subsistema = BtMicSubsystem(registro=RegistroDePedidosDeCanal())
    subsistema._canais_do_cabo[UNIQ] = "hefesto_mic_teste"

    comeco = time.monotonic()
    vao, _ = await _maior_vao(subsistema.stop())

    assert time.monotonic() - comeco < DEMORA_S, "a parada esperou além do prazo"
    assert vao < TETO_DO_VAO_S, f"o laço parou {vao * 1000:.0f} ms"
    await asyncio.sleep(DEMORA_S * 1.5)
    assert ("kill", "77") in canal_do_cabo.comandos, "o fio desistiu de parar o filho"


def _a_funcao_que_prende_o_laco() -> None:
    time.sleep(0.45)


def _o_fio_que_espera_ao_lado(soltar: threading.Event) -> None:
    soltar.wait(5)


async def test_a_parada_vai_ao_diario_com_a_hora_e_a_pilha_do_laco(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sem_a_trava: list[object] = []
    monkeypatch.setattr(
        faulthandler, "dump_traceback_later", lambda *a, **_k: sem_a_trava.append(a))
    soltar = threading.Event()
    ao_lado = threading.Thread(target=_o_fio_que_espera_ao_lado, args=(soltar,), daemon=True)
    ao_lado.start()
    avisos: list[tuple[str, dict[str, Any]]] = []
    arquivo = tmp_path / "pilhas"
    with arquivo.open("a", encoding="utf-8") as saida:
        vigia = VigiaDoLaco(
            limite_s=0.2, passo_s=0.02, avisar=lambda evento, **c: avisos.append((evento, c)),
            saida=saida,
        )
        vigia.ligar()
        try:
            await asyncio.sleep(0.1)
            _a_funcao_que_prende_o_laco()
            await asyncio.sleep(0.15)
        finally:
            vigia.desligar()
            soltar.set()
            ao_lado.join(2)
    escrito = arquivo.read_text(encoding="utf-8")

    paradas = [c for evento, c in avisos if evento == "laco_parado"]
    assert len(paradas) == 1, avisos
    parada = paradas[0]
    assert datetime.fromisoformat(parada["hora"]).tzinfo is not None, parada
    assert "_a_funcao_que_prende_o_laco" in parada["onde"], parada
    assert parada["pilha"] and "_a_funcao_que_prende_o_laco" in parada["pilha"][0], parada
    assert f"# o laço parou às {parada['hora']}" in escrito, escrito
    assert "_a_funcao_que_prende_o_laco" in escrito
    assert "in _o_fio_que_espera_ao_lado" in escrito, escrito
    assert not sem_a_trava, "a foto dos fios fora da trava do interpretador derruba o serviço"


def _fsync_do_disco_cheio(fd: int) -> None:
    time.sleep(FSYNC_S)
    _FSYNC(fd)


async def _pedir(metodo: str, params: dict[str, Any]) -> dict[str, Any]:
    leitor, escritor = await asyncio.open_unix_connection(str(ipc_socket_path()))
    try:
        pedido = {"jsonrpc": "2.0", "id": 1, "method": metodo, "params": params}
        escritor.write(json.dumps(pedido).encode() + b"\n")
        await escritor.drain()
        resposta: dict[str, Any] = json.loads(await leitor.readline())
    finally:
        escritor.close()
    return resposta


async def test_o_laco_real_nao_para_na_subida_nas_trocas_e_na_parada(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    leitor = _XlibFrio()
    monkeypatch.setattr(window_detect, "build_window_reader", lambda *_a, **_k: leitor)
    monkeypatch.setattr(sub_autoswitch, "_ensure_display_env", lambda: None)
    monkeypatch.setattr(
        virtual_pad, "make_virtual_pad",
        lambda flavor, *, identity=None, roupa=None, caminho=None, **_k: _Pad(
            flavor, identity, roupa, caminho))
    monkeypatch.setattr(os, "fsync", _fsync_do_disco_cheio)
    for nome in ("Perfil A", "Perfil B"):
        loader.save_profile(Profile(name=nome, match=MatchAny(type="any")))
    estados = [
        ControllerState(battery_pct=80, l2_raw=0, r2_raw=0, connected=True, transport=t)
        for t in ("usb", "bt", "usb", "bt")
    ]
    daemon = Daemon(
        controller=FakeController(transport="usb", states=estados),
        config=DaemonConfig(poll_hz=120, udp_enabled=False),  # type: ignore[arg-type]
    )
    paradas: list[dict[str, Any]] = []

    def _anotar(evento: str, **campos: Any) -> None:
        if evento in ("laco_lento", "laco_parado"):
            paradas.append({"evento": evento, **campos})

    vigia = VigiaDoLaco(
        limite_s=TETO_DO_LACO_REAL_S, passo_s=BATIDA_S, volta_s=TETO_DO_LACO_REAL_S,
        avisar=_anotar,
    )
    respostas: list[dict[str, Any]] = []

    async def _subir_trocar_e_parar() -> None:
        servico = asyncio.create_task(daemon.run())
        await asyncio.sleep(1.5)
        prazo = time.monotonic() + PRAZO_DA_SUBIDA_S
        while not ipc_socket_path().exists() and time.monotonic() < prazo:
            await asyncio.sleep(BATIDA_S)
        for vez in range(6):
            respostas.append(await _pedir("profile.switch", {"name": f"Perfil {'AB'[vez % 2]}"}))
            respostas.append(await _pedir("gamepad.emulation.set", {
                "enabled": True, "flavor": ("xbox", "dualsense")[vez % 2], "origin": "manual"}))
            for _ in range(5):
                respostas.append(await _pedir("daemon.state_full", {}))
            respostas.append(await _pedir("controller.list", {}))
        daemon.stop()
        await asyncio.wait_for(servico, 15.0)

    vigia.ligar()
    try:
        vao, _ = await _maior_vao(_subir_trocar_e_parar())
    finally:
        vigia.desligar()
        drenou = await asyncio.to_thread(escrita_inteira.esperar_a_fila, PRAZO_DA_FILA_S)
        await asyncio.wrap_future(FIO_DO_PERFIL.submit(lambda: None))

    assert drenou, "as gravações do serviço seguiram depois do caso"
    assert vao < TETO_DO_LACO_REAL_S, f"o laço parou {vao * 1000:.0f} ms: {paradas}"
    assert leitor.fios and threading.main_thread().name not in leitor.fios
    assert [r for r in respostas if "error" in r] == []
