"""A porta tem teto de assinaturas, de pedidos e de conexões (29/11/2026).

A sprint A-PORTA-TEM-TETO-DE-ASSINATURAS-PEDIDOS-E-CONEXOES-01, decisão
D-2911-A-PORTA-TEM-TETO-DE-ASSINATURAS-PEDIDOS-E-CONEXOES. Medido em 19/11/2026: 2000
``eventos.assinar`` do mesmo tópico viravam 2000 assinantes e 2001 tarefas, e um evento saía 2000
vezes no soquete; a inundação de pedidos passava de 24 mil por segundo sem recusa. Aqui:

1. ``eventos.assinar`` é idempotente por conexão e tópico: cem chamadas deixam um assinante, uma
   tarefa e uma linha por evento, em todo ramo (barramento, botões, entradas, movimento, estilo,
   memória); a segunda chamada só atualiza dedos e memória;
2. o balde da conexão aceita :data:`TETO_DE_PEDIDOS_POR_SEGUNDO` pedidos por segundo: o seguinte
   recusa com ``-32014`` e a frase «pedidos demais», entra na conta de recusas da extensão, e a
   porta escreve uma linha por janela; a janela seguinte volta a aceitar;
3. a quinta conexão viva da mesma ficha recusa; outra ficha segue entrando, e a conexão que sai
   devolve a vaga.

O teto é por extensão e vale igual para os quatro controles, no cabo e no rádio: nenhum dos três
olha controle ou transporte. A porta, o soquete, o barramento e a conta de recusas são os de
verdade; o relógio é o da prova.
"""

from __future__ import annotations

import asyncio
import os
import pathlib
from typing import Any

import pytest

from hefesto_dualsense4unix.core.events import EventBus, EventTopic
from hefesto_dualsense4unix.mods import porta as modulo_da_porta
from hefesto_dualsense4unix.mods.porta import (
    CODE_TETO_CHEIO,
    CONEXOES_POR_FICHA,
    JANELA_DAS_RECUSAS_S,
    TETO_DE_PEDIDOS_POR_SEGUNDO,
    Porta,
)
from tests.unit.test_a_coluna_agora_e_o_parar_tudo_vem_do_servico import curto  # noqa: F401
from tests.unit.test_a_porta_entrega_as_entradas_de_cada_controle import (
    _Extensao,
    _Relogio,
)
from tests.unit.apelidos_de_mentira import ApelidosQueLembram

PERMISSOES = [
    "ler:bateria", "ler:botoes", "ler:entradas", "ler:movimento", "ler:jogo.estilo",
    "ler:modo.aba", "ler:jogo.memoria",
]
ENTRADAS = [{"nome": "vida", "cadeia_de_ponteiros": [4096], "tipo": "i32", "hz": 30}]
OUTRAS = [{"nome": "mana", "cadeia_de_ponteiros": [8192], "tipo": "i32", "hz": 10}]


async def _porta(pasta: pathlib.Path, relogio: _Relogio) -> Porta:
    async def escritor(metodo: str, pedido: dict[str, Any]) -> Any:
        return {"status": "ok"}

    porta = Porta(pasta / "mods.sock", EventBus(), escritor=escritor,
                  o_jogo_escreve=lambda uniq, canal: False,
                  uniq_do_posto=lambda: "aa:bb:cc:00:00:01", relogio=relogio,
                  apelidos=ApelidosQueLembram())
    await porta.iniciar()
    porta.registrar("ficha", "exemplo", os.getpid(), PERMISSOES)
    porta.registrar("outra-ficha", "outra", os.getpid(), PERMISSOES)
    return porta


async def _entrar(pasta: pathlib.Path, ficha: str = "ficha") -> tuple[_Extensao, dict[str, Any]]:
    ext = _Extensao(pasta / "mods.sock")
    ola = await asyncio.to_thread(ext.pedir, "mod.ola", {"ficha": ficha})
    return ext, ola


async def _esperar(condicao: Any, segundos: float = 3.0) -> None:
    prazo = asyncio.get_running_loop().time() + segundos
    while not condicao() and asyncio.get_running_loop().time() < prazo:
        await asyncio.sleep(0.02)


def _conexao_de(porta: Porta, mod_id: str) -> Any:
    (con,) = [c for c in porta._conexoes if c.sessao and c.sessao.mod_id == mod_id]
    return con


def _vivas(tarefas: list[asyncio.Task[None]]) -> list[asyncio.Task[None]]:
    return [t for t in tarefas if not t.done()]


def test_cem_assinaturas_do_mesmo_topico_deixam_um_assinante_e_uma_linha_por_evento(
    curto: pathlib.Path,  # noqa: F811
) -> None:
    """Prova da D-2911-A-PORTA-TEM-TETO-DE-ASSINATURAS-PEDIDOS-E-CONEXOES."""
    relogio = _Relogio()

    async def corrida() -> dict[str, Any]:
        porta = await _porta(curto, relogio)
        ext, ola = await _entrar(curto)
        assert "result" in ola, ola
        try:
            respostas = []
            for _ in range(100):
                respostas.append(await asyncio.to_thread(
                    ext.pedir, "eventos.assinar", {"topicos": ["bateria"]}))
                relogio.t += 0.01
            con = _conexao_de(porta, "exemplo")
            porta.bus.publish(EventTopic.BATTERY_CHANGE, {"uniq": "aa:bb:cc:00:00:01", "nivel": 50})
            primeiro = await asyncio.to_thread(ext.esperar_evento, 2.0)
            segundo = await asyncio.to_thread(ext.esperar_evento, 0.3)
            return {
                "respostas": respostas,
                "assinantes": porta.bus.subscriber_count(EventTopic.BATTERY_CHANGE),
                "tarefas": len(_vivas(con.tarefas)),
                "primeiro": primeiro, "segundo": segundo,
            }
        finally:
            ext.fechar()
            await porta.parar()

    r = asyncio.run(corrida())
    assert all("result" in x for x in r["respostas"]), "a repetida deveria responder ok"
    assert r["assinantes"] == 1, f"{r['assinantes']} assinantes do mesmo tópico na conexão"
    assert r["tarefas"] == 1, f"{r['tarefas']} tarefas de encaminhamento para um tópico"
    assert r["primeiro"] is not None and r["primeiro"]["params"]["topico"] == "bateria"
    assert r["segundo"] is None, "o evento saiu mais de uma vez no soquete"


def test_a_repetida_nao_abre_fila_nem_tarefa_nova_em_nenhum_ramo(
    curto: pathlib.Path,  # noqa: F811
) -> None:
    relogio = _Relogio()
    topicos = ["botoes", "entradas", "movimento", "jogo.estilo", "modo.aba", "bateria"]

    async def corrida() -> dict[str, Any]:
        porta = await _porta(curto, relogio)
        ext, _ola = await _entrar(curto)
        try:
            await asyncio.to_thread(ext.pedir, "eventos.assinar", {"topicos": topicos})
            con = _conexao_de(porta, "exemplo")

            def foto() -> dict[str, Any]:
                return {
                    "tarefas": len(_vivas(con.tarefas)),
                    "assinaturas": len(con.assinaturas),
                    "botoes": len(con.filas_dos_botoes),
                    "entradas": len(con.filas_das_entradas),
                    "movimento": len(con.filas_do_movimento),
                    "quedas": porta.bus.subscriber_count(EventTopic.CONTROLLER_DISCONNECTED),
                    "perfis": porta.bus.subscriber_count(EventTopic.PERFIL_TROCOU),
                    "modo": porta.bus.subscriber_count(EventTopic.MODO_ABA),
                }

            antes = foto()
            for _ in range(20):
                relogio.t += 0.01
                resposta = await asyncio.to_thread(
                    ext.pedir, "eventos.assinar", {"topicos": topicos})
                assert "result" in resposta, resposta
            return {"antes": antes, "depois": foto()}
        finally:
            ext.fechar()
            await porta.parar()

    r = asyncio.run(corrida())
    assert r["antes"]["botoes"] == r["antes"]["entradas"] == r["antes"]["movimento"] == 1
    assert r["depois"] == r["antes"], f"a repetida abriu o que já estava aberto: {r}"


def test_a_repetida_atualiza_os_dedos_e_a_memoria_sem_duplicar(
    curto: pathlib.Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    relogio = _Relogio()
    pedidos: list[dict[str, Any]] = []

    async def leitor(self: Porta, fila: asyncio.Queue[Any], pedido: dict[str, Any]) -> None:
        pedidos.append(pedido)
        await asyncio.Event().wait()

    monkeypatch.setattr(Porta, "_ler_a_memoria", leitor)

    async def corrida() -> dict[str, Any]:
        porta = await _porta(curto, relogio)
        ext, _ola = await _entrar(curto)
        try:
            await asyncio.to_thread(ext.pedir, "eventos.assinar", {
                "topicos": ["entradas", "jogo.memoria"], "memoria": {"entradas": ENTRADAS}})
            con = _conexao_de(porta, "exemplo")
            sem_dedos = con.quer_os_dedos
            await _esperar(lambda: len(pedidos) == 1)
            fila = con.assinados["jogo.memoria"].filas[0]
            tarefas_antes = len(_vivas(con.assinados["jogo.memoria"].tarefas))
            relogio.t += 0.01
            resposta = await asyncio.to_thread(ext.pedir, "eventos.assinar", {
                "topicos": ["entradas", "jogo.memoria"], "dedos": True,
                "memoria": {"entradas": OUTRAS}})
            await _esperar(lambda: len(pedidos) == 2)
            await asyncio.sleep(0.05)
            fila.put_nowait({"vida": 7, "mana": 3})
            entregue = await asyncio.to_thread(ext.esperar_evento, 2.0)
            return {
                "resposta": resposta, "sem_dedos": sem_dedos, "com_dedos": con.quer_os_dedos,
                "pedidos": list(pedidos), "tarefas_antes": tarefas_antes,
                "tarefas_da_memoria": len(_vivas(con.assinados["jogo.memoria"].tarefas)),
                "mesma_fila": con.assinados["jogo.memoria"].filas == [fila],
                "entradas": len(con.filas_das_entradas), "entregue": entregue,
            }
        finally:
            ext.fechar()
            await porta.parar()

    r = asyncio.run(corrida())
    assert "result" in r["resposta"], r["resposta"]
    assert not r["sem_dedos"] and r["com_dedos"], "a repetida não atualizou os dedos"
    assert [p["entradas"] for p in r["pedidos"]] == [ENTRADAS, OUTRAS], r["pedidos"]
    assert r["tarefas_antes"] == 2, "a memória tem o leitor e o encaminhamento ao soquete"
    assert r["tarefas_da_memoria"] == r["tarefas_antes"], (
        "a repetida deixou dois leitores da memória, ou calou o encaminhamento")
    assert r["mesma_fila"] and r["entradas"] == 1
    assert r["entregue"] is not None, "a memória trocada não chega mais ao soquete"
    assert r["entregue"]["params"]["topico"] == "jogo.memoria"
    assert r["entregue"]["params"]["dados"] == {"vida": 7, "mana": 3}


def test_o_pedido_seguinte_ao_teto_recusa_e_a_janela_seguinte_volta(
    curto: pathlib.Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    relogio = _Relogio()
    linhas: list[tuple[str, dict[str, Any]]] = []

    class _Diario:
        def warning(self, evento: str, **dados: Any) -> None:
            linhas.append((evento, dados))

        def __getattr__(self, nome: str) -> Any:
            return lambda *a, **k: None

    monkeypatch.setattr(modulo_da_porta, "logger", _Diario())

    async def corrida() -> dict[str, Any]:
        porta = await _porta(curto, relogio)
        ext, _ola = await _entrar(curto)
        try:
            aceitos = 0
            for _ in range(TETO_DE_PEDIDOS_POR_SEGUNDO):
                resposta = await asyncio.to_thread(
                    ext.pedir, "eventos.assinar", {"topicos": ["bateria"]})
                aceitos += "result" in resposta
            recusas = [await asyncio.to_thread(
                ext.pedir, "eventos.assinar", {"topicos": ["bateria"]}) for _ in range(5)]
            contadas = porta.recusas_de("exemplo")
            relogio.t += 1.0
            depois = await asyncio.to_thread(
                ext.pedir, "eventos.assinar", {"topicos": ["bateria"]})
            relogio.t += 1.0
            for _ in range(TETO_DE_PEDIDOS_POR_SEGUNDO):
                await asyncio.to_thread(ext.pedir, "eventos.assinar", {"topicos": ["bateria"]})
            de_novo = await asyncio.to_thread(
                ext.pedir, "eventos.assinar", {"topicos": ["bateria"]})
            relogio.t += JANELA_DAS_RECUSAS_S
            for _ in range(TETO_DE_PEDIDOS_POR_SEGUNDO):
                await asyncio.to_thread(ext.pedir, "eventos.assinar", {"topicos": ["bateria"]})
            await asyncio.to_thread(ext.pedir, "eventos.assinar", {"topicos": ["bateria"]})
            return {"aceitos": aceitos, "recusas": recusas, "contadas": contadas,
                    "depois": depois, "de_novo": de_novo,
                    "assinantes": porta.bus.subscriber_count(EventTopic.BATTERY_CHANGE)}
        finally:
            ext.fechar()
            await porta.parar()

    r = asyncio.run(corrida())
    assert r["aceitos"] == TETO_DE_PEDIDOS_POR_SEGUNDO, "o balde recusou antes do teto"
    for recusa in r["recusas"]:
        assert recusa["error"]["code"] == CODE_TETO_CHEIO, recusa
        assert "pedidos demais" in recusa["error"]["message"], recusa
    assert r["contadas"] is not None and r["contadas"].total == 5
    assert r["contadas"].codigo == CODE_TETO_CHEIO
    assert "result" in r["depois"], "a janela seguinte não voltou a aceitar"
    assert r["de_novo"]["error"]["code"] == CODE_TETO_CHEIO
    dos_pedidos = [d for e, d in linhas if e == "mods_porta_pedidos_demais"]
    assert len(dos_pedidos) == 2, (
        f"uma linha por janela de {JANELA_DAS_RECUSAS_S:.0f} s, e vieram {len(dos_pedidos)}")
    assert dos_pedidos[0]["mod"] == "exemplo"
    assert r["assinantes"] == 1


def test_a_quinta_conexao_viva_da_mesma_ficha_recusa_e_a_saida_devolve_a_vaga(
    curto: pathlib.Path,  # noqa: F811
) -> None:
    relogio = _Relogio()

    async def corrida() -> dict[str, Any]:
        porta = await _porta(curto, relogio)
        abertas: list[_Extensao] = []
        try:
            for _ in range(CONEXOES_POR_FICHA):
                ext, ola = await _entrar(curto)
                assert "result" in ola, ola
                abertas.append(ext)
            quinta, recusada = await _entrar(curto)
            quinta.fechar()
            outra, da_outra = await _entrar(curto, "outra-ficha")
            abertas.append(outra)
            await asyncio.to_thread(abertas.pop(0).fechar)
            await _esperar(lambda: sum(
                1 for c in porta._conexoes if c.sessao and c.sessao.mod_id == "exemplo")
                == CONEXOES_POR_FICHA - 1)
            de_novo, volta = await _entrar(curto)
            abertas.append(de_novo)
            return {"recusada": recusada, "da_outra": da_outra, "volta": volta,
                    "conta": porta.recusas_de("exemplo")}
        finally:
            for ext in abertas:
                ext.fechar()
            await porta.parar()

    r = asyncio.run(corrida())
    assert r["recusada"]["error"]["code"] == CODE_TETO_CHEIO, r["recusada"]
    assert "conexões" in r["recusada"]["error"]["message"], r["recusada"]
    assert "result" in r["da_outra"], "o teto é por ficha: a outra extensão seguiu entrando"
    assert "result" in r["volta"], "a conexão que saiu não devolveu a vaga"
    assert r["conta"] is not None and r["conta"].total == 1
