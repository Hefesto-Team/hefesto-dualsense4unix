"""A telemetria do jogo só acorda pelo aviso do perfil, pelo pacote ou pelo prazo da porta.

A-TELEMETRIA-SO-ACORDA-COM-O-PACOTE-DO-JOGO-01, pela D-2111-O-LACO-EM-REPOUSO-TEM-O-PASSO-DE-250-MS.
Laço asyncio de verdade, porta 0 no localhost, perfil num ``StateStore`` de verdade. MORDIDAS: o
``asyncio.sleep(1/60)`` de volta reprova o laço que dorme; sem o ``add_reader``, o pacote; sem o
``remove_reader``, a porta que fecha; sem o ``recuo_restante``, a porta ocupada; sem a assinatura
do ``avisar_quem_espera``, ``test_o_estilo_da_vista_acorda_pelo_fio_do_caderno``.
"""
from __future__ import annotations

import asyncio
import contextlib
import socket
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon import caderno_do_tique as ct
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
from hefesto_dualsense4unix.daemon.subsystems import telemetria_do_jogo as tj

PACOTE_SLED = (1).to_bytes(4, "little") + bytes(228)
ESTILO_DO_PERFIL = {"Corrida": "corrida", "Simulacao": "simulacao", "Tiro": "fps"}


class _Mesa:
    """O daemon de mentira, a telemetria e o que a volta contou."""

    def __init__(
        self, monkeypatch: pytest.MonkeyPatch, *, porta: int = 0, estilo_de_verdade: bool = False,
    ) -> None:
        self.parar = asyncio.Event()
        self.daemon = SimpleNamespace(_is_stopping=self.parar.is_set, store=StateStore())
        self.tel = tj.TelemetriaDoJogo(porta=porta)
        self.voltas = 0
        andar = self.tel.andar

        def contando(agora: float, estilo: str | None) -> int:
            self.voltas += 1
            return andar(agora, estilo)

        monkeypatch.setattr(self.tel, "andar", contando)
        if not estilo_de_verdade:
            monkeypatch.setattr(
                tv, "estilo_ativo",
                lambda d: ESTILO_DO_PERFIL.get(d.store.active_profile or ""))
        self.tarefa: asyncio.Task[None] | None = None

    def trocar_o_perfil(self, nome: str) -> None:
        self.daemon.store.set_active_profile(nome)

    async def subir(self) -> None:
        self.tarefa = asyncio.create_task(tj.telemetria_loop(self.daemon, self.tel))
        await asyncio.sleep(0.05)

    async def descer(self) -> None:
        if self.tarefa is None:
            return
        self.tarefa.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self.tarefa


async def _ate(condicao: Callable[[], bool], limite_s: float = 2.0) -> bool:
    fim = asyncio.get_running_loop().time() + limite_s
    while not condicao():
        if asyncio.get_running_loop().time() > fim:
            return False
        await asyncio.sleep(0.005)
    return True


def test_sem_a_corrida_o_laco_dorme_sem_prazo(monkeypatch: pytest.MonkeyPatch) -> None:
    async def corrida() -> tuple[int, int, bool]:
        mesa = _Mesa(monkeypatch)
        mesa.trocar_o_perfil("Tiro")
        try:
            await mesa.subir()
            primeira = mesa.voltas
            await asyncio.sleep(0.5)
            return primeira, mesa.voltas, mesa.tel.aberta
        finally:
            await mesa.descer()

    primeira, depois, aberta = asyncio.run(corrida())
    assert primeira == 1 and not aberta
    assert depois == 1, f"o laço seguiu girando sem a Corrida: {depois} voltas em 0,5 s"


def test_o_aviso_do_perfil_abre_a_porta_e_o_estilo_que_sai_a_fecha(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def corrida() -> dict[str, Any]:
        mesa = _Mesa(monkeypatch)
        mesa.trocar_o_perfil("Tiro")
        visto: dict[str, Any] = {}
        try:
            await mesa.subir()
            mesa.trocar_o_perfil("Corrida")
            visto["abriu"] = await _ate(lambda: mesa.tel.aberta)
            await asyncio.sleep(0.2)
            visto["voltas_abertas"] = mesa.voltas
            mesa.trocar_o_perfil("Simulacao")
            await asyncio.sleep(0.2)
            visto["seguiu_aberta"] = mesa.tel.aberta
            mesa.trocar_o_perfil("Tiro")
            visto["fechou"] = await _ate(lambda: not mesa.tel.aberta)
            parada = mesa.voltas
            await asyncio.sleep(0.5)
            visto["voltas_depois"] = mesa.voltas - parada
            return visto
        finally:
            await mesa.descer()

    visto = asyncio.run(corrida())
    assert visto["abriu"], "o perfil da Corrida não acordou o laço: a porta não abriu"
    assert visto["voltas_abertas"] == 2, "a porta aberta girou o laço sem pacote nem aviso"
    assert visto["seguiu_aberta"], "da Corrida para a Simulação a porta não fica aberta"
    assert visto["fechou"], "o estilo que saiu não fechou a porta"
    assert visto["voltas_depois"] == 0, "fechada a porta, o laço voltou a girar"


def test_o_pacote_do_jogo_acorda_o_laco_sem_volta(monkeypatch: pytest.MonkeyPatch) -> None:
    async def corrida() -> tuple[bool, int, int, int]:
        mesa = _Mesa(monkeypatch)
        mesa.trocar_o_perfil("Corrida")
        try:
            await mesa.subir()
            assert mesa.tel.aberta
            antes = mesa.voltas
            destino = mesa.tel.endereco_escutado
            assert destino is not None
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as jogo:
                jogo.sendto(PACOTE_SLED, destino)
            chegou = await _ate(lambda: mesa.tel.ultimo is not None, 1.0)
            return chegou, mesa.voltas - antes, mesa.tel.contadores["pacotes"], antes
        finally:
            await mesa.descer()

    chegou, voltas, pacotes, antes = asyncio.run(corrida())
    assert antes == 1
    assert chegou and pacotes == 1, "o pacote do jogo não chegou ao estado: ninguém o leu"
    assert voltas == 0, "o pacote só foi lido por uma volta do laço, não pela chegada"


def test_a_porta_que_fecha_sai_do_laco(monkeypatch: pytest.MonkeyPatch) -> None:
    async def corrida() -> tuple[bool, bool, Any]:
        mesa = _Mesa(monkeypatch)
        mesa.trocar_o_perfil("Corrida")
        laco = asyncio.get_running_loop()
        try:
            await mesa.subir()
            assert mesa.tel.aberta
            socket_aberto = mesa.tel._socket
            assert socket_aberto is not None
            fd = socket_aberto.fileno()
            mesa.trocar_o_perfil("Tiro")
            fechou = await _ate(lambda: not mesa.tel.aberta)
            ainda_no_laco = laco.remove_reader(fd)
        finally:
            await mesa.descer()
        return fechou, ainda_no_laco, getattr(mesa.daemon, "_avisos_do_tique", None)

    fechou, ainda_no_laco, avisos = asyncio.run(corrida())
    assert fechou
    assert not ainda_no_laco, "o descritor da porta fechada seguiu no laço"
    assert avisos == {}, "a tarefa que terminou deixou o aviso no caderno"


def test_a_porta_ocupada_vira_prazo_e_nao_laco(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tj, "RECUO_DA_ABERTURA_S", 1.0)

    async def corrida() -> dict[str, Any]:
        dono = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        dono.bind((tj.ENDERECO, 0))
        mesa = _Mesa(monkeypatch, porta=dono.getsockname()[1])
        mesa.trocar_o_perfil("Corrida")
        visto: dict[str, Any] = {}
        try:
            await mesa.subir()
            await asyncio.sleep(0.5)
            visto["voltas_no_recuo"] = mesa.voltas
            visto["aberta_no_recuo"] = mesa.tel.aberta
            dono.close()
            visto["abriu"] = await _ate(lambda: mesa.tel.aberta, 3.0)
            visto["voltas_ao_abrir"] = mesa.voltas
            return visto
        finally:
            dono.close()
            await mesa.descer()

    visto = asyncio.run(corrida())
    assert visto["voltas_no_recuo"] == 1 and not visto["aberta_no_recuo"], (
        "a porta recusada girou o laço antes do prazo do recuo")
    assert visto["abriu"], "a porta recusada não tentou de novo no prazo"
    assert visto["voltas_ao_abrir"] >= 2


def test_a_volta_que_falha_tenta_de_novo_no_prazo_curto(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tj, "RECUO_DA_FALHA_S", 0.02)

    async def corrida() -> tuple[int, bool]:
        mesa = _Mesa(monkeypatch)
        mesa.trocar_o_perfil("Corrida")

        def quebra(_agora: float, _estilo: Any) -> int:
            mesa.voltas += 1
            raise RuntimeError("a volta quebra sempre")

        monkeypatch.setattr(mesa.tel, "andar", quebra)
        try:
            await mesa.subir()
            await asyncio.sleep(0.3)
            return mesa.voltas, mesa.tarefa is not None and not mesa.tarefa.done()
        finally:
            await mesa.descer()

    voltas, viva = asyncio.run(corrida())
    assert viva, "a tarefa terminou calada"
    assert voltas >= 5, "a volta que falhou não foi tentada de novo"


def test_o_aviso_que_nao_muda_a_assinatura_nao_acorda_o_laco(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def corrida() -> tuple[int, int, int]:
        mesa = _Mesa(monkeypatch)
        mesa.trocar_o_perfil("Tiro")
        try:
            await mesa.subir()
            mesa.trocar_o_perfil("Corrida")
            await asyncio.sleep(0.1)
            acordadas = mesa.voltas
            eco = ct.acordar_quem_espera(mesa.daemon)
            await asyncio.sleep(0.1)
            return acordadas, eco, mesa.voltas
        finally:
            await mesa.descer()

    acordadas, eco, voltas = asyncio.run(corrida())
    assert acordadas == 2, "o `set_active_profile` não acordou o laço na hora"
    assert eco == 0 and voltas == 2, "o aviso sem assinatura nova acordou o laço"


def test_o_estilo_da_vista_acorda_pelo_fio_do_caderno(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ct, "TETO_DA_ESPERA_S", 0.05)
    monkeypatch.setattr(tv, "_VISTA_LIDA", ("Corrida", {"estilo": "fps"}))

    async def corrida() -> dict[str, bool]:
        mesa = _Mesa(monkeypatch, estilo_de_verdade=True)
        mesa.trocar_o_perfil("Corrida")
        ct.no_caderno(mesa.daemon, "prova", None, lambda: None, periodo_s=60.0)
        visto: dict[str, bool] = {}
        try:
            await mesa.subir()
            visto["fechada"] = not mesa.tel.aberta
            monkeypatch.setattr(tv, "_VISTA_LIDA", ("Corrida", {"estilo": "corrida"}))
            visto["abriu"] = await _ate(lambda: mesa.tel.aberta)
            mesa.trocar_o_perfil("Tiro")
            visto["fechou"] = await _ate(lambda: not mesa.tel.aberta)
            monkeypatch.setattr(tv, "_VISTA_LIDA", ("Tiro", {"estilo": "simulacao"}))
            visto["reabriu"] = await _ate(lambda: mesa.tel.aberta)
            return visto
        finally:
            await mesa.descer()

    visto = asyncio.run(corrida())
    assert visto["fechada"], "o estilo de tiro abriu a porta"
    assert visto["abriu"], "o estilo trocado no mesmo perfil não acordou o laço pelo caderno"
    assert visto["fechou"], "a troca de perfil não fechou a porta"
    assert visto["reabriu"], "a vista do perfil novo, lida depois da troca, não abriu a porta"
