"""A janela do Modo imersão diz a conexão de cada controle e o efeito que tocou.

A-JANELA-DO-IMERSAO-DIZ-A-CONEXAO-E-O-EFEITO-01, desenho escolhido (opção A) e a decisão
D-2911-A-FAIXA-ESPERANDO-MOSTRA-O-TESTAR-PELO-NOME.

- ``controles.lista`` traz o ``transporte`` de cada controle (``usb`` ou ``bt``), cabo e rádio na
  mesma lista, de P1 a P4; o transporte que o serviço não diz, ou que não é um dos dois, vai nulo.
- A escrita leva o ``efeito`` que a extensão lhe deu: a porta o guarda com a escrita que passou e o
  entrega no ``ao_vivo``; o que não serve se ignora e a escrita vale; a escrita sem ele apaga o da
  anterior.
- A faixa diz o nome do efeito (o canal fica na dica); esperando um jogo, mostra o que o «Testar»
  tocou e o botão «Abrir a aba Jogar», um link para a aba; tocando e calado, sem o botão.

MORDIDAS: a lista sem o ``transporte``, o ``ao_vivo`` sem o ``efeito``, a faixa que diz sempre o
canal, a faixa esperando sem o botão e a janela que esquece o nome reprovam cada uma a sua régua.
"""
from __future__ import annotations

import asyncio
import os
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as a07
from hefesto_dualsense4unix.mods.porta import TETO_DO_EFEITO, Porta, controles_no_servico
from tests.unit import test_a_porta_lista_os_controles as _lista
from tests.unit.test_a_coluna_agora_e_o_parar_tudo_vem_do_servico import (  # noqa: F401
    P1,
    _Extensao,
    curto,
)
from tests.unit.apelidos_de_mentira import ApelidosQueLembram

P2 = "aa:bb:cc:00:00:02"
SITUACAO = "situacao"  # (noqa-acento)


def _descricao(vias: list[Any]) -> list[dict[str, Any]]:
    return [{"index": n, "connected": True, "uniq": f"aa:bb:cc:00:00:0{n + 1}", "transport": via}
            for n, via in enumerate(vias)]


@pytest.mark.parametrize("vias", [("usb",), ("bt", "usb"), ("usb", "bt", "bt"),
                                  ("bt", "usb", "usb", "bt")])
def test_a_lista_diz_o_transporte_de_cada_controle_de_um_a_quatro(vias: tuple[str, ...]) -> None:
    daemon = SimpleNamespace(controller=SimpleNamespace(
        describe_controllers=lambda: _descricao(list(vias))))
    lista = controles_no_servico(daemon)()
    assert [c["transporte"] for c in lista] == list(vias)
    assert all(c["uniq"].startswith("aa:bb:cc") for c in lista)


def test_o_transporte_que_o_servico_nao_diz_ou_que_nao_serve_vai_nulo() -> None:
    daemon = SimpleNamespace(controller=SimpleNamespace(
        describe_controllers=lambda: _descricao([None, "wifi", "usb"])))
    lista = controles_no_servico(daemon)()
    assert [c["transporte"] for c in lista] == [None, None, "usb"]


def test_a_porta_entrega_a_lista_com_o_transporte_de_cada_um(
        curto: Path) -> None:  # noqa: F811
    def controles() -> list[dict[str, Any]]:
        return [{"uniq": _lista.UM, "jogador": 1, "transporte": "usb"},
                {"uniq": _lista.DOIS, "jogador": 2, "cor": "Cosmic Red", "transporte": "bt"},
                {"uniq": "aa:bb:cc:00:00:03", "jogador": 3, "transporte": "serial"},
                {"uniq": "aa:bb:cc:00:00:04", "jogador": 4}]

    resposta = _lista._pedir_a_lista(curto, [_lista.LER_CONEXAO], controles)
    assert resposta["result"]["controles"] == [
        {"uniq": _lista.apelido(_lista.UM), "jogador": 1, "modelo": "dualsense",
         "transporte": "usb"},
        {"uniq": _lista.apelido(_lista.DOIS), "jogador": 2, "cor": "Cosmic Red",
         "luz": [255, 0, 82], "tom": "#ae335a", "modelo": "dualsense", "transporte": "bt"},
        {"uniq": _lista.apelido("aa:bb:cc:00:00:03"), "jogador": 3, "modelo": "dualsense",
         "transporte": None},
        {"uniq": _lista.apelido("aa:bb:cc:00:00:04"), "jogador": 4, "modelo": "dualsense",
         "transporte": None}]


class _Relogio:
    t = 1000.0

    def __call__(self) -> float:
        return self.t


def _escrever(curto: Path,  # noqa: F811
              pedidos: list[tuple[str, dict[str, Any]]]) -> tuple[
        list[dict[str, Any]], list[Any]]:
    relogio = _Relogio()

    async def escritor(_metodo: str, _pedido: dict[str, Any]) -> Any:
        return {"status": "ok"}

    async def corrida() -> tuple[list[dict[str, Any]], list[Any]]:
        porta = Porta(curto / "mods.sock", EventBus(), escritor=escritor,
                      o_jogo_escreve=lambda uniq, canal: False, uniq_do_posto=lambda: P1,
                      relogio=relogio,
                      controles=lambda: [{"uniq": P1, "jogador": 1}, {"uniq": P2, "jogador": 2}],
                      apelidos=ApelidosQueLembram())
        await porta.iniciar()
        porta.registrar("ficha", "exemplo", os.getpid(),
                        ["escrever:luz", "escrever:vibracao", "publicar:acessorios.estado"])
        ext = _Extensao(curto / "mods.sock")
        try:
            await asyncio.to_thread(ext.pedir, "mod.ola", {"ficha": "ficha"})
            respostas = []
            for metodo, params in pedidos:
                relogio.t += 0.1
                respostas.append(await asyncio.to_thread(ext.pedir, metodo, params))
            return porta.ao_vivo_de("exemplo")["escritas"], respostas
        finally:
            ext.fechar()
            await porta.parar()

    return asyncio.run(corrida())


def test_a_porta_guarda_o_efeito_com_a_escrita_e_o_entrega_no_ao_vivo(
        curto: Path) -> None:  # noqa: F811
    escritas, respostas = _escrever(curto, [
        ("luz.set", {"uniq": P1, "rgb": [255, 0, 0], "efeito": "Susto"}),
        ("vibracao.set", {"uniq": P2, "fraco": 10, "forte": 20, "efeito": "Golpe com lado"}),
        ("luz.set", {"uniq": P2, "rgb": [0, 0, 255]})])
    assert all("result" in r for r in respostas), respostas
    por = {(e["canal"], e["controle"]): e.get("efeito") for e in escritas}
    assert por == {("luz", 0): "Susto", ("vibracao", 1): "Golpe com lado", ("luz", 1): None}


@pytest.mark.parametrize("ruim", ["", "   ", "linha\nquebrada", "x" * (TETO_DO_EFEITO + 1), 7,
                                  ["Susto"], None])
def test_o_efeito_que_nao_serve_se_ignora_e_a_escrita_vale(curto: Path, ruim: Any) -> None:  # noqa: F811
    escritas, respostas = _escrever(curto, [
        ("luz.set", {"uniq": P1, "rgb": [1, 2, 3], "efeito": ruim})])
    assert "result" in respostas[0], respostas
    assert len(escritas) == 1 and "efeito" not in escritas[0]


def test_a_escrita_sem_o_efeito_apaga_o_da_anterior_no_mesmo_canal(curto: Path) -> None:  # noqa: F811
    escritas, _ = _escrever(curto, [
        ("luz.set", {"uniq": P1, "rgb": [1, 2, 3], "efeito": "Susto"}),
        ("luz.set", {"uniq": P1, "rgb": [0, 0, 0]})])
    assert len(escritas) == 1 and "efeito" not in escritas[0]


def _estado(escritas: list[dict[str, Any]], situacao: str | None) -> dict[str, Any]:
    base: dict[str, Any] = {"ligado": True, "ao_vivo": {
        "controles": [{"jogador": 1, "cor": "Starlight Blue"}, {"jogador": 2, "cor": "Cosmic Red"}],
        "escritas": escritas}}
    if situacao is not None:
        base[SITUACAO] = {"estado": situacao, "frase": None}
    return base


ESCRITAS = [{"canal": "haptica", "controle": 0, "ha_ms": 200, "efeito": "Susto"},
            {"canal": "haptica", "controle": 1, "ha_ms": 4000, "efeito": "Coração"},
            {"canal": "vibracao", "controle": 0, "ha_ms": 9000}]
CHIP = re.compile(r'<span class="fx-ev[^"]*"( data-dica="([^"]*)")?><b>([^<]+)</b>([^<]+)<i>')


def test_a_faixa_diz_o_nome_do_efeito_com_o_canal_na_dica_e_o_canal_quando_nao_ha_nome() -> None:
    html = exp.faixa_html(["controle", "linhas"], _estado(ESCRITAS, "tocando"))
    assert CHIP.findall(html) == [
        (' data-dica="Vibração fina"', "Vibração fina", "Susto", "Starlight Blue"),
        (' data-dica="Vibração fina"', "Vibração fina", "Coração", "Cosmic Red"),
        ("", "", "Motores", "Starlight Blue")]


def test_a_faixa_escapa_o_nome_do_efeito() -> None:
    estado = _estado([{"canal": "luz", "controle": 0, "ha_ms": 0, "efeito": "<b>x</b>"}], None)
    html = exp.faixa_html(["controle"], estado)
    assert "<b>x</b>" not in html and "&lt;b&gt;x&lt;/b&gt;" in html


def test_o_ao_vivo_leva_o_efeito_a_ultima_da_faixa() -> None:
    ultimas = exp.ultimas_do_estado(_estado(ESCRITAS, "tocando"))
    assert [(u.canal, u.efeito) for u in ultimas] == [
        ("haptica", "Susto"), ("haptica", "Coração"), ("vibracao", "")]
    sujo = _estado([{"canal": "luz", "controle": 0, "ha_ms": 0, "efeito": "a\nb"},
                    {"canal": "luz", "controle": 1, "ha_ms": 1, "efeito": 5}], None)
    assert [u.efeito for u in exp.ultimas_do_estado(sujo)] == ["", ""]


def test_a_janela_lembra_o_nome_do_efeito_junto_com_a_escrita() -> None:
    a07._MEXIDA.ultimas = {}
    primeira = a07._ultimas_da_janela(_estado(ESCRITAS, "tocando"))
    assert [(u.canal, u.controle, u.efeito) for u in primeira] == [
        ("haptica", "Starlight Blue", "Susto"), ("haptica", "Cosmic Red", "Coração"),
        ("vibracao", "Starlight Blue", "")]
    depois = a07._ultimas_da_janela(_estado([], "tocando"))
    assert [u.efeito for u in depois] == ["Susto", "Coração", ""], "a janela guarda o nome"
    a07._MEXIDA.ultimas = {}


def test_esperando_um_jogo_a_faixa_mostra_o_que_o_testar_tocou_e_o_botao_da_aba_jogar() -> None:
    """D-2911-A-FAIXA-ESPERANDO-MOSTRA-O-TESTAR-PELO-NOME."""
    botao = re.compile(r'<a class="btn mini" href="01-jogar\.html"[^>]*data-dica="Escolha o jogo e '
                       r'abra-o pela aba Jogar">Abrir a aba Jogar</a>')
    for situacao, com_botao in (("esperando", True), ("tocando", False), ("calado", False),
                                (None, False)):
        html = exp.faixa_html(["controle", "linhas"], _estado(ESCRITAS, situacao))
        assert bool(botao.search(html)) is com_botao, situacao
        assert ("fx-feed" in html) is (situacao != "calado"), situacao
    esperando = exp.faixa_html(["controle", "linhas"], _estado(ESCRITAS, "esperando"))
    assert 'data-situacao="esperando"' in esperando and "Susto" in esperando
    parada = exp.faixa_html(["controle", "linhas"], {"ligado": False})
    assert "Abrir a aba Jogar" not in parada


def test_o_botao_vai_na_linha_dos_pares_depois_deles() -> None:
    estado = _estado([], "esperando")
    estado["linhas"] = [{"rotulo": "Ajuste", "valor": "Universal"}]
    html = exp.faixa_html(["controle", "linhas"], estado)
    linha = re.search(r'<div class="fx-l2">(.*?)</div>', html, re.S)
    assert linha is not None
    assert linha.group(1).index("Universal") < linha.group(1).index("Abrir a aba Jogar")


@pytest.mark.parametrize("qual", ["haptica.tocar", "som.tocar", "leds.set"])
def test_a_haptica_o_som_e_as_luzes_de_jogador_levam_o_efeito_ao_ao_vivo(
        curto: Path, qual: str) -> None:  # noqa: F811
    """O «Testar» do Coração e do Susto vai pela háptica e pelo som, e o do lado pelas luzes: o
    nome que a extensão dá chega ao ``ao_vivo`` também por esse caminho, e o coberto não entra."""
    from hefesto_dualsense4unix.mods.porta import _Credencial

    async def escritor(_metodo: str, _pedido: dict[str, Any]) -> Any:
        return {"status": "ok"}

    fonte = SimpleNamespace(relogio=lambda: 1000.0, toques={})
    porta = Porta(curto / "mods.sock", EventBus(), escritor=escritor,
                  o_jogo_escreve=lambda uniq, canal: False, uniq_do_posto=lambda: P1,
                  relogio=lambda: 1000.0, arbitro=lambda: fonte,
                  controles=lambda: [{"uniq": P1, "jogador": 1}, {"uniq": P2, "jogador": 2}],
                  apelidos=ApelidosQueLembram())
    cobre = {"agora": False}

    def veredito(*_a: Any) -> Any:
        return SimpleNamespace(vale=True, coberto=cobre["agora"])

    async def leds(*_a: Any) -> dict[str, Any]:
        return {"status": "coberto" if cobre["agora"] else "ok"}

    porta._tocar_a_haptica = veredito  # type: ignore[method-assign]
    porta._tocar_o_som = veredito  # type: ignore[method-assign]
    porta._acender_os_leds = leds  # type: ignore[method-assign]
    sessao = _Credencial("exemplo", os.getpid(), frozenset(
        {"escrever:haptica", "escrever:som", "escrever:leds"}))
    canal = {"haptica.tocar": "haptica", "som.tocar": "som", "leds.set": "leds"}[qual]

    async def corrida() -> None:
        await porta._de_fora(sessao, qual, {"uniq": P1, "lado": "esquerdo", "efeito": "Coração"})
        cobre["agora"] = True
        await porta._de_fora(sessao, qual, {"uniq": P2, "lado": "esquerdo", "efeito": "Susto"})

    asyncio.run(corrida())
    assert [(e["canal"], e["controle"], e.get("efeito"))
            for e in porta.ao_vivo_de("exemplo")["escritas"]] == [(canal, 0, "Coração")]
