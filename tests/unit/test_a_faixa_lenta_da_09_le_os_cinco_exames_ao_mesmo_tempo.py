"""A primeira faixa lenta da aba Sistema espera o exame mais lento, e não a soma (01/12/2026).

Medido no piloto oculto no lar de mentira (`--abre 09-sistema`, quatro controles): a primeira
montagem da 09 gastava 320 a 546 ms em `_a_primeira_da_faixa_lenta`, cinco leituras por
subprocesso em fila (`systemctl` quatro vezes, `modinfo` quatro, `dpkg-query` três, o
`journalctl`); no diário da janela, a montagem chegou a 4,4 s com a máquina carregada. As cinco
são independentes: correm ao mesmo tempo, cada uma num fio `hefesto-faixa-lenta-N`.

MORDIDA: `_ler_a_faixa_lenta` em fila volta a somar as cinco esperas.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Callable

import pytest

from hefesto_dualsense4unix.interface.pacotes import a09_sistema, fios

SONO_S = 0.2
TETO_S = 2.5 * SONO_S


@pytest.fixture
def exames_que_dormem(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Os cinco exames trocados por um sono, cada um anotando o nome e o fio."""
    feitos: list[str] = []

    def exame(nome: str, valor: object) -> Callable[..., object]:
        def rodar(*_a: object, **_k: object) -> object:
            time.sleep(SONO_S)
            feitos.append(f"{nome}@{threading.current_thread().name}")
            return valor
        return rodar

    monkeypatch.setattr(a09_sistema, "_autostart", exame("autostart", "enabled"))
    monkeypatch.setattr(a09_sistema, "_achados", exame("achados", []))
    monkeypatch.setattr(a09_sistema, "_perfil_da_bateria", exame("bateria", "equilibrado"))
    monkeypatch.setattr(a09_sistema, "_status_do_daemon", exame("status", "online_systemd"))
    monkeypatch.setattr(a09_sistema, "_repouso_do_painel", exame("repouso", "ativo"))
    return feitos


def test_os_cinco_exames_esperam_o_mais_lento(exames_que_dormem: list[str]) -> None:
    """Cinco sonos de 0,2 s voltam abaixo de 0,5 s, na ordem, cada outro num fio próprio."""
    t0 = time.perf_counter()
    valor = a09_sistema._ler_a_faixa_lenta({"x": 1}, mesa=[])
    gasto = time.perf_counter() - t0
    assert valor == ("enabled", [], "equilibrado", "online_systemd", "ativo")
    assert gasto < TETO_S, f"a faixa lenta somou os exames: {gasto * 1000:.0f} ms"
    fios_dos_exames = {f.split("@", 1)[1] for f in exames_que_dormem}
    assert len(fios_dos_exames) == 5, exames_que_dormem
    assert not [f for f in fios.vivos() if f.name.startswith("hefesto-faixa-lenta-")]


def test_o_exame_que_falha_sobe_depois_de_todos_voltarem(
        exames_que_dormem: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    """A falha de um exame chega a quem pediu, como na fila; nenhum fio fica para trás."""
    def quebra(_state: object) -> str:
        raise RuntimeError("systemctl sumiu")

    monkeypatch.setattr(a09_sistema, "_status_do_daemon", quebra)
    with pytest.raises(RuntimeError, match="systemctl sumiu"):
        a09_sistema._ler_a_faixa_lenta(None)
    assert len(exames_que_dormem) == 4
    assert not [f for f in fios.vivos() if f.name.startswith("hefesto-faixa-lenta-")]
