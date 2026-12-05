"""A porta dá a cor do plástico, a luz de agora e a arte de cada controle (05/12/2026).

As faltas do núcleo que as extensões novas pedem, para toda extensão: a ``controles.lista`` traz
``luz`` e ``tom`` do plástico pela mesma fonte das telas (``cor_do_plastico``) e o ``modelo``; o
``arte.controle`` entrega o mesmo ``ds_limpo.svg`` do Mapa, com o grupo de cada botão; o tópico
``luz`` (``controle.luz``) diz a cor que a barra de cada controle mostra, a mesma ``lightbar_rgb``
do estado completo, cabo e rádio, P1 a P4.

MORDIDAS (05/12/2026, md5 conferido): a lista sem os números do plástico reprova; o tique sem a
leitura da luz reprova; a luz lida de outra fonte que não a do estado completo reprova.
"""
from __future__ import annotations

import asyncio
import hashlib
import os
import pathlib
import re
from types import SimpleNamespace
from typing import Any

from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.core.nomes_dos_botoes import DO_EIXO, PECA_DO_BOTAO
from hefesto_dualsense4unix.integrations import cor_do_plastico as cp
from hefesto_dualsense4unix.mods.manifesto import NOME_DA_LUZ, permissao_valida
from hefesto_dualsense4unix.mods.porta import (
    LUZ_POR_SEGUNDO,
    MODELO_DO_CONTROLE,
    Porta,
    topicos_de_todo_controle_no_servico,
)
from tests.unit.apelidos_de_mentira import ApelidosQueLembram
from tests.unit.test_a_coluna_agora_e_o_parar_tudo_vem_do_servico import curto  # noqa: F401
from tests.unit.test_a_marca_da_cor_nao_some import _handle_falso
from tests.unit.test_a_porta_entrega_as_entradas_de_cada_controle import _Extensao, _Relogio

RAIZ = pathlib.Path(__file__).resolve().parents[2]
SVG_DO_MAPA = RAIZ / "src" / "hefesto_dualsense4unix" / "interface" / "ds_limpo.svg"
P1, P2, P3 = "aabbcc000001", "aabbcc000002", "aabbcc000003"
MESA = [{"uniq": P1, "jogador": 1, "cor": "Cosmic Red", "transporte": "usb"},
        {"uniq": P2, "jogador": 2, "cor": "white", "transporte": "bt"},
        {"uniq": P3, "jogador": 3, "cor": "Plástico que ninguém fez", "transporte": "bt"}]


async def _porta(pasta: pathlib.Path, permissoes: list[str], relogio: _Relogio) -> Porta:
    async def escritor(metodo: str, pedido: dict[str, Any]) -> Any:
        return {"status": "ok"}

    porta = Porta(pasta / "mods.sock", EventBus(), escritor=escritor,
                  o_jogo_escreve=lambda uniq, canal: False, uniq_do_posto=lambda: P1,
                  controles=lambda: [dict(c) for c in MESA], relogio=relogio,
                  apelidos=ApelidosQueLembram())
    await porta.iniciar()
    porta.registrar("ficha", "exemplo", os.getpid(), permissoes)
    return porta


def _pedir(pasta: pathlib.Path, permissoes: list[str], metodo: str,
           params: dict[str, Any]) -> dict[str, Any]:
    async def corrida() -> dict[str, Any]:
        porta = await _porta(pasta, permissoes, _Relogio())
        ext = _Extensao(pasta / "mods.sock")
        try:
            await asyncio.to_thread(ext.pedir, "mod.ola", {"ficha": "ficha"})
            return await asyncio.to_thread(ext.pedir, metodo, params)
        finally:
            ext.fechar()
            await porta.parar()

    return asyncio.run(corrida())


def _da_tabela(nome: str) -> dict[str, Any]:
    cor = cp.cor_do_nome(nome) or cp.cor_do_codigo_por_id(nome)
    assert cor is not None and cor.tom, nome
    return {"luz": list(cp.tom_da_luz(cor) or ()), "tom": cp.tom_para_a_borda(cor.tom)}


def test_a_lista_traz_a_luz_e_o_tom_do_plastico_de_cada_controle(curto) -> None:  # noqa: F811
    lista = _pedir(curto, ["ler:conexao"], "controles.lista", {})  # (noqa-acento)
    controles = lista["result"]["controles"]
    por_jogador = {c["jogador"]: c for c in controles}
    for jogador, nome in ((1, "Cosmic Red"), (2, "white")):
        esperado = _da_tabela(nome)
        assert {k: por_jogador[jogador].get(k) for k in esperado} == esperado, jogador
    assert por_jogador[1]["transporte"] == "usb" and por_jogador[2]["transporte"] == "bt"
    assert "luz" not in por_jogador[3] and "tom" not in por_jogador[3], "plástico desconhecido"
    assert {c["modelo"] for c in controles} == {MODELO_DO_CONTROLE}


def test_a_arte_e_o_desenho_do_mapa_com_o_grupo_de_cada_botao(curto) -> None:  # noqa: F811
    arte = _pedir(curto, ["ler:conexao"], "arte.controle", {})["result"]  # (noqa-acento)
    svg = arte["svg"]
    assert hashlib.md5(svg.encode()).digest() == hashlib.md5(SVG_DO_MAPA.read_bytes()).digest()
    ids = set(re.findall(r'id="([^"]+)"', svg))
    botoes = {b for b in PECA_DO_BOTAO if b not in DO_EIXO}
    assert set(arte["pecas"]) == botoes
    assert {b: g for b, g in arte["pecas"].items() if g not in ids} == {}
    assert arte["barra"] in ids and arte["modelo"] == MODELO_DO_CONTROLE


def test_a_arte_pede_a_conexao_e_recusa_o_modelo_que_nao_conhece(curto) -> None:  # noqa: F811
    assert _pedir(curto, ["ler:bateria"], "arte.controle", {})["error"]["code"] == -32010
    recusa = _pedir(curto, ["ler:conexao"], "arte.controle", {"modelo": "outro"})  # (noqa-acento)
    assert recusa["error"]["code"] == -32003 and "modelo" in recusa["error"]["message"]


def test_o_topico_luz_sai_quando_a_cor_muda_e_quem_assina_recebe_a_de_agora(curto) -> None:  # noqa: F811
    assert permissao_valida("ler:luz")
    relogio = _Relogio()
    vermelho, azul, verde = (255, 0, 0), (0, 0, 255), (0, 255, 0)

    async def corrida() -> tuple[list[Any], Any, list[Any], Any]:
        porta = await _porta(curto, ["ler:luz"], relogio)
        primeira, segunda = _Extensao(curto / "mods.sock"), _Extensao(curto / "mods.sock")
        try:
            for ext in (primeira, segunda):
                await asyncio.to_thread(ext.pedir, "mod.ola", {"ficha": "ficha"})
            await asyncio.to_thread(primeira.pedir, "eventos.assinar", {"topicos": ["luz"]})
            porta.luz_do_tique({P1: (1, vermelho), P2: (2, azul), P3: (3, None)})
            relogio.t += 1.0
            porta.luz_do_tique({P1: (1, vermelho), P2: (2, verde), P3: (3, None)})
            relogio.t += 0.5 / LUZ_POR_SEGUNDO
            porta.luz_do_tique({P1: (1, vermelho), P2: (2, azul)})
            ditos = [await asyncio.to_thread(primeira.esperar_evento, 2.0) for _ in range(3)]
            segurado = await asyncio.to_thread(primeira.esperar_evento, 0.2)
            await asyncio.to_thread(segunda.pedir, "eventos.assinar", {"topicos": ["luz"]})
            de_agora = [await asyncio.to_thread(segunda.esperar_evento, 2.0) for _ in range(2)]
            relogio.t += 1.0 / LUZ_POR_SEGUNDO
            porta.luz_do_tique({P1: (1, vermelho), P2: (2, azul)})
            depois = await asyncio.to_thread(primeira.esperar_evento, 2.0)
            return ditos, segurado, de_agora, depois
        finally:
            primeira.fechar()
            segunda.fechar()
            await porta.parar()

    def par(evento: Any) -> tuple[Any, ...]:
        dados = evento["params"]["dados"]
        return evento["params"]["nome"], dados["jogador"], dados["rgb"]

    ditos, segurado, de_agora, depois = asyncio.run(corrida())
    assert [par(d) for d in ditos] == [
        (NOME_DA_LUZ, 1, list(vermelho)), (NOME_DA_LUZ, 2, list(azul)),
        (NOME_DA_LUZ, 2, list(verde))], "a cor que não muda não sai, e a desconhecida não sai"
    assert segurado is None, "o teto de 30 por segundo segura a troca até a leitura seguinte"
    assert sorted(par(d) for d in de_agora) == [
        (NOME_DA_LUZ, 1, list(vermelho)), (NOME_DA_LUZ, 2, list(azul))], "a de agora na assinatura"
    assert par(depois) == (NOME_DA_LUZ, 2, list(azul)), "o que o teto segurou sai depois"


class _PortaQueAnota(Porta):
    def __init__(self) -> None:
        super().__init__(pathlib.Path("/nao-abre.sock"), EventBus(), escritor=None,  # type: ignore[arg-type]
                         o_jogo_escreve=lambda u, c: False, uniq_do_posto=lambda: P1)
        self.lidas: list[dict[str, Any]] = []

    def hora_de_ler_a_luz(self) -> bool:
        return True

    def luz_do_tique(self, leituras: dict[str, Any]) -> None:
        self.lidas.append(dict(leituras))


def test_o_tique_le_a_luz_de_cada_controle_pela_fonte_do_estado_completo(tmp_path) -> None:
    from hefesto_dualsense4unix.core import backend_pydualsense as bp
    from hefesto_dualsense4unix.core.evdev_reader import EvdevReader
    from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
    from hefesto_dualsense4unix.daemon.state_store import StateStore

    leitor = EvdevReader(device_path=tmp_path / "sem-evdev")
    leitor._device_path = None
    controle = bp.PyDualSenseController(evdev_reader=leitor)
    usb, bt = _handle_falso(), _handle_falso()
    bt.conType = SimpleNamespace(name="BT")
    controle._handles = {"AA:BB:CC:00:00:01": usb, "AA:BB:CC:00:00:02": bt}
    controle._sysfs = {}
    servidor = IpcServer(controller=controle, store=StateStore(), profile_manager=None,
                         socket_path=tmp_path / "nao-abre.sock")
    porta = _PortaQueAnota()
    daemon = SimpleNamespace(controller=controle, _ipc_server=servidor,
                             _mods_supervisor=SimpleNamespace(porta=porta),
                             identity_registry=SimpleNamespace(
                                 numero_da_lampada=lambda u, assign=False: {P1: 1, P2: 2}.get(u)))
    loop = asyncio.new_event_loop()
    try:
        for uniq, rgb in ((P1, [255, 0, 0]), (P2, [0, 0, 255])):
            loop.run_until_complete(servidor._handle_led_set({"uniq": uniq, "rgb": rgb}))
        topicos_de_todo_controle_no_servico(daemon, None, frozenset(), frozenset())
    finally:
        loop.close()
    assert porta.lidas, "o tique não leu a luz"
    lida = porta.lidas[-1]
    publicado: list[dict[str, Any]] = [{"uniq": P1}, {"uniq": P2}]
    servidor._enrich_controllers_per_controller(publicado, None)
    assert {u: list(rgb) for u, (_j, rgb) in lida.items()} == {
        e["uniq"]: e["lightbar_rgb"] for e in publicado}
    assert lida[P1][0] == 1 and lida[P2][0] == 2
    assert list(lida[P1][1]) != list(lida[P2][1]), "cada controle com a cor dele"
