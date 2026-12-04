"""A porta leva o som do computador às extensões: o tópico ``sistema.som`` (``ler:sistema.som``).

A-SINTONIA-LEVA-A-MUSICA-AO-CONTROLE-01, 29/11/2026;
D-2911-A-SINTONIA-SEGUE-O-SOM-DO-COMPUTADOR-NA-LUZ-E-NOS-MOTORES: ``{t, nivel}`` chega pela porta de
verdade, num socket, a quem tem a permissão; sem a permissão, ``-32010``. Dublê: só a carga que o
barramento recebe. MORDIDAS (a rodar em 30/11): tirar o tópico do ``TOPICOS_DE_LEITURA`` reprova a
da tabela, a da porta (``-32003``) e a das quatro extensões; tirar a frase do ``_O_QUE_DEIXA``
reprova a da frase e a do manifesto (a permissão some do Hefesto).
"""
from __future__ import annotations

import asyncio
import os
import tempfile
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.mods import manifesto
from hefesto_dualsense4unix.mods.porta import CODE_SEM_PERMISSAO, Porta
from tests.unit.test_a_porta_ouve_o_jogo_e_o_microfone import P1, _Cliente
from tests.unit.apelidos_de_mentira import ApelidosQueLembram

TOPICO = "sistema.som"
CODE_TOPICO_DESCONHECIDO = -32003
MANIFESTO_DA_SINTONIA: dict[str, Any] = {
    "id": "sintonia", "nome": "Sintonia", "versao": "0.1.0", "api": ">=2,<3",  # (noqa-acento)
    "licenca": "GPL-3.0-or-later", "tipos": ["processo"],
    "processo": {"executar": ["python3", "-I", "servidor.py"]},
    "permissoes": [  # (noqa-acento)
        "ler:conexao",  # (noqa-acento)
        "ler:sistema.som", "escrever:luz", "escrever:vibracao", "rede:nenhuma"],
}


def test_o_topico_e_a_permissao_estao_nas_tabelas_e_a_frase_diz_que_nao_ha_audio() -> None:
    assert manifesto.TOPICOS_DE_LEITURA[TOPICO] == (TOPICO,)
    assert manifesto.permissao_valida("ler:sistema.som")
    assert not manifesto.permissao_valida("ler:sistema.mentira")
    frase = manifesto._O_QUE_DEIXA["ler:sistema.som"]
    assert "sem receber o áudio" in frase and "computador" in frase
    assert len(frase) <= 120


def test_o_manifesto_da_sintonia_vale_e_o_que_pede_outro_som_nao() -> None:
    valido = manifesto.Manifesto.model_validate(MANIFESTO_DA_SINTONIA)
    assert "ler:sistema.som" in valido.permissoes and valido.id == "sintonia"
    torto = {**MANIFESTO_DA_SINTONIA, "permissoes": ["ler:sistema.mentira"]}  # (noqa-acento)
    with pytest.raises((ValueError, manifesto.ManifestoRecusadoError)):
        manifesto.Manifesto.model_validate(torto)


def test_a_porta_entrega_o_sistema_som_a_quem_le_e_recusa_a_quem_nao_pediu() -> None:
    """D-2911-A-SINTONIA-SEGUE-O-SOM-DO-COMPUTADOR-NA-LUZ-E-NOS-MOTORES."""
    async def corrida() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
        with tempfile.TemporaryDirectory(prefix="ss") as pasta:
            caminho = Path(pasta) / "m.sock"
            bus = EventBus()
            bus.bind_loop(asyncio.get_running_loop())

            async def escritor(_m: str, _p: dict[str, Any]) -> Any:
                return {"status": "ok"}

            porta = Porta(caminho, bus, escritor=escritor, o_jogo_escreve=lambda _u, _c: False,
                          uniq_do_posto=lambda: P1, apelidos=ApelidosQueLembram())
            await porta.iniciar()
            le_o_som = ["ler:sistema.som", "ler:conexao"]  # (noqa-acento)
            porta.registrar("f-l", "sintonia", os.getpid(), le_o_som)
            porta.registrar("f-s", "sem", os.getpid(), ["ler:conexao"])  # (noqa-acento)
            com, sem = _Cliente(caminho), _Cliente(caminho)
            com.sock.settimeout(5.0)
            sem.sock.settimeout(5.0)
            try:
                await asyncio.to_thread(com.pedir, "mod.ola", {"ficha": "f-l"})
                await asyncio.to_thread(sem.pedir, "mod.ola", {"ficha": "f-s"})
                sem_a_permissao = await asyncio.to_thread(
                    sem.pedir, "eventos.assinar", {"topicos": [TOPICO]})
                desconhecido = await asyncio.to_thread(
                    com.pedir, "eventos.assinar", {"topicos": ["sistema.mentira"]})
                assinou = await asyncio.to_thread(
                    com.pedir, "eventos.assinar", {"topicos": [TOPICO]})
                bus.publish(TOPICO, {"t": 1.0, "nivel": 0.7})
                evento = await asyncio.to_thread(com.evento)
            finally:
                com.fechar()
                sem.fechar()
                await porta.parar()
            return sem_a_permissao, desconhecido, assinou, evento

    sem_a_permissao, desconhecido, assinou, evento = asyncio.run(corrida())
    assert sem_a_permissao["error"]["code"] == CODE_SEM_PERMISSAO
    assert desconhecido["error"]["code"] == CODE_TOPICO_DESCONHECIDO
    assert assinou["result"] == {"assinados": [TOPICO]}
    assert evento["params"]["topico"] == TOPICO and evento["params"]["nome"] == TOPICO
    assert evento["params"]["dados"] == {"t": 1.0, "nivel": 0.7}


def test_o_som_que_a_extensao_assinou_chega_a_cada_uma_das_quatro_extensoes_ligadas() -> None:
    async def corrida() -> list[dict[str, Any]]:
        with tempfile.TemporaryDirectory(prefix="s4") as pasta:
            caminho = Path(pasta) / "m.sock"
            bus = EventBus()
            bus.bind_loop(asyncio.get_running_loop())

            async def escritor(_m: str, _p: dict[str, Any]) -> Any:
                return {"status": "ok"}

            porta = Porta(caminho, bus, escritor=escritor, o_jogo_escreve=lambda _u, _c: False,
                          uniq_do_posto=lambda: P1, apelidos=ApelidosQueLembram())
            await porta.iniciar()
            clientes = []
            try:
                for n in range(4):
                    porta.registrar(f"f-{n}", f"ext{n}", os.getpid(), ["ler:sistema.som"])
                    cliente = _Cliente(caminho)
                    cliente.sock.settimeout(5.0)
                    clientes.append(cliente)
                    await asyncio.to_thread(cliente.pedir, "mod.ola", {"ficha": f"f-{n}"})
                    await asyncio.to_thread(cliente.pedir, "eventos.assinar", {"topicos": [TOPICO]})
                bus.publish(TOPICO, {"t": 2.0, "nivel": 0.0})
                return [await asyncio.to_thread(c.evento) for c in clientes]
            finally:
                for cliente in clientes:
                    cliente.fechar()
                await porta.parar()

    eventos = asyncio.run(corrida())
    assert [e["params"]["dados"]["nivel"] for e in eventos] == [0.0] * 4
