from __future__ import annotations

import asyncio
import contextlib
import itertools
import os
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon import launch_env as le
from hefesto_dualsense4unix.daemon import lifecycle as lc
from hefesto_dualsense4unix.daemon.subsystems import coop as co
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from tests.unit import apoio_o_tique_tem_orcamento as orcamento

HZ = 120
DORME_S = 0.25


class _Espia:
    def __init__(self) -> None:
        self.fio: int | None = None
        self.vistos: list[str] = []

    def auditar(self, evento: str, args: tuple[Any, ...]) -> None:
        if self.fio == threading.get_ident() and evento in {"open", "os.scandir", "os.listdir"}:
            self.vistos.append(f"{evento} {args[0] if args else ''}")

    def stat(self, caminho: Any, *a: Any, **k: Any) -> os.stat_result:
        if self.fio == threading.get_ident():
            self.vistos.append(f"stat {caminho}")
        return _STAT_DE_VERDADE(caminho, *a, **k)


_STAT_DE_VERDADE = os.stat
_ESPIA = _Espia()
sys.addaudithook(_ESPIA.auditar)


@pytest.fixture()
def casa(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> SimpleNamespace:
    base = tmp_path / "launch_env"
    perfis = tmp_path / "perfis"
    base.mkdir()
    perfis.mkdir()
    for numero in range(4):
        (perfis / f"p{numero}.json").write_text("{}", encoding="utf-8")
    allowlist = tmp_path / "steam_input_apps.txt"

    monkeypatch.setattr(le, "launch_env_dir", lambda ensure=False: base)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.utils.xdg_paths.profiles_dir", lambda *a, **k: perfis
    )
    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.steam_launch_options.steam_input_allowlist_path",
        lambda: allowlist,
    )
    monkeypatch.setattr(co.CoopManager, "sync", lambda self: None)
    monkeypatch.setattr(co.CoopManager, "_recolher_os_cedidos", lambda self: None)
    monkeypatch.setattr(co.CoopManager, "_promote_pending", lambda self: None)
    monkeypatch.setattr(lc, "reconciliar_as_mascaras", lambda daemon: None)
    monkeypatch.setattr(gp, "_avisar_troca_de_modo", lambda d: None)
    monkeypatch.setattr(gp, "esconder_o_fisico_para_o_jogo", lambda d, **k: True)
    monkeypatch.setattr(gp, "_set_evdev_grab", lambda d, ligado: None)
    monkeypatch.setattr(gp, "rehide_physical_hidraw", lambda d: None)
    monkeypatch.setattr(lc, "INPUT_GRACE_SEC", 0.0)
    monkeypatch.setattr(os, "stat", _ESPIA.stat)
    return SimpleNamespace(base=base, perfis=perfis, allowlist=allowlist)


class _Daemon(orcamento._DaemonDeLaco):
    def __init__(
        self,
        segundos: float,
        mascara: str = "xbox360",
        *,
        ate: Callable[[], bool] | None = None,
    ) -> None:
        super().__init__(tiques=10**9, poll_hz=HZ)
        self.ate = time.perf_counter() + segundos
        self.pronto = ate
        self.estourou = False
        self.display_authority = "unknown"
        self.config.gamepad_emulation_enabled = True
        self.config.gamepad_flavor = mascara

    def _is_stopping(self) -> bool:
        self.inicio_do_tique = time.perf_counter()
        self.numero_do_tique += 1
        if self.pronto is not None and self.pronto():
            return True
        self.estourou = time.perf_counter() >= self.ate
        return self.estourou

    def is_native_mode(self) -> bool:
        return self._native_mode

    async def rodar(self) -> None:
        laco = asyncio.get_running_loop()

        def devolver(acao: Callable[[], None]) -> None:
            with contextlib.suppress(RuntimeError):
                laco.call_soon_threadsafe(acao)

        escrevente = le.armar_o_escrevente(devolver, laco)
        try:
            await super().rodar()
        finally:
            self.fim = time.perf_counter()
            if escrevente is not None:
                await asyncio.to_thread(le.desarmar_o_escrevente, escrevente)


def _dormindo(monkeypatch: pytest.MonkeyPatch, *nomes: str) -> None:
    for nome in nomes:
        original = getattr(le, nome)

        def lento(*a: Any, _f: Callable[..., Any] = original, **k: Any) -> Any:
            time.sleep(DORME_S)
            return _f(*a, **k)

        monkeypatch.setattr(le, nome, lento)


def _pior_buraco(daemon: _Daemon) -> float:
    instantes = [*sorted(daemon.despachos.values()), daemon.fim]
    return max((b - a for a, b in itertools.pairwise(instantes)), default=0.0)


@pytest.fixture(autouse=True)
def _espia_desligada() -> Iterator[None]:
    yield
    _ESPIA.fio = None
