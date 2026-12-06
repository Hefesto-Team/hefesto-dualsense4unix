"""O motor do Modo acessível: o pedido ``acessivel.ligar`` da porta vira cursor, clique e tecla num
par privado de mouse e teclado, cala o controle para o jogo e solta tudo quando deixa de valer
(O-MOTOR-DO-MODO-ACESSIVEL-CLICA-MOVE-E-CALA-O-CONTROLE-PELA-PORTA-01).

O ``uinput`` é de mentira e grava o que cada aparelho emite; o relógio é injetado. O leitor de
cada régua é o evento gravado. MORDIDAS (03/12/2026): a porta sem conferir a permissão; o eixo
da outra mão; o reflexo por translação; a linha omitida sem ``__NADA__``; a conta pela fase e o
ritmo fixo; o repouso sem a pergunta e sem a causa; a soltura sem a linha da porta e sem o prazo.
"""
from __future__ import annotations

import asyncio
import math
import os
import random
import sys
import time
import types
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from hefesto_dualsense4unix.core import acoes_de_botao as acoes
from hefesto_dualsense4unix.core import acessivel
from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
from hefesto_dualsense4unix.daemon.protocolo_do_ipc import CODE_INVALID_PARAMS
from hefesto_dualsense4unix.daemon.subsystems.big_picture import BigPicture
from hefesto_dualsense4unix.daemon.subsystems import dsu, gamepad, hotkey
from hefesto_dualsense4unix.daemon.subsystems import mouse as sub
from hefesto_dualsense4unix.integrations import uhid_gamepad as uhid
from hefesto_dualsense4unix.integrations.uinput_keyboard import DEVICE_NAME as TECLADO
from hefesto_dualsense4unix.integrations.uinput_mouse import DEVICE_NAME as MOUSE
from hefesto_dualsense4unix.mods.porta import (
    CODE_NAO_ESCREVEU,
    CODE_O_JOGO_ESCREVE,
    CODE_SEM_PERMISSAO,
    Apelidos,
    Porta,
)
from hefesto_dualsense4unix.testing import FakeController
from tests.unit import test_as_modificacoes_rodam_fora_do_daemon as _base
from tests.unit import test_o_pad_virtual_vai_ao_neutro_quando_a_entrada_emudece as _pads
from tests.unit.test_o_gatilho_vira_clique_sem_ligar_o_cursor import (
    _estado,
    _OskDeMentira,
    _UinputPorDevice,
)

_Cliente, curto = _base._Cliente, _base.curto
UM, DOIS, TRES = "aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02", "aa:bb:cc:00:00:03"
QUATRO = "aa:bb:cc:00:00:04"
HZ = 60
PEDIR = "pedir:acessivel"  # (noqa-acento)
MAO, ACAO, DONO = "mao", "acao", "extensao:"  # (noqa-acento)
SETAS_E_TOQUES = {"KEY_UP", "KEY_DOWN", "KEY_LEFT", "KEY_RIGHT", "KEY_ENTER", "KEY_ESC"}
AUTO = {"inicio_cps": 4, "teto_cps": 20, "ate_o_teto_ms": 3000}
_DE_UM_LADO_AO_OUTRO = (
    ("triangle", "dpad_up"), ("cross", "dpad_down"), ("circle", "dpad_left"),
    ("square", "dpad_right"), ("r1", "l1"), ("r3", "l3"), ("options", "create"),
    ("touchpad_right_press", "touchpad_left_press"))
NA_ESQUERDA = {**dict(_DE_UM_LADO_AO_OUTRO), **{la: ca for ca, la in _DE_UM_LADO_AO_OUTRO},
               "touchpad_middle_press": "touchpad_middle_press", "l2": "r2", "r2": "l2"}
Pedir = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]]


class _Uinput(_UinputPorDevice):
    """O ``uinput`` de mentira por aparelho, que também conta os aparelhos de pé."""

    def __init__(self) -> None:
        super().__init__()
        self.de_pe = 0

    def Device(self, caps: Any, name: str = "") -> Any:  # noqa: N802
        aparelho = super().Device(caps, name)
        self.de_pe += 1
        aparelho.destroy = lambda: setattr(self, "de_pe", self.de_pe - 1)
        return aparelho


class _Cena:
    """O serviço de mentira com o motor de verdade: o relógio, os outros controles e o que
    saiu de cada aparelho."""

    def __init__(self) -> None:
        self.agora = 100.0
        self.uinput = _Uinput()
        self.outros: dict[str, tuple[frozenset[str], int, int]] = {}
        self.eixos: dict[str, dict[str, int]] = {}
        self.nativo = False
        self.pedido: acessivel.Pedido | None = None
        self.servico = types.SimpleNamespace(
            store=types.SimpleNamespace(), controller=types.SimpleNamespace(primary_uniq=UM),
            config=types.SimpleNamespace(mouse_speed=6, mouse_scroll_speed=1, poll_hz=HZ),
            is_native_mode=lambda: self.nativo, _gamepad_device=None, _motor_acessivel=None,
            _tabela_no_jogo=None, _teclado_so_no_jogo=False, _teclado_sempre=False,
            _estava_no_jogo=False, _keyboard_device=None, _mouse_device=None,
            _teclas_do_analogico=None, _emulation_suppressed=False)

    def pedir(self, dono: str = "ext-a", **params: Any) -> acessivel.Pedido:
        """Guarda o pedido como a porta guarda: lê, abre o par do motor e passa a valer."""
        dele = sub.ServicoAcessivel(self.servico)
        pedido = acessivel.ler({MAO: "direita", "ate_ms": 2000, **params},
                             cps_maximo=dele.cps_maximo())
        assert pedido is not None and dele.abrir(pedido)
        acessivel.ACESSIVEL.pedir(dono, pedido)
        self.pedido = pedido
        return pedido

    def tique(self, botoes: frozenset[str] = frozenset(), *, passo: float = 1 / HZ,
              pronto: bool = True, no_jogo: bool = False, renova: bool = False,
              **estado: int) -> None:
        """Um tique do laço: o relógio anda, o laço diz se atende e despacha."""
        self.agora += passo
        if renova and self.pedido is not None:
            acessivel.ACESSIVEL.pedir("ext-a", self.pedido)
        sub.atender_ao_acessivel(self.servico, pronto)
        lido = _estado(**estado)
        sub.despachar_no_jogo(
            self.servico, lido, sub.botoes_com_os_gatilhos(botoes, lido.l2_raw, lido.r2_raw),
            no_jogo=no_jogo, gatilhos=(lido.l2_raw, lido.r2_raw))

    def mouse(self) -> list[tuple[str, int]]:
        return self.uinput.saiu.get(MOUSE, [])

    def teclado(self) -> list[tuple[str, int]]:
        return self.uinput.saiu.get(TECLADO, [])

    def tudo(self) -> list[tuple[str, int]]:
        return [*self.mouse(), *self.teclado()]

    def limpar(self) -> None:
        for gravado in self.uinput.saiu.values():
            gravado.clear()

    def apertados(self) -> set[str]:
        """Os códigos que ficaram apertados: o último valor de cada um é 1."""
        ultimo: dict[str, int] = {}
        for nome, valor in self.tudo():
            if nome.startswith(("BTN_", "KEY_")):
                ultimo[nome] = valor
        return {nome for nome, valor in ultimo.items() if valor}


@pytest.fixture
def cena(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Cena]:
    c = _Cena()
    mesa = acessivel.ACESSIVEL
    mesa.soltar()
    mesa.atender(True)
    monkeypatch.setitem(sys.modules, "uinput", c.uinput)
    monkeypatch.setattr(mesa, "relogio", lambda: c.agora)
    monkeypatch.setattr(sub, "_agora", lambda: c.agora)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.daemon.subsystems.poll.gatilhos_de_cada_controle",
        lambda _d: dict(c.outros))
    centro = {"lx": 128, "ly": 128, "rx": 128, "ry": 128}
    monkeypatch.setattr(
        "hefesto_dualsense4unix.daemon.subsystems.poll._snapshots_do_coop",
        lambda _d: {u: types.SimpleNamespace(**{**centro, **c.eixos.get(u, {})})
                    for u in c.outros})
    monkeypatch.setattr(
        "hefesto_dualsense4unix.daemon.subsystems.poll._sentados_no_coop",
        lambda _d: frozenset())
    yield c
    mesa.soltar()
    mesa.atender(True)


def _pela_porta(curto: Path, cena: _Cena, roteiro: Callable[[Porta, Pedir, Any], Awaitable[Any]],
                *, permissoes: tuple[str, ...] = (PEDIR,), servico: Any = "o da cena") -> Any:
    """Abre a porta com o serviço da cena, apresenta a ``ext-a`` e roda o roteiro."""
    async def corrida() -> Any:
        async def escritor(_metodo: str, _pedido: dict[str, Any]) -> Any:
            return {"status": "ok"}

        dele = (lambda: sub.ServicoAcessivel(cena.servico)) if servico == "o da cena" else servico
        porta = Porta(curto / "mods.sock", EventBus(), escritor=escritor,
                      o_jogo_escreve=lambda _u, _c: False, uniq_do_posto=lambda: UM,
                      servico_acessivel=dele, apelidos=Apelidos(b"chave-do-motor"))
        await porta.iniciar()
        porta.registrar("ficha-a", "ext-a", os.getpid(), list(permissoes))
        porta.registrar("ficha-b", "ext-b", os.getpid(), [PEDIR])
        cliente = _Cliente(curto / "mods.sock")

        async def pedir(metodo: str, params: dict[str, Any]) -> dict[str, Any]:
            return await asyncio.to_thread(cliente.pedir, metodo, params)

        try:
            await pedir("mod.ola", {"ficha": "ficha-a"})
            return await roteiro(porta, pedir, cliente)
        finally:
            cliente.fechar()
            await porta.parar()

    return asyncio.run(corrida())


def _ligar(**params: Any) -> dict[str, Any]:
    return {MAO: "direita", "ate_ms": 1500, **params}


def test_o_reflexo_e_exato_e_cobre_as_22_linhas() -> None:
    assert set(acessivel.REFLEXO) == set(acoes.BOTOES) and len(acoes.BOTOES) == 22
    assert all(acessivel.refletir(acessivel.refletir(b)) == b for b in acoes.BOTOES)
    assert acessivel.refletir("circle") == "dpad_left", "o de fora de um lado é o de fora do outro"
    assert acessivel.refletir("square") == "dpad_right"
    assert acessivel.refletir("touchpad_middle_press") == "touchpad_middle_press"
    assert acessivel.refletir("r2") == "l2" and acessivel.refletir("r3_direcao") == "l3_direcao"


def test_a_lista_de_acoes_e_fechada_e_sai_da_lista_do_produto() -> None:
    assert set(acessivel.ACOES) - acessivel.DO_MOTOR <= set(acoes.ACOES)
    assert {"__ALTERNAR_ROLAGEM__", "__PRENDER_CLIQUE__", "__AUTO_CLIQUE__"} == acessivel.DO_MOTOR
    assert [a for a in acessivel.ACOES if a.startswith("BTN_")] == [
        "BTN_LEFT", "BTN_RIGHT", "BTN_MIDDLE"]
    assert len([a for a in acessivel.ACOES if a.startswith("KEY_")]) == 20
    de_fora = {acoes.TOKEN_STEAM, acoes.TOKEN_PROGRAMA, acoes.TOKEN_SAIR_DO_JOGO,
               acoes.TOKEN_CURSOR, acoes.TOKEN_ROLAGEM, acoes.TOKEN_WASD, acoes.TOKEN_SETAS}
    assert de_fora.isdisjoint(acessivel.ACOES)
    assert {"__TOGGLE_OSK__", acoes.TOKEN_NADA} <= set(acessivel.ACOES)
    assert set(acessivel.BOTOES_DO_MAPA) == set(acoes.BOTOES) - {"ps", "r3_direcao", "l3_direcao"}


@pytest.mark.parametrize(("params", "campo"), [
    ({MAO: "as duas"}, MAO),
    (_ligar(ate_ms=0), "ate_ms"),
    (_ligar(ate_ms=2001), "ate_ms"),
    ({MAO: "direita"}, "ate_ms"),
    (_ligar(cursor={"velocidade": 13}), "cursor.velocidade"),
    (_ligar(botoes={"r2": "BTN_LEFT"}, auto_clique=AUTO), "auto_clique"),
    (_ligar(botoes={"ps": "BTN_LEFT"}), "botoes.ps"),
    (_ligar(botoes={"r3_direcao": "BTN_LEFT"}), "botoes.r3_direcao"),
    (_ligar(botoes={"cross": "__STEAM__"}), "botoes.cross"),
    (_ligar(botoes={"cross": "__PROGRAMA__"}), "botoes.cross"),
    (_ligar(botoes={"cross": "__CURSOR__"}), "botoes.cross"),
    (_ligar(botoes={"cross": "KEY_POWER"}), "botoes.cross"),
    (_ligar(auto_clique={**AUTO, "inicio_cps": 21}), "auto_clique.inicio_cps"),
    (_ligar(auto_clique={**AUTO, "teto_cps": 1001}), "auto_clique.teto_cps"),
    (_ligar(auto_clique={**AUTO, ACAO: "__STEAM__"}), "auto_clique.acao"),
    (_ligar(auto_clique={**AUTO, "curso": 200}), "auto_clique.curso"),
    (_ligar(clique=1), "clique"),
    (_ligar(auto_clique={**AUTO, "cps": 12}), "auto_clique.cps"),
    (_ligar(auto_clique={**AUTO, "acelera": "rapido"}), "auto_clique.acelera"),
    (_ligar(auto_clique={**AUTO, "ativar": "sempre"}), "auto_clique.ativar"),
    (_ligar(auto_clique={**AUTO, "acelera": "forca", "ativar": "alternando"}),
     "auto_clique.ativar"),
    (_ligar(auto_clique={**AUTO, "curso_ate_o_teto": 30}), "auto_clique.curso_ate_o_teto"),
    (_ligar(rolagem={"velocidade": 6}), "rolagem.velocidade"),
    (_ligar(rolagem={"segurando": "sim"}), "rolagem.segurando"),
    (_ligar(rolagem={"ritmo": 1}), "rolagem.ritmo"),
    (_ligar(botoes={"cross": "__AUTO_CLIQUE__", "circle": "__AUTO_CLIQUE__"}, auto_clique=AUTO),
     "botoes"),
    (_ligar(botoes={"cross": "__AUTO_CLIQUE__"}), "botoes"),
])
def test_o_pedido_fora_do_contrato_e_recusado_com_o_nome_do_campo(
    curto: Path, cena: _Cena, params: dict[str, Any], campo: str,
) -> None:
    """O campo fora do contrato recusa com o nome dele; pela força não se alterna
    (D-0312-O-AUTO-CLIQUE-ALTERNADO-GUARDA-O-RITMO-DO-APERTO-QUE-LIGOU)."""
    async def roteiro(_porta: Porta, pedir: Pedir, _cliente: Any) -> dict[str, Any]:
        return await pedir("acessivel.ligar", params)

    erro = _pela_porta(curto, cena, roteiro)["error"]
    assert erro["code"] == CODE_INVALID_PARAMS and campo in erro["message"], erro
    assert acessivel.ACESSIVEL.vale() is None and cena.uinput.de_pe == 0


def test_a_porta_confere_a_permissao_o_modo_e_o_dono(curto: Path, cena: _Cena) -> None:
    """Sem a permissão, ``-32010``; no Modo Nativo e no Steam Input, ``-32011`` com o modo; a
    segunda extensão, ``-32011`` com quem vence; sem o par virtual, ``-32013``.

    D-0312-O-MOTOR-DO-MODO-ACESSIVEL-MORA-NO-SERVICO-E-SE-PEDE-POR-INTENCAO.
    """
    async def sem_permissao(_porta: Porta, pedir: Pedir, _cliente: Any) -> dict[str, Any]:
        return await pedir("acessivel.ligar", _ligar())

    erro = _pela_porta(curto, cena, sem_permissao, permissoes=("ler:botoes",))["error"]
    assert erro["code"] == CODE_SEM_PERMISSAO and PEDIR in erro["message"], erro

    async def roteiro(_porta: Porta, pedir: Pedir, _cliente: Any) -> None:
        valeu = await pedir("acessivel.ligar", _ligar())
        assert valeu["result"]["status"] == "ok" and acessivel.ACESSIVEL.dono() == "ext-a", valeu
        outra = _Cliente(curto / "mods.sock")
        try:
            await asyncio.to_thread(outra.pedir, "mod.ola", {"ficha": "ficha-b"})
            recusa = await asyncio.to_thread(outra.pedir, "acessivel.ligar", _ligar())
        finally:
            outra.fechar()
        assert recusa["error"]["code"] == CODE_O_JOGO_ESCREVE, recusa
        assert recusa["error"]["data"] == {"canal": acessivel.CANAL, "vence": DONO + "ext-a"}
        assert acessivel.ACESSIVEL.dono() == "ext-a"
        for modo, ligar in (("nativo", True), ("steam_input", False)):
            cena.nativo = ligar
            if not ligar:
                cena.servico.modo_de_mentira = modo
            recusa = await pedir("acessivel.ligar", _ligar())
            assert recusa["error"]["code"] == CODE_O_JOGO_ESCREVE, recusa
            assert recusa["error"]["data"] == {"canal": acessivel.CANAL, "modo": modo}, recusa
            assert acessivel.ACESSIVEL.vale() is None, "o pedido que valia não caiu"
            parado = await pedir("acessivel.ligar", {MAO: "desligada"})
            assert parado["result"] == {"status": "ok", MAO: "desligada", "cps_maximo": 30,
                                        "atende": False, "modo": modo}, parado
            cena.nativo = False

    steam = pytest.MonkeyPatch()
    de_verdade = sub.modo_do_servico
    steam.setattr(sub, "modo_do_servico", lambda d: getattr(d, "modo_de_mentira", None)
                  if not cena.nativo and hasattr(d, "modo_de_mentira") else de_verdade(d))
    try:
        _pela_porta(curto, cena, roteiro)
    finally:
        steam.undo()

    async def sem_par(_porta: Porta, pedir: Pedir, _cliente: Any) -> dict[str, Any]:
        return await pedir("acessivel.ligar", _ligar())

    cena.tique()
    assert cena.uinput.de_pe == 0, "o par do motor ficou de pé depois do desligar"
    cena.uinput.Device = None  # type: ignore[assignment]
    erro = _pela_porta(curto, cena, sem_par)["error"]
    assert erro["code"] == CODE_NAO_ESCREVEU and "não abriram" in erro["message"], erro
    assert acessivel.ACESSIVEL.vale() is None
    erro = _pela_porta(curto, cena, sem_par, servico=None)["error"]
    assert erro["code"] == CODE_NAO_ESCREVEU, erro


def test_a_resposta_diz_o_teto_do_laco_e_os_botoes_fisicos(curto: Path, cena: _Cena) -> None:
    async def roteiro(_porta: Porta, pedir: Pedir, _cliente: Any) -> None:
        parado = await pedir("acessivel.ligar", {MAO: "desligada", "ate_ms": "tanto faz"})
        assert parado["result"] == {
            "status": "ok", MAO: "desligada", "cps_maximo": 30, "atende": True}, parado
        feito = await pedir("acessivel.ligar", {
            MAO: "esquerda", "ate_ms": 1500, "cursor": {"velocidade": 9},
            "botoes": {"cross": "BTN_LEFT", "circle": "KEY_SPACE"},
            "auto_clique": {"inicio_cps": 4, "teto_cps": 120, "ate_o_teto_ms": 3000}})
        assert feito["result"] == {
            "status": "ok", MAO: "esquerda", "cps_maximo": 30,
            "valendo": {
                "ate_ms": 1500, "cursor": {"analogico": "l3_direcao", "velocidade": 9},
                "botoes": {"dpad_down": "BTN_LEFT", "dpad_left": "KEY_SPACE"},
                "auto_clique": {"botao": "l2", ACAO: "BTN_LEFT", "inicio_cps": 4,
                                "teto_cps": 30, "ate_o_teto_ms": 3000, "acelera": "tempo",
                                "curso_ate_o_teto": 255, "ativar": "segurando"}},
            "estado": {"analogico": "cursor", "controles": []}}, feito
        acima = await pedir("acessivel.ligar", _ligar(
            auto_clique={"inicio_cps": 50, "teto_cps": 120, "ate_o_teto_ms": 3000}))
        assert acima["result"]["valendo"]["auto_clique"]["inicio_cps"] == 30, acima
        sem_nada = await pedir("acessivel.ligar", _ligar())
        assert sem_nada["result"]["valendo"] == {
            "ate_ms": 1500, "cursor": {"analogico": "r3_direcao", "velocidade": 6},
            "botoes": {}}, sem_nada

    _pela_porta(curto, cena, roteiro)


@pytest.mark.parametrize((MAO, "da_mao", "da_outra"), [
    ("direita", "raw_rx", "raw_lx"), ("esquerda", "raw_lx", "raw_rx")])
def test_o_analogico_da_mao_move_o_cursor_e_o_outro_nao(
    cena: _Cena, mao: str, da_mao: str, da_outra: str,
) -> None:
    cena.pedir(mao=mao)
    for _ in range(30):
        cena.tique(**{da_outra: 255})
    assert not [e for e in cena.mouse() if e[0].startswith("REL_")], cena.mouse()
    for _ in range(30):
        cena.tique(**{da_mao: 255})
    andou = [v for n, v in cena.mouse() if n == "REL_X"]
    assert andou and all(v > 0 for v in andou), "o analógico da mão não levou o cursor à direita"
    assert not [e for e in cena.mouse() if e[0] in ("REL_WHEEL", "REL_HWHEEL")]


def test_a_velocidade_do_pedido_leva_o_cursor_no_par_que_nasce_e_no_que_renova(
    cena: _Cena,
) -> None:
    """``cursor.velocidade`` 12 leva o cursor mais longe que 2, no par que nasce com o pedido e
    no pedido que renova com outra velocidade; a velocidade da Navegação (6) não vale."""
    def andou(**params: Any) -> int:
        cena.limpar()
        cena.pedir(**params)
        for _ in range(30):
            cena.tique(raw_rx=255)
        return sum(v for n, v in cena.mouse() if n == "REL_X")

    devagar = andou(cursor={"velocidade": 2})
    renovado = andou(cursor={"velocidade": 12})
    acessivel.ACESSIVEL.soltar()
    cena.tique()
    assert cena.uinput.de_pe == 0
    nasceu = andou(cursor={"velocidade": 12})
    assert 0 < devagar < renovado and devagar < nasceu, (devagar, renovado, nasceu)


def test_o_mapa_aceita_todo_botao_menos_o_ps_e_os_analogicos() -> None:
    assert set(NA_ESQUERDA) == set(acessivel.BOTOES_DO_MAPA)


@pytest.mark.parametrize("no_pedido", sorted(NA_ESQUERDA))
def test_na_mao_esquerda_a_acao_sai_pelo_botao_refletido_e_por_nenhum_outro(
    cena: _Cena, no_pedido: str,
) -> None:
    """O par de cada botão é o escrito aqui, à mão: ``circle`` sai em ``dpad_left``."""
    cena.pedir(mao="esquerda", botoes={no_pedido: "KEY_H"})
    fisico = NA_ESQUERDA[no_pedido]
    for botao in sorted(set(acoes.BOTOES) - {fisico, "l3_direcao", "r3_direcao"}):
        gatilho = {"l2_raw": 255} if botao == "l2" else {"r2_raw": 255} if botao == "r2" else {}
        cena.tique(frozenset() if gatilho else frozenset({botao}), **gatilho)
        cena.tique()
    assert cena.tudo() == [], f"{no_pedido} na esquerda saiu por outro botão: {cena.tudo()}"
    gatilho = {"r2_raw": 255} if fisico == "r2" else {}
    cena.tique(frozenset() if gatilho else frozenset({fisico}), **gatilho)
    cena.tique()
    assert cena.teclado() == [("KEY_H", 1), ("KEY_H", 0)], (fisico, cena.teclado())


@pytest.mark.parametrize("transporte", ["usb", "bt"])
def test_o_botao_vira_clique_e_tecla_e_o_que_nao_esta_no_mapa_nao_faz_nada(
    cena: _Cena, transporte: str,
) -> None:
    """D-0312-O-MOTOR-DO-MODO-ACESSIVEL-MORA-NO-SERVICO-E-SE-PEDE-POR-INTENCAO: o clique por borda,
    a tecla no teclado do motor, o de fábrica calado, e o mesmo clique de dois controles
    solta quando o último solta."""
    cena.pedir(botoes={"cross": "BTN_LEFT", "circle": "KEY_SPACE"})
    for _ in range(3):
        cena.tique(frozenset({"cross", "circle"}), transport=transporte)  # type: ignore[arg-type]
    assert cena.mouse() == [("BTN_LEFT", 1)] and cena.teclado() == [("KEY_SPACE", 1)]
    cena.tique()
    assert cena.mouse()[-1] == ("BTN_LEFT", 0) and cena.teclado()[-1] == ("KEY_SPACE", 0)
    cena.limpar()
    for botao in ("dpad_up", "dpad_down", "dpad_left", "dpad_right", "square", "triangle",
                  "r3", "l3", "r1", "options"):
        cena.tique(frozenset({botao}))
        cena.tique()
    assert cena.tudo() == [], f"o botão fora do mapa agiu: {cena.tudo()}"
    cena.pedir(botoes={})
    for botao in ("circle", "square", "dpad_up", "cross"):
        cena.tique(frozenset({botao}))
        cena.tique()
    assert SETAS_E_TOQUES.isdisjoint(n for n, _v in cena.tudo()), cena.tudo()
    assert cena.tudo() == []
    cena.pedir(botoes={"cross": "BTN_LEFT"})
    cena.tique(frozenset({"cross"}))
    cena.outros[DOIS] = (frozenset({"cross"}), 0, 0)
    cena.tique(frozenset({"cross"}))
    cena.tique()
    assert cena.mouse() == [("BTN_LEFT", 1)], "o primeiro soltou e o clique caiu"
    cena.outros[DOIS] = (frozenset(), 0, 0)
    cena.tique()
    assert cena.mouse() == [("BTN_LEFT", 1), ("BTN_LEFT", 0)]


def test_o_botao_abre_o_teclado_na_tela_pelo_atendente_do_servico(cena: _Cena) -> None:
    osk = _OskDeMentira()
    cena.servico._osk_controller = osk
    cena.pedir(botoes={"triangle": "__TOGGLE_OSK__"})
    cena.tique(frozenset({"triangle"}))
    cena.tique()
    assert ("__TOGGLE_OSK__", "press") in osk.toques and cena.tudo() == [], osk.toques


def _bordas(cena: _Cena, segundos: float, *, curso: int = 255, atraso: float = 0.0,
            codigo: str = "BTN_LEFT") -> list[float]:
    """Segura o gatilho da mão por ``segundos`` e devolve, a contar do aperto, o instante de
    cada borda de subida do código pedido."""
    sorte = random.Random(1)
    comeco = cena.agora
    instantes: list[float] = []
    while cena.agora - comeco < segundos:
        antes = len(cena.mouse())
        cena.tique(passo=1 / HZ + (sorte.uniform(0, atraso) if atraso else 0.0),
                   renova=True, r2_raw=curso)
        instantes += [cena.agora - comeco for evento in cena.mouse()[antes:]
                      if evento == (codigo, 1)]
    return instantes


def _por_segundo(instantes: list[float], segundos: int) -> list[int]:
    return [sum(1 for t in instantes if s <= t < s + 1) for s in range(segundos)]


def test_o_auto_clique_sobe_em_rampa_pelo_tempo_e_recomeca_ao_soltar(cena: _Cena) -> None:
    cena.pedir(auto_clique=AUTO)
    cena.tique()
    assert cena.mouse() == []
    bordas = _bordas(cena, 5.0)
    assert bordas[0] == pytest.approx(1 / HZ), "o primeiro clique não saiu no tique do aperto"
    por_segundo = _por_segundo(bordas, 5)
    assert por_segundo == sorted(por_segundo), f"o ritmo caiu no meio da rampa: {por_segundo}"
    assert 5 <= por_segundo[0] <= 9 and 11 <= por_segundo[1] <= 14, por_segundo
    assert 16 <= por_segundo[2] <= 19 and por_segundo[3:] == [20, 20], por_segundo
    assert abs(len([t for t in bordas if t < 3.0]) - 37) <= 1, "a rampa não é a linha reta"
    cena.tique()
    assert cena.mouse()[-1] == ("BTN_LEFT", 0), "soltar o gatilho não soltou o clique"
    cena.limpar()
    de_novo = _bordas(cena, 1.0)
    assert 5 <= len(de_novo) <= 9, f"soltar e apertar não recomeçou no início: {len(de_novo)}"


def test_o_auto_clique_entrega_o_teto_do_laco_e_nunca_dobra_para_tras(cena: _Cena) -> None:
    """Pedir 40 ou 120 entrega 30 (metade dos tiques), e com o tique atrasado o ritmo pedido
    se mantém até o teto do laço. A conta pela fase daria 20 com 40 pedidos."""
    pedido = cena.pedir(auto_clique={"inicio_cps": 40, "teto_cps": 40, "ate_o_teto_ms": 0})
    assert pedido.auto_clique is not None and pedido.auto_clique.teto_cps == 30
    assert _por_segundo(_bordas(cena, 4.0), 4) == [30, 30, 30, 30]
    cena.tique()
    cena.limpar()
    atrasado = _bordas(cena, 10.0, atraso=0.002)
    assert len(atrasado) / 10.0 >= 27.5, f"com o tique atrasado saíram {len(atrasado) / 10.0}/s"
    cena.tique()
    cena.limpar()
    cena.pedir(auto_clique={"inicio_cps": 20, "teto_cps": 20, "ate_o_teto_ms": 0})
    vinte = _bordas(cena, 10.0, atraso=0.002)
    assert abs(len(vinte) / 10.0 - 20) <= 0.3, f"20 pedidos viraram {len(vinte) / 10.0}/s"
    for cps in (40, 60, 120):
        batida = acessivel.Clique()
        estados = [batida.tique(float(cps), n / HZ) for n in range(10 * HZ)]
        subidas = sum(1 for antes, agora in zip([False, *estados], estados, strict=False)
                      if agora and not antes)
        assert abs(subidas / 10.0 - 30) <= 0.2, f"{cps} pedidos saturaram em {subidas / 10.0}/s"


def test_o_gatilho_tem_dois_limiares_e_o_clique_dura_meio_periodo(cena: _Cena) -> None:
    cena.pedir(auto_clique={"inicio_cps": 4, "teto_cps": 4, "ate_o_teto_ms": 0})
    assert _bordas(cena, 0.5, curso=29) == [], "o gatilho abaixo do limiar clicou"
    assert len(_bordas(cena, 1.0, curso=255)) in (4, 5)
    assert len(_bordas(cena, 1.0, curso=20)) in (3, 4, 5), "entre os dois limiares o clique parou"
    assert _bordas(cena, 1.0, curso=14) == [], "abaixo da metade o gatilho não soltou"
    cena.limpar()
    cena.tique(r2_raw=255)
    segurado = 0
    while cena.mouse()[-1] == ("BTN_LEFT", 1):
        cena.tique(renova=True, r2_raw=255)
        segurado += 1
    assert segurado == 4, f"a 4 por segundo o clique fica 60 ms apertado, ficou {segurado} tiques"


def test_o_gatilho_de_cada_controle_clica_e_o_gesto_do_ps_nao(cena: _Cena) -> None:
    cena.pedir(auto_clique={"inicio_cps": 10, "teto_cps": 10, "ate_o_teto_ms": 0})
    cena.outros[DOIS] = (frozenset(), 0, 255)
    for _ in range(HZ):
        cena.tique(renova=True)
    assert 9 <= cena.mouse().count(("BTN_LEFT", 1)) <= 11, "o gatilho do segundo não clicou"
    cena.outros.clear()
    cena.tique()
    cena.limpar()
    motor = cena.servico._motor_acessivel
    for _ in range(HZ):
        cena.agora += 1 / HZ
        motor.tick(cena.servico, _estado(r2_raw=255), frozenset(), (0, 0))
    assert cena.mouse() == [], "o gatilho no gesto do PS virou clique"


def _os_pads(relogio: Any) -> list[Any]:
    return [_pads._PadDoXbox(), _pads._PadDoXbox(), _pads._pad_do_uhid(relogio, "uhid", 3),
            _pads._pad_do_uhid(relogio, "gadget", 4)]


def _em_repouso(pad: Any) -> bool:
    return _pads._eixos(pad) == _pads._CENTRO and not _pads._botoes(pad)


JANELA = bytes(range(1, 26))


def test_o_controle_fica_calado_para_o_jogo_de_p1_a_p4(cena: _Cena) -> None:
    """D-0312-O-MODO-ACESSIVEL-CALA-O-CONTROLE-PARA-O-JOGO: o pad de cada jogador repousa,
    o giro, os dedos, o clique do touchpad e o botão do microfone não chegam ao report, a
    peça que emudece e volta não desfaz o repouso, e o DSU fica sem slot."""
    relogio = _pads._Relogio()
    pads = _os_pads(relogio)
    vibrou: list[int] = []
    entradas = [{"uniq": UM, "connected": True, "is_primary": True, "transport": "usb"}]
    do_dsu = types.SimpleNamespace(
        _gamepad_device=object(), config=types.SimpleNamespace(coop_enabled=False),
        _coop_manager=None)
    try:
        for n, pad in enumerate(pads):
            pad.pump_ff = lambda n=n: vibrou.append(n)
            _pads._segura(pad)
            assert gamepad.o_pad_da_peca_muda_repousa(pad, None) is False
            assert not _em_repouso(pad)
        assert dsu.montar_a_tabela(do_dsu, entradas)
        cena.pedir(botoes={"cross": "BTN_LEFT"})
        assert dsu.montar_a_tabela(do_dsu, entradas) == {}
        for n, pad in enumerate(pads):
            assert gamepad.o_pad_da_peca_muda_repousa(pad, None) is True, n
            assert _em_repouso(pad), f"o pad do jogador {n + 1} não repousou"
            _pads._segura(pad)
            if isinstance(pad, uhid.UhidDualSense):
                assert _em_repouso(pad), "o aperto chegou ao pad em repouso"
                pad.forward_motion(JANELA)
                pad.forward_touchpad_click(True)
                pad.forward_mic_button(True)
                assert pad._motion_window == uhid.janela_em_repouso(JANELA)
                assert pad._motion_window[:6] == bytes(6), "o giro chegou ao report"
                assert not pad._touchpad_click and not pad._mic_button
                pad.soltar_por_mudo()
                pad.voltar_do_mudo()
                assert pad.peca_muda is False and _em_repouso(pad)
                pad.forward_analog(lx=1, ly=2, rx=3, ry=4, l2=5, r2=6)
                assert _em_repouso(pad), "a peça que voltou desfez o repouso do modo"
            assert gamepad.o_pad_da_peca_muda_repousa(pad, None) is True
            assert _em_repouso(pad)
        assert sorted(set(vibrou)) == [0, 1, 2, 3], "a vibração do jogo deixou de ser bombeada"
        cena.agora += 2.5
        for n, pad in enumerate(pads):
            assert gamepad.o_pad_da_peca_muda_repousa(pad, None) is False, n
            _pads._segura(pad)
            assert _pads._eixos(pad) == _pads._SEGURADO, "o aperto de agora não voltou ao jogo"
            if isinstance(pad, uhid.UhidDualSense):
                pad.forward_motion(JANELA)
                pad.forward_touchpad_click(True)
                assert pad._motion_window == JANELA and pad._touchpad_click
        assert dsu.montar_a_tabela(do_dsu, entradas)
    finally:
        for pad in pads:
            _pads._fechar(pad)


def _segurando(cena: _Cena) -> None:
    """Um botão do mapa e o auto-clique segurados, com o par do motor de pé."""
    cena.pedir(botoes={"cross": "KEY_SPACE", "circle": "BTN_RIGHT"},
               auto_clique={"inicio_cps": 1, "teto_cps": 1, "ate_o_teto_ms": 0})
    cena.tique(frozenset({"cross", "circle"}), r2_raw=255)
    assert cena.apertados() == {"KEY_SPACE", "BTN_RIGHT", "BTN_LEFT"} and cena.uinput.de_pe == 2


def _soltou(cena: _Cena, causa: str, **tique: Any) -> None:
    """No tique seguinte todo código apertado recebe o 0, o par fecha e o pad volta ao jogo."""
    pad = _pads._PadDoXbox()
    cena.tique(frozenset({"cross", "circle"}), r2_raw=255, **tique)
    assert cena.apertados() == set(), f"{causa}: ficou apertado {cena.apertados()}"
    assert cena.uinput.de_pe == 0 and cena.servico._motor_acessivel is None, causa
    assert gamepad.o_pad_da_peca_muda_repousa(pad, None) is False, causa
    cena.limpar()
    cena.tique(frozenset({"cross", "circle"}), r2_raw=255, **tique)
    assert cena.tudo() == [], f"{causa}: o motor seguiu emitindo"


def test_o_prazo_a_pausa_o_modo_nativo_e_o_desligar_soltam_tudo(cena: _Cena) -> None:
    """O prazo vencido, a pausa, o Modo Nativo e o desligar soltam tudo.

    D-0312-O-MOTOR-DO-MODO-ACESSIVEL-MORA-NO-SERVICO-E-SE-PEDE-POR-INTENCAO.
    """
    _segurando(cena)
    cena.agora += 2.0
    _soltou(cena, "o prazo vencido")
    assert acessivel.ACESSIVEL.motivo() == acessivel.SOLTOU_PELO_PRAZO
    _segurando(cena)
    _soltou(cena, "a pausa do laço", pronto=False)
    assert acessivel.ACESSIVEL.motivo() == acessivel.SOLTOU_PELO_LACO
    cena.tique(frozenset({"cross"}))
    assert cena.apertados() == {"KEY_SPACE"}, "o laço voltou e o pedido no prazo não voltou"
    _segurando(cena)
    cena.nativo = True
    _soltou(cena, "o Modo Nativo")
    assert acessivel.ACESSIVEL.dono() is None
    assert acessivel.ACESSIVEL.motivo() == acessivel.SOLTOU_PELO_MODO
    cena.nativo = False
    _segurando(cena)
    acessivel.ACESSIVEL.soltar("ext-b")
    assert acessivel.ACESSIVEL.dono() == "ext-a", "quem não é dono soltou o pedido"
    acessivel.ACESSIVEL.soltar("ext-a", acessivel.SOLTOU_PELO_PEDIDO)
    _soltou(cena, "mao: desligada")
    _segurando(cena)
    cena.agora += 1 / HZ
    sub.despachar_no_jogo(cena.servico, None, frozenset(), no_jogo=False)
    assert cena.apertados() == set(), "a queda da leitura deixou tecla apertada"


def _tres_segundos_segurando(cena: _Cena) -> int:
    """3 s com o botão do mapa, o gatilho do auto-clique e o analógico no fundo, e o pedido
    renovado pela porta (``cena.pedir`` abre o par) a cada 20 tiques; devolve quantos aparelhos
    ficaram de pé logo depois de cada renovação, o maior."""
    cena.limpar()
    de_pe = 0
    for i in range(3 * HZ):
        if i % 20 == 0:
            cena.pedir(botoes={"cross": "KEY_SPACE", "circle": "BTN_RIGHT"},
                       auto_clique={"inicio_cps": 1, "teto_cps": 1, "ate_o_teto_ms": 0})
            de_pe = max(de_pe, cena.uinput.de_pe)
        cena.tique(frozenset({"cross", "circle"}), r2_raw=255, raw_rx=255)
    return de_pe


def _supressao_de_verdade(servico: Any, monkeypatch: pytest.MonkeyPatch, *, perfil: bool) -> None:
    """O ``set_emulation_suppressed`` e o ``apply_profile_suppression`` do serviço, de verdade;
    com ``perfil``, o modo jogo do perfil já ligado (o jogo em foco)."""
    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.desktop_notifications.notify_emulation_suppressed",
        lambda _v: None)
    for nome in ("set_emulation_suppressed", "apply_profile_suppression"):
        setattr(servico, nome, types.MethodType(getattr(Daemon, nome), servico))
    servico._flush_emulation_devices = lambda: None
    servico._perfil_e_catch_all = lambda _p: False
    servico._suppress_manual_ts = float("-inf")
    servico._native_mode = servico._acessivel_suspenso = False
    servico._emulation_suppressed = servico._suppress_from_profile = perfil
    servico._supressao_do_perfil_pede = perfil
    servico._supressao_de_jogo_a_soltar = False


@pytest.mark.parametrize("perfil", [False, True], ids=["sem-modo-jogo", "modo-jogo-do-perfil"])
@pytest.mark.parametrize("modo", ["dualsense", "xbox", "navegacao"])
@pytest.mark.parametrize("saida", [hotkey.GESTO_DA_SAIDA, "ps_options"])
def test_a_saida_de_emergencia_cala_o_motor_e_o_gesto_de_novo_o_devolve(
    cena: _Cena, monkeypatch: pytest.MonkeyPatch, saida: str, modo: str, perfil: bool,
) -> None:
    """D-0312-A-SAIDA-DO-MODO-ACESSIVEL-E-O-PS-SEGURADO-POR-2-S: o PS segurado 2 s e o PS + Options,
    pelos atos do gesto e pela supressão de verdade, soltam tudo do motor e fecham o par, também
    com o modo jogo do perfil ligado; o pedido renovado e o perfil que adota a supressão não o
    devolvem, e o mesmo gesto devolve o cursor e o auto-clique. Medido antes de curar
    (05/12/2026): 186 eventos e 3 cliques em 3 s com a suspensão, e de novo com o modo jogo do
    perfil depois da primeira cura."""
    monkeypatch.setattr(sub, "modo_do_servico", lambda _d: modo)
    servico = cena.servico
    _supressao_de_verdade(servico, monkeypatch, perfil=perfil)
    atos = hotkey._AtosDoGesto(servico)
    gesto = atos.saida if saida == hotkey.GESTO_DA_SAIDA else atos.callback(saida)
    _segurando(cena)
    gesto()
    assert servico._emulation_suppressed, f"{saida} não suspendeu"
    _soltou(cena, f"{saida} no modo {modo}")
    renovado = _tres_segundos_segurando(cena)
    servico._suppress_manual_ts -= 60.0
    servico.apply_profile_suppression(True, profile=None)
    adotado = _tres_segundos_segurando(cena)
    assert cena.tudo() == [] and renovado == adotado == 0 and cena.uinput.de_pe == 0, (
        f"{saida} no modo {modo}: o motor seguiu com a suspensão ({len(cena.tudo())} eventos, "
        f"{renovado} aparelhos abertos pela renovação, {adotado} pelo perfil que adotou)")
    gesto()
    _tres_segundos_segurando(cena)
    assert cena.uinput.de_pe == 2 and _cliques(cena) >= 2 and _rolou(cena)[1], (
        f"{saida} no modo {modo}: o gesto de novo não devolveu o motor ({cena.mouse()[:6]})")


def _trocar_o_modo(servico: Any, troca: str) -> None:
    """A troca de modo que solta a supressão do mouse e do teclado, pelo caminho de verdade."""
    from hefesto_dualsense4unix.core import acoes_do_gesto as ag
    from hefesto_dualsense4unix.daemon.subsystems import keyboard

    if troca == "ps-r3":
        assert hotkey._aplicar_ponte(servico, hotkey.PONTE_MOUSE_TECLADO)
    elif troca == "o-jogo-fecha":
        servico.aplicar_o_arranjo_do_desktop(origin="profile")
    elif troca == "sair-pelo-gesto":
        hotkey._AtosDoGesto(servico).fazer(
            "ps_options", ag.EscolhaDoGesto(ag.SAIR_DO_MODO_JOGO), None)
    else:
        keyboard._fazer_o_comando(servico, acoes.TOKEN_SAIR_DO_JOGO)


@pytest.mark.parametrize(
    "troca", ["o-jogo-fecha", "ps-r3", "sair-pelo-gesto", "sair-pelo-teclado"])
def test_a_troca_de_modo_nao_devolve_o_motor_que_o_gesto_calou(
    cena: _Cena, monkeypatch: pytest.MonkeyPatch, troca: str,
) -> None:
    """D-0312-A-SAIDA-DO-MODO-ACESSIVEL-E-O-PS-SEGURADO-POR-2-S: o fechar do jogo, o PS + R3 e o
    «Sair do modo jogo» (gesto e teclado na tela) soltam a supressão do mouse e do teclado, mas o
    motor calado pelo gesto de emergência só volta por um ato explícito sobre ele."""
    servico = cena.servico
    _supressao_de_verdade(servico, monkeypatch, perfil=True)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.daemon.lifecycle._velocidades_ou_as_da_sessao", lambda *_a: (6, 1))
    servico.aplicar_o_arranjo_do_desktop = types.MethodType(
        Daemon.aplicar_o_arranjo_do_desktop, servico)
    servico._perfil_do_arranjo = lambda: None
    servico._guardar_o_arranjo = lambda arranjo: arranjo or "navegacao"
    servico._tabelas_do_arranjo = lambda *_a: None
    servico.set_mouse_emulation = lambda *_a, **_k: True
    servico.set_gamepad_emulation = lambda *_a, **_k: True
    servico.gravar_o_modo_escolhido = lambda *_a, **_k: None
    servico._ligar_o_teclado_do_perfil = lambda *_a, **_k: None
    gesto = hotkey._AtosDoGesto(servico).saida
    _segurando(cena)
    gesto()
    _soltou(cena, "a saída com o jogo aberto")
    _trocar_o_modo(servico, troca)
    assert not servico._emulation_suppressed, f"{troca}: o mouse e o teclado seguiram suspensos"
    renovado = _tres_segundos_segurando(cena)
    assert cena.tudo() == [] and renovado == 0 and cena.uinput.de_pe == 0, (
        f"{troca} devolveu o motor ({len(cena.tudo())} eventos)")
    gesto()
    _tres_segundos_segurando(cena)
    assert cena.uinput.de_pe == 2 and _cliques(cena) >= 2, "o gesto de novo não devolveu o motor"


@pytest.mark.parametrize("perfil", [False, True], ids=["sem-modo-jogo", "modo-jogo-do-perfil"])
def test_o_controle_da_tela_suspende_e_devolve_o_motor(
    cena: _Cena, monkeypatch: pytest.MonkeyPatch, perfil: bool,
) -> None:
    """A interface é soberana: o ``emulation.suppress`` da tela é ato explícito sobre o motor, que
    cala com ``suppressed: true`` e volta com ``false``
    (D-0312-A-SAIDA-DO-MODO-ACESSIVEL-E-O-PS-SEGURADO-POR-2-S)."""
    from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin

    servico = cena.servico
    _supressao_de_verdade(servico, monkeypatch, perfil=perfil)
    tela = types.SimpleNamespace(daemon=servico)

    def pedir(suprimir: bool) -> dict[str, Any]:
        return asyncio.run(
            IpcHandlersMixin._handle_emulation_suppress(tela, {"suppressed": suprimir}))  # type: ignore[arg-type]

    _segurando(cena)
    assert pedir(True)["emulation_suppressed"] is True
    _soltou(cena, "o suspender da tela")
    renovado = _tres_segundos_segurando(cena)
    assert cena.tudo() == [] and renovado == 0, "a tela suspendeu e o motor seguiu"
    assert pedir(False)["emulation_suppressed"] is False
    _tres_segundos_segurando(cena)
    assert cena.uinput.de_pe == 2 and _cliques(cena) >= 2, "a tela devolveu e o motor não voltou"


def test_a_conexao_que_cai_o_parar_tudo_e_o_desligar_soltam_pela_porta(
    curto: Path, cena: _Cena,
) -> None:
    pedido = _ligar(botoes={"cross": "KEY_SPACE", "circle": "BTN_RIGHT"},
                    auto_clique={"inicio_cps": 1, "teto_cps": 1, "ate_o_teto_ms": 0})

    async def segurar(pedir: Pedir) -> None:
        assert (await pedir("acessivel.ligar", pedido))["result"]["status"] == "ok"
        cena.tique(frozenset({"cross", "circle"}), r2_raw=255)
        assert cena.apertados() == {"KEY_SPACE", "BTN_RIGHT", "BTN_LEFT"}

    async def roteiro(porta: Porta, pedir: Pedir, cliente: Any) -> None:
        await segurar(pedir)
        assert (await pedir("acessivel.ligar", {MAO: "desligada"}))["result"]["atende"] is True
        _soltou(cena, "mao: desligada pela porta")
        await segurar(pedir)
        assert porta.parar_tudo("ext-a") is True
        _soltou(cena, "o «Parar tudo»")
        await segurar(pedir)
        cliente.fechar()
        for _ in range(200):
            if acessivel.ACESSIVEL.dono() is None:
                break
            await asyncio.sleep(0.005)
        _soltou(cena, "a conexão que cai")

    _pela_porta(curto, cena, roteiro)


def test_o_pedido_novo_solta_o_que_o_mapa_anterior_segurava(cena: _Cena) -> None:
    cena.pedir(botoes={"cross": "KEY_SPACE"}, auto_clique=AUTO)
    cena.tique(frozenset({"cross"}), r2_raw=255)
    assert cena.apertados() == {"KEY_SPACE", "BTN_LEFT"}
    cena.pedir(botoes={"cross": "KEY_SPACE"}, auto_clique={**AUTO, "teto_cps": 25},
               cursor={"velocidade": 12})
    assert cena.apertados() == {"KEY_SPACE", "BTN_LEFT"}, "trocar o ritmo soltou o que valia"
    assert cena.servico._motor_acessivel._mouse.mouse_speed == 12
    cena.pedir(mao="esquerda", botoes={"cross": "KEY_SPACE"}, auto_clique=AUTO)
    assert cena.apertados() == set(), "a troca de mão deixou tecla do mapa anterior apertada"
    assert cena.uinput.de_pe == 2, "o pedido novo recriou o par do motor"
    cena.limpar()
    cena.tique(frozenset({"cross"}), r2_raw=255)
    assert cena.tudo() == [], "o mapa da mão direita seguiu valendo na esquerda"
    cena.tique(frozenset({"dpad_down"}), l2_raw=255)
    assert cena.apertados() == {"KEY_SPACE", "BTN_LEFT"}
    cena.pedir(auto_clique=AUTO)
    for _ in range(4 * HZ):
        cena.tique(renova=True, l2_raw=255, r2_raw=255)
    cena.pedir(mao="esquerda", auto_clique=AUTO)
    cena.limpar()
    for _ in range(HZ):
        cena.tique(renova=True, l2_raw=255, r2_raw=255)
    assert 4 <= cena.mouse().count(("BTN_LEFT", 1)) <= 9, "a troca de mão não recomeçou a rampa"


def test_o_controle_que_sai_e_volta_noutra_porta_nasce_calado_e_clica(cena: _Cena) -> None:
    """O controle que sai e volta noutra porta nasce calado para o jogo e clica pelo motor.

    D-0312-O-MODO-ACESSIVEL-CALA-O-CONTROLE-PARA-O-JOGO.
    """
    relogio = _pads._Relogio()
    cena.pedir(botoes={"cross": "BTN_LEFT"}, auto_clique=AUTO)
    cena.outros[DOIS] = (frozenset({"cross"}), 0, 255)
    cena.tique()
    assert cena.apertados() == {"BTN_LEFT"}
    cena.outros.clear()
    cena.tique()
    assert cena.apertados() == set(), "o controle saiu e o clique ficou preso"
    assert set(cena.servico._motor_acessivel._de_cada) == {UM}
    novo = _pads._pad_do_uhid(relogio, "uhid", 2)
    try:
        assert gamepad.o_pad_da_peca_muda_repousa(novo, None) is True
        _pads._segura(novo)
        assert _em_repouso(novo), "o pad que nasceu com o modo ligado não nasceu em repouso"
    finally:
        _pads._fechar(novo)
    cena.outros[TRES] = (frozenset({"cross"}), 0, 0)
    cena.tique()
    assert cena.apertados() == {"BTN_LEFT"}, "o controle que voltou noutra porta não clicou"


def test_a_tabela_do_perfil_e_o_teclado_do_jogo_calam_com_o_modo_valendo(cena: _Cena) -> None:
    """Com o controle virtual despachando, o motor age no lugar da tabela do perfil, também com o
    modo jogo do perfil ligado
    (D-0312-O-MOTOR-DO-MODO-ACESSIVEL-MORA-NO-SERVICO-E-SE-PEDE-POR-INTENCAO)."""
    chamadas: list[str] = []
    cena.servico._tabela_no_jogo = types.SimpleNamespace(
        tick=lambda *_a: chamadas.append("tick"), soltar=lambda: chamadas.append("soltar"),
        so_a_saida=lambda *_a: chamadas.append("saida"))
    cena.tique(frozenset({"cross"}), no_jogo=True)
    assert chamadas == ["tick"]
    cena.pedir(botoes={"cross": "BTN_LEFT"})
    cena.servico._emulation_suppressed = True
    cena.servico._suppress_from_profile = True
    cena.tique(frozenset({"cross"}), no_jogo=True)
    assert chamadas == ["tick", "soltar"], "a tabela do perfil seguiu agindo com o modo valendo"
    assert cena.mouse() == [("BTN_LEFT", 1)]
    cena.servico._emulation_suppressed = False
    cena.agora += 2.5
    cena.tique(frozenset({"cross"}), no_jogo=True)
    assert chamadas == ["tick", "soltar", "tick"], "o modo acabou e a tabela do perfil não voltou"


@pytest.mark.asyncio
async def test_o_laco_de_verdade_cala_o_computador_e_solta_na_pausa_e_na_parada(
    cena: _Cena, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O laço de produção: sem pedido, o mouse e o teclado do computador agem; com o pedido
    valendo, só o motor age, e o Big Picture que navega com a Steam na frente solta o que tomava e
    deixa o botão ao motor, como no modo de controle virtual; a pausa solta e fecha o par, a volta
    o reabre e a parada o fecha."""
    monkeypatch.setattr("hefesto_dualsense4unix.daemon.lifecycle.INPUT_GRACE_SEC", 0.0)
    monkeypatch.setattr(acessivel.ACESSIVEL, "relogio", time.monotonic)
    monkeypatch.setattr(sub, "_agora", time.monotonic)

    class _Snap:
        buttons_pressed = ["cross"]  # noqa: RUF012

    controle = FakeController(transport="usb", states=[_estado(r2_raw=255) for _ in range(40)])
    controle._evdev = MagicMock()
    controle._evdev.is_available.return_value = True
    controle._evdev.snapshot.return_value = _Snap()
    daemon = Daemon(controller=controle, config=DaemonConfig(
        poll_hz=200, ipc_enabled=False, udp_enabled=False, autoswitch_enabled=False,
        mouse_emulation_enabled=False, keyboard_emulation_enabled=False))
    feito: list[str] = []
    daemon._mouse_device, daemon._keyboard_device = MagicMock(), MagicMock()
    daemon._dispatch_mouse_emulation = lambda *_a: feito.append("mouse")  # type: ignore[method-assign]
    daemon._dispatch_keyboard_emulation = lambda *_a: feito.append("teclado")  # type: ignore[method-assign]
    daemon._prime_keyboard_emulation = lambda *_a: feito.append("calado")  # type: ignore[method-assign]
    do_big_picture: list[frozenset[str]] = []
    daemon._big_picture = BigPicture(ligado=True, teclado=lambda: types.SimpleNamespace(
        start=lambda: True, stop=lambda: None, dispatch=do_big_picture.append))
    daemon._big_picture.agindo = lambda _d: True  # type: ignore[method-assign]
    dele = sub.ServicoAcessivel(daemon)
    pedido = acessivel.ler(
        {MAO: "direita", "ate_ms": 2000, "botoes": {"cross": "KEY_SPACE"}, "auto_clique": AUTO},
        cps_maximo=dele.cps_maximo())
    assert pedido is not None and dele.cps_maximo() == 100

    async def ate(condicao: Callable[[], bool], frase: str, espera: float = 5.0) -> None:
        prazo = time.monotonic() + espera
        while not condicao() and time.monotonic() < prazo:
            await asyncio.sleep(0.005)
        assert condicao(), frase

    laco = asyncio.create_task(daemon.run())
    try:
        await ate(lambda: feito.count("mouse") >= 3 and "teclado" in feito,
                  "sem pedido, o mouse e o teclado do computador não agiram")
        assert frozenset({"cross"}) in do_big_picture, "o Big Picture de mentira não navegou"
        assert dele.abrir(pedido)
        acessivel.ACESSIVEL.pedir("ext-a", pedido)
        await ate(lambda: ("BTN_LEFT", 1) in cena.mouse() and ("KEY_SPACE", 1) in cena.teclado(),
                  "o laço não moveu o motor")
        feito.clear()
        await ate(lambda: feito.count("calado") >= 5, "o teclado do computador não foi calado")
        assert set(feito) == {"calado"}, f"com o modo valendo o computador agiu: {set(feito)}"
        assert do_big_picture[-1] == frozenset(), "o Big Picture seguiu com o Enter do motor"
        acessivel.ACESSIVEL.pedir("ext-a", pedido)
        daemon._paused = True
        await ate(lambda: cena.uinput.de_pe == 0 and cena.apertados() == set(),
                  "a pausa não soltou o motor antes de o prazo vencer", espera=1.0)
        acessivel.ACESSIVEL.pedir("ext-a", pedido)
        daemon._paused = False
        await ate(lambda: cena.uinput.de_pe == 2, "o laço voltou e o pedido no prazo não voltou")
    finally:
        daemon.stop()
        await laco
    assert acessivel.ACESSIVEL.vale() is None, "a parada do serviço não soltou o pedido"
    assert cena.uinput.de_pe == 0 and daemon._motor_acessivel is None, "a parada deixou o par"


LADOS = pytest.mark.parametrize("lado", ["direita", "esquerda"])
ACORDE = {"segurando": True}
DIRETO = {"inicio_cps": 10, "teto_cps": 10, "ate_o_teto_ms": 0}


def _f(lado: str, botao: str) -> str:
    return botao if lado == "direita" else acessivel.refletir(botao)


def _apertar(cena: _Cena, lado: str, botoes: set[str], curso: int = 0, **estado: int) -> None:
    """Um tique com os botões (nomes da mão direita) e o curso do gatilho da mão."""
    fisicos = frozenset(_f(lado, b) for b in botoes)
    cena.tique(fisicos, renova=True, **{("r2_raw" if lado == "direita" else "l2_raw"): curso},
               **estado)


def _cliques(cena: _Cena) -> int:
    return cena.mouse().count(("BTN_LEFT", 1))


def _rolou(cena: _Cena) -> tuple[bool, bool]:
    nomes = {n for n, _v in cena.mouse()}
    return bool(nomes & {"REL_WHEEL", "REL_HWHEEL"}), bool(nomes & {"REL_X", "REL_Y"})


@LADOS
def test_o_acorde_e_o_toque_trocam_o_cursor_pela_rolagem(cena: _Cena, lado: str) -> None:
    """Réguas 1, 9 e 17 e o FEATURES 9, nos quatro casos: sem gesto, cursor; com o acorde, rola;
    depois do toque em ``__ALTERNAR_ROLAGEM__``, rola, e o acorde devolve o cursor enquanto dura;
    segurar o toque não repete; a esquerda é o espelho.

    D-0312-A-ROLAGEM-DO-MODO-ACESSIVEL-E-A-DA-NAVEGACAO.
    """
    eixo = {"raw_rx": 255, "raw_ry": 255} if lado == "direita" else {"raw_lx": 255, "raw_ly": 255}
    cena.pedir(**{MAO: lado}, rolagem=ACORDE, botoes={"r3": "__ALTERNAR_ROLAGEM__"},
               auto_clique=AUTO)
    for _ in range(10):
        _apertar(cena, lado, set(), **eixo)
    assert _rolou(cena) == (False, True), cena.mouse()
    cena.limpar()
    _apertar(cena, lado, {"r1"})
    _apertar(cena, lado, {"r1"}, 255)
    for _ in range(20):
        _apertar(cena, lado, {"r1"}, 255, **eixo)
    assert _rolou(cena) == (True, False) and _cliques(cena) == 0, cena.mouse()
    for _ in range(3):
        _apertar(cena, lado, set())
    cena.limpar()
    for _ in range(10):
        _apertar(cena, lado, set(), **eixo)
    assert _rolou(cena) == (False, True), "desfeito o acorde, o analógico não voltou ao cursor"
    for _ in range(10):
        _apertar(cena, lado, {"r3"})
    cena.limpar()
    for _ in range(10):
        _apertar(cena, lado, set(), 255, **eixo)
    assert _rolou(cena) == (True, False), "o toque não trocou para a rolagem"
    assert _cliques(cena) >= 1, "com a rolagem alternada o gatilho parou de clicar"
    for _ in range(3):
        _apertar(cena, lado, set())
    _apertar(cena, lado, {"r1"})
    _apertar(cena, lado, {"r1"}, 255)
    cena.limpar()
    for _ in range(20):
        _apertar(cena, lado, {"r1"}, 255, **eixo)
    assert _rolou(cena) == (False, True), "com a rolagem alternada o acorde não devolveu o cursor"
    for _ in range(3):
        _apertar(cena, lado, set())
    cena.limpar()
    for _ in range(10):
        _apertar(cena, lado, set(), **eixo)
    assert _rolou(cena) == (True, False), "desfeito o acorde, a rolagem alternada não voltou"
    _apertar(cena, lado, {"r3"})
    _apertar(cena, lado, set())
    cena.limpar()
    for _ in range(10):
        _apertar(cena, lado, set(), **eixo)
    assert _rolou(cena) == (False, True), "o segundo toque não devolveu o cursor"


@LADOS
@pytest.mark.parametrize("ordem", ["r1_primeiro", "gatilho_primeiro"])
def test_o_acorde_nao_deixa_escapar_clique_nem_a_acao_do_r1(
    cena: _Cena, lado: str, ordem: str,
) -> None:
    """Réguas 2, 3 e 4: nas duas ordens de chegada e de saída, nada da ação do auto-clique nem
    da do R1 sai enquanto a peça do acorde não soltar; solta e apertada de novo, a peça age.

    D-0312-O-ACORDE-ESPERA-UMA-JANELA-CURTA-E-CONSOME-AS-PECAS.
    """
    cena.pedir(**{MAO: lado}, rolagem=ACORDE, botoes={"r1": "KEY_H"}, auto_clique=DIRETO)
    primeiro = ({"r1"}, 0) if ordem == "r1_primeiro" else (set(), 255)
    for _ in range(3):
        _apertar(cena, lado, *primeiro)
    for _ in range(20):
        _apertar(cena, lado, {"r1"}, 255)
    for _ in range(30):
        _apertar(cena, lado, set(), 255)
    for _ in range(3):
        _apertar(cena, lado, {"r1"}, 255)
    for _ in range(30):
        _apertar(cena, lado, {"r1"}, 0)
    assert cena.tudo() == [], f"{ordem}: o acorde deixou escapar {cena.tudo()}"
    _apertar(cena, lado, set())
    for _ in range(10):
        _apertar(cena, lado, set(), 255)
    assert _cliques(cena) >= 1, "o gatilho solto e apertado de novo não clicou"


@LADOS
def test_o_toque_curto_nao_se_perde_e_a_janela_vencida_vale(cena: _Cena, lado: str) -> None:
    """Réguas 5 e 6: o gatilho por dois tiques dá um clique só, o R1 idem dá a tecla uma vez;
    segurado sem o R1, o auto-clique começa no tique em que a janela vence, e o R1 que chega
    depois faz a própria ação sem formar acorde.

    D-0312-O-ACORDE-ESPERA-UMA-JANELA-CURTA-E-CONSOME-AS-PECAS.
    """
    cena.pedir(**{MAO: lado}, rolagem=ACORDE, botoes={"r1": "KEY_H"}, auto_clique=DIRETO)
    _apertar(cena, lado, set(), 255)
    _apertar(cena, lado, set(), 255)
    for _ in range(20):
        _apertar(cena, lado, set())
    assert _cliques(cena) == 1, cena.mouse()
    _apertar(cena, lado, {"r1"})
    _apertar(cena, lado, {"r1"})
    for _ in range(20):
        _apertar(cena, lado, set())
    assert cena.teclado() == [("KEY_H", 1), ("KEY_H", 0)], cena.teclado()
    cena.limpar()
    primeiro = None
    for n in range(10):
        _apertar(cena, lado, set(), 255)
        if primeiro is None and _cliques(cena):
            primeiro = n
    janela = acessivel.troca.JANELA_DO_ACORDE_S
    assert primeiro == math.ceil(janela * HZ - 1e-9), f"o primeiro clique saiu no tique {primeiro}"
    for _ in range(10):
        _apertar(cena, lado, {"r1"}, 255)
    assert ("KEY_H", 1) in cena.teclado(), "o R1 depois da janela não fez a ação dele"
    assert _rolou(cena)[0] is False


def test_sem_o_acorde_o_primeiro_clique_sai_na_borda(cena: _Cena) -> None:
    """Régua 7: sem ``rolagem.segurando``, a espera é zero, como na fatia 1."""
    cena.pedir(auto_clique=DIRETO)
    _apertar(cena, "direita", set(), 255)
    assert _cliques(cena) == 1


def test_a_troca_nao_solta_o_clique_seguro_nem_deixa_residuo(cena: _Cena) -> None:
    """Régua 8: com o ``cross`` em ``BTN_LEFT`` seguro, formar e desfazer o acorde não emite o
    ``BTN_LEFT 0``, e o primeiro passo do cursor depois é o de um começo limpo."""
    cena.pedir(rolagem=ACORDE, botoes={"cross": "BTN_LEFT"}, auto_clique=DIRETO)
    _apertar(cena, "direita", {"cross"}, raw_rx=150)
    limpo = [v for n, v in cena.mouse() if n == "REL_X"]
    mouse = cena.servico._motor_acessivel._mouse
    _apertar(cena, "direita", {"cross"}, raw_rx=150)
    assert mouse._stick_carry_x != 0.0, "a medida pede um resto no cursor antes da troca"
    for _ in range(10):
        _apertar(cena, "direita", {"cross", "r1"}, 255, raw_rx=150)
    assert mouse._stick_carry_x == 0.0, "a troca para a rolagem guardou o resto do cursor"
    assert ("BTN_LEFT", 0) not in cena.mouse(), "a troca soltou o clique seguro"
    antes = len(cena.mouse())
    _apertar(cena, "direita", {"cross"}, raw_rx=150)
    assert [v for n, v in cena.mouse()[antes:] if n == "REL_X"] == limpo, "a troca deixou resíduo"
    assert cena.apertados() == {"BTN_LEFT"}


def _contar(cena: _Cena, segundos: float, curso: Callable[[float], int]) -> int:
    comeco, antes = cena.agora, _cliques(cena)
    while cena.agora - comeco < segundos - 1e-9:
        _apertar(cena, "direita", set(), curso(cena.agora - comeco))
    feitos = _cliques(cena) - antes
    for _ in range(3):
        _apertar(cena, "direita", set())
    return feitos


def test_a_forca_manda_no_tique_e_respeita_o_teto(cena: _Cena) -> None:
    """Réguas 10, 11 e 12: pela força, o ritmo muda a cada tique com o curso, sem pedido novo;
    a rampa pela força e a pelo tempo dão o mesmo número, nunca o dobro; o teto do laço vale."""
    forca = {"inicio_cps": 4, "teto_cps": 20, "ate_o_teto_ms": 0, "acelera": "forca"}
    pedido = cena.pedir(auto_clique=forca)
    auto = pedido.auto_clique
    assert auto is not None
    ritmos = [auto.ritmo(0.0, c) for c in (40, 80, 120, 160, 200, 255)]
    assert ritmos == sorted(set(ritmos)), ritmos
    for curso in (40, 140, 255):
        esperado = auto.ritmo(0.0, curso) * 2
        assert abs(_contar(cena, 2.0, lambda _t, c=curso: c) - esperado) <= 1.5, curso
    cena.pedir(auto_clique={"inicio_cps": 6, "teto_cps": 12, "ate_o_teto_ms": 0,
                            "acelera": "forca"})
    pela_forca = _contar(cena, 2.0, lambda t: 31 + round(224 * t / 2.0))
    cena.pedir(auto_clique={"inicio_cps": 6, "teto_cps": 12, "ate_o_teto_ms": 2000})
    pelo_tempo = _contar(cena, 2.0, lambda _t: 255)
    assert abs(pela_forca - 18) <= 1 and abs(pelo_tempo - 18) <= 1, (pela_forca, pelo_tempo)
    cena.pedir(auto_clique={**forca, "teto_cps": 100})
    assert abs(_contar(cena, 2.0, lambda _t: 255) - 60) <= 2


def test_alternando_um_aperto_liga_e_o_outro_desliga(cena: _Cena) -> None:
    """Régua 13: um aperto liga, o dedo solto mantém, o segundo desliga e não clica até soltar.

    D-0312-O-AUTO-CLIQUE-ALTERNADO-GUARDA-O-RITMO-DO-APERTO-QUE-LIGOU.
    """
    cena.pedir(auto_clique={**DIRETO, "ativar": "alternando"})
    _apertar(cena, "direita", set(), 255)
    for _ in range(HZ):
        _apertar(cena, "direita", set())
    assert 9 <= _cliques(cena) <= 11, "o dedo solto desligou o auto-clique alternado"
    cena.limpar()
    for _ in range(HZ):
        _apertar(cena, "direita", set(), 255)
    for _ in range(HZ):
        _apertar(cena, "direita", set())
    assert _cliques(cena) == 0, "o segundo aperto não desligou"


def test_o_estado_da_resposta_diz_o_travado_e_a_rolagem(curto: Path, cena: _Cena) -> None:
    """Régua 14: com um controle travado, a renovação traz ``travado``, ``ligado`` e o ``cps``;
    com a rolagem alternada, ``analogico: rolagem``."""
    pedido = _ligar(auto_clique={**DIRETO, "ativar": "alternando"},
                    botoes={"r3": "__ALTERNAR_ROLAGEM__"})

    async def roteiro(_porta: Porta, pedir: Pedir, _cliente: Any) -> None:
        assert (await pedir("acessivel.ligar", pedido))["result"]["status"] == "ok"
        cena.tique(frozenset({"r3"}), r2_raw=255)
        cena.tique()
        estado = (await pedir("acessivel.ligar", pedido))["result"]["estado"]
        assert estado["analogico"] == "rolagem", estado
        [controle] = estado["controles"]
        assert controle["travado"] is True and controle["ligado"] is True, controle
        assert controle["cps"] == 10 and controle["uniq"] != UM, controle

    _pela_porta(curto, cena, roteiro)


def _travar(cena: _Cena, uniq: str | None = None) -> None:
    """O auto-clique alternado preso (no ``uniq`` dos outros, ou no primeiro) e a rolagem."""
    cena.pedir(auto_clique={**DIRETO, "ativar": "alternando"},
               botoes={"r3": "__ALTERNAR_ROLAGEM__", "cross": "KEY_SPACE"})
    if uniq is None:
        cena.tique(frozenset({"r3"}), renova=True, r2_raw=255)
    else:
        cena.outros[uniq] = (frozenset({"r3"}), 0, 255)
        cena.tique(renova=True)
        cena.outros[uniq] = (frozenset(), 0, 0)
    for _ in range(5):
        cena.tique(renova=True)
    estado = acessivel.ACESSIVEL.estado()
    assert estado["analogico"] == "rolagem" and any(c["travado"] for c in estado["controles"])


def _causas(cena: _Cena) -> dict[str, Callable[[], None]]:
    """Um gesto por linha de ``CAUSAS_DA_SOLTURA``, depois do ``_travar(cena, DOIS)``."""
    def desligada() -> None:
        acessivel.ACESSIVEL.soltar("ext-a", acessivel.SOLTOU_PELO_PEDIDO)

    def prazo() -> None:
        cena.agora += 3.0

    def extensao() -> None:
        acessivel.ACESSIVEL.soltar("ext-a")

    def modo() -> None:
        cena.nativo = True

    def laco() -> None:
        acessivel.ACESSIVEL.atender(False)
        cena.tique(pronto=False)

    def controle() -> None:
        del cena.outros[DOIS]

    def estado_novo() -> None:
        cena.pedir(auto_clique={**DIRETO, "ativar": "alternando"}, botoes={"cross": "KEY_H"})

    def segundo_aperto() -> None:
        cena.outros[DOIS] = (frozenset(), 0, 255)
        cena.tique(renova=True)
        cena.outros[DOIS] = (frozenset(), 0, 0)

    return {
        acessivel.SOLTOU_PELO_PEDIDO: desligada, acessivel.SOLTOU_PELO_PRAZO: prazo,
        acessivel.SOLTOU_PELA_EXTENSAO: extensao, acessivel.SOLTOU_PELO_MODO: modo,
        acessivel.SOLTOU_PELO_LACO: laco, acessivel.SOLTOU_O_CONTROLE: controle,
        acessivel.SOLTOU_O_ESTADO_NOVO: estado_novo,
        acessivel.SOLTOU_O_SEGUNDO_APERTO: segundo_aperto}


def test_cada_causa_da_soltura_solta_tudo(cena: _Cena) -> None:
    """Régua 15: um caso por linha de ``CAUSAS_DA_SOLTURA``; depois da causa, a ação do
    auto-clique está solta no nó e ninguém fica travado."""
    casos = _causas(cena)
    assert set(casos) == set(acessivel.CAUSAS_DA_SOLTURA), "causa da soltura sem caso"
    for causa, provocar in casos.items():
        cena.nativo = False
        acessivel.ACESSIVEL.soltar()
        acessivel.ACESSIVEL.atender(True)
        cena.tique()
        _travar(cena, DOIS)
        provocar()
        for _ in range(3):
            cena.tique(pronto=causa != acessivel.SOLTOU_PELO_LACO)
        assert "BTN_LEFT" not in cena.apertados(), f"{causa}: o clique ficou preso"
        assert not any(c["travado"] for c in acessivel.ACESSIVEL.estado()["controles"]), causa
        cena.limpar()
        cena.outros.clear()
    cena.nativo = False


def test_o_estado_e_de_cada_controle(cena: _Cena) -> None:
    """Régua 16: um controle forma o acorde e o outro auto-clica travado; o primeiro rola sem
    clicar, o segundo segue clicando, e a saída de um não solta o outro."""
    cena.pedir(rolagem=ACORDE, auto_clique={**DIRETO, "ativar": "alternando"})
    cena.outros[DOIS] = (frozenset(), 0, 255)
    cena.tique(renova=True)
    cena.outros[DOIS] = (frozenset(), 0, 0)
    cena.limpar()
    for _ in range(HZ):
        cena.tique(frozenset({"r1"}), renova=True, r2_raw=255, raw_ry=255)
    assert _rolou(cena)[0] and 9 <= _cliques(cena) <= 11, "o acorde de um calou o outro"
    cena.limpar()
    cena.tique(renova=True)
    for _ in range(HZ):
        cena.tique(renova=True)
    assert 9 <= _cliques(cena) <= 11, "o primeiro soltou o acorde e o segundo parou"


@pytest.mark.parametrize("modo", ["dualsense", "xbox", "navegacao"])
def test_em_todo_modo_o_motor_da_os_mesmos_eventos(
    cena: _Cena, monkeypatch: pytest.MonkeyPatch, modo: str,
) -> None:
    """Régua 21: o acorde, a força e o alternando dão os mesmos eventos em todo modo em que o
    Hefesto fala (o Nintendo é o modo ``xbox`` com outra cara)."""
    monkeypatch.setattr(sub, "modo_do_servico", lambda _d: modo)
    cena.pedir(rolagem=ACORDE, auto_clique={**DIRETO, "acelera": "forca"})
    for _ in range(3):
        _apertar(cena, "direita", {"r1"})
    for _ in range(10):
        _apertar(cena, "direita", {"r1"}, 255, raw_ry=255)
    assert _rolou(cena)[0] and _cliques(cena) == 0, modo
    for _ in range(3):
        _apertar(cena, "direita", set())
    cena.limpar()
    assert abs(_contar(cena, 2.0, lambda _t: 255) - 20) <= 1, modo
    cena.pedir(auto_clique={**DIRETO, "ativar": "alternando"})
    cena.limpar()
    _apertar(cena, "direita", set(), 255)
    for _ in range(HZ):
        _apertar(cena, "direita", set())
    assert 9 <= _cliques(cena) <= 11, modo


@LADOS
def test_prender_o_clique_segura_num_toque_e_solta_no_outro(cena: _Cena, lado: str) -> None:
    """A ação ``__PRENDER_CLIQUE__``: um toque segura o botão esquerdo, o outro solta; segurar
    não repete, e a saída do controle solta o que ele prendia.

    D-0312-PRENDER-O-CLIQUE-E-O-AUTO-CLIQUE-VALEM-EM-QUALQUER-BOTAO.
    """
    cena.pedir(**{MAO: lado}, botoes={"square": "__PRENDER_CLIQUE__"})
    for _ in range(10):
        _apertar(cena, lado, {"square"})
    for _ in range(10):
        _apertar(cena, lado, set())
    assert cena.apertados() == {"BTN_LEFT"} and cena.mouse() == [("BTN_LEFT", 1)], cena.mouse()
    _apertar(cena, lado, {"square"})
    _apertar(cena, lado, set())
    assert cena.apertados() == set(), "o segundo toque não soltou o clique preso"
    cena.outros[DOIS] = (frozenset({_f(lado, "square")}), 0, 0)
    cena.tique(renova=True)
    cena.outros[DOIS] = (frozenset(), 0, 0)
    cena.tique(renova=True)
    assert cena.apertados() == {"BTN_LEFT"}, "o segundo controle não prendeu"
    del cena.outros[DOIS]
    cena.tique(renova=True)
    assert cena.apertados() == set(), "o controle saiu e o clique ficou preso"


@LADOS
def test_o_auto_clique_vale_em_qualquer_botao_e_ali_acelera_pelo_tempo(
    cena: _Cena, lado: str,
) -> None:
    """A ação ``__AUTO_CLIQUE__`` leva o auto-clique ao botão que a recebe; o gatilho da mão fica
    com o que o mapa disser, e num botão sem curso a força vale o tempo.

    D-0312-PRENDER-O-CLIQUE-E-O-AUTO-CLIQUE-VALEM-EM-QUALQUER-BOTAO.
    """
    pedido = cena.pedir(**{MAO: lado}, botoes={"cross": "__AUTO_CLIQUE__", "r2": "KEY_H"},
                        auto_clique={**AUTO, "acelera": "forca"})
    assert pedido.auto_clique is not None
    assert pedido.auto_clique.botao == _f(lado, "cross") and pedido.auto_clique.acelera == "tempo"
    for _ in range(HZ):
        _apertar(cena, lado, {"cross"})
    assert 5 <= _cliques(cena) <= 9, cena.mouse()
    _apertar(cena, lado, set(), 255)
    assert ("KEY_H", 1) in cena.teclado(), "o gatilho da mão não fez o que o mapa manda"


def _andou(cena: _Cena) -> int:
    return sum(v for n, v in cena.mouse() if n == "REL_X")


def _eixo(lado: str, valor: int) -> dict[str, int]:
    return {"rx": valor} if lado == "direita" else {"lx": valor}


@LADOS
def test_o_analogico_da_mao_de_cada_controle_move_o_cursor_do_motor(
    cena: _Cena, lado: str,
) -> None:
    """Régua 16: com quatro controles, o analógico da mão de cada um, sozinho, move o cursor;
    dois juntos somam; o que sai para de mover e os outros seguem; o que volta move de novo.

    MORDIDA: ler o analógico só do dono do posto.
    D-0312-TODO-CONTROLE-MOVE-O-MESMO-CURSOR-E-CLICA.
    """
    cena.pedir(**{MAO: lado})
    cena.outros = {u: (frozenset(), 0, 0) for u in (DOIS, TRES, QUATRO)}
    do_posto = {f"raw_{k}": v for k, v in _eixo(lado, 230).items()}
    sozinhos = []
    for quem in (UM, DOIS, TRES, QUATRO):
        cena.limpar()
        cena.eixos = {quem: _eixo(lado, 230)} if quem != UM else {}
        for _ in range(30):
            cena.tique(renova=True, **(do_posto if quem == UM else {}))
        sozinhos.append(_andou(cena))
    assert all(a > 0 for a in sozinhos), sozinhos
    cena.limpar()
    cena.eixos = {TRES: _eixo(lado, 230)}
    for _ in range(30):
        cena.tique(renova=True, **do_posto)
    assert abs(_andou(cena) - 2 * sozinhos[0]) <= 1, (_andou(cena), sozinhos)
    del cena.outros[TRES]
    cena.limpar()
    for _ in range(30):
        cena.tique(renova=True)
    assert _andou(cena) == 0, "quem saiu seguiu movendo"
    cena.outros[TRES] = (frozenset(), 0, 0)
    for _ in range(30):
        cena.tique(renova=True)
    assert _andou(cena) > 0, "quem voltou não moveu"


@LADOS
def test_um_controle_rola_pelo_acorde_enquanto_o_outro_move(cena: _Cena, lado: str) -> None:
    """Régua 17: o P1 com o acorde rola e o P2 move no mesmo tique; a troca do P1 não solta o
    clique que o P2 segura.

    MORDIDA: decidir a função do analógico no nó inteiro.
    """
    cena.pedir(**{MAO: lado}, rolagem=ACORDE, botoes={"cross": "BTN_LEFT"})
    cena.outros[DOIS] = (frozenset({_f(lado, "cross")}), 0, 0)
    cena.eixos[DOIS] = _eixo(lado, 255)
    vertical = {"raw_ry": 255} if lado == "direita" else {"raw_ly": 255}
    _apertar(cena, lado, {"r1"})
    _apertar(cena, lado, {"r1"}, 255)
    assert ("BTN_LEFT", 1) in cena.mouse(), "a Cruz do P2 não clicou"
    cena.limpar()
    for _ in range(10):
        _apertar(cena, lado, {"r1"}, 255, **vertical)
    rolou, moveu = _rolou(cena)
    assert rolou and moveu, cena.mouse()
    for _ in range(3):
        _apertar(cena, lado, set())
    assert ("BTN_LEFT", 0) not in cena.mouse(), "a troca do P1 soltou o clique do P2"


@pytest.mark.parametrize("mouse_ligado", [False, True], ids=["mouse-desligado", "mouse-ligado"])
def test_sem_pad_virtual_o_auto_clique_e_o_cursor_valem_e_o_prazo_devolve(
    cena: _Cena, mouse_ligado: bool,
) -> None:
    """Régua 18: sem pad virtual, com o mouse do computador ligado e desligado, o gatilho clica
    na rampa e o cursor anda; vencido o prazo nada do motor fica apertado e o mouse do
    computador segue o mesmo.

    MORDIDA: pendurar o motor em `_mouse_device`.
    """
    do_computador = MagicMock() if mouse_ligado else None
    cena.servico._mouse_device = do_computador
    cena.servico.config.mouse_emulation_enabled = mouse_ligado
    cena.pedir(auto_clique=AUTO)
    for _ in range(HZ):
        _apertar(cena, "direita", set(), 255, raw_rx=255)
    assert _cliques(cena) >= 3 and _andou(cena) > 0, cena.mouse()
    cena.agora += 3.0
    for _ in range(3):
        cena.tique()
    assert not cena.apertados() and cena.servico._motor_acessivel is None
    assert cena.servico._mouse_device is do_computador
    if do_computador is not None:
        assert not do_computador.stop.called


def test_dois_controles_no_gatilho_dao_o_maior_ritmo(cena: _Cena) -> None:
    """Régua 19: o P2 entra meio período depois: os cliques por segundo são os do maior ritmo
    (±1), nunca acima do `cps_maximo`; cada item de `estado` diz o `cps` do próprio controle.

    MORDIDA: um relógio de dívida por controle, unidos pelo código.
    D-0312-NO-COMPUTADOR-O-PULSO-E-UM-POR-BOTAO-E-VALE-O-MAIOR-RITMO.
    """
    cena.pedir(auto_clique={"inicio_cps": 4, "teto_cps": 20, "ate_o_teto_ms": 0,
                            "acelera": "forca"})
    _apertar(cena, "direita", set(), 120)
    _apertar(cena, "direita", set(), 120)
    _apertar(cena, "direita", set(), 120)
    cena.outros[DOIS] = (frozenset(), 0, 255)
    cena.limpar()
    for _ in range(2 * HZ):
        _apertar(cena, "direita", set(), 120)
    controles = {c["uniq"]: c["cps"] for c in acessivel.ACESSIVEL.estado()["controles"]}
    maior = max(controles.values())
    assert controles[UM] < controles[DOIS] == maior, controles
    assert abs(_cliques(cena) / 2 - maior) <= 1, (_cliques(cena), controles)
    assert _cliques(cena) / 2 <= acessivel.cps_maximo(HZ)


def _gravar(cena: _Cena, secao: str, campos: dict[str, Any]) -> None:
    """O depósito que os métodos da janela Acessibilidade fazem no `store` ao vivo."""
    from hefesto_dualsense4unix.core import ativacao_de_botao, filtro_de_botao
    from hefesto_dualsense4unix.integrations import uinput_mouse
    from hefesto_dualsense4unix.profiles import schema

    store = cena.servico.store
    if secao == "ativacao":  # (noqa-acento)
        modelo = schema.ProfileAtivacaoConfig(**campos)
        ativacao_de_botao.definir_ativo(store, ativacao_de_botao.montar(modelo))
        filtro_de_botao.definir_ativo(store, filtro_de_botao.montar(modelo))
    elif secao == "cursor":
        uinput_mouse.definir_ajuste_ativo(
            store, uinput_mouse.montar_o_ajuste(schema.ProfileCursorConfig(**campos)))
    elif secao == "velocidade":
        cena.servico.config.mouse_speed = campos["cursor"]
        cena.servico.config.mouse_scroll_speed = campos["rolagem"]


SOLTO: dict[str, Any] = {}
CRUZ = {"botoes": {"cross"}}
QUADRADO = {"botoes": {"square"}}
CURSOR_CHEIO = {"raw_rx": 255}
ACORDE_E_ROLA = [{"botoes": {"r1"}}, {"botoes": {"r1"}, "curso": 255},
                 *[{"botoes": {"r1"}, "curso": 255, "raw_ry": 255}] * 10, SOLTO, SOLTO, SOLTO]
ATIV = "ativacao"  # (noqa-acento)
FONTE_UNICA: dict[str, tuple[tuple[str, dict[str, Any]] | None, tuple[str, dict[str, Any]],
                             list[dict[str, Any]]]] = {
    f"{ATIV}.repique_ms": (None, (ATIV, {"repique_ms": 100}),
                            [CRUZ, SOLTO, CRUZ, *[SOLTO] * 10]),
    f"{ATIV}.aperto_minimo_ms": (None, (ATIV, {"aperto_minimo_ms": 200}),
                                  [CRUZ, *[SOLTO] * 20]),
    f"{ATIV}.travar": (None, (ATIV, {"travar": ["cross"]}), [CRUZ, *[SOLTO] * 10]),
    f"{ATIV}.alternar": (None, (ATIV, {"alternar": ["cross"]}), [CRUZ, *[SOLTO] * 10]),
    f"{ATIV}.repetir": (None, (ATIV, {"repetir": ["cross"]}), [*[CRUZ] * HZ, SOLTO]),
    f"{ATIV}.longo": (None, (ATIV, {"longo": {"cross": "square"}}),
                       [*[CRUZ] * HZ, *[SOLTO] * 3]),
    f"{ATIV}.duplo": (None, (ATIV, {"duplo": {"cross": "square"}}),
                       [CRUZ, SOLTO, CRUZ, *[SOLTO] * 30]),
    "cursor.zona_morta": (None, ("cursor", {"zona_morta": 60}), [{"raw_rx": 165}] * 30),
    "cursor.curva": (None, ("cursor", {"curva": 3.0}), [{"raw_rx": 200}] * 30),
    "cursor.precisao_botao": (None, ("cursor", {"precisao_botao": "square"}),
                              [{**QUADRADO, **CURSOR_CHEIO}] * 30),
    "cursor.precisao": (("cursor", {"precisao_botao": "square"}),
                        ("cursor", {"precisao_botao": "square", "precisao": 100}),  # (noqa-acento)
                        [{**QUADRADO, **CURSOR_CHEIO}] * 30),
    "cursor.permanencia_ms": (None, ("cursor", {"permanencia_ms": 400}),
                              [*[CURSOR_CHEIO] * 10, *[SOLTO] * 40]),
    "cursor.clique_travado": (None, ("cursor", {"clique_travado": "square"}),
                              [QUADRADO, *[SOLTO] * 5]),
    "cursor.velocidade": (None, ("velocidade", {"cursor": 12, "rolagem": 1}),
                          [CURSOR_CHEIO] * 30),
    "rolagem.velocidade": (None, ("velocidade", {"cursor": 6, "rolagem": 5}), ACORDE_E_ROLA),
}


def _rodar(cena: _Cena, roteiro: list[dict[str, Any]]) -> list[tuple[str, int]]:
    cena.limpar()
    for quadro in roteiro:
        quadro = dict(quadro)
        _apertar(cena, "direita", set(quadro.pop("botoes", ())), quadro.pop("curso", 0),
                 **quadro)
    return cena.tudo()


@pytest.mark.parametrize("campo", sorted(acessivel.FONTE_DO_MOTOR))
def test_o_motor_le_da_fonte_unica_no_tique_seguinte(cena: _Cena, campo: str) -> None:
    """Régua 20: gravar pela janela muda o que o motor faz no tique seguinte, sem pedido novo;
    cada linha da tabela de `acessivel.FONTE_DO_MOTOR` tem caso.

    MORDIDA: copiar o valor para o estado do motor na chegada do pedido.
    D-0312-A-ROLAGEM-DO-MODO-ACESSIVEL-E-A-DA-NAVEGACAO.
    """
    assert set(FONTE_UNICA) == set(acessivel.FONTE_DO_MOTOR), "linha da fonte única sem caso"
    antes, depois, roteiro = FONTE_UNICA[campo]
    if antes is not None:
        _gravar(cena, *antes)
    cena.pedir(rolagem=ACORDE, botoes={"cross": "KEY_SPACE", "square": "KEY_H"})
    primeiro = _rodar(cena, roteiro)
    _gravar(cena, *depois)
    segundo = _rodar(cena, roteiro)
    assert primeiro != segundo, f"{campo}: o motor não leu o que a janela gravou"


def _o_bloco(cena: _Cena) -> dict[str, Any]:
    from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin

    entradas: list[dict[str, Any]] = [{"uniq": UM}, {"uniq": DOIS}]
    falso = types.SimpleNamespace(store=cena.servico.store, daemon=cena.servico)
    IpcHandlersMixin._merge_acessibilidade(falso, entradas)  # type: ignore[arg-type]
    return {e["uniq"]: e["acessibilidade"].get("acessivel") for e in entradas}  # (noqa-acento)


def test_o_estado_completo_e_a_resposta_saem_da_mesma_funcao(curto: Path, cena: _Cena) -> None:
    """Régua 21: o campo do Modo acessível no estado completo e a resposta do pedido são iguais
    campo a campo, com dois controles e um travado; sem pedido, e depois de cada causa que tira o
    pedido, a chave some.

    MORDIDA: montar um dos dois à mão; publicar o último pedido sem perguntar se vale.
    """
    pedido = _ligar(auto_clique={**DIRETO, "ativar": "alternando"})
    assert _o_bloco(cena) == {UM: None, DOIS: None}

    async def roteiro(_porta: Porta, pedir: Pedir, _cliente: Any) -> None:
        assert (await pedir("acessivel.ligar", pedido))["result"]["status"] == "ok"
        cena.outros[DOIS] = (frozenset(), 0, 255)
        cena.tique()
        cena.outros[DOIS] = (frozenset(), 0, 0)
        cena.tique()
        resposta = (await pedir("acessivel.ligar", pedido))["result"]
        bloco = _o_bloco(cena)
        itens = resposta["estado"]["controles"]
        assert len(itens) == 2 and itens[1]["travado"], itens
        for uniq, item in zip((UM, DOIS), itens, strict=True):
            assert bloco[uniq]["valendo"] == resposta["valendo"]
            assert {**bloco[uniq]["estado"], "uniq": item["uniq"]} == item, (bloco, item)

    _pela_porta(curto, cena, roteiro)
    for causa, provocar in _causas(cena).items():
        cena.nativo = False
        acessivel.ACESSIVEL.soltar()
        acessivel.ACESSIVEL.atender(True)
        cena.tique()
        _travar(cena, DOIS)
        provocar()
        for _ in range(3):
            cena.tique(pronto=causa != acessivel.SOLTOU_PELO_LACO)
        bloco = _o_bloco(cena)
        if acessivel.ACESSIVEL.vale() is None:
            assert bloco == {UM: None, DOIS: None}, causa
        else:
            assert not any(b["estado"] and b["estado"]["travado"] for b in bloco.values()), causa
        cena.outros.clear()
    cena.nativo = False


def test_o_gatilho_do_auto_clique_segue_a_rampa_com_o_repetir_ligado(cena: _Cena) -> None:
    """Régua 22: «Repetir ao segurar» no R2 pela janela: o gatilho da mão segue a rampa do
    pedido, não o repetir.

    MORDIDA: passar o gatilho da mão pelo modo.
    """
    cena.pedir(auto_clique=AUTO)
    for _ in range(HZ):
        _apertar(cena, "direita", set(), 255)
    sem_repetir = _cliques(cena)
    for _ in range(3):
        _apertar(cena, "direita", set())
    _gravar(cena, ATIV, {"repetir": ["r2"], "repete_por_segundo": 20,
                               "repete_apos_ms": 100})
    cena.limpar()
    for _ in range(HZ):
        _apertar(cena, "direita", set(), 255)
    assert abs(_cliques(cena) - sem_repetir) <= 1, (_cliques(cena), sem_repetir)
