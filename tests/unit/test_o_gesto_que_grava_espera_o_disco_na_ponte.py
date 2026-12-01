"""O gesto que grava o perfil responde sem esperar o `fsync`; a ponte lhe dá o prazo de quem grava.

Cada método roda no `_dispatch` REAL da mesa de quatro controles, com o `os.fsync` contado
fora do fio da durabilidade (o caminho da resposta) e as trocas de `.json` contadas: nenhum
gesto chama `fsync` antes de responder; quem troca arquivo está em
`METODOS_QUE_GRAVAM_O_PERFIL` e tem `teto` de `PRAZO_DE_QUEM_GRAVA_S`, e quem está na lista
grava de fato. Todo método do registro do serviço que não é pergunta tem o prazo de gesto, e no
laço da tela o prazo é o curto. `MEDIDA_DO_GESTO=<arquivo>` grava as tabelas. A história:
docs/research/o-porque-dos-modulos.md.
"""
from __future__ import annotations

import json
import os
import threading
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
                   monkeypatch: pytest.MonkeyPatch) -> tuple[float, int, Any, int]:
    """``(ms, fsync no caminho da resposta, corpo, trocas de arquivo)``."""
    from hefesto_dualsense4unix.utils import escrita_inteira

    escrita_inteira.esperar_a_fila(10.0)
    chamadas = {"fsync": 0, "replace": 0}
    fsync_original, replace_original = os.fsync, os.replace

    def contar(fd: int) -> None:
        if threading.current_thread().name != escrita_inteira.FIO_DA_DURABILIDADE:
            chamadas["fsync"] += 1
        fsync_original(fd)

    def trocar(origem: Any, destino: Any) -> None:
        if str(destino).endswith(".json"):
            chamadas["replace"] += 1
        replace_original(origem, destino)

    monkeypatch.setattr(os, "fsync", contar)
    monkeypatch.setattr(os, "replace", trocar)
    bruto = json.dumps({"jsonrpc": "2.0", "id": 1, "method": metodo,
                        "params": params}).encode() + b"\n"
    t0 = time.perf_counter()
    resposta = mesa.rodar(mesa.server._dispatch(bruto))
    ms = (time.perf_counter() - t0) * 1000
    escrita_inteira.esperar_a_fila(10.0)
    monkeypatch.setattr(os, "fsync", fsync_original)
    monkeypatch.setattr(os, "replace", replace_original)
    corpo = json.loads(resposta) if resposta else None
    return ms, chamadas["fsync"], corpo, chamadas["replace"]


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
        ms, fsyncs, corpo, trocas = _rodar_o_gesto(mesa, metodo, params, monkeypatch)
        prazo = ipc_bridge.teto(metodo)
        linhas.append(f"{metodo:28s} {ms:8.1f} ms  fsync={fsyncs:2d}  trocas={trocas:2d}"
                      f"  teto={prazo:5.2f} s  {_desfecho(corpo)}")
        assert not (corpo or {}).get("error"), f"{metodo}: {_desfecho(corpo)}"
        if trocas:
            gravaram.add(metodo)
        if trocas and prazo < ipc_bridge.PRAZO_DE_QUEM_GRAVA_S:
            curtos.append(f"{metodo} (trocas={trocas}, teto {prazo} s)")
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


def test_nenhum_gesto_espera_o_fsync_para_responder(
    mesa: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    esperaram = []
    for metodo, params in GESTOS:
        _ms, fsyncs, corpo, trocas = _rodar_o_gesto(mesa, metodo, params, monkeypatch)
        assert not (corpo or {}).get("error"), f"{metodo}: {_desfecho(corpo)}"
        if fsyncs:
            esperaram.append(f"{metodo} (fsync={fsyncs}, trocas={trocas})")
    assert not esperaram, (
        "estes gestos esperam o disco girar antes de responder (o fsync de 224 ms na "
        f"mediana medida): {esperaram}")


GESTOS_SEM_DISCO: tuple[str, ...] = (
    "led.set", "trigger.set", "trigger.reset", "led.player_set", "led.player_brightness_set",
    "rumble.set",
)

DEMORA_DO_LACO_S = 1.2


def test_todo_metodo_do_registro_tem_o_prazo_da_sua_classe(mesa: Any) -> None:
    """O registro do serviço é a lista: pergunta e arrasto têm prazo curto; o resto, o de gesto."""
    from hefesto_dualsense4unix.app import ipc_bridge

    registro = set(mesa.server._handlers)
    proprios = set(ipc_bridge.TETOS) | {ipc_bridge.METODO_QUE_ESPERA_A_EXTENSAO}
    curtas = ipc_bridge.PERGUNTAS | ipc_bridge.ARRASTOS
    assert curtas <= registro, f"fora do registro: {sorted(curtas - registro)}"
    linhas, curtos = [], []
    for metodo in sorted(registro):
        prazo = ipc_bridge.teto(metodo)
        classe = "pergunta" if metodo in curtas else "gesto"
        linhas.append(f"{metodo:28s} {classe:8s} teto={prazo:5.2f} s")
        if classe == "gesto" and metodo not in proprios and prazo < ipc_bridge.PRAZO_DO_GESTO_S:
            curtos.append(f"{metodo} ({prazo} s)")
        if classe == "pergunta":
            assert prazo == ipc_bridge.TETO_PADRAO_S, f"{metodo}: {prazo} s"
    destino = os.environ.get("MEDIDA_DO_GESTO")
    if destino:
        with open(destino, "a", encoding="utf-8") as f:
            f.write("\n".join(linhas) + "\n")
    assert not curtos, f"gestos com o prazo de uma leitura: {curtos}"
    for metodo in GESTOS_SEM_DISCO:
        assert ipc_bridge.teto(metodo) == ipc_bridge.PRAZO_DO_GESTO_S, metodo


def test_o_gesto_sem_disco_nao_e_recusado_quando_o_servico_demora(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O serviço que responde em 1,2 s (a parada mediana do laço, 01/12) não sai como recusado."""
    from hefesto_dualsense4unix.app import ipc_bridge
    from hefesto_dualsense4unix.cli import ipc_client
    from tests.unit.test_o_prazo_de_cada_metodo_tem_um_dono import _ServicoLento

    caminho = tmp_path / "s"
    monkeypatch.setattr(ipc_client, "ipc_socket_path", lambda: caminho)
    servico = _ServicoLento(caminho, DEMORA_DO_LACO_S)
    chamadas = {
        "led.set": lambda: ipc_bridge.led_set_detalhado((1, 2, 3), uniq=U) is not None,
        "trigger.set": lambda: ipc_bridge.trigger_set_detalhado(
            "right", "Rigid", [4, 200], uniq=U)[0],
        "trigger.reset": lambda: ipc_bridge.trigger_reset_detalhado("right", uniq=U)[0],
        "led.player_set": lambda: ipc_bridge.player_leds_set_detalhado(
            (True, False, True, False, True), uniq=U) is not None,
        "led.player_brightness_set": lambda: ipc_bridge.player_led_brightness_set_detalhado(
            "fraco", uniq=U) is not None,
        "rumble.set": lambda: ipc_bridge.rumble_set_checked(30, 30, uniq=U)[0],
    }
    try:
        recusados = [m for m, chamar in chamadas.items() if not chamar()]
    finally:
        servico.parar()
    assert not recusados, (
        f"o serviço respondeu em {DEMORA_DO_LACO_S} s e a ponte desistiu antes: {recusados}")
    assert sorted(servico.pedidos) == sorted(GESTOS_SEM_DISCO)


def test_no_laco_da_tela_o_gesto_tem_o_prazo_curto_e_sai_mudo(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Um gesto chamado no fio do GTK com o laço rodando espera só o prazo de pergunta."""
    from gi.repository import GLib

    from hefesto_dualsense4unix.app import ipc_bridge
    from hefesto_dualsense4unix.cli import ipc_client
    from tests.unit.test_o_prazo_de_cada_metodo_tem_um_dono import _ServicoLento

    caminho = tmp_path / "s"
    monkeypatch.setattr(ipc_client, "ipc_socket_path", lambda: caminho)
    servico = _ServicoLento(caminho, None)
    laco = GLib.MainLoop()
    medida: dict[str, Any] = {}

    def no_laco() -> bool:
        t0 = time.perf_counter()
        try:
            medida["desfecho"] = ipc_bridge.pedir_ao_servico("led.set", {"rgb": [1, 2, 3]})
        finally:
            medida["s"] = time.perf_counter() - t0
            laco.quit()
        return False

    GLib.idle_add(no_laco)
    try:
        laco.run()
    finally:
        servico.parar()
    assert medida["s"] < ipc_bridge.TETO_PADRAO_S + 0.5, (
        f"o fio da tela esperou {medida['s']:.2f} s por um gesto")
    assert medida["desfecho"].estado == ipc_bridge.MUDO
    assert not ipc_bridge.no_laco_da_tela()
