"""A versão em prova só se dá por provada depois de se apresentar (29/11/2026).

A sprint A-VERSAO-EM-PROVA-SO-SE-PROVA-DEPOIS-DE-SE-APRESENTAR-01, decisão
D-2911-A-VERSAO-EM-PROVA-SO-SE-PROVA-DEPOIS-DE-SE-APRESENTAR (a validar pelo usuário): a versão
recém-trocada de uma extensão que passa pela porta só deixa de poder voltar para a guardada quando
fica de pé o tempo de estável E a ficha da extensão se apresenta; a que vive muda segue em
prova. A que não passa pela porta segue provada só pelo tempo. Vale para o serviço, em qualquer
controle.

MORDIDA (29/11/2026, executada sobre a cura e devolvida, md5 conferido): o ``_cuidar`` que não
passa a ficha ao ``_provar_depois_de_estavel`` reprova
``test_a_versao_em_prova_que_nao_se_apresentou_segue_em_prova``.
"""
# ruff: noqa: F811
from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.mods import supervisor as sup
from hefesto_dualsense4unix.mods.instalador import Lugares
from tests.unit.test_a_extensao_so_fica_verde_depois_de_se_apresentar import (
    _apresentar,
    _cuidar,
    _estado,
    _manifesto_de,
    _parar,
    _supervisor_com_o_duble,
)
from tests.unit.test_as_modificacoes_rodam_fora_do_daemon import (  # noqa: F401
    _ate,
    curto,
    lar,
)


def _em_prova(supervisor: sup.Supervisor, mp: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    provadas: list[tuple[str, str]] = []
    supervisor._registro_lido = {"exemplo": SimpleNamespace(  # type: ignore[dict-item]
        id="exemplo", commit="c0ffee", em_prova=True)}
    mp.setattr(sup, "dar_por_provada",
               lambda lugares, mod_id, commit: provadas.append((mod_id, commit)))
    return provadas


def test_a_versao_em_prova_que_nao_se_apresentou_segue_em_prova(
        lar: Lugares, monkeypatch: pytest.MonkeyPatch) -> None:
    """D-2911-A-VERSAO-EM-PROVA-SO-SE-PROVA-DEPOIS-DE-SE-APRESENTAR: passado o tempo de estável,
    a muda segue em prova; a apresentação a dá por provada."""
    supervisor, processos, fichas = _supervisor_com_o_duble(
        lar, monkeypatch, prazo_da_apresentacao_s=30.0, estavel_s=0.05)
    provadas = _em_prova(supervisor, monkeypatch)

    async def corrida() -> None:
        vigiada, tarefa = await _cuidar(supervisor, _manifesto_de())
        await _ate(lambda: bool(fichas) and _estado(supervisor) == "ligando")
        await asyncio.sleep(0.4)
        assert provadas == []
        _apresentar(supervisor, fichas[0])
        await _ate(lambda: provadas == [("exemplo", "c0ffee")])
        await _parar(vigiada, tarefa, processos)

    asyncio.run(corrida())


@pytest.mark.parametrize("permissoes", [["bluetooth"], ["rede:local"]])  # (noqa-acento)
def test_a_versao_em_prova_sem_porta_se_prova_pelo_tempo(
        lar: Lugares, monkeypatch: pytest.MonkeyPatch, permissoes: list[str],  # (noqa-acento)
) -> None:
    """D-2911-A-VERSAO-EM-PROVA-SO-SE-PROVA-DEPOIS-DE-SE-APRESENTAR: sem porta por desenho, o
    tempo de estável basta, como antes."""
    supervisor, processos, _ = _supervisor_com_o_duble(
        lar, monkeypatch, prazo_da_apresentacao_s=30.0, estavel_s=0.05)
    provadas = _em_prova(supervisor, monkeypatch)
    manifesto: Any = _manifesto_de(permissoes=permissoes)

    async def corrida() -> None:
        vigiada, tarefa = await _cuidar(supervisor, manifesto)
        await _ate(lambda: provadas == [("exemplo", "c0ffee")])
        await _parar(vigiada, tarefa, processos)

    asyncio.run(corrida())
