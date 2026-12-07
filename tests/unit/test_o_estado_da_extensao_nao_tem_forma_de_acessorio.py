"""O-ESTADO-DA-EXTENSAO-NAO-TEM-FORMA-DE-ACESSORIO-01: o estado de toda extensão e o de acessório.

A extensão sem ``aparelhos`` e sem ``ler:acessorios.gesto`` manda o ``acessorios.estado`` sem o
``ligado`` e segue ligada: a escrita da extensão fica na memória da janela e as ``linhas``
chegam à coluna «Agora». O ``ligado: false`` dito apaga a memória em toda extensão; no canal de
acessório, o ``ligado`` que falta segue valendo falso; o pulso da barra, só no estilo com ``pulso``.

MORDIDA (05/12/2026, md5 conferido): o ``ligado`` que falta de volta a falso para todas reprova o
caso da extensão de luz; o pulso liberado fora do estilo declarado reprova o caso do Terror, e o
estilo declarado sem ``pulso`` que libera o pulso reprova o mesmo caso.
"""
from __future__ import annotations

import asyncio
import os
import pathlib
from typing import Any

import pytest

from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.mods.manifesto import Manifesto
from hefesto_dualsense4unix.mods.porta import Porta
from tests.unit.apelidos_de_mentira import ApelidosQueLembram
from tests.unit.estilo_trazido_de_mentira import DECLARADO, trazidos
from tests.unit.test_a_coluna_agora_e_o_parar_tudo_vem_do_servico import (  # noqa: F401
    P1,
    _Extensao,
    curto,
)
from tests.unit.test_a_volta_dos_acessorios_se_sente_no_controle import (
    VERMELHO,
    _andar,
    _com_o_pulso,
)

LINHAS = [{"rotulo": "Cor", "valor": "Vermelho"}]


async def _porta(pasta: pathlib.Path, permissoes: list[str]) -> Porta:
    async def escritor(metodo: str, pedido: dict[str, Any]) -> Any:
        return {"status": "ok"}

    porta = Porta(pasta / "mods.sock", EventBus(), escritor=escritor,
                  o_jogo_escreve=lambda uniq, canal: False, uniq_do_posto=lambda: P1,
                  controles=lambda: [{"uniq": P1, "jogador": 1, "cor": ""}],
                  apelidos=ApelidosQueLembram())
    await porta.iniciar()
    porta.registrar("ficha", "exemplo", os.getpid(), permissoes)
    return porta


def _depois_do_estado(pasta: pathlib.Path, permissoes: list[str],
                      estado: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    async def corrida() -> tuple[int, dict[str, Any]]:
        porta = await _porta(pasta, permissoes)
        ext = _Extensao(pasta / "mods.sock")
        try:
            await asyncio.to_thread(ext.pedir, "mod.ola", {"ficha": "ficha"})
            ok = await asyncio.to_thread(ext.pedir, "luz.set", {"uniq": P1, "rgb": [255, 0, 0]})
            assert "result" in ok, ok
            ok = await asyncio.to_thread(ext.pedir, "acessorios.estado", estado)
            assert "result" in ok, ok
            guardado = porta.ultimo_estado_de("exemplo")
            assert guardado is not None
            return len(porta.ao_vivo_de("exemplo")["escritas"]), dict(guardado)
        finally:
            ext.fechar()
            await porta.parar()

    return asyncio.run(corrida())


def test_a_extensao_de_luz_sem_o_ligado_mantem_a_escrita_e_mostra_as_linhas(curto) -> None:  # noqa: F811
    """D-0512-O-ESTADO-SEM-LIGADO-DE-TODA-EXTENSAO-VALE-LIGADO: quem fala está de pé."""
    escritas, guardado = _depois_do_estado(
        curto, ["escrever:luz", "publicar:acessorios.estado"], {"linhas": LINHAS})
    assert escritas == 1, "o estado sem o ligado apagou a escrita da extensão"
    assert guardado["ligado"] is True, "quem fala está de pé"
    assert guardado["linhas"] == LINHAS


def test_o_ligado_falso_dito_apaga_a_escrita_em_toda_extensao(curto) -> None:  # noqa: F811
    escritas, guardado = _depois_do_estado(
        curto, ["escrever:luz", "publicar:acessorios.estado"], {"ligado": False, "linhas": LINHAS})
    assert (escritas, guardado["ligado"]) == (0, False)


@pytest.mark.parametrize("canal", ["aparelhos", "ler:acessorios.gesto"])
def test_no_canal_de_acessorio_o_ligado_que_falta_segue_falso(curto, canal: str) -> None:  # noqa: F811
    escritas, guardado = _depois_do_estado(
        curto, ["escrever:luz", "publicar:acessorios.estado", canal], {"nivel": 3})
    assert (escritas, guardado["ligado"]) == (0, False)


def test_a_extensao_que_declara_o_estilo_com_pulso_pulsa_so_nele() -> None:
    manifesto = Manifesto.model_validate({
        "id": "exemplo", "nome": "Exemplo", "api": ">=2,<3", "estilos": [DECLARADO],
        "versao": "1.0.0",  # (noqa-acento)
        "licenca": "MIT", "tipos": ["processo"], "processo": {"executar": ["python3", "x.py"]},
        "permissoes": ["pedir:luz.pulso", "ler:acessorios.gesto"]})  # (noqa-acento)
    assert [e.pulso for e in manifesto.estilos] == [True]
    sem_pulso = {**DECLARADO, "chave": "calmo", "rotulo": "Calmo", "cor": [40, 120, 255],
                 "pulso": False}
    with trazidos(DECLARADO, sem_pulso) as (estilo, calmo):
        volta, mesa = _com_o_pulso()
        for fora in ("terror", calmo.chave):
            mesa.estilo = fora
            assert volta.pulsar(P1, {"cor": VERMELHO, "periodo_s": 2}, mesa.agora) == {
                "aplicado": False, "motivo": "sem_o_estilo_do_pulso"}, fora
            _andar(volta, mesa, mesa.agora + 1.0)
            assert mesa.barra == [], f"no estilo {fora} nada se escreve na barra"
        mesa.estilo = estilo.chave
        assert volta.pulsar(P1, {"cor": VERMELHO, "periodo_s": 2}, mesa.agora)["aplicado"]
        _andar(volta, mesa, mesa.agora + 1.0)
        assert mesa.barra, "no estilo declarado com pulso a barra pulsa"
