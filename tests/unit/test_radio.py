from __future__ import annotations

import socket
import struct
import pytest
from hefesto_dualsense4unix.integrations import ar_do_adaptador as ar
import re
from typing import Any
from hefesto_dualsense4unix.integrations import bluez_dbus as bd
from hefesto_dualsense4unix.integrations import central_do_radio as cr
from hefesto_dualsense4unix.integrations import dicas_da_conexao as dicas
from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08
from tests.unit import radio_de_mentira as rm
from tests.unit import apoio_o_parear_espera_o_clique as _base
from tests.unit.radio_de_mentira import AZUL
from tests.unit.radio_de_mentira import QUARTO
from tests.unit.radio_de_mentira import ROXO
from tests.unit.radio_de_mentira import SALA
from tests.unit.radio_de_mentira import VARANDA
from tests.unit.radio_de_mentira import VERDE
from tests.unit.radio_de_mentira import VERMELHO
import asyncio
import contextlib
import fcntl
import functools
import math
import os
import time
from dataclasses import dataclass
from dataclasses import field
from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar
from hefesto_dualsense4unix.daemon.subsystems import alto_falante as mod
from hefesto_dualsense4unix.daemon.subsystems import governador_do_radio as gov
from hefesto_dualsense4unix.integrations import alto_falante_bt as af
from hefesto_dualsense4unix.integrations import diario_do_radio as diario_a3
from hefesto_dualsense4unix.integrations import radio_da_mesa
from hefesto_dualsense4unix.core.evdev_reader import MotionSensorReader
from hefesto_dualsense4unix.core import o_dono_do_evento as ode
from hefesto_dualsense4unix.daemon.sensor_hub import SensorHub
import threading
from collections.abc import Iterator
from hefesto_dualsense4unix.integrations import diario_do_radio
from tests.unit.radio_de_mentira import FONE
import logging
from hefesto_dualsense4unix.integrations import faixa_do_wifi as fw
import subprocess
from array import array
from hefesto_dualsense4unix.integrations import haptica_bt as hb
from hefesto_dualsense4unix.integrations import sinal_da_barra as sb
import importlib
import json
from hefesto_dualsense4unix.integrations import gesto_de_pareamento as gp
from tests.unit.apoio_o_conectar_pareia_no_adaptador_escolhido import Ensaio
from tests.unit.apoio_o_conectar_pareia_no_adaptador_escolhido import id_da_tela
from tests.unit.apoio_o_conectar_pareia_no_adaptador_escolhido import preparar_a_tela
from tests.unit.apoio_o_conectar_pareia_no_adaptador_escolhido import preparar_o_diario
import dataclasses
from hefesto_dualsense4unix.integrations.bluez_dbus import Escrita
from hefesto_dualsense4unix.integrations.conexao_zumbi import PedidoAPonte
from tests.unit.barramento_de_mentira import ADAPTADOR
from tests.unit.barramento_de_mentira import PONTE
from tests.unit.barramento_de_mentira import ainda_varrendo
from tests.unit.barramento_de_mentira import ambiente
from tests.unit.barramento_de_mentira import montar
from hefesto_dualsense4unix.integrations.agente_de_pareamento import CAMINHO_DO_AGENTE
from hefesto_dualsense4unix.integrations.agente_de_pareamento import CAPACIDADE
from hefesto_dualsense4unix.integrations.agente_de_pareamento import AgenteDePareamento
from tests.unit import bluez_de_mentira as bm
import hashlib
import fnmatch
import shutil
import stat
from hefesto_dualsense4unix.core import atraso_da_entrada as ae
from hefesto_dualsense4unix.core import backend_pydualsense as bp
from hefesto_dualsense4unix.core import buraco_da_entrada as be
from tests.unit.test_cabo_e_portas import ADAPTADORES
from tests.unit.test_cabo_e_portas import Ensaio as EnsaioA14
import datetime
from hefesto_dualsense4unix.integrations import censo_das_ondas as censo
from hefesto_dualsense4unix.integrations import faixas_do_ar
from hefesto_dualsense4unix.integrations.ar_do_adaptador import EnlaceLido
from hefesto_dualsense4unix.integrations.bluez_dbus import AparelhoDoBluez
from hefesto_dualsense4unix.integrations.diario_do_radio import PONTE_DESCEU
from hefesto_dualsense4unix.integrations.exame_da_mesa import storm_por_porta
from hefesto_dualsense4unix.integrations.faixa_do_wifi import RedeSemFio
from tests.unit.apoio_a_caixa_fica_onde_foi_aberta import CHIP
from tests.unit.apoio_a_caixa_fica_onde_foi_aberta import _cartao
from tests.unit.apoio_o_conectar_pareia_no_adaptador_escolhido import BuscaDePe
from tests.unit.apoio_o_conectar_pareia_no_adaptador_escolhido import PonteQueVaiAoDaemon
from tests.unit.apoio_o_conectar_pareia_no_adaptador_escolhido import mundo_da_madrugada
from tests.unit.apoio_o_conectar_pareia_no_adaptador_escolhido import onde_buscou
from tests.unit.apoio_o_conectar_pareia_no_adaptador_escolhido import onde_pareou
from typing import cast
import structlog
from pydualsense.enums import ConnectionType
from hefesto_dualsense4unix.core.backend_pydualsense import PyDualSenseController
from hefesto_dualsense4unix.daemon.subsystems import conexoes
from hefesto_dualsense4unix.daemon.subsystems.conexoes import ConexoesSubsystem
from hefesto_dualsense4unix.integrations.conexao_zumbi import SEGUNDOS_PARA_MUDO
from hefesto_dualsense4unix.integrations.conexao_zumbi import LinkDeRadio
from hefesto_dualsense4unix.integrations.conexao_zumbi import PontePrivilegiada
from hefesto_dualsense4unix.integrations.conexao_zumbi import VigiaDeZumbis
from hefesto_dualsense4unix.daemon.subsystems.conexoes import ler_o_diario
from hefesto_dualsense4unix.integrations.ar_do_adaptador import LeitorDoKernel
from hefesto_dualsense4unix.integrations.conexao_zumbi import adaptadores_na_mesa
from hefesto_dualsense4unix.integrations.conexao_zumbi import enderecos_que_o_bluez_conhece
from hefesto_dualsense4unix.integrations.conexao_zumbi import mac_limpo
from hefesto_dualsense4unix.integrations.conexao_zumbi import uniqs_com_hid
from hefesto_dualsense4unix.integrations.conexao_zumbi import zumbis
from tests.unit.barramento_de_mentira import CLASSE_DO_DUALSENSE
from tests.unit.barramento_de_mentira import CONTROLE
from tests.unit.barramento_de_mentira import ICONE_DO_DUALSENSE
from tests.unit.barramento_de_mentira import VIZINHO
from tests.unit.barramento_de_mentira import caminho_do
import itertools
from hefesto_dualsense4unix.integrations import bluez_dbus
from hefesto_dualsense4unix.integrations import mesa_de_radio
from hefesto_dualsense4unix.integrations import diario_do_radio as diario_a20
from hefesto_dualsense4unix.utils import maquina
from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
from hefesto_dualsense4unix.integrations import receptor_sem_fio as rx
from hefesto_dualsense4unix.utils import espera
from collections.abc import Sequence
from hefesto_dualsense4unix.daemon.subsystems.external_identity import NINTENDO_REAL_OUI
from hefesto_dualsense4unix.integrations.apelido_do_dongle import OUIS_NINTENDO
from hefesto_dualsense4unix.integrations.apelido_do_dongle import PREFIXO_NINTENDO
from hefesto_dualsense4unix.integrations.apelido_do_dongle import Dongle
from hefesto_dualsense4unix.integrations.apelido_do_dongle import adaptadores_com_nintendo
from hefesto_dualsense4unix.integrations.apelido_do_dongle import costurar_a_mesa
from hefesto_dualsense4unix.integrations.apelido_do_dongle import costurar_o_nome
from hefesto_dualsense4unix.integrations.apelido_do_dongle import ler_os_dongles
from hefesto_dualsense4unix.integrations.apelido_do_dongle import limpar_o_nome
from hefesto_dualsense4unix.integrations.apelido_do_dongle import renomear_o_dongle
import sys
from hefesto_dualsense4unix.integrations import gesto_de_reconexao as radio
from hefesto_dualsense4unix.integrations import radio_da_mesa as rm_a25
from hefesto_dualsense4unix.interface.pacotes import nome_do_jogador
from hefesto_dualsense4unix.integrations import radio_da_mesa as rm_a26
from collections.abc import Mapping
from hefesto_dualsense4unix.daemon.subsystems.conexoes import PonteComTrava
from collections.abc import Callable
from hefesto_dualsense4unix.integrations import conexao_zumbi as cz
from hefesto_dualsense4unix.integrations import diario_do_radio as diario_a30
from hefesto_dualsense4unix.integrations import storm_doctor
from unittest.mock import MagicMock
from hefesto_dualsense4unix.core import evdev_reader as er_mod
from hefesto_dualsense4unix.core.evdev_reader import EvdevReader
from hefesto_dualsense4unix.daemon.lifecycle import Daemon
from hefesto_dualsense4unix.daemon.subsystems.bt_mic import BtMicSubsystem
from hefesto_dualsense4unix.integrations import plano_de_radio as plano
from hefesto_dualsense4unix.interface.pacotes import Contexto
from hefesto_dualsense4unix.interface.pacotes import em_fundo
from hefesto_dualsense4unix.testing import FakeController


ADAPTADOR_A = "aa:bb:cc:00:00:01"


ADAPTADOR_B = "aa:bb:cc:00:00:02"


CONTROLE_1 = "aa:bb:cc:00:00:11"


CONTROLE_2 = "aa:bb:cc:00:00:12"


def _bdaddr(endereco: str) -> bytes:
    return bytes(int(p, 16) for p in endereco.split(":"))[::-1]


class KernelDeMentira:
    def __init__(self) -> None:
        self.adaptadores: dict[int, dict] = {}
        self.falhar: set[int] = set()
        self.pedidos: list[int] = []

    def por(self, hci: int, endereco: str, *, ligado: bool = True) -> dict:
        self.adaptadores[hci] = {
            "endereco": endereco,
            "ligado": ligado,
            "c": dict.fromkeys(
                ("err_rx", "err_tx", "cmd_tx", "evt_rx", "acl_tx", "acl_rx",
                 "sco_tx", "sco_rx", "byte_rx", "byte_tx"), 0),
            "enlaces": [],
        }
        return self.adaptadores[hci]

    def ioctl(self, pedido: int, buf: bytearray) -> None:
        self.pedidos.append(pedido)
        if pedido in self.falhar:
            raise OSError(19, "No such device")
        if pedido == ar.HCIGETDEVLIST:
            hcis = sorted(self.adaptadores)
            struct.pack_into("<H", buf, 0, len(hcis))
            for i, hci in enumerate(hcis):
                struct.pack_into("<HxxI", buf, 4 + 8 * i, hci, 0)
            return
        hci = struct.unpack_from("<H", buf, 0)[0]
        dado = self.adaptadores.get(hci)
        if dado is None:
            raise OSError(19, "No such device")
        if pedido == ar.HCIGETDEVINFO:
            buf[2:10] = f"hci{hci}".encode().ljust(8, b"\0")
            buf[10:16] = _bdaddr(dado["endereco"])
            struct.pack_into("<I", buf, 16, 0x0D if dado["ligado"] else 0x0C)
            struct.pack_into("<HH", buf, 44, 1021, 6)
            c = dado["c"]
            ordem = ("err_rx", "err_tx", "cmd_tx", "evt_rx", "acl_tx", "acl_rx",
                     "sco_tx", "sco_rx", "byte_rx", "byte_tx")
            for i, nome in enumerate(ordem):
                struct.pack_into("<I", buf, 52 + 4 * i, c[nome] % (1 << 32))
            return
        if pedido == ar.HCIGETCONNLIST:
            conexoes = dado["enlaces"]
            struct.pack_into("<H", buf, 2, len(conexoes))
            for i, (handle, endereco, tipo) in enumerate(conexoes):
                base = 4 + 16 * i
                struct.pack_into("<H", buf, base, handle)
                buf[base + 2 : base + 8] = _bdaddr(endereco)
                struct.pack_into("<BBHI", buf, base + 8, tipo, 1, 1, 0x7)
            return
        raise AssertionError(f"pedido de ioctl que um medidor não faz: {pedido:#x}")


class Relogio:
    def __init__(self) -> None:
        self.agora = 100.0

    def __call__(self) -> float:
        return self.agora


def _medidor(kernel: KernelDeMentira, relogio: Relogio, **kw: float) -> ar.MedidorDeAr:
    return ar.MedidorDeAr(ar.LeitorDoKernel(ioctl=kernel.ioctl, relogio=relogio), **kw)


def test_o_layout_do_kernel_tem_92_bytes_e_cada_campo_no_lugar() -> None:
    assert struct.calcsize(ar.FORMATO_DEV_INFO) == 92
    kernel = KernelDeMentira()
    dado = kernel.por(3, ADAPTADOR_A)
    dado["c"].update(acl_rx=7, acl_tx=11, byte_rx=13, byte_tx=17, err_rx=19, err_tx=23)
    leitura = ar.LeitorDoKernel(ioctl=kernel.ioctl, relogio=Relogio()).ler(3)
    assert leitura is not None
    assert (leitura.hci, leitura.endereco, leitura.ligado) == (3, ADAPTADOR_A, True)
    assert (leitura.acl_mtu, leitura.acl_pkts) == (1021, 6)
    c = leitura.contadores
    assert (c.acl_rx, c.acl_tx, c.byte_rx, c.byte_tx, c.err_rx, c.err_tx) == (
        7, 11, 13, 17, 19, 23)


def test_a_lista_de_conexoes_traz_handle_endereco_papel_e_saida() -> None:
    kernel = KernelDeMentira()
    kernel.por(0, ADAPTADOR_A)["enlaces"] = [(12, CONTROLE_1, ar.TIPO_ACL)]
    conexoes = ar.LeitorDoKernel(ioctl=kernel.ioctl).conexoes(0)
    assert conexoes is not None and len(conexoes) == 1
    (c,) = conexoes
    assert (c.handle, c.endereco, c.tipo, c.saida, c.mestre) == (
        12, CONTROLE_1, ar.TIPO_ACL, True, True)


def test_o_endereco_sai_na_forma_do_hid_phys() -> None:
    assert ar.endereco_do_kernel(_bdaddr("AA:BB:CC:00:00:0F")) == "aa:bb:cc:00:00:0f"


def test_a_taxa_e_o_delta_do_contador_na_janela() -> None:
    kernel, relogio = KernelDeMentira(), Relogio()
    dado = kernel.por(0, ADAPTADOR_A)
    dado["enlaces"] = [(12, CONTROLE_1, ar.TIPO_ACL)]
    medidor = _medidor(kernel, relogio)
    primeira = medidor.amostrar()[ADAPTADOR_A]
    assert not primeira.sei and primeira.motivo == ar.PRIMEIRA_LEITURA
    relogio.agora += 1.0
    dado["c"].update(acl_rx=753, byte_rx=753 * 87, acl_tx=2)
    agora = medidor.amostrar()[ADAPTADOR_A]
    assert agora.sei and agora.motivo == ""
    assert agora.entrada_por_s == 753.0
    assert agora.bytes_entrada_por_s == 753.0 * 87
    assert agora.saida_por_s == 2.0
    assert agora.janela_s == 1.0


def test_o_contador_de_32_bits_que_da_a_volta_continua_sendo_taxa() -> None:
    kernel, relogio = KernelDeMentira(), Relogio()
    dado = kernel.por(0, ADAPTADOR_A)
    dado["enlaces"] = [(12, CONTROLE_1, ar.TIPO_ACL)]
    dado["c"]["acl_rx"] = (1 << 32) - 100
    medidor = _medidor(kernel, relogio)
    medidor.amostrar()
    relogio.agora += 1.0
    dado["c"]["acl_rx"] = 650
    assert medidor.amostrar()[ADAPTADOR_A].entrada_por_s == 750.0


def test_o_contador_de_bytes_que_da_a_volta_nao_vira_adaptador_reiniciado() -> None:
    kernel, relogio = KernelDeMentira(), Relogio()
    dado = kernel.por(0, ADAPTADOR_A)
    dado["enlaces"] = [(12, CONTROLE_1, ar.TIPO_ACL)]
    dado["c"].update(acl_rx=1_000, byte_rx=(1 << 32) - 30_000)
    medidor = _medidor(kernel, relogio)
    medidor.amostrar()
    relogio.agora += 1.0
    dado["c"].update(acl_rx=1_753, byte_rx=(1 << 32) - 30_000 + 753 * 87)
    resposta = medidor.amostrar()[ADAPTADOR_A]
    assert resposta.motivo == "", resposta.motivo
    assert resposta.entrada_por_s == 753.0
    assert resposta.bytes_entrada_por_s == 753.0 * 87


def test_sem_a_lista_de_conexoes_o_contador_parado_e_nao_sei() -> None:
    kernel, relogio = KernelDeMentira(), Relogio()
    kernel.por(0, ADAPTADOR_A)["c"]["acl_rx"] = 40_000
    kernel.falhar.add(ar.HCIGETCONNLIST)
    medidor = _medidor(kernel, relogio)
    medidor.amostrar()
    relogio.agora += 1.0
    resposta = medidor.amostrar()[ADAPTADOR_A]
    assert resposta.entrada_por_s is None, (
        f"contador parado sem saber das conexões virou número: {resposta.entrada_por_s!r}")
    assert resposta.motivo == ar.CONEXOES_ILEGIVEIS


def test_o_contador_que_zerou_e_nao_sei_e_nunca_uma_volta_inventada() -> None:
    kernel, relogio = KernelDeMentira(), Relogio()
    dado = kernel.por(0, ADAPTADOR_A)
    dado["c"]["acl_rx"] = 5_000_000
    medidor = _medidor(kernel, relogio)
    medidor.amostrar()
    relogio.agora += 1.0
    dado["c"]["acl_rx"] = 10
    resposta = medidor.amostrar()[ADAPTADOR_A]
    assert not resposta.sei
    assert resposta.motivo == ar.CONTADOR_RECOMECOU
    assert resposta.entrada_por_s is None


def test_contador_congelado_com_conexao_viva_responde_nao_sei() -> None:
    kernel, relogio = KernelDeMentira(), Relogio()
    dado = kernel.por(0, ADAPTADOR_A)
    dado["enlaces"] = [(12, CONTROLE_1, ar.TIPO_ACL)]
    dado["c"]["acl_rx"] = 40_000
    medidor = _medidor(kernel, relogio)
    medidor.amostrar()
    relogio.agora += 1.0
    resposta = medidor.amostrar()[ADAPTADOR_A]
    assert resposta.entrada_por_s is None, (
        "contador parado com um controle conectado virou número: "
        f"{resposta.entrada_por_s!r}"
    )
    assert not resposta.sei
    assert resposta.motivo == ar.CONTADOR_PARADO


def test_adaptador_sem_conexao_e_zero_conexoes_e_nao_erro() -> None:
    kernel, relogio = KernelDeMentira(), Relogio()
    kernel.por(0, ADAPTADOR_A)
    medidor = _medidor(kernel, relogio)
    medidor.amostrar()
    relogio.agora += 1.0
    resposta = medidor.amostrar()[ADAPTADOR_A]
    assert resposta.conexoes == ()
    assert resposta.sei
    assert resposta.entrada_por_s == 0.0


def test_o_ioctl_que_falha_e_nao_sei() -> None:
    kernel, relogio = KernelDeMentira(), Relogio()
    kernel.por(0, ADAPTADOR_A)
    medidor = _medidor(kernel, relogio)
    medidor.amostrar()
    kernel.falhar.add(ar.HCIGETDEVINFO)
    relogio.agora += 1.0
    (resposta,) = medidor.amostrar().values()
    assert not resposta.sei and resposta.motivo == ar.IOCTL_FALHOU


def test_o_adaptador_que_some_sai_uma_vez_como_nao_sei() -> None:
    kernel, relogio = KernelDeMentira(), Relogio()
    kernel.por(0, ADAPTADOR_A)
    kernel.por(1, ADAPTADOR_B)
    medidor = _medidor(kernel, relogio)
    medidor.amostrar()
    del kernel.adaptadores[1]
    relogio.agora += 1.0
    resposta = medidor.amostrar()
    assert resposta[ADAPTADOR_B].motivo == ar.ADAPTADOR_SUMIU
    assert not resposta[ADAPTADOR_B].sei
    relogio.agora += 1.0
    assert ADAPTADOR_B not in medidor.amostrar()


def test_sem_socket_de_bluetooth_a_resposta_inteira_e_nao_sei() -> None:
    kernel = KernelDeMentira()
    kernel.falhar.add(ar.HCIGETDEVLIST)
    resposta = _medidor(kernel, Relogio()).amostrar()
    assert list(resposta) == [""]
    assert resposta[""].motivo == ar.SEM_BLUETOOTH


def test_o_adaptador_desligado_e_nao_sei() -> None:
    kernel, relogio = KernelDeMentira(), Relogio()
    kernel.por(0, ADAPTADOR_A, ligado=False)
    medidor = _medidor(kernel, relogio)
    medidor.amostrar()
    relogio.agora += 1.0
    assert medidor.amostrar()[ADAPTADOR_A].motivo == ar.ADAPTADOR_DESLIGADO


def test_entre_duas_janelas_o_medidor_repete_a_ultima_resposta() -> None:
    kernel, relogio = KernelDeMentira(), Relogio()
    dado = kernel.por(0, ADAPTADOR_A)
    dado["enlaces"] = [(12, CONTROLE_1, ar.TIPO_ACL)]
    medidor = _medidor(kernel, relogio)
    medidor.amostrar()
    relogio.agora += 1.0
    dado["c"]["acl_rx"] = 800
    fechada = medidor.amostrar()[ADAPTADOR_A]
    relogio.agora += 0.3
    dado["c"]["acl_rx"] = 1_000
    assert medidor.amostrar()[ADAPTADOR_A] == fechada


def test_referencia_velha_recomeca_em_vez_de_publicar_media_velha() -> None:
    kernel, relogio = KernelDeMentira(), Relogio()
    dado = kernel.por(0, ADAPTADOR_A)
    medidor = _medidor(kernel, relogio)
    medidor.amostrar()
    relogio.agora += ar.JANELA_MAXIMA_S + 1.0
    dado["c"]["acl_rx"] = 999
    assert medidor.amostrar()[ADAPTADOR_A].motivo == ar.PRIMEIRA_LEITURA


def test_a_janela_do_governador_e_um_parametro() -> None:
    kernel, relogio = KernelDeMentira(), Relogio()
    dado = kernel.por(0, ADAPTADOR_A)
    dado["enlaces"] = [(12, CONTROLE_1, ar.TIPO_ACL)]
    medidor = _medidor(kernel, relogio, janela_s=0.25)
    medidor.amostrar()
    relogio.agora += 0.25
    dado["c"]["acl_rx"] = 200
    assert medidor.amostrar()[ADAPTADOR_A].entrada_por_s == 800.0


RESPOSTA_MEDIDA_DE_HANDLE_INEXISTENTE = bytes.fromhex("040e0602061402fe0e")


def _resposta_afh(handle: int, evitados: set[int], *, modo: int = 1) -> bytes:
    mapa = bytearray(10)
    for canal in range(ar.CANAIS_DO_BT):
        if canal not in evitados:
            mapa[canal // 8] |= 1 << (canal % 8)
    params = bytes([0x00]) + struct.pack("<H", handle) + bytes([modo]) + bytes(mapa)
    corpo = bytes([0x01]) + struct.pack("<H", 0x1406) + params
    return bytes([0x04, 0x0E, len(corpo)]) + corpo


def test_o_comando_do_afh_e_o_que_o_filtro_do_kernel_deixa_sem_root() -> None:
    ogf, ocf = ar.OPCODE_LER_MAPA_AFH >> 10, ar.OPCODE_LER_MAPA_AFH & 0x3FF
    assert (ogf, ocf) == (0x05, 0x0006)
    assert (0x000000EA >> ocf) & 1 == 1


def test_o_mapa_afh_le_os_79_canais_e_os_evitados() -> None:
    evitados = {0, 20, 21, 32, 78}
    mapa = ar.mapa_afh_da_resposta(_resposta_afh(12, evitados), 12)
    assert mapa is not None
    assert len(mapa.canais) == ar.CANAIS_DO_BT
    assert set(mapa.evitados) == evitados
    assert mapa.usados == ar.CANAIS_DO_BT - len(evitados)
    assert mapa.modo == 1


def test_resposta_de_outro_handle_nao_e_a_nossa() -> None:
    assert ar.mapa_afh_da_resposta(_resposta_afh(13, set()), 12) is None


def test_a_resposta_de_erro_medida_na_maquina_do_usuario_e_nao_sei() -> None:
    evento = RESPOSTA_MEDIDA_DE_HANDLE_INEXISTENTE
    assert ar.mapa_afh_da_resposta(evento, 0x0EFE) is None
    assert ar._erro_do_comando(evento, ar.OPCODE_LER_MAPA_AFH) == 0x02


class _SocketDeMentira:
    def __init__(self, resposta: bytes | None) -> None:
        self._nosso, self._deles = socket.socketpair()
        self._resposta = resposta
        self.opcoes: list[tuple[int, int, bytes]] = []
        self.enviados: list[bytes] = []

    def fileno(self) -> int:
        return self._nosso.fileno()

    def setsockopt(self, nivel: int, nome: int, valor: bytes) -> None:
        self.opcoes.append((nivel, nome, valor))

    def send(self, dados: bytes) -> int:
        self.enviados.append(bytes(dados))
        if self._resposta is not None:
            self._deles.send(self._resposta)
        return len(dados)

    def recv(self, tamanho: int) -> bytes:
        return self._nosso.recv(tamanho)

    def close(self) -> None:
        self._nosso.close()
        self._deles.close()


def test_ler_mapa_afh_manda_so_o_comando_de_leitura_e_filtra_a_resposta() -> None:
    falso = _SocketDeMentira(_resposta_afh(12, {5}))
    mapa = ar.ler_mapa_afh(0, 12, abrir=lambda _hci: falso)  # type: ignore[arg-type,return-value]
    assert mapa is not None and mapa.evitados == (5,)
    assert falso.enviados == [bytes.fromhex("01061402") + struct.pack("<H", 12)]
    ((nivel, nome, filtro),) = falso.opcoes
    assert (nivel, nome) == (0, 2)
    tipos, eventos, _, opcode = struct.unpack("<IIIH2x", filtro)
    assert tipos == 1 << 4
    assert eventos == (1 << 0x0E) | (1 << 0x0F)
    assert opcode == 0x1406


def test_ler_mapa_afh_sem_resposta_no_prazo_e_nao_sei() -> None:
    falso = _SocketDeMentira(None)
    assert ar.ler_mapa_afh(0, 12, prazo_s=0.05, abrir=lambda _hci: falso) is None  # type: ignore[arg-type,return-value]


def test_ler_mapa_afh_que_nao_abre_o_socket_e_nao_sei() -> None:
    def recusa(_hci: int) -> socket.socket:
        raise PermissionError(1, "Operation not permitted")

    assert ar.ler_mapa_afh(0, 12, abrir=recusa) is None


def test_no_modo_falso_o_afh_nunca_pergunta_ao_radio_de_verdade(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HEFESTO_DUALSENSE4UNIX_FAKE", "1")

    def recusa(*_a: object, **_k: object) -> None:
        raise AssertionError("a suíte abriu um socket HCI para perguntar ao rádio")

    monkeypatch.setattr(socket, "socket", recusa)
    assert ar.ler_mapa_afh(0, 12) is None


def test_os_canais_que_o_adaptador_evita_sao_os_evitados_em_todos_os_enlaces() -> None:
    um = ar.EnlaceLido(le=False, canais_evitados=(20, 21, 22))
    outro = ar.EnlaceLido(le=False, canais_evitados=(21, 22, 40))
    sem_mapa = ar.EnlaceLido(le=False, canais_evitados=None)
    assert ar.canais_evitados_pelo_adaptador({CONTROLE_1: um, CONTROLE_2: outro}) == (21, 22)
    assert ar.canais_evitados_pelo_adaptador({CONTROLE_1: um, CONTROLE_2: sem_mapa}) == (
        20, 21, 22)


def test_sem_enlace_o_afh_e_nao_sei() -> None:
    assert ar.canais_evitados_pelo_adaptador({}) is None
    assert ar.canais_evitados_pelo_adaptador({
        CONTROLE_1: ar.EnlaceLido(le=False, canais_evitados=None),
        CONTROLE_2: ar.EnlaceLido(le=True)}) is None


def test_os_enlaces_do_adaptador_so_perguntam_o_mapa_pelos_enlaces_acl() -> None:
    conexoes = (
        ar.Enlace(12, CONTROLE_1, ar.TIPO_ACL, True, 1, 7),
        ar.Enlace(40, CONTROLE_2, 0x02, True, 1, 7),
    )
    perguntados: list[tuple[int, int]] = []

    def ler(hci: int, handle: int) -> ar.MapaAFH | None:
        perguntados.append((hci, handle))
        return None

    ar_a = ar.ArDoAdaptador(hci=3, endereco=ADAPTADOR_A, conexoes=conexoes)
    lidos = ar.enlaces_do_adaptador(ar_a, ler_mapa=ler, ler_qual=lambda _h, _n: None)
    assert lidos == {CONTROLE_1: ar.EnlaceLido(le=False)}
    assert perguntados == [(3, 12)]


def test_a_suite_nunca_abre_o_socket_de_verdade(monkeypatch: pytest.MonkeyPatch) -> None:
    abertos: list[tuple] = []
    monkeypatch.setattr(socket, "socket", lambda *a, **k: abertos.append(a))
    ar.LeitorDoKernel()
    ar.MedidorDeAr()
    assert abertos == []


@pytest.mark.parametrize("ausente", ["AF_BLUETOOTH", "BTPROTO_HCI"])
def test_o_python_sem_bluetooth_e_nao_sei_e_nunca_excecao(
    monkeypatch: pytest.MonkeyPatch, ausente: str
) -> None:
    abertos: list[tuple] = []
    monkeypatch.setattr(socket, "socket", lambda *a, **k: abertos.append(a))
    monkeypatch.delattr(socket, ausente, raising=False)
    assert ar.LeitorDoKernel().adaptadores() is None
    with pytest.raises(OSError):
        ar._abrir_hci_cru(0)
    perguntado = ar._perguntar_ao_hci(
        0, 1, 0x1406, bytes, prazo_s=0.1, abrir=ar._abrir_hci_cru, relogio=lambda: 0.0
    )
    assert perguntado is None
    assert abertos == []


def test_a_linha_do_medidor_traz_os_bytes_de_saida(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    kernel, relogio = KernelDeMentira(), Relogio()
    dado = kernel.por(0, ADAPTADOR_A)
    dado["enlaces"] = []

    def dormir(segundos: float) -> None:
        relogio.agora += segundos
        dado["c"].update(acl_rx=500, byte_rx=500 * 87, acl_tx=188, byte_tx=188 * 398)

    leitor = ar.LeitorDoKernel(ioctl=kernel.ioctl, relogio=relogio)
    verdadeiro = ar.MedidorDeAr
    monkeypatch.setattr(ar, "MedidorDeAr", lambda **ajustes: verdadeiro(leitor, **ajustes))
    monkeypatch.setattr(ar.time, "sleep", dormir)
    assert ar.main(["2"]) == 0
    saida = capsys.readouterr().out
    assert "acl_tx/s=94.0" in saida
    assert "B_tx/s=37412.0" in saida


diario, relogio, mesa = _base.diario, _base.relogio, _base.mesa


ADAPTADORES_A2 = {SALA: "/org/bluez/hci7", QUARTO: "/org/bluez/hci8", VARANDA: "/org/bluez/hci9"}


QUATRO = (VERMELHO, AZUL, VERDE, ROXO)


CLASSES = {"dualsense": 0x002508, "xbox": 0x000508, "8bitdo": 0x000504}


def _adaptadores() -> tuple[bd.AdaptadorDoBluez, ...]:
    return tuple(bd.AdaptadorDoBluez(caminho=c, hci=c.rsplit("/", 1)[1], endereco=e)
                 for e, c in ADAPTADORES_A2.items())


def _objeto(adaptador: str, aparelho: str, *, pareado: bool = False, conectado: bool = False,
            rssi: int | None = None, classe: int | None = CLASSES["dualsense"],
            icone: str = "", nome: str = "") -> bd.AparelhoDoBluez:
    caminho = ADAPTADORES_A2[adaptador]
    return bd.AparelhoDoBluez(
        caminho=f"{caminho}/dev_{aparelho.upper().replace(':', '_')}", adaptador=caminho,
        endereco=aparelho, nome=nome, conectado=conectado, pareado=pareado,
        rssi=rssi, classe=classe, icone=icone)


@pytest.mark.parametrize("controle", QUATRO)
@pytest.mark.parametrize(("velho", "ouve"), [(SALA, QUARTO), (QUARTO, QUARTO), (VARANDA, SALA)])
def test_conhecido_desconectado_e_ouvido_e_um_pedido(controle: str, velho: str, ouve: str) -> None:
    objetos = [_objeto(velho, controle, pareado=True, nome="vermelho")]
    if ouve == velho:
        objetos = [_objeto(velho, controle, pareado=True, rssi=-58, nome="vermelho")]
    else:
        objetos.append(_objeto(ouve, controle, rssi=-58))
    (pedido,) = cr.pedidos_de_pareamento(_adaptadores(), objetos)
    assert (pedido.aparelho, pedido.adaptador, pedido.par_velho) == (controle, ouve, (velho,))
    assert pedido.rssi == -58 and pedido.nome == "vermelho"
    assert pedido.publicar()["ouvido_por"] == [ouve]


@pytest.mark.parametrize(("classe", "icone"), [
    (CLASSES["dualsense"], ""), (CLASSES["xbox"], ""), (CLASSES["8bitdo"], ""),
    (None, "input-gaming")], ids=["dualsense", "xbox", "8bitdo", "so-o-icone"])
def test_xbox_e_8bitdo_pedem_do_mesmo_jeito(classe: int | None, icone: str) -> None:
    objetos = [_objeto(SALA, VERMELHO, pareado=True, classe=classe, icone=icone),
               _objeto(QUARTO, VERMELHO, rssi=-60, classe=classe, icone=icone)]
    assert [p.aparelho for p in cr.pedidos_de_pareamento(_adaptadores(), objetos)] == [VERMELHO]


def test_sem_sinal_nada_aparece() -> None:
    objetos = [_objeto(SALA, VERMELHO, pareado=True), _objeto(QUARTO, VERMELHO)]
    assert cr.pedidos_de_pareamento(_adaptadores(), objetos) == ()


@pytest.mark.parametrize("caso", ["conectado", "novo", "celular", "movendo"])
def test_o_que_nao_e_pedido(caso: str) -> None:
    objetos = {
        "conectado": [_objeto(SALA, VERMELHO, pareado=True, conectado=True),
                      _objeto(QUARTO, VERMELHO, rssi=-50)],
        "novo": [_objeto(QUARTO, VERMELHO, rssi=-50)],
        "celular": [_objeto(SALA, VERMELHO, pareado=True, classe=0x5A020C),
                    _objeto(QUARTO, VERMELHO, rssi=-50, classe=0x5A020C)],
        "movendo": [_objeto(SALA, VERMELHO, pareado=True), _objeto(QUARTO, VERMELHO, rssi=-50)],
    }[caso]
    fora = [VERMELHO] if caso == "movendo" else []
    assert cr.pedidos_de_pareamento(_adaptadores(), objetos, fora=fora) == ()


def _o_vermelho_sem_a_chave(*, ouvido_em: str) -> rm.RadioDeMentira:
    mundo = rm.RadioDeMentira()
    mundo.pareado(SALA, AZUL)
    mundo.pareado(SALA, VERMELHO, conectado=False, host=False, nome="vermelho")
    if ouvido_em != SALA:
        mundo.mesa[rm.HCIS[ouvido_em]][bd.ADAPTADOR]["Discovering"] = True
        mundo.segurar_ps_create(VERMELHO)
    _ouvir(mundo, ouvido_em, VERMELHO)
    return mundo


def _ouvir(mundo: rm.RadioDeMentira, adaptador: str, aparelho: str, rssi: int = -58) -> None:
    mundo._mudar(rm.no_de(adaptador, aparelho), bd.APARELHO, "RSSI", rssi)


def test_a_central_publica_o_pedido_pelo_dono_vivo(mesa: Any) -> None:
    mundo = _o_vermelho_sem_a_chave(ouvido_em=QUARTO)
    _dono, central = mesa(mundo)
    (pedido,) = central.publicar()["pedindo"]
    assert (pedido["aparelho"], pedido["adaptador"], pedido["par_velho"]) == (
        VERMELHO, QUARTO, [SALA])
    assert pedido["nome"] == "vermelho"


@pytest.mark.parametrize("destino", [QUARTO, SALA], ids=["outra-entrada", "a-do-par-velho"])
def test_com_a_janela_aberta_a_central_refaz_o_par_sozinha(
        mesa: Any, relogio: rm.Relogio, destino: str) -> None:
    mundo = rm.RadioDeMentira()
    mundo.pareado(SALA, AZUL)
    mundo.pareado(SALA, VERMELHO, conectado=False, host=False, nome="vermelho")
    _dono, central = mesa(mundo)

    def o_usuario_segura() -> None:
        mundo.segurar_ps_create(VERMELHO)
        if mundo.objeto(destino, VERMELHO) is not None:
            _ouvir(mundo, destino, VERMELHO)

    relogio.agendar(2.0, o_usuario_segura)
    relogio.durante = lambda: (mundo.segurar_ps_create(VERMELHO)
                               if mundo.fisicos[VERMELHO].pareando else None)

    feito = central.conectar(destino)

    assert (feito.estado, feito.aparelho, feito.destino) == (cr.CHEGOU, VERMELHO, destino)
    assert [c for c, _a in mundo.metodos("Pair")] == [rm.no_de(destino, VERMELHO)]
    assert mundo.onde_esta(rm.uniq(VERMELHO)) == destino
    if destino != SALA:
        velho = mundo.objeto(SALA, VERMELHO)
        assert velho is None or velho.get("Paired") is False, "o par velho ficou na sala"


def test_com_a_janela_aberta_o_conhecido_desligado_nao_e_escolhido(
        mesa: Any, relogio: rm.Relogio) -> None:
    mundo = rm.RadioDeMentira()
    mundo.pareado(SALA, AZUL)
    mundo.pareado(SALA, VERMELHO, conectado=False, host=False)
    _dono, central = mesa(mundo)

    feito = central.conectar(QUARTO)

    assert mundo.metodos("Pair") == []
    assert (feito.estado, feito.motivo) == (cr.NAO_CHEGOU, cr.MOTIVO_SEM_GESTO)


def _cena(nomes: tuple[str, ...] = ("Roxo",)) -> dict[str, Any]:
    lugares = [{"id": "AABBCC0000A1", "nome": "Esquerda", "entrada": "Entrada 4"},
               {"id": "AABBCC0000B2", "nome": "Meio", "entrada": ""}]
    return {"lugares": lugares, "aparelhos": [], "evitados": [], "canais_medidos": {},
            "vizinhos": [], "wifi": [], "portas": [],
            "pedindo": [{"aparelho": f"AABBCC00000{i + 1}", "lugar": lugares[i % 2]["id"],
                         "nome": nome} for i, nome in enumerate(nomes)]}


@pytest.mark.parametrize("nomes", [("Roxo",), ("Roxo", "Azul", "Verde", "Vermelho")],
                         ids=["um", "os-quatro"])
def test_o_cartao_vem_primeiro_com_o_ponto_que_pulsa_e_o_parear(nomes: tuple[str, ...]) -> None:
    cena = _cena(nomes)
    html = a08._html_das_dicas([], cena)
    cartoes = re.findall(r'<section class="cartao-dica.*?</section>', html, re.S)
    assert len(cartoes) == min(len(nomes), dicas.CARTOES_VISIVEIS)
    primeiro = cartoes[0]
    assert 'class="cd-pulso"' in primeiro and "Roxo quer conectar" in primeiro
    assert "Perto da Entrada 4" in primeiro
    assert 'class="cd-info"' not in primeiro and "cd-porque" not in primeiro
    botao = re.search(r'<button class="btn cd-botao"[^>]*>Parear</button>', primeiro)
    assert botao, primeiro
    assert 'data-gesto="parear-o-pedido"' in botao.group(0)
    assert 'data-alvo="AABBCC000001"' in botao.group(0)
    assert 'data-destino="AABBCC0000A1"' in botao.group(0)
    if len(nomes) > 1:
        assert "Perto do adaptador Meio" in cartoes[1]


def test_o_grupo_do_adaptador_que_ouve_aparece_com_o_ponto_mesmo_sem_linha() -> None:
    html = a08.html_dos_canais(_cena())
    grupo = re.search(r'<div class="ar-grupo[^"]*" data-grupo="AABBCC0000A1">.*?</div>', html)
    assert grupo, html
    assert 'class="ar-pulso"' in grupo.group(0)
    assert f'data-dica="{a08.PEDINDO_PARA_PAREAR}"' in grupo.group(0)
    assert 'data-grupo="AABBCC0000B2"' not in html, "o adaptador sem pedido e sem linha apareceu"


def test_a_tela_le_o_pedido_da_central_com_o_nome_do_usuario() -> None:
    lugares = [{"id": "AABBCC0000A1"}]
    central = {"pedindo": [
        {"aparelho": "AA:BB:CC:00:00:01", "adaptador": "AA:BB:CC:00:00:A1", "nome": "roxo"},
        {"aparelho": "AA:BB:CC:00:00:02", "adaptador": "AA:BB:CC:00:00:A1",
         "nome": "DualSense Wireless Controller"},
        {"aparelho": "AA:BB:CC:00:00:03", "adaptador": "AA:BB:CC:00:00:FF", "nome": "Azul"}]}
    pedindo = a08._quem_pede_para_parear(central, lugares, ())
    assert pedindo == [
        {"aparelho": "AABBCC000001", "lugar": "AABBCC0000A1", "nome": "Roxo"},
        {"aparelho": "AABBCC000002", "lugar": "AABBCC0000A1", "nome": a08.CONTROLE_SEM_NOME}]


class _Ponte:
    def __init__(self) -> None:
        self.pedidos: list[tuple[str, dict[str, Any]]] = []

    def resultado(self, metodo: str, **parametros: Any) -> dict[str, Any]:
        self.pedidos.append((metodo, parametros))
        return {"status": "ok"}


def test_o_parear_do_cartao_e_o_mover_da_central(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(a08, "_CENA_NA_TELA", {**_cena(), "ocupado": False})
    monkeypatch.setattr(a08, "_ABERTO", {})
    ponte = _Ponte()
    feito = a08.parear_o_pedido(None, {"alvo": "AABBCC000001", "destino": "AABBCC0000A1"}, ponte)
    assert feito == {"armou": True}
    assert ponte.pedidos == [("radio.mover", {"destino": "AABBCC0000A1",
                                              "aparelho": "aa:bb:cc:00:00:01"})]
    with pytest.raises(ValueError):
        a08.parear_o_pedido(None, {"alvo": "AABBCC000009", "destino": "AABBCC0000A1"}, ponte)


ADAPTADOR_A_A3 = "aa:bb:cc:00:00:a1"


ADAPTADOR_B_A3 = "aa:bb:cc:00:00:b2"


CONTROLE_1_A3 = "aa:bb:cc:00:00:01"


CONTROLE_2_A3 = "aa:bb:cc:00:00:02"


CONTROLE_3 = "aa:bb:cc:00:00:03"


QUADRO_S = 512 / 48000


class _Kernel:
    def __init__(self) -> None:
        self.adaptadores: dict[int, dict[str, Any]] = {}

    def por(self, hci: int, endereco: str) -> dict[str, Any]:
        self.adaptadores[hci] = {
            "endereco": endereco,
            "c": dict.fromkeys(
                ("err_rx", "err_tx", "cmd_tx", "evt_rx", "acl_tx", "acl_rx",
                 "sco_tx", "sco_rx", "byte_rx", "byte_tx"), 0),
            "enlaces": [(12, CONTROLE_1_A3, ar.TIPO_ACL)],
        }
        return self.adaptadores[hci]

    def ioctl(self, pedido: int, buf: bytearray) -> None:
        if pedido == ar.HCIGETDEVLIST:
            hcis = sorted(self.adaptadores)
            struct.pack_into("<H", buf, 0, len(hcis))
            for i, hci in enumerate(hcis):
                struct.pack_into("<HxxI", buf, 4 + 8 * i, hci, 0)
            return
        hci = struct.unpack_from("<H", buf, 0)[0]
        dado = self.adaptadores[hci]
        if pedido == ar.HCIGETDEVINFO:
            buf[2:10] = f"hci{hci}".encode().ljust(8, b"\0")
            buf[10:16] = _bdaddr(dado["endereco"])
            struct.pack_into("<I", buf, 16, 0x0D)
            struct.pack_into("<HH", buf, 44, 1021, 6)
            ordem = ("err_rx", "err_tx", "cmd_tx", "evt_rx", "acl_tx", "acl_rx",
                     "sco_tx", "sco_rx", "byte_rx", "byte_tx")
            for i, nome in enumerate(ordem):
                struct.pack_into("<I", buf, 52 + 4 * i, dado["c"][nome] % (1 << 32))
            return
        if pedido == ar.HCIGETCONNLIST:
            conexoes = dado["enlaces"]
            struct.pack_into("<H", buf, 2, len(conexoes))
            for i, (handle, endereco, tipo) in enumerate(conexoes):
                base = 4 + 16 * i
                struct.pack_into("<H", buf, base, handle)
                buf[base + 2 : base + 8] = _bdaddr(endereco)
                struct.pack_into("<BBHI", buf, base + 8, tipo, 1, 1, 0x7)
            return
        raise AssertionError(f"ioctl que um medidor não faz: {pedido:#x}")


class _Relogio:
    def __init__(self) -> None:
        self.agora = 100.0

    def __call__(self) -> float:
        return self.agora


@dataclass
class _Diario:
    entradas: list[dict[str, Any]] = field(default_factory=list)

    def __call__(self, quem: str, o_que: str, por_que: str, **campos: Any) -> None:
        self.entradas.append({"quem": quem, "o_que": o_que, "por_que": por_que, **campos})

    def de(self, o_que: str) -> list[dict[str, Any]]:
        return [e for e in self.entradas if e["o_que"] == o_que]


def _governador(
    kernel: _Kernel | None,
    relogio: _Relogio,
    registro: _Diario,
    *,
    adaptadores: dict[str, str] | None = None,
) -> gov.GovernadorDoRadio:
    medidor = None
    if kernel is not None:
        medidor = ar.MedidorDeAr(
            ar.LeitorDoKernel(ioctl=kernel.ioctl, relogio=relogio), janela_s=gov.PERIODO_S
        )
    onde = adaptadores or {}
    return gov.GovernadorDoRadio(
        n_max=2,
        medidor=medidor,
        adaptador_de=lambda uniq: onde.get(uniq, ADAPTADOR_A_A3),
        registrar=registro,
        relogio=relogio,
    )


def _bomba(vaga: Any, relogio: _Relogio, escritor: Any = None) -> af.BombaDeSomPeloRadio:
    return af.BombaDeSomPeloRadio(
        fonte=lambda n: b"\x00" * n,
        escritor=escritor or (lambda report: len(report)),
        seco=False,
        common=af.common_de_audio(),
        vaga=vaga,
        relogio=relogio,
    )


def _uma_janela(bomba: af.BombaDeSomPeloRadio, relogio: _Relogio, dado: dict[str, Any],
                *, tx_por_quadro: int, rx_por_quadro: int = 8) -> list[bool]:
    saidas: list[bool] = []
    fim = relogio.agora + gov.PERIODO_S
    while relogio.agora < fim:
        saidas.append(bomba.escrever(b"\x35" + b"\x00" * 333))
        dado["c"]["acl_tx"] += tx_por_quadro
        dado["c"]["acl_rx"] += rx_por_quadro
        relogio.agora += QUADRO_S
    return saidas


def test_o_acl_tx_preso_faz_a_bomba_ceder_em_ate_250_ms() -> None:
    relogio, registro, kernel = _Relogio(), _Diario(), _Kernel()
    dado = kernel.por(0, ADAPTADOR_A_A3)
    governador = _governador(kernel, relogio, registro)
    vaga = governador.pedir_vaga(CONTROLE_1_A3, "som")
    assert isinstance(vaga, gov.Vaga)
    vaga.subiu("som")
    bomba = _bomba(vaga, relogio)
    governador.tique()

    _uma_janela(bomba, relogio, dado, tx_por_quadro=1)
    governador.tique()
    assert vaga.cedendo is False, "o governador cedeu sobre um adaptador que escoa"

    inicio = relogio.agora
    _uma_janela(bomba, relogio, dado, tx_por_quadro=0)
    governador.tique()
    decidiu_em = relogio.agora - inicio
    assert vaga.cedendo is True
    assert decidiu_em <= gov.PERIODO_S + QUADRO_S, decidiu_em

    escritas_antes = bomba.contagem.escritas_aceitas_pelo_kernel
    _uma_janela(bomba, relogio, dado, tx_por_quadro=0)
    assert bomba.contagem.quadros_cedidos_ao_governador >= 20, bomba.contagem
    assert bomba.contagem.escritas_aceitas_pelo_kernel == escritas_antes, (
        "a bomba escreveu com o governador mandando ceder"
    )
    assert [e["adaptador"] for e in registro.de(gov.CEDEU_NA_FONTE)] == [ADAPTADOR_A_A3]


def test_o_adaptador_que_volta_a_escoar_devolve_a_escrita_e_a_borda_sai_uma_vez() -> None:
    relogio, registro, kernel = _Relogio(), _Diario(), _Kernel()
    dado = kernel.por(0, ADAPTADOR_A_A3)
    governador = _governador(kernel, relogio, registro)
    vaga = governador.pedir_vaga(CONTROLE_1_A3, "som")
    assert isinstance(vaga, gov.Vaga)
    vaga.subiu()
    bomba = _bomba(vaga, relogio)
    governador.tique()
    _uma_janela(bomba, relogio, dado, tx_por_quadro=0)
    governador.tique()
    assert vaga.cedendo is True
    _uma_janela(bomba, relogio, dado, tx_por_quadro=2)
    governador.tique()
    assert vaga.cedendo is False, "o adaptador escoou e as pontes seguiram cedendo"
    assert len(registro.de(gov.CEDEU_NA_FONTE)) == 1
    assert len(registro.de(gov.VOLTOU_A_ESCREVER)) == 1


class _AdaptadorQueEscoaDuas:
    def __init__(self, capacidade: int = 47) -> None:
        self.capacidade = capacidade
        self.fila = 0
        self.saiu = 0

    def janela(self, escritas: int) -> None:
        self.fila += escritas
        self.saiu = min(self.fila, self.capacidade)
        self.fila -= self.saiu

    def amostrar(self) -> dict[str, ar.ArDoAdaptador]:
        return {
            ADAPTADOR_A_A3: ar.ArDoAdaptador(
                hci=0, endereco=ADAPTADOR_A_A3, entrada_por_s=700.0,
                saida_por_s=self.saiu / gov.PERIODO_S, janela_s=gov.PERIODO_S, conexoes=(),
            )
        }


def test_tres_pontes_que_alternam_nao_enchem_o_diario() -> None:
    relogio, registro = _Relogio(), _Diario()
    medidor = _AdaptadorQueEscoaDuas()
    governador = gov.GovernadorDoRadio(
        n_max=2,
        medidor=medidor, adaptador_de=lambda _u: ADAPTADOR_A_A3,
        registrar=registro, relogio=relogio,
    )
    governador.tique()
    vagas = []
    for uniq in (CONTROLE_1_A3, CONTROLE_2_A3, CONTROLE_3):
        vaga = governador.pedir_vaga(uniq, "som")
        assert isinstance(vaga, gov.Vaga)
        vaga.subiu()
        vagas.append(vaga)
    episodios, cedendo_antes, sobra = 0, False, 0.0
    for _ in range(1200):
        sobra += 23.4
        por_ponte, sobra = int(sobra), sobra - int(sobra)
        escritas = 0
        for vaga in vagas:
            if not vaga.cedendo:
                for _ in range(por_ponte):
                    vaga.contar_escrita()
                escritas += por_ponte
        medidor.janela(escritas)
        relogio.agora += gov.PERIODO_S
        governador.tique()
        cedendo = governador.publicar()[ADAPTADOR_A_A3]["cedendo"]
        if cedendo and not cedendo_antes:
            episodios += 1
        cedendo_antes = cedendo
    cedeu = registro.de(gov.CEDEU_NA_FONTE)
    assert episodios > 6, f"o dublê não repetiu o episódio ({episodios})"
    assert len(cedeu) <= 6, f"{len(cedeu)} bordas em cinco minutos: o diário gira e perde o resto"
    assert len(registro.de(gov.VOLTOU_A_ESCREVER)) in (len(cedeu), len(cedeu) - 1)
    contados = sum(1 + e["antes"]["episodios_calados"] for e in cedeu)
    calados_agora = governador._bordas_no_diario[ADAPTADOR_A_A3].calados
    assert contados + calados_agora == episodios, "episódio calado que o diário não contou"
    assert not any(v.derrubar for v in vagas), "o engasgo da R4 virou queda"


@dataclass
class _MedidorQueNaoSabe:
    endereco: str = ADAPTADOR_A_A3

    def amostrar(self) -> dict[str, ar.ArDoAdaptador]:
        return {
            self.endereco: ar.ArDoAdaptador(
                hci=0, endereco=self.endereco, entrada_por_s=None,
                saida_por_s=None, janela_s=0.25, motivo=ar.CONTADOR_PARADO,
            )
        }


def test_saida_que_nao_se_sabe_nao_vira_deficit() -> None:
    relogio, registro = _Relogio(), _Diario()
    governador = gov.GovernadorDoRadio(
        n_max=2,
        medidor=_MedidorQueNaoSabe(),
        adaptador_de=lambda _u: ADAPTADOR_A_A3,
        registrar=registro,
        relogio=relogio,
    )
    vaga = governador.pedir_vaga(CONTROLE_1_A3, "som")
    assert isinstance(vaga, gov.Vaga)
    vaga.subiu()
    for _ in range(8):
        for _ in range(24):
            vaga.contar_escrita()
        relogio.agora += gov.PERIODO_S
        governador.tique()
    assert vaga.cedendo is False
    assert registro.de(gov.CEDEU_NA_FONTE) == []
    assert governador.publicar()[ADAPTADOR_A_A3]["fila"] is None, "«não sei» publicado como número"


@dataclass
class _MedidorQueTroca:
    endereco: str = ADAPTADOR_A_A3
    sabe: bool = True

    def amostrar(self) -> dict[str, ar.ArDoAdaptador]:
        if self.sabe:
            return {
                self.endereco: ar.ArDoAdaptador(
                    hci=0, endereco=self.endereco, entrada_por_s=700.0,
                    saida_por_s=0.0, janela_s=gov.PERIODO_S, conexoes=(),
                )
            }
        return _MedidorQueNaoSabe(self.endereco).amostrar()


def test_nao_sei_nao_anda_o_relogio_do_teto() -> None:
    relogio, registro = _Relogio(), _Diario()
    medidor = _MedidorQueTroca()
    governador = gov.GovernadorDoRadio(
        n_max=2,
        medidor=medidor,
        adaptador_de=lambda _u: ADAPTADOR_A_A3,
        registrar=registro,
        relogio=relogio,
    )
    vaga = governador.pedir_vaga(CONTROLE_1_A3, "som")
    assert isinstance(vaga, gov.Vaga)
    vaga.subiu()
    for _ in range(24):
        vaga.contar_escrita()
    relogio.agora += gov.PERIODO_S
    governador.tique()
    assert vaga.cedendo is True

    medidor.sabe = False
    for _ in range(16):
        relogio.agora += gov.PERIODO_S
        governador.tique()
    assert vaga.derrubar is False
    assert registro.de(gov.FILA_PARADA) == []
    assert vaga.cedendo is True, "o «não sei» mudou a decisão sem medida"

    medidor.sabe = True
    for _ in range(12):
        for _ in range(23):
            if not vaga.cedendo:
                vaga.contar_escrita()
        relogio.agora += gov.PERIODO_S
        governador.tique()
    assert vaga.derrubar is True, "o teto parou de valer sobre a parada medida"
    [parada] = registro.de(gov.FILA_PARADA)
    assert gov.TETO_DE_CEDER_S < parada["depois"]["cedeu_s"] <= gov.TETO_DE_CEDER_S + 0.5


def _som_com_trafego_alheio(
    alheio: int, perdidas: int = 24
) -> tuple[gov.Vaga, _Diario, Callable[..., int]]:
    relogio, registro = _Relogio(), _Diario()
    medidor = _AdaptadorQueEscoaDuas()
    governador = gov.GovernadorDoRadio(
        n_max=2, medidor=medidor, adaptador_de=lambda _u: ADAPTADOR_A_A3,
        registrar=registro, relogio=relogio,
    )
    vaga = governador.pedir_vaga(CONTROLE_1_A3, "som")
    assert isinstance(vaga, gov.Vaga)
    vaga.subiu()

    def janela(tentativas: int, *, perde: bool = False) -> int:
        antes = vaga.escritas
        for _ in range(tentativas):
            if not vaga.cedendo:
                vaga.contar_escrita()
        medidor.janela(alheio + (0 if perde else vaga.escritas - antes))
        relogio.agora += gov.PERIODO_S
        governador.tique()
        return vaga.escritas - antes

    for _ in range(8):
        janela(23)
    janela(perdidas + alheio, perde=True)
    assert vaga.cedendo is True
    return vaga, registro, janela


@pytest.mark.parametrize("silencio", [0, 40])
@pytest.mark.parametrize("alheio", [0, 3])
def test_a_escrita_que_se_perdeu_nao_vira_adaptador_parado(silencio: int, alheio: int) -> None:
    vaga, registro, janela = _som_com_trafego_alheio(alheio)
    for _ in range(silencio):
        janela(0)
        assert not vaga.derrubar, "o silêncio da fonte contou como adaptador parado"
    passaram = [janela(23) for _ in range(4)]
    assert vaga.derrubar is False and registro.de(gov.FILA_PARADA) == []
    assert passaram[-1] == 23, f"o som não voltou em um segundo: {passaram}"
    assert len(registro.de(gov.VOLTOU_A_ESCREVER)) == 1


@pytest.mark.parametrize("alheio", [0, 4])
def test_o_adaptador_parado_cai_no_teto_mesmo_com_trafego_de_outro(alheio: int) -> None:
    vaga, registro, janela = _som_com_trafego_alheio(alheio, perdidas=40)
    for _ in range(20):
        janela(23, perde=True)
        if vaga.derrubar:
            break
    assert vaga.derrubar is True, "o tráfego de outro aparelho contou como a escrita de prova"
    assert len(registro.de(gov.FILA_PARADA)) == 1


def test_o_adaptador_que_nao_escoa_cai_no_teto() -> None:
    relogio, registro, kernel = _Relogio(), _Diario(), _Kernel()
    dado = kernel.por(0, ADAPTADOR_A_A3)
    governador = _governador(kernel, relogio, registro)
    vaga = governador.pedir_vaga(CONTROLE_1_A3, "som")
    assert isinstance(vaga, gov.Vaga)
    vaga.subiu()
    bomba = _bomba(vaga, relogio)
    governador.tique()
    caiu = False
    for _ in range(20):
        saidas = _uma_janela(bomba, relogio, dado, tx_por_quadro=0)
        governador.tique()
        if False in saidas:
            caiu = True
            break
    assert caiu
    assert bomba.fila_parada is True
    [parada] = registro.de(gov.FILA_PARADA)
    assert (parada["adaptador"], parada["familia"]) == (ADAPTADOR_A_A3, "2")
    assert parada["por_que"] == (
        f"o adaptador {ADAPTADOR_A_A3} não pôs no ar o que as pontes escreveram"
    )
    assert "bluetoothd" not in parada["por_que"], "afirmou o bluetoothd sem olhar para ele"


def _cano_que_enche() -> tuple[int, int]:
    leitura, escrita = os.pipe()
    with contextlib.suppress(OSError):
        fcntl.fcntl(escrita, 1031, 4096)
    fcntl.fcntl(escrita, fcntl.F_SETFL, fcntl.fcntl(escrita, fcntl.F_GETFL) | os.O_NONBLOCK)
    return leitura, escrita


class _CodificadorDeMentira:
    def __init__(self, **_kw: Any) -> None:
        pass

    def codificar(self, _pcm: bytes) -> bytes:
        return b"\x01" * af.BYTES_POR_QUADRO_OPUS


@pytest.mark.parametrize("calada", [False, True])
def test_o_escritor_que_so_devolve_eagain_derruba_a_ponte_em_dois_segundos(
    calada: bool, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(af, "a_ponte_do_radio_pode_subir", lambda: (True, ""))
    monkeypatch.setattr(af, "CodificadorOpus", _CodificadorDeMentira)
    caminho = tmp_path / "diario.jsonl"
    relogio = _Relogio()
    governador = gov.GovernadorDoRadio(
        n_max=2,
        adaptador_de=lambda _u: ADAPTADOR_A_A3,
        registrar=functools.partial(diario_a3.registrar, caminho=caminho),
        relogio=relogio,
    )
    vaga = governador.pedir_vaga(CONTROLE_1_A3, "som")
    assert isinstance(vaga, gov.Vaga)
    avisos: list[tuple[str, bool]] = []
    governador.ao_autorizar = lambda u: avisos.append((u, ponte.terminou_sozinha()))
    leitura, escrita = _cano_que_enche()
    try:
        ponte = af.PonteDeSomPorRadio(
            uniq=CONTROLE_1_A3,
            abrir_hidraw=lambda: escrita,
            fonte_de_pcm=af.fonte_com_ritmo(
                lambda n: (bytes(2) if calada else b"\x00\x10") * (n // 2), ms_por_report=10
            ),
            vaga=vaga,
        )
        inicio = time.monotonic()
        assert ponte.subir() is True, ponte.motivo
        if calada:
            vaga.fila_parada(af.TETO_DE_CEDER_S)
        prazo = inicio + 6.0
        while not ponte.terminou_sozinha() and time.monotonic() < prazo:
            time.sleep(0.02)
        durou = time.monotonic() - inicio
        assert ponte.terminou_sozinha(), "a ponte cedeu seis segundos sem cair"
        assert (0 if calada else af.TETO_DE_CEDER_S) < durou < af.TETO_DE_CEDER_S + 2.0, durou
        assert avisos == [(CONTROLE_1_A3, True)], "a queda não acordou a volta com a ponte já morta"
        assert ponte.motivo == af.MOTIVO_FILA_PARADA
        assert vaga.solta is True, "a ponte caiu e a vaga ficou ocupando o adaptador"
    finally:
        os.close(leitura)
    entradas = diario_a3.ler(caminhos=[caminho])
    o_que = [(e["o_que"], e.get("adaptador")) for e in entradas]
    assert o_que == [
        (diario_a3.PONTE_SUBIU, ADAPTADOR_A_A3),
        (gov.FILA_PARADA, ADAPTADOR_A_A3),
        (diario_a3.PONTE_DESCEU, ADAPTADOR_A_A3),
    ], o_que
    [parada] = [e for e in entradas if e["o_que"] == gov.FILA_PARADA]
    assert (parada["familia"], parada["depois"]["pelo"]) == ("2B", "kernel")
    assert parada["por_que"] == f"o bluetoothd não drena o adaptador {ADAPTADOR_A_A3}"


@pytest.mark.parametrize(("por_que", "viveu", "acorda"), [
    (af.A_FONTE_SECOU, 5.0, True), (af.A_FONTE_SECOU, 4.9, False), ("a escrita foi recusada", 9.0, False)])
def test_a_ponte_cuja_fonte_secou_acorda_a_volta_se_durou(por_que: str, viveu: float, acorda: bool) -> None:
    relogio, avisos = _Relogio(), list[str]()
    governador = _governador(_Kernel(), relogio, _Diario())
    governador.ao_autorizar = avisos.append
    vaga = governador.pedir_vaga(CONTROLE_1_A3, "som")
    vaga.subiu()
    relogio.agora += viveu
    vaga.soltar(por_que)
    assert avisos == [CONTROLE_1_A3] * acorda


def _dois_adaptadores_de_pe(relogio: _Relogio, registro: _Diario,
                            onde: dict[str, str]) -> gov.GovernadorDoRadio:
    kernel = _Kernel()
    kernel.por(0, ADAPTADOR_A_A3)
    kernel.por(1, ADAPTADOR_B_A3)
    governador = _governador(kernel, relogio, registro, adaptadores=onde)
    governador.tique()
    return governador


def test_a_terceira_ponte_pergunta_e_ligar_aqui_a_sobe_marcada() -> None:
    relogio, registro = _Relogio(), _Diario()
    onde = {CONTROLE_1_A3: ADAPTADOR_A_A3, CONTROLE_2_A3: ADAPTADOR_A_A3, CONTROLE_3: ADAPTADOR_A_A3}
    governador = _dois_adaptadores_de_pe(relogio, registro, onde)
    for uniq in (CONTROLE_1_A3, CONTROLE_2_A3):
        vaga = governador.pedir_vaga(uniq, "som")
        assert isinstance(vaga, gov.Vaga) and not vaga.alem_do_limite
        vaga.subiu()

    recusa = governador.pedir_vaga(CONTROLE_3, "haptica")
    assert isinstance(recusa, gov.Recusa), "a terceira ponte subiu sem perguntar"
    assert (recusa.motivo, recusa.vagas) == (gov.MOTIVO_CHEIO, (ADAPTADOR_B_A3,))
    assert recusa.frase == (
        "Este adaptador já tem 2 controles com som ou vibração. Há vaga em outro adaptador."
    )
    assert isinstance(governador.pedir_vaga(CONTROLE_3, "haptica"), gov.Recusa)
    assert len(registro.de(gov.ADAPTADOR_CHEIO)) == 1, "a pergunta repetida encheu o diário"
    [pedido] = governador.publicar()[ADAPTADOR_A_A3]["pedidos"]
    assert pedido == {"uniq": CONTROLE_3, "tipo": "vibracao", "vagas": [ADAPTADOR_B_A3]}

    assert governador.ligar_aqui(CONTROLE_3) is True
    vaga = governador.pedir_vaga(CONTROLE_3, "haptica")
    assert isinstance(vaga, gov.Vaga) and vaga.alem_do_limite is True
    vaga.subiu("vibracao")
    publicado = governador.publicar()[ADAPTADOR_A_A3]
    assert publicado["pedidos"] == []
    assert [p["alem_do_limite"] for p in publicado["pontes"]] == [False, False, True]
    [subida] = [e for e in registro.de(diario_a3.PONTE_SUBIU) if e["controle"] == CONTROLE_3]
    assert subida["alem_do_limite"] is True
    assert subida["frase"] == "3 pontes num adaptador (limite 2)."
    assert subida["por_que"] == "o usuário ligou além do limite"


def test_sem_ar_no_adaptador_a_ponte_espera_calada_e_volta_sozinha(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    relogio, registro = _Relogio(), _Diario()
    onde = {CONTROLE_1_A3: ADAPTADOR_A_A3, CONTROLE_2_A3: ADAPTADOR_A_A3}
    governador = _dois_adaptadores_de_pe(relogio, registro, onde)
    tetos = {ADAPTADOR_A_A3: 0, ADAPTADOR_B_A3: 2}
    monkeypatch.setattr(governador, "_n_max_de", lambda endereco: tetos[endereco])
    avisados: list[str] = []
    governador.ao_autorizar = avisados.append

    for _ in range(2):
        recusa = governador.pedir_vaga(CONTROLE_1_A3, "som")
        assert isinstance(recusa, gov.Recusa), "a ponte subiu num adaptador sem ar"
        assert (recusa.motivo, recusa.n_max, recusa.vagas) == (gov.MOTIVO_SEM_AR, 0, (ADAPTADOR_B_A3,))
        assert recusa.frase == "", f"a recusa sem ar ganhou frase de tela: {recusa.frase!r}"
    publicado = governador.publicar()[ADAPTADOR_A_A3]
    assert publicado["pedidos"] == [], "o adaptador sem ar virou pergunta na tela"
    assert publicado["sem_ar"] == [CONTROLE_1_A3]
    assert registro.de(gov.ADAPTADOR_CHEIO) == []
    [escrito] = registro.de(gov.SEM_AR_PARA_A_PONTE)
    assert (escrito["controle"], escrito["adaptador"]) == (CONTROLE_1_A3, ADAPTADOR_A_A3)
    assert escrito["por_que"].endswith("que comporta 0") and escrito["frase"] == ""

    governador.tique()
    assert avisados == [], "a ponte foi acordada com o adaptador ainda sem ar"
    tetos[ADAPTADOR_A_A3] = 1
    governador.tique()
    assert avisados == [CONTROLE_1_A3], "o ar voltou e ninguém acordou a ponte"
    vaga = governador.pedir_vaga(CONTROLE_1_A3, "som")
    assert isinstance(vaga, gov.Vaga) and vaga.alem_do_limite is False
    vaga.subiu()
    assert governador.publicar()[ADAPTADOR_A_A3]["sem_ar"] == []

    cheio = governador.pedir_vaga(CONTROLE_2_A3, "som")
    assert isinstance(cheio, gov.Recusa) and cheio.motivo == gov.MOTIVO_CHEIO
    assert cheio.frase.startswith("Este adaptador já tem 1 controle com som ou vibração."), (
        f"com teto de um, a frase conta um controle: {cheio.frase}")
    [pedido] = governador.publicar()[ADAPTADOR_A_A3]["pedidos"]
    assert pedido == {"uniq": CONTROLE_2_A3, "tipo": "som", "vagas": [ADAPTADOR_B_A3]}
    assert len(registro.de(gov.ADAPTADOR_CHEIO)) == 1


def test_sem_vaga_em_lugar_nenhum_a_ponte_sobe_marcada_e_o_diario_diz() -> None:
    relogio, registro = _Relogio(), _Diario()
    onde = {
        CONTROLE_1_A3: ADAPTADOR_A_A3, CONTROLE_2_A3: ADAPTADOR_A_A3, CONTROLE_3: ADAPTADOR_A_A3,
        "aa:bb:cc:00:00:04": ADAPTADOR_B_A3, "aa:bb:cc:00:00:05": ADAPTADOR_B_A3,
    }
    governador = _dois_adaptadores_de_pe(relogio, registro, onde)
    for uniq in (CONTROLE_1_A3, CONTROLE_2_A3, "aa:bb:cc:00:00:04", "aa:bb:cc:00:00:05"):
        vaga = governador.pedir_vaga(uniq, "som")
        assert isinstance(vaga, gov.Vaga)
        vaga.subiu()
    vaga = governador.pedir_vaga(CONTROLE_3, "som")
    assert isinstance(vaga, gov.Vaga), "sem vaga em lugar nenhum, a ponte foi recusada"
    assert vaga.alem_do_limite is True
    assert registro.de(gov.ADAPTADOR_CHEIO) == [], "perguntou mover sem ter para onde"
    vaga.subiu()
    [subida] = [e for e in registro.de(diario_a3.PONTE_SUBIU) if e["controle"] == CONTROLE_3]
    assert subida["alem_do_limite"] is True
    assert subida["por_que"] == "não há vaga em outro adaptador"
    assert "ligou" not in subida["por_que"], "o diário atribuiu uma escolha a quem usa"


def test_a_ponte_que_desce_devolve_a_vaga() -> None:
    relogio, registro = _Relogio(), _Diario()
    onde = {CONTROLE_1_A3: ADAPTADOR_A_A3, CONTROLE_2_A3: ADAPTADOR_A_A3, CONTROLE_3: ADAPTADOR_A_A3}
    governador = _dois_adaptadores_de_pe(relogio, registro, onde)
    vagas = [governador.pedir_vaga(u, "som") for u in (CONTROLE_1_A3, CONTROLE_2_A3)]
    for vaga in vagas:
        assert isinstance(vaga, gov.Vaga)
        vaga.subiu()
    vagas[0].soltar("sem som")
    vagas[0].soltar("sem som")
    terceira = governador.pedir_vaga(CONTROLE_3, "som")
    assert isinstance(terceira, gov.Vaga) and not terceira.alem_do_limite
    assert len(registro.de(diario_a3.PONTE_DESCEU)) == 1


def test_as_pontes_no_diario_dizem_controle_adaptador_e_tipo(tmp_path: Path) -> None:
    caminho = tmp_path / "diario.jsonl"
    relogio = _Relogio()
    governador = gov.GovernadorDoRadio(
        n_max=2,
        adaptador_de=lambda _u: ADAPTADOR_A_A3,
        registrar=functools.partial(diario_a3.registrar, caminho=caminho),
        relogio=relogio,
    )
    for uniq in (CONTROLE_1_A3, CONTROLE_2_A3, CONTROLE_3):
        vaga = governador.pedir_vaga(uniq, "som")
        assert isinstance(vaga, gov.Vaga)
        vaga.subiu()
    de_pe = diario_a3.pontes_de_pe(diario_a3.ler(caminhos=[caminho]), math.inf)
    assert de_pe == {ADAPTADOR_A_A3: {(u, "som") for u in (CONTROLE_1_A3, CONTROLE_2_A3, CONTROLE_3)}}


def test_o_limite_de_pontes_tem_um_dono_so() -> None:
    assert gov.GovernadorDoRadio().n_max == radio_da_mesa.PONTES_POR_ADAPTADOR_MEDIDO


def test_no_modo_falso_o_governador_nao_mede_o_ar() -> None:
    governador = gov.GovernadorDoRadio.de_producao()
    governador.iniciar()
    try:
        assert governador.ultima_amostra() is None
        assert governador._thread is None
    finally:
        governador.parar()


class _SubsystemComGovernador:
    def __init__(self, amostra: dict[str, Any]) -> None:
        self.governador = type(
            "G", (), {
                "ultima_amostra": lambda _s: dict(amostra),
                "publicar": lambda _s: {ADAPTADOR_A_A3: {"cedendo": True}},
                "tetos": lambda _s: {ADAPTADOR_A_A3: 2},
            },
        )()

    def pontes_de_pe(self) -> dict[str, str]:
        return {}


@pytest.mark.asyncio
async def test_o_state_full_le_a_amostra_do_governador() -> None:

    daemon = Daemon(controller=FakeController(transport="bt"))
    daemon.controller.describe_controllers = lambda: []  # type: ignore[attr-defined]
    daemon._alto_falante_subsystem = _SubsystemComGovernador({
        ADAPTADOR_A_A3: ar.ArDoAdaptador(
            hci=0, endereco=ADAPTADOR_A_A3, entrada_por_s=640.0, saida_por_s=190.0,
            janela_s=0.25, conexoes=(),
        ),
    })

    class _Handlers(IpcHandlersMixin):
        def __init__(self, alvo: Any) -> None:
            self.daemon = alvo
            self.store = alvo.store
            self.controller = alvo.controller

    handlers = _Handlers(daemon)
    handlers._afh_lido_em = time.monotonic()  # type: ignore[attr-defined]
    payload = await handlers._handle_daemon_state_full({})  # type: ignore[attr-defined]
    assert handlers._medidor_de_ar is None, "o state_full nasceu com um medidor próprio"
    a = payload["radio_ar"][ADAPTADOR_A_A3]
    assert (a["entrada_por_s"], a["saida_por_s"]) == (640.0, 190.0)
    assert a["n_max"] == 2
    assert payload["radio_governador"] == {ADAPTADOR_A_A3: {"cedendo": True}}


@dataclass
class _Controle:
    uniq: str
    caminho: str = "/dev/hidraw9"
    transporte: str = "bluetooth"


class _PonteDeMentira:
    criadas: ClassVar[list[Any]] = []

    def __init__(self, **kw: Any) -> None:
        self.uniq = kw["uniq"]
        self.vaga = kw.get("vaga")
        self.motivo = ""
        self.desceu = False
        _PonteDeMentira.criadas.append(self)

    def subir(self) -> bool:
        if self.vaga is not None:
            self.vaga.subiu("som")
        return True

    def descer(self, **_: Any) -> bool:
        self.desceu = True
        if self.vaga is not None:
            self.vaga.soltar("desceu")
        return True

    def esta_de_pe(self) -> bool:
        return not self.desceu

    def terminou_sozinha(self) -> bool:
        return False

    def levou_algo(self) -> bool:
        return True


@pytest.fixture
def som(monkeypatch: pytest.MonkeyPatch) -> Any:
    from hefesto_dualsense4unix.integrations import endpoint_de_haptica as eh
    from hefesto_dualsense4unix.integrations import filho_de_som as fs

    _PonteDeMentira.criadas = []
    gravadores: list[str] = []

    def _fonte(no: str, **_kw: Any) -> tuple[Any, str, str]:
        gravadores.append(no)
        return (lambda _n: b""), f"gravador:{no}", ""

    monkeypatch.setattr(af, "sink_esta_tocando", lambda nome, *_a, **_k: True)
    monkeypatch.setattr(af, "PonteDeSomPorRadio", _PonteDeMentira)
    monkeypatch.setattr(af, "fonte_do_monitor_do_no", _fonte)
    monkeypatch.setattr(fs, "derrubar_leitor_de_pipe", lambda *_a, **_k: None)
    monkeypatch.setattr(eh, "endpoints_de_pe", lambda *a, **k: {})
    monkeypatch.setattr(eh, "varrer_endpoints_orfaos", lambda *a, **k: None)
    monkeypatch.setattr(af, "sinks_com_motores", lambda *a, **k: [])
    monkeypatch.setattr(mod.AltoFalanteSubsystem, "_donos_dos_fluxos", lambda self: frozenset())

    class _Ger:
        def reconciliar(self, *_a: Any, **_k: Any) -> None:
            return None

        def dormir(self, _s: float) -> bool:
            return False

        def parar(self) -> None:
            return None

    sub = mod.AltoFalanteSubsystem(gerenciador=_Ger(), fonte_de_controles=lambda: [])
    sub.governador = _dois_adaptadores_de_pe(_Relogio(), _Diario(), {})
    return sub, gravadores


def test_a_terceira_espera_a_resposta_sem_gravador_e_sem_derrubar_o_no(som: Any) -> None:
    sub, gravadores = som
    sub._casar_as_pontes([_Controle(u) for u in (CONTROLE_1_A3, CONTROLE_2_A3, CONTROLE_3)])
    assert sorted(sub._pontes) == [CONTROLE_1_A3, CONTROLE_2_A3]
    assert af.nome_do_sink(CONTROLE_3) not in gravadores
    assert CONTROLE_3 not in sub._ponte_recusada, "a pergunta virou recusa e apagaria o nó"
    assert sub._esperando_vaga == frozenset({(CONTROLE_3, "som")})


def test_a_ponte_sem_ar_espera_sem_motivo_de_tela_e_a_cheia_diz_o_dela(
    som: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    sub, gravadores = som
    tetos = {ADAPTADOR_A_A3: 0, ADAPTADOR_B_A3: 2}
    monkeypatch.setattr(sub.governador, "_n_max_de", lambda endereco: tetos[endereco])
    sub._casar_as_pontes([_Controle(CONTROLE_1_A3)])
    assert CONTROLE_1_A3 not in sub._pontes and af.nome_do_sink(CONTROLE_1_A3) not in gravadores
    assert sub._esperando_vaga == frozenset({(CONTROLE_1_A3, "som")})
    assert not sub.por_que_sem_ponte(CONTROLE_1_A3), (
        f"a espera do ar chegou à tela: {sub.por_que_sem_ponte(CONTROLE_1_A3)!r}"
    )
    tetos[ADAPTADOR_A_A3] = 1
    sub._casar_as_pontes([_Controle(u) for u in (CONTROLE_1_A3, CONTROLE_2_A3)])
    assert sorted(sub._pontes) == [CONTROLE_1_A3], "o ar voltou e a ponte não subiu"
    assert "já tem 1 controle com som" in str(sub.por_que_sem_ponte(CONTROLE_2_A3)), (
        "o adaptador cheio perdeu a frase")


def test_quem_espera_vaga_nao_acorda_a_volta_e_a_resposta_acorda(
    som: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    sub, _ = som
    monkeypatch.setattr(
        af, "sinks_que_tocam", lambda nomes: {n for n in nomes if n == af.nome_do_sink(CONTROLE_3)}
    )
    sub._no_radio = frozenset({CONTROLE_3})
    sub._o_que_a_volta_viu = sub._o_que_a_mesa_do_som_diz()
    sub._esperando_vaga = frozenset({(CONTROLE_3, "som")})
    assert sub._a_mesa_do_som_mudou() is False
    assert sub._volta_pedida is False
    sub._esquecer_a_espera(CONTROLE_3)
    assert sub._volta_pedida is True and sub._acordar.is_set()


def test_a_ponte_do_som_calada_fica_de_pe_na_pausa_e_cede_a_quem_espera_vaga(
    som: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    sub, _ = som
    agora = [100.0]
    sub._relogio = lambda: agora[0]
    tocando = [True]
    monkeypatch.setattr(af, "sink_esta_tocando", lambda nome, *_a, **_k: tocando[0])
    sub._casar_as_pontes([_Controle(CONTROLE_1_A3)])
    ponte = sub._pontes[CONTROLE_1_A3]
    assert sub._modo_da_ponte[CONTROLE_1_A3] == "som"
    tocando[0] = False
    agora[0] += 1
    sub._casar_as_pontes([_Controle(CONTROLE_1_A3)])
    assert sub._pontes.get(CONTROLE_1_A3) is ponte
    assert not sub.por_que_sem_ponte(CONTROLE_1_A3)
    sub._esperando_vaga = frozenset({(CONTROLE_2_A3, "som")})
    sub._casar_as_pontes([_Controle(CONTROLE_1_A3)])
    assert CONTROLE_1_A3 not in sub._pontes, "a ponte calada segurou a vaga de quem quer tocar"
    assert sub.por_que_sem_ponte(CONTROLE_1_A3), "a ponte desceu sem dizer o porquê à tela"
    sub._esperando_vaga = frozenset()
    monkeypatch.setattr(_PonteDeMentira, "levou_algo", lambda _self: False)
    tocando[0] = True
    sub._casar_as_pontes([_Controle(CONTROLE_1_A3)])
    tocando[0] = False
    agora[0] += 1
    sub._casar_as_pontes([_Controle(CONTROLE_1_A3)])
    assert CONTROLE_1_A3 not in sub._pontes


CONTROLE_4_A3 = "aa:bb:cc:00:00:04"


def test_a_ponte_que_levou_som_fica_de_pe_calada_sem_prazo_de_p1_a_p4(
    som: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    sub, _ = som
    mesa = (CONTROLE_1_A3, CONTROLE_2_A3, CONTROLE_3, CONTROLE_4_A3)
    sub.governador = _dois_adaptadores_de_pe(_Relogio(), _Diario(), {
        CONTROLE_1_A3: ADAPTADOR_A_A3, CONTROLE_2_A3: ADAPTADOR_A_A3,
        CONTROLE_3: ADAPTADOR_B_A3, CONTROLE_4_A3: ADAPTADOR_B_A3})
    agora = [100.0]
    sub._relogio = lambda: agora[0]
    tocando = [True]
    monkeypatch.setattr(af, "sink_esta_tocando", lambda nome, *_a, **_k: tocando[0])
    sub._casar_as_pontes([_Controle(u) for u in mesa])
    pontes = {u: sub._pontes[u] for u in mesa}

    tocando[0] = False
    for passo in (45.0, 600.0):
        agora[0] += passo
        sub._casar_as_pontes([_Controle(u) for u in mesa])
        assert {u: sub._pontes.get(u) for u in mesa} == pontes, (
            f"a ponte calada desceu com {passo:.0f} s de silêncio e o primeiro som se perde "
            "(D-1912-A-PONTE-QUE-LEVOU-SOM-FICA-DE-PE-CALADA)")
    assert sub._proximo_prazo(None) is None, "a ponte calada ainda acorda a volta por um prazo"

    sub._casar_as_pontes([_Controle(u) for u in mesa if u != CONTROLE_2_A3])
    assert CONTROLE_2_A3 not in sub._pontes and pontes[CONTROLE_2_A3].desceu, (
        "o controle saiu e a ponte dele ficou de pé")
    assert all(sub._pontes.get(u) is pontes[u] for u in mesa if u != CONTROLE_2_A3)

    sub._esperando_vaga = frozenset({(CONTROLE_2_A3, "som")})
    sub._casar_as_pontes([_Controle(u) for u in mesa])
    assert not any(u in sub._pontes for u in (CONTROLE_1_A3, CONTROLE_3, CONTROLE_4_A3)), (
        "a ponte calada segurou a vaga de quem quer tocar")


def test_a_ponte_que_caiu_na_fila_parada_volta_quando_a_espera_vence(som: Any) -> None:
    sub, _ = som
    mesa = (CONTROLE_1_A3, CONTROLE_2_A3, CONTROLE_3, CONTROLE_4_A3)
    relogio = _Relogio()
    governador = sub.governador = _dois_adaptadores_de_pe(relogio, _Diario(), {
        u: ADAPTADOR_A_A3 if n < 2 else ADAPTADOR_B_A3 for n, u in enumerate(mesa)})
    governador.ao_autorizar = sub._esquecer_a_espera

    def volta() -> dict[str, Any]:
        sub._volta_pedida = False
        sub._casar_as_pontes([_Controle(u) for u in mesa])
        return dict(sub._pontes)

    primeiras = volta()
    assert sorted(primeiras) == sorted(mesa)
    for falta in (gov.ESPERA_DA_FILA_PARADA_S, 2 * gov.ESPERA_DA_FILA_PARADA_S):
        caidas = [sub._pontes[u] for u in mesa[:2]]
        caidas[0].vaga.fila_parada(af.TETO_DE_CEDER_S)
        for ponte in caidas:
            sub._volta_pedida, ponte.vaga.derrubar = False, True
            ponte.terminou_sozinha = lambda: True
            ponte.vaga.soltar(af.MOTIVO_FILA_PARADA)
            assert sub._volta_pedida, "a ponte caiu e a volta seguiu dormindo"
        assert sorted(volta()) == sorted(mesa[2:]) and governador._tem_trabalho()
        relogio.agora += falta - 0.1
        governador.tique()
        assert not sub._volta_pedida, "acordou antes de o adaptador poder tentar"
        relogio.agora += 0.1
        governador.tique()
        assert sub._volta_pedida, "a espera venceu e ninguém tentou de novo"
        de_pe = volta()
        assert sorted(de_pe) == sorted(mesa)
        assert not any(de_pe[p.uniq] is p for p in caidas)
        assert all(de_pe[u] is primeiras[u] for u in mesa[2:])


@pytest.mark.asyncio
async def test_o_ipc_ligar_aqui_responde_pelo_governador() -> None:

    relogio, registro = _Relogio(), _Diario()
    onde = {CONTROLE_1_A3: ADAPTADOR_A_A3, CONTROLE_2_A3: ADAPTADOR_A_A3, CONTROLE_3: ADAPTADOR_A_A3}
    governador = _dois_adaptadores_de_pe(relogio, registro, onde)
    for uniq in (CONTROLE_1_A3, CONTROLE_2_A3):
        vaga = governador.pedir_vaga(uniq, "som")
        assert isinstance(vaga, gov.Vaga)
        vaga.subiu()
    assert isinstance(governador.pedir_vaga(CONTROLE_3, "som"), gov.Recusa)

    class _Handlers(IpcHandlersMixin):
        def __init__(self, alvo: Any) -> None:
            self.daemon = alvo

    handlers = _Handlers(
        SimpleNamespace(_alto_falante_subsystem=SimpleNamespace(governador=governador))
    )
    resposta = await handlers._handle_radio_ponte_ligar_aqui({"uniq": CONTROLE_3})
    assert resposta == {"status": "ok", "uniq": CONTROLE_3}
    vaga = governador.pedir_vaga(CONTROLE_3, "som")
    assert isinstance(vaga, gov.Vaga)
    assert vaga.alem_do_limite is True and vaga.por_escolha_do_usuario is True

    with pytest.raises(ValueError):
        await handlers._handle_radio_ponte_ligar_aqui({})
    sem = _Handlers(SimpleNamespace(_alto_falante_subsystem=None))
    assert (await sem._handle_radio_ponte_ligar_aqui({"uniq": CONTROLE_3}))["status"] == (
        "sem_governador"
    )


def test_o_start_liga_o_aviso_e_o_ligar_aqui_acaba_a_espera(
    som: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    sub, _ = som
    governador = sub.governador
    sub.governador = None
    sub._governador_injetado = governador
    monkeypatch.setattr(mod.AltoFalanteSubsystem, "_loop", lambda self: None)

    class _Ctx:
        controller = None
        store = None

    try:
        asyncio.run(sub.start(_Ctx()))
        assert sub.governador is governador

        sub._casar_as_pontes([_Controle(u) for u in (CONTROLE_1_A3, CONTROLE_2_A3, CONTROLE_3)])
        assert sub._esperando_vaga == frozenset({(CONTROLE_3, "som")})
        assert governador.ligar_aqui(CONTROLE_3.replace(":", "").upper()) is True
        assert sub._esperando_vaga == frozenset(), "a resposta veio e o controle seguiu esperando"
        sub._casar_as_pontes([_Controle(u) for u in (CONTROLE_1_A3, CONTROLE_2_A3, CONTROLE_3)])
        assert sorted(sub._pontes) == [CONTROLE_1_A3, CONTROLE_2_A3, CONTROLE_3]
        assert sub._pontes[CONTROLE_3].vaga.alem_do_limite is True
    finally:
        asyncio.run(sub.stop())


def test_a_ponte_que_nao_subiu_devolve_a_vaga_ao_descer(monkeypatch: pytest.MonkeyPatch) -> None:
    relogio, registro = _Relogio(), _Diario()
    governador = gov.GovernadorDoRadio(
        n_max=2,
        adaptador_de=lambda _u: ADAPTADOR_A_A3, registrar=registro, relogio=relogio
    )
    vaga = governador.pedir_vaga(CONTROLE_1_A3, "som")
    assert isinstance(vaga, gov.Vaga)
    monkeypatch.setattr(af, "a_ponte_do_radio_pode_subir", lambda: (False, "sem agente"))
    ponte = af.PonteDeSomPorRadio(
        uniq=CONTROLE_1_A3, abrir_hidraw=lambda: None, fonte_de_pcm=lambda n: b"", vaga=vaga
    )
    assert ponte.subir() is False
    ponte.descer()
    assert vaga.solta is True, "a ponte que nunca subiu segurou a vaga"
    assert governador.publicar() == {}, "o adaptador seguiu com uma vaga de ninguém"
    assert registro.de(diario_a3.PONTE_DESCEU) == [], "desceu no diário o que nunca subiu"


def test_sem_fonte_o_subsystem_devolve_a_vaga(som: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    sub, _ = som
    fonte_de_verdade = af.fonte_do_monitor_do_no

    def _sem_fonte_no_3(no: str, **kw: Any) -> tuple[Any, Any, str]:
        if no == af.nome_do_sink(CONTROLE_3):
            return None, None, "o gravador não subiu"
        return fonte_de_verdade(no, **kw)

    monkeypatch.setattr(af, "fonte_do_monitor_do_no", _sem_fonte_no_3)
    sub._casar_as_pontes([_Controle(CONTROLE_1_A3), _Controle(CONTROLE_3)])
    assert sorted(sub._pontes) == [CONTROLE_1_A3]
    sub._casar_as_pontes([_Controle(CONTROLE_1_A3), _Controle(CONTROLE_2_A3)])
    assert sorted(sub._pontes) == [CONTROLE_1_A3, CONTROLE_2_A3]
    assert sub._esperando_vaga == frozenset()


def _tres_pontes_num_adaptador_que_escoa_duas(
    tipos: tuple[str, str, str], janelas: int = 40,
) -> tuple[list[gov.Vaga], list[dict[str, tuple[bool, bool]]]]:
    relogio, registro = _Relogio(), _Diario()
    medidor = _AdaptadorQueEscoaDuas()
    governador = gov.GovernadorDoRadio(
        n_max=2, medidor=medidor, adaptador_de=lambda _u: ADAPTADOR_A_A3,
        registrar=registro, relogio=relogio,
    )
    governador.tique()
    vagas = []
    for uniq, tipo in zip((CONTROLE_1_A3, CONTROLE_2_A3, CONTROLE_3), tipos, strict=True):
        vaga = governador.pedir_vaga(uniq, tipo)
        assert isinstance(vaga, gov.Vaga)
        vaga.subiu()
        vagas.append(vaga)
    vistas: list[dict[str, tuple[bool, bool]]] = []
    for _ in range(janelas):
        escritas = 0
        for vaga in vagas:
            if not vaga.cedendo:
                por_ponte = 12 if vaga.no_degrau else 23
                for _ in range(por_ponte):
                    vaga.contar_escrita()
                escritas += por_ponte
        medidor.janela(escritas)
        relogio.agora += gov.PERIODO_S
        governador.tique()
        vistas.append({v.uniq: (v.cedendo, v.no_degrau) for v in vagas})
    return vagas, vistas


_TIPOS = (gov.TIPO_SOM, gov.TIPO_VIBRACAO, gov.TIPO_VIBRACAO)


def test_com_o_degrau_desligado_quem_nao_cabe_cede_inteiro() -> None:
    assert radio_da_mesa.DEGRAU_DO_MEIO_LIGADO is False
    _vagas, vistas = _tres_pontes_num_adaptador_que_escoa_duas(_TIPOS)
    assert any(c for janela in vistas for c, _d in janela.values()), "ninguém cedeu"
    assert not any(d for janela in vistas for _c, d in janela.values())


def test_com_o_degrau_ligado_a_vibracao_cede_a_taxa_antes_do_corte(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(radio_da_mesa, "DEGRAU_DO_MEIO_LIGADO", True)
    vagas, vistas = _tres_pontes_num_adaptador_que_escoa_duas(_TIPOS)
    por_uniq = {v.uniq: v.tipo for v in vagas}
    no_degrau = {u for janela in vistas for u, (_c, d) in janela.items() if d}
    cederam = {u for janela in vistas for u, (c, _d) in janela.items() if c}
    assert no_degrau, "nenhuma ponte de vibração ficou no degrau"
    assert all(por_uniq[u] == gov.TIPO_VIBRACAO for u in no_degrau), no_degrau
    assert all(por_uniq[u] == gov.TIPO_SOM for u in cederam), (
        f"ponte de vibração cedeu inteira com o degrau ligado: {cederam}")
    for janela in vistas:
        assert not any(c and d for c, d in janela.values()), "no degrau E calada na mesma vez"


@pytest.mark.parametrize("tipos", [
    (gov.TIPO_VIBRACAO, gov.TIPO_SOM, gov.TIPO_VIBRACAO),
    (gov.TIPO_VIBRACAO, gov.TIPO_VIBRACAO, gov.TIPO_SOM),
])
def test_o_degrau_e_pelo_tipo_da_ponte_e_nunca_pela_ordem_de_chegada(
    monkeypatch: pytest.MonkeyPatch, tipos: tuple[str, str, str],
) -> None:
    monkeypatch.setattr(radio_da_mesa, "DEGRAU_DO_MEIO_LIGADO", True)
    vagas, vistas = _tres_pontes_num_adaptador_que_escoa_duas(tipos)
    por_uniq = {v.uniq: v.tipo for v in vagas}
    no_degrau = {u for janela in vistas for u, (_c, d) in janela.items() if d}
    assert no_degrau
    assert {por_uniq[u] for u in no_degrau} == {gov.TIPO_VIBRACAO}


@pytest.fixture
def sem_degrau_pedido(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(radio_da_mesa, "_DEGRAUS_PEDIDOS", {})


def _quem_ficou_no_degrau() -> set[str]:
    _vagas, vistas = _tres_pontes_num_adaptador_que_escoa_duas(_TIPOS)
    return {u for janela in vistas for u, (_c, d) in janela.items() if d}


async def test_o_degrau_se_troca_com_o_servico_de_pe_so_no_controle_pedido(
    monkeypatch: pytest.MonkeyPatch, sem_degrau_pedido: None,
) -> None:
    pedir = functools.partial(IpcHandlersMixin._handle_radio_degrau_set, cast(Any, None))
    assert _quem_ficou_no_degrau() == set()
    resposta = await pedir({"uniq": CONTROLE_2_A3.replace(":", "").upper(), "ligado": True})
    assert (resposta["status"], resposta["ligado"]) == ("ok", True)
    assert _quem_ficou_no_degrau() == {CONTROLE_2_A3}
    await pedir({"uniq": CONTROLE_2_A3, "ligado": None})
    assert _quem_ficou_no_degrau() == set()
    monkeypatch.setattr(radio_da_mesa, "DEGRAU_DO_MEIO_LIGADO", True)
    await pedir({"uniq": CONTROLE_2_A3, "ligado": False})
    assert _quem_ficou_no_degrau() == {CONTROLE_3}
    for errado in ({}, {"uniq": CONTROLE_3}, {"ligado": True},
                   {"uniq": "", "ligado": True}, {"uniq": CONTROLE_3, "ligado": 1}):
        with pytest.raises(ValueError, match=r"radio\.degrau\.set"):
            await pedir(errado)


def test_o_degrau_pedido_cai_sozinho_se_a_sentada_nao_o_solta(sem_degrau_pedido: None) -> None:
    relogio = _Relogio()
    assert radio_da_mesa.pedir_o_degrau(CONTROLE_3, True, relogio=relogio)
    assert radio_da_mesa.degrau_pedido(CONTROLE_3, relogio=relogio) is True
    relogio.agora += radio_da_mesa.PRAZO_DO_DEGRAU_PEDIDO_S
    assert radio_da_mesa.degrau_pedido(CONTROLE_3, relogio=relogio) is None


_AMOSTRAS_C4 = Path(__file__).resolve().parents[1] / "fixtures" / "a_ponte_em_fatias_no_ar"


_JANELAS_POR_LINHA = 8


_CONTROLES_DO_A = tuple(f"aa:bb:cc:00:00:{i:02x}" for i in range(0x11, 0x15))


_CONTROLES_DO_B = tuple(f"aa:bb:cc:00:00:{i:02x}" for i in range(0x21, 0x25))


def _linhas_da_amostra(nome: str) -> list[dict[str, Any]]:

    texto = (_AMOSTRAS_C4 / nome).read_text(encoding="utf-8")
    return [json.loads(linha) for linha in texto.splitlines() if linha.strip()]


class _MedidorDasAmostras:

    def __init__(self, formacoes: dict[str, tuple[str, ...]]) -> None:
        self.formacoes = dict(formacoes)
        self.linha: dict[str, dict[str, Any] | None] = dict.fromkeys(formacoes)

    def amostrar(self) -> dict[str, ar.ArDoAdaptador]:
        saida = {}
        for hci, (endereco, controles) in enumerate(self.formacoes.items()):
            linha = self.linha.get(endereco)
            enlaces = tuple(
                ar.Enlace(handle=10 + i, endereco=c, tipo=ar.TIPO_ACL, saida=True, estado=1,
                          link_mode=0)
                for i, c in enumerate(controles))
            saida[endereco] = ar.ArDoAdaptador(
                hci=hci, endereco=endereco,
                entrada_por_s=None if linha is None else linha["acl_rx_por_s"],
                saida_por_s=None if linha is None else linha["acl_tx_por_s"],
                janela_s=gov.PERIODO_S, conexoes=enlaces)
        return saida


def _quem_escreve(linha: dict[str, Any]) -> int:
    if linha.get("valida", True):
        return round(float(linha["pontes_de_pe"] or 0))
    return round(float(linha["acl_tx_por_s"] or 0.0) / radio_da_mesa.HZ_DA_PONTE)


class _MesaDasAmostras:

    def __init__(self, formacoes: dict[str, tuple[str, ...]], *,
                 tipos: tuple[str, ...] = ("som", "vibracao", "som", "vibracao")) -> None:
        self.relogio, self.registro = _Relogio(), _Diario()
        self.medidor = _MedidorDasAmostras(formacoes)
        onde = {c: e for e, cs in formacoes.items() for c in cs}
        self.governador = gov.GovernadorDoRadio(
            medidor=self.medidor, adaptador_de=lambda uniq: onde.get(uniq, ""),
            registrar=self.registro, relogio=self.relogio)
        self.tipos = tipos
        self.vagas: dict[str, list[gov.Vaga]] = {e: [] for e in formacoes}
        self.caidas: list[str] = []
        self.governador.tique()

    def _vagas_para(self, endereco: str, quantas: int) -> list[gov.Vaga]:
        vagas = self.vagas[endereco]
        controles = self.medidor.formacoes[endereco]
        while len(vagas) < quantas:
            uniq = controles[len(vagas)]
            vaga = self.governador.pedir_vaga(uniq, self.tipos[len(vagas) % len(self.tipos)])
            if not isinstance(vaga, gov.Vaga):
                assert self.governador.ligar_aqui(uniq)
                vaga = self.governador.pedir_vaga(uniq, self.tipos[len(vagas)])
            assert isinstance(vaga, gov.Vaga), vaga
            vaga.subiu()
            vagas.append(vaga)
        return vagas

    def tocar(self, linhas: dict[str, dict[str, Any] | None], janelas: int = _JANELAS_POR_LINHA,
              ) -> None:
        for _ in range(janelas):
            for endereco, linha in linhas.items():
                self.medidor.linha[endereco] = linha
                if linha is None:
                    continue
                de_pe = round(float(linha["pontes_de_pe"] or 0))
                vagas = self._vagas_para(endereco, de_pe)
                escrevem = _quem_escreve(linha)
                for i, vaga in enumerate(vagas):
                    if i < escrevem and not vaga.cedendo:
                        for _ in range(23):
                            vaga.contar_escrita()
                        if i == 0:
                            vaga.contar_escrita()
            self.relogio.agora += gov.PERIODO_S
            self.governador.tique()
            self.caidas += [v.uniq for vs in self.vagas.values() for v in vs if v.derrubar]

    def publicado(self, endereco: str) -> dict[str, Any]:
        publicado: dict[str, Any] | None = self.governador.publicar().get(endereco)
        if publicado is None:
            return {"n_max": self.governador.tetos()[endereco], "medida": None}
        return publicado


def _a_base(mesa: _MesaDasAmostras, endereco: str, ate_pontes: int = 3) -> None:
    for linha in _linhas_da_amostra("c4-base-0212.jsonl"):
        if linha["pontes"] <= ate_pontes:
            mesa.tocar({endereco: linha})


def test_a_base_baixa_o_teto_para_dois_e_ninguem_cai() -> None:
    mesa = _MesaDasAmostras({ADAPTADOR_A_A3: _CONTROLES_DO_A})
    _a_base(mesa, ADAPTADOR_A_A3)
    publicado = mesa.publicado(ADAPTADOR_A_A3)
    assert publicado["n_max"] == 2, publicado
    assert publicado["medida"]["teto_corrigido"] == 2
    vagas = mesa.vagas[ADAPTADOR_A_A3]
    assert [v.alem_do_limite for v in vagas] == [False, False, True]
    assert not mesa.caidas, "o teto medido derrubou ponte"


def test_a_janela_invalida_da_base_nao_entra_como_quatro_pontes() -> None:
    mesa = _MesaDasAmostras({ADAPTADOR_A_A3: _CONTROLES_DO_A})
    _a_base(mesa, ADAPTADOR_A_A3, ate_pontes=4)
    medida = mesa.publicado(ADAPTADOR_A_A3)["medida"]
    assert medida["pontes_escrevendo"] == 3, medida
    assert mesa.publicado(ADAPTADOR_A_A3)["n_max"] == 2
    assert not mesa.caidas


def test_a_de_2_4_ghz_fica_em_quatro_e_o_custo_segue_a_medida() -> None:
    mesa = _MesaDasAmostras({ADAPTADOR_A_A3: _CONTROLES_DO_A})
    linhas = _linhas_da_amostra("c4-wifi24-0212.jsonl")
    medidas: dict[int, dict[str, Any]] = {}
    for linha in linhas[:5]:
        mesa.tocar({ADAPTADOR_A_A3: linha})
        publicado = mesa.publicado(ADAPTADOR_A_A3)
        assert publicado["n_max"] == 4, (linha["pontes"], publicado)
        if linha["pontes"]:
            medidas[linha["pontes"]] = publicado["medida"]
    livre = linhas[0]["acl_rx_por_s"]
    for pontes, escreveram in ((3, 3), (4, 3)):
        agora = linhas[pontes]["acl_rx_por_s"]
        assert medidas[pontes]["pontes_escrevendo"] == escreveram, medidas[pontes]
        esperado = radio_da_mesa.custo_por_ponte(livre, agora, escreveram)
        assert medidas[pontes]["custo_por_ponte"] == pytest.approx(esperado, abs=0.1)
    assert medidas[3]["custo_por_ponte"] == pytest.approx(187, rel=0.03)
    assert all(abs(m["custo_por_ponte"] - radio_da_mesa.CUSTO_DA_PONTE_FATIAS_S) > 15
               for m in medidas.values())
    assert not mesa.caidas


def test_uma_janela_ruim_no_meio_de_boas_nao_muda_o_teto() -> None:
    mesa = _MesaDasAmostras({ADAPTADOR_A_A3: _CONTROLES_DO_A})
    linhas = _linhas_da_amostra("c4-wifi24-0212.jsonl")
    tres = next(li for li in linhas if li["pontes"] == 3)
    for linha in linhas:
        if linha["pontes"] < 3:
            mesa.tocar({ADAPTADOR_A_A3: linha})
    ruim = dict(tres, acl_rx_por_s=400.0)
    for _ in range(3):
        mesa.tocar({ADAPTADOR_A_A3: tres}, janelas=3)
        mesa.tocar({ADAPTADOR_A_A3: ruim}, janelas=1)
    assert mesa.publicado(ADAPTADOR_A_A3)["n_max"] == 4


@pytest.mark.parametrize("tipos", [
    ("som", "vibracao", "som", "vibracao"), ("vibracao", "vibracao", "som", "som")])
@pytest.mark.parametrize("a_base_primeiro", [True, False])
def test_dois_adaptadores_cada_um_com_o_seu_teto(
    tipos: tuple[str, ...], a_base_primeiro: bool,
) -> None:
    mesa = _MesaDasAmostras(
        {ADAPTADOR_A_A3: _CONTROLES_DO_A, ADAPTADOR_B_A3: _CONTROLES_DO_B}, tipos=tipos)
    base = [li for li in _linhas_da_amostra("c4-base-0212.jsonl") if li["pontes"] <= 3]
    wifi = _linhas_da_amostra("c4-wifi24-0212.jsonl")[:5]
    for i in range(max(len(base), len(wifi))):
        linha_a = base[i] if i < len(base) else base[-1]
        linha_b = wifi[i] if i < len(wifi) else wifi[-1]
        ordem = ({ADAPTADOR_A_A3: linha_a, ADAPTADOR_B_A3: linha_b} if a_base_primeiro
                 else {ADAPTADOR_B_A3: linha_b, ADAPTADOR_A_A3: linha_a})
        mesa.tocar(ordem)
    assert mesa.publicado(ADAPTADOR_A_A3)["n_max"] == 2
    assert mesa.publicado(ADAPTADOR_B_A3)["n_max"] == 4
    assert mesa.governador.tetos() == {ADAPTADOR_A_A3: 2, ADAPTADOR_B_A3: 4}
    assert not mesa.caidas


def test_o_controle_que_sai_devolve_a_previsao() -> None:
    mesa = _MesaDasAmostras({ADAPTADOR_A_A3: _CONTROLES_DO_A})
    _a_base(mesa, ADAPTADOR_A_A3)
    assert mesa.publicado(ADAPTADOR_A_A3)["n_max"] == 2
    mesa.medidor.formacoes[ADAPTADOR_A_A3] = _CONTROLES_DO_A[:3]
    mesa.tocar({ADAPTADOR_A_A3: None}, janelas=1)
    mesa.medidor.linha[ADAPTADOR_A_A3] = {"acl_rx_por_s": 540.0, "acl_tx_por_s": 0.0,
                                       "pontes_de_pe": 0}
    mesa.relogio.agora += gov.PERIODO_S
    mesa.governador.tique()
    assert mesa.publicado(ADAPTADOR_A_A3)["medida"]["teto_corrigido"] is None
    assert mesa.publicado(ADAPTADOR_A_A3)["n_max"] > 2


def test_o_prazo_vencido_devolve_a_previsao() -> None:
    mesa = _MesaDasAmostras({ADAPTADOR_A_A3: _CONTROLES_DO_A})
    _a_base(mesa, ADAPTADOR_A_A3)
    assert mesa.publicado(ADAPTADOR_A_A3)["n_max"] == 2
    mesa.relogio.agora += radio_da_mesa.VALIDADE_DA_CORRECAO_DO_TETO_S + 1.0
    assert mesa.publicado(ADAPTADOR_A_A3)["n_max"] == 4


def test_o_prazo_que_vence_na_leitura_tira_a_marca_na_janela_seguinte() -> None:
    mesa = _MesaDasAmostras({ADAPTADOR_A_A3: _CONTROLES_DO_A})
    _a_base(mesa, ADAPTADOR_A_A3)
    vagas = mesa.vagas[ADAPTADOR_A_A3]
    assert [v.alem_do_limite for v in vagas] == [False, False, True]
    mesa.relogio.agora += radio_da_mesa.VALIDADE_DA_CORRECAO_DO_TETO_S + 1.0
    assert mesa.publicado(ADAPTADOR_A_A3)["n_max"] == 4
    tres = next(li for li in _linhas_da_amostra("c4-base-0212.jsonl") if li["pontes"] == 3)
    mesa.tocar({ADAPTADOR_A_A3: tres}, janelas=1)
    assert mesa.publicado(ADAPTADOR_A_A3)["n_max"] == 4
    assert [v.alem_do_limite for v in vagas] == [False, False, False]
    assert not mesa.caidas


def test_a_entrada_de_volta_ao_piso_com_as_mesmas_pontes_devolve_a_previsao() -> None:
    mesa = _MesaDasAmostras({ADAPTADOR_A_A3: _CONTROLES_DO_A})
    _a_base(mesa, ADAPTADOR_A_A3)
    vagas = mesa.vagas[ADAPTADOR_A_A3]
    assert mesa.publicado(ADAPTADOR_A_A3)["n_max"] == 2
    tres = next(li for li in _linhas_da_amostra("c4-wifi24-0212.jsonl") if li["pontes"] == 3)
    mesa.tocar({ADAPTADOR_A_A3: tres})
    assert mesa.publicado(ADAPTADOR_A_A3)["medida"]["teto_corrigido"] is None
    assert mesa.publicado(ADAPTADOR_A_A3)["n_max"] == 4
    assert [v.alem_do_limite for v in vagas] == [False, False, False]
    assert not mesa.caidas


def test_o_servico_que_acabou_de_subir_responde_a_previsao_e_nao_derruba() -> None:
    mesa = _MesaDasAmostras({ADAPTADOR_A_A3: _CONTROLES_DO_A})
    publicado = mesa.governador.publicar()
    assert publicado == {} or publicado[ADAPTADOR_A_A3]["n_max"] == 4
    previsao = radio_da_mesa.n_max_do_adaptador(4)
    assert mesa.governador.tetos() == {ADAPTADOR_A_A3: previsao} and previsao == 4
    assert not mesa.caidas


def test_o_orcamento_publica_o_n_max_do_governador_com_e_sem_medida() -> None:
    mesa = _MesaDasAmostras({ADAPTADOR_A_A3: _CONTROLES_DO_A})
    controles = [{"uniq": c, "transport": "bt", "adaptador": ADAPTADOR_A_A3, "connected": True}
                 for c in _CONTROLES_DO_A]
    sem = radio_da_mesa.orcamento_por_adaptador(controles, n_max_medido=mesa.governador.tetos())
    assert sem[ADAPTADOR_A_A3].n_max == mesa.publicado(ADAPTADOR_A_A3)["n_max"] == 4
    _a_base(mesa, ADAPTADOR_A_A3)
    com = radio_da_mesa.orcamento_por_adaptador(controles, n_max_medido=mesa.governador.tetos())
    assert com[ADAPTADOR_A_A3].n_max == mesa.publicado(ADAPTADOR_A_A3)["n_max"] == 2


ECODES = SimpleNamespace(
    EV_SYN=0, SYN_REPORT=0, SYN_DROPPED=3, EV_ABS=3, EV_MSC=4,
    ABS_X=0, ABS_Y=1, ABS_Z=2, ABS_RX=3, ABS_RY=4, ABS_RZ=5,
)


class RelogioA4:
    def __init__(self) -> None:
        self.agora = 50.0

    def __call__(self) -> float:
        return self.agora


class _NoDeMovimento:
    def absinfo(self, _codigo: int) -> object:
        raise OSError(22, "Invalid argument")


def _leitor(relogio: RelogioA4) -> MotionSensorReader:
    leitor = MotionSensorReader(device_path=Path("/nao/existe"), target_uniq="aabbcc000011")
    leitor._relogio_da_taxa = relogio
    no = _NoDeMovimento()
    leitor._active_dev = no
    leitor._on_device_opened(no)
    return leitor


def _syn(leitor: MotionSensorReader, carimbo: float, *, codigo: int = 0) -> None:
    sec = int(carimbo)
    usec = round((carimbo - sec) * 1e6)
    leitor._handle_event(SimpleNamespace(type=0, code=codigo, sec=sec, usec=usec), ECODES)


def _pacotes(leitor: MotionSensorReader, inicio: float, hz: float, quantos: int) -> float:
    relogio = leitor._relogio_da_taxa
    carimbo = inicio
    for _ in range(quantos):
        _syn(leitor, carimbo)
        carimbo += 1.0 / hz
        relogio.agora += 1.0 / hz
    return carimbo - 1.0 / hz


def test_o_no_que_recebe_250_pacotes_por_segundo_diz_250() -> None:
    relogio = RelogioA4()
    leitor = _leitor(relogio)
    _pacotes(leitor, 1_000.0, 250.0, 500)
    hz = leitor.hz_do_movimento()
    assert hz is not None and 245.0 <= hz <= 255.0


def test_o_pacote_que_o_nosso_buffer_perdeu_nao_derruba_os_hz() -> None:
    relogio = RelogioA4()
    leitor = _leitor(relogio)
    fim = _pacotes(leitor, 1_000.0, 800.0, 400)
    _syn(leitor, fim + 0.0001, codigo=3)
    relogio.agora += 0.350
    _pacotes(leitor, fim + 0.350, 800.0, 400)
    hz = leitor.hz_do_movimento()
    assert hz is not None and hz >= 760.0, f"o buraco do nosso buffer virou rádio lento: {hz}"


def test_o_silencio_do_radio_derruba_os_hz() -> None:
    relogio = RelogioA4()
    leitor = _leitor(relogio)
    fim = _pacotes(leitor, 1_000.0, 800.0, 400)
    relogio.agora += 0.350
    _pacotes(leitor, fim + 0.350, 800.0, 400)
    hz = leitor.hz_do_movimento()
    assert hz is not None and hz < 700.0


def test_no_aberto_e_mudo_por_uma_janela_inteira_e_zero() -> None:
    relogio = RelogioA4()
    leitor = _leitor(relogio)
    _pacotes(leitor, 1_000.0, 250.0, 100)
    relogio.agora += 1.5
    assert leitor.hz_do_movimento() == 0.0


def test_no_fechado_ou_recem_aberto_e_nao_sei() -> None:
    relogio = RelogioA4()
    leitor = _leitor(relogio)
    _pacotes(leitor, 1_000.0, 250.0, 50)
    assert leitor.hz_do_movimento() is None, "menos de uma janela aberto não é taxa"
    relogio.agora += 2.0
    leitor._active_dev = None
    assert leitor.hz_do_movimento() is None
    leitor._active_dev = object()
    leitor._reset_on_disconnect()
    assert leitor.hz_do_movimento() is None


def test_o_carimbo_que_salta_para_tras_nao_vira_intervalo() -> None:
    relogio = RelogioA4()
    leitor = _leitor(relogio)
    fim = _pacotes(leitor, 1_000.0, 250.0, 250)
    _pacotes(leitor, fim - 3_600.0, 250.0, 250)
    hz = leitor.hz_do_movimento()
    assert hz is not None and 240.0 <= hz <= 260.0


class _Leitor:
    def __init__(self, hz: object) -> None:
        self._hz = hz

    def hz_do_movimento(self) -> object:
        return self._hz


def test_o_hub_pergunta_ao_leitor_e_registra_a_demanda() -> None:
    hub = SensorHub(auto_manutencao=False, relogio=lambda: 7.0)
    hub._motion["aabbcc000011"] = _Leitor(412.5)
    assert hub.hz_do_movimento("aabbcc000011") == 412.5
    assert hub._demanda["aabbcc000011"] == 7.0


def test_o_hub_sem_leitor_ou_com_resposta_torta_diz_nao_sei() -> None:
    hub = SensorHub(auto_manutencao=False)
    assert hub.hz_do_movimento("aabbcc000011") is None
    hub._motion["aabbcc000011"] = _Leitor(True)
    assert hub.hz_do_movimento("aabbcc000011") is None
    hub._motion["aabbcc000011"] = _Leitor("400")
    assert hub.hz_do_movimento("aabbcc000011") is None


UNIQ_1 = "aabbcc000001"


UNIQ_2 = "aabbcc000002"


UNIQ_CABO = "aabbcc000003"


ADAPTADOR_A_A4 = "aa:bb:cc:00:00:0a"


class _Hub:
    def __init__(self, hz: dict[str, float]) -> None:
        self.hz = hz
        self.perguntados: list[str] = []

    def hz_do_movimento(self, uniq: str) -> float | None:
        self.perguntados.append(uniq)
        return self.hz.get(uniq)

    def leitura(self, _uniq: str) -> dict:
        return {}

    def entradas(self, _uniq: str) -> None:
        return None


class _Voz:
    def hz_de_voz(self, uniq: str) -> float | None:
        return {UNIQ_1: 98.0}.get(uniq)


SEM_PONTE = "nada tocando neste controle agora"


class _Som:
    def pontes_de_pe(self) -> dict[str, str]:
        return {"AA:BB:CC:00:00:02": "haptica"}

    def por_que_sem_ponte(self, uniq: str) -> str | None:
        return SEM_PONTE


def _handlers(monkeypatch: object) -> tuple[object, object]:
    from hefesto_dualsense4unix.integrations import radio_da_mesa

    daemon = Daemon(controller=FakeController(transport="bt"))
    daemon.controller.describe_controllers = lambda: [  # type: ignore[attr-defined]
        {"uniq": UNIQ_1, "transport": "bt", "connected": True, "is_primary": True},
        {"uniq": UNIQ_2, "transport": "bt", "connected": True},
        {"uniq": UNIQ_CABO, "transport": "usb", "connected": True},
    ]
    daemon._bt_mic_subsystem = _Voz()
    daemon._alto_falante_subsystem = _Som()
    monkeypatch.setattr(  # type: ignore[attr-defined]
        radio_da_mesa, "adaptador_por_uniq",
        lambda uniqs, **_kw: {u: ADAPTADOR_A_A4 for u in uniqs},
    )

    class _Handlers(IpcHandlersMixin):
        def __init__(self, alvo: object) -> None:
            self.daemon = alvo
            self.store = alvo.store  # type: ignore[attr-defined]
            self.controller = alvo.controller  # type: ignore[attr-defined]

    handlers = _Handlers(daemon)
    handlers._sensor_hub = _Hub({UNIQ_1: 402.3, UNIQ_2: 395.0, UNIQ_CABO: 250.0})
    handlers._identidade_de_fabrica_cache = {
        u: {"serial": None, "modelo": None} for u in (UNIQ_1, UNIQ_2, UNIQ_CABO)
    }
    return daemon, handlers


@pytest.mark.asyncio
async def test_o_state_full_publica_as_quatro_chaves_do_ar_por_controle(
    monkeypatch: object,
) -> None:
    _daemon, handlers = _handlers(monkeypatch)
    payload = await handlers._handle_daemon_state_full({})  # type: ignore[attr-defined]
    por_uniq = {c["uniq"]: c for c in payload["controllers"]}
    um, dois, cabo = por_uniq[UNIQ_1], por_uniq[UNIQ_2], por_uniq[UNIQ_CABO]
    assert (um["adaptador"], um["hz_movimento"], um["hz_voz"], um["ponte_do_radio"]) == (
        ADAPTADOR_A_A4, 402.3, 98.0, None)
    assert (dois["hz_movimento"], dois["hz_voz"], dois["ponte_do_radio"]) == (
        395.0, None, "haptica")
    assert (cabo["adaptador"], cabo["hz_movimento"], cabo["hz_voz"], cabo["ponte_do_radio"]) == (
        None, 250.0, None, None), "o cabo não tem adaptador, voz nem ponte de rádio"
    assert ((um["ponte_porque"], dois["ponte_porque"], cabo["ponte_porque"]) == (
        SEM_PONTE, None, None))


@pytest.mark.asyncio
async def test_no_modo_falso_o_state_full_nao_abre_socket_de_bluetooth(
    monkeypatch: object,
) -> None:
    import socket

    _daemon, handlers = _handlers(monkeypatch)

    def recusa(*_a: object, **_k: object) -> None:
        raise AssertionError("a suíte abriu um socket de verdade")

    monkeypatch.setattr(socket, "socket", recusa)  # type: ignore[attr-defined]
    payload = await handlers._handle_daemon_state_full({})  # type: ignore[attr-defined]
    assert "radio_ar" in payload
    assert handlers._medidor_de_ar is None  # type: ignore[attr-defined]


class _Medidor:
    def __init__(self, ar: dict[str, object]) -> None:
        self.ar = ar

    def amostrar(self) -> dict[str, object]:
        return dict(self.ar)


@pytest.mark.asyncio
async def test_o_state_full_publica_o_orcamento_de_ar_por_adaptador(
    monkeypatch: object,
) -> None:

    from hefesto_dualsense4unix.integrations.ar_do_adaptador import ArDoAdaptador

    _daemon, handlers = _handlers(monkeypatch)
    vazio = "aa:bb:cc:00:00:0b"
    handlers._medidor_de_ar = _Medidor({  # type: ignore[attr-defined]
        ADAPTADOR_A_A4: ArDoAdaptador(hci=0, endereco=ADAPTADOR_A_A4, entrada_por_s=701.0,
                                   saida_por_s=95.0, conexoes=()),
        vazio: ArDoAdaptador(hci=1, endereco=vazio, entrada_por_s=0.0, conexoes=()),
    })
    handlers._afh_evitados = {ADAPTADOR_A_A4: (20, 21, 22), vazio: None}  # type: ignore[attr-defined]
    handlers._afh_lido_em = time.monotonic()  # type: ignore[attr-defined]
    payload = await handlers._handle_daemon_state_full({})  # type: ignore[attr-defined]
    ar = payload["radio_ar"]
    a = ar[ADAPTADOR_A_A4]
    assert [c["uniq"] for c in a["controles"]] == [UNIQ_1, UNIQ_2]
    assert a["pontes"] == [{"uniq": UNIQ_2, "modo": "haptica"}]
    assert (a["n_max"], a["rotulo"]) == (4, "Folgada")
    assert (a["entrada_por_s"], a["saida_por_s"]) == (701.0, 95.0)
    assert a["canais_evitados"] == [20, 21, 22]
    assert ar[vazio]["controles"] == [] and ar[vazio]["pontes"] == []
    assert ar[vazio]["canais_evitados"] is None


def test_controle_desconectado_nao_pede_hz_a_ninguem(monkeypatch: object) -> None:
    _daemon, handlers = _handlers(monkeypatch)
    entradas = [{"uniq": UNIQ_1, "transport": "bt", "connected": False}]
    handlers._merge_radio(entradas)  # type: ignore[attr-defined]
    assert (entradas[0]["hz_movimento"], entradas[0]["hz_voz"]) == (None, None)
    assert handlers._sensor_hub.perguntados == []  # type: ignore[attr-defined]


def test_o_adaptador_do_controle_e_relido_depois_do_prazo(monkeypatch: object) -> None:

    _daemon, handlers = _handlers(monkeypatch)
    velho = "aa:bb:cc:00:00:0b"
    alvo = frozenset({UNIQ_1})
    handlers._adaptadores_em_cache = (time.monotonic(), alvo, {UNIQ_1: velho})  # type: ignore[attr-defined]
    assert handlers._adaptadores_do_radio([UNIQ_1]) == {UNIQ_1: velho}  # type: ignore[attr-defined]
    vencido = time.monotonic() - handlers._ADAPTADOR_TTL_S - 0.1  # type: ignore[attr-defined]
    handlers._adaptadores_em_cache = (vencido, alvo, {UNIQ_1: velho})  # type: ignore[attr-defined]
    assert handlers._adaptadores_do_radio([UNIQ_1]) == {UNIQ_1: ADAPTADOR_A_A4}


def test_o_afh_e_perguntado_numa_thread_e_so_de_tempos_em_tempos(
    monkeypatch: object,
) -> None:
    import threading

    from hefesto_dualsense4unix.integrations import ar_do_adaptador as ar_mod

    _daemon, handlers = _handlers(monkeypatch)
    perguntas: list[tuple[int, int]] = []
    nomes_da_thread: list[str] = []

    def ler(hci: int, handle: int) -> ar_mod.MapaAFH:
        perguntas.append((hci, handle))
        nomes_da_thread.append(threading.current_thread().name)
        canais = tuple(n not in (40, 41) for n in range(ar_mod.CANAIS_DO_BT))
        return ar_mod.MapaAFH(handle=handle, modo=1, canais=canais)

    handlers._ler_afh = ler  # type: ignore[attr-defined]
    leitura = ar_mod.ArDoAdaptador(
        hci=2, endereco=ADAPTADOR_A_A4, entrada_por_s=700.0,
        conexoes=(ar_mod.Enlace(12, "aa:bb:cc:00:00:01", ar_mod.TIPO_ACL, True, 1, 7),),
    )
    handlers._talvez_ler_o_afh({ADAPTADOR_A_A4: leitura})  # type: ignore[attr-defined]
    prazo = time.monotonic() + 2.0
    while handlers._afh_em_voo and time.monotonic() < prazo:  # type: ignore[attr-defined]
        time.sleep(0.01)
    assert perguntas == [(2, 12)]
    assert nomes_da_thread == ["radio-afh"], "o AFH não pode esperar no laço do daemon"
    assert handlers._afh_evitados == {ADAPTADOR_A_A4: (40, 41)}  # type: ignore[attr-defined]
    handlers._talvez_ler_o_afh({ADAPTADOR_A_A4: leitura})  # type: ignore[attr-defined]
    assert perguntas == [(2, 12)], "o AFH foi perguntado de novo antes do período"


class _Stats:
    def __init__(self, audio: int, invalidos: int = 0) -> None:
        self.quadros_audio = audio
        self.quadros_invalidos = invalidos


class _PonteDoMic:
    def __init__(self, uniq: str) -> None:
        self.no = SimpleNamespace(uniq=uniq)
        self.audio = 0
        self.invalidos = 0

    def estatistica(self) -> _Stats:
        return _Stats(self.audio, self.invalidos)


def test_a_voz_e_a_taxa_de_quadros_de_audio_da_ponte_do_microfone() -> None:

    ponte = _PonteDoMic("AA:BB:CC:00:00:01")
    sub = BtMicSubsystem(gerenciador=SimpleNamespace(pontes={"/dev/hidraw9": ponte}))
    sub._gerenciador = sub._gerenciador_injetado
    relogio = RelogioA4()
    sub._relogio_da_voz = relogio
    assert sub.hz_de_voz(UNIQ_1) is None, "a primeira amostra não é taxa"
    relogio.agora += 1.0
    ponte.audio, ponte.invalidos = 100, 6
    assert sub.hz_de_voz(UNIQ_1) == 106.0, "o quadro inválido também ocupou o ar"
    relogio.agora += 0.4
    ponte.audio = 500
    assert sub.hz_de_voz(UNIQ_1) == 106.0, "entre janelas repete a última"
    relogio.agora += 0.6
    ponte.audio, ponte.invalidos = 100, 6
    assert sub.hz_de_voz(UNIQ_1) == 0.0, "ponte de pé e ninguém ouvindo é zero"


def test_a_ponte_do_microfone_que_recomecou_e_nao_sei_e_nunca_taxa_negativa() -> None:

    ponte = _PonteDoMic("AA:BB:CC:00:00:01")
    sub = BtMicSubsystem(gerenciador=SimpleNamespace(pontes={"/dev/hidraw9": ponte}))
    sub._gerenciador = sub._gerenciador_injetado
    relogio = RelogioA4()
    sub._relogio_da_voz = relogio
    sub.hz_de_voz(UNIQ_1)
    relogio.agora += 1.0
    ponte.audio = 100
    assert sub.hz_de_voz(UNIQ_1) == 100.0
    relogio.agora += 1.0
    ponte.audio = 5
    assert sub.hz_de_voz(UNIQ_1) is None


def test_sem_ponte_do_microfone_a_voz_e_nao_sei() -> None:

    sub = BtMicSubsystem(gerenciador=SimpleNamespace(pontes={}))
    sub._gerenciador = sub._gerenciador_injetado
    assert sub.hz_de_voz(UNIQ_1) is None
    assert BtMicSubsystem().hz_de_voz(UNIQ_1) is None, "sem gerenciador: não sei"


@pytest.fixture()
def diario_a5(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return preparar_o_diario(tmp_path, monkeypatch)


@pytest.fixture()
def mundo() -> rm.RadioDeMentira:
    radio = rm.RadioDeMentira()
    radio.pareado(SALA, VERMELHO)
    radio.pareado(SALA, AZUL)
    return radio


@pytest.fixture()
def dono(mundo: rm.RadioDeMentira) -> Iterator[bd.DonoVivo]:
    vivo = bd.DonoVivo(mundo)
    assert vivo.ligar()
    yield vivo
    vivo.fechar()


@pytest.fixture()
def relogio_a5() -> rm.Relogio:
    return rm.Relogio()


def _central(
    dono: bd.LeitorDoBluez, mundo: rm.RadioDeMentira, relogio_a5: rm.Relogio, **extra: Any
) -> cr.CentralDoRadio:
    return cr.CentralDoRadio(
        dono=dono,
        onde_esta=mundo.onde_esta,
        movimento=mundo.hz,
        esquecer_na_ponte=mundo.esquecer_na_ponte,
        relogio=relogio_a5,
        dormir=relogio_a5.dormir,
        sysfs={"listar": lambda _p: [], "raiz": "/nao/existe"},
        **extra,
    )


def _aplicar_que_falha(
    mundo: rm.RadioDeMentira, relogio_a5: rm.Relogio, central: cr.CentralDoRadio
) -> cr.Movimento:
    mundo.pair_mente = True
    relogio_a5.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))
    return central.mover(VERMELHO, QUARTO)


def _da_central(diario_a5: Path) -> list[str]:
    alvo = {cr.MOVEU_O_APARELHO, cr.O_APARELHO_NAO_CHEGOU}
    return [e["o_que"] for e in diario_do_radio.ler(caminhos=[diario_a5]) if e["o_que"] in alvo]


def test_o_diario_diz_qual_controle_foi_esquecido(
    diario_a5: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo
) -> None:
    assert dono.remover_aparelho(rm.no_de(SALA, VERMELHO), quem="tela").feita
    assert dono.chamar(rm.no_de(SALA, AZUL), bd.APARELHO, "Disconnect", quem="tela").feita
    escritas = [(e["chamada"], e.get("controle"), e.get("hci"))
                for e in diario_do_radio.ler(caminhos=[diario_a5])
                if e["o_que"] == bd.ESCREVEU_NO_BLUEZ]
    hci = bd.hci_do_aparelho(rm.no_de(SALA, VERMELHO))
    assert hci
    assert escritas == [("RemoveDevice", VERMELHO, hci), ("Disconnect", AZUL, hci)]


def test_o_aplicar_que_falha_fica_esperando_e_nao_diz_chegou(
    diario_a5: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio_a5: rm.Relogio
) -> None:
    central = _central(dono, mundo, relogio_a5)

    feito = _aplicar_que_falha(mundo, relogio_a5, central)

    assert mundo.objeto(QUARTO, VERMELHO)["Paired"] is True, "o BlueZ disse que deu"
    assert (feito.estado, feito.motivo) == (cr.ESPERANDO, cr.MOTIVO_SEM_CONFIRMACAO)
    assert feito.passo == cr.PASSO_CONFERINDO
    assert feito.estado != cr.CHEGOU
    assert feito.origens_esquecidas is True
    assert mundo.lapides == [(SALA, VERMELHO)], "UMA lápide: a da origem, antes do gesto"
    assert _da_central(diario_a5) == []


def test_a_conferencia_espera_os_dez_segundos_e_nao_mais(
    diario_a5: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio_a5: rm.Relogio
) -> None:
    assert cr.CONFERIR_S == 10.0
    central = _central(dono, mundo, relogio_a5)
    mundo.pair_mente = True
    relogio_a5.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))
    antes = relogio_a5.agora

    central.mover(VERMELHO, QUARTO)

    conferencia = relogio_a5.agora - antes - 2.0
    assert cr.CONFERIR_S <= conferencia <= cr.CONFERIR_S + cr.PASSO_S


def test_o_hid_phys_que_confirma_depois_vira_chegou_e_so_entao_a_origem_sai(
    diario_a5: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio_a5: rm.Relogio
) -> None:
    central = _central(dono, mundo, relogio_a5)
    _aplicar_que_falha(mundo, relogio_a5, central)
    central.vigiar()
    assert central.movimento_de(VERMELHO).estado == cr.ESPERANDO
    assert mundo.lapides == [(SALA, VERMELHO)]

    mundo.fisicos[VERMELHO].host = QUARTO
    mundo.apertar_ps(VERMELHO)
    central.vigiar()

    feito = central.movimento_de(VERMELHO)
    assert (feito.estado, feito.passo) == (cr.CHEGOU, cr.PASSO_FIM)
    assert mundo.lapides == [(SALA, VERMELHO)]
    assert mundo.objeto(SALA, VERMELHO) is None
    assert mundo.objeto(SALA, AZUL) is not None
    assert _da_central(diario_a5) == [cr.MOVEU_O_APARELHO]


def test_o_controle_nao_tem_como_voltar_para_a_origem(
    diario_a5: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio_a5: rm.Relogio
) -> None:
    central = _central(dono, mundo, relogio_a5)
    _aplicar_que_falha(mundo, relogio_a5, central)

    mundo.apertar_ps(VERMELHO)
    assert mundo.voltar_sozinho(VERMELHO) == ""
    central.vigiar()

    feito = central.movimento_de(VERMELHO)
    assert feito.estado == cr.ESPERANDO
    assert mundo.onde_esta(rm.uniq(VERMELHO)) != SALA
    assert _da_central(diario_a5) == []


def test_o_esperando_que_passa_do_prazo_nao_chegou(
    diario_a5: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio_a5: rm.Relogio
) -> None:
    central = _central(dono, mundo, relogio_a5)
    feito = _aplicar_que_falha(mundo, relogio_a5, central)

    relogio_a5.agora = feito.prazo_desde + cr.PRAZO_DO_PENDENTE_S - 1
    central.vigiar()
    assert central.movimento_de(VERMELHO).estado == cr.ESPERANDO

    relogio_a5.agora += 2
    central.vigiar()
    feito = central.movimento_de(VERMELHO)
    assert (feito.estado, feito.motivo) == (cr.NAO_CHEGOU, cr.MOTIVO_PRAZO)
    assert mundo.lapides == [(SALA, VERMELHO), (QUARTO, VERMELHO)]
    assert mundo.objeto(QUARTO, VERMELHO) is None


def test_hid_phys_sem_movimento_nao_e_chegada(
    diario_a5: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio_a5: rm.Relogio
) -> None:
    mundo.fisicos[VERMELHO].hz = 0.0
    central = _central(dono, mundo, relogio_a5)
    relogio_a5.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))

    feito = central.mover(VERMELHO, QUARTO)

    assert mundo.onde_esta(rm.uniq(VERMELHO)) == QUARTO
    assert feito.estado == cr.ESPERANDO
    assert mundo.lapides == [(SALA, VERMELHO)]


def test_o_fone_confere_pelo_connected_do_destino(
    diario_a5: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio_a5: rm.Relogio
) -> None:
    mundo.pareado(SALA, FONE, classe=rm.CLASSE_DE_FONE)
    dono._fotografar()
    central = _central(dono, mundo, relogio_a5)
    relogio_a5.agendar(2.0, lambda: mundo.segurar_ps_create(FONE))

    feito = central.mover(FONE, QUARTO)

    assert feito.e_controle is False
    assert feito.estado == cr.CHEGOU
    assert mundo.objeto(QUARTO, FONE)["Connected"] is True
    assert mundo.lapides == [(SALA, FONE)]


def test_o_fone_pareado_que_nao_conecta_no_destino_fica_esperando(
    diario_a5: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio_a5: rm.Relogio
) -> None:
    mundo.pareado(SALA, FONE, classe=rm.CLASSE_DE_FONE)
    dono._fotografar()
    mundo.pair_mente = True
    central = _central(dono, mundo, relogio_a5)
    relogio_a5.agendar(2.0, lambda: mundo.segurar_ps_create(FONE))

    feito = central.mover(FONE, QUARTO)

    assert mundo.objeto(QUARTO, FONE)["Paired"] is True, "o BlueZ disse que deu"
    assert mundo.objeto(QUARTO, FONE)["Connected"] is False
    assert (feito.estado, feito.motivo) == (cr.ESPERANDO, cr.MOTIVO_SEM_CONFIRMACAO)
    assert mundo.lapides == [(SALA, FONE)]


def test_sem_bluez_e_nao_sei_e_nada_se_escreve(
    diario_a5: Path, mundo: rm.RadioDeMentira, relogio_a5: rm.Relogio
) -> None:
    mundo.bluez_de_pe = False
    vivo = bd.DonoVivo(mundo)
    assert vivo.ligar()
    central = _central(vivo, mundo, relogio_a5)

    feito = central.mover(VERMELHO, QUARTO)

    assert (feito.estado, feito.motivo) == (cr.NAO_CHEGOU, cr.MOTIVO_SEM_BLUEZ)
    assert mundo.chamadas == [] and mundo.escritas == []
    vivo.fechar()


def test_a_webcam_nao_se_move(
    diario_a5: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio_a5: rm.Relogio
) -> None:
    central = _central(dono, mundo, relogio_a5)

    nao_conhecido = central.mover("aa:bb:cc:00:00:9e", QUARTO)
    sem_forma = central.mover("/dev/video0", QUARTO)

    assert nao_conhecido.motivo == cr.MOTIVO_FORA_DO_RADIO
    assert sem_forma.motivo == cr.MOTIVO_FORA_DO_RADIO
    assert mundo.chamadas == [] and mundo.escritas == []


def test_destino_que_nao_esta_na_mesa_nao_abre_janela(
    diario_a5: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio_a5: rm.Relogio
) -> None:
    central = _central(dono, mundo, relogio_a5)

    feito = central.mover(VERMELHO, "aa:bb:cc:00:00:d4")

    assert (feito.estado, feito.motivo) == (cr.NAO_CHEGOU, cr.MOTIVO_SEM_DESTINO)
    assert mundo.metodos("StartDiscovery") == []


def test_o_movimento_em_nao_sei_nao_apaga_a_conexao_viva_do_destino(
    diario_a5: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio_a5: rm.Relogio
) -> None:
    nao_sei = {"agora": False}

    def movimento(u: str) -> float | None:
        return None if nao_sei["agora"] else mundo.hz(u)

    central = cr.CentralDoRadio(
        dono=dono,
        onde_esta=mundo.onde_esta,
        movimento=movimento,
        esquecer_na_ponte=mundo.esquecer_na_ponte,
        relogio=relogio_a5,
        dormir=relogio_a5.dormir,
        sysfs={"listar": lambda _p: [], "raiz": "/nao/existe"},
    )
    relogio_a5.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))
    assert central.mover(VERMELHO, QUARTO).estado == cr.CHEGOU
    chamadas, escritas = len(mundo.chamadas), len(mundo.escritas)

    nao_sei["agora"] = True
    de_novo = central.mover(VERMELHO, QUARTO)

    assert mundo.objeto(QUARTO, VERMELHO) is not None, "a conexão viva do quarto saiu"
    assert mundo.objeto(QUARTO, VERMELHO)["Paired"] is True
    assert mundo.onde_esta(rm.uniq(VERMELHO)) == QUARTO
    assert mundo.lapides == [(SALA, VERMELHO)], "uma lápide a mais: o quarto foi esquecido"
    assert mundo.chamadas[chamadas:] == [] and mundo.escritas[escritas:] == []
    assert (de_novo.estado, de_novo.motivo) == (cr.ESPERANDO, cr.MOTIVO_SEM_CONFIRMACAO)
    nao_sei["agora"] = False
    central.vigiar()
    feito = central.movimento_de(VERMELHO)
    assert (feito.estado, feito.motivo) == (cr.CHEGOU, cr.MOTIVO_JA_ESTAVA)
    assert _da_central(diario_a5) == [cr.MOVEU_O_APARELHO], "nada se moveu na segunda vez"


def _onde_esta_que_quebra(mundo: rm.RadioDeMentira, quebrado: dict[str, bool]) -> Any:
    def onde_esta(u: str) -> str:
        if quebrado["sim"]:
            raise RuntimeError("o sysfs sumiu sob a mão")
        return mundo.onde_esta(u)

    return onde_esta


def test_um_erro_no_meio_do_mover_nao_emperra_a_central(
    diario_a5: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio_a5: rm.Relogio
) -> None:
    quebrado = {"sim": True}
    central = _central(dono, mundo, relogio_a5)
    central._onde_esta = _onde_esta_que_quebra(mundo, quebrado)

    feito = central.mover(VERMELHO, QUARTO)

    assert (feito.estado, feito.motivo) == (cr.NAO_CHEGOU, cr.MOTIVO_FALHOU)
    assert central.em_curso is False, "a central ficou emperrada num «esperando» morto"
    assert mundo.lapides == [] and mundo.objeto(SALA, VERMELHO) is not None
    quebrado["sim"] = False
    relogio_a5.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))
    assert central.mover(VERMELHO, QUARTO).estado == cr.CHEGOU


def test_um_erro_na_vigia_nao_segura_o_esperando_alem_do_prazo(
    diario_a5: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio_a5: rm.Relogio
) -> None:
    quebrado = {"sim": False}
    central = _central(dono, mundo, relogio_a5)
    central._onde_esta = _onde_esta_que_quebra(mundo, quebrado)
    feito = _aplicar_que_falha(mundo, relogio_a5, central)
    assert feito.estado == cr.ESPERANDO

    quebrado["sim"] = True
    relogio_a5.agora = feito.prazo_desde + cr.PRAZO_DO_PENDENTE_S + 1
    central.vigiar()

    feito = central.movimento_de(VERMELHO)
    assert (feito.estado, feito.motivo) == (cr.NAO_CHEGOU, cr.MOTIVO_PRAZO)
    assert mundo.lapides == [(SALA, VERMELHO)]


def test_sem_o_agente_proprio_o_piso_atende_o_pair(
    diario_a5: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio_a5: rm.Relogio
) -> None:
    mundo.exportar_da = False
    central = _central(dono, mundo, relogio_a5)
    relogio_a5.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))

    feito = central.mover(VERMELHO, QUARTO)

    assert feito.estado == cr.CHEGOU
    assert mundo.o_padrao_atendeu == [rm.no_de(QUARTO, VERMELHO)]
    assert mundo.o_nosso_atendeu == []
    assert mundo.objeto(QUARTO, VERMELHO)["Trusted"] is True


def test_o_publicado_so_tem_os_tres_estados_e_nenhum_texto_de_tela(
    diario_a5: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio_a5: rm.Relogio
) -> None:
    central = _central(dono, mundo, relogio_a5)
    central.mover("aa:bb:cc:00:00:9e", QUARTO)
    _aplicar_que_falha(mundo, relogio_a5, central)

    publicado = central.publicar()

    assert publicado["em_curso"] is True
    assert publicado["proposta"] is None
    estados = {m["estado"] for m in publicado["movimentos"]}
    assert estados <= set(cr.ESTADOS)
    assert estados == {cr.ESPERANDO, cr.NAO_CHEGOU}
    for movimento in publicado["movimentos"]:
        assert set(movimento) == {
            "aparelho", "destino", "estado", "passo", "motivo", "origens", "e_controle",
            "classe", "modalias", "icone", "nome", "quando", "prazo_desde", "aparencia",
        }


class _LeitorLento(bd.LeitorDoBluez):
    def __init__(self) -> None:
        self.solta = threading.Event()
        self.fotos = 0

    def pode_perguntar(self) -> bool:
        return True

    def adaptadores(self) -> tuple[bd.AdaptadorDoBluez, ...] | None:
        self.fotos += 1
        self.solta.wait(5)
        return (bd.AdaptadorDoBluez("/org/bluez/hci8", "hci8", QUARTO),)


def test_o_publicar_nao_abre_o_dono_antes_de_ligar(
    diario_a5: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pedidos: list[str] = []

    def nao_abra() -> bd.LeitorDoBluez:
        pedidos.append(threading.current_thread().name)
        return _LeitorLento()

    monkeypatch.setattr(bd, "dono", nao_abra)
    central = cr.CentralDoRadio()

    assert central.publicar([]) == {"movimentos": [], "em_curso": False, "proposta": None,
                                    "busca": None, "pedindo": []}
    assert not esperar(lambda: bool(pedidos), teto=0.3), "o state_full abriu o dono do BlueZ"


def test_pelo_caminho_de_reserva_o_tique_nao_espera_a_foto(diario_a5: Path) -> None:
    lento = _LeitorLento()
    central = cr.CentralDoRadio(dono=lento, sysfs={"listar": lambda _p: [], "raiz": "/x"})
    antes = time.monotonic()

    central.publicar([])

    assert time.monotonic() - antes < 1.0, "o tique esperou a foto do rádio"
    lento.solta.set()
    assert esperar(lambda: central._adaptadores_em_cache is not None)
    assert lento.fotos == 1


def test_depois_de_ligar_o_tique_nao_reabre_o_dono(
    diario_a5: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fios: list[str] = []
    lento = _LeitorLento()
    lento.solta.set()

    def dono_que_abre() -> bd.LeitorDoBluez:
        fios.append(threading.current_thread().name)
        return lento

    monkeypatch.setattr(bd, "dono", dono_que_abre)
    central = cr.CentralDoRadio(sysfs={"listar": lambda _p: [], "raiz": "/x"})
    central._ligada = True

    central.publicar([])

    assert threading.current_thread().name not in fios, "o tique abriu o dono"
    assert esperar(lambda: central._adaptadores_em_cache is not None)
    assert fios, "a foto não se refez no fio"


def test_sob_a_suite_o_esquecer_nao_chama_a_ponte_de_verdade(
    diario_a5: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pedidos: list[Any] = []

    def correr(pedido: Any) -> tuple[int, str]:
        pedidos.append(pedido)
        return 0, ""

    monkeypatch.setattr(cr, "_correr_a_ponte", correr)

    fez, motivo = cr.esquecer_pela_ponte(SALA, VERMELHO)

    assert fez is False and "suíte" in motivo
    assert pedidos == []


def test_sob_a_suite_a_janela_pela_ponte_nao_chama_sudo(
    diario_a5: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.integrations import gesto_de_pareamento as gp

    pedidos: list[Any] = []

    def abrir(pedido: Any) -> Any:
        pedidos.append(pedido)
        raise OSError("dublê: nada roda")

    monkeypatch.setattr(gp, "_abrir_de_verdade", abrir)
    leitor = bd.pelo_executor(lambda _argumentos: None)
    assert leitor.atende_o_proprio_pareamento is False
    assert cr.CentralDoRadio()._abrir_janela is cr._janela_de_busca

    janela = cr._janela_de_busca(QUARTO, 30, leitor)

    assert janela.abrir_a_janela(), "a janela da ponte abriu sob a suíte"
    assert pedidos == []


class _JanelaQueNaoAbre:
    aberta = False

    def abrir_a_janela(self) -> str:
        return "o BlueZ não abriu a busca: org.bluez.Error.InProgress"

    def candidatos(self) -> tuple[Any, ...]:
        return ()

    def parear(self, endereco: str) -> Any:
        raise AssertionError("não se pareia sem janela")

    def fechar(self) -> None:
        return None


def test_o_mover_que_nao_abre_a_janela_no_destino_nao_toca_na_origem(
    diario_a5: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio_a5: rm.Relogio
) -> None:
    central = _central(dono, mundo, relogio_a5,
                       abrir_janela=lambda _d, _s, _dono: _JanelaQueNaoAbre())

    feito = central.mover(VERMELHO, QUARTO)

    assert (feito.estado, feito.motivo) == (cr.NAO_CHEGOU, cr.MOTIVO_SEM_JANELA)
    assert feito.origens_esquecidas is False
    assert mundo.lapides == []
    assert mundo.onde_esta(rm.uniq(VERMELHO)) == SALA
    assert mundo.objeto(SALA, VERMELHO)["Connected"] is True
    tocados = [m for _c, _i, m, _a in mundo.chamadas if m in ("Disconnect", "RemoveDevice")]
    assert tocados == []


def test_o_mover_abre_a_janela_antes_de_desligar_e_esquecer_a_origem(
    diario_a5: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio_a5: rm.Relogio
) -> None:
    central = _central(dono, mundo, relogio_a5)
    relogio_a5.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))

    central.mover(VERMELHO, QUARTO)

    ordem = [(t, onde) for t, onde, _q in mundo.linha_do_tempo
             if t in ("StartDiscovery", "RemoveDevice")]
    assert ordem[:2] == [("StartDiscovery", QUARTO), ("RemoveDevice", SALA)]


@pytest.mark.parametrize("conectar", [False, True], ids=["mover", "conectar"])
def test_a_busca_no_adaptador_que_carrega_controle_nao_derruba_quem_esta_nele(
    diario_a5: Path, mundo: rm.RadioDeMentira, relogio_a5: rm.Relogio, conectar: bool,
) -> None:
    mundo.pareado(QUARTO, rm.VERDE)
    mundo.firmware_fragil.add(QUARTO)
    dono = bd.DonoVivo(mundo)
    assert dono.ligar()
    central = _central(dono, mundo, relogio_a5)
    relogio_a5.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))

    try:
        if conectar:
            central.conectar(QUARTO)
        else:
            central.mover(VERMELHO, QUARTO)
    finally:
        dono.fechar()

    assert mundo.quedas == []
    assert mundo.filtros[QUARTO] == bd.TRANSPORTE_CLASSICO
    assert mundo.onde_esta(rm.uniq(rm.VERDE)) == QUARTO


def test_a_busca_no_adaptador_vazio_procura_em_todo_transporte(
    diario_a5: Path, mundo: rm.RadioDeMentira, dono: bd.DonoVivo, relogio_a5: rm.Relogio
) -> None:
    central = _central(dono, mundo, relogio_a5)

    central.conectar(QUARTO)

    assert mundo.filtros[QUARTO] == bd.TRANSPORTE_QUALQUER


def test_o_filtro_da_busca_vira_a_variante_que_o_bluez_le() -> None:
    glib = pytest.importorskip("gi.repository.GLib")
    argumentos = ({"Transport": bd.Variante("s", bd.TRANSPORTE_CLASSICO)},)

    variante = glib.Variant("(a{sv})", bd._em_variantes(glib, argumentos))

    assert variante.unpack() == ({"Transport": "bredr"},)


INTERFACE_USB = "wlxaabbcc000102"


INTERFACE_PCI = "wlp3s0"


def _canais_pelo_padrao(centro_mhz: int, largura_mhz: int) -> tuple[int, int]:
    dentro = [
        k for k in range(79)
        if centro_mhz - largura_mhz / 2 <= 2402 + k <= centro_mhz + largura_mhz / 2
    ]
    return dentro[0], dentro[-1] + 1


class NetworkManagerDeMentira:
    def __init__(self, dispositivos: dict[str, dict[str, Any]] | None = None, *,
                 responde: bool = True) -> None:
        self.dispositivos = dispositivos or {}
        self.responde = responde
        self.metodos: list[str] = []
        self.propriedades: list[str] = []

    def chamar(self, destino: str, caminho: str, interface: str, metodo: str,
               assinatura: str, argumentos: Any, *, espera: float) -> bd.Escrita:
        self.metodos.append(metodo)
        if not self.responde:
            return bd.Escrita(False, "org.freedesktop.DBus.Error.ServiceUnknown", "sem dono")
        assert destino == fw.SERVICO
        if metodo == "GetDevices":
            return bd.Escrita(True, resposta=(list(self.dispositivos),))
        assert metodo == "Get" and interface == fw.PROPRIEDADES, metodo
        dona, nome = argumentos
        self.propriedades.append(nome)
        valor = self.dispositivos.get(caminho, {}).get(dona, {}).get(nome)
        if valor is None:
            return bd.Escrita(False, "org.freedesktop.DBus.Error.UnknownProperty", nome)
        return bd.Escrita(True, resposta=(valor,))


def _rede(interface: str, mhz: int, largura: int | None) -> dict[str, dict[str, Any]]:
    ponto = {fw.INTERFACE_DO_PONTO: {"Frequency": mhz}}
    if largura is not None:
        ponto[fw.INTERFACE_DO_PONTO]["Bandwidth"] = largura
    return {
        "dispositivo": {
            fw.INTERFACE_DO_DISPOSITIVO: {"DeviceType": fw.TIPO_WIFI, "Interface": interface},
            fw.INTERFACE_SEM_FIO: {"ActiveAccessPoint": "/ponto"},
        },
        "ponto": ponto,
    }


def _um_wifi(interface: str, mhz: int, largura: int | None) -> NetworkManagerDeMentira:
    r = _rede(interface, mhz, largura)
    return NetworkManagerDeMentira({"/dev/0": r["dispositivo"], "/ponto": r["ponto"]})


def _sys_de_mentira(raiz: Path) -> tuple[str, str]:
    no = raiz / "usb4" / "4-1" / "4-1.2"
    (no / "4-1.2:1.0").mkdir(parents=True)
    pci = raiz / "pci0000:00" / "0000:03:00.0"
    pci.mkdir(parents=True)
    rede = raiz / "net"
    (rede / INTERFACE_USB).mkdir(parents=True)
    (rede / INTERFACE_PCI).mkdir()
    (rede / INTERFACE_USB / "device").symlink_to(no / "4-1.2:1.0")
    (rede / INTERFACE_PCI / "device").symlink_to(pci)
    return str(rede), str(no.resolve())


@pytest.mark.parametrize(("mhz", "largura", "esperado_largura"), [
    (2437, 20, True),
    (2412, None, False),
    (2462, 40, True),
])
def test_a_faixa_em_2_4_ghz_cai_nos_canais_do_bluetooth_pelo_padrao(
    mhz: int, largura: int | None, esperado_largura: bool
) -> None:
    faixa = fw.faixa_no_bluetooth(fw.RedeSemFio("", mhz, largura))
    ini, fim = _canais_pelo_padrao(mhz, largura or 20)
    assert (faixa.como, faixa.ini, faixa.fim) == (fw.PROVAVEL, ini, fim)
    assert faixa.largura_informada is esperado_largura


def test_o_canal_6_do_wifi_cobre_os_canais_25_a_45() -> None:
    faixa = fw.faixa_no_bluetooth(fw.RedeSemFio("", 2437, 20))
    assert (faixa.ini, faixa.fim) == (25, 46)


def test_a_rede_de_5_ghz_esta_fora_desta_faixa() -> None:
    assert fw.faixa_no_bluetooth(fw.RedeSemFio("", 5805, 80)).como == fw.FORA


def test_sem_networkmanager_ou_sem_rede_ativa_e_none_e_nunca_lista_vazia(tmp_path: Path) -> None:
    raiz_net, _ = _sys_de_mentira(tmp_path)
    assert fw.ler_as_redes(NetworkManagerDeMentira(responde=False), raiz_net=raiz_net) is None
    assert fw.ler_as_redes(NetworkManagerDeMentira({}), raiz_net=raiz_net) is None
    r = _rede(INTERFACE_USB, 2437, 20)
    r["dispositivo"][fw.INTERFACE_SEM_FIO]["ActiveAccessPoint"] = fw.SEM_PONTO_ATIVO
    parado = NetworkManagerDeMentira({"/dev/0": r["dispositivo"]})
    assert fw.ler_as_redes(parado, raiz_net=raiz_net) is None


def test_a_rede_do_usb_casa_com_o_no_e_a_de_dentro_da_maquina_fica_sem_no(tmp_path: Path) -> None:
    raiz_net, no_usb = _sys_de_mentira(tmp_path)
    usb, pci = _rede(INTERFACE_USB, 5805, 80), _rede(INTERFACE_PCI, 2437, None)
    barramento = NetworkManagerDeMentira({
        "/dev/0": usb["dispositivo"], "/ponto": usb["ponto"],
        "/dev/1": pci["dispositivo"],
    })
    pci["dispositivo"][fw.INTERFACE_SEM_FIO]["ActiveAccessPoint"] = "/ponto2"
    barramento.dispositivos["/ponto2"] = pci["ponto"]
    redes = fw.ler_as_redes(barramento, raiz_net=raiz_net)
    assert redes is not None
    assert [(r.no, r.frequencia_mhz, r.largura_mhz) for r in redes] == [
        (no_usb, 5805, 80), ("", 2437, None)]


def test_o_nome_da_interface_nao_sai_do_modulo(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    raiz_net, _ = _sys_de_mentira(tmp_path)
    with caplog.at_level(logging.DEBUG):
        redes = fw.ler_as_redes(_um_wifi(INTERFACE_USB, 2437, 20), raiz_net=raiz_net)
    assert redes
    dito = repr(redes) + repr(fw.faixa_no_bluetooth(redes[0])) + caplog.text
    assert "aabbcc" not in dito.lower() and "wlx" not in dito


def test_nunca_varre_e_nunca_le_o_ssid_nem_o_endereco(tmp_path: Path) -> None:
    raiz_net, _ = _sys_de_mentira(tmp_path)
    barramento = _um_wifi(INTERFACE_USB, 2437, 20)
    assert fw.ler_as_redes(barramento, raiz_net=raiz_net)
    assert "RequestScan" not in barramento.metodos
    assert set(barramento.metodos) == {"GetDevices", "Get"}
    assert not {"Ssid", "HwAddress", "PermHwAddress"} & set(barramento.propriedades)


def test_sob_a_suite_o_barramento_de_verdade_nao_abre() -> None:
    assert fw.ler_as_redes() is None


RAIZ = Path(__file__).resolve().parents[2]


ROTEIRO = RAIZ / "scripts" / "enxugar_a_obra.sh"


def test_a_obra_sai_inteira(tmp_path):
    obra = tmp_path / "bluez-obra"
    (obra / "bluez-5.80" / "src").mkdir(parents=True)
    (obra / "bluez-5.80" / "src" / "main.c").write_text("x", encoding="utf-8")
    (obra / "libbluetooth-dev_5.80_amd64.deb").write_text("pacote", encoding="utf-8")
    entrega = tmp_path / "bluez-backport"
    entrega.mkdir()
    (entrega / "libbluetooth-dev_5.80_amd64.deb").write_text("pacote", encoding="utf-8")
    subprocess.run(["bash", str(ROTEIRO), str(obra)], check=True)
    assert not obra.exists()
    assert (entrega / "libbluetooth-dev_5.80_amd64.deb").read_text(encoding="utf-8") == "pacote"


def test_o_aviso_do_pipewire_aponta_a_entrega(tmp_path):
    cache = tmp_path / "cache"
    (cache / "bluez-backport").mkdir(parents=True)
    receita = RAIZ / "scripts" / "construir_pipewire_backport.sh"
    texto = receita.read_text(encoding="utf-8")
    inicio = texto.index("avisar_do_libbluetooth_dev() {")
    funcao = texto[inicio:texto.index("\n}\n", inicio) + 3]
    falsos = tmp_path / "bin"
    falsos.mkdir()
    (falsos / "dpkg").write_text("#!/bin/sh\necho amd64\n", encoding="utf-8")
    (falsos / "dpkg-query").write_text("#!/bin/sh\nprintf '5.88-0ubuntu0.1~hefesto24.04.7'\n",
                                       encoding="utf-8")
    for falso in falsos.iterdir():
        falso.chmod(0o755)
    (cache / "bluez-backport" / "libbluetooth-dev_5.88-0ubuntu0.1~hefesto24.04.7_amd64.deb").write_text(
        "pacote", encoding="utf-8")
    feito = subprocess.run(
        ["bash", "-c", funcao + "\navisar_do_libbluetooth_dev 'falta libbluetooth-dev'"],
        check=True, capture_output=True, text=True, timeout=30,
        env={"PATH": f"{falsos}:/usr/bin:/bin", "HEFESTO_BLUEZ_CACHE": str(cache), "HOME": str(tmp_path)})
    assert f"sudo apt install {cache}/bluez-backport/libbluetooth-dev_" in feito.stderr


def test_recusa_pasta_com_outro_nome(tmp_path):
    outra = tmp_path / "documentos"
    outra.mkdir()
    (outra / "a.txt").write_text("x", encoding="utf-8")
    feito = subprocess.run(["bash", str(ROTEIRO), str(outra)], check=False)
    assert feito.returncode == 2
    assert (outra / "a.txt").exists()


def test_a_compilacao_chama_o_enxugo():
    assert "enxugar_a_obra.sh" in (RAIZ / "scripts" / "construir_bluez_backport.sh").read_text(
        encoding="utf-8")


def test_as_receitas_do_atualizador_levam_o_enxugo():
    camada = (RAIZ / "scripts" / "lib" / "camada_de_maquina.sh").read_text(encoding="utf-8")
    inicio = camada.index("_instalar_as_receitas_do_atualizador() {")
    copia = camada[inicio:camada.index("\n}\n", inicio)]
    assert "enxugar_a_obra.sh" in copia


def test_a_receita_copiada_pelo_atualizador_leva_o_enxugo(tmp_path):
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "receita_nova_da_obra", RAIZ / "scripts" / "hefesto_receita_nova.py")
    rn = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = rn
    spec.loader.exec_module(rn)
    receitas = tmp_path / "receitas"
    (receitas / "scripts").mkdir(parents=True)
    for nome in ("construir_bluez_backport.sh", "enxugar_a_obra.sh"):
        (receitas / "scripts" / nome).write_bytes((RAIZ / "scripts" / nome).read_bytes())
    (receitas / "assets" / "bluez-backport").mkdir(parents=True)
    receita = rn._copiar_a_receita(receitas, tmp_path / "obra", "bluez")
    assert (receita / "scripts" / "enxugar_a_obra.sh").is_file()


def test_o_enxugo_que_falta_nao_derruba_a_compilacao(tmp_path):
    receita = (RAIZ / "scripts" / "construir_bluez_backport.sh").read_text(encoding="utf-8")
    chamadas = [linha.strip() for linha in receita.splitlines() if "enxugar_a_obra.sh" in linha]
    assert len(chamadas) == 2
    obra = tmp_path / "bluez-obra"
    (obra / "bluez-5.80").mkdir(parents=True)
    for chamada in chamadas:
        roteiro = tmp_path / "sem-enxugo" / "construir.sh"
        roteiro.parent.mkdir(exist_ok=True)
        roteiro.write_text(
            'set -euo pipefail\ndiga() { printf "%s\\n" "$*"; }\n'
            f'OBRA="{obra}"\n{chamada}\necho fim\n', encoding="utf-8")
        feito = subprocess.run(["bash", str(roteiro)], capture_output=True, text=True,
                               check=False)
        assert feito.returncode == 0
        assert "aviso:" in feito.stdout and "fim" in feito.stdout


def _onda(amplitude: int, ciclos: int, n: int = 480) -> bytes:
    return array(
        "h", (round(amplitude * math.sin(2 * math.pi * ciclos * i / n)) for i in range(n))
    ).tobytes()


def _amostras(pcm: bytes) -> list[int]:
    lidas = array("h")
    lidas.frombytes(pcm)
    return list(lidas)


def test_a_soma_baixa_sai_igual():
    saida = _amostras(hb.somar_com_saturacao(_onda(8000, 3), _onda(8000, 3)))
    esperado = [2 * v for v in _amostras(_onda(8000, 3))]
    assert saida == esperado


def test_duas_ondas_altas_nao_achatam_o_topo():
    saida = _amostras(hb.somar_com_saturacao(_onda(30000, 3), _onda(30000, 3)))
    no_teto = sum(1 for v in saida if abs(v) >= 32767)
    assert no_teto == 0
    assert max(saida) > 24000


def test_a_ordem_das_amostras_se_mantem():
    assert hb._com_joelho(40000) < hb._com_joelho(50000) <= 32767
    assert hb._com_joelho(-50000) == -hb._com_joelho(50000)


_UNIQ_RADIO = "aa:bb:cc:11:22:01"


_UNIQ_CABO = "aa:bb:cc:11:22:02"


_ADAPTADOR = "aa:bb:cc:99:88:77"


def _no_radio(instancia: str = "0029", no: str = "/dev/hidraw7") -> sb.Instancia:
    return sb.Instancia(
        instancia=instancia,
        uniq=_UNIQ_RADIO,
        adaptador=_ADAPTADOR,
        hw_version="0x00001111",
        input_n=262,
        hidraw=no,
        transporte="bt",
    )


def _no_cabo(instancia: str = "0025") -> sb.Instancia:
    return sb.Instancia(
        instancia=instancia,
        uniq=_UNIQ_CABO,
        adaptador="",
        hw_version="0x00000811",
        input_n=246,
        hidraw="/dev/hidraw5",
        transporte="usb",
    )


def _nascimento(
    instancia: str,
    *,
    sujo: bool,
    quando: float = 1000.0,
    no: str = "/dev/hidraw7",
) -> sb.Nascimento:
    return sb.Nascimento(
        instancia=instancia,
        quando=quando,
        no=no,
        transporte="bt",
        escritor=(600105,) if sujo else (),
        sujo=sujo,
    )


class TestOModuloNaoLeALampada:
    PROIBIDAS = ("acesa", "acessa", "apagada", "acendeu", "apagou", "está acesa")

    def test_nenhuma_frase_de_veredito_afirma_estado_da_lampada(self) -> None:
        frases = []
        for alvo, nascimentos in (
            (_no_radio(), {"0029": _nascimento("0029", sujo=True)}),
            (_no_radio(), {"0029": _nascimento("0029", sujo=False)}),
            (_no_radio(), {}),
            (_no_radio(), None),
            (_no_cabo(), None),
        ):
            frases.append(sb._veredito(alvo, nascimentos).porque)
        frases.append(sb.limpo_para_conectar(sonda=lambda _: {"/dev/hidraw7": [1]})[1])
        frases.append(sb.limpo_para_conectar(sonda=lambda _: {})[1])
        frases.append(sb.relatorio([sb.veredito_do_nascimento(
            instancias=[_no_radio()],
            nascimentos={"0029": _nascimento("0029", sujo=True)},
        )[0]]))

        for frase in frases:
            baixa = frase.lower()
            for proibida in self.PROIBIDAS:
                assert proibida not in baixa, (
                    f"o módulo passou a AFIRMAR estado de lâmpada: {frase!r}. "
                    "Não existe leitura de lâmpada nesta casa — ver a docstring "
                    "de sinal_da_barra.py, três medições."
                )

    def test_o_veredito_fala_de_nascimento_e_nao_de_luz(self) -> None:
        leitura = sb._veredito(_no_radio(), {"0029": _nascimento("0029", sujo=True)})
        assert leitura.confianca == sb.CONFIANCA_SUSPEITA
        assert "nasceu" in leitura.porque


class TestNaoSeiNuncaViraLimpa:
    def test_sem_diario_o_veredito_e_nao_sei(self) -> None:
        leitura = sb._veredito(_no_radio(), None)
        assert leitura.confianca == sb.CONFIANCA_NAO_SEI
        assert not leitura.pede_reconexao

    def test_instancia_ausente_do_diario_e_nao_sei(self) -> None:
        leitura = sb._veredito(_no_radio("0029"), {"0033": _nascimento("0033", sujo=False)})
        assert leitura.confianca == sb.CONFIANCA_NAO_SEI

    def test_sonda_que_falha_nao_libera_a_reconexao(self) -> None:
        def explode(_: object) -> dict[str, list[int]]:
            raise OSError("sem /proc")

        confianca, _porque, pids = sb.limpo_para_conectar(sonda=explode)
        assert confianca == sb.CONFIANCA_NAO_SEI
        assert pids == ()

    def test_diario_vazio_e_diario_ilegivel_nao_sao_a_mesma_coisa(self) -> None:
        sem_diario = sb._veredito(_no_radio(), None).porque
        so_ausente = sb._veredito(_no_radio(), {}).porque
        assert sem_diario != so_ausente


class TestOCaboNaoESuspeito:
    def test_usb_nunca_pede_reconexao(self) -> None:
        for nascimentos in (None, {}, {"0025": _nascimento("0025", sujo=True)}):
            leitura = sb._veredito(_no_cabo(), nascimentos)
            assert leitura.confianca == sb.CONFIANCA_LIMPA
            assert not leitura.pede_reconexao


class TestOHidrawEReciclado:
    def test_o_escritor_da_instancia_morta_nao_suja_a_viva(self) -> None:
        nascimentos = {
            "0028": sb.Nascimento("0028", 64_800.0, "/dev/hidraw6", "bt", (600105,), True),
            "0033": sb.Nascimento("0033", 71_507.0, "/dev/hidraw6", "bt", (), False),
        }
        viva = _no_radio("0033", "/dev/hidraw6")
        assert sb._veredito(viva, nascimentos).confianca == sb.CONFIANCA_LIMPA


class TestONascimentoVemDoUdev:
    AGORA = 5000.0

    @staticmethod
    def _responde(usec_por_no: dict[str, str | None]):  # type: ignore[no-untyped-def]
        def _perguntar(syspath: str, nome: str) -> str | None:
            assert nome == "USEC_INITIALIZED", (
                f"o nascimento voltou a perguntar {nome!r}: só o USEC_INITIALIZED é o "
                "instante em que o udev recebeu o nó"
            )
            return usec_por_no.get(syspath.rsplit("/", 1)[-1])

        return _perguntar

    def test_o_instante_do_udev_vira_segundos_desde_o_boot(self) -> None:
        nascimentos = sb.nascimentos_do_udev(
            [_no_radio("0029", "/dev/hidraw7")],
            perguntar=self._responde({"hidraw7": "4000500000"}),
            relogio=lambda: self.AGORA,
        )
        assert nascimentos is not None
        assert nascimentos["0029"].quando == pytest.approx(4000.5)
        assert nascimentos["0029"].no == "/dev/hidraw7"

    def test_o_udev_mudo_e_nao_sei(self) -> None:
        assert sb.nascimentos_do_udev(
            [_no_radio("0029", "/dev/hidraw7")],
            perguntar=self._responde({}),
            relogio=lambda: self.AGORA,
        ) is None

    @pytest.mark.parametrize("resposta", ["abc", "", "-5", "12.5", "²", "١٢٣"])
    def test_resposta_que_nao_e_numero_e_nao_sei(self, resposta: str) -> None:
        assert sb.nascimentos_do_udev(
            [_no_radio("0029", "/dev/hidraw7")],
            perguntar=self._responde({"hidraw7": resposta}),
            relogio=lambda: self.AGORA,
        ) is None

    def test_sem_instancia_nao_pergunta_nem_le_o_diario(self, monkeypatch) -> None:
        def _bomba(*_a: object, **_k: object) -> None:
            raise AssertionError("sem instância viva não há o que ler no diário")

        monkeypatch.setattr(sb, "_linhas_do_diario", _bomba)
        assert sb.nascimentos_do_udev(
            [], perguntar=self._responde({}), relogio=lambda: self.AGORA
        ) == {}

    def test_mais_velha_que_a_janela_do_diario_fica_de_fora(self, monkeypatch) -> None:
        monkeypatch.setattr(sb, "_linhas_do_diario", lambda *_a: [])
        velha_s = self.AGORA - sb.JANELA_DO_DIARIO_S - 10
        nascimentos = sb.nascimentos_do_udev(
            [_no_radio("0029", "/dev/hidraw7"), _no_radio("002a", "/dev/hidraw8")],
            perguntar=self._responde(
                {"hidraw7": str(int(velha_s * 1e6)), "hidraw8": str(int((self.AGORA - 60) * 1e6))}
            ),
            relogio=lambda: self.AGORA,
        )
        assert nascimentos is not None
        assert set(nascimentos) == {"002a"}

    def test_o_escritor_do_log_do_daemon_suja_o_nascimento(self, monkeypatch) -> None:
        linha = (
            "2026-08-22T18:06:02.847377 [info     ] lightbar_escritor_cru_detectado "
            "nos=['/dev/hidraw7'] pids=[600105]"
        )
        visto: list[list[str]] = []

        def _diario(argv, _orcamento):  # type: ignore[no-untyped-def]
            visto.append(list(argv))
            return [(4002.0, linha)]

        monkeypatch.setattr(sb, "_linhas_do_diario", _diario)
        nascimentos = sb.nascimentos_do_udev(
            [_no_radio("0029", "/dev/hidraw7")],
            perguntar=self._responde({"hidraw7": "4000500000"}),
            relogio=lambda: self.AGORA,
        )
        assert nascimentos is not None
        assert nascimentos["0029"].sujo is True
        assert nascimentos["0029"].escritor == (600105,)
        assert "--user" in visto[0] and "-b" in visto[0]

    def test_diario_ilegivel_nao_diz_limpo(self, monkeypatch) -> None:
        monkeypatch.setattr(sb, "_linhas_do_diario", lambda *_a: None)
        nascimentos = sb.nascimentos_do_udev(
            [_no_radio("0029", "/dev/hidraw7")],
            perguntar=self._responde({"hidraw7": "4000500000"}),
            relogio=lambda: self.AGORA,
        )
        assert nascimentos is not None
        assert nascimentos["0029"].escritor_conhecido is False

    def test_o_diario_em_json_traz_o_monotonico_em_segundos(self, monkeypatch) -> None:
        saida = (
            '{"MESSAGE": "uma", "__MONOTONIC_TIMESTAMP": "64743103000"}\n'
            "lixo que não é json\n"
            '{"MESSAGE": ["bytes"], "__MONOTONIC_TIMESTAMP": "1"}\n'
            '{"MESSAGE": "duas", "__MONOTONIC_TIMESTAMP": "64762847000"}\n'
        )

        class _Proc:
            returncode = 0
            stdout = saida

        monkeypatch.setattr(sb.subprocess, "run", lambda *_a, **_k: _Proc())
        assert sb._linhas_do_diario(["journalctl"], 1.0) == [
            (64743.103, "uma"),
            (64762.847, "duas"),
        ]


class TestAMascara:
    def test_zera_os_octetos_quatro_e_cinco(self) -> None:
        assert sb.mascarar("aa:bb:cc:dd:ee:ff") == "aa:bb:cc:00:00:ff"

    def test_o_relatorio_nao_carrega_endereco_inteiro(self) -> None:
        texto = sb.relatorio(
            sb.veredito_do_nascimento(
                instancias=[_no_radio()],
                nascimentos={"0029": _nascimento("0029", sujo=True)},
            )
        )
        assert _UNIQ_RADIO not in texto
        assert sb.mascarar(_UNIQ_RADIO) in texto


class TestOPrognostico:
    def test_mesa_suja_recusa_a_hora(self) -> None:
        confianca, _porque, pids = sb.limpo_para_conectar(
            sonda=lambda _: {"/dev/hidraw7": [600105]}
        )
        assert confianca == sb.CONFIANCA_SUSPEITA
        assert pids == (600105,)

    def test_mesa_limpa_libera_a_hora(self) -> None:
        confianca, _porque, pids = sb.limpo_para_conectar(sonda=lambda _: {})
        assert confianca == sb.CONFIANCA_LIMPA
        assert pids == ()

    def test_o_prognostico_nao_e_o_diagnostico(self) -> None:
        assert sb.limpo_para_conectar(sonda=lambda _: {})[0] == sb.CONFIANCA_LIMPA
        diagnostico = sb._veredito(_no_radio(), {"0029": _nascimento("0029", sujo=True)})
        assert diagnostico.confianca == sb.CONFIANCA_SUSPEITA


class TestAEnumeracaoNaoTocaOAparelho:
    def test_raiz_inexistente_devolve_lista_vazia_sem_estourar(self, tmp_path) -> None:
        assert sb.instancias_dualsense(str(tmp_path / "nao-existe")) == []

    def test_le_a_instancia_de_um_sysfs_de_mentira(self, tmp_path) -> None:
        base = tmp_path / "0005:054C:0CE6.0033"
        (base / "input" / "input323").mkdir(parents=True)
        (base / "hidraw" / "hidraw6").mkdir(parents=True)
        (base / "uevent").write_text(
            "DRIVER=playstation\n"
            "HID_ID=0005:0000054C:00000CE6\n"
            f"HID_PHYS={_ADAPTADOR}\n"
            f"HID_UNIQ={_UNIQ_RADIO}\n",
            encoding="utf-8",
        )
        (base / "hardware_version").write_text("0x00000811\n", encoding="utf-8")

        (achada,) = sb.instancias_dualsense(str(tmp_path))
        assert achada.instancia == "0033"
        assert achada.uniq == _UNIQ_RADIO
        assert achada.transporte == "bt"
        assert achada.input_n == 323
        assert achada.hidraw == "/dev/hidraw6"
        assert achada.hw_version == "0x00000811"

    def test_o_bus_0003_sob_o_uhid_e_o_pad_e_fica_de_fora(self, tmp_path) -> None:
        base = tmp_path / "0003:054C:0CE6.0025"
        base.mkdir(parents=True)
        (base / "uevent").write_text(
            f"HID_ID=0003:0000054C:00000CE6\nHID_UNIQ={_UNIQ_CABO}\n", encoding="utf-8"
        )
        assert sb.instancias_dualsense(str(tmp_path)) == []

    def test_o_vpad_do_projeto_fica_de_fora(self, tmp_path) -> None:
        base = tmp_path / "0003:054C:0DF2.002F"
        base.mkdir(parents=True)
        (base / "uevent").write_text("HID_ID=0003:0000054C:00000DF2\n", encoding="utf-8")
        assert sb.instancias_dualsense(str(tmp_path)) == []


class TestOCasamentoPorJanela:
    @pytest.mark.parametrize(
        ("atraso_s", "espera_sujo"),
        [(0.64, True), (2.25, True), (4.9, True), (5.6, False), (600.0, False)],
    )
    def test_so_o_que_cai_na_janela_suja_o_nascimento(
        self, atraso_s: float, espera_sujo: bool
    ) -> None:
        nascimentos = {"0029": _nascimento("0029", sujo=False, quando=1000.0)}
        casados = sb.casar_escritores(
            nascimentos,
            [(1000.0 + atraso_s, frozenset({"/dev/hidraw7"}), (600105,))],
        )
        assert casados["0029"].sujo is espera_sujo

    def test_o_no_errado_nao_suja_ainda_que_a_hora_bata(self) -> None:
        nascimentos = {"0033": _nascimento("0033", sujo=False, quando=1000.0, no="/dev/hidraw6")}
        casados = sb.casar_escritores(
            nascimentos,
            [(1002.7, frozenset({"/dev/hidraw8"}), (600105,))],
        )
        assert casados["0033"].sujo is False

    def test_extrai_nos_e_pids_da_linha_real_do_daemon(self) -> None:
        linha = (
            "2026-08-22T18:06:02.847377 [info     ] lightbar_escritor_cru_detectado "
            "nos=['/dev/hidraw7'] pids=[600105]"
        )
        ((quando, nos, pids),) = sb.deteccoes_de_escritor([(1000.0, linha)])
        assert quando == 1000.0
        assert nos == frozenset({"/dev/hidraw7"})
        assert pids == (600105,)

    def test_a_deteccao_de_escritor_casa_o_ensaio_de_22_08(self) -> None:
        nascimentos = {
            "0028": sb.Nascimento("0028", 64_740.852, "/dev/hidraw6", "bt"),
            "0029": sb.Nascimento("0029", 64_762.210, "/dev/hidraw7", "bt"),
            "002a": sb.Nascimento("002a", 64_774.901, "/dev/hidraw8", "bt"),
            "002b": sb.Nascimento("002b", 64_793.102, "/dev/hidraw9", "bt"),
            "0033": sb.Nascimento("0033", 71_507.534, "/dev/hidraw6", "bt"),
            "0034": sb.Nascimento("0034", 71_510.240, "/dev/hidraw8", "bt"),
        }
        deteccoes = [
            (64_743.103, frozenset({"/dev/hidraw6"}), (600105,)),
            (64_762.847, frozenset({"/dev/hidraw7"}), (600105,)),
            (64_776.430, frozenset({"/dev/hidraw8"}), (600105,)),
            (64_794.572, frozenset({"/dev/hidraw9"}), (600105,)),
        ]
        casados = sb.casar_escritores(nascimentos, deteccoes)
        sujos = {chave for chave, nasc in casados.items() if nasc.sujo}
        assert sujos == {"0028", "0029", "002a", "002b"}


TECLADO = "aa:bb:cc:00:00:e1"


FULANO, SICRANO = VERMELHO, AZUL


@pytest.fixture()
def diario_a10(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return preparar_o_diario(tmp_path, monkeypatch)


@pytest.fixture()
def a08_a10(monkeypatch: pytest.MonkeyPatch) -> Any:
    return preparar_a_tela(monkeypatch)


class PonteDeTudo:
    def __init__(self, central: cr.CentralDoRadio) -> None:

        class _Daemon(IpcHandlersMixin):
            pass

        self.eu = _Daemon()
        self.eu.daemon = SimpleNamespace(_central_do_radio=central)  # type: ignore[attr-defined]
        self.chamadas: list[tuple[str, dict[str, Any]]] = []

    def resultado(self, metodo: str, timeout: float | None = None, **params: Any) -> Any:
        tratador = getattr(self.eu, "_handle_" + metodo.replace(".", "_"), None)
        assert tratador is not None, f"método que o daemon não atende: {metodo}"
        self.chamadas.append((metodo, dict(params)))
        return asyncio.run(tratador(params))


class Casa(Ensaio):
    def __init__(self, a08_a10: Any, monkeypatch: pytest.MonkeyPatch, mundo: rm.RadioDeMentira,
                 relogio: rm.Relogio | None = None) -> None:
        super().__init__(a08_a10, monkeypatch, mundo, relogio or rm.Relogio())
        self.monkeypatch = monkeypatch
        self.ponte = PonteDeTudo(self.central)  # type: ignore[assignment]
        self.cabo: set[str] = set()
        monkeypatch.setattr(a08_a10, "_ler_os_zumbis", lambda: {})

    def estado(self) -> dict[str, Any]:
        controles = [
            {"uniq": rm.uniq(f.endereco), "transport": "bt", "connected": True,
             "adaptador": f.conectado_em, "hz_movimento": 150.0, "hz_voz": 0.0,
             "ponte_do_radio": "som", "audio": {"mic_mudo": True}}
            for f in self.mundo.fisicos.values()
            if f.conectado_em and f.classe == rm.CLASSE_DE_CONTROLE]
        controles += [{"uniq": rm.uniq(ap), "transport": "usb", "connected": True,
                       "adaptador": "", "hz_movimento": 250.0, "hz_voz": 0.0,
                       "audio": {"mic_mudo": True}} for ap in sorted(self.cabo)]
        return {"controllers": controles, "radio_central": self.central.publicar(controles)}

    def janela_nova(self) -> Any:
        from hefesto_dualsense4unix.interface import pacotes

        nome = self.a08.__name__
        for registro in (pacotes.GESTOS, pacotes.GESTOS_QUE_MEXEM, pacotes.PACOTES):
            for chave in [k for k, v in registro.items()
                          if getattr(v, "__module__", "") == nome
                          or (registro is pacotes.GESTOS_QUE_MEXEM
                              and getattr(pacotes.GESTOS.get(k), "__module__", "") == nome)]:
                self.monkeypatch.delitem(registro, chave)
        novo = importlib.reload(self.a08)
        preparar_a_tela(self.monkeypatch)
        dono, ordem = self.dono, [id_da_tela(e) for e in (SALA, QUARTO, VARANDA)]
        self.monkeypatch.setattr(em_fundo, "ler_o_bluez", lambda: (
            tuple(dono.adaptadores() or ()), tuple(dono.aparelhos() or ())))
        self.monkeypatch.setattr(novo, "_ordem_gravada", lambda: ordem)
        self.monkeypatch.setattr(novo, "_ler_os_zumbis", lambda: {})
        self.a08 = novo
        return novo


def esperar(condicao: Any, teto: float = 5.0) -> bool:
    fim = time.monotonic() + teto
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.01)
    return bool(condicao())


def nao_conectou(cena: dict[str, Any]) -> list[dict[str, Any]]:
    return [a for a in cena["aparelhos"] if a.get("nao_conectou")]


def do_diario(caminho: Path, o_que: str) -> list[dict[str, Any]]:
    if not caminho.exists():
        return []
    linhas = [json.loads(x) for x in caminho.read_text(encoding="utf-8").splitlines() if x]
    return [x for x in linhas if x.get("o_que") == o_que]


def remocoes(mundo: rm.RadioDeMentira) -> list[tuple[str, str]]:
    por_hci = {hci: e for e, hci in rm.HCIS.items()}
    saida = []
    for caminho, argumentos in mundo.metodos("RemoveDevice"):
        no = str(argumentos[0])
        saida.append((por_hci.get(caminho, caminho),
                      no.rsplit("dev_", 1)[-1].replace("_", ":").lower()))
    return saida


def os_quatro_no_ar() -> rm.RadioDeMentira:
    mundo = rm.RadioDeMentira()
    mundo.pareado(SALA, FULANO, nome="Fulano")
    mundo.pareado(SALA, VERDE, nome="Beltrano")
    mundo.pareado(QUARTO, SICRANO, nome="Sicrano")
    mundo.pareado(VARANDA, ROXO, nome="Lia")
    return mundo


def movimento(aparelho: str, destino: str, estado: str = cr.NAO_CHEGOU, *,
              motivo: str = cr.MOTIVO_SEM_GESTO, idade: float = 5.0) -> cr.Movimento:
    return cr.Movimento(aparelho, destino, estado, cr.PASSO_FIM if estado != cr.ESPERANDO
                        else cr.PASSO_GESTO, motivo=motivo, quando=time.time() - idade)


def o_mover_que_nao_chega(casa: Casa, quem: str, destino: str) -> cr.Movimento:
    feito = casa.central.mover(quem, destino)
    assert (feito.estado, feito.aparelho) == (cr.NAO_CHEGOU, quem), feito
    return feito


def test_o_conectar_anonimo_que_acaba_sem_ninguem_nao_vira_linha(
    diario_a10: Path, a08_a10: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    casa = Casa(a08_a10, monkeypatch, os_quatro_no_ar())
    try:
        casa.cena()
        casa.gesto("abrir-adaptador", alvo=id_da_tela(QUARTO))
        escolha = set(casa.cena()["fechados"])
        aberto = a08_a10.o_lugar_aberto(casa.cena())
        resposta = casa.ponte.resultado("radio.mover", destino=id_da_tela(SALA))
        assert isinstance(resposta, dict) and resposta.get("status") == "ok", resposta
        casa.esperar_a_central()
        (fim,) = casa.central.movimentos()
        assert (fim.aparelho, fim.estado, fim.destino) == ("", cr.NAO_CHEGOU, SALA), fim

        cena = casa.cena()
        assert nao_conectou(cena) == [], "a busca sem ninguém virou linha"
        assert not [lug["id"] for lug in cena["lugares"] if lug.get("nao_conectou")]
        assert set(cena["fechados"]) == escolha and a08_a10.o_lugar_aberto(cena) == aberto
    finally:
        casa.fechar()


@pytest.mark.parametrize("motivo", [cr.MOTIVO_SEM_JANELA, cr.MOTIVO_NAO_PAREOU,
                                    cr.MOTIVO_SEM_GESTO, cr.MOTIVO_PRAZO])
def test_nenhum_motivo_faz_linha_sem_aparelho(
    diario_a10: Path, a08_a10: Any, monkeypatch: pytest.MonkeyPatch, motivo: str,
) -> None:
    casa = Casa(a08_a10, monkeypatch, os_quatro_no_ar())
    try:
        casa.central._guardar(movimento("", VARANDA, motivo=motivo))
        cena = casa.cena()
        assert nao_conectou(cena) == []
        assert not [lug["id"] for lug in cena["lugares"] if lug.get("nao_conectou")]
    finally:
        casa.fechar()


@pytest.mark.parametrize("volta", ["no rádio, noutro adaptador", "no cabo"])
def test_a_linha_some_quando_ele_aparece_no_ar(
    diario_a10: Path, a08_a10: Any, monkeypatch: pytest.MonkeyPatch, volta: str,
) -> None:
    casa = Casa(a08_a10, monkeypatch, os_quatro_no_ar())
    try:
        o_mover_que_nao_chega(casa, FULANO, VARANDA)
        (linha,) = nao_conectou(casa.cena())
        assert (linha["aparelho"], linha["lugar"]) == (id_da_tela(FULANO), id_da_tela(VARANDA))
        assert linha["nome"] == "Fulano"

        if volta == "no cabo":
            casa.cabo.add(FULANO)
        else:
            casa.mundo.parear_por_fora(QUARTO, FULANO)
        cena = casa.cena()
        assert nao_conectou(cena) == [], f"a linha ficou com ele no ar {volta}"
        assert not [lug["id"] for lug in cena["lugares"] if lug.get("nao_conectou")]
    finally:
        casa.fechar()


def test_o_conectar_anonimo_depois_nao_apaga_a_linha_dele(
    diario_a10: Path, a08_a10: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    casa = Casa(a08_a10, monkeypatch, os_quatro_no_ar())
    try:
        o_mover_que_nao_chega(casa, FULANO, VARANDA)
        assert len(nao_conectou(casa.cena())) == 1
        resposta = casa.ponte.resultado("radio.mover", destino=id_da_tela(VARANDA))
        assert isinstance(resposta, dict) and resposta.get("status") == "ok", resposta
        casa.esperar_a_central(de=cr.CONECTANDO)
        (anonimo,) = [m for m in casa.central.movimentos() if m.aparelho == cr.CONECTANDO]
        assert (anonimo.estado, anonimo.destino) == (cr.NAO_CHEGOU, VARANDA), anonimo

        linhas = nao_conectou(casa.cena())
        assert [(x["aparelho"], x["lugar"]) for x in linhas] == [
            (id_da_tela(FULANO), id_da_tela(VARANDA))], linhas
    finally:
        casa.fechar()


def test_o_x_dispensado_nao_volta_numa_janela_nova(
    diario_a10: Path, a08_a10: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    casa = Casa(a08_a10, monkeypatch, os_quatro_no_ar())
    try:
        o_mover_que_nao_chega(casa, FULANO, VARANDA)
        moldes = casa.tique()["radio-moldes"]
        x = re.search(r'data-gesto="dispensar-linha" data-alvo="([^"]+)" '
                      r'data-lugar="([^"]+)"', moldes)
        assert x is not None
        assert casa.gesto("dispensar-linha", alvo=x.group(1), lugar=x.group(2)) == {
            "armou": True}
        assert nao_conectou(casa.cena()) == []
        assert casa.mundo.lapides == [(SALA, FULANO)], "o X esqueceu alguma coisa"

        casa.janela_nova()
        assert nao_conectou(casa.cena()) == [], "a linha dispensada voltou na janela nova"
        assert not [m for m in casa.central.publicar()["movimentos"]
                    if m["aparelho"] == FULANO], "a central ainda publica o dispensado"
    finally:
        casa.fechar()


def test_o_dispensar_nunca_tira_um_esperando(diario_a10: Path) -> None:
    mundo, relogio = os_quatro_no_ar(), rm.Relogio()
    dono = bd.DonoVivo(mundo)
    assert dono.ligar()
    central = cr.CentralDoRadio(
        dono=dono, onde_esta=mundo.onde_esta, movimento=mundo.hz,
        esquecer_na_ponte=mundo.esquecer_na_ponte, relogio=relogio, dormir=relogio.dormir,
        sysfs={"listar": lambda _p: [], "raiz": "/nao/existe"})
    try:
        central._guardar(movimento(FULANO, VARANDA, cr.ESPERANDO))
        resposta = PonteDeTudo(central).resultado("radio.dispensar",
                                                  aparelho=id_da_tela(FULANO))
        assert resposta == {"status": "ocupado", "dispensado": False}, resposta
        assert central.movimento_de(FULANO) is not None
    finally:
        central.fechar(espera=5.0)
        dono.fechar()


def _a_caixa_cheia() -> rm.RadioDeMentira:
    mundo = rm.RadioDeMentira()
    mundo.pareado(SALA, VERMELHO, nome="Fulano")
    mundo.pareado(SALA, ROXO, conectado=False, nome="Lia")
    mundo.pareado(SALA, AZUL, conectado=False, nome="Sicrano")
    mundo.pareado(SALA, TECLADO, classe=rm.CLASSE_DE_TECLADO)
    mundo.pareado(SALA, FONE, classe=rm.CLASSE_DE_FONE, conectado=False)
    mundo.fisicos[VERDE] = rm.Fisico(VERDE, rm.CLASSE_DE_CONTROLE)
    return mundo


def _o_menu_de(campos: dict[str, Any], aparelho: str) -> tuple[str, str] | None:
    for alvo, lugar in re.findall(r'data-gesto="aparelho-menu" data-alvo="([^"]+)" '
                                  r'data-lugar="([^"]+)"', campos["radio-sala"]):
        if alvo.replace(":", "").upper() == id_da_tela(aparelho):
            return alvo, lugar
    return None


@pytest.mark.parametrize("quem", [VERMELHO, ROXO, AZUL, TECLADO, FONE],
                         ids=["no ar", "desligado", "no cabo", "teclado", "fone"])
def test_todo_pareado_tem_o_esquecer_e_ele_tira_aquele_par(
    diario_a10: Path, a08_a10: Any, monkeypatch: pytest.MonkeyPatch, quem: str,
) -> None:
    casa = Casa(a08_a10, monkeypatch, _a_caixa_cheia())
    casa.cabo.add(AZUL)
    try:
        campos = casa.tique()
        cena = dict(casa.a08._CENA_NA_TELA)
        linha = next((a for a in cena["aparelhos"]
                      if str(a["id"]).replace(":", "").upper() == id_da_tela(quem)
                      and a["lugar"] == id_da_tela(SALA)), None)
        assert linha is not None, f"{quem} não tem linha na sala"
        if quem == FONE:
            assert (linha["tipo"], linha.get("desligado")) == ("fone", True), linha
        if quem == AZUL:
            assert linha.get("usb") is True, linha

        menu = _o_menu_de(campos, quem)
        assert menu is not None, f"a linha de {quem} não tem o «⋮»"
        alvo, lugar = menu
        assert casa.gesto("aparelho-menu", alvo=alvo, lugar=lugar) == {"armou": True}
        painel = re.search(r'<template class="painel-molde" data-painel="menu" data-alvo="'
                           + re.escape(f"{alvo}|{lugar}") + r'"[^>]*>(.*?)</template>',
                           campos["radio-moldes"])
        assert painel is not None, "o X não abre balão nenhum"
        assert (f'data-gesto="confirmar-esquecer" data-alvo="{alvo}" data-destino="{lugar}" '
                f'data-lugar="{lugar}"') in painel.group(1)
        assert remocoes(casa.mundo) == [] and casa.mundo.lapides == [], "esqueceu sem pedido"

        casa.gesto("confirmar-esquecer", alvo=alvo, lugar=lugar)
        assert remocoes(casa.mundo) == [(SALA, quem)]
        assert casa.mundo.lapides == [(SALA, quem)]
        assert casa.mundo.objeto(SALA, quem) is None
        for outro in {VERMELHO, ROXO, AZUL, TECLADO, FONE} - {quem}:
            assert casa.mundo.objeto(SALA, outro) is not None, f"{outro} saiu junto"
    finally:
        casa.fechar()


def test_a_linha_nao_conectou_nao_tem_esquecer(
    diario_a10: Path, a08_a10: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    casa = Casa(a08_a10, monkeypatch, _a_caixa_cheia())
    try:
        casa.central._guardar(movimento(VERDE, SALA, motivo=cr.MOTIVO_NAO_PAREOU))
        campos = casa.tique()
        (linha,) = nao_conectou(dict(casa.a08._CENA_NA_TELA))
        assert linha["aparelho"] == id_da_tela(VERDE)
        par = f'data-alvo="{linha["id"]}" data-lugar="{linha["lugar"]}"'
        assert f'data-gesto="aparelho-menu" {par}' in campos["radio-sala"]
        assert f'data-gesto="dispensar-linha" {par}' in campos["radio-moldes"]
        assert f'data-gesto="confirmar-esquecer" data-alvo="{linha["id"]}"' not in campos[
            "radio-moldes"]
    finally:
        casa.fechar()


@pytest.mark.parametrize("descrito", [True, False], ids=["descrito", "sem_o_bluez"])
def test_todo_menu_abre_ou_treme(
    diario_a10: Path, a08_a10: Any, monkeypatch: pytest.MonkeyPatch, descrito: bool,
) -> None:
    casa = Casa(a08_a10, monkeypatch, _a_caixa_cheia())
    try:
        campos = casa.tique()
        menus = re.findall(r'data-gesto="aparelho-menu" data-alvo="([^"]+)" '
                           r'data-lugar="([^"]*)"', campos["radio-sala"])
        assert menus, "a sala não tem «⋮» nenhum"
        cena = dict(casa.a08._CENA_NA_TELA)
        cena["lugares"] = [{**lug, "sabido": descrito} for lug in cena["lugares"]]
        monkeypatch.setattr(casa.a08, "_CENA_NA_TELA", cena)
        moldes = casa.a08.html_dos_moldes(cena)
        for alvo, lugar in menus:
            tem_molde = f'data-painel="menu" data-alvo="{alvo}|{lugar}"' in moldes
            assert tem_molde is descrito, (alvo, lugar)
            if tem_molde:
                assert casa.gesto("aparelho-menu", alvo=alvo, lugar=lugar) == {"armou": True}
            else:
                with pytest.raises(RuntimeError):
                    casa.gesto("aparelho-menu", alvo=alvo, lugar=lugar)
    finally:
        casa.fechar()


def _faxina(casa: Casa) -> None:
    casa.central.comecar_a_faxina(intervalo_s=3600.0, passo_s=0.02)


def _sobras_no_diario(diario_a10: Path, aparelho: str) -> list[dict[str, Any]]:
    return [x for x in do_diario(diario_a10, cr.ESQUECEU_A_SOBRA) if x.get("controle") == aparelho]


def _visto_no_ar(casa: Casa, aparelho: str) -> None:
    esperar(lambda: aparelho in casa.central._lembrancas, teto=2.0)


def test_depois_de_uma_troca_a_dobra_sai_antes_da_volta(
    diario_a10: Path, a08_a10: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    casa = Casa(a08_a10, monkeypatch, os_quatro_no_ar())
    mundo = casa.mundo
    try:
        mundo.chave_que_volta(VARANDA, SICRANO)
        _faxina(casa)
        casa.relogio.agendar(2.0, lambda: mundo.segurar_ps_create(FULANO))
        feito = casa.central.mover(FULANO, VARANDA)
        assert feito.estado == cr.CHEGOU, feito
        acabou = casa.relogio()

        assert esperar(lambda: (VARANDA, SICRANO) in mundo.lapides), (
            f"a dobra do Sicrano ficou depois da troca: lápides {mundo.lapides}")
        assert casa.relogio() - acabou < cr.INTERVALO_DA_FAXINA_S
        assert mundo.objeto(VARANDA, SICRANO) is None
        assert mundo.objeto(QUARTO, SICRANO) is not None, "a chave de onde ele está saiu"
        assert (QUARTO, SICRANO) not in mundo.lapides
        assert esperar(lambda: _sobras_no_diario(diario_a10, SICRANO))
        (linha,) = _sobras_no_diario(diario_a10, SICRANO)
        assert linha["adaptador"] == VARANDA
    finally:
        casa.fechar()


@pytest.mark.parametrize("como", ["desliga", "vai para o cabo"])
def test_quando_desliga_a_dobra_sai_e_a_casa_dele_fica(
    diario_a10: Path, a08_a10: Any, monkeypatch: pytest.MonkeyPatch, como: str,
) -> None:
    casa = Casa(a08_a10, monkeypatch, os_quatro_no_ar())
    mundo = casa.mundo
    try:
        mundo.chave_que_volta(VARANDA, SICRANO)
        _faxina(casa)
        _visto_no_ar(casa, SICRANO)
        assert mundo.lapides == [], "a dobra saiu sem momento nenhum"
        if como == "vai para o cabo":
            casa.cabo.add(SICRANO)
            mundo.para_o_cabo(SICRANO)
        else:
            mundo.desligar(SICRANO)

        assert esperar(lambda: (VARANDA, SICRANO) in mundo.lapides), (
            f"a dobra ficou quando ele {como}: lápides {mundo.lapides}")
        assert mundo.lapides == [(VARANDA, SICRANO)]
        objeto = mundo.objeto(QUARTO, SICRANO)
        assert objeto is not None and objeto["Paired"] is True, "a casa dele saiu"
        assert esperar(lambda: _sobras_no_diario(diario_a10, SICRANO))
        (linha,) = _sobras_no_diario(diario_a10, SICRANO)
        assert linha["por_que"] == cr.QUANDO_O_CONTROLE_DESLIGOU
    finally:
        casa.fechar()


def test_a_chave_que_nasceu_depois_fica(
    diario_a10: Path, a08_a10: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    casa = Casa(a08_a10, monkeypatch, os_quatro_no_ar())
    mundo = casa.mundo
    try:
        mundo.chave_que_volta(VARANDA, SICRANO)
        casa.central._lembrar_onde_estao()
        mundo.desligar(SICRANO)
        mundo.parear_por_fora(VARANDA, SICRANO)
        mundo.desligar(SICRANO)
        casa.central.limpar(cr.QUANDO_O_CONTROLE_DESLIGOU)
        assert mundo.objeto(VARANDA, SICRANO) is not None, "a chave nova saiu"
        assert mundo.lapides == [] and remocoes(mundo) == []
    finally:
        casa.fechar()


def _quatro_desligados(casa: Casa) -> None:
    casa.central._lembrar_onde_estao()
    for quem in (FULANO, VERDE, SICRANO, ROXO):
        casa.mundo.desligar(quem)


def _teclado_em_dois(casa: Casa) -> None:
    casa.mundo.pareado(SALA, TECLADO, classe=rm.CLASSE_DE_TECLADO)
    casa.mundo.pareado(QUARTO, TECLADO, classe=rm.CLASSE_DE_TECLADO, host=False)
    casa.central._lembrar_onde_estao()
    casa.central.limpar()
    casa.mundo.desligar(TECLADO)


def _adaptador_desplugado(casa: Casa) -> None:
    casa.mundo.chave_que_volta(VARANDA, SICRANO)
    casa.central._lembrar_onde_estao()
    casa.mundo.desplugar(VARANDA)
    casa.central.limpar()
    casa.mundo.desligar(SICRANO)


def _dobra_com_esperando(casa: Casa) -> None:
    casa.mundo.chave_que_volta(VARANDA, SICRANO)
    casa.central._guardar(movimento(FONE, SALA, cr.ESPERANDO, idade=1.0))


def _uma_chave_so(casa: Casa) -> None:
    casa.central._lembrar_onde_estao()
    casa.mundo.desligar(SICRANO)


@pytest.mark.parametrize("cena", [_uma_chave_so, _quatro_desligados, _teclado_em_dois,
                                  _adaptador_desplugado, _dobra_com_esperando],
                         ids=lambda f: f.__name__.strip("_"))
def test_o_que_nunca_sai(
    diario_a10: Path, a08_a10: Any, monkeypatch: pytest.MonkeyPatch, cena: Any,
) -> None:
    casa = Casa(a08_a10, monkeypatch, os_quatro_no_ar())
    try:
        cena(casa)
        casa.central.limpar(cr.QUANDO_O_CONTROLE_DESLIGOU)
        casa.central.limpar()
        assert remocoes(casa.mundo) == [], remocoes(casa.mundo)
        assert casa.mundo.lapides == []
    finally:
        casa.fechar()


def test_sem_lapide_nada_sai_e_o_diario_diz_uma_vez(
    diario_a10: Path, a08_a10: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    casa = Casa(a08_a10, monkeypatch, os_quatro_no_ar())
    mundo = casa.mundo
    try:
        mundo.ponte_recusa = True
        mundo.chave_que_volta(VARANDA, SICRANO)
        for _ in range(3):
            assert casa.central.limpar(cr.NA_VOLTA_DA_FAXINA) == ()
        assert mundo.objeto(VARANDA, SICRANO) is not None, "a dobra saiu sem lápide"
        assert remocoes(mundo) == [] and mundo.lapides == []
        (linha,) = do_diario(diario_a10, cr.NAO_LIMPOU_SEM_LAPIDE)
        assert (linha["controle"], linha["adaptador"]) == (SICRANO, VARANDA)

        mundo.ponte_recusa = False
        assert casa.central.limpar() == ((VARANDA, SICRANO),)
        assert mundo.lapides == [(VARANDA, SICRANO)]
    finally:
        casa.fechar()


def test_a_limpeza_tira_da_publicacao_o_que_nao_diz_mais_nada(
    diario_a10: Path, a08_a10: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    casa = Casa(a08_a10, monkeypatch, os_quatro_no_ar())
    central = casa.central
    try:
        central._guardar(movimento(FULANO, VARANDA))
        central._guardar(movimento(ROXO, VARANDA, cr.CHEGOU, motivo=""))
        central._guardar(movimento("", QUARTO, idade=cr.LEMBRA_O_NAO_CONECTOU_S - 30))

        def publicados() -> set[str]:
            return {m["aparelho"] for m in central.publicar()["movimentos"]}

        assert publicados() == {FULANO, ROXO, ""}
        central.limpar()
        assert publicados() == {ROXO, ""}, "o «não chegou» de quem está no ar ficou"
        central._guardar(movimento("", QUARTO, idade=cr.LEMBRA_O_NAO_CONECTOU_S + 1))
        central.limpar()
        assert publicados() == {ROXO}, "o anônimo de mais de 600 s ficou"
    finally:
        casa.fechar()


@pytest.mark.parametrize("pair", ["deu", "não deu"])
def test_a_chave_morta_da_origem_sai_so_quando_o_pair_deu(
    diario_a10: Path, a08_a10: Any, monkeypatch: pytest.MonkeyPatch, pair: str,
) -> None:
    mundo = rm.RadioDeMentira()
    mundo.pareado(SALA, VERMELHO)
    mundo.pareado(QUARTO, VERDE, conectado=False)
    if pair == "deu":
        mundo.pair_mente = True
    else:
        mundo.pair_falha = True
    casa = Casa(a08_a10, monkeypatch, mundo)
    try:
        casa.cena()
        rm.o_usuario_pareia(casa.relogio, mundo, casa.central, VERDE)
        casa.gesto("escolher-adaptador", alvo=id_da_tela(VARANDA))
        casa.cena()
        casa.esperar_a_central(de=VERDE)
        busca = ("radio.busca.set", {"ligada": True, "destino": id_da_tela(VARANDA)})
        assert casa.ponte.chamadas == [busca], "o escolher não abriu só a busca na varanda"
        (feito,) = [m for m in casa.central.movimentos() if m.aparelho == VERDE]
        assert feito.estado == cr.NAO_CHEGOU, feito
        if pair == "deu":
            assert sorted(mundo.lapides) == sorted([(VARANDA, VERDE), (QUARTO, VERDE)])
            assert mundo.objeto(QUARTO, VERDE) is None, "a chave morta da origem ficou"
        else:
            assert (QUARTO, VERDE) not in mundo.lapides
            assert mundo.objeto(QUARTO, VERDE) is not None, "a casa dele saiu sem Pair"
    finally:
        casa.fechar()


def _desligado_na_varanda(casa: Casa) -> None:
    casa.mundo.desligar(ROXO)


def test_a_chave_tirada_por_fora_ganha_lapide_depois_de_sessenta_segundos(
    diario_a10: Path, a08_a10: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    casa = Casa(a08_a10, monkeypatch, os_quatro_no_ar())
    central, mundo = casa.central, casa.mundo
    try:
        _desligado_na_varanda(casa)
        mundo.remover_por_fora(VARANDA, ROXO)
        comeco = casa.relogio.agora
        casa.relogio.agora = comeco + 59.0
        assert central.gravar_as_lapides_de_fora() == ()
        assert mundo.lapides == []
        casa.relogio.agora = comeco + 60.0
        assert central.gravar_as_lapides_de_fora() == ((VARANDA, ROXO),)
        assert mundo.lapides == [(VARANDA, ROXO)]
        assert central.gravar_as_lapides_de_fora() == ()
        (linha,) = do_diario(diario_a10, cr.ENTERROU_O_QUE_SAIU_POR_FORA)
        assert (linha["controle"], linha["adaptador"]) == (ROXO, VARANDA)
    finally:
        casa.fechar()


def _desplugue(casa: Casa) -> list[tuple[str, str]]:
    casa.mundo.desplugar(VARANDA)
    return []


def _bluetoothd_reiniciado(casa: Casa) -> list[tuple[str, str]]:
    casa.mundo.remover_por_fora(VARANDA, ROXO)
    casa.relogio.agora += 5.0
    casa.central.gravar_as_lapides_de_fora()
    casa.relogio.agora += 5.0
    casa.mundo.reiniciar_o_bluetoothd()
    return []


def _o_proprio_hefesto(casa: Casa) -> list[tuple[str, str]]:
    feito = gp.esquecer_o_pareamento(VARANDA, ROXO, dono=casa.dono,
                                     esquecer_na_ponte=casa.mundo.esquecer_na_ponte,
                                     quem="tela")
    assert feito.estado == gp.ESTADO_ESQUECEU, feito
    return [(VARANDA, ROXO)]


@pytest.mark.parametrize("cena", [_desplugue, _bluetoothd_reiniciado, _o_proprio_hefesto],
                         ids=lambda f: f.__name__.strip("_"))
def test_as_contraprovas_da_lapide_de_fora(
    diario_a10: Path, a08_a10: Any, monkeypatch: pytest.MonkeyPatch, cena: Any,
) -> None:
    casa = Casa(a08_a10, monkeypatch, os_quatro_no_ar())
    central, mundo = casa.central, casa.mundo
    try:
        _desligado_na_varanda(casa)
        dele = cena(casa)
        casa.relogio.agora += cr.ESPERA_DA_LAPIDE_DE_FORA_S + 1.0
        assert central.gravar_as_lapides_de_fora() == ()
        assert mundo.lapides == dele, f"lápide de fora indevida: {mundo.lapides}"
        assert do_diario(diario_a10, cr.ENTERROU_O_QUE_SAIU_POR_FORA) == []
    finally:
        casa.fechar()


def test_o_dono_da_janela_nunca_grava_lapide(
    diario_a10: Path, a08_a10: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    mundo, relogio = os_quatro_no_ar(), rm.Relogio()
    dono = bd.DonoVivo(mundo)
    assert dono.ligar()
    monkeypatch.setattr(em_fundo, "ler_o_bluez", lambda: (
        tuple(dono.adaptadores() or ()), tuple(dono.aparelhos() or ())))
    monkeypatch.setattr(a08_a10, "_ordem_gravada",
                        lambda: [id_da_tela(e) for e in (SALA, QUARTO, VARANDA)])
    monkeypatch.setattr(a08_a10, "_ler_os_zumbis", lambda: {})

    ctx = Contexto(state={"controllers": [], "radio_central": {}}, conectados=[], mesa=[])
    try:
        em_fundo.esquecer("bluez")
        a08_a10.campos_do_radio(ctx)
        mundo.desligar(ROXO)
        mundo.remover_por_fora(VARANDA, ROXO)
        relogio.agora += cr.ESPERA_DA_LAPIDE_DE_FORA_S + 1.0
        for _ in range(3):
            em_fundo.esquecer("bluez")
            a08_a10.campos_do_radio(ctx)
        assert mundo.lapides == [] and dono._ouvintes == []
    finally:
        dono.fechar()


@pytest.fixture()
def barramento(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    raiz = montar(tmp_path)
    for chave in ("SUDO_UID", "SUDO_USER"):
        monkeypatch.delenv(chave, raising=False)
    for chave, valor in ambiente(raiz).items():
        if os.environ.get(chave) != valor:
            monkeypatch.setenv(chave, valor)
    temporarios = tmp_path / "tmp-da-ponte"
    temporarios.mkdir()
    monkeypatch.setenv("TMPDIR", str(temporarios))
    return raiz


def _como_do_root(pedido: PedidoAPonte, sinais: list[int]) -> subprocess.Popen[str]:
    processo = gp._abrir_de_verdade(dataclasses.replace(pedido, argv=("bash", *pedido.argv[3:])))

    def recusar(sinal: int) -> None:
        sinais.append(sinal)
        raise PermissionError(1, "Operation not permitted")

    processo.send_signal = recusar  # type: ignore[method-assign,assignment]
    return processo


def test_fechar_encerra_a_ponte_do_root_pelo_stdin_e_pelo_trap(
    barramento: Path, tmp_path: Path
) -> None:
    sinais: list[int] = []
    janela = gp.JanelaDeBusca(
        ADAPTADOR, 60, caminho=str(PONTE), abrir=lambda pedido: _como_do_root(pedido, sinais)
    )
    assert janela.abrir_a_janela() == ""
    limite = time.monotonic() + 5.0
    while not ainda_varrendo(barramento) and time.monotonic() < limite:
        time.sleep(0.05)
    assert ainda_varrendo(barramento), "a janela de mentira nem abriu"
    processo = janela._processo
    assert processo is not None

    comeco = time.monotonic()
    janela.fechar()
    while processo.poll() is None and time.monotonic() - comeco < 5.0:
        time.sleep(0.05)
    decorrido = time.monotonic() - comeco

    assert processo.poll() is not None and decorrido < 2.0, f"a ponte durou {decorrido:.1f} s"
    assert not ainda_varrendo(barramento), "a ponte saiu e o bluetoothctl seguiu varrendo"
    assert list((tmp_path / "tmp-da-ponte").iterdir()) == [], "o trap não apagou os temporários"
    assert sinais == [], "o fechar mandou sinal a um processo do root"


class _RelogioDeMentira:
    vivos: ClassVar[list[_RelogioDeMentira]] = []

    def __init__(self, intervalo: float, funcao: object) -> None:
        self.intervalo = intervalo
        self.funcao = funcao
        self.daemon = False
        self.iniciado = False
        self.cancelado = False
        _RelogioDeMentira.vivos.append(self)

    def start(self) -> None:
        self.iniciado = True

    def cancel(self) -> None:
        self.cancelado = True

    def disparar(self) -> None:
        assert callable(self.funcao)
        self.funcao()


class _DonoDeMentira:
    atende_o_proprio_pareamento = True

    def __init__(self) -> None:
        self.eventos: list[str] = []

    def caminho_do_adaptador(self, endereco: str) -> str:
        return "/org/bluez/hci0"

    def comecar_busca(self, no: str, *, quem: str = "") -> Escrita:
        self.eventos.append("StartDiscovery")
        return Escrita(feita=True)

    def parar_busca(self, no: str, *, quem: str = "") -> Escrita:
        self.eventos.append("StopDiscovery")
        return Escrita(feita=True)

    def aparelhos(self, *, adaptador: str = "") -> tuple[()]:
        return ()


@pytest.fixture()
def relogios(monkeypatch: pytest.MonkeyPatch) -> list[_RelogioDeMentira]:
    _RelogioDeMentira.vivos = []
    monkeypatch.setattr(threading, "Timer", _RelogioDeMentira)
    return _RelogioDeMentira.vivos


def _janela_do_dono(dono: _DonoDeMentira, segundos: int) -> gp.JanelaDeBusca:
    janela = gp.JanelaDeBusca(ADAPTADOR, segundos, dono=dono)  # type: ignore[arg-type]
    assert janela.pelo_dono
    assert janela.abrir_a_janela() == ""
    return janela


def test_a_busca_do_dono_so_para_ao_fim_do_tempo_da_janela_e_uma_vez(
    relogios: list[_RelogioDeMentira],
) -> None:
    dono = _DonoDeMentira()
    janela = _janela_do_dono(dono, 30)

    assert dono.eventos == ["StartDiscovery"], "a busca foi cancelada antes do fim da janela"
    assert [r.intervalo for r in relogios] == [30], "o relógio não é o tempo da janela"
    assert relogios[0].iniciado

    relogios[0].disparar()
    janela.fechar()
    janela.fechar()

    assert dono.eventos == ["StartDiscovery", "StopDiscovery"], "mais de um cancelamento"


def test_fechar_antes_do_fim_cancela_uma_vez_e_apaga_o_relogio(
    relogios: list[_RelogioDeMentira],
) -> None:
    dono = _DonoDeMentira()
    janela = _janela_do_dono(dono, 30)

    janela.fechar()
    assert relogios[0].cancelado
    relogios[0].disparar()
    janela.fechar()

    assert dono.eventos == ["StartDiscovery", "StopDiscovery"], "mais de um cancelamento"


def test_a_janela_que_nao_abriu_nao_cancela_a_busca_de_ninguem(
    relogios: list[_RelogioDeMentira],
) -> None:
    dono = _DonoDeMentira()
    janela = gp.JanelaDeBusca(ADAPTADOR, 30, dono=dono)  # type: ignore[arg-type]

    janela.fechar()

    assert dono.eventos == [] and relogios == []


DISPOSITIVO = bm.no_de(bm.CONTROLE)


@pytest.fixture
def _trava_e_diario_de_mentira(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(diario_do_radio.ENV_TRAVA, str(tmp_path / "radio.lock"))
    monkeypatch.setenv(diario_do_radio.ENV_DIARIO, str(tmp_path / "radio-diario.jsonl"))


@pytest.fixture()
def barramento_a12() -> bm.BarramentoDeMentira:
    return bm.BarramentoDeMentira()


@pytest.fixture()
def vivo(barramento_a12: bm.BarramentoDeMentira) -> bd.DonoVivo:
    dono = bd.DonoVivo(barramento_a12)
    assert dono.ligar()
    return dono


def _agente(barramento_a12: bm.BarramentoDeMentira) -> AgenteDePareamento:
    agente = AgenteDePareamento(barramento_a12, lambda: barramento_a12.DONO_DO_BLUEZ)
    assert agente.registrar()
    return agente


@pytest.mark.usefixtures("_trava_e_diario_de_mentira")
def test_o_pair_que_nos_iniciamos_e_atendido_pelo_nosso_agente(
    vivo: bd.DonoVivo, barramento_a12: bm.BarramentoDeMentira
) -> None:
    escrita = vivo.parear(DISPOSITIVO)

    assert escrita.feita, escrita
    assert barramento_a12.agentes[barramento_a12.NOME] == (CAMINHO_DO_AGENTE, CAPACIDADE)
    assert barramento_a12.o_padrao_atendeu == []
    assert (DISPOSITIVO, bd.APARELHO, "Trusted", True) in barramento_a12.escritas


@pytest.mark.usefixtures("_trava_e_diario_de_mentira")
def test_o_padrao_continua_sendo_o_bt_agent(
    vivo: bd.DonoVivo, barramento_a12: bm.BarramentoDeMentira
) -> None:
    vivo.parear(DISPOSITIVO)
    assert "RequestDefaultAgent" not in barramento_a12.metodos()
    assert barramento_a12.padrao == ["bt-agent"]


@pytest.mark.usefixtures("_trava_e_diario_de_mentira")
def test_o_agente_so_aceita_o_aparelho_que_se_pareia_agora(
    barramento_a12: bm.BarramentoDeMentira,
) -> None:
    agente = _agente(barramento_a12)
    tratador = barramento_a12.exportados[CAMINHO_DO_AGENTE]
    dono = barramento_a12.DONO_DO_BLUEZ
    with agente.esperando(DISPOSITIVO):
        assert tratador(dono, "RequestConfirmation", (DISPOSITIVO, 1)) == ()
        with pytest.raises(bd.RecusaNoBarramento):
            tratador(dono, "RequestConfirmation", (bm.no_de(bm.OUTRO), 1))
    with pytest.raises(bd.RecusaNoBarramento):
        tratador(dono, "RequestAuthorization", (DISPOSITIVO,))


@pytest.mark.usefixtures("_trava_e_diario_de_mentira")
def test_o_agente_so_atende_o_bluetoothd(barramento_a12: bm.BarramentoDeMentira) -> None:
    agente = _agente(barramento_a12)
    tratador = barramento_a12.exportados[CAMINHO_DO_AGENTE]
    with agente.esperando(DISPOSITIVO), pytest.raises(bd.RecusaNoBarramento):
        tratador(":1.666", "RequestConfirmation", (DISPOSITIVO, 1))


@pytest.mark.usefixtures("_trava_e_diario_de_mentira")
def test_pin_e_chave_sao_recusados_e_o_que_so_mostra_passa(
    barramento_a12: bm.BarramentoDeMentira,
) -> None:
    agente = _agente(barramento_a12)
    tratador = barramento_a12.exportados[CAMINHO_DO_AGENTE]
    dono = barramento_a12.DONO_DO_BLUEZ
    with agente.esperando(DISPOSITIVO):
        for metodo in ("RequestPinCode", "RequestPasskey"):
            with pytest.raises(bd.RecusaNoBarramento):
                tratador(dono, metodo, (DISPOSITIVO,))
        assert tratador(dono, "DisplayPasskey", (DISPOSITIVO, 123456, 0)) == ()


@pytest.mark.usefixtures("_trava_e_diario_de_mentira")
def test_o_agente_atende_sem_pedir_a_trava(
    barramento_a12: bm.BarramentoDeMentira, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(diario_do_radio, "PRAZO_DA_TRAVA_S", 0.5)
    agente = _agente(barramento_a12)
    tratador = barramento_a12.exportados[CAMINHO_DO_AGENTE]
    resposta: dict[str, Any] = {}

    def o_bluez_chamando() -> None:
        inicio = time.monotonic()
        try:
            resposta["valor"] = tratador(
                barramento_a12.DONO_DO_BLUEZ, "RequestConfirmation", (DISPOSITIVO, 1)
            )
        except Exception as problema:
            resposta["erro"] = problema
        resposta["segundos"] = time.monotonic() - inicio

    with bd.na_trava(gp.QUEM), agente.esperando(DISPOSITIVO):
        fio = threading.Thread(target=o_bluez_chamando)
        fio.start()
        fio.join(timeout=3)

    assert resposta.get("valor") == (), resposta
    assert resposta["segundos"] < 0.2, "o agente esperou a trava do Pair que o chamou"


@pytest.mark.usefixtures("_trava_e_diario_de_mentira")
def test_ao_sair_o_agente_desregistra(
    vivo: bd.DonoVivo, barramento_a12: bm.BarramentoDeMentira
) -> None:
    vivo.parear(DISPOSITIVO)
    vivo.fechar()
    assert "UnregisterAgent" in barramento_a12.metodos()
    assert barramento_a12.agentes == {} and barramento_a12.exportados == {}


@pytest.mark.usefixtures("_trava_e_diario_de_mentira")
def test_o_bluetoothd_que_reinicia_leva_o_registro_e_o_proximo_parear_registra(
    vivo: bd.DonoVivo, barramento_a12: bm.BarramentoDeMentira
) -> None:
    assert vivo.parear(DISPOSITIVO).feita
    barramento_a12.agentes.clear()
    barramento_a12.emitir(bd.Sinal("dono", dono_novo=""))
    barramento_a12.emitir(bd.Sinal("dono", dono_novo=":1.8"))
    assert bm.esperar(lambda: vivo.caminhos() is not None)

    assert vivo.parear(bm.no_de(bm.OUTRO)).feita
    assert barramento_a12.metodos().count("RegisterAgent") == 2
    assert barramento_a12.o_padrao_atendeu == []


@pytest.mark.usefixtures("_trava_e_diario_de_mentira")
def test_sem_conexao_viva_o_pareamento_fica_com_o_piso() -> None:
    chamadas: list[list[str]] = []

    def executar(argumentos: list[str]) -> str:
        chamadas.append(list(argumentos))
        return ""

    leitor = bd.pelo_executor(executar)
    assert not leitor.atende_o_proprio_pareamento
    assert leitor.parear(DISPOSITIVO).feita
    assert [c[4] for c in chamadas if c[0] != "get-property"] == ["Pair", "Trusted"]


@pytest.mark.usefixtures("_trava_e_diario_de_mentira")
def test_sob_a_suite_o_agente_nao_se_registra_no_sistema() -> None:
    sistema = bm.BarramentoDeMentira(e_do_sistema=True)
    assert not AgenteDePareamento(sistema, lambda: sistema.DONO_DO_BLUEZ).registrar()
    assert sistema.chamadas == [] and sistema.exportados == {}


sem_barramento = pytest.mark.skipif(
    not bm.ha_dbus_daemon(), reason="sem dbus-daemon ou sem Gio nesta máquina"
)


@pytest.mark.usefixtures("_trava_e_diario_de_mentira")
@sem_barramento
def test_pelo_gio_o_pair_e_nosso_e_o_padrao_continua_o_bt_agent(tmp_path: Path) -> None:
    with bm.BluezParticular(tmp_path) as bluez:
        barramento_a12 = bd.BarramentoGio(bluez.endereco)
        assert barramento_a12.abrir(), barramento_a12.erro
        vivo = bd.DonoVivo(barramento_a12)
        try:
            assert vivo.ligar()
            assert vivo.propriedade(DISPOSITIVO, bd.APARELHO, "Paired") is False

            escrita = vivo.parear(DISPOSITIVO)
            assert escrita.feita, escrita

            nosso = barramento_a12.nome_unico()
            assert bluez.agentes[nosso] == (CAMINHO_DO_AGENTE, CAPACIDADE)
            assert bluez.padroes == [bluez.nome_do_bt_agent]
            assert bluez.o_padrao_atendeu == []
            assert bluez.mesa[DISPOSITIVO][bd.APARELHO]["Trusted"] is True
            assert bm.esperar(
                lambda: vivo.propriedade(DISPOSITIVO, bd.APARELHO, "Paired") is True
            )

            outro = bluez.outro_cliente()
            outro.chamar(bd.SERVICO, bm.no_de(bm.OUTRO), bd.APARELHO, "Pair")
            assert bluez.o_padrao_atendeu == [bm.no_de(bm.OUTRO)]
        finally:
            vivo.fechar()
        assert nosso not in bluez.agentes


@pytest.mark.usefixtures("_trava_e_diario_de_mentira")
@sem_barramento
def test_pelo_gio_a_janela_de_busca_e_nossa(tmp_path: Path) -> None:
    with bm.BluezParticular(tmp_path) as bluez:
        barramento_a12 = bd.BarramentoGio(bluez.endereco)
        assert barramento_a12.abrir(), barramento_a12.erro
        vivo = bd.DonoVivo(barramento_a12)
        try:
            assert vivo.ligar()
            janela = gp.JanelaDeBusca(bm.ADAPTADOR, 5, dono=vivo)
            assert janela.pelo_dono
            assert janela.abrir_a_janela() == ""
            assert bluez.dono_da_busca == barramento_a12.nome_unico()
            assert bm.esperar(lambda: vivo.propriedade(bm.HCI, bd.ADAPTADOR, "Discovering"))

            por_endereco = {c.endereco: c for c in janela.candidatos()}
            assert por_endereco[bm.CONTROLE].e_controle
            assert por_endereco[bm.OUTRO].nome == "fone da vizinha"

            assert janela.parear(bm.CONTROLE).estado == gp.ESTADO_PAREOU
            assert bluez.o_padrao_atendeu == []

            janela.fechar()
            assert bluez.dono_da_busca == ""
            assert janela.parear(bm.OUTRO).estado == gp.ESTADO_JANELA_FECHADA
        finally:
            vivo.fechar()


ASSETS = RAIZ / "assets" / "bluez-backport"


CHANGELOG = ASSETS / "debian" / "changelog.hefesto"


R7 = "5.88-0ubuntu0.1~hefesto24.04.7"


_TRAILERS_DE_PESSOA = {"Reported-by", "Signed-off-by", "Reviewed-by", "Tested-by", "Acked-by",
                       "Suggested-by"}


def _baseline() -> dict[str, str]:
    valores: dict[str, str] = {}
    for linha in (ASSETS / "BASELINE").read_text(encoding="utf-8").splitlines():
        if linha and not linha.startswith("#") and "=" in linha:
            chave, valor = linha.split("=", 1)
            valores[chave] = valor
    return valores


def _curto(nome: str) -> str:
    return "-".join(nome.split("-")[:2])


def _do_upstream() -> list[str]:
    return _baseline()["PATCHES_R7"].split()[2:]


def _entrada_r7() -> str:
    texto = CHANGELOG.read_text(encoding="utf-8")
    inicio = texto.index(f"bluez ({R7}) noble;")
    return texto[inicio : texto.index("\n -- ", inicio)]


def test_a_revisao_7_e_o_5_88_com_a_casa_e_o_master_conferido() -> None:
    base = _baseline()
    assert base["REVISAO_ULTIMA"] == "7"
    assert f"{base['VERSAO_BASE']}~hefesto24.04.7" == R7
    assert base["PATCHES_R7"].split()[:2] == base["PATCHES_R6"].split()
    assert base["SHA256_DEVICE_C_R7"] == base["SHA256_DEVICE_C_R6"]
    assert re.fullmatch(r"[0-9a-f]{40}", base["MASTER_CONFERIDO_R7"])
    assert CHANGELOG.read_text(encoding="utf-8").startswith(f"bluez ({R7}) noble;")
    assert "Cobre a segurança da distro até: 5.72-0ubuntu5.8\n" in _entrada_r7() + "\n"


@pytest.mark.parametrize("nome", _do_upstream())
def test_cada_cura_do_master_abre_com_o_commit_e_tem_o_hash(nome: str) -> None:
    commit, sha = _baseline()[f"UPSTREAM_{_curto(nome)}"].split()
    arquivo = ASSETS / "patches" / nome
    assert arquivo.read_text(encoding="utf-8").startswith(f"From {commit} ")
    assert hashlib.sha256(arquivo.read_bytes()).hexdigest() == sha


def test_a_leva_do_upstream_e_a_serie_na_ordem() -> None:
    leva = re.search(r"Leva do upstream: (.+)\n", _entrada_r7() + "\n")
    assert leva, _entrada_r7()
    commits = [_baseline()[f"UPSTREAM_{_curto(n)}"].split()[0] for n in _do_upstream()]
    curtos = leva.group(1).split()
    assert len(curtos) == len(commits) == 27
    for curto, inteiro in zip(curtos, commits, strict=True):
        assert inteiro.startswith(curto), (curto, inteiro)


@pytest.mark.parametrize("nome", _do_upstream())
def test_a_mensagem_so_leva_trailer_de_pessoa_e_o_diff_nao_toca_o_input(nome: str) -> None:
    texto = (ASSETS / "patches" / nome).read_text(encoding="utf-8")
    mensagem, diff = texto.split("\n---\n", 1)
    trailers = set(re.findall(r"^([A-Z][A-Za-z]*(?:-[a-z]+)*-by):", mensagem, re.M))
    assert trailers <= _TRAILERS_DE_PESSOA, (nome, trailers - _TRAILERS_DE_PESSOA)
    tocados = re.findall(r"^diff --git a/(\S+) ", diff, re.M)
    assert tocados and not any(t.startswith("profiles/input/") for t in tocados), tocados


CLONE = "E4:17:D8:00:00:01"


class _LeitorA14:
    def __init__(self, transporte: Any) -> None:
        self.conType = transporte
        self._pinned_path = b"/dev/hidraw-teste"


def _calar(monkeypatch: pytest.MonkeyPatch, transporte: Any, segundos: float) -> float | None:
    atrasos = ae.AtrasosDaEntrada()
    agora = [100.0]
    monkeypatch.setattr(be, "ATRASOS", atrasos)
    monkeypatch.setattr(be, "uniq_do_hidraw", lambda _caminho: CONTROLE_1_A3)
    monkeypatch.setattr(bp.time, "monotonic", lambda: agora[0])
    leitor = _LeitorA14(transporte)
    be._o_buraco_da_volta(leitor, [])
    agora[0] += segundos
    be._o_buraco_da_volta(leitor, [])
    return atrasos.ultimo(CONTROLE_1_A3)


def test_o_atraso_pelo_radio_se_sabe_enquanto_o_controle_ainda_esta_calado(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert _calar(monkeypatch, bp.ConnectionType.BT, 0.06) == pytest.approx(100.06)
    assert _calar(monkeypatch, bp.ConnectionType.BT, 0.02) is None
    assert _calar(monkeypatch, bp.ConnectionType.USB, 0.06) is None


class _Mesa:
    def __init__(self) -> None:
        self.relogio, self.registro = _Relogio(), _Diario()
        self.atrasos = ae.AtrasosDaEntrada()
        self.governador = gov.GovernadorDoRadio(
            n_max=2,
            adaptador_de=lambda _uniq: ADAPTADOR_A_A3,
            registrar=self.registro,
            relogio=self.relogio,
            ultimo_atraso=self.atrasos.ultimo,
        )
        self.vagas = {u: self.pedir(u) for u in (CONTROLE_1_A3, CONTROLE_2_A3)}

    def pedir(self, uniq: str) -> Any:
        vaga = self.governador.pedir_vaga(uniq, "som")
        assert isinstance(vaga, gov.Vaga)
        vaga.subiu("som")
        return vaga

    def passar(self, segundos: float) -> None:
        self.relogio.agora += segundos
        self.governador.tique()


def test_o_controle_que_atrasa_cala_a_propria_ponte_e_volta_quando_a_entrada_fica_em_dia() -> None:
    mesa = _Mesa()
    mesa.passar(0.25)
    assert not any(v.cedendo for v in mesa.vagas.values())

    mesa.atrasos.anotar(CONTROLE_1_A3, mesa.relogio.agora)
    mesa.passar(0.25)
    mesa.passar(0.25)
    assert mesa.vagas[CONTROLE_1_A3].cedendo is True
    assert mesa.vagas[CONTROLE_2_A3].cedendo is False, "o vizinho em dia calou junto"
    assert mesa.vagas[CONTROLE_1_A3]._cedendo_pela_fila is False

    mesa.passar(gov.ENTRADA_EM_DIA_SOLTA_A_PAUSA_S)
    assert mesa.vagas[CONTROLE_1_A3].cedendo is False
    for borda in (gov.PAUSADA_PELA_ENTRADA, gov.VOLTOU_DA_ENTRADA):
        assert [e["controle"] for e in mesa.registro.de(borda)] == [CONTROLE_1_A3]


def test_a_ponte_que_sobe_com_a_entrada_atrasada_nasce_calada() -> None:
    mesa = _Mesa()
    mesa.vagas[CONTROLE_1_A3].soltar("sem som")
    mesa.atrasos.anotar(CONTROLE_1_A3, mesa.relogio.agora)
    assert mesa.pedir(CONTROLE_1_A3).cedendo is True


def _fakes(tmp: Path, modalias: str, mac: str, nome: str = "") -> dict[str, str]:
    pasta = tmp / "fakes"
    pasta.mkdir()
    (tmp / "bt").mkdir()
    (tmp / "sys" / "hci0").mkdir(parents=True)
    no = f"/org/bluez/hci0/dev_{mac.replace(':', '_')}"
    corpos = {
        "id": "echo 0",
        "hciconfig": 'echo "Link policy: RSWITCH HOLD SNIFF PARK"',
        "hcitool": f"""
if [[ $# -eq 2 ]]; then echo "Link policy settings: $(cat '{tmp}/politica')"; exit 0; fi
printf '%s\\n' "$*" >> '{tmp}/pedidos'; printf '%s\\n' "$3" > '{tmp}/politica'""",
        "busctl": f"""
case "$1 $5" in
  "tree "*) printf '%s\\n' /org/bluez/hci0 '{no}' ;;
  *" Connected") echo "b true" ;;
  *" Modalias") echo 's "{modalias}"' ;;
  *" Name") [[ -n "{nome}" ]] && echo 's "{nome}"' ;;
  *" Address") echo 's "{ADAPTADOR_A_A3.upper()}"' ;;
  "set-property "*) printf '%s\\n' "$7" >> '{tmp}/apelidos' ;;
  *" Alias") echo 's "Controle da sala"' ;;
esac""",
    }
    for nome, corpo in corpos.items():
        alvo = pasta / nome
        alvo.write_text(f"#!/usr/bin/env bash\n{corpo}\n", encoding="utf-8")
        alvo.chmod(alvo.stat().st_mode | stat.S_IXUSR)
    (tmp / "politica").write_text("RSWITCH HOLD SNIFF PARK\n", encoding="utf-8")
    return {
        **os.environ,
        "PATH": f"{pasta}:{os.environ['PATH']}",
        "HEFESTO_SYS_BLUETOOTH": str(tmp / "sys"),
        "HEFESTO_BT_LIB": str(tmp / "bt"),
        "HEFESTO_BT_LOG_DEST": "none",
    }


def _pedidos(tmp: Path) -> list[str]:
    arquivo = tmp / "pedidos"
    return arquivo.read_text(encoding="utf-8").splitlines() if arquivo.exists() else []


@pytest.mark.parametrize("modalias", ["usb:v054Cp0CE6d0100", "usb:v054Cp0DF2d0100"])
def test_o_vigia_tira_o_dualsense_da_economia_uma_vez_so(tmp_path: Path, modalias: str) -> None:
    ambiente = _fakes(tmp_path, modalias, CONTROLE_1_A3.upper())
    for _ in range(2):
        subprocess.run(
            ["bash", str(RAIZ / "scripts" / "bt_active_mode.sh"), "--quiet"],
            env=ambiente, check=True, timeout=30,
        )
    assert _pedidos(tmp_path) == [f"lp {CONTROLE_1_A3.upper()} RSWITCH"]


TODOS_OS_MODOS = "<role switch> <hold mode> <sniff mode> <park state>"
MODOS_DO_INTERNO = "<encryption> <role switch> <sniff mode> <sniff subrating>"


@pytest.mark.parametrize("quem", ["vigia", "desinstalar"])
@pytest.mark.parametrize(
    ("diz", "aceita", "sozinho", "termina", "falha"),
    [
        (MODOS_DO_INTERNO, "rswitch sniff", "", "RSWITCH SNIFF", 0),
        (TODOS_OS_MODOS, "rswitch hold sniff park", "", "RSWITCH HOLD SNIFF PARK", 0),
        ("", "rswitch sniff", "", "RSWITCH SNIFF", 0),
        (MODOS_DO_INTERNO, "", "RSWITCH SNIFF", "RSWITCH SNIFF", 0),
        (MODOS_DO_INTERNO, "", "", "RSWITCH", 1),
        ("<role switch>", "rswitch", "", "RSWITCH", 0),
    ],
    ids=["interno", "completo", "sem-leitura", "o-kernel-ligou-antes", "recusa-de-verdade", "sem-sniff"],
)
def test_o_sniff_se_pede_so_com_os_modos_que_o_adaptador_tem(
    tmp_path: Path, diz: str, aceita: str, sozinho: str, termina: str, falha: int, quem: str
) -> None:
    ambiente = _fakes(tmp_path, "", CONTROLE_1_A3.upper())
    diario, lp = tmp_path / "diario", tmp_path / "lp"
    diario.touch()
    lp.write_text("RSWITCH", encoding="utf-8")
    (tmp_path / "fakes" / "hciconfig").write_text(f"""#!/usr/bin/env bash
case "$2 $#" in
  "features 2") printf '%s' "{diz}" ;;
  "lp 2") echo "Link policy: $(cat '{lp}')" ;;
  "lp 3") [[ -z "{sozinho}" ]] || printf '%s' "{sozinho}" > '{lp}'
    for m in ${{3//,/ }}; do [[ " {aceita} " == *" $m "* ]] || exit 1; done
    m="${{3^^}}"; printf '%s' "${{m//,/ }}" > '{lp}' ;;
esac
""", encoding="utf-8")
    ambiente["HEFESTO_BT_LOG_DEST"] = str(diario)
    roteiro = f"bash '{RAIZ}/scripts/bt_active_mode.sh' --quiet"
    if quem == "desinstalar":
        texto = (RAIZ / "uninstall.sh").read_text(encoding="utf-8")
        inicio = texto.index("        if command -v hciconfig", texto.index("_texto_do_adaptador() {"))
        bloco = texto[inicio:texto.index("\n        fi\n", inicio) + 12]
        roteiro = f"ROOT_DIR='{RAIZ}'; _hci=hci0; sudo() {{ \"$@\"; }}\n{bloco}"
    subprocess.run(["bash", "-c", roteiro], env=ambiente, check=True, timeout=30)
    assert lp.read_text(encoding="utf-8") == termina
    assert diario.read_text(encoding="utf-8").count("falha ao devolver o SNIFF") == falha


@pytest.mark.parametrize(
    ("mac", "nome", "pede"),
    [(CONTROLE_1_A3.upper(), "Pro Controller", True), (CONTROLE_1_A3.upper(), "", True), (CLONE, "Pro Controller", False)],
    ids=["pro", "pro-so-no-arquivo", "sn30"],
)
def test_o_vigia_reconhece_o_controle_rebatizado_pelo_nome_de_fabrica(
    tmp_path: Path, mac: str, nome: str, pede: bool
) -> None:
    ambiente = _fakes(tmp_path, "usb:v057Ep2009d0100", mac, nome)
    pasta = tmp_path / "bt" / ADAPTADOR_A_A3.upper() / mac
    pasta.mkdir(parents=True)
    (pasta / "info").write_text(f"Name={'' if nome else 'Pro Controller'}\n", encoding="utf-8")
    _borda(tmp_path, ambiente, "--quiet")
    assert _pedidos(tmp_path) == ([f"lp {mac} RSWITCH"] if pede else [])
    assert (tmp_path / "apelidos").read_text(encoding="utf-8") == "Nintendo Controle da sala\n"


@pytest.mark.parametrize(
    ("mac", "hid_id", "pede"),
    [
        (CONTROLE_1_A3.upper(), "0005:0000054C:00000CE6", True),
        (CONTROLE_1_A3.upper(), "0005:0000054C:00000DF2", True),
        (CONTROLE_1_A3.upper(), "0005:0000054C:000009CC", False),
        (CLONE, "0005:0000057E:00002009", False),
    ],
)
def test_na_conexao_so_o_dualsense_sai_da_economia(
    tmp_path: Path, mac: str, hid_id: str, pede: bool
) -> None:
    ambiente = {**_fakes(tmp_path, "", mac), "HID_ID": hid_id, "HID_NAME": "Controle da sala"}
    subprocess.run(
        ["bash", str(RAIZ / "scripts" / "bt_nosniff_now.sh"), mac],
        env=ambiente, check=True, timeout=30,
    )
    assert _pedidos(tmp_path) == ([f"lp {mac} RSWITCH"] if pede else [])


def _do_pro_deste_ensaio() -> str:
    from hefesto_dualsense4unix.core import linhagem_nintendo

    oui = linhagem_nintendo.OUI_PRO_DESTE_ENSAIO
    return f"{oui[0:2]}:{oui[2:4]}:{oui[4:6]}:00:00:01".upper()


@pytest.mark.parametrize(
    ("mac", "pede"), [(_do_pro_deste_ensaio(), True), (CLONE, False)], ids=["pro", "sn30"]
)
def test_o_pro_sai_do_sniff_e_o_clone_fica_nele_pela_faixa_do_radio(
    tmp_path: Path, mac: str, pede: bool
) -> None:
    ambiente = {**_fakes(tmp_path, "", mac), "HID_ID": "0005:0000057E:00002009"}
    subprocess.run(
        ["bash", str(RAIZ / "scripts" / "bt_nosniff_now.sh"), mac, "Pro Controller"],
        env=ambiente, check=True, timeout=30,
    )
    assert _pedidos(tmp_path) == ([f"lp {mac} RSWITCH"] if pede else []), "plataforma.sniff"


def test_a_regra_do_udev_pede_fora_da_cerca_que_barra_o_bluetooth(tmp_path: Path) -> None:
    mac = CONTROLE_1_A3.upper()
    ambiente = {
        **_fakes(tmp_path, "", mac),
        "HID_ID": "0005:0000054C:00000CE6",
        "HID_NAME": "Controle da sala",
        "DEVPATH": "/devices/virtual/misc/uhid/0005:054C:0CE6.0006",
        "NA_CERCA": "1",
    }
    pasta = Path(ambiente["PATH"].split(":")[0])
    hcitool = pasta / "hcitool"
    hcitool.write_text(
        hcitool.read_text(encoding="utf-8").replace(
            "\n", '\n[[ -n "${NA_CERCA:-}" ]] && { echo "Not connected." >&2; exit 1; }\n', 1
        ),
        encoding="utf-8",
    )
    gerente = pasta / "systemd-run"
    gerente.write_text(
        """#!/usr/bin/env bash
unset NA_CERCA HID_ID HID_NAME DEVPATH
while [[ "$1" == --* ]]; do
    [[ "$1" == --setenv=* ]] && export "${1#--setenv=}"
    shift
done
exec "$@"
""",
        encoding="utf-8",
    )
    gerente.chmod(0o755)
    subprocess.run(
        ["bash", str(RAIZ / "scripts" / "bt_nosniff_now.sh"), mac],
        env=ambiente, check=True, timeout=30,
    )
    assert _pedidos(tmp_path) == [f"lp {mac} RSWITCH"]


BARROT, REALTEK = "33FA:0010", "0BDA:8771"


APARELHO_LE = "02:FE:00:00:00:01"


GAMEPAD = 0x002508


def _endereco(indice: int) -> str:
    return f"{ADAPTADOR_A_A3.upper()[:-2]}{0xA1 + indice:02X}"


def _radio_le(
    tmp: Path,
    *,
    usb: str = BARROT,
    le: str = "on",
    con: list[str],
    outros: tuple[tuple[str, list[str]], ...] = (),
    classes: dict[str, int] | None = None,
) -> dict[str, str]:
    pasta = tmp / "fakes"
    pasta.mkdir()
    (tmp / "bt").mkdir()
    (tmp / "classe").mkdir()
    (tmp / "uid").write_text("0\n", encoding="utf-8")
    for indice, (usb_do_hci, le_do_hci, con_do_hci) in enumerate(
        [(usb, le, con), *((u, "on", c) for u, c in outros)]
    ):
        porta = f"1-{4 + indice}"
        interface = tmp / "usb" / porta / f"{porta}:1.0"
        interface.mkdir(parents=True)
        (tmp / "sys" / f"hci{indice}").mkdir(parents=True)
        (tmp / "sys" / f"hci{indice}" / "device").symlink_to(interface)
        vid, pid = usb_do_hci.split(":")
        (tmp / "sys" / f"hci{indice}" / "device" / "modalias").write_text(
            f"usb:v{vid}p{pid}d0100dcE0\n", encoding="utf-8")
        (tmp / f"le-{indice}").write_text(f"{le_do_hci}\n", encoding="utf-8")
        (tmp / f"con-{indice}").write_text("".join(f"{linha}\n" for linha in con_do_hci), encoding="utf-8")
        (tmp / f"addr-{indice}").write_text(f"{_endereco(indice)}\n", encoding="utf-8")
    for mac, classe in ({CONTROLE_1_A3.upper(): GAMEPAD, CONTROLE_2_A3.upper(): GAMEPAD} if classes is None
                        else classes).items():
        (tmp / "classe" / mac).write_text(f"{classe}\n", encoding="utf-8")
    corpos = {
        "id": f"cat '{tmp}/uid'",
        "hciconfig": 'echo "Link policy: RSWITCH HOLD SNIFF PARK"',
        "hcitool": "exit 0",
        "journalctl": f"""
[[ -e '{tmp}/sem-journal' ]] && exit 1
if [[ " $* " == *" short-unix "* ]]; then cat '{tmp}/kernel' 2>/dev/null
else sed -E 's/^[0-9.]+ [^ ]+ kernel: //' '{tmp}/kernel' 2>/dev/null; fi
exit 0""",
        "dmesg": f"""
[[ -e '{tmp}/sem-journal' ]] || exit 0
LC_ALL=C awk -v subida="$(cut -d' ' -f1 /proc/uptime)" -v agora="$(date +%s.%N)" '
  $1 ~ /^[0-9.]+$/ {{ t = $1; sub(/^[^ ]+ [^ ]+ kernel: /, ""); printf "[%12.6f] %s\\n", subida - (agora - t), $0 }}
' '{tmp}/kernel' 2>/dev/null""",
        "busctl": f"""
case "$1" in
  status) exit 0 ;;
  tree) printf '/org/bluez/%s\\n' $(ls '{tmp}/sys') ;;
  get-property)
    f='{tmp}/bluez-addr-'"${{3##*/hci}}"
    [[ "$5" == Address && -f "$f" ]] && {{ printf '{{"type":"s","data":"%s"}}\\n' "$(cat "$f")"; exit 0; }}
    [[ "$5" == Class && "$3" =~ ^/org/bluez/hci[0-9]+/dev_ ]] || exit 0
    m="${{3##*/dev_}}"; f='{tmp}/classe/'"${{m//_/:}}"
    [[ -f "$f" ]] && echo "u $(cat "$f")" ;;
esac""",
        "btmgmt": f"""
i=0; [[ "$1" == --index ]] && {{ i="$2"; shift 2; }}
[[ -f '{tmp}/addr-'$i ]] || exit 1
case "$1" in
  info)
    ajuste=""; [[ "$(cat '{tmp}/le-'$i)" == on ]] && ajuste="le "
    end="$(cat '{tmp}/addr-'$i)"; n="$(cat '{tmp}/sem-addr-'$i 2>/dev/null || echo 0)"
    [[ "$n" -gt 0 ]] && {{ echo $((n - 1)) > '{tmp}/sem-addr-'$i; end=00:00:00:00:00:00; }}
    printf 'hci%s:\\tPrimary controller\\n\\taddr %s version 13 manufacturer 93\\n' "$i" "$end"
    printf '\\tcurrent settings: powered bondable ssp br/edr %ssecure-conn\\n' "$ajuste" ;;
  con) cat '{tmp}/con-'$i ;;
  le) printf 'hci%s le %s\\n' "$i" "$2" >> '{tmp}/pedidos'; printf '%s\\n' "$2" > '{tmp}/le-'$i ;;
esac""",
        "systemd-run": """
while [[ "$1" == --* ]]; do
    [[ "$1" == --setenv=* ]] && export "${1#--setenv=}"
    shift
done
unset DEVPATH HID_ID HID_NAME HID_PHYS HID_UNIQ
exec "$@"
""",
    }
    for nome, corpo in corpos.items():
        alvo = pasta / nome
        alvo.write_text(f"#!/usr/bin/env bash\n{corpo}\n", encoding="utf-8")
        alvo.chmod(alvo.stat().st_mode | stat.S_IXUSR)
    return {
        **os.environ,
        "PATH": f"{pasta}:{os.environ['PATH']}",
        "HEFESTO_SYS_BLUETOOTH": str(tmp / "sys"),
        "HEFESTO_BT_LIB": str(tmp / "bt"),
        "HEFESTO_LE_MARCAS": str(tmp / "marcas"),
        "HEFESTO_LE_APRENDIDOS": str(tmp / "aprendidos.tsv"),
        "HEFESTO_LE_SAIDAS": str(tmp / "saidas.tsv"),
        "HEFESTO_BT_LOG_DEST": str(tmp / "diario"),
    }


def _borda(tmp: Path, ambiente: dict[str, str], *args: str, con: list[str] | None = None) -> None:
    if con is not None:
        (tmp / "con-0").write_text("".join(f"{linha}\n" for linha in con), encoding="utf-8")
    subprocess.run(
        ["bash", str(RAIZ / "scripts" / "bt_active_mode.sh"), *args],
        env=ambiente, check=True, timeout=30,
    )


def _marcas(tmp: Path) -> list[str]:
    pasta = tmp / "marcas"
    return sorted(p.name for p in pasta.iterdir() if not p.name.startswith(".")) if pasta.exists() else []


CONTROLE_NO_RADIO = f"{CONTROLE_1_A3.upper()} type BR/EDR"


OUTRO_CONTROLE_NO_RADIO = f"{CONTROLE_2_A3.upper()} type BR/EDR"


MARCA_DO_FRAGIL = _endereco(0).replace(":", "")


def test_o_controle_no_adaptador_que_trava_na_busca_le_desliga_o_le_e_o_ultimo_que_sai_o_devolve(
    tmp_path: Path,
) -> None:
    ambiente = _radio_le(tmp_path, con=[CONTROLE_NO_RADIO])
    na_borda = {**ambiente, "DEVPATH": "/devices/virtual/misc/uhid/0005:054C:0CE6.0006"}
    _borda(tmp_path, na_borda, "--so-le", "add", CONTROLE_1_A3)
    assert _pedidos(tmp_path) == ["hci0 le off"]
    assert _marcas(tmp_path) == [MARCA_DO_FRAGIL]
    _borda(tmp_path, ambiente, "--quiet")
    assert _pedidos(tmp_path) == ["hci0 le off"]
    _borda(tmp_path, na_borda, "--so-le", "remove", CONTROLE_1_A3)
    assert _pedidos(tmp_path) == ["hci0 le off", "hci0 le on"]
    assert _marcas(tmp_path) == []


def test_a_vigia_sozinha_desliga_e_devolve_o_le_quando_a_borda_se_perdeu(tmp_path: Path) -> None:
    ambiente = _radio_le(tmp_path, con=[CONTROLE_NO_RADIO])
    _borda(tmp_path, ambiente, "--quiet")
    assert _pedidos(tmp_path) == ["hci0 le off"]
    assert _marcas(tmp_path) == [MARCA_DO_FRAGIL]
    _borda(tmp_path, ambiente, "--quiet", con=[])
    assert _pedidos(tmp_path) == ["hci0 le off", "hci0 le on"]
    assert _marcas(tmp_path) == []


def test_so_o_adaptador_da_lista_perde_o_le_e_so_quando_o_ultimo_controle_sai(tmp_path: Path) -> None:
    ambiente = _radio_le(
        tmp_path, con=[CONTROLE_NO_RADIO, OUTRO_CONTROLE_NO_RADIO],
        outros=((REALTEK, [f"{CLONE} type BR/EDR"]),),
        classes={CONTROLE_1_A3.upper(): GAMEPAD, CONTROLE_2_A3.upper(): GAMEPAD, CLONE: GAMEPAD},
    )
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_1_A3)
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_2_A3)
    _borda(tmp_path, ambiente, "--quiet")
    assert _pedidos(tmp_path) == ["hci0 le off"]
    _borda(tmp_path, ambiente, "--so-le", "remove", CONTROLE_1_A3)
    assert _pedidos(tmp_path) == ["hci0 le off"]
    _borda(tmp_path, ambiente, "--so-le", "remove", CONTROLE_2_A3, con=[OUTRO_CONTROLE_NO_RADIO])
    assert _pedidos(tmp_path) == ["hci0 le off", "hci0 le on"]
    assert _marcas(tmp_path) == []


def test_o_le_desligado_pelo_hefesto_volta_no_desinstalar(tmp_path: Path) -> None:
    ambiente = _radio_le(tmp_path, con=[CONTROLE_NO_RADIO])
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_1_A3)
    _borda(tmp_path, ambiente, "--devolver-le")
    assert _pedidos(tmp_path) == ["hci0 le off", "hci0 le on"]
    assert not (tmp_path / "marcas").exists()


INICIO_DA_DEVOLUCAO = "    if [[ -f /usr/local/lib/hefesto-dualsense4unix/bt_active_mode.sh ]]; then\n"


FIM_DA_DEVOLUCAO = "/usr/local/lib/hefesto-dualsense4unix/bt_rebind_orphans.sh 2>/dev/null || true\n"


def test_o_desinstalar_devolve_o_le_antes_de_tirar_o_script(tmp_path: Path) -> None:
    ambiente = _radio_le(tmp_path, con=[CONTROLE_NO_RADIO])
    lib, varlib = tmp_path / "lib", tmp_path / "varlib"
    lib.mkdir()
    (lib / "bt_active_mode.sh").write_bytes((RAIZ / "scripts" / "bt_active_mode.sh").read_bytes())
    ambiente["HEFESTO_LE_MARCAS"] = str(varlib / "le-desligado")
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_1_A3)
    assert (varlib / "le-desligado" / MARCA_DO_FRAGIL).exists()
    texto = (RAIZ / "uninstall.sh").read_text(encoding="utf-8")
    inicio = texto.index(INICIO_DA_DEVOLUCAO)
    bloco = texto[inicio:texto.index(FIM_DA_DEVOLUCAO, inicio) + len(FIM_DA_DEVOLUCAO)]
    bloco = bloco.replace("/usr/local/lib/hefesto-dualsense4unix", str(lib)).replace(
        "/var/lib/hefesto-dualsense4unix", str(varlib))
    for _ in range(2):
        (varlib / "trava-na-busca-le.tsv").write_text("33fa:0010\tsemente\n", encoding="utf-8")
        subprocess.run(["bash", "-c", 'sudo() { "$@"; }\n' + bloco], env=ambiente, check=True, timeout=30)
        assert _pedidos(tmp_path) == ["hci0 le off", "hci0 le on"]
        assert not (varlib / "le-desligado").exists()
        assert not (varlib / "trava-na-busca-le.tsv").exists()
        assert not (lib / "bt_active_mode.sh").exists()
        (varlib / "le-desligado").mkdir(parents=True)
        (varlib / "le-desligado" / MARCA_DO_FRAGIL).touch()


@pytest.mark.parametrize(
    ("usb", "le", "con", "no_diario"),
    [
        (REALTEK, "on", [CONTROLE_NO_RADIO], ""),
        (BARROT, "on", [CONTROLE_NO_RADIO, f"{APARELHO_LE} type LE Random"], "aparelho LE ligado"),
        (BARROT, "off", [CONTROLE_NO_RADIO], ""),
        (BARROT, "on", [f"{CLONE} type BR/EDR"], ""),
    ],
    ids=["fora-da-lista", "com-aparelho-le", "le-desligado-por-quem-usa", "sem-controle"],
)
def test_o_le_fica_como_esta_quando_nao_e_o_hefesto_que_o_desligaria(
    tmp_path: Path, usb: str, le: str, con: list[str], no_diario: str
) -> None:
    ambiente = _radio_le(tmp_path, usb=usb, le=le, con=con)
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_1_A3)
    _borda(tmp_path, ambiente, "--quiet")
    _borda(tmp_path, ambiente, "--so-le", "remove", CONTROLE_1_A3, con=[])
    assert _pedidos(tmp_path) == []
    assert _marcas(tmp_path) == []
    diario = tmp_path / "diario"
    texto = diario.read_text(encoding="utf-8") if diario.exists() else ""
    assert no_diario in texto
    assert texto.count("NÃO desliguei") == (1 if no_diario else 0)


@pytest.mark.parametrize("onde", ["bluez", "pareamento"])
@pytest.mark.parametrize("classe", ["0x002508", "0x002504", "0x240404", "0x002540", "0x002580", "0x0025C8"])
def test_o_root_conta_como_controle_a_mesma_classe_que_o_esquecer(
    tmp_path: Path, onde: str, classe: str
) -> None:
    from hefesto_dualsense4unix.utils.memoria_dos_controles import e_controle_pelo_info

    info = f"[General]\nClass={classe}\n"
    ambiente = _radio_le(tmp_path, con=[CONTROLE_NO_RADIO],
                         classes={CONTROLE_1_A3.upper(): int(classe, 16)} if onde == "bluez" else {})
    if onde == "pareamento":
        pasta = tmp_path / "bt" / _endereco(0) / CONTROLE_1_A3.upper()
        pasta.mkdir(parents=True)
        (pasta / "info").write_text(info, encoding="utf-8")
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_1_A3)
    assert _pedidos(tmp_path) == (["hci0 le off"] if e_controle_pelo_info(info) else [])


INICIO_DO_DOCTOR = '    local _linha_le _ativo=""\n'


FIM_DO_DOCTOR = "    local _hci _lp _alias"


def test_o_doctor_mostra_o_le_do_adaptador_da_lista_sem_pedir_root(tmp_path: Path) -> None:
    ambiente = _radio_le(tmp_path, con=[CONTROLE_NO_RADIO], outros=((REALTEK, []),))
    (tmp_path / "uid").write_text("1000\n", encoding="utf-8")
    texto = (RAIZ / "scripts" / "doctor.sh").read_text(encoding="utf-8")
    inicio = texto.index(INICIO_DO_DOCTOR)
    trecho = texto[inicio:texto.index(FIM_DO_DOCTOR, inicio)].replace(
        "/usr/local/lib/hefesto-dualsense4unix", str(tmp_path / "nada"))
    roteiro = f"info() {{ printf 'INFO %s\\n' \"$*\"; }}\nROOT_DIR='{RAIZ}'\nf() {{\n{trecho}}}\nf\n"

    def linhas() -> list[str]:
        saida = subprocess.run(["bash", "-c", roteiro], env=ambiente, check=True, timeout=30,
                               capture_output=True, text=True).stdout
        return saida.splitlines()

    lista = (f"INFO adaptadores que travam na busca LE: 33fa:0010 (semente); desaprender: sudo bash "
             f"{RAIZ / 'scripts' / 'bt_active_mode.sh'} --desaprender-le <vendor:product>")
    assert linhas() == [lista, "INFO hci0 tem o firmware que trava na busca LE: LE ligado (sai quando um controle entra nele)"]
    (tmp_path / "le-0").write_text("off\n", encoding="utf-8")
    assert linhas() == [lista,
        "INFO hci0 tem o firmware que trava na busca LE: LE desligado (a busca LE de outro programa não o derruba)"]
    (tmp_path / "aprendidos.tsv").write_text("33fa:0010\tsemente\n0bda:8771\taprendido em 2026-12-15\n",
                                             encoding="utf-8")
    assert linhas()[0].startswith(
        "INFO adaptadores que travam na busca LE: 33fa:0010 (semente), 0bda:8771 (aprendido em 2026-12-15);")
    assert linhas()[2] == "INFO hci1 tem o firmware que trava na busca LE: LE ligado (sai quando um controle entra nele)"
    (tmp_path / "aprendidos.tsv").chmod(0)
    assert linhas() == [
        "INFO adaptadores que travam na busca LE: a lista não se leu sem root; veja com: sudo bash "
        f"{RAIZ / 'scripts' / 'bt_active_mode.sh'} --estado-le"]
    (tmp_path / "aprendidos.tsv").unlink()
    assert _pedidos(tmp_path) == []
    shutil.rmtree(tmp_path / "sys")
    for addr in tmp_path.glob("addr-*"):
        addr.unlink()
    assert linhas() == []
    assert not (tmp_path / "diario").exists()


def _a_regra_roda(evento: dict[str, str]) -> list[str] | None:
    regra = (RAIZ / "assets" / "82-nintendo-pro-nosniff.rules").read_text(encoding="utf-8")
    for linha in regra.splitlines():
        if "RUN+=" not in linha or "GOTO" in linha:
            continue
        chaves = [c for c in re.findall(r'(\w+(?:\{\w+\})?)(==|!=)"([^"]*)"', linha) if c[0] != "TEST"]
        casa = all(
            any(fnmatch.fnmatchcase(evento.get(chave, ""), alt) for alt in valor.split("|")) == (op == "==")
            for chave, op, valor in chaves
        )
        if chaves and casa:
            comando = re.search(r'RUN\+="([^"]*)"', linha)
            assert comando is not None
            texto = re.sub(r"\$env\{(\w+)\}", lambda m: evento.get(f"ENV{{{m.group(1)}}}", ""), comando.group(1))
            texto = texto.replace("$kernel", evento.get("KERNEL", ""))
            partes = texto.split()
            partes[0] = str(RAIZ / "scripts" / Path(partes[0]).name)
            return ["bash", *partes]
    return None


def test_a_regra_do_udev_concilia_o_le_quando_um_controle_entra_ou_sai_pelo_radio(tmp_path: Path) -> None:
    ambiente = _radio_le(tmp_path, con=[CONTROLE_NO_RADIO])
    for acao, pedidos in (("add", ["hci0 le off"]), ("remove", ["hci0 le off", "hci0 le on"])):
        evento = {
            "ACTION": acao,
            "SUBSYSTEM": "hid",
            "ENV{ACTION}": acao,
            "ENV{HID_ID}": "0005:0000054C:00000CE6",
            "ENV{HID_UNIQ}": CONTROLE_1_A3,
        }
        comando = _a_regra_roda(evento)
        assert comando is not None
        subprocess.run(comando, env=ambiente, check=True, timeout=30)
        assert _pedidos(tmp_path) == pedidos
    pelo_cabo = {"ACTION": "add", "SUBSYSTEM": "hid", "ENV{HID_ID}": "0003:0000054C:00000CE6", "ENV{HID_UNIQ}": CONTROLE_1_A3}
    assert _a_regra_roda(pelo_cabo) is None


TRAVOU = "Bluetooth: hci0: command 0x2041 tx timeout"


SEM_CODIGO = "Bluetooth: hci0: command tx timeout"


SAIU_DO_USB = "usb 1-4: USB disconnect, device number 26"


VOLTOU_AO_USB = "usb 1-4: new full-speed USB device number 27 using xhci_hcd"


ACHOU_NO_USB = "usb 1-4: New USB device found, idVendor=33fa, idProduct=0010"


DIARIO_DAS_0918 = ((0.0, TRAVOU), (2.0, SAIU_DO_USB), (2.4, VOLTOU_AO_USB), (2.9, ACHOU_NO_USB))


DIARIO_DAS_1123 = ((0.0, SEM_CODIGO), (2.0, SAIU_DO_USB), (2.4, VOLTOU_AO_USB), (2.9, ACHOU_NO_USB))


DIARIO_DAS_1221 = ((2.0, SAIU_DO_USB), (2.3, VOLTOU_AO_USB), (3.0, ACHOU_NO_USB))


def _hidp(porta: str = "1-4") -> str:
    return (f"/devices/pci0000:00/0000:00:14.0/usb1/{porta}/{porta}:1.0/bluetooth/hci0/hci0:3585/"
            "0005:054C:0CE6.0007")


def _no_kernel(tmp: Path, diario: tuple[tuple[float | None, str], ...]) -> None:
    base = time.time() - 15
    (tmp / "kernel").write_text("".join(
        f"{texto}\n" if quando is None else f"{base + quando:.6f} maquina kernel: {texto}\n"
        for quando, texto in diario), encoding="utf-8")


def _controle_saiu(tmp: Path, ambiente: dict[str, str], porta: str = "1-4", mac: str = CONTROLE_1_A3) -> None:
    _borda(tmp, {**ambiente, "DEVPATH": _hidp(porta)}, "--so-le", "remove", mac)


def _aprendidos(tmp: Path) -> list[str]:
    arquivo = tmp / "aprendidos.tsv"
    if not arquivo.exists():
        return []
    return [" ".join([linha.split("\t")[0], linha.split("\t")[1].split()[0]])
            for linha in arquivo.read_text(encoding="utf-8").splitlines()]


APRENDI = "aprendi: o adaptador USB 33fa:0010 (hci0)"


SOZINHO = "aprendi: o adaptador USB 33fa:0010 (hci0) se reiniciou sozinho na porta 1-4 em {} s com um controle clássico nele, {}"


SEM_CONTROLE = "não aprendi, a porta 1-4 se reiniciou sozinha em 0.3 s sem controle clássico no adaptador"


@pytest.mark.parametrize(
    ("kernel", "saiu", "decisao"),
    [
        (DIARIO_DAS_0918, ("1-4", CONTROLE_1_A3), SOZINHO.format("0.4", "depois do timeout da busca LE")),
        (DIARIO_DAS_1123, ("1-4", CONTROLE_1_A3), SOZINHO.format("0.4", "depois do timeout da busca LE")),
        (DIARIO_DAS_1221, ("1-4", CONTROLE_1_A3), SOZINHO.format("0.3", "sem timeout de comando no diário")),
        (((0.0, "Bluetooth: hci0: Opcode 0x200C failed: -110"), (2.0, SAIU_DO_USB), (2.5, VOLTOU_AO_USB)),
         ("1-4", CONTROLE_1_A3), SOZINHO.format("0.5", "depois do timeout da busca LE")),
        (((0.0, "Bluetooth: hci1: command 0x2041 tx timeout"), *DIARIO_DAS_1221), ("1-4", CONTROLE_1_A3),
         SOZINHO.format("0.3", "sem timeout de comando no diário")),
        (DIARIO_DAS_1221, None, SEM_CONTROLE),
        (DIARIO_DAS_1221, ("1-5", CONTROLE_1_A3), SEM_CONTROLE),
        (DIARIO_DAS_1221, ("1-4", CLONE), SEM_CONTROLE),
        (((0.0, SAIU_DO_USB), (10.0, VOLTOU_AO_USB)), ("1-4", CONTROLE_1_A3),
         "não aprendi, a porta 1-4 saiu do USB e voltou em 10.0 s: foi tirada e posta, não se reiniciou sozinha"),
        (((0.0, "Bluetooth: hci0: command 0x0c1a tx timeout"), (2.0, SAIU_DO_USB), (2.4, VOLTOU_AO_USB)),
         ("1-4", CONTROLE_1_A3), "não aprendi, o timeout foi de outro comando, não da busca LE"),
        (((0.0, TRAVOU), (1.0, "Bluetooth: hci0: command 0x0c1a tx timeout"), *DIARIO_DAS_1221[:2]),
         ("1-4", CONTROLE_1_A3), SOZINHO.format("0.3", "depois do timeout da busca LE")),
        (((0.0, TRAVOU), (2.0, "usb 1-4.2: USB disconnect, device number 7"),
          (2.4, "usb 1-4.2: new full-speed USB device number 8 using xhci_hcd")), ("1-4", CONTROLE_1_A3),
         "não aprendi, a porta 1-4 não saiu do USB nos últimos 60 s"),
        (((None, SAIU_DO_USB), (None, VOLTOU_AO_USB)), ("1-4", CONTROLE_1_A3),
         "não aprendi, o diário do kernel veio sem a hora"),
        ((), ("1-4", CONTROLE_1_A3), "não aprendi, a porta 1-4 não saiu do USB nos últimos 60 s"),
    ],
    ids=["diario-das-0918", "diario-das-1123", "diario-das-1221", "outro-opcode-da-busca", "timeout-de-outro-hci",
         "sem-controle", "controle-de-outra-porta", "saiu-o-que-nao-e-controle", "tirado-com-a-mao",
         "outro-comando", "busca-e-outro-comando", "outra-porta", "sem-hora", "sem-sintoma"],
)
def test_o_adaptador_que_se_reinicia_sozinho_com_um_controle_nele_se_aprende(
    tmp_path: Path, kernel: tuple[tuple[float | None, str], ...], saiu: tuple[str, str] | None, decisao: str
) -> None:
    aprende = decisao.startswith(APRENDI)
    ambiente = _radio_le(tmp_path, usb=BARROT, con=[CONTROLE_NO_RADIO])
    tmp_path.chmod(0o755)
    (tmp_path / "aprendidos.tsv").write_text("33fa:0010\tdesaprendido em 2026-12-15\n", encoding="utf-8")
    if saiu is not None:
        _controle_saiu(tmp_path, ambiente, *saiu)
    _no_kernel(tmp_path, kernel)
    _borda(tmp_path, ambiente, "--so-le", "nasceu", "hci0")
    assert _aprendidos(tmp_path) == (["33fa:0010 aprendido"] if aprende else ["33fa:0010 desaprendido"])
    assert stat.S_IMODE(tmp_path.stat().st_mode) == 0o755
    if aprende:
        assert stat.S_IMODE((tmp_path / "aprendidos.tsv").stat().st_mode) == 0o644
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_1_A3)
    assert _pedidos(tmp_path) == (["hci0 le off"] if aprende else [])
    if aprende:
        _borda(tmp_path, ambiente, "--so-le", "nasceu", "hci0")
        assert _aprendidos(tmp_path) == ["33fa:0010 aprendido"]
    decisoes = [linha.split(": ", 1)[1] for linha in (tmp_path / "diario").read_text(encoding="utf-8").splitlines()
                if APRENDI in linha or "nasceu hci0" in linha]
    assert decisao in decisoes[0], decisoes[0]
    assert decisoes[1:] == (["nasceu hci0 (USB 33fa:0010): já está na lista dos que travam na busca LE"] if aprende
                            else [])


def test_sem_o_journal_o_dmesg_da_a_hora_do_reinicio(tmp_path: Path) -> None:
    ambiente = _radio_le(tmp_path, usb=BARROT, con=[CONTROLE_NO_RADIO])
    (tmp_path / "aprendidos.tsv").write_text("33fa:0010\tdesaprendido em 2026-12-15\n", encoding="utf-8")
    (tmp_path / "sem-journal").touch()
    _controle_saiu(tmp_path, ambiente)
    _no_kernel(tmp_path, ((-90.0, "Bluetooth: hci0: command 0x0c1a tx timeout"), *DIARIO_DAS_1221))
    _borda(tmp_path, ambiente, "--so-le", "nasceu", "hci0")
    assert _aprendidos(tmp_path) == ["33fa:0010 aprendido"]
    assert SOZINHO.format("0.3", "sem timeout de comando no diário") in (tmp_path / "diario").read_text(encoding="utf-8")


def test_a_saida_do_controle_tem_prazo_e_some_quando_o_le_se_devolve(tmp_path: Path) -> None:
    ambiente = _radio_le(tmp_path, usb=REALTEK, con=[CONTROLE_NO_RADIO])
    velha = time.time() - 600
    (tmp_path / "saidas.tsv").write_text(f"{velha:.6f}\t1-4\n", encoding="utf-8")
    _no_kernel(tmp_path, DIARIO_DAS_1221)
    _borda(tmp_path, ambiente, "--so-le", "nasceu", "hci0")
    assert _aprendidos(tmp_path) == []
    _controle_saiu(tmp_path, ambiente)
    linhas = (tmp_path / "saidas.tsv").read_text(encoding="utf-8").splitlines()
    assert [linha.split("\t")[1] for linha in linhas] == ["1-4"]
    assert float(linhas[0].split("\t")[0]) > velha
    _borda(tmp_path, ambiente, "--devolver-le")
    assert not (tmp_path / "saidas.tsv").exists()
    _controle_saiu(tmp_path, ambiente)
    assert (tmp_path / "saidas.tsv").exists()
    shutil.rmtree(tmp_path / "sys")
    for addr in tmp_path.glob("addr-*"):
        addr.unlink()
    _borda(tmp_path, ambiente, "--devolver-le")
    assert not (tmp_path / "saidas.tsv").exists()


@pytest.mark.parametrize(("usb", "id_usb"), [(REALTEK, "0bda:8771"), (BARROT, "33fa:0010")],
                         ids=["aprendido", "semente"])
def test_desaprender_devolve_o_le_apaga_a_marca_e_o_adaptador_fica_intocado(
    tmp_path: Path, usb: str, id_usb: str
) -> None:
    ambiente = _radio_le(tmp_path, usb=usb, con=[CONTROLE_NO_RADIO])
    (tmp_path / "aprendidos.tsv").write_text("33fa:0010\tsemente\n0bda:8771\taprendido em 2026-12-15\n",
                                             encoding="utf-8")
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_1_A3)
    assert _pedidos(tmp_path) == ["hci0 le off"]
    assert _marcas(tmp_path) == [MARCA_DO_FRAGIL]
    _borda(tmp_path, ambiente, "--desaprender-le", id_usb.upper())
    assert _pedidos(tmp_path) == ["hci0 le off", "hci0 le on"]
    assert _marcas(tmp_path) == []
    assert _aprendidos(tmp_path) == {"0bda:8771": ["0bda:8771 desaprendido"],
                                     "33fa:0010": ["0bda:8771 aprendido", "33fa:0010 desaprendido"]}[id_usb]
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_1_A3)
    _borda(tmp_path, ambiente, "--quiet")
    assert _pedidos(tmp_path) == ["hci0 le off", "hci0 le on"]
    diario = (tmp_path / "diario").read_text(encoding="utf-8")
    assert f"desaprendi o adaptador USB {id_usb}" in diario
    assert "LE de hci0 devolvido: o adaptador saiu da lista" in diario


def test_a_semente_chega_a_quem_ja_tem_a_lista_e_o_desaprendido_volta_pelo_sintoma(tmp_path: Path) -> None:
    ambiente = _radio_le(tmp_path, usb=BARROT, con=[CONTROLE_NO_RADIO])
    (tmp_path / "aprendidos.tsv").write_text("0bda:8771\taprendido em 2026-12-15\n", encoding="utf-8")
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_1_A3)
    assert _pedidos(tmp_path) == ["hci0 le off"]
    _borda(tmp_path, ambiente, "--desaprender-le", "tudo")
    assert _aprendidos(tmp_path) == ["33fa:0010 desaprendido", "0bda:8771 desaprendido"]
    assert _pedidos(tmp_path) == ["hci0 le off", "hci0 le on"]
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_1_A3)
    assert _pedidos(tmp_path) == ["hci0 le off", "hci0 le on"]
    _controle_saiu(tmp_path, ambiente)
    _no_kernel(tmp_path, DIARIO_DAS_0918)
    _borda(tmp_path, ambiente, "--so-le", "nasceu", "hci0")
    assert _aprendidos(tmp_path) == ["0bda:8771 desaprendido", "33fa:0010 aprendido"]
    assert _pedidos(tmp_path) == ["hci0 le off", "hci0 le on", "hci0 le off"]


def test_a_regra_do_udev_olha_o_sintoma_quando_o_adaptador_nasce(tmp_path: Path) -> None:
    ambiente = _radio_le(tmp_path, usb=REALTEK, con=[CONTROLE_NO_RADIO])
    saiu = {"ACTION": "remove", "SUBSYSTEM": "hid", "ENV{ACTION}": "remove",
            "ENV{HID_ID}": "0005:0000054C:00000CE6", "ENV{HID_UNIQ}": CONTROLE_1_A3}
    comando = _a_regra_roda(saiu)
    assert comando is not None
    subprocess.run(comando, env={**ambiente, "DEVPATH": _hidp()}, check=True, timeout=30)
    _no_kernel(tmp_path, DIARIO_DAS_1221)
    nasceu = {"ACTION": "add", "SUBSYSTEM": "bluetooth", "ENV{DEVTYPE}": "host", "KERNEL": "hci0"}
    comando = _a_regra_roda(nasceu)
    assert comando is not None and comando[-2:] == ["nasceu", "hci0"]
    subprocess.run(comando, env={**ambiente, "DEVPATH": "/devices/x/bluetooth/hci0"}, check=True, timeout=30)
    assert _aprendidos(tmp_path) == ["0bda:8771 aprendido"]
    assert _a_regra_roda({**nasceu, "ENV{DEVTYPE}": "link", "KERNEL": "hci0:256"}) is None
    assert _a_regra_roda({**nasceu, "ACTION": "remove"}) is None


def _bond(tmp: Path, adaptador: str, mac: str, linha: str) -> None:
    pasta = tmp / "bt" / adaptador / mac.upper()
    pasta.mkdir(parents=True)
    (pasta / "info").write_text(f"[General]\nName=Wireless Controller\n{linha}\n", encoding="utf-8")


UHID = "/devices/virtual/misc/uhid/0005:054C:0CE6.00D7"


DIARIO_DAS_1442 = ((0.0, "Bluetooth: hci0: command 0x2041 tx timeout"),
                   (1.0, "usb 1-4: USB disconnect, device number 27"),
                   (1.4, "usb 1-4: new full-speed USB device number 28 using xhci_hcd"))


@pytest.mark.parametrize(
    ("fisico", "pelo_ambiente", "bonds", "aprende"),
    [
        (_endereco(0).lower(), False, {CONTROLE_1_A3: "Class=0x002508"}, True),
        ("", True, {CONTROLE_1_A3: "Class=0x002508"}, True),
        ("", False, {CONTROLE_1_A3: "Class=0x002508"}, True),
        ("", False, {}, False),
        (_endereco(1).lower(), False, {CONTROLE_1_A3: "Class=0x002508"}, False),
        (_endereco(0).lower(), False, {CONTROLE_1_A3: "Appearance=0x03c4"}, False),
        (_endereco(0).lower(), False, {CONTROLE_1_A3: "Class=0x002540"}, False),
    ],
    ids=["dualsense-pelo-uhid", "endereco-so-no-ambiente", "sem-endereco-pelo-bond", "sem-endereco-nem-bond",
         "saiu-de-outro-adaptador", "controle-le-pelo-uhid", "teclado-pelo-uhid"],
)
def test_a_saida_do_controle_pelo_uhid_se_anota_pelo_endereco_do_adaptador(
    tmp_path: Path, fisico: str, pelo_ambiente: bool, bonds: dict[str, str], aprende: bool
) -> None:
    ambiente = _radio_le(tmp_path, usb=BARROT, con=[], outros=((REALTEK, []),), classes={})
    (tmp_path / "aprendidos.tsv").write_text("33fa:0010\tdesaprendido em 2026-12-15\n", encoding="utf-8")
    for adaptador in ([_endereco(0), _endereco(1)] if fisico or pelo_ambiente else [_endereco(0)]):
        for mac, linha in bonds.items():
            _bond(tmp_path, adaptador, mac, linha)
    saiu = {"ACTION": "remove", "SUBSYSTEM": "hid", "ENV{ACTION}": "remove",
            "ENV{HID_ID}": "0005:0000054C:00000CE6", "ENV{HID_UNIQ}": CONTROLE_1_A3.lower(),
            "ENV{HID_PHYS}": "" if pelo_ambiente else fisico}
    comando = _a_regra_roda(saiu)
    assert comando is not None
    na_borda = {**ambiente, "DEVPATH": UHID}
    if pelo_ambiente:
        na_borda["HID_PHYS"] = _endereco(0).lower()
    subprocess.run(comando, env=na_borda, check=True, timeout=30)
    _no_kernel(tmp_path, DIARIO_DAS_1442)
    _borda(tmp_path, ambiente, "--so-le", "nasceu", "hci0")
    assert _aprendidos(tmp_path) == (["33fa:0010 aprendido"] if aprende else ["33fa:0010 desaprendido"])
    diario = (tmp_path / "diario").read_text(encoding="utf-8")
    if aprende:
        assert SOZINHO.format("0.4", "depois do timeout da busca LE") in diario
    else:
        assert "se reiniciou sozinha em 0.4 s sem controle clássico no adaptador" in diario


@pytest.mark.parametrize(("sem_endereco", "pelo_bluez"), [(3, False), (99, True)],
                         ids=["o-btmgmt-ainda-sem-endereco", "so-o-bluez-sabe-o-endereco"])
def test_o_adaptador_que_renasce_espera_o_proprio_endereco(tmp_path: Path, sem_endereco: int, pelo_bluez: bool) -> None:
    ambiente = _radio_le(tmp_path, usb=BARROT, con=[], outros=((REALTEK, []),), classes={})
    (tmp_path / "aprendidos.tsv").write_text("33fa:0010\tdesaprendido em 2026-12-15\n", encoding="utf-8")
    for adaptador in (_endereco(0), _endereco(1)):
        _bond(tmp_path, adaptador, CONTROLE_1_A3, "Class=0x002508")
    _borda(tmp_path, ambiente, "--so-le", "remove", CONTROLE_1_A3, _endereco(0).lower())
    (tmp_path / "sem-addr-0").write_text(f"{sem_endereco}\n", encoding="utf-8")
    if pelo_bluez:
        (tmp_path / "bluez-addr-0").write_text(f"{_endereco(0)}\n", encoding="utf-8")
    _no_kernel(tmp_path, DIARIO_DAS_1442)
    _borda(tmp_path, ambiente, "--so-le", "nasceu", "hci0")
    assert _aprendidos(tmp_path) == ["33fa:0010 aprendido"]


def test_a_saida_do_controle_nao_cresce_sem_teto(tmp_path: Path) -> None:
    ambiente = _radio_le(tmp_path, con=[CONTROLE_NO_RADIO], classes={})
    _bond(tmp_path, _endereco(0), CONTROLE_1_A3, "Class=0x002508")
    agora = time.time()
    (tmp_path / "saidas.tsv").write_text(
        "".join(f"{agora - 1:.6f}\t-\t{_endereco(1)}\n" for _ in range(200)), encoding="utf-8")
    _borda(tmp_path, ambiente, "--so-le", "remove", CONTROLE_1_A3, _endereco(0).lower())
    linhas = (tmp_path / "saidas.tsv").read_text(encoding="utf-8").splitlines()
    assert len(linhas) == 64
    assert linhas[-1].split("\t")[1:] == ["-", _endereco(0)]


INICIO_DA_REMOCAO = "        cmd+=\"if [ -f '${LIB_DEST}/bt_active_mode.sh' ]; then \"\n"


FIM_DA_REMOCAO = "        done\n"


def test_a_remocao_das_regras_devolve_o_le_e_apaga_o_que_se_aprendeu(tmp_path: Path) -> None:
    ambiente = _radio_le(tmp_path, con=[CONTROLE_NO_RADIO])
    lib, varlib = tmp_path / "lib", tmp_path / "varlib"
    lib.mkdir()
    (lib / "bt_active_mode.sh").write_bytes((RAIZ / "scripts" / "bt_active_mode.sh").read_bytes())
    ambiente["HEFESTO_LE_MARCAS"] = str(varlib / "le-desligado")
    ambiente["HEFESTO_LE_APRENDIDOS"] = str(varlib / "trava-na-busca-le.tsv")
    (varlib).mkdir()
    (varlib / "trava-na-busca-le.tsv").write_text("33fa:0010\tsemente\n", encoding="utf-8")
    _borda(tmp_path, ambiente, "--so-le", "add", CONTROLE_1_A3)
    assert (varlib / "le-desligado" / MARCA_DO_FRAGIL).exists()
    texto = (RAIZ / "scripts" / "install-host-udev.sh").read_text(encoding="utf-8")
    inicio = texto.index(INICIO_DA_REMOCAO)
    trecho = texto[inicio:texto.index(FIM_DA_REMOCAO, inicio) + len(FIM_DA_REMOCAO)]
    roteiro = (f"LIB_DEST='{lib}'\nBONDS_DEST='{varlib}'\nARQUIVOS_DA_LIB=(bt_active_mode.sh)\ncmd=''\n"
               f"{trecho}eval \"$cmd\"\n")
    subprocess.run(["bash", "-c", roteiro], env=ambiente, check=True, timeout=30)
    assert _pedidos(tmp_path) == ["hci0 le off", "hci0 le on"]
    assert not (varlib / "le-desligado").exists()
    assert not (varlib / "trava-na-busca-le.tsv").exists()
    assert not (lib / "bt_active_mode.sh").exists()


def _apelido_pelo_script(tmp: Path, estado: Path) -> Path:
    banca = EnsaioA14(tmp / "banca", alias={"hci0": "Sala", "hci1": "Quarto"}, adaptadores={"hci1": "Quarto"})
    bond = banca.lib / ADAPTADORES["hci1"] / "AA:BB:CC:00:00:53"
    bond.mkdir(parents=True)
    (bond / "info").write_text("[General]\nName=Pro Controller\n", encoding="utf-8")
    assert banca.rodar(HEFESTO_BT_APELIDOS=str(estado / "apelidos.tsv")).returncode == 0
    return estado / "apelidos.tsv"


def _core_pattern_pela_captura(tmp: Path, estado: Path) -> Path:
    raiz = estado.parents[2]
    coredump = raiz / "usr" / "lib" / "systemd" / "systemd-coredump"
    coredump.parent.mkdir(parents=True, exist_ok=True)
    coredump.write_text("#!/usr/bin/env bash\n", encoding="utf-8")
    coredump.chmod(0o755)
    (raiz / "proc" / "sys" / "kernel").mkdir(parents=True, exist_ok=True)
    (raiz / "proc" / "sys" / "kernel" / "core_pattern").write_text("core\n", encoding="utf-8")
    fakes = tmp / "fakes-da-captura"
    fakes.mkdir(parents=True)
    for nome in ("sysctl", "systemctl", "systemd-run"):
        (fakes / nome).write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
        (fakes / nome).chmod(0o755)
    ambiente = {k: v for k, v in os.environ.items() if not k.startswith("SUDO_")}
    subprocess.run(
        ["bash", str(RAIZ / "scripts" / "bt_crash_capture.sh"), "--on"],
        env={**ambiente, "PATH": f"{fakes}:{os.environ['PATH']}", "HEFESTO_CAPTURA_RAIZ": str(raiz)},
        check=True, timeout=30, capture_output=True,
    )
    return estado / "core-pattern.anterior"


@pytest.mark.parametrize("escrever", [_apelido_pelo_script, _core_pattern_pela_captura],
                         ids=["apelidos", "core-pattern"])
def test_a_pasta_de_estado_do_root_nao_perde_o_modo(tmp_path: Path, escrever: Any) -> None:
    estado = tmp_path / "raiz" / "var" / "lib" / "hefesto-dualsense4unix"
    estado.mkdir(parents=True)
    estado.chmod(0o755)
    arquivo = escrever(tmp_path, estado)
    assert stat.S_IMODE(estado.stat().st_mode) == 0o755
    assert stat.S_IMODE(arquivo.stat().st_mode) == 0o600
    shutil.rmtree(estado)
    escrever(tmp_path / "de-novo", estado)
    assert stat.S_IMODE(estado.stat().st_mode) == 0o755


PASTA_DO_ESTADO = "/var/lib/hefesto-dualsense4unix"


_MODO_NO_ALVO = re.compile(
    r"(?:install\s[^|;&]*?-m\s*|mkdir\s[^|;&]*?-m\s*|chmod\s+)0?([0-7]{3})\s+([^|;&]+)")


def _roteiros_versionados() -> list[Path]:
    return [RAIZ / "install.sh", RAIZ / "uninstall.sh", *sorted((RAIZ / "scripts").rglob("*.sh"))]


def _mexe_no_modo_da_pasta_do_estado(linha: str, nomes_da_pasta: set[str]) -> bool:
    for modo, alvo in _MODO_NO_ALVO.findall(linha):
        if modo == "755":
            continue
        primeiro = alvo.split()[0].strip("\"'")
        variavel = re.fullmatch(r"\$\{?(\w+)\}?", primeiro)
        if primeiro.rstrip("/") == PASTA_DO_ESTADO or (variavel and variavel.group(1) in nomes_da_pasta):
            return True
        if ("%/*}" in primeiro or "$(dirname" in alvo) and "[[ -d" not in linha:
            return True
    return False


def test_nenhum_roteiro_fecha_o_modo_da_pasta_de_estado_do_root() -> None:
    textos = {caminho: caminho.read_text(encoding="utf-8") for caminho in _roteiros_versionados()}
    nomes_da_pasta = {
        nome for texto in textos.values()
        for nome in re.findall(rf"(\w+)=[\"']?(?:\$\{{\w+:-)?{re.escape(PASTA_DO_ESTADO)}\}}?[\"']?\s*$",
                               texto, re.MULTILINE)
    }
    assert {"LEGIVEL", "BONDS_DEST"} <= nomes_da_pasta
    achados = [
        f"{caminho.relative_to(RAIZ)}:{numero}: {linha.strip()}"
        for caminho, texto in textos.items()
        for numero, linha in enumerate(texto.splitlines(), 1)
        if _mexe_no_modo_da_pasta_do_estado(linha, nomes_da_pasta)
    ]
    assert achados == []
    for linha in ('install -d -m 700 "${APELIDOS%/*}" 2>/dev/null || true',
                  f"install -d -m 0700 {PASTA_DO_ESTADO}", 'chmod 700 "${LEGIVEL}"'):
        assert _mexe_no_modo_da_pasta_do_estado(linha, nomes_da_pasta), linha


def _faltam_pelo_doctor(regra: str, *pastas: Path) -> str:
    feito = subprocess.run(
        ["bash", "-c", 'regra="$1"; shift; pastas=("$@"); set --; source "$DOCTOR_SH"; '
         '_roteiros_que_faltam_a_regra "$regra" "${pastas[@]}"', "doctor", regra, *map(str, pastas)],
        capture_output=True, text=True, timeout=60, check=False,
        env={"PATH": "/usr/bin:/bin", "DOCTOR_SH": str(RAIZ / "scripts" / "doctor.sh"), "HOME": str(pastas[0])},
    )
    assert feito.returncode == 0, feito.stderr
    return feito.stdout.strip()


def _regra_do_radio_em(pasta: Path, roteiros: Path, regra: str = "82-nintendo-pro-nosniff.rules") -> None:
    feito = subprocess.run(["bash", str(RAIZ / "scripts" / "regra_do_pacote.sh"),
                            str(RAIZ / "assets" / regra), str(pasta), str(roteiros)],
                           capture_output=True, text=True, timeout=30, check=False)
    assert feito.returncode == 0, feito.stderr


@pytest.mark.parametrize(("regra", "nomes"), [
    ("82-nintendo-pro-nosniff.rules", {"bt_active_mode.sh", "bt_nosniff_now.sh"}),
    ("83-hefesto-bond-snapshot.rules", {"bt_bonds_snapshot.sh"}),
], ids=["82", "83"])
def test_o_doctor_le_o_alvo_da_regra_do_radio_que_vence(tmp_path: Path, regra: str, nomes: set[str]) -> None:
    etc, pacote, roteiros, outros = (tmp_path / n for n in ("etc", "pacote", "roteiros", "outros"))
    for pasta in (etc, pacote, roteiros, outros):
        pasta.mkdir()
    _regra_do_radio_em(pacote, roteiros, regra)
    assert set(_faltam_pelo_doctor(regra, etc, pacote).split()) == {str(roteiros / n) for n in nomes}
    for nome in nomes:
        (roteiros / nome).write_text("#!/bin/sh\n", encoding="utf-8")
    assert _faltam_pelo_doctor(regra, etc, pacote) == ""
    _regra_do_radio_em(etc, outros, regra)
    assert set(_faltam_pelo_doctor(regra, etc, pacote).split()) == {str(outros / n) for n in nomes}
    assert _faltam_pelo_doctor(regra, tmp_path / "vazia") == ""


PATH_SEGURO = "/usr/sbin:/usr/bin:/sbin:/bin"


def _abertura_do_root(texto: str) -> str | None:
    achado = re.match(r'#!/bin/bash\n(if \[\[ "\$\{EUID\}" -eq 0 \]\]; then\n.*?\nfi\n)', texto, re.DOTALL)
    return achado.group(1) if achado and PATH_SEGURO in achado.group(1) else None


def _no_root_de_mentira(abertura: str, ambiente: dict[str, str]) -> list[str]:
    feito = subprocess.run(["unshare", "-r", "bash", "-c", abertura + 'command -v ferramenta || echo nada\necho "$PATH"'],
                           env=ambiente, capture_output=True, text=True, timeout=30, check=False)
    if feito.returncode != 0 and "unshare" in feito.stderr:
        pytest.skip(f"sem espaço de usuário para o root de mentira: {feito.stderr.strip()}")
    assert feito.returncode == 0, feito.stderr
    return feito.stdout.splitlines()


def test_todo_roteiro_root_acha_o_binario_do_pacote_sem_abrir_o_path_de_quem_chama(tmp_path: Path) -> None:
    textos = {p.name: p.read_text(encoding="utf-8") for p in sorted((RAIZ / "scripts").glob("*.sh"))}
    fixa = re.compile(rf'^\s*(export\s+)?PATH=["\']?(\$\{{_do_pacote\}})?{re.escape(PATH_SEGURO)}', re.MULTILINE)
    com_o_path = {nome for nome, texto in textos.items() if fixa.search(texto)} - {"wifi_usb.sh"}
    aberturas = {nome: _abertura_do_root(textos[nome]) for nome in com_o_path}
    assert {"bt_active_mode.sh", "bt_nosniff_now.sh", "bt_bonds_snapshot.sh", "hefesto_acionador_raiz.sh"} <= set(aberturas)
    assert None not in aberturas.values(), aberturas
    assert len(set(aberturas.values())) == 1, aberturas
    abertura = aberturas["bt_active_mode.sh"]
    assert abertura is not None
    pacote, chamador, partilhada = tmp_path / "pacote", tmp_path / "chamador", tmp_path / "partilhada"
    for pasta in (pacote, chamador, partilhada):
        pasta.mkdir()
        (pasta / "ferramenta").write_text("#!/bin/sh\n", encoding="utf-8")
        (pasta / "ferramenta").chmod(0o755)
    partilhada.chmod(0o1777)
    base = {"PATH": f"{chamador}:/usr/bin:/bin", "SUDO_USER": "alguem", "HOME": str(tmp_path)}
    achado, caminho = _no_root_de_mentira(abertura, {**base, "HEFESTO_PATH_DO_PACOTE": f"relativo:{pacote}:/nada"})
    assert achado == str(pacote / "ferramenta")
    assert caminho == f"{pacote}:{PATH_SEGURO}"
    for recusada in ("/", str(partilhada)):
        achado, caminho = _no_root_de_mentira(abertura, {**base, "HEFESTO_PATH_DO_PACOTE": recusada})
        assert (achado, caminho) == ("nada", PATH_SEGURO), recusada
    achado, caminho = _no_root_de_mentira(abertura, base)
    assert (achado, caminho) == ("nada", PATH_SEGURO)


ADAPTADOR_A_A15 = "aa:bb:cc:00:00:a1"


ADAPTADOR_B_A15 = "aa:bb:cc:00:00:b1"


CONTROLES_A = ("aa:bb:cc:00:00:11", "aa:bb:cc:00:00:12")


CONTROLES_B = ("aa:bb:cc:00:00:21", "aa:bb:cc:00:00:22")


CLASSE_DO_GAMEPAD = 0x002508


APARENCIA_DO_RELOGIO = 0x03 << 6


CLASSE_DO_CELULAR = 0x5A020C


AGORA = 1_000_000.0


HOJE = datetime.date(2026, 12, 3)


class _BluezQueConta:

    def __init__(self, aparelhos: tuple[AparelhoDoBluez, ...]) -> None:
        self._aparelhos = aparelhos
        self.chamadas: list[str] = []

    def aparelhos(self, *, adaptador: str | None = None) -> tuple[AparelhoDoBluez, ...]:
        self.chamadas.append("aparelhos")
        return self._aparelhos

    def __getattr__(self, nome: str) -> Any:
        self.chamadas.append(nome)
        raise AssertionError(f"o censo pediu {nome} ao BlueZ")


def _controle(endereco: str, adaptador: str) -> AparelhoDoBluez:
    return AparelhoDoBluez(caminho="/x", adaptador=adaptador, endereco=endereco,
                           nome="Wireless Controller", conectado=True, classe=CLASSE_DO_GAMEPAD)


def _por_tipo(ondas: tuple[censo.OndaNoAr, ...], ligacao: str) -> list[censo.OndaNoAr]:
    return [o for o in ondas if o.ligacao == ligacao]


@pytest.mark.parametrize(("mhz", "banda"), [
    (2437, censo.BANDA_2_4_GHZ), (5180, censo.BANDA_5_GHZ), (5955, censo.BANDA_6_GHZ)])
def test_o_wifi_entra_em_qualquer_banda_e_nunca_com_nome_ou_endereco(mhz: int, banda: str) -> None:
    ondas = censo.censo_das_ondas(
        redes=[RedeSemFio(no="", frequencia_mhz=mhz, largura_mhz=20, chave="pci:0000:00:00.0")],
        agora=AGORA)
    (wifi,) = _por_tipo(ondas, censo.LIGACAO_EM_USO)
    assert wifi.banda == banda and wifi.tipo == "wifi"
    if banda == censo.BANDA_2_4_GHZ:
        assert wifi.canais == faixas_do_ar.faixa_do_canal_do_wifi(6)
        assert wifi.como == censo.COMO_ESTIMADO
    else:
        assert wifi.canais == frozenset() and wifi.como == censo.COMO_ANUNCIADO
    campos = set(censo.OndaNoAr.__dataclass_fields__)
    assert not campos & {"ssid", "nome_da_rede", "endereco", "bssid"}
    assert "pci:" not in repr(wifi) and "pci:" not in str(wifi.como_dicionario())


def test_com_o_mapa_lido_a_faixa_do_wifi_sai_medida_e_estreita() -> None:
    rede = RedeSemFio(no="", frequencia_mhz=2437, largura_mhz=20, chave="wifi")
    lido = {ADAPTADOR_A_A15: {CONTROLES_A[0]: EnlaceLido(le=False, canais_evitados=(30, 31, 32))}}
    medida = censo.censo_das_ondas(redes=[rede], enlaces=lido, agora=AGORA)[0]
    assert medida.como == censo.COMO_MEDIDO and medida.canais == frozenset({30, 31, 32})
    sem_mapa = {ADAPTADOR_A_A15: {CONTROLES_A[0]: EnlaceLido(le=False)}}
    estimada = censo.censo_das_ondas(redes=[rede], enlaces=sem_mapa, agora=AGORA)[0]
    assert estimada.como == censo.COMO_ESTIMADO and len(estimada.canais or ()) > 3


def test_o_ouvido_no_ar_sai_com_o_tipo_do_dono_e_os_canais_de_anuncio() -> None:
    relogio = AparelhoDoBluez(caminho="/r", adaptador="/a", endereco="aa:bb:cc:00:00:31",
                              nome="Band 8", rssi=-70, aparencia=APARENCIA_DO_RELOGIO)
    celular = AparelhoDoBluez(caminho="/c", adaptador="/a", endereco="aa:bb:cc:00:00:32",
                              nome="", rssi=-60, classe=CLASSE_DO_CELULAR)
    bluez = _BluezQueConta((relogio, celular))
    ouvidos = censo.OuvidosNoAr()
    ondas = censo.censo_das_ondas(redes=None, bluez=bluez, ouvidos=ouvidos, agora=AGORA)
    no_ar = {o.tipo: o for o in _por_tipo(ondas, censo.LIGACAO_OUVIDA)}
    assert no_ar["relogio"].canais == censo.CANAIS_DO_ANUNCIO_NA_REGUA
    assert no_ar["relogio"].tipo == censo.tipo_do_aparelho("", None, APARENCIA_DO_RELOGIO)
    assert no_ar["relogio"].desenho == "pulseira"
    assert {faixas_do_ar.canal_le_da_celula(c) for c in no_ar["relogio"].canais or ()} == set(
        faixas_do_ar.CANAIS_DE_ANUNCIO_LE)
    assert no_ar["celular"].canais is None
    assert bluez.chamadas == ["aparelhos"]
    vazio = _BluezQueConta(())
    depois = censo.censo_das_ondas(redes=None, bluez=vazio, ouvidos=ouvidos,
                                   agora=AGORA + censo.PRAZO_DOS_OUVIDOS_S + 1)
    assert not _por_tipo(depois, censo.LIGACAO_OUVIDA)
    assert vazio.chamadas == ["aparelhos"]


def _o_storm(tmp_path: Path, porta: str, instante: str) -> Any:
    linha = f"{instante} [USB-71] usb {porta}: device descriptor read/64, error -71"
    return storm_por_porta(linhas=[linha], hoje=HOJE, raiz_usb=tmp_path / "sys",
                           nomear=lambda _p: None)


def test_o_71_na_porta_do_adaptador_e_a_ponte_que_desceu_logo_depois_coincidem(
    tmp_path: Path,
) -> None:
    instante = "2026-12-02T21:00:00-03:00"
    quando = datetime.datetime.fromisoformat(instante).timestamp()
    storm = _o_storm(tmp_path, "3-4.2", instante)
    assert storm.portas[0].instantes == (instante,)
    diario = [
        {"o_que": PONTE_DESCEU, "carimbo": quando + 3, "adaptador": ADAPTADOR_A_A15},
        {"o_que": PONTE_DESCEU, "carimbo": quando + 600, "adaptador": ADAPTADOR_A_A15},
    ]
    ondas = censo.censo_das_ondas(
        redes=[RedeSemFio(no="", frequencia_mhz=5180, largura_mhz=80, chave="interna")],
        enlaces={ADAPTADOR_A_A15: {CONTROLES_A[0]: EnlaceLido(le=False)}},
        porta_do_adaptador={ADAPTADOR_A_A15: "3-4.2"}, no_cabo={"cabo-1": "3-4.2"},
        storm=storm, diario=diario, agora=AGORA)
    (adaptador,) = [o for o in ondas if o.tipo == "adaptador"]
    assert adaptador.quedas == censo.QuedasDaPorta(
        na_porta=1, ultima=instante, pontes_desceram=2, logo_depois_do_71=1)
    (wifi,) = _por_tipo(ondas, censo.LIGACAO_EM_USO)
    assert wifi.quedas is None
    (cabo,) = [o for o in ondas if o.nome == "Controle no cabo"]
    assert cabo.canais is None and not cabo.tira_de and cabo.no_adaptador is None
    assert cabo.quedas is not None and cabo.quedas.na_porta == 1


def _dois_adaptadores(ordem: tuple[str, ...]) -> dict[str, dict[str, EnlaceLido]]:
    mapa = {
        CONTROLES_A[0]: (ADAPTADOR_A_A15, (30, 31, 32, 33)),
        CONTROLES_A[1]: (ADAPTADOR_A_A15, (30, 31)),
        CONTROLES_B[0]: (ADAPTADOR_B_A15, (31,)),
        CONTROLES_B[1]: (ADAPTADOR_B_A15, ()),
    }
    enlaces: dict[str, dict[str, EnlaceLido]] = {}
    for uniq in ordem:
        ad, evitados = mapa[uniq]
        enlaces.setdefault(ad, {})[uniq] = EnlaceLido(le=False, canais_evitados=evitados)
    return enlaces


@pytest.mark.parametrize("ordem", [
    (*CONTROLES_A, *CONTROLES_B), (CONTROLES_B[1], CONTROLES_A[1], CONTROLES_B[0], CONTROLES_A[0])])
@pytest.mark.parametrize("icone", ["input-gaming", "input-keyboard", "input-mouse"])
def test_o_impacto_e_por_controle_pelo_uniq_em_qualquer_ordem_e_modo(
    ordem: tuple[str, ...], icone: str,
) -> None:
    aparelhos = tuple(
        AparelhoDoBluez(caminho="/x", adaptador="/a", endereco=u, nome="", conectado=True,
                        icone=icone)
        for u in ordem)
    ondas = censo.censo_das_ondas(
        redes=[RedeSemFio(no="", frequencia_mhz=2437, largura_mhz=20, chave="wifi")],
        enlaces=_dois_adaptadores(ordem), bluez=_BluezQueConta(aparelhos),
        hz_de_entrada={CONTROLES_A[0]: 120.0}, agora=AGORA)
    (wifi,) = _por_tipo(ondas, censo.LIGACAO_EM_USO)
    assert dict(wifi.tira_de) == {CONTROLES_A[0]: 4, CONTROLES_A[1]: 2, CONTROLES_B[0]: 1}
    assert not {0, 1, 2, 3, "P1", "P2", "P3", "P4"} & set(wifi.tira_de)
    conectados = {o.chave: o for o in _por_tipo(ondas, censo.LIGACAO_CONECTADA)}
    assert conectados[CONTROLES_A[0]].hz_de_entrada == 120.0
    assert conectados[CONTROLES_B[1]].canais == censo.TODOS_OS_CANAIS


def test_o_adaptador_leva_as_pontes_contra_o_teto_que_o_governador_publicou() -> None:
    publicado = {ADAPTADOR_A_A15: {"n_max": 2, "medida": {"custo_por_ponte": 205.2,
                                                      "entrada_livre": 1452.4},
                               "pontes": [{"cedendo": False}, {"cedendo": False},
                                          {"cedendo": True}]}}
    ondas = censo.censo_das_ondas(
        redes=None, enlaces={ADAPTADOR_A_A15: {}}, governador=publicado, agora=AGORA)
    (adaptador,) = [o for o in ondas if o.tipo == "adaptador"]
    assert adaptador.no_adaptador == censo.ImpactoNoAdaptador(
        pontes=2, teto=2, custo_por_ponte=205.2, entrada_livre=1452.4)
    assert adaptador.quedas is None


def test_nenhum_endereco_no_repr_nem_no_que_se_publica(tmp_path: Path) -> None:
    aparelhos = tuple(_controle(u, "/a") for u in CONTROLES_A)
    ondas = censo.censo_das_ondas(
        redes=[RedeSemFio(no="3-4.1", frequencia_mhz=2437, largura_mhz=20, chave="usb:0bda:c811")],
        enlaces=_dois_adaptadores(CONTROLES_A), bluez=_BluezQueConta(aparelhos),
        porta_do_adaptador={ADAPTADOR_A_A15: "3-4.2"}, storm=_o_storm(tmp_path, "3-4.2",
                                                                  "2026-12-02T21:00:00-03:00"),
        agora=AGORA)
    texto = repr(ondas) + str([o.como_dicionario() for o in ondas])
    assert "aa:bb:cc" not in texto.lower() and "3-4.2" not in texto
    assert all(o.chave for o in ondas)


def test_o_tipo_tem_um_dono_que_le_icone_classe_e_aparencia() -> None:
    assert censo.tipo_do_aparelho("audio-headset", None) == "fone"
    assert censo.tipo_do_aparelho("", CLASSE_DO_GAMEPAD) == "gamepad"
    assert censo.desenho_do_aparelho("gamepad", None, None, "TV") == "gamepad"


def _sig(*numeros: int) -> tuple[str, ...]:
    return tuple(f"0000{n:04x}-0000-1000-8000-00805f9b34fb" for n in numeros)


@pytest.mark.parametrize("classe,gap,nome,sig,desenho", [
    (None, 0x32, "", 0, "balanca"), (0x090C, None, "", 0, "balanca"),
    (None, None, "Scale", 0, "balanca"), (None, 3, "", 0, "relogio"),
    (None, None, "Watch", 0, "relogio"), (None, 3, "Band", 0, "pulseira"),
    (None, 0x21, "", 0, "caixa"), (0x0414, None, "", 0, "caixa"), (None, 0x25, "", 0, "fone"),
    (0x0404, None, "", 0, "fone"), (None, None, "QX", 0, "outro"), (0x0900, None, "", 0, "saude"),
    (None, None, "QX", 0x181D, "balanca"), (None, None, "QX", 0x181B, "balanca"),
    (0x0900, None, "", 0x181D, "balanca"), (None, 3, "", 0x181B, "relogio"),
    (None, None, "Watch", 0x181B, "relogio"),
    (None, None, "QX", 0x180D, "outro"), (None, 3, "QX", 0x180D, "relogio")])
def test_o_desenho_le_o_servico_anunciado(
        classe: Any, gap: Any, nome: str, sig: int, desenho: str) -> None:
    aparencia = gap and gap << 6
    tipo = censo.tipo_do_aparelho("", classe, aparencia)
    assert censo.desenho_do_aparelho(tipo, classe, aparencia, nome, _sig(0x180F, sig)) == desenho


@pytest.mark.parametrize("tipo,desenho,aparencias", [
    ("relogio", "relogio", (0x86, 0xC2)), ("mouse", "mouse", (0x3C2, 0x3C5, 0x3C9)),
    ("controle", "controle", (0x3C4,)), ("caixa", "caixa", (0x842,)),
    ("fone", "fone", (0x941, 0xA41)), ("outro", "computador", (0x83, 0x87)),
    ("outro", "tv", (0x140, 0xA01)), ("outro", "saude", (0xD00, 0xD44, 0xD80, 0xDC1)),
    ("outro", "outro", (0, 0x3C6, 0xA02))])
def test_a_aparencia_se_le_pela_tabela_dela(tipo: str, desenho: str, aparencias: Any) -> None:
    for a in aparencias:
        lido = censo.tipo_do_aparelho("", None, a)
        assert (lido, censo.desenho_do_aparelho(lido, None, a, "")) == (tipo, desenho), hex(a)


def test_o_servico_anunciado_chega_ao_desenho_pelos_tres_caminhos() -> None:
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08

    ligada = AparelhoDoBluez(caminho="/b", adaptador="/a", endereco="aa:bb:cc:00:00:41",
                             conectado=True, uuids=_sig(0x181D))
    ouvida = dataclasses.replace(ligada, endereco="aa:bb:cc:00:00:42", conectado=False, rssi=-60)
    ondas = censo.censo_das_ondas(
        redes=None, bluez=_BluezQueConta((ligada, ouvida)), ouvidos=censo.OuvidosNoAr(),
        enlaces={ADAPTADOR_A_A15: {ligada.endereco: EnlaceLido(le=True)}}, agora=AGORA)
    assert {o.ligacao: o.desenho for o in ondas if o.tipo == "outro"} == {
        censo.LIGACAO_CONECTADA: "balanca", censo.LIGACAO_OUVIDA: "balanca"}
    adaptador = SimpleNamespace(caminho="/a", endereco=ADAPTADOR_A_A15)
    assert [a["desenho"] for a in a08._perto((ouvida,), (adaptador,), [])] == ["balanca"]


def test_a_copia_do_tipo_no_censo_responde_igual_a_da_janela_de_parear() -> None:
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08

    icones = ["", "desconhecido", *sorted(censo.TIPO_PELO_ICONE)]
    classes: list[int | None] = [None, CLASSE_DO_GAMEPAD, CLASSE_DO_CELULAR]
    classes += [(maior << 8) | (menor << 2)
                for maior in range(0x20) for menor in (0x00, 0x01, 0x03, 0x06, 0x09, 0x10, 0x20)]
    aparencias: list[int | None] = [None, *(c << 6 for c in range(0x40)),
                                    *(0x0F << 6 | s for s in range(11)), 0x86]
    nomes = ["", "Band 8", "Smart Scale", "TV", "Buds", "Lamp", "Notebook", "Speaker"]
    divergem = []
    for icone in icones:
        for classe in classes:
            for aparencia in aparencias:
                tipo = censo.tipo_do_aparelho(icone, classe, aparencia)
                if tipo != a08._tipo_do_aparelho(icone, classe, aparencia):
                    divergem.append(("tipo", icone, classe, aparencia))
                    continue
                if icone:
                    continue
                for nome in nomes:
                    if (censo.desenho_do_aparelho(tipo, classe, aparencia, nome)
                            != a08.desenho_do_aparelho(tipo, classe, aparencia, nome)):
                        divergem.append(("desenho", classe, aparencia, nome))
    assert not divergem, f"{len(divergem)} combinações divergem: {divergem[:5]}"


TRES = (SALA, QUARTO, VARANDA)


PARES = [(busca, chip) for busca in TRES for chip in TRES if busca != chip]


MOVERES = [(destino, chip) for destino in (QUARTO, VARANDA) for chip in TRES if chip != destino]


FORA_DA_MAQUINA = "aa:bb:cc:00:00:d4"


@pytest.fixture()
def diario_a16(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return preparar_o_diario(tmp_path, monkeypatch)


@pytest.fixture()
def a08_a16(monkeypatch: pytest.MonkeyPatch) -> Any:
    return preparar_a_tela(monkeypatch)


class Mesa:
    def __init__(self, mundo: rm.RadioDeMentira, **extra: Any) -> None:
        self.mundo, self.relogio = mundo, rm.Relogio()
        self.dono = bd.DonoVivo(mundo)
        assert self.dono.ligar()
        self.central = cr.CentralDoRadio(
            dono=self.dono, onde_esta=mundo.onde_esta, movimento=mundo.hz,
            esquecer_na_ponte=mundo.esquecer_na_ponte, relogio=self.relogio,
            dormir=self.relogio.dormir, sysfs={"listar": lambda _p: [], "raiz": "/nao/existe"},
            **extra)
        self.ponte = PonteQueVaiAoDaemon(self.central)

    def chip(self, destino: str) -> dict[str, Any]:
        resposta = self.ponte.resultado("radio.mover", destino=destino)
        assert isinstance(resposta, dict)
        return resposta

    def no_gesto(self) -> cr.Movimento:
        (movimento,) = [m for m in self.central.movimentos() if m.em_curso]
        assert movimento.passo == cr.PASSO_GESTO, movimento
        return movimento

    def esperar(self, teto: float = 15.0) -> tuple[cr.Movimento, ...]:
        fim = time.monotonic() + teto
        while time.monotonic() < fim:
            movimentos = self.central.movimentos()
            if movimentos and not any(m.em_curso for m in movimentos):
                return movimentos
            time.sleep(0.01)
        raise AssertionError(f"a central não terminou: {self.central.movimentos()}")

    def de(self, aparelho: str) -> cr.Movimento:
        movimento = self.central.movimento_de(aparelho)
        assert movimento is not None, self.central.movimentos()
        return movimento

    def objeto(self, adaptador: str, aparelho: str) -> dict[str, Any]:
        objeto = self.mundo.objeto(adaptador, aparelho)
        assert objeto is not None, (adaptador, aparelho)
        return objeto

    def fechar(self) -> None:
        self.central.fechar(espera=5.0)
        self.dono.fechar()


@pytest.fixture()
def fechar() -> Iterator[list[Any]]:
    abertos: list[Any] = []
    yield abertos
    for coisa in reversed(abertos):
        coisa()


def _a_janela_de_cada_um_fechou(mundo: rm.RadioDeMentira) -> None:
    for adaptador in TRES:
        assert mundo.propriedade_do_adaptador(adaptador, "Discovering") is False, adaptador
        assert mundo.propriedade_do_adaptador(adaptador, "Pairable") is False, adaptador


def _o_conectar_no_gesto(mesa: Mesa, busca: BuscaDePe, onde: str) -> cr.Movimento:
    assert mesa.central.comecar_a_conectar(onde).estado == cr.ESPERANDO
    assert busca.dentro.wait(5.0), "a central não abriu a janela"
    movimento = mesa.no_gesto()
    assert (movimento.aparelho, movimento.destino) == (cr.CONECTANDO, onde)
    return movimento


def _o_mover_no_gesto(mesa: Mesa, busca: BuscaDePe, destino: str) -> cr.Movimento:
    assert mesa.central.comecar_a_mover(VERMELHO, destino).estado == cr.ESPERANDO
    assert busca.dentro.wait(5.0), "a central não abriu a janela"
    movimento = mesa.no_gesto()
    assert (movimento.aparelho, movimento.destino, movimento.origens) == (
        VERMELHO, destino, (SALA,))
    return movimento


@pytest.mark.parametrize(("onde_busca", "chip"), PARES)
def test_o_chip_leva_a_busca_do_conectar_para_o_adaptador_dele(
    diario_a16: Path, fechar: list[Any], onde_busca: str, chip: str,
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    _o_conectar_no_gesto(mesa, busca, onde_busca)

    resposta = mesa.chip(chip)
    assert resposta["status"] == "ok", resposta
    assert (resposta["movimento"]["aparelho"], resposta["movimento"]["destino"]) == (
        cr.CONECTANDO, chip)

    rm.o_usuario_pareia(mesa.relogio, mesa.mundo, mesa.central, VERDE)
    busca.soltar()
    (fim,) = mesa.esperar()
    assert (fim.estado, fim.aparelho, fim.destino) == (cr.CHEGOU, VERDE, chip), fim
    assert onde_buscou(mesa.mundo) == [rm.HCIS[onde_busca], rm.HCIS[chip]]
    assert onde_pareou(mesa.mundo) == [rm.HCIS[chip]]
    assert mesa.mundo.onde_esta(rm.uniq(VERDE)) == chip
    _a_janela_de_cada_um_fechou(mesa.mundo)


def test_a_janela_e_o_prazo_recomecam_no_destino_novo(diario_a16: Path, fechar: list[Any]) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    fins: list[cr.Movimento] = []
    fio = threading.Thread(target=lambda: fins.append(mesa.central.conectar(SALA)),
                           name="hefesto-central-mover")
    fio.start()
    fechar.append(lambda: fio.join(timeout=15.0))
    assert busca.dentro.wait(5.0), "a central não abriu a janela"
    antes = mesa.no_gesto()
    mesa.relogio.agora = antes.comecou + 50.0

    assert mesa.chip(VARANDA)["status"] == "ok"
    mesa.mundo.pair_mente = True
    rm.o_usuario_pareia(mesa.relogio, mesa.mundo, mesa.central, VERDE, depois_de=25.0)
    busca.soltar()
    fio.join(timeout=15.0)

    (pendente,) = fins
    assert (pendente.estado, pendente.passo, pendente.motivo, pendente.destino) == (
        cr.ESPERANDO, cr.PASSO_CONFERINDO, cr.MOTIVO_SEM_CONFIRMACAO, VARANDA), pendente
    assert pendente.comecou >= antes.comecou + 50.0, "o prazo não recomeçou com a janela"
    assert pendente.quando > antes.quando, "o «quando» da tela não recomeçou"
    assert onde_pareou(mesa.mundo) == [rm.HCIS[VARANDA]]


@pytest.mark.parametrize(("onde_busca", "chip"), PARES)
def test_o_ultimo_clique_do_usuario_vence(
    diario_a16: Path, fechar: list[Any], onde_busca: str, chip: str,
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    _o_conectar_no_gesto(mesa, busca, onde_busca)
    terceiro = next(a for a in TRES if a not in (onde_busca, chip))

    assert mesa.chip(chip)["status"] == "ok"
    assert mesa.chip(onde_busca)["status"] == "ok"
    assert mesa.chip(chip)["status"] == "ok"
    assert mesa.chip(terceiro)["status"] == "ok"
    rm.o_usuario_pareia(mesa.relogio, mesa.mundo, mesa.central, VERDE)
    busca.soltar()
    (fim,) = mesa.esperar()
    assert (fim.estado, fim.destino) == (cr.CHEGOU, terceiro), fim
    assert onde_buscou(mesa.mundo) == [rm.HCIS[onde_busca], rm.HCIS[terceiro]]


def test_o_chip_no_ultimo_instante_da_janela_ainda_leva_a_busca(
    diario_a16: Path, fechar: list[Any],
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    antes = _o_conectar_no_gesto(mesa, busca, SALA)
    mesa.relogio.agora = antes.comecou + gp.SEGUNDOS_MAX

    assert mesa.chip(QUARTO)["status"] == "ok"
    rm.o_usuario_pareia(mesa.relogio, mesa.mundo, mesa.central, VERDE)
    busca.soltar()
    (fim,) = mesa.esperar()
    assert (fim.estado, fim.aparelho, fim.destino) == (cr.CHEGOU, VERDE, QUARTO), fim
    assert onde_buscou(mesa.mundo) == [rm.HCIS[SALA], rm.HCIS[QUARTO]]


def test_o_controle_que_aparece_junto_com_o_chip_pareia_no_adaptador_do_chip(
    diario_a16: Path, fechar: list[Any],
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    _o_conectar_no_gesto(mesa, busca, SALA)

    assert mesa.chip(QUARTO)["status"] == "ok"
    mesa.mundo.segurar_ps_create(VERDE)
    assert mesa.mundo.objeto(SALA, VERDE) is not None, "a janela da sala não o achou"
    mesa.relogio.agendar(1.0, rm.o_clique_no_parear(mesa.central, VERDE))
    busca.soltar()
    (fim,) = mesa.esperar()
    assert (fim.estado, fim.aparelho, fim.destino) == (cr.CHEGOU, VERDE, QUARTO), fim
    assert onde_pareou(mesa.mundo) == [rm.HCIS[QUARTO]]


class JanelaDePe:
    @property
    def aberta(self) -> bool:
        return True

    def abrir_a_janela(self) -> str:
        return ""

    def candidatos(self) -> tuple[Any, ...]:
        return ()

    def parear(self, endereco: str) -> gp.Resultado:
        raise AssertionError("esta régua não pareia")

    def fechar(self) -> None:
        return None


def test_a_janela_que_um_pedido_desfeito_interrompeu_recomeca(
    diario_a16: Path, fechar: list[Any],
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    no_gesto = mesa.central._guardar(cr.Movimento(
        cr.CONECTANDO, SALA, cr.ESPERANDO, cr.PASSO_GESTO, comecou=mesa.relogio()))
    comeco = mesa.relogio()
    assert mesa.central._sem_gesto(no_gesto, JanelaDePe(), comeco, gp.SEGUNDOS_MAX) is None
    assert mesa.central.movimentos() == (no_gesto,)

    mesa.relogio.agora = comeco + gp.SEGUNDOS_MAX
    fim = mesa.central._sem_gesto(no_gesto, JanelaDePe(), comeco, gp.SEGUNDOS_MAX)
    assert fim is not None and (fim.estado, fim.motivo) == (cr.NAO_CHEGOU, cr.MOTIVO_SEM_GESTO)


def test_voltar_ao_chip_da_busca_desfaz_o_pedido(diario_a16: Path, fechar: list[Any]) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    _o_conectar_no_gesto(mesa, busca, QUARTO)

    assert mesa.chip(VARANDA)["status"] == "ok"
    assert mesa.chip(QUARTO)["status"] == "ok"
    rm.o_usuario_pareia(mesa.relogio, mesa.mundo, mesa.central, VERDE)
    busca.soltar()
    (fim,) = mesa.esperar()
    assert (fim.estado, fim.destino) == (cr.CHEGOU, QUARTO), fim
    assert onde_buscou(mesa.mundo) == [rm.HCIS[QUARTO]], "a janela andou sem pedido"


def test_o_pedido_que_a_busca_nao_atendeu_nao_vale_para_a_proxima(
    diario_a16: Path, fechar: list[Any],
) -> None:
    mundo = mundo_da_madrugada()
    mundo.pareado(VARANDA, ROXO, conectado=False)
    mesa = Mesa(mundo)
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    _o_conectar_no_gesto(mesa, busca, SALA)

    assert mesa.chip(QUARTO)["status"] == "ok"
    mundo.apertar_ps(ROXO)
    busca.soltar()
    (voltou,) = mesa.esperar()
    assert (voltou.estado, voltou.motivo, voltou.aparelho) == (
        cr.CHEGOU, cr.MOTIVO_PELO_PAREAMENTO_ANTIGO, ROXO), voltou

    rm.o_usuario_pareia(mesa.relogio, mundo, mesa.central, VERDE)
    fim = mesa.central.conectar(VARANDA)
    assert (fim.estado, fim.aparelho, fim.destino) == (cr.CHEGOU, VERDE, VARANDA), fim
    assert onde_buscou(mundo) == [rm.HCIS[SALA], rm.HCIS[VARANDA]]


@pytest.mark.parametrize(("onde_busca", "chip"), PARES)
def test_a_tela_mostra_a_busca_no_adaptador_do_chip(
    diario_a16: Path, a08_a16: Any, monkeypatch: pytest.MonkeyPatch, onde_busca: str, chip: str,
) -> None:
    mundo = mundo_da_madrugada()
    relogio = rm.Relogio()
    ensaio = Ensaio(a08_a16, monkeypatch, mundo, relogio)
    busca = BuscaDePe(relogio)
    try:
        ensaio.cena()
        ensaio.gesto("escolher-adaptador", alvo=id_da_tela(onde_busca))
        assert busca.dentro.wait(5.0), "a central não abriu a janela"

        ensaio.cena()
        assert ensaio.gesto("escolher-adaptador", alvo=id_da_tela(chip)) == {"armou": True}
        assert ensaio.ponte.chamadas[-1] == ("radio.mover", {"destino": id_da_tela(chip)})
        de_pe = BuscaDePe(relogio)
        busca.soltar()
        assert de_pe.dentro.wait(5.0), "a janela nova não abriu"
        busca = de_pe
        assert onde_buscou(mundo) == [rm.HCIS[onde_busca], rm.HCIS[chip]]

        campos = ensaio.tique()
        cena = dict(a08_a16._CENA_NA_TELA)
        assert cena["ocupado"] is False
        assert cena["aberto"] == cena["destino_do_conectar"] == id_da_tela(chip)
        acesos = [lid for aceso, lid in CHIP.findall(campos["radio-moldes"]) if aceso == "true"]
        assert acesos == [id_da_tela(chip)]
        _a_busca_acende_so_no(campos, a08_a16, chip)
    finally:
        busca.soltar()
        ensaio.fechar()


@pytest.mark.parametrize(("destino", "chip"), MOVERES)
def test_o_chip_leva_o_mover_do_mesmo_controle(
    diario_a16: Path, fechar: list[Any], destino: str, chip: str,
) -> None:
    mundo = mundo_da_madrugada()
    mundo.escrever(rm.no_de(SALA, VERMELHO), bd.APARELHO, "Alias", "s", "Lia", espera=1.0)
    mesa = Mesa(mundo)
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    _o_mover_no_gesto(mesa, busca, destino)

    resposta = mesa.chip(chip)
    assert resposta["status"] == "ok", resposta
    assert (resposta["movimento"]["aparelho"], resposta["movimento"]["destino"]) == (
        VERMELHO, chip)

    mesa.relogio.agendar(1.0, lambda: mundo.segurar_ps_create(VERDE))
    mesa.relogio.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))
    busca.soltar()
    (fim,) = mesa.esperar()
    assert (fim.estado, fim.aparelho, fim.destino) == (cr.CHEGOU, VERMELHO, chip), fim
    assert chip not in fim.origens, "o destino novo ficou como origem"
    assert fim.nome == "Lia"
    assert [(c.rsplit("/", 1)[0], bd.endereco_do_aparelho(c)) for c, _a in mundo.metodos("Pair")
            ] == [(rm.HCIS[chip], VERMELHO)]
    assert mundo.onde_esta(rm.uniq(VERMELHO)) == chip
    assert mesa.objeto(chip, VERMELHO)["Alias"] == "Lia"
    assert onde_buscou(mundo) == [rm.HCIS[destino], rm.HCIS[chip]]
    _a_janela_de_cada_um_fechou(mundo)


def test_o_mesmo_controle_pedido_de_novo_tambem_segue_a_caixa(
    diario_a16: Path, fechar: list[Any],
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    _o_mover_no_gesto(mesa, busca, QUARTO)

    resposta = mesa.ponte.resultado("radio.mover", aparelho=rm.uniq(VERMELHO), destino=VARANDA)
    assert resposta["status"] == "ok", resposta
    mesa.relogio.agendar(2.0, lambda: mesa.mundo.segurar_ps_create(VERMELHO))
    busca.soltar()
    (fim,) = mesa.esperar()
    assert (fim.estado, fim.aparelho, fim.destino) == (cr.CHEGOU, VERMELHO, VARANDA), fim


def test_o_destino_novo_nao_vira_origem(diario_a16: Path, fechar: list[Any]) -> None:
    mundo = mundo_da_madrugada()
    mesa = Mesa(mundo)
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    fins: list[cr.Movimento] = []
    fio = threading.Thread(target=lambda: fins.append(mesa.central.mover(VERMELHO, QUARTO)),
                           name="hefesto-central-mover")
    fio.start()
    assert busca.dentro.wait(5.0)
    assert mesa.chip(SALA)["status"] == "ok"
    mundo.fisicos[VERMELHO].hz = 0.0
    mesa.relogio.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))
    busca.soltar()
    fio.join(timeout=15.0)

    (pendente,) = fins
    assert (pendente.estado, pendente.passo, pendente.destino) == (
        cr.ESPERANDO, cr.PASSO_CONFERINDO, SALA), pendente
    assert SALA not in pendente.origens
    mesa.central.vigiar()
    assert mesa.de(VERMELHO).estado == cr.ESPERANDO, "a vigia disse «voltou»"
    mundo.fisicos[VERMELHO].hz = 250.0
    mesa.central.vigiar()
    fim = mesa.de(VERMELHO)
    assert (fim.estado, fim.destino) == (cr.CHEGOU, SALA), fim


def test_outro_aparelho_e_adaptador_fora_da_maquina_seguem_recusados(
    diario_a16: Path, fechar: list[Any],
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    _o_mover_no_gesto(mesa, busca, QUARTO)

    assert mesa.ponte.resultado("radio.mover", aparelho=rm.uniq(AZUL),
                                destino=VARANDA)["status"] == "ocupado"
    assert mesa.chip(FORA_DA_MAQUINA)["status"] == "ocupado"
    busca.soltar()
    mesa.esperar()
    assert onde_buscou(mesa.mundo) == [rm.HCIS[QUARTO]]

    mesa2 = Mesa(mundo_da_madrugada())
    fechar.append(mesa2.fechar)
    busca2 = BuscaDePe(mesa2.relogio)
    fechar.append(busca2.soltar)
    _o_conectar_no_gesto(mesa2, busca2, QUARTO)
    assert mesa2.chip(FORA_DA_MAQUINA)["status"] == "ocupado"
    threading.Timer(0.2, busca2.soltar).start()
    assert mesa2.ponte.resultado("radio.mover", aparelho=rm.uniq(AZUL),
                                 destino=VARANDA)["status"] == "ok"
    mesa2.esperar()
    assert onde_buscou(mesa2.mundo) == [rm.HCIS[QUARTO], rm.HCIS[VARANDA]]


class ParPreso:
    def __init__(self, mesa: Any, fechar: list[Any]) -> None:
        self.dentro, self.portao = threading.Event(), threading.Event()
        chamar = mesa.mundo.chamar

        def segurar(destino: str, caminho: str, interface: str, metodo: str, *a: Any, **k: Any
                    ) -> Any:
            if metodo == "Pair" and not self.portao.is_set():
                self.dentro.set()
                self.portao.wait(30.0)
                volta = chamar(destino, caminho, interface, metodo, *a, **k)
                mesa.mundo.pair_falha = False
                return volta
            return chamar(destino, caminho, interface, metodo, *a, **k)

        mesa.mundo.chamar = segurar
        fechar.append(lambda: self.portao.set())

    def soltar_e_segurar(self) -> None:
        self.dentro.clear()
        portao, self.portao = self.portao, threading.Event()
        portao.set()


def _abrir_o_conectar(mesa: Mesa, palpite: str) -> None:
    aberto, durante = threading.Event(), mesa.relogio.durante

    def esperar_a_abertura() -> None:
        aberto.wait(10.0)
        if durante is not None:
            durante()

    mesa.relogio.durante = esperar_a_abertura
    resposta = mesa.ponte.resultado(
        "radio.busca.set", ligada=True, destino=palpite, palpite=True)
    aberto.set()
    assert resposta["status"] == "ok", resposta


def _segura_ate_parear(mesa: Mesa, controle: str, depois_de: float = 0.5) -> None:
    comeca = mesa.relogio() + depois_de

    def durante() -> None:
        fisico = mesa.mundo.fisicos[controle]
        if mesa.relogio() < comeca or fisico.conectado_em:
            return
        mesa.mundo.segurar_ps_create(controle)
        for adaptador in TRES:
            if mesa.mundo.objeto(adaptador, controle) is not None:
                _ouvir(mesa.mundo, adaptador, controle)

    mesa.relogio.durante = durante


@pytest.mark.parametrize("falha", [False, True], ids=["pareou", "nao-pareou"])
@pytest.mark.parametrize(("onde", "outro"), PARES)
def test_escolher_durante_o_pareamento_leva_o_controle_ao_escolhido(
    diario_a16: Path, fechar: list[Any], onde: str, outro: str, falha: bool,
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    preso = ParPreso(mesa, fechar)
    mesa.mundo.pair_falha = falha
    rm.o_usuario_pareia(mesa.relogio, mesa.mundo, mesa.central, VERDE)
    _abrir_o_conectar(mesa, onde)
    assert preso.dentro.wait(5.0), mesa.central.movimentos()

    comeco = time.monotonic()
    resposta = mesa.chip(outro)
    assert time.monotonic() - comeco < 2.0, "a escolha esperou o passo terminar"
    assert (resposta["status"], resposta["movimento"]["destino"]) == ("ok", outro), resposta
    (publicado,) = mesa.central.publicar()["movimentos"]
    assert (publicado["aparelho"], publicado["destino"]) == (VERDE, outro)
    _segura_ate_parear(mesa, VERDE)
    preso.portao.set()
    (fim,) = mesa.esperar()
    assert (fim.estado, fim.aparelho, fim.destino) == (cr.CHEGOU, VERDE, outro), fim
    assert mesa.mundo.onde_esta(rm.uniq(VERDE)) == outro
    assert mesa.mundo.objeto(onde, VERDE) is None, "o pareamento de antes ficou"
    _a_janela_de_cada_um_fechou(mesa.mundo)


@pytest.mark.parametrize("escolha", TRES)
@pytest.mark.parametrize("palpite", [SALA, QUARTO])
def test_quem_pede_para_parear_espera_a_escolha_do_adaptador(
    diario_a16: Path, fechar: list[Any], palpite: str, escolha: str,
) -> None:
    mundo = mundo_da_madrugada()
    mundo.pareado(SALA, ROXO, conectado=False, host=False)
    mesa = Mesa(mundo)
    fechar.append(mesa.fechar)
    antes: list[Any] = []
    _segura_ate_parear(mesa, ROXO)
    mesa.relogio.agendar(8.0, lambda: antes.extend([
        mundo.metodos("Pair"), mesa.central.publicar()["pedindo"], mesa.chip(escolha)["status"]]))
    _abrir_o_conectar(mesa, palpite)
    (fim,) = mesa.esperar()
    assert antes[0] == [] and antes[2] == "ok", "pareou no palpite, sem a escolha"
    assert [p["aparelho"] for p in antes[1]] == [ROXO], "quem pede sumiu da tela"
    assert (fim.estado, fim.aparelho, fim.destino) == (cr.CHEGOU, ROXO, escolha), fim


def test_com_um_adaptador_so_quem_pede_entra_sozinho(diario_a16: Path, fechar: list[Any]) -> None:
    mundo = rm.RadioDeMentira(adaptadores=(SALA,))
    mundo.pareado(SALA, ROXO, conectado=False, host=False)
    mesa = Mesa(mundo)
    fechar.append(mesa.fechar)
    mesa.relogio.agendar(0.5, lambda: (mundo.segurar_ps_create(ROXO),
                                       _ouvir(mundo, SALA, ROXO)))
    mesa.relogio.durante = lambda: (mundo.segurar_ps_create(ROXO)
                                    if mundo.fisicos[ROXO].pareando else None)
    _abrir_o_conectar(mesa, SALA)
    (fim,) = mesa.esperar()
    assert (fim.estado, fim.aparelho, fim.destino) == (cr.CHEGOU, ROXO, SALA), fim


@pytest.mark.parametrize("cedo", [False, True], ids=["um-depois-do-outro", "antes-de-acabar"])
def test_quatro_em_sequencia_vao_cada_um_ao_seu_adaptador(
    diario_a16: Path, fechar: list[Any], cedo: bool,
) -> None:
    mundo = rm.RadioDeMentira()
    mundo.fisicos.update({c: rm.Fisico(c, rm.CLASSE_DE_CONTROLE) for c in QUATRO})
    mesa = Mesa(mundo)
    fechar.append(mesa.fechar)
    preso = ParPreso(mesa, fechar)
    escolheu, faltam = threading.Event(), list(QUATRO)
    fechar.append(escolheu.set)

    def durante() -> None:
        if [m.passo for m in mesa.central.movimentos() if m.em_curso] == [cr.PASSO_GESTO]:
            escolheu.wait(10.0)
            if len(faltam) > len(QUATRO) - pedidos:
                rm.o_usuario_pareia(mesa.relogio, mundo, mesa.central, faltam.pop(0))

    mesa.relogio.durante = durante
    destinos = (SALA, QUARTO, SALA, VARANDA)
    for pedidos, destino in enumerate(destinos, 1):
        escolheu.clear()
        assert mesa.ponte.resultado(
            "radio.busca.set", ligada=True, destino=SALA, palpite=True)["status"] == "ok"
        assert mesa.chip(destino)["status"] == "ok"
        escolheu.set()
        if cedo and pedidos > 1:
            preso.soltar_e_segurar()
        assert preso.dentro.wait(10.0), mesa.central.movimentos()
        if not cedo:
            preso.soltar_e_segurar()
            mesa.esperar()
    preso.portao.set()
    mesa.esperar()
    assert [mundo.onde_esta(rm.uniq(c)) for c in QUATRO] == list(destinos)


@pytest.mark.parametrize("controle", QUATRO)
def test_o_controle_de_outro_adaptador_troca_no_meio_do_pareamento(
    diario_a16: Path, fechar: list[Any], controle: str,
) -> None:
    mundo = rm.RadioDeMentira()
    for c in QUATRO:
        mundo.pareado(SALA, c, nome="Lia" if c == controle else "")
    mesa = Mesa(mundo)
    fechar.append(mesa.fechar)
    preso = ParPreso(mesa, fechar)
    _segura_ate_parear(mesa, controle, 4.0)
    assert mesa.central.comecar_a_mover(controle, QUARTO).estado == cr.ESPERANDO
    assert preso.dentro.wait(5.0), mesa.central.movimentos()
    assert mesa.central.comecar_a_mover(controle, VARANDA).destino == VARANDA
    preso.portao.set()
    (fim,) = mesa.esperar()
    assert (fim.estado, fim.destino, fim.nome) == (cr.CHEGOU, VARANDA, "Lia"), fim
    assert {c: mundo.onde_esta(rm.uniq(c)) for c in QUATRO} == {
        c: VARANDA if c == controle else SALA for c in QUATRO}


def test_a_tela_acende_o_escolhido_durante_o_pareamento_e_o_log_diz_o_adaptador(
    diario_a16: Path, a08_a16: Any, monkeypatch: pytest.MonkeyPatch, fechar: list[Any],
    capsys: pytest.CaptureFixture[str],
) -> None:
    ensaio = Ensaio(a08_a16, monkeypatch, mundo_da_madrugada(), rm.Relogio())
    fechar.append(ensaio.fechar)
    preso = ParPreso(ensaio, fechar)
    ensaio.cena()
    rm.o_usuario_pareia(ensaio.relogio, ensaio.mundo, ensaio.central, VERDE)
    ensaio.gesto("conectar-aparelho")
    pedido = ensaio.ponte.chamadas[-1][1]
    assert pedido["palpite"] is True
    outro = next(a for a in TRES if id_da_tela(a) != pedido["destino"])
    assert preso.dentro.wait(5.0), ensaio.central.movimentos()
    ensaio.cena()
    assert ensaio.gesto("escolher-adaptador", alvo=id_da_tela(outro)) == {"armou": True}
    campos = ensaio.tique()
    acesos = [lid for aceso, lid in CHIP.findall(campos["radio-moldes"]) if aceso == "true"]
    assert acesos == [id_da_tela(outro)]
    assert f"→ {outro}".upper() in capsys.readouterr().out.upper()
    ensaio.relogio.agendar(5.0, lambda: ensaio.mundo.segurar_ps_create(VERDE))
    preso.portao.set()
    ensaio.esperar_a_central(de=VERDE)
    assert ensaio.mundo.onde_esta(rm.uniq(VERDE)) == outro


def _o_verde_pareou_e_nao_conectou(mesa: Mesa, destino: str) -> cr.Movimento:
    mesa.mundo.pair_mente = True
    rm.o_usuario_pareia(mesa.relogio, mesa.mundo, mesa.central, VERDE)
    feito = mesa.central.conectar(destino)
    assert (feito.estado, feito.passo, feito.aparelho) == (
        cr.ESPERANDO, cr.PASSO_CONFERINDO, VERDE)
    assert mesa.objeto(destino, VERDE)["Paired"] is True
    return feito


def _sem_a_trava(trabalho: Any) -> None:
    with diario_do_radio.trava_do_radio("vigia"):
        fio = threading.Thread(target=trabalho, name="hefesto-central-vigia")
        fio.start()
        fio.join(timeout=10.0)
        assert not fio.is_alive()


@pytest.mark.parametrize("destino", TRES)
def test_o_nao_chegou_sem_a_trava_deve_a_meia_chave_e_o_usuario_sai_na_faxina(
    diario_a16: Path, fechar: list[Any], destino: str,
) -> None:
    mesa = Mesa(mundo_da_madrugada(), prazo_da_trava_s=0.2)
    fechar.append(mesa.fechar)
    feito = _o_verde_pareou_e_nao_conectou(mesa, destino)
    mesa.relogio.agora = feito.prazo_desde + cr.PRAZO_DO_PENDENTE_S

    _sem_a_trava(mesa.central.vigiar)
    fim = mesa.de(VERDE)
    assert (fim.estado, fim.motivo) == (cr.NAO_CHEGOU, cr.MOTIVO_PRAZO)
    assert not mesa.central.em_curso
    assert mesa.mundo.lapides == [], "a chave saiu sem a trava"

    assert mesa.central.tirar_as_meias_chaves() == ((destino, VERDE),)
    assert mesa.mundo.objeto(destino, VERDE) is None, "a meia chave ficou no adaptador"
    assert mesa.mundo.lapides == [(destino, VERDE)]
    assert mesa.mundo.objeto(SALA, VERMELHO) is not None
    assert mesa.mundo.objeto(SALA, AZUL) is not None
    assert mesa.central.tirar_as_meias_chaves() == (), "a mesma chave saiu duas vezes"


def _o_nome_na_maquina(aparelho: str) -> str:
    nomes = maquina.nomes_dos_controles(maquina.carregar_maquina())
    return nomes.get(rm.uniq(aparelho), "")


def _quatro_com_nome(fechar: list[Any]) -> Mesa:
    mundo = rm.RadioDeMentira()
    for controle, nome in NOMES_DOS_QUATRO.items():
        mundo.pareado(SALA, controle, nome=nome)
        assert maquina.gravar_o_nome_do_controle(controle, nome)
    mesa = Mesa(mundo)
    fechar.append(mesa.fechar)
    mesa.central.cuidar_dos_nomes()
    return mesa


async def _no_laco(controle: str) -> None:
    assert maquina.gravar_o_mudo_do_microfone(controle, False)
    assert maquina.gravar_maquina({"controles": {rm.uniq(controle): {"cor": "Cosmic Red"}}})


NOMES_DOS_QUATRO = {VERMELHO: "Sala", AZUL: "Quarto", VERDE: "Varanda", ROXO: "Visita"}


@pytest.mark.parametrize("gesto", [
    "pareia-de-novo", "pareia-devagar", "outro-adaptador", "vai-ao-cabo", "reinicia",
    "grava-o-microfone"])
def test_o_nome_dado_fica_com_os_quatro_controles(fechar: list[Any], gesto: str) -> None:
    mesa = _quatro_com_nome(fechar)
    central, onde = mesa.central, SALA
    if gesto == "reinicia":
        for controle in NOMES_DOS_QUATRO:
            mesa.mundo.parear_por_fora(SALA, controle)
        outra = Mesa(mesa.mundo)
        fechar.append(outra.fechar)
        central = outra.central
    for controle in NOMES_DOS_QUATRO:
        if gesto in ("pareia-de-novo", "pareia-devagar"):
            mesa.mundo.remover_por_fora(SALA, controle)
            if gesto == "pareia-devagar":
                central.cuidar_dos_nomes()
            mesa.mundo.parear_por_fora(SALA, controle)
        elif gesto == "outro-adaptador":
            onde = QUARTO
            mesa.mundo.parear_por_fora(QUARTO, controle)
        elif gesto == "vai-ao-cabo":
            mesa.mundo.para_o_cabo(controle)
        elif gesto == "grava-o-microfone":
            asyncio.run(_no_laco(controle))
            assert maquina.gravar_o_mudo_do_microfone(controle, True)
    central.cuidar_dos_nomes()
    central.cuidar_dos_nomes()
    assert {c: _o_nome_na_maquina(c) for c in NOMES_DOS_QUATRO} == NOMES_DOS_QUATRO
    assert {c: mesa.objeto(onde, c)["Alias"] for c in NOMES_DOS_QUATRO} == NOMES_DOS_QUATRO


def test_o_nome_trocado_no_sistema_vale_no_mesmo_pareamento(fechar: list[Any]) -> None:
    mesa = _quatro_com_nome(fechar)
    mesa.mundo.parear_por_fora(QUARTO, AZUL)
    mesa.central.cuidar_dos_nomes()
    mesa.dono.escrever_propriedade(
        rm.no_de(SALA, AZUL), bd.APARELHO, "Alias", "s", "Estudo", quem="sistema")
    mesa.central.cuidar_dos_nomes()
    assert _o_nome_na_maquina(AZUL) == "Estudo"
    mesa.dono.escrever_propriedade(
        rm.no_de(SALA, AZUL), bd.APARELHO, "Alias", "s", "DualSense Wireless Controller",
        quem="sistema")
    mesa.central.cuidar_dos_nomes()
    assert _o_nome_na_maquina(AZUL) == "Estudo", "o Alias de fábrica apagou o nome guardado"


def test_dois_nomes_seguidos_ficam_no_segundo(fechar: list[Any]) -> None:
    mesa = _quatro_com_nome(fechar)
    for nome in ("Primeiro", "Segundo", "Terceiro"):
        mesa.dono.escrever_propriedade(
            rm.no_de(SALA, VERDE), bd.APARELHO, "Alias", "s", f"Antes de {nome}", quem="janela")
        assert maquina.gravar_o_nome_do_controle(VERDE, nome)
        mesa.central.cuidar_dos_nomes()
        assert _o_nome_na_maquina(VERDE) == nome, "o espelho do nome velho venceu o novo"
    assert mesa.objeto(SALA, VERDE)["Alias"] == "Terceiro"


def test_apagar_na_tela_devolve_o_alias_de_fabrica_em_todo_adaptador(fechar: list[Any]) -> None:
    mesa = _quatro_com_nome(fechar)
    mesa.mundo.parear_por_fora(QUARTO, ROXO)
    mesa.central.cuidar_dos_nomes()
    assert maquina.gravar_o_nome_do_controle(ROXO, None)
    mesa.central.cuidar_dos_nomes()
    mesa.central.cuidar_dos_nomes()
    assert _o_nome_na_maquina(ROXO) == ""
    for adaptador in (SALA, QUARTO):
        assert mesa.objeto(adaptador, ROXO)["Alias"] != NOMES_DOS_QUATRO[ROXO], adaptador
    assert maquina.gravar_o_nome_do_controle(AZUL, None)
    mesa.mundo.remover_por_fora(SALA, AZUL)
    mesa.mundo.pareado(QUARTO, AZUL, nome=NOMES_DOS_QUATRO[AZUL])
    mesa.central.cuidar_dos_nomes()
    assert _o_nome_na_maquina(AZUL) == "", "o Alias do adaptador novo trouxe de volta o nome apagado"


def test_o_documento_que_nao_se_le_nao_apaga_nome_nenhum(fechar: list[Any]) -> None:
    mesa = _quatro_com_nome(fechar)
    caminho = maquina.caminho_da_maquina()
    inteiro = caminho.read_text(encoding="utf-8")
    for estrago in (lambda: caminho.write_text(inteiro[:-9], encoding="utf-8"), caminho.unlink):
        estrago()
        assert mesa.central.cuidar_dos_nomes() is None
        assert {c: mesa.objeto(SALA, c)["Alias"] for c in NOMES_DOS_QUATRO} == NOMES_DOS_QUATRO
    caminho.write_text(inteiro, encoding="utf-8")
    mesa.central.cuidar_dos_nomes()
    assert {c: _o_nome_na_maquina(c) for c in NOMES_DOS_QUATRO} == NOMES_DOS_QUATRO


def test_o_nome_de_fabrica_sem_o_name_do_bluez_nao_vira_nome_dado(fechar: list[Any]) -> None:
    mundo = rm.RadioDeMentira()
    mundo.pareado(SALA, VERMELHO, nome="Wireless Controller")
    del mundo.objeto(SALA, VERMELHO)["Name"]  # type: ignore[index]
    mesa = Mesa(mundo)
    fechar.append(mesa.fechar)
    mesa.central.cuidar_dos_nomes()
    assert _o_nome_na_maquina(VERMELHO) == ""


@pytest.mark.parametrize("quando", ["antes", "durante"])
def test_o_mover_leva_o_nome_da_maquina_e_nao_o_alias_velho(
    diario_a16: Path, fechar: list[Any], quando: str,
) -> None:
    mundo = rm.RadioDeMentira()
    mundo.pareado(SALA, VERMELHO, nome="Velho")
    mesa = Mesa(mundo)
    fechar.append(mesa.fechar)

    def gravar() -> None:
        assert maquina.gravar_o_nome_do_controle(VERMELHO, "Novo")

    if quando == "antes":
        gravar()
    else:
        assert maquina.gravar_o_nome_do_controle(VERMELHO, "Velho")
        mesa.relogio.agendar(1.0, gravar)
    mesa.relogio.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))
    movimento = mesa.central.mover(VERMELHO, QUARTO)
    assert (movimento.estado, movimento.nome) == (cr.CHEGOU, "Novo" if quando == "antes" else "Velho")
    assert mesa.objeto(QUARTO, VERMELHO)["Alias"] == "Novo"


class NomesEmMemoria:
    def ler(self) -> dict[str, str]:
        return {}

    def gravar(self, aparelho: str, nome: str | None) -> bool:
        return True


def test_o_fio_da_faxina_paga_a_meia_chave_devida_sozinho(
    diario_a16: Path, fechar: list[Any],
) -> None:
    mesa = Mesa(mundo_da_madrugada(), prazo_da_trava_s=0.2, nomes=NomesEmMemoria())
    fechar.append(mesa.fechar)
    feito = _o_verde_pareou_e_nao_conectou(mesa, VARANDA)
    mesa.relogio.agora = feito.prazo_desde + cr.PRAZO_DO_PENDENTE_S
    _sem_a_trava(mesa.central.vigiar)
    assert mesa.mundo.objeto(VARANDA, VERDE) is not None

    mesa.central.comecar_a_faxina(intervalo_s=60.0)
    fim = time.monotonic() + 10.0
    while mesa.mundo.objeto(VARANDA, VERDE) is not None and time.monotonic() < fim:
        time.sleep(0.05)
    assert mesa.mundo.objeto(VARANDA, VERDE) is None, "o fio da faxina não pagou a dívida"
    assert mesa.mundo.lapides == [(VARANDA, VERDE)]


@pytest.mark.parametrize("destino", TRES)
def test_a_meia_chave_devida_sai_antes_do_conectar_seguinte_ali(
    diario_a16: Path, fechar: list[Any], destino: str,
) -> None:
    mesa = Mesa(mundo_da_madrugada(), prazo_da_trava_s=0.2)
    fechar.append(mesa.fechar)
    feito = _o_verde_pareou_e_nao_conectou(mesa, destino)
    mesa.relogio.agora = feito.prazo_desde + cr.PRAZO_DO_PENDENTE_S
    _sem_a_trava(mesa.central.vigiar)
    assert mesa.de(VERDE).estado == cr.NAO_CHEGOU

    mesa.mundo.pair_mente = False
    rm.o_usuario_pareia(mesa.relogio, mesa.mundo, mesa.central, VERDE)
    fim = mesa.central.conectar(destino)
    assert (fim.estado, fim.aparelho, fim.destino) == (cr.CHEGOU, VERDE, destino), fim
    assert mesa.mundo.lapides == [(destino, VERDE)]
    assert mesa.mundo.onde_esta(rm.uniq(VERDE)) == destino


@pytest.mark.parametrize("quem", ["conectar", "mover"])
@pytest.mark.parametrize("destino", (QUARTO, VARANDA))
def test_o_falhou_depois_do_pair_tira_a_meia_chave(
    diario_a16: Path, fechar: list[Any], destino: str, quem: str,
) -> None:
    mundo = mundo_da_madrugada()
    mundo.pair_mente = True
    mesa = Mesa(mundo)
    fechar.append(mesa.fechar)

    def quebrou(*_a: Any, **_k: Any) -> None:
        raise RuntimeError("o BlueZ caiu no meio")

    mesa.central._dar_o_nome = quebrou  # type: ignore[method-assign]
    alvo = VERDE if quem == "conectar" else VERMELHO
    rm.o_usuario_pareia(mesa.relogio, mundo, mesa.central, alvo)
    fim = (mesa.central.conectar(destino) if quem == "conectar"
           else mesa.central.mover(VERMELHO, destino))
    assert (fim.estado, fim.motivo, fim.aparelho) == (cr.NAO_CHEGOU, cr.MOTIVO_FALHOU, alvo)
    assert mundo.objeto(destino, alvo) is None, "a meia chave ficou no destino"
    assert (destino, alvo) in mundo.lapides
    assert mesa.central.tirar_as_meias_chaves() == ()


def test_a_vigia_que_levanta_no_prazo_deve_a_meia_chave(
    diario_a16: Path, fechar: list[Any],
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    feito = _o_verde_pareou_e_nao_conectou(mesa, QUARTO)
    mesa.relogio.agora = feito.prazo_desde + cr.PRAZO_DO_PENDENTE_S

    def quebrou(*_a: Any, **_k: Any) -> bool:
        raise RuntimeError("o BlueZ caiu no meio")

    mesa.central._chegou = quebrou  # type: ignore[method-assign]
    mesa.central.vigiar()
    fim = mesa.de(VERDE)
    assert (fim.estado, fim.motivo) == (cr.NAO_CHEGOU, cr.MOTIVO_PRAZO)
    assert mesa.central.tirar_as_meias_chaves() == ((QUARTO, VERDE),)
    assert mesa.mundo.objeto(QUARTO, VERDE) is None


def test_a_chave_devida_de_quem_conectou_depois_nao_sai(
    diario_a16: Path, fechar: list[Any],
) -> None:
    mesa = Mesa(mundo_da_madrugada(), prazo_da_trava_s=0.2)
    fechar.append(mesa.fechar)
    feito = _o_verde_pareou_e_nao_conectou(mesa, QUARTO)
    mesa.relogio.agora = feito.prazo_desde + cr.PRAZO_DO_PENDENTE_S
    _sem_a_trava(mesa.central.vigiar)

    mesa.mundo.fisicos[VERDE].host = QUARTO
    mesa.mundo.apertar_ps(VERDE)
    assert mesa.mundo.onde_esta(rm.uniq(VERDE)) == QUARTO
    assert mesa.central.tirar_as_meias_chaves() == ()
    assert mesa.mundo.objeto(QUARTO, VERDE) is not None and mesa.mundo.lapides == []


@pytest.mark.parametrize("quem", ["conectar", "mover"])
def test_a_janela_de_antes_fecha_no_pedido_sem_esperar_o_gesto(
    diario_a16: Path, fechar: list[Any], quem: str,
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    if quem == "conectar":
        _o_conectar_no_gesto(mesa, busca, QUARTO)
    else:
        _o_mover_no_gesto(mesa, busca, QUARTO)

    assert mesa.chip(VARANDA)["status"] == "ok"
    de_pe = BuscaDePe(mesa.relogio)
    fechar.append(de_pe.soltar)
    busca.soltar()
    assert de_pe.dentro.wait(5.0), "a janela nova não abriu"
    assert onde_buscou(mesa.mundo) == [rm.HCIS[QUARTO], rm.HCIS[VARANDA]]
    assert mesa.mundo.propriedade_do_adaptador(QUARTO, "Discovering") is False
    assert mesa.mundo.propriedade_do_adaptador(VARANDA, "Discovering") is True
    assert mesa.no_gesto().destino == VARANDA


class PonteQueSegura:
    def __init__(self, mundo: rm.RadioDeMentira, onde: str) -> None:
        self.mundo, self.onde = mundo, onde
        self.dentro, self.portao = threading.Event(), threading.Event()

    def __call__(self, adaptador: str, aparelho: str) -> tuple[bool, str]:
        if adaptador == self.onde and not self.portao.is_set():
            self.dentro.set()
            self.portao.wait(30.0)
        return self.mundo.esquecer_na_ponte(adaptador, aparelho)

    def soltar(self) -> None:
        self.portao.set()


@pytest.mark.parametrize(("passo", "segura_em", "buscou"), [
    (cr.PASSO_PREPARANDO, QUARTO, [VARANDA]),
    (cr.PASSO_DESLIGANDO, SALA, [QUARTO, VARANDA]),
])
def test_o_chip_antes_do_gesto_leva_o_mover_e_so_pareia_no_destino_novo(
    diario_a16: Path, fechar: list[Any], passo: str, segura_em: str, buscou: list[str],
) -> None:
    mundo = mundo_da_madrugada()
    mundo.pareado(QUARTO, VERMELHO, conectado=False, host=False)
    mesa = Mesa(mundo)
    fechar.append(mesa.fechar)
    ponte = PonteQueSegura(mundo, segura_em)
    fechar.append(ponte.soltar)
    mesa.central._esquecer_na_ponte = ponte
    assert mesa.central.comecar_a_mover(VERMELHO, QUARTO).estado == cr.ESPERANDO
    assert ponte.dentro.wait(5.0), "o «Mover» não chegou ao passo"
    assert mesa.de(VERMELHO).passo == passo

    resposta = mesa.chip(VARANDA)
    assert resposta["status"] == "ok", resposta
    mesa.relogio.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))
    ponte.soltar()
    (fim,) = mesa.esperar()
    assert (fim.estado, fim.aparelho, fim.destino) == (cr.CHEGOU, VERMELHO, VARANDA), fim
    assert onde_buscou(mundo) == [rm.HCIS[b] for b in buscou]
    buscas = [(m, onde) for m, onde, _q in mundo.linha_do_tempo
              if m in ("StartDiscovery", "StopDiscovery")]
    for antes in buscou[:-1]:
        assert buscas.index(("StopDiscovery", antes)) < buscas.index(("StartDiscovery", VARANDA))
    assert onde_pareou(mundo) == [rm.HCIS[VARANDA]]
    assert mundo.objeto(QUARTO, VERMELHO) is None and mundo.objeto(SALA, VERMELHO) is None


def test_o_mover_que_muda_de_destino_tira_a_sobra_dele_no_destino_novo(
    diario_a16: Path, fechar: list[Any],
) -> None:
    mundo = mundo_da_madrugada()
    mundo._achar(VARANDA, mundo.fisicos[VERMELHO])
    mesa = Mesa(mundo)
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    _o_mover_no_gesto(mesa, busca, QUARTO)

    assert mesa.chip(VARANDA)["status"] == "ok"
    mesa.relogio.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))
    busca.soltar()
    (fim,) = mesa.esperar()
    assert (fim.estado, fim.aparelho, fim.destino) == (cr.CHEGOU, VERMELHO, VARANDA), fim
    assert onde_pareou(mundo) == [rm.HCIS[VARANDA]]


def test_o_conectar_que_muda_de_destino_ignora_o_que_o_destino_novo_ja_conhecia(
    diario_a16: Path, fechar: list[Any],
) -> None:
    mundo = mundo_da_madrugada()
    mundo.fisicos[ROXO] = rm.Fisico(ROXO, rm.CLASSE_DE_CONTROLE)
    mundo._achar(VARANDA, mundo.fisicos[ROXO])
    mesa = Mesa(mundo)
    fechar.append(mesa.fechar)
    busca = BuscaDePe(mesa.relogio)
    fechar.append(busca.soltar)
    _o_conectar_no_gesto(mesa, busca, QUARTO)

    assert mesa.chip(VARANDA)["status"] == "ok"
    rm.o_usuario_pareia(mesa.relogio, mundo, mesa.central, VERDE)
    busca.soltar()
    (fim,) = mesa.esperar()
    assert (fim.estado, fim.aparelho, fim.destino) == (cr.CHEGOU, VERDE, VARANDA), fim
    assert [bd.endereco_do_aparelho(c) for c, _a in mundo.metodos("Pair")] == [VERDE]


@pytest.mark.parametrize(("onde_busca", "chip"), PARES)
def test_o_clique_de_volta_pela_tela_desfaz_o_pedido_que_a_busca_ainda_nao_levou(
    diario_a16: Path, a08_a16: Any, monkeypatch: pytest.MonkeyPatch, onde_busca: str, chip: str,
) -> None:
    mundo = mundo_da_madrugada()
    relogio = rm.Relogio()
    ensaio = Ensaio(a08_a16, monkeypatch, mundo, relogio)
    busca = BuscaDePe(relogio)
    try:
        ensaio.cena()
        ensaio.gesto("escolher-adaptador", alvo=id_da_tela(onde_busca))
        assert busca.dentro.wait(5.0), "a central não abriu a janela"
        ensaio.cena()
        assert ensaio.gesto("escolher-adaptador", alvo=id_da_tela(chip)) == {"armou": True}

        campos = ensaio.tique()
        _a_busca_acende_so_no(campos, a08_a16, chip)

        assert ensaio.gesto("escolher-adaptador", alvo=id_da_tela(onde_busca)) == {
            "armou": True}
        assert ensaio.ponte.chamadas[-1] == (
            "radio.mover", {"destino": id_da_tela(onde_busca)}), "o clique de volta não chegou"
        rm.o_usuario_pareia(relogio, mundo, ensaio.central, VERDE)
        busca.soltar()
        ensaio.esperar_a_central()
        assert onde_buscou(mundo) == [rm.HCIS[onde_busca]], "a busca foi para o chip desfeito"
        assert onde_pareou(mundo) == [rm.HCIS[onde_busca]]
        assert ensaio.cena()["aberto"] == id_da_tela(onde_busca)
    finally:
        busca.soltar()
        ensaio.fechar()


def _a_busca_acende_so_no(campos: dict[str, Any], a08_a16: Any, adaptador: str) -> None:
    ids = [lug["id"] for lug in a08_a16._CENA_NA_TELA["lugares"]]
    assert campos["radio-conectando"] == [
        "sim" if lid == id_da_tela(adaptador) else "" for lid in ids]
    for outro in TRES:
        cartao = _cartao(campos["radio-sala"], id_da_tela(outro))
        assert ("buscando" in cartao.split('"', 2)[1].split()) == (outro == adaptador), outro


def _o_bluetoothd_sai(mundo: rm.RadioDeMentira) -> None:
    mundo.bluez_de_pe = False
    mundo._emitir(bd.Sinal("dono", dono_novo=""))


def _o_bluetoothd_volta(mesa: Mesa) -> None:
    mesa.mundo.bluez_de_pe = True
    mesa.mundo._emitir(bd.Sinal("dono", dono_novo=rm.RadioDeMentira.DONO_DO_BLUEZ))
    fim = time.monotonic() + 5.0
    while mesa.dono.caminhos() is None and time.monotonic() < fim:
        time.sleep(0.01)
    assert mesa.dono.caminhos() is not None, "o dono não refotografou"


@pytest.mark.parametrize("quando_cala", ["no_veredito", "no_pagamento"])
def test_nao_sei_do_radio_nao_paga_a_meia_chave(
    diario_a16: Path, fechar: list[Any], quando_cala: str,
) -> None:
    mesa = Mesa(mundo_da_madrugada(), prazo_da_trava_s=0.2)
    fechar.append(mesa.fechar)
    feito = _o_verde_pareou_e_nao_conectou(mesa, QUARTO)
    mesa.relogio.agora = feito.prazo_desde + cr.PRAZO_DO_PENDENTE_S
    if quando_cala == "no_veredito":
        _o_bluetoothd_sai(mesa.mundo)
        mesa.central.vigiar()
    else:
        _sem_a_trava(mesa.central.vigiar)
        _o_bluetoothd_sai(mesa.mundo)
        assert mesa.central.tirar_as_meias_chaves() == ()
    fim = mesa.de(VERDE)
    assert (fim.estado, fim.motivo) == (cr.NAO_CHEGOU, cr.MOTIVO_PRAZO)
    assert mesa.mundo.lapides == []

    _o_bluetoothd_volta(mesa)
    assert mesa.central.tirar_as_meias_chaves() == ((QUARTO, VERDE),)
    assert mesa.mundo.objeto(QUARTO, VERDE) is None, "a meia chave ficou no adaptador"
    assert mesa.mundo.lapides == [(QUARTO, VERDE)]


def test_a_chave_que_nao_sumiu_nao_conta_como_paga(
    diario_a16: Path, fechar: list[Any],
) -> None:
    mesa = Mesa(mundo_da_madrugada(), prazo_da_trava_s=0.2)
    fechar.append(mesa.fechar)
    feito = _o_verde_pareou_e_nao_conectou(mesa, QUARTO)
    mesa.relogio.agora = feito.prazo_desde + cr.PRAZO_DO_PENDENTE_S
    _sem_a_trava(mesa.central.vigiar)

    mesa.central._esquecer = lambda _dono, _adaptador, _aparelho: False  # type: ignore[method-assign,assignment]
    assert mesa.central.tirar_as_meias_chaves() == ()
    assert mesa.mundo.objeto(QUARTO, VERDE) is not None
    del mesa.central._esquecer
    assert mesa.central.tirar_as_meias_chaves() == ((QUARTO, VERDE),)
    assert mesa.mundo.objeto(QUARTO, VERDE) is None
    pagas = [e for e in diario_do_radio.ler(caminhos=[diario_a16])
             if e["o_que"] == cr.ESQUECEU_A_MEIA_CHAVE]
    assert len(pagas) == 1, pagas


class TentativaPresa:
    def __init__(self, mesa: Any, motivo: str) -> None:
        self.central, self.motivo = mesa.central, motivo
        self.dentro, self.portao = threading.Event(), threading.Event()
        self.janela = threading.Event()
        mesa.relogio.durante = self._segurar

    def _segurar(self) -> None:
        if threading.current_thread().name != "hefesto-central-mover":
            return
        if self.dentro.is_set() and any(
                m.em_curso and m.passo == cr.PASSO_GESTO for m in self.central.movimentos()):
            self.janela.wait(30.0)
            return
        if self.portao.is_set():
            return
        if any(m.em_curso and m.passo == cr.PASSO_CONFERINDO and m.motivo == self.motivo
               for m in self.central.movimentos()):
            self.dentro.set()
            self.portao.wait(30.0)

    def soltar(self) -> None:
        self.portao.set()
        self.janela.set()


def _a_tentativa_presa(mesa: Any, motivo: str, onde: str, fechar: list[Any]) -> TentativaPresa:
    mesa.mundo.pair_mente = True
    presa = TentativaPresa(mesa, motivo)
    fechar.append(presa.soltar)
    rm.o_usuario_pareia(mesa.relogio, mesa.mundo, mesa.central, VERDE)
    assert mesa.central.comecar_a_conectar(onde).estado == cr.ESPERANDO
    assert presa.dentro.wait(5.0), mesa.central.movimentos()
    mesa.mundo.pair_mente = False
    return presa


MOMENTOS = {"conferindo": "", "sem-confirmacao": cr.MOTIVO_SEM_CONFIRMACAO}


@pytest.mark.parametrize("motivo", MOMENTOS.values(), ids=MOMENTOS.keys())
@pytest.mark.parametrize("pedido", ["chip", "procurar"])
@pytest.mark.parametrize(("onde", "outro"), PARES)
def test_escolher_outro_adaptador_larga_a_tentativa_presa(
    diario_a16: Path, fechar: list[Any], onde: str, outro: str, pedido: str, motivo: str,
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    presa = _a_tentativa_presa(mesa, motivo, onde, fechar)
    mesa.mundo.desligar(VERDE)
    threading.Timer(0.05, presa.portao.set).start()
    if pedido == "chip":
        assert mesa.chip(outro)["status"] == "ok"
    else:
        resposta = mesa.ponte.resultado("radio.busca.set", ligada=True, destino=outro)
        assert resposta["status"] == "ok", resposta
        assert resposta["busca"]["adaptador"] == outro
    rm.o_usuario_pareia(mesa.relogio, mesa.mundo, mesa.central, VERDE)
    presa.soltar()
    (fim,) = mesa.esperar()
    assert (fim.estado, fim.aparelho, fim.destino) == (cr.CHEGOU, VERDE, outro), fim
    assert onde_buscou(mesa.mundo) == [rm.HCIS[onde], rm.HCIS[outro]]
    assert mesa.mundo.objeto(onde, VERDE) is None, "a meia chave ficou no adaptador largado"


def test_procurar_no_mesmo_adaptador_recomeca_quem_ficou_sem_confirmacao(
    diario_a16: Path, fechar: list[Any],
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    presa = _a_tentativa_presa(mesa, cr.MOTIVO_SEM_CONFIRMACAO, SALA, fechar)
    threading.Timer(0.05, presa.soltar).start()
    resposta = mesa.ponte.resultado("radio.busca.set", ligada=True, destino=SALA)
    assert resposta["status"] == "ok", resposta
    assert onde_buscou(mesa.mundo) == [rm.HCIS[SALA], rm.HCIS[SALA]]


def test_o_mesmo_pedido_nao_derruba_quem_esta_chegando(
    diario_a16: Path, fechar: list[Any],
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    _a_tentativa_presa(mesa, "", SALA, fechar)
    antes = mesa.de(VERDE)
    assert mesa.central.comecar_a_mover(VERDE, SALA) == antes
    assert mesa.chip(SALA)["status"] == "ok"
    assert mesa.de(VERDE) == antes


def test_chamar_a_chave_nova_nao_segura_a_trava_do_radio(
    diario_a16: Path, fechar: list[Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    mesa = Mesa(mundo_da_madrugada())
    fechar.append(mesa.fechar)
    esperas: list[float] = []
    conectar = mesa.dono.conectar

    def anotar(caminho: str, *, espera: float = bd.ESPERA_DO_CONNECT_S, quem: str = "") -> Any:
        esperas.append(espera)
        return conectar(caminho, espera=espera, quem=quem)

    monkeypatch.setattr(mesa.dono, "conectar", anotar)
    mesa.mundo.pair_mente = True
    rm.o_usuario_pareia(mesa.relogio, mesa.mundo, mesa.central, VERDE)
    mesa.central.comecar_a_conectar(SALA)
    mesa.esperar()
    assert esperas, "a central não chamou a chave nova"
    assert max(esperas) < cr.PRAZO_DA_TRAVA_DO_GESTO_S, esperas


@pytest.mark.parametrize("caixa", TRES)
def test_a_caixa_vazia_se_abre_e_vira_o_destino(
    diario_a16: Path, a08_a16: Any, monkeypatch: pytest.MonkeyPatch, caixa: str,
) -> None:
    mundo = mundo_da_madrugada()
    relogio = rm.Relogio()
    ensaio = Ensaio(a08_a16, monkeypatch, mundo, relogio)
    busca = BuscaDePe(relogio)
    try:
        cena = ensaio.cena()
        for lug in cena["lugares"]:
            assert " disabled" not in a08_a16.html_do_lugar(lug, cena), lug["id"]
        lug = next(lg for lg in cena["lugares"] if lg["id"] == id_da_tela(caixa))
        if 'aria-expanded="true"' in a08_a16.html_do_lugar(lug, cena):
            ensaio.gesto("abrir-adaptador", alvo=id_da_tela(caixa))
            assert id_da_tela(caixa) in ensaio.cena()["fechados"], "a seta não fechou a caixa"
        ensaio.gesto("abrir-adaptador", alvo=id_da_tela(caixa))
        cena = ensaio.cena()
        assert a08_a16.o_lugar_aberto(cena) == cena["destino_do_conectar"] == id_da_tela(caixa)
        ensaio.gesto("conectar-aparelho")
        assert busca.dentro.wait(5.0), "a central não abriu a janela"
        assert onde_buscou(mundo) == [rm.HCIS[caixa]]
    finally:
        busca.soltar()
        ensaio.fechar()


@pytest.mark.parametrize("chip", TRES)
def test_o_chip_sem_busca_de_pe_liga_a_busca_nele(
    diario_a16: Path, a08_a16: Any, monkeypatch: pytest.MonkeyPatch, chip: str,
) -> None:
    mundo = mundo_da_madrugada()
    relogio = rm.Relogio()
    ensaio = Ensaio(a08_a16, monkeypatch, mundo, relogio)
    busca = BuscaDePe(relogio)
    try:
        ensaio.cena()
        assert ensaio.gesto("escolher-adaptador", alvo=id_da_tela(chip)) == {"armou": True}
        assert busca.dentro.wait(5.0), "a central não abriu a janela"
        cena = ensaio.cena()
        assert cena["procurando"] == a08_a16.PROCURAR_LIGADO
        assert a08_a16.SEGURE in a08_a16._molde_do_conectar(cena)
        assert onde_buscou(mundo) == [rm.HCIS[chip]]
    finally:
        busca.soltar()
        ensaio.fechar()


def test_nenhum_chip_fica_morto_com_a_tentativa_presa(
    diario_a16: Path, a08_a16: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    ensaio = Ensaio(a08_a16, monkeypatch, mundo_da_madrugada(), rm.Relogio())
    try:
        ensaio.central._guardar(cr.Movimento(
            VERDE, SALA, cr.ESPERANDO, cr.PASSO_CONFERINDO, motivo=cr.MOTIVO_SEM_CONFIRMACAO,
            e_controle=True, quando=time.time()))
        moldes = ensaio.tique()["radio-moldes"]
        assert len(CHIP.findall(moldes)) == len(TRES)
        assert moldes.count('data-gesto="escolher-adaptador"') == len(TRES)
        assert 'aria-disabled="true"' not in moldes
    finally:
        ensaio.fechar()


MACS = [f"aa:bb:cc:00:00:{n:02x}" for n in range(1, 5)]


LINKS = [
    LinkDeRadio(hci=f"hci{n % 2}", adaptador=f"02:fe:00:00:00:{n % 2:02x}", controle=mac)
    for n, mac in enumerate(MACS)
]


class Ponte:
    def __init__(self) -> None:
        self.soltos: list[str] = []

    def desconectar(self, link: LinkDeRadio) -> tuple[bool, str]:
        self.soltos.append(link.controle)
        return True, ""


class Handle:
    def __init__(self, mudo_ha: float | None, *, con: Any = ConnectionType.BT) -> None:
        self._leitura_vazia_desde = None if mudo_ha is None else time.monotonic() - mudo_ha
        self.ds_thread = True
        self.connected = True
        self.conType = con


def _mesa(ponte: Ponte, handles: dict[str, Handle], monkeypatch: Any) -> ConexoesSubsystem:
    backend = PyDualSenseController.__new__(PyDualSenseController)
    backend._io_lock = threading.RLock()
    backend._handles = cast(Any, handles)
    monkeypatch.setattr(conexoes, "_gravar_o_diario", lambda _veredito: True)
    subsystem = ConexoesSubsystem(
        vigia=VigiaDeZumbis(ponte=cast(PontePrivilegiada, ponte)),
        olhador=lambda: (list(LINKS), set(MACS), {("hci0", MACS[0])}, []),
    )
    subsystem._mudos = backend.mudos_pelo_radio
    return subsystem


def test_so_o_controle_calado_ha_um_minuto_pelo_radio_e_solto(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ponte = Ponte()
    handles = {
        MACS[0]: Handle(None),
        MACS[1]: Handle(SEGUNDOS_PARA_MUDO + 5),
        MACS[2]: Handle(SEGUNDOS_PARA_MUDO / 3),
        MACS[3]: Handle(SEGUNDOS_PARA_MUDO + 5, con=ConnectionType.USB),
    }
    subsystem = _mesa(ponte, handles, monkeypatch)
    with structlog.testing.capture_logs() as registros:
        subsystem.uma_volta(100.0)
    assert ponte.soltos == [MACS[1]]
    assert [r["event"] for r in registros if r["log_level"] == "warning"] == [
        "controle_mudo_solto"
    ]


def test_o_que_volta_mudo_nao_vira_laco_de_reconexao(monkeypatch: pytest.MonkeyPatch) -> None:
    ponte = Ponte()
    subsystem = _mesa(ponte, {MACS[0]: Handle(SEGUNDOS_PARA_MUDO + 5)}, monkeypatch)
    for volta in range(10):
        subsystem.uma_volta(100.0 + volta * 5.0)
    assert ponte.soltos == [MACS[0]]
    subsystem.uma_volta(100.0 + 601.0)
    assert ponte.soltos == [MACS[0], MACS[0]]


@pytest.mark.asyncio
async def test_o_servico_entrega_ao_vigia_quem_esta_mudo() -> None:
    class Controle:
        def mudos_pelo_radio(self) -> dict[str, float]:
            return {MACS[0].replace(":", ""): SEGUNDOS_PARA_MUDO}

    class Contexto:
        controller = Controle()

    ponte = Ponte()
    subsystem = ConexoesSubsystem(
        vigia=VigiaDeZumbis(ponte=cast(PontePrivilegiada, ponte)),
        olhador=lambda: (list(LINKS), set(MACS), {("hci0", MACS[0])}, []),
        intervalo_s=0.05,
    )
    await subsystem.start(cast(Any, Contexto()))
    prazo = time.monotonic() + 5.0
    while not ponte.soltos and time.monotonic() < prazo:
        time.sleep(0.02)
    await subsystem.stop()
    assert ponte.soltos == [MACS[0]]


DONGLE_A = "aa:bb:cc:00:00:11"


DONGLE_B = "aa:bb:cc:00:00:33"


SAO = "aa:bb:cc:00:00:22"


ZUMBI = "aa:bb:cc:00:00:44"


LINK_SAO = LinkDeRadio(hci="hci0", adaptador=DONGLE_A, controle=SAO)


LINK_ZUMBI = LinkDeRadio(hci="hci1", adaptador=DONGLE_B, controle=ZUMBI)


CONHECIDOS = {("hci0", SAO)}


class PonteDeMentira:
    def __init__(self, *, funciona: bool = True, impede: list[str] | None = None) -> None:
        self.pedidos: list[tuple[str, str, str]] = []
        self._funciona = funciona
        self._impede = impede or []

    def impedimentos(self) -> list[str]:
        return list(self._impede)

    def desconectar(self, link: LinkDeRadio) -> tuple[bool, str]:
        self.pedidos.append((link.hci, link.adaptador, link.controle))
        return (True, "") if self._funciona else (False, "a ponte saiu com 1")


def _vigia(ponte: Any, **kwargs: Any) -> VigiaDeZumbis:
    return VigiaDeZumbis(ponte=ponte, **kwargs)


def test_o_link_sem_hid_e_sem_bluez_e_zumbi() -> None:
    achados = zumbis([LINK_SAO, LINK_ZUMBI], {SAO}, CONHECIDOS)
    assert [z.controle for z in achados] == [ZUMBI]


def test_o_link_com_hidraw_nunca_e_zumbi() -> None:
    assert zumbis([LINK_SAO], {SAO}, CONHECIDOS) == []
    assert zumbis([LINK_ZUMBI], {SAO, ZUMBI}, CONHECIDOS | {("hci1", ZUMBI)}) == []


def test_o_conectado_que_o_bluez_conhece_e_outro_defeito() -> None:
    conhecidos = CONHECIDOS | {("hci1", ZUMBI)}
    assert zumbis([LINK_ZUMBI], {SAO}, conhecidos) == []


def test_sem_a_leitura_do_bluez_ninguem_e_acusado() -> None:
    assert zumbis([LINK_SAO, LINK_ZUMBI], set(), set()) == []


def test_o_adaptador_viaja_junto_com_o_endereco() -> None:
    ponte = PonteDeMentira()
    vigia = _vigia(ponte, segundos_para_zumbi=0.0)
    vigia.observar(100.0, [LINK_ZUMBI], {SAO}, CONHECIDOS)
    assert ponte.pedidos == [("hci1", DONGLE_B, ZUMBI)]


def test_o_suspeito_novo_ainda_nao_e_zumbi() -> None:
    ponte = PonteDeMentira()
    vigia = _vigia(ponte, segundos_para_zumbi=20.0)
    veredito = vigia.observar(0.0, [LINK_ZUMBI], {SAO}, CONHECIDOS)
    assert veredito.suspeitos and not veredito.zumbis
    assert ponte.pedidos == []


def test_o_relogio_do_vigia_atravessa_minutos() -> None:
    ponte = PonteDeMentira()
    vigia = _vigia(ponte, segundos_para_zumbi=20.0)
    momento = 0.0
    for _ in range(12):
        vigia.observar(momento, [LINK_ZUMBI], {SAO}, CONHECIDOS)
        momento += 10.0
        vigia.observar(momento, [], {SAO, ZUMBI}, CONHECIDOS)
        momento += 10.0
    assert ponte.pedidos == []

    vigia.observar(momento, [LINK_ZUMBI], {SAO}, CONHECIDOS)
    veredito = vigia.observar(momento + 21.0, [LINK_ZUMBI], {SAO}, CONHECIDOS)
    assert veredito.derrubados and ponte.pedidos


def test_a_cura_tem_teto_por_controle() -> None:
    ponte = PonteDeMentira()
    vigia = _vigia(ponte, segundos_para_zumbi=0.0, janela_do_teto_s=600.0)
    primeiro = vigia.observar(100.0, [LINK_ZUMBI], {SAO}, CONHECIDOS)
    assert primeiro.derrubados

    segundo = vigia.observar(200.0, [LINK_ZUMBI], {SAO}, CONHECIDOS)
    assert not segundo.derrubados
    assert [z.controle for z in segundo.segurados_pelo_teto] == [ZUMBI]
    assert len(ponte.pedidos) == 1
    assert any("reparea" in linha or "repareá" in linha for linha in segundo.diario)

    terceiro = vigia.observar(100.0 + 601.0, [LINK_ZUMBI], {SAO}, CONHECIDOS)
    assert terceiro.derrubados
    assert len(ponte.pedidos) == 2


def test_sem_a_ponte_o_produto_nao_age_e_diz_por_que() -> None:
    ponte = PonteDeMentira(impede=["a ponte privilegiada não está instalada"])
    vigia = _vigia(ponte, segundos_para_zumbi=0.0)
    veredito = vigia.observar(10.0, [LINK_ZUMBI], {SAO}, CONHECIDOS)
    assert veredito.zumbis and not veredito.derrubados
    assert ponte.pedidos == []
    assert veredito.impedimentos
    assert any(ZUMBI in linha for linha in veredito.diario)


def test_a_ponte_que_falha_vira_recado_e_nao_silencio() -> None:
    ponte = PonteDeMentira(funciona=False)
    vigia = _vigia(ponte, segundos_para_zumbi=0.0)
    veredito = vigia.observar(10.0, [LINK_ZUMBI], {SAO}, CONHECIDOS)
    assert not veredito.derrubados
    assert any("falhou" in linha for linha in veredito.diario)
    outro = vigia.observar(11.0, [LINK_ZUMBI], {SAO}, CONHECIDOS)
    assert len(ponte.pedidos) == 2, outro


def _executor(saidas: dict[tuple[str, ...], str]) -> Any:
    def correr(args: Any, *resto: Any) -> Any:
        return saidas.get(tuple(args), "")

    return correr


def test_o_leitor_do_bluez_le_a_arvore_do_busctl() -> None:
    saida = (
        "/org/bluez/hci0\n"
        f"/org/bluez/hci0/dev_{SAO.upper().replace(':', '_')}\n"
        "/org/bluez/hci1\n"
    )
    conhecidos = enderecos_que_o_bluez_conhece(
        executor=_executor({("busctl", "tree", "org.bluez", "--list"): saida})
    )
    assert conhecidos == {("hci0", SAO)}


def test_o_no_de_link_nao_e_confundido_com_adaptador(tmp_path: Path) -> None:
    raiz = tmp_path / "bluetooth"
    (raiz / "hci0:5").mkdir(parents=True)
    (raiz / "hci0:5" / "address").write_text(SAO.upper(), encoding="utf-8")
    nenhum = KernelDeMentira()
    assert adaptadores_na_mesa(raiz, leitor=LeitorDoKernel(ioctl=nenhum.ioctl)) == {}


def test_uniqs_com_hid_le_o_uevent(tmp_path: Path) -> None:
    raiz = tmp_path / "hidraw"
    for nome, uniq in (("hidraw0", SAO.upper()), ("hidraw1", "")):
        (raiz / nome / "device").mkdir(parents=True)
        (raiz / nome / "device" / "uevent").write_text(
            f"DRIVER=playstation\nHID_UNIQ={uniq}\n", encoding="utf-8"
        )
    assert uniqs_com_hid(raiz) == {SAO}


@pytest.mark.parametrize(
    "sujo",
    ["", "path:/dev/input/event9", "/dev/hidraw4", "aa:bb:cc:00:00", "xyz", None],
)
def test_mac_limpo_recusa_o_que_nao_e_endereco(sujo: str | None) -> None:
    assert mac_limpo(sujo) is None


def test_a_ponte_monta_o_comando_com_o_adaptador_e_o_controle() -> None:
    capturado: list[PedidoAPonte] = []

    def espia(pedido: PedidoAPonte) -> tuple[bool, str]:
        capturado.append(pedido)
        return True, ""

    ponte = PontePrivilegiada(caminho="/caminho/ponte.sh", executor=espia)
    assert ponte.impedimentos() == []
    assert ponte.desconectar(LINK_ZUMBI) == (True, "")
    [pedido] = capturado
    assert pedido.argv == ("sudo", "-n", "--", "/caminho/ponte.sh", "desconectar")
    assert pedido.entrada == f"{DONGLE_B}\n{ZUMBI}\n"
    assert pedido.sonda == ("sudo", "-n", "-l", "--", "/caminho/ponte.sh", "desconectar")


def test_a_ponte_nao_instalada_e_impedimento_declarado(monkeypatch: pytest.MonkeyPatch) -> None:
    sondas: list[tuple[str, ...]] = []

    def sem_regra(self: PontePrivilegiada, pedido: PedidoAPonte) -> bool:
        sondas.append(tuple(pedido.sonda))
        return False

    monkeypatch.setattr(PontePrivilegiada, "_sudo_sem_senha", sem_regra)
    ponte = PontePrivilegiada(caminho="/nao/existe/ponte.sh")
    motivos = ponte.impedimentos()
    assert motivos and any("não está instalada" in m for m in motivos)
    assert sondas == [("sudo", "-n", "-l", "--", "/nao/existe/ponte.sh", "desconectar")]


def test_o_vigia_nasce_ligado_e_a_chave_desliga(monkeypatch: Any) -> None:
    vigia = ConexoesSubsystem()
    monkeypatch.delenv("HEFESTO_DUALSENSE4UNIX_CONEXAO_ZUMBI", raising=False)
    assert vigia.is_enabled(object()) is True  # type: ignore[arg-type]
    monkeypatch.setenv("HEFESTO_DUALSENSE4UNIX_CONEXAO_ZUMBI", "0")
    assert vigia.is_enabled(object()) is False  # type: ignore[arg-type]


def test_o_diario_chega_ao_disco_com_o_recado(tmp_path: Any) -> None:
    ponte = PonteDeMentira()
    subsystem = ConexoesSubsystem(
        vigia=_vigia(ponte, segundos_para_zumbi=0.0),
        olhador=lambda: ([LINK_ZUMBI], {SAO}, CONHECIDOS, []),
    )
    veredito = subsystem.uma_volta(50.0)
    assert veredito.derrubados
    gravado = ler_o_diario()
    assert gravado["agiu"] is True
    assert gravado["derrubados"][0]["controle"] == ZUMBI
    assert gravado["diario"] and ZUMBI in gravado["diario"][0]


@pytest.mark.asyncio
async def test_o_laco_do_subsystem_mede_o_tempo_de_verdade() -> None:
    ponte = PonteDeMentira()
    subsystem = ConexoesSubsystem(
        vigia=_vigia(ponte, segundos_para_zumbi=0.6),
        olhador=lambda: ([LINK_ZUMBI], {SAO}, CONHECIDOS, []),
        intervalo_s=0.05,
    )
    await subsystem.start(object())  # type: ignore[arg-type]
    try:
        time.sleep(0.2)
        assert ponte.pedidos == [], "curou antes de a janela de tempo fechar"
        prazo = time.monotonic() + 5.0
        while not ponte.pedidos and time.monotonic() < prazo:
            time.sleep(0.05)
        assert ponte.pedidos == [("hci1", DONGLE_B, ZUMBI)]
    finally:
        await subsystem.stop()
    quantos = len(ponte.pedidos)
    time.sleep(0.3)
    assert len(ponte.pedidos) == quantos


class _PonteDoServico:
    def __init__(self) -> None:
        self.pedidos: list[tuple[str, dict[str, Any]]] = []

    def resultado(self, metodo: str, **parametros: Any) -> dict[str, Any]:
        self.pedidos.append((metodo, parametros))
        if metodo == "radio.busca.set":
            busca = ({"adaptador": parametros.get("destino"), "desde": 0.0, "ate": 120.0}
                     if parametros.get("ligada") else None)
            return {"status": "ok", "busca": busca}
        return {"status": "ok"}


@pytest.fixture()
def a08_a18(monkeypatch: pytest.MonkeyPatch) -> Any:
    from hefesto_dualsense4unix.integrations.bluez_dbus import AdaptadorDoBluez
    from hefesto_dualsense4unix.integrations.mesa_de_radio import Mesa
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes
    from hefesto_dualsense4unix.utils.maquina import MaquinaConfig

    lidos = (
        AdaptadorDoBluez("/org/bluez/hci0", "hci0", DONGLE_A.upper(), lugar="3-1",
                         varrendo=False),
        AdaptadorDoBluez("/org/bluez/hci1", "hci1", DONGLE_B.upper(), lugar="3-2",
                         varrendo=False),
    )
    monkeypatch.setattr(em_fundo, "LER_NA_HORA", True)
    monkeypatch.setattr(em_fundo, "_FUNDO", {})
    monkeypatch.setattr(a08_conexoes, "_ABERTO", {})
    monkeypatch.setattr(a08_conexoes, "_CENA_NA_TELA", {})
    monkeypatch.setattr(a08_conexoes, "_DISPENSADOS", set())
    monkeypatch.setattr(a08_conexoes, "_mesa_do_radio", lambda recarregar=False: Mesa())
    monkeypatch.setattr(em_fundo, "ler_o_bluez", lambda: (lidos, ()))
    monkeypatch.setattr(a08_conexoes, "_ler_a_maquina", lambda: (MaquinaConfig(), {}))
    return a08_conexoes


def _cena_da_aba(a08_a18: Any) -> dict[str, Any]:

    em_fundo._FUNDO.clear()
    estado = {"controllers": [], "radio_central": {"movimentos": [], "proposta": None}}
    a08_a18.campos_do_radio(Contexto(state=estado, conectados=[], mesa=[]))
    return dict(a08_a18._CENA_NA_TELA)


def _na_tela(endereco: str) -> str:
    return endereco.replace(":", "").upper()


def _presos(cena: dict[str, Any]) -> list[dict[str, Any]]:
    return [a for a in cena["aparelhos"]
            if a.get("nao_conectou") and str(a.get("chave") or "").startswith("zumbi|")]


def _volta(ponte: Any, links: list[LinkDeRadio], *, quando: float | None = None,
           vigia: VigiaDeZumbis | None = None) -> ConexoesSubsystem:
    subsystem = ConexoesSubsystem(
        vigia=vigia or _vigia(ponte, segundos_para_zumbi=0.0),
        olhador=lambda: (links, {SAO}, CONHECIDOS, []),
    )
    subsystem.uma_volta(time.monotonic() if quando is None else quando)
    return subsystem


def test_o_zumbi_que_o_vigia_nao_cura_vira_nao_conectou_na_caixa_dele(a08_a18: Any) -> None:
    _volta(PonteDeMentira(impede=["a ponte privilegiada não está instalada"]), [LINK_ZUMBI])
    cena = _cena_da_aba(a08_a18)
    presos = _presos(cena)
    assert len(presos) == 1, cena["aparelhos"]
    linha = presos[0]
    assert linha["lugar"] == _na_tela(DONGLE_B)
    assert linha["tipo"] == "controle" and linha["aparelho"] == ""
    caixas = {lug["id"]: lug.get("nao_conectou") for lug in cena["lugares"]}
    assert caixas == {_na_tela(DONGLE_A): False, _na_tela(DONGLE_B): True}
    assert cena["aberto"] == _na_tela(DONGLE_B), "a caixa de quem não chegou abre"
    html = a08_a18.html_da_linha(linha, cena)
    assert a08_a18.NAO_CONECTOU in html and 'data-gesto="tentar-de-novo"' in html
    assert 'data-abre="conectar"' in html and 'data-gesto="aparelho-menu"' in html
    texto = re.sub(r"<[^>]+>", " ", html)
    assert ZUMBI.upper() not in texto.upper() and ZUMBI.replace(":", "") not in texto


def test_o_teto_e_a_derrubada_que_falha_tambem_deixam_a_linha(a08_a18: Any) -> None:
    _volta(PonteDeMentira(funciona=False), [LINK_ZUMBI])
    assert len(_presos(_cena_da_aba(a08_a18))) == 1, "a derrubada falhou e a tela calou"

    ponte = PonteDeMentira()
    vigia = _vigia(ponte, segundos_para_zumbi=0.0)
    agora = time.monotonic()
    _volta(ponte, [LINK_ZUMBI], vigia=vigia, quando=agora - 1.0)
    assert ponte.pedidos, "a primeira volta tinha de derrubar"
    _volta(ponte, [LINK_ZUMBI], vigia=vigia, quando=agora)
    assert len(ponte.pedidos) == 1, "o teto não segurou a segunda derrubada"
    assert len(_presos(_cena_da_aba(a08_a18))) == 1, "o teto segurou e a tela calou"


def test_o_zumbi_derrubado_nao_ganha_linha(a08_a18: Any) -> None:
    _volta(PonteDeMentira(), [LINK_ZUMBI])
    assert _presos(_cena_da_aba(a08_a18)) == []


def test_a_volta_velha_do_vigia_nao_vale(a08_a18: Any) -> None:
    import subprocess

    from hefesto_dualsense4unix.daemon.subsystems.conexoes import caminho_do_diario

    ponte = PonteDeMentira(impede=["a ponte privilegiada não está instalada"])
    _volta(ponte, [LINK_ZUMBI])
    assert len(_presos(_cena_da_aba(a08_a18))) == 1
    gravado = ler_o_diario()
    morto = subprocess.run([sys.executable, "-c", "import os; print(os.getpid())"],
                           capture_output=True, text=True, check=True)
    for velho in ({**gravado, "pid": int(morto.stdout)},
                  {**gravado, "partida": gravado["partida"] + 1}):
        caminho_do_diario().write_text(json.dumps(velho), encoding="utf-8")
        assert _presos(_cena_da_aba(a08_a18)) == []


def test_o_zumbi_de_adaptador_fora_da_tela_nao_aparece(a08_a18: Any) -> None:
    fora = LinkDeRadio(hci="hci7", adaptador="aa:bb:cc:00:00:77", controle=ZUMBI)
    _volta(PonteDeMentira(impede=["a ponte privilegiada não está instalada"]), [fora])
    assert _presos(_cena_da_aba(a08_a18)) == []


def test_o_x_tira_a_linha_ate_o_episodio_acabar(a08_a18: Any) -> None:

    ponte = PonteDeMentira(impede=["a ponte privilegiada não está instalada"])
    _volta(ponte, [LINK_ZUMBI])
    linha = _presos(_cena_da_aba(a08_a18))[0]
    ctx = Contexto(state={}, conectados=[], mesa=[])
    assert a08_a18.dispensar_linha(ctx, {"alvo": linha["id"], "lugar": linha["lugar"]},
                               None) == {"armou": True}
    assert _presos(_cena_da_aba(a08_a18)) == [], "o X não tirou a linha"
    _volta(ponte, [])
    assert _presos(_cena_da_aba(a08_a18)) == []
    _volta(ponte, [LINK_ZUMBI])
    assert len(_presos(_cena_da_aba(a08_a18))) == 1, "o episódio novo ficou dispensado"


def test_tentar_de_novo_abre_o_conectar_no_adaptador_do_preso(a08_a18: Any) -> None:

    _volta(PonteDeMentira(impede=["a ponte privilegiada não está instalada"]), [LINK_ZUMBI])
    _cena_da_aba(a08_a18)
    servico = _PonteDoServico()
    ctx = Contexto(state={}, conectados=[], mesa=[])
    a08_a18.tentar_de_novo(ctx, {"alvo": _na_tela(DONGLE_B)}, servico)
    assert servico.pedidos == [
        ("radio.busca.set", {"ligada": True, "destino": _na_tela(DONGLE_B)})]
    assert _presos(_cena_da_aba(a08_a18)) == [], "a linha refeita continuou na tela"


CLASSE_DO_TECLADO = 0x002540


CLASSE_DO_FONE = 0x240404


CLASSE_DO_JOYSTICK = 0x002504


@pytest.fixture()
def barramento_a19(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    raiz = montar(tmp_path)
    for chave in ("SUDO_UID", "SUDO_USER"):
        monkeypatch.delenv(chave, raising=False)
    for chave, valor in ambiente(raiz).items():
        if os.environ.get(chave) != valor:
            monkeypatch.setenv(chave, valor)
    return raiz


def test_a_classe_do_dualsense_medida_na_mesa_do_usuario_e_controle() -> None:
    assert CLASSE_DO_DUALSENSE == 9480
    assert ICONE_DO_DUALSENSE == "input-gaming"
    assert gp.e_controle(CLASSE_DO_DUALSENSE) is True


def test_o_que_nao_e_controle_fica_de_fora() -> None:
    assert gp.e_controle(CLASSE_DO_FONE) is False
    assert gp.e_controle(CLASSE_DO_CELULAR) is False
    assert gp.e_controle(CLASSE_DO_TECLADO) is False


def test_o_joystick_tambem_entra() -> None:
    assert gp.e_controle(CLASSE_DO_JOYSTICK) is True


def test_sem_classe_nao_se_chuta() -> None:
    assert gp.e_controle(None) is False


def test_a_linha_da_ponte_vira_candidato() -> None:
    linha = f"{CONTROLE.upper()}\tDualSense Wireless Controller\tnovo\t{CLASSE_DO_DUALSENSE}"
    candidato = gp.ler_candidato(linha)
    assert candidato is not None
    assert candidato.endereco == CONTROLE
    assert candidato.nome == "DualSense Wireless Controller"
    assert candidato.ja_pareado is False
    assert candidato.classe == CLASSE_DO_DUALSENSE
    assert candidato.e_controle is True


def test_o_que_nao_e_endereco_nao_vira_candidato() -> None:
    assert gp.ler_candidato("/dev/hidraw4\tx\tnovo\t9480") is None
    assert gp.ler_candidato("") is None
    assert gp.ler_candidato("aa:bb:cc:00:00\tcurto\tnovo\t") is None
    assert gp.ler_candidato("aa:bb:cc:00:00:2z\tnao-hexa\tnovo\t") is None


def test_a_classe_vazia_nao_vira_zero() -> None:
    candidato = gp.ler_candidato(f"{VIZINHO.upper()}\tfone\tpareado\t")
    assert candidato is not None
    assert candidato.classe is None
    assert candidato.e_controle is False
    assert candidato.ja_pareado is True


def test_o_endereco_inteiro_nao_vai_para_a_tela() -> None:
    candidato = gp.ler_candidato("aa:bb:cc:dd:ee:ff\tx\tnovo\t")
    assert candidato is not None
    assert candidato.endereco == "aa:bb:cc:dd:ee:ff"
    assert candidato.mascara == "aa:bb:cc:00:00:ff"


def test_nao_deu_nunca_e_ninguem() -> None:
    assert gp.Resultado(gp.ESTADO_NINGUEM, gp.FRASE_NINGUEM).deu is True
    assert gp.Resultado(gp.ESTADO_NAO_DEU, gp.FRASE_NAO_DEU).deu is False
    assert gp.Resultado(gp.ESTADO_SEM_PORTA, "").deu is False
    assert gp.FRASE_NINGUEM != gp.FRASE_NAO_DEU


def test_sem_a_ponte_instalada_o_estado_e_sem_porta(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(PontePrivilegiada, "_sudo_sem_senha", lambda self, pedido: False)
    resultado = gp.procurar(ADAPTADOR, 1, caminho=str(tmp_path / "nao-existe.sh"))
    assert resultado.estado == gp.ESTADO_SEM_PORTA
    assert resultado.candidatos == ()
    assert "nao-existe.sh" in resultado.porque


def test_a_busca_que_nao_abre_devolve_nao_deu() -> None:
    def explodir(_: Any) -> Any:
        raise OSError("sem processo")

    resultado = gp.procurar(
        ADAPTADOR, 1, abrir=explodir, conferir_a_porta=False
    )
    assert resultado.estado == gp.ESTADO_NAO_DEU


def test_o_adaptador_sem_forma_de_endereco_nao_chega_ao_sudo() -> None:
    chamou: list[Any] = []

    def anotar(argumentos: Any) -> Any:
        chamou.append(argumentos)
        raise AssertionError("não devia ter aberto processo nenhum")

    janela = gp.JanelaDeBusca("nao-e-endereco", 1, abrir=anotar)
    assert janela.abrir_a_janela() != ""
    assert chamou == []


def _sem_sudo(pedido: PedidoAPonte) -> PedidoAPonte:
    assert pedido.argv[:3] == ("sudo", "-n", "--"), pedido.argv
    return dataclasses.replace(pedido, argv=("bash", *pedido.argv[3:]))


def _janela_contra_a_ponte(barramento_a19: Path, segundos: int) -> gp.JanelaDeBusca:
    assert (barramento_a19 / "bin").is_dir()
    return gp.JanelaDeBusca(
        ADAPTADOR,
        segundos,
        caminho=str(PONTE),
        abrir=lambda pedido: gp._abrir_de_verdade(_sem_sudo(pedido)),
        correr=lambda pedido: gp._correr_de_verdade(_sem_sudo(pedido)),
    )


def test_a_ponte_de_verdade_alimenta_a_janela(barramento_a19: Path) -> None:
    janela = _janela_contra_a_ponte(barramento_a19, 3)
    with janela:
        janela.esperar()
    achados = {c.endereco: c for c in janela.candidatos()}
    assert set(achados) == {CONTROLE, VIZINHO}, achados

    controle = achados[CONTROLE]
    assert controle.nome == "DualSense Wireless Controller"
    assert controle.classe == CLASSE_DO_DUALSENSE
    assert controle.e_controle is True
    assert controle.ja_pareado is False

    vizinho = achados[VIZINHO]
    assert vizinho.ja_pareado is True
    assert vizinho.e_controle is False

    resultado = gp.Resultado(gp.ESTADO_ACHOU, "", janela.candidatos())
    assert [c.endereco for c in resultado.controles] == [CONTROLE]


def test_o_candidato_chega_antes_de_a_janela_fechar(barramento_a19: Path) -> None:
    varrendo = barramento_a19 / "varrendo"
    janela = _janela_contra_a_ponte(barramento_a19, 6)
    with janela:
        limite = time.monotonic() + 5.0
        while not janela.candidatos() and time.monotonic() < limite:
            time.sleep(0.05)
        ainda_varrendo = varrendo.exists()
        assert janela.candidatos(), "nenhum candidato chegou em 5 s"
        assert ainda_varrendo
        assert janela.aberta


def test_o_parear_corre_dentro_da_janela_e_chama_o_pair(barramento_a19: Path) -> None:
    janela = _janela_contra_a_ponte(barramento_a19, 8)
    with janela:
        limite = time.monotonic() + 6.0
        while not janela.candidatos() and time.monotonic() < limite:
            time.sleep(0.05)
        assert janela.aberta
        resultado = janela.parear(CONTROLE)
    assert resultado.estado == gp.ESTADO_PAREOU, resultado.porque

    chamadas = (barramento_a19 / "chamadas").read_text(encoding="utf-8")
    assert f"call org.bluez {caminho_do(CONTROLE)} org.bluez.Device1 Pair" in chamadas
    assert "set-property" in chamadas and "Trusted" in chamadas


def test_o_controle_ja_pareado_nao_gasta_um_pair(barramento_a19: Path) -> None:
    janela = _janela_contra_a_ponte(barramento_a19, 8)
    with janela:
        limite = time.monotonic() + 6.0
        while len(janela.candidatos()) < 2 and time.monotonic() < limite:
            time.sleep(0.05)
        assert janela.aberta
        resultado = janela.parear(VIZINHO)
    assert resultado.estado == gp.ESTADO_JA_PAREADO
    assert not (barramento_a19 / "chamadas").exists(), "gastou um Pair à toa"


def test_o_parear_fora_da_janela_recusa_com_motivo(barramento_a19: Path) -> None:
    janela = _janela_contra_a_ponte(barramento_a19, 2)
    with janela:
        janela.esperar()
    assert not janela.aberta
    resultado = janela.parear(CONTROLE)
    assert resultado.estado == gp.ESTADO_JANELA_FECHADA
    assert not (barramento_a19 / "chamadas").exists(), "chamou a ponte fora da janela"


def test_o_pair_que_falha_vira_nao_deu_com_a_frase_do_gesto(
    barramento_a19: Path,
) -> None:
    (barramento_a19 / "pair-recusa").write_text("", encoding="utf-8")
    janela = _janela_contra_a_ponte(barramento_a19, 8)
    with janela:
        limite = time.monotonic() + 6.0
        while not janela.candidatos() and time.monotonic() < limite:
            time.sleep(0.05)
        assert janela.aberta
        resultado = janela.parear(CONTROLE)
    assert resultado.estado == gp.ESTADO_NAO_DEU
    assert "PS + Create" in resultado.porque


def test_fechar_derruba_a_varredura(barramento_a19: Path) -> None:
    janela = _janela_contra_a_ponte(barramento_a19, 60)
    with janela:
        limite = time.monotonic() + 5.0
        while not ainda_varrendo(barramento_a19) and time.monotonic() < limite:
            time.sleep(0.05)
        assert ainda_varrendo(barramento_a19), "a janela nem chegou a abrir"
    limite = time.monotonic() + 5.0
    while ainda_varrendo(barramento_a19) and time.monotonic() < limite:
        time.sleep(0.1)
    assert not ainda_varrendo(barramento_a19), "a varredura ficou de pé depois do fechar"


def test_a_conta_da_janela_saiu_com_a_tela_que_nao_conta() -> None:
    assert not hasattr(gp, "segundos_ate")
    assert "segundos_ate" not in gp.__all__


ADAPTADOR_A_A20 = "aa:bb:cc:00:00:a1"


ADAPTADOR_B_A20 = "aa:bb:cc:00:00:b2"


CONTROLE_1_A20 = "aa:bb:cc:00:00:01"


CONTROLE_2_A20 = "aa:bb:cc:00:00:02"


CONTROLE_4 = "aa:bb:cc:00:00:04"


ENDERECO = re.compile(r"(?i)[0-9a-f]{2}(?::[0-9a-f]{2}){5}")


@dataclass
class _DiarioA20:
    entradas: list[dict[str, Any]] = field(default_factory=list)
    ao_escrever: Any = None

    def __call__(self, quem: str, o_que: str, por_que: str, **campos: Any) -> None:
        if self.ao_escrever is not None:
            self.ao_escrever(o_que)
        self.entradas.append({"quem": quem, "o_que": o_que, "por_que": por_que, **campos})

    def de(self, o_que: str) -> list[dict[str, Any]]:
        return [e for e in self.entradas if e["o_que"] == o_que]


def _governador_a20(
    relogio: _Relogio,
    registro: _DiarioA20,
    onde: dict[str, str],
    *,
    medidor: Any = None,
    nomear: Any = None,
) -> gov.GovernadorDoRadio:
    return gov.GovernadorDoRadio(
        n_max=2,
        medidor=medidor,
        adaptador_de=lambda uniq: onde.get(uniq, ADAPTADOR_A_A20),
        registrar=registro,
        relogio=relogio,
        nomear=nomear,
    )


def _subir(governador: gov.GovernadorDoRadio, uniq: str) -> gov.Vaga:
    vaga = governador.pedir_vaga(uniq, "som")
    assert isinstance(vaga, gov.Vaga), f"{uniq} ouviu {vaga!r}"
    vaga.subiu("som")
    return vaga


def _alem(governador: gov.GovernadorDoRadio, adaptador: str) -> dict[str, bool]:
    return {
        p["uniq"]: p["alem_do_limite"] for p in governador.publicar()[adaptador]["pontes"]
    }


def _a_terceira_no_a_com_vaga_no_b(
    relogio: _Relogio, registro: _DiarioA20
) -> gov.GovernadorDoRadio:
    onde = {
        CONTROLE_1_A20: ADAPTADOR_A_A20, CONTROLE_2_A20: ADAPTADOR_A_A20, CONTROLE_3: ADAPTADOR_A_A20,
        CONTROLE_4: ADAPTADOR_B_A20,
    }
    governador = _governador_a20(relogio, registro, onde)
    for uniq in (CONTROLE_1_A20, CONTROLE_2_A20, CONTROLE_4):
        _subir(governador, uniq)
    return governador


def test_a_ponte_que_desceu_nao_gasta_o_ligar_aqui_enquanto_ele_fica_no_adaptador() -> None:
    relogio, registro = _Relogio(), _DiarioA20()
    governador = _a_terceira_no_a_com_vaga_no_b(relogio, registro)
    assert isinstance(governador.pedir_vaga(CONTROLE_3, "som"), gov.Recusa)
    assert governador.ligar_aqui(CONTROLE_3) is True

    vaga = _subir(governador, CONTROLE_3)
    assert vaga.alem_do_limite is True and vaga.por_escolha_do_usuario is True
    relogio.agora += 60.0
    vaga.soltar("a fonte do som secou")

    relogio.agora += 1.0
    de_novo = governador.pedir_vaga(CONTROLE_3, "haptica")
    assert isinstance(de_novo, gov.Vaga)
    assert de_novo.alem_do_limite is True and de_novo.por_escolha_do_usuario is True
    assert governador.publicar()[ADAPTADOR_A_A20]["pedidos"] == []


def test_a_vaga_que_nunca_subiu_nao_gasta_a_resposta_do_usuario() -> None:
    relogio, registro = _Relogio(), _DiarioA20()
    governador = _a_terceira_no_a_com_vaga_no_b(relogio, registro)
    assert isinstance(governador.pedir_vaga(CONTROLE_3, "som"), gov.Recusa)
    assert governador.ligar_aqui(CONTROLE_3) is True

    sem_fonte = governador.pedir_vaga(CONTROLE_3, "som")
    assert isinstance(sem_fonte, gov.Vaga)
    sem_fonte.soltar("o som não teve fonte")

    vaga = governador.pedir_vaga(CONTROLE_3, "som")
    assert isinstance(vaga, gov.Vaga), "a vaga que nunca subiu gastou a resposta dada"
    assert vaga.alem_do_limite is True and vaga.por_escolha_do_usuario is True


def test_a_marca_alem_do_limite_sai_de_quem_voltou_a_caber() -> None:
    relogio, registro = _Relogio(), _DiarioA20()
    governador = _governador_a20(relogio, registro, {})
    vagas = {u: _subir(governador, u) for u in (CONTROLE_1_A20, CONTROLE_2_A20, CONTROLE_3, CONTROLE_4)}
    assert _alem(governador, ADAPTADOR_A_A20) == {
        CONTROLE_1_A20: False, CONTROLE_2_A20: False, CONTROLE_3: True, CONTROLE_4: True,
    }

    vagas[CONTROLE_1_A20].soltar("a fonte do som secou")
    assert (_alem(governador, ADAPTADOR_A_A20) == {
        CONTROLE_2_A20: False, CONTROLE_3: False, CONTROLE_4: True,
    })

    vagas[CONTROLE_2_A20].soltar("a fonte do som secou")
    publicado = governador.publicar()[ADAPTADOR_A_A20]
    assert len(publicado["pontes"]) == publicado["n_max"] == 2
    assert _alem(governador, ADAPTADOR_A_A20) == {CONTROLE_3: False, CONTROLE_4: False}, (
        "a tela diria «além do limite» com 2 de 2"
    )


def test_a_vaga_esquecida_tambem_devolve_a_marca() -> None:
    relogio, registro = _Relogio(), _DiarioA20()
    governador = _governador_a20(relogio, registro, {})
    esquecida = governador.pedir_vaga(CONTROLE_1_A20, "som")
    assert isinstance(esquecida, gov.Vaga)
    _subir(governador, CONTROLE_2_A20)
    _subir(governador, CONTROLE_3)
    assert _alem(governador, ADAPTADOR_A_A20) == {CONTROLE_2_A20: False, CONTROLE_3: True}

    relogio.agora += gov.PRAZO_PARA_SUBIR_S + 1.0
    publicado = governador.publicar()[ADAPTADOR_A_A20]
    assert len(publicado["pontes"]) == publicado["n_max"] == 2
    assert _alem(governador, ADAPTADOR_A_A20) == {CONTROLE_2_A20: False, CONTROLE_3: False}


def _a_tentativa_que_cai(governador: gov.GovernadorDoRadio) -> gov.Vaga | None:
    vaga = governador.pedir_vaga(CONTROLE_1_A20, "som")
    if isinstance(vaga, gov.Recusa):
        assert vaga.motivo == gov.MOTIVO_PARADO, vaga
        return None
    vaga.subiu("som")
    vaga.fila_parada(af.TETO_DE_CEDER_S + 0.05)
    vaga.soltar(af.MOTIVO_FILA_PARADA)
    return vaga


def test_um_2b_longo_espera_cada_vez_mais_e_o_diario_diz_a_espera() -> None:
    relogio, registro = _Relogio(), _DiarioA20()
    governador = _governador_a20(relogio, registro, {})
    tentativas: list[float] = []
    fim = relogio.agora + 600.0
    while relogio.agora < fim:
        if _a_tentativa_que_cai(governador) is not None:
            tentativas.append(relogio.agora)
        relogio.agora += 1.0

    intervalos = [round(b - a) for a, b in itertools.pairwise(tentativas)]
    assert intervalos[:5] == [5, 10, 20, 40, 60], intervalos
    assert set(intervalos[5:]) == {60}, f"a espera passou do teto: {intervalos}"

    paradas = registro.de(gov.FILA_PARADA)
    assert [p["depois"]["espera_s"] for p in paradas] == [5.0, 10.0, 20.0, 40.0, 60.0]
    assert len(registro.de(diario_a20.PONTE_SUBIU)) == 1, "cada tentativa virou um PONTE_SUBIU"
    assert len(registro.de(diario_a20.PONTE_DESCEU)) == 1, "cada tentativa virou um PONTE_DESCEU"
    assert len(registro.entradas) == 7, (
        f"{len(registro.entradas)} linhas para {len(tentativas)} tentativas"
    )


def test_quando_a_fila_anda_a_espera_volta_a_cinco_e_a_ponte_entra_no_diario() -> None:
    relogio, registro = _Relogio(), _DiarioA20()
    governador = _governador_a20(relogio, registro, {})
    feitas = 0
    while len(registro.de(gov.FILA_PARADA)) < 5:
        feitas += _a_tentativa_que_cai(governador) is not None
        relogio.agora += 1.0
    relogio.agora += gov.TETO_DA_ESPERA_DA_FILA_S

    vaga = _subir(governador, CONTROLE_1_A20)
    assert vaga._calada, "a tentativa depois do teto entrou no diário"
    subidas = len(registro.de(diario_a20.PONTE_SUBIU))
    for _ in range(gov.ESCRITAS_QUE_PROVAM_QUE_A_FILA_ANDA):
        vaga.contar_escrita()

    [andou] = registro.de(gov.FILA_ANDOU)
    assert andou["adaptador"] == ADAPTADOR_A_A20
    assert andou["depois"]["tentativas"] == (feitas - 1) + 1, (
        "tentativa calada que o diário não contou"
    )
    assert len(registro.de(diario_a20.PONTE_SUBIU)) == subidas + 1, (
        "a ponte está no ar e o diário não a conta"
    )
    vaga.soltar("a fonte do som secou")
    assert registro.de(diario_a20.PONTE_DESCEU)[-1]["controle"] == CONTROLE_1_A20

    _a_tentativa_que_cai(governador)
    assert registro.de(gov.FILA_PARADA)[-1]["depois"]["espera_s"] == gov.ESPERA_DA_FILA_PARADA_S


@dataclass
class _MedidorDoAdaptador:
    saida_por_janela: float = 0.0

    def amostrar(self) -> dict[str, ar.ArDoAdaptador]:
        return {
            ADAPTADOR_A_A20: ar.ArDoAdaptador(
                hci=0, endereco=ADAPTADOR_A_A20, entrada_por_s=700.0,
                saida_por_s=self.saida_por_janela / gov.PERIODO_S,
                janela_s=gov.PERIODO_S, conexoes=(),
            )
        }


def test_a_janela_medida_que_poe_no_ar_acaba_a_espera() -> None:
    relogio, registro = _Relogio(), _DiarioA20()
    medidor = _MedidorDoAdaptador()
    governador = _governador_a20(relogio, registro, {}, medidor=medidor)
    vaga = _subir(governador, CONTROLE_1_A20)
    for _ in range(20):
        for _ in range(23):
            if not vaga.cedendo:
                vaga.contar_escrita()
        relogio.agora += gov.PERIODO_S
        governador.tique()
        if vaga.derrubar:
            break
    assert vaga.derrubar is True
    vaga.soltar(af.MOTIVO_FILA_PARADA)
    [parada] = registro.de(gov.FILA_PARADA)
    assert parada["depois"]["espera_s"] == gov.ESPERA_DA_FILA_PARADA_S

    relogio.agora += gov.ESPERA_DA_FILA_PARADA_S
    governador.tique()
    tentativa = _subir(governador, CONTROLE_1_A20)
    assert tentativa._calada
    for _ in range(23):
        tentativa.contar_escrita()
    medidor.saida_por_janela = 23.0
    relogio.agora += gov.PERIODO_S
    governador.tique()

    [andou] = registro.de(gov.FILA_ANDOU)
    assert andou["depois"]["tentativas"] == 1
    assert tentativa._calada is False
    assert tentativa.escritas < gov.ESCRITAS_QUE_PROVAM_QUE_A_FILA_ANDA


def _o_2b_pelo_governador(
    governador: gov.GovernadorDoRadio,
    relogio: _Relogio,
    *,
    segundos: float,
    primeira_janela: int = 23,
) -> None:
    fim = relogio.agora + segundos
    vaga: gov.Vaga | None = None
    while relogio.agora < fim:
        if vaga is None:
            pedida = governador.pedir_vaga(CONTROLE_1_A20, "som")
            if isinstance(pedida, gov.Vaga):
                vaga = pedida
                vaga.subiu("som")
                for _ in range(primeira_janela):
                    vaga.contar_escrita()
        else:
            for _ in range(23):
                if not vaga.cedendo and not vaga.derrubar:
                    vaga.contar_escrita()
        relogio.agora += gov.PERIODO_S
        governador.tique()
        if vaga is not None and vaga.derrubar:
            vaga.soltar(af.MOTIVO_FILA_PARADA)
            vaga = None


@pytest.mark.parametrize("primeira_janela", [10, 20])
def test_um_pacote_alheio_na_meia_janela_nao_prova_que_a_fila_anda(primeira_janela: int) -> None:
    relogio, registro = _Relogio(), _DiarioA20()
    medidor = _MedidorDoAdaptador(saida_por_janela=1.0)
    governador = _governador_a20(relogio, registro, {}, medidor=medidor)
    _o_2b_pelo_governador(
        governador, relogio, segundos=600.0, primeira_janela=primeira_janela
    )

    esperas = [p["depois"]["espera_s"] for p in registro.de(gov.FILA_PARADA)]
    assert registro.de(gov.FILA_ANDOU) == [], (
        f"a fila nunca andou e o diário diz que andou; esperas={esperas}"
    )
    assert esperas == [5.0, 10.0, 20.0, 40.0, 60.0], esperas


def test_na_espera_crescente_o_ceder_de_cada_tentativa_nao_entra_no_diario() -> None:
    relogio, registro = _Relogio(), _DiarioA20()
    governador = _governador_a20(relogio, registro, {}, medidor=_MedidorDoAdaptador())
    _o_2b_pelo_governador(governador, relogio, segundos=900.0)

    degraus = registro.de(gov.FILA_PARADA)
    assert len(degraus) == 5, degraus
    cedeu = registro.de(gov.CEDEU_NA_FONTE)
    assert len(cedeu) == 1, (
        f"{len(cedeu)} CEDEU em {len(degraus)} degraus: cada tentativa virou linha"
    )
    assert registro.de(gov.VOLTOU_A_ESCREVER) == []


def test_a_subida_que_a_fila_andou_devolve_nao_cai_depois_da_descida() -> None:
    relogio, registro = _Relogio(), _DiarioA20()
    governador = _governador_a20(relogio, registro, {})
    _a_tentativa_que_cai(governador)
    relogio.agora += gov.ESPERA_DA_FILA_PARADA_S
    tentativa = _subir(governador, CONTROLE_1_A20)
    assert tentativa._calada

    fios: list[threading.Thread] = []

    def a_ponte_cai_no_meio(o_que: str) -> None:
        if o_que == gov.FILA_ANDOU and not fios:
            fio = threading.Thread(target=tentativa.soltar, args=("a fonte do som secou",))
            fios.append(fio)
            fio.start()
            fio.join(timeout=0.3)

    registro.ao_escrever = a_ponte_cai_no_meio
    governador._a_fila_andou(ADAPTADOR_A_A20)
    for fio in fios:
        fio.join(timeout=5.0)
    assert fios and not fios[0].is_alive()

    par = [e for e in registro.entradas if e["o_que"] in (diario_a20.PONTE_SUBIU, diario_a20.PONTE_DESCEU)]
    carimbadas = [dict(e, carimbo=float(n)) for n, e in enumerate(par)]
    assert diario_a20.pontes_de_pe(carimbadas, math.inf) == {}, (
        f"ponte fantasma criada em vida: {[e['o_que'] for e in par]}"
    )


NOMES = {ADAPTADOR_A_A20: "Entrada 4.1.4", ADAPTADOR_B_A20: "Entrada 1.4"}


def test_a_frase_da_recusa_diz_o_nome_e_nunca_o_endereco() -> None:
    relogio, registro = _Relogio(), _DiarioA20()
    onde = {
        CONTROLE_1_A20: ADAPTADOR_A_A20, CONTROLE_2_A20: ADAPTADOR_A_A20, CONTROLE_3: ADAPTADOR_A_A20,
        CONTROLE_4: ADAPTADOR_B_A20,
    }
    governador = _governador_a20(relogio, registro, onde, nomear=NOMES.get)
    for uniq in (CONTROLE_1_A20, CONTROLE_2_A20, CONTROLE_4):
        _subir(governador, uniq)
    recusa = governador.pedir_vaga(CONTROLE_3, "som")
    assert isinstance(recusa, gov.Recusa)
    assert recusa.frase == (
        "A Entrada 4.1.4 já tem 2 controles com som ou vibração. Há vaga na Entrada 1.4."
    )
    [cheio] = registro.de(gov.ADAPTADOR_CHEIO)
    assert cheio["frase"] == recusa.frase
    for frase in (recusa.frase, cheio["frase"]):
        assert not ENDERECO.search(frase), f"endereço de rádio na frase de tela: {frase!r}"
    assert recusa.vagas == (ADAPTADOR_B_A20,)


def test_sem_nome_a_frase_diz_este_adaptador_e_nunca_o_endereco() -> None:
    base = gov.Recusa(CONTROLE_3, ADAPTADOR_A_A20, "som", gov.MOTIVO_CHEIO, (ADAPTADOR_B_A20,))
    esperada = "Este adaptador já tem 4 controles com som ou vibração. Há vaga em outro adaptador."
    for nomear in (None, lambda _e: "", lambda e: e, lambda e: f"Adaptador {e.upper()}"):
        recusa = gov.Recusa(
            base.uniq, base.adaptador, base.tipo, base.motivo, base.vagas, nomear=nomear
        )
        assert recusa.frase == esperada, (nomear, recusa.frase)
    com_nome = gov.Recusa(
        CONTROLE_3, ADAPTADOR_A_A20, "som", gov.MOTIVO_CHEIO, (ADAPTADOR_B_A20, "aa:bb:cc:00:00:c3"),
        nomear={ADAPTADOR_A_A20: "Sala", "aa:bb:cc:00:00:c3": "Entrada 9"}.get,
    )
    assert com_nome.frase == (
        "A entrada Sala já tem 4 controles com som ou vibração. Há vaga na Entrada 9."
    )


def test_o_nome_da_porta_pergunta_aos_donos(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.integrations import entrada_a_entrada as ee

    assert gov.nome_da_porta(ADAPTADOR_A_A20) == ""

    pci = "0000:0c:00.3"
    monkeypatch.setattr(bluez_dbus, "a_suite_esta_rodando", lambda: False)
    monkeypatch.setattr(bluez_dbus, "enderecos_pelo_kernel", lambda *_a, **_k: {})
    monkeypatch.setattr(
        mesa_de_radio,
        "adaptadores_bluetooth",
        lambda **_k: [
            mesa_de_radio.Adaptador(
                interface="hci3", no="/x/3-4.1.4", busnum=3, devpath="4.1.4",
                controlador_pci=pci,
            ),
            mesa_de_radio.Adaptador(interface="hci5"),
        ],
    )
    monkeypatch.setattr(ee, "_controladores_do_sistema", lambda: {3: pci})
    monkeypatch.setattr(ee, "carregar_maquina", maquina.MaquinaConfig)
    amostra = {
        ADAPTADOR_A_A20: ar.ArDoAdaptador(hci=3, endereco=ADAPTADOR_A_A20),
        ADAPTADOR_B_A20: ar.ArDoAdaptador(hci=5, endereco=ADAPTADOR_B_A20),
    }
    assert gov.nome_da_porta(ADAPTADOR_A_A20, amostra=amostra) == "Entrada 4.1.4"
    assert gov.nome_da_porta(ADAPTADOR_B_A20, amostra=amostra) == "", "o embutido ganhou entrada"
    assert gov.nome_da_porta("aa:bb:cc:00:00:ee", amostra=amostra) == ""

    declarada = maquina.MaquinaConfig(
        mapa=maquina.MapaDaMesa(portas={"9": maquina.PortaDeclarada(caminho="3-4.1.4")})
    )
    monkeypatch.setattr(ee, "carregar_maquina", lambda: declarada)
    assert gov.nome_da_porta(ADAPTADOR_A_A20, amostra=amostra) == "Entrada 9"
    assert gov.nome_da_porta(ADAPTADOR_A_A20.upper(), amostra=amostra) == "Entrada 9"

    com_nome = maquina.MaquinaConfig(
        mapa=maquina.MapaDaMesa(
            portas={"9": maquina.PortaDeclarada(caminho="3-4.1.4", nome="Sala")}
        ),
    )
    monkeypatch.setattr(ee, "carregar_maquina", lambda: com_nome)
    assert gov.nome_da_porta(ADAPTADOR_A_A20, amostra=amostra) == "Sala"


def _o_daemon_que_morreu(caminho: Path) -> None:
    for uniq in (CONTROLE_1_A20, CONTROLE_2_A20):
        diario_a20.registrar(
            gov.QUEM, diario_a20.PONTE_SUBIU, "há som para mandar", caminho=caminho,
            adaptador=ADAPTADOR_A_A20, controle=uniq, tipo="som",
        )


def test_o_arranque_fecha_as_pontes_que_o_daemon_morto_deixou(tmp_path: Path) -> None:
    caminho = tmp_path / "diario.jsonl"
    _o_daemon_que_morreu(caminho)
    antes = diario_a20.pontes_de_pe(diario_a20.ler(caminhos=[caminho]), math.inf)
    assert antes == {ADAPTADOR_A_A20: {(CONTROLE_1_A20, "som"), (CONTROLE_2_A20, "som")}}, (
        "o dublê do daemon morto não pegou"
    )

    governador = gov.GovernadorDoRadio(
        n_max=2,
        adaptador_de=lambda _u: ADAPTADOR_A_A20,
        registrar=functools.partial(diario_a20.registrar, caminho=caminho),
        ler_o_diario=functools.partial(diario_a20.ler, caminhos=[caminho]),
    )
    assert governador.fechar_as_pontes_fantasmas() == 2
    assert governador.fechar_as_pontes_fantasmas() == 0, "o arranque fechou duas vezes"

    entradas = diario_a20.ler(caminhos=[caminho])
    descidas = [e for e in entradas if e["o_que"] == diario_a20.PONTE_DESCEU]
    assert [(e["controle"], e["por_que"]) for e in descidas] == [
        (CONTROLE_1_A20, gov.MOTIVO_DO_REINICIO),
        (CONTROLE_2_A20, gov.MOTIVO_DO_REINICIO),
    ]
    assert all(e["adaptador"] == ADAPTADOR_A_A20 and e["tipo"] == "som" for e in descidas)
    assert diario_a20.pontes_de_pe(entradas, math.inf) == {}, "a ponte fantasma ficou de pé"


def test_o_arranque_nao_fecha_a_ponte_que_o_daemon_novo_tem(tmp_path: Path) -> None:
    caminho = tmp_path / "diario.jsonl"
    _o_daemon_que_morreu(caminho)
    governador = gov.GovernadorDoRadio(
        n_max=2,
        adaptador_de=lambda _u: ADAPTADOR_A_A20,
        registrar=functools.partial(diario_a20.registrar, caminho=caminho),
        ler_o_diario=functools.partial(diario_a20.ler, caminhos=[caminho]),
    )
    _subir(governador, CONTROLE_1_A20)
    assert governador.fechar_as_pontes_fantasmas() == 1
    de_pe = diario_a20.pontes_de_pe(diario_a20.ler(caminhos=[caminho]), math.inf)
    assert de_pe == {ADAPTADOR_A_A20: {(CONTROLE_1_A20, "som")}}


def test_quem_fecha_e_o_iniciar_do_governador_de_producao(tmp_path: Path) -> None:
    caminho = tmp_path / "diario.jsonl"
    _o_daemon_que_morreu(caminho)

    def novo(medidor: Any) -> gov.GovernadorDoRadio:
        return gov.GovernadorDoRadio(
            n_max=2,
            medidor=medidor,
            adaptador_de=lambda _u: ADAPTADOR_A_A20,
            registrar=functools.partial(diario_a20.registrar, caminho=caminho),
            ler_o_diario=functools.partial(diario_a20.ler, caminhos=[caminho]),
            periodo_s=60.0,
        )

    falso = novo(None)
    falso.iniciar()
    assert diario_a20.pontes_de_pe(diario_a20.ler(caminhos=[caminho]), math.inf), (
        "o modo falso fechou as pontes do diário"
    )

    producao = novo(_MedidorDoAdaptador())
    producao.iniciar()
    producao.parar(esperar_s=5.0)
    assert diario_a20.pontes_de_pe(diario_a20.ler(caminhos=[caminho]), math.inf) == {}


def test_o_governador_de_regua_nao_le_o_diario_do_usuario(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    caminho = tmp_path / "diario-padrao.jsonl"
    monkeypatch.setenv(diario_a20.ENV_DIARIO, str(caminho))
    _o_daemon_que_morreu(caminho)
    registro = _DiarioA20()
    governador = gov.GovernadorDoRadio(
        n_max=2, adaptador_de=lambda _u: ADAPTADOR_A_A20, registrar=registro)
    assert governador.fechar_as_pontes_fantasmas() == 0
    assert registro.entradas == []


CHAVE = "usb:aaaa:bbbb"


OUTRA = "usb:cccc:dddd"


MOUSE = "/dev/input/event8"


TECLADO_A21 = "/dev/input/event9"


NOVO = "/dev/input/event12"


class _Pipes:
    def __init__(self) -> None:
        self.por_caminho: dict[str, tuple[int, int]] = {}
        self.fechados: list[int] = []

    def abrir(self, caminho: str) -> int:
        if caminho not in self.por_caminho:
            r, w = os.pipe()
            os.set_blocking(r, False)
            self.por_caminho[caminho] = (r, w)
        return self.por_caminho[caminho][0]

    def fechar(self, fd: int) -> None:
        self.fechados.append(fd)

    def escrever(self, caminho: str, *eventos: tuple[int, int, int, float]) -> None:
        os.write(self.por_caminho[caminho][1], b"".join(
            rx._EVENTO.pack(int(t), int((t % 1) * 1_000_000), tipo, codigo, valor)
            for tipo, codigo, valor, t in eventos))

    def leitor(self, caminho: str) -> int:
        return self.por_caminho[caminho][0]

    def fechar_tudo(self) -> None:
        for r, w in self.por_caminho.values():
            for fd in (r, w):
                with contextlib.suppress(OSError):
                    os.close(fd)


class _Dono:
    def __init__(self) -> None:
        self.geracao = 0
        self.ouvintes: list[Any] = []

    def ficha(self, *_pedidos: Any) -> tuple[int, ...]:
        return (1, self.geracao)

    def ouvir(self, ouvinte: Any) -> Any:
        self.ouvintes.append(ouvinte)
        return lambda: self.ouvintes.remove(ouvinte)

    def subir(self) -> None:
        self.geracao += 1
        for ouvinte in list(self.ouvintes):
            ouvinte()


@pytest.fixture
def pipes() -> Any:
    p = _Pipes()
    yield p
    p.fechar_tudo()


MONITOR = rx.MonitorDosReceptores


def _monitor(pipes: _Pipes, varrer: Any, dono: Any) -> rx.MonitorDosReceptores:
    return MONITOR(varrer, abrir=pipes.abrir, fechar=pipes.fechar, relogio=lambda: 500.0,
                   dono=dono)


def _esperar_a21(condicao: Any, segundos: float = 2.0) -> bool:
    fim = time.monotonic() + segundos
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.005)
    return condicao()


class _Handlers(IpcHandlersMixin):
    pass


def test_o_fio_vive_so_enquanto_alguem_pergunta(
    monkeypatch: pytest.MonkeyPatch, pipes: _Pipes
) -> None:
    agora = [0.0]
    agendados: list[float] = []
    monkeypatch.setattr(rx, "MonitorDosReceptores", lambda varrer: _monitor(pipes, varrer, _Dono()))
    h = _Handlers()
    h._varrer_os_receptores = lambda: {CHAVE: (MOUSE, TECLADO_A21)}
    h._relogio_dos_receptores = lambda: agora[0]  # type: ignore[method-assign]
    h._agendar_o_prazo_dos_receptores = (  # type: ignore[method-assign]
        lambda s: agendados.append(s) or object())

    h._os_receptores_publicam()
    monitor = h._monitor_de_receptores
    try:
        assert monitor.vivo, "a pergunta não ligou o monitor"
        assert _esperar_a21(lambda: len(monitor._abertos) == 2)
        assert agendados == [60.0]
        agora[0] = 30.0
        h._os_receptores_publicam()
        assert agendados == [60.0]
        agora[0] = 61.0
        h._o_prazo_dos_receptores_venceu()
        assert monitor.vivo and agendados == [60.0, 29.0], "o prazo renovado não se rearmou"
        agora[0] = 91.0
        abertos = sorted(monitor._abertos)
        h._o_prazo_dos_receptores_venceu()
        assert not monitor.vivo, "61 s sem pergunta e o fio do receptor segue vivo"
        assert sorted(pipes.fechados) == abertos and monitor._despertador is None
        h._os_receptores_publicam()
        assert monitor.vivo, "a pergunta depois do prazo não religou o monitor"
    finally:
        monitor.parar()


@pytest.mark.asyncio
async def test_o_prazo_e_um_disparo_do_laco() -> None:
    h = _Handlers()
    h._monitor_de_receptores = SimpleNamespace(publicar=dict, iniciar=lambda: None)
    h._os_receptores_publicam()
    prazo = h._prazo_dos_receptores
    assert prazo is not None, "a pergunta no laço não armou o prazo"
    try:
        restante = prazo.when() - asyncio.get_running_loop().time()
        assert 59.0 < restante <= 60.0
        h._os_receptores_publicam()
        assert h._prazo_dos_receptores is prazo
    finally:
        prazo.cancel()


@pytest.mark.asyncio
async def test_o_prazo_vencido_para_o_monitor_fora_do_laco() -> None:
    fios: list[str] = []
    ligadas: list[int] = []

    def parar() -> None:
        fios.append(threading.current_thread().name)
        time.sleep(0.2)

    h = _Handlers()
    h._monitor_de_receptores = SimpleNamespace(
        publicar=lambda: {CHAVE: {"lendo": True}}, iniciar=lambda: ligadas.append(1), parar=parar)
    h._relogio_dos_receptores = lambda: 100.0  # type: ignore[method-assign]
    h._receptores_olhados_em = 0.0

    t0 = time.monotonic()
    h._o_prazo_dos_receptores_venceu()
    gasto = time.monotonic() - t0
    assert gasto < 0.05, f"o prazo vencido segurou o laço {gasto * 1000:.0f} ms"
    parada = h._parada_dos_receptores
    assert parada is not None and h._receptores_parados
    assert h._os_receptores_publicam() == {}, "a pergunta leu um monitor que está parando"
    assert ligadas == [] and h._prazo_dos_receptores is None, (
        "a pergunta religou o monitor com a parada em voo")
    await parada
    await asyncio.sleep(0)
    assert fios and fios[0] != threading.current_thread().name, "a parada rodou no fio do laço"
    assert h._parada_dos_receptores.done()
    try:
        assert h._os_receptores_publicam() == {CHAVE: {"lendo": True}}
        assert ligadas == [1] and not h._receptores_parados, (
            "a pergunta depois da parada não religou o monitor")
    finally:
        if h._prazo_dos_receptores is not None:
            h._prazo_dos_receptores.cancel()


@pytest.mark.asyncio
async def test_sem_saude_o_state_full_nao_liga_nem_renova() -> None:
    from tests.unit.apoio_o_estado_que_a_aba_pede import _handlers

    h = _handlers()[0]
    agora = [10.0]
    h._relogio_dos_receptores = lambda: agora[0]  # type: ignore[method-assign]
    await h._handle_daemon_state_full({"saude": False})
    assert h._receptores_olhados_em == float("-inf"), "`saude: false` renovou o monitor"
    await h._handle_daemon_state_full({})
    assert h._receptores_olhados_em == 10.0
    agora[0] = 50.0
    await h._handle_daemon_state_full({"saude": False})
    assert h._receptores_olhados_em == 10.0
    if h._prazo_dos_receptores is not None:
        h._prazo_dos_receptores.cancel()


def test_o_censo_so_se_refaz_quando_o_dono_diz_que_mudou(monkeypatch, pipes):
    relogio = [0.0]
    monkeypatch.setattr(rx, "time", SimpleNamespace(monotonic=lambda: relogio[0], time=time.time))
    censos = []
    onde = {CHAVE: (MOUSE, TECLADO_A21)}

    def varrer():
        censos.append(relogio[0])
        return dict(onde)

    dono = _Dono()
    m = _monitor(pipes, varrer, dono)
    for segundo in range(31):
        relogio[0] = float(segundo)
        m.passo(0.0)
    assert censos == [0.0], f"30 s sem hotplug e o censo rodou {len(censos)} vezes"

    onde[OUTRA] = (NOVO,)
    dono.subir()
    m.passo(0.0)
    assert len(censos) == 2, "o receptor que entrou não refez o censo"
    pipes.escrever(NOVO, (rx.EV_KEY, 30, 1, 100.0), (rx.EV_KEY, 30, 2, 101.5))
    m.passo(0.0)
    assert m.publicar()[OUTRA]["teclas_presas"] == 1, "o nó novo não passou a ser lido"

    del onde[CHAVE]
    onde[OUTRA] = (MOUSE,)
    dono.subir()
    m.passo(0.0)
    assert {pipes.leitor(TECLADO_A21), pipes.leitor(NOVO)} <= set(pipes.fechados)
    assert set(m.publicar()) == {OUTRA} and m.publicar()[OUTRA]["lendo"]
    m.passo(0.0)
    assert len(censos) == 3


def test_o_mouse_devagar_nao_conta_engasgo_e_o_silencio_no_meio_do_gesto_conta(pipes):
    m = _monitor(pipes, lambda: {CHAVE: (MOUSE,)}, _Dono())
    m.passo(0.0)
    agora = [100.0]

    def anda(intervalo_s: float, *eixos: tuple[int, int]) -> int:
        agora[0] += intervalo_s
        pipes.escrever(MOUSE, *((rx.EV_REL, eixo, valor, agora[0]) for eixo, valor in eixos))
        m.passo(0.0)
        return m.publicar()[CHAVE]["buracos"]

    for _ in range(40):
        anda(0.001, (rx.REL_X, -5))
    for _ in range(40):
        assert anda(0.02, (rx.REL_X, 1)) == 0, "o mouse devagar só fala a cada ponto andado: isso não é engasgo"
    for _ in range(40):
        anda(0.001, (rx.REL_X, 5), (rx.REL_Y, 1))
    assert anda(0.03, (rx.REL_X, 1), (rx.REL_Y, -6)) == 1, "o silêncio no meio do gesto é engasgo, em qualquer eixo"
    assert anda(0.03, (rx.REL_X, 1)) == 1, "quem freou e recomeçou devagar não engasgou"
    assert anda(0.03, (rx.REL_X, 9)) == 1, "quem vinha devagar e acelerou não engasgou"


def test_a_espera_nao_tem_prazo_e_o_parar_acorda_o_fio(monkeypatch, pipes):
    prazos = []
    original = espera.prontos_para_ler

    def anotar(alvos, prazo_s):
        prazos.append(prazo_s)
        return original(alvos, prazo_s)

    monkeypatch.setattr(espera, "prontos_para_ler", anotar)
    censos = []
    dono = _Dono()
    m = _monitor(pipes, lambda: censos.append(1) or {CHAVE: (MOUSE, TECLADO_A21)}, dono)
    m.iniciar()
    try:
        assert _esperar_a21(lambda: len(prazos) >= 1 and len(m._abertos) == 2)
        time.sleep(0.3)
        assert len(prazos) == 1, f"o fio acordou {len(prazos)} vezes sem evento nenhum"
        assert prazos == [None], f"a espera tem prazo: {prazos}"
        dono.subir()
        assert _esperar_a21(lambda: len(censos) == 2), "o hotplug não acordou o fio"
    finally:
        t0 = time.monotonic()
        m.parar()
        gasto = time.monotonic() - t0
    assert gasto < 0.05, f"o parar levou {gasto * 1000:.0f} ms: o fio não acordou"
    assert not m.vivo and dono.ouvintes == []


def test_o_receptor_volta_a_ser_lido_com_outro_dono(tmp_path, monkeypatch, pipes):
    no, nega = tmp_path / "event8", []
    monkeypatch.setattr(ode, "RAIZ_DAS_ENTRADAS", str(tmp_path))
    monkeypatch.setattr(ode, "_DONO", None)

    def abrir(caminho):
        if no.stat().st_mode & 256:
            return pipes.abrir(caminho)
        nega.append(1)
        raise OSError

    def quando(gesto, chegou):
        gesto()
        ode.dono_armado().drenar()
        assert _esperar_a21(chegou)

    m = MONITOR(lambda: {CHAVE: map(str, tmp_path.glob("e*"))}, abrir=abrir, fechar=pipes.fechar,
                varredura_s=0.05)
    m.iniciar()
    try:
        for _ in "12":
            assert ode.armar()
            assert _esperar_a21(lambda: ode.dono_armado()._ouvintes)
            quando(lambda: no.touch(0), lambda: nega)
            quando(lambda: no.chmod(256), lambda: m._abertos)
            quando(no.unlink, lambda: not m._abertos)
            nega.clear()
            ode.desarmar()
    finally:
        m.parar()


def test_sem_dono_o_censo_segue_o_relogio():
    censos = []
    m = MONITOR(lambda: censos.append(1) or {}, varredura_s=0.0)
    m._dono = lambda: None
    m.passo(0.0)
    m.passo(0.0)
    assert len(censos) == 2


UM = "aa:bb:cc:00:00:11"


DOIS = "aa:bb:cc:00:00:22"


TRES_A22 = "aa:bb:cc:00:00:33"


PRO = "aa:bb:cc:00:00:aa"


DS_UM = "aa:bb:cc:00:00:b1"


DS_DOIS = "aa:bb:cc:00:00:b2"


DS_TRES = "aa:bb:cc:00:00:b3"


DS_QUATRO = "aa:bb:cc:00:00:b4"


PHYS_DO_CABO = "usb-0000:0c:00.3-1/input3"


TETO_MEDIDO_NO_BLUEZ = 247


ALIAS_INICIAL = {
    UM: "Nintendo Estacao-T1",
    DOIS: "Estacao-T1 #2",
    TRES_A22: "Estacao-T1 #3",
}


def _uevent(*, nome: str, phys: str, uniq: str) -> str:
    return (
        "DRIVER=hid-generic\n"
        "HID_ID=0005:0000054C:00000CE6\n"
        f"HID_NAME={nome}\n"
        f"HID_PHYS={phys}\n"
        f"HID_UNIQ={uniq}\n"
    )


UEVENTS = {
    "hidraw0": _uevent(
        nome="DualSense Wireless Controller", phys=UM, uniq=DS_UM
    ),
    "hidraw1": _uevent(
        nome="DualSense Wireless Controller", phys=DOIS, uniq=DS_DOIS
    ),
    "hidraw2": _uevent(nome="Pro Controller", phys=DOIS, uniq=PRO),
    "hidraw3": _uevent(
        nome="DualSense Wireless Controller", phys=TRES_A22, uniq=DS_TRES
    ),
    "hidraw4": _uevent(
        nome="DualSense Wireless Controller", phys=TRES_A22, uniq=DS_QUATRO
    ),
    "hidraw5": _uevent(
        nome="DualSense Wireless Controller",
        phys=PHYS_DO_CABO,
        uniq=DS_QUATRO,
    ),
}


class BusDublado:
    def __init__(
        self,
        aliases: dict[str, str] | None = None,
        *,
        ordem: Sequence[str] = (UM, DOIS, TRES_A22),
        sem_busctl: bool = False,
    ) -> None:
        self.aliases = dict(ALIAS_INICIAL if aliases is None else aliases)
        self.ordem = list(ordem)
        self.sem_busctl = sem_busctl
        self.escritas: list[tuple[str, str]] = []

    def _objeto(self, endereco: str) -> str:
        return f"/org/bluez/hci{self.ordem.index(endereco)}"

    def _endereco(self, objeto: str) -> str:
        return self.ordem[int(objeto.rsplit("hci", 1)[1])]

    def __call__(self, argumentos: Sequence[str]) -> str | None:
        if self.sem_busctl:
            return None
        if list(argumentos[:1]) == ["tree"]:
            corpo = "\n".join(self._objeto(e) for e in self.ordem)
            return f"/org/bluez\n{corpo}\n"
        if argumentos[0] == "get-property":
            _, _, objeto, _, propriedade = argumentos
            endereco = self._endereco(objeto)
            if propriedade == "Address":
                return _json(endereco.upper())
            if propriedade == "Alias":
                return _json(self.aliases[endereco])
            if propriedade == "Name":
                return _json("Estacao-T1")
            if propriedade == "Powered":
                return json.dumps({"type": "b", "data": True})
            raise AssertionError(f"propriedade não prevista: {propriedade}")
        if argumentos[0] == "set-property":
            _, _, objeto, _, propriedade, _, valor = argumentos
            assert propriedade == "Alias"
            endereco = self._endereco(objeto)
            self.aliases[endereco] = valor
            self.escritas.append((endereco, valor))
            return ""
        raise AssertionError(f"chamada não prevista: {argumentos!r}")


def _json(valor: str) -> str:
    return json.dumps({"type": "s", "data": valor})


def _sysfs(uevents: dict[str, str] | None = None):
    tabela = UEVENTS if uevents is None else uevents

    def listar(raiz: str) -> list[str]:
        assert raiz == "/sys/class/hidraw"
        return sorted(tabela)

    def ler(caminho: str) -> str:
        for no, texto in tabela.items():
            if caminho == f"/sys/class/hidraw/{no}/device/uevent":
                return texto
        return ""

    return listar, ler


def _mesa_a22(bus: BusDublado, uevents: dict[str, str] | None = None):
    listar, ler = _sysfs(uevents)
    return {"executar": bus, "listar": listar, "ler": ler}


def test_nome_sem_prefixo_em_adaptador_com_pro_sai_costurado() -> None:
    assert costurar_o_nome("Sala", hospeda_nintendo=True) == "Nintendo Sala"


def test_nome_sem_prefixo_em_adaptador_sem_pro_sai_limpo() -> None:
    assert costurar_o_nome("Sala", hospeda_nintendo=False) == "Sala"


def test_o_prefixo_e_prefixo_e_nao_sufixo() -> None:
    alias = costurar_o_nome("Sofá do Quarto", hospeda_nintendo=True)
    assert alias.startswith(PREFIXO_NINTENDO)
    assert alias.endswith("Sofá do Quarto")


def test_a_costura_e_idempotente() -> None:
    alias = costurar_o_nome("Sala", hospeda_nintendo=True)
    for _ in range(5):
        alias = costurar_o_nome(alias, hospeda_nintendo=True)
    assert alias == "Nintendo Sala"


def test_nome_vazio_com_pro_ainda_protege() -> None:
    assert costurar_o_nome("", hospeda_nintendo=True) == PREFIXO_NINTENDO
    assert costurar_o_nome("   ", hospeda_nintendo=True) == PREFIXO_NINTENDO


def test_nome_vazio_sem_pro_continua_vazio() -> None:
    assert costurar_o_nome("", hospeda_nintendo=False) == ""


def test_a_tela_mostra_o_nome_do_usuario_sem_a_costura() -> None:
    assert limpar_o_nome("Nintendo Sala", hospeda_nintendo=True) == "Sala"


def test_o_nome_do_usuario_nao_e_comido_no_segundo_salvamento() -> None:
    escrito = "Nintendo do sofá"
    visto = limpar_o_nome(escrito, hospeda_nintendo=False)
    assert visto == escrito
    assert costurar_o_nome(visto, hospeda_nintendo=False) == escrito


@pytest.mark.parametrize("hospeda", [True, False])
@pytest.mark.parametrize(
    "alias",
    ["Sala", "Nintendo Sala", "Nintendo do sofá", "Estacao-T1 #2", "Nintendo"],
)
def test_ida_e_volta_estabiliza_na_primeira_passagem(
    alias: str, hospeda: bool
) -> None:
    uma = costurar_o_nome(
        limpar_o_nome(alias, hospeda_nintendo=hospeda), hospeda_nintendo=hospeda
    )
    duas = costurar_o_nome(
        limpar_o_nome(uma, hospeda_nintendo=hospeda), hospeda_nintendo=hospeda
    )
    assert duas == uma


@pytest.mark.parametrize("hospeda", [True, False])
@pytest.mark.parametrize(
    "alias", ["Nintendo Sala", "Nintendo do sofá", "Estacao-T1 #2", "Nintendo"]
)
def test_alias_ja_protegido_atravessa_a_ida_e_volta_intacto(
    alias: str, hospeda: bool
) -> None:
    if hospeda and not alias.startswith(PREFIXO_NINTENDO):
        pytest.skip("não se aplica: alias desprotegido é caso do reparo")
    volta = costurar_o_nome(
        limpar_o_nome(alias, hospeda_nintendo=hospeda), hospeda_nintendo=hospeda
    )
    assert volta == alias


def test_nintendo_colado_na_palavra_nao_e_costura_deste_produto() -> None:
    assert limpar_o_nome("NintendoCasa", hospeda_nintendo=True) == "NintendoCasa"


def test_prefixo_em_caixa_errada_e_normalizado_na_ida_e_volta() -> None:
    uma = costurar_o_nome(
        limpar_o_nome("nintendo casa", hospeda_nintendo=True),
        hospeda_nintendo=True,
    )
    assert uma == "Nintendo casa"
    duas = costurar_o_nome(limpar_o_nome(uma, hospeda_nintendo=True), hospeda_nintendo=True)
    assert duas == uma


def test_nome_comprido_com_acento_e_cortado_em_fronteira_de_caractere() -> None:
    alias = costurar_o_nome("á" * 400, hospeda_nintendo=False)
    assert len(alias.encode("utf-8")) <= TETO_MEDIDO_NO_BLUEZ
    assert alias.encode("utf-8").decode("utf-8") == alias


def test_o_corte_come_a_cauda_e_nunca_o_prefixo() -> None:
    alias = costurar_o_nome("á" * 400, hospeda_nintendo=True)
    assert alias.startswith(PREFIXO_NINTENDO)
    assert len(alias.encode("utf-8")) <= TETO_MEDIDO_NO_BLUEZ


def test_so_o_adaptador_do_pro_e_apontado() -> None:
    listar, ler = _sysfs()
    assert adaptadores_com_nintendo(listar=listar, ler=ler) == frozenset({DOIS})


def test_controle_no_cabo_nao_da_adaptador_a_ninguem() -> None:
    listar, ler = _sysfs(
        {
            "hidraw0": _uevent(
                nome="Pro Controller", phys=PHYS_DO_CABO, uniq=PRO
            )
        }
    )
    assert adaptadores_com_nintendo(listar=listar, ler=ler) == frozenset()


def test_a_oui_genuina_sozinha_denuncia_a_linhagem() -> None:
    canonica = ":".join(
        NINTENDO_REAL_OUI[i : i + 2] for i in range(0, len(NINTENDO_REAL_OUI), 2)
    )
    assert canonica in OUIS_NINTENDO
    listar, ler = _sysfs(
        {
            "hidraw0": _uevent(
                nome="Generic USB Joystick",
                phys=UM,
                uniq=f"{canonica}:00:00:01",
            )
        }
    )
    assert adaptadores_com_nintendo(listar=listar, ler=ler) == frozenset({UM})


def test_dualsense_sozinho_nao_pede_prefixo_nenhum() -> None:
    listar, ler = _sysfs(
        {
            no: texto
            for no, texto in UEVENTS.items()
            if "Pro Controller" not in texto
        }
    )
    assert adaptadores_com_nintendo(listar=listar, ler=ler) == frozenset()


def test_sysfs_ilegivel_nao_inventa_adaptador() -> None:
    def listar(_raiz: str) -> list[str]:
        raise PermissionError("sysfs fechado")

    assert adaptadores_com_nintendo(listar=listar, ler=lambda _c: "") == frozenset()


def test_a_leitura_traz_endereco_alias_e_quem_hospeda_nintendo() -> None:
    bus = BusDublado()
    dongles = ler_os_dongles(**_mesa_a22(bus))
    assert [d.endereco for d in dongles] == [
        UM.upper(),
        DOIS.upper(),
        TRES_A22.upper(),
    ]
    assert [d.hospeda_nintendo for d in dongles] == [False, True, False]


def test_o_nome_com_espaco_chega_inteiro() -> None:
    bus = BusDublado()
    por_endereco = {d.endereco: d for d in ler_os_dongles(**_mesa_a22(bus))}
    assert por_endereco[UM.upper()].alias == "Nintendo Estacao-T1"


def test_a_ordem_da_tabela_nao_muda_quando_o_hci_inverte() -> None:
    antes = ler_os_dongles(**_mesa_a22(BusDublado()))
    depois = ler_os_dongles(
        **_mesa_a22(BusDublado(ordem=(TRES_A22, UM, DOIS)))
    )
    assert [d.endereco for d in antes] == [d.endereco for d in depois]


def test_o_busctl_sem_json_ainda_entrega_o_nome_com_espaco() -> None:
    class BusDeTexto(BusDublado):
        def __call__(self, argumentos: Sequence[str]) -> str | None:
            resposta = super().__call__(argumentos)
            if resposta is None or argumentos[0] != "get-property":
                return resposta
            dado = json.loads(resposta)["data"]
            if isinstance(dado, bool):
                return f"b {str(dado).lower()}\n"
            return f's "{dado}"\n'

    por_endereco = {d.endereco: d for d in ler_os_dongles(**_mesa_a22(BusDeTexto()))}
    assert por_endereco[UM.upper()].alias == "Nintendo Estacao-T1"
    assert por_endereco[UM.upper()].ligado is True


def test_sem_busctl_a_leitura_e_vazia_e_nao_explode() -> None:
    assert ler_os_dongles(**_mesa_a22(BusDublado(sem_busctl=True))) == ()


def test_a_escrita_e_por_endereco_e_nao_pelo_indice_do_boot() -> None:
    invertido = BusDublado(ordem=(TRES_A22, DOIS, UM))
    renomeacao = renomear_o_dongle(TRES_A22, "Do teclado", **_mesa_a22(invertido))
    assert renomeacao.aplicado
    assert invertido.escritas == [(TRES_A22, "Do teclado")]
    assert invertido.aliases[UM] == ALIAS_INICIAL[UM]


def test_renomear_o_dongle_do_pro_costura_e_o_dos_outros_nao() -> None:
    bus = BusDublado()
    do_pro = renomear_o_dongle(DOIS, "Sofá", **_mesa_a22(bus))
    do_resto = renomear_o_dongle(TRES_A22, "Teclado", **_mesa_a22(bus))
    assert (do_pro.alias, do_pro.costurado) == ("Nintendo Sofá", True)
    assert (do_resto.alias, do_resto.costurado) == ("Teclado", False)
    assert bus.aliases[DOIS] == "Nintendo Sofá"
    assert bus.aliases[TRES_A22] == "Teclado"


def test_dongle_que_saiu_da_mesa_nao_vira_escrita_em_outro() -> None:
    bus = BusDublado()
    fora = renomear_o_dongle("aa:bb:cc:00:00:99", "Sumido", **_mesa_a22(bus))
    assert not fora.aplicado
    assert fora.porque
    assert bus.escritas == []


def test_recusa_do_bluez_volta_como_nao_aplicado_e_com_motivo() -> None:
    bus = BusDublado()
    tabela = ler_os_dongles(**_mesa_a22(bus))

    def recusa(argumentos: Sequence[str]) -> str | None:
        return None if argumentos[0] == "set-property" else bus(argumentos)

    resposta = renomear_o_dongle(DOIS, "Sofá", dongles=tabela, executar=recusa)
    assert not resposta.aplicado
    assert resposta.porque
    assert resposta.alias == "Nintendo Sofá"


def test_a_mesa_deste_ensaio_costura_o_adaptador_do_pro_e_so_ele() -> None:
    bus = BusDublado()
    feitos = costurar_a_mesa(**_mesa_a22(bus))
    assert [(r.endereco, r.alias) for r in feitos] == [
        (DOIS.upper(), "Nintendo Estacao-T1 #2")
    ]
    assert bus.escritas == [(DOIS, "Nintendo Estacao-T1 #2")]


def test_o_passe_de_reparo_e_idempotente() -> None:
    bus = BusDublado()
    costurar_a_mesa(**_mesa_a22(bus))
    assert costurar_a_mesa(**_mesa_a22(bus)) == ()


def test_o_passe_nunca_tira_prefixo_de_quem_nao_hospeda_nintendo() -> None:
    bus = BusDublado()
    costurar_a_mesa(**_mesa_a22(bus))
    assert bus.aliases[UM] == "Nintendo Estacao-T1"


def test_mesa_sem_nintendo_nenhum_nao_escreve_em_ninguem() -> None:
    sem_pro = {
        no: texto for no, texto in UEVENTS.items() if "Pro Controller" not in texto
    }
    bus = BusDublado()
    assert costurar_a_mesa(**_mesa_a22(bus, sem_pro)) == ()
    assert bus.escritas == []


def test_o_dongle_sabe_dizer_se_esta_protegido() -> None:
    bus = BusDublado()
    por_endereco = {d.endereco: d for d in ler_os_dongles(**_mesa_a22(bus))}
    assert por_endereco[DOIS.upper()].protegido is False
    assert por_endereco[TRES_A22.upper()].protegido is True
    assert por_endereco[DOIS.upper()].nome == "Estacao-T1 #2"


def test_dongle_sem_objeto_nao_tenta_escrever() -> None:
    bus = BusDublado()
    orfao = Dongle(endereco=UM.upper(), alias="Sala")
    resposta = renomear_o_dongle(UM, "Sala", dongles=[orfao], executar=bus)
    assert not resposta.aplicado
    assert bus.escritas == []


VOLTAS_DE_UMA_JANELA = 700


class _PonteA23:
    def __init__(self, motivos: list[str]) -> None:
        self.motivos = motivos
        self.perguntas = 0
        self.a_firma = 1

    def firma(self) -> int:
        return self.a_firma

    def impedimentos_do_pedido(self, *_pedidos: Any) -> list[str]:
        self.perguntas += 1
        return list(self.motivos)


@pytest.fixture()
def mundo_a23() -> rm.RadioDeMentira:
    return rm.RadioDeMentira()


@pytest.fixture()
def relogio_a23() -> rm.Relogio:
    return rm.Relogio()


@pytest.fixture()
def dono_a23(mundo_a23: rm.RadioDeMentira, relogio_a23: rm.Relogio) -> Iterator[bd.DonoVivo]:
    vivo = bd.DonoVivo(mundo_a23, vaga=bd.VigiaDaVaga(relogio_a23))
    yield vivo
    vivo.fechar()


def _central_a23(
    dono_a23: bd.DonoVivo, mundo_a23: rm.RadioDeMentira, relogio_a23: rm.Relogio, **extra: Any
) -> cr.CentralDoRadio:
    assert dono_a23.ligar()
    return cr.CentralDoRadio(
        dono=dono_a23, onde_esta=mundo_a23.onde_esta, movimento=mundo_a23.hz,
        no_kernel=lambda _aparelho: False, relogio=relogio_a23, dormir=relogio_a23.dormir,
        sysfs={"listar": lambda _p: [], "raiz": "/nao/existe"}, **extra)


def _connects(mundo_a23: rm.RadioDeMentira) -> list[tuple[str, str]]:
    return [(onde, quem) for tipo, onde, quem in mundo_a23.linha_do_tempo if tipo == "Connect"]


def _andar(central: cr.CentralDoRadio, relogio_a23: rm.Relogio, segundos: int) -> None:
    for _ in range(segundos):
        relogio_a23.dormir(1.0)
        central.religar()


def _ler(dono_a23: bd.DonoVivo, botoes: set[str], aparelho: str = VERMELHO) -> None:
    dono_a23._vaga.observar({aparelho: frozenset(botoes)})


def test_a_saida_sem_razao_de_controle_parado_nao_e_chamada_de_volta(
    diario_a5: Path, mundo_a23: rm.RadioDeMentira, dono_a23: bd.DonoVivo, relogio_a23: rm.Relogio
) -> None:
    mundo_a23.pareado(SALA, VERMELHO, conectado=True)
    central = _central_a23(dono_a23, mundo_a23, relogio_a23)
    _ler(dono_a23, set())
    mundo_a23.desligar(VERMELHO)

    _andar(central, relogio_a23, VOLTAS_DE_UMA_JANELA)

    assert _connects(mundo_a23) == []


def test_a_saida_sem_razao_de_controle_em_uso_e_chamada_de_volta(
    diario_a5: Path, mundo_a23: rm.RadioDeMentira, dono_a23: bd.DonoVivo, relogio_a23: rm.Relogio
) -> None:
    mundo_a23.pareado(SALA, VERMELHO, conectado=True)
    central = _central_a23(dono_a23, mundo_a23, relogio_a23)
    _ler(dono_a23, {"cross"})
    mundo_a23.desligar(VERMELHO)

    _andar(central, relogio_a23, 6)

    assert _connects(mundo_a23) == [(SALA, VERMELHO)]


def test_o_controle_desligado_segurando_o_ps_nao_e_chamado_de_volta(
    diario_a5: Path, mundo_a23: rm.RadioDeMentira, dono_a23: bd.DonoVivo, relogio_a23: rm.Relogio
) -> None:
    mundo_a23.pareado(SALA, VERMELHO, conectado=True)
    central = _central_a23(dono_a23, mundo_a23, relogio_a23)
    _ler(dono_a23, {"cross"})
    _ler(dono_a23, {"cross", "ps"})
    mundo_a23.desligar(VERMELHO)

    _andar(central, relogio_a23, VOLTAS_DE_UMA_JANELA)

    assert _connects(mundo_a23) == []


def test_o_botao_mexido_ha_muito_tempo_nao_conta_como_em_uso(
    diario_a5: Path, mundo_a23: rm.RadioDeMentira, dono_a23: bd.DonoVivo, relogio_a23: rm.Relogio
) -> None:
    mundo_a23.pareado(SALA, VERMELHO, conectado=True)
    central = _central_a23(dono_a23, mundo_a23, relogio_a23)
    _ler(dono_a23, {"cross"})
    relogio_a23.agora += bd.MEXIA_ATE_CAIR_S + 1.0
    _ler(dono_a23, {"cross"})
    mundo_a23.desligar(VERMELHO)

    _andar(central, relogio_a23, VOLTAS_DE_UMA_JANELA)

    assert _connects(mundo_a23) == []


def test_o_ultimo_tique_velho_nao_diz_que_o_controle_estava_em_uso(
    diario_a5: Path, mundo_a23: rm.RadioDeMentira, dono_a23: bd.DonoVivo, relogio_a23: rm.Relogio
) -> None:
    mundo_a23.pareado(SALA, VERMELHO, conectado=True)
    central = _central_a23(dono_a23, mundo_a23, relogio_a23)
    _ler(dono_a23, {"cross"})
    relogio_a23.agora += bd.TIQUE_LIDO_VALE_ATE_S + 1.0
    mundo_a23.desligar(VERMELHO)

    _andar(central, relogio_a23, VOLTAS_DE_UMA_JANELA)

    assert _connects(mundo_a23) == []


def test_a_saida_com_razao_de_queda_segue_chamando_o_controle_parado(
    diario_a5: Path, mundo_a23: rm.RadioDeMentira, dono_a23: bd.DonoVivo, relogio_a23: rm.Relogio
) -> None:
    mundo_a23.pareado(SALA, VERMELHO, conectado=True)
    central = _central_a23(dono_a23, mundo_a23, relogio_a23)
    _ler(dono_a23, set())
    mundo_a23._emitir(bd.Sinal("desconectou", caminho=rm.no_de(SALA, VERMELHO),
                           razao=bd.RAZAO_TIMEOUT))
    mundo_a23.desligar(VERMELHO)

    _andar(central, relogio_a23, 6)

    assert _connects(mundo_a23) == [(SALA, VERMELHO)]


def test_o_bluez_que_ja_mandou_a_razao_a_entrega_a_cada_saida(
    diario_a5: Path, mundo_a23: rm.RadioDeMentira, dono_a23: bd.DonoVivo, relogio_a23: rm.Relogio
) -> None:
    mundo_a23.pareado(SALA, VERMELHO, conectado=True)
    mundo_a23.pareado(SALA, AZUL, conectado=True)
    central = _central_a23(dono_a23, mundo_a23, relogio_a23)
    mundo_a23._emitir(bd.Sinal("desconectou", caminho=rm.no_de(SALA, AZUL),
                           razao=bd.RAZAO_DO_CONTROLE))
    mundo_a23.desligar(AZUL)
    _ler(dono_a23, set())
    mundo_a23.desligar(VERMELHO)

    _andar(central, relogio_a23, 6)

    assert (SALA, VERMELHO) in _connects(mundo_a23)


def test_a_faxina_pergunta_a_ponte_uma_vez_e_nao_tenta_o_esquecer_sem_a_regra(
    diario_a5: Path, mundo_a23: rm.RadioDeMentira, dono_a23: bd.DonoVivo, relogio_a23: rm.Relogio,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    esquecidos: list[tuple[str, str]] = []

    def esquecer(adaptador: str, aparelho: str) -> tuple[bool, str]:
        esquecidos.append((adaptador, aparelho))
        return mundo_a23.esquecer_na_ponte(adaptador, aparelho)

    monkeypatch.setattr(cr, "esquecer_pela_ponte", esquecer)
    mundo_a23.pareado(SALA, VERMELHO, conectado=True)
    mundo_a23.pareado(QUARTO, VERMELHO, host=False)
    ponte = _PonteA23(["o sudo sem senha para a ponte não está no lugar"])
    central = _central_a23(dono_a23, mundo_a23, relogio_a23, ponte=ponte)  # type: ignore[arg-type]

    for _ in range(10):
        assert central.esquecer_as_sobras() is None

    assert ponte.perguntas == 1
    assert esquecidos == []

    ponte.motivos = []
    ponte.a_firma = 2
    assert central.esquecer_as_sobras() == (QUARTO, VERMELHO)
    assert ponte.perguntas == 2
    assert esquecidos == [(QUARTO, VERMELHO)]


P1 = "aa:bb:cc:00:00:01"


P2 = "aa:bb:cc:00:00:02"


_CAMINHO = "/org/bluez/hci0/dev_AA_BB_CC_00_00_02"


class _Bus:
    def __init__(self, *, conectado: str = "true", connect_ok: bool = True) -> None:
        self.conectado = conectado
        self.connect_ok = connect_ok
        self.chamadas: list[str] = []

    def __call__(self, argumentos: Any) -> str | None:
        args = list(argumentos)
        if args[0] == "tree":
            return f"{_CAMINHO}\n/org/bluez/hci0/dev_AA_BB_CC_00_00_09\n"
        if args[0] == "get-property" and args[-1] == "Connected":
            return f"b {self.conectado}"
        if args[0] == "get-property" and args[-1] == "Modalias":
            if args[2] == _CAMINHO:
                return 's "usb:v054Cp0CE6d0100"'
            return 's "usb:v046DpC52Bd0100"'
        if args[0] == "call":
            self.chamadas.append(args[-1])
            if args[-1] == "Connect" and not self.connect_ok:
                return None
            return ""
        return None


def test_o_elo_morto_cai_e_o_controle_e_chamado_de_volta() -> None:
    bus = _Bus(conectado="true")
    desfecho = radio.reconectar(P2, executar=bus)

    assert bus.chamadas == ["Disconnect", "Connect"], bus.chamadas
    assert desfecho.estado == radio.ESTADO_VOLTOU
    assert desfecho.endereco == radio.mascarar(P2)


def test_o_controle_fora_do_radio_nao_leva_disconnect() -> None:
    bus = _Bus(conectado="false")
    desfecho = radio.reconectar(P2, executar=bus)

    assert bus.chamadas == ["Connect"], bus.chamadas
    assert desfecho.estado == radio.ESTADO_VOLTOU


def test_o_connect_recusado_devolve_o_ps_para_o_usuario() -> None:
    bus = _Bus(conectado="true", connect_ok=False)
    desfecho = radio.reconectar(P2, executar=bus)

    assert bus.chamadas == ["Disconnect", "Connect"]
    assert desfecho.estado == radio.ESTADO_SO_O_PS
    assert "PS" in desfecho.porque


def test_a_lista_do_radio_so_traz_dualsense() -> None:
    bus = _Bus()
    achados = radio.dualsenses_do_radio(executar=bus)

    assert [mac for mac, _ in achados] == [P2], achados


def test_quem_esta_na_mesa_nao_e_tocado(monkeypatch: Any) -> None:
    raiz = __import__("pathlib").Path(__file__).resolve().parents[2]
    interface = raiz / "src" / "hefesto_dualsense4unix" / "interface"
    if str(interface) not in sys.path:
        sys.path.insert(0, str(interface))
    from pacotes import Contexto
    from pacotes import a01_jogar as a01

    tocados: list[str] = []

    def _lista(**_k: Any) -> list[tuple[str, bool | None]]:
        return [(P1, True), (P2, True)]

    def _reconectar(mac: str, **_k: Any) -> Any:
        tocados.append(mac)
        return radio.Resultado(radio.ESTADO_VOLTOU, radio.FRASE_VOLTOU, mac)

    monkeypatch.setattr(radio, "dualsenses_do_radio", _lista)
    monkeypatch.setattr(radio, "reconectar", _reconectar)

    ctx = Contexto(
        state={}, mesa=[{"uniq": P1, "jogador": 1}], conectados=[], estados={}
    )
    voltaram, esperam = a01._o_radio_de_volta(ctx)

    assert tocados == [P2], "o controle da mesa foi mexido"
    assert (voltaram, esperam) == (1, 0)


def test_a_suite_nunca_alcanca_o_bus_de_verdade() -> None:
    assert bluez_dbus.a_suite_esta_rodando() is True
    assert bluez_dbus.busctl(["tree", bluez_dbus.SERVICO, "--list"]) is None
    assert radio.dualsenses_do_radio() == []
    assert radio.reconectar(P2).estado == radio.ESTADO_SEM_ALVO


def test_a_porta_de_fuga_existe_e_e_declarada(monkeypatch: Any) -> None:
    monkeypatch.setenv(radio.RADIO_DE_VERDADE_NA_SUITE, "1")
    assert bluez_dbus.a_suite_esta_rodando() is False


def _dono_real_de_mentira(monkeypatch: Any) -> bluez_dbus.DonoVivo:
    barramento = bluez_dbus.BarramentoGio()
    monkeypatch.setattr(bluez_dbus.BarramentoGio, "vivo", lambda self: True)
    return bluez_dbus.DonoVivo(barramento)


def test_o_fio_de_outro_teste_nao_ve_a_porta_aberta(monkeypatch: Any) -> None:
    monkeypatch.setenv(radio.RADIO_DE_VERDADE_NA_SUITE, "1")
    visto: list[bool] = []
    fio = threading.Thread(target=lambda: visto.append(bluez_dbus.a_suite_esta_rodando()))
    fio.start()
    fio.join(5)
    assert visto == [True], "o fio vazado viu o rádio aberto"
    assert bluez_dbus.a_suite_esta_rodando() is False


def test_o_fio_vazado_com_a_porta_aberta_nao_abre_o_barramento_real(monkeypatch: Any) -> None:
    abriu: list[str] = []
    monkeypatch.setattr(bluez_dbus, "_DONO", None)
    monkeypatch.setattr(bluez_dbus, "_GIO_FALHOU_EM", None)

    def _abrir() -> None:
        abriu.append("abriu")

    monkeypatch.setattr(bluez_dbus, "_ligar_o_dono_do_sistema", _abrir)
    monkeypatch.setenv(radio.RADIO_DE_VERDADE_NA_SUITE, "1")
    entregue: list[Any] = []
    fio = threading.Thread(target=lambda: entregue.append(bluez_dbus.dono()))
    fio.start()
    fio.join(5)
    assert abriu == [] and isinstance(entregue[0], bluez_dbus.PeloBusctl), (abriu, entregue)
    bluez_dbus.dono()
    assert abriu == ["abriu"], "a porta não abre para o próprio teste que a pediu"


def test_o_dono_real_herdado_nao_e_entregue_sob_a_suite(monkeypatch: Any) -> None:
    real = _dono_real_de_mentira(monkeypatch)
    monkeypatch.setattr(bluez_dbus, "_DONO", real)
    assert bluez_dbus.e_o_dono_de_verdade(real)
    entregue = bluez_dbus.dono()
    assert entregue is not real and isinstance(entregue, bluez_dbus.PeloBusctl)


def test_o_dubles_que_se_diz_do_sistema_segue_sendo_entregue(monkeypatch: Any) -> None:
    from tests.unit import bluez_de_mentira as bm

    dubles = bluez_dbus.DonoVivo(bm.BarramentoDeMentira(e_do_sistema=True))
    monkeypatch.setattr(bluez_dbus, "_DONO", dubles)
    assert not bluez_dbus.e_o_dono_de_verdade(dubles)
    assert bluez_dbus.dono() is dubles


def test_o_dono_aberto_pela_porta_deixa_o_global_como_estava_1(monkeypatch: Any) -> None:
    assert bluez_dbus._DONO is None or not bluez_dbus.e_o_dono_de_verdade(bluez_dbus._DONO)
    real = _dono_real_de_mentira(monkeypatch)
    bluez_dbus._DONO = real
    _DEIXADOS.append(real)


def test_o_dono_aberto_pela_porta_deixa_o_global_como_estava_2() -> None:
    assert _DEIXADOS, "o par só vale depois do primeiro"
    assert not bluez_dbus.e_o_dono_de_verdade(bluez_dbus._DONO), "o dono real atravessou o caso"


_DEIXADOS: list[Any] = []


APARELHO_A = "aa:bb:cc:00:00:11"


APARELHO_B = "aa:bb:cc:00:00:12"


ADAPTADOR_A25 = "aa:bb:cc:00:00:0a"


def _resposta_rssi(handle: int, rssi: int, *, status: int = 0) -> bytes:
    params = bytes([status]) + struct.pack("<H", handle) + struct.pack("<b", rssi)
    corpo = bytes([0x01]) + struct.pack("<H", ar.OPCODE_LER_RSSI) + params
    return bytes([0x04, 0x0E, len(corpo)]) + corpo


def test_o_read_rssi_e_o_que_o_filtro_do_kernel_deixa_sem_root() -> None:
    ogf, ocf = ar.OPCODE_LER_RSSI >> 10, ar.OPCODE_LER_RSSI & 0x3FF
    assert (ogf, ocf) == (0x05, 0x0005)
    assert (0x000000EA >> ocf) & 1 == 1


@pytest.mark.parametrize("rssi", [-58, -53, -31, -10, 0, 4])
def test_o_rssi_sai_assinado_da_resposta(rssi: int) -> None:
    assert ar.rssi_da_resposta(_resposta_rssi(12, rssi), 12) == rssi


def test_resposta_de_outro_enlace_ou_com_erro_nao_e_o_sinal() -> None:
    assert ar.rssi_da_resposta(_resposta_rssi(13, -40), 12) is None
    assert ar.rssi_da_resposta(_resposta_rssi(12, -40, status=0x02), 12) is None


def test_ler_rssi_manda_so_o_comando_de_leitura_e_filtra_a_resposta() -> None:
    falso = _SocketDeMentira(_resposta_rssi(12, -53))
    assert ar.ler_rssi(0, 12, abrir=lambda _hci: falso) == -53  # type: ignore[arg-type,return-value]
    assert falso.enviados == [struct.pack("<BHBH", 0x01, ar.OPCODE_LER_RSSI, 2, 12)]
    ((nivel, nome, filtro),) = falso.opcoes
    assert (nivel, nome) == (0, 2)
    _tipos, _eventos, _, opcode = struct.unpack("<IIIH2x", filtro)
    assert opcode == ar.OPCODE_LER_RSSI


def test_ler_rssi_sem_resposta_ou_sem_socket_e_nao_sei() -> None:
    mudo = _SocketDeMentira(None)
    assert ar.ler_rssi(0, 12, prazo_s=0.05, abrir=lambda _hci: mudo) is None  # type: ignore[arg-type,return-value]

    def recusa(_hci: int) -> socket.socket:
        raise PermissionError(1, "Operation not permitted")

    assert ar.ler_rssi(0, 12, abrir=recusa) is None


def test_no_modo_falso_o_rssi_nunca_pergunta_ao_radio_de_verdade(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HEFESTO_DUALSENSE4UNIX_FAKE", "1")
    monkeypatch.setattr(socket, "socket", lambda *a, **k: (_ for _ in ()).throw(
        AssertionError("a suíte abriu um socket HCI para perguntar o sinal")))
    assert ar.ler_rssi(0, 12) is None


def _leitura(*enlaces: ar.Enlace) -> ar.ArDoAdaptador:
    return ar.ArDoAdaptador(hci=2, endereco=ADAPTADOR_A25, entrada_por_s=700.0, conexoes=enlaces)


def test_o_sinal_de_cada_enlace_acl_chega_pelo_uniq_do_controle() -> None:
    leitura = _leitura(
        ar.Enlace(12, APARELHO_A, ar.TIPO_ACL, True, 1, 7),
        ar.Enlace(13, APARELHO_B, ar.TIPO_ACL, True, 1, 7),
        ar.Enlace(14, "aa:bb:cc:00:00:13", 0x00, True, 1, 7),
    )
    perguntados: list[tuple[int, int]] = []

    def ler(hci: int, handle: int) -> int | None:
        perguntados.append((hci, handle))
        return {12: -31, 13: None}[handle]

    sinais = rm_a25.sinais_dos_enlaces({ADAPTADOR_A25: leitura}, ler=ler)
    assert sinais == {"aabbcc000011": -31, "aabbcc000012": None}
    assert perguntados == [(2, 12), (2, 13)], "só o enlace ACL de dados tem sinal"


def test_o_servico_pergunta_o_sinal_numa_thread_de_segundo_em_segundo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.unit.test_radio import _handlers

    handlers = _handlers(monkeypatch)[1]
    perguntas: list[tuple[int, int]] = []
    nomes: list[str] = []

    def ler(hci: int, handle: int) -> int:
        perguntas.append((hci, handle))
        nomes.append(threading.current_thread().name)
        return -42

    handlers._ler_sinal = ler  # type: ignore[attr-defined]
    ar_do_adaptador = {ADAPTADOR_A25: _leitura(ar.Enlace(12, APARELHO_A, ar.TIPO_ACL, True, 1, 7))}
    handlers._talvez_ler_o_sinal(ar_do_adaptador)  # type: ignore[attr-defined]
    prazo = time.monotonic() + 2.0
    while handlers._leitor_proprio_do_sinal.em_voo and time.monotonic() < prazo:  # type: ignore[attr-defined]
        time.sleep(0.01)
    assert perguntas == [(2, 12)] and nomes == ["radio-sinal"]
    assert handlers._sinal_dos_enlaces == {"aabbcc000011": -42}  # type: ignore[attr-defined]
    handlers._talvez_ler_o_sinal(ar_do_adaptador)  # type: ignore[attr-defined]
    assert perguntas == [(2, 12)], "o sinal foi perguntado de novo antes do período"


def test_o_state_full_publica_o_sinal_do_controle_no_radio_e_nada_no_cabo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.unit.test_radio import UNIQ_1, UNIQ_CABO, _handlers

    handlers = _handlers(monkeypatch)[1]
    handlers._sinal_dos_enlaces = {UNIQ_1: -53}  # type: ignore[attr-defined]
    entradas: list[dict[str, Any]] = [
        {"uniq": UNIQ_1, "transport": "bt", "connected": True},
        {"uniq": UNIQ_CABO, "transport": "usb", "connected": True},
    ]
    handlers._merge_radio(entradas)  # type: ignore[attr-defined]
    assert [e["sinal_dbm"] for e in entradas] == [-53, None]


REFERENCIA_DE_DOIS = 280.0


def test_sinal_fraco_com_hz_caindo_e_longe_e_sinal_bom_com_hz_caindo_e_interferencia() -> None:
    longe = rm_a25.diagnosticar_o_movimento(21, sinal_dbm=-53, referencia_hz=REFERENCIA_DE_DOIS)
    interferencia = rm_a25.diagnosticar_o_movimento(30, sinal_dbm=-31, referencia_hz=REFERENCIA_DE_DOIS)
    liso = rm_a25.diagnosticar_o_movimento(237, sinal_dbm=-28, referencia_hz=REFERENCIA_DE_DOIS)
    assert (longe.causa, interferencia.causa, liso.causa) == (rm_a25.CAUSA_LONGE,
                                                              rm_a25.CAUSA_INTERFERENCIA, "")
    assert longe.nivel == interferencia.nivel == rm_a25.NIVEL_ENGASGA and liso.nivel == rm_a25.NIVEL_LISO
    assert rm_a25.nivel_do_movimento(21) == rm_a25.nivel_do_movimento(30)


def test_o_adaptador_cheio_diz_a_conta_de_quem_divide() -> None:
    d = rm_a25.diagnosticar_o_movimento(30, sinal_dbm=-31, referencia_hz=REFERENCIA_DE_DOIS,
                                    adaptador_cheio=True)
    assert d.causa == rm_a25.CAUSA_ADAPTADOR_CHEIO


def test_sinal_no_limiar_que_atrasa_ja_e_longe() -> None:
    d = rm_a25.diagnosticar_o_movimento(60, sinal_dbm=rm_a25.SINAL_QUE_ATRASA_DBM,
                                    referencia_hz=REFERENCIA_DE_DOIS)
    assert d.causa == rm_a25.CAUSA_LONGE
    d = rm_a25.diagnosticar_o_movimento(60, sinal_dbm=rm_a25.SINAL_QUE_ATRASA_DBM + 1,
                                    referencia_hz=REFERENCIA_DE_DOIS)
    assert d.causa == rm_a25.CAUSA_INTERFERENCIA


def test_o_x_perdido_mora_abaixo_do_limiar_que_perde_aperto() -> None:
    assert rm_a25.SINAL_QUE_PERDE_APERTO_DBM < rm_a25.SINAL_QUE_ATRASA_DBM
    d = rm_a25.diagnosticar_o_movimento(10, sinal_dbm=-55, referencia_hz=REFERENCIA_DE_DOIS)
    assert (d.nivel, d.causa) == (rm_a25.NIVEL_ENGASGA, rm_a25.CAUSA_LONGE)


@pytest.fixture()
def tela_limpa(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    relogio = [1000.0]
    monkeypatch.setattr(a08, "_RELOGIO_DO_NIVEL", lambda: relogio[0])
    for nome in ("_NIVEL_NA_TELA", "_CAUSA_NA_TELA", "_REFERENCIA_DO_HZ"):
        monkeypatch.setattr(a08, nome, {})
    return relogio


def _cena_a25(controles: dict[str, dict[str, Any]], *, lugar: str = "L1") -> dict[str, Any]:
    aparelhos = [{"id": ident, "tipo": "controle", "lugar": campos.pop("lugar", lugar),
                  "nome": "", "rotulo": "DualSense", "cor": "", "mic": False, "ponte": None,
                  "alem": False, "esperando": False, "fixo": False, "luz": True, **campos}
                 for ident, campos in controles.items()]
    return {"lugares": [{"id": "L1", "nome": "A"}, {"id": "L2", "nome": "B"}],
            "aparelhos": aparelhos, "evitados": [], "canais_medidos": {}, "vizinhos": [],
            "wifi": [], "portas": [], "procurando": a08.PROCURAR_DESLIGADO}


def _nivel_e_dica(cena: dict[str, Any], ident_ordem: int = 0) -> tuple[str, str]:
    campos = a08.campos_da_secao(cena, segurar=True)
    return campos["hz-nivel"][ident_ordem], campos["hz-dica"][ident_ordem]


def test_um_controle_sozinho_a_250_depois_de_650_fica_amarelo(tela_limpa: list[float]) -> None:
    for hz in (650.0, 640.0, 660.0):
        tela_limpa[0] += 1.0
        assert _nivel_e_dica(_cena_a25({"a": {"hz_mov": hz, "sinal": -30}}))[0] == rm_a25.NIVEL_LISO
    tela_limpa[0] += 10.0
    nivel, dica = _nivel_e_dica(_cena_a25({"a": {"hz_mov": 250.0, "sinal": -30}}))
    assert nivel == rm_a25.NIVEL_MEDIO
    assert dica == a08.FRASE_DA_CAUSA[rm_a25.CAUSA_INTERFERENCIA]


def test_dois_dividindo_o_adaptador_a_250_ficam_verdes(tela_limpa: list[float]) -> None:
    for _ in range(3):
        tela_limpa[0] += 1.0
        campos = a08.campos_da_secao(_cena_a25({"a": {"hz_mov": 270.0, "sinal": -30},
                                            "b": {"hz_mov": 250.0, "sinal": -28}}), segurar=True)
    assert campos["hz-nivel"] == [rm_a25.NIVEL_LISO, rm_a25.NIVEL_LISO]


def test_quando_chega_o_segundo_a_referencia_do_primeiro_recomeca(tela_limpa: list[float]) -> None:
    for _ in range(3):
        tela_limpa[0] += 1.0
        a08.campos_da_secao(_cena_a25({"a": {"hz_mov": 650.0, "sinal": -30}}), segurar=True)
    tela_limpa[0] += 1.0
    campos = a08.campos_da_secao(_cena_a25({"a": {"hz_mov": 300.0, "sinal": -30},
                                        "b": {"hz_mov": 300.0, "sinal": -30}}), segurar=True)
    assert campos["hz-nivel"] == [rm_a25.NIVEL_LISO, rm_a25.NIVEL_LISO]


def test_o_controle_que_muda_de_adaptador_recomeca_a_referencia(tela_limpa: list[float]) -> None:
    for _ in range(3):
        tela_limpa[0] += 1.0
        a08.campos_da_secao(_cena_a25({"a": {"hz_mov": 650.0, "sinal": -30}}), segurar=True)
    tela_limpa[0] += 1.0
    nivel, _ = _nivel_e_dica(_cena_a25({"a": {"hz_mov": 300.0, "sinal": -30, "lugar": "L2"}}))
    assert nivel == rm_a25.NIVEL_LISO, "o 650 do L1 não é a referência dele no L2"


def test_pelo_radio_sem_sinal_a_linha_nao_e_verde_e_diz_que_nao_sabe(
    tela_limpa: list[float],
) -> None:
    tela_limpa[0] += 1.0
    nivel, dica = _nivel_e_dica(_cena_a25({"a": {"hz_mov": 300.0, "sinal": None}}))
    assert nivel != rm_a25.NIVEL_LISO
    assert dica == a08.FRASE_DA_CAUSA[rm_a25.CAUSA_SEM_SINAL] and "desconhecido" in dica


def test_pelo_cabo_nao_ha_sinal_a_pedir(tela_limpa: list[float]) -> None:
    tela_limpa[0] += 1.0
    nivel, dica = _nivel_e_dica(_cena_a25({"a": {"hz_mov": 900.0, "sinal": None, "usb": True}}))
    assert nivel == rm_a25.NIVEL_LISO and dica == a08.DICA_DO_MOVIMENTO[rm_a25.NIVEL_LISO]


def test_o_mergulho_de_um_segundo_fica_na_tela_com_a_frase_dele(tela_limpa: list[float]) -> None:
    for _ in range(3):
        tela_limpa[0] += 1.0
        _nivel_e_dica(_cena_a25({"a": {"hz_mov": 280.0, "sinal": -30}}))
    tela_limpa[0] += 1.0
    nivel, dica = _nivel_e_dica(_cena_a25({"a": {"hz_mov": 36.0, "sinal": -52}}))
    assert (nivel, dica) == (rm_a25.NIVEL_ENGASGA, a08.FRASE_DA_CAUSA[rm_a25.CAUSA_LONGE])
    tela_limpa[0] += 1.0
    nivel, dica = _nivel_e_dica(_cena_a25({"a": {"hz_mov": 280.0, "sinal": -30}}))
    assert (nivel, dica) == (rm_a25.NIVEL_ENGASGA, a08.FRASE_DA_CAUSA[rm_a25.CAUSA_LONGE])
    tela_limpa[0] += rm_a25.SEGURA_O_NIVEL_S
    assert _nivel_e_dica(_cena_a25({"a": {"hz_mov": 280.0, "sinal": -30}}))[0] == rm_a25.NIVEL_LISO


def test_so_o_controle_que_se_afastou_muda_o_vizinho_no_mesmo_adaptador_nao(
    tela_limpa: list[float],
) -> None:
    for _ in range(3):
        tela_limpa[0] += 1.0
        a08.campos_da_secao(_cena_a25({"p3": {"hz_mov": 282.0, "sinal": -30},
                                   "p4": {"hz_mov": 227.0, "sinal": -31}}), segurar=True)
    tela_limpa[0] += 1.0
    campos = a08.campos_da_secao(_cena_a25({"p3": {"hz_mov": 21.0, "sinal": -53},
                                        "p4": {"hz_mov": 237.0, "sinal": -28}}), segurar=True)
    assert campos["hz-nivel"] == [rm_a25.NIVEL_ENGASGA, rm_a25.NIVEL_LISO]
    assert campos["hz-dica"] == [a08.FRASE_DA_CAUSA[rm_a25.CAUSA_LONGE],
                                 a08.DICA_DO_MOVIMENTO[rm_a25.NIVEL_LISO]]


def test_a_tela_le_o_sinal_que_o_servico_publica() -> None:
    controle = {"uniq": "aabbcc000011", "transport": "bt", "adaptador": ADAPTADOR_A25,
                "hz_movimento": 21.0, "sinal_dbm": -53, "connected": True}
    ctx = a08.Contexto(state={"controllers": [controle]}, mesa=[], conectados=[], estados={})
    aparelhos = a08._aparelhos_da_cena(ctx, ctx.state, {}, [], (), {},
                                       [nome_do_jogador.mac(ADAPTADOR_A25)])
    assert [a["sinal"] for a in aparelhos] == [-53]


LIMIAR = rm_a25.SINAL_QUE_ATRASA_DBM


def test_a_pausa_comeca_na_primeira_leitura_fraca_e_so_acaba_com_folga_e_duas_leituras() -> None:
    pausa = rm_a25.PausaPeloSinal()
    assert pausa.ver(-31, 1.0, 1) is False
    assert pausa.ver(LIMIAR, 2.0, 2) is True, "no limiar que atrasa a ponte já cede"
    assert pausa.ver(-47, 3.0, 3) is True, "passou o limiar mas não a folga: segue pausada"
    boa = LIMIAR + rm_a25.FOLGA_DO_SINAL_DBM + 1
    assert pausa.ver(boa, 4.0, 4) is True, "uma leitura boa não basta"
    assert pausa.ver(-30, 5.0, 5) is False, "duas leituras boas seguidas soltam"


def test_a_leitura_boa_que_o_tique_relê_nao_conta_duas_vezes() -> None:
    pausa = rm_a25.PausaPeloSinal()
    pausa.ver(-60, 1.0, 1)
    for tique in range(4):
        assert pausa.ver(-30, 2.0 + tique * 0.25, 2) is True, "a mesma leitura valeu 2 vezes"
    assert pausa.ver(-30, 3.0, 3) is False


def test_uma_leitura_ruim_no_meio_zera_a_volta() -> None:
    pausa = rm_a25.PausaPeloSinal()
    pausa.ver(-60, 1.0, 1)
    pausa.ver(-30, 2.0, 2)
    assert pausa.ver(-60, 3.0, 3) is True
    assert pausa.ver(-30, 4.0, 4) is True, "a contagem de volta recomeçou do zero"
    assert pausa.ver(-30, 5.0, 5) is False


def test_nao_sei_nunca_pausa_e_nao_segura_a_pausa_para_sempre() -> None:
    pausa = rm_a25.PausaPeloSinal()
    assert pausa.ver(None, 1.0, 1) is False, "sem leitura a ponte pausou"
    assert pausa.ver(None, 2.0, 2) is False
    pausa.ver(-60, 3.0, 3)
    assert pausa.ver(None, 4.0, 4) is True, "um segundo sem resposta não prova que voltou"
    assert pausa.ver(None, 3.0 + rm_a25.SEM_SINAL_SOLTA_A_PAUSA_S + 1, 5) is False


class _Controles:
    def __init__(self) -> None:
        from tests.unit.test_radio import (
            ADAPTADOR_A_A3 as ADAPTADOR_A,
            CONTROLE_1_A3 as CONTROLE_1,
            CONTROLE_2_A3 as CONTROLE_2,
            _Diario,
            _governador,
            _Kernel,
            _Relogio,
        )

        self.c1, self.c2 = CONTROLE_1, CONTROLE_2
        self.relogio, self.registro = _Relogio(), _Diario()
        kernel = _Kernel()
        dado = kernel.por(0, ADAPTADOR_A)
        dado["enlaces"] = [(12, CONTROLE_1, ar.TIPO_ACL), (13, CONTROLE_2, ar.TIPO_ACL)]
        self.governador = _governador(kernel, self.relogio, self.registro)
        self.sinal = {12: -30, 13: -30}
        self.perguntas: list[tuple[int, int]] = []

        def ler(hci: int, handle: int) -> int | None:
            self.perguntas.append((hci, handle))
            return self.sinal[handle]

        self.leitor = rm_a25.LeitorDoSinal(ler, relogio=self.relogio)
        self.governador.leitor_do_sinal = self.leitor
        self.governador.tique()
        self.vagas = {}
        for uniq in (CONTROLE_1, CONTROLE_2):
            for tipo in ("som", "haptica"):
                vaga = self.governador.pedir_vaga(uniq, tipo)
                assert not hasattr(vaga, "motivo"), "a ponte foi recusada"
                vaga.subiu(tipo)  # type: ignore[union-attr]
                self.vagas[(uniq, tipo)] = vaga

    def um_segundo(self) -> None:
        self.relogio.agora += 1.0
        self.leitor.talvez_ler(self.governador.ultima_amostra() or {})
        prazo = time.monotonic() + 2.0
        while self.leitor.em_voo and time.monotonic() < prazo:
            time.sleep(0.002)
        self.governador.tique()

    def cedendo(self, uniq: str, tipo: str) -> bool:
        return bool(self.vagas[(uniq, tipo)].cedendo)  # type: ignore[attr-defined]


def test_o_controle_longe_pausa_o_som_e_a_vibracao_e_o_vizinho_segue() -> None:
    mesa = _Controles()
    mesa.um_segundo()
    assert not any(mesa.cedendo(u, t) for u in (mesa.c1, mesa.c2) for t in ("som", "haptica"))
    mesa.sinal[12] = LIMIAR - 5
    mesa.um_segundo()
    assert mesa.cedendo(mesa.c1, "som") and mesa.cedendo(mesa.c1, "haptica")
    assert not mesa.cedendo(mesa.c2, "som") and not mesa.cedendo(mesa.c2, "haptica"), (
        "o vizinho no mesmo adaptador, perto, pausou junto")
    [borda] = mesa.registro.de(gov_pausada())
    assert borda["controle"] == mesa.c1 and borda["depois"] == {"sinal_dbm": LIMIAR - 5}


def gov_pausada() -> str:

    return gov.PAUSADA_PELO_SINAL


def test_o_controle_volta_depois_de_duas_leituras_boas_e_o_diario_so_marca_as_bordas() -> None:

    mesa = _Controles()
    mesa.sinal[12] = -60
    mesa.um_segundo()
    mesa.um_segundo()
    assert mesa.cedendo(mesa.c1, "som")
    assert len(mesa.registro.de(gov.PAUSADA_PELO_SINAL)) == 1, "o diário repetiu a borda"
    mesa.sinal[12] = -30
    mesa.um_segundo()
    assert mesa.cedendo(mesa.c1, "som"), "uma leitura boa soltou a pausa"
    mesa.um_segundo()
    assert not mesa.cedendo(mesa.c1, "som") and not mesa.cedendo(mesa.c1, "haptica")
    assert len(mesa.registro.de(gov.VOLTOU_DO_SINAL)) == 1


def test_sem_leitura_do_sinal_a_ponte_nao_pausa() -> None:
    mesa = _Controles()
    mesa.sinal[12] = None  # type: ignore[assignment]
    for _ in range(3):
        mesa.um_segundo()
    assert not mesa.cedendo(mesa.c1, "som")
    assert mesa.registro.de(gov_pausada()) == []


def test_a_pausa_pelo_sinal_nao_entra_na_conta_da_fila_do_adaptador() -> None:
    mesa = _Controles()
    mesa.sinal[12] = -60
    mesa.um_segundo()
    vaga = mesa.vagas[(mesa.c1, "som")]
    assert vaga.cedendo is True and vaga._cedendo_pela_fila is False  # type: ignore[attr-defined]
    estado = next(iter(mesa.governador._estados.values()))  # type: ignore[attr-defined]
    assert estado.cedendo is False, "a pausa do sinal virou episódio de fila"


def test_a_ponte_publica_a_pausa_pelo_sinal_por_controle() -> None:
    from tests.unit.test_radio import ADAPTADOR_A_A3 as ADAPTADOR_A

    mesa = _Controles()
    mesa.sinal[12] = -60
    mesa.um_segundo()
    pontes = mesa.governador.publicar()[ADAPTADOR_A]["pontes"]
    assert {(p["uniq"], p["tipo"]): p["pausada_pelo_sinal"] for p in pontes} == {
        (mesa.c1, "som"): True, (mesa.c1, "vibracao"): True,
        (mesa.c2, "som"): False, (mesa.c2, "vibracao"): False,
    }


def test_a_ponte_que_sobe_com_o_controle_ja_longe_nasce_pausada() -> None:
    mesa = _Controles()
    mesa.sinal[12] = -60
    mesa.um_segundo()
    mesa.vagas[(mesa.c1, "som")].soltar("sem som")  # type: ignore[attr-defined]
    nova = mesa.governador.pedir_vaga(mesa.c1, "som")
    assert nova.cedendo is True, "a ponte nova escreveu antes da próxima leitura"  # type: ignore[union-attr]


def test_o_controle_pelo_cabo_nunca_pausa_porque_nao_tem_sinal() -> None:
    mesa = _Controles()
    mesa.sinal[12] = -80
    mesa.um_segundo()
    assert mesa.leitor.sinais().get("aabbcc000099") is None
    mesa.vagas[(mesa.c2, "som")].soltar("sem som")  # type: ignore[attr-defined]
    cabo = mesa.governador.pedir_vaga("aa:bb:cc:00:00:99", "som")
    assert cabo.cedendo is False  # type: ignore[union-attr]


def test_um_leitor_so_pergunta_uma_vez_por_segundo_por_enlace() -> None:
    mesa = _Controles()
    mesa.um_segundo()
    antes = len(mesa.perguntas)
    for _ in range(4):
        mesa.leitor.talvez_ler(mesa.governador.ultima_amostra() or {})
        mesa.governador.tique()
    assert len(mesa.perguntas) == antes, "perguntou de novo antes do período"
    assert antes == 2, "uma pergunta por enlace"


def test_o_leitor_do_servico_e_o_do_governador_quando_ele_existe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.unit.test_radio import _handlers

    handlers = _handlers(monkeypatch)[1]
    leitor = rm_a25.LeitorDoSinal(lambda _hci, _handle: -42)
    handlers._o_governador = lambda: type("G", (), {"leitor_do_sinal": leitor})()  # type: ignore[attr-defined]
    handlers._ler_sinal = None  # type: ignore[attr-defined]
    ar_do_adaptador = {ADAPTADOR_A25: _leitura(ar.Enlace(12, APARELHO_A, ar.TIPO_ACL, True, 1, 7))}
    handlers._talvez_ler_o_sinal(ar_do_adaptador)  # type: ignore[attr-defined]
    prazo = time.monotonic() + 2.0
    while leitor.em_voo and time.monotonic() < prazo:
        time.sleep(0.002)
    assert leitor.sinais() == {"aabbcc000011": -42}
    assert handlers._leitor_proprio_do_sinal is None, "o serviço abriu um segundo leitor"  # type: ignore[attr-defined]


def test_a_bomba_de_verdade_cala_com_o_controle_longe_e_volta_a_escrever_perto() -> None:
    from tests.unit.test_radio import _bomba

    mesa = _Controles()
    mesa.um_segundo()
    escritos: list[bytes] = []

    def escritor(report: bytes) -> int:
        escritos.append(report)
        return len(report)

    bomba = _bomba(mesa.vagas[(mesa.c1, "som")], mesa.relogio, escritor)
    quadro = b"\x35" + b"\x00" * 333
    mesa.sinal[12] = LIMIAR - 5
    mesa.um_segundo()
    for _ in range(10):
        assert bomba.escrever(quadro) is True, "a bomba tratou a pausa como queda"
    assert escritos == [], "a bomba escreveu no rádio com o controle longe"
    assert bomba.contagem.quadros_cedidos_ao_governador == 10
    mesa.sinal[12] = -30
    mesa.um_segundo()
    mesa.um_segundo()
    bomba.escrever(quadro)
    assert escritos == [quadro], "o controle voltou e a bomba seguiu calada"


def test_a_dica_da_linha_diz_que_a_ponte_esta_pausada_e_nao_por_causa_do_hz(
    tela_limpa: list[float],
) -> None:
    tela_limpa[0] += 1.0
    nivel, dica = _nivel_e_dica(_cena_a25({"a": {"hz_mov": 21.0, "sinal": -53, "ponte_pausada": True}}))
    assert nivel == rm_a25.NIVEL_ENGASGA
    assert dica == a08.FRASE_DA_CAUSA[rm_a25.CAUSA_LONGE_PAUSADA]
    assert "pausados" in dica and "mesa" not in dica.lower()
    tela_limpa[0] += 1.0
    _, dica = _nivel_e_dica(_cena_a25({"a": {"hz_mov": 21.0, "sinal": -53, "ponte_pausada": False}}))
    assert dica == a08.FRASE_DA_CAUSA[rm_a25.CAUSA_LONGE]


def test_a_tela_le_a_pausa_que_o_governador_publica() -> None:
    controle = {"uniq": "aabbcc000011", "transport": "bt", "adaptador": ADAPTADOR_A25,
                "hz_movimento": 21.0, "sinal_dbm": -53, "connected": True}
    ctx = a08.Contexto(state={"controllers": [controle]}, mesa=[], conectados=[], estados={})
    governador = {ADAPTADOR_A25: {"pontes": [{"uniq": APARELHO_A, "tipo": "som",
                                           "alem_do_limite": False, "pausada_pelo_sinal": True}]}}
    aparelhos = a08._aparelhos_da_cena(ctx, ctx.state, governador, [], (), {},
                                       [nome_do_jogador.mac(ADAPTADOR_A25)])
    assert [a["ponte_pausada"] for a in aparelhos] == [True]


SALA_A25 = "aa:bb:cc:00:00:a1"


QUARTO_A25 = "aa:bb:cc:00:00:b2"


FRACO, FORTE, OUTRO, ULTIMO = (f"aabbcc0000{n:02x}" for n in (1, 2, 3, 4))


def _controle_a25(uniq: str, sinal: int | None, ponte: str | None = "som") -> rm_a25.ControleNoAr:
    return rm_a25.ControleNoAr(uniq=uniq, ponte=ponte, sinal_dbm=sinal)


def _plano(endereco: str, controles: tuple[rm_a25.ControleNoAr, ...], n_max: int = 2) -> Any:

    return plano.PlanoDoAdaptador(
        endereco=endereco, apelido="Sala" if endereco == SALA_A25 else "Quarto",
        orcamento=rm_a25.OrcamentoDoAdaptador(adaptador=endereco, controles=controles, n_max=n_max))


def _mesa_a25(a: tuple[rm_a25.ControleNoAr, ...], b: tuple[rm_a25.ControleNoAr, ...], **kw: int) -> Any:
    return {SALA_A25: _plano(SALA_A25, a, **kw), QUARTO_A25: _plano(QUARTO_A25, b, **kw)}


def _ordem(planos: Any, ouvidos: Any = None) -> Any:

    return plano.ordem_de_redistribuicao(planos, ouvidos=ouvidos)


def _mesa_equilibrada() -> Any:
    return _mesa_a25((_controle_a25(FRACO, -55), _controle_a25(FORTE, -30)), (_controle_a25(OUTRO, -30),))


def test_sem_ninguem_que_ouca_o_fraco_a_conta_por_contagem_segue_como_era() -> None:
    assert _ordem(_mesa_equilibrada()) is None
    assert _ordem(_mesa_equilibrada(), {}) is None
    assert _ordem(_mesa_equilibrada(), {FRACO: {}}) is None
    desequilibrada = _mesa_a25((_controle_a25(FRACO, -55, None), _controle_a25(FORTE, -30, None),
                            _controle_a25(ULTIMO, -30, None)), ())
    antes = _ordem(desequilibrada)
    assert antes is not None and antes.controle == ULTIMO, "a regra antiga move o último a chegar"
    assert _ordem(desequilibrada, {FRACO: {}}) == antes, "ouvidos vazios mudaram a conta"


def test_o_fraco_que_o_outro_adaptador_ouve_bem_melhor_e_o_que_se_propoe_mover() -> None:
    ordem = _ordem(_mesa_equilibrada(), {FRACO: {QUARTO_A25.replace(":", ""): -40}})
    assert ordem is not None
    assert (ordem.controle, ordem.origem, ordem.destino, ordem.modo) == (
        FRACO, SALA_A25, QUARTO_A25, "som")
    assert (ordem.pontes_na_origem_depois, ordem.pontes_no_destino_depois) == (1, 2)
    assert "-55" in ordem.o_que_eu_vi and "-40" in ordem.o_que_eu_vi


def test_a_melhora_pequena_e_ruido_e_nao_move() -> None:
    quarto = QUARTO_A25.replace(":", "")
    assert _ordem(_mesa_equilibrada(), {FRACO: {quarto: -48}}) is None
    assert _ordem(_mesa_equilibrada(), {FRACO: {quarto: -47}}) is not None


def test_o_controle_de_sinal_bom_nao_se_move_por_mais_que_o_outro_o_ouca() -> None:
    assert _ordem(_mesa_equilibrada(), {FORTE: {QUARTO_A25.replace(":", ""): -10}}) is None


def test_sinal_que_o_radio_nao_leu_nunca_e_fraco() -> None:
    mesa = _mesa_a25((_controle_a25(FRACO, None), _controle_a25(FORTE, -30)), (_controle_a25(OUTRO, -30),))
    assert _ordem(mesa, {FRACO: {QUARTO_A25.replace(":", ""): -10}}) is None


def test_o_destino_sem_vaga_de_ponte_nao_recebe_o_fraco() -> None:
    cheio = _mesa_a25((_controle_a25(FRACO, -55), _controle_a25(FORTE, -30)),
                  (_controle_a25(OUTRO, -30), _controle_a25(ULTIMO, -30)))
    assert _ordem(cheio, {FRACO: {QUARTO_A25.replace(":", ""): -40}}) is None
    sem_ponte = _mesa_a25((_controle_a25(FRACO, -55, None), _controle_a25(FORTE, -30)),
                      (_controle_a25(OUTRO, -30), _controle_a25(ULTIMO, -30)))
    ordem = _ordem(sem_ponte, {FRACO: {QUARTO_A25.replace(":", ""): -40}})
    assert ordem is not None and ordem.modo == "", "o controle sem ponte não ocupa vaga de ponte"


def test_com_dois_fracos_vai_o_mais_fraco() -> None:
    mesa = _mesa_a25((_controle_a25(FRACO, -55), _controle_a25(FORTE, -62)), (_controle_a25(OUTRO, -30),))
    ordem = _ordem(mesa, {FRACO: {QUARTO_A25.replace(":", ""): -30},
                          FORTE: {QUARTO_A25.replace(":", ""): -35}})
    assert ordem is not None and ordem.controle == FORTE


def test_o_adaptador_que_ouve_o_controle_e_o_que_ele_ja_esta_nao_e_destino() -> None:
    folgado = _mesa_equilibrada()
    folgado = {e: _plano(e, p.orcamento.controles, n_max=4) for e, p in folgado.items()}
    assert _ordem(folgado, {FRACO: {SALA_A25.replace(":", ""): -20}}) is None


def test_na_sobra_de_pontes_o_fraco_que_o_outro_ouve_melhor_sai_no_lugar_do_ultimo() -> None:
    sobra = _mesa_a25((_controle_a25(FRACO, -55), _controle_a25(FORTE, -30), _controle_a25(ULTIMO, -30)), ())
    antes = _ordem(sobra)
    assert antes is not None and antes.controle == ULTIMO
    depois = _ordem(sobra, {FRACO: {QUARTO_A25.replace(":", ""): -38}})
    assert depois is not None and (depois.controle, depois.destino) == (FRACO, QUARTO_A25)


def test_a_central_monta_o_que_cada_adaptador_ouve_do_dono_vivo_sem_perguntar() -> None:

    from tests.unit.test_radio import _adaptadores, _objeto

    ctrl = "aa:bb:cc:00:00:01"
    aparelhos = [
        _objeto(SALA_A25, ctrl, pareado=True, conectado=True),
        _objeto(QUARTO_A25, ctrl, pareado=False, rssi=-41),
    ]
    dono = SimpleNamespace(
        pode_perguntar=lambda: True, atende_o_proprio_pareamento=True,
        adaptadores=lambda: _adaptadores(), aparelhos=lambda: aparelhos)
    central = cr.CentralDoRadio(dono=dono)  # type: ignore[arg-type]
    central._dono_visto = dono  # type: ignore[assignment]
    assert central._ouvidos_publicados() == {"aabbcc000001": {QUARTO_A25.replace(":", ""): -41}}
    central._dono_visto = None
    assert central._ouvidos_publicados() == {}, "sem dono vivo a central abriu o D-Bus"


def test_o_equilibrar_da_central_propoe_pelo_sinal_que_o_dono_ouviu() -> None:

    from tests.unit.test_radio import _adaptadores, _objeto

    ctrl = "aa:bb:cc:00:00:01"
    aparelhos = [_objeto(SALA_A25, ctrl, pareado=True, conectado=True),
                 _objeto(QUARTO_A25, ctrl, rssi=-40)]
    dono = SimpleNamespace(
        pode_perguntar=lambda: True, atende_o_proprio_pareamento=True,
        adaptadores=lambda: _adaptadores(), aparelhos=lambda: aparelhos)
    central = cr.CentralDoRadio(dono=dono)  # type: ignore[arg-type]
    central._dono_visto = dono  # type: ignore[assignment]
    central._planos = lambda ar=None, *, esperar=True: (_mesa_equilibrada(), frozenset())  # type: ignore[method-assign]
    ordem = central.propor(esperar=False)
    assert ordem is not None and (ordem.controle, ordem.destino) == (FRACO, QUARTO_A25)
    central._dono_visto = None
    assert central.propor(esperar=False) is None, "sem leitura do ar a proposta é a de contagem"


NO_HUB, DIRETA, TRASEIRA = "3-1.1.4", "3-4", "1-5"


def _arvore_do_ruido(
    monkeypatch: pytest.MonkeyPatch, portas: dict[str, str], *, pendrive: bool = True
) -> None:
    from hefesto_dualsense4unix.integrations import censo_do_barramento, entradas_do_gabinete
    from hefesto_dualsense4unix.integrations import mesa_de_radio, ruido_do_usb3
    from tests.unit import ensaio_das_ordens as ensaio

    def bluetooth(nome: str) -> Any:
        return ensaio.aparelho(nome, pai=f"usb{nome[0]}", busnum=int(nome[0]), devpath=nome[2:],
                               classe="e0", subclasse="01", protocolo="01")

    mais = [bluetooth(nome) for nome in portas.values() if nome != NO_HUB]
    if pendrive:
        mais.append(ensaio.aparelho("4-1.3", pai="4-1", busnum=4, devpath="1.3", classe="08",
                                    pci=ensaio.PCI_DO_HUB, atras_de_hub=True, velocidade=5000.0))
    censo = ensaio.censo(sem=("3-1.2", "4-1.1.2"), mais=tuple(mais))
    monkeypatch.setattr(censo_do_barramento, "ler_o_barramento", lambda: censo)
    monkeypatch.setattr(entradas_do_gabinete, "listar_entradas", ensaio.entradas)
    monkeypatch.setattr(mesa_de_radio, "adaptadores_bluetooth", lambda: [
        mesa_de_radio.Adaptador(interface=f"hci{n}", no=f"{ensaio.RAIZ}/{nome}")
        for n, nome in enumerate(portas.values())])
    monkeypatch.setattr(ruido_do_usb3, "adaptadores_na_mesa",
                        lambda: {f"hci{n}": e for n, e in enumerate(portas)})
    ruido = ruido_do_usb3.RuidoDoUsb3(retrato=lambda: frozenset({("mentira", 1)}))
    ruido.adaptadores()
    monkeypatch.setattr(cr, "RUIDO", ruido)
    monkeypatch.setattr(plano, "RUIDO", ruido)


def _central_do_ruido(enderecos: Any, varrendo: tuple[str, ...] = ()) -> cr.CentralDoRadio:
    adaptadores = tuple(
        bd.AdaptadorDoBluez(caminho=f"/org/bluez/hci{n}", hci=f"hci{n}", endereco=e,
                            varrendo=e in varrendo) for n, e in enumerate(enderecos))
    dono = SimpleNamespace(
        pode_perguntar=lambda: True, atende_o_proprio_pareamento=True,
        adaptadores=lambda: adaptadores, aparelhos=lambda: [])
    central = cr.CentralDoRadio(dono=dono, onde_esta=lambda _u: "",  # type: ignore[arg-type]
                                sysfs={"listar": lambda _p: [], "raiz": "/nao/existe"})
    central._dono_visto = dono  # type: ignore[assignment]
    return central


def _no_ar_a25(uniq: str, adaptador: str, ponte: str | None = None) -> dict[str, Any]:
    return {"uniq": uniq, "transport": "bt", "connected": True, "adaptador": adaptador,
            "ponte_do_radio": ponte}


@pytest.mark.parametrize("portas", [
    {SALA: NO_HUB, QUARTO: DIRETA},
    {QUARTO: NO_HUB, SALA: DIRETA},
    {SALA: NO_HUB, QUARTO: DIRETA, VARANDA: TRASEIRA},
    {VARANDA: NO_HUB, SALA: DIRETA, QUARTO: TRASEIRA},
], ids=["dois", "dois-trocados", "tres", "tres-trocados"])
def test_o_controle_novo_nao_nasce_no_adaptador_do_hub_com_usb3(
    monkeypatch: pytest.MonkeyPatch, portas: dict[str, str]
) -> None:
    no_hub = next(e for e, nome in portas.items() if nome == NO_HUB)
    limpos = [e for e in portas if e != no_hub]
    _arvore_do_ruido(monkeypatch, portas)
    central = _central_do_ruido(portas)
    for controles in ([], [_no_ar_a25(FORTE, e) for e in limpos],
                      [_no_ar_a25(u, limpos[0], "som") for u in (FORTE, OUTRO)]):
        assert central.escolher_destino(controles=controles) in limpos
    assert cr.CentralDoRadio.escolher_destino(
        _central_do_ruido(portas, varrendo=tuple(limpos)), controles=[]) == no_hub


def test_sem_o_usb3_no_hub_ou_com_um_adaptador_so_a_escolha_segue_como_era(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _arvore_do_ruido(monkeypatch, {SALA: NO_HUB, QUARTO: DIRETA}, pendrive=False)
    assert _central_do_ruido((SALA, QUARTO)).escolher_destino(controles=[]) == SALA
    _arvore_do_ruido(monkeypatch, {SALA: NO_HUB})
    sozinha = _central_do_ruido((SALA,))
    assert sozinha.escolher_destino(controles=[]) == SALA
    assert sozinha.propor([_no_ar_a25(FORTE, SALA)]) is None


def test_o_limpo_sem_vaga_de_ponte_cede_a_vez_ao_do_hub() -> None:
    cheio = _plano(QUARTO_A25, (_controle_a25(OUTRO, -30), _controle_a25(ULTIMO, -30)))
    do_hub = dataclasses.replace(_plano(SALA_A25, ()), com_ruido=True)
    ordem = plano.ordem_dos_destinos({SALA_A25: do_hub, QUARTO_A25: cheio})
    assert [p.endereco for p in ordem] == [SALA_A25, QUARTO_A25]


def _mesa_do_hub(a: Any, b: Any, *, ruidosos: tuple[str, ...] = (SALA_A25,)) -> Any:
    return {e: dataclasses.replace(p, com_ruido=e in ruidosos)
            for e, p in _mesa_a25(a, b).items()}


def test_dois_minutos_com_buraco_no_hub_com_usb3_propoem_o_adaptador_limpo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.core.minutos_com_buraco import MinutosComBuraco

    _arvore_do_ruido(monkeypatch, {SALA: NO_HUB, QUARTO: DIRETA})
    relogio = rm.Relogio()
    minutos = MinutosComBuraco(relogio=relogio)
    monkeypatch.setattr(cr, "MINUTOS", minutos)
    central = _central_do_ruido((SALA, QUARTO))
    controles = [_no_ar_a25(FORTE, QUARTO), _no_ar_a25(ULTIMO, SALA)]
    minutos.anotar(ULTIMO, recebidos=0, sinal=-31)
    assert central.propor(controles) is None, "um minuto só não prova o ruído"
    minutos.anotar(ULTIMO, recebidos=40, sinal=-31)
    minutos.anotar(ULTIMO, recebidos=None, sinal=-31)
    assert central.propor(controles) is None, "o rádio que recebe não está calado pelo ruído"
    relogio.dormir(60.0)
    minutos.anotar(ULTIMO, recebidos=0, sinal=-35)
    ordem = central.propor(controles)
    assert ordem is not None
    assert (ordem.controle, ordem.origem, ordem.destino) == (ULTIMO, SALA, QUARTO)
    assert ordem.publicar()["pelo_ruido"] is True
    assert central.propor([_no_ar_a25(FORTE, SALA), _no_ar_a25(ULTIMO, QUARTO)]) is None
    relogio.dormir(601.0)
    assert central.propor(controles) is None, "o buraco velho não vale para sempre"
    for _ in range(2):
        minutos.anotar(ULTIMO, recebidos=0, sinal=-60)
    assert central.propor(controles) is None, "o sinal fraco tem outra causa"


def test_o_equilibrio_nao_leva_quem_esta_limpo_para_o_hub_com_usb3() -> None:
    tres = tuple(_controle_a25(u, -30, None) for u in (FORTE, OUTRO, ULTIMO))
    assert _ordem(_mesa_do_hub((), tres)) is None
    assert _ordem(_mesa_do_hub((), tres, ruidosos=())) is not None
    assert _ordem(_mesa_do_hub(tres, ())).destino == QUARTO_A25


def test_o_ruido_se_rele_so_quando_o_barramento_muda_ou_falta_endereco() -> None:
    from hefesto_dualsense4unix.integrations import ruido_do_usb3

    leituras = [(frozenset[str](), False), (frozenset({"a"}), True), (frozenset[str](), True)]
    retrato, relogio, lidas = [frozenset({("x", 1)})], rm.Relogio(), []

    def ler() -> Any:
        lidas.append(1)
        return leituras[len(lidas) - 1]

    ruido = ruido_do_usb3.RuidoDoUsb3(ler, lambda: retrato[0], relogio)
    assert ruido.adaptadores() == ruido.adaptadores() == frozenset() and len(lidas) == 1
    relogio.dormir(ruido_do_usb3.SEM_ENDERECO_RELE_EM_S)
    assert ruido.adaptadores() == {"a"}, "o adaptador que ganhou endereço ficou por limpo"
    relogio.dormir(3600.0)
    assert ruido.adaptadores() == {"a"} and len(lidas) == 2
    retrato[0] = frozenset({("x", 2)})
    assert ruido.adaptadores() == frozenset() and len(lidas) == 3


def test_o_sinal_que_o_state_full_publica_chega_ao_equilibrar_sem_dubles_no_meio() -> None:

    def entrada(uniq: str, adaptador: str, sinal: int | None, slot: int) -> dict[str, Any]:
        return {"uniq": uniq, "transport": "bt", "connected": True, "adaptador": adaptador,
                "ponte_do_radio": "som", "sinal_dbm": sinal, "player_slot": slot}

    controles = [entrada(FRACO, SALA_A25, -55, 1), entrada(FORTE, SALA_A25, -30, 2),
                 entrada(OUTRO, QUARTO_A25, -30, 3)]
    planos = plano.plano_por_adaptador(controles, adaptadores=[SALA_A25, QUARTO_A25],
                                       listar=lambda _raiz: [])
    ouvidos = {FRACO: {QUARTO_A25.replace(":", ""): -40}}
    ordem = plano.ordem_de_redistribuicao(planos, ouvidos=ouvidos)
    assert ordem is not None and (ordem.controle, ordem.destino) == (FRACO, QUARTO_A25)
    controles[0]["sinal_dbm"] = None
    planos = plano.plano_por_adaptador(controles, adaptadores=[SALA_A25, QUARTO_A25],
                                       listar=lambda _raiz: [])
    assert plano.ordem_de_redistribuicao(planos, ouvidos=ouvidos) is None


ADAPTADOR_A_A26 = "aa:bb:cc:00:00:0a"


ADAPTADOR_B_A26 = "aa:bb:cc:00:00:0b"


ADAPTADOR_C = "aa:bb:cc:00:00:0c"


CONTROLES = tuple(f"02:fe:00:00:00:{i:02x}" for i in range(1, 8))


TECLADO_A26 = "02:fe:00:00:00:71"


FONES = tuple(f"02:fe:00:00:00:{i:02x}" for i in range(0x81, 0x84))


JANELAS = 3 * rm_a26.JANELAS_ABAIXO_DO_PISO_PARA_CORRIGIR


ESCRITAS_POR_JANELA = 24


class _RelogioA26:
    def __init__(self) -> None:
        self.agora = 1000.0

    def __call__(self) -> float:
        return self.agora


class _MedidorA26:

    def __init__(self, enlaces: dict[str, list[str]], entrada_por_s: float = 375.0) -> None:
        self.enlaces = enlaces
        self.entrada_por_s = entrada_por_s

    def amostrar(self) -> dict[str, ar.ArDoAdaptador]:
        return {
            adaptador: ar.ArDoAdaptador(
                hci=h, endereco=adaptador, entrada_por_s=self.entrada_por_s, saida_por_s=400.0,
                janela_s=gov.PERIODO_S,
                conexoes=tuple(
                    ar.Enlace(handle=16 * h + i, endereco=e, tipo=ar.TIPO_ACL, saida=True,
                              estado=1, link_mode=0)
                    for i, e in enumerate(enderecos)))
            for h, (adaptador, enderecos) in enumerate(self.enlaces.items())
        }


def _governador_a26(
    medidor: _MedidorA26, controles: tuple[str, ...], onde: str = ADAPTADOR_A_A26
) -> tuple[gov.GovernadorDoRadio, _RelogioA26]:
    relogio = _RelogioA26()
    governador = gov.GovernadorDoRadio(
        medidor=medidor, adaptador_de=lambda _u: onde, registrar=lambda *_a, **_k: None,
        relogio=relogio, controles_no_radio=lambda: list(controles))
    governador.tique()
    return governador, relogio


def _tres_pontes_escrevendo(
    entrada_por_s: float, livre_por_s: float | None = None
) -> tuple[gov.GovernadorDoRadio, list[gov.Vaga]]:
    tres = CONTROLES[:3]
    medidor = _MedidorA26(
        {ADAPTADOR_A_A26: [*tres, TECLADO_A26]},
        entrada_por_s=entrada_por_s if livre_por_s is None else livre_por_s)
    governador, relogio = _governador_a26(medidor, tres)
    medidor.entrada_por_s = entrada_por_s
    vagas = []
    for uniq in tres:
        vaga = governador.pedir_vaga(uniq, "som")
        assert isinstance(vaga, gov.Vaga), vaga
        vaga.subiu()
        vagas.append(vaga)
    for _ in range(JANELAS):
        for vaga in vagas:
            for _ in range(ESCRITAS_POR_JANELA):
                vaga.contar_escrita()
        relogio.agora += gov.PERIODO_S
        governador.tique()
    return governador, vagas


def test_1_o_teclado_parado_nao_baixa_o_teto() -> None:
    governador, vagas = _tres_pontes_escrevendo(375.0)
    publicado = governador.publicar()[ADAPTADOR_A_A26]
    assert publicado["medida"]["teto_corrigido"] is None, publicado
    assert publicado["medida"]["hz_por_controle"] == 125.0, publicado
    assert publicado["n_max"] == rm_a26.PONTES_POR_ADAPTADOR_MEDIDO
    assert not [v.uniq for v in vagas if v.alem_do_limite], "o teclado marcou vaga além do limite"


def test_2_a_entrada_que_cai_de_verdade_ainda_corrige() -> None:
    governador, vagas = _tres_pontes_escrevendo(300.0, livre_por_s=375.0)
    publicado = governador.publicar()[ADAPTADOR_A_A26]
    assert publicado["medida"]["teto_corrigido"] == 2, publicado
    assert publicado["medida"]["hz_por_controle"] == 100.0, publicado
    assert publicado["n_max"] == 2
    assert [v.alem_do_limite for v in vagas] == [False, False, True]
    assert not [v.uniq for v in vagas if v.derrubar], "o teto medido derrubou ponte"


def test_2b_a_entrada_que_ja_era_baixa_sem_ponte_nao_marca_vaga_alem_do_limite() -> None:
    governador, vagas = _tres_pontes_escrevendo(300.0)
    publicado = governador.publicar()[ADAPTADOR_A_A26]
    assert publicado["medida"]["hz_por_controle"] == 100.0, publicado
    assert publicado["medida"]["teto_corrigido"] is None, publicado
    assert publicado["n_max"] == rm_a26.PONTES_POR_ADAPTADOR_MEDIDO
    assert not [v.uniq for v in vagas if v.alem_do_limite]


def test_3_a_previsao_conta_so_os_controles() -> None:
    quatro = CONTROLES[:4]
    medidor = _MedidorA26({ADAPTADOR_A_A26: [*quatro, FONES[0]]}, entrada_por_s=700.0)
    governador, _relogio = _governador_a26(medidor, quatro)
    assert rm_a26.n_max_do_adaptador(5, ligado=False) < rm_a26.n_max_do_adaptador(4, ligado=False)
    assert governador.tetos() == {ADAPTADOR_A_A26: rm_a26.n_max_do_adaptador(4, ligado=False)}


def test_3b_sem_a_lista_todo_acl_conta_como_antes() -> None:
    quatro = CONTROLES[:4]
    governador = gov.GovernadorDoRadio(
        medidor=_MedidorA26({ADAPTADOR_A_A26: [*quatro, FONES[0]]}, entrada_por_s=700.0),
        adaptador_de=lambda _u: ADAPTADOR_A_A26, registrar=lambda *_a, **_k: None,
        relogio=_RelogioA26())
    governador.tique()
    assert governador.tetos() == {ADAPTADOR_A_A26: rm_a26.n_max_do_adaptador(5, ligado=False)}


def test_4_o_fone_que_entra_zera_a_media() -> None:
    tres = CONTROLES[:3]
    medidor = _MedidorA26({ADAPTADOR_A_A26: list(tres)}, entrada_por_s=375.0)
    governador, relogio = _governador_a26(medidor, tres)
    for _ in range(JANELAS):
        relogio.agora += gov.PERIODO_S
        governador.tique()
    assert governador._tetos[ADAPTADOR_A_A26].medida().entrada_livre == rm_a26.entrada_em_fatias(375.0)
    medidor.enlaces[ADAPTADOR_A_A26] = [*tres, FONES[0]]
    medidor.entrada_por_s = 400.0
    relogio.agora += gov.PERIODO_S
    governador.tique()
    medida = governador._tetos[ADAPTADOR_A_A26].medida()
    assert medida.entrada_livre == rm_a26.entrada_em_fatias(400.0), "a média velha ficou"
    assert medida.controles == 3


@pytest.fixture
def _subsystem_sem_fios(monkeypatch: pytest.MonkeyPatch) -> Any:

    class _FioParado:
        def __init__(self, *_a: Any, **_k: Any) -> None:
            pass

        def start(self) -> None:
            pass

        def is_alive(self) -> bool:
            return False

    controles = [
        mod.ControleNaLista(uniq=CONTROLES[0], caminho="/dev/hidraw90", transporte="rádio"),
        mod.ControleNaLista(uniq=CONTROLES[1], caminho="/dev/hidraw91", transporte="cabo"),
    ]
    sub = mod.AltoFalanteSubsystem(
        fonte_de_controles=lambda: list(controles),
        gerenciador=SimpleNamespace(),
        daemon=SimpleNamespace(),
    )
    monkeypatch.setattr(sub, "_instalar_o_numerador", lambda: None)
    monkeypatch.setattr(sub, "_ouvir_os_assinantes_da_haptica", lambda: None)
    monkeypatch.setattr(af, "registrar_dizedor_da_fonte", lambda _d: None)
    monkeypatch.setattr(mod, "threading", SimpleNamespace(Thread=_FioParado))
    return sub


def test_5_o_alto_falante_entrega_a_lista(
    monkeypatch: pytest.MonkeyPatch, _subsystem_sem_fios: Any
) -> None:
    recebido: dict[str, Any] = {}
    medidor = _MedidorA26({ADAPTADOR_A_A26: [CONTROLES[0], FONES[0]]})

    def _de_producao(
        cls: type[gov.GovernadorDoRadio], /, **kwargs: Any
    ) -> gov.GovernadorDoRadio:
        recebido.update(kwargs)
        governador = cls(medidor=medidor, registrar=lambda *_a, **_k: None,
                         relogio=_RelogioA26(), **kwargs)
        governador.iniciar = lambda: None  # type: ignore[method-assign]
        return governador

    monkeypatch.setattr(gov.GovernadorDoRadio, "de_producao", classmethod(_de_producao))
    sub = _subsystem_sem_fios
    asyncio.run(sub.start(SimpleNamespace(controller=None, store=None)))
    assert "controles_no_radio" in recebido, "o governador nasceu sem saber quem é controle"
    assert list(recebido["controles_no_radio"]()) == [CONTROLES[0]]
    governador = sub.governador
    governador.tique()
    with governador._trava:
        assert governador._controles_do_adaptador(ADAPTADOR_A_A26) == [
            gov._chave(CONTROLES[0])]


def test_6_a_ordem_da_d8_conta_so_os_controles() -> None:
    em_b, em_c = CONTROLES[:2], CONTROLES[2:5]
    medidor = _MedidorA26({
        ADAPTADOR_A_A26: [CONTROLES[5]],
        ADAPTADOR_B_A26: [*em_b, *FONES],
        ADAPTADOR_C: list(em_c),
    }, entrada_por_s=700.0)
    governador, _relogio = _governador_a26(medidor, (*em_b, *em_c, CONTROLES[5]))
    with governador._trava:
        ordem = governador._adaptadores_com_vaga(ADAPTADOR_A_A26)
    assert ordem == (ADAPTADOR_B_A26, ADAPTADOR_C), ordem


def test_7_em_repouso_a_vaga_se_decide_so_pelos_controles() -> None:
    quatro = CONTROLES[:4]
    governador = gov.GovernadorDoRadio(
        medidor=_MedidorA26({ADAPTADOR_A_A26: [*quatro, FONES[0]]}, entrada_por_s=500.0),
        adaptador_de=lambda _u: ADAPTADOR_A_A26, registrar=lambda *_a, **_k: None,
        relogio=_RelogioA26(), controles_no_radio=lambda: list(quatro))
    governador._ligado = True
    governador._garantir_o_fio = lambda: False  # type: ignore[method-assign]
    vagas = [governador.pedir_vaga(uniq, "som") for uniq in quatro]
    assert all(isinstance(v, gov.Vaga) for v in vagas), vagas
    assert not [v.uniq for v in vagas if isinstance(v, gov.Vaga) and v.alem_do_limite]


def test_8_a_lista_se_le_uma_vez_por_amostra_e_a_falha_guarda_a_anterior() -> None:
    tres = CONTROLES[:3]
    lidas: list[int] = []
    quebrada = {"agora": False}

    def _ler() -> list[str]:
        lidas.append(1)
        if quebrada["agora"]:
            raise OSError("sysfs ilegível")
        return list(tres)

    relogio = _RelogioA26()
    governador = gov.GovernadorDoRadio(
        medidor=_MedidorA26({ADAPTADOR_A_A26: [*tres, TECLADO_A26]}),
        adaptador_de=lambda _u: ADAPTADOR_A_A26, registrar=lambda *_a, **_k: None,
        relogio=relogio, controles_no_radio=_ler)
    governador.tique()
    governador.tetos()
    governador.publicar()
    assert len(lidas) == 1, lidas
    quebrada["agora"] = True
    relogio.agora += gov.PERIODO_S
    governador.tique()
    assert len(lidas) == 2, lidas
    with governador._trava:
        assert governador._controles_do_adaptador(ADAPTADOR_A_A26) == [gov._chave(c) for c in tres]


BOA = 2.0 * rm_a26.HZ_MINIMO_DE_ENTRADA_COM_PONTE


BAIXA = 0.8 * rm_a26.HZ_MINIMO_DE_ENTRADA_COM_PONTE


PARA_CORRIGIR = rm_a26.JANELAS_ABAIXO_DO_PISO_PARA_CORRIGIR


class _Teto:

    def __init__(self, controles: int) -> None:
        self.teto = rm_a26.TetoMedido()
        self.controles = controles
        self.agora = 1000.0

    def ver(self, hz_por_controle: float, pontes: int, janelas: int = PARA_CORRIGIR) -> int | None:
        for _ in range(janelas):
            self.agora += gov.PERIODO_S
            self.teto.ver(
                formacao=CONTROLES[:self.controles], controles=self.controles,
                pontes_de_pe=pontes, pontes_escrevendo=pontes,
                entrada_por_s=hz_por_controle * self.controles, agora=self.agora)
        return self.teto.medida(self.agora).teto_corrigido


@pytest.mark.parametrize("controles", [1, 2, 3, 4])
def test_9_a_entrada_baixa_com_e_sem_ponte_nao_baixa_o_teto(controles: int) -> None:
    teto = _Teto(controles)
    assert teto.ver(BAIXA, 0) is None
    assert teto.ver(BAIXA, controles, janelas=JANELAS) is None


@pytest.mark.parametrize("controles", [1, 2, 3, 4])
def test_10_a_ponte_que_tira_a_entrada_baixa_o_teto_e_a_entrada_que_volta_o_mantem(
    controles: int,
) -> None:
    teto = _Teto(controles)
    assert teto.ver(BOA, 0) is None
    assert teto.ver(BAIXA, controles) == controles - 1
    assert teto.ver(BOA, 0, janelas=JANELAS) == controles - 1


@pytest.mark.parametrize("controles", [1, 2, 3, 4])
def test_11_a_correcao_que_a_entrada_sem_ponte_desmente_cai_e_nao_volta(controles: int) -> None:
    teto = _Teto(controles)
    assert teto.ver(BOA, 0) is None
    assert teto.ver(BAIXA, controles) == controles - 1
    assert teto.ver(BAIXA, 0, janelas=PARA_CORRIGIR - 1) == controles - 1
    assert teto.ver(BAIXA, 0, janelas=1) is None
    assert teto.ver(BAIXA, controles, janelas=JANELAS) is None
    assert teto.ver(BOA, controles) is None
    assert teto.ver(BAIXA, controles) == controles - 1


VOLTAS = 12


INTERVALO = 5.0


class PonteQueConta:
    def __init__(self) -> None:
        self.impede: list[str] = []
        self.funciona = True
        self.motivo = "a ponte saiu com 1"
        self.firma_atual: object = (1, 100)
        self.perguntas = 0
        self.pedidos: list[LinkDeRadio] = []

    def impedimentos(self) -> list[str]:
        self.perguntas += 1
        return list(self.impede)

    def firma(self) -> object:
        return self.firma_atual

    def desconectar(self, link: LinkDeRadio) -> tuple[bool, str]:
        self.pedidos.append(link)
        return (True, "") if self.funciona else (False, self.motivo)


class MesaA27:
    def __init__(self) -> None:
        self.links: list[LinkDeRadio] = [LINK_ZUMBI]

    def __call__(self) -> tuple[list[LinkDeRadio], set[str], set[tuple[str, str]], list[str]]:
        return list(self.links), {SAO}, set(CONHECIDOS), []


@pytest.fixture()
def diario_a27(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    caminho = tmp_path / "conexao-zumbi.json"
    monkeypatch.setattr(conexoes, "caminho_do_diario", lambda: caminho)
    return caminho


def _subsystem(ponte: PonteQueConta, mesa: MesaA27, **kwargs: Any) -> ConexoesSubsystem:
    vigia = VigiaDeZumbis(ponte=cast(PontePrivilegiada, ponte), segundos_para_zumbi=0.0,
                          **kwargs)
    return ConexoesSubsystem(vigia=vigia, olhador=mesa)


def _avisos(registros: Sequence[Mapping[str, Any]]) -> list[str]:
    return [
        str(r.get("recado"))
        for r in registros
        if r.get("event") == "conexao_zumbi" and r.get("log_level") == "warning"
    ]


def test_o_impedimento_se_pergunta_uma_vez_e_se_avisa_uma_vez(diario_a27: Path) -> None:
    ponte = PonteQueConta()
    ponte.impede = ["o sudo sem senha para a ponte não está no lugar"]
    subsystem = _subsystem(ponte, MesaA27())
    com_diario = 0
    with structlog.testing.capture_logs() as registros:
        for volta in range(VOLTAS):
            subsystem.uma_volta(100.0 + volta * INTERVALO)
            gravado = json.loads(diario_a27.read_text(encoding="utf-8"))
            if gravado["diario"] and ZUMBI in gravado["diario"][0]:
                com_diario += 1
    assert ponte.perguntas == 1, f"o sudo foi perguntado {ponte.perguntas} vezes"
    assert len(_avisos(registros)) == 1, _avisos(registros)
    assert com_diario == VOLTAS, "a aba Conexões perdeu o diário numa volta"
    assert ponte.pedidos == []


def test_a_firma_nova_da_ponte_faz_perguntar_e_agir_na_mesma_volta(diario_a27: Path) -> None:
    ponte = PonteQueConta()
    ponte.impede = ["a ponte privilegiada não está instalada"]
    subsystem = _subsystem(ponte, MesaA27())
    for volta in range(5):
        subsystem.uma_volta(100.0 + volta * INTERVALO)
    assert ponte.perguntas == 1
    ponte.firma_atual = (2, 200)
    ponte.impede = []
    veredito = subsystem.uma_volta(100.0 + 5 * INTERVALO)
    assert ponte.perguntas == 2
    assert veredito.derrubados == (LINK_ZUMBI,)
    assert ponte.pedidos == [LINK_ZUMBI]


def test_o_episodio_novo_pergunta_de_novo_uma_vez(diario_a27: Path) -> None:
    ponte = PonteQueConta()
    ponte.impede = ["o sudo sem senha para a ponte não está no lugar"]
    mesa = MesaA27()
    subsystem = _subsystem(ponte, mesa)
    agora = 100.0
    for _ in range(4):
        subsystem.uma_volta(agora)
        agora += INTERVALO
    mesa.links = []
    subsystem.uma_volta(agora)
    agora += INTERVALO
    mesa.links = [LINK_ZUMBI]
    with structlog.testing.capture_logs() as registros:
        for _ in range(4):
            subsystem.uma_volta(agora)
            agora += INTERVALO
    assert ponte.perguntas == 2
    assert len(_avisos(registros)) == 1, "o aviso que voltou depois do sumiço não saiu"


def test_o_segurado_pelo_teto_avisa_uma_vez(diario_a27: Path) -> None:
    ponte = PonteQueConta()
    subsystem = _subsystem(ponte, MesaA27(), janela_do_teto_s=600.0)
    primeiro = subsystem.uma_volta(100.0)
    assert primeiro.derrubados
    with structlog.testing.capture_logs() as registros:
        for volta in range(1, VOLTAS + 1):
            veredito = subsystem.uma_volta(100.0 + volta * INTERVALO)
            assert veredito.segurados_pelo_teto == (LINK_ZUMBI,)
    assert len(ponte.pedidos) == 1
    assert ponte.perguntas == 2, f"o sudo foi perguntado {ponte.perguntas} vezes"
    assert len(_avisos(registros)) == 1, _avisos(registros)


def test_a_ponte_que_falha_tenta_toda_volta_e_avisa_por_motivo(diario_a27: Path) -> None:
    ponte = PonteQueConta()
    ponte.funciona = False
    subsystem = _subsystem(ponte, MesaA27())
    agora = 100.0
    with structlog.testing.capture_logs() as registros:
        for _ in range(VOLTAS):
            subsystem.uma_volta(agora)
            agora += INTERVALO
    assert len(ponte.pedidos) == VOLTAS
    assert len(_avisos(registros)) == 1, _avisos(registros)
    ponte.motivo = "a ponte não respondeu: tempo esgotado"
    with structlog.testing.capture_logs() as registros:
        for _ in range(3):
            subsystem.uma_volta(agora)
            agora += INTERVALO
    avisos = _avisos(registros)
    assert len(avisos) == 1 and "tempo esgotado" in avisos[0], avisos


def test_a_firma_da_ponte_e_o_inode_e_o_ctime(tmp_path: Path) -> None:
    alvo = tmp_path / "bt_ponte_privilegiada.sh"
    pasta = tmp_path / "sudoers.d"
    pasta.mkdir()
    ponte = PontePrivilegiada(caminho=str(alvo), pasta_da_regra=str(pasta))
    ausente = ponte.firma()
    alvo.write_text("#!/bin/bash\n", encoding="utf-8")
    primeira = ponte.firma()
    assert primeira != ausente
    novo = tmp_path / "novo.sh"
    novo.write_text("#!/bin/bash\n# regravada\n", encoding="utf-8")
    novo.replace(alvo)
    assert ponte.firma() not in (ausente, primeira)


class PonteDaMaquina(PontePrivilegiada):
    perguntas = 0

    def impedimentos(self) -> list[str]:
        self.perguntas += 1
        motivos: list[str] = []
        if not Path(self.caminho).exists():
            motivos.append("a ponte privilegiada não está instalada")
        if not (Path(self.pasta_da_regra) / "49-hefesto-bt-ponte").exists():
            motivos.append("o sudo sem senha para a ponte não está no lugar")
        return motivos

    def desconectar(self, link: LinkDeRadio) -> tuple[bool, str]:
        return True, ""


def test_o_install_em_dois_passos_nao_prende_a_resposta_velha(
    tmp_path: Path, diario_a27: Path
) -> None:
    pasta = tmp_path / "sudoers.d"
    pasta.mkdir()
    alvo = tmp_path / "bt_ponte_privilegiada.sh"
    ponte = PonteDaMaquina(caminho=str(alvo), pasta_da_regra=str(pasta))
    vigia = VigiaDeZumbis(ponte=ponte, segundos_para_zumbi=0.0)
    subsystem = ConexoesSubsystem(vigia=vigia, olhador=MesaA27())
    assert subsystem.uma_volta(100.0).impedimentos
    alvo.write_text("#!/bin/bash\n", encoding="utf-8")
    assert subsystem.uma_volta(105.0).impedimentos
    time.sleep(0.05)
    (pasta / "49-hefesto-bt-ponte").write_text("regra\n", encoding="utf-8")
    veredito = subsystem.uma_volta(110.0)
    assert veredito.derrubados == (LINK_ZUMBI,), (
        f"a regra entrou e o vigia seguiu com a resposta velha: {veredito.impedimentos}"
    )
    assert ponte.perguntas == 3


def test_a_ponte_com_trava_repassa_a_firma_da_interna(tmp_path: Path) -> None:
    alvo = tmp_path / "bt_ponte_privilegiada.sh"
    alvo.write_text("#!/bin/bash\n", encoding="utf-8")
    interna = PontePrivilegiada(caminho=str(alvo))
    assert PonteComTrava(interna=interna).firma() == interna.firma()


VIGIA = RAIZ / "scripts" / "bt_health_watchdog.sh"


ADAPTADOR_A28 = "02:FE:00:00:00:A1"


CONTROLE_A28 = "02:FE:00:00:00:01"


OBJETO = f"/org/bluez/hci0/dev_{CONTROLE_A28.replace(':', '_')}"


TENTATIVAS = 6


DUBLES = {
    "busctl": f"""#!/bin/bash
case "$*" in
  *" Connect"|*" Connect "*) echo "$*" >>"$CHAMADAS"; /bin/sleep 0.2 ;;
  tree*) echo {OBJETO} ;;
  *" Address") echo 's "{ADAPTADOR_A28}"' ;;
  *" Connected"|*" Bonded"|*" Trusted"|*" Paired") echo 'b true' ;;
esac
exit 0
""",
    "sleep": "#!/bin/bash\nexec /bin/sleep 0.3\n",
    "systemctl": "#!/bin/bash\nexit 0\n",
    "journalctl": "#!/bin/bash\nexit 0\n",
    "bluetoothctl": "#!/bin/bash\nexit 0\n",
    "sdptool": "#!/bin/bash\nexit 0\n",
}


class CasaA28:
    def __init__(self, raiz: Path) -> None:
        self.chamadas, self.trava = raiz / "chamadas", raiz / "radio.lock"
        self.chamadas.touch()
        self.trava.touch()
        bins = raiz / "bin"
        bins.mkdir()
        for nome, texto in DUBLES.items():
            (bins / nome).write_text(texto, encoding="utf-8")
            (bins / nome).chmod(0o755)
        bonde = raiz / "bluez" / ADAPTADOR_A28 / CONTROLE_A28
        bonde.mkdir(parents=True)
        (bonde / "info").write_text(
            "[General]\nServices=00001124-0000-1000-8000-00805f9b34fb;\n[LinkKey]\nKey=00\n",
            encoding="utf-8")
        (raiz / "hidraw").mkdir()
        self.ambiente = {
            "PATH": f"{bins}:{os.environ['PATH']}", "HOME": str(raiz), "LC_ALL": "C.UTF-8",
            "CHAMADAS": str(self.chamadas), "HEFESTO_BT_SRC": str(raiz / "bluez"),
            "HEFESTO_BT_STAMP_DIR": str(raiz / "carimbos"),
            "HEFESTO_HIDRAW_ROOT": str(raiz / "hidraw"),
            "HEFESTO_RADIO_DIARIO_ROOT": str(raiz / "diario.jsonl"),
            "HEFESTO_RADIO_TRAVA": str(self.trava), "HEFESTO_BT_LOG_DEST": "none",
        }

    def subir(self) -> subprocess.Popen[str]:
        return subprocess.Popen(["bash", str(VIGIA)], env=self.ambiente, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def connects(self) -> list[str]:
        return self.chamadas.read_text(encoding="utf-8").splitlines()


@pytest.fixture
def casa(tmp_path: Path) -> CasaA28:
    return CasaA28(tmp_path)


def _ate(condicao: Callable[[], object], prazo_s: float) -> bool:
    fim = time.monotonic() + prazo_s
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.005)
    return False


def test_quem_pede_o_radio_entra_entre_duas_tentativas_e_o_vigia_sai(casa: CasaA28) -> None:
    vigia = casa.subir()
    try:
        assert _ate(casa.connects, 10.0), "o vigia não chegou a tentar"
        with casa.trava.open("r+") as trava:
            def pegar() -> bool:
                try:
                    fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    return False
                return True

            assert _ate(pegar, 10.0), "o vigia não soltou a trava do rádio"
            antes = len(casa.connects())
            assert antes < TENTATIVAS, "a trava só saiu depois da última tentativa"
            saida, _ = vigia.communicate(timeout=10)
            assert len(casa.connects()) == antes, "o vigia mexeu no rádio sem a trava"
        assert vigia.returncode == 0, saida
    finally:
        if vigia.poll() is None:
            vigia.kill()
            vigia.communicate()


def test_sem_ninguem_pedindo_o_vigia_faz_as_seis_tentativas_com_prazo_curto(casa: CasaA28) -> None:
    vigia = casa.subir()
    saida, _ = vigia.communicate(timeout=30)
    assert vigia.returncode == 0, saida
    tentativas = casa.connects()
    assert len(tentativas) == TENTATIVAS, saida
    for linha in tentativas:
        prazo = next((p for p in linha.split() if p.startswith("--timeout=")), "")
        assert prazo, linha
        assert 0 < int(prazo.removeprefix("--timeout=")) <= 5, linha


OUTRO_A29 = "aa:bb:cc:00:00:55"


FONE_A29 = "aa:bb:cc:00:00:66"


TIPO_SCO = 0x00


@pytest.fixture
def _sem_hcitool(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    vazio = tmp_path / "bin-sem-hcitool"
    vazio.mkdir()
    monkeypatch.setenv("PATH", str(vazio))
    assert shutil.which("hcitool") is None


def _mesa_a29() -> tuple[KernelDeMentira, ar.LeitorDoKernel]:
    kernel = KernelDeMentira()
    kernel.por(0, DONGLE_A)["enlaces"] = [
        (5, SAO, ar.TIPO_ACL),
        (6, OUTRO_A29, ar.TIPO_ACL),
        (7, FONE_A29, TIPO_SCO),
    ]
    kernel.por(1, DONGLE_B)["enlaces"] = [(9, ZUMBI, ar.TIPO_ACL)]
    return kernel, ar.LeitorDoKernel(ioctl=kernel.ioctl)


def _mudo(tmp_path: Path) -> Path:
    raiz = tmp_path / "bluetooth"
    (raiz / "hci0").mkdir(parents=True)
    (raiz / "hci0:5").mkdir()
    return raiz


@pytest.mark.usefixtures("_sem_hcitool")
def test_os_enlaces_acl_saem_do_kernel_cada_um_no_seu_adaptador() -> None:
    _kernel, leitor = _mesa_a29()

    achados, impedimentos = cz.links_de_pe({"hci0": DONGLE_A, "hci1": DONGLE_B}, leitor=leitor)

    assert impedimentos == []
    assert sorted((link.hci, link.adaptador, link.controle) for link in achados) == [
        ("hci0", DONGLE_A, SAO),
        ("hci0", DONGLE_A, OUTRO_A29),
        ("hci1", DONGLE_B, ZUMBI),
    ]


@pytest.mark.usefixtures("_sem_hcitool")
def test_o_sco_nao_e_controle() -> None:
    _kernel, leitor = _mesa_a29()

    achados, _ = cz.links_de_pe({"hci0": DONGLE_A}, leitor=leitor)

    assert FONE_A29 not in {link.controle for link in achados}


@pytest.mark.usefixtures("_sem_hcitool")
def test_o_kernel_que_nao_responde_e_impedimento_e_nao_lista_vazia() -> None:
    kernel, leitor = _mesa_a29()
    kernel.falhar.add(ar.HCIGETCONNLIST)

    achados, impedimentos = cz.links_de_pe({"hci0": DONGLE_A, "hci1": DONGLE_B}, leitor=leitor)

    assert achados == []
    assert impedimentos == [
        "o kernel não listou as conexões de rádio de hci0",
        "o kernel não listou as conexões de rádio de hci1",
    ]

    vazio = KernelDeMentira()
    vazio.por(0, DONGLE_A)
    assert cz.links_de_pe({"hci0": DONGLE_A}, leitor=ar.LeitorDoKernel(ioctl=vazio.ioctl)) == (
        [],
        [],
    )


@pytest.mark.usefixtures("_sem_hcitool")
def test_os_adaptadores_descem_para_o_kernel_quando_o_sysfs_cala(tmp_path: Path) -> None:
    kernel, leitor = _mesa_a29()
    kernel.por(2, "aa:bb:cc:00:00:77", ligado=False)

    assert cz.adaptadores_na_mesa(_mudo(tmp_path), leitor=leitor) == {
        "hci0": DONGLE_A,
        "hci1": DONGLE_B,
    }


@pytest.mark.usefixtures("_sem_hcitool")
def test_o_sysfs_que_responde_nao_pergunta_ao_kernel(tmp_path: Path) -> None:
    kernel, leitor = _mesa_a29()
    raiz = tmp_path / "bluetooth"
    (raiz / "hci0").mkdir(parents=True)
    (raiz / "hci0" / "address").write_text(DONGLE_A.upper() + "\n", encoding="utf-8")

    assert cz.adaptadores_na_mesa(raiz, leitor=leitor) == {"hci0": DONGLE_A}
    assert kernel.pedidos == []


@pytest.mark.usefixtures("_sem_hcitool")
def test_a_mesa_inteira_acha_o_zumbi_sem_o_hcitool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _kernel, leitor = _mesa_a29()
    monkeypatch.setattr(
        cz,
        "enderecos_que_o_bluez_conhece",
        lambda **_k: {("hci0", SAO), ("hci0", OUTRO_A29)},
    )

    links, com_hid, conhecidos, impedimentos = cz.olhar_a_mesa(
        raiz_adaptadores=_mudo(tmp_path),
        raiz_hidraw=tmp_path / "hidraw-vazio",
        leitor=leitor,
    )

    assert impedimentos == []
    assert cz.zumbis(links, com_hid, conhecidos) == [
        cz.LinkDeRadio(hci="hci1", adaptador=DONGLE_B, controle=ZUMBI)
    ]


VIGIA_A30 = RAIZ / "scripts" / "storm_watch.sh"


PONTE_A30 = RAIZ / "scripts" / "bt_ponte_privilegiada.sh"


FORMA_DO_TIMEOUT = "command( 0x[0-9a-f]+)? tx timeout"


LINHAS_REAIS: dict[str, tuple[str, str]] = {
    "1": (
        "2026-09-21T16:26:28-03:00 maquina kernel: usb 3-4.3: "
        "device not accepting address 9, error -71",
        "[USB-71]",
    ),
    "2A": (
        "2026-09-22T14:58:40-03:00 maquina bluetoothd[910954]: "
        "profiles/input/device.c:hidp_send_message() BT socket write error: "
        "Resource temporarily unavailable (11)",
        "[BT-SOCKET]",
    ),
    "2B": (
        "2026-09-22T16:46:32-03:00 maquina kernel: playstation "
        "0005:054C:0CE6.000C: Output queue is full",
        "[FILA-CHEIA]",
    ),
    "2-link": (
        "2026-08-15T22:20:42-03:00 maquina kernel: Bluetooth: hci0: link tx timeout",
        "[ENLACE-PARADO]",
    ),
    "2-kill": (
        "2026-08-15T22:20:42-03:00 maquina kernel: Bluetooth: hci0: "
        "killing stalled connection aa:bb:cc:00:00:01",
        "[ENLACE-PARADO]",
    ),
    "3": (
        "2026-09-13T01:13:45-03:00 maquina kernel: Bluetooth: hci0: "
        "command 0xfc61 tx timeout",
        "[BT-TRAVADO]",
    ),
    "3-sem-codigo": (
        "2026-09-13T01:13:45-03:00 maquina kernel: Bluetooth: hci0: command tx timeout",
        "[BT-TRAVADO]",
    ),
    "3-reg16": (
        "2026-09-13T01:13:45-03:00 maquina kernel: Bluetooth: hci0: RTL: RTL: "
        "Read reg16 failed (-110)",
        "[BT-TRAVADO]",
    ),
    "3-devcoredump": (
        "2026-09-13T01:13:45-03:00 maquina kernel: Bluetooth: hci0: RTL: "
        "Failed to generate devcoredump",
        "[BT-TRAVADO]",
    ),
    "4": (
        "2026-09-22T14:07:19-03:00 maquina kernel: playstation "
        "0005:054C:0CE6.0006: DualSense input CRC's check failed",
        "[CRC]",
    ),
}


def _classificar(texto: str, **env_extra: str) -> str:
    env = {**os.environ, **env_extra}
    resultado = subprocess.run(
        ["bash", str(VIGIA_A30), "--classify"],
        input=texto,
        capture_output=True,
        text=True,
        check=False,
        env=env,
        timeout=30,
    )
    assert resultado.returncode == 0, resultado.stderr
    return resultado.stdout


@pytest.mark.parametrize("familia", sorted(LINHAS_REAIS))
def test_a_linha_real_recebe_a_tag_da_familia(familia: str) -> None:
    linha, tag = LINHAS_REAIS[familia]
    saida = _classificar(linha + "\n")
    assert saida.split()[1] == tag, f"família {familia}: {saida!r}"


def _rajada(segundos: int, por_segundo: int, dispositivo: str = "0005:054C:0CE6.000C") -> str:
    linhas = []
    for s in range(segundos):
        minuto, segundo = divmod(32 + s, 60)
        ts = f"2026-09-22T16:{46 + minuto:02d}:{segundo:02d}-03:00"
        linhas.extend(
            f"{ts} maquina kernel: playstation {dispositivo}: Output queue is full"
            for _ in range(por_segundo)
        )
    return "\n".join(linhas) + "\n"


def _somar(saida: str) -> int:
    total = 0
    for linha in saida.splitlines():
        casou = re.search(r" (?:repetiu|segue) \+(\d+) ", linha)
        total += int(casou.group(1)) if casou else 1
    return total


def test_o_2b_de_22_09_vira_uma_borda_e_resumos(tmp_path: Path) -> None:
    saida = _classificar(_rajada(81, 100))
    linhas = saida.splitlines()
    assert len(linhas) <= 4, f"{len(linhas)} linhas para uma rajada só"
    assert linhas[0] == (
        "2026-09-22T16:46:32-03:00 [FILA-CHEIA] playstation 0005:054C:0CE6.000C: "
        "Output queue is full"
    )
    assert any(" segue +" in linha for linha in linhas)
    assert " repetiu +" in linhas[-1]
    assert _somar(saida) == 8100


def test_dois_controles_sao_duas_bordas() -> None:
    texto = _rajada(3, 10) + _rajada(3, 10, "0005:054C:0CE6.000D")
    saida = _classificar(texto)
    bordas = [
        linha for linha in saida.splitlines()
        if " repetiu " not in linha and " segue " not in linha
    ]
    assert len(bordas) == 2, saida


def test_a_rajada_acaba_quando_o_kernel_para_de_repetir() -> None:
    texto = (
        _rajada(2, 5)
        + "2026-09-22T16:50:00-03:00 maquina kernel: playstation "
        "0005:054C:0CE6.000C: Output queue is full\n"
    )
    saida = _classificar(texto).splitlines()
    assert saida[1].startswith("2026-09-22T16:46:33-03:00 [FILA-CHEIA] repetiu +9 ")
    assert saida[2].startswith("2026-09-22T16:50:00-03:00 [FILA-CHEIA] playstation")


def test_o_minus_71_continua_linha_a_linha() -> None:
    linha = LINHAS_REAIS["1"][0]
    saida = _classificar(f"{linha}\n{linha}\n")
    assert saida.count("[USB-71] usb 3-4.3") == 2


def test_a_primeira_volta_do_boot_rele_o_arranque(tmp_path: Path) -> None:
    marca = tmp_path / "kernel-watch.boot"

    def desde(boot: str) -> list[str]:
        resultado = subprocess.run(
            ["bash", str(VIGIA_A30), "--test-desde", str(marca), boot],
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        )
        return resultado.stdout.split()

    assert desde("boot-a") == ["-b", "--lines=all"]
    assert desde("boot-a") == ["-n0"], "a unit re-tentou no mesmo boot: não relê"
    assert desde("boot-b") == ["-b", "--lines=all"], "boot novo relê de novo"


def _kernel_log_de_mentira() -> str:
    entrada = "".join(linha + "\n" for linha, _tag in LINHAS_REAIS.values())
    entrada += _rajada(81, 100)
    return _classificar(entrada)


def test_o_storm_doctor_separa_as_quatro_familias() -> None:
    historico = storm_doctor.classificar_o_historico(_kernel_log_de_mentira().splitlines())
    assert set(historico) == {"1", "2", "2A", "2B", "3", "4"}
    assert historico["2B"].ocorrencias == 8101
    assert historico["2B"].rajadas == 1
    assert historico["3"].rajadas == 1
    assert historico["3"].ocorrencias == 4
    assert historico["2A"].nome == "rádio afogado"
    assert historico["1"].primeira.startswith("2026-09-21")


def test_cada_queda_acha_as_pontes_de_pe_no_diario(tmp_path: Path) -> None:
    eventos = storm_doctor.ler_eventos_do_radio(_kernel_log_de_mentira().splitlines())
    [queda] = storm_doctor.quedas(eventos)
    alvo = tmp_path / "radio-diario.jsonl"
    for n in range(1, 5):
        diario_a30.registrar(
            "governador", diario_a30.PONTE_SUBIU, "alguém tocou som",
            caminho=alvo, agora=queda.carimbo - 30 + n,
            controle=f"aa:bb:cc:00:00:0{n}", adaptador="AA:BB:CC:00:00:CE", tipo="som",
        )
    entradas = diario_a30.ler(caminhos=[alvo])
    assert diario_a30.pontes_de_pe(entradas, queda.carimbo) == {
        "AA:BB:CC:00:00:CE": {(f"aa:bb:cc:00:00:0{n}", "som") for n in range(1, 5)}
    }
    assert diario_a30.pontes_de_pe([], queda.carimbo) == {}


BANNER_DE_20_07 = (
    "# 2026-07-20 14:03:11 kernel-watch iniciado (padrões: USB-71 JOYCON BT-HCI "
    "XHCI + contadores hci; preventivos ficam silenciosos até a 1ª ocorrência)"
)


BANNER_DAS_FAMILIAS = (
    "# 2026-09-23 03:00:00 kernel-watch iniciado (padrões: USB-71 JOYCON JOYCON-PROBE "
    "FILA-CHEIA BT-SOCKET ENLACE-PARADO BT-TRAVADO CRC BT-HCI XHCI + contadores hci; "
    "preventivos ficam silenciosos até a 1ª ocorrência; rajada vira borda + resumo)"
)


def test_nao_olhei_nao_e_zero() -> None:
    laco = "2026-09-13T01:14:00-03:00 [BT-HCI] Bluetooth: hci0: command 0xfc61 tx timeout"
    antes = storm_doctor.classificar_o_historico([BANNER_DE_20_07, laco])
    assert set(antes) == {"1", "2", "3"}, "a fila cheia, o EAGAIN e o CRC não eram medidos"
    assert antes["3"].medida_desde == "2026-07-20T14:03:11"
    assert (antes["1"].rajadas, antes["1"].medida_desde) == (0, "2026-07-20T14:03:11")

    depois = storm_doctor.classificar_o_historico([BANNER_DE_20_07, laco, BANNER_DAS_FAMILIAS])
    assert set(depois) == {"1", "2", "2A", "2B", "3", "4"}
    assert (depois["2B"].rajadas, depois["2B"].medida_desde) == (0, "2026-09-23T03:00:00")
    assert depois["3"].rajadas == 1


def test_a_queda_e_a_borda_e_nao_o_resumo() -> None:
    linha = LINHAS_REAIS["2A"][0]
    seguinte = linha.replace("14:58:40", "14:58:41")
    eventos = storm_doctor.ler_eventos_do_radio(
        _classificar(f"{linha}\n{linha}\n{seguinte}\n").splitlines()
    )
    assert [e.borda for e in eventos] == [True, False], eventos
    assert sum(e.ocorrencias for e in eventos) == 3
    assert len(storm_doctor.quedas(eventos)) == 1


def test_o_log_de_antes_das_familias_tambem_conta(tmp_path: Path) -> None:
    velho = []
    for s in range(0, 30, 3):
        ts = f"2026-09-13T01:14:{s:02d}-03:00"
        velho += [
            f"{ts} [BT-HCI] Bluetooth: hci0: command 0xfc61 tx timeout",
            f"{ts} [BT-HCI] Bluetooth: hci0: RTL: RTL: Read reg16 failed (-110)",
            f"{ts} [BT-HCI] Bluetooth: hci0: RTL: Failed to generate devcoredump",
        ]
    velho += [
        "2026-09-13T18:29:13-03:00 [BT-HCI] Bluetooth: hci0: command 0xfc61 tx timeout",
        "2026-08-15T22:20:42-03:00 [BT-HCI] Bluetooth: hci0: link tx timeout",
        "2026-08-01T10:00:00-03:00 [BT-HCI] Bluetooth: hci0: Opcode 0x080f failed: -22",
        "2026-12-15T11:23:40-03:00 [BT-HCI] Bluetooth: hci0: command tx timeout",
    ]
    historico = storm_doctor.classificar_o_historico(velho)
    assert historico["3"].ocorrencias == 32
    assert historico["3"].rajadas == 3
    assert historico["2"].rajadas == 1
    assert set(historico) == {"2", "3"}, "o Opcode failed não é de família nenhuma"


def test_nenhum_leitor_do_timeout_exige_o_codigo_e_todos_usam_a_mesma_forma() -> None:
    fora: list[str] = []
    for arquivo in [*sorted((RAIZ / "scripts").rglob("*")), *sorted((RAIZ / "src").rglob("*.py"))]:
        if not arquivo.is_file():
            continue
        try:
            texto = arquivo.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for numero, linha in enumerate(texto.splitlines(), 1):
            resto = linha.replace(FORMA_DO_TIMEOUT, "").replace("«command tx timeout»", "")
            resto = resto.replace('command( (" opcodes "))? tx timeout', "")
            if re.search(r"command\S*\s*\S*\s*tx timeout", resto):
                fora.append(f"{arquivo.relative_to(RAIZ)}:{numero}")
    assert fora == []


@pytest.mark.parametrize("linha", ["command 0x2041 tx timeout", "command tx timeout"],
                         ids=["com-codigo", "sem-codigo"])
def test_a_ponte_conta_o_timeout_do_laco_com_e_sem_codigo(linha: str, tmp_path: Path) -> None:
    hci = tmp_path / "sys" / "bus" / "usb" / "devices" / "3-4" / "3-4:1.0" / "bluetooth" / "hci0"
    hci.mkdir(parents=True)
    (tmp_path / "sys" / "class" / "bluetooth").mkdir(parents=True)
    (tmp_path / "sys" / "class" / "bluetooth" / "hci0").symlink_to(hci)
    agora = int(time.time())
    diario_do_kernel = tmp_path / "kernel.log"
    diario_do_kernel.write_text("".join(
        f"{agora - 5 + n}.000000 maquina kernel: Bluetooth: hci0: {linha}\n" for n in range(5)
    ) + f"{agora}.000000 maquina kernel: Bluetooth: hci1: command tx timeout\n", encoding="utf-8")
    ambiente = {k: v for k, v in os.environ.items() if k not in {"SUDO_UID", "SUDO_USER"}}
    ambiente.update(HEFESTO_SYSFS_RAIZ=str(tmp_path / "sys"), HEFESTO_BT_JOURNAL=str(diario_do_kernel),
                    HEFESTO_PONTE_STAMPS=str(tmp_path / "estampas"), HEFESTO_BT_LIB=str(tmp_path / "lib"),
                    HEFESTO_RADIO_DIARIO_ROOT=str(tmp_path / "radio.jsonl"))
    feito = subprocess.run(["bash", str(PONTE_A30), "--dry-run", "reiniciar-travado"], capture_output=True,
                           text=True, env=ambiente, timeout=30, check=False)
    assert feito.returncode == 0, feito.stderr
    assert feito.stdout.strip() == "[dry-run] reiniciaria a porta 3-4 (hci0, 5 timeouts): authorized 0 -> 1"


_NO_ANTES = Path("/dev/input/event25")


_NO_DEPOIS = Path("/dev/input/event26")


class _DeviceFalso:
    def __init__(self, caminho: str) -> None:
        self.path = caminho
        self.name = "DualSense Wireless Controller"
        self.fd = 0
        self.fechado = False

    def read(self) -> Any:
        return iter([])

    def close(self) -> None:
        self.fechado = True

    def grab(self) -> None: ...

    def ungrab(self) -> None: ...

    def capabilities(self, *_a: object, **_k: object) -> dict[int, object]:
        return {}


@pytest.fixture()
def ensaio(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    estado: dict[str, Any] = {
        "no_atual": str(_NO_ANTES),
        "abertos": [],
        "morrer": threading.Event(),
    }

    def _abrir(caminho: str, *_a: object, **_k: object) -> _DeviceFalso:
        estado["abertos"].append(caminho)
        return _DeviceFalso(caminho)

    fake = MagicMock()
    fake.InputDevice = _abrir
    fake.ecodes = MagicMock()
    monkeypatch.setitem(sys.modules, "evdev", fake)

    monkeypatch.setattr(
        er_mod, "find_dualsense_evdev",
        lambda: Path(estado["no_atual"]) if estado["no_atual"] else None,
    )
    monkeypatch.setattr(er_mod, "discover_dualsense_evdevs", lambda: {})

    class _AvisoDoEnsaio:
        def __init__(self) -> None:
            self.visto = estado["no_atual"]
            self.nasceu = False

        def poll(self) -> bool:
            mudou = estado["no_atual"] != self.visto
            self.visto = estado["no_atual"]
            self.nasceu = bool(mudou and estado["no_atual"])
            return bool(mudou)

    monkeypatch.setattr(er_mod, "_novo_aviso_de_entrada", _AvisoDoEnsaio)
    return estado


def _reader_com_morte(
    ensaio: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> EvdevReader:
    reader = EvdevReader(device_path=None)

    def _select(_dev: object) -> list[object]:
        if ensaio["morrer"].is_set():
            ensaio["morrer"].clear()
            raise OSError(19, "No such device")
        time.sleep(0.01)
        return []

    monkeypatch.setattr(reader, "_wait_ready", _select)
    return reader


class TestOCicloCompleto:
    def test_o_leitor_reabre_no_no_novo_depois_da_reconexao(
        self, ensaio: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        reader = _reader_com_morte(ensaio, monkeypatch)
        assert reader.start() is True
        try:
            _esperar_a31(lambda: str(_NO_ANTES) in ensaio["abertos"], 2.0)

            ensaio["no_atual"] = ""
            ensaio["morrer"].set()
            time.sleep(0.3)

            ensaio["no_atual"] = str(_NO_DEPOIS)

            reabriu = _esperar_a31(
                lambda: str(_NO_DEPOIS) in ensaio["abertos"], 4.0
            )
        finally:
            reader.stop()

        assert reabriu, (
            "o leitor NÃO reabriu no nó novo — é o defeito de 16/08: o daemon "
            f"segue dizendo connected=True com os eixos congelados. "
            f"nós abertos: {ensaio['abertos']}"
        )

    def test_o_no_velho_nao_e_reaberto_as_cegas(
        self, ensaio: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        reader = _reader_com_morte(ensaio, monkeypatch)
        assert reader.start() is True
        try:
            _esperar_a31(lambda: str(_NO_ANTES) in ensaio["abertos"], 2.0)
            quantos_antes = ensaio["abertos"].count(str(_NO_ANTES))

            ensaio["no_atual"] = ""
            ensaio["morrer"].set()
            time.sleep(0.6)
        finally:
            reader.stop()

        assert ensaio["abertos"].count(str(_NO_ANTES)) == quantos_antes

    def test_sumico_prolongado_nao_derruba_a_thread(
        self, ensaio: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        reader = _reader_com_morte(ensaio, monkeypatch)
        assert reader.start() is True
        try:
            _esperar_a31(lambda: str(_NO_ANTES) in ensaio["abertos"], 2.0)
            ensaio["no_atual"] = ""
            ensaio["morrer"].set()
            time.sleep(1.0)

            ensaio["no_atual"] = str(_NO_DEPOIS)
            voltou = _esperar_a31(
                lambda: str(_NO_DEPOIS) in ensaio["abertos"], 4.0
            )
        finally:
            reader.stop()
        assert voltou


def _esperar_a31(condicao: Any, limite_s: float) -> bool:
    fim = time.time() + limite_s
    while time.time() < fim:
        if condicao():
            return True
        time.sleep(0.02)
    return False
