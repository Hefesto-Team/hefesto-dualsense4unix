from __future__ import annotations

from hefesto_dualsense4unix.integrations import ordens_da_mesa as ordens
import contextlib
import errno
import os
from collections.abc import Iterator
from typing import Any
import pytest
import structlog
from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
from hefesto_dualsense4unix.daemon.lifecycle import Daemon
from hefesto_dualsense4unix.integrations import uhid_gamepad as uhid
from hefesto_dualsense4unix.testing import FakeController
from hefesto_dualsense4unix.integrations import alto_falante_bt as afb
from hefesto_dualsense4unix.integrations import porta_do_som
from hefesto_dualsense4unix.integrations import usb_pai as up
from hefesto_dualsense4unix.integrations.fontes_de_captura import CasamentoUSB
from hefesto_dualsense4unix.integrations.fontes_de_captura import escolher_fonte
from hefesto_dualsense4unix.integrations.fontes_de_captura import escolher_sink
from hefesto_dualsense4unix.integrations.fontes_de_captura import sinks_dualsense
from hefesto_dualsense4unix.integrations.usb_pai import dispositivo_usb_pai
from hefesto_dualsense4unix.integrations.usb_pai import usb_pai_por_no
from hefesto_dualsense4unix.integrations.usb_pai import usb_pai_por_uniq
from tests.unit import pactl_json_de_mentira as pj
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from hefesto_dualsense4unix.daemon.subsystems.gamepad import trava_da_entrada
from tests.unit.apoio_o_gadget_que_desce_no_tique_fala_com_o_broker_fora_dele import _ate_a_queda
from tests.unit.apoio_o_gadget_que_desce_no_tique_fala_com_o_broker_fora_dele import _fechar
from tests.unit.apoio_o_gadget_que_desce_no_tique_fala_com_o_broker_fora_dele import _mesa
from tests.unit.apoio_o_pad_que_nasce_pede_o_gadget_fora_do_tique import QUEDAS
from tests.unit.apoio_o_pad_que_nasce_pede_o_gadget_fora_do_tique import _guardar_o_lado_do_jogo
import json
import re
from hefesto_dualsense4unix.integrations import censo_do_gabinete as cg
from hefesto_dualsense4unix.integrations.entradas_do_gabinete import NoDeEntrada
from hefesto_dualsense4unix.utils import nomes_gravados as ng
from hefesto_dualsense4unix.integrations import censo_do_barramento
from hefesto_dualsense4unix.integrations import mapa_das_portas
from hefesto_dualsense4unix.integrations import entrada_a_entrada as ee
from hefesto_dualsense4unix.integrations.censo_do_barramento import Aparelho
from hefesto_dualsense4unix.integrations.censo_do_barramento import Barramento
from hefesto_dualsense4unix.integrations.censo_do_barramento import Censo
from hefesto_dualsense4unix.interface import arranjo_desta_maquina
from hefesto_dualsense4unix.utils.maquina import MaquinaConfig
from hefesto_dualsense4unix.utils.maquina import PortaDeclarada
from hefesto_dualsense4unix.utils.maquina import carregar_maquina
from hefesto_dualsense4unix.utils.maquina import migrar_o_documento
from tests.unit.apoio_a_entrada_declarada_vence_o_firmware import _clicar
from tests.unit.apoio_a_entrada_declarada_vence_o_firmware import _na_pagina
from tests.unit.apoio_o_nome_da_entrada_e_da_posicao import _a_maquina_do_usuario
from tests.unit.apoio_o_nome_da_entrada_e_da_posicao import gravar_o_arquivo_de_antes
import html
import shutil
import stat
import subprocess
import sys
from collections.abc import Mapping
from hefesto_dualsense4unix.integrations import bluez_dbus as bd
from hefesto_dualsense4unix.integrations.censo_do_barramento import ler_o_barramento
from hefesto_dualsense4unix.integrations.entradas_do_gabinete import listar_entradas
from hefesto_dualsense4unix.utils import maquina
from hefesto_dualsense4unix.utils.maquina import caminho_da_maquina
from tests.unit import radio_de_mentira as rm
from tests.unit.busctl_de_verdade import escrever_impressor
from collections.abc import Sequence
from hefesto_dualsense4unix.integrations import exame_da_mesa as exame_mod
from hefesto_dualsense4unix.integrations.exame_da_mesa import ESTADO_ATENCAO
from hefesto_dualsense4unix.integrations.exame_da_mesa import ESTADO_CERTO
from hefesto_dualsense4unix.integrations.exame_da_mesa import ESTADO_NAO_SEI
from hefesto_dualsense4unix.integrations.exame_da_mesa import ESTADO_PROBLEMA
from hefesto_dualsense4unix.integrations.exame_da_mesa import Item
from hefesto_dualsense4unix.integrations.exame_da_mesa import energia_das_portas
from hefesto_dualsense4unix.integrations.exame_da_mesa import energia_do_radio
from hefesto_dualsense4unix.integrations.exame_da_mesa import exame
from hefesto_dualsense4unix.integrations.exame_da_mesa import pareamentos
from hefesto_dualsense4unix.integrations.exame_da_mesa import suporte_ao_controle
from hefesto_dualsense4unix.integrations.exame_da_mesa import veredito
from hefesto_dualsense4unix.integrations.exame_da_mesa import vizinhanca_das_portas
from hefesto_dualsense4unix.integrations.mapa_das_portas import caminho_de
from hefesto_dualsense4unix.integrations.mapa_das_portas import filhas_de
from hefesto_dualsense4unix.integrations.mapa_das_portas import porta_de
from hefesto_dualsense4unix.integrations.mapa_das_portas import portas_livres
from hefesto_dualsense4unix.integrations.mapa_das_portas import vizinhas_de_verdade
from hefesto_dualsense4unix.utils.maquina import MapaDaMesa
from tests.unit.apoio_mapa_o_ensaio_de_mentira import ensaio_de_agora
from tests.unit.apoio_mapa_o_ensaio_de_mentira import mapa_do_usuario
import datetime
from hefesto_dualsense4unix.integrations.exame_da_mesa import aparelho_da_porta
from hefesto_dualsense4unix.integrations.exame_da_mesa import cadeia_da_porta
from hefesto_dualsense4unix.integrations.exame_da_mesa import log_do_kernel_watch
from hefesto_dualsense4unix.integrations.exame_da_mesa import porta_do_evento
from hefesto_dualsense4unix.integrations.exame_da_mesa import storm_por_porta
from hefesto_dualsense4unix.interface import dados_do_mapa
from hefesto_dualsense4unix.interface.pacotes import a12_mapa_das_portas
from hefesto_dualsense4unix.utils.maquina import FaceDeclarada
from hefesto_dualsense4unix.utils import xdg_paths
import datetime as _dt
from hefesto_dualsense4unix.daemon.subsystems import ouvido_do_usb as ou
from hefesto_dualsense4unix.integrations import diario_do_radio
from hefesto_dualsense4unix.integrations import diario_do_usb as du
from hefesto_dualsense4unix.utils import escrita_inteira
from hefesto_dualsense4unix.interface import onde
from hefesto_dualsense4unix.interface import pagina_do_mapa
from hefesto_dualsense4unix.utils.maquina import RadioDeclarado
from tests.fixtures.cadeia_usb.montar import SysDeMentira
from tests.fixtures.cadeia_usb.montar import carregar
import pathlib
from hefesto_dualsense4unix.integrations.mesa_de_radio import Adaptador
from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as pac
from hefesto_dualsense4unix.utils.maquina import lugar_de
import asyncio
import itertools
import socket
from hefesto_dualsense4unix.daemon import connection
from hefesto_dualsense4unix.integrations.arranjo_da_mesa import julgar_o_controle_no_cabo
import textwrap
from hefesto_dualsense4unix.integrations import storm_doctor as sd
from tests.fixtures.cadeia_usb.montar import SERIAL_FORJADO
import ast
from tests.unit import ensaio_das_ordens as ensaio
from hefesto_dualsense4unix.integrations.lugar_declarado import declarar_a_maquina
from hefesto_dualsense4unix.utils.maquina import entrada_do_lugar
from tests.unit.apoio_o_nome_da_entrada_e_da_posicao import PCI_A
from collections.abc import Callable
from typing import ClassVar
from hefesto_dualsense4unix.integrations import pad_usb
from tests.unit.apoio_o_ensaio_do_gadget import INTERFACE_DO_GADGET
from tests.unit.apoio_o_ensaio_do_gadget import EnsaioDoGadget
from tests.unit.apoio_o_ensaio_do_gadget import _EspiaoDoDiario
from tests.unit.apoio_as_modificacoes_rodam_fora_do_daemon import TRAVA_S


def ordem(
    *, chave: str = "radio_largo_no_mesmo_hub", arranjo: str, ambigua: bool = False
) -> ordens.Ordem:
    linha = ordens.Linha(texto="tanto faz", selo=ordens.MEDIDO_AQUI)
    return ordens.Ordem(
        chave=chave,
        acao="Mova",
        o_que_eu_vi=linha,
        por_que_importa=linha,
        ganho_esperado=linha,
        alvo=ordens.Identidade(vid="2357", pid="012d", caminho="4-1.1.2",
                               ambigua=ambigua),
        arranjo=arranjo,
    )


def test_a_dispensa_cala_a_ordem_no_arranjo_que_o_usuario_viu():
    uma = ordem(arranjo="4-1.1.2|3-1.1.4")
    dispensadas = {uma.chave: uma.arranjo}
    assert ordens.ordens_novas([uma], dispensadas) == ()
    assert ordens.ordens_caladas([uma], dispensadas) == (uma,)


def test_a_dispensa_volta_quando_o_arranjo_muda():
    dispensadas = {"radio_largo_no_mesmo_hub": "4-1.1.2|3-1.1.4"}
    depois = ordem(arranjo="4-1.1.2|3-1.2")
    assert ordens.ordens_novas([depois], dispensadas) == (depois,)
    assert ordens.ordens_caladas([depois], dispensadas) == ()


def test_a_dispensa_de_uma_regra_nao_cala_outra():
    dispensadas = {"radio_largo_no_mesmo_hub": "x"}
    outra = ordem(chave="teclado_so_no_hub", arranjo="x")
    assert ordens.ordens_novas([outra], dispensadas) == (outra,)


def test_a_ordem_calada_continua_contada():
    uma = ordem(arranjo="a")
    outra = ordem(chave="teclado_so_no_hub", arranjo="b")
    dispensadas = {"radio_largo_no_mesmo_hub": "a"}
    novas = ordens.ordens_novas([uma, outra], dispensadas)
    caladas = ordens.ordens_caladas([uma, outra], dispensadas)
    assert len(novas) + len(caladas) == 2


def test_o_arranjo_nao_carrega_serial_nem_endereco():
    from tests.unit import ensaio_das_ordens as ensaio

    leitura = ordens.Leitura(censo=ensaio.censo(), entradas=ensaio.entradas())
    for uma in ordens.catalogo(leitura):
        for serial in ensaio.SERIAIS.values():
            assert serial.lower() not in uma.arranjo.lower()


_PERIODO_S = 0.004


class _Relogio:
    def __init__(self) -> None:
        self.agora = 1000.0

    def __call__(self) -> float:
        return self.agora


class _Endpoint:
    def __init__(self) -> None:
        self.em_voo: bytes | None = None
        self.no_jogo: list[bytes] = []

    def host_le(self) -> None:
        if self.em_voo is not None:
            self.no_jogo.append(self.em_voo)
            self.em_voo = None


class _OsDoGadget:
    def __init__(self) -> None:
        self.endpoints: dict[int, _Endpoint] = {}

    def write(self, fd: int, dados: bytes) -> int:
        endpoint = self.endpoints.get(fd)
        if endpoint is None:
            return os.write(fd, dados)
        if endpoint.em_voo is not None:
            raise BlockingIOError(errno.EAGAIN, "write_pending")
        endpoint.em_voo = bytes(dados)
        return len(dados)

    def __getattr__(self, nome: str) -> Any:
        return getattr(os, nome)


class _Peca:
    def __init__(self, player: int, relogio: _Relogio, os_falso: _OsDoGadget) -> None:
        self.player = player
        self.relogio = relogio
        self._leitura, self._escrita = os.pipe()
        pad = uhid.UhidDualSense(
            player=player, time_fn=relogio, sleep_fn=lambda _s: None
        )
        pad._fd = self._escrita
        pad._gadget = uhid._GadgetDoPad(
            cliente=None, fd=-1, gadget=f"g{player}", serial=f"hefesto-pad-{player}"
        )
        self.endpoint = _Endpoint()
        os_falso.endpoints[self._escrita] = self.endpoint
        uhid._MACS_DOS_VPADS_VIVOS.vestir(pad)
        self.pad = pad
        self.n = 0
        self.nascido: dict[bytes, float] = {}

    @property
    def gadget(self) -> uhid._GadgetDoPad:
        assert self.pad._gadget is not None
        return self.pad._gadget

    def manda(self) -> bytes:
        report = bytes([self.player]) + bytes(7) + self.n.to_bytes(8, "little") + bytes(48)
        return self._entregar(report)

    def amostra(self, botoes: int = 0) -> bytes:
        report = (
            bytes([self.player]) + self.n.to_bytes(6, "little") + bytes([0, botoes]) + bytes(55)
        )
        return self._entregar(report)

    def _entregar(self, report: bytes) -> bytes:
        self.n += 1
        self.nascido[report] = self.relogio.agora
        assert uhid._enviar_pelo_gadget(self.pad, report)
        return report

    def host_le(self) -> None:
        self.endpoint.host_le()
        fd = self.pad._fd
        assert fd is not None
        if self.gadget.fila:
            with self.pad._lock:
                uhid._escoar_a_fila(self.pad, self.gadget, fd)

    def idade_da_cabeca(self) -> float:
        fila = self.gadget.fila
        return self.relogio.agora - fila[0][0] if fila else 0.0

    def fechar(self) -> None:
        uhid._MACS_DOS_VPADS_VIVOS.despir(self.pad)
        self.pad._gadget = None
        self.pad._fd = None
        for fd in (self._leitura, self._escrita):
            with contextlib.suppress(OSError):
                os.close(fd)


def _numero(report: bytes) -> int:
    return int.from_bytes(report[8:16], "little")


@pytest.fixture
def os_falso(monkeypatch: pytest.MonkeyPatch) -> _OsDoGadget:
    falso = _OsDoGadget()
    monkeypatch.setattr(uhid, "os", falso)
    return falso


@pytest.fixture
def mesa() -> Iterator[list[_Peca]]:
    pecas: list[_Peca] = []
    yield pecas
    for peca in pecas:
        peca.fechar()


def _quatro(mesa: list[_Peca], relogio: _Relogio, os_falso: _OsDoGadget) -> None:
    for player in (1, 2, 3, 4):
        mesa.append(_Peca(player, relogio, os_falso))


@pytest.mark.parametrize("parado", [1, 2, 3, 4])
@pytest.mark.parametrize("parada_s", [0.3, 2.0, 6.0])
def test_o_host_parado_de_um_jogador_nao_enche_a_fila_alem_da_idade(
    mesa, os_falso, parado, parada_s
):
    relogio = _Relogio()
    _quatro(mesa, relogio, os_falso)
    teto = uhid._GADGET_FILA_IDADE_S
    fim = relogio.agora + parada_s
    ultimo: bytes = b""
    pico_da_idade = 0.0
    with structlog.testing.capture_logs() as registros:
        proximo = relogio.agora
        while relogio.agora < fim:
            if relogio.agora >= proximo:
                for peca in mesa:
                    report = peca.manda()
                    if peca.player == parado:
                        ultimo = report
                pico_da_idade = max(pico_da_idade, mesa[parado - 1].idade_da_cabeca())
                proximo += _PERIODO_S
            for peca in mesa:
                if peca.player != parado:
                    peca.host_le()
            relogio.agora += 0.001
        quieto = mesa[parado - 1]
        assert pico_da_idade <= teto + 1e-9
        assert len(quieto.gadget.fila) <= int(teto / _PERIODO_S) + 1
        assert quieto.gadget.fila[-1][1] == ultimo
        for peca in mesa:
            if peca.player != parado:
                assert peca.gadget.descartados == 0
                assert len(peca.gadget.fila) <= 1
        for _ in range(int(teto / 0.001) + 50):
            quieto.host_le()
            relogio.agora += 0.001
    assert quieto.endpoint.no_jogo[-1] == ultimo
    lidos_na_volta = quieto.endpoint.no_jogo[1:]
    assert all(
        quieto.nascido[r] >= fim - teto - _PERIODO_S for r in lidos_na_volta
    )
    numeros = [_numero(r) for r in lidos_na_volta]
    assert numeros == sorted(numeros)
    eventos = [r for r in registros if r.get("player") == parado]
    assert [r["event"] for r in eventos].count("pad_usb_fila_parada") == (
        1 if parada_s > teto else 0
    )
    escoou = [r for r in eventos if r["event"] == "pad_usb_fila_escoou"]
    assert len(escoou) == 1 and escoou[0]["descartados"] == quieto.gadget.descartados > 0


@pytest.mark.parametrize("rajada", [2, 5, 12, 25])
def test_a_rajada_do_radio_que_o_host_leva_sai_inteira(mesa, os_falso, rajada):
    relogio = _Relogio()
    peca = _Peca(2, relogio, os_falso)
    mesa.append(peca)
    mandados = [peca.manda() for _ in range(rajada)]
    for _ in range(rajada + 2):
        relogio.agora += 0.001
        peca.host_le()
    assert peca.endpoint.no_jogo == mandados
    assert peca.gadget.descartados == 0
    assert peca.gadget.maior_fundura == rajada - 1


def test_o_state_full_mostra_a_fundura_e_a_idade_de_cada_jogador(mesa, os_falso):
    relogio = _Relogio()
    _quatro(mesa, relogio, os_falso)
    for _ in range(100):
        relogio.agora += _PERIODO_S
        for peca in mesa:
            if peca.player != 3:
                peca.host_le()
        for peca in mesa:
            peca.manda()
    filas = {f["player"]: f for f in uhid.filas_dos_gadgets()}
    assert set(filas) == {1, 2, 3, 4}
    p3 = filas[3]
    assert p3["fundura"] == len(mesa[2].gadget.fila) > 1
    assert 0 < p3["idade_ms"] <= uhid._GADGET_FILA_IDADE_S * 1000.0
    assert p3["descartados"] == mesa[2].gadget.descartados > 0
    assert p3["maior_idade_ms"] >= p3["idade_ms"]
    for player in (1, 2, 4):
        assert filas[player]["descartados"] == 0
        assert filas[player]["fundura"] <= 1


class _Handlers(IpcHandlersMixin):
    def __init__(self, daemon: Any) -> None:
        self.daemon = daemon
        self.store = daemon.store
        self.controller = daemon.controller


@pytest.mark.asyncio
async def test_o_bloco_chega_ao_state_full_do_servico(mesa, os_falso):
    relogio = _Relogio()
    _quatro(mesa, relogio, os_falso)
    for peca in mesa:
        peca.manda()
        peca.manda()
    daemon = Daemon(controller=FakeController(transport="usb"))
    estado = await _Handlers(daemon)._handle_daemon_state_full({})
    filas = estado["gamepad_emulation"]["filas_do_gadget"]
    assert [f["player"] for f in filas] == [1, 2, 3, 4]
    assert all(f["fundura"] == 1 for f in filas)


def test_bt_alta_taxa_mantem_atraso_no_teto_de_oito_ms(mesa, os_falso):
    relogio = _Relogio()
    peca = _Peca(1, relogio, os_falso)
    mesa.append(peca)
    periodo_bt = 1.0 / 740.0
    periodo_usb = 1.0 / 430.0
    prox_bt = relogio.agora
    prox_usb = relogio.agora + periodo_usb
    fim = relogio.agora + 1.0
    pico_idade_s = 0.0
    ultimo = b""
    while min(prox_bt, prox_usb) <= fim:
        if prox_bt <= prox_usb:
            relogio.agora = prox_bt
            ultimo = peca.manda()
            pico_idade_s = max(pico_idade_s, peca.idade_da_cabeca())
            prox_bt += periodo_bt
        else:
            relogio.agora = prox_usb
            peca.host_le()
            prox_usb += periodo_usb
    for _ in range(len(peca.gadget.fila) + 2):
        relogio.agora += periodo_usb
        peca.host_le()
    assert pico_idade_s <= uhid._GADGET_FILA_IDADE_S + 1e-9
    assert peca.gadget.descartados > 0
    assert peca.endpoint.no_jogo[-1] == ultimo
    numeros = [_numero(r) for r in peca.endpoint.no_jogo]
    assert numeros == sorted(numeros)


@pytest.mark.parametrize("taxa_hz", [250.0, 400.0])
def test_cenario_normal_e_cabo_nao_descartam_com_teto_de_oito_ms(mesa, os_falso, taxa_hz):
    relogio = _Relogio()
    peca = _Peca(1, relogio, os_falso)
    mesa.append(peca)
    periodo_entrada = 1.0 / taxa_hz
    periodo_usb = 1.0 / 430.0
    prox_entrada = relogio.agora
    prox_usb = relogio.agora + periodo_usb
    fim = relogio.agora + 1.0
    mandados: list[bytes] = []
    while min(prox_entrada, prox_usb) <= fim:
        if prox_entrada <= prox_usb:
            relogio.agora = prox_entrada
            mandados.append(peca.manda())
            prox_entrada += periodo_entrada
        else:
            relogio.agora = prox_usb
            peca.host_le()
            prox_usb += periodo_usb
    for _ in range(len(peca.gadget.fila) + 2):
        relogio.agora += periodo_usb
        peca.host_le()
    assert peca.gadget.descartados == 0
    assert peca.endpoint.no_jogo == mandados
    assert len(peca.gadget.fila) == 0


def test_cooldown_evita_spam_nos_logs_de_fila_parada_e_escoou(mesa, os_falso):
    relogio = _Relogio()
    peca = _Peca(1, relogio, os_falso)
    mesa.append(peca)

    def provocar_ciclo() -> None:
        for _ in range(12):
            peca.manda()
            relogio.agora += 0.002
        for _ in range(len(peca.gadget.fila) + 2):
            peca.host_le()
            relogio.agora += 0.002

    with structlog.testing.capture_logs() as registros:
        for _ in range(5):
            provocar_ciclo()
            relogio.agora += 0.2
        paradas_antes = [r for r in registros if r["event"] == "pad_usb_fila_parada"]
        escoou_antes = [r for r in registros if r["event"] == "pad_usb_fila_escoou"]
        descartados_parcial = peca.gadget.descartados
        assert len(paradas_antes) == 1
        assert len(escoou_antes) == 1
        assert descartados_parcial > escoou_antes[0]["descartados"]

        relogio.agora += uhid._GADGET_LOG_FILA_S + 1.0
        provocar_ciclo()
        paradas_depois = [r for r in registros if r["event"] == "pad_usb_fila_parada"]
        escoou_depois = [r for r in registros if r["event"] == "pad_usb_fila_escoou"]
        assert len(paradas_depois) == 2
        assert len(escoou_depois) == 2
        assert peca.gadget.descartados > descartados_parcial


_RADIO_RAJADAS = (40, 25, 60, 33)
_RADIO_SILENCIOS_S = (0.004, 0.009, 0.002, 0.006)
_RADIO_PASSO_S = 0.001255


def _chegadas_do_radio(inicio: float, fim: float) -> Iterator[float]:
    agora, volta = inicio, 0
    while True:
        for _ in range(_RADIO_RAJADAS[volta % len(_RADIO_RAJADAS)]):
            if agora > fim:
                return
            yield agora
            agora += _RADIO_PASSO_S
        agora += _RADIO_SILENCIOS_S[volta % len(_RADIO_SILENCIOS_S)]
        volta += 1


def _botoes_do_toque(n: int) -> int:
    return 0x20 if n % 50 < 20 else 0


def _sem_repetir(valores: list[int]) -> list[int]:
    return [v for i, v in enumerate(valores) if i == 0 or valores[i - 1] != v]


@pytest.mark.parametrize("host_hz", [1000.0, 430.0, 300.0])
def test_o_radio_no_ritmo_medido_nao_descarta_entrada_em_jogador_nenhum(mesa, os_falso, host_hz):
    relogio = _Relogio()
    _quatro(mesa, relogio, os_falso)
    inicio, fim = relogio.agora, relogio.agora + 2.0
    eventos: list[tuple[float, int, int]] = []
    for peca in mesa:
        atraso = 0.0003 * peca.player
        eventos += [(t + atraso, 1, peca.player) for t in _chegadas_do_radio(inicio, fim)]
        periodo = 1.0 / host_hz
        leitura = inicio + periodo * (0.25 * peca.player)
        while leitura <= fim + 0.05:
            eventos.append((leitura, 0, peca.player))
            leitura += periodo
    eventos.sort()
    mandados: dict[int, list[bytes]] = {p.player: [] for p in mesa}
    pior_idade = dict.fromkeys(mandados, 0.0)
    with structlog.testing.capture_logs() as registros:
        for momento, tipo, player in eventos:
            relogio.agora = momento
            peca = mesa[player - 1]
            if tipo:
                mandados[player].append(peca.amostra(_botoes_do_toque(peca.n)))
                continue
            antes = len(peca.endpoint.no_jogo)
            peca.host_le()
            for lido in peca.endpoint.no_jogo[antes:]:
                pior_idade[player] = max(pior_idade[player], momento - peca.nascido[lido])
    taxa = len(mandados[1]) / 2.0
    assert 611.0 <= taxa <= 800.0
    for peca in mesa:
        enviados, lidos = mandados[peca.player], peca.endpoint.no_jogo
        assert peca.gadget.descartados == 0
        assert lidos[-1] == enviados[-1]
        assert _sem_repetir([r[8] for r in lidos]) == _sem_repetir([r[8] for r in enviados])
        numeros = [int.from_bytes(r[1:7], "little") for r in lidos]
        assert numeros == sorted(numeros)
        assert pior_idade[peca.player] <= 3.0 / host_hz + 1e-9
        if host_hz >= 1.0 / _RADIO_PASSO_S:
            assert lidos == enviados
            assert peca.gadget.substituidos == 0
    assert not [r for r in registros if r["event"] == "pad_usb_fila_parada"]


def test_o_diario_diz_por_minuto_quantos_sairam_da_fila(mesa, os_falso, monkeypatch):
    monkeypatch.setattr(uhid, "_GADGET_LOG_FILA_S", 1.0)
    relogio = _Relogio()
    lenta, parada = _Peca(1, relogio, os_falso), _Peca(2, relogio, os_falso)
    mesa += [lenta, parada]
    inicio = relogio.agora
    proxima_leitura = inicio
    with structlog.testing.capture_logs() as registros:
        for momento in _chegadas_do_radio(inicio, inicio + 2.5):
            relogio.agora = momento
            while proxima_leitura <= momento:
                lenta.host_le()
                proxima_leitura += 1.0 / 300.0
            lenta.amostra()
            if int(momento * 1000) % 4 == 0:
                parada.manda()
    linhas = {
        p: [r for r in registros if r["event"] == "pad_usb_fila_do_minuto" and r["player"] == p]
        for p in (1, 2)
    }
    assert len(linhas[1]) == 2 and all(r["substituidos"] > 0 for r in linhas[1])
    assert all(r["descartados"] == 0 for r in linhas[1])
    assert sum(r["substituidos"] for r in linhas[1]) <= lenta.gadget.substituidos
    assert len(linhas[2]) == 2 and all(r["descartados"] > 0 for r in linhas[2])
    assert sum(r["descartados"] for r in linhas[2]) <= parada.gadget.descartados
    assert all(r["janela_s"] >= 1.0 for r in linhas[1] + linhas[2])


@pytest.mark.parametrize("estranho", [b"\x05\x01\x02", b"\x01", b"\xa2" + bytes(47)])
def test_o_relatorio_de_saida_com_id_estranho_conta_no_gadget(estranho):
    import select

    leitura, escrita = os.pipe()
    os.set_blocking(leitura, False)
    pad = uhid.UhidDualSense(player=3, time_fn=lambda: 1000.0, sleep_fn=lambda _s: None)
    pad._gadget = uhid._GadgetDoPad(cliente=None, fd=-1, gadget="g3", serial="hefesto-pad-3")
    try:
        os.write(escrita, estranho)
        assert uhid._drenar_o_gadget(pad, leitura, select.POLLIN) is False
        assert pad._output_id_estranho_count == 1
        assert pad._output_id_estranho_amostra == (estranho[0], len(estranho))
        assert pad._output_count == 0
    finally:
        pad._gadget = None
        for fd in (leitura, escrita):
            os.close(fd)


_CABO_A = "aa:bb:cc:00:00:ab"


_CABO_B = "aa:bb:cc:00:00:03"


_RADIO_A = "aa:bb:cc:00:00:d8"


_RADIO_B = "aa:bb:cc:00:00:f0"


_RAIZ = "/sys/devices/pci0000:00/0000:00:08.1/0000:0c:00.3/usb3"


_USB_DO_CABO_A = f"{_RAIZ}/3-2"


_USB_DO_CABO_B = f"{_RAIZ}/3-3"


_SINK_A = (
    "alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Wireless_"
    "Controller-00.analog-surround-40"
)


_SINK_B = (
    "alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Wireless_"
    "Controller-00.2.analog-surround-40"
)


_SINKS_CURTO = (
    f"19595\talsa_output.pci-0000_0c_00.4.iec958-stereo\tPipeWire"
    f"\ts32le 2ch 48000Hz\tSUSPENDED\n"
    f"29553\t{_SINK_A}\tPipeWire\ts16le 4ch 48000Hz\tSUSPENDED\n"
    f"29574\t{_SINK_B}\tPipeWire\ts16le 4ch 48000Hz\tSUSPENDED\n"
    f"33286\talsa_output.pci-0000_0a_00.1.hdmi-stereo\tPipeWire"
    f"\ts16le 2ch 48000Hz\tSUSPENDED\n"
)


_SINKS_LONGO = f"""Sink #19595
\tState: SUSPENDED
\tName: alsa_output.pci-0000_0c_00.4.iec958-stereo
\tDescription: Starship/Matisse HD Audio Controller Estéreo digital (IEC958)
\tProperties:
\t\tsysfs.path = "/devices/pci0000:00/0000:00:08.1/0000:0c:00.4/sound/card1"
Sink #29553
\tState: SUSPENDED
\tName: {_SINK_A}
\tDescription: DualSense wireless controller (PS5) Surround analógico 4.0
\tProperties:
\t\talsa.card = "3"
\t\tsysfs.path = "{_RAIZ.removeprefix("/sys")}/3-2/3-2:1.0/sound/card3"
\tPorts:
\t\tanalog-output: Analog Output (type: Analog, priority: 9900)
Sink #29574
\tState: SUSPENDED
\tName: {_SINK_B}
\tDescription: DualSense wireless controller (PS5) Surround analógico 4.0
\tProperties:
\t\talsa.card = "2"
\t\tsysfs.path = "{_RAIZ.removeprefix("/sys")}/3-3/3-3:1.0/sound/card2"
"""


def _casamento(uniqs: dict[str, str], nos: dict[str, str]) -> CasamentoUSB:
    return CasamentoUSB(por_uniq=dict(uniqs), por_no=dict(nos))


_USB_POR_UNIQ = {
    _CABO_A: _USB_DO_CABO_A,
    _CABO_B: _USB_DO_CABO_B,
    _RADIO_A: "",
    _RADIO_B: "",
}


_USB_POR_SINK = {
    _SINK_A: _USB_DO_CABO_A,
    _SINK_B: _USB_DO_CABO_B,
    "alsa_output.pci-0000_0c_00.4.iec958-stereo": "",
}


def test_cada_placa_vai_para_o_seu_controle_e_nao_para_o_vizinho():
    usb = _casamento(_USB_POR_UNIQ, _USB_POR_SINK)
    sinks = sinks_dualsense(_SINKS_CURTO)
    todos = [_CABO_A, _CABO_B, _RADIO_A, _RADIO_B]

    assert escolher_sink(sinks, _CABO_A, todos, usb) == _SINK_A
    assert escolher_sink(sinks, _CABO_B, todos, usb) == _SINK_B
    assert escolher_sink(sinks, _RADIO_A, todos, usb) is None
    assert escolher_sink(sinks, _RADIO_B, todos, usb) is None


def test_sem_o_casamento_por_usb_os_quatro_ficam_sem_placa():
    sinks = sinks_dualsense(_SINKS_CURTO)
    todos = [_CABO_A, _CABO_B, _RADIO_A, _RADIO_B]
    for uniq in todos:
        assert escolher_sink(sinks, uniq, todos, None) is None


def test_o_nome_nao_serve_de_prova_o_par_e_cruzado():
    usb = _casamento(_USB_POR_UNIQ, _USB_POR_SINK)
    sinks = sinks_dualsense(_SINKS_CURTO)
    todos = [_CABO_A, _CABO_B]
    assert escolher_sink(sinks, _CABO_A, todos, usb) == _SINK_A
    assert escolher_sink(sinks, _CABO_B, todos, usb) != _SINK_A


def test_um_controle_no_radio_sozinho_nao_herda_a_placa_de_outro_aparelho():
    usb = _casamento({_RADIO_A: ""}, {_SINK_A: _USB_DO_CABO_A})
    assert escolher_sink([_SINK_A], _RADIO_A, [_RADIO_A], usb) is None
    no_cabo = _casamento({_RADIO_A: _USB_DO_CABO_A}, {_SINK_A: _USB_DO_CABO_A})
    assert escolher_sink([_SINK_A], _RADIO_A, [_RADIO_A], no_cabo) == _SINK_A


def test_no_virtual_nao_veta_a_ponte_de_mic_por_bluetooth_continua_valendo():
    ponte = "hefesto_dualsense_bt_0000d8"
    usb = _casamento({_RADIO_A: ""}, {ponte: ""})
    assert escolher_fonte([ponte], _RADIO_A, [_RADIO_A], usb) == ponte


def test_a_mesma_resposta_com_um_dois_e_quatro_controles():
    usb = _casamento(_USB_POR_UNIQ, _USB_POR_SINK)
    sinks = sinks_dualsense(_SINKS_CURTO)
    for mesa in ([_CABO_A], [_CABO_A, _RADIO_A], [_CABO_A, _CABO_B, _RADIO_A, _RADIO_B]):
        assert escolher_sink(sinks, _CABO_A, list(mesa), usb) == _SINK_A


_FALSO_SYSFS = {
    f"{_USB_DO_CABO_A}/busnum",
    f"{_USB_DO_CABO_A}/devnum",
    f"{_USB_DO_CABO_B}/busnum",
    f"{_USB_DO_CABO_B}/devnum",
}


def _existe(caminho: str) -> bool:
    return caminho in _FALSO_SYSFS


def test_a_subida_para_no_dispositivo_e_nao_na_interface_nem_no_barramento():
    hid = f"{_USB_DO_CABO_A}/3-2:1.3/0003:054C:0CE6.0022"
    som = f"{_USB_DO_CABO_A}/3-2:1.0/sound/card3"
    achado_hid = dispositivo_usb_pai(hid, existe=_existe, real=lambda c: c)
    achado_som = dispositivo_usb_pai(som, existe=_existe, real=lambda c: c)
    assert achado_hid == _USB_DO_CABO_A
    assert achado_som == _USB_DO_CABO_A
    outro = dispositivo_usb_pai(
        f"{_USB_DO_CABO_B}/3-3:1.0/sound/card2", existe=_existe, real=lambda c: c
    )
    assert outro != achado_som


def test_o_radio_nao_tem_dispositivo_usb_e_isso_e_uma_resposta():
    virtual = "/sys/devices/virtual/misc/uhid/0005:054C:0CE6.0020"
    assert dispositivo_usb_pai(virtual, existe=_existe, real=lambda c: c) == ""


def _servidor_de_som(argv: list[str]) -> str | None:
    if pj.e_lista_json(argv, "sinks"):
        return pj.json_do_longo(_SINKS_LONGO)
    return None


def test_a_porta_acha_o_sysfs_de_cada_no():
    mapa = porta_do_som.sysfs_por_no("sinks", _servidor_de_som)
    assert mapa is not None
    assert mapa[_SINK_A].endswith("/3-2/3-2:1.0/sound/card3")
    assert mapa[_SINK_B].endswith("/3-3/3-3:1.0/sound/card2")
    assert "alsa_output.pci-0000_0c_00.4.iec958-stereo" in mapa


def test_a_porta_atravessa_o_servidor_ate_o_dispositivo_usb():
    mapa = porta_do_som.sysfs_por_no("sinks", _servidor_de_som)
    assert mapa is not None
    por_no = usb_pai_por_no(mapa, existe=_existe, real=lambda c: c)
    assert por_no[_SINK_A] == _USB_DO_CABO_A
    assert por_no[_SINK_B] == _USB_DO_CABO_B
    assert por_no["alsa_output.pci-0000_0c_00.4.iec958-stereo"] == ""


def test_o_uniq_do_kernel_leva_ao_dispositivo_usb_sem_olhar_ordem():
    uevents = {
        "/sys/class/hidraw/hidraw10/device/uevent": (
            f"HID_NAME=DualSense Wireless Controller\nHID_UNIQ={_CABO_B.upper()}\n"
        ),
        "/sys/class/hidraw/hidraw8/device/uevent": (
            f"HID_NAME=DualSense Wireless Controller\nHID_UNIQ={_CABO_A}\n"
        ),
        "/sys/class/hidraw/hidraw5/device/uevent": (
            f"HID_NAME=DualSense Wireless Controller\nHID_UNIQ={_RADIO_A}\n"
        ),
        "/sys/class/hidraw/hidraw0/device/uevent": "HID_NAME=CX 2.4G Wireless Receiver\n",
    }
    reais = {
        "/sys/class/hidraw/hidraw10/device": f"{_USB_DO_CABO_B}/3-3:1.3/0003:054C:0CE6",
        "/sys/class/hidraw/hidraw8/device": f"{_USB_DO_CABO_A}/3-2:1.3/0003:054C:0CE6",
        "/sys/class/hidraw/hidraw5/device": "/sys/devices/virtual/misc/uhid/0005:054C",
        "/sys/class/hidraw/hidraw0/device": "/sys/devices/virtual/misc/uhid/0003:AAAA",
    }
    achado = usb_pai_por_uniq(
        [_CABO_A, _CABO_B, _RADIO_A],
        listar=lambda _raiz: ["hidraw0", "hidraw10", "hidraw5", "hidraw8"],
        ler=lambda caminho: uevents.get(caminho, ""),
        existe=_existe,
        real=lambda c: reais.get(c, c),
    )
    assert achado == {
        _CABO_A: _USB_DO_CABO_A,
        _CABO_B: _USB_DO_CABO_B,
        _RADIO_A: "",
    }


_MESA = (_CABO_A, _CABO_B, _RADIO_A, _RADIO_B)


def _servidor_do_ensaio(
    monkeypatch: pytest.MonkeyPatch,
    registro: list[list[str]] | None = None,
    *,
    com_json: bool = True,
) -> Any:

    def _runner(cmd: list[str]) -> str:
        if registro is not None:
            registro.append(list(cmd))
        if cmd[:4] == ["pactl", "list", "sinks", "short"]:
            return _SINKS_CURTO
        if com_json and pj.e_lista_json(cmd, "sinks"):
            return pj.json_do_longo(_SINKS_LONGO)
        if cmd[:2] == ["pactl", "get-sink-mute"]:
            return "Mute: yes" if cmd[2] == _SINK_A else "Mute: no"
        return ""

    monkeypatch.setattr(up, "usb_pai_por_uniq", lambda uniqs: {
        u: _USB_POR_UNIQ.get(u, "") for u in uniqs})
    monkeypatch.setattr(
        up,
        "usb_pai_por_no",
        lambda mapa, **_kw: {nome: _USB_POR_SINK.get(nome, "") for nome in mapa},
    )
    return _runner


def test_o_selo_da_saida_muda_acende_no_card_certo(monkeypatch):
    runner = _servidor_do_ensaio(monkeypatch)
    assert afb.sink_do_controle(_CABO_A, _MESA, runner=runner) == _SINK_A
    assert afb.sink_do_controle(_CABO_B, _MESA, runner=runner) == _SINK_B
    assert afb.saida_muda_do_controle(_CABO_A, _MESA, runner=runner) is True
    assert afb.saida_muda_do_controle(_CABO_B, _MESA, runner=runner) is False
    assert afb.saida_muda_do_controle(_RADIO_A, _MESA, runner=runner) is None


def test_o_dono_so_pergunta_o_sysfs_pela_porta_do_json(monkeypatch):
    registro: list[list[str]] = []
    runner = _servidor_do_ensaio(monkeypatch, registro)

    assert afb.sink_do_controle(_CABO_A, _MESA, runner=runner) == _SINK_A

    longas = [a for a in registro if a[:2] == ["pactl", "list"] and "short" not in a]
    assert longas == []
    assert any(pj.e_lista_json(a, "sinks") for a in registro)


def test_sem_a_porta_do_json_o_casamento_vale_none_e_nao_chuta(monkeypatch):
    runner = _servidor_do_ensaio(monkeypatch, com_json=False)

    assert porta_do_som.sysfs_por_no("sinks", runner) is None
    assert afb.sink_do_controle(_CABO_A, _MESA, runner=runner) == ""
    assert afb.saida_muda_do_controle(_CABO_A, _MESA, runner=runner) is None
    assert afb.saida_muda_do_controle(_CABO_B, _MESA, runner=runner) is None


UM_TIQUE_S = 0.017


SAIDA_LENTA_S = 0.3


JOGADORES = (1, 2, 3, 4)


class _Diario:
    def __init__(self, real: Any) -> None:
        self.real = real
        self.linhas: list[tuple[str, dict[str, Any]]] = []

    def __getattr__(self, nivel: str) -> Any:
        alvo = getattr(self.real, nivel)

        def anotar(evento: str, *args: Any, **kw: Any) -> Any:
            self.linhas.append((evento, kw))
            return alvo(evento, *args, **kw)

        return anotar

    def campos(self, evento: str) -> list[dict[str, Any]]:
        return [kw for nome, kw in self.linhas if nome == evento]


def _o_fio_do_p2_sai_devagar(m: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    original = m.ug._fio_do_gadget

    def lento(pad: Any) -> Any:
        atender = original(pad)
        if pad.player != 2:
            return atender

        def devagar(fd: int, despertador: int, pare: threading.Event) -> None:
            try:
                atender(fd, despertador, pare)
            finally:
                time.sleep(SAIDA_LENTA_S)

        return devagar

    monkeypatch.setattr(m.ug, "_fio_do_gadget", lento)


def _repasse(m: Any, pads: list[Any], trava: Any) -> float:
    m.relogio[0] += 0.1
    antes = time.perf_counter()
    with trava:
        for pad in pads:
            pad.send_report(m.ug._report_neutro(pad))
            pad.pump_ff()
            _guardar_o_lado_do_jogo(m)
    return time.perf_counter() - antes


@pytest.mark.parametrize("queda", QUEDAS)
def test_o_fio_da_entrada_repassa_o_p3_enquanto_o_p2_desce(monkeypatch, tmp_path, queda):
    m = _mesa(monkeypatch, tmp_path)
    _o_fio_do_p2_sai_devagar(m, monkeypatch)
    diario = _Diario(m.ug.logger)
    monkeypatch.setattr(m.ug, "logger", diario)
    trava = trava_da_entrada(SimpleNamespace())
    pads: list[Any] = []
    try:
        pads = _ate_a_queda(m, JOGADORES, 2, queda)
        p2, p3 = pads[1], pads[2]
        velho, gadget_velho = p2._fd, p2._gadget
        escritos_no_velho: list[int] = []
        escrever = os.write

        def vigiado(fd: int, dados: Any) -> int:
            if fd == velho and p2._gadget is gadget_velho and p2._fd == velho:
                escritos_no_velho.append(fd)
            return escrever(fd, dados)

        monkeypatch.setattr(os, "write", vigiado)
        bombeando = threading.Event()
        bombear = p2.pump_ff

        def p2_bombeia() -> None:
            bombeando.set()
            bombear()

        monkeypatch.setattr(p2, "pump_ff", p2_bombeia)
        do_p3: list[float] = []

        def fio_da_entrada() -> None:
            assert bombeando.wait(5.0)
            antes = time.perf_counter()
            with trava:
                p3.send_report(m.ug._report_neutro(p3))
            do_p3.append(time.perf_counter() - antes)

        fio = threading.Thread(target=fio_da_entrada, name="fio-da-entrada-de-mentira")
        fio.start()
        tiques = [_repasse(m, pads, trava)]
        fio.join(5.0)
        assert do_p3
        assert do_p3[0] < UM_TIQUE_S

        fim = time.monotonic() + 2.0
        while p2._gadget is not None and time.monotonic() < fim:
            tiques.append(_repasse(m, pads, trava))
            time.sleep(0.01)
        assert p2._gadget is None and p2.is_active()
        assert max(tiques) < UM_TIQUE_S
        assert p2.send_report(m.ug._report_neutro(p2))
        assert not escritos_no_velho
        assert len(gadget_velho.fila) <= 1

        aviso = "pad_usb_desceu_ao_uhid"
        campos = diario.campos(aviso)
        assert len(campos) == 1
        assert campos[0]["motivo"] == queda and campos[0]["player"] == 2
        assert campos[0]["ms"] < UM_TIQUE_S * 1000
        assert m.ug.CONTAGEM["queda_lenta"] == 0
        if queda == "nao_enumerou":
            assert "ms" in diario.campos("pad_usb_nao_enumerou_fica_o_uhid")[0]
    finally:
        _fechar(m, pads)


def test_a_descida_lenta_conta_e_diz_quanto_durou(monkeypatch, tmp_path):
    m = _mesa(monkeypatch, tmp_path)
    diario = _Diario(m.ug.logger)
    monkeypatch.setattr(m.ug, "logger", diario)
    pads: list[Any] = []
    try:
        pads = _ate_a_queda(m, JOGADORES, 2, "nao_enumerou")
        p2 = pads[1]
        criar = p2._criar_o_device

        def criar_devagar(*args: Any, **kw: Any) -> bool:
            time.sleep(0.03)
            return bool(criar(*args, **kw))

        monkeypatch.setattr(p2, "_criar_o_device", criar_devagar)
        antes = m.ug.CONTAGEM["queda_lenta"]
        fim = time.monotonic() + 2.0
        while p2._gadget is not None and time.monotonic() < fim:
            p2.pump_ff()
            time.sleep(0.01)
        assert p2._gadget is None
        campos = diario.campos("pad_usb_desceu_ao_uhid")
        assert len(campos) == 1 and campos[0]["ms"] >= 30
        assert m.ug.CONTAGEM["queda_lenta"] == antes + 1
    finally:
        _fechar(m, pads)


_MOLDE = """Handle 0x{handle:04X}, DMI type 8, 9 bytes
Port Connector Information
\tInternal Reference Designator: {interna}
\tInternal Connector Type: {tipo_interno}
\tExternal Reference Designator: {externa}
\tExternal Connector Type: {tipo_externo}
\tPort Type: {porta}
"""


_PREAMBULO = "# dmidecode 3.5\nGetting SMBIOS data from sysfs.\nSMBIOS 3.3.0 present.\n\n"


def _bloco(handle, *, interna="Not Specified", tipo_interno="None",
           externa="Not Specified", tipo_externo="None", porta="None"):
    return _MOLDE.format(
        handle=handle, interna=interna, tipo_interno=tipo_interno,
        externa=externa, tipo_externo=tipo_externo, porta=porta,
    )


def _tabela(blocos):
    return _PREAMBULO + "\n".join(blocos)


_USB_DESTA_PLACA = (
    ("J1500", "Access Bus (USB)", "USB 3.0"),
    ("J1501", "Access Bus (USB)", "USB 3.0"),
    ("J1502", "USB Type-C Receptacle", "USB-C"),
    ("J1503", "Access Bus (USB)", "USB 3.0"),
    ("J1504", "Access Bus (USB)", "USB 3.1"),
)


TABELA_8_DESTA_PLACA = _tabela(
    [
        _bloco(0x0C + i, externa=designacao, tipo_externo=tipo_externo, porta=porta)
        for i, (designacao, tipo_externo, porta) in enumerate(_USB_DESTA_PLACA)
    ]
    + [_bloco(0x20 + i) for i in range(13)]
)


TABELA_8_SO_DE_GABARITO = _tabela([_bloco(0x0C + i) for i in range(18)])


TABELA_8_AUSENTE = _PREAMBULO


PLACA_DESTE_ENSAIO = {
    "fabricante": {"valor": "Gigabyte Technology Co., Ltd.", "de_onde_sei": cg.LIDO_DO_FIRMWARE},
    "modelo": {"valor": "B450M S2H", "de_onde_sei": cg.LIDO_DO_FIRMWARE},
    "bios": {"valor": "F68a", "de_onde_sei": cg.LIDO_DO_FIRMWARE},
    "tipo_de_chassi": {"valor": 3, "de_onde_sei": cg.LIDO_DO_FIRMWARE},
    "movel": {"valor": False, "de_onde_sei": cg.LIDO_DO_FIRMWARE},
}


def _no(hub, numero, *, par="", encaixe="hotplug", aparelho=""):
    return NoDeEntrada(
        no=f"{hub}-port{numero}",
        caminho_sysfs=f"/sys/bus/usb/devices/{hub}/{hub}-port{numero}",
        hub=hub,
        numero=numero,
        estado="configured" if aparelho else "not attached",
        tipo_de_encaixe=encaixe,
        par=par,
        aparelho=aparelho,
    )


def entradas_deste_ensaio():
    nos = []
    for n in range(1, 11):
        par = f"usb2-port{n - 4}" if 5 <= n <= 7 else ""
        nos.append(_no("usb1", n, par=par, aparelho="1-3" if n == 3 else ""))
    for n in range(1, 5):
        nos.append(_no("usb2", n, par=f"usb1-port{n + 4}" if n <= 3 else ""))
    for n in range(1, 5):
        nos.append(_no("usb3", n, par=f"usb4-port{n}", encaixe="unknown",
                       aparelho="3-1" if n == 1 else ""))
    for n in range(1, 5):
        nos.append(_no("usb4", n, par=f"usb3-port{n}", encaixe="unknown",
                       aparelho="4-1" if n == 1 else ""))
    return tuple(nos)


MAXCHILD_DESTE_ENSAIO = {"usb1": 10, "usb2": 4, "usb3": 4, "usb4": 4}


def censo_deste_ensaio(dmidecode=TABELA_8_DESTA_PLACA):
    return cg.montar_censo(
        dmidecode=dmidecode,
        entradas=entradas_deste_ensaio(),
        maxchild=MAXCHILD_DESTE_ENSAIO,
        placa=dict(PLACA_DESTE_ENSAIO),
        entradas_da_tabela_8=18,
        agora="2026-08-25T21:18:00-03:00",
    )


def test_a_fixture_reproduz_o_ensaio_medido():
    entradas = entradas_deste_ensaio()
    assert len(entradas) == 22
    assert sum(MAXCHILD_DESTE_ENSAIO.values()) == 22
    kernel = cg.censo_do_kernel(entradas, MAXCHILD_DESTE_ENSAIO)
    assert kernel["soquetes"]["valor"] == 22
    assert kernel["buracos"]["valor"] == 15
    assert kernel["buracos_de_encaixe"]["valor"] == 11
    assert kernel["reguas_concordam"] is True
    assert cg.blocos_da_tabela_8(TABELA_8_DESTA_PLACA) == 18
    assert len(cg.conectores_do_dmidecode(TABELA_8_DESTA_PLACA)) == 5


@pytest.mark.parametrize(
    "texto,apelido",
    [
        (TABELA_8_AUSENTE, "sem tabela nenhuma"),
        (TABELA_8_SO_DE_GABARITO, "18 blocos de gabarito"),
        ("", "dmidecode ausente ou sem root"),
    ],
    ids=["sem-tabela", "so-gabarito", "sem-dmidecode"],
)
def test_placa_sem_tabela_8_nao_inventa_gabinete(texto, apelido):
    censo = censo_deste_ensaio(dmidecode=texto)
    assert censo["faces"] == []
    assert censo["de_onde_sei"] == cg.NAO_RESPONDEU
    assert censo["firmware"]["tabela_8_respondeu"] is False
    assert censo["firmware"]["conectores"] == []
    assert censo["firmware"]["conectores_usb"] == {
        "valor": None,
        "de_onde_sei": cg.NAO_RESPONDEU,
    }
    assert censo["contagens"]["divergem"] is False
    assert censo["contagens"][ng.PERGUNTA_PENDENTE] is True


def test_zero_conectores_nao_e_a_mesma_coisa_que_nao_perguntei():
    censo = censo_deste_ensaio(dmidecode=TABELA_8_SO_DE_GABARITO)
    for _, fato in _todos_os_fatos(censo):
        if fato["valor"] is None:
            assert fato["de_onde_sei"] == cg.NAO_RESPONDEU
        else:
            assert fato["de_onde_sei"] != cg.NAO_RESPONDEU


def test_faces_nascem_vazias_mesmo_com_a_bios_falante():
    censo = censo_deste_ensaio()
    assert censo["firmware"]["tabela_8_respondeu"] is True
    assert censo["faces"] == []
    assert "física" not in censo["por_que_faces_vazias"]
    assert censo["por_que_faces_vazias"].strip()


def test_tabela_8_que_contradiz_o_kernel_nao_vence_sozinha():
    contagens = censo_deste_ensaio()["contagens"]
    assert contagens["firmware"] == {"valor": 5, "de_onde_sei": cg.LIDO_DO_FIRMWARE}
    assert contagens["kernel_soquetes"] == {"valor": 22, "de_onde_sei": cg.LIDO_DO_KERNEL}
    assert contagens["kernel_buracos"] == {"valor": 15, "de_onde_sei": cg.LIDO_DO_KERNEL}
    assert contagens["divergem"] is True
    assert "5" in contagens["pergunta"] and "15" in contagens["pergunta"]
    assert contagens["pergunta"].endswith("?")


def test_quando_as_contas_batem_nao_ha_divergencia_a_declarar():
    contagens = cg.declarar_divergencia(firmware=15, soquetes=22, buracos=15)
    assert contagens["divergem"] is False
    assert contagens[ng.PERGUNTA_PENDENTE] is True


def test_uma_fonte_sozinha_nao_diverge_de_nada():
    assert cg.declarar_divergencia(firmware=5, soquetes=None, buracos=None)["divergem"] is False
    assert cg.declarar_divergencia(firmware=None, soquetes=22, buracos=15)["divergem"] is False


def test_a_pergunta_diz_o_que_faltou_em_cada_caso():
    muda = cg.declarar_divergencia(firmware=None, soquetes=None, buracos=None)["pergunta"]
    so_kernel = cg.declarar_divergencia(firmware=None, soquetes=22, buracos=15)["pergunta"]
    briga = cg.declarar_divergencia(firmware=5, soquetes=22, buracos=15)["pergunta"]
    assert len({muda, so_kernel, briga}) == 3
    assert "nem a BIOS" in muda


def test_censo_de_outra_placa_nao_serve():
    censo = censo_deste_ensaio()
    assert cg.serve_para_esta_placa(censo, dict(PLACA_DESTE_ENSAIO)) is True
    outra = {
        "fabricante": {"valor": "ASUSTeK COMPUTER INC.", "de_onde_sei": cg.LIDO_DO_FIRMWARE},
        "modelo": {"valor": "PRIME B450M-A", "de_onde_sei": cg.LIDO_DO_FIRMWARE},
    }
    assert cg.serve_para_esta_placa(censo, outra) is False


def test_placa_que_nao_sabe_quem_e_tambem_e_recusa():
    censo = censo_deste_ensaio()
    anonima = {
        "fabricante": {"valor": None, "de_onde_sei": cg.NAO_RESPONDEU},
        "modelo": {"valor": None, "de_onde_sei": cg.NAO_RESPONDEU},
    }
    assert cg.serve_para_esta_placa(censo, anonima) is False
    assert cg.serve_para_esta_placa({}, dict(PLACA_DESTE_ENSAIO)) is False


def _censo_com_a_palavra_do_usuario():
    antigo = censo_deste_ensaio()
    antigo["faces"] = [
        {"nome": "traseira", "entradas": 6, "de_onde_sei": cg.DECLARADO_PELO_USUARIO},
        {"nome": "frente", "entradas": 2, "de_onde_sei": cg.DECLARADO_PELO_USUARIO},
    ]
    antigo["contagens"][ng.CONTAGEM_DO_USUARIO] = {
        "valor": 8,
        "de_onde_sei": cg.DECLARADO_PELO_USUARIO,
    }
    return antigo


def test_o_install_nao_apaga_o_que_o_usuario_ensinou():
    antigo = _censo_com_a_palavra_do_usuario()
    novo = censo_deste_ensaio(dmidecode="")
    herdado = cg.preservar_o_que_o_usuario_disse(novo, antigo, dict(PLACA_DESTE_ENSAIO))
    assert len(herdado["faces"]) == 2
    assert herdado["contagens"][ng.CONTAGEM_DO_USUARIO]["valor"] == 8
    assert herdado["contagens"][ng.CONTAGEM_DO_USUARIO]["de_onde_sei"] == cg.DECLARADO_PELO_USUARIO
    assert herdado["contagens"][ng.PERGUNTA_PENDENTE] is False
    assert herdado["de_onde_sei"] == cg.NAO_RESPONDEU


def test_a_declaracao_de_outra_placa_nao_pega_carona():
    outra = {
        "fabricante": {"valor": "ASUSTeK COMPUTER INC.", "de_onde_sei": cg.LIDO_DO_FIRMWARE},
        "modelo": {"valor": "PRIME B450M-A", "de_onde_sei": cg.LIDO_DO_FIRMWARE},
    }
    herdado = cg.preservar_o_que_o_usuario_disse(_censo_com_a_palavra_do_usuario(), {}, outra)
    assert "substituiu_outra_placa" not in herdado

    herdado = cg.preservar_o_que_o_usuario_disse(
        censo_deste_ensaio(), _censo_com_a_palavra_do_usuario(), outra
    )
    assert herdado["faces"] == []
    assert herdado["substituiu_outra_placa"] is True


def test_arquivo_ausente_ou_quebrado_nao_derruba_o_install(tmp_path):
    assert cg.ler_do_disco(str(tmp_path / "nao-existe.json")) == {}
    quebrado = tmp_path / "quebrado.json"
    quebrado.write_text('{"faces": [', encoding="utf-8")
    assert cg.ler_do_disco(str(quebrado)) == {}
    lista = tmp_path / "lista.json"
    lista.write_text("[1, 2, 3]", encoding="utf-8")
    assert cg.ler_do_disco(str(lista)) == {}
    inteiro = tmp_path / "bom.json"
    cg.gravar(_censo_com_a_palavra_do_usuario(), str(inteiro))
    assert len(cg.ler_do_disco(str(inteiro))["faces"]) == 2


def test_o_que_o_firmware_disse_vem_com_selo():
    fatos = _todos_os_fatos(censo_deste_ensaio())
    assert len(fatos) >= 15
    for _, fato in fatos:
        assert fato["de_onde_sei"] in cg.SELOS
    censo = censo_deste_ensaio()
    assert censo["kernel"]["soquetes"]["de_onde_sei"] == cg.LIDO_DO_KERNEL
    assert censo["firmware"]["conectores_usb"]["de_onde_sei"] == cg.LIDO_DO_FIRMWARE
    for conector in censo["firmware"]["conectores"]:
        assert conector["de_onde_sei"] == cg.LIDO_DO_FIRMWARE


def _gravado_com_os_nomes_antigos(tmp_path):
    chave = {novo: antigo for antigo, novo in ng.CHAVES_DO_GABINETE.items()}
    selo = {novo: antigo for antigo, novo in ng.VALORES_DO_GABINETE.items()}
    censo = _censo_com_a_palavra_do_usuario()
    contagens = censo["contagens"]
    contagens[chave[ng.CONTAGEM_DO_USUARIO]] = {
        "valor": 8, "de_onde_sei": selo[ng.SELO_DO_USUARIO],
    }
    del contagens[ng.CONTAGEM_DO_USUARIO]
    contagens[chave[ng.PERGUNTA_PENDENTE]] = contagens.pop(ng.PERGUNTA_PENDENTE)
    for face in censo["faces"]:
        face["de_onde_sei"] = selo[ng.SELO_DO_USUARIO]
    arquivo = tmp_path / "gabinete.json"
    arquivo.write_text(json.dumps(censo, ensure_ascii=False), encoding="utf-8")
    return arquivo


def test_o_gabinete_gravado_com_os_nomes_antigos_se_le_e_se_regrava(tmp_path):
    arquivo = _gravado_com_os_nomes_antigos(tmp_path)
    lido = cg.ler_do_disco(str(arquivo))
    assert lido["contagens"][ng.CONTAGEM_DO_USUARIO] == {
        "valor": 8, "de_onde_sei": cg.DECLARADO_PELO_USUARIO,
    }
    assert cg.contagens_declaradas(lido)[ng.CONTAGEM_DO_USUARIO] == 8
    assert {face["de_onde_sei"] for face in lido["faces"]} == {cg.DECLARADO_PELO_USUARIO}
    no_disco = arquivo.read_text(encoding="utf-8")
    for antigo in (*ng.CHAVES_DO_GABINETE, *ng.VALORES_DO_GABINETE):
        assert antigo not in no_disco
    assert json.loads(no_disco) == lido
    assert cg.ler_do_disco(str(arquivo)) == lido


def test_o_selo_de_o_usuario_existe_e_o_censo_nunca_o_grava():
    assert cg.DECLARADO_PELO_USUARIO in cg.SELOS
    selos = {fato["de_onde_sei"] for _, fato in _todos_os_fatos(censo_deste_ensaio())}
    assert cg.DECLARADO_PELO_USUARIO not in selos


def test_o_hub_da_mesa_nao_entra_no_gabinete():
    do_hub = tuple(_no("3-1", n) for n in range(1, 5)) + tuple(_no("3-1.1", n) for n in range(1, 5))
    com_hub = entradas_deste_ensaio() + do_hub
    assert len(com_hub) == 30
    assert len(cg.soquetes_de_raiz(com_hub)) == 22
    assert cg.censo_do_kernel(com_hub, MAXCHILD_DESTE_ENSAIO)["buracos"]["valor"] == 15


def test_o_buraco_3x_conta_uma_vez_so():
    kernel = cg.censo_do_kernel(entradas_deste_ensaio(), MAXCHILD_DESTE_ENSAIO)
    assert kernel["soquetes"]["valor"] == 22
    assert kernel["buracos"]["valor"] == 15
    assert kernel["buracos"]["valor"] < kernel["soquetes"]["valor"]


def test_as_duas_reguas_do_kernel_se_conferem():
    entradas = entradas_deste_ensaio()
    assert cg.censo_do_kernel(entradas, MAXCHILD_DESTE_ENSAIO)["reguas_concordam"] is True
    mentiroso = dict(MAXCHILD_DESTE_ENSAIO, usb1=4)
    torto = cg.censo_do_kernel(entradas, mentiroso)
    assert torto["reguas_concordam"] is False
    assert torto["soquetes"]["valor"] == 22 and torto["maxchild"]["valor"] == 16
    assert cg.censo_do_kernel(entradas, {})["reguas_concordam"] is None


def test_barramento_mudo_nao_vira_gabinete_sem_buracos():
    kernel = cg.censo_do_kernel((), {})
    assert kernel["soquetes"] == {"valor": None, "de_onde_sei": cg.NAO_RESPONDEU}
    assert kernel["buracos"] == {"valor": None, "de_onde_sei": cg.NAO_RESPONDEU}


def test_o_parser_le_os_cinco_campos_de_cada_conector():
    primeiro = cg.conectores_do_dmidecode(TABELA_8_DESTA_PLACA)[0]
    assert primeiro.designacao_externa == "J1500"
    assert primeiro.tipo_externo == "Access Bus (USB)"
    assert primeiro.tipo_de_porta == "USB 3.0"
    assert primeiro.e_usb is True and primeiro.externo is True


def test_usb_sai_do_tipo_e_nunca_da_designacao():
    serigrafia = cg.Conector(designacao_externa="USB1", tipo_externo="Mini Jack (headphones)")
    assert serigrafia.e_usb is False
    for rotulo in ("USB", "USB 3.0", "USB-C", "Access Bus (USB)", "USB Type-C Receptacle"):
        assert cg.Conector(tipo_de_porta=rotulo).e_usb is True


def test_conector_interno_nao_vira_buraco_do_gabinete():
    interno = _bloco(0x30, interna="F_USB1", tipo_interno="Access Bus (USB)", porta="USB")
    censo = censo_deste_ensaio(dmidecode=TABELA_8_DESTA_PLACA + "\n" + interno)
    conectores = censo["firmware"]["conectores"]
    assert len(conectores) == 6, "o cabeçote tem de FICAR gravado"
    assert conectores[-1]["externo"] is False and conectores[-1]["usb"] is True
    assert censo["firmware"]["conectores_usb"]["valor"] == 5, "e não pode CONTAR"


def test_bloco_de_outro_tipo_nao_confunde_o_parser():
    tipo_9 = (
        "Handle 0x0040, DMI type 9, 17 bytes\n"
        "System Slot Information\n"
        "\tDesignation: PCIEX16\n"
        "\tExternal Reference Designator: J9999\n"
        "\tPort Type: USB\n"
    )
    misturado = TABELA_8_DESTA_PLACA + "\n" + tipo_9
    conectores = cg.conectores_do_dmidecode(misturado)
    assert len(conectores) == 5
    assert "J9999" not in {c.designacao_externa for c in conectores}
    assert cg.blocos_da_tabela_8(misturado) == 18


def test_a_contagem_bruta_da_tabela_conta_o_gabarito_tambem():
    assert cg.blocos_da_tabela_8(TABELA_8_SO_DE_GABARITO) == 18
    assert cg.conectores_do_dmidecode(TABELA_8_SO_DE_GABARITO) == ()
    assert cg.blocos_da_tabela_8("") == 0


def test_a_tabela_existe_mesmo_sem_root_para_le_la():
    falso = ["8-0", "8-1", "8-2", "1-0", "4-0", "17-3"]
    assert cg.entradas_no_sysfs(raiz_dmi="/qualquer", listar=lambda _: falso) == 3
    assert cg.entradas_no_sysfs(raiz_dmi="/qualquer", listar=lambda _: []) == 0

    def _explode(_):
        raise OSError("sem /sys")

    assert cg.entradas_no_sysfs(raiz_dmi="/qualquer", listar=_explode) is None


def test_gabarito_de_fabricante_nao_vira_modelo():
    campos = {
        "board_vendor": "Gigabyte Technology Co., Ltd.",
        "board_name": "Default string",
        "bios_version": "F68a",
        "chassis_type": "3",
    }
    placa = cg.ler_a_placa(raiz_dmi_id="/x", ler=lambda c: campos[c.rsplit("/", 1)[-1]])
    assert placa["modelo"] == {"valor": None, "de_onde_sei": cg.NAO_RESPONDEU}
    assert placa["fabricante"]["valor"] == "Gigabyte Technology Co., Ltd."
    assert placa["movel"]["valor"] is False


@pytest.mark.parametrize(
    "tipo,movel",
    [("3", False), ("10", True), ("9", True), ("7", False), ("2", None), ("", None)],
)
def test_notebook_e_desktop_se_separam_e_o_resto_e_nao_sei(tipo, movel):
    campos = {"board_vendor": "X", "board_name": "Y", "bios_version": "Z", "chassis_type": tipo}
    placa = cg.ler_a_placa(raiz_dmi_id="/x", ler=lambda c: campos[c.rsplit("/", 1)[-1]])
    assert placa["movel"]["valor"] is movel


def test_gravar_e_atomico_e_nao_deixa_sobra(tmp_path):
    alvo = tmp_path / "estado" / cg.NOME_DO_ARQUIVO
    escrito = cg.gravar(censo_deste_ensaio(), str(alvo))
    assert escrito == str(alvo)
    assert json.loads(alvo.read_text(encoding="utf-8"))["versao_do_censo"] == cg.VERSAO_DO_CENSO
    assert not (tmp_path / "estado" / f"{cg.NOME_DO_ARQUIVO}.novo").exists()
    cg.gravar(censo_deste_ensaio(dmidecode=""), str(alvo))
    assert json.loads(alvo.read_text(encoding="utf-8"))["de_onde_sei"] == cg.NAO_RESPONDEU


def test_o_caminho_padrao_le_o_home_na_chamada(tmp_path):
    caminho = cg.caminho_padrao(home=str(tmp_path))
    assert caminho.startswith(str(tmp_path))
    assert caminho.endswith("/.local/state/hefesto-dualsense4unix/gabinete.json")
    fonte = (cg.__file__ or "").replace(".pyc", ".py")
    with open(fonte, encoding="utf-8") as arquivo:
        for numero, linha in enumerate(arquivo, 1):
            if re.match(r"^[A-Z_]+\s*=.*(expanduser|Path\.home|os\.environ)", linha):
                pytest.fail(f"censo_do_gabinete.py:{numero} lê o HOME na importação")


def test_o_resumo_diz_o_que_nao_soube():
    assert "DIVERGEM" in cg.resumo(censo_deste_ensaio())
    mudo = cg.resumo(censo_deste_ensaio(dmidecode=""))
    assert "não respondeu" in mudo and "DIVERGEM" not in mudo


def test_a_maquina_de_verdade_responde_sem_root():
    censo = cg.ler_o_gabinete(dmidecode="")
    assert censo["faces"] == []
    assert censo["de_onde_sei"] == cg.NAO_RESPONDEU
    kernel = censo["kernel"]
    if kernel["soquetes"]["valor"] is None:
        pytest.skip("sem /sys/bus/usb nesta máquina — a ausência é resposta")
    assert kernel["buracos"]["valor"] <= kernel["soquetes"]["valor"]
    assert kernel["buracos_de_encaixe"]["valor"] <= kernel["buracos"]["valor"]
    assert kernel["reguas_concordam"] is not False


def _todos_os_fatos(no, caminho=""):
    achados = []
    if isinstance(no, dict):
        if "valor" in no:
            assert "de_onde_sei" in no
            return [(caminho, no)]
        for chave, filho in no.items():
            achados += _todos_os_fatos(filho, f"{caminho}.{chave}" if caminho else str(chave))
    elif isinstance(no, list):
        for indice, filho in enumerate(no):
            achados += _todos_os_fatos(filho, f"{caminho}[{indice}]")
    return achados


_BARRAMENTOS = {"usb1": 480.0, "usb2": 10000.0, "usb3": 480.0, "usb4": 10000.0}


_PENDRIVE = "2-3"


def _aparelho(caminho: str, mbps: float = 5000.0, classe: str = "08") -> Aparelho:
    return Aparelho(
        no=f"/sys/{caminho}", nome_do_kernel=caminho, produto="Pendrive de prova",
        especie="Armazenamento", classe=classe, velocidade_mbps=mbps,
    )


def _censo(*aparelhos: Aparelho) -> Censo:
    return Censo(
        aparelhos=aparelhos,
        barramentos=tuple(
            Barramento(no=f"/sys/{nome}", nome_do_kernel=nome, velocidade_mbps=mbps)
            for nome, mbps in _BARRAMENTOS.items()),
    )


def _lidas(documento: MaquinaConfig, **plugados: str) -> tuple[NoDeEntrada, ...]:
    dentro = {"usb2-port3": _PENDRIVE, **plugados}
    nos = [no for porta in documento.mapa.portas.values() for no in porta.nos]
    lidas = []
    for no in dict.fromkeys([*nos, "usb2-port3"]):
        hub, _, numero = no.rpartition("-port")
        aparelho = dentro.get(no, "")
        lidas.append(NoDeEntrada(
            no=no, caminho_sysfs=f"/sys/{no}", hub=hub, numero=int(numero),
            estado="" if aparelho else "not attached", aparelho=aparelho,
            velocidade_mbps=_BARRAMENTOS.get(hub, 480.0)))
    return tuple(lidas)


def _arranjo(censo: Censo) -> dict[str, Any]:
    dado = arranjo_desta_maquina.arranjo(
        carregar=carregar_maquina, ler_o_barramento=lambda: censo,
        ler_o_serial=lambda _no: "")
    assert dado is not None
    return dado


def _usb(dado: dict[str, Any], numero: str) -> tuple[int, str]:
    usb = next(p["usb"] for f in dado["faces"] for p in f["portas"] if p["n"] == numero)
    return usb, dado["usbDe"][numero]


def _pendente(dado: dict[str, Any], caminho: str = _PENDRIVE) -> bool:
    lidos = dado["leituras"]["agora"]["caminho"].values()
    return caminho in lidos and caminho not in dado["mapa"].values()


@pytest.fixture()
def disco(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    alvo = gravar_o_arquivo_de_antes(tmp_path, _a_maquina_do_usuario())
    documento = carregar_maquina()
    monkeypatch.setattr(censo_do_barramento, "ler_o_barramento",
                        lambda: _censo(_aparelho(_PENDRIVE)))
    monkeypatch.setattr(mapa_das_portas, "serial_do_no", lambda _no: "")
    monkeypatch.setattr(ee, "_listar_as_entradas", lambda: _lidas(documento))
    return alvo


def test_o_pendrive_ensinado_na_2_e_lido_na_2(disco):
    com_ele = _censo(_aparelho(_PENDRIVE))
    antes = _arranjo(com_ele)
    assert _pendente(antes)
    def amarras() -> dict[str, str | None]:
        return {numero: porta.lugar for numero, porta in carregar_maquina().mapa.portas.items()}

    antes_das_amarras = amarras()
    documento = carregar_maquina()
    assert ee.ensinar_a_entrada("2", _PENDRIVE, lidas=_lidas(documento)).gravou
    porta = carregar_maquina().mapa.portas["2"]
    assert porta.nos == ["usb1-port3", "usb2-port3"]
    assert porta.caminho == "1-3"
    assert amarras() == antes_das_amarras

    depois = _arranjo(com_ele)
    assert not _pendente(depois)
    assert _usb(depois, "2") == (3, mapa_das_portas.USB_PELO_APARELHO)
    sem_ele = _arranjo(_censo())
    assert _usb(sem_ele, "2") == (3, mapa_das_portas.USB_PELA_PLACA)


def test_a_entrada_sem_caminho_ganha_o_do_lado_20():
    from dataclasses import replace

    from hefesto_dualsense4unix.integrations.lugar_declarado import Recibo

    dado = _a_maquina_do_usuario()
    dado["mapa"]["faces"][1]["portas"].append("16")
    documento = MaquinaConfig.model_validate(migrar_o_documento(dado))
    gravado: list[dict[str, Any]] = []

    def gravar(declaracao: Any) -> Recibo:
        gravado.append(json.loads(json.dumps(declaracao)))
        return Recibo(True)

    par = NoDeEntrada(no="usb1-port9", caminho_sysfs="/sys/usb1-port9", hub="usb1",
                      numero=9, par="usb2-port3", velocidade_mbps=480.0,
                      estado="not attached")
    lidas = (
        *(replace(e, par="usb1-port9") if e.no == "usb2-port3" else e
          for e in _lidas(documento)),
        par,
    )
    assert ee.ensinar_a_entrada("16", _PENDRIVE, maquina=documento, lidas=lidas,
                                gravar=gravar).gravou
    campos = gravado[-1]["mapa"]["portas"]["16"]
    assert sorted(campos["nos"]) == ["usb1-port9", "usb2-port3"]
    assert "caminho" not in campos
    assert PortaDeclarada(nos=campos["nos"]).caminho == "1-9"


@pytest.mark.parametrize(
    ("numero", "caminho", "plugados", "frase"),
    [
        ("99", _PENDRIVE, {}, ee.RECUSA_FORA_DO_MAPA),
        ("5.1", _PENDRIVE, {}, ee.RECUSA_FORA_DO_MAPA),
        ("2", "2-9", {}, ee.RECUSA_O_APARELHO_SAIU),
        ("2", "1-4", {"usb1-port4": "1-4"}, ee.RECUSA_O_APARELHO_JA_TEM_ENTRADA),
        ("2", _PENDRIVE, {"usb1-port3": "1-3"}, ee.RECUSA_A_ENTRADA_OCUPADA),
    ],
)
def test_as_recusas_dizem_a_frase_do_dono(disco, numero, caminho, plugados, frase):
    antes = disco.read_bytes()
    with pytest.raises(ValueError, match=frase):
        ee.ensinar_a_entrada(numero, caminho, lidas=_lidas(carregar_maquina(), **plugados))
    assert disco.read_bytes() == antes


def test_ligacoes_demais_recusa(disco):
    dado = _a_maquina_do_usuario()
    dado["mapa"]["portas"]["2"]["nos"] = ["usb1-port3", "usb1-port7", "usb1-port8",
                                          "usb1-port9"]
    documento = MaquinaConfig.model_validate(migrar_o_documento(dado))
    with pytest.raises(ValueError, match=ee.RECUSA_LIGACOES_DEMAIS):
        ee.ensinar_a_entrada("2", _PENDRIVE, maquina=documento, lidas=_lidas(documento),
                             gravar=lambda _d: pytest.fail("gravou além do teto"))


def test_o_gesto_grava_e_devolve_o_arranjo_relido(disco):
    from tests.conftest import exigir_gi_real

    exigir_gi_real("importa `interface.pacotes`, que carrega o GTK")
    from hefesto_dualsense4unix.interface import pacotes

    dono = pacotes.gesto_da_pagina(arranjo_desta_maquina.PAGINA, "entrada-ensinar")
    assert dono is not None
    volta = dono(None, {"entrada": "2", "caminho": _PENDRIVE}, None)
    assert "usb2-port3" in carregar_maquina().mapa.portas["2"].nos
    relido = volta[arranjo_desta_maquina.CHAVE_DEPOIS_DE_GRAVAR]
    assert not _pendente(relido)
    with pytest.raises(ValueError):
        dono(None, {"entrada": "2"}, None)


_LER = r"""
(function(){
  const plugs = {};
  for (const p of document.querySelectorAll('.plug[data-porta]')) {
    plugs[p.dataset.porta] = (p.dataset.gesto || '') + '|' + (p.dataset.caminho || '');
  }
  const painel = document.getElementById('painel');
  const chip = document.querySelector('#bandeja .chip[data-segurando]');
  const alocados = {};
  for (const c of document.querySelectorAll('#bandeja .chip[data-alocado]')) {
    alocados[c.dataset.ap] = c.querySelector('.num').textContent.trim();
  }
  return JSON.stringify({plugs: plugs, painel: painel ? painel.textContent : '',
                         segurando: chip ? chip.dataset.ap : null, alocados: alocados});
})()
"""


def _entregar(censo: Censo) -> str:
    return arranjo_desta_maquina.js_da_entrega(_arranjo(censo))


def test_o_clique_no_plugue_ensina_pelo_disco(disco):
    from tests.conftest import exigir_gi_real

    exigir_gi_real("importa `interface.pacotes`, que carrega o GTK")
    from hefesto_dualsense4unix.interface import pacotes

    hub = Aparelho(no="/sys/3-1", nome_do_kernel="3-1", produto="Hub de prova",
                   classe="09", velocidade_mbps=480.0, e_hub=True)
    com_ele = _censo(_aparelho(_PENDRIVE), hub)
    dado = _arranjo(com_ele)
    pendrive = next(i for i, c in dado["leituras"]["agora"]["caminho"].items()
                    if c == _PENDRIVE)
    respostas, mensagens = _na_pagina([
        _entregar(com_ele),
        _LER,
        _clicar(f'#bandeja .chip[data-ap="{pendrive}"]'),
        _LER,
        _clicar('.plug[data-porta="2"]'),
        _LER,
    ])
    solto, segurado, depois_do_clique = (json.loads(respostas[i]) for i in (1, 3, 5))
    assert "fora do mapa" in solto["painel"].lower()
    assert pendrive not in solto["alocados"]
    assert not any(v.startswith("entrada-ensinar") for v in solto["plugs"].values())
    assert segurado["segurando"] == pendrive
    assert segurado["plugs"]["2"] == f"entrada-ensinar|{_PENDRIVE}"
    assert (segurado["plugs"]["3"], segurado["plugs"]["9"]) == ("|", "|")
    assert depois_do_clique["segurando"] == pendrive and (
        pendrive not in depois_do_clique["alocados"])

    pedidos = [m for m in mensagens if m.get("gesto") == "entrada-ensinar"]
    assert [(m.get("entrada"), m.get("caminho")) for m in pedidos] == [("2", _PENDRIVE)]
    dono = pacotes.gesto_da_pagina(pedidos[0]["pagina"], "entrada-ensinar")
    assert dono is not None
    dono(None, pedidos[0], None)

    respostas, _ = _na_pagina([_entregar(com_ele), _LER])
    relida = json.loads(respostas[1])
    assert "fora do mapa" not in relida["painel"].lower()
    assert relida["alocados"].get(pendrive) == "2"


RAIZ = Path(__file__).resolve().parents[2]


SRC = RAIZ / "src" / "hefesto_dualsense4unix"


PAGINA = SRC / "interface" / "paginas" / "08-conexoes.html"


ULTIMA = "ultima"


PCI_A_C7 = "0000:0a:00.0"


PCI_B = "0000:0b:00.0"


BOOT_1 = {1: PCI_A_C7, 2: PCI_A_C7, 3: PCI_B, 4: PCI_B}


BOOT_2 = {1: PCI_B, 2: PCI_B, 3: PCI_A_C7, 4: PCI_A_C7}


RAPIDOS = frozenset({2, 4})


DUALSENSE = ("054c", "0ce6", ("03", "00", "00"))


TECLADO = ("258a", "010c", ("03", "01", "01"))


MOUSE = ("25a7", "fa07", ("03", "01", "02"))


CAMERA = ("046d", "0825", ("0e", "01", "00"))


DONGLE_BT = ("2357", "0604", ("e0", "01", "01"))


HUB = ("05e3", "0610", ("09", "00", "00"))


PORTAS_DO_RAIZ_20 = 6


PORTAS_DO_RAIZ_3X = 4


class Gabinete:
    def __init__(
        self,
        raiz: Path,
        barramentos: Mapping[int, str],
        *,
        encaixe: Mapping[str, str] | None = None,
        deslocamento: int = 0,
    ) -> None:
        self.raiz = raiz
        self.lista = raiz / "bus" / "usb" / "devices"
        self.lista.mkdir(parents=True)
        self.barramentos = dict(barramentos)
        self.encaixe = dict(encaixe or {})
        self._dirs: dict[str, Path] = {}
        self._nos: dict[str, Path] = {}
        for bus, pci in sorted(barramentos.items()):
            base = raiz / "devices" / "pci0000:00" / pci / f"usb{bus}"
            self._aparelho(
                base,
                f"usb{bus}",
                bus=bus,
                devpath="0",
                vid="1d6b",
                pid="0003" if bus in RAPIDOS else "0002",
                classe=("09", "00", "00"),
                interface=f"{bus}-0:1.0",
            )
            quantas = PORTAS_DO_RAIZ_3X if bus in RAPIDOS else PORTAS_DO_RAIZ_20
            self._portas(f"usb{bus}", base / f"{bus}-0:1.0", quantas)
        for bus in sorted(barramentos):
            if bus in RAPIDOS and bus - 1 in barramentos:
                for n in range(1, PORTAS_DO_RAIZ_3X + 1):
                    self._parear(f"usb{bus - 1}-port{n + deslocamento}", f"usb{bus}-port{n}")


    def _aparelho(
        self,
        caminho: Path,
        nome: str,
        *,
        bus: int,
        devpath: str,
        vid: str,
        pid: str,
        classe: tuple[str, str, str],
        interface: str,
    ) -> None:
        caminho.mkdir(parents=True)
        velocidade = "5000" if bus in RAPIDOS else ("480" if classe[0] == "09" else "12")
        for arquivo, valor in {
            "idVendor": vid,
            "idProduct": pid,
            "busnum": str(bus),
            "devpath": devpath,
            "bDeviceClass": "09" if classe[0] == "09" else "00",
            "speed": velocidade,
        }.items():
            (caminho / arquivo).write_text(valor + "\n", encoding="utf-8")
        interface_dir = caminho / interface
        interface_dir.mkdir()
        for arquivo, valor in zip(
            ("bInterfaceClass", "bInterfaceSubClass", "bInterfaceProtocol"),
            classe,
            strict=True,
        ):
            (interface_dir / arquivo).write_text(valor + "\n", encoding="utf-8")
        (self.lista / nome).symlink_to(caminho)
        (self.lista / interface).symlink_to(interface_dir)
        self._dirs[nome] = caminho

    def _portas(self, hub: str, interface_dir: Path, quantas: int) -> None:
        for n in range(1, quantas + 1):
            no = f"{hub}-port{n}"
            pasta = interface_dir / no
            pasta.mkdir()
            (pasta / "state").write_text("not attached\n", encoding="utf-8")
            (pasta / "connect_type").write_text(
                self.encaixe.get(no, "hotplug") + "\n", encoding="utf-8"
            )
            self._nos[no] = pasta

    def _parear(self, um: str, outro: str) -> None:
        (self._nos[um] / "peer").symlink_to(self._nos[outro])
        (self._nos[outro] / "peer").symlink_to(self._nos[um])

    def _no_do(self, bus: int, devpath: str) -> str:
        hub, _, degrau = devpath.rpartition(".")
        return f"{bus}-{hub}-port{degrau}" if hub else f"usb{bus}-port{devpath}"


    def plugar(self, bus: int, devpath: str, aparelho: tuple[Any, ...], *, portas: int = 0) -> str:
        vid, pid, classe = aparelho
        nome = f"{bus}-{devpath}"
        pai = (
            self._dirs[f"{bus}-{devpath.rsplit('.', 1)[0]}"]
            if "." in devpath
            else self._dirs[f"usb{bus}"]
        )
        self._aparelho(
            pai / nome,
            nome,
            bus=bus,
            devpath=devpath,
            vid=vid,
            pid=pid,
            classe=classe,
            interface=f"{nome}:1.0",
        )
        if portas:
            self._portas(nome, pai / nome / f"{nome}:1.0", portas)
            outro_lado = f"{bus - 1 if bus in RAPIDOS else bus + 1}-{devpath}"
            if outro_lado in self._dirs:
                for n in range(1, portas + 1):
                    self._parear(f"{outro_lado}-port{n}", f"{nome}-port{n}")
        no = self._nos[self._no_do(bus, devpath)]
        (no / "state").write_text("configured\n", encoding="utf-8")
        (no / "device").symlink_to(pai / nome)
        return nome

    def tirar(self, nome: str) -> None:
        for entrada in list(self.lista.iterdir()):
            base = entrada.name.split(":", 1)[0]
            if base == nome or base.startswith(nome + "."):
                entrada.unlink()
        shutil.rmtree(self._dirs.pop(nome))
        for outro in [n for n in self._dirs if n.startswith(nome + ".")]:
            self._dirs.pop(outro)
        for sob in [n for n in self._nos if n.startswith((nome + "-", nome + "."))]:
            self._nos.pop(sob)
        bus, _, devpath = nome.partition("-")
        buraco = self._nos[self._no_do(int(bus), devpath)]
        (buraco / "state").write_text("not attached\n", encoding="utf-8")
        (buraco / "device").unlink()


    def ler(self) -> Censo:
        return ler_o_barramento(raiz_usb=str(self.lista))

    def entradas(self) -> tuple[NoDeEntrada, ...]:
        return listar_entradas(raiz_usb=str(self.lista))


def _laco(gabinete: Gabinete, **extra: Any) -> ee.LacoDaEntrada:
    return ee.LacoDaEntrada(ler=gabinete.ler, entradas=gabinete.entradas, **extra)


@pytest.fixture()
def disco_c7(tmp_path: Path) -> Path:
    alvo = caminho_da_maquina()
    assert alvo.is_relative_to(tmp_path)
    return alvo


def _lugar(pci: str, devpath: str) -> str:
    return maquina.lugar_de(pci, devpath)


_TELA = re.compile(
    r'<div class="tela-nova" id="(mapear-entrada-a-entrada[^"]*)">(.*?)\n</div>', re.S
)


_BOTAO = re.compile(r'<(?:a|button) class="(?:btn[^"]*|tn-x)"[^>]*>(.*?)</(?:a|button)>', re.S)


_CONTADOR = re.compile(r'<span class="ce-cont"[^>]*>(.*)</span>$', re.M)


def _texto(fragmento: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragmento)).split())


def _as_tres_telas() -> dict[str, str]:
    telas = dict(_TELA.findall(PAGINA.read_text(encoding="utf-8")))
    assert len(telas) == 3
    return telas


def _botoes(tela: str) -> list[str]:
    return [_texto(rotulo) for rotulo in _BOTAO.findall(tela)]


GESTO_DO_BOTAO: dict[str, tuple[str, tuple[Any, ...]]] = {
    ee.FACE_FRENTE: ("responder", (ee.FACE_FRENTE,)),
    ee.FACE_ATRAS: ("responder", (ee.FACE_ATRAS,)),
    ee.FACE_HUB: ("responder", (ee.FACE_HUB,)),
    ee.FACE_ESCRIVANINHA: ("responder", (ee.FACE_ESCRIVANINHA,)),
    "Não sei onde fica": ("pular", ()),
    "Já chega por hoje": ("parar", ()),
    "Vou mostrar agora": ("levantar", ()),
    "Deixar para quando eu precisar": ("parar", ()),
    "Não alcanço": ("nao_alcanco", ()),
    "\N{MULTIPLICATION SIGN}": ("parar", ()),
}


@pytest.fixture()
def mesa_c7(tmp_path: Path) -> Gabinete:
    gabinete = Gabinete(tmp_path / "sys", BOOT_1)
    gabinete.plugar(1, "3", TECLADO)
    gabinete.plugar(3, "5", CAMERA)
    gabinete.plugar(3, "4", HUB, portas=4)
    gabinete.plugar(4, "4", HUB, portas=4)
    gabinete.plugar(3, "4.1", MOUSE)
    return gabinete


def test_a_fase_sentada_pergunta_o_que_esta_plugado_e_o_hub_leva_o_que_pende(mesa_c7, disco_c7):
    laco = _laco(mesa_c7)
    foto = laco.comecar()
    assert foto["estado"] == ee.SENTADA and foto["tela"] == ee.TELAS[ee.SENTADA]
    assert (foto["passo"], foto["total"]) == (1, 3)
    pergunta = foto["pergunta"]
    assert (pergunta["especie"], pergunta["caminho"]) == ("Teclado", "1-3")

    laco.responder(ee.FACE_FRENTE)
    foto = laco.estado()
    assert (foto["passo"], foto["total"]) == (2, 3)
    pergunta = foto["pergunta"]
    assert pergunta["caminho"] == "3-4" and pergunta["e_hub"] is True
    assert pergunta["pendentes"] == ["3-4.1"]

    gravacao = laco.responder(ee.FACE_HUB)
    assert gravacao.gravou and len(gravacao.entradas) == 2
    documento = carregar_maquina()
    hub, mouse = gravacao.entradas
    assert documento.mapa.portas[hub].caminho == "3-4"
    assert documento.mapa.portas[hub].nos == ["usb3-port4", "usb4-port4"]
    assert documento.mapa.portas[mouse].caminho == "3-4.1"
    assert maquina.entrada_do_lugar(documento, _lugar(PCI_B, "4")) == hub
    assert maquina.entrada_do_lugar(documento, _lugar(PCI_B, "4.1")) == mouse
    face_do_hub = next(f for f in documento.mapa.faces if f.nome == ee.FACE_HUB)
    assert face_do_hub.portas == [hub, mouse] and face_do_hub.alto is True

    foto = laco.estado()
    assert foto["pergunta"]["especie"] == "Câmera" and (foto["passo"], foto["total"]) == (3, 3)
    laco.responder(ee.FACE_ATRAS)
    foto = laco.estado()
    assert foto["estado"] == ee.FIM and foto["tela"] == ee.TELAS[ee.FIM]
    assert (foto["passo"], foto["total"]) == (None, None)
    assert foto["feitas"] == 4


def test_quem_ja_tem_lugar_para_tudo_abre_direto_no_fim(mesa_c7, disco_c7):
    laco = _laco(mesa_c7)
    laco.comecar()
    while laco.estado()["estado"] == ee.SENTADA:
        laco.responder(ee.FACE_FRENTE)
    assert _laco(mesa_c7).comecar()["estado"] == ee.FIM


def test_nao_sei_onde_fica_pula_sem_gravar_e_sem_perguntar_de_novo(mesa_c7, disco_c7):
    laco = _laco(mesa_c7)
    laco.comecar()
    foto = laco.pular()
    assert (foto["passo"], foto["total"]) == (2, 3)
    assert laco.olhar()["pergunta"]["caminho"] == "3-4"
    assert not disco_c7.exists()


def test_a_pergunta_da_vez_nao_muda_quando_chega_aparelho_e_o_que_sai_sai(mesa_c7, disco_c7):
    laco = _laco(mesa_c7)
    laco.comecar()
    mesa_c7.plugar(1, "1", DUALSENSE)
    foto = laco.olhar()
    assert foto["pergunta"]["caminho"] == "1-3" and foto["total"] == 4
    mesa_c7.tirar("3-5")
    assert laco.olhar()["total"] == 3
    mesa_c7.tirar("1-3")
    with pytest.raises(RuntimeError):
        laco.responder(ee.FACE_FRENTE)
    assert laco.estado()["pergunta"]["caminho"] == "3-4"
    assert not disco_c7.exists()


def test_o_atalho_do_cartao_poe_a_pergunta_dele_primeiro(mesa_c7, disco_c7):
    laco = _laco(mesa_c7)
    foto = laco.comecar(_lugar(PCI_B, "4.1"))
    assert foto["pergunta"]["caminho"] == "3-4"


@pytest.fixture()
def vazia(tmp_path: Path) -> Gabinete:
    return Gabinete(
        tmp_path / "sys",
        BOOT_1,
        encaixe={"usb3-port5": "hardwired", "usb3-port6": "hardwired"},
    )


def _em_pe(gabinete: Gabinete, **extra: Any) -> ee.LacoDaEntrada:
    laco = _laco(gabinete, **extra)
    assert laco.comecar()["estado"] == ee.FIM
    foto = laco.levantar()
    assert foto["estado"] == ee.EM_PE
    return laco


def test_a_fase_em_pe_conta_as_vazias_e_grava_atras_do_gabinete(vazia, disco_c7):
    laco = _em_pe(vazia)
    foto = laco.estado()
    assert foto["tela"] == ee.TELAS[ee.EM_PE] and foto["face"] == ee.FACE_ATRAS
    assert (foto["passo"], foto["total"]) == (1, 12)

    ds = vazia.plugar(1, "2", DUALSENSE)
    foto = laco.olhar()
    assert (foto["passo"], foto["total"]) == (2, 12)
    ultima = foto[ULTIMA]
    assert ultima["gravou"] and ultima["face"] == ee.FACE_ATRAS
    documento = carregar_maquina()
    numero = ultima["entrada"]
    assert documento.mapa.portas[numero].nos == ["usb1-port2", "usb2-port2"]
    assert maquina.entrada_do_lugar(documento, _lugar(PCI_A_C7, "2")) == numero
    assert [f.nome for f in documento.mapa.faces] == [ee.FACE_ATRAS]

    vazia.tirar(ds)
    assert laco.olhar()["total"] == 12


def test_a_entrada_aprendida_de_pe_e_conhecida_pelo_lugar_noutro_boot(tmp_path, disco_c7):
    boot = Gabinete(tmp_path / "boot1", BOOT_1)
    laco = _em_pe(boot)
    boot.plugar(1, "2", DUALSENSE)
    numero = laco.olhar()[ULTIMA]["entrada"]
    assert carregar_maquina().mapa.portas[numero].nos == ["usb1-port2", "usb2-port2"]

    depois = Gabinete(tmp_path / "boot2", BOOT_2)
    novo = _em_pe(depois)
    assert novo.estado()["total"] == 11
    depois.plugar(3, "2", DUALSENSE)
    assert novo.olhar()[ULTIMA] is None
    depois.tirar("3-2")
    novo.olhar()
    depois.plugar(1, "2", DUALSENSE)
    foto = novo.olhar()
    assert foto[ULTIMA] is not None and foto[ULTIMA]["gravou"]
    assert foto[ULTIMA]["lugar"] == _lugar(PCI_B, "2")


def test_nao_alcanco_tira_da_conta_de_vez(vazia, disco_c7):
    laco = _em_pe(vazia)
    foto = laco.nao_alcanco()
    assert (foto["passo"], foto["total"]) == (1, 11)
    fora = carregar_maquina().mapa.fora
    assert _lugar(PCI_B, "5") in fora

    amanha = _em_pe(vazia)
    assert amanha.estado()["total"] == 11

    vazia.plugar(3, "5", DUALSENSE)
    foto = amanha.olhar()
    assert foto[ULTIMA]["gravou"]
    documento = carregar_maquina()
    assert _lugar(PCI_B, "5") not in documento.mapa.fora
    assert maquina.entrada_do_lugar(documento, _lugar(PCI_B, "5")) == foto[ULTIMA]["entrada"]


def test_o_buraco_usb3_da_raiz_que_numera_diferente_tem_o_lugar_do_lado_20(tmp_path, disco_c7):
    deslocada = Gabinete(
        tmp_path / "sys",
        BOOT_1,
        encaixe={"usb1-port3": "hardwired", "usb2-port1": "hardwired"},
        deslocamento=2,
    )
    laco = _em_pe(deslocada)
    total = laco.estado()["total"]
    ds = deslocada.plugar(1, "4", DUALSENSE)
    foto = laco.olhar()
    assert foto[ULTIMA]["gravou"] and foto[ULTIMA]["lugar"] == _lugar(PCI_A_C7, "4")
    deslocada.tirar(ds)
    assert laco.olhar()["total"] == total

    foto = laco.nao_alcanco()
    assert foto[ULTIMA]["gravou"], foto[ULTIMA]
    assert _lugar(PCI_A_C7, "3") in carregar_maquina().mapa.fora
    assert _em_pe(deslocada).estado()["total"] == total - 2


def test_o_contador_em_pe_e_refeito_pela_leitura_de_agora(vazia, disco_c7):
    laco = _em_pe(vazia)
    teclado = vazia.plugar(1, "5", TECLADO)
    assert laco.olhar()["total"] == 11
    vazia.tirar(teclado)
    assert laco.olhar()["total"] == 12
    assert laco.pular()["total"] == 11
    assert not disco_c7.exists()


def test_o_tique_que_nao_leu_nao_anda_o_laco(mesa_c7, tmp_path, disco_c7):
    cego = {"cego": False}

    def ler() -> Censo:
        return Censo() if cego["cego"] else mesa_c7.ler()

    laco = ee.LacoDaEntrada(ler=ler, entradas=mesa_c7.entradas)
    antes = laco.comecar()
    cego["cego"] = True
    depois = laco.olhar()
    assert depois["estado"] == ee.SENTADA
    assert depois["pergunta"] == antes["pergunta"]
    with pytest.raises(RuntimeError):
        laco.responder(ee.FACE_FRENTE)
    assert laco.estado()["pergunta"] == antes["pergunta"]
    assert not disco_c7.exists()

    vazia = Gabinete(tmp_path / "vazia", BOOT_1)
    sem_nos = {"sem": False}

    def entradas() -> tuple[NoDeEntrada, ...]:
        return () if sem_nos["sem"] else vazia.entradas()

    def ler_em_pe() -> Censo:
        return Censo() if cego["cego"] else vazia.ler()

    cego["cego"] = False
    em_pe = ee.LacoDaEntrada(ler=ler_em_pe, entradas=entradas)
    em_pe.comecar()
    em_pe.levantar()
    ds = vazia.plugar(1, "2", DUALSENSE)
    assert em_pe.olhar()[ULTIMA]["gravou"]
    vazia.tirar(ds)
    foto = em_pe.olhar()
    sem_nos["sem"] = True
    assert em_pe.olhar()["estado"] == ee.EM_PE
    sem_nos["sem"] = False
    cego["cego"] = True
    assert em_pe.olhar()["total"] == foto["total"]
    cego["cego"] = False
    assert em_pe.olhar()["total"] == foto["total"]


def test_ja_chega_por_hoje_fecha_em_qualquer_fase(mesa_c7, disco_c7):
    laco = _laco(mesa_c7)
    for fase in (ee.SENTADA, ee.FIM, ee.EM_PE):
        laco.comecar()
        if fase != ee.SENTADA:
            while laco.estado()["estado"] == ee.SENTADA:
                laco.pular()
        if fase == ee.EM_PE:
            laco.levantar()
        assert laco.estado()["estado"] == fase
        laco.parar()
        assert laco.estado() == {
            "estado": ee.PARADO,
            "tela": None,
            "passo": None,
            "total": None,
            "pergunta": None,
            "face": None,
            "feitas": 0,
            "gravou": None,
            ULTIMA: None,
        }
    with pytest.raises(RuntimeError):
        laco.levantar()
    json.dumps(laco.comecar())


def _clicar_c7(laco: ee.LacoDaEntrada, rotulo: str) -> Any:
    gesto, argumentos = GESTO_DO_BOTAO[rotulo]
    return getattr(laco, gesto)(*argumentos)


def test_as_tres_telas_clicadas_cada_botao_chega_ao_motor(tmp_path, disco_c7, monkeypatch):
    radio = rm.RadioDeMentira()
    vivo = bd.DonoVivo(radio, lugares=lambda: {})
    assert vivo.ligar()
    monkeypatch.setattr(bd, "dono", lambda: vivo)
    chamadas, escritas = len(radio.chamadas), len(radio.escritas)

    telas = _as_tres_telas()
    gabinete = Gabinete(tmp_path / "sys", BOOT_1)
    gabinete.plugar(1, "3", TECLADO)
    gabinete.plugar(3, "5", CAMERA)
    gabinete.plugar(1, "4", DONGLE_BT)
    laco = _laco(gabinete)

    sentada = _botoes(telas[ee.TELAS[ee.SENTADA]])
    contador = _CONTADOR.search(telas[ee.TELAS[ee.SENTADA]])
    assert contador is not None and _texto(contador.group(1)).endswith("sem sair da cadeira")
    for rotulo in sentada:
        foto = laco.comecar()
        antes = foto["passo"], foto["total"], foto["feitas"]
        resposta = _clicar_c7(laco, rotulo)
        depois = laco.estado()
        if rotulo in ee.FACES:
            assert resposta.gravou and depois["feitas"] == antes[2] + 1
            laco.parar()
            disco_c7.unlink()
        elif GESTO_DO_BOTAO[rotulo][0] == "pular":
            assert depois["passo"] == antes[0] + 1
        else:
            assert depois["estado"] == ee.PARADO

    fim = _botoes(telas[ee.TELAS[ee.FIM]])
    for rotulo in fim:
        laco.comecar()
        while laco.estado()["estado"] == ee.SENTADA:
            laco.pular()
        assert laco.estado()["tela"] == ee.TELAS[ee.FIM]
        _clicar_c7(laco, rotulo)
        esperado = ee.EM_PE if rotulo == "Vou mostrar agora" else ee.PARADO
        if GESTO_DO_BOTAO[rotulo][0] == "pular":
            esperado = ee.FIM
        assert laco.estado()["estado"] == esperado

    em_pe = _botoes(telas[ee.TELAS[ee.EM_PE]])
    for rotulo in em_pe:
        laco.comecar()
        while laco.estado()["estado"] == ee.SENTADA:
            laco.pular()
        foto = laco.levantar()
        assert foto["tela"] == ee.TELAS[ee.EM_PE]
        _clicar_c7(laco, rotulo)
        depois = laco.estado()
        if GESTO_DO_BOTAO[rotulo][0] in ("nao_alcanco", "pular"):
            assert depois["total"] == foto["total"] - 1 and depois["passo"] == foto["passo"]
        else:
            assert depois["estado"] == ee.PARADO

    assert radio.escritas[escritas:] == []
    assert radio.chamadas[chamadas:] == []


def test_so_o_dualsense_marca_uma_porta(vazia, disco_c7):
    laco = _em_pe(vazia)
    dongle = vazia.plugar(1, "2", DONGLE_BT)
    foto = laco.olhar()
    assert foto[ULTIMA] is None and not disco_c7.exists()
    vazia.tirar(dongle)
    laco.olhar()
    vazia.plugar(1, "2", DUALSENSE)
    assert laco.olhar()[ULTIMA]["gravou"]


def test_a_re_enumeracao_do_dongle_nao_vira_a_porta_que_o_usuario_plugou(tmp_path, disco_c7):
    gabinete = Gabinete(tmp_path / "sys", BOOT_1)
    dongle = gabinete.plugar(3, "1", DONGLE_BT)
    laco = _laco(gabinete)
    laco.comecar()
    laco.pular()
    laco.levantar()
    gabinete.tirar(dongle)
    laco.olhar()
    gabinete.plugar(3, "1", DONGLE_BT)
    assert laco.olhar()[ULTIMA] is None
    assert not disco_c7.exists()


def _documento_de_antes(caminho_no_mapa: str, testemunha: str | None) -> MaquinaConfig:
    amarra: dict[str, Any] = {"entrada": "1"}
    if testemunha is not None:
        amarra["caminho"] = testemunha
    return MaquinaConfig.model_validate(
        maquina.migrar_o_documento(
            {
                "mapa": {
                    "faces": [{"nome": ee.FACE_ATRAS, "portas": ["1"]}],
                    "portas": {"1": {"caminho": caminho_no_mapa}},
                },
                "lugares": {_lugar(PCI_B, "4"): amarra},
            }
        )
    )


def test_a_amarra_confere_o_id_path_inteiro_e_nao_so_o_devpath():
    lugar = _lugar(PCI_B, "4")
    movido = _documento_de_antes("1-4", testemunha="3-4")
    assert maquina.entrada_do_lugar(movido, lugar) is None
    sem_testemunha = _documento_de_antes("1-4", testemunha=None)
    assert maquina.entrada_do_lugar(sem_testemunha, lugar) is None

    intacto = _documento_de_antes("3-4", testemunha="3-4")
    assert maquina.entrada_do_lugar(intacto, lugar) == "1"
    porta = intacto.mapa.portas["1"]
    assert maquina.caminho_da_porta(porta, BOOT_1) == "3-4"
    assert maquina.caminho_da_porta(porta, BOOT_2) == "1-4"


def test_o_motor_grava_a_testemunha_e_o_nome_sobrevive_ao_boot_que_troca_os_barramentos(
    tmp_path, disco_c7
):
    boot = Gabinete(tmp_path / "boot1", BOOT_1)
    boot.plugar(3, "4", DUALSENSE)
    laco = _laco(boot)
    laco.comecar()
    numero = laco.responder(ee.FACE_ATRAS).entrada
    assert carregar_maquina().mapa.portas[numero].lugar == _lugar(PCI_B, "4")

    depois = Gabinete(tmp_path / "boot2", BOOT_2)
    depois.plugar(1, "4", DUALSENSE)
    novo = _laco(depois)
    foto = novo.comecar()
    assert foto["estado"] == ee.FIM
    assert ee.nome_do_lugar(_lugar(PCI_B, "4"), controladores=BOOT_2) == f"Entrada {numero}"
    assert ee.nome_do_lugar(_lugar(PCI_A_C7, "4"), controladores=BOOT_2) is None


def test_a_grafia_do_lugar_responde_sem_pydantic_na_chamada():
    codigo = (
        "import sys\n"
        "sys.modules['pydantic'] = None\n"
        "from hefesto_dualsense4unix.integrations import bluez_dbus, mesa_de_radio\n"
        f"print(bluez_dbus.lugar_de({PCI_B!r}, '4.1.4'))\n"
        f"a = mesa_de_radio.Adaptador('hci9', no='x', busnum=3, devpath='1',"
        f" controlador_pci={PCI_A_C7!r})\n"
        "print(a.lugar)\n"
        "print('pydantic' in sys.modules and sys.modules['pydantic'] is not None)\n"
    )
    ambiente = dict(os.environ)
    ambiente["PYTHONPATH"] = str(RAIZ / "src")
    feito = subprocess.run(
        [sys.executable, "-c", codigo],
        capture_output=True,
        text=True,
        env=ambiente,
        timeout=60,
        check=False,
    )
    assert feito.returncode == 0
    assert feito.stdout.split() == [
        f"pci-{PCI_B}-usb-0:4.1.4",
        f"pci-{PCI_A_C7}-usb-0:1",
        "False",
    ]


def test_dar_nome_ao_adaptador_so_grava_o_nome_no_maquina_json(disco_c7):
    assert list(ee.dar_nome_ao_adaptador.__kwdefaults__ or {}) == ["gravar"]


def test_o_nome_do_adaptador_mora_no_endereco_e_nao_toca_a_entrada(disco_c7):
    lugar = _lugar(PCI_A_C7, "3")
    maquina.gravar_maquina({"mapa": {"portas": {"15": {"lugar": lugar, "nome": "Sofá"}}}})
    feito = ee.dar_nome_ao_adaptador("AA:BB:CC:00:00:01", " Meio ")
    assert feito == ee.NomeDado("aabbcc000001", "Meio", True)
    documento = carregar_maquina()
    assert documento.adaptadores["aabbcc000001"].nome == "Meio"
    assert documento.mapa.portas["15"].nome == "Sofá"


SCRIPT = RAIZ / "scripts" / "bt_active_mode.sh"


ADAPTADORES = {"hci0": "AA:BB:CC:00:00:01", "hci1": "AA:BB:CC:00:00:02"}


ID_PATH = {"hci0": _lugar(PCI_B, "4.1.4"), "hci1": _lugar(PCI_A_C7, "3")}


def _executavel(caminho: Path, corpo: str) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text("#!/usr/bin/env bash\n" + corpo, encoding="utf-8")
    caminho.chmod(caminho.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)


class Ensaio:
    def __init__(
        self,
        tmp: Path,
        *,
        alias: Mapping[str, str],
        adaptadores: Mapping[str, str] | None = None,
        lugares: Mapping[str, Any] | None = None,
    ) -> None:
        self.tmp = tmp
        self.fakes = tmp / "fakes"
        self.escritas = tmp / "set-property.tsv"
        self.sys_bt = tmp / "sys-class-bluetooth"
        self.lib = tmp / "var-lib-bluetooth"
        self.lib.mkdir(parents=True)
        self.json = tmp / "casa" / "maquina.json"
        self.json.parent.mkdir(parents=True)
        declarados = {
            ADAPTADORES[hci].replace(":", "").lower(): {"nome": nome}
            for hci, nome in (adaptadores or {}).items()
        }
        self.json.write_text(
            json.dumps({"version": 1, "lugares": lugares or {}, "adaptadores": declarados}),
            encoding="utf-8",
        )
        for hci in ADAPTADORES:
            interface = self.sys_bt / "usb" / f"{hci}-usb" / f"{hci}-usb:1.0"
            (interface / "bluetooth" / hci).mkdir(parents=True)
            (self.sys_bt / hci).symlink_to(interface / "bluetooth" / hci)
            (interface / "bluetooth" / hci / "device").symlink_to(interface)
        mapa = " ".join(f'["{self.sys_bt}/usb/{h}-usb"]="{v}"' for h, v in ID_PATH.items())
        _executavel(
            self.fakes / "udevadm",
            f"declare -A ID=({mapa})\n"
            'alvo=""; while [[ $# -gt 0 ]]; do [[ "$1" == "-p" ]] && alvo="$2"; shift; done\n'
            'alvo="$(readlink -f "${alvo}")"\n'
            '[[ -n "${ID[$alvo]:-}" ]] && printf \'ID_PATH=%s\\n\' "${ID[$alvo]}"\n'
            "exit 0\n",
        )
        _executavel(self.fakes / "id", "echo 0\n")
        impressor = escrever_impressor(self.fakes)
        dos_alias = " ".join(f'["/org/bluez/{h}"]="{a}"' for h, a in alias.items())
        endereco = " ".join(f'["/org/bluez/{h}"]="{e}"' for h, e in ADAPTADORES.items())
        _executavel(
            self.fakes / "busctl",
            f"declare -A ALIAS=({dos_alias})\ndeclare -A ENDERECO=({endereco})\n"
            + f"""
case "$1" in
  tree) printf '%s\\n' /org/bluez/hci0 /org/bluez/hci1 ;;
  get-property)
    case "$5" in
      Alias)   python3 '{impressor}' "${{ALIAS[$3]:-}}" "$@" ;;
      Address) python3 '{impressor}' "${{ENDERECO[$3]:-}}" "$@" ;;
    esac ;;
  set-property) printf '%s\\t%s\\n' "$3" "$7" >> '{self.escritas}' ;;
esac
exit 0
""",
        )
        _executavel(self.fakes / "hciconfig", "exit 0\n")
        _executavel(self.fakes / "hcitool", "exit 0\n")
        self.getent = tmp / "getent.log"
        _executavel(self.fakes / "getent", f"echo \"$*\" >> '{self.getent}'\nexit 0\n")

    def rodar(self, **extra: str | None) -> subprocess.CompletedProcess[str]:
        ambiente: dict[str, str | None] = {
            "PATH": ":".join([str(self.fakes), "/usr/bin", "/bin"]),
            "HOME": str(self.tmp),
            "LANG": os.environ.get("LANG", "pt_BR.UTF-8"),
            "HEFESTO_SYS_BLUETOOTH": str(self.sys_bt),
            "HEFESTO_BT_LIB": str(self.lib),
            "HEFESTO_BT_LOG_DEST": str(self.tmp / "diario.log"),
            "HEFESTO_MAQUINA_JSON": str(self.json),
            **extra,
        }
        return subprocess.run(
            ["bash", str(SCRIPT), "--quiet"],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
            env={k: v for k, v in ambiente.items() if v is not None},
        )

    def aliases_escritos(self) -> dict[str, str]:
        if not self.escritas.exists():
            return {}
        return {
            caminho.rsplit("/", 1)[-1]: valor
            for caminho, _, valor in (
                linha.partition("\t")
                for linha in self.escritas.read_text(encoding="utf-8").splitlines()
                if linha.strip()
            )
        }


def test_o_nome_do_adaptador_chega_ao_alias_pelo_script(tmp_path):
    banca = Ensaio(
        tmp_path, alias={"hci0": "Sala", "hci1": "Quarto"}, adaptadores={"hci0": "Sofá"}
    )
    feito = banca.rodar()
    assert feito.returncode == 0
    assert banca.aliases_escritos() == {"hci0": "Sofá"}


def test_o_nome_da_entrada_nao_chega_ao_adaptador(tmp_path):
    banca = Ensaio(
        tmp_path,
        alias={"hci0": "Sala", "hci1": "Quarto"},
        lugares={ID_PATH["hci0"]: {"entrada": "15", "nome": "15"}},
    )
    feito = banca.rodar()
    assert feito.returncode == 0
    assert banca.aliases_escritos() == {}


def test_o_nome_do_lugar_leva_o_prefixo_onde_a_linhagem_mora(tmp_path):
    banca = Ensaio(
        tmp_path,
        alias={"hci0": "Sala", "hci1": "Quarto"},
        adaptadores={"hci1": "Quarto novo"},
    )
    bond = banca.lib / ADAPTADORES["hci1"] / "AA:BB:CC:00:00:53"
    bond.mkdir(parents=True)
    (bond / "info").write_text("[General]\nName=Pro Controller\n", encoding="utf-8")
    assert banca.rodar().returncode == 0
    assert banca.aliases_escritos() == {"hci1": "Nintendo Quarto novo"}


def test_o_script_nao_reescreve_o_nome_que_ja_esta_la(tmp_path):
    banca = Ensaio(
        tmp_path,
        alias={"hci0": "Sofá", "hci1": "Quarto"},
        adaptadores={"hci0": "Sofá"},
    )
    assert banca.rodar().returncode == 0
    assert banca.aliases_escritos() == {}


def test_sob_sudo_o_gancho_do_maquina_json_morre(tmp_path):
    prologo, marca, _ = SCRIPT.read_text(encoding="utf-8").partition("\nSYS_BLUETOOTH=")
    assert marca and "SUDO_UID" in prologo
    sonda = prologo + '\nprintf "%s" "${HEFESTO_MAQUINA_JSON-morto}"\n'
    ambiente = {
        "PATH": "/usr/bin:/bin",
        "HEFESTO_MAQUINA_JSON": str(tmp_path / "maquina.json"),
    }

    def rodar(**extra: str) -> str:
        feito = subprocess.run(
            ["bash", "-c", sonda],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
            env={**ambiente, **extra},
        )
        assert feito.returncode == 0
        return feito.stdout

    assert rodar(SUDO_UID="1000") == "morto"
    assert rodar(SUDO_USER="fulano") == "morto"
    assert rodar() == str(tmp_path / "maquina.json")


def test_sob_a_suite_o_script_nao_le_o_maquina_json_do_usuario(tmp_path):
    banca = Ensaio(
        tmp_path,
        alias={"hci0": "Sala", "hci1": "Quarto"},
        adaptadores={"hci0": "Sofá"},
    )
    feito = banca.rodar(HEFESTO_MAQUINA_JSON=None)
    assert feito.returncode == 0
    assert not banca.getent.exists()
    assert banca.aliases_escritos() == {}


MAC_DE_MENTIRA = "AA:BB:CC:00:00:FF"


def _ensaio_do_radio(tmp_path: Path, valor: str | None, *, com_conf: bool) -> dict:
    parametro = tmp_path / "enable_autosuspend"
    if valor is not None:
        parametro.write_text(valor + "\n", encoding="utf-8")
    conf = tmp_path / "hefesto-btusb-no-autosuspend.conf"
    if com_conf:
        conf.write_text("options btusb enable_autosuspend=0\n", encoding="utf-8")
    return {
        "parametro": parametro,
        "conf": conf,
        "bluetooth": tmp_path / "sem-bluetooth",
    }


def _porta(raiz: Path, nome: str, controle: str) -> None:
    no = raiz / nome
    (no / "power").mkdir(parents=True)
    (no / "power" / "control").write_text(controle + "\n", encoding="utf-8")
    (no / "idVendor").write_text("054c\n", encoding="utf-8")


def test_energia_do_radio_fica_certa_com_o_autosuspend_desligado(tmp_path):
    item = energia_do_radio(**_ensaio_do_radio(tmp_path, "N", com_conf=True))

    assert item.estado == ESTADO_CERTO
    assert item.cura is None


def test_energia_do_radio_pede_atencao_sem_a_regra_no_lugar(tmp_path):
    item = energia_do_radio(**_ensaio_do_radio(tmp_path, "Y", com_conf=False))

    assert item.estado == ESTADO_ATENCAO
    assert item.cura is not None
    assert "sudo" not in (item.cura + item.porque).lower()


def test_energia_do_radio_avisa_que_a_regra_so_vale_no_proximo_encaixe(tmp_path):
    item = energia_do_radio(**_ensaio_do_radio(tmp_path, "Y", com_conf=True))

    assert item.estado == ESTADO_ATENCAO
    assert "encaixe" in (item.cura or "")


def test_energia_do_radio_nao_sabe_sem_adaptador_ligado(tmp_path):
    item = energia_do_radio(**_ensaio_do_radio(tmp_path, None, com_conf=True))

    assert item.estado == ESTADO_NAO_SEI


def test_energia_das_portas_fica_certa_com_todas_em_on(tmp_path):
    _porta(tmp_path, "1-1", "on")
    _porta(tmp_path, "1-2", "on")

    item = energia_das_portas(raiz=tmp_path)

    assert item.estado == ESTADO_CERTO
    assert "2" in item.porque


def test_energia_das_portas_pede_atencao_com_uma_em_auto(tmp_path):
    _porta(tmp_path, "1-1", "on")
    _porta(tmp_path, "1-2", "auto")

    item = energia_das_portas(raiz=tmp_path)

    assert item.estado == ESTADO_ATENCAO
    assert "054c" not in item.porque
    assert "1-2" not in item.porque


def _adaptador_num_notebook(raiz: Path) -> Path:
    bateria = raiz / "class" / "power_supply" / "BAT1"
    bateria.mkdir(parents=True)
    (bateria / "type").write_text("Battery\n", encoding="utf-8")
    portas = raiz / "bus" / "usb" / "devices"
    _porta(portas, "1-4", "auto")
    (portas / "1-4" / "idVendor").write_text("8087\n", encoding="utf-8")
    (portas / "1-4" / "bDeviceClass").write_text("e0\n", encoding="utf-8")
    return portas


def test_o_exame_cobra_o_adaptador_que_dorme_tambem_no_notebook(tmp_path, monkeypatch):
    from hefesto_dualsense4unix.integrations import bateria_do_computador

    monkeypatch.setattr(bateria_do_computador, "tem_bateria", lambda *_a: True)
    assert energia_das_portas(raiz=_adaptador_num_notebook(tmp_path)).estado == ESTADO_ATENCAO
    radio = energia_do_radio(**_ensaio_do_radio(tmp_path, "Y", com_conf=False))
    assert radio.estado == ESTADO_ATENCAO


def test_o_doctor_cobra_o_adaptador_que_dorme_tambem_no_notebook(tmp_path):
    _adaptador_num_notebook(tmp_path)
    parametro = tmp_path / "enable_autosuspend"
    parametro.write_text("Y\n", encoding="utf-8")
    texto = DOCTOR.read_text(encoding="utf-8")
    funcoes = "".join(
        re.search(rf"^{nome}\(\) \{{\n.*?^\}}\n", texto, re.S | re.M).group(0)
        for nome in ("_doctor_tem_bateria", "_doctor_a_casa_acorda", "_doctor_no_usb",
                     "_doctor_radio_fora_do_usb", "check_usb_power_devices", "check_btusb_autosuspend"))
    roteiro = ("pass() { echo \"ok: $*\"; }; info() { echo \"info: $*\"; }; warn() { echo \"aviso: $*\"; }\n"
               "conselho_de_instalacao() { :; }; so_no_checkout() { :; }\n"
               '_USB_VENDORES_DE_CONTROLE=" 054c "\n'
               f"{funcoes}check_usb_power_devices\ncheck_btusb_autosuspend\n")
    dito = subprocess.run(
        ["bash", "-c", roteiro], capture_output=True, text=True, check=True, timeout=30,
        env={"PATH": os.environ["PATH"], "HEFESTO_DOCTOR_SYS": str(tmp_path),
             "HEFESTO_DOCTOR_BTUSB_PARAM": str(parametro),
             "HEFESTO_DOCTOR_BTUSB_CONF": str(tmp_path / "sem-conf")}).stdout.splitlines()
    assert [linha.split(":")[0] for linha in dito] == ["aviso", "aviso"], dito
    assert "1-4" in dito[0] and "btusb com autosuspend LIGADO" in dito[1]


def test_energia_das_portas_nao_sabe_sem_porta_legivel(tmp_path):
    item = energia_das_portas(raiz=tmp_path / "nao-existe")

    assert item.estado == ESTADO_NAO_SEI


def test_energia_das_portas_ignora_interface_usb(tmp_path):
    _porta(tmp_path, "1-1", "on")
    interface = tmp_path / "1-1:1.0" / "power"
    interface.mkdir(parents=True)
    (interface / "control").write_text("auto\n", encoding="utf-8")

    item = energia_das_portas(raiz=tmp_path)

    assert item.estado == ESTADO_CERTO
    assert "1 portas" in item.porque or "das 1" in item.porque


def test_suporte_ao_controle_le_o_modulo_carregado(tmp_path):
    modulos = tmp_path / "modules"
    modulos.write_text(
        "hid_sony 40960 0 - Live 0x0000\nhid_playstation 45056 0 - Live 0x0000\n",
        encoding="utf-8",
    )

    item = suporte_ao_controle(
        modulos=modulos, diretorio_do_modulo=tmp_path / "nao-existe"
    )

    assert item.estado == ESTADO_CERTO


def test_suporte_ao_controle_aceita_o_kernel_com_o_driver_embutido(tmp_path):
    embutido = tmp_path / "hid_playstation"
    embutido.mkdir()

    item = suporte_ao_controle(
        modulos=tmp_path / "modules-vazio", diretorio_do_modulo=embutido
    )

    assert item.estado == ESTADO_CERTO


def test_suporte_ao_controle_nao_confunde_prefixo(tmp_path):
    modulos = tmp_path / "modules"
    modulos.write_text("hid_playstation_falso 4096 0 - Live 0x0\n", encoding="utf-8")

    item = suporte_ao_controle(
        modulos=modulos, diretorio_do_modulo=tmp_path / "nao-existe"
    )

    assert item.estado == ESTADO_ATENCAO


def _busctl_de_mentira(respostas: dict[str, str | None]) -> tuple[list[Sequence[str]], object]:
    chamadas: list[Sequence[str]] = []

    def _rodar(argumentos: Sequence[str]) -> str | None:
        chamadas.append(list(argumentos))
        if argumentos[0] == "tree":
            return respostas.get("tree")
        if argumentos[-1] == "Class":
            return respostas.get("Class", "u 9480")
        return respostas.get(argumentos[-1])

    return chamadas, _rodar


def test_pareamentos_nao_sabe_sem_a_ferramenta_e_nunca_reprova():
    item = pareamentos(executar=lambda _argumentos: None)

    assert item.estado == ESTADO_NAO_SEI
    assert item.estado != ESTADO_PROBLEMA


def test_pareamentos_sem_nenhum_dispositivo_nao_tem_meio_salvo():
    _chamadas, rodar = _busctl_de_mentira({"tree": "/\n/org\n/org/bluez\n"})

    item = pareamentos(executar=rodar)

    assert item.estado == ESTADO_CERTO


def test_pareamentos_acha_o_pela_metade_e_nao_mostra_o_endereco():
    caminho = "/org/bluez/hci0/dev_" + MAC_DE_MENTIRA.replace(":", "_")
    _chamadas, rodar = _busctl_de_mentira(
        {"tree": f"/\n/org/bluez\n{caminho}\n", "Paired": "b true", "Bonded": "b false"}
    )

    item = pareamentos(executar=rodar)

    assert item.estado == ESTADO_PROBLEMA
    texto = item.porque + (item.cura or "")
    assert MAC_DE_MENTIRA not in texto
    assert "AA_BB" not in texto
    assert "sudo" not in texto.lower()


def test_pareamentos_inteiro_fica_certo():
    caminho = "/org/bluez/hci0/dev_" + MAC_DE_MENTIRA.replace(":", "_")
    _chamadas, rodar = _busctl_de_mentira(
        {"tree": f"/\n{caminho}\n", "Paired": "b true", "Bonded": "b true"}
    )

    item = pareamentos(executar=rodar)

    assert item.estado == ESTADO_CERTO


def test_pareamentos_ignora_os_filhos_do_dispositivo_na_arvore():
    caminho = "/org/bluez/hci0/dev_" + MAC_DE_MENTIRA.replace(":", "_")
    _chamadas, rodar = _busctl_de_mentira(
        {
            "tree": f"/\n{caminho}\n{caminho}/sep1\n{caminho}/fd0\n",
            "Paired": "b true",
            "Bonded": "b true",
        }
    )

    item = pareamentos(executar=rodar)

    assert item.estado == ESTADO_CERTO
    assert "1 pareamento" in item.porque or "dos 1" in item.porque


def test_pareamentos_nao_sabe_quando_o_bluez_nao_tem_bonded():
    caminho = "/org/bluez/hci0/dev_" + MAC_DE_MENTIRA.replace(":", "_")
    _chamadas, rodar = _busctl_de_mentira(
        {"tree": f"/\n{caminho}\n", "Paired": "b true", "Bonded": None}
    )

    item = pareamentos(executar=rodar)

    assert item.estado == ESTADO_NAO_SEI


def test_vizinhanca_nao_sabe_quando_a_leitura_da_mesa_falha():
    def _quebrada() -> Sequence[object]:
        raise OSError("sysfs fora do ar")

    item = vizinhanca_das_portas(leitura=_quebrada)

    assert item.estado == ESTADO_NAO_SEI


def test_vizinhanca_apertada_e_laranja_e_nao_vermelha():
    item = vizinhanca_das_portas(leitura=lambda: [("a", "b"), ("c", "d")])

    assert item.estado == ESTADO_ATENCAO
    assert "2 par" in item.porque


def test_vizinhanca_livre_fica_certa():
    item = vizinhanca_das_portas(leitura=list)

    assert item.estado == ESTADO_CERTO


def test_vizinhanca_apertada_pede_a_declaracao_quando_a_mesa_esta_vazia():
    vazio = vizinhanca_das_portas(leitura=lambda: [("a", "b")])
    declarado = vizinhanca_das_portas(
        leitura=lambda: [("a", "b")], altura_da_antena="abaixo"
    )

    assert vazio.cura != declarado.cura
    assert vazio.cura is not None and "declare a altura da antena" in vazio.cura
    assert declarado.cura is not None and "declare" not in declarado.cura


def test_exame_repassa_a_declaracao_da_mesa_para_a_vizinhanca(tmp_path):
    itens = exame(
        leitura_da_vizinhanca=lambda: [("a", "b")],
        altura_da_antena=None,
        linha_de_visada="livre",
        raiz_usb=tmp_path,
    )
    vizinhanca = next(i for i in itens if i.chave == "vizinhanca_das_portas")

    assert vizinhanca.cura is not None
    assert "declare" not in vizinhanca.cura


def _itens(*estados: str) -> list[Item]:
    return [
        Item(chave=f"c{i}", rotulo=f"Linha {i}", estado=estado, porque="—")
        for i, estado in enumerate(estados)
    ]


def test_veredito_verde_so_com_tudo_certo():
    assert veredito(_itens(ESTADO_CERTO, ESTADO_CERTO)) == ESTADO_CERTO


def test_um_unico_problema_derruba_o_selo_verde():
    verdes = _itens(*[ESTADO_CERTO] * 5)
    assert veredito(verdes) == ESTADO_CERTO

    com_um_problema = [*verdes[:-1], Item("x", "Linha X", ESTADO_PROBLEMA, "—")]
    assert veredito(com_um_problema) == ESTADO_PROBLEMA


def test_uma_atencao_impede_o_verde():
    assert veredito(_itens(ESTADO_CERTO, ESTADO_ATENCAO)) == ESTADO_ATENCAO


def test_um_nao_sei_tambem_impede_o_verde():
    assert veredito(_itens(ESTADO_CERTO, ESTADO_NAO_SEI)) == ESTADO_NAO_SEI


def test_problema_vence_atencao_e_nao_sei():
    assert (
        veredito(_itens(ESTADO_NAO_SEI, ESTADO_ATENCAO, ESTADO_PROBLEMA))
        == ESTADO_PROBLEMA
    )


def test_exame_vazio_nao_e_verde():
    assert veredito([]) == ESTADO_NAO_SEI


def test_o_exame_devolve_as_cinco_linhas_na_ordem_da_tela(tmp_path):
    itens = exame(
        **_radio_e_portas(tmp_path),
        executar_busctl=lambda _a: None,
        leitura_da_vizinhanca=list,
    )

    assert [item.chave for item in itens] == [
        "energia_do_radio",
        "energia_das_portas",
        "pareamentos",
        "suporte_ao_controle",
        "vizinhanca_das_portas",
    ]


def test_o_censo_carrega_o_veredito_e_sobrevive_ao_json(tmp_path):
    import json

    itens = exame(
        **_radio_e_portas(tmp_path),
        executar_busctl=lambda _a: None,
        leitura_da_vizinhanca=list,
    )
    censo = json.loads(json.dumps(exame_mod.censo(itens), ensure_ascii=False))

    assert censo["veredito"] == veredito(itens)
    assert len(censo["itens"]) == 5
    assert set(censo["itens"][0]) == {"chave", "rotulo", "estado", "porque", "cura"}


def _radio_e_portas(tmp_path: Path) -> dict:
    ensaio = _ensaio_do_radio(tmp_path / "radio", None, com_conf=False)
    (tmp_path / "radio").mkdir(parents=True, exist_ok=True)
    portas = tmp_path / "usb"
    portas.mkdir()
    _porta(portas, "1-1", "on")
    return {
        "parametro_do_radio": ensaio["parametro"],
        "conf_do_radio": ensaio["conf"],
        "raiz_usb": portas,
        "bluetooth": ensaio["bluetooth"],
        "modulos": tmp_path / "modules-vazio",
        "diretorio_do_modulo": tmp_path / "sem-modulo",
    }


def test_com_as_raizes_injetadas_nada_do_sistema_real_e_lido(tmp_path, monkeypatch):
    abertos: list[str] = []
    original_texto = Path.read_text
    original_lista = Path.iterdir
    original_dir = Path.is_dir
    original_arquivo = Path.is_file
    original_existe = Path.exists

    def _anotar(caminho: Path) -> None:
        abertos.append(str(caminho))

    monkeypatch.setattr(
        Path,
        "read_text",
        lambda self, *a, **k: (_anotar(self), original_texto(self, *a, **k))[1],
    )
    monkeypatch.setattr(
        Path, "iterdir", lambda self: (_anotar(self), original_lista(self))[1]
    )
    monkeypatch.setattr(
        Path, "is_dir", lambda self: (_anotar(self), original_dir(self))[1]
    )
    monkeypatch.setattr(
        Path, "is_file", lambda self: (_anotar(self), original_arquivo(self))[1]
    )
    monkeypatch.setattr(
        Path, "exists", lambda self: (_anotar(self), original_existe(self))[1]
    )

    exame(
        **_radio_e_portas(tmp_path),
        executar_busctl=lambda _a: None,
        leitura_da_vizinhanca=list,
    )

    intrusos = [
        c for c in abertos if c.startswith(("/sys", "/etc", "/proc", "/var/lib"))
    ]
    assert not intrusos


def test_o_caminho_vira_numero_e_o_numero_vira_caminho():
    mapa = mapa_do_usuario()

    assert porta_de(mapa, "3-1.1.4") == "15a"
    assert porta_de(mapa, "3-1.2") == "9"
    assert porta_de(mapa, "1-6") == "2"
    assert caminho_de(mapa, "15a") == "3-1.1.4"
    assert caminho_de(mapa, "4") == "3-1"
    assert filhas_de(mapa, "15") == ("15a",)


def test_caminho_que_o_usuario_nao_declarou_devolve_nada():
    mapa = mapa_do_usuario()

    assert porta_de(mapa, "9-9") is None
    assert porta_de(mapa, "") is None
    assert caminho_de(mapa, "42") is None
    assert porta_de(MapaDaMesa(), "3-1.1.4") is None


def test_as_entradas_vazias_sao_as_que_o_usuario_pode_usar():
    livres = portas_livres(mapa_do_usuario(), ensaio_de_agora().censo())

    assert livres == ("3", "5", "6", "8", "10", "11", "12", "14")
    assert "15" not in livres


def test_as_duas_entradas_da_frente_sao_vizinhas_e_o_sysfs_nao_sabe():
    from hefesto_dualsense4unix.integrations.mesa_de_radio import (
        vizinhancas_apertadas,
    )

    ensaio = ensaio_de_agora()
    mesa = ensaio.mesa()

    pares = vizinhas_de_verdade(mapa_do_usuario(), ensaio.censo())

    assert pares == (("1", "2"), )
    assert vizinhancas_apertadas([*mesa.adaptadores, *mesa.radios]) == []


def test_a_entrada_por_extensao_nao_e_vizinha_da_fileira():
    mapa = MapaDaMesa.model_validate(
        {
            "faces": [{"nome": "Hub", "portas": ["13", "14", "15"]}],
            "portas": {
                "14": {"caminho": "3-1.1.1"},
                "15a": {"caminho": "3-1.1.4", "filha_de": "15"},
            },
        }
    )

    pares = vizinhas_de_verdade(mapa, ensaio_de_agora().censo())

    assert pares == ()


HOJE = datetime.date(2026, 9, 20)


def _linha(dia: str, mensagem: str) -> str:
    return f"{dia}T12:00:00-03:00 [USB-71] {mensagem}"


def _no_c10(raiz: Path, porta: str, *, vid: str, pid: str, nome: str, classe: str) -> None:
    no = raiz / porta
    no.mkdir(parents=True)
    (no / "idVendor").write_text(vid + "\n", encoding="utf-8")
    (no / "idProduct").write_text(pid + "\n", encoding="utf-8")
    (no / "product").write_text(nome + "\n", encoding="utf-8")
    (no / "bDeviceClass").write_text(classe + "\n", encoding="utf-8")


def test_o_no_simples_e_a_propria_porta():
    assert porta_do_evento("usb 3-4.1.3: device descriptor read/all, error -71") == (
        "3-4.1.3"
    )


def test_a_interface_vira_o_aparelho():
    assert porta_do_evento("usbhid 3-4.1.3:1.3: can't add hid device: -71") == "3-4.1.3"


def test_o_driver_nao_precisa_ser_o_usbhid():
    assert porta_do_evento(
        "uvcvideo 1-6:1.0: UVC non compliance: permanently disabling control "
        "980900 (Brightness), due to error -71"
    ) == "1-6"


def test_a_porta_do_hub_raiz_vira_o_no():
    assert porta_do_evento("usb usb3-port4: unable to enumerate USB device") == "3-4"


def test_a_porta_do_hub_vira_a_porta_do_aparelho():
    assert porta_do_evento("usb 3-1.1-port3: unable to enumerate USB device") == (
        "3-1.1.3"
    )


def test_o_que_o_parser_nao_conhece_devolve_vazio():
    assert porta_do_evento("alguma coisa completamente diferente aconteceu") == ""
    assert porta_do_evento("") == ""


def test_a_cadeia_sobe_degrau_por_degrau():
    assert cadeia_da_porta("3-4.1.3") == ("3-4", "3-4.1", "3-4.1.3")


def test_a_porta_de_raiz_nao_tem_hub_no_caminho():
    assert cadeia_da_porta("1-4") == ("1-4",)


def test_a_cadeia_recusa_o_que_nao_e_porta():
    assert cadeia_da_porta("") == ()
    assert cadeia_da_porta("usb3-port4") == ()
    assert cadeia_da_porta("0000:00:14.0") == ()


def test_a_cadeia_nao_le_o_sys():
    assert cadeia_da_porta("9-9.9.9") == ("9-9", "9-9.9", "9-9.9.9")


def test_o_aparelho_sai_do_sys_injetado(tmp_path):
    _no_c10(tmp_path, "3-4.1.3", vid="054c", pid="0ce6", nome="DualSense", classe="00")
    aparelho = aparelho_da_porta("3-4.1.3", raiz_usb=tmp_path)
    assert aparelho.presente is True
    assert aparelho.vid == "054c"
    assert aparelho.e_hub is False
    assert "DualSense (054c:0ce6)" in aparelho.identidade


def test_o_hub_se_declara_hub(tmp_path):
    _no_c10(tmp_path, "3-4", vid="05e3", pid="0610", nome="USB2.1 Hub", classe="09")
    assert aparelho_da_porta("3-4", raiz_usb=tmp_path).e_hub is True


def test_a_porta_vazia_nao_vira_aparelho_nenhum(tmp_path):
    aparelho = aparelho_da_porta("3-1.1", raiz_usb=tmp_path)
    assert aparelho.presente is False
    assert aparelho.vid == ""
    assert "não guarda quem já esteve aqui" in aparelho.identidade


def test_a_porta_ilegivel_nao_e_chamada_de_vazia(tmp_path):
    (tmp_path / "3-4").mkdir(parents=True)
    aparelho = aparelho_da_porta("3-4", raiz_usb=tmp_path)
    assert aparelho.presente is True
    assert "não publica nome" in aparelho.identidade


def _ensaio(tmp_path: Path) -> Path:
    raiz = tmp_path / "sys"
    _no_c10(raiz, "3-4", vid="05e3", pid="0610", nome="USB2.1 Hub", classe="09")
    _no_c10(raiz, "3-4.1", vid="05e3", pid="0610", nome="USB2.1 Hub", classe="09")
    _no_c10(raiz, "3-4.1.3", vid="054c", pid="0ce6", nome="DualSense", classe="00")
    _no_c10(raiz, "3-4.4", vid="2357", pid="0604", nome="UB500", classe="e0")
    _no_c10(raiz, "1-4", vid="2357", pid="0604", nome="TP-Link BT", classe="e0")
    return raiz


def test_o_laudo_diz_a_porta_e_o_aparelho(tmp_path):
    laudo = storm_por_porta(
        linhas=[
            _linha("2026-09-16", "usbhid 3-4.1.3:1.3: can't add hid device: -71"),
            _linha(
                "2026-09-16",
                "usbhid 3-4.1.3:1.3: probe with driver usbhid failed with error -71",
            ),
        ],
        dias=7,
        hoje=HOJE,
        raiz_usb=_ensaio(tmp_path),
    )
    assert len(laudo.portas) == 1
    porta = laudo.portas[0]
    assert porta.porta == "3-4.1.3"
    assert porta.quantos == 2
    assert porta.ultimo == "2026-09-16"
    assert "DualSense (054c:0ce6)" in porta.porque
    assert [h.porta for h in porta.hubs] == ["3-4", "3-4.1"]
    assert "atrás de 2 hubs" in porta.porque


def test_a_frase_diz_que_a_leitura_do_aparelho_e_de_agora(tmp_path):
    laudo = storm_por_porta(
        linhas=[_linha("2026-09-16", "usb 3-4.1.3: can't read configurations, error -71")],
        dias=7,
        hoje=HOJE,
        raiz_usb=_ensaio(tmp_path),
    )
    assert "ali AGORA:" in laudo.portas[0].porque


def test_a_janela_corta_o_que_e_velho(tmp_path):
    laudo = storm_por_porta(
        linhas=[
            _linha("2026-08-21", "usb 3-4.4: device descriptor read/64, error -71"),
            _linha("2026-09-16", "usb 3-4.1.3: can't read configurations, error -71"),
        ],
        dias=7,
        hoje=HOJE,
        raiz_usb=_ensaio(tmp_path),
    )
    assert [p.porta for p in laudo.portas] == ["3-4.1.3"]
    assert laudo.total == 1


def test_o_que_nao_e_usb71_nao_entra(tmp_path):
    laudo = storm_por_porta(
        linhas=[
            "2026-09-16T12:00:00-03:00 [JOYCON] usb 3-4.4: joycon_enforce_subcmd_rate",
            "2026-09-16T12:00:00-03:00 [XHCI] xhci_hcd 0000:00:14.0: reset",
        ],
        dias=7,
        hoje=HOJE,
        raiz_usb=_ensaio(tmp_path),
    )
    assert laudo.portas == ()
    assert laudo.sem_endereco == 0


def test_o_que_nao_se_enderecou_e_contado(tmp_path):
    laudo = storm_por_porta(
        linhas=[
            _linha("2026-09-16", "usb 3-4.1.3: can't read configurations, error -71"),
            _linha("2026-09-17", "uma forma de linha que o kernel ainda não escreveu"),
            _linha("2026-09-17", "outra forma estranha sem dois-pontos nenhum"),
        ],
        dias=7,
        hoje=HOJE,
        raiz_usb=_ensaio(tmp_path),
    )
    assert laudo.sem_endereco == 2
    assert laudo.total == 3


def test_a_porta_de_raiz_diz_que_nao_ha_hub_no_caminho(tmp_path):
    laudo = storm_por_porta(
        linhas=[_linha("2026-09-16", "usb 1-4: device descriptor read/all, error -71")],
        dias=7,
        hoje=HOJE,
        raiz_usb=_ensaio(tmp_path),
    )
    porta = laudo.portas[0]
    assert porta.hubs == ()
    assert "direto numa entrada do próprio computador" in porta.porque
    assert "atrás de" not in porta.porque
    assert "TP-Link BT (2357:0604)" in porta.porque


def test_a_frase_diz_o_dia_antes_do_mes(tmp_path):
    laudo = storm_por_porta(
        linhas=[_linha("2026-09-07", "usb 1-4: device descriptor read/all, error -71")],
        dias=15,
        hoje=HOJE,
        raiz_usb=_ensaio(tmp_path),
    )
    assert "o último em 07/09" in laudo.portas[0].porque


def test_um_evento_so_nao_vira_eventos(tmp_path):
    ensaio = _ensaio(tmp_path)
    uma = storm_por_porta(
        linhas=[_linha("2026-09-16", "usb 1-4: device descriptor read/all, error -71")],
        dias=7,
        hoje=HOJE,
        raiz_usb=ensaio,
    )
    assert "1 evento," in uma.portas[0].porque
    duas = storm_por_porta(
        linhas=[
            _linha("2026-09-16", "usb 1-4: device descriptor read/all, error -71"),
            _linha("2026-09-16", "usb 1-4: device not accepting address 12, error -71"),
        ],
        dias=7,
        hoje=HOJE,
        raiz_usb=ensaio,
    )
    assert "2 eventos," in duas.portas[0].porque


def test_o_ultimo_e_o_mais_recente_e_nao_a_ultima_linha(tmp_path):
    laudo = storm_por_porta(
        linhas=[
            _linha("2026-09-17", "usb 1-4: device descriptor read/all, error -71"),
            _linha("2026-09-14", "usb 1-4: device not accepting address 12, error -71"),
        ],
        dias=7,
        hoje=HOJE,
        raiz_usb=_ensaio(tmp_path),
    )
    assert laudo.portas[0].ultimo == "2026-09-17"
    assert "o último em 17/09" in laudo.portas[0].porque


def test_o_hub_em_comum_e_nomeado(tmp_path):
    laudo = storm_por_porta(
        linhas=[
            _linha("2026-09-16", "usbhid 3-4.1.3:1.3: can't add hid device: -71"),
            _linha("2026-09-16", "usbhid 3-4.4:1.3: can't add hid device: -71"),
        ],
        dias=7,
        hoje=HOJE,
        raiz_usb=_ensaio(tmp_path),
    )
    assert [h.hub.porta for h in laudo.hubs_em_comum] == ["3-4"]
    assert laudo.hubs_em_comum[0].portas == ("3-4.1.3", "3-4.4")
    assert "USB2.1 Hub (05e3:0610)" in laudo.hubs_em_comum[0].porque


def test_o_hub_em_comum_precisa_de_duas_portas(tmp_path):
    laudo = storm_por_porta(
        linhas=[_linha("2026-09-16", "usbhid 3-4.1.3:1.3: can't add hid device: -71")],
        dias=7,
        hoje=HOJE,
        raiz_usb=_ensaio(tmp_path),
    )
    assert laudo.hubs_em_comum == ()


def test_as_portas_saem_da_mais_ruidosa_para_a_menos(tmp_path):
    laudo = storm_por_porta(
        linhas=[
            _linha("2026-09-16", "usb 3-4.4: device descriptor read/64, error -71"),
            _linha("2026-09-16", "usb 3-4.1.3: can't read configurations, error -71"),
            _linha("2026-09-17", "usb 3-4.1.3: can't read configurations, error -71"),
        ],
        dias=7,
        hoje=HOJE,
        raiz_usb=_ensaio(tmp_path),
    )
    assert [p.porta for p in laudo.portas] == ["3-4.1.3", "3-4.4"]


def test_o_empate_se_desfaz_pelo_nome_da_porta(tmp_path):
    laudo = storm_por_porta(
        linhas=[
            _linha("2026-09-16", "usb 3-4.4: device descriptor read/64, error -71"),
            _linha("2026-09-16", "usb 3-4.1.3: can't read configurations, error -71"),
        ],
        dias=7,
        hoje=HOJE,
        raiz_usb=_ensaio(tmp_path),
    )
    assert [p.porta for p in laudo.portas] == ["3-4.1.3", "3-4.4"]


def test_sem_log_o_laudo_diz_por_que_nao_mediu():
    laudo = storm_por_porta(log=None, dias=7, hoje=HOJE)
    assert laudo.portas == ()
    assert laudo.porque_nao


def test_log_ilegivel_tambem_diz_por_que(tmp_path):
    laudo = storm_por_porta(log=tmp_path / "nao-existe.log", dias=7, hoje=HOJE)
    assert laudo.portas == ()
    assert "não deu para ler" in laudo.porque_nao


def test_o_laudo_sobrevive_ao_json(tmp_path):
    import json

    laudo = storm_por_porta(
        linhas=[_linha("2026-09-16", "usbhid 3-4.1.3:1.3: can't add hid device: -71")],
        dias=7,
        hoje=HOJE,
        raiz_usb=_ensaio(tmp_path),
    )
    forma = json.loads(json.dumps(laudo.como_dicionario(), ensure_ascii=False))
    assert forma["total"] == 1
    assert forma["portas"][0]["porta"] == "3-4.1.3"
    assert "DualSense" in forma["portas"][0]["porque"]


def test_o_kernel_log_vem_antes_do_storm_log(tmp_path):
    estado = tmp_path / ".local/state/hefesto-dualsense4unix"
    estado.mkdir(parents=True)
    (estado / "storm.log").write_text("", encoding="utf-8")
    assert log_do_kernel_watch(tmp_path).name == "storm.log"
    (estado / "kernel.log").write_text("", encoding="utf-8")
    assert log_do_kernel_watch(tmp_path).name == "kernel.log"


def test_sem_nenhum_dos_dois_o_caminho_e_none(tmp_path):
    assert log_do_kernel_watch(tmp_path) is None


@pytest.mark.parametrize(
    ("mensagem", "porta"),
    [
        ("usb 1-4: device descriptor read/all, error -71", "1-4"),
        ("usb 3-1.1: clear tt 1 (9072) error -71", "3-1.1"),
        ("usbhid 3-4.4:1.3: can't add hid device: -71", "3-4.4"),
        ("usb usb1-port3: unable to enumerate USB device", "1-3"),
        ("usb 3-1.1-port3: unable to enumerate USB device", "3-1.1.3"),
        ("usb 3-4.1.3: can't set config #1, error -71", "3-4.1.3"),
        ("usb 3-4: device not accepting address 12, error -71", "3-4"),
    ],
)
def test_as_formas_do_kernel_log_desta_casa(mensagem, porta):
    assert porta_do_evento(mensagem) == porta


def test_o_modulo_nao_chama_o_storm_no_exame(tmp_path):
    itens = exame_mod.exame(
        parametro_do_radio=tmp_path / "enable_autosuspend",
        conf_do_radio=tmp_path / "conf",
        raiz_usb=tmp_path / "usb",
        modulos=tmp_path / "modules",
        diretorio_do_modulo=tmp_path / "hid-playstation",
        executar_busctl=lambda _: None,
        leitura_da_vizinhanca=lambda: [],
    )
    assert len(itens) == 5
    assert "storm_usb" not in {item.chave for item in itens}


def uma_ordem(chave: str = "radio_largo_no_mesmo_hub") -> ordens.Ordem:
    linha = ordens.Linha(texto="tanto faz", selo=ordens.MEDIDO_AQUI)
    return ordens.Ordem(
        chave=chave,
        acao="Mova",
        o_que_eu_vi=linha,
        por_que_importa=linha,
        ganho_esperado=linha,
    )


AS_QUATRO = {
    ordens.TOPO_HA_ORDENS: {
        "ordens": [uma_ordem()],
        "conferidas": 5,
        "sem_resposta": 0,
        "dispensadas": 0,
    },
    ordens.TOPO_ALGUMA_NAO_SOUBE: {
        "ordens": [],
        "conferidas": 5,
        "sem_resposta": 2,
        "dispensadas": 0,
    },
    ordens.TOPO_NADA_NOVO: {
        "ordens": [],
        "conferidas": 5,
        "sem_resposta": 0,
        "dispensadas": 1,
    },
    ordens.TOPO_NADA_A_MUDAR: {
        "ordens": [],
        "conferidas": 5,
        "sem_resposta": 0,
        "dispensadas": 0,
    },
}


@pytest.mark.parametrize("esperada", list(AS_QUATRO))
def test_cada_situacao_produz_o_seu_cabecalho(esperada):
    topo = ordens.cabecalho(**AS_QUATRO[esperada])  # type: ignore[arg-type]
    assert topo.chave == esperada


def test_as_quatro_frases_sao_distintas_duas_a_duas():
    frases = [
        ordens.cabecalho(**campos).texto  # type: ignore[arg-type]
        for campos in AS_QUATRO.values()
    ]
    assert len(set(frases)) == 4


def test_o_nao_sei_nunca_e_verde():
    topo = ordens.cabecalho(**AS_QUATRO[ordens.TOPO_ALGUMA_NAO_SOUBE])  # type: ignore[arg-type]
    assert topo.estado == "nao_sei"
    assert topo.estado != "certo"


def test_o_sem_resposta_passa_a_frente_da_dispensa():
    topo = ordens.cabecalho(
        ordens=[], conferidas=5, sem_resposta=1, dispensadas=1
    )
    assert topo.chave == ordens.TOPO_ALGUMA_NAO_SOUBE
    assert topo.estado == "nao_sei"


def test_a_ordem_passa_a_frente_de_tudo():
    topo = ordens.cabecalho(
        ordens=[uma_ordem()], conferidas=5, sem_resposta=3, dispensadas=2
    )
    assert topo.chave == ordens.TOPO_HA_ORDENS
    assert topo.estado == "atencao"


def test_o_estado_bom_diz_quanta_coisa_conferiu():
    topo = ordens.cabecalho(**AS_QUATRO[ordens.TOPO_NADA_A_MUDAR])  # type: ignore[arg-type]
    assert "5" in topo.texto
    assert topo.botao
    assert "está tudo certo" not in topo.texto.lower()


def test_o_estado_bom_com_dispensa_conta_a_decisao_do_usuario():
    topo = ordens.cabecalho(**AS_QUATRO[ordens.TOPO_NADA_NOVO])  # type: ignore[arg-type]
    assert "1" in topo.texto
    assert topo.botao


def test_o_cabecalho_de_ordens_conta_quantas():
    topo = ordens.cabecalho(
        ordens=[uma_ordem("a"), uma_ordem("b")],
        conferidas=5,
        sem_resposta=0,
        dispensadas=0,
    )
    assert "2" in topo.texto
    assert "recomendadas" in topo.texto


def test_o_singular_e_o_plural_concordam():
    uma = ordens.cabecalho(
        ordens=[uma_ordem()], conferidas=1, sem_resposta=0, dispensadas=0
    )
    assert "1 mudança recomendada" in uma.texto

    duas = ordens.cabecalho(
        ordens=[uma_ordem("a"), uma_ordem("b")],
        conferidas=1,
        sem_resposta=0,
        dispensadas=0,
    )
    assert "2 mudanças recomendadas" in duas.texto


def test_o_estado_de_cada_cabecalho_e_o_vocabulario_do_exame():
    for campos in AS_QUATRO.values():
        topo = ordens.cabecalho(**campos)  # type: ignore[arg-type]
        assert topo.estado in {"certo", "atencao", "nao_sei"}


_SONY = "054c"


_DUALSENSE_C12 = "0ce6"


_TRIPLA_CONTROLE = ("03", "00", "00")


_TRIPLA_BT = ("e0", "01", "01")


UNIQ_VERMELHO = "aa:bb:cc:00:00:01"


UNIQ_AZUL = "aa:bb:cc:00:00:02"


UNIQ_BRANCO = "aa:bb:cc:00:00:03"


UNIQ_ROXO = "aa:bb:cc:00:00:04"


ENDERECO_DO_RADIO_A = "aa:bb:cc:00:00:a1"


ENDERECO_DO_RADIO_B = "aa:bb:cc:00:00:a2"


NO_VERMELHO = "9-1"


NO_AZUL = "9-2"


NO_RADIO_A = "9-3"


NO_RADIO_B = "9-4"


def _no_c12(no: str, especie: str, produto: str, tripla: tuple[str, str, str], *,
        vid: str = "", pid: str = "") -> Aparelho:
    return Aparelho(
        no=no, nome_do_kernel=no, produto=produto, especie=especie, vid=vid, pid=pid,
        classe=tripla[0], subclasse=tripla[1], protocolo=tripla[2], velocidade_mbps=480.0,
    )


def _controle(no: str) -> Aparelho:
    return _no_c12(no, "Controle", "DualSense Wireless Controller", _TRIPLA_CONTROLE,
               vid=_SONY, pid=_DUALSENSE_C12)


def _radio(no: str) -> Aparelho:
    return _no_c12(no, "Bluetooth", "Adaptador de prova", _TRIPLA_BT)


def _documento(nos: list[str]) -> MaquinaConfig:
    mapa = MapaDaMesa(
        faces=[FaceDeclarada(nome="Traseira", portas=[str(i + 1) for i in range(len(nos))],
                             perto=True)],
        portas={str(i + 1): PortaDeclarada(caminho=no) for i, no in enumerate(nos)},
    )
    return MaquinaConfig(mapa=mapa)


def _item(uniq: str, slug: str, nome: str, transporte: str) -> dict[str, Any]:
    return {"uniq": uniq, "cor": slug, "nome": nome, "transporte": transporte}


VERMELHO = _item(UNIQ_VERMELHO, "cosmic-red", "Cosmic Red", "usb")


AZUL = _item(UNIQ_AZUL, "starlight-blue", "Starlight Blue", "usb")


BRANCO = _item(UNIQ_BRANCO, "white", "White", "bluetooth")


ROXO = _item(UNIQ_ROXO, "galactic-purple", "Galactic Purple", "bluetooth")


LUGARES = {UNIQ_VERMELHO: NO_VERMELHO, UNIQ_AZUL: NO_AZUL,
           UNIQ_BRANCO: NO_RADIO_A, UNIQ_ROXO: NO_RADIO_A}


def _ler(nos: list[Aparelho], mesa: list[dict[str, Any]],
         lugares: dict[str, str] | None = None) -> dict[str, dict[str, Any]]:
    onde = LUGARES if lugares is None else lugares
    veio = arranjo_desta_maquina.arranjo(
        carregar=lambda: _documento([a.nome_do_kernel for a in nos]),
        ler_o_barramento=lambda: Censo(aparelhos=tuple(nos)),
        ler_o_serial=lambda _no_c12: "",
        os_controles=lambda: mesa,
        lugar_dos_controles=lambda uniqs: {u: onde[u] for u in uniqs if u in onde},
    )
    assert veio is not None
    por_caminho = veio["leituras"]["agora"]["caminho"]
    return {por_caminho[a["id"]]: a for a in veio["aparelhos"]}


class TestOControleNoCaboLevaACorDoPlastico:
    def test_dois_iguais_no_cabo_saem_com_dois_nomes_e_duas_cores(self):
        achados = _ler([_controle(NO_VERMELHO), _controle(NO_AZUL)], [VERMELHO, AZUL])
        vermelho, azul = achados[NO_VERMELHO], achados[NO_AZUL]
        assert vermelho["tipo"] == "Cosmic Red"
        assert azul["tipo"] == "Starlight Blue"
        assert vermelho["cor"] != azul["cor"]
        assert vermelho["cor"] == "#ae335a"
        assert vermelho["nome"] == azul["nome"] == "DualSense"
        assert vermelho["controle"] is True

    def test_o_casamento_e_pela_posse_do_no_e_nao_pela_ordem(self):
        nos = [_controle(NO_VERMELHO), _controle(NO_AZUL)]
        direto = _ler(nos, [VERMELHO, AZUL])
        invertido = _ler(list(reversed(nos)), [AZUL, VERMELHO])
        assert {n: a["tipo"] for n, a in direto.items()} == {
            n: a["tipo"] for n, a in invertido.items()}
        trocados = {UNIQ_VERMELHO: NO_AZUL, UNIQ_AZUL: NO_VERMELHO}
        achados = _ler(nos, [VERMELHO, AZUL], trocados)
        assert achados[NO_AZUL]["tipo"] == "Cosmic Red"
        assert achados[NO_VERMELHO]["tipo"] == "Starlight Blue"

    @pytest.mark.parametrize("quantos", [1, 2, 3, 4])
    def test_de_um_a_quatro_no_cabo_cada_um_tem_o_seu(self, quantos):
        slugs = [("cosmic-red", "Cosmic Red"), ("starlight-blue", "Starlight Blue"),
                 ("nova-pink", "Nova Pink"), ("galactic-purple", "Galactic Purple")]
        nos = [f"9-{i + 1}" for i in range(quantos)]
        mesa = [_item(f"aa:bb:cc:00:00:{i + 10:02x}", slug, nome, "usb")
                for i, (slug, nome) in enumerate(slugs[:quantos])]
        lugares = {c["uniq"]: no for c, no in zip(mesa, nos, strict=True)}
        achados = _ler([_controle(no) for no in nos], mesa, lugares)
        assert [achados[no]["tipo"] for no in nos] == [n for _s, n in slugs[:quantos]]

    def test_sem_o_servico_dizer_quem_esta_no_no_o_censo_fica_como_leu(self):
        achados = _ler([_controle(NO_VERMELHO)], [], {})
        assert achados[NO_VERMELHO]["tipo"] == "Controle"
        assert "controle" not in achados[NO_VERMELHO]

    def test_controle_da_mesa_que_nao_esta_no_no_nao_empresta_o_nome(self):
        achados = _ler([_controle(NO_VERMELHO)], [AZUL], {UNIQ_AZUL: NO_AZUL})
        assert achados[NO_VERMELHO]["tipo"] == "Controle"

    def test_aparelho_de_outra_marca_no_no_do_controle_nao_e_renomeado(self):
        estranho = _no_c12(NO_VERMELHO, "Teclado", "Teclado de prova", ("03", "01", "01"),
                       vid="1234", pid="5678")
        achados = _ler([estranho], [VERMELHO])
        assert achados[NO_VERMELHO]["tipo"] == "Teclado"
        assert "controle" not in achados[NO_VERMELHO]

    def test_cor_sem_leitura_diz_o_modelo_e_nao_inventa_a_tinta(self):
        sem_cor = _item(UNIQ_VERMELHO, "", "DualSense", "usb")
        achados = _ler([_controle(NO_VERMELHO)], [sem_cor], {UNIQ_VERMELHO: NO_VERMELHO})
        assert achados[NO_VERMELHO]["tipo"] == "DualSense"
        assert achados[NO_VERMELHO]["cor"] == dados_do_mapa.COR_SEM_CLASSE

    def test_a_mesa_que_levanta_nao_derruba_a_leitura(self):
        def estoura() -> list[dict[str, Any]]:
            raise RuntimeError("a mesa não respondeu")

        veio = arranjo_desta_maquina.arranjo(
            carregar=lambda: _documento([NO_VERMELHO]),
            ler_o_barramento=lambda: Censo(aparelhos=(_controle(NO_VERMELHO),)),
            ler_o_serial=lambda _no_c12: "", os_controles=estoura)
        assert veio is not None
        assert veio["aparelhos"][0]["tipo"] == "Controle"


class TestOAdaptadorDeRadioListaOsControles:
    def test_o_adaptador_lista_so_os_que_carrega_pela_cor(self):
        nos = [_radio(NO_RADIO_A), _radio(NO_RADIO_B)]
        lugares = {UNIQ_BRANCO: NO_RADIO_A, UNIQ_ROXO: NO_RADIO_A}
        achados = _ler(nos, [BRANCO, ROXO], lugares)
        assert achados[NO_RADIO_A]["nome"] == "White · Galactic Purple"
        assert achados[NO_RADIO_A]["tipo"] == "Bluetooth"
        assert achados[NO_RADIO_B]["nome"] == "Adaptador de prova"

    def test_dois_adaptadores_dois_controles_cada_um_no_seu(self):
        nos = [_radio(NO_RADIO_A), _radio(NO_RADIO_B)]
        lugares = {UNIQ_BRANCO: NO_RADIO_A, UNIQ_ROXO: NO_RADIO_B}
        achados = _ler(nos, [BRANCO, ROXO], lugares)
        assert achados[NO_RADIO_A]["nome"] == "White"
        assert achados[NO_RADIO_B]["nome"] == "Galactic Purple"

    def test_mesa_mista_cabo_e_radio_ao_mesmo_tempo(self):
        nos = [_controle(NO_VERMELHO), _controle(NO_AZUL), _radio(NO_RADIO_A)]
        achados = _ler(nos, [VERMELHO, AZUL, BRANCO, ROXO])
        assert achados[NO_VERMELHO]["tipo"] == "Cosmic Red"
        assert achados[NO_AZUL]["tipo"] == "Starlight Blue"
        assert achados[NO_RADIO_A]["nome"] == "White · Galactic Purple"

    def test_adaptador_sem_controle_na_mesa_fica_como_o_censo_leu(self):
        achados = _ler([_radio(NO_RADIO_A)], [], {})
        assert achados[NO_RADIO_A]["nome"] == "Adaptador de prova"


class TestNenhumEnderecoSai:
    def test_nem_o_uniq_nem_o_endereco_chegam_a_pagina(self):
        nos = [_controle(NO_VERMELHO), _controle(NO_AZUL), _radio(NO_RADIO_A)]
        veio = arranjo_desta_maquina.arranjo(
            carregar=lambda: _documento([a.nome_do_kernel for a in nos]),
            ler_o_barramento=lambda: Censo(aparelhos=tuple(nos)),
            ler_o_serial=lambda _no_c12: "",
            os_controles=lambda: [VERMELHO, AZUL, BRANCO, ROXO],
            lugar_dos_controles=lambda uniqs: {u: LUGARES[u] for u in uniqs})
        texto = json.dumps(veio, ensure_ascii=False).lower()
        assert "aa:bb:cc" not in texto
        assert not re.search(r"[0-9a-f]{2}(?::[0-9a-f]{2}){5}", texto)
        assert "aa-bb-cc" not in texto


class _Adaptador:
    def __init__(self, interface: str, caminho: str) -> None:
        self.interface = interface
        self.caminho = caminho


class TestOLugarDosControles:
    @staticmethod
    def _lugar(uniqs: list[str], **mudanca: Any) -> dict[str, str]:
        fontes: dict[str, Any] = {
            "usb_pai": lambda us: {UNIQ_VERMELHO: "/sys/devices/pci0000:00/usb9/9-1"}
            if UNIQ_VERMELHO in us else {},
            "adaptador_de": lambda us: {u: ENDERECO_DO_RADIO_A
                                        for u in (UNIQ_BRANCO, UNIQ_ROXO) if u in us},
            "enderecos": lambda: {"hci0": ENDERECO_DO_RADIO_A, "hci1": ENDERECO_DO_RADIO_B},
            "adaptadores": lambda: [_Adaptador("hci0", NO_RADIO_A),
                                    _Adaptador("hci1", NO_RADIO_B)],
        }
        fontes.update(mudanca)
        return mapa_das_portas.lugar_dos_controles(uniqs, **fontes)

    def test_o_cabo_responde_pelo_no_usb_e_o_radio_pelo_no_do_adaptador(self):
        achados = self._lugar([UNIQ_VERMELHO, UNIQ_BRANCO, UNIQ_ROXO])
        assert achados == {UNIQ_VERMELHO: NO_VERMELHO, UNIQ_BRANCO: NO_RADIO_A,
                           UNIQ_ROXO: NO_RADIO_A}

    def test_o_adaptador_sem_hci_conhecido_nao_chuta_o_primeiro(self):
        achados = self._lugar([UNIQ_BRANCO], enderecos=lambda: {"hci1": ENDERECO_DO_RADIO_B})
        assert achados == {}

    def test_sem_o_endereco_do_kernel_ninguem_do_radio_e_casado(self):
        achados = self._lugar([UNIQ_BRANCO], enderecos=lambda: None)
        assert achados == {}

    def test_o_endereco_casa_sem_olhar_caixa_nem_separador(self):
        achados = self._lugar([UNIQ_BRANCO],
                              enderecos=lambda: {"hci0": "AA-BB-CC-00-00-A1"})
        assert achados == {UNIQ_BRANCO: NO_RADIO_A}

    def test_uniq_vazio_nao_entra(self):
        assert self._lugar([""]) == {}


class TestAPaginaEOsCaminhosQueLeemAMesa:

    def test_o_gesto_de_reexaminar_e_de_gravar_levam_a_mesa_do_contexto(self):
        ctx = SimpleNamespace(mesa=[VERMELHO])
        fontes = a12_mapa_das_portas._a_mesa_de(ctx)  # type: ignore[arg-type]
        assert fontes["os_controles"]() == [VERMELHO]
        assert a12_mapa_das_portas._a_mesa_de(None)["os_controles"]() == []

    def test_o_examinar_e_o_gravar_chegam_ao_arranjo_com_a_mesa(self, monkeypatch):
        vistas: list[tuple[str, list[dict[str, Any]]]] = []

        def _guarda(nome: str) -> Any:
            def _fonte(**fontes: Any) -> dict[str, Any]:
                vistas.append((nome, fontes["os_controles"]()))
                return {"quando": "agora"}
            return _fonte

        monkeypatch.setattr(arranjo_desta_maquina, "reexaminar", _guarda("reexaminar"))
        monkeypatch.setattr(arranjo_desta_maquina, "depois_de_gravar", _guarda("gravou"))
        monkeypatch.setattr(a12_mapa_das_portas, "_o_rascunho_da_08_caducou", lambda: None)
        ctx = SimpleNamespace(mesa=[VERMELHO])
        a12_mapa_das_portas.reexaminar(ctx, {}, None)  # type: ignore[arg-type]
        a12_mapa_das_portas._gravou(SimpleNamespace(gravou=True), ctx)  # type: ignore[arg-type]
        assert vistas == [("reexaminar", [VERMELHO]), ("gravou", [VERMELHO])]


class TestOPilotoLevaAMesaAoMapa:
    @staticmethod
    def _piloto(monkeypatch: pytest.MonkeyPatch, *, segurar: bool = False) -> Any:
        from hefesto_dualsense4unix.interface import hefesto_vivo

        piloto = hefesto_vivo.Piloto.__new__(hefesto_vivo.Piloto)
        piloto.pagina = arranjo_desta_maquina.PAGINA
        piloto._mesa_de_agora = []
        piloto.lidas = []
        piloto.entregues = []
        piloto.fios = []

        def para_a_pagina(**fontes: Any) -> dict[str, Any]:
            mesa = fontes["os_controles"]()
            piloto.lidas.append(mesa)
            return {"mesa": mesa}

        def soltar(_nome: str, alvo: Any, *args: Any) -> None:
            piloto.fios.append(alvo) if segurar else alvo(*args)

        monkeypatch.setattr(arranjo_desta_maquina, "para_a_pagina", para_a_pagina)
        monkeypatch.setattr(hefesto_vivo.pacotes.fios, "soltar", soltar)
        monkeypatch.setattr(hefesto_vivo.GLib, "idle_add", lambda f, *a: f(*a))
        monkeypatch.setattr(piloto, "_entregar",
                            lambda pagina, dado, **_k: piloto.entregues.append(dado),
                            raising=False)
        return piloto

    def test_a_entrega_leva_a_mesa_de_agora(self, monkeypatch):
        piloto = self._piloto(monkeypatch)
        piloto._mesa_de_agora = [VERMELHO, AZUL]
        piloto._entregar_o_arranjo()
        assert piloto.lidas == [[VERMELHO, AZUL]]
        assert piloto.entregues == [{"mesa": [VERMELHO, AZUL]}]

    def test_o_mapa_aberto_antes_da_mesa_recebe_o_arranjo_quando_a_mesa_chega(self, monkeypatch):
        piloto = self._piloto(monkeypatch)
        piloto._entregar_o_arranjo()
        piloto._a_mesa_chegou_ao_mapa()
        assert piloto.lidas == [[]]
        piloto._mesa_de_agora = [VERMELHO, BRANCO]
        piloto._a_mesa_chegou_ao_mapa()
        piloto._a_mesa_chegou_ao_mapa()
        assert piloto.lidas == [[], [VERMELHO, BRANCO]]
        assert piloto.entregues[-1] == {"mesa": [VERMELHO, BRANCO]}

    def test_fora_do_mapa_a_mesa_que_chega_nao_entrega_nada(self, monkeypatch):
        piloto = self._piloto(monkeypatch)
        piloto._entregar_o_arranjo()
        piloto.pagina = "08-conexoes.html"
        piloto._mesa_de_agora = [VERMELHO]
        piloto._a_mesa_chegou_ao_mapa()
        assert piloto.lidas == [[]]

    def test_a_leitura_velha_que_chega_depois_nao_entra(self, monkeypatch):
        piloto = self._piloto(monkeypatch, segurar=True)
        piloto._entregar_o_arranjo()
        piloto._mesa_de_agora = [ROXO]
        piloto._a_mesa_chegou_ao_mapa()
        velha, nova = piloto.fios
        nova()
        velha()
        assert piloto.entregues == [{"mesa": [ROXO]}]


CONTROLADOR_VIVO = "0000:01:00.0"


PONTE_PCI = "0000:02:00.0"


CONTROLADOR_QUE_NAO_EXISTE = "0000:0c:00.3"


def _sys_de_mentira(
    raiz: Path,
    *,
    fabricante: str | None,
    modelo: str | None,
    pci: dict[str, str] | None,
) -> Path:
    dmi = raiz / "class" / "dmi" / "id"
    dmi.mkdir(parents=True)
    if fabricante is not None:
        (dmi / "board_vendor").write_text(fabricante + "\n", encoding="utf-8")
    if modelo is not None:
        (dmi / "board_name").write_text(modelo + "\n", encoding="utf-8")
    if pci is not None:
        devices = raiz / "bus" / "pci" / "devices"
        devices.mkdir(parents=True)
        for endereco, classe in pci.items():
            (devices / endereco).mkdir()
            (devices / endereco / "class").write_text(classe + "\n", encoding="utf-8")
    return raiz


def _placa(fabricante: str, modelo: str) -> dict[str, Any]:
    return {
        "fabricante": {"de_onde_sei": "lido-do-firmware", "valor": fabricante},
        "modelo": {"de_onde_sei": "lido-do-firmware", "valor": modelo},
    }


def _documento_c13(*pcis: str, placa: dict[str, Any] | None = None) -> dict[str, Any]:
    documento: dict[str, Any] = {
        "version": 1,
        "mapa": {
            "faces": [{"nome": "Frente", "portas": [str(n) for n in range(1, len(pcis) + 1)]}],
            "portas": {
                str(n): {"lugar": f"pci-{pci}-usb-0:4.{n}"}
                for n, pci in enumerate(pcis, start=1)
            },
        },
        "mesa": {"altura_da_antena": "acima", "radios": {"0bda:8771": {"tipo": "wifi"}}},
        "adaptadores": {"aabbcc0000ff": {"nome": "Meio", "ordem": 0}},
        "controles": {"aabbcc0000fe": {"nome": "Azul"}},
    }
    if placa is not None:
        documento["placa"] = placa
    return documento


@pytest.fixture
def casa(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    pasta = tmp_path / "config"
    pasta.mkdir()

    def config_dir(ensure: bool = False) -> Path:
        return pasta

    monkeypatch.setattr(xdg_paths, "config_dir", config_dir)
    return pasta


def _nesta_placa(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    fabricante: str | None = "Fabricante B",
    modelo: str | None = "Placa B",
    pci: dict[str, str] | None = None,
) -> None:
    if pci is None:
        pci = {CONTROLADOR_VIVO: "0x0c0330", PONTE_PCI: "0x060400"}
    raiz = _sys_de_mentira(
        tmp_path / f"sys-{fabricante}-{modelo}", fabricante=fabricante, modelo=modelo, pci=pci
    )
    monkeypatch.setenv(maquina.RAIZ_DO_SYS_ENV, str(raiz))


def _gravar(casa: Path, documento: dict[str, Any]) -> Path:
    arquivo = casa / "maquina.json"
    arquivo.write_text(json.dumps(documento), encoding="utf-8")
    return arquivo


def _no_disco(casa: Path) -> dict[str, Any]:
    return dict(json.loads((casa / "maquina.json").read_text(encoding="utf-8")))


def _de_outra_placa(casa: Path) -> list[str]:
    return sorted(p.name for p in casa.iterdir() if ".de-outra-placa" in p.name)


def test_a_suite_nao_le_a_placa_da_maquina_que_a_roda():
    assert os.environ[maquina.RAIZ_DO_SYS_ENV].startswith("/dev/null/")
    assert maquina.placa_daqui() is None
    assert maquina.familias_dos_controladores_usb() is None


def test_o_mapa_da_placa_a_lido_na_placa_b_sai_inteiro_para_o_lado(casa, tmp_path, monkeypatch):
    _gravar(casa, _documento_c13(CONTROLADOR_VIVO, placa=_placa("Fabricante A", "Placa A")))
    _nesta_placa(tmp_path, monkeypatch)

    lida = maquina.carregar_maquina()

    assert lida.mapa == maquina.MapaDaMesa()
    assert lida.mesa == maquina.MesaDeclarada()
    assert lida.adaptadores == {}
    assert lida.controles["aabbcc0000fe"].nome == "Azul"
    assert _de_outra_placa(casa) == ["maquina.json.de-outra-placa"]
    guardado = json.loads((casa / "maquina.json.de-outra-placa").read_text(encoding="utf-8"))
    original = _documento_c13(CONTROLADOR_VIVO)
    assert {k: guardado[k] for k in ("mapa", "mesa", "adaptadores")} == {
        k: original[k] for k in ("mapa", "mesa", "adaptadores")
    }
    assert guardado["placa"] == _placa("Fabricante A", "Placa A")
    disco = _no_disco(casa)
    assert not set(disco) & set(maquina.SECOES_DESTE_COMPUTADOR)
    assert disco["placa"] == _placa("Fabricante B", "Placa B")
    assert disco["version"] == 1
    assert "aabbcc0000fe" in disco["controles"]


def test_a_segunda_leitura_nao_regrava(casa, tmp_path, monkeypatch):
    arquivo = _gravar(casa, _documento_c13(CONTROLADOR_VIVO, placa=_placa("Fabricante A", "Placa A")))
    _nesta_placa(tmp_path, monkeypatch)
    maquina.carregar_maquina()
    antes = arquivo.read_bytes(), os.stat(arquivo).st_ino, os.stat(arquivo).st_mtime_ns

    maquina.carregar_maquina()
    maquina.carregar_maquina()

    assert (arquivo.read_bytes(), os.stat(arquivo).st_ino, os.stat(arquivo).st_mtime_ns) == antes
    assert _de_outra_placa(casa) == ["maquina.json.de-outra-placa"]


def test_o_documento_sem_placa_com_um_controlador_daqui_ganha_a_placa_e_fica(
    casa, tmp_path, monkeypatch
):
    _gravar(casa, _documento_c13(CONTROLADOR_VIVO, PONTE_PCI))
    _nesta_placa(tmp_path, monkeypatch)

    lida = maquina.carregar_maquina()

    assert sorted(lida.mapa.portas) == ["1", "2"]
    assert sorted(lida.mesa.radios) == ["0bda:8771"]
    assert sorted(lida.adaptadores) == ["aabbcc0000ff"]
    assert _de_outra_placa(casa) == []
    disco = _no_disco(casa)
    assert disco["placa"] == _placa("Fabricante B", "Placa B")
    assert disco["mapa"] == _documento_c13(CONTROLADOR_VIVO, PONTE_PCI)["mapa"]


def test_o_documento_sem_placa_cujo_mapa_nao_cai_em_controlador_usb_daqui_sai(
    casa, tmp_path, monkeypatch
):
    _gravar(casa, _documento_c13(PONTE_PCI, CONTROLADOR_QUE_NAO_EXISTE))
    _nesta_placa(tmp_path, monkeypatch)

    lida = maquina.carregar_maquina()

    assert lida.mapa == maquina.MapaDaMesa()
    assert lida.mesa == maquina.MesaDeclarada()
    assert lida.adaptadores == {}
    assert _de_outra_placa(casa) == ["maquina.json.de-outra-placa"]
    guardado = json.loads((casa / "maquina.json.de-outra-placa").read_text(encoding="utf-8"))
    assert guardado["mapa"] == _documento_c13(PONTE_PCI, CONTROLADOR_QUE_NAO_EXISTE)["mapa"]
    assert "placa" not in guardado
    assert _no_disco(casa)["placa"] == _placa("Fabricante B", "Placa B")


@pytest.mark.parametrize(
    ("fabricante", "modelo", "pci"),
    [
        (None, None, {"0000:00:14.0": "0x0c0330"}),
        ("Fabricante B", None, {"0000:00:14.0": "0x0c0330"}),
        ("Default string", "Default string", {"0000:00:14.0": "0x0c0330"}),
        ("Fabricante B", "Placa B", {}),
    ],
    ids=["sem-dmi", "sem-modelo", "gabarito-do-firmware", "sem-pci"],
)
def test_a_placa_ou_o_pci_que_nao_se_leem_nao_carimbam_nem_esvaziam(
    casa,
    tmp_path,
    monkeypatch,
    fabricante,
    modelo,
    pci,
):
    for documento in (
        _documento_c13(PONTE_PCI, CONTROLADOR_QUE_NAO_EXISTE),
        _documento_c13(PONTE_PCI, placa=_placa("Fabricante A", "Placa A")),
    ):
        arquivo = _gravar(casa, documento)
        bytes_antes = arquivo.read_bytes()
        raiz = _sys_de_mentira(
            tmp_path / f"sys-{id(documento)}", fabricante=fabricante, modelo=modelo, pci=pci
        )
        monkeypatch.setenv(maquina.RAIZ_DO_SYS_ENV, str(raiz))
        if pci == {}:
            if "placa" in documento:
                continue
            assert maquina.familias_dos_controladores_usb() is None
        else:
            assert maquina.placa_daqui() is None

        lida = maquina.carregar_maquina()

        assert sorted(lida.mapa.portas) == sorted(documento["mapa"]["portas"])
        assert sorted(lida.adaptadores) == ["aabbcc0000ff"]
        assert arquivo.read_bytes() == bytes_antes
        assert _de_outra_placa(casa) == []


def test_a_primeira_gravacao_do_mapa_carimba_a_placa(casa, tmp_path, monkeypatch):
    _nesta_placa(tmp_path, monkeypatch)
    assert maquina.gravar_maquina({"controles": {"aabbcc0000fe": {"nome": "Azul"}}})
    assert "placa" not in _no_disco(casa)

    assert maquina.gravar_maquina(
        {"mapa": {"portas": {"1": {"lugar": f"pci-{CONTROLADOR_VIVO}-usb-0:4.1"}}}}
    )

    assert _no_disco(casa)["placa"] == _placa("Fabricante B", "Placa B")
    assert sorted(maquina.carregar_maquina().mapa.portas) == ["1"]


def test_a_gravacao_sobre_o_documento_de_outra_placa_tira_o_de_la_antes_de_fundir(
    casa, tmp_path, monkeypatch
):
    _gravar(casa, _documento_c13(CONTROLADOR_VIVO, placa=_placa("Fabricante A", "Placa A")))
    _nesta_placa(tmp_path, monkeypatch)

    assert maquina.gravar_maquina({"mesa": {"linha_de_visada": "livre"}})

    disco = _no_disco(casa)
    assert disco["placa"] == _placa("Fabricante B", "Placa B")
    assert disco["mesa"] == {"linha_de_visada": "livre"}
    assert "mapa" not in disco
    assert "adaptadores" not in disco
    assert _de_outra_placa(casa) == ["maquina.json.de-outra-placa"]


def test_o_de_outra_placa_nunca_se_sobrescreve(casa, tmp_path, monkeypatch):
    _nesta_placa(tmp_path, monkeypatch)
    _gravar(casa, _documento_c13(CONTROLADOR_VIVO, placa=_placa("Fabricante A", "Placa A")))
    maquina.carregar_maquina()
    _gravar(casa, _documento_c13(PONTE_PCI, placa=_placa("Fabricante C", "Placa C")))
    maquina.carregar_maquina()

    assert _de_outra_placa(casa) == ["maquina.json.de-outra-placa", "maquina.json.de-outra-placa-2"]
    primeiro = json.loads((casa / "maquina.json.de-outra-placa").read_text(encoding="utf-8"))
    segundo = json.loads((casa / "maquina.json.de-outra-placa-2").read_text(encoding="utf-8"))
    assert primeiro["placa"] == _placa("Fabricante A", "Placa A")
    assert segundo["placa"] == _placa("Fabricante C", "Placa C")


def test_a_placa_nao_sobe_a_versao_e_o_schema_a_ignora(casa, tmp_path, monkeypatch):
    _gravar(casa, _documento_c13(CONTROLADOR_VIVO))
    _nesta_placa(tmp_path, monkeypatch)
    maquina.carregar_maquina()

    disco = _no_disco(casa)
    assert disco["version"] == maquina.MAQUINA_SCHEMA_VERSION == 1
    assert "placa" not in maquina.MaquinaConfig.model_fields
    assert maquina.MaquinaConfig.model_validate(maquina._so_o_que_o_schema_conhece(disco))


def test_a_leitura_que_nao_regrava_nao_multiplica_o_de_outra_placa(casa, tmp_path, monkeypatch):
    _gravar(casa, _documento_c13(CONTROLADOR_VIVO, placa=_placa("Fabricante A", "Placa A")))
    _nesta_placa(tmp_path, monkeypatch)

    def _disco_cheio(documento: dict[str, Any]) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(maquina, "_escrever", _disco_cheio)

    for _ in range(3):
        assert maquina.carregar_maquina().mapa == maquina.MapaDaMesa()

    assert _de_outra_placa(casa) == ["maquina.json.de-outra-placa"]
    assert _no_disco(casa)["placa"] == _placa("Fabricante A", "Placa A")


def test_sem_o_desvio_a_placa_se_le_pela_raiz_do_dono_do_usuario(tmp_path, monkeypatch):
    from hefesto_dualsense4unix.integrations import censo_do_gabinete

    raiz = _sys_de_mentira(tmp_path / "sys-do-dono", fabricante="Fabricante D", modelo="Placa D",
                           pci=None)
    monkeypatch.delenv(maquina.RAIZ_DO_SYS_ENV)
    monkeypatch.setattr(maquina, "_PLACAS_LIDAS", {})
    monkeypatch.setattr(
        censo_do_gabinete.ler_a_placa,
        "__kwdefaults__",
        {**(censo_do_gabinete.ler_a_placa.__kwdefaults__ or {}),
         "raiz_dmi_id": str(raiz / "class" / "dmi" / "id")},
    )

    assert maquina.placa_daqui() == _placa("Fabricante D", "Placa D")


BASE_DO_RELOGIO = 1_700_000_000.0


ADAPTADOR = "3-1.1.3"


RECEPTOR = "3-1.1.2"


WIFI = "3-1.4"


ENTRADA_DO_WIFI = "5"


class Relogio:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


@pytest.fixture
def sys_usb(tmp_path: Path) -> SysDeMentira:
    return SysDeMentira(tmp_path / "sys")


@pytest.fixture
def relogio() -> Relogio:
    return Relogio()


def _documento_c14(**radios: RadioDeclarado) -> MaquinaConfig:
    mapa = MapaDaMesa(
        faces=[FaceDeclarada(nome="Traseira", portas=["1", ENTRADA_DO_WIFI])],
        portas={"1": PortaDeclarada(nos=["usb3-port1"]),
                ENTRADA_DO_WIFI: PortaDeclarada.model_validate({"caminho": WIFI})},
    )
    documento = MaquinaConfig(mapa=mapa)
    documento.mesa.radios.update(radios)
    return documento


def _arranjo_c14(
    sys_usb: SysDeMentira, *, documento: MaquinaConfig | None = None,
    diario: list[dict[str, Any]] | None = None, boot: str = "boot-b",
    agora: float = BASE_DO_RELOGIO + 200,
) -> dict[str, Any]:
    dado = arranjo_desta_maquina.arranjo(
        agora=_dt.datetime.fromtimestamp(agora),
        carregar=lambda: documento or _documento_c14(),
        ler_o_barramento=lambda: ler_o_barramento(**sys_usb.fontes()),
        ler_o_diario=lambda: [] if diario is None else diario,
        boot_id=lambda: boot,
    )
    assert dado is not None
    return dado


def _por_modelo(dado: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    saida: dict[str, list[dict[str, Any]]] = {}
    for aparelho in dado["aparelhos"]:
        saida.setdefault(aparelho["modelo"], []).append(aparelho)
    return saida


def _ouvido(sys_usb: SysDeMentira, tmp_path: Path, relogio: Relogio, boot: str) -> ou.Ouvido:
    return ou.Ouvido(
        ler_censo=lambda: ler_o_barramento(**sys_usb.fontes()),
        diario=tmp_path / "estado" / du.NOME_DO_DIARIO,
        boot_id=boot,
        relogio=relogio,
        agora=lambda: BASE_DO_RELOGIO + relogio.t,
    )


def _hora(carimbo: float) -> str:
    return _dt.datetime.fromtimestamp(carimbo).astimezone().strftime("%H:%M")


def test_o_hub_de_dois_lados_e_um_chip_de_sete_entradas(sys_usb):
    dado = _arranjo_c14(sys_usb)
    hubs = [a for a in dado["aparelhos"] if a["classe"] == "hub"]
    assert len(hubs) == 4

    chips = [a for a in hubs if "hubFisico" in a]
    assert [a["hubFisico"] for a in chips] == ["Hub USB 3 · 7 entradas"]
    (chip,) = chips
    resto = [a for a in hubs if a is not chip]
    assert all(a.get("parteDe") == chip["id"] for a in resto)

    pendem = [a for a in dado["aparelhos"] if a["classe"] != "hub"]
    assert len(pendem) == 4
    assert all(a.get("dentroDe") == chip["id"] for a in pendem)


def test_o_hub_so_com_o_lado_20_diz_usb_2(sys_usb):
    for lado in ("4-1.1", "4-1"):
        sys_usb.tirar(lado)
    (chip,) = [a for a in _arranjo_c14(sys_usb)["aparelhos"] if "hubFisico" in a]
    assert chip["hubFisico"].startswith("Hub USB 2 · ")


def test_a_marca_do_enlace_so_no_aparelho_que_publica_superspeed(sys_usb):
    dado = _arranjo_c14(sys_usb)
    com_enlace = {a["modelo"]: a["enlace"] for a in dado["aparelhos"] if "enlace" in a}
    assert com_enlace == {"f0e2:0811": "480 Mb/s · Sabe 5 Gb/s"}

    sys_usb.nos[WIFI].pop("bos")
    sys_usb.montar()
    sem_bos = _arranjo_c14(sys_usb)
    assert not [a for a in sem_bos["aparelhos"] if "enlace" in a]


@pytest.mark.parametrize(
    ("produto", "e_receptor"),
    [
        ("2.4G Wireless Receiver", True),
        ("USB Receiver", True),
        ("2.4G Dual Mode Mouse", False),
        ("2.4G Tri-Mode Keyboard", False),
    ],
)
def test_o_aparelho_no_cabo_que_diz_os_modos_que_tem_nao_e_receptor(sys_usb, produto, e_receptor):
    sys_usb.nos[RECEPTOR]["attrs"]["product"] = produto
    sys_usb.montar()
    (aparelho,) = [
        a for a in ler_o_barramento(**sys_usb.fontes()).aparelhos if a.nome_do_kernel == RECEPTOR
    ]
    assert aparelho.receptor is e_receptor


def test_o_apelido_do_usuario_vence_o_nome_da_maquina(sys_usb):
    documento = _documento_c14(**{"f0e2:0811": RadioDeclarado(apelido="Minha antena")})
    (wifi,) = _por_modelo(_arranjo_c14(sys_usb, documento=documento))["f0e2:0811"]
    assert wifi["nomeDeclarado"] == "Minha antena"
    assert wifi["nome"] == "Placa de rede sem fio"


def test_o_nome_da_base_so_entra_quando_o_descritor_calou(sys_usb):
    (antes,) = _por_modelo(_arranjo_c14(sys_usb))["f0e4:0b70"]
    assert antes["nome"] == "Adaptador de rádio"

    sys_usb.nos[ADAPTADOR]["attrs"].pop("product")
    sys_usb.dados["base"][ADAPTADOR]["ID_MODEL_FROM_DATABASE"] = "Adaptador da Base"
    sys_usb.montar()
    (depois,) = _por_modelo(_arranjo_c14(sys_usb))["f0e4:0b70"]
    assert depois["nome"] == "Adaptador da Base"


def _uma_noite(sys_usb: SysDeMentira, tmp_path: Path, relogio: Relogio) -> Path:
    _ouvido(sys_usb, tmp_path, relogio, "boot-a").comecar(com_netlink=True)
    adaptador = dict(sys_usb.nos[ADAPTADOR])
    wifi = dict(sys_usb.nos[WIFI])
    sys_usb.tirar(ADAPTADOR)

    relogio.t = 0.0
    ouvido = _ouvido(sys_usb, tmp_path, relogio, "boot-b")
    ouvido.comecar(com_netlink=True)
    relogio.t = 61.0
    ouvido.conferir_ausentes()
    relogio.t = 70.0
    sys_usb.tirar(WIFI)
    ouvido.reler()
    relogio.t = 72.0
    sys_usb.por(WIFI, wifi)
    sys_usb.mudar(WIFI, devnum="31", speed="12")
    ouvido.reler()
    relogio.t = 80.0
    sys_usb.mudar(WIFI, speed="480")
    ouvido.reler()
    relogio.t = 90.0
    sys_usb.por(ADAPTADOR, adaptador)
    ouvido.reler()
    return tmp_path / "estado" / du.NOME_DO_DIARIO


def test_o_registro_tem_as_seis_formas_de_evento_a_mais_nova_em_cima(sys_usb, tmp_path, relogio):
    arquivo = _uma_noite(sys_usb, tmp_path, relogio)
    dado = _arranjo_c14(sys_usb, diario=du.ler(arquivo), agora=BASE_DO_RELOGIO + 100)

    linhas = dado["registro"]["linhas"]
    assert [(linha["evento"], linha["tipo"], linha["onde"]) for linha in linhas] == [
        ("Entrou", "Bluetooth", "Sem entrada marcada"),
        ("Ficou mais rápido", "Wi-Fi", f"Entrada {ENTRADA_DO_WIFI}"),
        ("Ficou mais lento", "Wi-Fi", f"Entrada {ENTRADA_DO_WIFI}"),
        ("Voltou", "Wi-Fi", f"Entrada {ENTRADA_DO_WIFI}"),
        ("Saiu", "Wi-Fi", f"Entrada {ENTRADA_DO_WIFI}"),
        ("Não apareceu", "Bluetooth", "—"),
    ]
    assert {linha["tom"] for linha in linhas} == {"", "sai", "lento", "sumiu"}
    assert linhas[0]["hora"] == _hora(BASE_DO_RELOGIO + 90)
    assert linhas[0]["nome"] == "Adaptador de rádio"
    assert dado["registro"]["ouvindo"] == "Ouvindo desde " + _hora(BASE_DO_RELOGIO)
    assert all("serial" not in linha for linha in linhas) and "no" not in linhas[0]


def test_o_apelido_vence_tambem_no_registro(sys_usb, tmp_path, relogio):
    arquivo = _uma_noite(sys_usb, tmp_path, relogio)
    documento = _documento_c14(**{"f0e2:0811": RadioDeclarado(apelido="Minha antena")})
    linhas = _arranjo_c14(sys_usb, documento=documento, diario=du.ler(arquivo))["registro"]["linhas"]
    assert {linha["nome"] for linha in linhas if linha["tipo"] == "Wi-Fi"} == {"Minha antena"}


def test_a_entrada_com_nome_aparece_com_o_nome_do_usuario_no_registro(sys_usb, tmp_path, relogio):
    arquivo = _uma_noite(sys_usb, tmp_path, relogio)
    documento = _documento_c14()
    documento.mapa.portas[ENTRADA_DO_WIFI] = PortaDeclarada.model_validate(
        {"caminho": WIFI, "nome": "Atrás da TV"})
    linhas = _arranjo_c14(sys_usb, documento=documento, diario=du.ler(arquivo))["registro"]["linhas"]
    assert {linha["onde"] for linha in linhas if linha["tipo"] == "Wi-Fi"} == {"Atrás da TV"}


def test_quem_nao_apareceu_fica_esmaecido_ate_entrar(sys_usb, tmp_path, relogio):
    arquivo = _uma_noite(sys_usb, tmp_path, relogio)
    todo = du.ler(arquivo)
    ate_o_aviso = [e for e in todo if e["o_que"] != du.ENTROU]

    sys_usb.tirar(ADAPTADOR)
    assert _arranjo_c14(sys_usb, diario=ate_o_aviso)["sumiram"] == [
        {"tipo": "Bluetooth", "nome": "Adaptador de rádio", "cor": "var(--purple,#bd93f9)"}]
    assert _arranjo_c14(sys_usb, diario=ate_o_aviso, boot="boot-c")["sumiram"] == []
    sem_boot = [{**e, "boot_id": ""} for e in ate_o_aviso]
    assert _arranjo_c14(sys_usb, diario=sem_boot, boot="")["sumiram"] == []

    sys_usb.por(ADAPTADOR, carregar()["nos"][ADAPTADOR])
    assert _arranjo_c14(sys_usb, diario=todo)["sumiram"] == []


def test_o_diario_vazio_nao_inventa_linha(sys_usb, tmp_path):
    sem_nada = _arranjo_c14(sys_usb, diario=[])
    assert sem_nada["registro"] == {"ouvindo": "Ainda sem registro", "linhas": []}
    assert sem_nada["sumiram"] == []

    so_comeco = [{
        "quando": "", "carimbo": BASE_DO_RELOGIO, "quem": du.QUEM, "o_que": du.COMECOU_A_OUVIR,
        "boot_id": "boot-b"}]
    assert _arranjo_c14(sys_usb, diario=so_comeco)["registro"] == {
        "ouvindo": "Ouvindo desde " + _hora(BASE_DO_RELOGIO), "linhas": []}


def test_depois_de_parar_o_registro_diz_desde_quando_nao_ouve(sys_usb):
    diario = [
        {"carimbo": BASE_DO_RELOGIO, "quem": du.QUEM, "o_que": du.COMECOU_A_OUVIR},
        {"carimbo": BASE_DO_RELOGIO + 60, "quem": du.QUEM, "o_que": du.PAROU_DE_OUVIR},
    ]
    assert _arranjo_c14(sys_usb, diario=diario)["registro"]["ouvindo"] == (
        "Sem ouvir desde " + _hora(BASE_DO_RELOGIO + 60))


def test_o_registro_leva_no_maximo_trinta_linhas(sys_usb):
    diario = [{"carimbo": BASE_DO_RELOGIO + i, "quem": du.QUEM, "o_que": du.ENTROU,
               "tipo": "Wi-Fi", "vid": "f0e2", "pid": "0811", "no": WIFI, "produto": "Antena"}
              for i in range(45)]
    linhas = _arranjo_c14(sys_usb, diario=diario)["registro"]["linhas"]
    assert len(linhas) == arranjo_desta_maquina.LIMITE_DO_REGISTRO == 30
    assert linhas[0]["hora"] == _hora(BASE_DO_RELOGIO + 44)


def test_o_hub_que_sai_e_uma_linha_so(sys_usb, tmp_path, relogio):
    ouvido = _ouvido(sys_usb, tmp_path, relogio, "boot-a")
    ouvido.comecar(com_netlink=True)
    relogio.t = 5.0
    sys_usb.tirar("4-1")
    ouvido.reler()

    saidas = [e for e in du.ler(tmp_path / "estado" / du.NOME_DO_DIARIO)
              if e["o_que"] == du.SAIU and e["tipo"] == "Hub"]
    assert len(saidas) == 2
    linhas = _arranjo_c14(
        sys_usb, diario=du.ler(tmp_path / "estado" / du.NOME_DO_DIARIO),
        boot="boot-a")["registro"]["linhas"]
    assert [(linha["evento"], linha["tipo"]) for linha in linhas] == [("Saiu", "Hub")]


def test_a_pagina_do_ensaio_tem_a_cadeia_e_a_quarta_aba():
    texto = pagina_do_mapa.pagina()
    assert 'data-vista="registro"' in texto and 'id="registro"' in texto
    assert "Conectado agora</h3>" not in texto
    assert ">A cadeia</h3>" in texto
    assert 'id="registro-copiar"' in texto and ">Copiar</button>" in texto
    assert pagina_do_mapa.DICA_DO_ENLACE in texto
    assert "Pode ser a entrada, o hub, o cabo, o extensor ou o próprio aparelho." in texto


def test_a_cadeia_e_o_registro_entraram_na_copia_do_produto():
    servida = (onde.PUBLICADO / "mapa-das-portas.html").read_text(encoding="utf-8")
    for texto in (pagina_do_mapa.pagina(), servida):
        assert 'data-vista="registro"' in texto and 'id="registro"' in texto
        assert ">A cadeia</h3>" in texto
        assert "Conectado agora</h3>" not in texto


def _a_cadeia_e_o_registro() -> str:
    pagina = pagina_do_mapa.pagina()
    inicio = pagina.index("  var DICA_DO_ENLACE = ")
    return pagina[inicio:pagina.index("  function pintar() {", inicio)]


def test_o_que_a_pagina_le_do_registro_e_o_que_o_produtor_manda(sys_usb):
    dado = _arranjo_c14(sys_usb)
    for chave in ("sumiram", "registro"):
        assert f"fonte.{chave}" in _a_cadeia_e_o_registro()
        assert chave in dado
    for campo in ("hubFisico", "parteDe", "dentroDe", "enlace"):
        assert f"a.{campo}" in _a_cadeia_e_o_registro()


O_QUE_SE_VE = r"""
(function(){
  const q = s => document.querySelector(s);
  const visto = el => !!el && el.getClientRects().length > 0;
  const corpo = q('.pagina > .corpo'), convite = q('#convite'), botao = q('#convite a.btn');
  const caixa = el => el.getBoundingClientRect();
  return JSON.stringify({
    convite: visto(convite), abas: visto(q('#modos')), painel: visto(q('#painel')),
    palco: visto(q('.palco')), legenda: visto(q('#legenda')),
    quando: (q('#de-quando') || {textContent: ''}).textContent.trim(),
    frase: q('#convite-frase').textContent, botao: botao.textContent.trim(),
    destino: botao.getAttribute('href'),
    faces: [...document.querySelectorAll('.convite-faces > div')]
      .map(f => [f.querySelector('b').textContent, f.querySelectorAll('i').length]),
    tracejado: [...document.querySelectorAll('.convite-faces i')]
      .every(i => getComputedStyle(i).borderTopStyle === 'dashed'),
    cabe: visto(convite) ? caixa(botao).bottom <= caixa(corpo).bottom + 1 : true,
    rola: corpo.scrollHeight > corpo.clientHeight + 1,
    pendentes: [...document.querySelectorAll('.por-confirmar')].map(f => {
      const b = caixa(f.querySelector('b')), fichas = [...f.querySelectorAll('.chip')].map(caixa);
      return [fichas.length, fichas[0].left > b.right];
    }),
    reexaminar: !!q('#reexaminar'),
  });
})()
"""


def _o_mapa_na_tela(passos: list[str]) -> list[Any]:
    from tests.unit import apoio_o_mapa_das_conexoes_cabe_na_aba as vizinha

    anterior = vizinha.NO_ENSAIO
    vizinha.NO_ENSAIO = True
    try:
        return vizinha._no_webkit("mapa-das-portas.html", (1212, 809), passos)
    finally:
        vizinha.NO_ENSAIO = anterior


def _com_mais_um_hub_na_traseira() -> dict[str, Any]:
    censo = json.loads(json.dumps(dados_do_mapa.CENSO_DE_EXEMPLO))
    for tipo, classe, caminho, porta in (
        ("Hub", "hub", "3-2", "5"), ("Teclado", "teclado", "5-1", "3"),
        ("Webcam", "webcam", "5-2", "6"), ("Controle", "controle", "3-2.1", None),
        ("Webcam", "webcam", "3-2.2", None), ("Teclado", "teclado", "3-2.3", None),
        ("Mouse", "mouse", "3-2.4", None),
    ):
        censo["aparelhos"].append(
            {"id": caminho, "tipo": tipo, "nome": tipo, "sementeDoCaminho": caminho,
             "cor": dados_do_mapa.COR_SEM_CLASSE, "classe": classe, "usb": 2, "mA": 100})
        censo["leituras"]["agora"]["caminho"][caminho] = caminho
        if porta:
            censo["mapa"][porta] = caminho
    return censo


def test_o_mapa_cabe_na_janela_com_os_aparelhos_sem_entrada_numa_linha():
    maior = json.dumps(_com_mais_um_hub_na_traseira(), ensure_ascii=False)
    lido = _o_mapa_na_tela([
        O_QUE_SE_VE, f"window.hefestoArranjo({maior}, false)", O_QUE_SE_VE,
        "(function(){ document.getElementById('faces').style.width = '560px'; return 'estreitou'; })()",
        O_QUE_SE_VE,
    ])
    exemplo, cheio, estreito = lido[0], lido[2], lido[4]
    assert exemplo["palco"] and exemplo["pendentes"] == [[3, True], [1, True]]
    assert not exemplo["rola"]
    assert cheio["palco"] and cheio["pendentes"] == [[3, True], [5, True]]
    assert not cheio["rola"]
    assert estreito["pendentes"] == cheio["pendentes"]


AS_FAIXAS = r"""
(function(){
  return JSON.stringify([...document.querySelectorAll('.por-confirmar')].map(f => [
    f.parentElement.querySelector('h3').textContent,
    [...f.querySelectorAll('.chip')].map(c => c.dataset.ap)]));
})()
"""


def _com_a_face_do_segundo_hub(*, entrada: str | None) -> dict[str, Any]:
    censo = _com_mais_um_hub_na_traseira()
    agora = censo["leituras"]["agora"]["caminho"]
    agora["3-2.4"] = "4-2.4"
    face = {"nome": "Hub na Entrada 5", "forma": "fileira", "regiao": "hub",
            "portas": [{"n": str(n), "usb": 3, "onde": "hub", "pos": n} for n in (17, 18)]}
    if entrada:
        face["daEntrada"] = entrada
    censo["faces"].insert(2, face)
    censo["mapa"].update({"17": "3-2.1", "18": "3-2.2"})
    return censo


def test_cada_aparelho_sem_entrada_aparece_so_na_face_do_hub_dele():
    dito, calado = (json.dumps(_com_a_face_do_segundo_hub(entrada=e), ensure_ascii=False)
                    for e in ("5", None))
    lido = _o_mapa_na_tela([
        f"window.hefestoArranjo({dito}, false)", AS_FAIXAS,
        f"window.hefestoArranjo({calado}, false)", AS_FAIXAS,
    ])
    do_pc = ["Traseira", ["wifi", "webcam", "mouse"]]
    assert lido[1] == [do_pc, ["Hub na Entrada 5", ["3-2.3", "3-2.4"]], ["Hub na Entrada 4", ["bt-c"]]]
    assert lido[3] == [do_pc, ["Hub na Entrada 5", ["bt-c", "3-2.3", "3-2.4"]]]


def test_o_mapa_sem_entrada_mapeada_convida_a_mapear():
    frases = dados_do_mapa.FRASES_SEM_LEITURA
    sem_mapa = arranjo_desta_maquina.js_sem_leitura(dados_do_mapa.SEM_MAPA)
    sem_leitura = arranjo_desta_maquina.js_sem_leitura(dados_do_mapa.SEM_LEITURA)
    chegou = json.dumps(dados_do_mapa.CENSO_DE_EXEMPLO, ensure_ascii=False)
    lido = _o_mapa_na_tela([
        sem_mapa, O_QUE_SE_VE, f"window.hefestoArranjo({chegou}, false)", O_QUE_SE_VE,
        sem_leitura, O_QUE_SE_VE,
    ])
    vazio, cheio, ilegivel = lido[1], lido[3], lido[5]
    assert vazio["convite"] and not vazio["abas"]
    assert not (vazio["painel"] or vazio["palco"] or vazio["legenda"])
    assert vazio["quando"] == ""
    assert vazio["frase"] == frases[dados_do_mapa.SEM_MAPA]
    assert vazio["botao"] == dados_do_mapa.MAPEAR_ENTRADAS
    assert vazio["destino"] == "08-conexoes.html#mapear-portas"
    assert vazio["faces"] == [["Frente", 2], ["Atrás", 6], ["Hub", 4]]
    assert vazio["tracejado"]
    assert vazio["cabe"] and not vazio["rola"]
    assert cheio["abas"] and cheio["palco"] and not cheio["convite"]
    assert not ilegivel["convite"] and ilegivel["abas"]
    assert ilegivel["quando"] == frases[dados_do_mapa.SEM_LEITURA]


def test_o_botao_do_convite_chega_a_um_mapear_que_ja_comecou():
    from tests.unit import apoio_o_mapa_das_conexoes_cabe_na_aba as apoio

    ler = """(function(){
      var b = document.getElementById('mp-comecar'), cx = document.querySelector('#mapear-portas .mp-cx');
      return JSON.stringify({ancora: location.hash, aberto: !!cx && cx.getClientRects().length > 0,
        ouvindo: !!(window.__hef && window.__hef.ouvindo),
        comecou: !!b && b.hasAttribute('data-hef-voo'),
        parou: document.getElementById('mp-parar').hasAttribute('data-hef-voo')});
    })()"""
    antes = apoio.NO_ENSAIO
    apoio.NO_ENSAIO = True
    try:
        chegada, _, saida = apoio._no_webkit(
            "08-conexoes.html", (1212, 809),
            [ler, "(function(){ location.hash = ''; return 'fechado'; })()", ler],
            ancora="mapear-portas",
        )
    finally:
        apoio.NO_ENSAIO = antes
    assert chegada["ancora"] == "#mapear-portas" and chegada["aberto"]
    assert chegada["ouvindo"]
    assert chegada["comecou"]
    assert not chegada["parou"]
    assert saida["parou"]


def test_o_convite_do_mapa_tem_uma_fonte_so():
    molde = pagina_do_mapa.MOLDE.read_text(encoding="utf-8")
    for texto in (*dados_do_mapa.FRASES_SEM_LEITURA.values(), dados_do_mapa.NADA_A_SUGERIR,
                  dados_do_mapa.MAPEAR_ENTRADAS):
        assert texto not in molde
        assert texto in pagina_do_mapa.pagina()


def test_o_mapa_nao_pinta_de_vermelho():
    molde = pagina_do_mapa.MOLDE.read_text(encoding="utf-8").lower().replace(" ", "")
    mandado = json.dumps([dados_do_mapa.CENSO_DE_EXEMPLO, dados_do_mapa.CORES_POR_CLASSE,
                          dados_do_mapa.COR_POR_TIPO_DECLARADO, dados_do_mapa.COR_SEM_CLASSE]).lower()
    for vermelho in ("#ff5555", "255,85,85", "var(--red)", "#f55"):
        assert vermelho not in molde
        assert vermelho not in mandado
    assert "--color-alerta:var(--orange,#ffb86c);" in molde and "--color-lacuna:var(--yellow,#f1fa8c);" in molde
    assert dados_do_mapa.CORES_POR_CLASSE["wifi"] == "var(--pink,#ff79c6)"


A_MARCA_DO_EXTENSOR = r"""
(function(){
  const marca = n => {
    const s = document.querySelector('.soquete[data-soquete="' + n + '"]');
    const cabo = s && s.querySelector(':scope > .rabicho');
    const linha = s && s.querySelector(':scope > .rotulo > .no-extensor');
    return {
      cabo: !!cabo && cabo.getBoundingClientRect().width > 0
        && getComputedStyle(cabo, '::before').borderTopStyle === 'dashed',
      entre: !!cabo && cabo.previousElementSibling.className === 'num'
        && cabo.nextElementSibling.classList.contains('plug'),
      linha: linha ? linha.textContent : '',
    };
  };
  const corpo = document.querySelector('.pagina > .corpo');
  const chave = document.querySelector('#edita [data-extensor]');
  return JSON.stringify({
    m13: marca('13'), m14: marca('14'), filha: marca('15a'),
    chave: chave ? chave.getAttribute('aria-label') : '',
    alto: corpo.scrollHeight,
    linha: parseFloat(getComputedStyle(document.querySelector('.soquete .rotulo')).lineHeight),
    larga: document.documentElement.scrollWidth > window.innerWidth + 1
      || [...document.querySelectorAll('#faces .rolar')].some(r => r.scrollWidth > r.clientWidth + 1),
  });
})()
"""


ABRIR_A_14 = ("(function(){ document.querySelector('.plug[data-porta=\"14\"]').click();"
              " return 'aberta'; })()")


VIRAR_A_CHAVE = ("(function(){ document.querySelector('#edita [data-extensor]').click();"
                 " return 'virou'; })()")


def test_a_entrada_com_extensor_mostra_a_marca_no_mapa():
    censo = json.loads(json.dumps(dados_do_mapa.CENSO_DE_EXEMPLO))
    hub = next(f for f in censo["faces"] if any(p["n"] == "13" for p in f["portas"]))
    next(p for p in hub["portas"] if p["n"] == "13").update(
        esticada=True, cabo=arranjo_desta_maquina.CABO_DECLARADO)
    chegou = json.dumps(censo, ensure_ascii=False)
    lido = _o_mapa_na_tela([
        A_MARCA_DO_EXTENSOR, ABRIR_A_14, VIRAR_A_CHAVE, A_MARCA_DO_EXTENSOR,
        VIRAR_A_CHAVE, A_MARCA_DO_EXTENSOR,
        f"window.hefestoArranjo({chegou}, false)", A_MARCA_DO_EXTENSOR,
    ])
    antes, ligada, desligada, lida = lido[0], lido[3], lido[5], lido[7]
    nada = {"cabo": False, "entre": False, "linha": ""}
    assert antes["m13"] == nada and antes["m14"] == nada
    assert antes["filha"] == nada
    assert ligada["chave"]
    com = {"cabo": True, "entre": True, "linha": "↳ " + ligada["chave"]}
    assert ligada["m14"] == com
    assert not ligada["larga"]
    assert ligada["alto"] - desligada["alto"] <= ligada["linha"] + 1
    assert desligada["m14"] == nada
    assert lida["m13"] == com and lida["m14"] == nada
    assert not lida["larga"]
    assert lida["alto"] - antes["alto"] <= lida["linha"] + 1


PCI = "0000:0a:00.0"


@pytest.fixture()
def disco_c15(tmp_path: pathlib.Path) -> pathlib.Path:
    alvo = caminho_da_maquina()
    assert alvo.is_relative_to(tmp_path)
    return alvo


def _escrever(disco_c15: pathlib.Path, faces: list[dict[str, Any]],
              portas: dict[str, dict[str, Any]]) -> None:
    disco_c15.write_text(json.dumps({"version": 1, "mapa": {"faces": faces, "portas": portas}}),
                     encoding="utf-8")


def _tres_numeradas(disco_c15: pathlib.Path) -> list[dict[str, Any]]:
    _escrever(
        disco_c15,
        [{"nome": ee.FACE_FRENTE, "portas": ["1", "2"]},
         {"nome": ee.FACE_ATRAS, "portas": ["3"]}],
        {"1": {"lugar": lugar_de(PCI, "1"), "nos": ["usb1-port1"], "nome": "Frente de cima"},
         "2": {"lugar": lugar_de(PCI, "2"), "nos": ["usb1-port2"]},
         "3": {"lugar": lugar_de(PCI, "3"), "nos": ["usb1-port3"]}},
    )
    mapa = ee.ler_o_mapa(maquina=carregar_maquina(), censo=Censo(), entradas=(),
                         adaptadores=(), storm={})
    return [p.como_dicionario() for p in mapa.portas]


def test_cada_entrada_mapeada_e_uma_casa_com_o_numero_e_a_dica(disco_c15):
    portas = _tres_numeradas(disco_c15)
    assert sum(1 for p in portas if p.get("numero")) == 3
    lista = pac.html_das_entradas_mapeadas(portas)
    casas = [casa for casa in lista.split("</li>") if casa]
    assert casas == [
        f'<li data-dica="Frente de cima · Entrada 1 · {ee.FACE_FRENTE}">1',
        f'<li data-dica="Entrada 2 · {ee.FACE_FRENTE}">2',
        f'<li data-dica="Entrada 3 · {ee.FACE_ATRAS}">3',
    ]
    aspas = pac.html_das_entradas_mapeadas(
        [{"nome": 'A "de cima" <b>', "numero": "4", "lugar_no_gabinete": ee.FACE_HUB}])
    assert aspas == (f'<li data-dica="A &quot;de cima&quot; &lt;b&gt; · Entrada 4 · {ee.FACE_HUB}">'
                     "4</li>")
    assert "Nenhuma ainda." not in lista
    assert pac.html_das_entradas_mapeadas([]) == '<li class="vazio">Nenhuma ainda.</li>'
    assert pac.html_das_entradas_mapeadas(
        [{"nome": None, "numero": None, "rotulo": "Entrada 1-4"}]
    ) == '<li class="vazio">Nenhuma ainda.</li>'


def test_a_conta_e_a_da_lista_e_nao_a_da_sessao(disco_c15):
    portas = _tres_numeradas(disco_c15)
    campos = pac.campos_do_mapear({"estado": "esperando", "portas": portas, "feitas": 0})
    assert campos["mapear-conta"] == "3 entradas mapeadas."
    assert pac.campos_do_mapear(
        {"estado": "esperando", "portas": portas[:1], "feitas": 5}
    )["mapear-conta"] == "1 entrada mapeada."
    vazio = pac.campos_do_mapear({"estado": "esperando", "portas": [], "feitas": 0})
    assert vazio["mapear-conta"] == ""
    assert "nenhuma" not in vazio["mapear-conta"].lower()


@pytest.mark.parametrize("porta", [
    {"rotulo": "Entrada 9", "usb": "2.0", "hub": "3-1", "hub_produto": "USB2.1 Hub", "storm": 0},
    {"rotulo": "Entrada 1", "usb": "3.0", "hub": "", "storm": 3},
    {"rotulo": "Entrada 2", "hub": "", "storm": 1, "lugar_no_gabinete": ee.FACE_FRENTE},
], ids=["hub-zero-quedas", "direto-tres-quedas", "uma-queda"])
def test_cada_valor_medido_comeca_com_maiuscula(porta):
    fatos = pac.html_da_porta_medida(porta)
    valores = [v.split("</dd>")[0] for v in fatos.split("<dd>")[1:]]
    assert valores
    for valor in valores:
        assert valor[0].isupper() or valor[0].isdigit()
    if porta.get("hub"):
        assert "<dd>Num hub (USB2.1 Hub)</dd>" in fatos
        assert "<dd>Nenhuma em 7 dias</dd>" in fatos
    else:
        assert "<dd>Direto no computador</dd>" in fatos


def _fluxo(gabinete: Gabinete) -> ee.MapearAsPortas:
    return ee.MapearAsPortas(ler=gabinete.ler, entradas=gabinete.entradas, storm={},
                             adaptadores=lambda: (Adaptador(interface="hci9"),))


def _salvar_vazio(fluxo: ee.MapearAsPortas, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pac, "_o_mapa", lambda: fluxo)
    pac.mapear_gravar(None, {"forma": {"nome": "", "lugar": ""}}, None)


def test_o_salvar_vazio_numera_a_porta_sem_numero(tmp_path, disco_c15, monkeypatch):
    _escrever(disco_c15, [{"nome": ee.FACE_FRENTE, "portas": ["1"]}],
              {"1": {"lugar": lugar_de(PCI_A_C7, "1"), "nos": ["usb1-port1"], "nome": "Frente"}})
    gabinete = Gabinete(tmp_path / "sys", BOOT_1)
    fluxo = _fluxo(gabinete)
    fluxo.comecar()
    gabinete.plugar(1, "5", DUALSENSE)
    assert fluxo.olhar()["porta"]["numero"] is None

    _salvar_vazio(fluxo, monkeypatch)

    documento = carregar_maquina()
    assert set(documento.mapa.portas) == {"1", "2"}
    nova = documento.mapa.portas["2"]
    assert nova.lugar == lugar_de(PCI_A_C7, "5") and nova.nome is None
    assert all("2" not in face.portas for face in documento.mapa.faces)
    assert documento.mapa.portas["1"].nome == "Frente"
    conta = pac.campos_do_mapear(fluxo.estado())["mapear-conta"]
    assert conta == "2 entradas mapeadas."

    antes = disco_c15.read_bytes()
    _salvar_vazio(fluxo, monkeypatch)
    assert disco_c15.read_bytes() == antes
    gravacao = fluxo.estado()[ee._CHAVE_DA_ULTIMA]
    assert gravacao is not None
    assert (gravacao["gravou"], gravacao["motivo"]) == (False, "")


@pytest.mark.parametrize("nome", [None, "Frente de cima"], ids=["sem-nome", "com-nome"])
def test_o_salvar_vazio_na_numerada_nao_muda_o_que_o_usuario_disse(
    tmp_path, disco_c15, monkeypatch,
    nome,
):
    entrada: dict[str, Any] = {"lugar": lugar_de(PCI_A_C7, "5"), "nos": ["usb1-port5"]}
    if nome:
        entrada["nome"] = nome
    _escrever(disco_c15, [{"nome": ee.FACE_FRENTE, "portas": ["1"]}], {"1": entrada})
    antes = json.loads(disco_c15.read_text(encoding="utf-8"))["mapa"]
    gabinete = Gabinete(tmp_path / "sys", BOOT_1)
    fluxo = _fluxo(gabinete)
    fluxo.comecar()
    gabinete.plugar(1, "5", DUALSENSE)
    assert fluxo.olhar()["porta"]["numero"] == "1"

    _salvar_vazio(fluxo, monkeypatch)

    depois = json.loads(disco_c15.read_text(encoding="utf-8"))["mapa"]
    assert depois["portas"]["1"].get("nome") == nome
    assert [(f["nome"], f["portas"]) for f in depois["faces"]] == [
        (f["nome"], f["portas"]) for f in antes["faces"]]
    assert set(depois["portas"]) == {"1"}
    assert depois["portas"]["1"]["lugar"] == antes["portas"]["1"]["lugar"]


ROTEIRO = r"""
(function(){
  const out = {};
  function pintar(campos){
    for (const [k, v] of Object.entries(campos)) {
      const el = document.querySelector('#mapear-portas [data-campo="' + k + '"]');
      if (!el) { out.falta = (out.falta || []).concat([k]); continue; }
      if (el.dataset.hefAlvo === 'html') el.innerHTML = v;
      else if (el.dataset.hefAlvo === 'atributo') el.setAttribute(el.dataset.hefAtributo, v);
      else el.textContent = v;
    }
  }
  function medir(){
    const q = s => document.querySelector('#mapear-portas ' + s).getBoundingClientRect();
    const casas = document.querySelector('#mapear-portas .mp-casas');
    const itens = [...casas.children].map(li => [li.getBoundingClientRect(), li]);
    const distintos = f => new Set(itens.map(([r]) => Math.round(f(r)))).size;
    return {cx: q('.mp-cx').height, esq: q('.mp-esq').bottom, dir: q('.mp-dir').bottom,
            casas_alt: casas.clientHeight, casas_cheia: casas.scrollHeight,
            rolagem: getComputedStyle(casas).overflowY,
            casas_fim: q('.mp-casas').bottom, conta_fim: q('.mp-conta').bottom,
            rodape: q('.tn-rod').top, linhas: distintos(r => r.top), colunas: distintos(r => r.left),
            cortadas: itens.filter(([, li]) => li.scrollWidth > li.clientWidth + 1).length,
            quantas: itens.length,
            visivel: getComputedStyle(document.getElementById('mapear-portas')).display};
  }
  const cenas = __CENAS__;
  for (const [nome, campos] of Object.entries(cenas)) { pintar(campos); out[nome] = medir(); }
  return JSON.stringify(out);
})()
"""


QUANTAS = (1, 15, 25, 40, 65)


COLUNAS = {1: 1, 15: 5, 25: 5, 40: 8, 65: 13}


def _campos(quantas: int) -> dict[str, str]:
    portas = [{"nome": "", "numero": str(n), "lugar_no_gabinete": ee.FACE_HUB}
              for n in range(1, quantas + 1)]
    porta = {"rotulo": "Entrada 9", "usb": "2.0", "hub": "3-1", "hub_produto": "USB2.1 Hub",
             "storm": 0, "lugar_no_gabinete": ee.FACE_HUB}
    return pac.campos_do_mapear({"estado": "porta", "porta": porta, "portas": portas})


def _cenas() -> dict[str, dict[str, str]]:
    cenas = {f"porta-{n}": _campos(n) for n in QUANTAS}
    for n in QUANTAS:
        portas = [{"nome": "", "numero": str(i), "lugar_no_gabinete": ee.FACE_HUB}
                  for i in range(1, n + 1)]
        cenas[f"esperando-{n}"] = pac.campos_do_mapear({"estado": "esperando", "portas": portas})
    return cenas


@pytest.fixture(scope="module")
def no_webkit() -> dict[str, Any]:
    from hefesto_dualsense4unix.interface import onde

    pagina = onde.pagina("08-conexoes.html")
    if not pagina.is_file():
        pytest.skip("o desenho da 08 não está no disco — rode o gerador")
    gi = pytest.importorskip("gi", reason="a GUI precisa do PyGObject do sistema")
    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica — o WebKit não abre")
    roteiro = ROTEIRO.replace("__CENAS__", json.dumps(_cenas()))
    saiu: list[str] = []
    janela = Gtk.OffscreenWindow()
    view = WebKit2.WebView()
    view.set_size_request(1600, 855)
    janela.add(view)
    janela.show_all()

    def guardou(v: Any, res: Any) -> None:
        try:
            saiu.append(v.evaluate_javascript_finish(res).to_string())
        except Exception as e:  # pragma: no cover
            saiu.append(f"ERRO {e}")
        Gtk.main_quit()

    def carregou(v: Any, evento: Any) -> None:
        if evento == WebKit2.LoadEvent.FINISHED:
            v.evaluate_javascript(roteiro, -1, None, None, None, guardou)

    view.connect("load-changed", carregou)
    view.load_uri(pagina.as_uri() + "#mapear-portas")
    guarda = GLib.timeout_add(30000, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        GLib.source_remove(guarda)
        janela.destroy()
    assert saiu
    assert not saiu[0].startswith("ERRO")
    return dict(json.loads(saiu[0]))


def test_as_casas_cabem_sem_rolar_e_nao_empurram_o_dialogo(no_webkit):
    assert "falta" not in no_webkit
    uma = no_webkit["porta-1"]
    assert uma["visivel"] != "none"
    for nome, medida in no_webkit.items():
        quantas = int(nome.rsplit("-", 1)[1])
        assert medida["quantas"] == quantas
        assert medida["rolagem"] not in ("auto", "scroll")
        assert medida["casas_cheia"] <= medida["casas_alt"] + 1
        assert medida["colunas"] == COLUNAS[quantas]
        assert medida["linhas"] <= 5
        assert medida["cortadas"] == 0
        assert medida["casas_fim"] <= medida["conta_fim"] <= medida["rodape"]
        assert medida["cx"] <= 400
        if nome.startswith("porta-"):
            assert abs(medida["cx"] - uma["cx"]) < 2
            assert abs(medida["dir"] - medida["esq"]) < 2


PORTA_A = "3-1.1.1"


PORTA_B = "3-2"


class _Daemon:
    def __init__(self) -> None:
        self.parar = False

    def _is_stopping(self) -> bool:
        return self.parar


class _RelogioDaConexao:
    def __init__(self) -> None:
        self.portas: list[str] = []

    def usb_entrou(self, no: str) -> None:
        self.portas.append(no)


def _uevent(acao: str, porta: str, produto: str = "54c/ce6/100") -> bytes:
    caminho = f"/devices/pci0000:00/0000:aa:00.0/usb3/{porta}"
    return (f"{acao}@{caminho}\0ACTION={acao}\0DEVPATH={caminho}\0SUBSYSTEM=usb\0"
            f"DEVTYPE=usb_device\0PRODUCT={produto}\0SEQNUM=1\0").encode()


async def _ate(condicao: Any, prazo: float, se_faltar: str) -> None:
    fim = asyncio.get_running_loop().time() + prazo
    while not condicao():
        assert asyncio.get_running_loop().time() < fim
        await asyncio.sleep(0.01)


def _ouvido_c16(sys_usb: SysDeMentira, tmp_path: Path) -> ou.Ouvido:
    return ou.Ouvido(
        ler_censo=lambda: ler_o_barramento(**sys_usb.fontes()),
        diario=tmp_path / "estado" / du.NOME_DO_DIARIO, boot_id="boot-a")


def _que_cai_uma_vez(monkeypatch: pytest.MonkeyPatch, falha: int) -> list[OSError]:
    pendentes: list[OSError] = []
    verdadeiro = ou._esperar_evento

    async def esperar(sock: socket.socket, prazo: float, daemon: Any = None) -> bool:
        if pendentes:
            raise pendentes.pop(0)
        return await verdadeiro(sock, prazo, daemon)

    monkeypatch.setattr(ou, "_esperar_evento", esperar)
    pendentes.append(OSError(falha, "erro de mentira"))
    return pendentes


def test_o_netlink_que_caiu_se_reabre_e_o_add_da_sony_acorda_a_volta(
        sys_usb, tmp_path, monkeypatch):
    acordou: list[str] = []
    monkeypatch.setattr(
        connection, "acordar_a_volta", lambda _daemon, pelo="": acordou.append(pelo))
    relogio_da_conexao = _RelogioDaConexao()
    monkeypatch.setattr(ou, "RELOGIO", relogio_da_conexao)
    _que_cai_uma_vez(monkeypatch, errno.ECONNRESET)
    primeiro, kernel_1 = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
    segundo, kernel_2 = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
    for aberto in (primeiro, segundo):
        aberto.setblocking(False)
    sockets: list[socket.socket | None] = [primeiro, None, segundo]
    chamadas: list[float] = []

    def abrir() -> socket.socket | None:
        chamadas.append(time.monotonic())
        return sockets[len(chamadas) - 1] if len(chamadas) <= len(sockets) else segundo

    daemon = _Daemon()
    ouvido = _ouvido_c16(sys_usb, tmp_path)

    async def cenario() -> None:
        laco = asyncio.create_task(ou.ouvido_do_usb_loop(
            daemon, ouvido, abrir=abrir, acomodar=0.01, intervalo=0.01, prazo=0.05,
            recuo_inicial=0.05, recuo_maximo=0.2))
        await _ate(lambda: len(chamadas) >= 3 or laco.done(), 3.0,
                   "o netlink que caiu nunca foi reaberto")
        assert not laco.done()
        assert len(chamadas) >= 3
        assert chamadas[2] - chamadas[1] >= 0.1
        kernel_2.send(_uevent("add", PORTA_A))
        await _ate(lambda: relogio_da_conexao.portas == [PORTA_A], 3.0,
                   "o add da Sony depois da reabertura não chegou ao relógio")
        kernel_2.send(_uevent("remove", PORTA_A))
        kernel_2.send(_uevent("add", PORTA_B))
        await _ate(lambda: relogio_da_conexao.portas == [PORTA_A, PORTA_B], 3.0,
                   "o add da segunda porta não chegou ao relógio")
        daemon.parar = True
        await asyncio.wait_for(laco, 3.0)

    try:
        asyncio.run(cenario())
    finally:
        for ponta in (kernel_1, kernel_2, primeiro, segundo):
            ponta.close()
    assert len(chamadas) == 3
    assert acordou.count("netlink") >= 3


def test_o_recuo_dobra_ate_o_teto(sys_usb, tmp_path):
    chamadas: list[float] = []
    ao_fim, kernel = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
    ao_fim.setblocking(False)

    def abrir() -> socket.socket | None:
        chamadas.append(time.monotonic())
        if len(chamadas) == 1:
            return None
        return ao_fim if len(chamadas) >= 6 else None

    daemon = _Daemon()
    ouvido = _ouvido_c16(sys_usb, tmp_path)

    async def cenario() -> None:
        laco = asyncio.create_task(ou.ouvido_do_usb_loop(
            daemon, ouvido, abrir=abrir, acomodar=0.01, intervalo=0.01, prazo=0.05,
            recuo_inicial=0.1, recuo_maximo=0.4))
        await _ate(lambda: len(chamadas) >= 6, 8.0, "o recuo não deixou chegar à sexta abertura")
        daemon.parar = True
        await asyncio.wait_for(laco, 3.0)

    try:
        asyncio.run(cenario())
    finally:
        kernel.close()
    intervalos = [b - a for a, b in itertools.pairwise(chamadas)]
    assert intervalos[0] >= 0.1
    assert intervalos[1] >= 0.2
    assert intervalos[2] >= 0.4
    assert 0.4 <= intervalos[3] < 0.7
    assert 0.4 <= intervalos[4] < 0.7


def test_o_comecar_com_o_censo_que_falha_nao_mata_o_ouvido(tmp_path, sys_usb):
    leituras: list[int] = []

    def censo() -> Censo:
        leituras.append(1)
        if len(leituras) == 1:
            raise RuntimeError("o /sys sumiu por um instante")
        return ler_o_barramento(**sys_usb.fontes())

    ouvido = ou.Ouvido(
        ler_censo=censo, diario=tmp_path / "estado" / du.NOME_DO_DIARIO, boot_id="boot-a")
    daemon = _Daemon()

    async def cenario() -> None:
        laco = asyncio.create_task(ou.ouvido_do_usb_loop(
            daemon, ouvido, abrir=lambda: None, intervalo=0.01, recuo_inicial=5.0))
        await _ate(lambda: len(leituras) >= 3 or laco.done(), 3.0,
                   "o ouvido não releu o censo depois do começo")
        assert not laco.done()
        daemon.parar = True
        await asyncio.wait_for(laco, 3.0)

    asyncio.run(cenario())
    assert escrita_inteira.esperar_a_fila(10.0)
    diario = du.ler(tmp_path / "estado" / du.NOME_DO_DIARIO)
    assert diario[0]["o_que"] == du.COMECOU_A_OUVIR
    assert diario[-1]["o_que"] == du.PAROU_DE_OUVIR


def test_o_ouvido_que_para_nao_espera_o_disco_no_fio_do_laco(sys_usb, tmp_path, monkeypatch):
    solto, fios = threading.Event(), []
    anexar = diario_do_radio._anexar

    def disco_preso(caminho: Path, dado: bytes) -> None:
        if du.PAROU_DE_OUVIR in dado.decode():
            fios.append(threading.current_thread())
            if fios[-1] is not threading.main_thread():
                solto.wait(10.0)
        anexar(caminho, dado)

    monkeypatch.setattr(diario_do_radio, "_anexar", disco_preso)
    daemon = _Daemon()
    ouvido = _ouvido_c16(sys_usb, tmp_path)

    async def cenario() -> list[str]:
        laco = asyncio.create_task(ou.ouvido_do_usb_loop(
            daemon, ouvido, abrir=lambda: None, intervalo=0.01, recuo_inicial=5.0))
        await _ate(ouvido.diario.is_file, 3.0, "o ouvido não começou")
        laco.cancel()
        await asyncio.gather(laco, return_exceptions=True)
        return [linha["o_que"] for linha in du.ler(ouvido.diario)]

    no_laco = asyncio.run(cenario())
    parou_em = time.time()
    time.sleep(0.05)
    solto.set()
    assert escrita_inteira.esperar_a_fila(10.0), "o desligar do serviço espera a última linha"
    assert threading.main_thread() not in fios, "o laço esperou o disco para dizer que parou"
    assert du.PAROU_DE_OUVIR not in no_laco
    ultima = du.ler(ouvido.diario)[-1]
    assert ultima["o_que"] == du.PAROU_DE_OUVIR
    assert ultima["carimbo"] <= parou_em, "a linha diz a hora em que parou, não a do disco"


EDGE = ("054c", "0df2", ("03", "00", "00"))


DUALSHOCK_4_ANTIGO = ("054c", "05c4", ("03", "00", "00"))


DUALSHOCK_4_NOVO = ("054c", "09cc", ("03", "00", "00"))


ADAPTADOR_SEM_FIO_DO_DUALSHOCK_4 = ("054c", "0ba0", ("03", "00", "00"))


OUTRO_APARELHO_DA_SONY = ("054c", "0cda", ("01", "01", "00"))


DUALSENSE_DE_OUTRA_MARCA = ("1234", "0ce6", ("03", "00", "00"))


@pytest.fixture()
def disco_c17(tmp_path: Path) -> Path:
    alvo = caminho_da_maquina()
    assert alvo.is_relative_to(tmp_path)
    return alvo


@pytest.fixture()
def mesa_c17(tmp_path: Path) -> Gabinete:
    return Gabinete(tmp_path / "sys", BOOT_1)


class RelogioC17:
    def __init__(self) -> None:
        self.agora = 1000.0

    def __call__(self) -> float:
        return self.agora

    def passa(self, segundos: float) -> None:
        self.agora += segundos


def _fluxo_c17(mesa_c17: Gabinete, relogio: RelogioC17 | None = None) -> ee.MapearAsPortas:
    return ee.MapearAsPortas(
        ler=mesa_c17.ler,
        entradas=mesa_c17.entradas,
        storm={},
        adaptadores=lambda: (Adaptador(interface="hci9"),),
        relogio=relogio or RelogioC17(),
    )


@pytest.mark.parametrize(
    "controle", [DUALSENSE, EDGE, DUALSHOCK_4_ANTIGO, DUALSHOCK_4_NOVO],
    ids=["dualsense", "edge", "dualshock4-v1", "dualshock4-v2"],
)
def test_todo_controle_da_sony_marca_a_entrada(mesa_c17, disco_c17, controle):
    fluxo = _fluxo_c17(mesa_c17)
    assert fluxo.comecar()["estado"] == ee.ESPERANDO
    nome = mesa_c17.plugar(1, "2", controle)
    foto = fluxo.olhar()
    assert foto["estado"] == ee.NA_PORTA
    assert foto["porta"]["aparelho"] == nome
    assert foto["porta"]["e_dualsense"] is True


@pytest.mark.parametrize(
    "aparelho",
    [ADAPTADOR_SEM_FIO_DO_DUALSHOCK_4, OUTRO_APARELHO_DA_SONY, DUALSENSE_DE_OUTRA_MARCA],
    ids=["adaptador-do-dualshock4", "outro-aparelho-da-sony", "outra-marca"],
)
def test_outro_aparelho_nunca_marca_a_entrada(mesa_c17, disco_c17, aparelho):
    fluxo = _fluxo_c17(mesa_c17)
    fluxo.comecar()
    mesa_c17.plugar(1, "2", aparelho)
    foto = fluxo.olhar()
    assert foto["estado"] == ee.ESPERANDO
    assert foto["porta"] is None


def test_o_aparelho_diz_se_e_controle_da_sony():
    assert Aparelho(no="a", nome_do_kernel="1-1", vid="054C", pid="0DF2").e_controle_da_sony
    assert not Aparelho(no="a", nome_do_kernel="1-1", vid="054c", pid="0ba0").e_controle_da_sony
    assert not Aparelho(no="a", nome_do_kernel="1-1", vid="057e", pid="2009").e_controle_da_sony


def test_o_aviso_chega_com_meio_minuto_sem_controle_novo(mesa_c17, disco_c17):
    relogio = RelogioC17()
    fluxo = _fluxo_c17(mesa_c17, relogio)
    fluxo.comecar()
    assert fluxo.foto_sem_esperar()["calada"] is False
    relogio.passa(ee.ESPERA_SEM_CONTROLE_S - 1)
    assert fluxo.foto_sem_esperar()["calada"] is False
    relogio.passa(1)
    assert fluxo.foto_sem_esperar()["calada"] is True
    assert fluxo.olhar()["calada"] is True


def test_o_controle_que_chega_apaga_o_aviso_e_a_contagem_recomeca_na_proxima(mesa_c17, disco_c17):
    relogio = RelogioC17()
    fluxo = _fluxo_c17(mesa_c17, relogio)
    fluxo.comecar()
    relogio.passa(40)
    assert fluxo.olhar()["calada"] is True
    mesa_c17.plugar(1, "2", DUALSENSE)
    foto = fluxo.olhar()
    assert foto["estado"] == ee.NA_PORTA and foto["calada"] is False
    relogio.passa(120)
    assert fluxo.olhar()["calada"] is False
    assert fluxo.gravar(nome="Frente", lugar=ee.LUGAR_FRENTE).gravou
    fluxo.esperar_de_novo()
    foto = fluxo.foto_sem_esperar()
    assert foto["estado"] == ee.ESPERANDO and foto["porta"] is None
    assert foto["calada"] is False
    relogio.passa(ee.ESPERA_SEM_CONTROLE_S)
    assert fluxo.foto_sem_esperar()["calada"] is True


def test_tentar_de_novo_recomeca_o_meio_minuto(mesa_c17, disco_c17):
    relogio = RelogioC17()
    fluxo = _fluxo_c17(mesa_c17, relogio)
    fluxo.comecar()
    relogio.passa(45)
    assert fluxo.foto_sem_esperar()["calada"] is True
    fluxo.esperar_de_novo()
    assert fluxo.foto_sem_esperar()["calada"] is False
    relogio.passa(29)
    assert fluxo.foto_sem_esperar()["calada"] is False


def test_parado_nao_ha_aviso(mesa_c17, disco_c17):
    relogio = RelogioC17()
    fluxo = _fluxo_c17(mesa_c17, relogio)
    fluxo.comecar()
    relogio.passa(60)
    fluxo.parar()
    assert fluxo.foto_sem_esperar()["calada"] is False


def test_a_entrada_sem_resposta_guarda_nome_e_face_sem_endereco(mesa_c17, disco_c17):
    fluxo = _fluxo_c17(mesa_c17)
    fluxo.comecar()
    gravacao = fluxo.anotar_sem_resposta(nome="Lateral, a do leitor", lugar=ee.LUGAR_LATERAL)
    assert gravacao.gravou
    assert gravacao.lugar == ""
    bruto = json.loads(disco_c17.read_text(encoding="utf-8"))
    porta = bruto["mapa"]["portas"][gravacao.entrada]
    assert porta == {"nome": "Lateral, a do leitor", "sem_resposta": True}
    assert "lugar" not in porta and "nos" not in porta
    documento = carregar_maquina()
    assert documento.mapa.portas[gravacao.entrada].sem_resposta is True
    faces = {face.nome: face.portas for face in documento.mapa.faces}
    assert faces[ee.LUGAR_LATERAL] == [gravacao.entrada]
    assert fluxo.estado()["feitas"] == 1
    assert fluxo.foto_sem_esperar()["estado"] == ee.ESPERANDO


def test_o_mapa_diz_quem_ficou_sem_resposta(mesa_c17, disco_c17):
    fluxo = _fluxo_c17(mesa_c17)
    fluxo.comecar()
    gravacao = fluxo.anotar_sem_resposta(nome="Lateral", lugar=ee.LUGAR_LATERAL)
    mapa = ee.ler_o_mapa(
        maquina=carregar_maquina(), censo=mesa_c17.ler(), entradas=mesa_c17.entradas(), storm={},
        adaptadores=(),
    )
    porta = mapa.porta(gravacao.entrada)
    assert porta is not None
    assert porta.sem_resposta is True and porta.nome == "Lateral" and porta.nos == ()
    assert porta.como_dicionario()["sem_resposta"] is True


def test_anotar_o_mesmo_nome_de_novo_e_a_mesma_entrada(mesa_c17, disco_c17):
    fluxo = _fluxo_c17(mesa_c17)
    fluxo.comecar()
    primeira = fluxo.anotar_sem_resposta(nome="Lateral", lugar=ee.LUGAR_LATERAL)
    segunda = fluxo.anotar_sem_resposta(nome="  lateral ", lugar=ee.LUGAR_TOPO)
    assert segunda.entrada == primeira.entrada
    documento = carregar_maquina()
    assert list(documento.mapa.portas) == [primeira.entrada]
    faces = {face.nome: face.portas for face in documento.mapa.faces if face.portas}
    assert faces == {ee.LUGAR_TOPO: [primeira.entrada]}


def test_a_primeira_medida_de_verdade_adota_o_numero_e_apaga_o_sinal(mesa_c17, disco_c17):
    fluxo = _fluxo_c17(mesa_c17)
    fluxo.comecar()
    anotada = fluxo.anotar_sem_resposta(nome="Lateral", lugar=ee.LUGAR_LATERAL)
    mesa_c17.plugar(1, "3", EDGE)
    assert fluxo.olhar()["estado"] == ee.NA_PORTA
    gravacao = fluxo.gravar(nome="Lateral", lugar=ee.LUGAR_LATERAL)
    assert gravacao.gravou
    assert gravacao.entrada == anotada.entrada
    porta = carregar_maquina().mapa.portas[anotada.entrada]
    assert porta.sem_resposta is None
    assert porta.lugar and porta.nos
    bruto = json.loads(disco_c17.read_text(encoding="utf-8"))
    assert "sem_resposta" not in bruto["mapa"]["portas"][anotada.entrada]
    assert len(carregar_maquina().mapa.portas) == 1


def test_uma_entrada_medida_com_outro_nome_nao_adota_a_sem_resposta(mesa_c17, disco_c17):
    fluxo = _fluxo_c17(mesa_c17)
    fluxo.comecar()
    anotada = fluxo.anotar_sem_resposta(nome="Lateral", lugar=ee.LUGAR_LATERAL)
    mesa_c17.plugar(1, "3", DUALSENSE)
    fluxo.olhar()
    gravacao = fluxo.gravar(nome="Atrás", lugar=ee.LUGAR_TRASEIRA)
    assert gravacao.gravou and gravacao.entrada != anotada.entrada
    assert carregar_maquina().mapa.portas[anotada.entrada].sem_resposta is True


def test_o_arquivo_gravado_antes_do_campo_continua_valendo(disco_c17):
    disco_c17.write_text(
        json.dumps(
            {
                "version": 1,
                "mapa": {
                    "faces": [{"nome": ee.LUGAR_FRENTE, "portas": ["1"]}],
                    "portas": {"1": {"nome": "Frente", "usb": 3}},
                },
            }
        ),
        encoding="utf-8",
    )
    porta = carregar_maquina().mapa.portas["1"]
    assert porta.nome == "Frente" and porta.sem_resposta is None


def test_o_veredito_serve_so_com_a_entrada_direta_e_sem_quedas():
    serve = julgar_o_controle_no_cabo(em_hub=False, quedas=0)
    assert (serve.v, serve.texto) == ("serve", "Serve")
    assert julgar_o_controle_no_cabo(em_hub=False, quedas=None).v == "serve"
    no_hub = julgar_o_controle_no_cabo(em_hub=True, quedas=0)
    assert (no_hub.v, no_hub.texto) == ("evite", "Vale evitar")
    com_queda = julgar_o_controle_no_cabo(em_hub=False, quedas=3)
    assert (com_queda.v, com_queda.texto) == ("evite", "Vale evitar")
    assert "3 quedas" in com_queda.porque


VIGIA = RAIZ / "scripts" / "storm_watch.sh"


DOCTOR = RAIZ / "scripts" / "doctor.sh"


CONTROLADORA = "0000:aa:00.0"


ATRAS_DO_HUB = "3-1.1.1"


NO_COMPUTADOR = "3-2"


OUTRO_ATRAS_DO_HUB = "3-1.1.4"


HORA_DO_KERNEL = "2026-11-21T11:25:18-03:00"


CARIMBO_DO_KERNEL = 1_795_000_000.0


def _controle_c18(devpath: str, pai: str, devnum: int, *, serial: bool = False) -> dict[str, Any]:
    no: dict[str, Any] = {
        "pai": pai,
        "attrs": {
            "idVendor": "054c", "idProduct": "0ce6", "bDeviceClass": "00", "busnum": "3",
            "devpath": devpath, "speed": "12", "version": "2.00", "devnum": str(devnum),
            "bMaxPower": "500mA", "bmAttributes": "80", "manufacturer": "Fabrica Ficticia",
            "product": "Controle de mentira",
        },
        "interfaces": {f"3-{devpath}:1.0": {"tripla": "030000", "driver": "usbhid"}},
    }
    if serial:
        no["serial_forjado"] = True
    return no


def _adaptador(devpath: str, devnum: int) -> dict[str, Any]:
    modelo = carregar()["nos"][ADAPTADOR]
    modelo["attrs"].update(devpath=devpath, devnum=str(devnum))
    modelo["interfaces"] = {
        f"3-{devpath}:{nome.split(':')[1]}": dados
        for nome, dados in modelo["interfaces"].items()
    }
    return modelo


def _linha_do_kernel(porta: str, velocidade: str = "high-speed", devnum: int = 12) -> str:
    return f"usb {porta}: reset {velocidade} USB device number {devnum} using xhci_hcd"


def _linha_do_diario_do_sistema(
    porta: str, quando: str = HORA_DO_KERNEL, velocidade: str = "high-speed"
) -> str:
    return f"{quando} computador kernel: {_linha_do_kernel(porta, velocidade)}"


class RelogioC18:
    def __init__(self, t: float = 0.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


def _o_vigia(
    linhas: list[str], sys_usb: SysDeMentira, diario: Path, tmp_path: Path
) -> subprocess.CompletedProcess[str]:
    ambiente = dict(
        os.environ,
        HEFESTO_KERNELWATCH_PYTHON=sys.executable,
        HEFESTO_KERNELWATCH_SUDO="/nao/existe/sudo",
        HEFESTO_KERNELWATCH_SYSFS_USB=str(sys_usb.barramento),
        HEFESTO_USB_DIARIO=str(diario),
        PYTHONPATH=f"{RAIZ / 'src'}:{RAIZ}",
        XDG_STATE_HOME=str(tmp_path / "estado"),
    )
    classificado = subprocess.run(
        ["bash", str(VIGIA), "--classify"], input="\n".join(linhas) + "\n",
        capture_output=True, text=True, env=ambiente, check=True, timeout=30)
    return subprocess.run(
        ["bash", str(VIGIA), "--test-anotar", str(tmp_path / "trava")],
        input=classificado.stdout, capture_output=True, text=True, env=ambiente, timeout=90)


def _resets(diario: Path) -> list[dict[str, Any]]:
    return [e for e in du.ler(diario) if e["o_que"] == du.RESETOU]


def test_o_vigia_leva_o_reset_ao_diario_com_porta_hubs_e_controladora(sys_usb, tmp_path):
    sys_usb.por(ATRAS_DO_HUB, _controle_c18("1.1.1", "3-1.1", 40, serial=True))
    diario = tmp_path / "estado" / du.NOME_DO_DIARIO
    saida = _o_vigia([_linha_do_diario_do_sistema(ATRAS_DO_HUB)], sys_usb, diario, tmp_path)
    assert saida.returncode == 0
    assert "[USB-RESET]" in saida.stdout
    assert f"usb {ATRAS_DO_HUB}: reset high-speed" in saida.stdout
    assert f" · lugar pci-{CONTROLADORA}-usb-0:1.1.1" in saida.stdout
    resets = _resets(diario)
    assert len(resets) == 1
    [linha] = resets
    assert linha["no"] == ATRAS_DO_HUB
    assert (linha["vid"], linha["pid"]) == ("054c", "0ce6")
    assert linha["velocidade"] == "high-speed"
    assert linha["hubs"] == ["3-1"]
    assert linha["controladora"] == CONTROLADORA
    assert linha["carimbo"] == du.carimbo_do_kernel(HORA_DO_KERNEL)
    assert SERIAL_FORJADO not in diario.read_text(encoding="utf-8")


def test_o_vigia_sem_o_python_do_produto_diz_que_o_reset_nao_entrou(sys_usb, tmp_path):
    diario = tmp_path / "estado" / du.NOME_DO_DIARIO
    ambiente = dict(
        os.environ, HEFESTO_KERNELWATCH_PYTHON="", HEFESTO_KERNELWATCH_SUDO="/nao/existe/sudo",
        HEFESTO_KERNELWATCH_LANCADOR=str(tmp_path / "sem-lancador"),
        HEFESTO_KERNELWATCH_SYSFS_USB=str(sys_usb.barramento), HEFESTO_USB_DIARIO=str(diario))
    classificado = subprocess.run(
        ["bash", str(VIGIA), "--classify"], input=_linha_do_diario_do_sistema(ATRAS_DO_HUB) + "\n",
        capture_output=True, text=True, env=ambiente, check=True, timeout=30)
    saida = subprocess.run(
        ["bash", str(VIGIA), "--test-anotar", str(tmp_path / "trava")],
        input=classificado.stdout, capture_output=True, text=True, env=ambiente, timeout=60)
    assert "[USB-RESET]" in saida.stdout
    assert "o reset não entrou no usb-diario" in saida.stdout
    assert not diario.exists()


@pytest.mark.parametrize(
    "velocidade",
    ["high-speed", "full-speed", "low-speed", "SuperSpeed", "SuperSpeed Plus Gen 2x1"],
)
def test_o_reset_em_qualquer_velocidade_se_le(velocidade):
    lido = du.ler_o_reset(_linha_do_kernel("3-4.4", velocidade, devnum=7))
    assert lido is not None
    assert (lido.no, lido.velocidade, lido.devnum, lido.host) == (
        "3-4.4", velocidade, 7, "xhci_hcd")


@pytest.mark.parametrize("mensagem", [
    "usb 3-4.4: new high-speed USB device number 12 using xhci_hcd",
    "usb 3-4: device descriptor read/64, error -71",
    "usbhid 3-4.4:1.3: can't add hid device: -71",
    "Bluetooth: hci0: command tx timeout",
])
def test_o_que_nao_e_reset_nao_se_le(mensagem):
    assert du.ler_o_reset(mensagem) is None


def test_a_mesma_linha_do_kernel_nao_entra_duas_vezes(sys_usb, tmp_path):
    diario = tmp_path / "estado" / du.NOME_DO_DIARIO
    censo = ler_o_barramento(**sys_usb.fontes())
    mensagem = _linha_do_kernel(NO_COMPUTADOR)
    kw: dict[str, Any] = {"caminho": diario, "censo": censo, "boot_id": "boot-a"}
    assert du.registrar_o_reset(mensagem, quando=CARIMBO_DO_KERNEL, **kw) is not None
    assert du.registrar_o_reset(mensagem, quando=CARIMBO_DO_KERNEL, **kw) is None
    assert du.registrar_o_reset(mensagem, quando=CARIMBO_DO_KERNEL + 5, **kw) is not None
    assert len(_resets(diario)) == 2


def test_a_hora_do_kernel_que_nao_se_le_nao_perde_o_reset_calada(tmp_path):
    diario = tmp_path / du.NOME_DO_DIARIO
    rc = du.main([
        "reset", "--quando", "ontem de tarde", "--mensagem", _linha_do_kernel(NO_COMPUTADOR),
        "--diario", str(diario), "--raiz-usb", str(tmp_path / "sem-sys")])
    assert rc not in (0, 3)
    assert not diario.exists()
    assert du.main([
        "reset", "--quando", "ontem de tarde", "--mensagem", "usb 3-2: new high-speed USB device",
        "--diario", str(diario)]) == 3


def test_porta_do_computador_leva_hubs_vazio_e_aparelho_ausente_leva_so_a_porta(sys_usb, tmp_path):
    sys_usb.por(NO_COMPUTADOR, _controle_c18("2", "usb3", 41))
    diario = tmp_path / "estado" / du.NOME_DO_DIARIO
    kw: dict[str, Any] = {"caminho": diario, "boot_id": "boot-a"}
    censo = ler_o_barramento(**sys_usb.fontes())
    du.registrar_o_reset(_linha_do_kernel(NO_COMPUTADOR), quando=CARIMBO_DO_KERNEL,
                         censo=censo, **kw)
    du.registrar_o_reset(_linha_do_kernel("3-1.1.2.5"), quando=CARIMBO_DO_KERNEL + 1,
                         censo=censo, **kw)
    no_computador, ausente = _resets(diario)
    assert no_computador["hubs"] == [] and no_computador["controladora"] == CONTROLADORA
    assert (ausente["vid"], ausente["tipo"]) == ("", "")
    assert ausente["hubs"] == ["3-1"]
    assert ausente["controladora"] == CONTROLADORA


def _ouvido_c18(sys_usb: SysDeMentira, tmp_path: Path, relogio: RelogioC18) -> ou.Ouvido:
    return ou.Ouvido(
        ler_censo=lambda: ler_o_barramento(**sys_usb.fontes()),
        diario=tmp_path / "estado" / du.NOME_DO_DIARIO,
        boot_id="boot-a", relogio=relogio, agora=lambda: relogio.t)


def _voltas(tmp_path: Path) -> dict[str, str]:
    return {
        str(e["no"]): str(e.get("por_que") or "")
        for e in du.ler(tmp_path / "estado" / du.NOME_DO_DIARIO) if e["o_que"] == du.VOLTOU
    }


def test_a_volta_leva_o_motivo_reset_usb_so_na_porta_que_resetou(sys_usb, tmp_path):
    sys_usb.por(ATRAS_DO_HUB, _controle_c18("1.1.1", "3-1.1", 40))
    sys_usb.por(NO_COMPUTADOR, _controle_c18("2", "usb3", 41))
    relogio = RelogioC18(1_795_000_000.0)
    ouvido = _ouvido_c18(sys_usb, tmp_path, relogio)
    ouvido.comecar(com_netlink=True)
    censo = ler_o_barramento(**sys_usb.fontes())
    du.registrar_o_reset(
        _linha_do_kernel(ATRAS_DO_HUB), quando=relogio.t - 2, caminho=ouvido.diario,
        censo=censo, boot_id="boot-a")

    sys_usb.mudar(ATRAS_DO_HUB, devnum="50")
    sys_usb.mudar(NO_COMPUTADOR, devnum="51")
    ouvido.reler()

    assert _voltas(tmp_path) == {ATRAS_DO_HUB: du.MOTIVO_RESET_USB, NO_COMPUTADOR: ""}


def test_o_cabo_tirado_e_o_reset_velho_nao_dao_motivo(sys_usb, tmp_path):
    sys_usb.por(ATRAS_DO_HUB, _controle_c18("1.1.1", "3-1.1", 40))
    sys_usb.por(NO_COMPUTADOR, _controle_c18("2", "usb3", 41))
    relogio = RelogioC18(1_795_000_000.0)
    ouvido = _ouvido_c18(sys_usb, tmp_path, relogio)
    ouvido.comecar(com_netlink=True)
    censo = ler_o_barramento(**sys_usb.fontes())
    du.registrar_o_reset(
        _linha_do_kernel(NO_COMPUTADOR), quando=relogio.t - du.JANELA_DO_RESET_S - 30,
        caminho=ouvido.diario, censo=censo, boot_id="boot-a")
    controle = dict(sys_usb.nos[ATRAS_DO_HUB])

    sys_usb.tirar(ATRAS_DO_HUB)
    ouvido.reler()
    relogio.t += 3
    sys_usb.por(ATRAS_DO_HUB, controle)
    sys_usb.mudar(NO_COMPUTADOR, devnum="52")
    ouvido.reler()

    assert _voltas(tmp_path) == {ATRAS_DO_HUB: "", NO_COMPUTADOR: ""}


def test_a_volta_que_some_do_barramento_depois_do_reset_leva_o_motivo(sys_usb, tmp_path):
    sys_usb.por(ATRAS_DO_HUB, _controle_c18("1.1.1", "3-1.1", 40))
    sys_usb.por(NO_COMPUTADOR, _controle_c18("2", "usb3", 41))
    relogio = RelogioC18(1_795_000_000.0)
    ouvido = _ouvido_c18(sys_usb, tmp_path, relogio)
    ouvido.comecar(com_netlink=True)
    du.registrar_o_reset(
        _linha_do_kernel(ATRAS_DO_HUB), quando=relogio.t, caminho=ouvido.diario,
        censo=ler_o_barramento(**sys_usb.fontes()), boot_id="boot-a")
    atras, no_computador = dict(sys_usb.nos[ATRAS_DO_HUB]), dict(sys_usb.nos[NO_COMPUTADOR])

    sys_usb.tirar(ATRAS_DO_HUB)
    sys_usb.tirar(NO_COMPUTADOR)
    relogio.t += 1
    ouvido.reler()
    relogio.t += 2.5
    sys_usb.por(ATRAS_DO_HUB, atras)
    sys_usb.por(NO_COMPUTADOR, no_computador)
    sys_usb.mudar(ATRAS_DO_HUB, devnum="50")
    sys_usb.mudar(NO_COMPUTADOR, devnum="51")
    ouvido.reler()

    assert _voltas(tmp_path) == {ATRAS_DO_HUB: du.MOTIVO_RESET_USB, NO_COMPUTADOR: ""}


def _entrada(porta: str, dias_atras: float, *, hubs: list[str], tipo: str = "Controle",
             controladora: str = CONTROLADORA, agora: float = 1_795_000_000.0) -> dict[str, Any]:
    return {
        "quando": "", "carimbo": agora - dias_atras * 86400, "quem": du.QUEM,
        "o_que": du.RESETOU, "no": porta, "hubs": hubs, "tipo": tipo,
        "controladora": controladora,
    }


def test_o_doctor_conta_por_porta_na_janela():
    agora = 1_795_000_000.0
    entradas = [
        _entrada(ATRAS_DO_HUB, 1, hubs=["3-1.1", "3-1"]),
        _entrada(ATRAS_DO_HUB, 3, hubs=["3-1.1", "3-1"]),
        _entrada(ATRAS_DO_HUB, 9, hubs=["3-1.1", "3-1"]),
        _entrada(NO_COMPUTADOR, 2, hubs=[]),
        _entrada(ATRAS_DO_HUB, 1, hubs=[], controladora="0000:bb:00.0"),
    ]
    contagem = sd.contar_os_resets(entradas, agora=agora)
    assert {c.lugar: c.quantos for c in contagem} == {
        f"pci-{CONTROLADORA}-usb-0:1.1.1": 2,
        f"pci-{CONTROLADORA}-usb-0:2": 1,
        "pci-0000:bb:00.0-usb-0:1.1.1": 1,
    }
    assert contagem[0].quantos == 2


def test_o_hub_so_e_o_suspeito_sem_reset_em_porta_do_computador():
    atras = [_entrada(ATRAS_DO_HUB, 1, hubs=["3-1.1", "3-1"]),
             _entrada(OUTRO_ATRAS_DO_HUB, 2, hubs=["3-1.1", "3-1"])]
    marcas = [m for m, _ in sd.laudo_dos_resets(sd.contar_os_resets(atras, agora=1_795_000_000.0))]
    assert marcas.count("hub") == 1 and marcas[0] == "total"

    misturado = [*atras, _entrada(NO_COMPUTADOR, 1, hubs=[])]
    marcas = [m for m, _ in sd.laudo_dos_resets(
        sd.contar_os_resets(misturado, agora=1_795_000_000.0))]
    assert "hub" not in marcas

    vazio = sd.laudo_dos_resets(sd.contar_os_resets([], agora=1_795_000_000.0))
    assert [m for m, _ in vazio] == ["vazio"]


def test_o_cenario_de_quatro_controles_o_reset_conta_na_porta_em_que_o_controle_esta(
        sys_usb, tmp_path):
    sys_usb.por("3-1.1.5", _adaptador("1.1.5", 45))
    sys_usb.por("3-1.1.6", _adaptador("1.1.6", 46))
    diario = tmp_path / "estado" / du.NOME_DO_DIARIO
    relogio = RelogioC18(1_795_000_000.0)
    ouvido = _ouvido_c18(sys_usb, tmp_path, relogio)
    ouvido.comecar(com_netlink=True)

    def reset(porta: str, atraso: float = 1.0) -> None:
        du.registrar_o_reset(
            _linha_do_kernel(porta), quando=relogio.t - atraso, caminho=diario,
            censo=ler_o_barramento(**sys_usb.fontes()), boot_id="boot-a")

    reset(ADAPTADOR)

    p3_no_cabo = _controle_c18("1.1.1", "3-1.1", 40)
    sys_usb.por(ATRAS_DO_HUB, p3_no_cabo)
    ouvido.reler()
    reset(ATRAS_DO_HUB)
    reset(ATRAS_DO_HUB, atraso=0.5)
    sys_usb.mudar(ATRAS_DO_HUB, devnum="41")
    relogio.t += 2
    ouvido.reler()

    sys_usb.tirar(ATRAS_DO_HUB)
    ouvido.reler()
    relogio.t += 120
    sys_usb.por(NO_COMPUTADOR, _controle_c18("2", "usb3", 42))
    ouvido.reler()
    reset(NO_COMPUTADOR)

    contagem = {c.porta: c for c in sd.contar_os_resets(du.ler(diario), agora=relogio.t)}
    assert {p: c.quantos for p, c in contagem.items()} == {
        ADAPTADOR: 1, ATRAS_DO_HUB: 2, NO_COMPUTADOR: 1}
    assert contagem[ADAPTADOR].tipos == ("Bluetooth",)
    assert contagem[NO_COMPUTADOR].hubs == ()
    assert contagem[ATRAS_DO_HUB].hubs == ("3-1",)
    assert "hub" not in [m for m, _ in sd.laudo_dos_resets(list(contagem.values()))]
    assert _voltas(tmp_path) == {ATRAS_DO_HUB: du.MOTIVO_RESET_USB}


def _roteiro_do_doctor() -> str:
    fonte = DOCTOR.read_text(encoding="utf-8")
    i = fonte.index("check_resets_do_usb() {\n")
    j = fonte.index("\n}\n", i)
    return textwrap.dedent(
        """
        set -uo pipefail
        warn() { printf 'WARN %s\\n' "$*"; }
        info() { printf 'INFO %s\\n' "$*"; }
        _python_do_produto() { printf '%s\\n' "$TMPPYTHON"; }
        """
    ) + fonte[i:j] + "\n}\ncheck_resets_do_usb\n"


def _doctor(diario: Path | None) -> str:
    ambiente = dict(
        os.environ, TMPPYTHON=sys.executable, ROOT_DIR=str(RAIZ),
        HEFESTO_USB_DIARIO=str(diario or "/nao/existe/usb-diario.jsonl"),
    )
    r = subprocess.run(
        ["bash", "-c", _roteiro_do_doctor()], capture_output=True, text=True, env=ambiente,
        cwd=str(RAIZ), timeout=60)
    return r.stdout + r.stderr


def test_o_doctor_diz_a_porta_a_contagem_e_o_hub(tmp_path):
    diario = tmp_path / du.NOME_DO_DIARIO
    agora = time.time()
    for porta, dias in ((ATRAS_DO_HUB, 1), (ATRAS_DO_HUB, 2), (OUTRO_ATRAS_DO_HUB, 3)):
        du.registrar(
            du.RESETOU,
            {"no": porta, "tipo": "Controle", "hubs": ["3-1.1", "3-1"],
             "controladora": CONTROLADORA},
            boot_id="boot-a", caminho=diario, agora=agora - dias * 86400)
    saida = _doctor(diario)
    assert "WARN 3 reset(s) de aparelho USB nos últimos 7 dias, em 2 porta(s)" in saida
    assert f"INFO   porta {ATRAS_DO_HUB}, atrás do hub 3-1.1 (Controle): 2 vez(es)" in saida
    assert "WARN todos os resets foram em portas atrás de hub (3-1.1)" in saida
    assert "nenhum em porta do computador: a queda acompanha o hub" in saida
    assert "ligue o aparelho direto numa porta do computador" in saida


def test_o_doctor_sem_diario_nao_inventa_contagem(tmp_path):
    assert _doctor(None).strip() == ""
    diario = tmp_path / du.NOME_DO_DIARIO
    du.registrar(du.COMECOU_A_OUVIR, {"como": "netlink"}, boot_id="b", caminho=diario)
    assert "INFO nenhum reset de aparelho USB registrado nos últimos 7 dias" in _doctor(diario)


def leitura(**campos: object) -> ordens.Leitura:
    base: dict[str, object] = {
        "censo": ensaio.censo(),
        "entradas": ensaio.entradas(),
    }
    base.update(campos)
    return ordens.Leitura(**base)  # type: ignore[arg-type]


def chaves(catalogo: tuple[ordens.Ordem, ...]) -> tuple[str, ...]:
    return tuple(ordem.chave for ordem in catalogo)


def test_o_catalogo_dispara_exatamente_o_que_foi_medido():
    achadas = chaves(ordens.catalogo(leitura()))
    assert achadas == (
        ordens.R1_RADIO_LARGO_NO_MESMO_HUB,
        ordens.R3_DONGLE_ATRAS_DE_HUB,
        ordens.R4_TECLADO_SO_NO_HUB,
    )


def test_uma_regra_produz_no_maximo_uma_ordem():
    achadas = chaves(ordens.catalogo(leitura()))
    assert len(achadas) == len(set(achadas))


def test_r1_ve_atraves_do_busnum():
    ordem = ordens.radio_largo_no_mesmo_hub(leitura())
    assert ordem is not None
    assert "4-1.1.2" in ordem.arranjo
    assert "3-1.1.4" in ordem.arranjo


def test_r1_ve_o_hub_cujos_dois_lados_tem_numeros_diferentes():
    censo, entradas = ensaio.ensaio_do_hub_em_numeros_diferentes()
    ordem = ordens.radio_largo_no_mesmo_hub(
        ordens.Leitura(censo=censo, entradas=entradas)
    )
    assert ordem is not None


def test_r1_cala_quando_o_peer_nao_costura_nada():
    sem_peer = tuple(
        no_de_entrada
        for no_de_entrada in ensaio.entradas()
        if not no_de_entrada.no.startswith(("3-1", "4-1"))
    )
    assert ordens.radio_largo_no_mesmo_hub(leitura(entradas=sem_peer)) is None


def test_r1_nao_chuta_wifi():
    ordem = ordens.radio_largo_no_mesmo_hub(leitura())
    assert ordem is not None
    todo_o_texto = " ".join(
        [ordem.acao] + [linha.texto for linha in ordem.linhas]
    ).lower()
    assert "wi-fi" not in todo_o_texto
    assert "wifi" not in todo_o_texto
    assert "802.11" not in todo_o_texto
    assert ordens.SEM_NOME.lower() in todo_o_texto


def test_r1_chama_pelo_nome_que_o_usuario_declarou():
    ordem = ordens.radio_largo_no_mesmo_hub(
        leitura(nomes_declarados={"2357:012d": "o adaptador de rede"})
    )
    assert ordem is not None
    assert "o adaptador de rede" in ordem.acao


def test_r2_nao_acusa_a_webcam():
    webcam = ensaio.aparelho(
        "3-3", pai="usb3", busnum=3, devpath="3", pci=ensaio.PCI_DO_HUB,
        classe="0e", subclasse="01", protocolo="00", vid="046d", pid="082d",
        produto="HD Pro Webcam C920",
    )
    ordem = ordens.dois_radios_colados(
        leitura(
            censo=ensaio.censo(mais=(webcam,)),
            vizinhas=(("7", "8"),),
            ocupante_da_entrada={"7": "3-1.2", "8": "3-3"},
        )
    )
    assert ordem is None


def test_r2_acusa_quando_os_dois_lados_irradiam():
    ordem = ordens.dois_radios_colados(
        leitura(
            vizinhas=(("7", "8"),),
            ocupante_da_entrada={"7": "3-1.2", "8": "3-1.1.4"},
        )
    )
    assert ordem is not None
    assert ordem.chave == ordens.R2_DOIS_RADIOS_COLADOS


def test_r2_cala_sem_o_desenho_do_usuario():
    assert ordens.dois_radios_colados(leitura(vizinhas=())) is None


def test_r3_nao_acusa_dongle_de_dongle():
    ordem = ordens.dongle_atras_de_hub(leitura())
    assert ordem is not None
    texto = " ".join(linha.texto for linha in ordem.linhas).lower()
    assert "um do outro" not in texto
    assert "outro adaptador" not in texto
    assert "hub" in texto


def test_r3_diz_uma_frase_de_portugues_inteira():
    for quantos, esperada in (
        (3, "2 de 3 adaptadores BT passam por um hub."),
        (1, "1 de 1 adaptador BT passa por um hub."),
    ):
        frase = (
            f"{quantos - 1 or 1} de {quantos} "
            + ordens._plural(quantos, "adaptador BT passa",
                             "adaptadores BT passam")
            + " por um hub."
        )
        assert frase == esperada


def test_r3_nao_tem_verbo_dobrado_na_frase_que_vai_para_a_tela():
    ordem = ordens.dongle_atras_de_hub(leitura())
    assert ordem is not None
    texto = " ".join(linha.texto for linha in ordem.linhas)
    for a in ("chega", "chegam"):
        for b in ("passa", "passam"):
            assert f"{a} {b}" not in texto
    assert "passa" in texto or "passam" in texto


def test_r3_calada_sem_buraco_livre():
    ordem = ordens.dongle_atras_de_hub(
        leitura(entradas=ensaio.entradas(sem=ensaio.NOS_LIVRES))
    )
    assert ordem is not None
    assert ordem.destino == ""
    assert ordem.acao == ""
    assert ordem.tem_acao is False
    assert ordens.SEM_DESTINO in ordem.ganho_esperado.texto


def test_r3_nao_oferece_destino_dentro_do_proprio_hub():
    ordem = ordens.dongle_atras_de_hub(
        leitura(entradas=ensaio.entradas(sem=ensaio.NOS_LIVRES))
    )
    assert ordem is not None
    assert "3-1-port3" not in ordem.acao
    assert ordem.acao == ""


def test_r3_cala_para_o_adaptador_na_ponta_do_extensor(monkeypatch):
    from hefesto_dualsense4unix.app.actions.config import secao_exame
    from hefesto_dualsense4unix.integrations import (
        bateria_do_computador,
        censo_do_barramento,
        entradas_do_gabinete,
    )
    from hefesto_dualsense4unix.utils import maquina

    monkeypatch.setattr(censo_do_barramento, "ler_o_barramento", ensaio.censo)
    monkeypatch.setattr(entradas_do_gabinete, "listar_entradas", ensaio.entradas)
    monkeypatch.setattr(bateria_do_computador, "tem_bateria", lambda: False)

    def acusados(externo: bool | None = None, interno: bool | None = None) -> str:
        declarada = maquina.MaquinaConfig(mapa=maquina.MapaDaMesa(portas={
            "9": maquina.PortaDeclarada(caminho="3-1.2", extensor=externo),
            "12": maquina.PortaDeclarada(caminho="3-1.1.4", extensor=interno),
        }))
        ordem = ordens.dongle_atras_de_hub(secao_exame.leitura_das_ordens(declarada))
        return "" if ordem is None else ordem.arranjo

    sem_extensor = acusados()
    assert "3-1.2" in sem_extensor and "3-1.1.4" in sem_extensor
    so_o_interno = acusados(externo=True)
    assert "3-1.1.4" in so_o_interno and "3-1.2" not in so_o_interno
    assert acusados(externo=True, interno=True) == ""


def test_r4_cala_com_teclado_direto():
    direto = ensaio.aparelho(
        "1-1", pai="usb1", busnum=1, devpath="1", pci=ensaio.PCI_DA_PLACA,
        classe="03", subclasse="01", protocolo="01", vid="04d9", pid="0169",
    )
    assert ordens.teclado_so_no_hub(
        leitura(censo=ensaio.censo(mais=(direto,)))
    ) is None


def test_r4_nao_promete_radio():
    ordem = ordens.teclado_so_no_hub(leitura())
    assert ordem is not None
    assert "não muda o rádio" in ordem.ganho_esperado.texto


def test_r4_cala_sem_teclado_nenhum():
    assert ordens.teclado_so_no_hub(
        leitura(censo=ensaio.censo(sem=("3-1.4",)))
    ) is None


def test_r5_r6_calam_neste_ensaio():
    assert ordens.dongle_dorme(leitura()) is None
    assert ordens.entrada_reclamou_de_corrente(leitura()) is None


@pytest.mark.parametrize(
    ("regra", "campo", "valor", "chave"),
    [
        (ordens.dongle_dorme, "controle", "auto", ordens.R5_DONGLE_DORME),
        (
            ordens.entrada_reclamou_de_corrente,
            "excesso",
            3,
            ordens.R6_ENTRADA_RECLAMOU_DE_CORRENTE,
        ),
    ],
)
def test_r5_r6_falam_quando_o_numero_muda(regra, campo, valor, chave):
    doente = ensaio.aparelho(
        "3-1.1.4", pai="3-1.1", busnum=3, devpath="1.1.4",
        pci=ensaio.PCI_DO_HUB, atras_de_hub=True, classe="e0", subclasse="01",
        protocolo="01", vid="2357", pid="0604", **{campo: valor},  # type: ignore[arg-type]
    )
    sadios = tuple(
        a for a in ensaio.APARELHOS if a.nome_do_kernel != "3-1.1.4"
    )
    ordem = regra(  # type: ignore[operator]
        leitura(censo=Censo(aparelhos=(*sadios, doente)))
    )
    assert ordem is not None
    assert ordem.chave == chave


def test_nenhuma_ordem_publica_serial():
    seriais = set(ensaio.SERIAIS.values())
    for ordem in ordens.catalogo(leitura()):
        texto = " ".join([ordem.acao, ordem.arranjo] + [
            linha.texto for linha in ordem.linhas
        ])
        for serial in seriais:
            assert serial.lower() not in texto.lower()


def test_nenhuma_ordem_cita_milimetro_nem_altura():
    proibidas = ("mm", "milímetro", "centímetro", "altura da antena", "visada")
    for ordem in ordens.catalogo(leitura()):
        texto = " ".join(
            [ordem.acao] + [linha.texto for linha in ordem.linhas]
        ).lower()
        for palavra in proibidas:
            assert palavra not in texto


def test_toda_fonte_que_a_ordem_cita_existe_no_repositorio():
    raiz = Path(__file__).resolve().parents[2]
    modulo = ast.parse(Path(ordens.__file__).read_text(encoding="utf-8"))
    escritas = {
        chave.value.value
        for no in ast.walk(modulo)
        if isinstance(no, ast.Call)
        for chave in no.keywords
        if chave.arg == "fonte"
        and isinstance(chave.value, ast.Constant)
        and chave.value.value
    }
    assert escritas
    sumidas = sorted(fonte for fonte in escritas if not (raiz / fonte).is_file())
    assert not sumidas
    de_terceiro = [
        linha
        for ordem in ordens.catalogo(leitura())
        for linha in ordem.linhas
        if linha.selo == ordens.ESPECIFICACAO_DE_TERCEIRO
    ]
    assert de_terceiro
    for linha in de_terceiro:
        assert linha.fonte in escritas


def test_nao_medi_e_nao_declarado_sao_frases_diferentes():
    assert ordens.NAO_MEDI != ordens.NAO_DECLARADO
    assert ordens.NAO_MEDI not in ordens.NAO_DECLARADO
    assert ordens.NAO_DECLARADO not in ordens.NAO_MEDI


def test_sem_desenho_a_acao_diz_o_que_falta_para_apontar():
    ordem = ordens.radio_largo_no_mesmo_hub(leitura())
    assert ordem is not None
    assert ordens.NAO_DECLARADO in ordem.acao
    assert "há 4 livres" in ordem.acao


def test_com_desenho_a_acao_aponta_o_numero_do_usuario():
    ordem = ordens.radio_largo_no_mesmo_hub(
        leitura(entradas_livres_declaradas=("4",))
    )
    assert ordem is not None
    assert ordem.destino == "4"
    assert ordem.acao.endswith("para a Entrada 4")
    assert ordens.NAO_DECLARADO not in ordem.acao


def test_a_terceira_linha_existe_sempre():
    for ordem in ordens.catalogo(leitura()):
        assert ordem.ganho_esperado.texto.strip()
        assert len(ordem.linhas) == 3


def test_o_destino_e_uma_entrada_livre_de_outra_controladora():
    ordem = ordens.dongle_atras_de_hub(leitura(
        entradas_livres_declaradas=("9", "2"),
        ocupante_da_entrada={"9": "3-1.1.3", "2": "1-2"},
    ))
    assert ordem is not None
    assert ordem.destino == "2"
    assert ordem.acao.endswith("para a Entrada 2")


def test_duas_ordens_nao_mandam_para_a_mesma_entrada():
    catalogo = ordens.catalogo(leitura(
        entradas_livres_declaradas=("1", "2"),
        ocupante_da_entrada={"1": "1-1", "2": "1-2"},
    ))
    assert [ordem.destino for ordem in catalogo if ordem.destino] == ["1", "2"]


def test_com_desenho_e_sem_numero_que_sirva_a_acao_nao_cobra_o_desenho():
    ordem = ordens.dongle_atras_de_hub(leitura(
        entradas_livres_declaradas=("9",),
        ocupante_da_entrada={"9": "3-1.1.3"},
    ))
    assert ordem is not None
    assert ordem.destino == ""
    assert ordem.acao == "Leve um dos adaptadores Bluetooth para uma entrada de outra controladora"


_L7 = lugar_de(PCI_A, "5")


_L8 = lugar_de(PCI_A, "6")


def _com_o_que_o_usuario_disse() -> dict[str, Any]:
    documento = _a_maquina_do_usuario()
    portas = documento["mapa"]["portas"]
    portas["7"].update({"usb": 2, "nome": "Sete"})
    portas["8"].update({"usb": 3, "extensor": True, "nome": "Oito"})
    portas["8a"] = {"filha_de": "8", "nome": "Ponta do cabo", "usb": 3}
    documento["lugares"][_L8]["fora"] = True
    return documento


@pytest.fixture()
def disco_c20(tmp_path: Path) -> Path:
    alvo = gravar_o_arquivo_de_antes(tmp_path, _com_o_que_o_usuario_disse())
    carregar_maquina()
    return alvo


def _lido(disco_c20: Path) -> dict[str, Any]:
    return json.loads(disco_c20.read_text(encoding="utf-8"))


def test_trocar_7_com_8_leva_o_buraco_e_deixa_o_nome(disco_c20):
    antes = carregar_maquina()
    assert ee.trocar_as_entradas("7", "8").gravou
    depois = carregar_maquina()
    sete, oito = depois.mapa.portas["7"], depois.mapa.portas["8"]
    a7, a8 = antes.mapa.portas["7"], antes.mapa.portas["8"]
    assert (sete.lugar, oito.lugar) == (_L8, _L7)
    assert (sete.nos, oito.nos) == (a8.nos, a7.nos)
    assert (sete.caminho, oito.caminho) == (a8.caminho, a7.caminho)
    assert (sete.usb, oito.usb) == (3, 2)
    assert (sete.extensor, oito.extensor) == (True, None)
    assert (sete.liga, oito.liga) == (None, None)
    assert (sete.nome, oito.nome) == ("Sete", "Oito")
    assert "8a" not in depois.mapa.portas and depois.mapa.portas["7a"].filha_de == "7"
    assert depois.mapa.portas["7a"].nome == "Ponta do cabo"
    assert depois.mapa.faces == antes.mapa.faces

    assert depois.mapa.fora == [_L8]
    assert (entrada_do_lugar(depois, _L7), entrada_do_lugar(depois, _L8)) == ("8", "7")
    for lugar in (lugar_de(PCI_A, "4"), lugar_de(PCI_A, "3")):
        assert entrada_do_lugar(depois, lugar) == entrada_do_lugar(antes, lugar)


def test_trocar_de_novo_desfaz(disco_c20):
    assert ee.declarar_a_velocidade("9", 3).gravou
    antes = _lido(disco_c20)
    assert ee.trocar_as_entradas("7", "8").gravou
    assert _lido(disco_c20) != antes
    assert ee.trocar_as_entradas("8", "7").gravou
    assert _lido(disco_c20) == antes


def test_o_arquivo_de_antes_abre_igual_e_a_primeira_escrita_traz_o_identificador(tmp_path):
    faces = [{"nome": "Frente do gabinete", "portas": ["1"], "perto": True},
             {"nome": "Atrás do gabinete", "portas": ["2"]}, {"nome": "Estante", "portas": ["3"]}]
    alvo = gravar_o_arquivo_de_antes(tmp_path, {"mapa": {"faces": faces}})
    antes = carregar_maquina().mapa.faces
    assert [f.nome for f in antes] == [f["nome"] for f in faces]
    assert maquina.gravar_maquina({"mesa": {"linha_de_visada": "livre"}})
    gravadas = json.loads(alvo.read_text(encoding="utf-8"))["mapa"]["faces"]
    assert [(f["nome"], f.get("id")) for f in gravadas] == [
        ("Frente do gabinete", "frente"), ("Atrás do gabinete", "atras"), ("Estante", None)]
    assert carregar_maquina().mapa.faces == antes
    so_o_id = [{c: v for c, v in f.items() if c != "nome" or "id" not in f} for f in gravadas]
    gravar_o_arquivo_de_antes(tmp_path, {"mapa": {"faces": so_o_id}})
    assert carregar_maquina().mapa.faces == antes
    assert {*ee.LUGARES_DA_PORTA, *ee.FACES} == set(maquina.LUGARES_DE_FABRICA.values())


def test_o_hub_declarado_vai_com_o_buraco(disco_c20):
    documento = _lido(disco_c20)
    faces = documento["mapa"]["faces"]
    faces[2]["nome"] = ee.FACE_DO_HUB_DECLARADO.format(numero="3")
    documento["mapa"]["portas"]["3"]["liga"] = "hub"
    assert declarar_a_maquina(documento).gravou

    assert ee.trocar_as_entradas("3", "5").gravou
    depois = carregar_maquina()
    nomes = [f.nome for f in depois.mapa.faces]
    assert ee.FACE_DO_HUB_DECLARADO.format(numero="5") in nomes
    assert ee.FACE_DO_HUB_DECLARADO.format(numero="3") not in nomes
    assert depois.mapa.faces[2].portas == [str(n) for n in range(9, 16)]
    assert (depois.mapa.portas["5"].liga, depois.mapa.portas["3"].liga) == ("hub", None)


@pytest.mark.parametrize(("um", "outro", "frase"), [
    ("7", "7", ee.RECUSA_A_MESMA_ENTRADA),
    ("7", "99", ee.RECUSA_FORA_DO_MAPA),
    ("7", "8a", ee.RECUSA_FORA_DO_MAPA),
    ("7", "5.1", ee.RECUSA_FORA_DO_MAPA),
])
def test_as_recusas_dizem_a_frase_do_dono_c20(disco_c20, um, outro, frase):
    guardado = disco_c20.read_bytes()
    with pytest.raises(ValueError) as erro:
        ee.trocar_as_entradas(um, outro)
    assert str(erro.value) == frase
    assert disco_c20.read_bytes() == guardado


def test_nenhuma_das_duas_mapeada_recusa(disco_c20):
    documento = _lido(disco_c20)
    documento["mapa"]["faces"][0]["portas"] += ["16", "17"]
    assert declarar_a_maquina(documento).gravou
    guardado = disco_c20.read_bytes()
    with pytest.raises(ValueError) as erro:
        ee.trocar_as_entradas("16", "17")
    assert str(erro.value) == ee.RECUSA_NENHUMA_MAPEADA
    assert disco_c20.read_bytes() == guardado


def test_o_nome_que_morava_no_lugar_nao_anda_com_o_buraco(tmp_path):
    gravar_o_arquivo_de_antes(tmp_path, _a_maquina_do_usuario())
    assert ee.trocar_as_entradas("1", "2").gravou
    depois = carregar_maquina()
    assert ee.rotulo_do_numero("1", maquina=depois) == "Meio"
    assert ee.rotulo_do_numero("2", maquina=depois) == "Entrada 2"
    assert depois.mapa.portas["1"].caminho == "1-3"


def test_a_troca_sobrevive_ao_examinar_e_a_um_mapear_de_novo(disco_c20):
    from hefesto_dualsense4unix.integrations.censo_do_barramento import Censo
    from hefesto_dualsense4unix.interface import arranjo_desta_maquina
    from tests.unit.apoio_o_nome_da_entrada_e_da_posicao import PCI_B

    assert ee.trocar_as_entradas("7", "8").gravou
    trocado = carregar_maquina()
    assert trocado.mapa.portas["8"].caminho == "1-5"

    relido = arranjo_desta_maquina.reexaminar(ler_o_barramento=lambda: Censo())
    assert relido is not None
    assert relido["rotulos"]["7"]["rotulo"] == "Sete"
    assert relido["rotulos"]["8"]["rotulo"] == "Oito"
    assert (relido["declarado"]["7"].get("usb"), relido["declarado"]["8"].get("usb")) == (3, 2)

    controladores = {1: PCI_A, 3: PCI_B}
    feita = ee._gravar_as_portas(
        [(ee.PortaVista(lugar=_L7, caminho="1-5"), ("usb1-port5",))],
        ee.FACE_ATRAS,
        maquina=trocado,
        controladores=controladores,
    )
    assert feita.gravou and feita.entrada == "8"
    depois = carregar_maquina()
    assert (depois.mapa.portas["7"].caminho, depois.mapa.portas["8"].caminho) == ("1-6", "1-5")
    assert (depois.mapa.portas["7"].nome, depois.mapa.portas["8"].nome) == ("Sete", "Oito")
    assert entrada_do_lugar(depois, _L7) == "8"
    assert entrada_do_lugar(depois, _L8) == "7"


IDENTIDADE_P3 = "aa:bb:cc:00:00:33"


IDENTIDADE_P4 = "aa:bb:cc:00:00:44"


DOCTOR_C21 = Path(__file__).resolve().parents[2] / "scripts" / "doctor.sh"


APP_ID = "hefesto-dualsense4unix"


class Mesa:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        self.b = EnsaioDoGadget(monkeypatch, tmp_path)
        self.ug = self.b.ug
        self.relogio = [100.0]
        self.enumerados: dict[str, tuple[str, str]] = {}
        raiz = tmp_path / "module"
        raiz.mkdir()
        for nome in pad_usb.MODULOS_DO_GADGET:
            (raiz / nome).mkdir()
        lib = tmp_path / "lib-modules"
        lib.mkdir()
        (lib / "modules.dep").write_text("")
        (lib / "modules.builtin").write_text("")
        monkeypatch.setattr(
            self.ug, "CONTRATO_QUE_FALTA",
            lambda: pad_usb.contrato_que_falta(raiz_modulos=str(raiz), lib_modules=str(lib)),
        )
        monkeypatch.setattr(self.ug, "HIDRAW_DO_GADGET", self.enumerados.get)
        monkeypatch.setattr(self.ug, "_CONTRATOS_JA_AVISADOS", set())
        self.espiao = _EspiaoDoDiario(self.ug.logger)
        monkeypatch.setattr(self.ug, "logger", self.espiao)

    def pad(self, player: int, identidade: str) -> Any:
        return self.b.pad(player=player, identity=identidade, time_fn=lambda: self.relogio[0])

    def serial(self, pad: Any) -> str:
        return pad_usb.serial_do_pad(pad.mac, pad.player)

    def nao_enumera(self, pad: Any) -> None:
        self.relogio[0] += 16.0 * (1 + len(self.ug._FILA_DA_ENUMERACAO))
        assert self.ate(lambda: pad._gadget_falhou)
        pad.pump_ff()
        assert pad._gadget is None and pad.is_active

    def ate(self, condicao: Callable[[], bool]) -> bool:
        return self.b.esperar(condicao, segundos=TRAVA_S)

    def eventos(self, nome: str) -> int:
        return sum(1 for _nivel, evento in self.espiao.eventos if evento == nome)

    def tentar(self, pad: Any) -> None:
        pad.pump_ff()
        for _ in range(3):
            pedido = pad._pedido_ao_broker
            if pedido is None:
                return
            assert pedido.esperar(TRAVA_S)
            pad.pump_ff()


@pytest.fixture
def mesa_c21(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Mesa:
    return Mesa(monkeypatch, tmp_path)


class TestAFalhaDeUmNaoViraAFalhaDeTodos:
    def test_o_p3_que_nao_enumera_volta_ao_uhid_e_o_p4_nasce_em_usb(self, mesa_c21):
        p3 = mesa_c21.pad(3, IDENTIDADE_P3)
        p4 = mesa_c21.pad(4, IDENTIDADE_P4)
        try:
            assert p3.start() and p3._gadget is not None
            mesa_c21.nao_enumera(p3)
            assert pad_usb.porque_sem_porta(IDENTIDADE_P3) == "nao_enumerou"

            assert p4.start()
            assert p4._gadget is not None
            mesa_c21.enumerados[mesa_c21.serial(p4)] = ("hidraw9", INTERFACE_DO_GADGET)
            assert mesa_c21.ate(lambda: p4.is_bound)
            assert mesa_c21.eventos("pad_usb_sem_contrato_fica_o_uhid") == 0
            assert pad_usb.contrato_que_faltou_ao_montar() == []
        finally:
            p3.stop()
            p4.stop()

    def test_sem_jogo_o_p3_tenta_de_novo_uma_vez_e_com_jogo_espera(self, mesa_c21):
        p3 = mesa_c21.pad(3, IDENTIDADE_P3)
        try:
            assert p3.start()
            mesa_c21.nao_enumera(p3)
            assert len(mesa_c21.b.pedidos) == 1
            mesa_c21.b.jogo_aberto = True
            for _ in range(3):
                mesa_c21.relogio[0] += 10.0
                p3.pump_ff()
            assert len(mesa_c21.b.pedidos) == 1
            mesa_c21.b.jogo_aberto = False
            mesa_c21.relogio[0] += 10.0
            mesa_c21.tentar(p3)
            assert len(mesa_c21.b.pedidos) == 2 and p3._gadget is not None
            mesa_c21.enumerados[mesa_c21.serial(p3)] = ("hidraw7", INTERFACE_DO_GADGET)
            assert mesa_c21.ate(lambda: p3.is_bound)
            assert pad_usb.porta_fora(3) is False
        finally:
            p3.stop()

    def test_duas_falhas_seguidas_tiram_so_a_porta_do_p3(self, mesa_c21):
        p3 = mesa_c21.pad(3, IDENTIDADE_P3)
        try:
            assert p3.start()
            mesa_c21.nao_enumera(p3)
            assert mesa_c21.eventos("pad_usb_porta_fora") == 0
            mesa_c21.relogio[0] += 10.0
            mesa_c21.tentar(p3)
            assert len(mesa_c21.b.pedidos) == 2
            mesa_c21.nao_enumera(p3)
            assert mesa_c21.eventos("pad_usb_porta_fora") == 1
            assert pad_usb.porta_fora(3) is True
            for _ in range(3):
                mesa_c21.relogio[0] += 10.0
                p3.pump_ff()
            assert len(mesa_c21.b.pedidos) == 2
        finally:
            p3.stop()
        p3 = mesa_c21.pad(3, IDENTIDADE_P3)
        p4 = mesa_c21.pad(4, IDENTIDADE_P4)
        try:
            assert p3.start() and p3._gadget is None
            assert pad_usb.porque_sem_porta(IDENTIDADE_P3) == "porta_fora"
            assert mesa_c21.eventos("pad_usb_porta_fora") == 2
            assert p4.start() and p4._gadget is not None
            assert len(mesa_c21.b.pedidos) == 3
        finally:
            p3.stop()
            p4.stop()

    def test_o_p3_novo_do_lancamento_seguinte_tenta_o_gadget(self, mesa_c21):
        p3 = mesa_c21.pad(3, IDENTIDADE_P3)
        try:
            assert p3.start()
            mesa_c21.nao_enumera(p3)
        finally:
            p3.stop()
        p3 = mesa_c21.pad(3, IDENTIDADE_P3)
        try:
            assert p3.start() and p3._gadget is not None
            mesa_c21.enumerados[mesa_c21.serial(p3)] = ("hidraw7", INTERFACE_DO_GADGET)
            assert mesa_c21.ate(lambda: p3.is_bound)
            mesa_c21.relogio[0] += 20.0
            p3.pump_ff()
            assert pad_usb.anotar_falha_da_porta(3) == 1
        finally:
            p3.stop()


class TestALeituraQueFalhaPerguntaEDorme:
    def test_vinte_enomem_dao_uma_linha_e_o_fio_dorme(self, mesa_c21, monkeypatch):
        mesa_c21.enumerados["*"] = ("hidraw9", INTERFACE_DO_GADGET)
        monkeypatch.setattr(mesa_c21.ug, "HIDRAW_DO_GADGET", lambda _s: mesa_c21.enumerados["*"])
        monkeypatch.setattr(mesa_c21.ug, "_GADGET_VIGIA_S", 0.05)
        p1 = mesa_c21.pad(1, "aa:bb:cc:00:00:11")
        tentativas: list[float] = []
        alvo: list[int] = []
        ler = os.read

        def ler_com_falha(fd: int, n: int) -> bytes:
            if alvo and fd == alvo[0] and len(tentativas) < 20:
                tentativas.append(time.monotonic())
                raise OSError(errno.ENOMEM, "Cannot allocate memory")
            return ler(fd, n)

        try:
            assert p1.start()
            assert mesa_c21.ate(lambda: p1.is_bound)
            assert mesa_c21.b.jogo is not None
            alvo.append(p1._fd)
            monkeypatch.setattr(os, "read", ler_com_falha)
            mesa_c21.b.jogo.send(bytes([0x02]) + bytes(47))
            assert mesa_c21.ate(lambda: len(tentativas) >= 20)
            assert mesa_c21.ate(lambda: p1.output_count >= 1)
        finally:
            monkeypatch.setattr(os, "read", ler)
            p1.stop()
        assert mesa_c21.eventos("pad_usb_leitura_falhou") == 1
        intervalos = [b - a for a, b in itertools.pairwise(tentativas)]
        assert min(intervalos) >= 0.04
        assert p1._gadget_caiu is False

    def test_a_rajada_que_nao_acaba_se_diz_durante_e_nao_so_no_fim(self, mesa_c21, monkeypatch):
        monkeypatch.setattr(
            mesa_c21.ug, "HIDRAW_DO_GADGET", lambda _s: ("hidraw9", INTERFACE_DO_GADGET)
        )
        monkeypatch.setattr(mesa_c21.ug, "_GADGET_VIGIA_S", 0.02)
        monkeypatch.setattr(mesa_c21.ug, "_GADGET_RAJADA_LONGA_S", 0.15)
        p1 = mesa_c21.pad(1, "aa:bb:cc:00:00:11")
        alvo: list[int] = []
        ler = os.read

        def ler_com_falha(fd: int, n: int) -> bytes:
            if alvo and fd == alvo[0]:
                raise OSError(errno.ENOMEM, "Cannot allocate memory")
            return ler(fd, n)

        try:
            assert p1.start()
            assert mesa_c21.ate(lambda: p1.is_bound)
            assert mesa_c21.b.jogo is not None
            alvo.append(p1._fd)
            monkeypatch.setattr(os, "read", ler_com_falha)
            mesa_c21.b.jogo.send(bytes([0x02]) + bytes(47))
            assert mesa_c21.ate(
                lambda: mesa_c21.eventos("pad_usb_leitura_falhou") >= 2
            )
        finally:
            monkeypatch.setattr(os, "read", ler)
            p1.stop()
        assert p1._gadget_caiu is False
        assert mesa_c21.eventos("vpad_parou") == 1

    @pytest.mark.parametrize(
        ("erro", "linhas"), [(errno.ENOMEM, 0), (errno.EIO, 1)], ids=["enomem", "eio"]
    )
    def test_a_leitura_que_falha_com_o_gadget_sumido_derruba_o_pad(
        self, mesa_c21, monkeypatch, erro, linhas
    ):
        achado: dict[str, tuple[str, str]] = {"*": ("hidraw9", INTERFACE_DO_GADGET)}
        monkeypatch.setattr(mesa_c21.ug, "HIDRAW_DO_GADGET", lambda _s: achado.get("*"))
        monkeypatch.setattr(mesa_c21.ug, "_GADGET_VIGIA_S", 0.02)
        p1 = mesa_c21.pad(1, "aa:bb:cc:00:00:11")
        alvo: list[int] = []
        ler = os.read

        def ler_com_falha(fd: int, n: int) -> bytes:
            if alvo and fd == alvo[0]:
                raise OSError(erro, os.strerror(erro))
            return ler(fd, n)

        try:
            assert p1.start()
            assert mesa_c21.ate(lambda: p1.is_bound)
            assert mesa_c21.b.jogo is not None
            alvo.append(p1._fd)
            achado.clear()
            monkeypatch.setattr(os, "read", ler_com_falha)
            mesa_c21.b.jogo.send(bytes([0x02]) + bytes(47))
            assert mesa_c21.ate(lambda: mesa_c21.eventos("pad_usb_caiu_fica_o_uhid") >= 1)
        finally:
            monkeypatch.setattr(os, "read", ler)
            p1.stop()
        assert mesa_c21.eventos("pad_usb_caiu_fica_o_uhid") == 1
        assert mesa_c21.eventos("pad_usb_leitura_falhou") == linhas


def _linha_c21(evento: str, campos: str = "", nivel: str = "info") -> str:
    return (
        "2026-10-12T14:20:46.008817-03:00 maquina hefesto-dualsense4unix[1]: "
        f"2026-10-12T14:20:46.008729 [{nivel:<9}] {evento:<30} {campos}"
    ).rstrip()


SUBIDA = _linha_c21("daemon_starting", "paused=False poll_hz=60")


class TestQuemFicouNoUhid:
    def test_o_diario_diz_cada_jogador_e_o_porque(self):
        linhas = [
            _linha_c21("pad_usb_nao_enumerou_fica_o_uhid", "player=4 prazo_s=15.0", "warning"),
            SUBIDA,
            _linha_c21("pad_usb_enumerou", "gadget=hefesto-pad-0 hidraw=hidraw8 player=1"),
            _linha_c21("pad_usb_nao_enumerou_fica_o_uhid", "player=3 prazo_s=15.0", "warning"),
            _linha_c21("uhid_device_created", "mac=02:fe:00:00:00:03 name=x player=3"),
            _linha_c21("pad_usb_caiu_fica_o_uhid", "gadget=hefesto-pad-1 player=2", "warning"),
            _linha_c21("pad_usb_porta_fora", "falhas=2 player=4", "warning"),
        ]
        assert pad_usb.quem_ficou_no_uhid(linhas) == {
            2: "caiu", 3: "nao_enumerou", 4: "porta_fora",
        }

    def test_o_que_enumerou_depois_sai_da_lista(self):
        linhas = [
            SUBIDA,
            _linha_c21("pad_usb_nao_enumerou_fica_o_uhid", "player=3 prazo_s=15.0", "warning"),
            _linha_c21("pad_usb_enumerou", "gadget=hefesto-pad-2 hidraw=hidraw9 player=3"),
        ]
        assert pad_usb.quem_ficou_no_uhid(linhas) == {}

    def test_o_pad_que_parou_sai_da_conta_e_a_porta_fora_volta_com_o_novo(self):
        linhas = [
            SUBIDA,
            _linha_c21("pad_usb_nao_enumerou_fica_o_uhid", "player=3 prazo_s=15.0", "warning"),
            _linha_c21("uhid_device_created", "mac=02:fe:00:00:00:03 name=x player=3"),
            _linha_c21("pad_usb_nao_enumerou_fica_o_uhid", "player=4 prazo_s=15.0", "warning"),
            _linha_c21("vpad_parou", "player=3"),
        ]
        so_o_p4 = {4: "nao_enumerou"}
        assert pad_usb.quem_ficou_no_uhid(linhas) == so_o_p4
        linhas += [
            _linha_c21("pad_usb_porta_fora", "falhas=2 player=3"),
            _linha_c21("uhid_device_created", "mac=02:fe:00:00:00:03 name=x player=3"),
        ]
        assert pad_usb.quem_ficou_no_uhid(linhas) == {
            3: "porta_fora", 4: "nao_enumerou",
        }

    def test_sem_contrato_vale_para_quem_nasce_depois(self):
        linhas = [
            SUBIDA,
            _linha_c21("pad_usb_sem_contrato_fica_o_uhid", "contratos=['usbip_vudc']", "warning"),
            _linha_c21("uhid_device_created", "mac=02:fe:00:00:00:01 name=x player=1"),
            _linha_c21("uhid_device_created", "mac=02:fe:00:00:00:02 name=x player=2"),
        ]
        assert pad_usb.quem_ficou_no_uhid(linhas) == {1: "sem_contrato", 2: "sem_contrato"}

    def test_sem_a_subida_do_daemon_e_nao_sei(self):
        assert pad_usb.quem_ficou_no_uhid([]) is None
        assert pad_usb.quem_ficou_no_uhid(
            [_linha_c21("pad_usb_nao_enumerou_fica_o_uhid", "player=3", "warning")]
        ) is None


def _doctor_c21(lar: Path, diario: list[str]) -> str:
    binario = lar / "bin"
    binario.mkdir(exist_ok=True)
    (lar / "diario.txt").write_text("\n".join(diario) + "\n", encoding="utf-8")
    journal = binario / "journalctl"
    journal.write_text(f'#!/bin/sh\ncat "{lar}/diario.txt"\n', encoding="utf-8")
    journal.chmod(0o755)
    pasta = lar / APP_ID
    pasta.mkdir(exist_ok=True)
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.bind(str(pasta / f"{APP_ID}.sock"))
    sock.close()
    res = subprocess.run(
        ["bash", "-c",
         f'set --; source "{DOCTOR_C21}"; '
         f"_python_do_produto() {{ printf '%s\\n' '{sys.executable}'; }}; "
         "check_o_pad_no_uhid"],
        capture_output=True, text=True, timeout=60, check=False,
        env={"PATH": f"{binario}:/usr/bin:/bin", "XDG_RUNTIME_DIR": str(lar), "HOME": str(lar)},
    )
    assert res.returncode == 0
    return res.stdout


@pytest.fixture
def lar(tmp_path: Path) -> Path:
    pasta = tmp_path / "lar"
    pasta.mkdir()
    return pasta


class TestODoctorLeOQueODaemonViu:
    def test_o_p3_no_uhid_aparece_com_o_porque_e_o_efeito(self, lar):
        saida = _doctor_c21(lar, [
            SUBIDA,
            _linha_c21("pad_usb_enumerou", "gadget=hefesto-pad-0 hidraw=hidraw8 player=1"),
            _linha_c21("pad_usb_nao_enumerou_fica_o_uhid", "player=3 prazo_s=15.0", "warning"),
        ])
        assert "[WARN]" in saida and "jogador 3" in saida
        assert "não enumerou" in saida and "varre o áudio" in saida
        assert "jogador 1" not in saida

    def test_o_diario_vazio_e_nao_sei(self, lar):
        saida = _doctor_c21(lar, [])
        assert "não sei" in saida
        assert "[ OK ]" not in saida and "[WARN]" not in saida

    def test_todos_em_usb_e_ok(self, lar):
        saida = _doctor_c21(lar, [
            SUBIDA,
            _linha_c21("pad_usb_enumerou", "gadget=hefesto-pad-0 hidraw=hidraw8 player=1"),
        ])
        assert "[ OK ]" in saida and "[WARN]" not in saida

    def test_o_pad_que_parou_nao_fica_no_uhid_do_doctor(self, lar):
        saida = _doctor_c21(lar, [
            SUBIDA,
            _linha_c21("pad_usb_nao_enumerou_fica_o_uhid", "player=3 prazo_s=15.0", "warning"),
            _linha_c21("vpad_parou", "player=3"),
        ])
        assert "[ OK ]" in saida and "[WARN]" not in saida


def test_as_marcas_do_f_hid_sao_as_do_fonte_e_as_do_install():
    import hashlib

    pasta = RAIZ / "assets/dkms/usb-f-hid"
    fonte = (pasta / "f_hid.c").read_bytes()
    lib = (RAIZ / "scripts/dkms_lib.sh").read_text(encoding="utf-8")
    base = (pasta / "patch/BASELINE").read_text(encoding="utf-8")
    do_install = re.search(r"^DKMS_MARCAS_DO_USB_F_HID=\((.*)\)$", lib, re.M)
    assert do_install is not None
    assert (tuple(do_install[1].split()) == pad_usb.MARCAS_DO_F_HID
            == tuple(re.findall(r"^module_param\((\w+), bool, 0444\);$", fonte.decode(), re.M)))
    assert f"SHA256_PATCHED_C={hashlib.sha256(fonte).hexdigest()}\n" in base
    assert re.findall(r"^PATCH=(.+)$", base, re.M) == sorted(
        x.name for x in (pasta / "patch").glob("*.patch"))


def test_o_modulo_sem_a_versao_nova_se_diz_no_doctor_e_no_diario(tmp_path, monkeypatch):
    marcas = tmp_path / "usb_f_hid" / "parameters"
    marcas.mkdir(parents=True)
    for marca in ("get_report_sized", "get_report_refuses"):
        (marcas / marca).write_text("Y\n")
    saida = subprocess.run(
        ["bash", "-c", f'set --; source "{DOCTOR}"; check_hefesto_usb_f_hid_dkms'],
        capture_output=True, text=True, timeout=60, check=True,
        env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "HEFESTO_SYS_MODULE": str(tmp_path)},
    ).stdout
    assert "sem a marca hid_version_0111" in saida and "botões trocados" in saida
    assert pad_usb.medir_a_marca_do_f_hid(str(marcas)) is False
    ditos: list[dict[str, Any]] = []
    monkeypatch.setattr(uhid, "_F_HID_SEM_MARCA_AVISADO", [])
    monkeypatch.setattr(uhid.logger, "warning", lambda _e, **c: ditos.append(c))
    uhid._avisar_o_f_hid_sem_marca()
    assert ditos[0]["faltam"] == ["hid_version_0111"]
    assert ditos[0]["efeito"] == "o jogo que lê pelo SDL sem o hidraw troca os botões"


@pytest.mark.parametrize("ja_montado", [False, True])
@pytest.mark.parametrize(("falta", "fica_no_uhid"), [
    ("get_report_sized", True), ("hid_version_0111", False), (None, False)])
def test_com_o_f_hid_de_fabrica_o_pad_sobe_pelo_uhid(monkeypatch, tmp_path, ja_montado, falta, fica_no_uhid):
    marcas = tmp_path / "usb_f_hid" / "parameters"
    marcas.mkdir(parents=True)
    for marca in pad_usb.MARCAS_DO_F_HID:
        if marca != falta:
            (marcas / marca).write_text("Y\n")
    medir = pad_usb.medir_a_marca_do_f_hid
    monkeypatch.setattr(pad_usb, "medir_a_marca_do_f_hid", lambda: medir(str(marcas)))
    monkeypatch.setattr(uhid, "CONTRATO_QUE_FALTA", lambda: [])
    monkeypatch.setattr(uhid, "QUIRK_DO_PAR", lambda _par: False)
    pad = SimpleNamespace(_sem_gadget=False, blueprint={"descriptor": b"\x05"}, identity=IDENTIDADE_P3,
                          mac="02:fe:00:00:00:03", player=3, product=0x0CE6, _gadget_na_mao=None)
    if ja_montado:
        desceram: list[Any] = []
        montou: list[int] = []
        monkeypatch.setattr(uhid._DESCIDA_AO_BROKER, "descer", lambda g, _p: desceram.append(g))
        def escrever(_fd: int, _id: int, _dados: bytes) -> None:
            montou.append(1)
            raise ValueError
        monkeypatch.setattr(pad_usb, "escrever_get_report", escrever)
        gadget = SimpleNamespace(fd=9)
        assert uhid._o_pad_em_usb(pad, {uhid._FEATURES_DO_PROBE[0]: b"x"}, gadget) is False
        assert desceram == [gadget]
        assert (montou == []) is fica_no_uhid
    else:
        assert (uhid._o_pedido_do_gadget(pad) is None) is fica_no_uhid
    if fica_no_uhid:
        assert pad_usb.porque_sem_porta(IDENTIDADE_P3) == "f_hid_de_fabrica"
        linhas = [SUBIDA, _linha_c21("pad_usb_f_hid_de_fabrica_fica_o_uhid", "player=3", "warning")]
        assert pad_usb.quem_ficou_no_uhid(linhas) == {3: "f_hid_de_fabrica"}


def test_a_bancada_do_gadget_nao_le_o_f_hid_deste_computador(monkeypatch, tmp_path):
    monkeypatch.setattr(pad_usb, "marcas_do_f_hid_que_faltam", lambda *_a: ("get_report_sized",))
    EnsaioDoGadget(monkeypatch, tmp_path)
    assert uhid._o_f_hid_derruba_o_jogo(SimpleNamespace(identity=IDENTIDADE_P3, player=3)) is False


class TestAMemoriaDoPadUsbNaoAtravessaOTeste:
    antes: ClassVar[dict[str, Any]] = {}

    def test_1_um_teste_suja_toda_memoria_do_modulo(self, tmp_path):
        memoria = {
            nome: valor for nome, valor in vars(pad_usb).items()
            if nome[:1] == "_" and nome[1:2].isupper()
            and isinstance(valor, dict | list | set | tuple | type(None))
        }
        type(self).antes = {nome: valor.copy() if isinstance(valor, dict | list | set) else valor
                            for nome, valor in memoria.items()}
        (tmp_path / "parametros").mkdir()
        assert pad_usb.medir_a_marca_do_f_hid(str(tmp_path / "parametros")) is False
        for nome, valor in memoria.items():
            if isinstance(valor, list):
                valor.append("sujo")
            elif isinstance(valor, dict):
                valor["sujo"] = "sujo"
            elif isinstance(valor, set):
                valor.add("sujo")
            elif nome != "_MARCAS_QUE_FALTAM":
                setattr(pad_usb, nome, ("sujo",))
        assert pad_usb.marca_do_f_hid_medida() is False

    def test_2_o_teste_seguinte_ve_o_modulo_de_fabrica(self):
        assert type(self).antes
        sujos = [nome for nome, valor in type(self).antes.items() if getattr(pad_usb, nome) != valor]
        assert sujos == []
        assert pad_usb.marca_do_f_hid_medida() is None


PCI_DO_TYPEC_480 = "0000:00:14.0"


PCI_DO_TYPEC_RAPIDO = "0000:00:0d.0"


def _ligar_ao_conector(gabinete: Gabinete, no: str, porta: str) -> None:
    alvo = gabinete.raiz / "devices" / "platform" / "USBC000:00" / "typec" / porta
    alvo.mkdir(parents=True, exist_ok=True)
    (gabinete._nos[no] / "connector").symlink_to(alvo)


def _nos_dos_furos(gabinete: Gabinete) -> list[tuple[str, ...]]:
    from hefesto_dualsense4unix.integrations.entradas_do_gabinete import furos

    return [furo.nos for furo in furos(gabinete.entradas())]


def test_as_duas_metades_da_usb_c_em_controladores_diferentes_sao_uma_entrada(tmp_path):
    from hefesto_dualsense4unix.integrations.entradas_do_gabinete import furos

    gabinete = Gabinete(tmp_path, {1: PCI_DO_TYPEC_480, 4: PCI_DO_TYPEC_RAPIDO})
    _ligar_ao_conector(gabinete, "usb1-port1", "port0")
    _ligar_ao_conector(gabinete, "usb4-port2", "port0")
    lidas = {e.no: e for e in gabinete.entradas()}
    assert lidas["usb1-port1"].conector == "port0"
    assert lidas["usb1-port2"].conector == ""
    assert not lidas["usb1-port1"].par and not lidas["usb4-port2"].par
    usb_c = [f for f in furos(gabinete.entradas()) if "usb1-port1" in f.nos]
    assert [f.nos for f in usb_c] == [("usb1-port1", "usb4-port2")]
    assert usb_c[0].rapido is True
    nos = [no for furo in _nos_dos_furos(gabinete) for no in furo]
    assert len(nos) == len(set(nos)) == PORTAS_DO_RAIZ_20 + PORTAS_DO_RAIZ_3X


def test_o_conector_junta_de_forma_transitiva_com_o_peer(tmp_path):
    gabinete = Gabinete(tmp_path, {1: PCI_DO_TYPEC_480, 2: PCI_DO_TYPEC_480,
                                   4: PCI_DO_TYPEC_RAPIDO})
    _ligar_ao_conector(gabinete, "usb2-port1", "port0")
    _ligar_ao_conector(gabinete, "usb4-port3", "port0")
    furos_lidos = _nos_dos_furos(gabinete)
    assert ("usb1-port1", "usb2-port1", "usb4-port3") in furos_lidos
    nos = [no for furo in furos_lidos for no in furo]
    assert len(nos) == len(set(nos))


def test_conectores_diferentes_sao_entradas_diferentes(tmp_path):
    gabinete = Gabinete(tmp_path, {1: PCI_DO_TYPEC_480, 4: PCI_DO_TYPEC_RAPIDO})
    _ligar_ao_conector(gabinete, "usb1-port1", "port0")
    _ligar_ao_conector(gabinete, "usb4-port2", "port1")
    furos_lidos = _nos_dos_furos(gabinete)
    assert ("usb1-port1",) in furos_lidos and ("usb4-port2",) in furos_lidos


def test_o_conector_de_forma_estranha_nao_junta(tmp_path):
    gabinete = Gabinete(tmp_path, {1: PCI_DO_TYPEC_480, 4: PCI_DO_TYPEC_RAPIDO})
    _ligar_ao_conector(gabinete, "usb1-port1", "outra-coisa")
    _ligar_ao_conector(gabinete, "usb4-port2", "outra-coisa")
    lidas = {e.no: e for e in gabinete.entradas()}
    assert lidas["usb1-port1"].conector == ""
    furos_lidos = _nos_dos_furos(gabinete)
    assert ("usb1-port1",) in furos_lidos and ("usb4-port2",) in furos_lidos


def test_sem_conector_os_furos_sao_os_do_peer_sozinho(tmp_path):
    gabinete = Gabinete(tmp_path, {1: PCI_DO_TYPEC_480, 2: PCI_DO_TYPEC_480,
                                   4: PCI_DO_TYPEC_RAPIDO})
    pares = [(f"usb1-port{n}", f"usb2-port{n}") for n in range(1, PORTAS_DO_RAIZ_3X + 1)]
    sozinhos = [(f"usb1-port{n}",) for n in range(PORTAS_DO_RAIZ_3X + 1, PORTAS_DO_RAIZ_20 + 1)]
    rapidos = [(f"usb4-port{n}",) for n in range(1, PORTAS_DO_RAIZ_3X + 1)]
    assert sorted(_nos_dos_furos(gabinete)) == sorted([*pares, *sozinhos, *rapidos])
    assert all(not e.conector for e in gabinete.entradas())


@pytest.mark.parametrize(("bus", "aparelho"), [
    (4, ("0781", "5583", ("08", "06", "50"))),
    (1, DUALSENSE),
])
def test_o_aparelho_numa_metade_ensina_a_usb_c_inteira(tmp_path, bus, aparelho):
    from hefesto_dualsense4unix.integrations.entradas_do_gabinete import entrada_de
    from hefesto_dualsense4unix.integrations.lugar_declarado import Recibo

    gabinete = Gabinete(tmp_path, {1: PCI_DO_TYPEC_480, 4: PCI_DO_TYPEC_RAPIDO})
    _ligar_ao_conector(gabinete, "usb1-port1", "port0")
    _ligar_ao_conector(gabinete, "usb4-port2", "port0")
    devpath = "2" if bus == 4 else "1"
    caminho = gabinete.plugar(bus, devpath, aparelho)
    lidas = gabinete.entradas()
    furo = entrada_de(caminho, lidas, raiz_usb=str(gabinete.lista))
    assert furo is not None and furo.nos == ("usb1-port1", "usb4-port2")
    documento = MaquinaConfig(mapa=MapaDaMesa(
        faces=[FaceDeclarada(nome="Direita", portas=["4"])], portas={}))
    gravado: list[dict[str, Any]] = []

    def gravar(declaracao: Any) -> Recibo:
        gravado.append(json.loads(json.dumps(declaracao)))
        return Recibo(True)

    assert ee.ensinar_a_entrada("4", caminho, maquina=documento, lidas=lidas,
                                gravar=gravar).gravou
    assert gravado[-1]["mapa"]["portas"]["4"]["nos"] == ["usb1-port1", "usb4-port2"]


def _usb_c_do_notebook(tmp_path: Path) -> Gabinete:
    gabinete = Gabinete(tmp_path, {2: PCI_DO_TYPEC_RAPIDO, 3: PCI_DO_TYPEC_480})
    _ligar_ao_conector(gabinete, "usb2-port1", "port0")
    _ligar_ao_conector(gabinete, "usb3-port2", "port0")
    return gabinete


LUGAR_DA_METADE_480 = lugar_de(PCI_DO_TYPEC_480, "2")


@pytest.mark.parametrize(("bus", "devpath", "aparelho"), [
    (3, "2", DUALSENSE),
    (2, "1", ("0781", "5583", ("08", "06", "50"))),
])
def test_a_usb_c_gravada_pela_metade_de_480_segue_uma_entrada_so(tmp_path, bus, devpath, aparelho):
    gabinete = _usb_c_do_notebook(tmp_path)
    caminho = gabinete.plugar(bus, devpath, aparelho)
    documento = MaquinaConfig(mapa=MapaDaMesa(
        faces=[FaceDeclarada(nome="Esquerda", portas=["4"])],
        portas={"4": PortaDeclarada(nome="USB-C", lugar=LUGAR_DA_METADE_480,
                                    nos=["usb3-port2"])}))
    mapa = ee.ler_o_mapa(maquina=documento, censo=gabinete.ler(),
                         entradas=gabinete.entradas(), storm={}, adaptadores=())
    com_o_aparelho = [(p.chave, p.nos) for p in mapa.portas if p.aparelho == caminho]
    assert com_o_aparelho == [("4", ("usb2-port1", "usb3-port2"))]


def test_a_usb_c_medida_em_pe_pelo_controle_nao_volta_para_a_conta(tmp_path, disco_c7):
    gabinete = _usb_c_do_notebook(tmp_path / "sys")
    laco = _em_pe(gabinete)
    total = laco.estado()["total"]
    ds = gabinete.plugar(3, "2", DUALSENSE)
    foto = laco.olhar()
    assert foto[ULTIMA]["gravou"] and foto[ULTIMA]["lugar"] == LUGAR_DA_METADE_480
    gravada = carregar_maquina().mapa.portas[foto[ULTIMA]["entrada"]]
    assert gravada.nos == ["usb2-port1", "usb3-port2"]
    gabinete.tirar(ds)
    assert laco.olhar()["total"] == total


def test_a_usb_c_fora_de_alcance_pela_metade_de_480_traz_as_duas(tmp_path):
    gabinete = _usb_c_do_notebook(tmp_path)
    documento = MaquinaConfig(mapa=MapaDaMesa(fora=[LUGAR_DA_METADE_480]))
    mapa = ee.ler_o_mapa(maquina=documento, censo=gabinete.ler(),
                         entradas=gabinete.entradas(), storm={}, adaptadores=())
    porta = mapa.porta(LUGAR_DA_METADE_480)
    assert porta is not None and porta.fora
    assert porta.nos == ("usb2-port1", "usb3-port2")


PENDRIVE = ("0781", "5583", ("08", "06", "50"))


USB_C_PARTIDA = {
    "rapida-antes": ({2: PCI_DO_TYPEC_RAPIDO, 3: PCI_DO_TYPEC_480}, "2-1", "3-2"),
    "rapida-depois": ({1: PCI_DO_TYPEC_480, 4: PCI_DO_TYPEC_RAPIDO}, "4-1", "1-2"),
    "quatro-barramentos": ({1: PCI_DO_TYPEC_RAPIDO, 2: PCI_DO_TYPEC_RAPIDO,
                            3: PCI_DO_TYPEC_480, 4: PCI_DO_TYPEC_480}, "2-1", "3-2"),
    "um-controlador": ({1: PCI_DO_TYPEC_480, 2: PCI_DO_TYPEC_480}, "2-2", "1-2"),
}


def _usb_c_partida(raiz: Path, qual: str) -> tuple[Gabinete, dict[str, tuple[Any, ...]]]:
    barramentos, rapida, lenta = USB_C_PARTIDA[qual]
    gabinete = Gabinete(raiz, barramentos)
    for caminho in (rapida, lenta):
        no = maquina.no_do_caminho(caminho)
        _ligar_ao_conector(gabinete, no, "port0")
        par = gabinete._nos[no] / "peer"
        if len(set(barramentos.values())) > 1 and par.is_symlink():
            (par.resolve() / "peer").unlink()
            par.unlink()
    return gabinete, {"pendrive": (int(rapida[0]), rapida[2:], PENDRIVE),
                      "controle": (int(lenta[0]), lenta[2:], DUALSENSE)}


@pytest.mark.parametrize("ligado", ["pendrive", "controle"])
@pytest.mark.parametrize("medida_com", ["pendrive", "controle"])
@pytest.mark.parametrize("qual", sorted(USB_C_PARTIDA))
def test_o_aparelho_em_qualquer_metade_da_usb_c_aparece_na_entrada_dela(
    tmp_path, disco_c7, qual, medida_com, ligado
):
    gabinete, aparelhos = _usb_c_partida(tmp_path / "sys", qual)
    medido = gabinete.plugar(*aparelhos[medida_com])
    laco = _laco(gabinete)
    laco.comecar()
    numero = laco.responder(ee.FACE_ATRAS).entrada
    gabinete.tirar(medido)
    caminho = gabinete.plugar(*aparelhos[ligado])

    censo, documento = gabinete.ler(), carregar_maquina()
    controladores = mapa_das_portas.controladores_do_censo(censo)
    assert mapa_das_portas.porta_de(documento.mapa, caminho, controladores) == numero
    assert mapa_das_portas.portas_livres(documento.mapa, censo) == ()
    assert mapa_das_portas.ocupante_de(documento.mapa, numero, censo) == caminho
    lido = ee.ler_o_mapa(maquina=documento, censo=censo, entradas=gabinete.entradas(),
                         storm={}, adaptadores=())
    assert [(p.chave, p.aparelho) for p in lido.portas] == [(numero, caminho)]
    assert _laco(gabinete).comecar()["estado"] == ee.FIM


@pytest.mark.parametrize("qual", sorted(USB_C_PARTIDA))
def test_a_usb_c_medida_pelo_pendrive_nao_volta_para_a_conta_em_pe(tmp_path, disco_c7, qual):
    gabinete, aparelhos = _usb_c_partida(tmp_path / "sys", qual)
    da_usb_c = {maquina.no_do_caminho(c) for c in USB_C_PARTIDA[qual][1:]}
    assert [v for v in _em_pe(gabinete)._vagas if da_usb_c & set(v.furo.nos)]
    medido = gabinete.plugar(*aparelhos["pendrive"])
    laco = _laco(gabinete)
    laco.comecar()
    laco.responder(ee.FACE_ATRAS)
    gabinete.tirar(medido)
    assert not [v for v in _em_pe(gabinete)._vagas if da_usb_c & set(v.furo.nos)]


def _nos_de(casa: Path) -> dict[str, list[str]]:
    return {n: p["nos"] for n, p in _no_disco(casa)["mapa"]["portas"].items()}


def _neste_boot(raiz: Path, monkeypatch, barramentos: Mapping[int, str]):
    gabinete = Gabinete(raiz, barramentos)
    pci = dict.fromkeys(barramentos.values(), "0x0c0330")
    _sys_de_mentira(raiz, fabricante="Fabricante B", modelo="Placa B", pci=pci)
    monkeypatch.setenv(maquina.RAIZ_DO_SYS_ENV, str(raiz))
    return gabinete


@pytest.mark.parametrize("de_antes_do_campo", [False, True])
@pytest.mark.parametrize("medida_no", [1, 2])
def test_a_entrada_medida_segue_o_barramento_que_troca_de_numero(
    casa, tmp_path, monkeypatch, medida_no, de_antes_do_campo
):
    gabinete = _neste_boot(tmp_path / "boot1", monkeypatch, BOOT_1)
    gabinete.plugar(medida_no, "2", PENDRIVE if medida_no == 2 else DUALSENSE)
    laco = _laco(gabinete)
    laco.comecar()
    numero = laco.responder(ee.FACE_ATRAS).entrada
    assert _nos_de(casa) == {numero: ["usb1-port2", "usb2-port2"]}
    assert _no_disco(casa)["barramentos_usb"] == {str(b): p for b, p in BOOT_1.items()}
    if de_antes_do_campo:
        documento = _no_disco(casa)
        del documento["barramentos_usb"]
        _gravar(casa, documento)

    for boot, nome in ((BOOT_2, "boot2"), (BOOT_1, "boot3")):
        gabinete = _neste_boot(tmp_path / nome, monkeypatch, boot)
        for bus in (b for b, pci in boot.items() if pci == PCI_A_C7):
            caminho = gabinete.plugar(bus, "2", PENDRIVE if bus in RAPIDOS else DUALSENSE)
            censo, documento = gabinete.ler(), carregar_maquina()
            controladores = mapa_das_portas.controladores_do_censo(censo)
            assert mapa_das_portas.porta_de(documento.mapa, caminho, controladores) == numero
            assert mapa_das_portas.portas_livres(documento.mapa, censo) == ()
            assert mapa_das_portas.ocupante_de(documento.mapa, numero, censo) == caminho
            gabinete.tirar(caminho)
        gravado = (casa / "maquina.json").read_bytes()
        carregar_maquina()
        assert (casa / "maquina.json").read_bytes() == gravado
    assert _nos_de(casa) == {numero: ["usb1-port2", "usb2-port2"]}


@pytest.mark.parametrize("de_antes_do_campo", [False, True])
@pytest.mark.parametrize("pci, devpath", [(PCI_DO_TYPEC_480, "2"), (PCI_DO_TYPEC_RAPIDO, "1")])
def test_as_duas_metades_da_usb_c_seguem_os_barramentos_que_trocam(
    casa, tmp_path, monkeypatch, pci, devpath, de_antes_do_campo
):
    antes, _, _ = USB_C_PARTIDA["quatro-barramentos"]
    documento = {"version": 1, "placa": _placa("Fabricante B", "Placa B"), "mapa": {"portas": {
        "1": {"lugar": _lugar(pci, devpath), "nos": ["usb2-port1", "usb3-port2"]}}}}
    if not de_antes_do_campo:
        documento["barramentos_usb"] = {str(bus): dono for bus, dono in antes.items()}
    _gravar(casa, documento)
    gabinete = _neste_boot(
        tmp_path / "boot2", monkeypatch, {(bus + 1) % 4 + 1: dono for bus, dono in antes.items()})
    for no in ("usb1-port2", "usb4-port1"):
        _ligar_ao_conector(gabinete, no, "port0")
        par = gabinete._nos[no] / "peer"
        (par.resolve() / "peer").unlink()
        par.unlink()
    assert sorted(carregar_maquina().mapa.portas["1"].nos) == ["usb1-port2", "usb4-port1"]


def test_os_nos_seguem_o_controlador_que_some_e_volta_e_o_mapa_esvaziado(
    casa, tmp_path, monkeypatch
):
    portas = {
        "1": {"lugar": _lugar(PCI_A_C7, "2"), "nos": ["usb1-port2", "usb4-port1"]},
        "2": {"lugar": _lugar(PCI_B, "1.3"), "nos": ["3-1-port3", "4-1-port3"]},
    }
    _neste_boot(tmp_path / "boot1", monkeypatch, BOOT_1)
    assert maquina.gravar_maquina({"mapa": {"portas": portas}})
    for nome, boot, esperado in (
        ("so-a", {1: PCI_A_C7, 2: PCI_A_C7},
         {"1": ["usb1-port2", "usb66-port1"], "2": ["65-1-port3", "66-1-port3"]}),
        ("trocado", BOOT_2,
         {"1": ["usb3-port2", "usb2-port1"], "2": ["1-1-port3", "2-1-port3"]}),
    ):
        _neste_boot(tmp_path / nome, monkeypatch, boot)
        carregar_maquina()
        assert _nos_de(casa) == esperado

    assert maquina.gravar_maquina_com_descartes({"mapa": {}}, substituir=("mapa",)).gravou
    _neste_boot(tmp_path / "de-volta", monkeypatch, BOOT_1)
    assert maquina.gravar_maquina({"mapa": {"portas": portas}})
    carregar_maquina()
    assert _nos_de(casa) == {n: p["nos"] for n, p in portas.items()}


def _usb_c_em_duas_entradas(qual: str) -> dict[str, dict[str, Any]]:
    _, rapida, lenta = USB_C_PARTIDA[qual]
    return {n: {"lugar": _lugar(pci, c[2:]), "nos": [maquina.no_do_caminho(c)]}
            for n, pci, c in (("1", PCI_DO_TYPEC_RAPIDO, rapida), ("2", PCI_DO_TYPEC_480, lenta))}


@pytest.mark.parametrize("qual", ["rapida-antes", "rapida-depois"])
def test_a_usb_c_gravada_em_duas_entradas_ocupa_so_a_do_controle(
    casa, tmp_path, monkeypatch, qual
):
    outra = {"rapida-antes": "rapida-depois", "rapida-depois": "rapida-antes"}[qual]
    _gravar(casa, {"version": 1, "placa": _placa("Fabricante B", "Placa B"),
                   "mapa": {"faces": [{"nome": "Atrás", "portas": ["1", "2"]}],
                            "portas": _usb_c_em_duas_entradas(outra)}})
    gabinete, aparelhos = _usb_c_partida(tmp_path / "sys", qual)
    _sys_de_mentira(tmp_path / "sys", fabricante="Fabricante B", modelo="Placa B",
                    pci=dict.fromkeys(gabinete.barramentos.values(), "0x0c0330"))
    monkeypatch.setenv(maquina.RAIZ_DO_SYS_ENV, str(tmp_path / "sys"))
    controle = gabinete.plugar(*aparelhos["controle"])
    documento, censo = carregar_maquina(), gabinete.ler()
    assert _nos_de(casa) == {n: p["nos"] for n, p in _usb_c_em_duas_entradas(qual).items()}
    assert mapa_das_portas.portas_livres(documento.mapa, censo) == ("1",)
    lido = ee.ler_o_mapa(maquina=documento, censo=censo, entradas=gabinete.entradas(),
                         storm={}, adaptadores=())
    assert [p.chave for p in lido.portas if p.aparelho == controle] == ["2"]


def test_a_entrada_com_o_lugar_do_caminho_vence_a_que_so_o_tem_nos_nos():
    portas = _usb_c_em_duas_entradas("rapida-antes")
    portas["1"]["nos"] = portas["2"]["nos"] = ["usb2-port1", "usb3-port2"]
    documento = MaquinaConfig(mapa=MapaDaMesa(portas=portas))
    for caminho, numero in (("2-1", "1"), ("3-2", "2")):
        assert ee.nome_da_porta(caminho, maquina=documento, controladores=USB_C_PARTIDA[
            "rapida-antes"][0]) == ee.rotulo_do_numero(numero, maquina=documento)


def test_a_usb_c_fora_de_alcance_medida_pela_metade_rapida_aparece_uma_vez_so(tmp_path, disco_c7):
    gabinete, aparelhos = _usb_c_partida(tmp_path / "sys", "rapida-antes")
    assert maquina.gravar_maquina({"mapa": {"fora": [LUGAR_DA_METADE_480]}})
    gabinete.plugar(*aparelhos["pendrive"])
    laco = _laco(gabinete)
    laco.comecar()
    numero = laco.responder(ee.FACE_ATRAS).entrada
    lido = ee.ler_o_mapa(maquina=carregar_maquina(), censo=gabinete.ler(),
                         entradas=gabinete.entradas(), storm={}, adaptadores=())
    assert [(p.chave, p.fora) for p in lido.portas] == [(numero, False)]


def test_o_adaptador_na_outra_metade_da_usb_c_diz_o_nome_da_entrada(monkeypatch):
    from hefesto_dualsense4unix.integrations.mesa_de_radio import Adaptador, Mesa
    from hefesto_dualsense4unix.interface.pacotes import Contexto, a08_conexoes, em_fundo

    controladores, rapida, lenta = USB_C_PARTIDA["rapida-antes"]
    documento = MaquinaConfig(mapa=MapaDaMesa(portas={"7": PortaDeclarada(
        lugar=_lugar(PCI_DO_TYPEC_RAPIDO, rapida[2:]),
        nos=[maquina.no_do_caminho(c) for c in (rapida, lenta)])}))
    esperado = ee.rotulo_do_numero("7", maquina=documento)
    assert ee.nome_da_porta(lenta, maquina=documento, controladores=controladores) == esperado
    ligado = Adaptador("hci0", busnum=3, devpath="2", controlador_pci=PCI_DO_TYPEC_480)
    lido = bd.AdaptadorDoBluez("/org/bluez/hci0", "hci0", "AA:BB:CC:00:00:0F", lugar=ligado.lugar)
    monkeypatch.setattr(em_fundo, "LER_NA_HORA", True)
    monkeypatch.setattr(em_fundo, "_FUNDO", {})
    monkeypatch.setattr(em_fundo, "ler_o_bluez", lambda: ((lido,), ()))
    monkeypatch.setattr(a08_conexoes, "_mesa_do_radio", lambda recarregar=False: Mesa((ligado,)))
    monkeypatch.setattr(a08_conexoes, "_ler_a_maquina", lambda: (documento, controladores))
    cena = a08_conexoes.cena_do_radio(Contexto(state={}, conectados=[], mesa=[]))
    assert [lug["entrada"] for lug in cena["lugares"]] == [esperado]


@pytest.mark.parametrize("devpath", ["2", "2.3"])
def test_a_entrada_ausente_na_primeira_leitura_se_acerta_quando_volta(
    casa, tmp_path, monkeypatch, devpath
):
    antigos = [maquina.no_do_caminho(f"{bus}-{devpath}") for bus in (3, 4)]
    _gravar(casa, {"version": 1, "placa": _placa("Fabricante B", "Placa B"), "mapa": {"portas": {
        "1": {"lugar": _lugar(PCI_B, devpath), "nos": antigos}}}})
    _neste_boot(tmp_path / "ausente", monkeypatch,
                BOOT_2 if "." in devpath else dict.fromkeys((1, 2), PCI_DO_TYPEC_480))
    carregar_maquina()
    assert _nos_de(casa) == {"1": antigos}
    gabinete = _neste_boot(tmp_path / "volta", monkeypatch, BOOT_2)
    if "." in devpath:
        for bus in (1, 2):
            gabinete.plugar(bus, "2", HUB, portas=4)
    carregar_maquina()
    assert _nos_de(casa) == {"1": [maquina.no_do_caminho(f"{b}-{devpath}") for b in (1, 2)]}


def test_os_caminhos_da_porta_seguem_o_lugar_e_so_os_nos_que_ainda_sao_dele():
    ctl = {1: PCI_DO_TYPEC_RAPIDO, 2: PCI_DO_TYPEC_RAPIDO, 3: PCI_DO_TYPEC_480,
           4: PCI_DO_TYPEC_480}
    usb_c = ["usb2-port1", "usb3-port2"]
    for pci, devpath, nos, esperado in (
        (PCI_DO_TYPEC_480, "2", usb_c, ("3-2", "2-1")),
        (PCI_DO_TYPEC_RAPIDO, "1", usb_c, ("2-1", "3-2")),
        (PCI_DO_TYPEC_480, "5", usb_c, ("3-5",)),
        (PCI_DO_TYPEC_480, "2", [], ("3-2",)),
        (PCI_DO_TYPEC_480, "2", ["usb3-port2"], ("3-2",)),
        (PCI_DO_TYPEC_480, "2", ["usb4-port2"], ("3-2", "4-2")),
        (PCI_DO_TYPEC_480, "3", ["usb3-port3", "usb4-port2"], ("3-3", "4-2")),
        (PCI_DO_TYPEC_480, "2.3", ["2-1-port3", "3-2-port3"], ("3-2.3", "2-1.3")),
    ):
        porta = PortaDeclarada(lugar=lugar_de(pci, devpath), nos=nos)
        assert maquina.caminhos_da_porta(porta, ctl) == esperado, (pci, devpath, nos)
        assert maquina.caminho_da_porta(porta, ctl) == esperado[0]


@pytest.mark.parametrize("vendor", ["057e", "2dc8"], ids=["pro", "sn30"])
def test_o_cabo_do_pro_e_do_clone_nunca_dorme_pela_regra_do_udev(vendor):
    regras = (RAIZ / "assets" / "81-hefesto-usb-power.rules").read_text(encoding="utf-8")
    linha = next(
        (r for r in regras.splitlines() if f'ATTR{{idVendor}}=="{vendor}"' in r), ""
    )
    termos = re.findall(r'([\w{}/]+)(==|=)"([^"]*)"', linha)
    condicoes = {c: v for c, op, v in termos if op == "=="}
    escritas = {c: v for c, op, v in termos if op == "="}
    assert condicoes.get("SUBSYSTEM") == "usb" and condicoes.get("ENV{DEVTYPE}") == "usb_device", (
        f"plataforma.udev_autosuspend: a regra vale para o aparelho USB: {linha!r}"
    )
    assert escritas == {
        "ATTR{power/control}": "on", "ATTR{power/autosuspend_delay_ms}": "-1"
    }, f"plataforma.udev_autosuspend: {escritas}"


def test_o_adaptador_bluetooth_nunca_dorme_com_ou_sem_bateria_pela_regra_do_udev():
    regras = (RAIZ / "assets" / "81-hefesto-usb-power.rules").read_text(encoding="utf-8")
    (linha,) = [r for r in regras.splitlines() if 'ATTR{bDeviceClass}=="e0"' in r]
    assert "PROGRAM" not in linha and "power_supply" not in linha
    assert 'ATTR{power/control}="on"' in linha


def test_o_controle_orfao_e_religado_no_rádio_e_no_cabo(tmp_path):
    hid, hid_drv = tmp_path / "hid", tmp_path / "hid_drivers"
    usb, usb_drv = tmp_path / "usb", tmp_path / "usb_drivers"
    radio, pro = "0005:054C:0CE6.0007", "0005:057E:2009.0008"
    for no in (hid / radio, hid / pro, usb / "3-2:1.3", usb / "3-2"):
        no.mkdir(parents=True)
    (usb / "3-2:1.3" / "bInterfaceClass").write_text("03\n")
    (usb / "3-2" / "idVendor").write_text("054c\n")
    (usb / "3-2" / "devnum").write_text("9\n")
    for bind in (hid_drv / "playstation" / "bind", usb_drv / "usbhid" / "bind"):
        bind.parent.mkdir(parents=True)
        bind.write_text("")
    ambiente = {
        **os.environ,
        "HEFESTO_HID_DEVICES_DIR": str(hid), "HEFESTO_HID_DRIVERS_DIR": str(hid_drv),
        "HEFESTO_USB_DEVICES_DIR": str(usb), "HEFESTO_USB_DRIVERS_DIR": str(usb_drv),
        "HEFESTO_REBIND_STAMP_DIR": str(tmp_path / "selos"), "HEFESTO_BT_LOG_DEST": "none",
    }
    ambiente.pop("SUDO_UID", None)
    ambiente.pop("SUDO_USER", None)
    subprocess.run(
        ["bash", str(RAIZ / "scripts" / "bt_rebind_orphans.sh")],
        env=ambiente, check=True, timeout=30, capture_output=True,
    )
    assert (hid_drv / "playstation" / "bind").read_text() == radio, "plataforma.religar no rádio"
    assert (usb_drv / "usbhid" / "bind").read_text() == "3-2:1.3", "plataforma.religar no cabo"


PORTAS_TROCADAS = {
    "a rápida depois": ([(3, "1", DUALSENSE)], [(4, "1", PENDRIVE)]),
    "a rápida antes": ([(4, "1", PENDRIVE)], [(3, "1", DUALSENSE)]),
    "as duas juntas": ([(3, "1", DUALSENSE), (4, "1", PENDRIVE)],),
}


@pytest.mark.parametrize("ordem", sorted(PORTAS_TROCADAS))
def test_a_medida_de_uma_entrada_nao_sobrescreve_a_outra(tmp_path, disco_c7, ordem):
    gabinete = Gabinete(tmp_path / "sys", BOOT_1, deslocamento=2)
    donos: dict[str, str] = {}
    for leva in PORTAS_TROCADAS[ordem]:
        nomes = [gabinete.plugar(*aparelho) for aparelho in leva]
        laco = _laco(gabinete)
        foto = laco.comecar()
        while foto["estado"] == ee.SENTADA:
            caminho = foto["pergunta"]["caminho"]
            donos[caminho] = laco.responder(ee.FACE_ATRAS).entrada
            foto = laco.estado()
        for nome in nomes:
            gabinete.tirar(nome)
    assert set(donos) == {"3-1", "4-1"}, donos
    portas = carregar_maquina().mapa.portas
    assert donos["3-1"] != donos["4-1"], "a segunda medida caiu na entrada da primeira"
    assert portas[donos["3-1"]].nos == ["usb3-port1"]
    assert portas[donos["4-1"]].nos == ["usb3-port3", "usb4-port1"]
    assert [portas[donos[c]].lugar for c in ("3-1", "4-1")] == [
        _lugar(PCI_B, "1"), _lugar(PCI_B, "3")]


def test_a_entrada_medida_antes_pela_metade_rapida_guarda_os_nos_quando_a_outra_se_mede(
    tmp_path, disco_c7
):
    gabinete = Gabinete(tmp_path / "sys", BOOT_1, deslocamento=2)
    errada = {"lugar": _lugar(PCI_B, "1"), "nos": ["usb3-port3", "usb4-port1"]}
    assert ee.declarar_a_maquina({"mapa": {"portas": {"1": errada}}}).gravou
    gabinete.plugar(3, "1", DUALSENSE)
    laco = _laco(gabinete)
    laco.comecar()
    nova = laco.responder(ee.FACE_ATRAS).entrada
    portas = carregar_maquina().mapa.portas
    assert nova != "1"
    assert (portas[nova].lugar, portas[nova].nos) == (_lugar(PCI_B, "1"), ["usb3-port1"])
    assert (portas["1"].lugar, portas["1"].nos) == (None, errada["nos"])
    gabinete.tirar("3-1")
    gabinete.plugar(4, "1", PENDRIVE)
    assert _laco(gabinete).comecar()["estado"] == ee.FIM
    censo, mapa = gabinete.ler(), carregar_maquina().mapa
    assert mapa_das_portas.porta_de(
        mapa, "4-1", mapa_das_portas.controladores_do_censo(censo)) == "1"
