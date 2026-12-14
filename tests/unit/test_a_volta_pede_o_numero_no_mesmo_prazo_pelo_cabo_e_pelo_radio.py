from __future__ import annotations

import asyncio
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core import sysfs_leds
from hefesto_dualsense4unix.core.backend_pydualsense import PyDualSenseController
from hefesto_dualsense4unix.core.ds_output_report import (
    BT_REPORT_ID,
    VALID_FLAG1_PLAYER_INDICATOR_CONTROL_ENABLE,
)
from hefesto_dualsense4unix.core.led_control import player_bitmask, player_led_pattern
from hefesto_dualsense4unix.core.lightbar_gatilho import (
    ATRASO_APOS_A_ULTIMA_CONEXAO_S,
    COMMON_PLAYER_LEDS,
)
from hefesto_dualsense4unix.daemon import connection as conn
from hefesto_dualsense4unix.daemon.subsystems import identity as id_mod
from hefesto_dualsense4unix.daemon.subsystems.identity import (
    ControllerIdentityRegistry,
    make_auto_output_provider,
)
from hefesto_dualsense4unix.utils import xdg_paths
from tests.unit.apoio_backend_multi_controller import _FakeHandle, _null_evdev

CHAVES = tuple(f"AA:BB:CC:00:00:0{n}" for n in range(1, 5))
TRANSPORTE_DOS_OUTROS = ("USB", "BT", "USB", "BT")
TIQUE_DA_IDENTIDADE_S = 2.0
ESPERA_MAIS_LONGA_S = (
    TIQUE_DA_IDENTIDADE_S
    + conn.RECONNECT_HOTPLUG_POLL_INTERVAL_SEC
    + ATRASO_APOS_A_ULTIMA_CONEXAO_S
    + conn.PASSO_ENQUANTO_O_GATILHO_ESTA_ARMADO_SEC
)
PRAZO_S = 0.0
FASES = ((0.05, 0.05), (0.05, 1.95), (1.95, 0.05), (1.95, 1.95))


class _Relogio:
    def __init__(self) -> None:
        self.agora = 1000.0

    def __call__(self) -> float:
        return self.agora


class _Handle(_FakeHandle):
    def __init__(self, transporte: str) -> None:
        super().__init__(transport_name=transporte)
        self.radio = transporte == "BT"
        self.reports: list[bytes] = []

    def writeReport(self, report: list[int]) -> int:  # noqa: N802
        self.reports.append(bytes(report))
        return len(report)

    def numero_mostrado(self) -> int | None:
        if not self.radio:
            numero = self.light.playerNumber
            return None if numero is None else int(numero)  # type: ignore[call-overload]
        for report in reversed(self.reports):
            if (
                report[0] == BT_REPORT_ID
                and report[3 + 1] & VALID_FLAG1_PLAYER_INDICATOR_CONTROL_ENABLE
            ):
                return report[3 + COMMON_PLAYER_LEDS] & 0x1F
        return None


class _Mesa:
    def __init__(self, relogio: _Relogio) -> None:
        self.relogio = relogio
        self.fios: dict[str, tuple[bytes, str]] = {}
        self.registro = ControllerIdentityRegistry(clock=relogio)
        self.controle = PyDualSenseController(evdev_reader=_null_evdev())
        self.controle.set_auto_output_provider(make_auto_output_provider(self.registro))
        self.controle._enumerate_device_keys = lambda: [  # type: ignore[method-assign]
            (k, p, False) for k, (p, _t) in self.fios.items()
        ]
        self.controle._open_one = self._abrir  # type: ignore[method-assign]

        async def _rodar(f: Any, *a: Any) -> Any:
            return f(*a)

        self.daemon = SimpleNamespace(
            controller=self.controle,
            identity_registry=self.registro,
            _coop_manager=None,
            _run_blocking=_rodar,
            is_native_mode=lambda: False,
        )
        conn.registrar_gatilho_da_lightbar(self.daemon)

    def _abrir(self, path: bytes, *, is_edge: bool) -> _Handle:
        return _Handle(next(t for p, t in self.fios.values() if p == path))

    def tique_da_identidade(self) -> None:
        self.registro.sync_connected(
            [
                str(i["uniq"])
                for i in self.controle.describe_controllers()
                if i.get("connected") and isinstance(i.get("uniq"), str)
            ]
        )

    def volta_do_laco(self) -> None:
        self.controle.connect()
        conn.armar_gatilho_da_cor(self.daemon)
        conn.armar_gatilho_da_cor_por_numeracao(self.daemon)

    def fatia_da_espera(self) -> None:
        asyncio.run(conn.disparar_gatilhos_devidos(self.daemon))
        conn.armar_gatilho_da_cor_por_numeracao(self.daemon)

    def esperar(self, segundos: float) -> None:
        fim = self.relogio.agora + segundos
        while self.relogio.agora < fim:
            self.fatia_da_espera()
            self.relogio.agora += conn.PASSO_ENQUANTO_O_GATILHO_ESTA_ARMADO_SEC


@pytest.fixture
def relogio(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Relogio:
    relogio = _Relogio()
    monkeypatch.setattr(xdg_paths, "config_dir", lambda ensure=False: tmp_path)
    monkeypatch.setattr(id_mod, "_read_boot_id", lambda: "boot-de-ensaio")
    monkeypatch.setattr(sysfs_leds, "discover", lambda: {})
    monkeypatch.setattr(
        conn, "time", SimpleNamespace(monotonic=relogio, time=time.time, sleep=time.sleep)
    )
    return relogio


def _repetidos(mesa: _Mesa) -> list[int]:
    numeros = [
        h.numero_mostrado()
        for h in mesa.controle._handles.values()
        if getattr(h, "connected", False)
    ]
    acesos = [n for n in numeros if n]
    return sorted({n for n in acesos if acesos.count(n) > 1})


def _quanto_a_volta_leva(
    relogio: _Relogio,
    quem: int,
    saida: str,
    volta: str,
    fase_do_tique: float,
    fase_da_fatia: float,
    ausencia_s: float = 10.0,
) -> float | None:
    relogio.agora = 1000.0
    mesa = _Mesa(relogio)
    for i, chave in enumerate(CHAVES):
        mesa.fios[chave] = (
            f"/ensaio/hidraw{i}".encode(),
            saida if i == quem else TRANSPORTE_DOS_OUTROS[i],
        )
        mesa.volta_do_laco()
        mesa.tique_da_identidade()
        mesa.esperar(10.0)
    chave = CHAVES[quem]
    certo = player_bitmask(player_led_pattern(quem + 1))
    assert mesa.registro.numeros_da_mesa()[chave.replace(":", "").lower()] == quem + 1

    del mesa.fios[chave]
    mesa.volta_do_laco()
    mesa.tique_da_identidade()
    mesa.esperar(ausencia_s)

    mesa.fios[chave] = (b"/ensaio/hidraw9", volta)
    t0 = relogio.agora
    mesa.volta_do_laco()
    proximo_tique, proxima_fatia = t0 + fase_do_tique, t0 + fase_da_fatia
    while relogio.agora < t0 + 2 * ESPERA_MAIS_LONGA_S:
        assert not _repetidos(mesa), (
            f"P{quem + 1} voltou e um número aparece em duas lâmpadas: {_repetidos(mesa)}"
        )
        handle = mesa.controle._handles[chave]
        if handle.numero_mostrado() == certo:
            return relogio.agora - t0
        relogio.agora = min(proximo_tique, proxima_fatia)
        if relogio.agora >= proximo_tique:
            mesa.tique_da_identidade()
            proximo_tique += TIQUE_DA_IDENTIDADE_S
        if relogio.agora >= proxima_fatia:
            mesa.fatia_da_espera()
            armado = conn.registro_de_gatilhos_de(mesa.daemon).algum_armado()
            proxima_fatia += (
                conn.PASSO_ENQUANTO_O_GATILHO_ESTA_ARMADO_SEC
                if armado
                else conn.RECONNECT_HOTPLUG_POLL_INTERVAL_SEC
            )
    return None


@pytest.mark.parametrize("quem", [0, 1, 3], ids=["P1", "P2", "P4"])
@pytest.mark.parametrize(
    ("saida", "volta"),
    [("USB", "USB"), ("BT", "BT"), ("BT", "USB"), ("USB", "BT")],
    ids=["cabo", "radio", "radio-para-cabo", "cabo-para-radio"],
)
def test_a_volta_mostra_o_numero_no_mesmo_prazo_em_todo_transporte(
    relogio: _Relogio, quem: int, saida: str, volta: str
) -> None:
    prazos = [
        _quanto_a_volta_leva(relogio, quem, saida, volta, tique, fatia) for tique, fatia in FASES
    ]
    assert None not in prazos, (
        f"P{quem + 1} voltou por {volta} e nunca mostrou o próprio número: {prazos}"
    )
    assert max(p for p in prazos if p is not None) <= PRAZO_S, (
        f"P{quem + 1} voltou por {volta} e o número passou do prazo de {PRAZO_S} s: {prazos}"
    )


@pytest.mark.parametrize("volta", ["USB", "BT"], ids=["cabo", "radio"])
def test_a_volta_depois_do_prazo_nunca_repete_o_numero_de_quem_esta_sentado(
    relogio: _Relogio, volta: str
) -> None:
    for quem in range(4):
        _quanto_a_volta_leva(
            relogio, quem, volta, volta, 0.05, 0.05,
            ausencia_s=id_mod.prazo_do_lugar_guardado() + 10.0,
        )


@pytest.mark.parametrize("volta", ["USB", "BT"], ids=["cabo", "radio"])
def test_quem_volta_na_abertura_nao_solta_o_lugar_guardado_de_outro(
    relogio: _Relogio, volta: str
) -> None:
    mesa = _Mesa(relogio)
    for i, chave in enumerate(CHAVES):
        mesa.fios[chave] = (f"/ensaio/hidraw{i}".encode(), TRANSPORTE_DOS_OUTROS[i])
        mesa.volta_do_laco()
        mesa.tique_da_identidade()
        mesa.esperar(10.0)
    for chave in (CHAVES[1], CHAVES[2]):
        del mesa.fios[chave]
    mesa.volta_do_laco()
    mesa.tique_da_identidade()
    mesa.esperar(10.0)

    mesa.fios[CHAVES[2]] = (b"/ensaio/hidraw9", volta)
    mesa.volta_do_laco()
    mesa.tique_da_identidade()

    guardados = mesa.registro.guardados()
    assert CHAVES[1].replace(":", "").lower() in guardados, (
        f"a volta do P3 pela abertura soltou o lugar guardado do P2: {guardados}"
    )
