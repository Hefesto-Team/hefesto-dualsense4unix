from __future__ import annotations

import asyncio
import json
import os
import pathlib
import socket
from types import SimpleNamespace
from typing import Any


from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.core.evdev_reader import EvdevSnapshot, PontoDeToque, TouchState
from hefesto_dualsense4unix.daemon.sensor_hub import SensorHub
from hefesto_dualsense4unix.mods.porta import (
    Porta,
    entradas_de_todo_controle_no_servico,
)
from hefesto_dualsense4unix.utils.espera import prontos_para_ler
from tests.unit.apoio_a_coluna_agora_e_o_parar_tudo_vem_do_servico import curto  # noqa: F401
from tests.unit.apelidos_de_mentira import (
    ApelidosQueLembram,
    de_volta,
)

UNIQS = ("aabbcc000001", "aabbcc000002", "aabbcc000003", "aabbcc000004")
P1, P2, P3, P4 = UNIQS

MESAS = {
    "mista": ("usb", "bt", "usb", "bt"),
    "tres-adaptadores-e-um-cabo": ("bt", "bt", "bt", "usb"),
    "todos-no-cabo": ("usb", "usb", "usb", "usb"),
    "todos-no-bt": ("bt", "bt", "bt", "bt"),
    "um-so-no-cabo": ("usb",),
    "um-so-no-bt": ("bt",),
}


class _Extensao:
    def __init__(self, caminho: pathlib.Path) -> None:
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.connect(str(caminho))
        self.buffer = b""
        self.proximo = 0
        self.eventos: list[dict[str, Any]] = []

    def _linha(self, segundos: float | None) -> dict[str, Any] | None:
        while b"\n" not in self.buffer:
            pronto = prontos_para_ler([self.sock], segundos)
            if not pronto:
                return None
            pedaco = self.sock.recv(65536)
            if not pedaco:
                return None
            self.buffer += pedaco
        linha, self.buffer = self.buffer.split(b"\n", 1)
        resposta: dict[str, Any] = de_volta(json.loads(linha))
        return resposta

    def pedir(self, metodo: str, params: dict[str, Any]) -> dict[str, Any]:
        self.proximo += 1
        linha = {"jsonrpc": "2.0", "id": self.proximo, "method": metodo, "params": params}
        self.sock.sendall(json.dumps(linha).encode() + b"\n")
        while True:
            resposta = self._linha(5.0)
            assert resposta is not None, f"a porta não respondeu {metodo}"
            if resposta.get("id") == self.proximo:
                return resposta
            self.eventos.append(resposta)

    def esperar_evento(self, segundos: float) -> dict[str, Any] | None:
        if self.eventos:
            return self.eventos.pop(0)
        return self._linha(segundos)

    def fechar(self) -> None:
        self.sock.close()


class _Relogio:
    def __init__(self) -> None:
        self.t = 100.0

    def __call__(self) -> float:
        return self.t


class _LeitorDoHub:
    def __init__(self) -> None:
        self.snap = EvdevSnapshot()

    def snapshot(self) -> EvdevSnapshot:
        return self.snap

    def stop(self) -> None:
        ...


class _LeitorDoToque:
    def __init__(self) -> None:
        self.estado = TouchState()

    def touch_state(self) -> TouchState:
        return self.estado

    def stop(self) -> None:
        ...


class _Backend:
    def __init__(self, uniqs: tuple[str, ...], vias: tuple[str, ...]) -> None:
        self.primary_uniq = uniqs[0]
        self._alvos = {f"chave-{n}": u for n, u in enumerate(uniqs)}
        self._vias = {f"chave-{n}": v for n, v in enumerate(vias)}

    def alvos_conectados(self) -> dict[str, str]:
        return dict(self._alvos)

    def transportes_dos_alvos(self) -> dict[str, str]:
        return dict(self._vias)


class _Coop:
    def __init__(self, uniqs: tuple[str, ...]) -> None:
        self.snaps = {u: EvdevSnapshot() for u in uniqs}
        self._numeros = {u: n + 2 for n, u in enumerate(uniqs)}

    def live_snapshots(self) -> dict[str, EvdevSnapshot]:
        return dict(self.snaps)

    def numeros_de_jogador(self) -> dict[str, int]:
        return dict(self._numeros)


class _Mesa:
    def __init__(self, porta: Porta, vias: tuple[str, ...], fonte: str) -> None:
        self.uniqs = UNIQS[: len(vias)]
        self.vias = dict(zip(self.uniqs, vias, strict=True))
        self.hub = SensorHub(auto_manutencao=False)
        self.toques = {u: _LeitorDoToque() for u in self.uniqs}
        self.hub._touch.update(self.toques)
        outros = self.uniqs[1:]
        self.coop = _Coop(outros if fonte == "coop" else ())
        self.passivos = {u: _LeitorDoHub() for u in outros} if fonte == "hub" else {}
        self.hub._gamepad.update(self.passivos)
        numeros = {u: n + 1 for n, u in enumerate(self.uniqs)}
        self.daemon = SimpleNamespace(
            controller=_Backend(self.uniqs, vias),
            _coop_manager=self.coop,
            _mods_supervisor=SimpleNamespace(porta=porta),
            _garantir_sensor_hub=lambda: self.hub,
            identity_registry=SimpleNamespace(
                numero_da_lampada=lambda uniq, assign=False: numeros.get(uniq)),
        )
        self.posto = ControllerState(battery_pct=80, l2_raw=0, r2_raw=0, connected=True,
                                     transport="bt" if vias[0] == "bt" else "usb")

    def mexer(self, uniq: str, **eixos: int) -> None:
        if uniq == self.uniqs[0]:
            nomes = {"lx": "raw_lx", "ly": "raw_ly", "rx": "raw_rx", "ry": "raw_ry",
                     "l2": "l2_raw", "r2": "r2_raw"}
            self.posto = ControllerState(**{**vars(self.posto),
                                            **{nomes[k]: v for k, v in eixos.items()}})
            return
        campos = {("l2_raw" if k == "l2" else "r2_raw" if k == "r2" else k): v
                  for k, v in eixos.items()}
        if uniq in self.coop.snaps:
            self.coop.snaps[uniq] = EvdevSnapshot(**{**vars(self.coop.snaps[uniq]), **campos})
        else:
            leitor = self.passivos[uniq]
            leitor.snap = EvdevSnapshot(**{**vars(leitor.snap), **campos})

    def tocar(self, uniq: str, *pontos: tuple[int, int]) -> None:
        self.toques[uniq].estado = TouchState(
            touching=bool(pontos), x=pontos[0][0] if pontos else 0,
            y=pontos[0][1] if pontos else 0,
            pontos=tuple(PontoDeToque(slot=n, x=x, y=y, identidade=n + 1)
                         for n, (x, y) in enumerate(pontos)))

    def tique(self, relogio: _Relogio, segundos: float = 0.05) -> None:
        relogio.t += segundos
        entradas_de_todo_controle_no_servico(self.daemon, self.posto)


async def _porta(pasta: pathlib.Path, relogio: _Relogio) -> Porta:
    async def escritor(metodo: str, pedido: dict[str, Any]) -> Any:
        return {"status": "ok"}

    porta = Porta(pasta / "mods.sock", EventBus(), escritor=escritor,
                  o_jogo_escreve=lambda uniq, canal: False, uniq_do_posto=lambda: P1,
                  relogio=relogio, apelidos=ApelidosQueLembram())
    await porta.iniciar()
    porta.registrar("ficha", "exemplo", os.getpid(), ["ler:entradas", "ler:botoes"])
    return porta


async def _entrar(pasta: pathlib.Path, topicos: list[str]) -> _Extensao:
    ext = _Extensao(pasta / "mods.sock")
    await asyncio.to_thread(ext.pedir, "mod.ola", {"ficha": "ficha"})
    assinou = await asyncio.to_thread(ext.pedir, "eventos.assinar", {"topicos": topicos})
    assert "result" in assinou, assinou
    return ext


def _drenar(ext: _Extensao, espera: float = 0.3) -> list[dict[str, Any]]:
    saida: list[dict[str, Any]] = []
    while (evento := ext.esperar_evento(espera)) is not None:
        saida.append(evento["params"])
    return saida


