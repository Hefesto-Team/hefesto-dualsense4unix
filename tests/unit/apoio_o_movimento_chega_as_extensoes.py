from __future__ import annotations

import asyncio
import os
import pathlib
from types import SimpleNamespace
from typing import Any


from hefesto_dualsense4unix.core.controller import ControllerState, Transport
from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.core.evdev_reader import AccelSnapshot, GyroSnapshot
from hefesto_dualsense4unix.daemon.sensor_hub import SensorHub
from hefesto_dualsense4unix.mods.porta import (
    Porta,
    movimento_de_todo_controle_no_servico,
)
from tests.unit.apoio_a_coluna_agora_e_o_parar_tudo_vem_do_servico import curto  # noqa: F401
from tests.unit.apelidos_de_mentira import ApelidosQueLembram
from tests.unit.apoio_a_porta_entrega_as_entradas_de_cada_controle import (
    _Extensao,
    _Relogio,
)

UNIQS = ("aabbcc000011", "aabbcc000012", "aabbcc000013", "aabbcc000014")
P1, P2, P3, P4 = UNIQS

MESAS: dict[str, tuple[Transport, ...]] = {
    "mista": ("usb", "bt", "usb", "bt"),
    "todos-no-cabo": ("usb", "usb", "usb", "usb"),
    "todos-no-bt": ("bt", "bt", "bt", "bt"),
    "um-so-no-cabo": ("usb",),
    "um-so-no-bt": ("bt",),
}
PARADO = ((0.5, -0.4, 0.2), (0.0, 0.98, 0.1))


class _LeitorDoMovimento:
    def __init__(self) -> None:
        self.giro, self.acel = PARADO
        self.parado = False

    def snapshot(self) -> GyroSnapshot:
        return GyroSnapshot(*self.giro)

    def accel_snapshot(self) -> AccelSnapshot:
        return AccelSnapshot(*self.acel)

    def start(self) -> bool:
        return True

    def stop(self) -> None:
        self.parado = True


class _Backend:
    def __init__(self, uniqs: tuple[str, ...], vias: tuple[str, ...]) -> None:
        self.primary_uniq = uniqs[0]
        self._alvos = {f"chave-{n}": u for n, u in enumerate(uniqs)}
        self._vias = {f"chave-{n}": v for n, v in enumerate(vias)}

    def alvos_conectados(self) -> dict[str, str]:
        return dict(self._alvos)

    def transportes_dos_alvos(self) -> dict[str, str]:
        return dict(self._vias)


class _Mesa:
    def __init__(self, porta: Porta, vias: tuple[Transport, ...]) -> None:
        self.uniqs = UNIQS[: len(vias)]
        self.vias = dict(zip(self.uniqs, vias, strict=True))
        self.hub = SensorHub(auto_manutencao=False)
        self.leitores = {u: _LeitorDoMovimento() for u in self.uniqs}
        self.hub._motion.update(self.leitores)
        numeros = {u: n + 1 for n, u in enumerate(self.uniqs)}
        self.daemon = SimpleNamespace(
            controller=_Backend(self.uniqs, vias),
            _coop_manager=None,
            _mods_supervisor=SimpleNamespace(porta=porta),
            _garantir_sensor_hub=lambda: self.hub,
            identity_registry=SimpleNamespace(
                numero_da_lampada=lambda uniq, assign=False: numeros.get(uniq)),
        )
        self.posto = ControllerState(battery_pct=80, l2_raw=0, r2_raw=0, connected=True,
                                     transport=vias[0])

    def mexer(self, uniq: str, giro: tuple[float, float, float],
              acel: tuple[float, float, float] | None = None) -> None:
        leitor = self.leitores[uniq]
        leitor.giro = giro
        if acel is not None:
            leitor.acel = acel

    def tique(self, relogio: _Relogio, segundos: float = 0.05) -> None:
        relogio.t += segundos
        movimento_de_todo_controle_no_servico(self.daemon, self.posto)


async def _porta(pasta: pathlib.Path, relogio: _Relogio) -> Porta:
    async def escritor(metodo: str, pedido: dict[str, Any]) -> Any:
        return {"status": "ok"}

    porta = Porta(pasta / "mods.sock", EventBus(), escritor=escritor,
                  o_jogo_escreve=lambda uniq, canal: False, uniq_do_posto=lambda: P1,
                  relogio=relogio, apelidos=ApelidosQueLembram())
    await porta.iniciar()
    porta.registrar("ficha", "exemplo", os.getpid(), ["ler:movimento", "ler:entradas"])
    return porta


async def _entrar(pasta: pathlib.Path, topicos: list[str]) -> _Extensao:
    ext = _Extensao(pasta / "mods.sock")
    await asyncio.to_thread(ext.pedir, "mod.ola", {"ficha": "ficha"})
    assinou = await asyncio.to_thread(ext.pedir, "eventos.assinar", {"topicos": topicos})
    assert "result" in assinou, assinou
    return ext


class _VigiaParada:
    def poll(self) -> bool:
        return False


def _hub_que_descobre(uniqs: tuple[str, ...], relogio: _Relogio | None = None) -> SensorHub:
    nos = {u: f"/dev/input/mentira-{n}" for n, u in enumerate(uniqs)}
    hub = SensorHub(
        relogio=relogio,
        auto_manutencao=False,
        motion_factory=lambda uniq, no: _LeitorDoMovimento(),
        touch_factory=lambda uniq, no: _LeitorDoMovimento(),
        gamepad_factory=lambda uniq, no: _LeitorDoMovimento(),
        descobrir_motion=lambda: dict(nos),
        descobrir_touch=lambda: dict(nos),
        descobrir_gamepad=lambda: dict(nos),
    )
    hub._watch = _VigiaParada()
    return hub


