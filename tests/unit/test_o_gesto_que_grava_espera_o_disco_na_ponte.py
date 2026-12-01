"""O gesto que grava o perfil antes de responder tem, na ponte, o prazo de quem grava.

Cada método roda no `_dispatch` REAL da mesa de quatro controles, com o `os.fsync`
contado: quem chamou `fsync` antes de responder está em `METODOS_QUE_GRAVAM_O_PERFIL`
e tem `teto` de `PRAZO_DE_QUEM_GRAVA_S`, e quem está na lista grava de fato. Com
`MEDIDA_DO_GESTO=<arquivo>`, a tabela (ms do `_dispatch` em tmpfs, `fsync`, teto) vai
ao arquivo. A história (FLUIDEZ-0112, 01/12/2026): docs/research/o-porque-dos-modulos.md.
"""
from __future__ import annotations

import json
import os
import time
from typing import Any

import pytest

from tests.unit import test_a_marca_da_cor_nao_some as marca

U = marca.UNIQS[1]

GESTOS: tuple[tuple[str, dict[str, Any]], ...] = (
    ("led.set", {"rgb": [10, 200, 30], "brightness": 0.6, "uniq": U}),
    ("trigger.set", {"side": "right", "mode": "Rigid", "params": [4, 200], "uniq": U}),
    ("trigger.reset", {"side": "right", "uniq": U}),
    ("rumble.motores.set", {"forte_pct": 40, "uniq": U}),
    ("led.player_brightness_set", {"brilho": "fraco", "uniq": U}),
    ("led.player_set", {"bits": [True, False, True, False, True], "uniq": U}),
    ("sensor.set", {"uniq": U, "giroscopio": False}),
    ("rumble.set", {"weak": 30, "strong": 30, "uniq": U}),
    ("mira.set", {"uniq": U, "inverter_vertical": True, "zona_morta_graus_s": 7}),
    ("perfil.analogicos.set", {"uniq": U, "zona_morta": 10}),
    ("perfil.ativacao.set", {"uniq": U, "longo_ms": 600}),
    ("profile.reaplicar", {"name": marca.NOME}),
    ("profile.switch", {"name": marca.NOME}),
)

COM_PRAZO_PROPRIO = frozenset({"profile.switch"})


@pytest.fixture
def mesa(tmp_path):
    import pacotes
    from pacotes import a04_iluminacao

    m = marca.Mesa(tmp_path / "mesa", pacotes, a04_iluminacao)
    m.server.store.set_active_profile(marca.NOME)
    yield m
    m.fechar()


def _rodar_o_gesto(mesa: Any, metodo: str, params: dict[str, Any],
                   monkeypatch: pytest.MonkeyPatch) -> tuple[float, int, Any]:
    chamadas = {"fsync": 0}
    original = os.fsync

    def contar(fd: int) -> None:
        chamadas["fsync"] += 1
        original(fd)

    monkeypatch.setattr(os, "fsync", contar)
    bruto = json.dumps({"jsonrpc": "2.0", "id": 1, "method": metodo,
                        "params": params}).encode() + b"\n"
    t0 = time.perf_counter()
    resposta = mesa.rodar(mesa.server._dispatch(bruto))
    ms = (time.perf_counter() - t0) * 1000
    monkeypatch.setattr(os, "fsync", original)
    return ms, chamadas["fsync"], json.loads(resposta) if resposta else None


def _desfecho(corpo: Any) -> str:
    erro = (corpo or {}).get("error")
    if erro:
        return f"ERRO {str(erro.get('message'))[:60]}"
    r = (corpo or {}).get("result")
    if not isinstance(r, dict):
        return "ok"
    return f"status={r.get('status')} gravado={r.get('gravado')}"


def test_o_gesto_que_grava_tem_o_prazo_de_quem_grava(
    mesa: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.app import ipc_bridge

    linhas, curtos, gravaram = [], [], set()
    for metodo, params in GESTOS:
        ms, fsyncs, corpo = _rodar_o_gesto(mesa, metodo, params, monkeypatch)
        prazo = ipc_bridge.teto(metodo)
        linhas.append(f"{metodo:28s} {ms:8.1f} ms  fsync={fsyncs:2d}  teto={prazo:5.2f} s"
                      f"  {_desfecho(corpo)}")
        assert not (corpo or {}).get("error"), f"{metodo}: {_desfecho(corpo)}"
        if fsyncs:
            gravaram.add(metodo)
        if fsyncs and prazo < ipc_bridge.PRAZO_DE_QUEM_GRAVA_S:
            curtos.append(f"{metodo} (fsync={fsyncs}, teto {prazo} s)")
    destino = os.environ.get("MEDIDA_DO_GESTO")
    if destino:
        with open(destino, "a", encoding="utf-8") as f:
            f.write("\n".join(linhas) + "\n")
    assert not curtos, (
        "estes gestos gravam o disco antes de responder e a ponte desiste antes: "
        f"{curtos}. A tela diria «o Hefesto não está rodando» com o gesto aplicado.")
    sobram = ipc_bridge.METODOS_QUE_GRAVAM_O_PERFIL - gravaram
    assert not sobram, f"na lista dos que gravam, sem gravar na mesa: {sorted(sobram)}"
    assert gravaram - COM_PRAZO_PROPRIO <= ipc_bridge.METODOS_QUE_GRAVAM_O_PERFIL
