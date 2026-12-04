"""O tato e a luz acordam na hora pela sessão da extensão e pela troca de perfil
(O-TATO-E-A-LUZ-ACORDAM-NA-HORA-PELA-SESSAO-E-PELO-PERFIL-01).

Em repouso o laço não tem relógio, e a sessão nova de uma extensão ou a troca de perfil só eram
vistas pelo fio do caderno do tique, que olha a assinatura de 1 em 1 s. Os donos que sabem na hora
(``Porta._mudaram_as_vivas`` e ``StateStore.set_active_profile``) avisam o caderno no mesmo gesto
(``acordar_quem_espera``); o fio segue como rede.

O relógio de mentira é o do fio: ``TETO_DA_ESPERA_S`` em uma hora, então o fio dorme durante a
prova inteira e só o aviso do dono pode acordar o laço, bem abaixo de 1 s.

MORDIDAS (28/11/2026, executadas sobre a cura e devolvidas, md5 conferido):

- sem o aviso do ``set_active_profile`` (``if False and avisar``): sete testes reprovam, entre
  eles ``test_a_troca_de_perfil_acorda_o_dono_antes_da_volta_do_fio``,
  ``test_a_troca_de_perfil_acorda_o_laco_do_tato_sem_esperar_o_fio`` e
  ``test_a_troca_de_perfil_acorda_o_laco_da_luz_sem_esperar_o_fio``;
- sem o ``acordar_quem_espera`` do ``_mudaram_as_vivas``:
  ``test_a_sessao_que_abre_acorda_o_dono_antes_da_volta_do_fio``;
- sem o ``_ligar_o_perfil_ao_caderno`` no ``avisar_quem_espera``: os mesmos sete do perfil;
- o ``_acordar_se_mudou`` acordando sem comparar a assinatura:
  ``test_a_assinatura_igual_nao_acorda_mesmo_com_o_aviso_do_dono`` e mais três.
"""
from __future__ import annotations

import asyncio
import contextlib
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.daemon import caderno_do_tique as ct
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
from hefesto_dualsense4unix.mods import porta as porta_mod
from hefesto_dualsense4unix.mods.porta import EscritorDoServico, Porta
from tests.unit.apelidos_de_mentira import ApelidosQueLembram

PRAZO_S = 0.3
VOLTA_DO_FIO_S = 3600.0


def _fio_dormindo(monkeypatch: pytest.MonkeyPatch, daemon: Any) -> ct.CadernoDoTique:
    """O fio do caderno de pé, com a volta de uma hora: ele não olha nada durante a prova."""
    monkeypatch.setattr(ct, "TETO_DA_ESPERA_S", VOLTA_DO_FIO_S)
    caderno = ct.CadernoDoTique(asyncio.new_event_loop(), ct._avisos_do(daemon))
    caderno.resposta("porta de apoio", 0, lambda: 0, VOLTA_DO_FIO_S, None)
    daemon._caderno_do_tique = caderno
    time.sleep(0.2)
    return caderno


def _soltar_o_fio(caderno: ct.CadernoDoTique) -> None:
    caderno._laco.close()
    caderno._acordar.set()


def _esperar(conta: list[int], minimo: int, prazo_s: float = PRAZO_S) -> bool:
    limite = time.monotonic() + prazo_s
    while len(conta) < minimo and time.monotonic() < limite:
        time.sleep(0.005)
    return len(conta) >= minimo


def test_a_troca_de_perfil_acorda_o_dono_antes_da_volta_do_fio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    daemon = SimpleNamespace(store=StateStore())
    acordou: list[int] = []
    caderno = _fio_dormindo(monkeypatch, daemon)
    try:
        ct.avisar_quem_espera(
            daemon, "p", lambda: acordou.append(1), lambda: daemon.store.active_profile)
        assert not _esperar(acordou, 1, 0.1), "o dono acordou sem gesto nenhum"
        inicio = time.monotonic()
        daemon.store.set_active_profile("b")
        assert _esperar(acordou, 1), "a troca de perfil esperou a volta do fio do caderno"
        assert time.monotonic() - inicio < PRAZO_S
    finally:
        _soltar_o_fio(caderno)


def test_o_mesmo_perfil_de_novo_nao_acorda(monkeypatch: pytest.MonkeyPatch) -> None:
    daemon = SimpleNamespace(store=StateStore())
    acordou: list[int] = []
    caderno = _fio_dormindo(monkeypatch, daemon)
    try:
        ct.avisar_quem_espera(
            daemon, "p", lambda: acordou.append(1), lambda: daemon.store.active_profile)
        daemon.store.set_active_profile("b")
        assert _esperar(acordou, 1)
        daemon.store.set_active_profile("b")
        assert not _esperar(acordou, 2, 0.2), "a releitura do mesmo perfil acordou o dono"
        assert ct.acordar_quem_espera(daemon) == 0
    finally:
        _soltar_o_fio(caderno)


def test_a_assinatura_igual_nao_acorda_mesmo_com_o_aviso_do_dono() -> None:
    daemon = SimpleNamespace(store=StateStore())
    acordou: list[int] = []
    ct.avisar_quem_espera(daemon, "p", lambda: acordou.append(1), lambda: "fixa")
    assert ct.acordar_quem_espera(daemon) == 0
    assert acordou == []


def test_o_aviso_do_dono_vale_para_o_tato_e_para_a_luz_juntos() -> None:
    daemon = SimpleNamespace(store=StateStore())
    tato: list[int] = []
    luz: list[int] = []
    for nome, conta in (("tato", tato), ("luz", luz)):
        ct.avisar_quem_espera(
            daemon, nome, lambda c=conta: c.append(1), lambda: daemon.store.active_profile)
    daemon.store.set_active_profile("b")
    assert tato == [1] and luz == [1]


def test_o_fio_depois_do_aviso_do_dono_nao_acorda_de_novo(monkeypatch: pytest.MonkeyPatch) -> None:
    daemon = SimpleNamespace(store=StateStore())
    acordou: list[int] = []
    caderno = _fio_dormindo(monkeypatch, daemon)
    try:
        ct.avisar_quem_espera(
            daemon, "p", lambda: acordou.append(1), lambda: daemon.store.active_profile)
        daemon.store.set_active_profile("b")
        assert _esperar(acordou, 1)
        caderno._vigiar()
        assert acordou == [1], "a volta do fio acordou de novo por uma mudança já avisada"
    finally:
        _soltar_o_fio(caderno)


def test_o_perfil_trocado_de_outra_thread_acorda_o_laco_do_dono(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    daemon = SimpleNamespace(store=StateStore())
    caderno = _fio_dormindo(monkeypatch, daemon)

    async def corrida() -> bool:
        laco = asyncio.get_running_loop()
        desperto = asyncio.Event()
        ct.avisar_quem_espera(
            daemon, "p", lambda: laco.call_soon_threadsafe(desperto.set),
            lambda: daemon.store.active_profile)
        threading.Thread(target=daemon.store.set_active_profile, args=("b",)).start()
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(desperto.wait(), PRAZO_S)
        return desperto.is_set()

    try:
        assert asyncio.run(corrida()), "a troca vinda de outra thread não acordou o laço"
    finally:
        _soltar_o_fio(caderno)


def test_a_troca_de_perfil_acorda_o_laco_do_tato_sem_esperar_o_fio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tiques: list[float] = []
    monkeypatch.setattr(tv.Passo, "tique_do_laco", lambda _p, agora: tiques.append(agora) or 0)
    caderno_do_fio: list[ct.CadernoDoTique] = []

    async def corrida() -> tuple[int, int]:
        parar = asyncio.Event()
        daemon = SimpleNamespace(_is_stopping=parar.is_set, bus=None, store=StateStore())
        motor = tv.TatoVivo([])
        motor.ouvido = SimpleNamespace(parar=lambda: None)
        tarefa = asyncio.create_task(tv.tato_vivo_loop(daemon, motor))
        try:
            await asyncio.sleep(0.2)
            monkeypatch.setattr(ct, "TETO_DA_ESPERA_S", VOLTA_DO_FIO_S)
            ct.no_caderno(daemon, "porta de apoio", 0, lambda: 0, periodo_s=VOLTA_DO_FIO_S)
            caderno_do_fio.append(daemon._caderno_do_tique)
            await asyncio.sleep(0.3)
            antes = len(tiques)
            daemon.store.set_active_profile("b")
            await asyncio.sleep(PRAZO_S)
            return antes, len(tiques)
        finally:
            parar.set()
            tarefa.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await tarefa

    try:
        antes, depois = asyncio.run(corrida())
    finally:
        for caderno in caderno_do_fio:
            _soltar_o_fio(caderno)
    assert depois - antes >= 1, "o tato seguiu dormindo depois da troca de perfil"


def test_a_troca_de_perfil_acorda_o_laco_da_luz_sem_esperar_o_fio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.daemon.subsystems import luz_animada as luz

    tiques: list[float] = []

    def tique(passo: Any, agora: float) -> int:
        tiques.append(agora)
        passo.em_repouso = True
        return 0

    monkeypatch.setattr(luz.Passo, "tique_do_laco", tique)
    caderno_do_fio: list[ct.CadernoDoTique] = []

    async def corrida() -> tuple[int, int]:
        daemon = SimpleNamespace(
            _is_stopping=lambda: False, store=StateStore(),
            controller=SimpleNamespace(primary_uniq=None))
        monkeypatch.setattr(ct, "TETO_DA_ESPERA_S", VOLTA_DO_FIO_S)
        ct.no_caderno(daemon, "porta de apoio", 0, lambda: 0, periodo_s=VOLTA_DO_FIO_S)
        caderno_do_fio.append(daemon._caderno_do_tique)
        tarefa = asyncio.create_task(
            luz.luz_animada_loop(daemon, SimpleNamespace(parar_tudo=lambda: None)))
        try:
            await asyncio.sleep(0.3)
            antes = len(tiques)
            daemon.store.set_active_profile("b")
            await asyncio.sleep(PRAZO_S)
            return antes, len(tiques)
        finally:
            tarefa.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await tarefa

    try:
        antes, depois = asyncio.run(corrida())
    finally:
        for caderno in caderno_do_fio:
            _soltar_o_fio(caderno)
    assert antes >= 1, "o laço da luz não deu o primeiro passo"
    assert depois - antes >= 1, "a luz seguiu dormindo depois da troca de perfil"


def test_a_sessao_que_abre_acorda_o_dono_antes_da_volta_do_fio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    daemon = SimpleNamespace(store=StateStore(), _mods_supervisor=SimpleNamespace(porta=None))
    vivas: dict[str, frozenset[str]] = {"agora": frozenset()}
    acordou: list[int] = []
    caderno = _fio_dormindo(monkeypatch, daemon)

    async def corrida() -> None:
        with tempfile.TemporaryDirectory(prefix="pr") as pasta:
            porta = Porta(Path(pasta) / "mods.sock", EventBus(),
                          escritor=EscritorDoServico(daemon),
                          o_jogo_escreve=lambda _u, _c: False, uniq_do_posto=lambda: None,
                          apelidos=ApelidosQueLembram())
            monkeypatch.setattr(porta, "vivas", lambda: vivas["agora"])
            daemon._mods_supervisor.porta = porta
            ct.avisar_quem_espera(
                daemon, "p", lambda: acordou.append(1), lambda: tv.extensoes_vivas_do(daemon))
            porta._mudaram_as_vivas()
            assert acordou == [], "o dono acordou sem sessão nova"
            vivas["agora"] = frozenset({"imersao"})
            porta._mudaram_as_vivas()
            assert acordou == [1], "a sessão nova esperou a volta do fio do caderno"
            porta._mudaram_as_vivas()
            assert acordou == [1], "a releitura sem mudança acordou o dono"
            vivas["agora"] = frozenset()
            porta._mudaram_as_vivas()
            assert acordou == [1, 1], "a sessão que fecha esperou a volta do fio do caderno"

    try:
        asyncio.run(corrida())
    finally:
        _soltar_o_fio(caderno)


def test_a_porta_sem_o_servico_nao_levanta_ao_avisar() -> None:
    assert porta_mod.EscritorDoServico is EscritorDoServico
    assert ct.acordar_quem_espera(SimpleNamespace()) == 0
