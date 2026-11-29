"""A extensão só fica verde depois de se apresentar (29/11/2026).

A sprint A-EXTENSAO-SO-FICA-VERDE-DEPOIS-DE-SE-APRESENTAR-01, decisão
D-2911-A-EXTENSAO-SO-FICA-VERDE-DEPOIS-DE-SE-APRESENTAR (a validar pelo usuário): a extensão com
processo que declara permissão que passa pela porta fica «ligando» até a ficha se apresentar
(``mod.ola``) e só então vira «rodando»; sem a apresentação no prazo (20 s) fica «sem_resposta»,
amarela, com o rótulo «Não respondeu» e a última linha do diário, sem matar; a que não passa pela
porta (Bluetooth, rede, tema) fica de fora pelo manifesto. A D-2310-A-CHAVE-DIZ-O-QUE-O-SERVICO-FEZ
ganha o estado novo. Vale para o serviço, igual para cabo, rádio e os quatro controles.

Com o supervisor e a porta de verdade; só o processo e o ``_abrir`` são de mentira, e a
apresentação entra pelo ``_apresentar`` da porta, que confere a ficha e o ``SO_PEERCRED``.

MORDIDAS (29/11/2026, executadas sobre a cura e devolvidas, md5 conferido):

- o «rodando» devolvido logo depois do ``_abrir`` no ``_cuidar`` reprova
  ``test_o_processo_que_nao_se_apresentou_fica_sem_resposta_com_o_motivo`` e
  ``test_antes_de_se_apresentar_a_chave_diz_ligando_com_o_pid``;
- o ``passa_pela_porta`` sempre verdadeiro reprova
  ``test_a_extensao_sem_porta_por_desenho_fica_rodando_sem_esperar``;
- o ``evento.set()`` tirado do ``_apresentar`` reprova ``test_o_que_diz_mod_ola_fica_rodando`` e
  ``test_o_filho_de_verdade_que_diz_mod_ola_pelo_soquete_fica_rodando`` (o processo de verdade,
  pelo soquete da porta); o «rodando» devolvido reprova também
  ``test_o_filho_de_verdade_que_nunca_diz_mod_ola_fica_sem_resposta_e_vivo``.
"""
# ruff: noqa: F811
from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from hefesto_dualsense4unix.mods import supervisor as sup
from hefesto_dualsense4unix.mods.instalador import _ESTADOS_VIVOS, Lugares
from hefesto_dualsense4unix.mods.manifesto import Manifesto, passa_pela_porta
from tests.unit.test_as_modificacoes_rodam_fora_do_daemon import (  # noqa: F401
    _ate,
    _instalar_e_ligar,
    _manifesto,
    _relato,
    _supervisor,
    curto,
    lar,
)


class _Processo:
    """O processo de mentira: vive até o teste mandar morrer, e nunca recebe sinal."""

    def __init__(self) -> None:
        self.pid = os.getpid()
        self.returncode: int | None = None
        self._fim = asyncio.Event()
        self.sinais: list[int] = []

    async def wait(self) -> int:
        await self._fim.wait()
        assert self.returncode is not None
        return self.returncode

    def morrer(self, codigo: int = 1) -> None:
        self.returncode = codigo
        self._fim.set()


def _supervisor_com_o_duble(lar: Lugares, mp: pytest.MonkeyPatch, **mais: Any) -> tuple[
        sup.Supervisor, list[_Processo], list[str]]:
    supervisor = _supervisor(lar, procurar_bwrap=False, esperas=(0.0, 0.0, 0.0), **mais)
    processos: list[_Processo] = []
    fichas: list[str] = []

    async def abrir(vigiada: sup._Vigiada, manifesto: Manifesto, diario: Path) -> _Processo:
        processo = _Processo()
        vigiada.ficha = f"ficha-{len(processos)}"
        vigiada.processo = processo  # type: ignore[assignment]
        supervisor.porta.registrar(vigiada.ficha, manifesto.id, processo.pid,
                                   manifesto.permissoes)
        processos.append(processo)
        fichas.append(vigiada.ficha)
        return processo

    mp.setattr(supervisor, "_abrir", abrir)
    return supervisor, processos, fichas


def _apresentar(supervisor: sup.Supervisor, ficha: str) -> None:
    supervisor.porta._apresentar({"ficha": ficha}, (os.getpid(), os.getuid(), os.getgid()))


def _estado(supervisor: sup.Supervisor) -> str:
    atual = supervisor.estado_de("exemplo")
    return atual.estado if atual is not None else ""


def _manifesto_de(**mais: Any) -> Manifesto:
    return Manifesto.model_validate(_manifesto(**mais))


async def _cuidar(supervisor: sup.Supervisor, manifesto: Manifesto) -> tuple[
        sup._Vigiada, asyncio.Task[None]]:
    vigiada = sup._Vigiada(manifesto.id)
    supervisor._vigiadas[manifesto.id] = vigiada
    return vigiada, asyncio.create_task(supervisor._cuidar(vigiada, manifesto))


async def _parar(vigiada: sup._Vigiada, tarefa: asyncio.Task[None],
                 processos: list[_Processo]) -> None:
    vigiada.quer_parar.set()
    for processo in processos:
        processo.morrer(0)
    await asyncio.wait_for(tarefa, 5)


def test_o_prazo_de_fabrica_e_de_20_segundos() -> None:
    """D-2911-A-EXTENSAO-SO-FICA-VERDE-DEPOIS-DE-SE-APRESENTAR: o prazo da sprint."""
    assert sup.PRAZO_DA_APRESENTACAO_S == 20.0


def test_antes_de_se_apresentar_a_chave_diz_ligando_com_o_pid(
        lar: Lugares, monkeypatch: pytest.MonkeyPatch) -> None:
    """D-2911-A-EXTENSAO-SO-FICA-VERDE-DEPOIS-DE-SE-APRESENTAR: com o processo de pé e a ficha
    muda, o estado é «ligando» (já com o pid), nunca «rodando»."""
    supervisor, processos, _ = _supervisor_com_o_duble(
        lar, monkeypatch, prazo_da_apresentacao_s=30.0)

    async def corrida() -> None:
        vigiada, tarefa = await _cuidar(supervisor, _manifesto_de())
        await _ate(lambda: bool(processos) and _estado(supervisor) == "ligando")
        assert supervisor.estado_de("exemplo").pid == processos[0].pid  # type: ignore[union-attr]
        await asyncio.sleep(0.2)
        assert _estado(supervisor) == "ligando"
        await _parar(vigiada, tarefa, processos)

    asyncio.run(corrida())


def test_o_processo_que_nao_se_apresentou_fica_sem_resposta_com_o_motivo(
        lar: Lugares, monkeypatch: pytest.MonkeyPatch) -> None:
    """D-2911-A-EXTENSAO-SO-FICA-VERDE-DEPOIS-DE-SE-APRESENTAR: passado o prazo, «sem_resposta»
    com o motivo e a última linha do diário, e o processo segue vivo (nada o mata)."""
    supervisor, processos, _ = _supervisor_com_o_duble(
        lar, monkeypatch, prazo_da_apresentacao_s=0.1)
    diario = sup.diario_da_extensao(lar, "exemplo")
    diario.parent.mkdir(parents=True, exist_ok=True)
    diario.write_bytes(b"10:00:01 abrindo\n10:00:02 esperando o soquete do aparelho\n")

    async def corrida() -> None:
        vigiada, tarefa = await _cuidar(supervisor, _manifesto_de())
        await _ate(lambda: _estado(supervisor) == "sem_resposta")
        linha = supervisor.estado_de("exemplo")
        assert linha is not None
        assert linha.motivo.endswith("Não se apresentou em 0.1 s. A última linha:")
        assert linha.ultima_linha == "esperando o soquete do aparelho"
        assert linha.pid == processos[0].pid
        assert processos[0].returncode is None and processos[0].sinais == []
        await _parar(vigiada, tarefa, processos)

    asyncio.run(corrida())


def test_sem_a_ultima_linha_o_motivo_nao_promete_uma(
        lar: Lugares, monkeypatch: pytest.MonkeyPatch) -> None:
    """D-2911-A-EXTENSAO-SO-FICA-VERDE-DEPOIS-DE-SE-APRESENTAR: diário vazio, motivo curto."""
    supervisor, processos, _ = _supervisor_com_o_duble(
        lar, monkeypatch, prazo_da_apresentacao_s=0.05)

    async def corrida() -> None:
        vigiada, tarefa = await _cuidar(supervisor, _manifesto_de())
        await _ate(lambda: _estado(supervisor) == "sem_resposta")
        linha = supervisor.estado_de("exemplo")
        assert linha is not None and linha.motivo.endswith("Não se apresentou em 0.05 s.")
        assert "A última linha" not in linha.motivo
        assert linha.ultima_linha == ""
        await _parar(vigiada, tarefa, processos)

    asyncio.run(corrida())


def test_o_que_diz_mod_ola_fica_rodando(lar: Lugares, monkeypatch: pytest.MonkeyPatch) -> None:
    """D-2911-A-EXTENSAO-SO-FICA-VERDE-DEPOIS-DE-SE-APRESENTAR: a apresentação pela porta,
    dentro do prazo ou depois dele, leva a «rodando»."""
    supervisor, processos, fichas = _supervisor_com_o_duble(
        lar, monkeypatch, prazo_da_apresentacao_s=0.15)

    async def corrida() -> None:
        vigiada, tarefa = await _cuidar(supervisor, _manifesto_de())
        await _ate(lambda: bool(fichas) and _estado(supervisor) == "ligando")
        assert not supervisor.porta.apresentou(fichas[0])
        _apresentar(supervisor, fichas[0])
        await _ate(lambda: _estado(supervisor) == "rodando")
        assert supervisor.porta.apresentou(fichas[0])
        await _parar(vigiada, tarefa, processos)

    asyncio.run(corrida())


def test_a_que_se_apresenta_depois_do_prazo_sai_do_amarelo(
        lar: Lugares, monkeypatch: pytest.MonkeyPatch) -> None:
    """D-2911-A-EXTENSAO-SO-FICA-VERDE-DEPOIS-DE-SE-APRESENTAR: o amarelo não é definitivo."""
    supervisor, processos, fichas = _supervisor_com_o_duble(
        lar, monkeypatch, prazo_da_apresentacao_s=0.05)

    async def corrida() -> None:
        vigiada, tarefa = await _cuidar(supervisor, _manifesto_de())
        await _ate(lambda: _estado(supervisor) == "sem_resposta")
        _apresentar(supervisor, fichas[0])
        await _ate(lambda: _estado(supervisor) == "rodando")
        await _parar(vigiada, tarefa, processos)

    asyncio.run(corrida())


def test_a_ficha_de_outra_execucao_nao_acende_a_desta(
        lar: Lugares, monkeypatch: pytest.MonkeyPatch) -> None:
    """D-2911-A-EXTENSAO-SO-FICA-VERDE-DEPOIS-DE-SE-APRESENTAR: a que caiu e volta espera a
    apresentação da ficha nova («voltando» enquanto isso), e a ficha velha não vale."""
    supervisor, processos, fichas = _supervisor_com_o_duble(
        lar, monkeypatch, prazo_da_apresentacao_s=30.0)

    async def corrida() -> None:
        vigiada, tarefa = await _cuidar(supervisor, _manifesto_de())
        await _ate(lambda: len(fichas) == 1 and _estado(supervisor) == "ligando")
        _apresentar(supervisor, fichas[0])
        await _ate(lambda: _estado(supervisor) == "rodando")
        processos[0].morrer(3)
        await _ate(lambda: len(fichas) == 2 and _estado(supervisor) == "voltando")
        assert supervisor.estado_de("exemplo").pid == processos[1].pid  # type: ignore[union-attr]
        assert not supervisor.porta.apresentou(fichas[0])
        _apresentar(supervisor, fichas[1])
        await _ate(lambda: _estado(supervisor) == "rodando")
        await _parar(vigiada, tarefa, processos)

    asyncio.run(corrida())


@pytest.mark.parametrize(
    "permissoes",  # (noqa-acento)
    [["bluetooth"], ["rede:local"], ["tema", "jogos"]])
def test_a_extensao_sem_porta_por_desenho_fica_rodando_sem_esperar(
        lar: Lugares, monkeypatch: pytest.MonkeyPatch, permissoes: list[str],  # (noqa-acento)
) -> None:
    """D-2911-A-EXTENSAO-SO-FICA-VERDE-DEPOIS-DE-SE-APRESENTAR: o manifesto sem permissão que
    passe pela porta não espera apresentação."""
    manifesto = _manifesto_de(permissoes=permissoes)
    assert not passa_pela_porta(manifesto)
    supervisor, processos, _ = _supervisor_com_o_duble(
        lar, monkeypatch, prazo_da_apresentacao_s=30.0)

    async def corrida() -> None:
        vigiada, tarefa = await _cuidar(supervisor, manifesto)
        await _ate(lambda: _estado(supervisor) == "rodando")
        await _parar(vigiada, tarefa, processos)

    asyncio.run(corrida())


def test_so_a_permissao_que_passa_pela_porta_faz_esperar() -> None:
    """D-2911-A-EXTENSAO-SO-FICA-VERDE-DEPOIS-DE-SE-APRESENTAR: a régua do manifesto."""
    assert passa_pela_porta(_manifesto_de(permissoes=["ler:estado"]))
    assert passa_pela_porta(_manifesto_de(permissoes=["bluetooth", "escrever:luz"]))
    assert passa_pela_porta(_manifesto_de(permissoes=["lancador"]))
    assert not passa_pela_porta(_manifesto_de(permissoes=["aparelhos"]))
    assert not passa_pela_porta(_manifesto_de(permissoes=[]))


def test_a_chave_amarela_diz_nao_respondeu_com_o_motivo_e_a_ultima_linha() -> None:
    """D-2911-A-EXTENSAO-SO-FICA-VERDE-DEPOIS-DE-SE-APRESENTAR: o contrato do desenho escolhido,
    no mesmo amarelo do «Ligando», sem a dica de desligar e ligar (a extensão não caiu)."""
    ext = exp.Extensao(
        "exemplo", "Minha extensão", "Uma extensão com opções em três grupos",
        "#modificacao",  # (noqa-acento)
        processo=exp.processo_de(True, "sem_resposta"),
        porque="Não se apresentou em 20 s. A última linha: «esperando o soquete do aparelho…»")
    chave = exp._chave_html(ext)
    assert 'class="nj-tog ligado amarelo"' in chave
    assert '<span class="txt">Não respondeu</span>' in chave
    assert ('data-dica="Não se apresentou em 20 s. A última linha: '
            '«esperando o soquete do aparelho…»"') in chave
    assert "desligue" not in chave.lower()
    ligando = exp._chave_html(exp.Extensao("e", "E", "d", "#m", processo="ligando"))
    assert 'class="nj-tog ligado amarelo"' in ligando


def test_quem_espera_o_parar_enxerga_o_processo_sem_resposta() -> None:
    """D-2911-A-EXTENSAO-SO-FICA-VERDE-DEPOIS-DE-SE-APRESENTAR: desligar ou atualizar a extensão
    que não respondeu ainda para o processo (o estado tem pid e o processo vive)."""
    assert "sem_resposta" in _ESTADOS_VIVOS


def test_o_mods_listar_diz_o_estado_novo_com_o_motivo() -> None:
    """D-2911-A-EXTENSAO-SO-FICA-VERDE-DEPOIS-DE-SE-APRESENTAR: a linha de comando e o doctor
    leem o mesmo estado, e não caem no «parado?»."""
    from types import SimpleNamespace

    from hefesto_dualsense4unix.cli.cmd_mod import situacao_da_extensao

    entrada = SimpleNamespace(ligada=True, id="exemplo")
    vivo = {"estado": "sem_resposta", "motivo": "Não se apresentou em 20 s."}
    situacao = situacao_da_extensao(entrada, vivo, None, lugares=None, agora=0.0)
    assert "não se apresentou" in situacao.frase and "parado?" not in situacao.frase


def test_o_filho_de_verdade_que_diz_mod_ola_pelo_soquete_fica_rodando(
        lar: Lugares, curto: Path) -> None:
    """D-2911-A-EXTENSAO-SO-FICA-VERDE-DEPOIS-DE-SE-APRESENTAR: o processo de verdade, aberto pelo
    ``_abrir`` do supervisor, que diz ``mod.ola`` pelo soquete da porta, vira «rodando»."""
    _instalar_e_ligar(lar, curto, "fica")

    async def corrida() -> None:
        supervisor = _supervisor(lar, procurar_bwrap=False, prazo_da_apresentacao_s=30.0)
        await supervisor.iniciar()
        try:
            await _ate(lambda: _relato(lar) is not None)
            await _ate(lambda: _estado(supervisor) == "rodando")
            vigiada = supervisor._vigiadas["exemplo"]
            assert supervisor.porta.apresentou(vigiada.ficha)
        finally:
            await supervisor.parar()

    asyncio.run(corrida())


def test_o_filho_de_verdade_que_nunca_diz_mod_ola_fica_sem_resposta_e_vivo(
        lar: Lugares, curto: Path) -> None:
    """D-2911-A-EXTENSAO-SO-FICA-VERDE-DEPOIS-DE-SE-APRESENTAR: o processo de verdade que vive e
    nunca fala com a porta fica «sem_resposta» com o pid dele, sem que o supervisor o mate."""
    _instalar_e_ligar(lar, curto, "teimoso")

    async def corrida() -> None:
        supervisor = _supervisor(lar, procurar_bwrap=False, prazo_da_apresentacao_s=0.3,
                                 prazo_para_parar_s=0.5)
        await supervisor.iniciar()
        try:
            await _ate(lambda: _relato(lar) is not None)
            await _ate(lambda: _estado(supervisor) == "sem_resposta")
            pid = _relato(lar)["pid"]  # type: ignore[index]
            assert supervisor.estado_de("exemplo").pid == pid  # type: ignore[union-attr]
            os.kill(pid, 0)
        finally:
            await supervisor.parar()

    asyncio.run(corrida())
