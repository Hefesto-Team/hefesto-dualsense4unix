"""O-VIGIA-DO-PLUGIN-CONTA-OS-LENTOS-POR-JANELA-01 — o vigia conta por janela.

D-2911-O-VIGIA-DO-PLUGIN-CONTA-POR-JANELA: três chamadas lentas entre as últimas
vinte desligam o plugin, e a chamada rápida não zera a conta. Antes, só três
lentos seguidos desligavam: lento e rápido alternados nunca desligavam, e cada
lento parava o laço do serviço.

A MORDIDA: devolva o zerar da conta no tique rápido (``self._janela.clear()``
quando ``lento`` é falso) e os testes do padrão alternado e dos dois lentos e um
rápido reprovam; troque a janela por um contador sem teto e o plugin com tropeços
espaçados passa a ser desligado; com o teto em 19 os três lentos que cabem em vinte
chamadas não desligam, e com 21 os dois por janela passam a desligar.
"""
from __future__ import annotations

from collections.abc import Iterator
from itertools import cycle
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.subsystems import plugins as modulo
from hefesto_dualsense4unix.daemon.subsystems.plugins import (
    _HOOK_DISABLE_THRESH,
    _HOOK_JANELA,
    _PluginEntry,
)
from hefesto_dualsense4unix.plugin_api import Plugin

RAIZ = Path(__file__).resolve().parents[2]


class _Relogio:
    def __init__(self) -> None:
        self.agora = 0.0

    def __call__(self) -> float:
        return self.agora


def _entrada(
    monkeypatch: pytest.MonkeyPatch, ritmo: Iterator[bool]
) -> tuple[_PluginEntry, list[int]]:
    relogio = _Relogio()
    monkeypatch.setattr(modulo, "time", SimpleNamespace(monotonic=relogio))
    chamadas: list[int] = []

    class PluginDeMentira(Plugin):
        name = "de-mentira"

        def on_tick(self, state: Any) -> None:
            chamadas.append(1)
            relogio.agora += 0.02 if next(ritmo) else 0.0005

    return _PluginEntry(PluginDeMentira()), chamadas


def _roda(entry: _PluginEntry, tiques: int) -> int:
    for i in range(tiques):
        if entry.disabled:
            return i
        entry.call_on_tick(None)  # type: ignore[arg-type]
    return tiques


def test_a_janela_e_os_tres_da_proposta() -> None:
    assert (_HOOK_DISABLE_THRESH, _HOOK_JANELA) == (3, 20)


def test_lento_e_rapido_alternados_desligam_dentro_da_janela(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Prova da D-2911-O-VIGIA-DO-PLUGIN-CONTA-POR-JANELA."""
    entry, chamadas = _entrada(monkeypatch, cycle([True, False]))
    tiques = _roda(entry, 60)
    assert entry.disabled is True
    assert tiques <= _HOOK_JANELA
    assert len(chamadas) == tiques


def test_dois_lentos_e_um_rapido_desligam_dentro_da_janela(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entry, _ = _entrada(monkeypatch, cycle([True, True, False]))
    assert _roda(entry, 60) <= _HOOK_JANELA
    assert entry.disabled is True


def test_tres_lentos_seguidos_seguem_desligando(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entry, _ = _entrada(monkeypatch, cycle([True]))
    assert _roda(entry, 60) == 3
    assert entry.disabled is True


def test_o_tropeco_isolado_do_plugin_rapido_segue_ligado(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entry, _ = _entrada(monkeypatch, iter([False] * 7 + [True] + [False] * 200))
    assert _roda(entry, 100) == 100
    assert entry.disabled is False


def test_dois_tropecos_na_janela_ainda_nao_desligam(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entry, _ = _entrada(monkeypatch, cycle([True] + [False] * 9))
    assert _roda(entry, 300) == 300
    assert entry.disabled is False


def test_tres_lentos_nas_vinte_ultimas_desligam_na_vigesima(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ritmo = [True] + [False] * 8 + [True] + [False] * 9 + [True] + [False] * 50
    entry, chamadas = _entrada(monkeypatch, iter(ritmo))
    _roda(entry, 60)
    assert entry.disabled is True
    assert len(chamadas) == _HOOK_JANELA


def test_tropecos_espacados_alem_da_janela_nunca_acumulam(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entry, _ = _entrada(monkeypatch, cycle([True] + [False] * _HOOK_JANELA))
    assert _roda(entry, 300) == 300
    assert entry.disabled is False


def test_o_desligado_nao_recebe_mais_chamada(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entry, chamadas = _entrada(monkeypatch, cycle([True]))
    _roda(entry, 10)
    antes = len(chamadas)
    entry.call_on_tick(None)  # type: ignore[arg-type]
    assert len(chamadas) == antes


def test_a_conta_vale_entre_ganchos_do_mesmo_plugin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    relogio = _Relogio()
    monkeypatch.setattr(modulo, "time", SimpleNamespace(monotonic=relogio))

    class PluginDeDoisGanchos(Plugin):
        name = "dois-ganchos"

        def on_tick(self, state: Any) -> None:
            relogio.agora += 0.0005

        def on_button_down(self, name: str) -> None:
            relogio.agora += 0.02

    entry = _PluginEntry(PluginDeDoisGanchos())
    for _ in range(6):
        entry.call_on_tick(None)  # type: ignore[arg-type]
        entry.call_on_button_down("cross")
    assert entry.disabled is True


def test_os_documentos_dizem_onde_o_plugin_roda_e_o_que_ele_enxerga() -> None:
    readme = (RAIZ / "README.md").read_text(encoding="utf-8")
    cli = (RAIZ / "docs/usage/cli.md").read_text(encoding="utf-8")
    adr = (RAIZ / "docs/adr/017-plugin-system.md").read_text(encoding="utf-8")
    for texto in (readme, cli):
        assert "dentro do serviço" in texto
        assert "primeiro controle" in texto
        assert "extensão" in texto
    assert "Nota de 2026-11-29: o vigia conta por janela" in adr
    assert "consecutivos" not in adr
