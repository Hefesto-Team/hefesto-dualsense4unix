from __future__ import annotations

import array
import contextlib
import os
import threading
import time
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any, ClassVar

import pytest

from hefesto_dualsense4unix.profiles.schema import HAPTICA_PCT_PADRAO, fator_da_haptica
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.integrations import alto_falante_bt as af
from hefesto_dualsense4unix.integrations import endpoint_de_haptica as eh
from hefesto_dualsense4unix.integrations.uinput_gamepad import UinputGamepad
from tests.unit import pactl_json_de_mentira as pj
from tests.unit.apoio_a_haptica_chega_a_quem_entra_depois import (  # noqa: F401
    _P1,
    _P2,
    _P3,
    _P4,
    _Controle,
    _Mesa,
    _no_cabo,
    _PonteDeMentira,
    _Servidor,
    mesa,
)

_QUATRO = (_P1, _P2, _P3, _P4)
_APARELHOS = (("3-8", 28), ("3-7", 29), ("3-6", 30), ("3-5", 31))
_MARCA = {u: eh.marca_do_aparelho(u) for u in _QUATRO}
_CLIENTE = {eh.marca_do_aparelho(u): str(60 + n) for n, u in enumerate(_QUATRO, 1)}
_ABERTO = ["1.0000", "1.0000", *[f"{fator_da_haptica(HAPTICA_PCT_PADRAO):.4f}"] * 2]


class _Fluxos:
    def __init__(self, servidor: _Servidor) -> None:
        self.servidor = servidor
        self.tocando: dict[str, str] = {}

    def _todos(self) -> list[tuple[str, int, str, dict[str, str]]]:
        s = self.servidor
        todos = [
            (f"9{i}", i, "42", {"application.name": "jogo"})
            for i, sk in s.sinks.items() if sk["nome"] in s.jogo_em
        ]
        todos += [(str(i), f["sink"], "77", {"node.name": f["nome"]}) for i, f in s.fluxos.items()]
        for marca, cliente in sorted(self.tocando.items()):
            rotulo = eh.rotulo_do_tocador(marca)
            todos.append((
                f"8{cliente}", s.indice(eh.nome_da_marca(marca)), cliente,
                {"node.name": rotulo, "media.name": rotulo},
            ))
        return todos

    def __call__(self, argv: list[str]) -> str | None:
        a = list(argv)
        if a[:4] in (
            ["pactl", "list", "short", "sink-inputs"], ["pactl", "list", "sink-inputs", "short"]
        ):
            return "\n".join(
                f"{ix}\t{sink}\t{cli}\tPipeWire\tfloat32le 4ch 48000Hz"
                for ix, sink, cli, _p in self._todos()
            )
        if pj.e_lista_json(a, "sink-inputs"):
            return pj.texto(*(
                pj.fluxo(int(ix), sink, cliente=cli, props=props)
                for ix, sink, cli, props in self._todos()))
        return self.servidor(argv)


class _Tocador:
    criados: ClassVar[dict[str, _Tocador]] = {}
    fluxos: ClassVar[_Fluxos | None] = None
    eventos: ClassVar[list[str]] = []

    def __init__(self, marca: str, *, ao_mudar: Any = None, **_k: Any) -> None:
        self.marca = marca
        self.ao_mudar = ao_mudar
        self._nivel = (0, 0)
        self._sink = ""
        self._dono = ""
        self._vivo = False
        self.parou = False
        self.pedidos: list[tuple[int, int, str, str]] = []
        _Tocador.criados[marca] = self

    @property
    def nivel(self) -> tuple[int, int]:
        return self._nivel

    @property
    def dono(self) -> str:
        return self._dono

    @property
    def sink(self) -> str:
        return self._sink

    @property
    def vivo(self) -> bool:
        return self._vivo

    def levar(self, fraco: int, forte: int, *, sink: str, dono: str, **_timbre: Any) -> None:
        self.pedidos.append((fraco, forte, sink, dono))
        self._nivel, self._sink, self._dono = (fraco, forte), sink, dono
        if any(self._nivel) and not self._vivo and not self.parou:
            self._vivo = True
            if self.fluxos is not None:
                self.fluxos.tocando[self.marca] = _CLIENTE.get(self.marca, "69")
            if self.ao_mudar is not None:
                self.ao_mudar()

    def ate_onde_a_via_sobe(self, pedido: float) -> float:
        return pedido

    def calar(self) -> None:
        self._nivel = (0, 0)

    def sair(self) -> None:
        if not self._vivo:
            return
        self._vivo = False
        if self.fluxos is not None:
            self.fluxos.tocando.pop(self.marca, None)
        if self.ao_mudar is not None:
            self.ao_mudar()

    def parar(self) -> None:
        _Tocador.eventos.append(f"tocador-{self.marca}-parou")
        self.parou = True
        self.sair()


class _Backend:
    def __init__(self, uniqs: tuple[str, ...]) -> None:
        self.uniqs = set(uniqs)
        self.primary_uniq: str | None = uniqs[0] if uniqs else None
        self.escritas: list[tuple[str | None, int, int]] = []

    def set_rumble_for(self, uniq: str, weak: int, strong: int) -> bool:
        if uniq not in self.uniqs:
            return False
        self.escritas.append((uniq, weak, strong))
        return True

    def set_rumble(self, weak: int, strong: int) -> None:
        self.escritas.append((None, weak, strong))

    def do(self, uniq: str) -> list[tuple[int, int]]:
        return [(w, s) for u, w, s in self.escritas if u == uniq]


@dataclass
class _Mundo:
    mesa: _Mesa
    fluxos: _Fluxos
    daemon: Any
    backend: _Backend

    @property
    def sub(self) -> Any:
        return self.mesa.sub

    def tocador(self, uniq: str) -> _Tocador:
        return _Tocador.criados[_MARCA[uniq]]

    def rumble(self, uniq: str, fraco: int, forte: int, *, vpad: Any = None) -> Any:
        pad = vpad if vpad is not None else UinputGamepad.for_flavor("xbox")
        return gp.apply_game_rumble(self.daemon, fraco, forte, target_uniq=uniq, vpad=pad)


def _daemon(sub: Any, backend: _Backend, *, politica: str = "balanceado") -> Any:
    estado = SimpleNamespace(battery_pct=80)
    return SimpleNamespace(
        config=SimpleNamespace(
            rumble_active=None, rumble_policy=politica, rumble_policy_custom_mult=0.5
        ),
        controller=backend,
        store=SimpleNamespace(
            snapshot=lambda: SimpleNamespace(controller=estado), active_profile=None
        ),
        _last_auto_mult=0.7,
        _last_auto_change_at=0.0,
        _alto_falante_subsystem=sub,
    )


@pytest.fixture
def mundo(mesa: _Mesa, monkeypatch: pytest.MonkeyPatch) -> _Mundo:
    fluxos = _Fluxos(mesa.servidor)
    monkeypatch.setattr(af, "_rodar", fluxos)
    _Tocador.criados = {}
    _Tocador.fluxos = fluxos
    _Tocador.eventos = []
    monkeypatch.setattr(eh, "TocadorDoRumble", _Tocador)
    backend = _Backend(_QUATRO)
    return _Mundo(mesa=mesa, fluxos=fluxos, daemon=_daemon(mesa.sub, backend), backend=backend)


def _no_cabo_os_quatro(m: _Mundo) -> list[_Controle]:
    return [
        _no_cabo(m.mesa, uniq, lugar, *_APARELHOS[lugar - 1])
        for lugar, uniq in enumerate(_QUATRO, 1)
    ]


def _no_radio_os_quatro(m: _Mundo) -> list[_Controle]:
    for lugar, uniq in enumerate(_QUATRO, 1):
        m.mesa.assentos[uniq] = lugar
    return [_Controle(u, "bt", f"/dev/hidraw{n}") for n, u in enumerate(_QUATRO, 1)]


def _motores(m: _Mundo, uniq: str) -> list[str]:
    return m.mesa.servidor.volumes[m.mesa.servidor.fluxo_do_laco(uniq)]


def _canais(bloco: bytes) -> list[array.array[float]]:
    quadros = array.array("f")
    quadros.frombytes(bloco)
    return [quadros[c::4] for c in range(4)]


_ENDPOINT_1 = eh.nome_do_endpoint(_P1)


class _Processo:
    criados: ClassVar[list[_Processo]] = []

    def __init__(self, argv: list[str], *, le: bool = True, **_k: Any) -> None:
        self.args = argv
        leitura, escrita = os.pipe()
        self.stdin = os.fdopen(escrita, "wb", buffering=0)
        self._leitura = leitura
        self._rc: int | None = None
        self.lido = bytearray()
        _Processo.criados.append(self)
        if le:
            threading.Thread(target=self._ler, daemon=True).start()

    def _ler(self) -> None:
        while self._rc is None:
            try:
                pedaco = os.read(self._leitura, 7680)
            except OSError:
                return
            if not pedaco:
                return
            self.lido += pedaco
            time.sleep(0.005)

    def poll(self) -> int | None:
        return self._rc

    def kill(self) -> None:
        self._rc = -9
        with contextlib.suppress(OSError):
            os.close(self._leitura)

    def wait(self, timeout: float | None = None) -> int | None:
        return self._rc


def _tocador(**kw: Any) -> eh.TocadorDoRumble:
    base: dict[str, Any] = {
        "argv_de": lambda sink, rotulo: ["pw-cat", f"--target={sink}", rotulo],
        "lancar": _Processo,
        "conferir": lambda _r: _ENDPOINT_1,
        "folga_s": 0.15,
        "ganho_da_via": lambda _dono: 1.0,
    }
    base.update(kw)
    return eh.TocadorDoRumble(_MARCA[_P1], **base)


