"""A vigia das extensões não desiste nem morre calada (29/11/2026).

A sprint A-VIGIA-DAS-EXTENSOES-NAO-DESISTE-NEM-MORRE-CALADA-01, decisão
D-2911-A-VIGIA-NAO-DESISTE-NEM-MORRE-CALADA (a validar pelo usuário):

1. depois da rajada de quedas (1, 2 e 4 s) o supervisor marca «parou» com o motivo e entra num
   degrau longo (5 min de fábrica, o que a dica da chave promete; o teto que dobra fica de
   parâmetro) em vez de largar a extensão: passado o degrau, abre de
   novo; 60 s de pé zeram a conta; mudar o registro da extensão acorda a espera e zera a conta;
2. o corpo da volta da vigia fica num ``try`` que registra ``mods_vigia_falhou`` com o traceback e
   segue (ligar, desligar, instalar e atualizar seguem obedecidos), e a tarefa ganha um retorno
   de término que registra ``mods_vigia_terminou``.

Com o supervisor de verdade e o relógio encolhido (os degraus em décimos de segundo); só o
``_abrir`` é de mentira. Vale para o serviço, igual para cabo, rádio e os quatro controles.

MORDIDAS (29/11/2026, executadas sobre a cura e devolvidas, md5 conferido):

- o ``return`` devolvido depois do «parou» no ``_cuidar`` reprova
  ``test_quatro_quedas_marcam_parou_e_passado_o_degrau_abre_de_novo`` e
  ``test_o_degrau_dobra_ate_o_teto``;
- o ``try`` tirado da volta da vigia reprova
  ``test_a_volta_que_levanta_nao_derruba_a_vigia_e_fica_no_diario``;
- o ``acordar.set()`` tirado do ``reconciliar`` reprova
  ``test_mudar_o_registro_acorda_a_espera_e_zera_a_conta``;
- o teto de fábrica de volta a 1 h reprova
  ``test_de_fabrica_toda_espera_longa_e_a_que_a_dica_da_chave_promete``.
"""
# ruff: noqa: F811
from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from hefesto_dualsense4unix.mods import instalador
from hefesto_dualsense4unix.mods import supervisor as sup
from hefesto_dualsense4unix.mods.instalador import Lugares, instalar
from hefesto_dualsense4unix.mods.porta import Porta
from tests.unit.test_as_modificacoes_rodam_fora_do_daemon import (  # noqa: F401
    _ate,
    _ligar_vendo,
    _manifesto,
    _supervisor,
    curto,
    lar,
)


class _Processo:
    """O processo de mentira: vive ``vida_s`` e morre com o código dado."""

    def __init__(self, vida_s: float, codigo: int) -> None:
        self.pid = 4_000_000
        self.returncode: int | None = None
        self._vida = vida_s
        self._codigo = codigo

    async def wait(self) -> int:
        if self._vida:
            await asyncio.sleep(self._vida)
        self.returncode = self._codigo
        return self._codigo


def _instalada(curto, lar: Lugares) -> None:
    pasta = curto / "fonte-exemplo"
    pasta.mkdir()
    import json

    (pasta / "hefesto-mod.json").write_text(json.dumps(_manifesto()), encoding="utf-8")
    (pasta / "mod.py").write_text("pass\n", encoding="utf-8")
    instalar(str(pasta), lugares=lar)
    _ligar_vendo("exemplo", lar)


def _com_o_duble(curto, lar: Lugares, mp: pytest.MonkeyPatch, *, vida_s: float = 0.0,
             **mais: Any) -> tuple[sup.Supervisor, list[float], list[tuple[str, int]]]:
    _instalada(curto, lar)
    supervisor = _supervisor(lar, procurar_bwrap=False, esperas=(0.0, 0.0, 0.0),
                             intervalo_s=0.02, prazo_da_apresentacao_s=None, **mais)
    aberturas: list[float] = []
    estados: list[tuple[str, int]] = []

    async def abrir(vigiada: sup._Vigiada, manifesto: Any, diario: Any) -> _Processo:
        aberturas.append(time.monotonic())
        vigiada.ficha = f"ficha-{len(aberturas)}"
        processo = _Processo(vida_s, 7)
        vigiada.processo = processo  # type: ignore[assignment]
        return processo

    marcar = supervisor._marcar

    def marcar_vendo(mod_id: str, estado: sup.EstadoDaModificacao) -> None:
        estados.append((estado.estado, estado.quedas))
        marcar(mod_id, estado)

    mp.setattr(supervisor, "_abrir", abrir)
    mp.setattr(supervisor, "_marcar", marcar_vendo)
    return supervisor, aberturas, estados


def _estado(supervisor: sup.Supervisor) -> str:
    atual = supervisor.estado_de("exemplo")
    return atual.estado if atual is not None else ""


def test_quatro_quedas_marcam_parou_e_passado_o_degrau_abre_de_novo(
        curto, lar: Lugares, monkeypatch: pytest.MonkeyPatch) -> None:
    """D-2911-A-VIGIA-NAO-DESISTE-NEM-MORRE-CALADA: na quarta queda, «parou» com o motivo, e a
    extensão não é largada: passado o degrau longo, o ``_abrir`` é chamado de novo."""
    supervisor, aberturas, estados = _com_o_duble(
        curto, lar, monkeypatch, espera_longa_s=0.4, teto_da_espera_longa_s=0.4)

    async def corrida() -> None:
        await supervisor.iniciar()
        try:
            await _ate(lambda: _estado(supervisor) == "parou")
            parou_em = time.monotonic()
            linha = supervisor.estado_de("exemplo")
            assert linha is not None and linha.quedas == 4
            assert linha.motivo == "Caiu 4 vezes seguidas (código 7)."
            assert len(aberturas) == 4
            await asyncio.sleep(0.15)
            assert len(aberturas) == 4, "reabriu antes do degrau"
            await _ate(lambda: len(aberturas) > 4)
            assert time.monotonic() - parou_em >= 0.3
            assert ("ligando", 0) in estados[4:] or ("voltando", 0) in estados[4:], estados
        finally:
            await supervisor.parar()

    asyncio.run(corrida())


def test_o_degrau_dobra_ate_o_teto() -> None:
    """D-2911-A-VIGIA-NAO-DESISTE-NEM-MORRE-CALADA: com teto de 1 h, 5, 10, 20, 40 e 60 min."""
    supervisor = SimpleNamespace(espera_longa_s=300.0, teto_da_espera_longa_s=3600.0)
    degraus = [sup.Supervisor._o_degrau(supervisor, n) for n in range(7)]  # type: ignore[arg-type]
    assert [d / 60 for d in degraus] == [5, 10, 20, 40, 60, 60, 60]


def test_de_fabrica_toda_espera_longa_e_a_que_a_dica_da_chave_promete() -> None:
    """D-2911-A-VIGIA-NAO-DESISTE-NEM-MORRE-CALADA: a tela diz o que o serviço faz; a dica
    escolhida diz «5 min», e de fábrica toda tentativa sozinha vem em 5 min, não só a primeira."""
    supervisor = SimpleNamespace(espera_longa_s=sup.ESPERA_LONGA_S,
                                 teto_da_espera_longa_s=sup.TETO_DA_ESPERA_LONGA_S)
    degraus = {sup.Supervisor._o_degrau(supervisor, n) for n in range(7)}  # type: ignore[arg-type]
    assert degraus == {sup.ESPERA_LONGA_S}
    assert f"em {sup.ESPERA_LONGA_S / 60:g} min" in exp.DICA_DE_TENTAR


def test_a_rajada_seguinte_espera_o_degrau_dobrado(
        curto, lar: Lugares, monkeypatch: pytest.MonkeyPatch) -> None:
    """D-2911-A-VIGIA-NAO-DESISTE-NEM-MORRE-CALADA: a espera entre as rajadas cresce."""
    supervisor, aberturas, _ = _com_o_duble(
        curto, lar, monkeypatch, espera_longa_s=0.1, teto_da_espera_longa_s=0.3)

    async def corrida() -> None:
        await supervisor.iniciar()
        try:
            await _ate(lambda: len(aberturas) >= 12, prazo=20)
        finally:
            await supervisor.parar()

    asyncio.run(corrida())
    primeira, segunda, terceira = (aberturas[4] - aberturas[3], aberturas[8] - aberturas[7],
                                   aberturas[12 - 1] - aberturas[12 - 2])
    assert primeira >= 0.09 and segunda >= 0.19, (primeira, segunda, terceira)


def test_sessenta_segundos_de_pe_zeram_a_conta(
        curto, lar: Lugares, monkeypatch: pytest.MonkeyPatch) -> None:
    """D-2911-A-VIGIA-NAO-DESISTE-NEM-MORRE-CALADA: a que vive o tempo de estável antes de cada
    queda nunca chega ao «parou», por mais que caia."""
    supervisor, aberturas, estados = _com_o_duble(
        curto, lar, monkeypatch, vida_s=0.12, estavel_s=0.05,
        espera_longa_s=30.0, teto_da_espera_longa_s=30.0)

    async def corrida() -> None:
        await supervisor.iniciar()
        try:
            await _ate(lambda: len(aberturas) >= 7, prazo=20)
        finally:
            await supervisor.parar()

    asyncio.run(corrida())
    assert all(e != "parou" for e, _ in estados), estados
    assert {q for e, q in estados if e == "voltando"} == {1}, estados


def test_mudar_o_registro_acorda_a_espera_e_zera_a_conta(
        curto, lar: Lugares, monkeypatch: pytest.MonkeyPatch) -> None:
    """D-2911-A-VIGIA-NAO-DESISTE-NEM-MORRE-CALADA: parada no degrau de 30 s, a extensão volta
    na hora em que o registro da extensão muda, com a conta de quedas em zero."""
    supervisor, aberturas, estados = _com_o_duble(
        curto, lar, monkeypatch, espera_longa_s=30.0, teto_da_espera_longa_s=30.0)

    async def corrida() -> None:
        await supervisor.iniciar()
        try:
            await _ate(lambda: _estado(supervisor) == "parou" and len(aberturas) == 4)
            await _ate(lambda: supervisor._vigiadas["exemplo"].na_espera_longa)
            instalador.mudar_o_registro(
                lar, lambda r: setattr(r["exemplo"], "atualiza_sozinha", False))
            await _ate(lambda: len(aberturas) > 4, prazo=10)
            assert estados[estados.index(("parou", 4)) + 1] in (("ligando", 0), ("voltando", 0))
        finally:
            await supervisor.parar()

    asyncio.run(corrida())


def test_desligar_a_extensao_parada_no_degrau_a_solta(
        curto, lar: Lugares, monkeypatch: pytest.MonkeyPatch) -> None:
    """D-2911-A-VIGIA-NAO-DESISTE-NEM-MORRE-CALADA: a espera longa obedece à parada."""
    supervisor, aberturas, _ = _com_o_duble(
        curto, lar, monkeypatch, espera_longa_s=30.0, teto_da_espera_longa_s=30.0)

    async def corrida() -> None:
        await supervisor.iniciar()
        try:
            await _ate(lambda: _estado(supervisor) == "parou")
            tarefa = supervisor._vigiadas["exemplo"].tarefa
            await supervisor._parar_uma("exemplo", "desligada")
            assert tarefa is not None and tarefa.done()
            assert len(aberturas) == 4
        finally:
            await supervisor.parar()

    asyncio.run(corrida())


class _Diario:
    def __init__(self) -> None:
        self.linhas: list[tuple[str, dict[str, Any]]] = []

    def __getattr__(self, nivel: str) -> Any:
        return lambda evento, **campos: self.linhas.append((evento, campos))


def test_a_volta_que_levanta_nao_derruba_a_vigia_e_fica_no_diario(
        curto, lar: Lugares, monkeypatch: pytest.MonkeyPatch) -> None:
    """D-2911-A-VIGIA-NAO-DESISTE-NEM-MORRE-CALADA: o ``_comecar`` do laço dos aparelhos que
    levanta ``OSError`` (a porta que não abre o soquete) deixa ``mods_vigia_falhou`` com o
    traceback, e a volta seguinte ainda chama o ``_conferir_o_registro``."""
    supervisor, aberturas, _ = _com_o_duble(
        curto, lar, monkeypatch, vida_s=30.0, espera_longa_s=30.0)
    diario = _Diario()
    monkeypatch.setattr(sup, "logger", diario)
    conferencias: list[int] = []
    original = supervisor._conferir_o_registro

    async def conferir() -> None:
        conferencias.append(1)
        await original()

    async def abrir_o_soquete() -> None:
        raise OSError("sem soquete")

    async def conferir_uma(mod_id: str, vigiada: sup._Vigiada) -> None:
        await supervisor._comecar(supervisor._registro_lido[mod_id])

    async def corrida() -> None:
        await supervisor.iniciar()
        try:
            await _ate(lambda: len(aberturas) == 1)
            monkeypatch.setattr(supervisor, "_conferir_o_registro", conferir)
            monkeypatch.setattr(supervisor, "_conferir_uma", conferir_uma)
            monkeypatch.setattr(supervisor.porta, "iniciar", abrir_o_soquete)
            monkeypatch.setattr(Porta, "aberta", property(lambda self: False))
            await _ate(lambda: any(e == "mods_vigia_falhou" for e, _ in diario.linhas))
            falhas = len(conferencias)
            await _ate(lambda: len(conferencias) > falhas + 1)
            assert supervisor._laco is not None and not supervisor._laco.done()
        finally:
            await supervisor.parar()

    asyncio.run(corrida())
    campos = next(c for e, c in diario.linhas if e == "mods_vigia_falhou")
    assert campos["err"] == "sem soquete" and campos["exc_info"] is True


def test_a_tarefa_da_vigia_que_termina_deixa_linha_no_diario(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """D-2911-A-VIGIA-NAO-DESISTE-NEM-MORRE-CALADA: o retorno de término registra o fim que não
    foi o cancelamento do ``parar``, e fica calado no cancelamento."""
    diario = _Diario()
    monkeypatch.setattr(sup, "logger", diario)

    async def morre() -> None:
        raise RuntimeError("a vigia caiu")

    async def corrida() -> None:
        quebrada = asyncio.create_task(morre())
        quebrada.add_done_callback(sup._registrar_o_termino_da_vigia)
        parada = asyncio.create_task(asyncio.Event().wait())
        parada.add_done_callback(sup._registrar_o_termino_da_vigia)
        await asyncio.sleep(0.05)
        parada.cancel()
        await asyncio.sleep(0.05)

    asyncio.run(corrida())
    assert [e for e, _ in diario.linhas] == ["mods_vigia_terminou"]
    assert diario.linhas[0][1]["err"] == "a vigia caiu"


def test_a_tarefa_do_registro_nasce_com_o_retorno_de_termino(
        curto, lar: Lugares, monkeypatch: pytest.MonkeyPatch) -> None:
    """D-2911-A-VIGIA-NAO-DESISTE-NEM-MORRE-CALADA: o ``iniciar`` liga o retorno à tarefa
    ``mods-registro``."""
    supervisor = _supervisor(lar, procurar_bwrap=False)

    async def corrida() -> list[Any]:
        await supervisor.iniciar()
        try:
            assert supervisor._laco is not None
            return list(supervisor._laco._callbacks)  # type: ignore[attr-defined]
        finally:
            await supervisor.parar()

    chamadas = [c[0] for c in asyncio.run(corrida())]
    assert sup._registrar_o_termino_da_vigia in chamadas


def test_a_dica_da_chave_vermelha_diz_a_proxima_tentativa_sozinha() -> None:
    """D-2911-A-VIGIA-NAO-DESISTE-NEM-MORRE-CALADA: o contrato do desenho escolhido; a recusada,
    que o serviço não reabre sozinho, segue mandando desligar e ligar."""
    parou = exp._chave_html(exp.Extensao(
        "exemplo", "Minha extensão", "d",
        "#modificacao", processo="parou",  # (noqa-acento)
        porque="Caiu quatro vezes seguidas: o Bluetooth não respondeu."))
    assert ('data-dica="Caiu quatro vezes seguidas: o Bluetooth não respondeu. '
            'Tenta de novo em 5 min; ou desligue e ligue."') in parou
    assert 'class="nj-tog ligado vermelho"' in parou
    recusada = exp._chave_html(exp.Extensao(
        "exemplo", "Minha extensão", "d",
        "#modificacao", processo="recusada", porque="Falta."))  # (noqa-acento)
    assert "Desligue e ligue para tentar de novo." in recusada and "5 min" not in recusada
