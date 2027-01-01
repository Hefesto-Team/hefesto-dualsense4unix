from __future__ import annotations

import errno
import fnmatch
import hashlib
import pytest
import fcntl
import itertools
import math
import os
import struct
import threading
import time
import asyncio
from structlog.testing import capture_logs
import json
import signal
import subprocess
import types
import sys
import ast
import contextlib
import contextvars
import inspect
import re
import uuid
import random
import typer
from typing import Any, cast
from hefesto_dualsense4unix.integrations import (alto_falante_bt as af, laco_de_audio,
    ambiente_do_jogo, vestido_de_dualsense,
    audio_control as ac, filho_de_som, endpoint_de_haptica as eh, audio_ks_dualsense as ks,
    haptica_do_cabo as hc, porta_do_som as ps, quem_ouve_o_microfone as qom,
    transiente_do_jogo as tj, canal_do_microfone as canal, retrato_do_som as rs,
    eleicao_de_microfone, teste_do_microfone, dualsense_bt_audio as bt, fontes_de_captura,
    energia_do_som, microfone_filtrado, monitor_do_microfone, som_do_controle_na_tv, usb_pai)
from hefesto_dualsense4unix.integrations.dualsense_bt_audio import marca_do_aparelho
from types import MappingProxyType, SimpleNamespace
from array import array
from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
from hefesto_dualsense4unix.daemon.subsystems.governador_do_radio import Vaga
from hefesto_dualsense4unix.daemon.subsystems.alto_falante import (AltoFalanteSubsystem,
    ControleNaLista, GerenciadorDeNosDeSom)
from hefesto_dualsense4unix.integrations.alto_falante_bt import (FONTE_MIX, FONTE_PADRAO, FONTE_SFX,
    nome_do_sink)
from hefesto_dualsense4unix.app import audio_saida, ipc_bridge
from hefesto_dualsense4unix.app.audio_saida import (BYTE_SONS_DO_JOGO, BYTE_TODO_O_SOM_DO_PC,
    MOTIVO_ROTA_SO_NO_BYTE, RotaDasDuasCamadas, botao_da_rota_aceso, recado_da_rota, RotaDeSaida,
    saidas_de_volta, MOTIVO_DESLIGADO, MOTIVO_FALHOU, MOTIVO_OCUPADO, MOTIVO_SAIDA_MUDA,
    MOTIVO_SEM_ARQUIVO, MOTIVO_SEM_SINK, MOTIVO_SEM_TOCADOR, MOTIVO_TOCOU, RECADOS, argv_do_tocador,
    arquivo_de_confirmacao, som_ligado, tocar_confirmacao)
from hefesto_dualsense4unix.daemon.subsystems import (alto_falante as mod, SUBSYSTEM_REGISTRY,
    som_do_sistema as mod_s10, ouvinte_do_som as mod_ouvinte, bt_mic, hotkey, tato_vivo as tv)
from tests.unit import (apoio_a_haptica_chega_a_quem_entra_depois as h, porta_de_mentira as porta,
    pactl_json_de_mentira as pj)
from tests.unit.apoio_a_haptica_chega_a_quem_entra_depois import mesa  # noqa: F401
from tests.unit.apoio_o_ganho_da_haptica_tem_dono import BRANCO, PRETO, _CaboDeMentira, _dono
from tests.unit.apoio_o_mudo_do_microfone_sobrevive_a_reconexao import (KEY_1, KEY_2, _ctl_com,
    _handle_recem_nascido)
from pathlib import Path
from hefesto_dualsense4unix.integrations.laco_de_audio import Lacos
from hefesto_dualsense4unix.integrations.separador_do_som import SeparadorDoSom
from hefesto_dualsense4unix.profiles.schema import ProfileMicConfig, MatchAny, Profile
from hefesto_dualsense4unix.core.ds_output_report import (BT_CRC_SEED, BT_TAG, COMMON_LEN, bt_crc32,
    build_bt_report)
from hefesto_dualsense4unix.integrations.filho_de_som import lancar_filho
from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.integrations.nivel_do_microfone import NivelDoMicrofone, argv_do_medidor
from hefesto_dualsense4unix.core import escritor_cru as ec, ds_output_report as rep
from hefesto_dualsense4unix.daemon import connection as conn
from tests.unit.apoio_a_haptica_por_audio_e_o_alto_falante_chegam_ao_radio import (FORJA, MESA,
    MOTOR, VOZ, Mesa, no_do)
from tests.unit.apoio_steam_no_fisico_01_o_sequestro_se_corrige_em_um_segundo import (JOGO,
    _Controle, _daemon, _Mesa)
from tests.unit.apoio_o_alto_falante_virtual_esconde_o_transporte import (_HDMI, _SINK_P1, _SINK_P2,
    _UNIQ_NUNCA_VISTO, _UNIQ_P1, _UNIQ_P2, _UNIQ_P3, _UNIQ_P4, _USB_P1, _USB_P2,
    ServidorDeSomDeMentira)
from collections.abc import Callable, Sequence
from hefesto_dualsense4unix.cli import cmd_doctor, cmd_speaker, ipc_client
from unittest.mock import MagicMock, patch
from hefesto_dualsense4unix.cli.ipc_client import IpcClient
from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.profiles import loader as loader_module
from hefesto_dualsense4unix.profiles.loader import save_profile
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.testing import FakeController
from hefesto_dualsense4unix.utils import logging_config
from tests.unit.ensaio_do_som_junto import (HDMI, P1, SINK_P1, Pactl, Store, cabo,
    o_usuario_clica, escrever_perfil)
import zlib


P1_S3, P2_S3 = "aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02"
_SEM_FAMILIA = pytest.mark.usefixtures("_sem_familia_de_teste")
_CAIXA_PARADA = pytest.mark.usefixtures("a_caixa_nao_sobe")
_MESA_S13 = pytest.mark.usefixtures("a_caixa_nao_sobe_s13", "usb_do_ensaio")
_SEM_PACTL = pytest.mark.usefixtures("sem_pactl")
_CANAL_LIMPO = pytest.mark.usefixtures("sem_pactl", "canal_limpo", "numerador")
_S15 = pytest.mark.usefixtures("sem_pactl", "numerador")
_SEM_LEMBRANCA = pytest.mark.usefixtures("_sem_lembranca")


def _bomba(escritor: Any, **como: Any) -> Any:
    return af.BombaDeSomPeloRadio(fonte=lambda n: b"\x00" * n, escritor=escritor, seco=False,
        common=af.common_de_audio(), **como)


_QUADRO = b"\x35" + b"\x00" * 333


class _EscritorQueEnche:
    def __init__(self, folga: int = 0, *, erro: int = errno.EAGAIN, cheia: Any = None) -> None:
        self.cheia = cheia or (lambda n: n > folga)
        self.erro = erro
        self.n = 0

    def __call__(self, report: bytes) -> int:
        self.n += 1
        if self.cheia(self.n):
            raise OSError(self.erro, "cheia")
        return len(report)


def test_a_fila_cheia_cede_o_quadro_e_a_ponte_segue() -> None:
    kernel = _EscritorQueEnche(folga=2)
    bomba = _bomba(kernel)

    assert bomba.escrever(_QUADRO) is True
    assert bomba.escrever(_QUADRO) is True
    assert bomba.escrever(_QUADRO) is True
    assert bomba.contagem.quadros_cedidos_por_fila_cheia == 1
    assert bomba.contagem.escritas_recusadas == 0
    assert bomba.contagem.escritas_aceitas_pelo_kernel == 2


@pytest.mark.parametrize("errno_do_kernel", [errno.EAGAIN, errno.EWOULDBLOCK, errno.ENOBUFS])
def test_os_tres_errnos_da_fila_cheia_cedem(errno_do_kernel: int) -> None:
    bomba = _bomba(_EscritorQueEnche(erro=errno_do_kernel))
    assert bomba.escrever(_QUADRO) is True
    assert bomba.contagem.quadros_cedidos_por_fila_cheia == 1


@pytest.mark.parametrize("errno_do_kernel", [errno.ENODEV, errno.EIO, errno.ENXIO])
def test_o_aparelho_que_sumiu_derruba_a_ponte(errno_do_kernel: int) -> None:
    bomba = _bomba(_EscritorQueEnche(erro=errno_do_kernel))
    assert bomba.escrever(_QUADRO) is False
    assert bomba.contagem.escritas_recusadas == 1
    assert bomba.contagem.quadros_cedidos_por_fila_cheia == 0


def test_o_aviso_sai_na_borda_e_nao_por_quadro(monkeypatch: pytest.MonkeyPatch) -> None:
    ditos: list[str] = []
    monkeypatch.setattr(af.logger, "info", lambda evento, **_k: ditos.append(str(evento)))
    bomba = _bomba(_EscritorQueEnche(cheia=lambda n: 3 <= n <= 42))
    for _ in range(50):
        assert bomba.escrever(_QUADRO) is True

    assert ditos.count("som_radio_cedendo_a_fila_cheia") == 1
    assert ditos.count("som_radio_voltou_a_caber") == 1
    assert bomba.contagem.quadros_cedidos_por_fila_cheia == 40


def test_a_fila_que_enche_de_novo_avisa_de_novo() -> None:
    bomba = _bomba(_EscritorQueEnche(cheia=lambda n: n in (2, 6)))
    for _ in range(8):
        bomba.escrever(_QUADRO)
    assert bomba.contagem.quadros_cedidos_por_fila_cheia == 2
    assert bomba._cedendo is False


def test_o_laco_da_bomba_atravessa_o_afogamento() -> None:
    kernel = _EscritorQueEnche(folga=5)
    bomba = _bomba(kernel)
    tiques = [0.0]

    def _relogio() -> float:
        return tiques[0]

    def _dormir(_s: float) -> None:
        tiques[0] += 0.01

    contagem = bomba.rodar(segundos=0.2, agora=_relogio, dormir=_dormir)
    assert contagem.reports_montados >= 15
    assert contagem.quadros_cedidos_por_fila_cheia >= 10
    assert contagem.escritas_recusadas == 0


class _Relogio:
    def __init__(self) -> None:
        self.agora = 50.0

    def __call__(self) -> float:
        return self.agora


def test_o_escritor_que_so_devolve_eagain_derruba_a_ponte_em_dois_segundos() -> None:
    relogio = _Relogio()
    bomba = _bomba(_EscritorQueEnche(), relogio=relogio)
    inicio = relogio.agora
    caiu_em: float | None = None
    for _ in range(1000):
        if not bomba.escrever(_QUADRO):
            caiu_em = relogio.agora - inicio
            break
        relogio.agora += 512 / 48000
    assert caiu_em is not None
    assert af.TETO_DE_CEDER_S < caiu_em <= af.TETO_DE_CEDER_S + 0.02
    assert bomba.fila_parada is True
    assert bomba.contagem.escritas_recusadas == 0


def test_uma_escrita_aceita_no_meio_zera_o_relogio_do_teto() -> None:
    relogio = _Relogio()
    bomba = _bomba(_EscritorQueEnche(cheia=lambda n: n % 142 != 0), relogio=relogio)
    for _ in range(600):
        assert bomba.escrever(_QUADRO) is True
        relogio.agora += 512 / 48000
    assert bomba.fila_parada is False
    assert bomba.contagem.escritas_aceitas_pelo_kernel == 4


def _pcm(quantos: int) -> bytes:
    amostras: list[int] = []
    for i in range(quantos // 4):
        valor = int(12000 * math.sin(2 * math.pi * 440 * i / af.TAXA_DO_ENCODER))
        amostras.extend((valor, valor))
    return struct.pack(f"<{len(amostras)}h", *amostras)


def _relogio(passo: float = 0.01) -> Any:
    estado = {"t": 0.0}

    def _agora() -> float:
        estado["t"] += passo
        return estado["t"]

    return _agora


_TAMANHO_DO_SOM = af.TAMANHO_DO_DEGRAU[0x35]


class TestOContadorDaVoltaEhOQueOFirmwareExige:
    def test_o_nibble_gira_e_da_a_volta(self) -> None:
        bomba = af.BombaDeSomPeloRadio(fonte=_pcm)
        vistos = [(bomba.um_report() or b"\x00\x00")[1] >> 4 for _ in range(20)]
        assert vistos[: af.VOLTA_DA_SEQUENCIA] == list(range(af.VOLTA_DA_SEQUENCIA))
        assert vistos[af.VOLTA_DA_SEQUENCIA :] == [0, 1, 2, 3]

    def test_o_crc_acompanha_a_sequencia(self) -> None:
        bomba = af.BombaDeSomPeloRadio(fonte=_pcm)
        primeiro = bomba.um_report() or b""
        segundo = bomba.um_report() or b""
        assert primeiro[-4:] != segundo[-4:]


class TestALeituraCurtaEhContadaNuncaEngolida:
    def test_completa_com_silencio_e_conta(self) -> None:
        pedacos = [_pcm(1000), b""]

        def _fonte(_quantos: int) -> bytes:
            return pedacos.pop(0) if pedacos else b""

        bomba = af.BombaDeSomPeloRadio(fonte=_fonte)
        report = bomba.um_report()
        assert report is not None and len(report) == _TAMANHO_DO_SOM
        assert bomba.contagem.pcm_curto == 1
        assert bomba.contagem.pcm_lido == 1000
        assert bomba.um_report() is None


class TestSecoNaoEscreveUmByte:
    def test_seco_ignora_o_escritor(self) -> None:
        def _bomba_atomica(_dados: bytes) -> int:
            raise AssertionError("o modo seco escreveu no aparelho")

        bomba = af.BombaDeSomPeloRadio(fonte=_pcm, escritor=_bomba_atomica, seco=True)
        bomba.rodar(segundos=0.05, agora=_relogio())
        assert bomba.contagem.escritas_aceitas_pelo_kernel == 0
        assert bomba.contagem.reports_montados > 0

    def test_molhado_sem_escritor_continua_seco(self) -> None:
        bomba = af.BombaDeSomPeloRadio(fonte=_pcm, escritor=None, seco=False)
        assert bomba.seco is True
        bomba.rodar(segundos=0.05, agora=_relogio())
        assert bomba.contagem.escritas_aceitas_pelo_kernel == 0


class TestAEscritaRecusadaEhContadaNaoEhCrash:
    def test_conta_aceitas_e_recusadas(self) -> None:
        chamadas = {"n": 0}

        def _escritor(dados: bytes) -> int:
            chamadas["n"] += 1
            if chamadas["n"] > 2:
                raise OSError(22, "Invalid argument")
            return len(dados)

        bomba = af.BombaDeSomPeloRadio(fonte=_pcm, escritor=_escritor, seco=False)
        contagem = bomba.rodar(segundos=1.0, agora=_relogio())
        assert contagem.escritas_aceitas_pelo_kernel == 2
        assert contagem.escritas_recusadas == 1
        assert contagem.bytes_escritos == 2 * _TAMANHO_DO_SOM


class TestONomeDoNumeroEhARessalva:
    def test_o_relatorio_diz_que_o_kernel_nao_e_o_firmware(self) -> None:
        linhas = "\n".join(af.ContagemDaBomba().linhas())
        assert "ACEITAS PELO KERNEL" in linhas
        assert "NÃO é 'o firmware obedeceu'" in linhas
        assert "Quem mede som é a orelha" in linhas

    def test_o_campo_se_chama_pelo_que_ele_mede(self) -> None:
        assert hasattr(af.ContagemDaBomba(), "escritas_aceitas_pelo_kernel")
        assert not hasattr(af.ContagemDaBomba(), "reports_entregues")


class TestAFonteLeAteCompletar:
    def test_junta_os_pedacos(self) -> None:
        leitura, escrita = os.pipe()
        dados = _pcm(af.BYTES_DE_PCM_POR_QUADRO)
        metade = len(dados) // 2
        pronto = threading.Event()

        def _gotejar() -> None:
            os.write(escrita, dados[:metade])
            pronto.set()
            time.sleep(0.05)
            os.write(escrita, dados[metade:])
            os.close(escrita)

        goteira = threading.Thread(target=_gotejar, daemon=True)
        goteira.start()
        try:
            pronto.wait(timeout=2.0)
            assert len(af.fonte_de_arquivo(leitura)(len(dados))) == len(dados)
        finally:
            goteira.join(timeout=2.0)
            os.close(leitura)

    def test_fonte_seca_devolve_vazio(self) -> None:
        leitura, escrita = os.pipe()
        os.close(escrita)
        try:
            assert af.fonte_de_arquivo(leitura)(1920) == b""
        finally:
            os.close(leitura)

    def test_o_gravador_nunca_fica_represado_e_o_atraso_tem_teto(self) -> None:
        leitura, escrita = os.pipe()
        quadros = 60000
        dados = b"".join(struct.pack("<II", n, n) for n in range(quadros))
        fonte = af.fonte_sem_represa(leitura, teto=8000, alinhamento=8)
        escritor = threading.Thread(
            target=lambda: (os.write(escrita, dados), os.close(escrita)), daemon=True)
        escritor.start()
        escritor.join(timeout=5.0)
        try:
            assert not escritor.is_alive()
            lido = fonte(800)
            primeiro, par = struct.unpack("<II", lido[:8])
            assert len(lido) == 800 and primeiro == par and primeiro >= quadros - 17384
            while pedaco := fonte(800):
                lido = pedaco
            assert struct.unpack("<II", lido[-8:]) == (quadros - 1, quadros - 1)
        finally:
            os.close(leitura)


class _GravadorDeMentira:
    def __init__(self, canais: int) -> None:
        self.leitura, self._escrita = os.pipe()
        self.quadro = 4 * canais
        self.a_tocar = b""
        self._pare = threading.Event()
        self.lido = bytearray()
        crua = af.fonte_limitada(
            af.fonte_sem_represa(self.leitura, teto=4800 * self.quadro, alinhamento=self.quadro),
            taxa=48000, canais=canais)
        self.leituras = 0

        def ler(quantos: int) -> bytes:
            pcm = crua(quantos)
            self.leituras += 1
            self.lido += pcm
            return pcm

        self.fonte = ler
        self._fio = threading.Thread(target=self._escrever, daemon=True)
        self._fio.start()

    def _escrever(self) -> None:
        proximo = time.monotonic()
        with contextlib.suppress(OSError):
            while not self._pare.wait(max(0.0, proximo - time.monotonic())):
                proximo += 0.01
                pedaco, self.a_tocar = self.a_tocar[: 480 * self.quadro], self.a_tocar[480 * self.quadro:]
                os.write(self._escrita, pedaco or bytes(480 * self.quadro))

    def fechar(self) -> None:
        self._pare.set()
        self._fio.join(5.0)
        os.close(self._escrita)
        os.close(self.leitura)


def _leituras_em(gravador: _GravadorDeMentira, segundos: float) -> int:
    antes = gravador.leituras
    time.sleep(segundos)
    return gravador.leituras - antes


def test_a_ponte_do_radio_descansa_no_silencio_e_o_som_que_chega_sai_inteiro(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(af, "QUIETA_ANTES_DO_REPOUSO_S", 0.1)
    monkeypatch.setattr(af, "FALHA_QUE_DEVOLVE_O_MOTOR_S", 60.0)
    som, tato, outro = _GravadorDeMentira(2), _GravadorDeMentira(4), _GravadorDeMentira(4)
    ponte = af.PonteDeSomPorRadio(uniq=P1_S3, abrir_hidraw=lambda: None, fonte_de_pcm=som.fonte)
    ponte._bomba = bomba = af.BombaDeSomPeloRadio(
        fonte=som.fonte, fonte_haptica=tato.fonte, so_com_sinal=True, seco=False,
        escritor=len, codificador=SimpleNamespace(codificar=lambda _pcm: bytes(200)))
    parar = threading.Event()
    laco = threading.Thread(target=ponte._laco, args=(os.dup(som.leitura), parar), daemon=True)
    laco.start()
    try:
        time.sleep(1.0)
        assert _leituras_em(som, 1.0) < 20
        for gravador, canais in ((som, 2), (tato, 4)):
            onda = range(8000, 12800)
            gravador.a_tocar = b"".join(struct.pack(f"<{canais}f", *[v / 32767] * canais) for v in onda)
            time.sleep(0.9)
            saiu = b"".join(struct.pack(f"<{canais}h", *[v] * canais) for v in onda)
            assert saiu in bytes(gravador.lido)
            time.sleep(0.9)
            assert _leituras_em(gravador, 1.0) < 40
        for guarda in ("GUARDA_DO_REPOUSO_S", "GUARDA_COM_A_HAPTICA_NA_PONTE_S"):
            monkeypatch.setattr(af, guarda, 5.0)
        time.sleep(0.5)
        pedido = bomba.pedir_a_troca_da_haptica(outro.fonte)
        assert pedido[1].wait(2.0)
        time.sleep(0.9)
        assert _leituras_em(outro, 1.0) < 20
        bomba.a_haptica_saiu, bomba.pede_vibracao = True, lambda: True
        bomba.repouso.acordar()
        time.sleep(0.2)
        assert _leituras_em(outro, 1.0) > 60
    finally:
        parar.set()
        laco.join(5.0)
        for gravador in (som, tato, outro):
            gravador.fechar()
    assert not laco.is_alive()


def test_o_aviso_que_chega_antes_de_a_ponte_dormir_nao_se_perde() -> None:
    leitura, escrita = os.pipe()
    repouso = af.RepousoDaPonte()
    ler = af.fonte_sem_represa(leitura, teto=4096, alinhamento=8)
    contexto = contextvars.copy_context()
    contexto.run(af._REPOUSO.set, repouso)
    os.write(escrita, bytes(8))
    assert contexto.run(ler, 8) == bytes(8)

    def dormiu() -> float:
        comeco = time.monotonic()
        repouso.esperar(1, 5.0)
        return time.monotonic() - comeco

    try:
        repouso.acordar()
        assert dormiu() < 2.0
        os.write(escrita, b"\x01" * 8)
        assert _esperar(lambda: not repouso.esperar(1, 0.01))
        assert contexto.run(ler, 8) == b"\x01" * 8
        fecho = threading.Timer(0.3, os.close, (escrita,))
        fecho.start()
        assert dormiu() < 2.0
        fecho.join()
        assert not repouso.esperar(1, 5.0)
    finally:
        os.close(leitura)


def _usr_bin(nome: str) -> str:
    return f"/usr/bin/{nome}"


def _gravador_achado(monkeypatch: pytest.MonkeyPatch, pipewire: bool) -> None:
    monkeypatch.setattr(af.shutil, "which", _usr_bin)
    monkeypatch.setattr(af, "o_servidor_e_o_pipewire", lambda: pipewire)
    monkeypatch.setattr(af, "serial_do_no", lambda _no: 41)


class TestOGravadorNaoCaiNaFontePadrao:
    def test_fonte_vazia_nao_gera_comando(self) -> None:
        assert af.argv_do_gravador("") == []

    def test_a_fonte_vai_como_argumento_proprio(self) -> None:
        argv = af.argv_do_gravador("hefesto_som_0000ab")
        if not argv:
            pytest.skip("nem pw-record nem parec nesta máquina")
        assert any("hefesto_som_0000ab" in a for a in argv)
        assert all(" " not in a or a.startswith("--") for a in argv)


    @pytest.mark.parametrize("pipewire", [True, False])
    def test_o_gravador_da_ponte_nunca_troca_a_fonte_que_sumiu_pela_saida_padrao(self,
            monkeypatch: pytest.MonkeyPatch, pipewire: bool) -> None:
        _gravador_achado(monkeypatch, pipewire)
        pedidos: list[list[str]] = []

        def _lancar(argv: list[str]) -> None:
            pedidos.append(argv)
            raise OSError("o ensaio só quer o pedido")

        af.fonte_do_monitor_do_no("hefesto_som_0000ab", uniq=P1_S3, abrir=_lancar)
        [argv] = pedidos
        assert argv[0] == ("pw-record" if pipewire else "parec")
        pedido = " ".join(argv).replace("--property=", "").split()
        assert {"node.dont-fallback=true", "node.dont-reconnect=true"} <= set(pedido)


def _tom(amplitude: float, segundos: float, taxa: int = 48000) -> bytes:
    return b"".join(struct.pack("<ff", *(2 * [amplitude * math.sin(2 * math.pi * 440 * i / taxa)])) for i in range(int(taxa * segundos)))


def _fonte_de_bytes(dados: bytes) -> Any:
    resto = {"dados": dados}

    def _ler(quantos: int) -> bytes:
        pedaco, resto["dados"] = resto["dados"][:quantos], resto["dados"][quantos:]
        return pedaco

    return _ler


def _tocar(flutuante: bytes) -> tuple[list[float], list[int]]:
    fonte = af.fonte_limitada(_fonte_de_bytes(flutuante), taxa=48000)
    saida = b""
    while pedaco := fonte(1920):
        saida += pedaco
    entrou = [v[0] for v in struct.iter_unpack("<f", flutuante)]
    return entrou, [v[0] for v in struct.iter_unpack("<h", saida)]


class TestOVolumeAcimaDeCemNaoCortaNoTeto:
    def test_o_gravador_do_no_grava_em_ponto_flutuante(self) -> None:
        formatos = {m for _binario, modelo in af.GRAVADORES_DO_MONITOR for m in modelo
                    if m.startswith("--format=")}
        assert formatos == {"--format=f32", "--format=float32le"}

    def test_o_que_passa_do_teto_sai_inteiro_e_mais_baixo(self) -> None:
        entrou, saiu = _tocar(_tom(2.7, 1.0))
        assert len(saiu) == len(entrou)
        firme = slice(2 * 960, None)
        no_teto = sum(1 for v in saiu[firme] if abs(v) >= 32767)
        assert no_teto < len(saiu[firme]) // 100
        produto = sum(a * b for a, b in zip(entrou[firme], saiu[firme], strict=True))
        norma = math.sqrt(sum(a * a for a in entrou[firme]) * sum(b * b for b in saiu[firme]))
        assert produto / norma > 0.999
        assert max(abs(v) for v in saiu[firme]) > 30000

    def test_dentro_da_faixa_o_som_sai_como_veio(self) -> None:
        entrou, saiu = _tocar(_tom(0.8, 0.2))
        assert saiu == [round(v * 32767.0) for v in entrou]

    def test_depois_do_pico_o_ganho_volta_aos_poucos(self) -> None:
        entrou, saiu = _tocar(_tom(2.7, 0.2) + _tom(0.5, 1.0))
        logo_depois = saiu[2 * 9600: 2 * 9600 + 960]
        assert max(abs(v) for v in logo_depois) < 0.5 * 32767 * 0.6
        assert saiu[-960:] == [round(v * 32767.0) for v in entrou[-960:]]

    def test_o_pico_que_chega_baixa_o_ganho_na_hora_sem_cortar_no_teto(self) -> None:
        assert O_SOM_DO_RADIO_SAI_LIMPO
        _entrou, ambos = _tocar(_tom(0.5, 0.1) + _tom(2.7, 0.1))
        saiu = ambos[::2]
        corridas = sum(
            1 for a, b in itertools.pairwise(saiu) if abs(a) >= 32767 and abs(b) >= 32767)
        assert corridas == 0

    def test_fonte_seca_e_leitura_quebrada_nao_levantam(self) -> None:
        assert af.fonte_limitada(_fonte_de_bytes(b""), taxa=48000)(1920) == b""
        assert af.fonte_limitada(_fonte_de_bytes(_tom(0.5, 0.001) + b"\x00\x01\x02"), taxa=48000)(
            1920) == b"".join(struct.pack("<h", round(v[0] * 32767.0))
                              for v in struct.iter_unpack("<f", _tom(0.5, 0.001)))
        ruim = struct.pack("<ffff", float("nan"), float("inf"), float("-inf"), 0.25)
        assert struct.unpack("<hhhh", af.fonte_limitada(_fonte_de_bytes(ruim), taxa=48000)(8)) == (
            0, 32767, -32767, 8192)

    def test_a_fonte_do_no_ja_vem_limitada(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _gravador_achado(monkeypatch, True)
        monkeypatch.setattr(af, "conferir_o_alvo_do_gravador", lambda _rotulo: "hefesto_som_0000ab")
        leitura, escrita = os.pipe()
        os.write(escrita, _tom(2.7, 0.05))
        os.close(escrita)

        class _Gravador:
            stdout = os.fdopen(leitura, "rb", buffering=0)

        try:
            fonte, _proc, _ = af.fonte_do_monitor_do_no("hefesto_som_0000ab",
                uniq=P1_S3, abrir=lambda _argv: _Gravador())
            assert fonte is not None
            pcm = fonte(1920)
        finally:
            _Gravador.stdout.close()
        assert len(pcm) == 1920
        assert pcm == af.fonte_limitada(_fonte_de_bytes(_tom(2.7, 0.05)),
            taxa=af.taxa_da_fonte("som"))(1920)


O_SOM_DO_RADIO_SAI_LIMPO = "D-2012-O-SOM-DO-RADIO-REPOE-SO-A-FOLGA-QUE-O-RELOGIO-VIU-E-NUNCA-PASSA-DO-TETO"
RAJADA_DO_GRAVADOR = 4


class _PonteDeMentira:
    def __init__(self, *, rajada: int = RAJADA_DO_GRAVADOR, atraso_max_s: float = 0.0, semente: int = 7) -> None:
        self.t = 0.0
        self._sorte = random.Random(semente)
        self._rajada, self._atraso_max_s = rajada, atraso_max_s
        self._lidos = 0
        self._chegada = 0.0

    def relogio(self) -> float:
        return self.t

    def andar(self) -> None:
        if self._lidos % self._rajada == 0:
            passo = self._rajada * af.INTERVALO_DE_ENVIO_035
            nominal = (self._lidos // self._rajada + 1) * passo
            atraso = self._sorte.uniform(0.0, self._atraso_max_s) if self._sorte.random() < 0.3 else 0.0
            self._chegada = max(self._chegada, nominal + atraso)
            self.t = max(self.t, self._chegada)
        self._lidos += 1


def _flutuante(amostras: list[float], canais: int) -> bytes:
    return array("f", (v for v in amostras for _c in range(canais))).tobytes()


def _tom_que_cala(blocos: list[tuple[float, int]], *, taxa: int = af.TAXA_DA_FONTE_DO_SOM, borda: int = 64) -> list[float]:
    amostras: list[float] = []
    fase = 0
    for amplitude, quadros in blocos:
        n = quadros * af.AMOSTRAS_POR_QUADRO
        for i in range(n):
            janela = min(1.0, (i + 1) / borda, (n - i) / borda) if borda else 1.0
            amostras.append(amplitude * janela * math.sin(2 * math.pi * 1000 * fase / taxa))
            fase += 1
    return amostras


class _CodificadorQueGrava:
    def __init__(self) -> None:
        self._real = af.CodificadorOpus()
        self.quadros: list[bytes] = []

    def codificar(self, pcm: bytes) -> bytes | None:
        quadro = self._real.codificar(pcm)
        if quadro is not None:
            self.quadros.append(bytes(quadro))
        return quadro


def _medir_a_ponte(som: list[float], *, ponte: _PonteDeMentira, frente: list[float] | None = None) -> dict[str, float]:
    fonte_crua = _fonte_de_bytes(_flutuante(som, af.CANAIS_DO_ENCODER))
    limitada = af.fonte_limitada(fonte_crua, taxa=af.TAXA_DA_FONTE_DO_SOM)

    def fonte(quantos: int) -> bytes:
        ponte.andar()
        return limitada(quantos)

    fonte_haptica = None
    if frente is not None:
        quatro = array("f", (x for v in frente for x in (v, v, 0.0, 0.0))).tobytes()
        fonte_haptica = af.fonte_limitada(_fonte_de_bytes(quatro), taxa=48000, canais=4)
    codificador = _CodificadorQueGrava()
    bomba = af.BombaDeSomPeloRadio(fonte=fonte, fonte_haptica=fonte_haptica,
        escritor=lambda r: len(r), seco=False, so_com_sinal=True, codificador=codificador,
        relogio=ponte.relogio, uniq=P1_S3)
    fila, visto, fila_max, filas = 0.0, 0.0, 0.0, []
    while (report := bomba.um_report()) is not None:
        if report and report[0] >= af.MENOR_DEGRAU_DO_SOM and bomba.escrever(report):
            fila = max(0.0, fila - (ponte.t - visto) / af.INTERVALO_DE_ENVIO_035) + 1.0
            visto = ponte.t
            fila_max = max(fila_max, fila)
            filas.append((ponte.t, fila))
    decodificador = bt.DecodadorOpus(taxa_hz=af.TAXA_DO_ENCODER, canais=af.CANAIS_DO_ENCODER)
    saida: list[int] = []
    for quadro in codificador.quadros:
        pcm = decodificador.decodificar(quadro) or b""
        saida.extend(v[0] for v in list(struct.iter_unpack("<h", pcm))[::2])
    decodificador.close()
    pico_de_som = max((abs(v) for v in som), default=0.0) * 32767
    limiar = max(0.35 * pico_de_som, 1500.0)
    saltos = sum(1 for a, b in itertools.pairwise(saida) if abs(b - a) > limiar)
    fim = [f for t, f in filas if t >= ponte.t - 5.0]
    comeco = [f for t, f in filas if t <= 5.0]
    return {"repostos": bomba.contagem.quadros_repostos, "calados": bomba.contagem.reports_calados,
        "saltos": saltos, "no_teto": sum(1 for v in saida if abs(v) >= 32767),
        "pico": max((abs(v) for v in saida), default=0), "fila_max": round(fila_max, 2),
        "fila_no_comeco": round(max(comeco, default=0.0), 2),
        "fila_no_fim": round(max(fim, default=0.0), 2), "segundos": round(ponte.t, 1)}


QUADROS_EM_60_S = round(60 / af.INTERVALO_DE_ENVIO_035)
PICO_DECODIFICADO_COM_FOLGA = round(32767 * 10 ** (-0.5 / 20))


def _pausas_reais() -> list[tuple[float, int]]:
    blocos: list[tuple[float, int]] = []
    calado = 1
    while sum(q for _a, q in blocos) < QUADROS_EM_60_S:
        blocos += [(0.5, 28), (0.0, af.QUADROS_DA_CAUDA_DO_SOM + calado)]
        calado = calado % af.QUADROS_GUARDADOS_PELO_CONTROLE + 1
    return blocos


def _frente_do_jogo(quadros: int, *, calada_antes: int = 0, calada_depois: int = 0) -> list[float]:
    por_quadro = 512
    tom = [0.9 * math.sin(2 * math.pi * 1000 * i / 48000) for i in range(quadros * por_quadro)]
    return [0.0] * (calada_antes * por_quadro) + tom + [0.0] * (calada_depois * por_quadro)


CASOS_DO_SOM_PELO_RADIO: dict[str, tuple[Any, dict[str, Any], Any]] = {
    "tom contínuo, gravador atrasado até 30 ms": (
        lambda: _tom_que_cala([(0.5, QUADROS_EM_60_S)]), {"atraso_max_s": 0.03}, None),
    "tom contínuo, gravador atrasado até 60 ms": (
        lambda: _tom_que_cala([(0.5, QUADROS_EM_60_S)]), {"atraso_max_s": 0.06}, None),
    "pausas de verdade": (lambda: _tom_que_cala(_pausas_reais()), {}, None),
    "0 dBFS": (lambda: _tom_que_cala([(1.0, 900)]), {}, None),
    "1,6": (lambda: _tom_que_cala([(1.6, 900)]), {}, None),
    "frente do jogo somada": (lambda: _tom_que_cala([(0.9, 900)]), {}, lambda: _frente_do_jogo(900)),
    "frente do jogo que entra e sai no meio do som": (
        lambda: _tom_que_cala([(0.5, 900)]), {},
        lambda: _frente_do_jogo(300, calada_antes=300, calada_depois=400)),
}
_MEDIDAS_DO_SOM_PELO_RADIO: dict[str, dict[str, float]] = {}


def _medida_do_caso(nome: str) -> dict[str, float]:
    if nome not in _MEDIDAS_DO_SOM_PELO_RADIO:
        som, ponte, frente = CASOS_DO_SOM_PELO_RADIO[nome]
        _MEDIDAS_DO_SOM_PELO_RADIO[nome] = _medir_a_ponte(som(), ponte=_PonteDeMentira(**ponte),
            frente=frente() if frente else None)
    return _MEDIDAS_DO_SOM_PELO_RADIO[nome]


class TestOSomDoRadioViveNoTempo:
    def test_o_tom_continuo_com_o_gravador_atrasado_sai_sem_salto_nem_silencio_reposto(self) -> None:
        assert O_SOM_DO_RADIO_SAI_LIMPO
        medida = _medida_do_caso("tom contínuo, gravador atrasado até 30 ms")
        assert medida["segundos"] >= 59.0
        assert medida["repostos"] == 0 and medida["saltos"] == 0
        assert medida["fila_no_fim"] <= medida["fila_no_comeco"] + 1

    def test_as_pausas_de_verdade_nao_fazem_o_atraso_crescer(self) -> None:
        assert O_SOM_DO_RADIO_SAI_LIMPO
        medida = _medida_do_caso("pausas de verdade")
        assert medida["segundos"] >= 59.0
        assert medida["fila_no_fim"] <= medida["fila_no_comeco"] + 1
        assert medida["fila_max"] <= RAJADA_DO_GRAVADOR + 1

    @pytest.mark.parametrize("caso", ["0 dBFS", "1,6"])
    def test_em_zero_dbfs_e_acima_nada_satura_no_controle(self, caso: str) -> None:
        assert O_SOM_DO_RADIO_SAI_LIMPO
        medida = _medida_do_caso(caso)
        assert medida["no_teto"] == 0 and medida["pico"] < PICO_DECODIFICADO_COM_FOLGA

    def test_o_som_somado_a_frente_do_jogo_nao_passa_do_teto(self) -> None:
        assert O_SOM_DO_RADIO_SAI_LIMPO
        medida = _medida_do_caso("frente do jogo somada")
        assert medida["no_teto"] == 0 and medida["pico"] < PICO_DECODIFICADO_COM_FOLGA

    def test_com_som_tocando_nenhum_caso_repoe_silencio(self) -> None:
        assert O_SOM_DO_RADIO_SAI_LIMPO
        repostos = {nome: _medida_do_caso(nome)["repostos"] for nome in CASOS_DO_SOM_PELO_RADIO}
        assert sum(repostos.values()) == 0

    def test_a_pausa_curta_com_o_gravador_atrasado_repoe_so_a_folga_vista_e_diz_quanto(self) -> None:
        with capture_logs() as registros:
            medida = _medir_a_ponte(_tom_que_cala(_pausas_reais()), ponte=_PonteDeMentira(atraso_max_s=0.02))
        pausas = [r for r in registros if r["event"] == "som_radio_pausa_reposta"]
        assert pausas and sum(r["quadros"] for r in pausas) == medida["repostos"] and medida["saltos"] == 0
        assert all(r["uniq"] == P1_S3 and r["quadros"] * af.INTERVALO_DE_ENVIO_035 <= r["folga_ms"] / 1000 + 1e-4
                   for r in pausas)
        assert medida["fila_no_fim"] <= medida["fila_no_comeco"] + 1


class TestORitmoImpedeAInundacao:
    def test_cada_quadro_tem_prazo_e_o_prazo_nao_deriva(self) -> None:
        agora = {"t": 0.0}
        sonos: list[float] = []

        def _agora() -> float:
            return agora["t"]

        def _dormir(quanto: float) -> None:
            sonos.append(round(quanto, 6))
            agora["t"] += quanto

        def _fonte(_n: int) -> bytes:
            agora["t"] += 0.004
            return b"x"

        ler = af.fonte_com_ritmo(_fonte, ms_por_report=10, agora=_agora, dormir=_dormir)
        for _ in range(5):
            ler(1)
        assert sonos == [0.006, 0.006, 0.006, 0.006]

    def test_quadro_atrasado_nao_dorme(self) -> None:
        agora = {"t": 0.0}
        sonos: list[float] = []

        def _fonte(_n: int) -> bytes:
            agora["t"] += 0.050
            return b"x"

        ler = af.fonte_com_ritmo(_fonte, ms_por_report=10, agora=lambda: agora["t"],
            dormir=sonos.append)
        for _ in range(3):
            ler(1)
        assert sonos == []


class TestABombaNaoEscolheOArranjo:
    def test_a_bomba_nao_aceita_arranjo_e_escreve_o_que_cabe(self) -> None:
        with pytest.raises(TypeError):
            af.BombaDeSomPeloRadio(  # type: ignore[call-arg]
                arranjo=af.ARRANJO_DS5DONGLE, fonte=_pcm
            )
        report = af.BombaDeSomPeloRadio(fonte=_pcm).um_report() or b""
        assert report[:1] == bytes((0x35,))
        assert len(report) == _TAMANHO_DO_SOM

    def test_os_dois_continuam_registrados_sem_escolha(self) -> None:
        assert {a.nome for a in af.ARRANJOS} == {"ds5dongle", "senshi"}
        for arr in af.ARRANJOS:
            assert "NÃO medido" in arr.de_onde_sei


_BLOCO_DA_CAIXA = af.BYTES_POR_LEITURA_DA_CAIXA
_SOM_DA_CAIXA = struct.pack("<2h", 9000, -9000) * (_BLOCO_DA_CAIXA // 4)
_SEPARADOR_QUE_PASSA = SimpleNamespace(processar=lambda pcm: pcm)


@pytest.fixture
def _o_kernel_recusa_o_cano_maior(monkeypatch: pytest.MonkeyPatch) -> None:
    fcntl_de_verdade = fcntl.fcntl

    def _recusa(fd: Any, pedido: int, *resto: Any) -> Any:
        if pedido == getattr(fcntl, "F_SETPIPE_SZ", 1031):
            raise PermissionError(errno.EPERM, "os canos do usuário passaram da cota")
        return fcntl_de_verdade(fd, pedido, *resto)

    monkeypatch.setattr(fcntl, "fcntl", _recusa)


def _saida_do_laco() -> int:
    return os.memfd_create("saida-da-caixa")


def _escrito(saida: int) -> int:
    return os.fstat(saida).st_size


def _fora_do_laco(monkeypatch: pytest.MonkeyPatch, bloco: bytes, sobra_ms: int, rajada: int, quantos: int = 200) -> int:
    escrita = _saida_do_laco()
    lidos = {"n": 0}

    def _fonte(_quantos: int) -> bytes:
        lidos["n"] += 1
        return bloco if lidos["n"] <= quantos else b""

    def _esperando(_fd: int) -> int:
        antes = lidos["n"] - 1
        fora = antes * _BLOCO_DA_CAIXA - _escrito(escrita)
        firme = max(0, sobra_ms * _BLOCO_DA_CAIXA // 10 - fora)
        return firme + _BLOCO_DA_CAIXA * (antes % rajada)

    monkeypatch.setattr(af, "som_esperando_no_cano", _esperando)
    caixa = af.CaixaQueSeparaNoCabo(uniq=P1_S3, no="no", sink="placa",
        espera=lambda: 0)
    try:
        caixa._laco(_fonte, escrita, _SEPARADOR_QUE_PASSA, threading.Event())
        return (quantos * _BLOCO_DA_CAIXA - _escrito(escrita)) * 10 // _BLOCO_DA_CAIXA
    finally:
        os.close(escrita)


@pytest.mark.usefixtures("_o_kernel_recusa_o_cano_maior")
class TestACaixaDoCaboTocaInteiraENaHora:
    def test_o_tocador_da_caixa_e_o_que_guarda_folga_no_servidor(self,
            monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(af, "o_servidor_e_o_pipewire", lambda *_a, **_k: True)
        os_dois = af.argv_do_tocador_da_caixa("placa", "rotulo",
            achar=_usr_bin, serial_de=lambda _s: 7)
        assert os_dois[0] == "pacat"
        assert "--device=placa" in os_dois
        assert f"--latency-msec={af.LATENCIA_DO_TOCADOR_DA_CAIXA_MS}" in os_dois
        for recuo in af.RECUO_PROIBIDO_DA_CAIXA:
            assert f"--property={recuo}" in os_dois
        so_o_outro = af.argv_do_tocador_da_caixa("placa", "rotulo",
            achar=lambda nome: None if nome == "pacat" else f"/usr/bin/{nome}",
            serial_de=lambda _s: 7)
        assert so_o_outro[:1] == ["pw-cat"] and "--target=7" in so_o_outro
        assert af.argv_do_tocador_da_caixa("placa", "rotulo", achar=lambda _n: None) == []

    @pytest.mark.parametrize(
        ("bloco", "sobra_ms", "rajada", "fora_ms"),
        [
            (bytes(_BLOCO_DA_CAIXA), 150, 4, 150),
            (_SOM_DA_CAIXA, 150, 4, 120),
            (_SOM_DA_CAIXA, 30, 4, 0),
            (bytes(_BLOCO_DA_CAIXA), 0, 4, 0),
            (bytes(_BLOCO_DA_CAIXA), 0, 17, 0),
        ],
        ids=[
            "o atraso da parada volta inteiro no silêncio",
            "o som que toca só é cortado acima do teto",
            "abaixo do teto o som que toca não é cortado",
            "a rajada do gravador não é sobra",
            "nem a rajada de 170 ms",
        ],
    )
    def test_a_sobra_firme_no_cano_do_tocador_sai_e_o_resto_toca(self,
            monkeypatch: pytest.MonkeyPatch, bloco: bytes, sobra_ms: int, rajada: int,
            fora_ms: int) -> None:
        af.marcar_o_radio_junto(True)
        assert _fora_do_laco(monkeypatch, bloco, sobra_ms, rajada) == fora_ms

    def test_o_cano_diz_quanto_som_espera_nele(self) -> None:
        leitura, escrita = os.pipe()
        try:
            assert af.som_esperando_no_cano(leitura) == 0
            os.write(escrita, bytes(_BLOCO_DA_CAIXA))
            assert af.som_esperando_no_cano(escrita) == _BLOCO_DA_CAIXA
        finally:
            os.close(leitura)
            os.close(escrita)
        assert af.som_esperando_no_cano(escrita) == 0


def _blocos_numerados(quantos: int) -> list[bytes]:
    return [struct.pack("<2h", n + 1, -(n + 1)) * (_BLOCO_DA_CAIXA // 4) for n in range(quantos)]


def _o_que_o_laco_escreve(blocos: list[bytes], espera: Any) -> bytes:
    escrita = _saida_do_laco()
    fila = iter(blocos)
    caixa = af.CaixaQueSeparaNoCabo(uniq=P1_S3, no="no", sink="placa", espera=espera)
    try:
        caixa._laco(lambda _q: next(fila, b""), escrita, _SEPARADOR_QUE_PASSA, threading.Event())
        return os.pread(escrita, _escrito(escrita), 0)
    finally:
        os.close(escrita)


@pytest.mark.usefixtures("_o_kernel_recusa_o_cano_maior")
class TestOCaboEsperaORadioParaTocarEmPasso:
    def test_sem_controle_no_radio_o_cabo_nao_espera(self) -> None:
        assert af.espera_do_cabo_em_bytes() == 0
        blocos = _blocos_numerados(30)
        assert _o_que_o_laco_escreve(blocos, af.espera_do_cabo_em_bytes) == b"".join(blocos)

    def test_com_controle_no_radio_o_cabo_toca_atrasado_o_tanto_do_radio(self) -> None:
        af.marcar_o_radio_junto(True)
        atraso = af.ATRASO_DO_CABO_COM_RADIO_MS // 10
        assert af.espera_do_cabo_em_bytes() == atraso * _BLOCO_DA_CAIXA
        assert 100 <= af.ATRASO_DO_CABO_COM_RADIO_MS <= 180
        blocos = _blocos_numerados(40)
        saiu = _o_que_o_laco_escreve(blocos, af.espera_do_cabo_em_bytes)
        assert saiu == b"".join(blocos[: 40 - atraso])

    def test_o_radio_que_chega_e_sai_no_meio_do_som_muda_a_espera(self) -> None:
        espera = af.EsperaDoCabo()
        blocos = _blocos_numerados(60)
        alvo = 14 * _BLOCO_DA_CAIXA
        saiu = [espera.passar(b, 0) for b in blocos[:5]]
        assert saiu == blocos[:5]
        saiu = [espera.passar(b, alvo) for b in blocos[5:30]]
        assert saiu[:14] == [b""] * 14
        assert saiu[14:] == blocos[5:16]
        saiu = [espera.passar(b, 0) for b in blocos[30:35]]
        assert saiu == blocos[30:35]

    def test_o_servico_marca_o_radio_pelo_que_esta_ligado(self) -> None:
        som = AltoFalanteSubsystem.__new__(AltoFalanteSubsystem)
        cabo = SimpleNamespace(uniq=P1_S3, transporte="usb")
        radio = SimpleNamespace(uniq=P2_S3, transporte="bt")
        som._marcar_os_do_radio([cabo, radio])
        assert af.espera_do_cabo_em_bytes() > 0
        som._marcar_os_do_radio([cabo])
        assert af.espera_do_cabo_em_bytes() == 0
        som._marcar_os_do_radio([radio])
        assert af.espera_do_cabo_em_bytes() > 0
        som._marcar_os_do_radio([])
        assert af.espera_do_cabo_em_bytes() == 0

    def test_o_radio_com_o_alto_falante_em_zero_nao_atrasa_o_cabo(self) -> None:
        som = AltoFalanteSubsystem.__new__(AltoFalanteSubsystem)
        mudo = SimpleNamespace(uniq=P2_S3, transporte="bt")
        outro = SimpleNamespace(uniq="aa:bb:cc:00:00:03", transporte="bt")
        ac.esquecer_os_volumes_dos_controles()
        try:
            ac.guardar_o_volume_do_controle(mudo.uniq, 0)
            som._marcar_os_do_radio([mudo])
            assert af.espera_do_cabo_em_bytes() == 0
            som._marcar_os_do_radio([mudo, outro])
            assert af.espera_do_cabo_em_bytes() > 0
            ac.guardar_o_volume_do_controle(mudo.uniq, 40)
            som._marcar_os_do_radio([mudo])
            assert af.espera_do_cabo_em_bytes() > 0
        finally:
            ac.esquecer_os_volumes_dos_controles()

    @pytest.mark.parametrize("vez", ["primeira", "segunda"])
    def test_a_marca_do_radio_do_teste_de_cima_nao_chega_a_este(self, vez: str) -> None:
        assert af.espera_do_cabo_em_bytes() == 0
        af.marcar_o_radio_junto(True)


class _CaixaDeMentira:
    def __init__(self, sobe: bool) -> None:
        self.sobe = sobe
        self.feitas: list[Any] = []

    def __call__(self, **pedido: Any) -> Any:
        caixa = SimpleNamespace(**pedido, motivo="", viva=lambda: self.sobe,
            subir=lambda: self.sobe, descer=lambda: None)
        self.feitas.append(caixa)
        return caixa


def _no_da_caixa(so_efeitos: bool | None, *, sobe: bool = True,
        uniq: str = P1_S3) -> tuple[Any, Any, Any]:
    rota = (af.RotaDoNo(True, por_onde=af.POR_RADIO) if so_efeitos is None else
        af.RotaDoNo(True, sink="placa", por_onde=af.POR_CABO, so_efeitos=so_efeitos))
    fabrica = _CaixaDeMentira(sobe=sobe)
    no = af.SinkVirtualPipeWire(uniq=uniq, runner=lambda _a: "", rota=rota, caixa=fabrica)
    return no, rota, fabrica


def _fio_direto(no: Any, rota: Any) -> bool:
    direto = af.argv_para_ligar_o_no(no.nome, "placa")
    return direto in af.argv_das_rotas(no.nome, rota)


class TestOSomDoPcInteiroNoCaboPassaPelaCaixa:
    @pytest.mark.parametrize("so_efeitos", [False, True], ids=["o PC inteiro", "só os efeitos"])
    def test_com_a_caixa_de_pe_nao_sobe_fio_direto_do_no_a_placa(self, so_efeitos: bool) -> None:
        no, rota, fabrica = _no_da_caixa(so_efeitos)
        efetiva = no._casar_a_caixa(rota)
        assert len(fabrica.feitas) == 1 and fabrica.feitas[0].sink == "placa"
        assert not _fio_direto(no, efetiva)
        assert fabrica.feitas[0].so_efeitos() is so_efeitos

    def test_trocar_o_modo_nao_derruba_a_caixa_e_o_separador_segue_a_rota(self) -> None:
        from dataclasses import replace

        no, rota, fabrica = _no_da_caixa(True)
        no._casar_a_caixa(rota)
        inteiro = replace(rota, so_efeitos=False)
        no.rota = inteiro
        efetiva = no._casar_a_caixa(inteiro)
        assert len(fabrica.feitas) == 1
        assert fabrica.feitas[0].so_efeitos() is False
        assert not _fio_direto(no, efetiva)

    def test_a_caixa_que_nao_sobe_devolve_o_fio_direto(self) -> None:
        no, rota, _ = _no_da_caixa(False, sobe=False)
        assert _fio_direto(no, no._casar_a_caixa(rota))
        assert _fio_direto(no, no._casar_a_caixa(rota))

    def test_o_radio_nao_ganha_caixa(self) -> None:
        no, rota, fabrica = _no_da_caixa(None, uniq=P2_S3)
        assert no._casar_a_caixa(rota) == rota and not fabrica.feitas


def _instalar_pipewire_falso(pasta: Any, *, aceita_raw: bool) -> Any:
    ajuda = "  -a, --raw  RAW mode\n" if aceita_raw else "  --rate  taxa\n"
    exige = "1" if aceita_raw else "0"
    corpo = (
        "#!/bin/sh\n"
        'for arg in "$@"; do\n'
        f'  [ "$arg" = "--help" ] && {{ printf "%s" "{ajuda}"; exit 0; }}\n'
        "done\n"
        "tem_raw=0\n"
        "gravar=0\n"
        'case "$0" in *pw-record) gravar=1 ;; esac\n'
        'for arg in "$@"; do\n'
        '  [ "$arg" = "--record" ] && gravar=1\n'
        '  [ "$arg" = "--"raw ] && tem_raw=1\n'
        "done\n"
        f'if [ "{exige}" = "0" ] && [ "$tem_raw" = "1" ]; then\n'
        '  echo "unrecognized option --raw" >&2; exit 1\n'
        "fi\n"
        f'if [ "{exige}" = "1" ] && [ "$tem_raw" = "0" ]; then\n'
        '  echo "faltou --raw" >&2; exit 1\n'
        "fi\n"
        'if [ "$gravar" = "1" ]; then printf "\\0\\0\\0\\0\\0\\0\\0\\0"; else cat >/dev/null; fi\n'
    )
    for nome in ("pw-record", "pw-cat"):
        alvo = pasta / nome
        alvo.write_text(corpo, encoding="utf-8")
        alvo.chmod(0o755)

    def _achar(nome: str) -> str | None:
        candidato = pasta / nome
        return str(candidato) if candidato.is_file() else None

    def _executar(argv: list[str], entrada: bytes = b"") -> subprocess.CompletedProcess[bytes]:
        real = [str(pasta / argv[0]), *argv[1:]]
        return subprocess.run(real, input=entrada, capture_output=True, timeout=5, check=False)

    return _achar, _executar


class TestOPipeWireSemOpcaoRawNaoMorreNaPartida:
    @pytest.mark.parametrize("aceita_raw", [False, True], ids=["pipewire-1.0", "pipewire-1.2+"])
    def test_gravadores_e_tocadores_funcionam_com_e_sem_raw(self, tmp_path: Any,
            monkeypatch: pytest.MonkeyPatch, aceita_raw: bool) -> None:

        achar, executar = _instalar_pipewire_falso(tmp_path, aceita_raw=aceita_raw)
        monkeypatch.setattr(af, "o_servidor_e_o_pipewire", lambda *_a, **_k: True)
        monkeypatch.setattr(af, "serial_do_no", lambda _no: 77)
        monkeypatch.setattr(eh, "o_servidor_e_o_pipewire", lambda *_a, **_k: True)
        monkeypatch.setattr(eh, "serial_do_no", lambda _no: 77)
        fluxo = tj.FluxoDoJogo(indice=3, serial=77, nome="Jogo", pid=1234)
        comandos = [
            (af.argv_do_gravador("hefesto_som_0000ab", achar=achar), True),
            (
                af.argv_do_tocador_da_caixa("placa", "hefesto-caixa", achar=achar, serial_de=lambda _s: 77),
                False,
            ),
            (tj.argv_do_ouvido(fluxo, pipewire=True, achar=achar), True),
            (tj.argv_do_estalo("placa", "hefesto-estalo", serial=77, achar=achar), False),
            (eh.argv_do_tocador("placa", "hefesto-haptica", achar=achar), False),
        ]
        for argv, grava in comandos:
            assert argv and argv[0] in ("pw-record", "pw-cat")
            assert ("--raw" in argv) is aceita_raw
            feito = executar(argv, b"" if grava else b"\x00" * 64)
            assert feito.returncode == 0
            if grava:
                assert len(feito.stdout) == 8

    def test_o_binario_responde_uma_vez_por_versao(self, tmp_path: Any,
            monkeypatch: pytest.MonkeyPatch) -> None:

        achar, _executar = _instalar_pipewire_falso(tmp_path, aceita_raw=False)
        perguntas: list[list[str]] = []
        rodar = ps.subprocess.run

        def _contar(argv: list[str], *a: Any, **k: Any) -> Any:
            perguntas.append(list(argv))
            return rodar(argv, *a, **k)

        monkeypatch.setattr(ps.subprocess, "run", _contar)
        assert [ps.aceita_raw_no_pipewire("pw-cat", achar) for _ in range(3)] == [False] * 3
        assert len(perguntas) == 1 and perguntas[0][1:] == ["--help"]
        _achar, _ = _instalar_pipewire_falso(tmp_path, aceita_raw=True)
        os.utime(tmp_path / "pw-cat", ns=(1, 1))
        assert ps.aceita_raw_no_pipewire("pw-cat", achar) is True
        assert len(perguntas) == 2


class _Backend:
    def __init__(self) -> None:
        self.escritas: list[dict[str, Any]] = []

    def set_speaker_volume(self, volume: Any, **k: Any) -> bool:
        self.escritas.append({"volume": volume, **k})
        return True

    def speaker_state_for(self, uniq: Any) -> dict[str, Any]:
        return {"volume": 102, "muted": False}


class _Handlers(IpcHandlersMixin):
    def __init__(self, sub: Any) -> None:
        self.controller = _Backend()  # type: ignore[assignment]
        self.store = SimpleNamespace(active_profile=None)  # type: ignore[assignment]
        self.daemon = SimpleNamespace(_alto_falante_subsystem=sub)  # type: ignore[assignment]


@pytest.fixture
def sub() -> AltoFalanteSubsystem:
    return AltoFalanteSubsystem()


def _pedir(h: _Handlers, **params: Any) -> dict[str, Any]:
    return asyncio.run(h._handle_speaker_set(params))


def test_o_ipc_leva_a_fonte_ao_dono_do_no(sub: AltoFalanteSubsystem) -> None:
    h = _Handlers(sub)
    assert sub.fonte_escolhida(P1_S3) == FONTE_PADRAO

    corpo = _pedir(h, uniq=P1_S3, fonte=FONTE_MIX)

    assert corpo["status"] == "ok"
    assert corpo["fonte"] == FONTE_MIX
    assert sub.fonte_escolhida(P1_S3) == FONTE_MIX


def test_a_fonte_e_de_um_controle_so(sub: AltoFalanteSubsystem) -> None:
    h = _Handlers(sub)
    _pedir(h, uniq=P1_S3, fonte=FONTE_MIX)

    assert sub.fonte_escolhida(P1_S3) == FONTE_MIX
    assert sub.fonte_escolhida(P2_S3) == FONTE_PADRAO


def test_sem_endereco_ninguem_escolhe(sub: AltoFalanteSubsystem) -> None:
    h = _Handlers(sub)
    corpo = _pedir(h, fonte=FONTE_MIX)

    assert corpo["status"] == "sem_controle"
    assert "fonte" not in corpo
    assert sub.fonte_escolhida(P1_S3) == FONTE_PADRAO


def test_um_pedido_so_de_fonte_nao_toma_a_posse(sub: AltoFalanteSubsystem) -> None:
    h = _Handlers(sub)
    _pedir(h, uniq=P1_S3, fonte=FONTE_MIX)

    assert h.controller.escritas == []


def test_a_fonte_viaja_junto_do_volume(sub: AltoFalanteSubsystem) -> None:
    h = _Handlers(sub)
    corpo = _pedir(h, uniq=P1_S3, fonte=FONTE_MIX, volume=102)

    assert corpo["status"] == "ok" and corpo["fonte"] == FONTE_MIX
    assert h.controller.escritas and h.controller.escritas[0]["volume"] == 102


@pytest.mark.parametrize("valor", ["hdmi", "", "MIX", 2, True, None.__class__])
def test_valor_que_o_no_nao_sabe_tratar_nao_passa(sub: AltoFalanteSubsystem, valor: Any) -> None:
    h = _Handlers(sub)
    with pytest.raises(ValueError, match="'fonte' precisa ser"):
        _pedir(h, uniq=P1_S3, fonte=valor)


def test_a_lista_fechada_sai_do_dono_e_nao_da_regua(sub: AltoFalanteSubsystem) -> None:
    h = _Handlers(sub)
    for nome in (FONTE_MIX, FONTE_SFX):
        assert _pedir(h, uniq=P1_S3, fonte=nome)["fonte"] == nome


def test_release_nao_se_mistura_com_fonte(sub: AltoFalanteSubsystem) -> None:
    h = _Handlers(sub)
    with pytest.raises(ValueError, match="release"):
        _pedir(h, uniq=P1_S3, release=True, fonte=FONTE_MIX)


def test_a_escolha_viva_vence_o_perfil(sub: AltoFalanteSubsystem, monkeypatch: pytest.MonkeyPatch) -> None:
    chave = P1_S3.replace(":", "")
    monkeypatch.setattr(sub, "_fontes_do_perfil", lambda: {chave: FONTE_SFX})
    assert sub.fonte_escolhida(P1_S3) == FONTE_SFX

    h = _Handlers(sub)
    _pedir(h, uniq=P1_S3, fonte=FONTE_MIX)

    assert sub.fonte_escolhida(P1_S3) == FONTE_MIX


def test_sem_escolha_viva_o_perfil_continua_mandando(sub: AltoFalanteSubsystem, monkeypatch: pytest.MonkeyPatch) -> None:
    chave = P2_S3.replace(":", "")
    monkeypatch.setattr(sub, "_fontes_do_perfil", lambda: {chave: FONTE_MIX})

    h = _Handlers(sub)
    _pedir(h, uniq=P1_S3, fonte=FONTE_SFX)

    assert sub.fonte_escolhida(P2_S3) == FONTE_MIX


def test_um_daemon_sem_o_subsystem_responde_em_vez_de_quebrar() -> None:
    h = _Handlers(None)
    corpo = _pedir(h, uniq=P1_S3, fonte=FONTE_MIX)

    assert corpo["status"] == "sem_controle" and "fonte" not in corpo


class _SemVolumeConhecido(_Backend):
    def speaker_state_for(self, uniq: Any) -> dict[str, Any] | None:
        return None


def test_a_recusa_da_posse_nao_leva_a_escolha_da_camada_1_junto(sub: AltoFalanteSubsystem) -> None:
    h = _Handlers(sub)
    h.controller = _SemVolumeConhecido()  # type: ignore[assignment]

    with pytest.raises(ValueError, match="sem volume conhecido"):
        _pedir(h, uniq=P1_S3, fonte=FONTE_MIX, muted=True)

    assert sub.fonte_escolhida(P1_S3) == FONTE_MIX
    assert h.controller.escritas == []


def test_o_byte_recusado_tambem_nao_leva_a_fonte(sub: AltoFalanteSubsystem) -> None:
    class _Recusa(_Backend):
        def set_speaker_volume(self, volume: Any, **k: Any) -> bool:
            self.escritas.append({"volume": volume, **k})
            return False

    h = _Handlers(sub)
    h.controller = _Recusa()  # type: ignore[assignment]

    corpo = _pedir(h, uniq=P1_S3, fonte=FONTE_MIX, volume=102, rota=3)

    assert corpo["status"] == "sem_controle"
    assert corpo["fonte"] == FONTE_MIX
    assert sub.fonte_escolhida(P1_S3) == FONTE_MIX


def test_um_valor_de_fonte_recusado_para_antes_de_tocar_o_aparelho(sub: AltoFalanteSubsystem) -> None:
    h = _Handlers(sub)

    with pytest.raises(ValueError, match="'fonte' precisa ser"):
        _pedir(h, uniq=P1_S3, fonte="hdmi", volume=102)

    assert h.controller.escritas == []


PLACA_DO_CONTROLE = "alsa_output.usb-Sony_DualSense-00.analog-surround-40"
A_TV = "alsa_output.pci-0000_0a_00.1.hdmi-stereo"


def test_as_duas_camadas_concordando_acendem_todo_o_som_do_pc() -> None:
    assert botao_da_rota_aceso(BYTE_TODO_O_SOM_DO_PC, PLACA_DO_CONTROLE, PLACA_DO_CONTROLE) == "pc"


def test_o_byte_sozinho_nao_acende_todo_o_som_do_pc() -> None:
    assert botao_da_rota_aceso(BYTE_TODO_O_SOM_DO_PC, PLACA_DO_CONTROLE, A_TV) == ""


def test_o_desacordo_vira_recado_e_nao_silencio() -> None:
    frase = recado_da_rota(BYTE_TODO_O_SOM_DO_PC, PLACA_DO_CONTROLE, A_TV)
    assert frase == MOTIVO_ROTA_SO_NO_BYTE
    assert "não é ele" in frase


def test_sons_do_jogo_acende_pelo_byte_e_so_por_ele() -> None:
    assert botao_da_rota_aceso(BYTE_SONS_DO_JOGO, PLACA_DO_CONTROLE, A_TV) == "jogo"
    assert botao_da_rota_aceso(BYTE_SONS_DO_JOGO, "", A_TV) == "jogo"
    assert recado_da_rota(BYTE_SONS_DO_JOGO, PLACA_DO_CONTROLE, A_TV) == ""


def test_a_rota_do_fone_apaga_os_tres() -> None:
    assert botao_da_rota_aceso(1, PLACA_DO_CONTROLE, PLACA_DO_CONTROLE) == ""


@pytest.mark.parametrize("byte", [None, "3", True, 7])
def test_o_que_nao_e_rota_conhecida_apaga_os_dois(byte: object) -> None:
    assert botao_da_rota_aceso(byte, PLACA_DO_CONTROLE, PLACA_DO_CONTROLE) == ""


def test_o_radio_nunca_acende_todo_o_som_do_pc() -> None:
    assert botao_da_rota_aceso(BYTE_TODO_O_SOM_DO_PC, "", "") == ""
    assert botao_da_rota_aceso(BYTE_TODO_O_SOM_DO_PC, "", A_TV) == ""


def test_o_sink_no_controle_com_o_byte_do_jogo_nao_e_desacordo() -> None:
    assert recado_da_rota(BYTE_SONS_DO_JOGO, PLACA_DO_CONTROLE, PLACA_DO_CONTROLE) == ""


def test_a_leitura_junta_as_duas_camadas_num_objeto_so() -> None:
    lida = RotaDasDuasCamadas(byte=BYTE_TODO_O_SOM_DO_PC, sink_do_controle=PLACA_DO_CONTROLE,
        sink_padrao=PLACA_DO_CONTROLE)
    assert lida.botao_aceso == "pc"
    assert lida.no_controle is True
    assert lida.concordam is True
    assert lida.recado == ""


def test_o_objeto_denuncia_o_desacordo() -> None:
    lida = RotaDasDuasCamadas(byte=BYTE_TODO_O_SOM_DO_PC, sink_do_controle=PLACA_DO_CONTROLE,
        sink_padrao=A_TV)
    assert lida.botao_aceso == ""
    assert lida.no_controle is False
    assert lida.concordam is False
    assert lida.recado == MOTIVO_ROTA_SO_NO_BYTE


def test_a_leitura_de_verdade_nao_rele_o_byte(monkeypatch: pytest.MonkeyPatch) -> None:
    chamados: list[list[str]] = []

    def runner(argv: list[str]) -> str:
        chamados.append(argv)
        if argv[:2] == ["pactl", "get-default-sink"]:
            return A_TV
        return ""

    monkeypatch.setattr(audio_saida, "sink_do_controle", lambda *a, **k: PLACA_DO_CONTROLE)
    lida = audio_saida.ler_as_duas_camadas(P1_S3, BYTE_TODO_O_SOM_DO_PC,
        runner=runner)
    assert lida.byte == BYTE_TODO_O_SOM_DO_PC
    assert lida.sink_padrao == A_TV
    assert lida.botao_aceso == ""
    assert not any("speaker" in " ".join(a) for a in chamados)


def _eventos(diario: list[dict], nome: str) -> list[dict]:
    return [r for r in diario if r["event"] == nome]


def test_a_borda_do_haptics_select_diz_o_controle_uma_vez() -> None:
    ctl = _ctl_com(_handle_recem_nascido(radio=True))
    ctl._handles[KEY_2] = _handle_recem_nascido(radio=False)
    with capture_logs() as diario:
        for _ in range(3):
            ctl.set_haptica_de_audio_for(KEY_1, True)
        ctl.set_haptica_de_audio_for(KEY_2, True)
        ctl.set_haptica_de_audio_for(KEY_1, False)
    bordas = [(r["uniq"], r["haptica_de_audio"]) for r in _eventos(diario, "haptics_select_borda")]
    um, dois = ctl._key_to_uniq(KEY_1), ctl._key_to_uniq(KEY_2)
    assert bordas == [(um, True), (dois, True), (um, False)]


def test_o_volume_do_alto_falante_diz_o_controle_que_o_recebeu() -> None:
    ctl = _ctl_com(_handle_recem_nascido(radio=True))
    ctl._handles[KEY_2] = _handle_recem_nascido(radio=False)
    with capture_logs() as diario:
        ctl.set_speaker_volume(80)
        ctl.set_speaker_volume(40, uniq=ctl._key_to_uniq(KEY_2))
    ditos = [(r["uniq"], r["volume"]) for r in _eventos(diario, "speaker_volume_set")]
    assert ditos == [(ctl._key_to_uniq(KEY_1), 80), (ctl._key_to_uniq(KEY_2), 40)]


def test_o_portao_do_cabo_diz_o_controle_dono() -> None:
    cabo = _CaboDeMentira()
    with capture_logs() as diario:
        cabo.volta(_dono(branco=25, preto=75), [BRANCO, PRETO])
    ditos = {r["uniq"]: r["motores"] for r in _eventos(diario, "haptica_do_cabo_portao")}
    assert ditos == {BRANCO: "0.5000", PRETO: "1.5000"}


@pytest.mark.parametrize("quantos", [1, 2, 3, 4])
def test_o_ganho_do_radio_e_dito_por_controle_na_borda(monkeypatch: pytest.MonkeyPatch, quantos: int) -> None:
    uniqs = [f"aabbcc0000{n:02x}" for n in range(1, quantos + 1)]
    pcts = dict(zip(uniqs, (40, 80, 120, 150), strict=False))
    monkeypatch.setattr(mod.GANHO, "pct_que_vale", lambda u: pcts.get(u, 100))
    sub = mod.AltoFalanteSubsystem()
    vivos = {u: f"/dev/hidraw{i}" for i, u in enumerate(uniqs)}
    primeiro = [(u, pcts[u]) for u in uniqs]
    with capture_logs() as diario:
        for _ in range(3):
            sub._dizer_o_ganho_do_radio(vivos)
        pcts[uniqs[-1]] = 10
        sub._dizer_o_ganho_do_radio(vivos)
    ditos = [(r["uniq"], r["pct"]) for r in _eventos(diario, "som_radio_ganho_da_haptica")]
    assert ditos == [*primeiro, (uniqs[-1], 10)]


def test_o_ganho_do_radio_volta_a_ser_dito_quando_o_controle_reentra(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mod.GANHO, "pct_que_vale", lambda _u: 70)
    sub = mod.AltoFalanteSubsystem()
    um = "aabbcc000001"
    with capture_logs() as diario:
        sub._dizer_o_ganho_do_radio({um: "/dev/hidraw1"})
        sub._dizer_o_ganho_do_radio({})
        sub._dizer_o_ganho_do_radio({um: "/dev/hidraw1"})
    assert len(_eventos(diario, "som_radio_ganho_da_haptica")) == 2


@pytest.mark.parametrize("quantos", [1, 2, 3, 4])
def test_a_volta_do_radio_diz_o_ganho_de_cada_controle(mesa: h._Mesa, monkeypatch: pytest.MonkeyPatch, quantos: int) -> None:
    radio = (h._P1, h._P2, h._P3, h._P4)[:quantos]
    pcts = dict(zip(radio, (40, 80, 120, 150), strict=False))
    monkeypatch.setattr(mod.GANHO, "pct_que_vale", lambda u: pcts.get(u, 100))
    controles = [h._Controle(u, "bt", f"/dev/hidraw{n + 1}") for n, u in enumerate(radio)]
    with capture_logs() as diario:
        mesa.volta(*controles)
        mesa.volta(*controles)
    ditos = [(r["uniq"], r["pct"]) for r in _eventos(diario, "som_radio_ganho_da_haptica")]
    assert sorted(ditos) == sorted(pcts.items())


RAIZ = Path(__file__).resolve().parents[2]
FAMILIA = "teste-do-import-do-som"
P = 6_000_000
_FILHO = """
import json, os, sys
from pathlib import Path
sinais = []
os.kill = lambda pid, sinal: sinais.append(pid)
from hefesto_dualsense4unix.integrations import laco_de_audio
laco_de_audio._PROC = Path(sys.argv[1])
varreduras = []
original = laco_de_audio.varrer_orfaos
def espia(*args, **kw):
    varreduras.append(1)
    return original(*args, **kw)
laco_de_audio.varrer_orfaos = espia
from hefesto_dualsense4unix.integrations import (
    haptica_do_cabo, monitor_do_microfone, som_do_controle_na_tv)
print(json.dumps({
    "varreduras": len(varreduras),
    "sinais": sinais,
    "familias": sorted(f.familia for f in laco_de_audio._FAMILIAS),
}))
"""


@pytest.fixture
def _sem_familia_de_teste() -> Any:
    antes = list(laco_de_audio._FAMILIAS)
    yield
    for familia in laco_de_audio._FAMILIAS:
        if familia not in antes:
            familia.desligar_todos()
    laco_de_audio._FAMILIAS[:] = antes


def _fingir_processo(raiz: Path, pid: int, argv: list[str], pai: int) -> None:
    pasta = raiz / str(pid)
    pasta.mkdir(parents=True)
    (pasta / "cmdline").write_bytes(b"\0".join(a.encode() for a in argv) + b"\0")
    campos = ["S", str(pai)] + ["0"] * 17 + ["12345"]
    (pasta / "stat").write_text(f"{pid} ({Path(argv[0]).name}) " + " ".join(campos) + " 0 0\n")


def _laco(familia: str, chave: str = "x1") -> list[str]:
    return ["pw-loopback", "--capture", "mic", "--name", f"hefesto-{familia}-{chave}"]


def _sem_maquina(tmp_path: Path) -> tuple[Path, list[tuple[int, int]], Any]:
    raiz = tmp_path / "proc"
    raiz.mkdir()
    sinais: list[tuple[int, int]] = []
    return raiz, sinais, lambda pid, sinal: sinais.append((pid, sinal))


@_SEM_FAMILIA
def test_importar_os_tres_modulos_de_som_nao_varre_nem_manda_sinal(tmp_path: Path) -> None:
    proc_vazio = tmp_path / "proc-vazio"
    proc_vazio.mkdir()
    casa = tmp_path / "casa"
    casa.mkdir()
    ambiente = {**os.environ, "PYTHONPATH": str(RAIZ / "src"), "HOME": str(casa),
        "XDG_STATE_HOME": str(casa / "state"), "XDG_CONFIG_HOME": str(casa / "config")}

    feito = subprocess.run([sys.executable, "-c", _FILHO, str(proc_vazio)], env=ambiente,
        timeout=120, check=False, capture_output=True)

    assert feito.returncode == 0
    relato = json.loads(feito.stdout.decode().strip().splitlines()[-1])
    assert len(relato["familias"]) >= 3
    assert relato["varreduras"] == 0
    assert relato["sinais"] == []


@_SEM_FAMILIA
def test_criar_a_familia_nao_varre_e_o_primeiro_contato_varre_uma_vez(tmp_path: Path) -> None:
    raiz, sinais, matar = _sem_maquina(tmp_path)
    _fingir_processo(raiz, P + 1, _laco(FAMILIA), 1)

    lacos = Lacos(FAMILIA, raiz=raiz, matar=matar)
    assert sinais == []

    lacos.ligados()
    lacos.esta_ligado("a1")
    lacos.ligados()
    assert sinais == [(P + 1, signal.SIGTERM)]


@_SEM_FAMILIA
def test_o_laco_so_nasce_depois_da_varredura(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    raiz, _sinais, _ = _sem_maquina(tmp_path)
    _fingir_processo(raiz, P + 2, _laco(FAMILIA), 1)
    eventos: list[str] = []

    _lancar_com(monkeypatch, lambda _argv: (eventos.append("lancou"), _Processo())[1])
    lacos = Lacos(FAMILIA, raiz=raiz, matar=lambda pid, sinal: eventos.append("varreu"))

    assert lacos.ligar("a1", captura="mic")

    assert eventos == ["varreu", "lancou"]


@_SEM_FAMILIA
def test_o_fio_que_chega_durante_a_varredura_aguarda_o_fim_para_lancar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    raiz, _sinais, _ = _sem_maquina(tmp_path)
    _fingir_processo(raiz, P + 5, _laco(FAMILIA, "p1"), 1)
    eventos: list[str] = []
    na_varredura = threading.Event()
    solta = threading.Event()

    def _matar_devagar(pid: int, sinal: int) -> None:
        na_varredura.set()
        solta.wait(5.0)
        eventos.append("varreu")

    _lancar_com(monkeypatch, lambda _argv: (eventos.append("lancou"), _Processo())[1])
    lacos = Lacos(FAMILIA, raiz=raiz, matar=_matar_devagar)
    primeiro = threading.Thread(target=lacos.ligados)
    primeiro.start()
    assert na_varredura.wait(5.0)
    segundo = threading.Thread(target=lambda: lacos.ligar("p2", captura="mic"))
    segundo.start()
    segundo.join(0.3)
    solta.set()
    primeiro.join(5.0)
    segundo.join(5.0)

    assert eventos == ["varreu", "lancou"]


@_SEM_FAMILIA
def test_recolher_orfaos_e_a_entrada_explicita(tmp_path: Path) -> None:
    raiz, sinais, matar = _sem_maquina(tmp_path)
    _fingir_processo(raiz, P + 3, _laco(FAMILIA), 1)

    recolhidos = Lacos(FAMILIA, raiz=raiz, matar=matar).recolher_orfaos()

    assert recolhidos == [P + 3]
    assert sinais == [(P + 3, signal.SIGTERM)]


@_SEM_FAMILIA
def test_a_suite_roda_a_varredura_de_producao_numa_raiz_vazia_e_sem_matar() -> None:
    assert Path("/proc") != laco_de_audio._PROC
    assert list(laco_de_audio._PROC.iterdir()) == []
    assert laco_de_audio._MATAR is not os.kill
    with pytest.raises(AssertionError, match="matar de produção"):
        laco_de_audio._MATAR(1, signal.SIGTERM)


def _lancar_com(monkeypatch: pytest.MonkeyPatch, lancar: Callable[[Any], Any]) -> None:
    monkeypatch.setattr(laco_de_audio, "_LANCADOR", SimpleNamespace(lancar=lancar))
    monkeypatch.setattr(laco_de_audio.shutil, "which", lambda _n: "/usr/bin/pw-loopback")


class _Processo:
    pid = 9

    def __init__(self) -> None:
        self.vivo = True

    def terminate(self) -> None:
        self.vivo = False

    def poll(self) -> int | None:
        return None if self.vivo else 0

    def kill(self) -> None:
        self.vivo = False

    def wait(self, timeout: float | None = None) -> int:
        return 0


@_SEM_FAMILIA
def test_quatro_controles_o_cabo_no_meio_nao_varre_de_novo_nem_derruba_o_alheio(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    raiz, sinais, matar = _sem_maquina(tmp_path)
    _fingir_processo(raiz, P + 4, _laco(FAMILIA, "velho"), 1)
    nascidos: dict[str, list[_Processo]] = {}

    def _lancar(argv: Any) -> Any:
        chave = argv[argv.index("--name") + 1].removeprefix(f"hefesto-{FAMILIA}-")
        nascidos.setdefault(chave, []).append(novo := _Processo())
        return novo

    _lancar_com(monkeypatch, _lancar)
    lacos = Lacos(FAMILIA, raiz=raiz, matar=matar)
    controles = ("p1", "p2", "p3", "p4")
    adaptador = {"p1": "a", "p2": "a", "p3": "b", "p4": "c"}
    assert adaptador["p1"] == adaptador["p2"]

    for chave in controles:
        assert lacos.ligar(chave, captura=f"{chave}.monitor", destino="sink-radio")
    antes = {c: nascidos[c][-1] for c in controles}

    assert lacos.seguir("p2", "sink-cabo")
    assert lacos.destino_de("p2") == "sink-cabo"
    assert lacos.seguir("p2", "sink-radio")

    assert lacos.ligados() == controles
    for chave in ("p1", "p3", "p4"):
        assert nascidos[chave] == [antes[chave]]
        assert antes[chave].vivo
    assert len(nascidos["p2"]) == 3 and not nascidos["p2"][0].vivo
    assert nascidos["p2"][-1].vivo
    assert lacos.destino_de("p2") == "sink-radio"
    assert [d for d in map(lacos.destino_de, controles)] == ["sink-radio"] * 4
    assert sinais == [(P + 4, signal.SIGTERM)]


def _lacos_que_anotam(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[list[list[str]], Path]:
    raiz, _sinais, _ = _sem_maquina(tmp_path)
    lancados: list[list[str]] = []

    _lancar_com(monkeypatch, lambda argv: (lancados.append(list(argv)), _Processo())[1])
    monkeypatch.setattr(bt, "_CHAVE_DA_MARCA", b"chave-de-ensaio" * 2)
    return lancados, raiz


def _tres_lacos(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[list[list[str]], Any]:
    lancados, raiz = _lacos_que_anotam(tmp_path, monkeypatch)
    monkeypatch.setattr(som_do_controle_na_tv, "_LACOS", Lacos("tv-de-ensaio", raiz=raiz))
    monkeypatch.setattr(monitor_do_microfone, "_LACOS", Lacos("mic-de-ensaio", raiz=raiz))
    haptica = hc.HapticaDoCabo(Lacos("haptica-de-ensaio", raiz=raiz), ler_o_fluxo=lambda _no: None)
    return lancados, haptica


def _depois_de(argv: list[str], opcao: str) -> str | None:
    return argv[argv.index(opcao) + 1] if opcao in argv else None


_CONTROLES_DA_TV = (P1_S3, P2_S3, "02:fe:00:00:00:03", "02:fe:00:00:00:04")


@_SEM_FAMILIA
def test_o_som_do_controle_na_tv_captura_a_saida_dele_e_nao_a_fonte_padrao(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lancados, haptica = _tres_lacos(tmp_path, monkeypatch)

    for uniq in _CONTROLES_DA_TV:
        assert som_do_controle_na_tv.ligar(uniq, destino="saida-da-tv")
    da_tv = list(lancados)
    assert len(da_tv) == 4
    for uniq, argv in zip(_CONTROLES_DA_TV, da_tv, strict=True):
        assert _depois_de(argv, "--capture") == af.nome_do_sink(uniq)
        assert not any(".monitor" in a for a in argv)
        assert "stream.capture.sink = true" in (_depois_de(argv, "--capture-props") or "")
    assert som_do_controle_na_tv._LACOS.seguir(bt.marca_do_aparelho(_CONTROLES_DA_TV[2]), "outra-tv")
    religado = lancados[-1]
    assert _depois_de(religado, "--playback") == "outra-tv"
    assert _depois_de(religado, "--capture") == af.nome_do_sink(_CONTROLES_DA_TV[2])
    assert "stream.capture.sink = true" in (_depois_de(religado, "--capture-props") or "")
    assert som_do_controle_na_tv.desligar_todos() == 4

    del lancados[:]
    assert monitor_do_microfone.ligar(_CONTROLES_DA_TV[0], "hefesto_mic_ENSAIO")
    haptica.casar({"MARCA": hc.RotaDoCabo("captura-do-cabo", "destino-do-cabo")})
    assert len(lancados) == 2
    for argv in lancados:
        assert "stream.capture.sink" not in " ".join(argv)
    haptica.parar()
    monitor_do_microfone.desligar_todos()


@_SEM_FAMILIA
def test_os_tres_lacos_de_p1_a_p4_esperam_a_fonte_deles_e_nunca_caem_na_padrao(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lancados, haptica = _tres_lacos(tmp_path, monkeypatch)

    for n, uniq in enumerate(_CONTROLES_DA_TV):
        assert som_do_controle_na_tv.ligar(uniq, destino="saida-da-tv")
        assert monitor_do_microfone.ligar(uniq, f"hefesto_mic_ENSAIO{n}")
    haptica.casar({f"MARCA{n}": hc.RotaDoCabo(f"{700 + n}", f"{800 + n}") for n in range(4)})

    familias = [a[a.index("--name") + 1].split("-de-ensaio-")[0] for a in lancados]
    assert sorted(familias) == sorted(["hefesto-tv", "hefesto-mic", "hefesto-haptica"] * 4)
    for argv in lancados:
        propriedades = _depois_de(argv, "--capture-props") or ""
        assert "node.dont-fallback = true" in propriedades
        assert "node.linger = true" in propriedades
        assert argv.count("--capture-props") == 1
        da_tv = (_depois_de(argv, "--name") or "").startswith("hefesto-tv-")
        assert ("stream.capture.sink = true" in propriedades) is da_tv
    haptica.parar()
    som_do_controle_na_tv.desligar_todos()
    monitor_do_microfone.desligar_todos()


_SOURCES_COM_CABO = (
    "42\talsa_input.usb-Sony_Interactive_Entertainment_DualSense_Wireless_"
    "Controller-00.analog-stereo\tPipeWire\ts16le 1ch 48000Hz\tSUSPENDED\n"
    "43\talsa_input.pci-0000_0c_00.4.analog-stereo\tPipeWire\ts32le 2ch\tRUNNING\n"
)


_SOURCES_COM_PONTE_BT = (
    "43\talsa_input.pci-0000_0c_00.4.analog-stereo\tPipeWire\ts32le 2ch\tRUNNING\n"
    "108048\thefesto_dualsense_bt_aabbcc\tPipeWire\ts16le 1ch 48000Hz\tRUNNING\n"
)


_SOURCES_COM_CABO_REAL = (
    "19596\talsa_input.pci-0000_0c_00.4.analog-stereo\tPipeWire\ts32le 2ch\tRUNNING\n"
    "121464\talsa_output.usb-Sony_Interactive_Entertainment_DualSense_Wireless_"
    "Controller-00.analog-surround-40.monitor\tPipeWire\ts16le 4ch\tSUSPENDED\n"
    "121465\talsa_input.usb-Sony_Interactive_Entertainment_DualSense_Wireless_"
    "Controller-00.iec958-stereo\tPipeWire\ts16le 2ch\tSUSPENDED\n"
)


_SOURCES_SEM_CONTROLE = (
    "19595\talsa_output.pci-0000_0c_00.4.iec958-stereo.monitor\tPipeWire\ts32le\tSUSPENDED\n"
    "19596\talsa_input.pci-0000_0c_00.4.analog-stereo\tPipeWire\ts32le 2ch\tRUNNING\n"
)


class _Rodado:
    def __init__(self, saidas: dict[str, str]) -> None:
        self.saidas = saidas
        self.chamadas: list[list[str]] = []

    def __call__(self, argv: list[str], **kwargs: Any) -> Any:
        self.chamadas.append(list(argv))
        chave = " ".join(argv[:2])
        texto = self.saidas.get(chave, "")

        class _R:
            stdout = texto
            stderr = ""
            returncode = 0

        return _R()


@pytest.fixture()
def rodado(monkeypatch: pytest.MonkeyPatch) -> _Rodado:
    r = _Rodado({})
    monkeypatch.setattr(ac.subprocess, "run", r)
    return r


class TestAchaAFonteNosDoisTransportes:
    def test_cada_marca_da_lista_e_necessaria(self, rodado: _Rodado) -> None:
        for marca in ac._MARCAS_DA_FONTE_DO_CONTROLE:
            outras = [m for m in ac._MARCAS_DA_FONTE_DO_CONTROLE if m != marca]
            assert not any(o in marca for o in outras)

    def test_no_cabo_acha_o_source_alsa_do_controle(self, rodado: _Rodado) -> None:
        rodado.saidas["pactl list"] = _SOURCES_COM_CABO
        achado = ac.fonte_de_captura_do_controle()
        assert achado is not None
        assert "DualSense_Wireless_Controller" in achado

    def test_o_monitor_do_alto_falante_nao_e_o_microfone(self, rodado: _Rodado) -> None:
        rodado.saidas["pactl list"] = _SOURCES_COM_CABO_REAL
        achado = ac.fonte_de_captura_do_controle()
        assert achado is not None
        assert ".monitor" not in achado
        assert achado.startswith("alsa_input.")

    def test_no_radio_acha_o_source_da_ponte(self, rodado: _Rodado) -> None:
        rodado.saidas["pactl list"] = _SOURCES_COM_PONTE_BT
        assert ac.fonte_de_captura_do_controle() == "hefesto_dualsense_bt_aabbcc"

    def test_sem_controle_devolve_none(self, rodado: _Rodado) -> None:
        rodado.saidas["pactl list"] = _SOURCES_SEM_CONTROLE
        assert ac.fonte_de_captura_do_controle() is None


class TestDefinirVolume:
    def test_sem_fonte_nao_manda_nada_e_devolve_false(self, rodado: _Rodado) -> None:
        rodado.saidas["pactl list"] = _SOURCES_SEM_CONTROLE
        assert ac.definir_volume_da_captura(60, fonte=ac.fonte_de_captura_do_controle()) is False
        assert not [c for c in rodado.chamadas if "set-source-volume" in c]

    def test_com_fonte_manda_o_por_cento_na_fonte_certa(self, rodado: _Rodado) -> None:
        rodado.saidas["pactl list"] = _SOURCES_COM_PONTE_BT
        assert ac.definir_volume_da_captura(70, fonte=ac.fonte_de_captura_do_controle()) is True
        (cmd,) = [c for c in rodado.chamadas if "set-source-volume" in c]
        assert cmd[2] == "hefesto_dualsense_bt_aabbcc"
        assert cmd[3] == "70%"

    @pytest.mark.parametrize(("pedido", "esperado"), [(-5, "0%"), (150, "100%")])
    def test_o_valor_e_grampeado_em_0_100(self, rodado: _Rodado, pedido: int,
            esperado: str) -> None:
        rodado.saidas["pactl list"] = _SOURCES_COM_PONTE_BT
        ac.definir_volume_da_captura(pedido, fonte=ac.fonte_de_captura_do_controle())
        (cmd,) = [c for c in rodado.chamadas if "set-source-volume" in c]
        assert cmd[3] == esperado

    def test_pactl_ausente_nao_levanta(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def _boom(*_a: object, **_k: object) -> Any:
            raise FileNotFoundError("pactl")

        monkeypatch.setattr(ac.subprocess, "run", _boom)
        assert ac.fonte_de_captura_do_controle() is None
        assert ac.definir_volume_da_captura(50, fonte=None) is False
        assert ac.volume_da_captura(fonte=None) is None


class TestLerOVolume:
    def test_le_o_por_cento_da_saida(self, rodado: _Rodado) -> None:
        rodado.saidas["pactl list"] = _SOURCES_COM_PONTE_BT
        rodado.saidas["pactl get-source-volume"] = ("Volume: mono: 32768 /  50% / -18,06 dB\n")
        assert ac.volume_da_captura(fonte=ac.fonte_de_captura_do_controle()) == 50


class TestOPerfilLembra:
    def test_volume_e_mudo_sao_campos_do_perfil(self) -> None:
        mic = ProfileMicConfig(button_toggles_system=True, volume=70, muted=False)
        assert mic.volume == 70
        assert mic.muted is False

    def test_perfil_sem_opiniao_nao_toma_a_posse(self) -> None:
        mic = ProfileMicConfig(button_toggles_system=True)
        assert mic.volume is None and mic.muted is None

    def test_a_escala_do_mic_nao_e_a_do_alto_falante(self) -> None:
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            ProfileMicConfig(button_toggles_system=True, volume=255)


class TestOMicChegaAoRascunho:
    def test_perfil_sem_secao_mic_continua_sem_ganhar_uma(self) -> None:
        from hefesto_dualsense4unix.app.draft_config import DraftConfig

        assert DraftConfig().to_profile("intocado").mic is None


_ROTAS_DE_ATIVACAO: tuple[str, ...] = ("src/hefesto_dualsense4unix/daemon/lifecycle.py",
    "src/hefesto_dualsense4unix/daemon/connection.py",
    "src/hefesto_dualsense4unix/daemon/subsystems/ipc.py",
    "src/hefesto_dualsense4unix/daemon/subsystems/hotkey.py",
    "src/hefesto_dualsense4unix/daemon/subsystems/autoswitch.py")


_SEM_MIC_HOJE: dict[str, tuple[int, str]] = {}


class TestOApplierDoMicEstaFiado:
    def _fonte(self, caminho: str) -> str:
        return (RAIZ / caminho).read_text(encoding="utf-8")

    def test_toda_rota_com_speaker_applier_tambem_tem_o_do_mic(self) -> None:
        faltando: list[str] = []
        for caminho in _ROTAS_DE_ATIVACAO:
            fonte = self._fonte(caminho)
            n_speaker = fonte.count("speaker_applier=")
            n_mic = fonte.count("mic_applier=")
            folga = _SEM_MIC_HOJE.get(caminho, (0, ""))[0]
            if n_mic < n_speaker - folga:
                faltando.append(f"{caminho} ({n_mic} de {n_speaker - folga})")
        assert not faltando

    def test_a_lacuna_conhecida_nao_envelhece_calada(self) -> None:
        for caminho, (folga, razao) in _SEM_MIC_HOJE.items():
            assert len(razao) > 120
            fonte = self._fonte(caminho)
            n_speaker = fonte.count("speaker_applier=")
            n_mic = fonte.count("mic_applier=")
            assert n_speaker - n_mic == folga


COMMON = build_bt_report(bytes(range(COMMON_LEN)))[3 : 3 + COMMON_LEN]
QUADROS = [b"\xaa" * af.BYTES_POR_QUADRO_OPUS, b"\xbb" * af.BYTES_POR_QUADRO_OPUS]


def _pkt() -> Any:
    return af.montar_com_o_common_preservado(QUADROS, COMMON)


def test_o_terceiro_corpo_traz_o_byte_dois_que_o_ensaio_mediu() -> None:
    pkt = _pkt()
    assert pkt[2] == BT_TAG == 0x10


def test_os_dois_arranjos_continuam_escrevendo_noventa_e_um_ali() -> None:
    pacotes = {a.nome: a.montar(QUADROS) for a in af.ARRANJOS}
    assert set(pacotes) == {"ds5dongle", "senshi"}
    for pkt in pacotes.values():
        assert pkt[2] == 0x91


def test_o_common_de_quarenta_e_sete_bytes_sobrevive_em_tres_a_quarenta_e_nove() -> None:
    pkt = _pkt()
    vindo = bytes(pkt[af.OFFSET_DO_COMMON : af.OFFSET_DO_COMMON + COMMON_LEN])
    assert vindo == COMMON


def test_o_common_e_o_mesmo_que_o_produto_ja_manda_no_trinta_e_um() -> None:
    trinta_e_um = build_bt_report(bytes(range(COMMON_LEN)))
    assert trinta_e_um[2] == BT_TAG
    pkt = af.montar_com_o_common_preservado(QUADROS, trinta_e_um[3 : 3 + COMMON_LEN])
    assert bytes(pkt[3:50]) == bytes(trinta_e_um[3:50])


def test_um_common_de_tamanho_errado_e_recusado() -> None:
    with pytest.raises(ValueError, match="47"):
        af.montar_com_o_common_preservado(QUADROS, COMMON[:-1])


def test_o_opus_comeca_logo_depois_do_common() -> None:
    pkt = _pkt()
    assert af.OFFSET_APOS_O_COMMON == 50
    assert pkt[50] == af.tag_tlv(af.BLOCO_SPEAKER, duplo=True)
    assert pkt[51] == af.BYTES_POR_QUADRO_OPUS
    assert bytes(pkt[52:252]) == QUADROS[0]
    assert bytes(pkt[252:452]) == QUADROS[1]


def test_o_orcamento_do_degrau_e_respeitado_e_nao_estimado() -> None:
    assert af.orcamento_do_degrau(0x39) == 493
    cabem = [b"\x01" * af.BYTES_POR_QUADRO_OPUS] * 2
    assert len(af.montar_com_o_common_preservado(cabem, COMMON)) == 547
    with pytest.raises(ValueError, match="não cabem"):
        af.montar_com_o_common_preservado([b"\x01" * af.BYTES_POR_QUADRO_OPUS] * 3, COMMON)


def test_o_crc_e_o_do_produto_e_fecha_sobre_o_corpo_inteiro() -> None:
    assert zlib.crc32(b"\xa2") == 0xEADA2D49
    pkt = _pkt()
    esperado = bt_crc32(pkt[:-4], seed=BT_CRC_SEED).to_bytes(4, "little")
    assert bytes(pkt[-4:]) == esperado


@pytest.mark.parametrize("tag", [0x13, 0x16])
def test_a_tag_do_bloco_continua_escolhivel(tag: int) -> None:
    pkt = af.montar_com_o_common_preservado(QUADROS, COMMON, tag_audio=tag)
    assert pkt[2] == BT_TAG
    assert pkt[af.OFFSET_APOS_O_COMMON] == af.tag_tlv(tag, duplo=True)


def test_a_sequencia_rotaciona_no_nibble_alto() -> None:
    for seq in (0, 1, 15, 16, 17):
        pkt = af.montar_com_o_common_preservado(QUADROS, COMMON, seq=seq)
        assert pkt[1] == (seq & 0x0F) << 4


_COMMON_NO_0X36 = slice(13, 13 + COMMON_LEN)


def _bomba_s8(common: bytes | None) -> af.BombaDeSomPeloRadio:
    quadro = b"\xcc" * af.BYTES_POR_QUADRO_OPUS
    return af.BombaDeSomPeloRadio(fonte=lambda n: b"\x00" * n,
        codificador=type("Enc", (), {"codificar": lambda self, pcm: quadro})(), common=common)


def test_o_corpo_que_a_bomba_monta_leva_o_common_do_produto() -> None:
    envelope = af.common_de_audio()
    report = _bomba_s8(envelope).um_report()
    assert report is not None
    do_produto = bytes(build_bt_report(envelope)[3 : 3 + COMMON_LEN])
    assert report[11] == af.tag_tlv(BT_TAG)
    assert bytes(report[_COMMON_NO_0X36]) == do_produto


def test_a_bomba_sem_estado_nao_manda_o_0x10_no_quadro_so_de_som() -> None:
    report = _bomba_s8(None).um_report()
    assert report is not None
    assert report[11] == af.tag_tlv(bt.BLOCO_SPEAKER)


def test_o_envelope_do_ensaio_pede_os_tres_campos_que_o_mapa_nomeia() -> None:
    envelope = af.common_de_audio()
    assert len(envelope) == COMMON_LEN
    assert envelope[0] & rep.VALID_FLAG0_SPEAKER_VOLUME
    assert envelope[0] & rep.VALID_FLAG0_AUDIO_PATH
    assert envelope[1] & rep.VALID_FLAG1_AUDIO_CONTROL2_ENABLE
    assert envelope[rep.COMMON_SPEAKER_VOLUME] == af.VOLUME_QUE_O_USUARIO_OUVIU
    rota = (envelope[rep.COMMON_AUDIO_PATH] & rep.OUTPUT_PATH_SEL_MASK) >> rep.OUTPUT_PATH_SEL_SHIFT
    assert rota == rep.SAIDA_SO_NO_ALTO_FALANTE
    assert envelope[rep.COMMON_AUDIO_CONTROL2] & rep.SP_PREAMP_GAIN_MASK == (
        rep.SP_PREAMP_GAIN_PADRAO)


def test_o_envelope_nao_apaga_o_caminho_do_microfone() -> None:
    envelope = af.common_de_audio()
    assert envelope[rep.COMMON_AUDIO_PATH] & rep.AUDIO_CONTROL_FORCE_INTERNAL_MIC


def test_os_arranjos_externos_continuam_sem_common() -> None:
    for arranjo in af.ARRANJOS:
        assert arranjo.common_preservado is False


FONTE = RAIZ / "src" / "hefesto_dualsense4unix"
PREEXEC_PERMITIDO = {"integrations/filho_de_som.py", "mods/supervisor.py",
    "utils/tela_de_mentira.py"}


def _vivo(pid: int) -> bool:
    try:
        estado = Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[0]
    except OSError:
        return False
    return estado != "Z"


def test_o_filho_lancado_de_um_fio_curto_sobrevive_ao_fim_do_fio() -> None:
    caixa: list[subprocess.Popen[bytes]] = []
    fio = threading.Thread(target=lambda: caixa.append(lancar_filho(["sleep", "30"])),
        name="hefesto-mudo-dos-canais")
    fio.start()
    fio.join(5.0)
    filho = caixa[0]
    try:
        time.sleep(0.4)
        assert filho.poll() is None
    finally:
        filho.kill()
        filho.wait(5.0)


def test_o_filho_ainda_morre_com_o_processo_do_servico(tmp_path: Path) -> None:
    roteiro = (
        "import sys, threading\n"
        f"sys.path.insert(0, {str(RAIZ / 'src')!r})\n"
        "from hefesto_dualsense4unix.integrations.filho_de_som import lancar_filho\n"
        "caixa = []\n"
        "f = threading.Thread(target=lambda: caixa.append(lancar_filho(['sleep', '30'])))\n"
        "f.start(); f.join()\n"
        "print(caixa[0].pid, flush=True)\n"
    )
    saida = subprocess.run([sys.executable, "-c", roteiro], capture_output=True, text=True,
        timeout=30, check=True)
    pid = int(saida.stdout.strip())
    prazo = time.monotonic() + 5.0
    while _vivo(pid) and time.monotonic() < prazo:
        time.sleep(0.05)
    assert not _vivo(pid)


def test_so_o_filho_de_som_arma_o_preexec_dos_filhos() -> None:
    fora: list[str] = []
    for arquivo in sorted(FONTE.rglob("*.py")):
        relativo = arquivo.relative_to(FONTE).as_posix()
        if relativo in PREEXEC_PERMITIDO:
            continue
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        for no in ast.walk(arvore):
            if isinstance(no, ast.keyword) and no.arg == "preexec_fn":
                fora.append(f"{relativo}:{no.value.lineno}")
    assert not fora


def _o_nascimento(monkeypatch: pytest.MonkeyPatch) -> tuple[list[str], dict[str, Any]]:
    visto: list[tuple[list[str], dict[str, Any]]] = []
    monkeypatch.setattr(filho_de_som.subprocess, "Popen",
        lambda argv, **kw: visto.append((list(argv), kw)))
    filho_de_som._Lancador._abrir(["sleep", "30"], {"stdout": subprocess.DEVNULL})
    return visto[0]


def test_o_filho_nasce_sem_copiar_a_memoria_do_servico(monkeypatch: pytest.MonkeyPatch) -> None:
    argv, kw = _o_nascimento(monkeypatch)
    assert "preexec_fn" not in kw
    assert argv[1:3] == ["--pdeathsig", "KILL"]
    assert argv[5:7] == [filho_de_som._CONFERE_O_PAI, str(os.getpid())]
    assert Path(argv[7]).name == "sleep" and argv[8:] == ["30"]


def test_sem_o_involucro_o_filho_nasce_pelo_caminho_de_antes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(filho_de_som, "_o_involucro", lambda: None)
    argv, kw = _o_nascimento(monkeypatch)
    assert argv == ["sleep", "30"] and callable(kw["preexec_fn"])


def test_o_programa_que_nao_existe_segue_dando_o_erro_de_sempre() -> None:
    with pytest.raises(FileNotFoundError):
        lancar_filho(["hefesto-programa-que-nao-existe"])


def test_o_filho_cujo_pai_ja_nao_e_o_servico_nao_roda() -> None:
    setpriv, sh = filho_de_som._o_involucro() or ("", "")
    if not setpriv:
        pytest.skip("sem `setpriv` nesta máquina")
    feito = subprocess.run(
        [setpriv, "--pdeathsig", "KILL", sh, "-c", filho_de_som._CONFERE_O_PAI, "1", "true"],
        timeout=10, check=False)
    assert feito.returncode == 1


HDMI_S10 = "alsa_output.pci-0000_0a_00.1.hdmi-stereo"
FONE = "alsa_output.usb-Fone_De_Mentira-00.analog-stereo"
CABO = ("alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Wireless_"
        "Controller_HEFESTOaabbcc0000f1-00.HiFi__Speaker__sink")


RADIO = "hefesto_som_aabbcc0000ff"


class _Fluxo:
    def __init__(self, fonte: str) -> None:
        self.fonte = fonte
        self._r, self.w = os.pipe()
        os.set_blocking(self._r, False)
        self.parado = False

    @property
    def fd(self) -> int:
        return self._r

    def vivo(self) -> bool:
        return not self.parado

    def parar(self) -> None:
        if self.parado:
            return
        self.parado = True
        for fd in (self._r, self.w):
            with contextlib.suppress(OSError):
                os.close(fd)

    def picos(self, *valores: float) -> None:
        os.write(self.w, b"".join(struct.pack("<f", v) for v in valores))


class _Cena:
    def __init__(self, saida: str | None = HDMI_S10) -> None:
        self.saida = saida
        self.relogio = 100.0
        self.fluxos: list[_Fluxo] = []
        self.medidores: list[NivelDoMicrofone] = []
        self.perguntas: list[list[str]] = []
        self.bus = EventBus()
        self.publicados: list[dict[str, Any]] = []
        publicar = self.bus.publish

        def _espiar(topico: str, carga: Any) -> None:
            if topico == mod_s10.TOPICO:
                self.publicados.append(carga)
            publicar(topico, carga)

        self.bus.publish = _espiar  # type: ignore[method-assign,assignment]
        self.som = mod_s10.SomDoSistema(self.bus, novo_medidor=self._novo, runner=self._runner,
            agora=lambda: self.relogio)

    def _abrir(self, fonte: str, uniq: str) -> _Fluxo:
        assert uniq == mod_s10.CHAVE
        fluxo = _Fluxo(fonte)
        self.fluxos.append(fluxo)
        return fluxo

    def _novo(self) -> NivelDoMicrofone:
        medidor = NivelDoMicrofone(abrir=self._abrir, agora=lambda: self.relogio, automatico=False)
        self.medidores.append(medidor)
        return medidor

    def _runner(self, argv: list[str]) -> str | None:
        self.perguntas.append(list(argv))
        assert argv == ["pactl", "get-default-sink"]
        return None if self.saida is None else f"{self.saida}\n"

    def bombear(self) -> None:
        if self.som.medindo:
            self.medidores[-1].bombear(timeout_s=0.0)

    def volta(self, passo: float = mod_s10.PASSO_S) -> float:
        dormir = self.som.volta()
        self.bombear()
        self.relogio += passo
        return dormir

    def aberto(self) -> _Fluxo:
        vivos = [f for f in self.fluxos if not f.parado]
        assert len(vivos) == 1
        return vivos[0]


def _assinar(bus: EventBus) -> Any:
    return bus.subscribe(mod_s10.TOPICO)


def test_o_som_do_sistema_esta_na_lista_dos_subsistemas() -> None:
    nomes = [p.nome for p in SUBSYSTEM_REGISTRY]
    assert "som_do_sistema" in nomes
    assert nomes.index("luz_do_mic") < nomes.index("som_do_sistema")


def test_sem_assinante_nada_abre_e_nada_sai() -> None:
    b = _Cena()
    for _ in range(20):
        assert b.volta() == mod_s10.VIGIA_S
    assert b.medidores == [] and b.fluxos == [] and b.perguntas == []
    assert b.publicados == []
    assert b.bus.contagem_por_topico().get(mod_s10.TOPICO, 0) == 0


def test_com_assinante_sai_o_pico_a_cada_passo_de_0_a_1() -> None:
    b = _Cena()
    fila = _assinar(b.bus)
    assert b.volta() == mod_s10.PASSO_S
    fluxo = b.aberto()
    assert fluxo.fonte == f"{HDMI_S10}.monitor"
    for pico, esperado in ((0.5, 0.5), (-0.25, 0.25), (1.7, 1.0), (float("nan"), 0.0)):
        fluxo.picos(pico)
        b.bombear()
        assert b.volta() == mod_s10.PASSO_S
        assert b.publicados[-1]["nivel"] == esperado
    cargas = [fila.get_nowait() for _ in range(fila.qsize())]
    assert all(set(c) == {"t", "nivel"} for c in cargas)
    assert all(0.0 <= c["nivel"] <= 1.0 for c in cargas)
    assert [c["t"] for c in cargas] == sorted(c["t"] for c in cargas)


def test_o_ultimo_assinante_sai_e_o_medidor_fecha_com_um_zero() -> None:
    b = _Cena()
    um, outro = _assinar(b.bus), _assinar(b.bus)
    b.volta()
    b.aberto().picos(0.8)
    b.bombear()
    b.volta()
    assert b.publicados[-1]["nivel"] == 0.8
    b.bus.unsubscribe(mod_s10.TOPICO, um)
    b.aberto().picos(0.6)
    b.bombear()
    b.volta()
    assert b.publicados[-1]["nivel"] == 0.6 and b.som.medindo
    b.bus.unsubscribe(mod_s10.TOPICO, outro)
    antes = len(b.publicados)
    assert b.volta() == mod_s10.VIGIA_S
    assert not b.som.medindo
    assert all(f.parado for f in b.fluxos)
    assert b.publicados[antes:] == [{"t": b.publicados[-1]["t"], "nivel": 0.0}]
    b.volta()
    assert len(b.publicados) == antes + 1


def test_a_saida_que_muda_reabre_o_fluxo_na_fonte_nova() -> None:
    b = _Cena(saida=HDMI_S10)
    _assinar(b.bus)
    b.volta()
    velho = b.aberto()
    b.saida = FONE
    for _ in range(int(mod_s10.RELER_A_SAIDA_S / mod_s10.PASSO_S) + 1):
        b.volta()
    novo = b.aberto()
    assert velho.parado and novo is not velho
    assert novo.fonte == f"{FONE}.monitor"
    novo.picos(0.3)
    b.bombear()
    b.volta()
    assert b.publicados[-1]["nivel"] == 0.3


def test_a_saida_lida_pelo_dono_so_a_cada_dois_segundos() -> None:
    b = _Cena()
    _assinar(b.bus)
    for _ in range(int(4 * mod_s10.RELER_A_SAIDA_S / mod_s10.PASSO_S)):
        b.volta()
    assert 3 <= len(b.perguntas) <= 5


@pytest.mark.parametrize("resposta", [None, "", "@DEFAULT_SINK@"])
def test_sem_saida_padrao_sai_zero_e_nada_abre(resposta: str | None) -> None:
    b = _Cena(saida=resposta)
    _assinar(b.bus)
    for _ in range(5):
        assert b.volta() == mod_s10.PASSO_S
    assert b.fluxos == [] and b.medidores == []
    assert [c["nivel"] for c in b.publicados] == [0.0] * 5


def test_a_saida_que_some_fecha_o_fluxo_e_publica_zero() -> None:
    b = _Cena(saida=HDMI_S10)
    _assinar(b.bus)
    b.volta()
    fluxo = b.aberto()
    b.saida = None
    for _ in range(int(mod_s10.RELER_A_SAIDA_S / mod_s10.PASSO_S) + 1):
        b.volta()
    assert fluxo.parado and not b.som.medindo
    assert b.publicados[-1]["nivel"] == 0.0


def test_o_leitor_padrao_nao_pergunta_ao_servidor_por_conta_propria(
        monkeypatch: pytest.MonkeyPatch) -> None:

    def _proibido(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("o medidor perguntou ao servidor de som por conta própria")

    monkeypatch.setattr(subprocess, "Popen", _proibido)
    monkeypatch.setattr(subprocess, "run", _proibido)
    monkeypatch.setattr(subprocess, "check_output", _proibido)
    assert mod_s10._pelo_retrato(["pactl", "get-default-sink"]) is None
    bus = EventBus()
    abertos: list[Any] = []
    som = mod_s10.SomDoSistema(bus, novo_medidor=lambda: abertos.append(1))
    _assinar(bus)
    som.volta()
    assert abertos == []


def test_a_chave_sistema_nao_vira_marca_de_aparelho() -> None:
    argv = argv_do_medidor(f"{HDMI_S10}.monitor", mod_s10.CHAVE)
    assert not any("hefesto.controle" in a for a in argv)
    assert "--property=resample.peaks=true" in argv


@pytest.mark.parametrize(("saida", "controles", "modo"), [
    (HDMI_S10, 0, "dualsense"), (HDMI_S10, 4, "xbox"), (CABO, 1, "xbox"),
    (CABO, 4, "dualsense"), (RADIO, 0, "mouse"), (RADIO, 4, "xbox"),
])
def test_os_quatro_juntos_o_nivel_e_um_so_por_computador(saida: str, controles: int, modo: str,
        monkeypatch: pytest.MonkeyPatch) -> None:
    chamados: list[Any] = []

    def _laco(*a: Any, **_k: Any) -> bool:
        chamados.append(a)
        return True

    monkeypatch.setattr(af, "o_mix_fecha_laco", _laco)
    uniqs = [f"aa:bb:cc:00:00:f{n}" for n in range(controles)]
    daemon = _Daemon(uniqs, modo)
    b = _Cena(saida=saida)
    fila = _assinar(b.bus)
    daemon.bus = b.bus

    async def corrida() -> None:
        b.bus.bind_loop(asyncio.get_running_loop())
        tarefa = asyncio.create_task(mod_s10.som_do_sistema_loop(cast(Any, daemon), b.som))
        await asyncio.sleep(0.05)
        b.bombear()
        b.aberto().picos(0.5)
        b.bombear()
        await asyncio.sleep(mod_s10.PASSO_S * 2)
        daemon.parando = True
        await asyncio.wait_for(tarefa, timeout=2.0)

    asyncio.run(corrida())
    cargas = [fila.get_nowait() for _ in range(fila.qsize())]
    assert 0.5 in [c["nivel"] for c in cargas]
    assert b.fluxos[0].fonte == f"{saida}.monitor"
    assert all(f.parado for f in b.fluxos)
    assert chamados == []


class _Daemon:
    def __init__(self, uniqs: list[str], modo: str) -> None:
        self.controller = type("C", (), {"uniqs": uniqs, "modo": modo})()
        self.bus: Any = None
        self.parando = False
        self._tasks: list[Any] = []

    def _is_stopping(self) -> bool:
        return self.parando


def test_o_nivel_publicado_e_finito_e_de_0_a_1_seja_qual_for_o_pico() -> None:
    picos = (0.5, -0.25, 1.7, float("nan"), float("inf"), float("-inf"), True, "0.4", None, 2)
    assert [mod_s10.nivel_de(p) for p in picos] == [0.5, 0.25, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0]


NOS = tuple(f"/dev/hidraw{40 + i}" for i in range(4))
UNIQS = tuple(f"aabbcc00003{i}" for i in range(1, 5))


def _daemon_real(*, nativo: bool) -> Any:
    from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig

    daemon = Daemon(controller=FakeController(), config=DaemonConfig())
    daemon._native_mode = nativo
    assert daemon.is_native_mode() is nativo
    return daemon


class _Governador:
    def __init__(self) -> None:
        self.pedidos: list[tuple[str, str]] = []

    def pedir_vaga(self, uniq: str, tipo: str) -> Any:
        from hefesto_dualsense4unix.daemon.subsystems.governador_do_radio import (MOTIVO_CHEIO,
            Recusa)

        self.pedidos.append((uniq, tipo))
        return Recusa(uniq, "", tipo, MOTIVO_CHEIO)


@pytest.fixture
def sala(monkeypatch: pytest.MonkeyPatch) -> Any:
    m = Mesa(monkeypatch)
    yield m
    for ouvido in list(getattr(m.sub, "_ouvidos_do_radio", {}).values()):
        ouvido.descer()
    m.fechar()


def _voltas(sala: Mesa, n: int = 3) -> None:
    for _ in range(n):
        sala.volta()
        time.sleep(0.05)


@pytest.mark.parametrize("n", [1, 2, 3, 4], ids=["P1", "P1-P2", "P1-P3", "P1-P4"])
def test_no_nativo_o_fluxo_mudo_nao_sobe_ponte_nem_pede_vaga(sala: Mesa, n: int) -> None:
    quem = MESA[:n]
    sala.sub._daemon = _daemon_real(nativo=True)
    governador = _Governador()
    sala.sub.governador = governador
    sala.abrir_a_sala(*quem)
    _voltas(sala)
    assert governador.pedidos == []
    assert sala.sub._pontes == {}
    assert sala.canos == []


def test_no_nativo_a_ponte_sobe_quando_o_jogo_toca_e_so_a_de_quem_toca(sala: Mesa) -> None:
    sala.sub._daemon = _daemon_real(nativo=True)
    sala.abrir_a_sala(*MESA)
    _voltas(sala, 2)
    assert sala.sub._pontes == {}
    sala.fonte(no_do(MESA[1])).quadro = MOTOR
    sala.fonte(af.nome_do_sink(MESA[2])).quadro = VOZ
    sala.esperar(no_do(MESA[1]), True)
    sala.esperar(af.nome_do_sink(MESA[2]), True)
    _voltas(sala, 2)
    assert sorted(sala.sub._pontes) == sorted([MESA[1], MESA[2]])
    sala.esperar_o_fio(MESA[1], som=False, haptica=True)
    sala.esperar_o_fio(MESA[2], som=True, haptica=False)


def test_no_nativo_quem_tem_ponte_nao_tem_ouvido_e_o_fluxo_fechado_solta_o_ouvido(sala: Mesa) -> None:
    sala.sub._daemon = _daemon_real(nativo=True)
    sala.abrir_a_sala(MESA[0], MESA[1])
    _voltas(sala, 2)
    ouvidos = dict(sala.sub._ouvidos_do_radio)
    assert ouvidos
    assert all(o.vivo for o in ouvidos.values())
    sala.fonte(no_do(MESA[0])).quadro = MOTOR
    sala.esperar(no_do(MESA[0]), True)
    for _ in range(20):
        sala.volta()
        if MESA[0] in sala.sub._pontes:
            break
        time.sleep(0.05)
    assert MESA[0] in sala.sub._pontes
    assert not [n for n, o in sala.sub._ouvidos_do_radio.items() if o.uniq == MESA[0]]
    sala.servidor.calar(FORJA)
    _voltas(sala, 2)
    assert dict(sala.sub._ouvidos_do_radio) == {}
    for ouvido in ouvidos.values():
        assert not ouvido.vivo


ORDENS = ((0,), (2, 0), (3, 1, 0), (1, 3, 0, 2))


def _ate_subir(sala: Mesa, uniq: str) -> None:
    for _ in range(40):
        sala.volta()
        if uniq in sala.sub._pontes:
            return
        time.sleep(0.05)
    raise AssertionError(f"a ponte de {uniq} não subiu com o sinal")


@pytest.mark.parametrize("ordem", ORDENS, ids=["P1", "P3-P1", "P4-P2-P1", "P2-P4-P1-P3"])
def test_fora_do_nativo_o_fluxo_que_abre_e_fecha_mudo_nao_faz_a_ponte_subir_e_cair_em_laco(sala: Mesa, ordem: tuple[int, ...]) -> None:
    sala.sub._daemon = _daemon_real(nativo=False)
    quem = [MESA[i] for i in ordem]
    for _ in range(5):
        sala.abrir_a_sala(*quem)
        _voltas(sala, 1)
        sala.servidor.calar(FORJA)
        _voltas(sala, 1)
    assert len(sala.canos) == len(quem)
    sala.abrir_a_sala(*quem)
    _voltas(sala, 1)
    assert sala.sub._pontes == {}
    alvo = quem[-1]
    sala.fonte(af.nome_do_sink(alvo)).quadro = VOZ
    sala.esperar(af.nome_do_sink(alvo), True)
    _ate_subir(sala, alvo)
    sala.esperar_o_fio(alvo, som=True, haptica=False)
    assert sorted(sala.sub._pontes) == [alvo]
    sala.fonte(af.nome_do_sink(alvo)).quadro = None
    sala.servidor.calar(FORJA)
    _voltas(sala, 1)
    sala.abrir_a_sala(*quem)
    _voltas(sala, 1)
    assert sorted(sala.sub._pontes) == [alvo]


@pytest.mark.parametrize("nativo", [False, True], ids=["fora-do-nativo", "nativo"])
@pytest.mark.parametrize("ordem", ORDENS[1:], ids=["P3-P1", "P4-P2-P1", "P2-P4-P1-P3"])
def test_o_tocador_do_proprio_hefesto_vivo_sem_sinal_no_no_nao_sobe_a_ponte_e_com_sinal_sobe(sala: Mesa, ordem: tuple[int, ...], nativo: bool) -> None:
    sala.sub._daemon = _daemon_real(nativo=False)
    quem = [MESA[i] for i in ordem]
    sala.abrir_a_sala(*quem)
    _voltas(sala, 1)
    sala.servidor.calar(FORJA)
    _voltas(sala, 1)
    assert sala.sub._pontes == {}
    sala.sub._daemon = _daemon_real(nativo=nativo)
    alvo = quem[0]
    marca = sala.sub._aparelho_de[alvo]
    sala.sub._tocadores = MappingProxyType({marca: SimpleNamespace(
        vivo=True, dono=alvo, nivel=(0, 0), parar=lambda: None)})
    for _ in range(3):
        sala.abrir_a_sala(*quem)
        _voltas(sala, 1)
        assert sala.sub._pontes == {}
        sala.servidor.calar(FORJA)
        _voltas(sala, 1)
    sala.abrir_a_sala(*quem)
    _voltas(sala, 2)
    sala.fonte(no_do(alvo)).quadro = MOTOR
    sala.esperar(no_do(alvo), True)
    _ate_subir(sala, alvo)
    assert sorted(sala.sub._pontes) == [alvo]


@pytest.mark.parametrize("nativo", [False, True])
@pytest.mark.parametrize("ordem", ORDENS[1:])
def test_a_saida_escolhida_tem_ponte_antes_do_primeiro_som_e_so_ela(sala: Mesa, ordem: Any, nativo: bool, monkeypatch: Any) -> None:
    sub = sala.sub
    sub._daemon = _daemon_real(nativo=nativo)
    tetos = {"radio": 4}
    sub.governador = SimpleNamespace(tetos=lambda: tetos, pedir_vaga=lambda u, t: Vaga(u, "radio", t))
    for alvo in (MESA[i] for i in ordem):
        no = af.nome_do_sink(alvo)
        sub._pc_inteiro_no_controle = frozenset({mod._uniq_de_perfil(alvo)})
        _voltas(sala, 1)
        assert sub._pontes == {}
        sala.servidor._indice(no)
        _voltas(sala, 2)
        assert list(sub._pontes) == [alvo]
        sala.esperar_o_fio(alvo, som=False, haptica=False, prazo_s=0.2)
    assert not sub._caiu_vazia
    sala.fonte(no).quadro = VOZ
    sala.esperar_o_fio(alvo, som=True, haptica=False)
    sala.fonte(no).quadro = None
    sala.servidor.tocar(no_do(alvo), FORJA)
    _voltas(sala, 1)
    assert sub._modo_da_ponte == {alvo: "haptica"}
    sala.servidor.calar(FORJA)
    _voltas(sala, 1)
    assert (sub._modo_da_ponte[alvo], sub._endpoint_da_ponte[alvo]) == ("som", "")
    ger = sub._gerenciador = sub._gerenciador_de_nos()
    no = ger._nos[alvo] = SimpleNamespace(descricao="")
    monkeypatch.setattr(af, "descricao_do_alto_falante", lambda _u: _alto(1))
    for ha, jogo, n, de_pe in ((0, 0, 2, [alvo]), (31, 0, 2, []), (0, 0, 2, []),
            (0, 0, 1, [alvo]), (31, 1, 2, [alvo]), (31, 0, 2, [])):
        no.descricao = _alto(n)
        sub._calada_desde = {alvo: sub._relogio() - ha}
        sub._ha_jogo_aberto = lambda x=jogo: x
        _voltas(sala, 1)
        assert list(sub._pontes) == de_pe
        sub._fim_da_volta = sub._relogio()
        nome = sub._calada_desde.get(alvo, 0) + mod.SILENCIO_ANTES_DO_NOME_S
        assert (sub._proximo_prazo(ger) == nome) is (de_pe == [alvo] and n > 1 > ha)
    sub._ponte_recusada[alvo] = sub._relogio()
    _voltas(sala, 1)
    assert sub._pontes == {} and sub._proximo_prazo(ger) < sub._relogio() + 9
    sub._ponte_recusada[alvo] -= 3
    _voltas(sala, 1)
    assert list(sub._pontes) == [alvo]
    sub._esperando_vaga = frozenset({(P1, "som")})
    _voltas(sala, 1)
    assert sub._pontes == {}
    tetos["radio"] = 3
    _voltas(sala, 1)
    assert sub._pontes == {}


def test_a_ponte_derrubada_no_meio_da_leitura_diz_que_desceu_e_a_fonte_seca_diz_que_secou(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(af, "a_ponte_do_radio_pode_subir", lambda: (True, ""))

    def _saida(derrubar: bool) -> str:
        leituras = [0]
        ponte: Any = None

        def _fonte(quantos: int) -> bytes:
            leituras[0] += 1
            if leituras[0] < 3:
                return bytes(quantos)
            if derrubar:
                ponte._parar.set()
            return b""

        leitura, escrita = os.pipe()
        ponte = af.PonteDeSomPorRadio(uniq=MESA[0], abrir_hidraw=lambda: escrita,
            fonte_de_pcm=_fonte)
        with capture_logs() as registros:
            assert ponte.subir()
            ponte._thread.join(timeout=5.0)
        os.close(leitura)
        saidas = [r for r in registros if r.get("event") == "som_radio_ponte_saiu"]
        assert len(saidas) == 1 and ponte._bomba.uniq == MESA[0]
        assert ponte.levou_algo() is False
        return str(saidas[0]["por_que"])

    assert _saida(derrubar=True) == "a ponte desceu"
    assert _saida(derrubar=False) == "a fonte do som secou"


def _vigiar(daemon: Any, *agoras: float) -> list[dict[str, Any]]:
    async def _roteiro() -> list[dict[str, Any]]:
        with capture_logs() as registros:
            for agora in agoras:
                await conn.vigiar_o_sequestro(daemon, agora=agora)
        return registros

    return asyncio.run(_roteiro())


@pytest.mark.parametrize("n", [1, 4], ids=["P1", "P1-P4"])
def test_no_nativo_a_barra_do_jogo_nao_e_reescrita(n: int) -> None:
    mesa = _Mesa()
    for no in NOS[:n]:
        mesa.abertos.add(no)
        mesa.segurar(no, JOGO)
    controle = _Controle(dict(zip(UNIQS[:n], NOS[:n], strict=True)))
    daemon = _daemon(controle, mesa, nativo=True)
    registros = _vigiar(daemon, *(0.5 * i for i in range(30)))
    assert controle.reescritos == []
    eventos = {r["event"] for r in registros}
    assert not eventos & {"sequestro_reescrito", "sequestro_segue"}
    assert mesa.sondas == 0
    assert ec.PASSO_DA_VIGIA_S < conn.RECONNECT_HOTPLUG_POLL_INTERVAL_SEC
    assert conn.vigia_do_sequestro_de(daemon).vigilante is False


def test_ao_entrar_no_nativo_a_reescrita_para_na_hora_e_volta_ao_sair() -> None:
    mesa = _Mesa()
    mesa.abertos.add(NOS[0])
    mesa.segurar(NOS[0], JOGO)
    controle = _Controle({UNIQS[0]: NOS[0]})
    nativo = [False]
    daemon = _daemon(controle, mesa, nativo=False)
    daemon.is_native_mode = lambda: nativo[0]
    _vigiar(daemon, 0.0, 1.0)
    fora = len(controle.reescritos)
    assert fora >= 1
    nativo[0] = True
    registros = _vigiar(daemon, 2.0, 3.0, 4.0, 5.0)
    assert len(controle.reescritos) == fora
    assert "sequestro_encerrado" in {r["event"] for r in registros}
    nativo[0] = False
    _vigiar(daemon, 6.0, 7.0)
    assert len(controle.reescritos) > fora


def test_no_nativo_quem_espera_a_vaga_com_som_segue_com_o_mesmo_ouvido(sala: Mesa) -> None:
    sala.sub._daemon = _daemon_real(nativo=True)
    governador = _Governador()
    sala.sub.governador = governador
    sala.abrir_a_sala(MESA[0])
    _voltas(sala, 2)
    ouvido = sala.sub._ouvidos_do_radio.get(no_do(MESA[0]))
    assert ouvido is not None and ouvido.vivo
    sala.fonte(no_do(MESA[0])).quadro = MOTOR
    sala.esperar(no_do(MESA[0]), True)
    fim = time.monotonic() + 2.0
    while time.monotonic() < fim:
        _voltas(sala, 1)
        assert sala.sub._ouvidos_do_radio.get(no_do(MESA[0])) is ouvido
    assert ouvido.vivo
    assert [u for u, _ in governador.pedidos] and {u for u, _ in governador.pedidos} == {MESA[0]}
    assert sala.sub._pontes == {}


def test_o_ouvido_do_no_pede_o_monitor_com_os_canais_do_no(monkeypatch: pytest.MonkeyPatch) -> None:
    pedidos: list[dict[str, Any]] = []

    def _monitor(no: str, **kw: Any) -> tuple[Any, Any, str]:
        pedidos.append({"no": no, **kw})
        return None, None, "dublê"

    monkeypatch.setattr(af, "fonte_do_monitor_do_no", _monitor)
    assert not af.OuvidoDoNo(no="som", uniq=UNIQS[0], canais=af.CANAIS_DO_ENCODER,
        papel="ouvido-som").subir()
    assert not af.OuvidoDaPlaca(placa="placa", uniq=UNIQS[0]).subir()
    assert [(p["no"], p["canais"], p["papel"]) for p in pedidos] == [
        ("som", af.CANAIS_DO_ENCODER, "ouvido-som"), ("placa", af.CANAIS_DA_HAPTICA, "placa")]


def test_o_ouvido_sem_fonte_espera_o_recuo_antes_de_abrir_outro_gravador(monkeypatch: pytest.MonkeyPatch) -> None:

    pedidos: list[str] = []

    def _monitor(no: str, **_kw: Any) -> tuple[Any, Any, str]:
        pedidos.append(no)
        return None, None, "dublê"

    relogio = {"agora": 100.0}
    monkeypatch.setattr(af, "fonte_do_monitor_do_no", _monitor)
    monkeypatch.setattr(mod, "time", SimpleNamespace(monotonic=lambda: relogio["agora"]))
    saida = mod.AltoFalanteSubsystem()
    escutar = {
        f"no-{i}": (uniq, af.CANAIS_DO_ENCODER, "ouvido-som") for i, uniq in enumerate(UNIQS[:4])}

    for passo in range(5):
        relogio["agora"] = 100.0 + passo * 0.5
        saida._casar_os_ouvidos_do_radio(escutar)
    assert sorted(pedidos) == sorted(escutar)

    relogio["agora"] = 100.0 + mod.RECUO_DO_OUVIDO_SEM_FONTE_S
    saida._casar_os_ouvidos_do_radio(escutar)
    assert len(pedidos) == 8

    outro = dict(escutar)
    outro["no-0"] = (UNIQS[1], af.CANAIS_DO_ENCODER, "ouvido-som")
    saida._casar_os_ouvidos_do_radio(outro)
    assert pedidos[8:] == ["no-0"]
    assert dict(saida._ouvidos_do_radio) == {}


_P1, _P2, _P3, _P4 = (f"aa:bb:cc:5e:a3:c{n}" for n in (1, 2, 3, 4))


_QUINTO = "aa:bb:cc:5e:a3:c5"
_MESA = (_P1, _P2, _P3, _P4)
_TRANSPORTE = {_P1: "usb", _P2: "usb", _P3: "bt", _P4: "bt"}


class _ControleS12:
    def __init__(self, uniq: str) -> None:
        self.uniq = uniq
        self.transporte = _TRANSPORTE.get(uniq, "usb")


class _Servidor:
    def __init__(self) -> None:
        self.modulos: dict[str, tuple[str, str]] = {"1": ("libpipewire-module-rt", "")}
        self._proximo = 40
        self.mudo = False
        self.teimoso: set[str] = set()
        self.pedidos: list[list[str]] = []

    def __call__(self, argv: list[str]) -> str | None:
        self.pedidos.append(list(argv))
        if argv[:4] == ["pactl", "list", "short", "modules"]:
            if self.mudo:
                return None
            return "\n".join(f"{i}\t{m}\t{a}\t" for i, (m, a) in self.modulos.items())
        if self.mudo:
            return None
        if argv[:2] == ["pactl", "load-module"]:
            return self.carregar(argv[2], " ".join(argv[3:]))
        if argv[:2] == ["pactl", "unload-module"]:
            if argv[2] in self.teimoso:
                self.teimoso.discard(argv[2])
                return None
            return "" if self.modulos.pop(argv[2], None) is not None else None
        return ""

    def carregar(self, modulo: str, argumentos: str) -> str:
        self._proximo += 1
        self.modulos[str(self._proximo)] = (modulo, argumentos)
        return f"{self._proximo}\n"

    def sinks_do_som(self) -> list[str]:
        return sorted(a.split("sink_name=")[1].split()[0] for m,
            a in self.modulos.values() if m == "module-null-sink" and "sink_name=hefesto_som_" in a)

    def loopbacks(self) -> list[str]:
        return sorted(a for m, a in self.modulos.values() if m == "module-loopback")

    def dos_outros(self) -> int:
        return sum(1 for m, a in self.modulos.values() if "hefesto" not in a.lower())

    def do_hefesto(self) -> list[str]:
        return sorted(i for i,
            (m, a) in self.modulos.items() if "hefesto_som_" in a or "HEFESTO" in a)

    def id_do_sink(self, nome: str) -> str:
        (achado,) = [
            i for i, (m, a) in self.modulos.items()
            if m == "module-null-sink" and f"sink_name={nome} " in a + " "
        ]
        return achado

    def por_fora(self, module_id: str) -> None:
        del self.modulos[module_id]


@pytest.fixture
def a_caixa_nao_sobe(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(af.CaixaQueSeparaNoCabo, "subir", lambda _caixa: False)


@pytest.fixture
def ger(servidor: _Servidor) -> Any:
    return _gerenciador(servidor, mesa=True)


@pytest.fixture
def servidor(monkeypatch: pytest.MonkeyPatch) -> _Servidor:
    srv = _Servidor()
    monkeypatch.setattr(af, "_o_servidor_atende", lambda *_a, **_k: True)
    monkeypatch.setattr(af, "rodar_pactl", srv)
    monkeypatch.setattr(eh, "rodar_pactl", srv)
    return srv


def _rota(uniq: str) -> af.RotaDoNo:
    if _TRANSPORTE.get(uniq, "usb") == "usb":
        return af.RotaDoNo(tem_rota=True, sink=f"alsa_output.placa-{uniq[-1]}", por_onde="cabo",
            fonte=af.FONTE_PADRAO)
    return af.RotaDoNo(tem_rota=True, sink="", por_onde="radio", fonte=af.FONTE_MIX,
        monitor_do_mix="alsa_output.pci-0000_0c_00.4.analog-stereo.monitor")


def _no(servidor: _Servidor, uniq: str) -> af.SinkVirtualPipeWire:
    return af.SinkVirtualPipeWire(uniq=uniq, runner=servidor, rota=_rota(uniq))


def _gerenciador(servidor: _Servidor, *, mesa: bool = False) -> mod.GerenciadorDeNosDeSom:
    ger = mod.GerenciadorDeNosDeSom(fabrica=lambda uniq: _no(servidor, uniq), runner=servidor)
    if mesa:
        ger.reconciliar(_mesa())
    return ger


def _mesa() -> list[Any]:
    return [_ControleS12(u) for u in _MESA]


def _nomes(*uniqs: str) -> list[str]:
    return sorted(af.nome_do_sink(u) for u in uniqs)


@_CAIXA_PARADA
def test_o_no_que_sumiu_por_fora_sobe_de_novo_no_iniciar(servidor: _Servidor) -> None:
    no = _no(servidor, _P1)
    assert no.iniciar()
    velho = no.module_id
    servidor.por_fora(servidor.id_do_sink(no.nome))
    assert no.iniciar()
    assert no.module_id != velho
    assert servidor.sinks_do_som() == _nomes(_P1)
    assert len(servidor.loopbacks()) == 1


@_CAIXA_PARADA
def test_a_volta_do_daemon_ergue_os_quatro_que_foram_tirados_por_fora(servidor: _Servidor, ger: Any) -> None:
    assert servidor.sinks_do_som() == _nomes(*_MESA)
    for uniq in (_P1, _P3):
        servidor.por_fora(servidor.id_do_sink(af.nome_do_sink(uniq)))
    ger.reconciliar(_mesa())
    assert servidor.sinks_do_som() == _nomes(*_MESA)
    assert sorted(ger.nos) == sorted(_MESA)
    assert len(servidor.loopbacks()) == 4


@_CAIXA_PARADA
def test_servidor_que_nao_responde_nao_derruba_nenhum_no(servidor: _Servidor, ger: Any) -> None:
    antes = sorted(servidor.modulos)
    servidor.mudo = True
    servidor.pedidos.clear()
    ger.reconciliar(_mesa())
    assert sorted(ger.nos) == sorted(_MESA)
    assert not [p for p in servidor.pedidos if p[1:2] == ["unload-module"]]
    servidor.mudo = False
    assert sorted(servidor.modulos) == antes


@_CAIXA_PARADA
def test_resposta_sem_nenhum_modulo_tambem_e_nao_sei(servidor: _Servidor, ger: Any) -> None:
    antes = sorted(servidor.modulos)
    ger_runner = ger._runner

    def calado(argv: list[str]) -> str | None:
        return "" if argv[:4] == ["pactl", "list", "short", "modules"] else servidor(argv)

    ger._runner = calado
    ger.reconciliar(_mesa())
    assert sorted(servidor.modulos) == antes
    ger._runner = ger_runner


def _haptica_de_pe(servidor: _Servidor) -> Any:
    ancora = eh.ancora_da_interface(porta.dar_porta(_P1, 1))
    endpoint = eh.EndpointDeHaptica(uniq=_P1, ancora=ancora, runner=servidor)
    assert endpoint.iniciar()
    return endpoint


@_CAIXA_PARADA
def test_o_endpoint_da_haptica_que_sumiu_por_fora_sobe_de_novo(servidor: _Servidor) -> None:
    endpoint = _haptica_de_pe(servidor)
    velho = endpoint.module_id
    assert endpoint.no_ar() is True
    servidor.por_fora(velho or "")
    assert endpoint.no_ar() is False
    assert endpoint.iniciar()
    assert endpoint.module_id != velho
    de_pe = eh.endpoints_de_pe(servidor)
    assert [len(v) for v in de_pe.values()] == [1]


@_CAIXA_PARADA
def test_o_endpoint_com_o_servidor_mudo_segue_de_pe(servidor: _Servidor) -> None:
    endpoint = _haptica_de_pe(servidor)
    servidor.mudo = True
    assert endpoint.no_ar() is None
    assert endpoint.iniciar()


@_CAIXA_PARADA
def test_o_start_derruba_o_que_o_daemon_anterior_deixou_e_nao_duplica(servidor: _Servidor) -> None:
    velho = mod.GerenciadorDeNosDeSom(fabrica=lambda u: _no(servidor, u), runner=servidor)
    velho.reconciliar([*_mesa(), _ControleS12(_QUINTO)])
    assert len(servidor.sinks_do_som()) == 5
    antes = set(servidor.do_hefesto())

    novo = _gerenciador(servidor)
    novo.reconciliar(_mesa())

    assert servidor.sinks_do_som() == _nomes(*_MESA)
    assert len(servidor.loopbacks()) == 4
    assert not (antes & set(servidor.modulos))


@_CAIXA_PARADA
def test_o_no_novo_nao_carrega_ao_lado_do_que_o_daemon_velho_deixou(servidor: _Servidor) -> None:
    primeiro = _no(servidor, _P2)
    assert primeiro.iniciar()
    segundo = _no(servidor, _P2)
    assert segundo.iniciar()
    assert servidor.sinks_do_som() == _nomes(_P2)
    assert len(servidor.loopbacks()) == 1


@_CAIXA_PARADA
def test_o_endpoint_do_daemon_anterior_e_adotado_e_nao_duplicado(servidor: _Servidor) -> None:
    ancora = eh.ancora_da_interface(porta.dar_porta(_P2, 2))
    assert ancora is not None
    assert eh.EndpointDeHaptica(uniq=_P2, ancora=ancora, runner=servidor).iniciar()
    depois = eh.EndpointDeHaptica(uniq=_P2, ancora=ancora, runner=servidor)
    assert depois.iniciar()
    assert [len(v) for v in eh.endpoints_de_pe(servidor).values()] == [1]


@_CAIXA_PARADA
def test_o_stop_deixa_o_servidor_sem_no_de_som_nem_rota(servidor: _Servidor, ger: Any) -> None:
    assert servidor.sinks_do_som() and servidor.loopbacks()
    ger.parar()
    assert servidor.sinks_do_som() == []
    assert servidor.loopbacks() == []
    assert servidor.do_hefesto() == []


@_CAIXA_PARADA
def test_o_stop_confere_e_derruba_o_que_o_primeiro_unload_nao_levou(servidor: _Servidor, ger: Any) -> None:
    servidor.teimoso.update({servidor.id_do_sink(af.nome_do_sink(u)) for u in _MESA[:2]})
    servidor.teimoso.update(i for i, (m, a) in servidor.modulos.items() if m == "module-loopback")
    ger.parar()
    assert servidor.do_hefesto() == []


@_CAIXA_PARADA
def test_o_parar_do_no_confere_que_o_modulo_saiu(servidor: _Servidor) -> None:
    no = _no(servidor, _P3)
    assert no.iniciar()
    servidor.teimoso.add(servidor.id_do_sink(no.nome))
    servidor.teimoso.update(i for i, (m, _a) in servidor.modulos.items() if m == "module-loopback")
    no.parar()
    assert servidor.do_hefesto() == []


@_CAIXA_PARADA
def test_o_stop_derruba_o_no_que_so_o_servidor_conhece(servidor: _Servidor, ger: Any) -> None:
    por_estourar = ger.nos[_P1]

    def estoura() -> None:
        raise RuntimeError("parar() estourou")

    por_estourar.parar = estoura  # type: ignore[method-assign]
    ger.parar()
    assert servidor.sinks_do_som() == []
    assert servidor.loopbacks() == []


@_CAIXA_PARADA
def test_o_stop_nao_toca_modulo_de_outro_dono(servidor: _Servidor) -> None:
    servidor.carregar("module-null-sink", "sink_name=sink_de_outra_gente format=s16le")
    servidor.carregar("module-loopback", "source=outra.monitor sink=outra_saida")
    ger = _gerenciador(servidor, mesa=True)
    ger.parar()
    assert servidor.dos_outros() == 3


class ServidorComFluxos(ServidorDeSomDeMentira):
    def __init__(self) -> None:
        super().__init__()
        self.padrao = _HDMI
        self.fluxos: dict[str, str] = {}
        self.trocas_do_padrao: list[list[str]] = []
        self.chamadas: list[list[str]] = []

    def abrir_o_jogo(self, nome: str, no: str) -> None:
        self.fluxos[nome] = no

    def __call__(self, argv: list[str]) -> str | None:
        self.chamadas.append(list(argv))
        if argv[:2] == ["pactl", "unload-module"]:
            args = self.modulos.get(argv[2], ())
            if args and args[0] == "module-null-sink":
                nome = next(a for a in args if a.startswith("sink_name=")).split("=", 1)[1]
                for jogo, destino in list(self.fluxos.items()):
                    if destino == nome:
                        self.fluxos[jogo] = self.padrao
            return super().__call__(argv)
        if argv[:4] == ["pactl", "list", "short", "modules"]:
            linhas = ["1\tmodule-native-protocol-unix\t"]
            linhas += [f"{ident}\t{args[0]}\t{' '.join(args[1:])}" for ident,
                args in self.modulos.items()]
            return "\n".join(linhas) + "\n"
        if argv[:2] == ["pactl", "set-default-sink"]:
            self.trocas_do_padrao.append(argv)
            self.padrao = argv[2]
            return ""
        if "get-default-sink" in argv:
            return f"{self.padrao}\n"
        return super().__call__(argv)

    def no_do(self, jogo: str) -> str:
        return self.fluxos[jogo]

    def laco_para(self, no: str) -> list[tuple[str, str]]:
        return [(s, d) for s, d in self.lacos() if s == f"{no}.monitor" or d == no]


_ASSENTO = {_UNIQ_P1: 1, _UNIQ_P2: 2, _UNIQ_P3: 3, _UNIQ_P4: 4}


@pytest.fixture
def a_caixa_nao_sobe_s13(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(af.CaixaQueSeparaNoCabo, "subir", lambda _caixa: False)


@pytest.fixture
def servidor_s13(monkeypatch: pytest.MonkeyPatch) -> ServidorComFluxos:
    falso = ServidorComFluxos()
    monkeypatch.setattr(af, "_rodar", falso)
    anterior = bt.registrar_numerador_de_assento(lambda u: _ASSENTO.get(u))
    yield falso
    bt.registrar_numerador_de_assento(anterior)


@pytest.fixture
def usb_do_ensaio(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(usb_pai, "usb_pai_por_uniq", lambda uniqs,
        **_: {u: {_UNIQ_P1: _USB_P1, _UNIQ_P2: _USB_P2}.get(u, "") for u in uniqs})
    monkeypatch.setattr(usb_pai, "usb_pai_por_no", lambda mapa,
        **_: {_SINK_P1: _USB_P1, _SINK_P2: _USB_P2})


def _cabo(uniq: str) -> ControleNaLista:
    return ControleNaLista(uniq=uniq, caminho="/dev/hidraw-de-mentira", transporte="cabo")


def _radio(uniq: str) -> ControleNaLista:
    return ControleNaLista(uniq=uniq, caminho="/dev/hidraw-de-mentira", transporte="rádio")


def _ponte_de_pe(_uniq: str) -> Any:
    return lambda: True


def _gerenciador_s13(*controles: Any, fonte: str = af.FONTE_SFX) -> GerenciadorDeNosDeSom:
    ger = GerenciadorDeNosDeSom(ponte_do_radio_por_controle=_ponte_de_pe,
        fonte_por_controle=lambda _u: fonte)
    if controles:
        ger.reconciliar(list(controles))
    return ger


def _id_do_no(servidor_s13: ServidorComFluxos, uniq: str = _UNIQ_P1) -> str:
    achados = [i for i, n in servidor_s13.nos().items() if n == af.nome_do_sink(uniq)]
    assert len(achados) == 1
    return achados[0]


@_MESA_S13
def test_o_controle_sai_e_volta_pelo_radio_e_o_no_e_o_mesmo(servidor_s13: ServidorComFluxos) -> None:
    ger = _gerenciador_s13(_cabo(_UNIQ_P1))
    nome = af.nome_do_sink(_UNIQ_P1)
    id_x = _id_do_no(servidor_s13)
    servidor_s13.abrir_o_jogo("jogo", nome)
    assert servidor_s13.laco_para(nome) == [(f"{nome}.monitor", _SINK_P1)]

    ger.reconciliar([])
    assert _id_do_no(servidor_s13) == id_x
    assert servidor_s13.no_do("jogo") == nome
    assert servidor_s13.laco_para(nome) == []

    ger.reconciliar([_radio(_UNIQ_P1)])
    assert _id_do_no(servidor_s13) == id_x
    assert servidor_s13.no_do("jogo") == nome
    rota = ger.nos[_UNIQ_P1].rota
    assert rota.tem_rota and rota.por_onde == af.POR_RADIO
    assert servidor_s13.trocas_do_padrao == []
    assert servidor_s13.padrao == _HDMI


@_MESA_S13
def test_o_controle_sai_e_volta_pelo_cabo_e_a_rota_volta_no_mesmo_no(servidor_s13: ServidorComFluxos) -> None:
    ger = _gerenciador_s13(_cabo(_UNIQ_P1))
    nome = af.nome_do_sink(_UNIQ_P1)
    id_x = _id_do_no(servidor_s13)
    servidor_s13.abrir_o_jogo("jogo", nome)

    ger.reconciliar([])
    ger.reconciliar([])
    assert servidor_s13.laco_para(nome) == []
    ger.reconciliar([_cabo(_UNIQ_P1)])

    assert _id_do_no(servidor_s13) == id_x
    assert servidor_s13.no_do("jogo") == nome
    assert servidor_s13.laco_para(nome) == [(f"{nome}.monitor", _SINK_P1)]
    assert servidor_s13.trocas_do_padrao == []


@_MESA_S13
def test_o_no_ausente_diz_que_nao_tem_para_onde_ir(servidor_s13: ServidorComFluxos) -> None:
    ger = _gerenciador_s13(_cabo(_UNIQ_P1), _radio(_UNIQ_P2))
    ger.reconciliar([])

    no_cabo, no_radio = ger.nos[_UNIQ_P1], ger.nos[_UNIQ_P2]
    assert not no_cabo.rota.tem_rota
    assert no_cabo.rota.motivo == af.MOTIVO_NO_SEM_PLACA_NO_CABO
    assert not no_radio.rota.tem_rota
    assert no_radio.rota.motivo in (af.MOTIVO_NO_SEM_PONTE_NO_RADIO, af.MOTIVO_NO_SEM_SABER_MONTAR)


@_MESA_S13
def test_o_mix_do_pc_tambem_desce_com_o_controle_e_o_no_fica(servidor_s13: ServidorComFluxos) -> None:
    ger = _gerenciador_s13(fonte=af.FONTE_MIX)
    ger.reconciliar([_cabo(_UNIQ_P1)])
    nome = af.nome_do_sink(_UNIQ_P1)
    id_x = _id_do_no(servidor_s13)
    assert (f"{_HDMI}.monitor", nome) in servidor_s13.laco_para(nome)

    ger.reconciliar([])
    assert servidor_s13.laco_para(nome) == []
    assert _id_do_no(servidor_s13) == id_x

    ger.reconciliar([_cabo(_UNIQ_P1)])
    assert _id_do_no(servidor_s13) == id_x
    assert (f"{_HDMI}.monitor", nome) in servidor_s13.laco_para(nome)
    assert servidor_s13.trocas_do_padrao == []


@_MESA_S13
def test_os_quatro_de_pe_um_sai_e_volta_e_os_outros_tres_ficam_intactos(servidor_s13: ServidorComFluxos) -> None:
    ger = _gerenciador_s13()
    todos = [_UNIQ_P1, _UNIQ_P2, _UNIQ_P3, _UNIQ_P4]
    ger.reconciliar([_cabo(_UNIQ_P1), _cabo(_UNIQ_P2), _radio(_UNIQ_P3), _radio(_UNIQ_P4)])
    antes = {u: _id_do_no(servidor_s13, u) for u in todos}
    lacos_antes = {u: servidor_s13.laco_para(af.nome_do_sink(u)) for u in todos}

    ger.reconciliar([_cabo(_UNIQ_P1), _radio(_UNIQ_P3), _radio(_UNIQ_P4)])
    assert {u: _id_do_no(servidor_s13, u) for u in todos} == antes
    for u in (_UNIQ_P1, _UNIQ_P3, _UNIQ_P4):
        assert servidor_s13.laco_para(af.nome_do_sink(u)) == lacos_antes[u]
    assert servidor_s13.laco_para(af.nome_do_sink(_UNIQ_P2)) == []
    assert ger.nos[_UNIQ_P3].rota.tem_rota and ger.nos[_UNIQ_P1].rota.tem_rota

    ger.reconciliar([_cabo(_UNIQ_P1), _cabo(_UNIQ_P2), _radio(_UNIQ_P3), _radio(_UNIQ_P4)])
    assert {u: _id_do_no(servidor_s13, u) for u in todos} == antes
    assert {u: servidor_s13.laco_para(af.nome_do_sink(u)) for u in todos} == lacos_antes


@_MESA_S13
def test_controle_que_nunca_entrou_nao_ganha_no(servidor_s13: ServidorComFluxos) -> None:
    ger = _gerenciador_s13(_cabo(_UNIQ_P1))
    ger.reconciliar([])
    ger.reconciliar([_cabo(_UNIQ_P1)])
    assert set(servidor_s13.nos().values()) == {af.nome_do_sink(_UNIQ_P1)}
    assert _UNIQ_NUNCA_VISTO not in ger.nos


@_MESA_S13
def test_so_o_parar_derruba_o_no_ausente(servidor_s13: ServidorComFluxos) -> None:
    ger = _gerenciador_s13(_cabo(_UNIQ_P1), _radio(_UNIQ_P2))
    ger.reconciliar([_radio(_UNIQ_P2)])
    assert len(servidor_s13.nos()) == 2

    ger.parar()

    assert servidor_s13.nos() == {}
    assert [m for m in servidor_s13.modulos.values() if m[0] in ("module-null-sink",
                                                            "module-loopback")] == []
    assert ger.nos == {}


@_MESA_S13
def test_no_que_o_servidor_perdeu_com_o_controle_fora_nao_volta_sozinho(servidor_s13: ServidorComFluxos) -> None:
    ger = _gerenciador_s13(_cabo(_UNIQ_P1))
    servidor_s13.modulos.pop(_id_do_no(servidor_s13))
    ger.reconciliar([])
    assert ger.nos == {}
    ger.reconciliar([_cabo(_UNIQ_P1)])
    assert set(servidor_s13.nos().values()) == {af.nome_do_sink(_UNIQ_P1)}
    assert _UNIQ_P1 in ger.nos


@_MESA_S13
def test_a_volta_sem_controle_nao_escreve_nada_no_servidor(servidor_s13: ServidorComFluxos) -> None:
    ger = _gerenciador_s13(_cabo(_UNIQ_P1))
    ger.reconciliar([])
    servidor_s13.chamadas.clear()

    ger.reconciliar([])
    ger.reconciliar([])

    escritas = [c for c in servidor_s13.chamadas if c[1] in ("load-module", "unload-module")]
    assert escritas == []
    assert servidor_s13.chamadas


@_MESA_S13
def test_o_controle_cai_do_radio_e_volta_pelo_radio_no_mesmo_no(servidor_s13: ServidorComFluxos) -> None:
    ger = _gerenciador_s13(fonte=af.FONTE_MIX)
    ger.reconciliar([_radio(_UNIQ_P3)])
    nome = af.nome_do_sink(_UNIQ_P3)
    id_x = _id_do_no(servidor_s13, _UNIQ_P3)
    servidor_s13.abrir_o_jogo("jogo", nome)
    assert servidor_s13.laco_para(nome) == [(f"{_HDMI}.monitor", nome)]

    ger.reconciliar([])
    assert _id_do_no(servidor_s13, _UNIQ_P3) == id_x
    assert servidor_s13.laco_para(nome) == []
    assert servidor_s13.no_do("jogo") == nome

    ger.reconciliar([_radio(_UNIQ_P3)])
    assert _id_do_no(servidor_s13, _UNIQ_P3) == id_x
    assert servidor_s13.laco_para(nome) == [(f"{_HDMI}.monitor", nome)]
    assert servidor_s13.no_do("jogo") == nome
    assert servidor_s13.trocas_do_padrao == []


@_MESA_S13
def test_com_a_porta_fechada_no_meio_da_volta_o_ausente_nao_se_mexe(servidor_s13: ServidorComFluxos, monkeypatch: pytest.MonkeyPatch) -> None:
    ger = _gerenciador_s13(_cabo(_UNIQ_P1))
    nome = af.nome_do_sink(_UNIQ_P1)
    lendo = ServidorComFluxos.__call__

    def fecha_ao_ler(self: ServidorComFluxos, argv: list[str]) -> str | None:
        if argv[:4] == ["pactl", "list", "short", "modules"]:
            ger.fechar()
        return lendo(self, argv)

    monkeypatch.setattr(ServidorComFluxos, "__call__", fecha_ao_ler)
    servidor_s13.chamadas.clear()
    ger.reconciliar([])

    assert [c for c in servidor_s13.chamadas if c[1] == "unload-module"] == []
    assert servidor_s13.laco_para(nome) == [(f"{nome}.monitor", _SINK_P1)]


NOMES = ("Jogo Fictício 07", "Ratchet & Clank® Rift Apart", "Pokémon Lendas: Arceus", "ゼルダの伝説")
PID_DO_JOGO = 66255
FLUXOS_DO_JOGO = ((171, 719, 78), (179, 739, 78), (184, 794, 78))
ID_DO_OUVIDO = 900


def _sink_input(ident: int, serial: int, sink: int, *, nome: str, pid: int) -> dict[str, Any]:
    perdido = nome if nome.isascii() else ps.NULO_DO_PACTL
    return {
        "index": serial, "sink": sink, "client": 718, "corked": False, "mute": False,
        "properties": {
            "application.name": perdido,
            "node.name": perdido,
            "media.name": f"audio stream #{serial}",
            "application.process.id": str(pid),
            "application.process.binary": "wine64-preloader",
            "object.id": str(ident),
            "object.serial": str(serial),
        },
    }


def _pactl_do_jogo(nome: str, *, extra: tuple[dict[str, Any], ...] = ()) -> str:
    fluxos = [_sink_input(i, s, k, nome=nome, pid=PID_DO_JOGO) for i, s, k in FLUXOS_DO_JOGO]
    return json.dumps([*fluxos, *extra])


def _no_s14(ident: int, serial: int, nome: str, classe: str = "Stream/Output/Audio") -> dict[str, Any]:
    return {"id": ident, "type": "PipeWire:Interface:Node",
        "info": {"props": {"node.name": nome, "object.serial": serial, "media.class": classe}}}


def _link(saida: int, entrada: int) -> dict[str, Any]:
    return {"id": 5000 + saida, "type": "PipeWire:Interface:Link",
        "info": {"output-node-id": saida, "input-node-id": entrada, "props": {}}}


def _grafo(nome_do_jogo: str, *, origem_do_ouvido: int | None = 171) -> str:
    objetos: list[dict[str, Any]] = [_no_s14(i, s, nome_do_jogo) for i, s, _k in FLUXOS_DO_JOGO]
    objetos.append(_no_s14(47, 77, "alsa_input.usb-Sony_DualSense-00.mic", "Audio/Source"))
    objetos.append(_no_s14(ID_DO_OUVIDO, 2001, tj.ROTULO_DO_OUVIDO, "Stream/Input/Audio"))
    if origem_do_ouvido is not None:
        objetos.append(_link(origem_do_ouvido, ID_DO_OUVIDO))
    return json.dumps(objetos)


class _Gravador:
    def __init__(self) -> None:
        self.stdout = SimpleNamespace(read=lambda _n: b"")

    def poll(self) -> int | None:
        return None


class _Ensaio:
    def __init__(self, nome: str, *, origem_do_ouvido: int | None = 171) -> None:
        self.pactl = _pactl_do_jogo(nome)
        self.grafo = _grafo(nome, origem_do_ouvido=origem_do_ouvido)
        self.abertos: list[list[str]] = []
        self.derrubados: list[Any] = []
        self.ouvido = tj.OuvidoDoJogo(
            lambda: True,
            achar_o_fluxo=self._achar,
            montar_argv=lambda f: ["pw-record", f"--target={f.serial}"],
            abrir=self._abrir,
            derrubar=lambda proc, **_k: self.derrubados.append(proc),
            conferir_o_alvo=lambda rotulo: af.origem_do_gravador(rotulo, ler_o_grafo=lambda: self.grafo), relogio=lambda: 10.0)

    def _achar(self) -> tj.FluxoDoJogo | tj.SemFluxo:
        fluxos = ps.ler_fluxos("sink-inputs", lambda _argv: self.pactl)
        return tj.procurar_o_fluxo_do_jogo(fluxos or (), {PID_DO_JOGO})

    def _abrir(self, argv: list[str]) -> _Gravador:
        self.abertos.append(argv)
        return _Gravador()

    def voltas(self, n: int) -> None:
        for _ in range(n):
            self.ouvido.uma_volta()


@pytest.mark.parametrize("nome", NOMES)
def test_o_ouvido_liga_uma_vez_e_fica_no_jogo_de_nome_perdido(nome: str) -> None:
    ensaio = _Ensaio(nome)
    ensaio.voltas(12)
    assert ensaio.abertos == [["pw-record", "--target=719"]]
    assert ensaio.ouvido.contadores["alvo_errado"] == 0
    assert ensaio.derrubados == []
    assert ensaio.ouvido._conferido


@pytest.mark.parametrize("nome", NOMES)
def test_o_alvo_errado_de_verdade_continua_calando(nome: str) -> None:
    ensaio = _Ensaio(nome, origem_do_ouvido=179)
    ensaio.voltas(2)
    assert ensaio.ouvido.contadores["alvo_errado"] == 1
    assert len(ensaio.derrubados) == 1


def test_o_gravador_no_microfone_cala() -> None:
    ensaio = _Ensaio(NOMES[0], origem_do_ouvido=47)
    ensaio.voltas(2)
    assert ensaio.ouvido.contadores["alvo_errado"] == 1
    assert len(ensaio.derrubados) == 1


def test_sem_ligacao_no_grafo_e_nao_sei_e_nao_derruba() -> None:
    ensaio = _Ensaio(NOMES[0], origem_do_ouvido=None)
    ensaio.voltas(5)
    assert ensaio.derrubados == [] and ensaio.ouvido.contadores["alvo_errado"] == 0
    assert not ensaio.ouvido._conferido


def _fluxo(nome: str = "", *, serial: int | None = 719, ident: int | None = 171,
        perdido: bool = True) -> tj.FluxoDoJogo:
    return tj.FluxoDoJogo(78, serial, nome, PID_DO_JOGO, ident=ident, nome_perdido=perdido)


def test_o_serial_decide_antes_do_nome() -> None:
    certo = af.OrigemDoGravador(171, 719, "Jogo Fictício 07")
    assert tj.e_o_fluxo_pedido(certo, _fluxo()) is True
    assert tj.e_o_fluxo_pedido(af.OrigemDoGravador(179, 739, certo.nome), _fluxo()) is False


def test_sem_serial_o_id_do_grafo_decide() -> None:
    assert tj.e_o_fluxo_pedido(af.OrigemDoGravador(171, None, ""), _fluxo()) is True
    assert tj.e_o_fluxo_pedido(af.OrigemDoGravador(179, None, ""), _fluxo()) is False


def test_o_nome_perdido_nunca_decide() -> None:
    sem_identidade = _fluxo(serial=None, ident=None)
    assert tj.e_o_fluxo_pedido("Jogo Fictício 07", sem_identidade) is None
    assert tj.e_o_fluxo_pedido(None, _fluxo()) is None


def test_o_nome_inteiro_decide_quando_e_o_que_se_tem() -> None:
    ascii_ = _fluxo("jogo", serial=None, ident=None, perdido=False)
    assert tj.e_o_fluxo_pedido("jogo", ascii_) is True
    assert tj.e_o_fluxo_pedido("microfone", ascii_) is False


@pytest.mark.parametrize("nome", NOMES)
def test_a_porta_anota_o_texto_perdido_e_guarda_a_identidade(nome: str) -> None:
    fluxos = ps.ler_fluxos("sink-inputs", lambda _argv: _pactl_do_jogo(nome))
    assert fluxos is not None and len(fluxos) == 3
    primeiro = fluxos[0]
    assert primeiro.propriedades["node.name"] == ""
    assert primeiro.perdeu("node.name") and primeiro.perdeu("application.name")
    assert not primeiro.perdeu("object.serial") and not primeiro.perdeu("ausente")
    assert primeiro.propriedades["object.serial"] == "719"
    assert primeiro.propriedades["object.id"] == "171"


def test_o_texto_ascii_nao_se_marca_perdido() -> None:
    fluxos = ps.fluxos_do_texto(_pactl_do_jogo("Celeste"))
    assert fluxos and not fluxos[0].perdidos and fluxos[0].propriedades["node.name"] == "Celeste"


def _sinks(*nomes: str) -> str:
    return json.dumps([
        {"index": 70 + i, "name": n if n.isascii() else ps.NULO_DO_PACTL,
         "description": "x", "volume": {"front-left": {"value": 32768,
                                                       "value_percent": "50%", "db": "-18"}},
         "properties": {"node.name": n if n.isascii() else ps.NULO_DO_PACTL,
                        "sysfs.path": f"/devices/x{i}"}}
        for i, n in enumerate(nomes)
    ])


def test_o_no_de_nome_perdido_nao_casa_com_o_pedido_vazio() -> None:
    def ler(_argv: list[str]) -> str | None:
        return _sinks("Saída Estéreo", "hefesto_som_x")

    nos = ps.ler_nos("sinks", ler)
    assert nos is not None and nos[0].nome == "" and nos[0].perdeu("node.name")
    assert ps.volumes_do_no("sinks", "", ler) is None
    assert ps.volumes_do_no("sinks", "hefesto_som_x", ler) == [50]
    assert set(ps.sysfs_por_no("sinks", ler) or {}) == {"hefesto_som_x"}


@pytest.mark.parametrize("nome", NOMES)
def test_o_fluxo_do_jogo_de_nome_perdido_e_achado_e_o_nosso_fica_fora(nome: str) -> None:
    nosso = _sink_input(300, 366, 76, nome="hefesto-tato-estalo-x", pid=PID_DO_JOGO)
    fluxos = ps.fluxos_do_texto(_pactl_do_jogo(nome, extra=(nosso,)))
    achado = tj.procurar_o_fluxo_do_jogo(reversed(fluxos), {PID_DO_JOGO})
    assert isinstance(achado, tj.FluxoDoJogo) and achado.serial in (719, 739, 794)
    assert achado.nome == "" and achado.nome_perdido and achado.ident is not None
    sem_jogo = tj.procurar_o_fluxo_do_jogo(fluxos[3:], {PID_DO_JOGO})
    assert isinstance(sem_jogo, tj.SemFluxo)


@pytest.mark.parametrize("nome", NOMES)
def test_o_estalo_cala_quando_o_jogo_de_nome_perdido_toca_no_no(nome: str) -> None:
    nos = (ps.NoDeSom(78, "hefesto_som_x"),)
    fluxos = ps.fluxos_do_texto(_pactl_do_jogo(nome))
    rotulo = tj.rotulo_do_estalo("hefesto_som_x")
    assert tj.outro_fluxo_no_no(nos, fluxos, "hefesto_som_x", rotulo) is True


@pytest.mark.parametrize("nome", NOMES)
def test_o_endpoint_ve_o_jogo_de_nome_perdido_como_outro(nome: str) -> None:
    tocador = _sink_input(300, 366, 78, nome=f"{eh.MARCA_DO_TOCADOR}x", pid=1)
    tocador["client"] = 55
    texto = _pactl_do_jogo(nome, extra=(tocador,))

    def runner(argv: list[str]) -> str | None:
        if argv[-1] == "sinks":
            return "78\thefesto_haptica_x\tPipeWire\ts16le 4ch 48000Hz\tRUNNING\n"
        return texto

    resposta = eh.fluxos_nos_endpoints(["hefesto_haptica_x"], runner)
    assert resposta == (frozenset({"55"}), frozenset({"hefesto_haptica_x"}), frozenset())


@pytest.mark.parametrize(("volumes", "nosso", "pedido"), [
    ((52000, 52000, 0, 0), False, ["52000", "52000", "65536", "65536"]),
    ((52000, 52000, 0, 0, 7, 8), False, ["52000", "52000", "65536", "65536", "7", "8"]),
    ((52000, 52000, 0, 9000), False, None),
    ((0, 0, 0, 0), False, None),
    ((52000, 52000), False, None),
    ((52000, 52000, 0, 0), True, None),
])
def test_os_motores_do_jogo_que_nascem_calados_reabrem_uma_vez(
    volumes: tuple[int, ...], nosso: bool, pedido: list[str] | None, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(eh, "_MOTORES_REABERTOS", set())
    fluxo = _sink_input(300, 366, 78, nome=eh.MARCA_DO_TOCADOR if nosso else "Celeste", pid=1)
    fluxo["sample_specification"] = f"float32le {len(volumes)}ch 48000Hz"
    fluxo["volume"] = {f"aux{i}": {"value": v, "value_percent": f"{v * 100 // 65536}%"}
                       for i, v in enumerate(volumes)}
    mandados: list[list[str]] = []
    recusa = [True]

    def runner(argv: list[str]) -> str | None:
        if argv[1] == "set-sink-input-volume":
            mandados.append(argv[2:])
            return None if recusa.pop() else ""
        if argv[-1] == "sinks":
            return "78\thefesto_haptica_x\tPipeWire\ts16le 4ch 48000Hz\tRUNNING\n"
        return json.dumps([fluxo])

    recusa.insert(0, False)
    for _ in range(4):
        eh.fluxos_nos_endpoints(["hefesto_haptica_x"], runner)
    assert mandados == ([["366", *pedido]] * 2 if pedido else [])


@pytest.mark.parametrize("nome", NOMES)
def test_o_laco_do_cabo_se_acha_entre_fluxos_de_nome_perdido(nome: str) -> None:
    laco = _sink_input(300, 366, 76, nome=f"output.{ks.MARCA_DO_LACO_DO_CABO}x", pid=1)
    texto = _pactl_do_jogo(nome, extra=(laco,))
    fluxo = hc.ler_o_fluxo_do_laco(f"{ks.MARCA_DO_LACO_DO_CABO}x", lambda _argv: texto)
    assert fluxo is not None and fluxo.indice == "366"


@pytest.mark.parametrize("nome", NOMES)
def test_o_jogo_de_nome_perdido_que_ouve_o_microfone_nao_e_nosso(nome: str) -> None:
    fluxo = _sink_input(171, 719, 47, nome=nome, pid=PID_DO_JOGO)
    fluxo["source"] = fluxo.pop("sink")
    stream = qom.streams_de_captura(json.dumps([fluxo]))[0]
    assert not qom.e_stream_do_hefesto(stream, raiz_proc="/proc-vazio-de-mentira")


def _pw_dump(monkeypatch: pytest.MonkeyPatch, saida: str) -> None:
    monkeypatch.setattr("hefesto_dualsense4unix.integrations.retrato_do_som.ler_o_pw_dump",
        lambda: saida)


@pytest.mark.parametrize("nome", NOMES)
def test_a_conferencia_por_nome_da_casa_le_o_nome_inteiro_do_grafo(nome: str, monkeypatch: pytest.MonkeyPatch) -> None:
    captura = hc.no_de_captura("x")
    objetos = json.loads(_grafo(nome, origem_do_ouvido=None))
    objetos += [_no_s14(60, 600, "hefesto_haptica_x", "Audio/Sink"),
        _no_s14(61, 601, captura, "Stream/Input/Audio"), _link(60, 61)]
    _pw_dump(monkeypatch, json.dumps(objetos))
    assert af.conferir_o_alvo_do_gravador(captura) == "hefesto_haptica_x"
    origem = af.origem_do_gravador(captura)
    assert origem == af.OrigemDoGravador(60, 600, "hefesto_haptica_x")

    objetos[-1] = _link(171, 61)
    _pw_dump(monkeypatch, json.dumps(objetos))
    assert af.conferir_o_alvo_do_gravador(captura) == nome

    class _Lacos:
        def __init__(self) -> None:
            self.desligados: list[str] = []

        def desligar(self, chave: str) -> None:
            self.desligados.append(chave)

    lacos = _Lacos()
    cabo = hc.HapticaDoCabo(lacos)
    rota = hc.RotaDoCabo(captura="600", destino="76", origem="hefesto_haptica_x")
    assert cabo._conferir("x", rota) is False
    assert lacos.desligados == ["x"]


def test_o_grafo_traz_o_serial_e_o_id_da_origem() -> None:
    grafo = json.loads(_grafo(NOMES[3]))
    esperada = af.OrigemDoGravador(171, 719, NOMES[3])
    assert af.origem_no_grafo(grafo, tj.ROTULO_DO_OUVIDO) == esperada
    assert af.origem_no_grafo(grafo, "outro-rotulo") is None
    assert af.origem_no_grafo({"objeto": "solto"}, tj.ROTULO_DO_OUVIDO) is None
    ilegivel = af.origem_do_gravador(tj.ROTULO_DO_OUVIDO, ler_o_grafo=lambda: "não é json")
    assert ilegivel is None


def test_o_ouvido_do_produto_pede_a_identidade_ao_grafo(monkeypatch: pytest.MonkeyPatch) -> None:
    _pw_dump(monkeypatch, _grafo(NOMES[0]))
    origem = tj.conferir_o_alvo_do_ouvido(tj.ROTULO_DO_OUVIDO)
    assert origem == af.OrigemDoGravador(171, 719, NOMES[0])
    assert tj.OuvidoDoJogo(lambda: False)._conferir_o_alvo is tj.conferir_o_alvo_do_ouvido


MESA_S14 = (("P1", "APARELHOGHJKMN", "cabo"), ("P2", "APARELHOPQRSTU", "radio"),
    ("P3", "APARELHOVWXYZG", "cabo"), ("P4", "APARELHOHJKMNP", "radio"))


ASSENTOS = tuple(range(len(MESA_S14)))


def _som(marca: str) -> str:
    return f"{af.PREFIXO_SINK_DO_SOM}{marca}"


def _sinks_da_mesa() -> str:
    return json.dumps([
        {"index": 70 + i, "name": _som(marca), "description": f"Som {assento}",
         "properties": {"node.name": _som(marca)}}
        for i, (assento, marca, _t) in enumerate(MESA_S14)
    ])


def _jogo_no_assento(nome: str, assento: int) -> str:
    fluxos = [
        _sink_input(i, s, 70 + assento, nome=nome, pid=PID_DO_JOGO) for i, s, _k in FLUXOS_DO_JOGO]
    return json.dumps(fluxos)


@pytest.mark.parametrize("assento", ASSENTOS)
@pytest.mark.parametrize("nome", NOMES)
def test_a_mesa_mista_o_estalo_cala_so_no_no_onde_o_jogo_toca(nome: str, assento: int) -> None:
    nos = ps.nos_do_texto(_sinks_da_mesa())
    fluxos = ps.fluxos_do_texto(_jogo_no_assento(nome, assento))
    vistos = [
        tj.outro_fluxo_no_no(nos, fluxos, _som(marca), tj.rotulo_do_estalo(_som(marca))) for _a,
        marca, _t in MESA_S14]
    assert vistos == [i == assento for i in ASSENTOS]


@pytest.mark.parametrize(("formato", "canais"),
    [("float32le 4ch 48000Hz", 4), ("s16le 2ch 48000Hz", 2), ("", None)])
def test_os_canais_do_fluxo_saem_do_formato_ou_da_propriedade(formato: str, canais: int | None) -> None:
    assert eh.canais_do_fluxo(SimpleNamespace(formato=formato, propriedades={})) == canais
    pela_propriedade = SimpleNamespace(formato="", propriedades={"audio.channels": "4"})
    assert eh.canais_do_fluxo(pela_propriedade) == 4


@pytest.mark.parametrize("assento", ASSENTOS)
@pytest.mark.parametrize("canais", [2, 4, 6])
def test_a_mesa_mista_so_o_fluxo_de_quatro_canais_marca_a_haptica_do_jogo_no_assento_dele(canais: int, assento: int) -> None:
    endpoints = [eh.nome_da_marca(marca) for _a, marca, _t in MESA_S14]
    curtos = "".join(
        f"{70 + i}\t{n}\tPipeWire\ts16le 4ch 48000Hz\tRUNNING\n" for i, n in enumerate(endpoints))
    fluxos = json.loads(_jogo_no_assento("Celeste", assento))
    for fluxo in fluxos:
        fluxo["sample_specification"] = f"float32le {canais}ch 48000Hz"
    texto = json.dumps(fluxos)

    def runner(argv: list[str]) -> str | None:
        return curtos if argv[-1] == "sinks" else texto

    _nossos, com_outro, com_haptica = eh.fluxos_nos_endpoints(endpoints, runner) or ((),) * 3
    assert com_outro == frozenset({endpoints[assento]})
    assert com_haptica == (frozenset({endpoints[assento]}) if canais >= 4 else frozenset())


@pytest.mark.parametrize("assento", ASSENTOS)
@pytest.mark.parametrize("nome", NOMES)
def test_a_mesa_mista_o_endpoint_ve_o_jogo_so_no_do_assento(nome: str, assento: int) -> None:
    endpoints = [eh.nome_da_marca(marca) for _a, marca, _t in MESA_S14]
    curtos = "".join(
        f"{70 + i}\t{n}\tPipeWire\ts16le 4ch 48000Hz\tRUNNING\n" for i, n in enumerate(endpoints))
    texto = _jogo_no_assento(nome, assento)

    def runner(argv: list[str]) -> str | None:
        return curtos if argv[-1] == "sinks" else texto

    resposta = eh.fluxos_nos_endpoints(endpoints, runner)
    assert resposta == (frozenset(), frozenset({endpoints[assento]}), frozenset())


@pytest.mark.parametrize("assento", ASSENTOS)
@pytest.mark.parametrize("nome", NOMES)
def test_a_mesa_mista_cada_gravador_confere_o_proprio_no_com_o_jogo_no_grafo(nome: str, assento: int, monkeypatch: pytest.MonkeyPatch) -> None:
    objetos = json.loads(_grafo(nome, origem_do_ouvido=171))
    rotulos: list[tuple[str, str]] = []
    for i, (_a, marca, transporte) in enumerate(MESA_S14):
        no = _som(marca) if transporte == "radio" else eh.nome_da_marca(marca)
        rotulo = (
            f"hefesto-ponte-{marca}-som" if transporte == "radio" else hc.no_de_captura(marca))
        objetos += [_no_s14(60 + i, 600 + i, no, "Audio/Sink"),
            _no_s14(80 + i, 800 + i, rotulo, "Stream/Input/Audio"), _link(60 + i, 80 + i)]
        rotulos.append((rotulo, no))
    objetos += [_link(i, 60 + assento) for i, _s, _k in FLUXOS_DO_JOGO]
    _pw_dump(monkeypatch, json.dumps(objetos))
    for rotulo, no in rotulos:
        assert af.conferir_o_alvo_do_gravador(rotulo) == no
    origem = tj.conferir_o_alvo_do_ouvido(tj.ROTULO_DO_OUVIDO)
    assert origem == af.OrigemDoGravador(171, 719, nome)
    fluxo = tj.FluxoDoJogo(719, 719, "", PID_DO_JOGO, ident=171, nome_perdido=True)
    assert tj.e_o_fluxo_pedido(origem, fluxo) is True


@pytest.mark.parametrize("assento", ASSENTOS)
def test_a_mesa_mista_o_ouvido_fica_no_jogo_de_qualquer_assento(assento: int) -> None:
    ensaio = _Ensaio(NOMES[0])
    ensaio.pactl = _jogo_no_assento(NOMES[0], assento)
    ensaio.voltas(12)
    assert ensaio.abertos == [["pw-record", "--target=719"]]
    assert ensaio.ouvido.contadores["alvo_errado"] == 0 and ensaio.derrubados == []


def _mic(n: object = "") -> str:
    return f"Microfone - Controle {n}".rstrip()


def _alto(n: object = "") -> str:
    return f"Alto-falante - Controle {n}".rstrip()


_P2_S15 = "aabbcc000001"
_P4_S15 = "aabbcc000002"
_P3_S15 = "aabbcc000003"
_P1_S15 = "aabbcc000004"
_ASSENTOS_DE_AGORA = {_P2_S15: 2, _P4_S15: 4, _P3_S15: 3, _P1_S15: 1}


_NUMERADOR: dict[str, int] = {}


@pytest.fixture
def numerador() -> Any:
    _NUMERADOR.clear()
    _NUMERADOR.update(_ASSENTOS_DE_AGORA)
    anterior = bt.registrar_numerador_de_assento(_NUMERADOR.get)
    try:
        yield _NUMERADOR
    finally:
        bt.registrar_numerador_de_assento(anterior)


@_SEM_PACTL
def test_o_numero_sai_do_rotulo_nas_duas_familias() -> None:
    assert bt.numero_do_rotulo("Alto-falante - Controle 3") == 3
    assert bt.numero_do_rotulo("Microfone - Controle 1") == 1
    assert bt.numero_do_rotulo("Motores - Controle 2 (DualSense Wireless Controller)") == 2
    assert bt.numero_do_rotulo("Alto-falante - Controle") is None
    assert bt.numero_do_rotulo("") is None
    assert bt.numero_do_rotulo("Microfone - Controle 0") is None
    assert bt.numero_do_rotulo(f"Microfone - Controle {chr(0x0661)}") is None


@_SEM_PACTL
def test_a_troca_entre_dois_rotulos_e_envelhecimento() -> None:
    assert bt.rotulo_envelheceu(_alto(1), _alto(3))
    assert bt.rotulo_envelheceu(_alto(3), _alto(1))
    assert not bt.rotulo_envelheceu(_alto(2), _alto(2))
    assert not bt.rotulo_envelheceu(_alto(3), _alto())
    assert bt.rotulo_envelheceu(_mic(), _mic(2))


class _SinkEspiao:
    def __init__(self, **kw: Any) -> None:
        self.uniq = str(kw.get("uniq", ""))
        self.descricao = kw.get("descricao")
        self.rota = kw.get("rota")
        self.parado = False

    def iniciar(self) -> bool:
        return True

    def parar(self) -> None:
        self.parado = True

    def religar(self, rota: Any) -> bool:
        return False

    def estado(self) -> str | None:
        return "IDLE"


def _mesa_s15(monkeypatch: pytest.MonkeyPatch, sink: Any = _SinkEspiao, *,
        rota: Any = None) -> None:
    monkeypatch.setattr(af, "SinkVirtualPipeWire", sink)
    monkeypatch.setattr(af, "rota_do_no",
        rota or (lambda u, t, mesa, **kw: af.RotaDoNo(True, sink=f"alsa_output.{u}")))


def _ger_s15(monkeypatch: pytest.MonkeyPatch, **como: Any) -> tuple[Any, dict[str, Any]]:
    _mesa_s15(monkeypatch, **como)
    ger = GerenciadorDeNosDeSom()
    ger.reconciliar(_controles())
    return ger, dict(ger.nos)


def _controles() -> list[ControleNaLista]:
    return [ControleNaLista(uniq, f"/dev/hidraw{i}", ("bt", "usb")[i % 2]) for i,
        uniq in enumerate(_ASSENTOS_DE_AGORA)]


_ROTULOS_DE_AGORA = {uniq: _alto(n) for uniq, n in _ASSENTOS_DE_AGORA.items()}


def _troca(ger: GerenciadorDeNosDeSom) -> None:
    _NUMERADOR[_P3_S15], _NUMERADOR[_P1_S15] = 1, 3
    ger.reconciliar(_controles())


def _rotulos(ger: GerenciadorDeNosDeSom) -> dict[str, Any]:
    return {uniq: no.descricao for uniq, no in ger.nos.items()}


@_S15
def test_o_no_nasce_dizendo_o_assento(monkeypatch: pytest.MonkeyPatch) -> None:
    ger, _ = _ger_s15(monkeypatch)
    assert _rotulos(ger) == _ROTULOS_DE_AGORA


@_S15
def test_a_renumeracao_chega_ao_rotulo_do_no_vivo(monkeypatch: pytest.MonkeyPatch) -> None:
    ger, antes = _ger_s15(monkeypatch)

    _troca(ger)

    assert _rotulos(ger) == {_P2_S15: _alto(2), _P4_S15: _alto(4), _P3_S15: _alto(1),
        _P1_S15: _alto(3)}
    assert ger.nos[_P2_S15] is antes[_P2_S15]
    assert ger.nos[_P4_S15] is antes[_P4_S15]
    assert ger.nos[_P3_S15] is not antes[_P3_S15]
    assert antes[_P3_S15].parado is True
    assert antes[_P1_S15].parado is True


@_S15
@pytest.mark.parametrize("estado", ["RUNNING", None], ids=["tocando", "nao-sei"])
def test_o_no_que_esta_tocando_espera_o_silencio(monkeypatch: pytest.MonkeyPatch,
        estado: str | None) -> None:
    ger, antes = _ger_s15(monkeypatch, sink=type("_T", (_SinkEspiao,), {"estado": lambda _s: estado}))
    with capture_logs() as ditos:
        for _ in range(3):
            _troca(ger)
        _NUMERADOR[_P3_S15] = 2
        ger.reconciliar(_controles())
    assert ger.nos[_P3_S15] is antes[_P3_S15]
    assert ger.nos[_P1_S15] is antes[_P1_S15]
    assert [d["de_agora"] for d in ditos if d["event"] == "som_rotulo_velho_espera_o_silencio"] == [
        _alto(1), _alto(3), _alto(2)]


@_S15
def test_o_no_espera_o_lugar_e_sem_lugar_nasce_no_prazo(monkeypatch: pytest.MonkeyPatch) -> None:
    agora = [100.0]
    monkeypatch.setattr(mod, "time", SimpleNamespace(monotonic=lambda: agora[0]))
    del _NUMERADOR[_P3_S15], _NUMERADOR[_P1_S15]
    ger, antes = _ger_s15(monkeypatch)
    assert set(antes) == {_P2_S15, _P4_S15}, "nasceu sem número"
    assert 100.0 < ger.prazo() <= 100.5
    _NUMERADOR[_P3_S15] = 3
    ger.reconciliar(_controles())
    assert ger.nos[_P3_S15].descricao == _alto(3) and _P1_S15 not in ger.nos
    agora[0] += mod.ESPERA_DO_NUMERO_S
    _NUMERADOR.clear()
    ger.reconciliar(_controles())
    assert _rotulos(ger) == {_P2_S15: _alto(2), _P4_S15: _alto(4), _P3_S15: _alto(3), _P1_S15: _alto()}
    assert all(ger.nos[u] is antes[u] for u in antes) and ger.prazo() is None


class _SourceEspia:
    def __init__(self, *, nome: str, descricao: str) -> None:
        self.nome = nome
        self.descricao = descricao
        self.taxa_hz = bt.MIC_TAXA_HZ
        self.canais = bt.MIC_CANAIS
        self.parada = False
        self.ouvida: str | None = "IDLE"

    def iniciar(self) -> bool:
        return True

    def parar(self) -> None:
        self.parada = True

    def estado(self) -> str | None:
        return self.ouvida


@pytest.fixture
def sem_pactl(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(canal, "SourceVirtualPipeWire", _SourceEspia)
    monkeypatch.setattr(canal, "_rodar_pactl", lambda argv: True)
    monkeypatch.setattr(canal, "_lancar_processo", lambda argv: None)


@pytest.fixture
def canal_limpo() -> Any:
    for tabela in (canal._DE_PE, canal._ALIMENTANDO, canal._FONTE_PEDIDA):
        tabela.clear()
    try:
        yield
    finally:
        for tabela in (canal._DE_PE, canal._ALIMENTANDO, canal._FONTE_PEDIDA):
            tabela.clear()


def _abrir(uniq: str, descricao: str, fonte: str | None = None) -> Any:
    return canal.abrir(uniq, descricao, fonte=fonte)


@_CANAL_LIMPO
def test_o_canal_do_microfone_renasce_com_o_assento_de_agora() -> None:
    _abrir(_P2_S15, _mic())
    _abrir(_P4_S15, _mic(2))
    _abrir(_P3_S15, _mic(1))
    _abrir(_P1_S15, _mic(3))

    novos = {
        uniq: canal.renomear(uniq, bt.descricao_do_microfone(uniq)) for uniq in _ASSENTOS_DE_AGORA}

    assert {u: s.descricao for u, s in canal._DE_PE.items()} == {_P2_S15: _mic(2), _P4_S15: _mic(4),
        _P3_S15: _mic(3), _P1_S15: _mic(1)}
    assert all(novo is not None for novo in novos.values())


@_CANAL_LIMPO
def test_o_canal_certo_nao_e_republicado() -> None:
    antes = _abrir(_P2_S15, _mic(2))
    assert canal.renomear(_P2_S15, bt.descricao_do_microfone(_P2_S15)) is antes
    assert canal._DE_PE[_P2_S15] is antes
    assert antes.parada is False


@_CANAL_LIMPO
def test_a_fonte_do_cabo_volta_com_o_canal(monkeypatch: pytest.MonkeyPatch) -> None:
    _abrir(_P3_S15, _mic(1), fonte="alsa_input.usb-DualSense")
    assert _P3_S15 not in canal._ALIMENTANDO

    argvs: list[list[str]] = []

    def _espiar(argv: list[str]) -> Any:
        argvs.append(argv)
        return None

    monkeypatch.setattr(canal, "_lancar_processo", _espiar)
    canal.renomear(_P3_S15, bt.descricao_do_microfone(_P3_S15))
    assert canal._FONTE_PEDIDA[_P3_S15] == "alsa_input.usb-DualSense"
    assert any("--device=alsa_input.usb-DualSense" in argv for argv in argvs)


class _PonteFalsa:
    def __init__(self, uniq: str) -> None:
        self.no = bt.NoDualSenseBT(caminho="/dev/hidraw9", uniq=uniq, produto=0x0CE6)
        self.chamada = 0

    @property
    def uniq_do_canal_proprio(self) -> str:
        return str(self.no.uniq)

    def renomear_a_source(self) -> bool:
        self.chamada += 1
        return True


@_CANAL_LIMPO
def test_o_supervisor_delega_o_canal_do_radio_a_ponte() -> None:
    class _GerenciadorFalso:
        def __init__(self, ponte: _PonteFalsa) -> None:
            self.pontes = {"/dev/hidraw9": ponte}

    do_radio = _PonteFalsa(_P1_S15)
    sub = bt_mic.BtMicSubsystem()
    sub._gerenciador = _GerenciadorFalso(do_radio)
    _abrir(_P3_S15, _mic(1))
    sub._canais_do_cabo[_P3_S15] = canal.nome_do_canal(_P3_S15)
    da_ponte = _abrir(_P1_S15, _mic(3))

    renomeados = sub._renomear_os_canais_velhos()

    assert do_radio.chamada == 1
    assert _P3_S15 in renomeados
    assert canal._DE_PE[_P3_S15].descricao == _mic(3)
    assert canal.canal_de_pe(_P1_S15) is da_ponte
    assert da_ponte.descricao == _mic(3)
    assert da_ponte.parada is False


@_CANAL_LIMPO
@pytest.mark.parametrize("pelo_radio", [True, False])
def test_o_microfone_nao_troca_de_rotulo_com_alguem_ouvindo(
        monkeypatch: pytest.MonkeyPatch, pelo_radio: bool) -> None:
    ponte = _PonteFalsa(_P3_S15)
    sub = bt_mic.BtMicSubsystem()
    sub._gerenciador = SimpleNamespace(pontes={"/dev/hidraw9": ponte} if pelo_radio else {})
    antes = _abrir(_P3_S15, _mic(1))
    chegou: list[float] = []
    monkeypatch.setattr(rs.RETRATO, "chegou_alguem_em", lambda: chegou[0] if chegou else None)
    for ouvida, aviso in (("RUNNING", []), (None, []), ("IDLE", [1.0])):
        antes.ouvida, chegou[:] = ouvida, aviso
        assert sub._renomear_os_canais_velhos() == []
        assert canal.canal_de_pe(_P3_S15) is antes and not antes.parada and ponte.chamada == 0
    chegou.clear()
    assert sub._renomear_os_canais_velhos() == [_P3_S15]
    assert ponte.chamada == int(pelo_radio)


@_CANAL_LIMPO
@pytest.mark.parametrize("pelo_radio", [True, False])
def test_o_microfone_espera_o_lugar_e_sem_lugar_nasce_no_prazo(
        monkeypatch: pytest.MonkeyPatch, pelo_radio: bool) -> None:
    agora = [100.0]
    monkeypatch.setattr(bt_mic, "time", SimpleNamespace(monotonic=lambda: agora[0]))
    nos = [SimpleNamespace(uniq=u, caminho=u) for u in _ASSENTOS_DE_AGORA]
    ger = SimpleNamespace(pontes={}, reconciliar=lambda nos: ger.pontes.update(
        (no.caminho, no) for no in nos))
    sub = bt_mic.BtMicSubsystem()
    monkeypatch.setattr(sub, "_abrir_os_canais_do_cabo", lambda us: sub._canais_do_cabo.update(
        dict.fromkeys(us, "")))
    monkeypatch.setattr(sub, "uniqs_na_mesa", lambda: set(_ASSENTOS_DE_AGORA))

    def de_pe() -> set[str]:
        if pelo_radio:
            sub._reconciliar_as_pontes(ger, nos)
            return set(ger.pontes)
        sub._reconciliar_o_cabo([])
        return set(sub._canais_do_cabo)

    del _NUMERADOR[_P3_S15], _NUMERADOR[_P1_S15]
    assert de_pe() == {_P2_S15, _P4_S15}, "nasceu sem número"
    assert sub._ate_a_proxima_volta() <= mod.OLHAR_O_NUMERO_S
    _NUMERADOR[_P3_S15] = 3
    assert de_pe() == {_P2_S15, _P4_S15, _P3_S15}
    _NUMERADOR.clear()
    assert de_pe() == {_P2_S15, _P4_S15, _P3_S15}
    agora[0] += mod.ESPERA_DO_NUMERO_S
    assert de_pe() == set(_ASSENTOS_DE_AGORA)
    monkeypatch.setattr(sub, "uniqs_na_mesa", set)
    sub._esquecer_quem_saiu_da_mesa([])
    monkeypatch.setattr(sub, "uniqs_na_mesa", lambda: set(_ASSENTOS_DE_AGORA))
    ger.pontes.clear()
    sub._canais_do_cabo.clear()
    assert de_pe() == set(), "quem sai sem lugar e volta não espera o lugar de novo"


@_CANAL_LIMPO
def test_a_ponte_so_renomeia_o_canal_que_o_usuario_abriu() -> None:
    do_outro = _abrir(_P1_S15, _mic(3))
    no = bt.NoDualSenseBT(caminho="/dev/hidraw9", uniq=_P1_S15, produto=0x0CE6)
    ponte = bt.PonteMicBluetooth(no)
    ponte._source = ponte._abrir_o_canal_por_controle(_mic(3))
    assert ponte._source is do_outro
    assert ponte.uniq_do_canal_proprio == ""

    assert ponte.renomear_a_source() is False
    assert canal.canal_de_pe(_P1_S15) is do_outro
    assert do_outro.descricao == _mic(3)
    assert do_outro.parada is False


def _sink_que_recusa(pares: set[tuple[str, Any]]) -> Any:
    class _Recusa(_SinkEspiao):
        def iniciar(self) -> bool:
            return (self.uniq, self.descricao) not in pares

    return _Recusa


@_S15
def test_o_no_nao_some_quando_a_rota_nao_resolve(monkeypatch: pytest.MonkeyPatch) -> None:
    ger, antes = _ger_s15(monkeypatch)

    _mesa_s15(monkeypatch, rota=lambda u, t, mesa, **kw: af.RotaDoNo(False, motivo="sem placa"))
    _troca(ger)

    assert set(ger.nos) == set(_ASSENTOS_DE_AGORA)
    assert all(ger.nos[u] is antes[u] for u in antes)
    assert all(not no.parado for no in antes.values())
    assert _rotulos(ger)[_P3_S15] == _alto(3)
    assert _rotulos(ger)[_P1_S15] == _alto(1)


@_S15
def test_o_no_volta_com_o_rotulo_velho_quando_o_renascimento_nao_sobe(monkeypatch: pytest.MonkeyPatch) -> None:
    ger, antes = _ger_s15(monkeypatch)

    _mesa_s15(monkeypatch, sink=_sink_que_recusa({(_P3_S15, _alto(1)), (_P1_S15, _alto(3))}))
    _troca(ger)

    assert set(ger.nos) == set(_ASSENTOS_DE_AGORA)
    assert ger.nos[_P3_S15] is not antes[_P3_S15]
    assert antes[_P3_S15].parado is True
    assert _rotulos(ger)[_P3_S15] == _alto(3)
    assert _rotulos(ger)[_P1_S15] == _alto(1)
    assert ger.nos[_P2_S15] is antes[_P2_S15]


@_CANAL_LIMPO
def test_o_canal_volta_com_o_rotulo_velho_quando_o_renascimento_nao_sobe(monkeypatch: pytest.MonkeyPatch) -> None:
    _abrir(_P3_S15, _mic(1))

    monkeypatch.setattr(_SourceEspia, "iniciar", lambda canal: canal.descricao != _mic(3))
    de_pe = canal.renomear(_P3_S15, bt.descricao_do_microfone(_P3_S15))

    assert de_pe is not None
    assert de_pe.descricao == _mic(1)
    assert canal.canal_de_pe(_P3_S15) is de_pe


@_CANAL_LIMPO
def test_o_canal_que_nem_a_volta_ergue_devolve_none(monkeypatch: pytest.MonkeyPatch) -> None:
    velha = _abrir(_P3_S15, _mic(1))

    monkeypatch.setattr(_SourceEspia, "iniciar", lambda _canal: False)
    assert canal.renomear(_P3_S15, bt.descricao_do_microfone(_P3_S15)) is None
    assert canal.canal_de_pe(_P3_S15) is None
    assert velha.parada is True


def _ponte_com_canal_proprio(uniq: str, descricao: str) -> Any:
    no = bt.NoDualSenseBT(caminho="/dev/hidraw9", uniq=uniq, produto=0x0CE6)
    ponte = bt.PonteMicBluetooth(no)
    ponte._source = ponte._abrir_o_canal_por_controle(descricao)
    return ponte


@_CANAL_LIMPO
def test_a_ponte_troca_a_referencia_para_o_canal_que_renasceu() -> None:
    ponte = _ponte_com_canal_proprio(_P1_S15, _mic(3))
    velha = ponte._source
    assert velha is not None
    assert ponte.uniq_do_canal_proprio == _P1_S15

    assert ponte.renomear_a_source() is True

    novo = canal.canal_de_pe(_P1_S15)
    assert novo is not None
    assert novo is not velha
    assert novo.descricao == _mic(1)
    assert velha.parada is True
    assert ponte._source is novo


@_CANAL_LIMPO
def test_a_ponte_solta_a_referencia_quando_o_canal_some(monkeypatch: pytest.MonkeyPatch) -> None:
    ponte = _ponte_com_canal_proprio(_P1_S15, _mic(3))
    velha = ponte._source

    monkeypatch.setattr(_SourceEspia, "iniciar", lambda _canal: False)
    assert ponte.renomear_a_source() is False
    assert ponte._source is None
    assert ponte.uniq_do_canal_proprio == ""
    assert velha.parada is True


@_CANAL_LIMPO
def test_a_ponte_fica_com_o_canal_que_voltou_com_o_rotulo_velho(monkeypatch: pytest.MonkeyPatch) -> None:
    ponte = _ponte_com_canal_proprio(_P1_S15, _mic(3))
    velha = ponte._source

    monkeypatch.setattr(_SourceEspia, "iniciar", lambda canal: canal.descricao != _mic(1))
    assert ponte.renomear_a_source() is False
    assert ponte._source is not None
    assert ponte._source is not velha
    assert ponte._source.descricao == _mic(3)
    assert ponte._source is canal.canal_de_pe(_P1_S15)


class _BackendDeMesa:
    def __init__(self, *uniqs: str) -> None:
        self._uniqs = uniqs

    def describe_controllers(self) -> list[dict[str, Any]]:
        return [{"uniq": u, "connected": True} for u in self._uniqs]


class _GerenciadorSemPonte:
    def __init__(self) -> None:
        self.pontes: dict[str, Any] = {}

    def reconciliar(self, alvos: list[Any]) -> None:
        del alvos

    def dormir(self, segundos: float) -> bool:
        del segundos
        return True

    def parar(self) -> None:
        return None


def _uma_volta_do_laco(sub: Any, monkeypatch: pytest.MonkeyPatch, supervisor: Any) -> list[str]:
    engolidas: list[str] = []
    debug_de_verdade = supervisor.logger.debug

    def _espiar(evento: str, **campos: Any) -> Any:
        if evento == "bt_mic_reconciliacao_falhou":
            engolidas.append(str(campos))
        return debug_de_verdade(evento, **campos)

    monkeypatch.setattr(supervisor.logger, "debug", _espiar)
    monkeypatch.setattr(sub, "_dormir", lambda gerenciador: True)
    sub._loop()
    return engolidas


@_CANAL_LIMPO
def test_o_laco_do_daemon_renomeia_os_canais_velhos(monkeypatch: pytest.MonkeyPatch) -> None:
    sub = bt_mic.BtMicSubsystem(registro=bt_mic.RegistroDePedidosDeCanal())
    sub._gerenciador = _GerenciadorSemPonte()
    sub._backend = _BackendDeMesa(_P3_S15)
    monkeypatch.setattr(bt, "nos_dualsense_bluetooth", lambda: [])
    assert sub._registro.pedir(_P3_S15) is True

    _abrir(_P3_S15, _mic(1))
    sub._canais_do_cabo[_P3_S15] = canal.nome_do_canal(_P3_S15)

    engolidas = _uma_volta_do_laco(sub, monkeypatch, bt_mic)

    assert engolidas == []
    de_pe = canal.canal_de_pe(_P3_S15)
    assert de_pe is not None
    assert de_pe.descricao == _mic(3)


@_CANAL_LIMPO
def test_o_canal_sem_dono_ainda_tem_quem_o_renomeie() -> None:
    sub = bt_mic.BtMicSubsystem()
    sub._gerenciador = _GerenciadorSemPonte()
    _abrir(_P2_S15, _mic())
    assert sub._canais_do_cabo == {}

    assert sub._renomear_os_canais_velhos() == [_P2_S15]
    de_pe = canal.canal_de_pe(_P2_S15)
    assert de_pe is not None
    assert de_pe.descricao == _mic(2)


@_CANAL_LIMPO
def test_o_supervisor_solta_o_canal_do_cabo_que_sumiu(monkeypatch: pytest.MonkeyPatch) -> None:
    sub = bt_mic.BtMicSubsystem()
    sub._gerenciador = _GerenciadorSemPonte()
    _abrir(_P3_S15, _mic(1))
    sub._canais_do_cabo[_P3_S15] = canal.nome_do_canal(_P3_S15)

    monkeypatch.setattr(_SourceEspia, "iniciar", lambda _canal: False)
    assert sub._renomear_os_canais_velhos() == []
    assert canal.canal_de_pe(_P3_S15) is None
    assert _P3_S15 not in sub._canais_do_cabo


@_S15
def test_o_alto_falante_espera_o_aparelho_inteiro_calar(monkeypatch: pytest.MonkeyPatch) -> None:
    _mesa_s15(monkeypatch)
    ger = GerenciadorDeNosDeSom(em_uso_por_controle=lambda uniq: uniq == _P3_S15)
    ger.reconciliar(_controles())
    antes = dict(ger.nos)
    _troca(ger)
    assert ger.nos[_P3_S15] is antes[_P3_S15]
    assert ger.nos[_P1_S15] is not antes[_P1_S15]


NULO = ps.NULO_DO_PACTL
NOMES_S16 = ("Jogo Fictício 07", "Ratchet & Clank® Rift Apart", "Pokémon Lendas: Arceus", "ゼルダの伝説",
    "Café \U0001f3ae Party")


MESA_MISTA = ((171, 719, 76, NOMES_S16[0]), (179, 739, 77, NOMES_S16[1]),
    (184, 794, 78, NOMES_S16[2]), (207, 846, 79, NOMES_S16[3]))


def _perdido(texto: str) -> str:
    return texto if texto.isascii() else NULO


def _fluxo_s16(ident: int, serial: int, alvo: int, nome: str, *, tipo: str = "sink") -> dict[str, Any]:
    return {
        "index": serial, tipo: alvo, "client": 718, "corked": False, "mute": False,
        "properties": {
            "application.name": _perdido(nome),
            "node.name": _perdido(nome),
            "media.name": f"audio stream #{serial}",
            "module-stream-restore.id": _perdido(f"sink-input-by-application-name:{nome}"),
            "object.id": str(ident),
            "object.serial": str(serial),
        },
    }


def _no_do_grafo(ident: int, serial: int, nome: str, **props: str) -> dict[str, Any]:
    return {"id": ident, "type": "PipeWire:Interface:Node",
            "info": {"props": {"node.name": nome, "application.name": nome,
                               "object.serial": serial, **props}}}


def _grafo_de(*nos: dict[str, Any]) -> str:
    return json.dumps(list(nos), ensure_ascii=False)


class _Grafo:
    def __init__(self, texto: str | None) -> None:
        self.texto = texto
        self.lidas = 0

    def __call__(self) -> str | None:
        self.lidas += 1
        return self.texto


def _leitor(respostas: dict[str, str]) -> Callable[[list[str]], str | None]:
    def ler(argv: list[str]) -> str | None:
        return respostas.get(" ".join(argv[1:]))
    return ler


def _mesa_mista() -> tuple[str, _Grafo]:
    pactl = json.dumps([_fluxo_s16(i, s, a, n) for i, s, a, n in MESA_MISTA])
    grafo = _Grafo(_grafo_de(*(_no_do_grafo(i, s, n) for i, s, _a, n in MESA_MISTA)))
    return pactl, grafo


@pytest.mark.parametrize("nome", NOMES_S16)
def test_ler_fluxos_devolve_o_nome_inteiro_pelo_grafo(nome: str) -> None:
    pactl = json.dumps([_fluxo_s16(171, 719, 76, nome)])
    grafo = _Grafo(_grafo_de(_no_do_grafo(171, 719, nome)))
    fluxos = ps.ler_fluxos("sink-inputs", _leitor({"--format=json list sink-inputs": pactl}), grafo)
    assert fluxos is not None
    (fluxo,) = fluxos
    assert fluxo.propriedades["node.name"] == nome
    assert fluxo.propriedades["application.name"] == nome
    assert fluxo.perdidos == frozenset({"module-stream-restore.id"})
    assert grafo.lidas == 1


def test_a_mesa_mista_le_o_grafo_uma_vez_e_cada_fluxo_ganha_o_proprio_nome() -> None:
    pactl, grafo = _mesa_mista()
    fluxos = ps.ler_fluxos("sink-inputs", _leitor({"--format=json list sink-inputs": pactl}), grafo)
    assert fluxos is not None
    assert [(f.alvo, f.propriedades["node.name"]) for f in fluxos] == [
        (str(a), n) for _i, _s, a, n in MESA_MISTA]
    assert grafo.lidas == 1


@pytest.mark.parametrize("grafo", [None, "", "pw-dump: não conectou"])
def test_sem_o_grafo_o_nome_fica_vazio_e_perdido(grafo: str | None) -> None:
    pactl = json.dumps([_fluxo_s16(171, 719, 76, NOMES_S16[0])])
    fluxos = ps.ler_fluxos("sink-inputs", _leitor({"--format=json list sink-inputs": pactl}),
        _Grafo(grafo))
    assert fluxos is not None
    (fluxo,) = fluxos
    assert fluxo.propriedades["node.name"] == ""
    assert fluxo.perdeu("node.name") and fluxo.perdeu("application.name")


def test_ler_nos_devolve_o_nome_e_a_descricao_inteiros() -> None:
    nome, descricao = "alsa_output.Café\u2122", "Saída digital (HDMI) Estéreo"
    pactl = pj.texto(pj.no(312, NULO, descricao=NULO,
                           props={"node.name": NULO, "object.id": "55", "object.serial": "312",
                                  "device.description": NULO}))
    grafo = _Grafo(_grafo_de(_no_do_grafo(55, 312, nome, **{"node.description": descricao})))
    nos = ps.ler_nos("sinks", _leitor({"--format=json list sinks": pactl}), grafo)
    assert nos is not None
    (no,) = nos
    assert (no.nome, no.descricao, no.descricao_nula) == (nome, descricao, False)
    assert no.perdidos == frozenset({"device.description"})


@pytest.mark.parametrize("nome_da_saida",
    ["alsa_output.pci-0000_0b_00.4.iec958-stereo", "alsa_output.Fone do Zé\u2122"])
def test_o_monitor_da_saida_nao_ganha_o_nome_nem_a_descricao_do_usuario(nome_da_saida: str) -> None:
    descricao = "Starship/Matisse HD Audio Controller Estéreo digital (IEC958)"
    perfil = "Estéreo digital (IEC958)"
    props = {"node.name": _perdido(nome_da_saida), "object.id": "61", "object.serial": "74",
        "device.class": "monitor", "device.profile.description": NULO}
    monitor = pj.no(74, _perdido(f"{nome_da_saida}.monitor"), descricao=NULO, props=props)
    saida = pj.no(74, _perdido(nome_da_saida), descricao=NULO,
        props={**props, "device.class": "sound"})
    grafo = _Grafo(_grafo_de(_no_do_grafo(61, 74, nome_da_saida, **{
        "node.description": descricao, "device.profile.description": perfil,
        "device.class": "sound"})))
    (no_monitor,) = ps.nos_do_texto(ps.completar_o_json(pj.texto(monitor), grafo) or "")
    assert no_monitor.nome == (nome_da_saida + ".monitor" if nome_da_saida.isascii() else "")
    assert no_monitor.descricao != descricao and no_monitor.descricao_nula
    assert no_monitor.propriedades["device.profile.description"] == perfil
    (no_saida,) = ps.nos_do_texto(ps.completar_o_json(pj.texto(saida), grafo) or "")
    assert (no_saida.nome, no_saida.descricao) == (nome_da_saida, descricao)


def test_sem_nada_perdido_o_grafo_nao_e_lido() -> None:
    pactl = json.dumps([_fluxo_s16(171, 719, 76, "Celeste")])
    grafo = _Grafo(_grafo_de())
    texto = ps.completar_o_json(pactl, grafo)
    assert texto is pactl
    assert grafo.lidas == 0


def test_o_completar_e_idempotente_e_nao_pede_o_grafo_de_novo() -> None:
    pactl, grafo = _mesa_mista()
    uma = ps.completar_o_json(pactl, grafo)
    duas = ps.completar_o_json(uma, grafo)
    assert duas == uma
    assert grafo.lidas == 1


def test_a_identidade_decide_e_o_nome_do_vizinho_nao_entra() -> None:
    sumiu = _fluxo_s16(171, 719, 76, NOMES_S16[0])
    outro = _fluxo_s16(179, 739, 77, NOMES_S16[1])
    grafo = _Grafo(
        _grafo_de(_no_do_grafo(900, 9000, NOMES_S16[0]), _no_do_grafo(179, 739, NOMES_S16[1])))
    fluxos = ps.fluxos_do_texto(ps.completar_o_json(json.dumps([sumiu, outro]), grafo) or "")
    assert [f.propriedades["node.name"] for f in fluxos] == ["", NOMES_S16[1]]

    inteiro = pj.texto(pj.no(5, "alsa_output.hdmi", descricao=NULO, props={"object.serial": "5"}))
    trocado = _Grafo(
        _grafo_de(_no_do_grafo(1, 5, "alsa_output.outro", **{"node.description": "Outro"})))
    (no,) = ps.nos_do_texto(ps.completar_o_json(inteiro, trocado) or "")
    assert no.descricao_nula


def test_nome_vazio_nunca_casa_com_o_no_sem_nome_do_grafo() -> None:
    sem_identidade = {"index": 4, "name": NULO, "description": NULO,
        "properties": {"node.name": NULO}}
    grafo = _Grafo(json.dumps([
        {"id": 7, "type": "PipeWire:Interface:Node",
         "info": {"props": {"node.name": "", "node.description": "Vizinho"}}}]))
    (no,) = ps.nos_do_texto(ps.completar_o_json(json.dumps([sem_identidade]), grafo) or "")
    assert (no.nome, no.descricao) == ("", "")


def test_com_o_nome_inteiro_o_alvo_errado_de_verdade_ainda_cala_o_ouvido() -> None:
    nome = NOMES_S16[0]
    fluxos_crus = [_fluxo_s16(171, 719, 76, nome), _fluxo_s16(179, 739, 76, nome)]
    for f in fluxos_crus:
        f["properties"]["application.process.id"] = "4242"
    fluxos_crus[1]["corked"] = True
    grafo = _Grafo(_grafo_de(_no_do_grafo(171, 719, nome), _no_do_grafo(179, 739, nome)))
    fluxos = ps.ler_fluxos("sink-inputs",
        _leitor({"--format=json list sink-inputs": json.dumps(fluxos_crus)}), grafo)
    assert fluxos is not None
    jogo = tj.procurar_o_fluxo_do_jogo(fluxos, [4242])
    assert isinstance(jogo, tj.FluxoDoJogo)
    assert (jogo.serial, jogo.nome, jogo.nome_perdido) == (719, nome, False)
    assert tj.e_o_fluxo_pedido(af.OrigemDoGravador(179, 739, nome), jogo) is False
    assert tj.e_o_fluxo_pedido(af.OrigemDoGravador(171, 719, nome), jogo) is True
    assert tj.e_o_fluxo_pedido(af.OrigemDoGravador(500, None, "Outro jogo"), jogo) is False


def _retrato(sinks: str, *, info: str, pw_dump: str = "",
        lidas: list[tuple[str, ...]] | None = None) -> rs.RetratoDoSom:
    respostas = {tuple(pj.argv_json("sinks")): sinks,
        **{tuple(pj.argv_json(t)): "[]" for t in ("sources", "sink-inputs", "source-outputs")},
        ("pactl", "info"): info, ("pw-dump",): pw_dump,}

    def ler(argv: Sequence[str]) -> str:
        if lidas is not None:
            lidas.append(tuple(argv))
        return respostas.get(tuple(argv), "")

    retrato = rs.RetratoDoSom(ler=ler)
    retrato.carregar()
    retrato.assumir()
    return retrato


@pytest.mark.parametrize("alvo", ["@DEFAULT_SINK@", "@DEFAULT_MONITOR@"])
def test_o_padrao_sem_default_sink_nao_casa_com_o_no_de_nome_perdido(alvo: str) -> None:
    sinks = pj.texto(pj.no(76, NULO, porcentos=[40, 40], props={"node.name": NULO}),
        pj.no(77, "alsa_output.hdmi", porcentos=[100, 100]))
    retrato = _retrato(sinks, info="Server Name: PulseAudio (on PipeWire 1.0.5)\n")
    assert retrato.responder(["pactl", "get-sink-volume", alvo]) is rs.NAO_SEI


def test_o_retrato_guarda_o_json_completo_e_le_o_grafo_uma_vez_por_releitura() -> None:
    nome = NOMES_S16[0]
    sinks = pj.texto(pj.no(76, NULO, descricao=NULO, porcentos=[40, 40],
                           props={"node.name": NULO, "object.serial": "76"}))
    lidas: list[tuple[str, ...]] = []
    retrato = _retrato(sinks, info=f"Default Sink: {nome}\n",
        pw_dump=_grafo_de(_no_do_grafo(40, 76, nome, **{"node.description": "Jogo"})), lidas=lidas)
    assert retrato.descricoes() == {nome: "Jogo"}
    assert retrato.responder(["pactl", "get-sink-volume", "@DEFAULT_SINK@"]) == (
        "Volume: front-left: 26214 / 40% / -23.88 dB,   front-right: 26214 / 40% / -23.88 dB\n")
    texto = retrato.responder(pj.argv_json("sinks"))
    assert isinstance(texto, str)
    grafo = _Grafo(None)
    nos = ps.ler_nos("sinks", lambda _argv: texto, grafo)
    assert nos is not None and nos[0].nome == nome
    assert grafo.lidas == 0
    assert lidas.count(("pw-dump",)) == 1


class _ServidorPreso:
    def __init__(self, sinks: str) -> None:
        self.sinks: str | None = sinks
        self.lidas = 0
        self.lendo = threading.Event()
        self.solta = threading.Event()
        self.solta.set()

    def __call__(self, argv: Sequence[str]) -> str | None:
        if tuple(argv) == tuple(pj.argv_json("sinks")):
            self.lidas += 1
            self.lendo.set()
            assert self.solta.wait(5.0)
            return self.sinks
        if tuple(argv) == rs._SONDA_DO_JSON:
            return "{}"
        return "Server Name: PulseAudio\n" if tuple(argv) == ("pactl", "info") else "[]"

    def perguntam_juntos(self, retrato: rs.RetratoDoSom,
            no_meio: Callable[[], None] | None = None) -> tuple[int, list[object]]:
        antes, respostas = self.lidas, []
        self.lendo.clear()
        self.solta.clear()
        fios = [threading.Thread(target=lambda: respostas.append(retrato.nos("sinks")), daemon=True)
                for _ in range(6)]
        for fio in fios:
            fio.start()
        assert self.lendo.wait(3.0)
        if no_meio is not None:
            no_meio()
        time.sleep(0.2)
        self.solta.set()
        for fio in fios:
            fio.join(5.0)
        assert len(respostas) == 6
        return self.lidas - antes, respostas


def test_o_retrato_le_uma_vez_por_mudanca_e_nao_uma_por_fio(monkeypatch: pytest.MonkeyPatch) -> None:
    servidor = _ServidorPreso(pj.texto(pj.no(76, "alsa_output.hdmi", porcentos=[100, 100])))
    retrato = rs.RetratoDoSom(ler=servidor)
    retrato.carregar()
    retrato.assumir()
    analises: list[str] = []
    de_verdade = rs.nos_do_texto

    def analisar_devagar(texto: str) -> object:
        analises.append(texto)
        time.sleep(0.05)
        return de_verdade(texto)

    monkeypatch.setattr(rs, "nos_do_texto", analisar_devagar)
    escrita = ["pactl", "set-sink-volume", "76", "50%"]

    retrato.escreveu(escrita)
    lidas, respostas = servidor.perguntam_juntos(retrato)
    assert lidas == 1
    assert len(analises) == 1
    assert respostas[0] is not None and all(r == respostas[0] for r in respostas)

    retrato.escreveu(escrita)
    lidas, respostas = servidor.perguntam_juntos(retrato, lambda: retrato.escreveu(escrita))
    assert lidas == 2
    assert all(r == respostas[0] for r in respostas) and respostas[0] is not None

    servidor.sinks = None
    retrato.escreveu(escrita)
    lidas, respostas = servidor.perguntam_juntos(retrato)
    assert lidas == 1
    assert respostas == [None] * 6


FONTE_DO_CABO = "hefesto_dualsense_bt_0000ab"
FONTE_DO_RADIO = "hefesto_dualsense_bt_0000f0"
UNIQ_CABO = "aa:bb:cc:00:00:ab"
UNIQ_RADIO = "aa:bb:cc:00:00:f0"
FONTES_CURTAS = (f"700\t{FONTE_DO_CABO}\tPipeWire\ts16le 1ch 48000Hz\tRUNNING\n" f"701\t{FONTE_DO_RADIO}\tPipeWire\ts16le 1ch 48000Hz\tRUNNING\n")


@pytest.mark.parametrize(("no_cabo", "no_radio"), [(NOMES_S16[0], NOMES_S16[3]), (NOMES_S16[2], NOMES_S16[4])])
def test_quem_ouve_o_microfone_nomeia_o_jogo_inteiro(no_cabo: str, no_radio: str, monkeypatch: pytest.MonkeyPatch) -> None:
    capturas = [_fluxo_s16(171, 719, 700, no_cabo, tipo="source"),
        _fluxo_s16(179, 739, 701, no_radio, tipo="source")]
    respostas = {"--format=json list source-outputs": (0, json.dumps(capturas)),
        "list sources short": (0, FONTES_CURTAS)}
    monkeypatch.setattr(qom, "_rodar", lambda argv: respostas.get(" ".join(argv[1:]), (127, "")))
    monkeypatch.setattr(qom, "casamento_usb_agora", lambda uniqs: None)
    grafo = _Grafo(_grafo_de(_no_do_grafo(171, 719, no_cabo), _no_do_grafo(179, 739, no_radio)))
    monkeypatch.setattr(rs, "ler_o_pw_dump", grafo)

    leitura = qom.ler_quem_ouve([UNIQ_CABO, UNIQ_RADIO])
    assert leitura.por_uniq == {UNIQ_CABO: [no_cabo], UNIQ_RADIO: [no_radio]}
    assert grafo.lidas == 1

    (stream, _) = qom.streams_de_captura(json.dumps(capturas))
    assert stream.nome_do_cliente == "audio stream #719"


RAIZ_S17 = RAIZ / "src" / "hefesto_dualsense4unix"
A_CATRACA_DO_PACTL_E_A_PORTA = "D-2112-A-CATRACA-DO-PACTL-CONTA-A-FUNCAO-QUE-ABRE-O-PROCESSO-E-A-LISTA-FECHADA-DIZ-O-MOTIVO"
_DO_SUBPROCESS = frozenset({"run", "Popen", "check_output", "call", "check_call"})
_DO_ASYNCIO = frozenset({"create_subprocess_exec", "create_subprocess_shell"})
OS_QUE_ABREM_COM_MOTIVO: dict[tuple[str, str], str] = {
    ("integrations/porta_do_som.py", "rodar_o_comando_do_som"): "a porta, por onde sai todo pactl",
    ("integrations/porta_do_som.py", "abrir_a_escuta_do_som"): "a escuta da porta, com o recuo do PACTL",
    ("integrations/porta_do_som.py", "_pergunta"): "a porta pergunta ao sistema pelo programa achado",
    ("integrations/porta_do_som.py", "_a_ajuda_cita_o_raw"): "a porta lê a ajuda do gravador achado",
    ("app/audio_saida.py", "_rodar_tocador"): "o tocador da confirmação, que nunca recebe o pactl",
    ("integrations/audio_ks_dualsense.py", "_pactl"): "instalado sozinho como hefesto-audio-ks, sem o pacote",
    ("integrations/contratos_de_fora.py", "rodar_de_verdade"): "o rodador das sondas do doutor, provado pelo dublê",
    ("integrations/audio_control.py", "_rodar_pelo_recuo"): "o ramo do que não é pactl; o pactl vai pela porta",
}


def _apelidos(arvore: ast.AST) -> tuple[set[str], set[str], set[str]]:
    do_subprocess: set[str] = set()
    do_asyncio: set[str] = set()
    soltos: set[str] = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            for nome in no.names:
                if nome.name == "subprocess":
                    do_subprocess.add(nome.asname or nome.name)
                elif nome.name in ("asyncio", "asyncio.subprocess"):
                    do_asyncio.add(nome.asname or "asyncio")
        elif isinstance(no, ast.ImportFrom) and no.module in ("subprocess", "asyncio", "asyncio.subprocess"):
            for nome in no.names:
                if nome.name in _DO_SUBPROCESS | _DO_ASYNCIO:
                    soltos.add(nome.asname or nome.name)
    return do_subprocess, do_asyncio, soltos


def _abre_o_processo(chamada: ast.Call, apelidos: tuple[set[str], set[str], set[str]]) -> bool:
    do_subprocess, do_asyncio, soltos = apelidos
    funcao = chamada.func
    if isinstance(funcao, ast.Name):
        return funcao.id in soltos
    if not isinstance(funcao, ast.Attribute):
        return False
    base = funcao.value
    if isinstance(base, ast.Attribute) and base.attr == "subprocess":
        return isinstance(base.value, ast.Name) and base.value.id in do_asyncio and funcao.attr in _DO_ASYNCIO
    if isinstance(base, ast.Name) and base.id in do_subprocess:
        return funcao.attr in _DO_SUBPROCESS
    return isinstance(base, ast.Name) and base.id in do_asyncio and funcao.attr in _DO_ASYNCIO


def _programa(texto: str) -> str:
    palavras = texto.split(maxsplit=1)
    return palavras[0].rsplit("/", 1)[-1] if palavras else ""


def _de_outro_programa(chamada: ast.Call) -> bool:
    if not chamada.args:
        return False
    primeiro = chamada.args[0]
    if isinstance(primeiro, (ast.List, ast.Tuple)) and primeiro.elts:
        primeiro = primeiro.elts[0]
    return (isinstance(primeiro, ast.Constant) and isinstance(primeiro.value, str)
            and _programa(primeiro.value) != "pactl")


def _cita_o_pactl(arvore: ast.AST) -> bool:
    return any(isinstance(no, ast.Constant) and isinstance(no.value, str)
               and _programa(no.value) == "pactl" for no in ast.walk(arvore))


def _quem_abre_o_processo(raiz: Path) -> set[tuple[str, str]]:
    achados: set[tuple[str, str]] = set()
    for arquivo in sorted(raiz.rglob("*.py")):
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        if not _cita_o_pactl(arvore):
            continue
        apelidos = _apelidos(arvore)
        relativo = str(arquivo.relative_to(raiz))
        pilha: list[tuple[ast.AST, str]] = [(arvore, "")]
        while pilha:
            no, dono = pilha.pop()
            for filho in ast.iter_child_nodes(no):
                if isinstance(filho, ast.Call) and _abre_o_processo(filho, apelidos) and not _de_outro_programa(filho):
                    achados.add((relativo, dono or "<módulo>"))
                nome = filho.name if isinstance(filho,
                    (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) else ""
                pilha.append((filho, f"{dono}.{nome}" if dono and nome else nome or dono))
    return achados


def test_fora_da_lista_fechada_ninguem_abre_o_pactl():
    assert A_CATRACA_DO_PACTL_E_A_PORTA
    fora = _quem_abre_o_processo(RAIZ_S17) - set(OS_QUE_ABREM_COM_MOTIVO)
    assert sorted(fora) == []


def test_a_lista_fechada_nao_guarda_sobra():
    sobra = set(OS_QUE_ABREM_COM_MOTIVO) - _quem_abre_o_processo(RAIZ_S17)
    assert sorted(sobra) == []
    assert all(OS_QUE_ABREM_COM_MOTIVO.values())


_ARVORE_DE_MENTIRA_DA_CATRACA = {
    "escuta.py": 'import asyncio\n\nasync def escutar():\n    return await asyncio.create_subprocess_exec("pactl", "subscribe")\n',
    "apelido.py": 'import subprocess as _sp\nP = "pactl"\n\ndef rodar(argv):\n    return _sp.run(argv)\n',
    "grafo.py": 'import subprocess\nP = "pactl"\n\ndef ler():\n    return subprocess.run(["pw-dump"])\n',
    "solto.py": 'from subprocess import Popen as Abre\n\nclass Dono:\n    def abrir(self):\n        return Abre(["pactl", "info"])\n',
    "sem_pactl.py": 'import subprocess\n\ndef rodar(argv):\n    return subprocess.run(argv)\n',
    "caminho.py": 'import subprocess\n\ndef rodar():\n    return subprocess.run(["/usr/bin/pactl", "info"])\n',
    "frase.py": 'import subprocess\n\ndef rodar():\n    return subprocess.check_output("pactl info")\n',
    "ajuda.py": 'import subprocess\nA = "pactl_mudo"\n\ndef rodar(argv):\n    return subprocess.run(argv)\n',
}


def test_a_catraca_ve_o_asyncio_e_o_apelido_e_deixa_o_outro_programa(tmp_path: Path) -> None:
    for nome, texto in _ARVORE_DE_MENTIRA_DA_CATRACA.items():
        (tmp_path / nome).write_text(texto, encoding="utf-8")
    assert _quem_abre_o_processo(tmp_path) == {("escuta.py", "escutar"), ("apelido.py", "rodar"),
        ("solto.py", "Dono.abrir"), ("caminho.py", "rodar"), ("frase.py", "rodar")}


def test_o_canal_do_microfone_escreve_pela_porta(som_de_mentira):
    pedidos, escritas = som_de_mentira
    pedido = ["pactl", "set-source-mute", "hefesto_mic_00005c", "1"]
    assert canal._rodar_pactl(pedido) is True
    assert pedidos[0][0] == pedido and pedidos[0][1]["timeout"] == canal._TIMEOUT_PACTL_S
    assert escritas == [pedido]


class _EscutaDeMentira:
    def __init__(self) -> None:
        self.aberturas: list[tuple[tuple[Any, ...], dict[str, Any]]] = []

    async def __call__(self, *argv: Any, **opcoes: Any) -> Any:
        self.aberturas.append((argv, opcoes))
        return SimpleNamespace(stdout=None)


def test_a_escuta_da_porta_espera_o_recuo_do_pactl(recuo: _RelogioS21, monkeypatch: pytest.MonkeyPatch) -> None:
    escuta = _EscutaDeMentira()
    monkeypatch.setattr(ps.asyncio, "create_subprocess_exec", escuta)
    _estoura_pela_porta()
    assert asyncio.run(ps.abrir_a_escuta_do_som()) is None
    assert asyncio.run(mod_ouvinte._uma_volta(SimpleNamespace())) is False
    assert escuta.aberturas == []
    recuo.agora += bt.RECUO_PISO_S
    assert asyncio.run(ps.abrir_a_escuta_do_som()) is not None
    ((argv, opcoes),) = escuta.aberturas
    assert argv == ("pactl", "subscribe")
    assert opcoes["env"]["LC_ALL"] == "C" and opcoes["env"]["LANG"] == "C"
    assert opcoes["stdout"] is asyncio.subprocess.PIPE


def test_a_saida_escolhida_se_le_na_hora_e_a_rajada_numa_vez_so(monkeypatch: Any) -> None:
    lidos: list[Any] = []
    retrato = rs.RetratoDoSom(ler=lambda _argv: "[]")

    async def _linhas() -> Any:
        monkeypatch.setattr(retrato, "reler", lambda tipos: lidos.append({*tipos}))
        for quem in (b"server", b"server", b"sink"):
            yield b"Event 'change' on %s #0" % quem
            await asyncio.sleep(0.1)

    escuta = SimpleNamespace(stdout=_linhas(), kill=int, wait=lambda: asyncio.sleep(0))
    monkeypatch.setattr(rs, "RETRATO", retrato)
    monkeypatch.setattr(ps, "abrir_a_escuta_do_som", lambda: asyncio.sleep(0, escuta))
    monkeypatch.setattr(mod_ouvinte, "RAJADA_S", 3600.0)
    asyncio.run(mod_ouvinte._uma_volta(SimpleNamespace()))
    assert lidos == [{"server"}, {"server", "sinks"}]


@pytest.mark.parametrize("quem", [P1_S3, P2_S3])
def test_a_saida_escolhida_no_meio_da_leitura_leva_o_primeiro_som_inteiro(quem: str, monkeypatch: pytest.MonkeyPatch) -> None:
    padrao = ["alsa_output.pci-0000_09_00.1.hdmi-stereo"]
    retrato = rs.RetratoDoSom(ler=lambda _argv: f"Default Sink: {padrao[-1]}\nDefault Source: x\n")
    retrato.assumir()
    retrato.reler(["server"])
    monkeypatch.setattr(rs, "RETRATO", retrato)
    ler = retrato._ja_analisado

    def escolhem_no_meio(tipo: str) -> Any:
        if len(padrao) == 1:
            padrao.append(af.nome_do_sink(quem))
            retrato.reler(["server"])
        return ler(tipo)

    monkeypatch.setattr(retrato, "_ja_analisado", escolhem_no_meio)
    sub = mod.AltoFalanteSubsystem(fonte_de_controles=list)
    for _volta in range(2):
        sub._anotar_o_pc_inteiro([SimpleNamespace(uniq=u) for u in (P1_S3, P2_S3)])
    assert [u for u in (P1_S3, P2_S3) if not sub.so_efeitos(u)] == [quem]


class _ServidorQuePerdeOAvisoDoPadrao:

    def __init__(self, padrao: str) -> None:
        self.padrao, self.infos, self.escutas = padrao, 0, []
        self.durante_a_leitura: Callable[[], object] = int
        self.na_troca: Callable[[], object] = int
        self.mudo, self.saidas = False, "[]"

    def ler(self, argv: Sequence[str]) -> str | None:
        if tuple(argv) == ("pactl", "info"):
            self.infos += 1
            self.durante_a_leitura()
            return None if self.mudo else f"Default Sink: {self.padrao}\nDefault Source: x\n"
        if tuple(argv) == rs._LEITURA_DO_TIPO["sinks"]:
            return self.saidas
        return "{}" if tuple(argv) == rs._SONDA_DO_JSON else "[]"

    async def abrir(self) -> Any:
        if self.escutas:
            self.na_troca()
        fila: asyncio.Queue[bytes | None] = asyncio.Queue()
        escuta = SimpleNamespace(
            fila=fila, sabe=self.padrao, stdout=self._linhas(fila), kill=lambda: fila.put_nowait(None),
            wait=lambda: asyncio.sleep(0))
        self.escutas.append(escuta)
        return escuta

    @staticmethod
    async def _linhas(fila: Any) -> Any:
        while (linha := await fila.get()) is not None:
            yield linha

    def escolher(self, padrao: str, *, perdido: bool = False) -> None:
        self.padrao = padrao
        for escuta in self.escutas if not perdido else ():
            if escuta.sabe != padrao:
                escuta.sabe = padrao
                escuta.fila.put_nowait(b"Event 'change' on server #0")

    def avisar(self, linha: bytes) -> None:
        self.escutas[-1].fila.put_nowait(linha)

    def viver(self, monkeypatch: pytest.MonkeyPatch, roteiro: Callable[[], Any]) -> None:
        monkeypatch.setattr(rs, "RETRATO", rs.RetratoDoSom(ler=self.ler))
        monkeypatch.setattr(ps, "abrir_a_escuta_do_som", self.abrir)
        monkeypatch.setattr(mod_ouvinte, "RAJADA_S", 0.01)

        async def vida() -> None:
            volta = asyncio.create_task(mod_ouvinte._uma_volta(SimpleNamespace()))
            await asyncio.sleep(0.1)
            await roteiro()
            self.escutas[-1].kill()
            assert await asyncio.wait_for(volta, 5) is True

        asyncio.run(vida())


def _com_o_pc_inteiro(sub: Any, *uniqs: str) -> list[str]:
    sub._anotar_o_pc_inteiro([SimpleNamespace(uniq=u) for u in uniqs])
    return [u for u in uniqs if not sub.so_efeitos(u)]


@pytest.mark.parametrize("quem", [P1_S3, P2_S3])
def test_o_som_que_comeca_corrige_a_saida_que_o_servidor_nao_avisou(
        quem: str, monkeypatch: pytest.MonkeyPatch) -> None:
    servidor = _ServidorQuePerdeOAvisoDoPadrao("alsa_output.pci-0000_09_00.1.hdmi-stereo")
    sub = mod.AltoFalanteSubsystem(fonte_de_controles=list)
    vistos: list[list[str]] = []

    async def roteiro() -> None:
        servidor.escolher(af.nome_do_sink(quem), perdido=True)
        vistos.append(_com_o_pc_inteiro(sub, P1_S3, P2_S3))
        servidor.avisar(b"Event 'new' on sink-input #50")
        await asyncio.sleep(0.15)
        vistos.append(_com_o_pc_inteiro(sub, P1_S3, P2_S3))

    servidor.viver(monkeypatch, roteiro)
    assert vistos == [[], [quem]]


@pytest.mark.parametrize("em_duvida", [False, True])
def test_a_escuta_que_perdeu_um_aviso_e_trocada_e_ouve_a_escolha_seguinte(
        em_duvida: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    controle = af.nome_do_sink(P1_S3)
    servidor = _ServidorQuePerdeOAvisoDoPadrao(controle)
    sub = mod.AltoFalanteSubsystem(fonte_de_controles=list)
    vistos: list[list[str]] = []

    async def roteiro() -> None:
        servidor.mudo = em_duvida
        servidor.avisar(b"Event 'new' on sink #6")
        await asyncio.sleep(0.15)
        servidor.mudo = False
        servidor.escolher("alsa_output.usb-placa_de_mentira", perdido=True)
        servidor.avisar(b"Event 'new' on sink #7")
        await asyncio.sleep(0.15)
        vistos.append(_com_o_pc_inteiro(sub, P1_S3))
        servidor.escolher(controle)
        await asyncio.sleep(0.15)
        vistos.append(_com_o_pc_inteiro(sub, P1_S3))

    servidor.viver(monkeypatch, roteiro)
    assert vistos == [[], [P1_S3]]
    assert len(servidor.escutas) == 2


def test_a_troca_da_escuta_rele_o_que_mudou_no_meio_e_a_velha_que_caiu_sozinha_nao_leva_a_nova(
        monkeypatch: pytest.MonkeyPatch) -> None:
    servidor = _ServidorQuePerdeOAvisoDoPadrao("a")
    vistos: list[Any] = []

    def na_troca() -> None:
        servidor.saidas = '[{"index": 9, "name": "controle_que_chegou"}]'
        servidor.escutas[0].kill()

    async def roteiro() -> None:
        servidor.na_troca = na_troca
        servidor.escolher("b", perdido=True)
        servidor.avisar(b"Event 'new' on sink-input #7")
        await asyncio.sleep(0.15)
        vistos.append([no.nome for no in rs.RETRATO.nos("sinks") or ()])
        servidor.escolher("c")
        await asyncio.sleep(0.15)
        vistos.append(rs.RETRATO.padrao("sink"))

    servidor.viver(monkeypatch, roteiro)
    assert vistos == [["controle_que_chegou"], "c"]
    assert len(servidor.escutas) == 2


def test_o_aviso_que_chega_nao_troca_a_escuta_e_o_modulo_nao_rele_a_saida(monkeypatch: pytest.MonkeyPatch) -> None:
    servidor = _ServidorQuePerdeOAvisoDoPadrao("a")
    infos: list[int] = []

    async def roteiro() -> None:
        laco = asyncio.get_running_loop()

        def escolhem() -> None:
            servidor.durante_a_leitura, servidor.padrao = int, "b"
            laco.call_soon_threadsafe(servidor.escolher, "b")

        servidor.durante_a_leitura = escolhem
        servidor.avisar(b"Event 'new' on sink #7")
        await asyncio.sleep(0.15)
        infos.append(servidor.infos)
        servidor.avisar(b"Event 'new' on module #9")
        await asyncio.sleep(0.15)
        infos.append(servidor.infos)

    servidor.viver(monkeypatch, roteiro)
    assert infos[0] == infos[1]
    assert len(servidor.escutas) == 1


class _SomQueSomeEVolta:
    def __init__(self) -> None:
        self.nos: dict[int, tuple[str, dict[str, str]]] = {
            10: ("alsa_output.pci-0000_09_00.1.hdmi-stereo", {}),
            11: ("alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Wireless_Controller-00.HiFi", {}),
            12: ("bluez_output.caixa_de_mentira.1", {}),
            13: ("hefesto_som_APARELHOAAAAAA", {"hefesto.controle": "APARELHOAAAAAA"}),
            14: (eh.nome_do_endpoint(P1_S3), {"device.bus": "usb"}),
            15: ("alsa_output.pci-0000_0b_00.4.analog-stereo", {}),
            16: ("alsa_output.pci-0000_01_00.1.pro-output-3", {"alsa.id": "HDMI 0"}),
            17: ("easyeffects_sink", {})}
        self.padrao, self.mudo, self.lidas, self.infos = 10, False, 0, 0

    def ler(self, argv: Sequence[str]) -> str | None:
        if tuple(argv) == rs._SONDA_DO_JSON:
            return "{}"
        if tuple(argv) == ("pactl", "info"):
            self.infos += 1
            return f"Default Sink: {self.nos[self.padrao][0]}\nDefault Source: x\n"
        if tuple(argv) != tuple(pj.argv_json("sinks")):
            return "[]"
        self.lidas += 1
        return None if self.mudo else pj.texto(*(
            pj.no(i, nome, descricao="TV da Sala", props=props) for i, (nome, props) in self.nos.items()))

    def ouvir(self, monkeypatch: pytest.MonkeyPatch, *passos: Callable[[], object],
            o_padrao_antes: bool = False) -> list[list[dict[str, Any]]]:
        partes: list[list[dict[str, Any]]] = []

        async def linhas() -> Any:
            for passo in passos:
                antes = len(diario)
                passo()
                lidos = self.infos
                if o_padrao_antes:
                    yield b"Event 'change' on server #0"
                    while self.infos == lidos:
                        await asyncio.sleep(0)
                yield b"Event 'remove' on sink #10"
                if not o_padrao_antes:
                    yield b"Event 'change' on server #0"
                await asyncio.sleep(0.15)
                partes.append([{k: v for k, v in linha.items() if k != "log_level"}
                    for linha in diario[antes:] if linha["event"].startswith("som_saida_")])

        monkeypatch.setattr(rs, "RETRATO", rs.RetratoDoSom(ler=self.ler))
        escuta = SimpleNamespace(stdout=linhas(), kill=int, wait=lambda: asyncio.sleep(0))
        monkeypatch.setattr(ps, "abrir_a_escuta_do_som", lambda: asyncio.sleep(0, escuta))
        monkeypatch.setattr(mod_ouvinte, "RAJADA_S", 0.01)
        with capture_logs() as diario:
            assert asyncio.run(mod_ouvinte._uma_volta(SimpleNamespace())) is True
        return partes


def _linha_da_saida(que: str, tipo: str, *, padrao: bool = False, origem: str = "fora") -> dict[str, Any]:
    return {"event": f"som_saida_{que}", "tipo": tipo, "era_padrao": padrao, "origem": origem,
        "estimulo": {"sumiu": "som.saida_some", "voltou": "som.saida_volta"}[que]}


@pytest.mark.parametrize(("indice", "tipo", "origem"), [
    (11, "usb", "fora"), (12, "bluetooth", "fora"), (13, "hefesto", "servico"), (14, "hefesto", "servico"),
    (15, "computador", "fora"), (16, "hdmi", "fora"), (17, "outra", "fora")])
def test_a_saida_que_some_e_volta_diz_o_tipo_e_a_origem(
        indice: int, tipo: str, origem: str, monkeypatch: pytest.MonkeyPatch) -> None:
    som = _SomQueSomeEVolta()
    no = som.nos[indice]
    assert som.ouvir(monkeypatch, lambda: som.nos.pop(indice), lambda: som.nos.update({90: no})) == [
        [_linha_da_saida("sumiu", tipo, origem=origem)], [_linha_da_saida("voltou", tipo, origem=origem)]]


def test_a_tv_que_some_por_uns_segundos_deixa_linha_sem_o_nome(monkeypatch: pytest.MonkeyPatch) -> None:
    som = _SomQueSomeEVolta()
    tv = som.nos[10]

    def fica(padrao: int, **novos: tuple[str, dict[str, str]]) -> None:
        som.nos = {i: no for i, no in som.nos.items() if no != tv}
        som.nos.update({int(i[1:]): no for i, no in novos.items()})
        som.padrao, som.mudo = padrao, False

    passos = som.ouvir(monkeypatch, lambda: None, lambda: fica(15), lambda: fica(15, _20=tv),
        lambda: fica(20, _20=tv), lambda: setattr(som, "mudo", True), lambda: fica(21, _21=tv),
        lambda: fica(21, _21=tv, _22=("auto_null", {})))
    some, volta = (_linha_da_saida(que, "hdmi", padrao=True) for que in ("sumiu", "voltou"))
    assert passos == [[], [some], [volta], [], [], [some, volta], []]
    assert som.lidas == 1 + len(passos)
    for linha in (some, volta):
        assert logging_config.desce_o_estado_normal(None, "info", dict(linha)) == linha


@pytest.mark.parametrize("o_padrao_antes", [False, True])
@pytest.mark.parametrize("a_lista_falha", [False, True])
def test_a_padrao_que_some_sai_como_padrao_em_qualquer_ordem_dos_avisos(
        o_padrao_antes: bool, a_lista_falha: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    som = _SomQueSomeEVolta()
    tv = som.nos[10]

    def some() -> None:
        som.nos.pop(10)
        som.padrao, som.mudo = 15, a_lista_falha

    passos = som.ouvir(monkeypatch, some, lambda: setattr(som, "mudo", False),
        lambda: som.nos.update({20: tv}), lambda: som.nos.pop(20), o_padrao_antes=o_padrao_antes)
    sumiu, voltou = (_linha_da_saida(que, "hdmi", padrao=True) for que in ("sumiu", "voltou"))
    na_hora = [[], [sumiu]] if a_lista_falha else [[sumiu], []]
    assert passos == [*na_hora, [voltou], [_linha_da_saida("sumiu", "hdmi")]]


def test_a_saida_trocada_antes_de_sumir_nao_sai_como_padrao(monkeypatch: pytest.MonkeyPatch) -> None:
    som = _SomQueSomeEVolta()
    passos = som.ouvir(monkeypatch, lambda: setattr(som, "padrao", 15), lambda: som.nos.pop(10))
    assert passos == [[], [_linha_da_saida("sumiu", "hdmi")]]


def _sem_retrato(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rs, "responder", lambda _argv: None)


def _estoura(argv, **_opcoes):
    raise subprocess.TimeoutExpired(argv, 1.0)


@pytest.fixture
def som_de_mentira(monkeypatch):
    pedidos: list[tuple[list[str], dict]] = []
    escritas: list[list[str]] = []

    def rodar(argv, **opcoes):
        pedidos.append((list(argv), opcoes))
        return subprocess.CompletedProcess(argv, 0, stdout="fonte_a\n", stderr="")

    monkeypatch.setattr(ps.shutil, "which", _usr_bin)
    monkeypatch.setattr(ps.subprocess, "run", rodar)
    monkeypatch.setattr(rs, "escreveu", lambda argv: escritas.append(list(argv)))
    return pedidos, escritas


@pytest.fixture
def som_sem_retrato(som_de_mentira, monkeypatch):
    _sem_retrato(monkeypatch)
    return som_de_mentira[0]


def test_a_porta_roda_com_o_prazo_de_quem_chama_e_a_lingua_fixa(som_de_mentira):
    pedidos, escritas = som_de_mentira
    feito = ps.rodar_o_comando_do_som(["pactl", "get-default-source"], prazo=3.5)
    assert feito is not None and feito.stdout == "fonte_a\n"
    argv, opcoes = pedidos[0]
    assert argv == ["pactl", "get-default-source"]
    assert opcoes["timeout"] == 3.5
    assert opcoes["env"]["LC_ALL"] == "C" and opcoes["env"]["LANG"] == "C"
    assert escritas == [["pactl", "get-default-source"]]


def test_sem_o_programa_a_porta_nao_roda_nem_avisa(som_de_mentira, monkeypatch):
    pedidos, escritas = som_de_mentira
    monkeypatch.setattr(ps.shutil, "which", lambda _nome: None)
    assert ps.rodar_o_comando_do_som(["pactl", "info"], prazo=1.0) is None
    assert pedidos == [] and escritas == []


def test_o_estouro_sobe_para_quem_chama_e_o_retrato_e_avisado(som_de_mentira, monkeypatch):
    _pedidos, escritas = som_de_mentira

    monkeypatch.setattr(ps.subprocess, "run", _estoura)
    with pytest.raises(subprocess.TimeoutExpired):
        ps.rodar_o_comando_do_som(["pactl", "set-default-source", "x"], prazo=1.0)
    assert escritas == [["pactl", "set-default-source", "x"]]


def test_a_eleicao_roda_pela_porta_com_o_prazo_dela(som_sem_retrato, monkeypatch):
    pedidos = som_sem_retrato
    assert eleicao_de_microfone._rodar(["pactl", "get-default-source"]) == (0, "fonte_a")
    assert pedidos[0][1]["timeout"] == eleicao_de_microfone._TIMEOUT_S


def test_o_estouro_na_eleicao_vira_127(som_sem_retrato, monkeypatch):
    monkeypatch.setattr(ps.subprocess, "run", _estoura)
    assert eleicao_de_microfone._rodar(["pactl", "info"]) == (127, "")


@pytest.mark.parametrize(("modulo", "funcao"),
    [(af, "_rodar"), (bt, "_rodar"), (audio_saida, "rodar_leitura")])
def test_o_rodador_nao_abre_processo_por_conta_propria(modulo, funcao):
    fonte = _fonte_da_funcao(modulo, funcao)
    assert "rodar_o_comando_do_som" in fonte
    assert "subprocess.run(" not in fonte


def _fonte_da_funcao(modulo, funcao: str) -> str:
    texto = Path(modulo.__file__).read_text(encoding="utf-8")
    inicio = texto.index(f"\ndef {funcao}(")
    fim = texto.index("\ndef ", inicio + 1)
    return texto[inicio:fim]


def test_a_leitura_da_tela_devolve_a_saida_e_o_vazio_no_erro(som_sem_retrato, monkeypatch):
    pedidos = som_sem_retrato
    assert audio_saida.rodar_leitura(["pactl", "get-default-sink"]) == "fonte_a\n"
    assert pedidos[0][1]["timeout"] == audio_saida._TIMEOUT_LEITURA_S

    monkeypatch.setattr(ps.subprocess, "run", _estoura)
    assert audio_saida.rodar_leitura(["pactl", "get-default-sink"]) == ""


@pytest.mark.parametrize("modulo", [af, bt])
def test_o_rodador_cala_no_erro_e_marca_o_recuo_no_estouro(modulo, som_sem_retrato, monkeypatch):
    monkeypatch.setattr(bt, "PACTL", bt.RecuoDoPactl())
    pergunta = ["pactl", "list", "sinks", "short"]
    assert modulo._rodar(pergunta) == "fonte_a\n"

    def recusa(argv, **_opcoes):
        return subprocess.CompletedProcess(argv, 1, stdout="resto", stderr="recusado")

    monkeypatch.setattr(ps.subprocess, "run", recusa)
    assert modulo._rodar(pergunta) is None
    assert bt.pactl_mudo() is False

    monkeypatch.setattr(ps.subprocess, "run", _estoura)
    assert modulo._rodar(pergunta) is None
    assert bt.pactl_mudo() is True

    monkeypatch.setattr(ps.shutil, "which", lambda _nome: None)
    monkeypatch.setattr(bt, "PACTL", bt.RecuoDoPactl())
    assert modulo._rodar(pergunta) is None
    assert bt.pactl_mudo() is False


def test_a_fonte_padrao_do_servico_roda_pela_porta(som_sem_retrato, monkeypatch):
    pedidos = som_sem_retrato
    assert bt_mic.fonte_padrao_crua() == "fonte_a"
    argv, opcoes = pedidos[0]
    assert argv == ["pactl", "get-default-source"]
    assert opcoes["timeout"] == bt_mic._TIMEOUT_DO_PACTL_S


def test_a_fonte_padrao_sem_resposta_e_none(som_sem_retrato, monkeypatch):
    def recusa(argv, **_opcoes):
        return subprocess.CompletedProcess(argv, 1, stdout="", stderr="")

    monkeypatch.setattr(ps.subprocess, "run", recusa)
    assert bt_mic.fonte_padrao_crua() is None


def test_o_mudo_do_canal_roda_pela_porta_com_dois_segundos(som_sem_retrato, monkeypatch):
    pedidos = som_sem_retrato
    def mudo(argv, **opcoes):
        pedidos.append((list(argv), opcoes))
        return subprocess.CompletedProcess(argv, 0, stdout="Mute: yes\n", stderr="")

    monkeypatch.setattr(ps.subprocess, "run", mudo)
    assert hotkey._fonte_esta_muda("fonte_a") is True
    argv, opcoes = pedidos[0]
    assert argv == ["pactl", "get-source-mute", "fonte_a"]
    assert opcoes["timeout"] == 2.0


def test_o_mudo_sem_o_programa_e_none(som_sem_retrato, monkeypatch):
    monkeypatch.setattr(ps.shutil, "which", lambda _nome: None)
    assert hotkey._fonte_esta_muda("fonte_a") is None


def test_o_teste_do_microfone_le_as_fontes_pela_porta(som_sem_retrato, monkeypatch):
    pedidos = som_sem_retrato
    teste_do_microfone.fonte_do_controle("aabbcc000001")
    argv, opcoes = pedidos[0]
    assert argv == ["pactl", "list", "short", "sources"]
    assert opcoes["timeout"] == 5


P_S18 = (P1_S3, P2_S3, "aa:bb:cc:00:00:03", "aa:bb:cc:00:00:04")
SPDIF = "alsa_output.pci-0000_0b_00.4.iec958-stereo"
HDMI_S18 = "alsa_output.pci-0000_09_00.1.hdmi-stereo"


RADIO_S18, CABO_S18 = "bt", "usb"


_PORTAS = {SPDIF: ("iec958-stereo-output", "availability unknown", 736),
    HDMI_S18: ("hdmi-output-0", "available", 696)}


def _curtos(*nomes: str) -> str:
    return "".join(f"{i}\t{n}\tPipeWire\ts16le\tIDLE\n" for i, n in enumerate(nomes))


class _ServidorS18:
    def __init__(self) -> None:
        self.padrao = HDMI_S18
        self.sinks = [SPDIF, *(nome_do_sink(u) for u in P_S18), HDMI_S18]
        self.escritas: list[str] = []
        self.historico: list[str] = []

    def _json(self) -> str:
        fora: list[dict[str, Any]] = []
        for i, nome in enumerate(self.sinks):
            porta, disponivel, prioridade = _PORTAS.get(nome, (None, "", 10))
            fora.append({"index": i, "name": nome, "state": "SUSPENDED",
                         "properties": {"priority.session": str(prioridade)}, "active_port": porta,
                         "ports": [{"name": porta, "availability": disponivel}] if porta else []})
        return json.dumps(fora)

    def __call__(self, argv: list[str]) -> str:
        if argv[:2] == ["pactl", "get-default-sink"]:
            return self.padrao + "\n"
        if argv[:4] == ["pactl", "list", "sinks", "short"]:
            return _curtos(*self.sinks)
        if argv == ["pactl", "--format=json", "list", "sinks"]:
            return self._json()
        if argv[:2] == ["pactl", "set-default-sink"]:
            self.escritas.append(argv[2])
            if argv[2] in self.sinks:
                self.padrao = argv[2]
                self.historico = list(dict.fromkeys([argv[2], *self.historico]))
        return ""


class _Gerenciador:
    def __init__(self) -> None:
        self.nos: dict[str, Any] = {}

    def reconciliar(self, alvos: list[Any]) -> None:
        for controle in alvos:
            self.nos.setdefault(controle.uniq, object())


_OUTROS_PASSOS = ("_anotar_o_que_a_volta_viu", "_anotar_as_placas", "_anotar_o_pc_inteiro",
    "_casar_as_pontes")


class _MesaS18:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, transportes: tuple[str, ...],
            memoria: str = "") -> None:
        self.servidor = _ServidorS18()
        self.memoria = memoria
        self.reserva = ""
        self.rota = RotaDeSaida(runner=self.servidor, ler_memoria=lambda: self.memoria,
            gravar_memoria=lambda sink: setattr(self, "memoria", sink),
            ler_historico=lambda: self.servidor.historico, ler_reserva=lambda: self.reserva,
            gravar_reserva=lambda sink: setattr(self, "reserva", sink))
        self.transportes = dict(zip(P_S18, transportes, strict=True))
        self.na_lista: list[mod.ControleNaLista] = []
        self.sub = mod.AltoFalanteSubsystem(fonte_de_controles=lambda: self.na_lista,
            rota_de_saida=self.rota)
        self.gerenciador = _Gerenciador()
        for nome in _OUTROS_PASSOS:
            monkeypatch.setattr(self.sub, nome, lambda *_a: None)

    def lista(self, *fora: str) -> None:
        self.na_lista = [mod.ControleNaLista(u, f"/dev/hidraw{i}", t)
                         for i, (u, t) in enumerate(self.transportes.items()) if u not in fora]
        self.sub._pontes = {c.uniq: object() for c in self.na_lista if c.transporte == RADIO_S18}
        self.sub._nos_que_tocam = set(self.sub._pontes)

    def volta(self, vezes: int = 1) -> None:
        for _ in range(vezes):
            self.sub._reconciliar(self.gerenciador)

    def clicar(self, uniq: str, pc_inteiro: bool) -> audio_saida.DesfechoDaRota:
        if pc_inteiro:
            return audio_saida.mandar_o_som_do_pc(uniq, P_S18, rota=self.rota, runner=self.servidor)
        return audio_saida.devolver_o_som_do_pc(de=uniq, uniqs_na_mesa=P_S18, rota=self.rota,
            runner=self.servidor)


_MESAS = [(RADIO_S18,) * 4, (CABO_S18, RADIO_S18, CABO_S18, RADIO_S18), (CABO_S18,) * 4]


@pytest.mark.parametrize("transportes", _MESAS, ids=["radio", "misturada", "cabo"])
@pytest.mark.parametrize("dono", P_S18, ids=["p1", "p2", "p3", "p4"])
def test_o_padrao_volta_ao_hdmi_depois_dos_controles_sairem_e_voltarem(monkeypatch: pytest.MonkeyPatch, transportes: tuple[str, ...], dono: str) -> None:
    mesa = _MesaS18(monkeypatch, transportes)
    mesa.lista()
    mesa.volta()
    assert mesa.clicar(dono, pc_inteiro=True).ok
    assert mesa.servidor.padrao == nome_do_sink(dono) and mesa.memoria == HDMI_S18

    mesa.servidor.sinks.remove(HDMI_S18)
    mesa.lista(dono)
    mesa.volta(2)
    assert mesa.servidor.padrao == SPDIF
    assert mesa.memoria == HDMI_S18

    mesa.servidor.sinks.append(HDMI_S18)
    mesa.lista()
    mesa.volta()
    assert mesa.servidor.padrao == nome_do_sink(dono)
    assert mesa.memoria == HDMI_S18

    outros = [u for u in P_S18 if u != dono]
    mesa.lista(*outros)
    mesa.volta(3)
    mesa.lista()
    mesa.volta()
    assert mesa.servidor.padrao == nome_do_sink(dono)

    assert mesa.clicar(dono, pc_inteiro=False).ok
    assert mesa.servidor.padrao == HDMI_S18
    assert mesa.memoria == mesa.reserva == ""


@pytest.mark.parametrize("memoria", ["", HDMI_S18], ids=["sem_memoria", "memoria_velha"])
@pytest.mark.parametrize("transportes", _MESAS, ids=["radio", "misturada", "cabo"])
@pytest.mark.parametrize("dono", P_S18, ids=["p1", "p2", "p3", "p4"])
def test_o_controle_escolhido_no_painel_do_sistema_devolve_a_saida_usada_antes(
        monkeypatch: pytest.MonkeyPatch, transportes: tuple[str, ...], dono: str, memoria: str) -> None:
    mesa = _MesaS18(monkeypatch, transportes, memoria)
    mesa.lista()
    mesa.volta()
    no = nome_do_sink(dono)
    for escolha in (SPDIF, nome_do_sink(P_S18[dono == P_S18[0]]), no):
        mesa.servidor(["pactl", "set-default-sink", escolha])
    assert mesa.rota.estado(no).anterior == SPDIF
    for _ in range(2):
        mesa.lista(dono)
        mesa.volta(2)
        assert mesa.servidor.padrao == SPDIF
        mesa.lista()
        mesa.volta()
        assert mesa.servidor.padrao == no
    assert mesa.clicar(dono, pc_inteiro=False).ok
    assert mesa.servidor.padrao == SPDIF


_SAIU, _NO_P1, _NO_P2 = "alsa_output.saiu", nome_do_sink(P_S18[0]), nome_do_sink(P_S18[1])


@pytest.mark.parametrize(("historico", "memoria", "destino", "reserva"), [
    ([_NO_P1, _SAIU, _NO_P2, SPDIF], _SAIU, SPDIF, ""),
    ([_NO_P1, _NO_P2, SPDIF], _NO_P2, _NO_P2, ""),
    ([_NO_P1, _NO_P2], SPDIF, SPDIF, ""),
    ([], SPDIF, SPDIF, ""),
    (["\udcff"], _SAIU, HDMI_S18, HDMI_S18),
    (None, "", HDMI_S18, HDMI_S18),
])
def test_a_volta_le_o_historico_do_wireplumber_e_sem_ele_fica_na_prioridade(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, historico: list[str] | None, memoria: str,
        destino: str, reserva: str) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    if historico is not None:
        pasta = tmp_path / ".local/state/wireplumber"
        pasta.mkdir(parents=True)
        (pasta / "default-nodes").write_text("[default-nodes]\n" + "".join(
            f"default.configured.audio.sink{f'.{i - 1}' if i else ''}={nome}\n"
            for i, nome in enumerate(historico)), encoding="utf-8", errors="surrogateescape")
    servidor = _ServidorS18()
    servidor.padrao = _NO_P1
    rota = RotaDeSaida(runner=servidor, ler_memoria=lambda: memoria)
    assert rota.estado(_NO_P1).anterior == ("" if reserva else destino)
    assert rota.devolver_a_saida_de_um_no(_NO_P1) == servidor.padrao == destino
    assert audio_saida._ler_reserva() == reserva


@pytest.mark.parametrize("dono", P_S18, ids=["p1", "p2", "p3", "p4"])
def test_sem_memoria_a_devolucao_vai_a_porta_ligada_e_nao_a_primeira_da_lista(monkeypatch: pytest.MonkeyPatch, dono: str) -> None:
    mesa = _MesaS18(monkeypatch, (RADIO_S18,) * 4)
    mesa.servidor.padrao = nome_do_sink(dono)
    mesa.sub._pc_inteiro_no_controle = frozenset({mod._uniq_de_perfil(dono)})
    mesa.lista()
    for novo in (True, False):
        mesa.sub._volta_pedida = False
        mesa.volta()
        assert mesa.sub._volta_pedida is novo
    mesa.lista(dono)
    mesa.volta(2)
    assert mesa.servidor.padrao == HDMI_S18
    assert mesa.memoria == ""
    mesa.lista()
    mesa.volta()
    assert mesa.servidor.padrao == nome_do_sink(dono)
    assert mesa.memoria == ""
    assert mesa.clicar(dono, pc_inteiro=False).ok
    assert mesa.servidor.padrao == HDMI_S18
    assert mesa.clicar(dono, pc_inteiro=True).ok and mesa.reserva == ""


def test_a_medida_nunca_escolhe_a_porta_desligada_e_diz_o_criterio() -> None:
    servidor = _ServidorS18()
    curta = servidor(["pactl", "list", "sinks", "short"])
    no = nome_do_sink(P_S18[0])
    medida = saidas_de_volta(curta, servidor._json(), no)
    assert medida == [(HDMI_S18, "porta_disponivel"), (SPDIF, "prioridade")]
    desligado = servidor._json().replace('"available"', '"not available"')
    assert saidas_de_volta(curta, desligado, no) == [(SPDIF, "prioridade")]
    assert saidas_de_volta(curta, "", no) == [(SPDIF, "ordem_da_lista"), (HDMI_S18, "ordem_da_lista")]


_RAIZ = "Software\\\\Microsoft\\\\Windows\\\\CurrentVersion\\\\MMDevices\\\\Audio"


def _guid(n: int) -> str:
    return f"{{{uuid.UUID(int=0x5EED_0000_0000_4000_8000_0000_0000_0000 + n)}}}".upper()


AUSENTE_1, AUSENTE_2, AUSENTE_3 = _guid(1), _guid(2), _guid(3)


DUALSENSE_VIVO = _guid(4)
PLACA = _guid(5)
CASA_MORTO = _guid(6)
CASA_MORTO_CAPTURA = _guid(7)
CASA_VIVO = _guid(8)
FORA = _guid(9)
NO_MORTO = "hefesto_som_0000ab"
NO_VIVO = "hefesto_som_0000cd"
MONITOR_MORTO = ("alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Wireless_Controller_HEFESTO0000ab-00.HiFi__Speaker__sink.monitor")
NO_DO_CABO = ("alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Wireless_Controller-00.analog-surround-40")
NO_DA_PLACA = "alsa_output.pci-0000_0c_00.4.iec958-stereo"
VIVOS = {NO_VIVO, NO_DO_CABO, NO_DA_PLACA, NO_DA_PLACA + ".monitor"}


def _endpoint(fluxo: str, guid: str, estado: int, nome: str, *, carimbo: int = 1791398341) -> str:
    chave = f"{_RAIZ}\\\\{fluxo}\\\\{guid}"
    return (
        f"[{chave}] {carimbo}\n"
        "#time=1dd568b1f36bd5e\n"
        f'"DeviceState"=dword:{estado:08x}\n'
        "\n"
        f"[{chave}\\\\Properties] {carimbo}\n"
        "#time=1dd5688e7292660\n"
        f'"{{026e516e-b814-414b-83cd-02fe00000001}},2"="{nome}"\n'
        '"{1da5d803-d492-4edd-8c23-02fe00000002},0"=dword:00000001\n'
    )


def _sistema(*blocos: str) -> str:
    return ("WINE REGISTRY Version 2\n;; All keys relative to \\\\Machine\n\n#arch=win64\n\n" + "\n".join(blocos))


def _ks_velho() -> str:
    inst = "USB\\\\VID_054C&PID_0CE6\\\\HEFESTOKS&003&028&0"
    return (f"[System\\\\ControlSet001\\\\Enum\\\\{inst}] 1789000000\n" '"Class"="USB"\n' '"ContainerId"="{0ce6054c-0003-001c-0000-000000000000}"\n')


def _fora() -> str:
    return (f"[Software\\\\Fabricante\\\\Dispositivos\\\\{FORA}] 1780000000\n" '"DeviceState"=dword:00000004\n')


SISTEMA = _sistema(_endpoint("Render", AUSENTE_1, 4, "Alto-falante antigo"),
    _endpoint("Render", AUSENTE_2, 4, "HDMI que saiu"),
    _endpoint("Capture", AUSENTE_3, 4, "Microfone que saiu"),
    _endpoint("Render", DUALSENSE_VIVO, 1, "DualSense Wireless Controller"),
    _endpoint("Render", PLACA, 1, "Áudio interno Estéreo"),
    _endpoint("Render", CASA_MORTO, 1, "Alto-falante - Controle 2"),
    _endpoint("Capture", CASA_MORTO_CAPTURA, 1, "Monitor do controle que saiu"),
    _endpoint("Render", CASA_VIVO, 1, "Alto-falante - Controle 1"), _fora(), _ks_velho())


def _hex_do_guid(guid: str) -> str:
    return ",".join(f"{b:02x}" for b in uuid.UUID(guid).bytes_le)


def _mapa(fluxo: int, no: str, guid: str) -> str:
    return (
        f"[Software\\\\Wine\\\\Drivers\\\\winepulse.drv\\\\devices\\\\{fluxo},{no}] 1789956088\n"
        "#time=1dd496d1d224932\n"
        f'"guid"=hex:{_hex_do_guid(guid)}\n'
    )


def _usuario(*, padrao_saida: str = CASA_MORTO, padrao_entrada: str = DUALSENSE_VIVO) -> str:
    return (
        "WINE REGISTRY Version 2\n;; All keys relative to \\\\User\\\\S-1-5-21-0-0-0-1000\n\n"
        "#arch=win64\n\n"
        + "\n".join([
            "[Software\\\\Wine\\\\Drivers] 1789956088\n"
            f'"DefaultInput"="{{0.0.1.00000000}}.{padrao_entrada.lower()}"\n'
            f'"DefaultOutput"="{{0.0.0.00000000}}.{padrao_saida.lower()}"\n',
            _mapa(0, NO_DA_PLACA, PLACA),
            _mapa(0, NO_DO_CABO, DUALSENSE_VIVO),
            _mapa(0, NO_MORTO, CASA_MORTO),
            _mapa(1, MONITOR_MORTO, CASA_MORTO_CAPTURA),
            _mapa(0, NO_VIVO, CASA_VIVO),
        ])
    )


def _chaves(texto: str) -> list[str]:
    return [ks._cabecalho(b) for b in ks._blocos(texto)][1:]


def _com_guid(texto: str, guid: str) -> list[str]:
    return [c for c in _chaves(texto) if guid in c.upper()]


def _prefixo(tmp_path: Path, sistema: str = SISTEMA, usuario: str | None = None) -> Path:
    compat = tmp_path / "compatdata" / "9931993"
    (compat / "pfx").mkdir(parents=True)
    (compat / "pfx" / "system.reg").write_text(sistema, encoding="utf-8")
    (compat / "pfx" / "user.reg").write_text(_usuario() if usuario is None else usuario,
        encoding="utf-8")
    return compat


_PODA = ks.podar_o_som(SISTEMA, _usuario(), VIVOS)


class TestAPodaTiraSoOQueNaoExisteMais:
    def test_os_ausentes_e_os_nos_mortos_da_casa_saem_com_o_mapa(self) -> None:
        poda = _PODA
        for guid in (AUSENTE_1, AUSENTE_2, AUSENTE_3, CASA_MORTO, CASA_MORTO_CAPTURA):
            assert _com_guid(poda.sistema, guid) == []
        assert poda.usuario is not None
        assert NO_MORTO not in poda.usuario and MONITOR_MORTO not in poda.usuario
        assert poda.podados == 5

    def test_os_vivos_a_placa_e_os_blocos_do_ks_ficam_byte_a_byte(self) -> None:
        poda = _PODA
        for bloco in (_endpoint("Render", DUALSENSE_VIVO, 1, "DualSense Wireless Controller"),
                _endpoint("Render", PLACA, 1, "Áudio interno Estéreo"),
                _endpoint("Render", CASA_VIVO, 1, "Alto-falante - Controle 1"), _ks_velho()):
            assert bloco in poda.sistema
        assert poda.usuario is not None
        for fica in (_mapa(0, NO_DA_PLACA, PLACA), _mapa(0, NO_DO_CABO, DUALSENSE_VIVO),
                _mapa(0, NO_VIVO, CASA_VIVO)):
            assert fica in poda.usuario

    def test_a_chave_fora_do_som_com_devicestate_4_fica(self) -> None:
        poda = _PODA
        assert _fora() in poda.sistema

    def test_o_servidor_calado_poda_so_os_ausentes(self) -> None:
        poda = ks.podar_o_som(SISTEMA, _usuario(), None)
        assert poda.podados == 3
        assert _com_guid(poda.sistema, CASA_MORTO) and _com_guid(poda.sistema, CASA_VIVO)
        assert poda.usuario == _usuario()

    def test_o_padrao_que_aponta_para_um_podado_sai_e_o_do_vivo_fica(self) -> None:
        poda = _PODA
        assert poda.usuario is not None
        assert '"DefaultOutput"' not in poda.usuario
        assert f'"DefaultInput"="{{0.0.1.00000000}}.{DUALSENSE_VIVO.lower()}"' in poda.usuario

    def test_sem_nada_a_podar_os_dois_textos_voltam_iguais(self) -> None:
        sistema = _sistema(_endpoint("Render", PLACA, 1, "Áudio interno Estéreo"), _fora())
        usuario = _usuario(padrao_saida=PLACA)
        poda = ks.podar_o_som(sistema, usuario, VIVOS | {NO_MORTO, MONITOR_MORTO})
        assert (poda.sistema, poda.usuario, poda.podados) == (sistema, usuario, 0)


def _aplicar(compat: Path, carimbo: int = 1, **como: Any) -> Any:
    return ks.aplicar(compat, controles=[], proc=compat.parent.parent / "proc", carimbo=carimbo,
        **({"podar": True, "vivos": VIVOS} | como))


def _reg(compat: Path, nome: str) -> str:
    return (compat / "pfx" / nome).read_text(encoding="utf-8")


class TestOCuradorPodaComAsMesmasTravas:
    def test_o_lancamento_poda_os_dois_registros_com_backup(self, tmp_path: Path) -> None:
        compat = _prefixo(tmp_path)
        r = _aplicar(compat)
        assert (r.escreveu, r.podados) == (True, 5)
        assert _reg(compat, "system.reg.bak.hefesto-audio-ks") == SISTEMA
        assert _reg(compat, "user.reg.bak.hefesto-audio-ks") == _usuario()
        usuario = _reg(compat, "user.reg")
        assert NO_MORTO not in usuario and NO_VIVO in usuario
        sistema = _reg(compat, "system.reg")
        assert _com_guid(sistema, AUSENTE_1) == [] and _com_guid(sistema, CASA_VIVO)

    def test_o_segundo_lancamento_nao_tem_o_que_podar(self, tmp_path: Path) -> None:
        compat = _prefixo(tmp_path)
        _aplicar(compat)
        r = _aplicar(compat, 2)
        assert (r.escreveu, r.podados) == (False, 0)

    def test_com_o_wineserver_vivo_nada_se_escreve(self, tmp_path: Path) -> None:
        compat = _prefixo(tmp_path)
        proc = tmp_path / "proc" / "4242"
        proc.mkdir(parents=True)
        (proc / "comm").write_text("wineserver\n")
        (proc / "environ").write_bytes(f"WINEPREFIX={compat / 'pfx'}\0".encode())
        r = _aplicar(compat)
        assert (r.motivo, r.escreveu, r.podados) == ("ocupado", False, 0)
        assert _reg(compat, "system.reg") == SISTEMA
        assert _reg(compat, "user.reg") == _usuario()
        assert not list((compat / "pfx").glob("*.bak.hefesto-audio-ks"))

    def test_sem_podar_o_registro_do_som_fica_como_estava(self, tmp_path: Path) -> None:
        compat = _prefixo(tmp_path)
        r = ks.aplicar(compat, controles=[], proc=tmp_path / "proc", carimbo=1)
        assert r.podados == 0
        assert _com_guid(_reg(compat, "system.reg"), AUSENTE_1)
        assert _reg(compat, "user.reg") == _usuario()

    def test_a_cli_do_lancamento_poda_e_diz_a_contagem(self, tmp_path: Path,
            monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
        compat = _prefixo(tmp_path)
        monkeypatch.setattr(ks, "controles_do_registro", lambda *a, **k: [])
        monkeypatch.setattr(ks, "nos_vivos", lambda *a, **k: set(VIVOS))
        monkeypatch.setattr(ks, "wineserver_do_prefixo_vivo", lambda *a, **k: False)
        assert ks.main(["--prefixo", str(compat)]) == 0
        assert "podados=5" in capsys.readouterr().out

    def test_a_lista_dos_vivos_le_sinks_e_sources(self) -> None:
        respostas = {"sinks": f'[{{"index": 1, "name": "{NO_VIVO}"}}]',
            "sources": f'[{{"index": 2, "name": "{NO_VIVO}.monitor"}}]'}
        assert ks.nos_vivos(lambda argv: respostas[argv[-1]]) == {NO_VIVO, NO_VIVO + ".monitor"}
        assert ks.nos_vivos(lambda argv: None) is None


class TestOData4VelhoNaoMandaNoControleNovo:
    @staticmethod
    def _com_container(d4: bytes) -> str:
        g = (0x0CE6054C).to_bytes(4, "little") + (3).to_bytes(2, "little")
        g += (28).to_bytes(2, "little") + d4
        blob = ",".join(f"{b:02x}" for b in bytes.fromhex("4800efbe01000000") + g)
        chave = f"{_RAIZ}\\\\Render\\\\{DUALSENSE_VIVO}\\\\Properties"
        return (f"[{chave}] 1\n" f'"{{8c7ed206-3f8a-4827-b3ab-ae9e1faefc6c}},2"=hex:{blob}\n')

    def test_a_entrada_velha_do_mesmo_par_nao_e_colhida(self) -> None:
        novo = ks.Controle(pid=0x0CE6, bus=3, dev=28, usec=222)
        texto = _sistema(self._com_container((111).to_bytes(8, "little")))
        assert ks.data4_do_dono(texto, novo) == []
        assert ks.variantes_de_data4(novo, ks.data4_do_dono(texto, novo)) == [bytes(8),
            (222).to_bytes(8, "little")]

    def test_a_entrada_do_proprio_controle_continua_mandando(self) -> None:
        novo = ks.Controle(pid=0x0CE6, bus=3, dev=28, usec=222)
        texto = _sistema(self._com_container((222).to_bytes(8, "little")))
        assert ks.data4_do_dono(texto, novo) == [(222).to_bytes(8, "little")]

    def test_o_container_em_texto_tambem_passa_pelo_filtro(self) -> None:
        novo = ks.Controle(pid=0x0CE6, bus=3, dev=28, usec=222)
        velho = ks.container_id(novo, (111).to_bytes(8, "little"))
        texto = _sistema(f'[System\\\\Velho] 1\n"ContainerId"="{velho}"\n')
        assert ks.data4_do_dono(texto, novo) == []


TAXA = tj.TAXA
P1_S20 = "aa:bb:cc:00:00:61"
P2_S20 = "aa:bb:cc:00:00:62"
P3 = "aa:bb:cc:00:00:63"
P4 = "aa:bb:cc:00:00:64"
QUATRO = (P1_S20, P2_S20, P3, P4)
BYTES_POR_SEGUNDO = TAXA * tj.CANAIS * 2


def _som_s20(segundos: float, nivel: float = 0.02, semente: int = 5) -> list[list[float]]:
    sorteio = random.Random(semente)
    return [[sorteio.gauss(0, nivel), sorteio.gauss(0, nivel)] for _ in range(int(segundos * TAXA))]


def _estalo(quadros: list[list[float]], em_s: float, dura_s: float, forca: float = 0.7) -> None:
    sorteio = random.Random(13)
    inicio = int(em_s * TAXA)
    duracao = int(dura_s * TAXA)
    for k in range(min(duracao, len(quadros) - inicio)):
        amostra = sorteio.uniform(-1, 1) * forca * math.exp(-3 * k / duracao)
        quadros[inicio + k][0] += amostra
        quadros[inicio + k][1] += amostra


def _pcm_s20(quadros: list[list[float]]) -> bytes:
    planos = [max(-32767, min(32767, int(v * 32767))) for q in quadros for v in q]
    return struct.pack(f"<{len(planos)}h", *planos)


def _ouvir(pcm: bytes, pedaco: int, detector: tj.DetectorDeTransiente) -> list[tj.Transiente]:
    achados: list[tj.Transiente] = []
    for i in range(0, len(pcm), pedaco):
        parte = pcm[i:i + pedaco]
        achados += detector.ouvir(parte, (i + len(parte)) / BYTES_POR_SEGUNDO)
    return achados


def _um_recorte(dura_s: float, pedaco: int = tj.BYTES_POR_JANELA * 4) -> tj.Recorte:
    quadros = _som_s20(0.6)
    _estalo(quadros, 0.3, dura_s)
    achados = _ouvir(_pcm_s20(quadros), pedaco, tj.DetectorDeTransiente(recortar=True))
    assert len(achados) == 1
    recorte = achados[0].recorte
    assert recorte is not None and recorte.pronto
    return recorte


def _ultimo_quadro(pcm: bytes) -> tuple[int, int]:
    return struct.unpack("<2h", pcm[-4:])


def test_o_som_que_nao_acaba_e_cortado_em_80_ms_e_termina_em_silencio() -> None:
    recorte = _um_recorte(dura_s=0.4)
    assert recorte.duracao_s == pytest.approx(tj.RECORTE_MAXIMO_S)
    assert _ultimo_quadro(recorte.pcm) == (0, 0)


def test_o_estalo_curto_fecha_quando_cai_sem_passar_do_minimo() -> None:
    recorte = _um_recorte(dura_s=0.004)
    assert tj.RECORTE_MINIMO_S <= recorte.duracao_s < tj.RECORTE_MAXIMO_S
    assert _ultimo_quadro(recorte.pcm) == (0, 0)


def test_o_recorte_traz_o_proprio_estalo_e_nao_o_fundo() -> None:
    recorte = _um_recorte(dura_s=0.02)
    amostras = struct.unpack(f"<{len(recorte.pcm) // 2}h", recorte.pcm)
    assert max(abs(a) for a in amostras[:200]) > 0.3 * 32767


def test_o_pedaco_torto_do_cano_da_o_mesmo_recorte() -> None:
    reto = _um_recorte(dura_s=0.05)
    torto = _um_recorte(dura_s=0.05, pedaco=1234)
    assert torto.pcm == reto.pcm


def test_sem_pedido_de_recorte_o_estalo_vem_sem_ele() -> None:
    quadros = _som_s20(0.6)
    _estalo(quadros, 0.3, 0.02)
    achados = _ouvir(_pcm_s20(quadros), tj.BYTES_POR_JANELA * 4, tj.DetectorDeTransiente())
    assert [a.recorte for a in achados] == [None]


def test_o_fluxo_que_acaba_no_meio_fecha_o_recorte_em_silencio() -> None:
    quadros = _som_s20(0.32)
    _estalo(quadros, 0.3, 0.4)
    detector = tj.DetectorDeTransiente(recortar=True)
    achados = _ouvir(_pcm_s20(quadros), tj.BYTES_POR_JANELA, detector)
    recorte = achados[0].recorte
    assert recorte is not None and not recorte.pronto
    detector.fechar_o_recorte()
    assert recorte.pronto and recorte.duracao_s <= tj.RECORTE_MAXIMO_S
    assert _ultimo_quadro(recorte.pcm) == (0, 0)


class _RelogioS20:
    def __init__(self) -> None:
        self.agora = 100.0

    def __call__(self) -> float:
        return self.agora


class _ServidorS20:
    def __init__(self, resposta: bool | None = False) -> None:
        self.resposta = resposta
        self.perguntas = 0

    def __call__(self, sink: str, rotulo: str) -> bool | None:
        self.perguntas += 1
        return self.resposta


def _nenhum_processo(*_a: Any, **_k: Any) -> Any:
    raise AssertionError("a régua das decisões não abre processo de som")


def _tocador(servidor: _ServidorS20, relogio: _RelogioS20 | None = None) -> tj.TocadorDoEstalo:
    tocador = tj.TocadorDoEstalo("hefesto_som_APARELHOTESTE", o_jogo_toca=servidor,
        argv_de=lambda _s, _r: [], lancar=_nenhum_processo, conferir=lambda _r: None,
        relogio=relogio or _RelogioS20())
    tocador.parar()
    return tocador


def _drenar(tocador: tj.TocadorDoEstalo, blocos: int = 12) -> bytes:
    return b"".join(tocador.proximo_bloco() for _ in range(blocos))


def test_o_estalo_toca_inteiro_e_depois_vem_silencio() -> None:
    recorte = _um_recorte(dura_s=0.4)
    tocador = _tocador(_ServidorS20(False))
    tocador.tocar(recorte)
    saida = _drenar(tocador)
    assert saida.startswith(recorte.pcm)
    assert saida[len(recorte.pcm):] == bytes(len(saida) - len(recorte.pcm))
    assert tocador.contadores["tocados"] == 1


@pytest.mark.parametrize("resposta", [True, None], ids=["o-jogo-toca", "nao-sei"])
def test_com_o_jogo_tocando_no_no_o_estalo_cala(resposta: bool | None) -> None:
    tocador = _tocador(_ServidorS20(resposta))
    tocador.tocar(_um_recorte(dura_s=0.02))
    assert _drenar(tocador) == bytes(12 * tj.BYTES_DO_BLOCO)
    assert tocador.contadores == {"pedidos": 1, "tocados": 0, "calados_pelo_jogo": 1,
        "atrasados": 0}


def test_o_recorte_que_nao_fecha_no_prazo_nao_toca() -> None:
    relogio = _RelogioS20()
    tocador = _tocador(_ServidorS20(False), relogio)
    aberto = tj.Recorte(relogio.agora)
    tocador.tocar(aberto)
    assert tocador.proximo_bloco() == bytes(tj.BYTES_DO_BLOCO)
    relogio.agora += tj.PRAZO_DO_RECORTE_S + 0.01
    tocador.proximo_bloco()
    aberto.acrescentar(b"\x10\x00" * (tj.BYTES_POR_JANELA // 2), 0.5)
    aberto.fechar()
    assert _drenar(tocador) == bytes(12 * tj.BYTES_DO_BLOCO)
    assert tocador.contadores["atrasados"] == 1 and not tocador.em_curso


def test_a_guarda_do_jogo_pergunta_uma_vez_por_segundo() -> None:
    relogio = _RelogioS20()
    servidor = _ServidorS20(False)
    tocador = _tocador(servidor, relogio)
    for _ in range(5):
        tocador.tocar(_um_recorte(dura_s=0.02))
        _drenar(tocador)
        relogio.agora += 0.1
    assert servidor.perguntas == 1
    relogio.agora += tj.VALIDADE_DA_GUARDA_S
    tocador.tocar(_um_recorte(dura_s=0.02))
    _drenar(tocador)
    assert servidor.perguntas == 2


class _ProcDeMentira:
    def __init__(self) -> None:
        leitura, escrita = os.pipe()
        self.stdin = os.fdopen(escrita, "wb", buffering=0)
        self._leitura = leitura
        self.recebido = bytearray()
        self._morto = threading.Event()
        self._fechado = False
        self._fio = threading.Thread(target=self._ler, daemon=True)
        self._fio.start()

    def _ler(self) -> None:
        while True:
            try:
                pedaco = os.read(self._leitura, 4096)
            except OSError:
                break
            if not pedaco:
                break
            self.recebido += pedaco
            time.sleep(0.005)
        self._morto.set()

    def poll(self) -> int | None:
        return 0 if self._morto.is_set() else None

    def kill(self) -> None:
        self.stdin.close()

    def wait(self, timeout: float | None = None) -> int:
        self._morto.wait(timeout)
        if not self._fechado:
            self._fechado = True
            os.close(self._leitura)
        return 0


class _Lancador:
    def __init__(self) -> None:
        self.argvs: list[list[str]] = []
        self.procs: list[_ProcDeMentira] = []

    def __call__(self, argv: list[str], **_k: Any) -> _ProcDeMentira:
        self.argvs.append(list(argv))
        proc = _ProcDeMentira()
        self.procs.append(proc)
        return proc


def _esperar(condicao: Any, prazo_s: float = 3.0) -> bool:
    fim = time.monotonic() + prazo_s
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.01)
    return condicao()


def test_o_tocador_de_pe_entrega_o_estalo_ao_no_e_sai_depois_da_folga() -> None:
    lancar = _Lancador()
    sink = "hefesto_som_APARELHOTESTE"
    tocador = tj.TocadorDoEstalo(sink, o_jogo_toca=_ServidorS20(False), argv_de=lambda s,
        r: ["tocador-de-mentira", s, r], lancar=lancar, conferir=lambda _r: sink, folga_s=0.3)
    recorte = _um_recorte(dura_s=0.4)
    try:
        tocador.tocar(recorte)
        assert _esperar(lambda: lancar.procs and recorte.pcm in bytes(lancar.procs[0].recebido))
        assert lancar.argvs == [["tocador-de-mentira", sink, tj.rotulo_do_estalo(sink)]]
        assert _esperar(lambda: tocador._proc is None)
    finally:
        tocador.parar()


def test_o_tocador_ligado_a_outro_no_morre_e_fica_recusado() -> None:
    lancar = _Lancador()
    tocador = tj.TocadorDoEstalo("hefesto_som_APARELHOTESTE", o_jogo_toca=_ServidorS20(False),
        argv_de=lambda s, r: ["tocador-de-mentira"], lancar=lancar,
        conferir=lambda _r: "a_caixa_da_sala", folga_s=5.0)
    try:
        tocador.tocar(_um_recorte(dura_s=0.02))
        assert _esperar(lambda: tocador.recusado)
        assert _esperar(lambda: tocador._proc is None)
        tocador.tocar(_um_recorte(dura_s=0.02))
        time.sleep(0.2)
        assert len(lancar.procs) == 1
    finally:
        tocador.parar()


def _so(*binarios: str) -> Any:
    return lambda nome: f"/usr/bin/{nome}" if nome in binarios else None


def test_o_comando_mira_o_no_do_controle_e_nunca_cai_na_saida_padrao() -> None:
    sink, rotulo = "hefesto_som_APARELHOTESTE", "hefesto-tato-estalo-x"
    pw = tj.argv_do_estalo(sink, rotulo, serial=77, achar=_so("pw-cat", "pacat"))
    assert pw[0] == "pw-cat" and "--target=77" in pw and "--channels=2" in pw
    propriedades = pw[pw.index("-P") + 1]
    for p in ("node.dont-fallback=true", "node.dont-reconnect=true", f"node.name={rotulo}",
            "state.restore-target=false"):
        assert p in propriedades
    pa = tj.argv_do_estalo(sink, rotulo, serial=None, achar=_so("pw-cat", "pacat"))
    assert pa[0] == "pacat" and f"--device={sink}" in pa
    assert "--property=node.dont-fallback=true" in pa
    assert tj.argv_do_estalo(sink, rotulo, serial=None, achar=_so("pw-cat")) == []


def _no_s20(indice: int, nome: str) -> Any:
    return SimpleNamespace(indice=indice, nome=nome)


def _fluxo_s20(alvo: int, nome: str) -> Any:
    return SimpleNamespace(alvo=str(alvo), propriedades={"node.name": nome})


def test_a_guarda_ve_o_jogo_no_no_e_nao_conta_o_proprio_estalo() -> None:
    sink, rotulo = "hefesto_som_APARELHOTESTE", "hefesto-tato-estalo-x"
    nos = [_no_s20(40, sink), _no_s20(41, "a_caixa_da_sala")]
    assert not tj.outro_fluxo_no_no(nos, [_fluxo_s20(40, rotulo), _fluxo_s20(41, "jogo")], sink, rotulo)
    assert tj.outro_fluxo_no_no(nos, [_fluxo_s20(40, rotulo), _fluxo_s20(40, "jogo")], sink, rotulo)


class _TocadorAnotando:
    def __init__(self) -> None:
        self.recortes: list[Any] = []

    def tocar(self, recorte: Any) -> None:
        self.recortes.append(recorte)


class _Som:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, com_no: tuple[str, ...]) -> None:
        self.sub = AltoFalanteSubsystem(gerenciador=SimpleNamespace())
        self.sub._gerenciador = SimpleNamespace(nos={u.replace(":", ""): object() for u in com_no})
        self.tocadores: dict[str, _TocadorAnotando] = {}
        monkeypatch.setattr(self.sub, "_tocador_do_estalo", self._tocador)

    def _tocador(self, sink: str) -> _TocadorAnotando:
        return self.tocadores.setdefault(sink, _TocadorAnotando())

    def tocados(self) -> dict[str, int]:
        return {s: len(t.recortes) for s, t in self.tocadores.items() if t.recortes}


def test_cada_controle_toca_o_estalo_no_proprio_no(monkeypatch: pytest.MonkeyPatch) -> None:
    som = _Som(monkeypatch, QUATRO)
    for uniq in QUATRO:
        assert som.sub.tocar_o_estalo(uniq, tj.Recorte(0.0))
    assert som.tocados() == {nome_do_sink(u.replace(":", "")): 1 for u in QUATRO}


def test_sem_no_de_som_o_estalo_nao_toca(monkeypatch: pytest.MonkeyPatch) -> None:
    som = _Som(monkeypatch, (P1_S20,))
    assert not som.sub.tocar_o_estalo(P2_S20, tj.Recorte(0.0))
    assert som.tocados() == {}


def test_no_radio_com_a_vaga_recusada_o_estalo_cede(monkeypatch: pytest.MonkeyPatch) -> None:
    som = _Som(monkeypatch, (P1_S20, P2_S20))
    som.sub._esperando_vaga = frozenset({(P1_S20.replace(":", ""), "som")})
    assert not som.sub.tocar_o_estalo(P1_S20, tj.Recorte(0.0))
    assert som.sub.tocar_o_estalo(P2_S20, tj.Recorte(0.0))
    assert som.tocados() == {nome_do_sink(P2_S20.replace(":", "")): 1}


def test_no_radio_com_a_ponte_cedendo_o_estalo_cede(monkeypatch: pytest.MonkeyPatch) -> None:
    som = _Som(monkeypatch, (P1_S20,))
    chave = P1_S20.replace(":", "")
    vaga = SimpleNamespace(cedendo=True)
    som.sub._pontes[chave] = object()
    som.sub._vaga_da_ponte = {chave: vaga}
    assert not som.sub.tocar_o_estalo(P1_S20, tj.Recorte(0.0))
    vaga.cedendo = False
    assert som.sub.tocar_o_estalo(P1_S20, tj.Recorte(0.0))
    assert som.tocados() == {nome_do_sink(chave): 1}


class _Ouvido:
    def __init__(self) -> None:
        self.estalos: list[tj.Transiente] = []
        self.ouvindo = True
        self.comecou = 0

    def comecar(self) -> None:
        self.comecou += 1

    def tirar(self) -> list[tj.Transiente]:
        estalos, self.estalos = self.estalos, []
        return estalos


class _Pad:
    def __init__(self) -> None:
        self.backend = "uhid"
        self.visto_ha_s: dict[str, float] = {}
        self.game_open = True


class _Leitor:
    def __init__(self) -> None:
        self.r2_raw = 0

    def snapshot(self) -> Any:
        return SimpleNamespace(l2_raw=0, r2_raw=self.r2_raw)


class _AltoFalante:
    def __init__(self) -> None:
        self.estalos: list[tuple[str, Any]] = []
        self.toques: list[str] = []

    def tocar_o_estalo(self, uniq: str, recorte: Any) -> bool:
        self.estalos.append((uniq, recorte))
        return True

    def tocar_o_toque(self, uniq: str, energia: float, lado: str, duracao_ms: int) -> bool:
        self.toques.append(uniq)
        return True


class _MesaS20:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, jogadores: tuple[str, ...],
            receita: tv.Receita) -> None:
        monkeypatch.setattr(tv, "receita_ativa", lambda _d: receita)
        monkeypatch.setattr(tv, "escolhas_ativas",
            lambda _d: {u.replace(":", "").lower(): "do_estilo" for u in jogadores})
        self.leitores = {uniq: _Leitor() for uniq in jogadores[1:]}
        self.pads = {uniq: _Pad() for uniq in jogadores}
        self.alto_falante = _AltoFalante()
        self.daemon = SimpleNamespace(
            controller=SimpleNamespace(primary_uniq=jogadores[0]),
            _last_state=SimpleNamespace(l2_raw=0, r2_raw=0),
            _gamepad_device=self.pads[jogadores[0]],
            _coop_manager=SimpleNamespace(
                _players={
                    uniq: SimpleNamespace(vpad=self.pads[uniq], reader=leitor)
                    for uniq, leitor in self.leitores.items()
                }
            ),
            _alto_falante_subsystem=self.alto_falante,
            display_authority="game",
        )
        self.motor = tv.TatoVivo(tv.atuadores_de_producao(self.daemon))
        self.daemon._tato_vivo = self.motor
        self.ouvido = _Ouvido()
        self.motor.ouvido = self.ouvido
        self.passo = tv.Passo(self.daemon, self.motor)
        self.agora = 0.0
        self.passo(self.agora)

    def gatilho(self, uniq: str, valor: int) -> None:
        if uniq == self.daemon.controller.primary_uniq:
            self.daemon._last_state = SimpleNamespace(l2_raw=0, r2_raw=valor)
        else:
            self.leitores[uniq].r2_raw = valor

    def tique(self, segundos: float = tv.INTERVALO_S) -> None:
        self.agora += segundos
        self.passo(self.agora)

    def estalo(self, atraso_s: float = 0.08) -> tj.Recorte:
        recorte = tj.Recorte(self.agora + atraso_s)
        self.ouvido.estalos.append(tj.Transiente(self.agora + atraso_s, "centro", 0.8, recorte))
        self.tique(atraso_s)
        return recorte


_NO_CONTROLE = tv.Receita(som_no_controle=True)


def test_com_um_controle_o_recorte_vai_ao_alto_falante_dele(monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _MesaS20(monkeypatch, (P1_S20,), _NO_CONTROLE)
    recorte = mesa.estalo()
    assert mesa.alto_falante.estalos == [(P1_S20, recorte)]
    assert mesa.ouvido.comecou >= 1
    assert mesa.alto_falante.toques == []


def test_com_quatro_o_recorte_vai_so_a_quem_atirou(monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _MesaS20(monkeypatch, QUATRO, _NO_CONTROLE)
    mesa.estalo()
    assert mesa.alto_falante.estalos == []
    for uniq in (P2_S20, P4):
        mesa.gatilho(uniq, 255)
        mesa.tique()
        mesa.gatilho(uniq, 0)
        mesa.estalo()
        mesa.tique(0.5)
    assert [u for u, _r in mesa.alto_falante.estalos] == [P2_S20, P4]


def test_o_jogo_que_manda_audio_ao_controle_gera_zero_estalo(monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _MesaS20(monkeypatch, (P1_S20,), _NO_CONTROLE)
    mesa.pads[P1_S20].visto_ha_s = {"audio_do_jogo": 0.1}
    mesa.estalo()
    assert mesa.alto_falante.estalos == []


def test_no_modo_nativo_o_recorte_nao_toca(monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _MesaS20(monkeypatch, (P1_S20,), _NO_CONTROLE)
    mesa.daemon._gamepad_device = None
    mesa.estalo()
    assert mesa.alto_falante.estalos == []


def test_nasce_desligado_sem_a_receita_nada_toca_nem_ouve(monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _MesaS20(monkeypatch, (P1_S20,), tv.Receita(vibracao_por_tiro=True))
    mesa.estalo()
    assert mesa.alto_falante.estalos == []
    assert mesa.ouvido.comecou == 0
    assert tv.Receita().som_no_controle is False


def test_o_lado_do_som_sem_o_som_no_controle_nao_toca_o_recorte(monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _MesaS20(monkeypatch, (P1_S20,), tv.Receita(lado_do_som=True))
    mesa.estalo()
    assert mesa.alto_falante.estalos == []
    assert mesa.alto_falante.toques == [P1_S20]


def test_o_ouvido_recorta_so_quando_a_receita_pede_o_som_no_controle() -> None:
    pedido = {"recortar": False}
    ouvido = tj.OuvidoDoJogo(lambda: True, achar_o_fluxo=lambda: None,
        recortar=lambda: pedido["recortar"])
    ouvido.uma_volta()
    assert ouvido.detector.recortar is False
    pedido["recortar"] = True
    ouvido.uma_volta()
    assert ouvido.detector.recortar is True


DELE = "e8:47:3a:00:00:5c"
CANAL_DELE = "hefesto_mic_00005c"


class _RelogioS21:
    def __init__(self) -> None:
        self.agora = 1000.0

    def __call__(self) -> float:
        return self.agora


@pytest.fixture()
def recuo(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> _RelogioS21:
    relogio = _RelogioS21()
    monkeypatch.setattr(bt, "PACTL", bt.RecuoDoPactl(relogio=relogio))
    monkeypatch.setattr(bt.shutil, "which", lambda _nome: "/usr/bin/pactl")
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    return relogio


def _sobe_o_som(runner: Any) -> bool:
    return af.SinkVirtualPipeWire(uniq=DELE, runner=runner).iniciar()


def _sobe_o_mic(runner: Any) -> bool:
    return bt.SourceVirtualPipeWire(nome=CANAL_DELE, descricao="Teste", runner=runner).iniciar()


def _mudo_em_recuo(monkeypatch: pytest.MonkeyPatch) -> Any:
    run = _RunDoServidorMudo(espera_s=1.0)
    monkeypatch.setattr(subprocess, "run", run)
    _estoura_pela_porta()
    return run


def _estoura_pela_porta(argv: list[str] | None = None, prazo: float = 5.0) -> None:
    def _estoura(pedido: list[str], **opcoes: Any) -> Any:
        raise subprocess.TimeoutExpired(pedido, opcoes["timeout"])

    with patch.object(ps.subprocess, "run", _estoura), patch.object(ps.shutil, "which",
            _usr_bin), contextlib.suppress(subprocess.TimeoutExpired):
        ps.rodar_o_comando_do_som(argv or ["pactl", "info"], prazo=prazo)


def _nunca(_argv: list[str]) -> bool:
    return False


def _sempre(_argv: list[str]) -> bool:
    return True


def _so_o(palavra: str) -> Callable[[list[str]], bool]:
    return lambda argv: palavra in argv


class _Pactl:
    def __init__(self, *, trava: Callable[[list[str]], bool] = _nunca) -> None:
        self.chamadas: list[list[str]] = []
        self.trava = trava

    def __call__(self, argv: list[str]) -> str | None:
        self.chamadas.append(list(argv))
        if self.trava(argv):
            return _estoura_pela_porta(argv)
        if len(argv) > 1 and argv[1] == "load-module":
            return f"{536870900 + len(self.chamadas)}\n"
        return ""

    def verbos(self) -> list[str]:
        return [argv[1] for argv in self.chamadas if len(argv) > 1]


class _RunDoServidorMudo:
    def __init__(self, espera_s: float = 1.0) -> None:
        self.chamadas: list[list[str]] = []
        self.espera_s = espera_s

    def __call__(self, argv: list[str], **_kw: Any) -> subprocess.CompletedProcess[str]:
        self.chamadas.append(list(argv))
        time.sleep(self.espera_s)
        raise subprocess.TimeoutExpired(argv, self.espera_s)


def _resposta(stdout: str, rc: int = 0) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(["pactl"], rc, stdout=stdout, stderr="")


def test_dois_ciclos_com_o_load_module_estourando_fazem_um_load_module(recuo: _RelogioS21) -> None:
    pactl = _Pactl(trava=_sempre)
    assert _sobe_o_som(pactl) is False
    assert bt.pactl_mudo() is True
    recuo.agora += 1.0
    assert _sobe_o_som(pactl) is False
    assert pactl.verbos() == ["list"]

    recuo.agora += 10.0
    assert _sobe_o_som(pactl) is False
    assert pactl.verbos() == ["list", "info"]
    assert "load-module" not in pactl.verbos()
    assert bt.PACTL.espera_s == 10.0


def test_vencido_o_recuo_a_sondagem_vem_antes_do_load(recuo: _RelogioS21) -> None:
    pactl = _Pactl(trava=_sempre)
    _estoura_pela_porta()
    recuo.agora += bt.RECUO_PISO_S
    assert _sobe_o_som(pactl) is False
    assert pactl.verbos() == ["info"]
    assert bt.PACTL.espera_s == 10.0

    recuo.agora += 10.0
    pactl.trava = _nunca
    no = af.SinkVirtualPipeWire(uniq=DELE, runner=pactl)
    assert no.iniciar() is True
    assert pactl.verbos()[-4:] == ["info", "list", "load-module", "--format=json"]
    assert bt.PACTL.espera_s == 0.0


def test_sem_recuo_nenhum_o_load_module_sai_sem_sondagem(recuo: _RelogioS21) -> None:
    pactl = _Pactl()
    assert _sobe_o_som(pactl) is True
    assert pactl.verbos() == ["list", "load-module", "--format=json"]


def test_estado_com_o_servidor_mudo_responde_nao_sei_sem_perguntar(recuo: _RelogioS21) -> None:
    pactl = _Pactl()
    no = af.SinkVirtualPipeWire(uniq=DELE, runner=pactl)
    no._module_id = "77"
    _estoura_pela_porta()
    assert no.estado() is None
    assert pactl.chamadas == []
    recuo.agora += bt.RECUO_PISO_S
    no.estado()
    assert pactl.verbos() == ["list"]


def test_o_primeiro_prazo_da_rota_para_a_rota_inteira(recuo: _RelogioS21) -> None:
    rota = af.RotaDoNo(True, sink="alsa_output.usb-duble", por_onde=af.POR_CABO, fonte=af.FONTE_MIX,
        monitor_do_mix="alsa_output.pci-duble.monitor")
    assert len(af.argv_das_rotas(af.nome_do_sink(DELE), rota)) == 2
    pactl = _Pactl(trava=_so_o("module-loopback"))
    sem_caixa = SimpleNamespace(subir=lambda: False, descer=lambda: None, motivo="dublê")
    no = af.SinkVirtualPipeWire(uniq=DELE, runner=pactl, rota=rota, caixa=lambda **_p: sem_caixa)
    assert no.iniciar() is True
    loopbacks = [argv for argv in pactl.chamadas if "module-loopback" in argv]
    assert len(loopbacks) == 1
    assert bt.pactl_mudo() is True


def test_as_leituras_da_rota_esperam_o_servidor(recuo: _RelogioS21) -> None:
    pactl = _Pactl()
    _estoura_pela_porta()
    assert af.sink_do_controle(DELE, [DELE], runner=pactl) == ""
    assert af.monitor_da_saida_padrao(runner=pactl) is None
    rota = af.rota_do_no(DELE, af.TRANSPORTE_CABO, (DELE,), fonte=af.FONTE_MIX, runner=pactl)
    assert rota.tem_rota is False
    assert pactl.chamadas == []


def test_o_rodar_do_som_anota_o_prazo_e_a_resposta(recuo: _RelogioS21, monkeypatch: pytest.MonkeyPatch) -> None:
    respostas: list[Any] = [subprocess.TimeoutExpired(["pactl"], 5.0)]

    def _run(argv: list[str], **_kw: Any) -> Any:
        resposta = respostas.pop(0)
        if isinstance(resposta, BaseException):
            raise resposta
        return resposta

    monkeypatch.setattr(subprocess, "run", _run)
    assert af.rodar_pactl(["pactl", "list", "sinks", "short"]) is None
    assert bt.pactl_mudo() is True

    recuo.agora += bt.RECUO_PISO_S
    respostas.append(_resposta("1\thefesto_som_00005c\n"))
    assert af.rodar_pactl(["pactl", "list", "sinks", "short"]) == "1\thefesto_som_00005c\n"
    assert bt.PACTL.espera_s == 0.0


def test_prazo_estourado_no_som_cala_o_microfone_no_ciclo_seguinte(recuo: _RelogioS21) -> None:
    som = _Pactl(trava=_so_o("load-module"))
    assert _sobe_o_som(som) is False
    mic = _Pactl()
    assert _sobe_o_mic(mic) is False
    assert mic.chamadas == []


def test_prazo_estourado_no_microfone_cala_o_som_no_ciclo_seguinte(recuo: _RelogioS21) -> None:
    mic = _Pactl(trava=_so_o("modules"))
    assert _sobe_o_mic(mic) is False
    som = _Pactl()
    assert _sobe_o_som(som) is False
    assert som.chamadas == []


def test_prazo_estourado_no_volume_cala_o_microfone_e_o_som(recuo: _RelogioS21, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(subprocess, "run", _RunDoServidorMudo(espera_s=0.0))
    assert ac.volume_da_captura(fonte=CANAL_DELE) is None
    mic, som = _Pactl(), _Pactl()
    assert _sobe_o_mic(mic) is False
    assert _sobe_o_som(som) is False
    assert mic.chamadas == []
    assert som.chamadas == []


def test_em_recuo_a_fonte_do_uniq_volta_na_hora(recuo: _RelogioS21, monkeypatch: pytest.MonkeyPatch) -> None:
    run = _mudo_em_recuo(monkeypatch)
    ac.fonte_de_captura_do_uniq(DELE)
    comeco = time.monotonic()
    assert ac.fonte_de_captura_do_uniq(DELE) is None
    gasto = time.monotonic() - comeco
    assert gasto < 0.3
    assert run.chamadas == []


_PERGUNTAS_DO_VOLUME: list[tuple[str, Callable[[], object], object]] = [
    ("fonte_de_captura_do_uniq", lambda: ac.fonte_de_captura_do_uniq(DELE), None),
    ("fonte_de_captura_do_controle", ac.fonte_de_captura_do_controle, None),
    ("definir_volume_da_captura", lambda: ac.definir_volume_da_captura(50, fonte=CANAL_DELE), False),
    ("volume_da_captura", lambda: ac.volume_da_captura(fonte=CANAL_DELE), None),
]


@pytest.mark.parametrize(("nome", "pergunta", "nao_sei"), _PERGUNTAS_DO_VOLUME,
    ids=[nome for nome, _p, _n in _PERGUNTAS_DO_VOLUME])
def test_em_recuo_toda_pergunta_do_volume_devolve_o_nao_sei_sem_perguntar(recuo: _RelogioS21,
        monkeypatch: pytest.MonkeyPatch, nome: str, pergunta: Callable[[], object],
        nao_sei: object) -> None:
    run = _mudo_em_recuo(monkeypatch)
    assert pergunta() is nao_sei
    assert run.chamadas == []


def test_em_recuo_a_pergunta_segurada_nao_vira_aviso(recuo: _RelogioS21, monkeypatch: pytest.MonkeyPatch) -> None:
    avisos: list[str] = []
    depuracoes: list[str] = []

    class _Logger:
        def warning(self, evento: str, **_kw: Any) -> None:
            avisos.append(evento)

        def debug(self, evento: str, **_kw: Any) -> None:
            depuracoes.append(evento)

    monkeypatch.setattr(ac, "logger", _Logger())
    monkeypatch.setattr(subprocess, "run", _RunDoServidorMudo(espera_s=0.0))
    assert ac.fonte_de_captura_do_controle() is None
    assert avisos == ["audio_fonte_do_controle_falhou"]
    assert ac.fonte_de_captura_do_controle() is None
    assert avisos == ["audio_fonte_do_controle_falhou"]
    assert depuracoes == ["audio_fonte_do_controle_falhou"]


def test_vencido_o_recuo_so_a_resposta_de_verdade_zera(recuo: _RelogioS21, monkeypatch: pytest.MonkeyPatch) -> None:
    respostas: list[subprocess.CompletedProcess[str]] = []

    def _run(_argv: list[str], **_kw: Any) -> subprocess.CompletedProcess[str]:
        return respostas.pop(0)

    monkeypatch.setattr(subprocess, "run", _run)
    _estoura_pela_porta()
    recuo.agora += bt.RECUO_PISO_S
    respostas.append(_resposta("", rc=1))
    assert ac.volume_da_captura(fonte=CANAL_DELE) is None
    assert bt.PACTL.espera_s == bt.RECUO_PISO_S
    respostas.append(_resposta("Volume: front-left: 32768 /  50% / -18,06 dB"))
    assert ac.volume_da_captura(fonte=CANAL_DELE) == 50
    assert bt.PACTL.espera_s == 0.0


def test_a_source_sem_runner_nao_carrega_modulo_no_servidor_de_verdade(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> None:
    chegaram: list[list[str]] = []

    def _run(argv: list[str], **_kw: Any) -> subprocess.CompletedProcess[str]:
        chegaram.append(list(argv))
        return _resposta("536870999\n")

    monkeypatch.setattr(subprocess, "run", _run)
    monkeypatch.setattr(bt.shutil, "which", lambda _nome: "/usr/bin/pactl")
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))

    source = bt.SourceVirtualPipeWire(nome=CANAL_DELE, descricao="Teste")
    source.iniciar()
    source.parar()
    descarregou = bt.descarregar_modulo("536870999")

    escritas = [argv for argv in chegaram if "load-module" in argv or "unload-module" in argv]
    assert escritas == []
    assert descarregou is False
    assert ["pactl", "list", "modules", "short"] in chegaram


def test_o_recuo_do_processo_fica_sujo_dentro_de_um_teste() -> None:
    _estoura_pela_porta()
    assert bt.pactl_mudo() is True


def test_e_o_teste_seguinte_nasce_com_o_recuo_zerado() -> None:
    assert bt.PACTL.espera_s == 0.0
    assert bt.pactl_mudo() is False


O_PACTL_MUDO_DIZ_O_VERBO_E_NUNCA_O_NO = "D-2112-O-PACTL-MUDO-DIZ-O-VERBO-E-O-FIO-E-NUNCA-O-NOME-DO-NO"


def _linhas(diario: list[dict[str, Any]], evento: str) -> list[dict[str, Any]]:
    return [linha for linha in diario if linha["event"] == evento]


def test_o_pactl_mudo_diz_quem_chamou_quanto_esperou_e_o_voltou_quanto_durou(recuo: _RelogioS21, som_sem_retrato: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    pedidos = som_sem_retrato
    def _demora_e_estoura(argv: list[str], **opcoes: Any) -> Any:
        pedidos.append((list(argv), opcoes))
        time.sleep(0.05)
        raise subprocess.TimeoutExpired(argv, opcoes["timeout"])

    monkeypatch.setattr(ps.subprocess, "run", _demora_e_estoura)
    pedido = ["pactl", "set-sink-volume", "hefesto_som_00005c", "50%"]
    with capture_logs() as diario:
        fio = threading.Thread(target=af.rodar_pactl, args=(pedido,), name="som-radio-de-mentira")
        fio.start()
        fio.join(5)
        assert rs.ler_do_servidor(["pactl", "info"]) is None
        assert ac.volume_da_captura(fonte="hefesto_mic_00005c") is None
        assert len(pedidos) == 1
        recuo.agora += bt.RECUO_PISO_S + 2.0

        def _responde(argv: list[str], **opcoes: Any) -> Any:
            pedidos.append((list(argv), opcoes))
            return subprocess.CompletedProcess(argv, 0, stdout="Server Name: x\n", stderr="")

        monkeypatch.setattr(ps.subprocess, "run", _responde)
        assert rs.ler_do_servidor(["pactl", "info"]) == "Server Name: x\n"
    (mudo,) = _linhas(diario, "pactl_mudo")
    assert O_PACTL_MUDO_DIZ_O_VERBO_E_NUNCA_O_NO
    assert mudo["comando"] == "set-sink-volume"
    assert mudo["prazo_s"] == af._TIMEOUT_PACTL_S
    assert 0.05 <= mudo["esperou_s"] < mudo["prazo_s"]
    assert mudo["no_ar"] == 1
    assert mudo["fio"] == "som-radio-de-mentira"
    assert mudo["espera_s"] == bt.RECUO_PISO_S
    (voltou,) = _linhas(diario, "pactl_voltou")
    assert voltou["mudo_por_s"] == bt.RECUO_PISO_S + 2.0
    assert voltou["recusou"] == 2


def test_o_estouro_conta_quantos_comandos_esperavam_junto(recuo: _RelogioS21, som_de_mentira: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    solta = threading.Event()

    def _run(argv: list[str], **opcoes: Any) -> Any:
        if "info" in argv:
            raise subprocess.TimeoutExpired(argv, opcoes["timeout"])
        solta.wait(5)
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

    monkeypatch.setattr(ps.subprocess, "run", _run)
    lista = threading.Thread(target=ps.rodar_o_comando_do_som,
        args=(["pactl", "list", "sinks", "short"],), kwargs={"prazo": 5.0}, name="lista-de-mentira")
    with capture_logs() as diario:
        lista.start()
        prazo = time.monotonic() + 5
        while ps.comandos_no_ar() < 1 and time.monotonic() < prazo:
            time.sleep(0.005)
        with pytest.raises(subprocess.TimeoutExpired):
            ps.rodar_o_comando_do_som(["pactl", "info"], prazo=1.0)
        solta.set()
        lista.join(5)
    (mudo,) = _linhas(diario, "pactl_mudo")
    assert (mudo["comando"], mudo["no_ar"], mudo["prazo_s"]) == ("info", 2, 1.0)
    assert ps.comandos_no_ar() == 0


def test_o_silencio_conta_do_primeiro_estouro_e_o_seguinte_nasce_limpo(recuo: _RelogioS21) -> None:
    with capture_logs() as diario:
        _estoura_pela_porta()
        assert bt.pactl_mudo() is True
        recuo.agora += bt.RECUO_PISO_S
        _estoura_pela_porta()
        recuo.agora += 3.0
        assert bt.pactl_mudo() is True
        bt.PACTL.respondeu()
        _estoura_pela_porta()
        recuo.agora += 1.0
        bt.PACTL.respondeu()
    primeiro, segundo = _linhas(diario, "pactl_voltou")
    assert (primeiro["mudo_por_s"], primeiro["recusou"]) == (bt.RECUO_PISO_S + 3.0, 2)
    assert (segundo["mudo_por_s"], segundo["recusou"]) == (1.0, 0)
    assert [linha["espera_s"] for linha in _linhas(diario, "pactl_mudo")] == [bt.RECUO_PISO_S,
        2 * bt.RECUO_PISO_S, bt.RECUO_PISO_S]


@pytest.mark.parametrize(
    ("quem", "pedir", "prazo"),
    [
        ("retrato_do_som.ler_do_servidor", lambda: rs.ler_do_servidor(["pactl", "info"]),
         rs.TETO_DA_LEITURA_S),
        ("audio_control", lambda: ac.volume_da_captura(fonte="hefesto_mic_00005c"),
         ac.SUBPROCESS_TIMEOUT_SEC),
    ],
)
def test_a_leitura_do_retrato_e_o_volume_passam_pela_porta(recuo: _RelogioS21, som_de_mentira: Any, monkeypatch: pytest.MonkeyPatch, quem: str, pedir: Callable[[], object], prazo: float) -> None:
    vistos: list[tuple[int, float]] = []
    _sem_retrato(monkeypatch)

    def _estoura(argv: list[str], **opcoes: Any) -> Any:
        vistos.append((ps.comandos_no_ar(), opcoes["timeout"]))
        raise subprocess.TimeoutExpired(argv, opcoes["timeout"])

    monkeypatch.setattr(ps.subprocess, "run", _estoura)
    with capture_logs() as diario:
        assert pedir() is None
    assert vistos == [(1, prazo)]
    (mudo,) = _linhas(diario, "pactl_mudo")
    assert mudo["prazo_s"] == prazo and mudo["fio"] == threading.current_thread().name


def test_so_a_porta_anota_o_prazo_vencido_e_sempre_com_os_campos() -> None:
    anotam = sorted(
        str(arquivo.relative_to(RAIZ_S17))
        for arquivo in RAIZ_S17.rglob("*.py")
        if re.search(r"\.estourou\(", arquivo.read_text(encoding="utf-8")))
    assert anotam == ["integrations/porta_do_som.py"]
    assinatura = inspect.signature(bt.RecuoDoPactl.estourou)
    obrigatorios = {
        nome for nome, p in assinatura.parameters.items()
        if p.kind is inspect.Parameter.KEYWORD_ONLY and p.default is inspect.Parameter.empty}
    assert obrigatorios == {"comando", "prazo_s", "esperou_s", "no_ar", "fio"}


@pytest.mark.parametrize(
    ("argv", "comando"),
    [
        (["pactl", "set-sink-volume", "hefesto_som_00005c", "50%"], "set-sink-volume"),
        (["pactl", "--format=json", "list", "sinks"], "list sinks"),
        (["pactl", "list", "short", "sources"], "list sources"),
        (["pactl", "list", "source-outputs", "short"], "list source-outputs"),
        (["pactl", "load-module", "module-null-sink", "sink_name=hefesto_som_00005c"],
         "load-module module-null-sink"),
        (["pactl", "unload-module", "536870912"], "unload-module"),
        (["pactl", "move-source-output", "12", "hefesto_mic_00005c"], "move-source-output"),
        (["pactl", "get-default-source"], "get-default-source"),
    ],
)
def test_o_comando_do_diario_nunca_leva_o_nome_do_no(argv: list[str], comando: str) -> None:
    assert O_PACTL_MUDO_DIZ_O_VERBO_E_NUNCA_O_NO
    assert ps.comando_do_som(argv) == comando


SRC = RAIZ / "src" / "hefesto_dualsense4unix"
SINKS = [
    {
        "index": 51, "state": "SUSPENDED", "name": "alsa_output.pci-0000_01_00.1.hdmi-stereo",
        "description": "(null)", "driver": "PipeWire",
        "sample_specification": "s32le 2ch 48000Hz", "mute": False,
        "volume": {"front-left": {"value": 65536, "value_percent": "100%", "db": "0.00 dB"},
                   "front-right": {"value": 32768, "value_percent": "50%", "db": "-18.06 dB"}},
        "balance": 0.0,
        "properties": {"device.description": "Navi HDMI", "sysfs.path": "/devices/pci0000:00/x"},
    },
    {
        "index": 52, "state": "RUNNING", "name": "hefesto_hap_0000a1",
        "description": "Háptica", "driver": "PipeWire",
        "sample_specification": "float32le 4ch 48000Hz", "mute": True,
        "volume": {"front-left": {"value": 65536, "value_percent": "100%", "db": "0.00 dB"}},
        "balance": 0.1,
        "properties": {"node.name": "hefesto_hap_0000a1"},
    },
]


SOURCES = [
    {"index": 61, "state": "SUSPENDED", "name": "alsa_input.usb-Sony.mono",
     "description": "DualSense", "driver": "PipeWire", "sample_specification": "s16le 1ch 48000Hz",
     "mute": False, "properties": {"alsa.card": "3", "sysfs.path": "/devices/usb1/1-2"}},
    {"index": 62, "name": "hefesto_mic_0000a1", "properties": {}},
    {"index": 63, "name": "so.monitor", "properties": {"alsa.card": ""}},
]


FLUXOS = [
    {"index": 901, "sink": 52, "client": "77", "driver": "PipeWire",
     "sample_specification": "float32le 4ch 48000Hz", "corked": False, "mute": False,
     "properties": {"application.name": "Jogo", "application.process.id": "4242"}},
    {"index": 902, "sink": 51, "client": None, "properties": {}},
]


def _servidor(respostas: dict[tuple[str, ...], str | None]) -> Any:
    chamadas: list[tuple[str, ...]] = []

    def ler(argv: list[str]) -> str | None:
        chamadas.append(tuple(argv))
        return respostas.get(tuple(argv))

    ler.chamadas = chamadas  # type: ignore[attr-defined]
    return ler


def _json(*partes: str) -> tuple[str, ...]:
    return ("pactl", "--format=json", "list", *partes)


O_NO_NASCE_NO_MAXIMO_A_CEM = "D-2112-OS-NOS-INTERNOS-NASCEM-SEM-MEMORIA-E-O-DE-QUEM-USA-NASCE-NO-MAXIMO-A-CEM"


class _ServidorQueRepoe:
    def __init__(self, pct: int, *, tipo: str = "sinks", canais: int = 2) -> None:
        self.pct, self.tipo, self.canais, self.nome = pct, tipo, canais, ""
        self.chamadas: list[list[str]] = []

    def __call__(self, argv: list[str]) -> str | None:
        self.chamadas.append(list(argv))
        if len(argv) > 1 and argv[1] == "load-module":
            self.nome = next(a.split("=", 1)[1] for a in argv if a.startswith("sink_name="))
            return "536870912\n"
        if list(argv) == list(_json(self.tipo)) and self.nome:
            canal = {"value": round(65536 * self.pct / 100), "value_percent": f"{self.pct}%",
                "db": "0.00 dB"}
            return json.dumps([{"index": 70, "name": self.nome, "properties": {},
                                "volume": {f"c{n}": dict(canal) for n in range(self.canais)}}])
        return ""

    def volumes_pedidos(self) -> list[list[str]]:
        return [a for a in self.chamadas if a[:2] in (["pactl", "set-sink-volume"],
                                                       ["pactl", "set-source-volume"])]


def _os_internos(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    lancados, raiz = _lacos_que_anotam(tmp_path, monkeypatch)
    assert Lacos("nascimento-de-ensaio", raiz=raiz).ligar("x1", captura="mic", destino="tv")
    (laco,) = lancados
    monkeypatch.setattr(af, "o_servidor_e_o_pipewire", lambda *_a, **_k: True)
    monkeypatch.setattr(af, "serial_do_no", lambda _n: 7)
    so_pacat = _so("pacat", "parec")
    canal_do_mic = canal.nome_do_canal(DELE)
    filtro = microfone_filtrado.conf_do_filtro(canal_do_mic, "Microfone")
    return {
        "laço, lado que ouve": _depois_de(laco, "--capture-props") or "",
        "laço, lado que toca": _depois_de(laco, "--playback-props") or "",
        "nó de vibração": eh.propriedades_do_endpoint(DELE, eh.Ancora(syspath="/x", declarado="1")),
        "alimentador do microfone": " ".join(canal.argv_do_alimentador(
            DELE, canal_do_mic, taxa_hz=48000, canais=1)),
        "medidor do microfone": " ".join(argv_do_medidor(canal_do_mic, DELE)),
        "entrada do filtro de voz": filtro.split("capture.props = {")[1].split("}")[0],
        "referência do filtro de voz": filtro.split("sink.props = {")[1].split("}")[0],
        "tocador da caixa": " ".join(af.argv_do_tocador_da_caixa(
            "placa", "rotulo", achar=so_pacat, serial_de=lambda _s: 7)),
        "tocador da vibração": " ".join(eh.argv_do_tocador("no", "rotulo", achar=so_pacat)),
        "tocador do estalo": " ".join(tj.argv_do_estalo("no", "rotulo", serial=None, achar=so_pacat)),
        "gravador do monitor": " ".join(af.argv_do_gravador("no.monitor", achar=so_pacat)),
        "gravador do fluxo do jogo": " ".join(tj.argv_do_ouvido(
            tj.FluxoDoJogo(indice=9, serial=None, nome="jogo", pid=1), pipewire=False,
            achar=so_pacat)),
        "energia do som": " ".join(energia_do_som.argv_da_energia()),
    }


def _os_de_quem_usa() -> dict[str, str]:
    filtro = microfone_filtrado.conf_do_filtro(canal.nome_do_canal(DELE), "Microfone")
    return {
        "alto-falante": af.propriedades_do_sink("Alto-falante", DELE),
        "fonte do microfone": " ".join(
            f"{k}={v}" for k, v in bt.propriedades_da_source("Microfone", DELE).items()),
        "voz filtrada": filtro.split("source.props = {")[1].split("}")[0],
    }


@_SEM_FAMILIA
class TestNenhumNoDoProdutoRenasceAcimaDeCem:
    def test_os_internos_nascem_sem_memoria_e_os_de_quem_usa_guardam_a_dele(self, tmp_path: Path,
            monkeypatch: pytest.MonkeyPatch) -> None:
        assert O_NO_NASCE_NO_MAXIMO_A_CEM
        internos = _os_internos(tmp_path, monkeypatch)
        sem_a_marca = [n for n, texto in internos.items()
                       if not texto or not all(m in texto for m in bt.SEM_MEMORIA)]
        assert not sem_a_marca
        com_a_marca = [
            n for n, texto in _os_de_quem_usa().items() if any(m in texto for m in bt.SEM_MEMORIA)]
        assert not com_a_marca

    def test_o_alto_falante_que_renasce_acima_de_cem_desce_a_cem_uma_vez(self,
            recuo: _RelogioS21) -> None:
        assert O_NO_NASCE_NO_MAXIMO_A_CEM
        servidor = _ServidorQueRepoe(150)
        with capture_logs() as diario:
            assert _sobe_o_som(servidor)
        nome = af.nome_do_sink(DELE)
        assert servidor.volumes_pedidos() == [["pactl", "set-sink-volume", nome, "100%", "100%"]]
        (linha,) = [d for d in diario if d["event"] == "som_no_nasceu_acima_de_cem"]
        assert linha["no"] == nome and linha["volumes"] == [150, 150] and DELE not in str(linha)

    def test_a_fonte_e_a_voz_que_renascem_acima_de_cem_descem_a_cem(self, tmp_path: Path,
            monkeypatch: pytest.MonkeyPatch) -> None:

        assert O_NO_NASCE_NO_MAXIMO_A_CEM
        monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
        monkeypatch.setattr(bt.shutil, "which", _usr_bin)
        monkeypatch.setattr(bt, "_orfaos_se_o_pactl_responde", lambda _f: [])
        monkeypatch.setattr(bt, "_ESPERA_PELA_FIFO_S", 0.0)
        monkeypatch.setattr(bt.SourceVirtualPipeWire, "_abrir_fifo", lambda self: True)
        nome = canal.nome_do_canal(DELE)
        servidor = _ServidorQueRepoe(150, tipo="sources", canais=1)
        servidor.nome = nome
        fonte = bt.SourceVirtualPipeWire(nome=nome, descricao="Microfone", runner=servidor,
            lancar=lambda _a: _Processo())
        try:
            assert fonte.iniciar()
        finally:
            fonte.parar()
        assert servidor.volumes_pedidos() == [["pactl", "set-source-volume", nome, "100%"]]
        voz = _ServidorQueRepoe(150, tipo="sources", canais=1)
        voz.nome = microfone_filtrado.abrir(DELE, nome, "Microfone", lancar=lambda _a: _Processo())
        try:
            for _ in range(2):
                microfone_filtrado.voz_no_ar(DELE, lambda _v: True, ligada=lambda _c: True, ler=voz)
        finally:
            microfone_filtrado.fechar(DELE, de_vez=True)
        assert voz.volumes_pedidos() == [["pactl", "set-source-volume", voz.nome, "100%"]]

    def test_o_que_nasce_abaixo_de_cem_e_o_que_muda_com_o_no_vivo_ficam(self,
            recuo: _RelogioS21) -> None:
        assert O_NO_NASCE_NO_MAXIMO_A_CEM
        quarenta = _ServidorQueRepoe(40)
        assert _sobe_o_som(quarenta)
        assert quarenta.volumes_pedidos() == []
        vivo = _ServidorQueRepoe(100)
        no = af.SinkVirtualPipeWire(uniq=DELE, runner=vivo)
        assert no.iniciar()
        vivo.pct = 120
        no.no_ar()
        no.estado()
        assert vivo.volumes_pedidos() == []


@_SEM_LEMBRANCA
def test_o_no_vem_por_campo_nomeado_e_a_ordem_dos_campos_nao_conta() -> None:
    texto = json.dumps([dict(reversed(list(o.items()))) for o in SINKS])
    ler = _servidor({_json("sinks"): texto})
    hdmi, hap = ps.ler_nos("sinks", ler) or ()
    assert (hdmi.indice, hdmi.nome, hdmi.estado) == (51, "alsa_output.pci-0000_01_00.1.hdmi-stereo",
        "SUSPENDED")
    assert hdmi.porcentos == [100, 50]
    assert hdmi.mudo is False and hap.mudo is True
    assert hap.formato == "float32le 4ch 48000Hz" and hap.balanco == "balance 0.10"
    assert ler.chamadas == [_json("sinks")]


@_SEM_LEMBRANCA
def test_o_acento_que_o_pactl_nao_escreve_vira_vazio_e_a_descricao_recua() -> None:
    (hdmi, hap) = ps.ler_nos("sinks", _servidor({_json("sinks"): json.dumps(SINKS)})) or ()
    assert hdmi.descricao == "Navi HDMI"
    assert hap.descricao == "Háptica"
    assert "(null)" not in "".join(n.descricao for n in (hdmi, hap))


@_SEM_LEMBRANCA
def test_sem_a_porta_do_json_a_resposta_e_nao_sei_e_nunca_o_texto_longo() -> None:
    longo = "Sink #51\n\tState: SUSPENDED\n\tName: alsa_output.x\n"
    for resposta in (None, "", longo, "pactl: opção desconhecida '--format=json'", "{}"):
        ler = _servidor({_json("sinks"): resposta, _json("sources"): resposta})
        assert ps.ler_nos("sinks", ler) is None
        assert ps.sysfs_por_no("sources", ler) is None
        assert ps.placa_de_cada_fonte(ler) is None
        assert ps.volumes_do_no("sinks", "x", ler) is None


@_SEM_LEMBRANCA
def test_lista_vazia_e_resposta_e_nao_e_nao_sei() -> None:
    ler = _servidor({_json("sinks"): "[]"})
    assert ps.ler_nos("sinks", ler) == ()


@_SEM_LEMBRANCA
def test_o_sysfs_e_a_placa_saem_de_propriedade_e_o_no_virtual_entra_vazio() -> None:
    ler = _servidor({_json("sources"): json.dumps(SOURCES)})
    assert ps.sysfs_por_no("sources", ler) == {"alsa_input.usb-Sony.mono": "/devices/usb1/1-2",
        "hefesto_mic_0000a1": "", "so.monitor": ""}
    assert ps.placa_de_cada_fonte(ler) == {"alsa_input.usb-Sony.mono": "3"}


@_SEM_LEMBRANCA
def test_o_volume_de_um_no_pelo_nome() -> None:
    ler = _servidor({_json("sinks"): json.dumps(SINKS)})
    assert ps.volumes_do_no("sinks", "alsa_output.pci-0000_01_00.1.hdmi-stereo", ler) == [100, 50]
    assert ps.volumes_do_no("sinks", "nao-existe", ler) is None


@_SEM_LEMBRANCA
def test_o_fluxo_diz_para_onde_vai_e_quem_o_abriu() -> None:
    ler = _servidor({_json("sink-inputs"): json.dumps(FLUXOS)})
    jogo, solto = ps.ler_fluxos("sink-inputs", ler) or ()
    assert (jogo.indice, jogo.alvo, jogo.cliente) == (901, "52", "77")
    assert jogo.carrega("Jogo") and not jogo.carrega("Outro") and not jogo.carrega("")
    assert solto.alvo == "51" and solto.cliente == ""


def _pelo_json_inteiro(texto: str) -> list[dict[str, Any]] | None:
    try:
        bruto = json.loads(texto)
    except ValueError:
        return None
    return [o for o in bruto if isinstance(o, dict)] if isinstance(bruto, list) else None


TEXTOS = (json.dumps(SINKS + SOURCES + FLUXOS), json.dumps(SINKS, indent=2), "[]", " [ ] \n",
    "\n[{\"a\": 1}]\n", '[{"a": 1}, 7, "x", null, [1], {"b": {"c": [1, 2]}}]', '[{"a": 1},]',
    '[{"a": 1} {"b": 2}]', '[{"a": 1}', '[{"a": 1}] sobra', '[,{"a": 1}]', '{"a": 1}', '"texto"',
    "7", "[", "]", "nada",)


@_SEM_LEMBRANCA
@pytest.mark.parametrize("texto", TEXTOS)
def test_a_lista_lida_em_fatias_e_a_mesma_do_json_inteiro(texto: str) -> None:
    assert ps.lista_do_json(texto) == _pelo_json_inteiro(texto)


@_SEM_LEMBRANCA
def test_ler_a_lista_solta_a_trava_do_interpretador_a_cada_objeto(monkeypatch: pytest.MonkeyPatch) -> None:
    dormidas: list[float] = []
    monkeypatch.setattr(ps.time, "sleep", dormidas.append)
    ps.ceder_a_trava_do_interpretador()
    assert dormidas == [0]
    soltas: list[int] = []
    inteiras: list[int] = []
    de_verdade = json.loads
    monkeypatch.setattr(ps, "ceder_a_trava_do_interpretador", lambda: soltas.append(1))
    monkeypatch.setattr(ps.json, "loads",
        lambda texto, **k: inteiras.append(len(texto)) or de_verdade(texto, **k))
    grafo = [{"id": n, "info": {"props": {"node.name": f"no-{n}"}}} for n in range(300)]
    assert ps.lista_do_json(json.dumps(grafo)) == grafo
    assert len(soltas) == len(grafo)
    assert inteiras == []


@_SEM_LEMBRANCA
def test_o_tipo_errado_e_erro_de_quem_chama() -> None:
    ler = _servidor({})
    with pytest.raises(ValueError):
        ps.ler_nos("sink-inputs", ler)
    with pytest.raises(ValueError):
        ps.ler_fluxos("sinks", ler)
    assert ler.chamadas == []


@_SEM_LEMBRANCA
@pytest.mark.parametrize(("argv", "json_pedido"), [
    (["pactl", "--format=json", "list", "sinks"], True),
    (["pactl", "-f", "json", "list", "sinks"], True),
    (["pactl", "--format", "json", "list", "sinks"], True),
    (["pactl", "list", "sinks"], False),
    (["pactl", "list", "sinks", "short"], False),
])
def test_o_pedido_de_json_se_reconhece_em_todas_as_grafias(argv: list[str],
        json_pedido: bool) -> None:
    resto, pedido = ps.sem_o_formato(argv)
    assert pedido is json_pedido
    assert resto == ["pactl", "list", "sinks", *(["short"] if "short" in argv else [])]


@_SEM_LEMBRANCA
def test_o_curto_e_o_json_dao_os_mesmos_nos_na_parte_que_o_curto_conhece() -> None:
    json_nos = ps.nos_do_texto(json.dumps(SINKS))
    curto = "\n".join(
        f"{n.indice}\t{n.nome}\t{n.driver}\t{n.formato}\t{n.estado}" for n in json_nos)
    curtos = ps.nos_do_texto(curto)
    assert [(n.indice, n.nome, n.estado) for n in curtos] == [
        (n.indice, n.nome, n.estado) for n in json_nos]


def _esquecer() -> None:
    with ps._TRAVA_DOS_DIRETORIOS:
        ps._DIRETORIOS_ACHADOS = None


@pytest.fixture
def _sem_lembranca() -> Any:
    _esquecer()
    yield
    _esquecer()


@_SEM_LEMBRANCA
def test_o_ambiente_manda_e_o_pkg_config_completa(tmp_path: Path) -> None:
    mais = tmp_path / "mais"
    mais.mkdir()
    perguntas: list[list[str]] = []

    def perguntar(argv: list[str]) -> str | None:
        perguntas.append(argv)
        return "/usr/lib/x/pipewire-0.3\n"

    achados = ps.diretorios_de_modulos(perguntar, {ps.AMBIENTE_DO_DIRETORIO: str(mais)})
    assert achados == [str(mais), "/usr/lib/x/pipewire-0.3"]
    assert perguntas == [["pkg-config", "--variable=moduledir", "libpipewire-0.3"]]


@_SEM_LEMBRANCA
def test_sem_pkg_config_a_pasta_vem_do_ldconfig_e_da_versao_instalada() -> None:
    saida = (
        "\t12 libs found in cache `/etc/ld.so.cache'\n"
        "\tlibpipewire-0.3.so.0 (libc6,x86-64) => /usr/lib/x86_64-linux-gnu/libpipewire-0.3.so.0\n"
        "\tlibpulse.so.0 (libc6,x86-64) => /usr/lib/x86_64-linux-gnu/libpulse.so.0\n")

    def perguntar(argv: list[str]) -> str | None:
        return saida if argv[0] == "ldconfig" else None

    assert ps.diretorios_de_modulos(perguntar, {}) == ["/usr/lib/x86_64-linux-gnu/pipewire-0.3"]


@_SEM_LEMBRANCA
def test_sem_nenhuma_pista_a_lista_e_vazia_e_nada_e_inventado() -> None:
    assert ps.diretorios_de_modulos(lambda _a: None, {}) == []
    assert ps.tem_modulo("libpipewire-module-pipe-tunnel.so", []) is False


@_SEM_LEMBRANCA
def test_tem_modulo_olha_o_arquivo_na_pasta_dada(tmp_path: Path) -> None:
    (tmp_path / "libpipewire-module-pipe-tunnel.so").write_bytes(b"")
    assert ps.tem_modulo("libpipewire-module-pipe-tunnel.so", [str(tmp_path)]) is True
    assert ps.tem_modulo("libpipewire-module-outro.so", [str(tmp_path)]) is False


@_SEM_LEMBRANCA
def test_o_produto_lembra_a_pasta_e_a_regua_esquece(monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path) -> None:
    monkeypatch.setenv(ps.AMBIENTE_DO_DIRETORIO, str(tmp_path))
    assert ps.diretorios_de_modulos()[0] == str(tmp_path)
    monkeypatch.delenv(ps.AMBIENTE_DO_DIRETORIO)
    assert ps.diretorios_de_modulos()[0] == str(tmp_path)
    _esquecer()
    assert str(tmp_path) not in ps.diretorios_de_modulos()


@_SEM_LEMBRANCA
def test_o_pactl_de_mentira_com_os_rotulos_trocados_da_o_mesmo(tmp_path: Path) -> None:
    texto = json.dumps([dict(reversed(list(o.items()))) for o in SINKS])
    (tmp_path / "sinks.json").write_text(texto, encoding="utf-8")
    script = tmp_path / "pactl"
    script.write_text(
        "#!/usr/bin/env bash\n"
        f'case "$*" in "--format=json list sinks") cat {tmp_path}/sinks.json;;\n'
        '  *) echo "Estado: ?" ; exit 1;; esac\n', encoding="utf-8")
    script.chmod(0o755)

    def ler(argv: list[str]) -> str | None:
        proc = subprocess.run([str(script), *argv[1:]], capture_output=True, text=True, timeout=5,
            check=False)
        return proc.stdout if proc.returncode == 0 else None

    hdmi, hap = ps.ler_nos("sinks", ler) or ()
    assert hdmi.nome.endswith("hdmi-stereo") and hap.nome == "hefesto_hap_0000a1"
    assert ps.ler_nos("sources", ler) is None


@_SEM_LEMBRANCA
def test_o_curador_do_device_ks_roda_sozinho_e_le_o_json(tmp_path: Path) -> None:
    copia = tmp_path / "hefesto-audio-ks"
    copia.write_bytes((SRC / "integrations" / "audio_ks_dualsense.py").read_bytes())
    proc = subprocess.run(["python3", "-I", str(copia), "--help"], capture_output=True, text=True,
        timeout=20, check=False, cwd=tmp_path)
    assert proc.returncode == 0
    assert "Traceback" not in proc.stderr


NO = "hefesto_som_aabbcc"
HDMI_S23 = "alsa_output.pci-0000_01_00.1.hdmi-stereo"
ANALOGICA = "alsa_output.pci-0000_0b_00.4.analog-stereo"
USB = "alsa_output.usb-fone_de_mentira-00.analog-stereo"
PLACA_DO_CONTROLE_S23 = ("alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Wireless_Controller-00.analog-surround-40")


MODULO_DO_NO, MODULO_DO_MIX, MODULO_MORTO = "536870917", "536870918", "536870911"


class Grafo:
    def __init__(self) -> None:
        self.objetos: list[dict[str, Any]] = []
        self._proximo = 40

    def no(self, nome: str, **props: Any) -> int:
        ident = self._proximo
        self._proximo += 2
        self.objetos.append({
            "id": ident, "type": "PipeWire:Interface:Node",
            "info": {"props": {"node.name": nome, "object.serial": ident + 9, **props}},
        })
        return ident

    def saida(self, nome: str, prioridade: int, **props: Any) -> int:
        return self.no(nome,
            **{"media.class": "Audio/Sink", "priority.session": prioridade, **props})

    def aparelho(self, rotas: list[tuple[int, str]]) -> int:
        ident = self._proximo
        self._proximo += 2
        self.objetos.append({
            "id": ident, "type": "PipeWire:Interface:Device",
            "info": {"props": {"device.name": f"alsa_card.de_mentira_{ident}"}, "params": {
                "Route": [
                    {"index": i, "direction": "Output", "device": dispositivo,
                     "name": f"[Out] porta {i}", "available": disponivel}
                    for i, (dispositivo, disponivel) in enumerate(rotas)
                ],
            }},
        })
        return ident

    def liga(self, de: int, ate: int) -> None:
        for _porta in ("FL", "FR"):
            self.objetos.append({
                "id": self._proximo, "type": "PipeWire:Interface:Link",
                "info": {"output-node-id": de, "input-node-id": ate, "state": "active"},
            })
            self._proximo += 1

    def padrao(self, efetivo: str, escolhido: str | None) -> None:
        itens = [{"subject": 0, "key": "default.audio.sink", "type": "Spa:String:JSON",
                  "value": {"name": efetivo}}]
        if escolhido is not None:
            itens.append({"subject": 0, "key": "default.configured.audio.sink",
                          "type": "Spa:String:JSON", "value": {"name": escolhido}})
        self.objetos.append({"id": 0, "type": "PipeWire:Interface:Metadata",
                             "props": {"metadata.name": "default"}, "metadata": itens})

    def mover(self, fluxo: int, no: int) -> None:
        default = next(o for o in self.objetos if o["type"] == "PipeWire:Interface:Metadata")
        default["metadata"] += [
            {"subject": fluxo, "key": "target.node", "type": "Spa:Id", "value": no},
            {"subject": fluxo, "key": "target.object", "type": "Spa:Id", "value": no + 9}]

    def texto(self) -> str:
        return json.dumps(self.objetos)


REGRA_54 = (Path(__file__).resolve().parents[2] / "assets" / "wireplumber"
    / "54-hefesto-dualsense-alto-falante-nunca-dorme.conf")
PISO_ALSA = 744 - 31 * 16


def _a_regra_54(forma: str) -> tuple[list[str], dict[str, str]]:
    texto = REGRA_54.with_suffix(forma).read_text(encoding="utf-8")
    if forma == ".conf":
        nome, poe = re.findall(r'node\.name = "~([^"]+)".*?update-props = \{(.*?)\}', texto, re.S)[0]
        return [nome], dict(re.findall(r"([\w.-]+) = (\S+)", poe))
    grafias = re.findall(r'"(\w+)"', texto.split("local grafias = {")[1].split("}")[0])
    antes, depois = re.findall(
        r'casar\("node\.name", "([^"]+)", "([^"]+)"\)\) do\s+table\.insert\(saida\.', texto)[0]
    poe = texto.split("local saida = {")[1].split("\n}")[0]
    return ([fnmatch.translate(antes + g + depois) for g in grafias],
        dict(re.findall(r'\["([\w.-]+)"\] = (\d+)', poe)))


@pytest.mark.parametrize("forma", [".conf", ".lua"])
def test_a_saida_do_controle_so_vira_padrao_por_escolha(forma: str) -> None:
    casam, poe = _a_regra_54(forma)
    for nome in (PLACA_DO_CONTROLE_S23, PLACA_DO_CONTROLE_S23.replace("DualSense_", "DualSense_Edge_")):
        assert any(re.match(c, nome) for c in casam)
    assert not any(re.match(c, nome) for c in casam for nome in (HDMI_S23, ANALOGICA, USB, NO))
    assert af.PRIORIDADE_SESSAO_DO_SOM < int(poe["priority.session"]) < PISO_ALSA


@pytest.mark.parametrize(("lida", "dito"), [("50", "[ OK ]"), ("1009", "[WARN]")])
def test_o_doctor_diz_se_o_controle_pode_virar_a_saida_padrao(
        tmp_path: Path, lida: str, dito: str) -> None:
    posta = tmp_path / ".config/wireplumber/wireplumber.conf.d" / REGRA_54.name
    posta.parent.mkdir(parents=True)
    posta.write_bytes(REGRA_54.read_bytes())
    wpctl = tmp_path / "wpctl"
    wpctl.write_text("#!/bin/sh\n[ $1 = status ] && echo ' 41. DualSense' && exit\n"
        f"printf '%s\\n' 'node.name = \"{PLACA_DO_CONTROLE_S23}\"' "
        f"'session.suspend-timeout-seconds = \"0\"' 'priority.session = \"{lida}\"'\n")
    wpctl.chmod(0o755)
    proc = subprocess.run(["bash", "-c", 'source "$1"; check_dropin_do_alto_falante_acordado', "sh",
        str(REGRA_54.parents[2] / "scripts" / "doctor.sh")], capture_output=True, text=True,
        timeout=30, check=False, env={"HOME": str(tmp_path), "PATH": f"{tmp_path}:/usr/bin:/bin",
            "HEFESTO_WIREPLUMBER_SISTEMA": str(tmp_path / "sem")})
    assert dito in proc.stdout and "a saída padrão sozinho" in proc.stdout


def _a_mesa() -> tuple[Grafo, int]:
    g = Grafo()
    no = g.saida(NO, 10, **{"pulse.module.id": int(MODULO_DO_NO)})
    g.saida(HDMI_S23, 1000)
    mix = g.no("output.loopback-1-13", **{"media.class": "Stream/Output/Audio",
                                          "pulse.module.id": int(MODULO_DO_MIX),
                                          "target.object": NO})
    jogo = g.no("jogo_de_mentira",
        **{"media.class": "Stream/Output/Audio", "application.name": "Jogo", "target.object": NO})
    aviso = g.no("aviso_do_sistema",
        **{"media.class": "Stream/Output/Audio", "application.name": "Notificações"})
    for de in (mix, jogo, aviso):
        g.liga(de, no)
    g.padrao(HDMI_S23, HDMI_S23)
    return g, no


def _anotador(lista: list[list[str]], resposta: str = "") -> Any:
    def anotar(argv: list[str]) -> str:
        lista.append(list(argv))
        return resposta

    return anotar


PEDIDOS = {MODULO_DO_NO: "o nó", MODULO_DO_MIX: "a rota do mix"}


def test_toda_ligacao_ate_o_no_tem_dono_e_a_que_seguiu_o_padrao_sobra() -> None:
    g, _no = _a_mesa()
    veredito = af.julgar_o_grafo(g.texto(), PEDIDOS)
    assert veredito is not None
    donos = {lig.de: lig.dono for lig in veredito.ligacoes}
    assert len(veredito.ligacoes) == 3
    assert donos["output.loopback-1-13"] == "a rota do mix"
    assert donos["jogo_de_mentira"] == "pedido por Jogo"
    assert [s.de for s in veredito.sobras] == ["aviso_do_sistema"]


def _fluxo_s23(g: Grafo, nome: str) -> int:
    return g.no(nome, **{"media.class": "Stream/Output/Audio", "application.name": nome})


def test_com_o_controle_escolhido_o_fluxo_que_segue_o_padrao_tem_dono() -> None:
    g = Grafo()
    no = g.saida(NO, 10)
    g.saida(HDMI_S23, 1000)
    for nome in ("navegador", "jogo_sem_alvo"):
        g.liga(_fluxo_s23(g, nome), no)
    g.padrao(NO, NO)
    veredito = af.julgar_o_grafo(g.texto(), {})
    assert veredito is not None and len(veredito.ligacoes) == 2
    assert veredito.sobras == ()
    assert {lig.dono for lig in veredito.ligacoes} == {af.DONO_DO_PADRAO_ESCOLHIDO}


def test_o_fluxo_que_segue_o_no_eleito_sozinho_segue_sobra() -> None:
    g = _eleito_pelo_historico()
    no = next(o["id"] for o in g.objetos if o["info"].get("props", {}).get("node.name") == NO)
    g.liga(_fluxo_s23(g, "navegador"), no)
    veredito = af.julgar_o_grafo(g.texto(), {})
    assert veredito is not None
    assert [s.de for s in veredito.sobras] == ["navegador"]


def test_o_fluxo_movido_a_mao_para_o_no_tem_dono() -> None:
    g, no = _a_mesa()
    movido = _fluxo_s23(g, "movido_a_mao")
    g.liga(movido, no)
    g.mover(movido, no)
    veredito = af.julgar_o_grafo(g.texto(), PEDIDOS)
    assert veredito is not None
    donos = {lig.de: lig.dono for lig in veredito.ligacoes}
    assert donos["movido_a_mao"] == "pedido por movido_a_mao"
    assert [s.de for s in veredito.sobras] == ["aviso_do_sistema"]


def test_o_laco_de_um_modulo_que_ninguem_guarda_e_sobra_mesmo_apontando_para_ca() -> None:
    g, no = _a_mesa()
    morto = g.no("output.loopback-9-1", **{"media.class": "Stream/Output/Audio",
                                           "pulse.module.id": int(MODULO_MORTO),
                                           "target.object": NO})
    g.liga(morto, no)
    veredito = af.julgar_o_grafo(g.texto(), PEDIDOS)
    assert veredito is not None
    assert "output.loopback-9-1" in {s.de for s in veredito.sobras}


def test_a_escuta_que_o_produto_abre_tem_dono_e_a_sobra_na_saida_segue() -> None:
    g, _no = _a_mesa()
    hdmi = next(o["id"] for o in g.objetos if o["info"].get("props", {}).get("node.name") == HDMI_S23)
    referencia = g.no("hefesto-voz-referencia-aabbcc",
        **{"media.class": "Stream/Input/Audio", "stream.capture.sink": True})
    g.liga(hdmi, referencia)
    ponte = g.no("hefesto-ponte-aabbcc-haptica", **{
        "media.class": "Stream/Input/Audio", "application.name": "pw-record",
        "target.object": 7})
    g.liga(g.saida(PLACA_DO_CONTROLE_S23, 5), ponte)
    veredito = af.julgar_o_grafo(g.texto(), PEDIDOS)
    assert veredito is not None
    donos = {lig.ate: lig.dono for lig in veredito.ligacoes}
    assert donos["hefesto-voz-referencia-aabbcc"] == "o Hefesto (hefesto-voz-referencia-aabbcc)"
    assert donos["hefesto-ponte-aabbcc-haptica"] == "o Hefesto (hefesto-ponte-aabbcc-haptica)"
    assert [s.de for s in veredito.sobras] == ["aviso_do_sistema"]


def test_sem_o_grafo_o_vigia_diz_nao_sei() -> None:
    assert af.julgar_o_grafo(None, PEDIDOS) is None
    assert af.julgar_o_grafo("pw-dump: erro", PEDIDOS) is None


class _Store:
    def __init__(self) -> None:
        self.contas: dict[str, int] = {}

    def bump(self, nome: str) -> None:
        self.contas[nome] = self.contas.get(nome, 0) + 1


class _No:
    nome = NO
    module_id = MODULO_DO_NO
    _rotas = (MODULO_DO_MIX,)


class _GerenciadorS23:
    def __init__(self) -> None:
        self.nos = {P1_S3: _No()}


def test_o_vigia_acusa_na_segunda_leitura_uma_vez_e_nunca_desfaz(monkeypatch: pytest.MonkeyPatch) -> None:
    g, _no = _a_mesa()
    escritas: list[list[str]] = []
    monkeypatch.setattr(af, "_rodar", _anotador(escritas))
    sub = mod.AltoFalanteSubsystem()
    sub._ler_o_grafo_injetado = g.texto
    sub._gerenciador = _GerenciadorS23()
    sub._store = _Store()
    sub.vigiar_o_grafo()
    assert sub._store.contas.get("som.grafo.sobras", 0) == 0
    sub.vigiar_o_grafo()
    sub.vigiar_o_grafo()
    assert sub._store.contas.get("som.grafo.sobras") == 1
    assert [s.de for s in sub.ultimo_veredito.sobras] == ["aviso_do_sistema"]
    assert escritas == []


def _leitor_s23(lidas: list[str], g: Grafo) -> Any:
    def ler() -> str:
        lidas.append("x")
        return g.texto()

    return ler


def test_o_vigia_le_o_grafo_pelo_dono_unico(monkeypatch: pytest.MonkeyPatch) -> None:
    g, _no = _a_mesa()
    lidas: list[str] = []
    monkeypatch.setattr(rs, "ler_o_pw_dump", _leitor_s23(lidas, g))
    sub = mod.AltoFalanteSubsystem()
    sub._gerenciador = _GerenciadorS23()
    assert sub.vigiar_o_grafo() is not None
    assert lidas == ["x"]


class _Parada:
    def __init__(self, voltas: int) -> None:
        self.voltas = voltas

    def wait(self, _s: float) -> bool:
        self.voltas -= 1
        return self.voltas < 0


def test_o_vigia_le_o_grafo_parado_ao_menos_a_cada_teto(monkeypatch: pytest.MonkeyPatch) -> None:
    relogio = [0.0]

    def monotonic() -> float:
        relogio[0] += mod.VIGIA_DO_GRAFO_S
        return relogio[0]

    class _Retrato:
        vivo = True

        def marca(self, _tipos: Any) -> int:
            return 7

    g = Grafo()
    g.saida(NO, 10)
    g.padrao(HDMI_S23, HDMI_S23)
    lidas: list[str] = []
    monkeypatch.setattr(rs, "RETRATO", _Retrato())
    monkeypatch.setattr(mod, "time", SimpleNamespace(monotonic=monotonic))
    sub = mod.AltoFalanteSubsystem(fonte_de_controles=list)
    sub._ler_o_grafo_injetado = _leitor_s23(lidas, g)
    sub._gerenciador = _GerenciadorS23()
    monkeypatch.setattr(sub, "_parar", _Parada(int(3 * mod.TETO_DO_VIGIA_S / mod.VIGIA_DO_GRAFO_S)))
    sub._vigiar_em_laco()
    assert len(lidas) >= 3
    assert len(lidas) <= 4


def _eleito_pelo_historico() -> Grafo:
    g = Grafo()
    g.saida(NO, 10)
    g.saida(ANALOGICA, 500)
    g.saida(USB, 2000)
    g.saida(PLACA_DO_CONTROLE_S23, 1109)
    g.padrao(NO, HDMI_S23)
    return g


HISTORICO = [HDMI_S23, NO, ANALOGICA]


def test_o_no_que_o_wireplumber_elegeu_sozinho_sai_para_a_escolhida_antes() -> None:
    veredito = af.julgar_o_grafo(_eleito_pelo_historico().texto(), {})
    assert veredito is not None and veredito.padrao_eleito_sozinho
    escritas: list[list[str]] = []
    destino = af.tirar_o_hefesto_do_padrao(veredito, HISTORICO, [PLACA_DO_CONTROLE_S23],
        runner=_anotador(escritas))
    assert destino == ANALOGICA
    assert escritas == [af.argv_do_padrao_efetivo(ANALOGICA)]
    plano = " ".join(escritas[0])
    assert "default.audio.sink" in plano and "configured" not in plano


def test_sem_historico_vale_a_prioridade_fora_do_hefesto_e_do_controle() -> None:
    veredito = af.julgar_o_grafo(_eleito_pelo_historico().texto(), {})
    assert veredito is not None
    assert af.padrao_sem_o_hefesto(veredito, [], [PLACA_DO_CONTROLE_S23]) == USB


def test_a_escolha_explicita_do_controle_vale() -> None:
    g = Grafo()
    g.saida(NO, 10)
    g.saida(HDMI_S23, 1000)
    g.padrao(NO, NO)
    veredito = af.julgar_o_grafo(g.texto(), {})
    assert veredito is not None and not veredito.padrao_eleito_sozinho
    escritas: list[list[str]] = []
    assert af.tirar_o_hefesto_do_padrao(veredito, [NO, HDMI_S23], runner=_anotador(escritas)) == ""
    assert escritas == []


ALTO_FALANTE_DO_NOTEBOOK = "alsa_output.pci-0000_00_1f.3-platform-skl_hda_dsp_generic.HiFi__Speaker__sink"
FONE_DO_NOTEBOOK = "alsa_output.pci-0000_00_1f.3-platform-skl_hda_dsp_generic.HiFi__Headphones__sink"
O_CONTROLE_SO_E_PADRAO_POR_ESCOLHA = "D-2812-A-SAIDA-DO-CONTROLE-SO-E-PADRAO-QUANDO-E-A-ESCOLHA-DE-AGORA"
NO_CABO_O_NO_NAO_VIRA_PADRAO = "D-0609-O-NO-DE-SOM-VIVE-COM-O-CONTROLE"
A_SAIDA_SEM_PORTA_LIGADA_FICA_DE_FORA = "D-2012-A-SAIDA-SEM-PORTA-LIGADA-NAO-RECEBE-O-PADRAO"
CONTROLE_CRU = ("alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Wireless_Controller-00.HiFi__Speaker__sink")


def _controle_renomeado() -> str:
    return eh.MOLDE_DO_NOME.format(marca="aabbcc")


def _notebook_com_o_controle_eleito(controle: str, fone: str | None = None) -> Grafo:
    g = Grafo()
    g.saida(ALTO_FALANTE_DO_NOTEBOOK, 900)
    if fone is not None:
        placa = g.aparelho([(0, "yes"), (1, fone)])
        g.saida(FONE_DO_NOTEBOOK, 1100, **{"device.id": placa, "card.profile.device": 1})
    g.saida(controle, 1500)
    g.saida(NO, 10)
    g.padrao(controle, FONE_DO_NOTEBOOK)
    return g


@pytest.mark.parametrize("controle", [CONTROLE_CRU, "renomeado"])
def test_o_controle_eleito_sem_escolha_devolve_o_padrao_ao_computador(controle: str) -> None:
    assert O_CONTROLE_SO_E_PADRAO_POR_ESCOLHA and NO_CABO_O_NO_NAO_VIRA_PADRAO
    controle = _controle_renomeado() if controle == "renomeado" else controle
    veredito = af.julgar_o_grafo(_notebook_com_o_controle_eleito(controle).texto(), {})
    assert veredito is not None and veredito.padrao_eleito_sozinho
    escritas: list[list[str]] = []
    destino = af.tirar_o_hefesto_do_padrao(veredito, [FONE_DO_NOTEBOOK], [CONTROLE_CRU],
        runner=_anotador(escritas))
    assert destino == ALTO_FALANTE_DO_NOTEBOOK
    assert escritas == [af.argv_do_padrao_efetivo(ALTO_FALANTE_DO_NOTEBOOK)]


def test_a_escolhida_sem_porta_ligada_conta_como_fora() -> None:
    assert A_SAIDA_SEM_PORTA_LIGADA_FICA_DE_FORA
    veredito = af.julgar_o_grafo(_notebook_com_o_controle_eleito(CONTROLE_CRU, fone="no").texto(),
        {})
    assert veredito is not None and veredito.padrao_eleito_sozinho
    assert af.padrao_sem_o_hefesto(veredito, [FONE_DO_NOTEBOOK]) == ALTO_FALANTE_DO_NOTEBOOK
    ligado = af.julgar_o_grafo(_notebook_com_o_controle_eleito(CONTROLE_CRU, fone="yes").texto(),
        {})
    assert ligado is not None
    assert af.padrao_sem_o_hefesto(ligado, [FONE_DO_NOTEBOOK]) == FONE_DO_NOTEBOOK


SO_A_ESCOLHA_DE_AGORA = O_CONTROLE_SO_E_PADRAO_POR_ESCOLHA


def test_o_controle_escolhido_antes_na_pilha_nao_segura_o_padrao() -> None:
    assert SO_A_ESCOLHA_DE_AGORA
    veredito = af.julgar_o_grafo(_notebook_com_o_controle_eleito(CONTROLE_CRU).texto(), {})
    assert veredito is not None
    escritas: list[list[str]] = []
    assert af.tirar_o_hefesto_do_padrao(veredito,
        [FONE_DO_NOTEBOOK, CONTROLE_CRU, ALTO_FALANTE_DO_NOTEBOOK], [],
        runner=_anotador(escritas)) == ALTO_FALANTE_DO_NOTEBOOK
    assert escritas == [af.argv_do_padrao_efetivo(ALTO_FALANTE_DO_NOTEBOOK)]


@pytest.mark.parametrize("controle", [CONTROLE_CRU, "renomeado", NO])
def test_a_volta_tira_o_eleito_sozinho_e_prende_de_novo_quem_pediu_o_controle(
        monkeypatch: pytest.MonkeyPatch, controle: str) -> None:
    assert O_CONTROLE_SO_E_PADRAO_POR_ESCOLHA
    controle = _controle_renomeado() if controle == "renomeado" else controle
    g = _notebook_com_o_controle_eleito(controle)
    itens = g.objetos[-1]["metadata"]
    padrao = [controle]
    escritas: list[list[str]] = []

    def retrato_vivo(argv: list[str]) -> str | None:
        if argv[:2] == ["pactl", "get-default-sink"]:
            return padrao[0] + "\n"
        nomes = (ALTO_FALANTE_DO_NOTEBOOK, controle)
        return "".join(f"{i}\t{n}\tPipeWire\ts16le\tRUNNING\n" for i, n in enumerate(nomes))

    def solta(alvo: str, chave: str = "target.node") -> int:
        fluxo = g.no("jogo", **{"media.class": "Stream/Output/Audio", "target.object": alvo})
        itens.extend({"subject": fluxo, "key": k, "value": -1} for k in {"target.node", chave})
        return fluxo

    def muda(nome: str) -> None:
        itens[0]["value"], padrao[0] = {"name": nome}, nome

    monkeypatch.setattr(rs, "responder", retrato_vivo)
    monkeypatch.setattr(af, "_rodar", _anotador(escritas))
    monkeypatch.setattr(af, "historico_das_saidas", lambda: [FONE_DO_NOTEBOOK])
    sub = mod.AltoFalanteSubsystem(fonte_de_controles=list)
    for nome in ("_anotar_as_placas", "_anotar_o_pc_inteiro", "_casar_as_pontes"):
        monkeypatch.setattr(sub, nome, lambda *_a: None)
    sub._ler_o_grafo_injetado = g.texto
    sub._store = _Store()
    som = SimpleNamespace(nos={}, reconciliar=lambda _a: None)
    muda(ALTO_FALANTE_DO_NOTEBOOK)
    solta(controle)
    sub.vigiar_o_grafo()
    muda(controle)
    solto = solta(controle)
    sub.vigiar_o_grafo()
    sub._reconciliar(som)
    assert escritas == [af.argv_do_padrao_efetivo(ALTO_FALANTE_DO_NOTEBOOK)]
    assert sub._store.contas.get("som.grafo.padrao_devolvido") == 1
    escritas.clear()
    solta(ALTO_FALANTE_DO_NOTEBOOK)
    solta(controle, "target.object")
    muda(ALTO_FALANTE_DO_NOTEBOOK)
    for _volta in range(2):
        sub._reconciliar(som)
    assert escritas == [["pw-metadata", "-n", "default", "-d", str(solto), "target.node"]]


def test_sem_o_retrato_vivo_a_volta_nao_pergunta_ao_servidor(monkeypatch: pytest.MonkeyPatch) -> None:
    perguntas: list[list[str]] = []
    monkeypatch.setattr(af, "_rodar", _anotador(perguntas))
    monkeypatch.setattr(af, "rodar_pactl", _anotador(perguntas))
    sub = mod.AltoFalanteSubsystem(fonte_de_controles=list)
    sub._ler_o_grafo_injetado = _eleito_pelo_historico().texto
    for resposta in (None, rs.NAO_SEI):
        monkeypatch.setattr(rs, "responder", lambda _argv, r=resposta: r)
        sub._o_no_do_hefesto_nao_fica_padrao(None)
    assert perguntas == []


def test_o_historico_se_le_da_escolhida_ao_mais_velho() -> None:
    guardado = {"default.configured.audio.sink": HDMI_S23, "default.configured.audio.sink.0": NO,
        "default.configured.audio.sink.1": ANALOGICA}
    assert af.historico_das_saidas(guardado.get) == HISTORICO


def test_o_doctor_diz_a_sobra_o_padrao_eleito_e_o_padrao_anterior() -> None:
    g, _no = _a_mesa()
    modulos = [(MODULO_DO_NO, "module-null-sink", f"sink_name={NO} format=s16le"),
        (MODULO_DO_MIX, "module-loopback", f"source={HDMI_S23}.monitor sink={NO}")]
    linhas = cmd_doctor._linhas_do_grafo_do_som(g.texto(), modulos, [HDMI_S23, NO])
    avisos = [m for t, m in linhas if t == "[WARN]"]
    assert avisos == [f"som: aviso_do_sistema toca em {NO} sem ninguém ter pedido"]
    assert any(t == "[INFO]" and NO in m for t, m in linhas)
    eleito = cmd_doctor._linhas_do_grafo_do_som(_eleito_pelo_historico().texto(), [], [])
    assert any(t == "[WARN]" and "sem ninguém a ter escolhido" in m for t, m in eleito)
    assert cmd_doctor._linhas_do_grafo_do_som(None, None, []) == []


PRAZO_DA_SUITE_S = 30.0
MAC1 = "aabbcc000001"
MAC2 = "aabbcc000002"


def _handle_real() -> Any:
    from pydualsense.pydualsense import DSAudio, DSLight, DSTrigger

    from hefesto_dualsense4unix.core.backend_pydualsense import _PinnedPyDualSense

    h = _PinnedPyDualSense.__new__(_PinnedPyDualSense)
    h.audio = DSAudio()
    h.light = DSLight()
    h.triggerL = DSTrigger()
    h.triggerR = DSTrigger()
    h.leftMotor = 0
    h.rightMotor = 0
    h._suppress_leds = False
    h._volumes_audio = [None] * 4
    h._mic_mute_desejado = None
    h._raw_trigger_left = None
    h._raw_trigger_right = None
    h.connected = True
    h.conType = SimpleNamespace(name="USB")
    return h


def _backend_com_dois(volume: int = 0) -> tuple[Any, Any, Any]:
    from hefesto_dualsense4unix.core.backend_pydualsense import PyDualSenseController
    from hefesto_dualsense4unix.core.evdev_reader import EvdevReader

    reader = EvdevReader(device_path=None)
    reader._device_path = None
    inst = PyDualSenseController(evdev_reader=reader)
    h1, h2 = _handle_real(), _handle_real()
    inst._handles = {"AA:BB:CC:00:00:01": h1, "AA:BB:CC:00:00:02": h2}
    inst._primary_key = "AA:BB:CC:00:00:01"
    if volume:
        inst.set_speaker_volume(volume, uniq=MAC1)
    return inst, h1, h2


class TestBackendDevolveAPosse:
    def test_release_zera_os_bits_de_audio_do_report(self) -> None:
        inst, h1, _ = _backend_com_dois()
        assert inst.set_speaker_volume(180, uniq=MAC1) is True
        common = h1._build_common(rumble_asserted=False)
        assert common[0] & rep.VALID_FLAG0_SPEAKER_VOLUME
        assert common[0] & rep.VALID_FLAG0_HEADPHONE_VOLUME
        assert common[rep.COMMON_SPEAKER_VOLUME] == 180

        assert inst.release_speaker_volume(uniq=MAC1) is True
        common = h1._build_common(rumble_asserted=False)
        assert common[0] & rep.VALID_FLAG0_AUDIO_MASK == 0
        assert list(common[4:8]) == [0, 0, 0, 0]

    def test_release_apaga_a_preferencia(self) -> None:
        inst, h1, _ = _backend_com_dois(180)
        assert h1._speaker_volume_pref == 180
        inst.release_speaker_volume(uniq=MAC1)
        assert h1._speaker_volume_pref is None
        assert h1._volumes_audio == [None] * 4

    def test_muted_false_depois_do_release_nao_reabre_a_posse(self) -> None:
        inst, h1, _ = _backend_com_dois(180)
        inst.release_speaker_volume(uniq=MAC1)

        assert inst.set_speaker_volume(muted=False, uniq=MAC1) is False
        assert h1._volumes_audio == [None] * 4
        assert inst.speaker_state_for(MAC1) is None
        common = h1._build_common(rumble_asserted=False)
        assert common[0] & rep.VALID_FLAG0_AUDIO_MASK == 0

    def test_mudo_como_primeira_escrita_e_recusado(self) -> None:
        inst, h1, _ = _backend_com_dois()
        assert inst.set_speaker_volume(muted=True, uniq=MAC1) is False
        assert inst.set_speaker_volume(muted=False, uniq=MAC1) is False
        assert h1._volumes_audio == [None] * 4
        assert getattr(h1, "_speaker_volume_pref", None) is None
        assert inst.speaker_state_for(MAC1) is None

    def test_com_volume_conhecido_o_par_mudo_desmudo_funciona(self) -> None:
        inst, *_ = _backend_com_dois(180)
        assert inst.set_speaker_volume(muted=True, uniq=MAC1) is True
        assert inst.speaker_state_for(MAC1) == {"volume": 180, "muted": True}
        assert inst.set_speaker_volume(muted=False, uniq=MAC1) is True
        assert inst.speaker_state_for(MAC1) == {"volume": 180, "muted": False}

    def test_release_so_solta_o_controle_do_uniq(self) -> None:
        inst, h1, h2 = _backend_com_dois(180)
        inst.set_speaker_volume(90, uniq=MAC2)
        inst.release_speaker_volume(uniq=MAC1)
        assert h1._volumes_audio == [None] * 4
        assert h2._volumes_audio[1] == 90
        assert inst.speaker_state_for(MAC2) == {"volume": 90, "muted": False}

    def test_release_sem_uniq_vai_no_primario(self) -> None:
        inst, h1, h2 = _backend_com_dois(180)
        inst.set_speaker_volume(90, uniq=MAC2)
        assert inst.release_speaker_volume() is True
        assert h1._volumes_audio == [None] * 4
        assert h2._volumes_audio[1] == 90

    def test_release_de_controle_inexistente_devolve_false(self) -> None:
        inst, *_ = _backend_com_dois()
        assert inst.release_speaker_volume(uniq="aabbcc0000ff") is False

    def test_release_e_idempotente(self) -> None:
        inst, *_ = _backend_com_dois(180)
        assert inst.release_speaker_volume(uniq=MAC1) is True
        assert inst.release_speaker_volume(uniq=MAC1) is True
        assert inst.speaker_state_for(MAC1) is None

    def test_handle_que_estoura_nao_vira_sucesso(self) -> None:
        inst, h1, _ = _backend_com_dois(180)

        def _explode() -> None:
            raise OSError("controle sumiu no meio da devolução")

        h1.release_audio_volumes = _explode  # type: ignore[method-assign]
        assert inst.release_speaker_volume(uniq=MAC1) is False


class _ControllerComSpeaker(FakeController):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.real, self.h1, self.h2 = _backend_com_dois()
        self.pedidos: list[tuple[str, Any, Any, Any]] = []
        self.aceita = True

    def set_speaker_volume(self, volume: int | None = None, *, muted: bool | None = None,
            uniq: str | None = None) -> bool:
        self.pedidos.append(("set", volume, muted, uniq))
        if not self.aceita:
            return False
        return self.real.set_speaker_volume(volume, muted=muted, uniq=uniq)

    def release_speaker_volume(self, *, uniq: str | None = None) -> bool:
        self.pedidos.append(("release", None, None, uniq))
        if not self.aceita:
            return False
        return self.real.release_speaker_volume(uniq=uniq)

    def speaker_state_for(self, uniq: str | None = None) -> dict[str, Any] | None:
        return self.real.speaker_state_for(uniq)


@pytest.fixture
def isolated_profiles_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    target = tmp_path / "profiles"
    target.mkdir()
    monkeypatch.setattr(loader_module, "profiles_dir", lambda ensure=False: target)
    return target


@pytest.fixture
async def daemon_vivo(tmp_path: Path, isolated_profiles_dir: Path) -> Any:
    fc = _ControllerComSpeaker(transport="usb")
    fc.connect()
    fc.describe_controllers = lambda: [  # type: ignore[method-assign]
        {"index": 0, "connected": True, "transport": "usb",
         "is_primary": True, "uniq": MAC1},
        {"index": 1, "connected": True, "transport": "usb",
         "is_primary": False, "uniq": MAC2},
    ]
    store = StateStore()
    manager = ProfileManager(controller=fc, store=store)
    save_profile(Profile(name="fallback", match=MatchAny(), priority=0))

    daemon_mock = MagicMock()
    daemon_mock._last_state = None
    daemon_mock._bt_mic_subsystem = None
    daemon_mock._hotkey_manager = None
    daemon_mock.config = MagicMock(mouse_emulation_enabled=False, mouse_speed=6,
        mouse_scroll_speed=1, rumble_policy="balanceado", rumble_policy_custom_mult=0.7,
        mic_button_toggles_system=True, bt_mic_enabled=False)

    socket_path = tmp_path / "hefesto-dualsense4unix.sock"
    server = IpcServer(controller=fc, store=store, profile_manager=manager, socket_path=socket_path,
        daemon=daemon_mock)
    await server.start()
    try:
        yield SimpleNamespace(socket=socket_path, fc=fc, store=store, server=server)
    finally:
        await server.stop()


async def _chamar(socket_path: Path, metodo: str, params: Any = None) -> Any:
    async with IpcClient.connect(socket_path, timeout=PRAZO_DA_SUITE_S) as client:
        return await client.call(metodo, params or {}, timeout=PRAZO_DA_SUITE_S)


async def _spk(env: Any, **params: Any) -> Any:
    return await _chamar(env.socket, "speaker.set", params)


async def _cli(*args: Any) -> int:
    with pytest.raises(typer.Exit) as exc:
        await asyncio.to_thread(cmd_speaker.speaker_cmd, *args)
    return int(exc.value.exit_code)


def _entrada(payload: dict[str, Any], uniq: str) -> dict[str, Any]:
    for entry in payload["controllers"]:
        if entry.get("uniq") == uniq:
            return entry
    raise AssertionError(f"controle {uniq} ausente do payload")


class TestReleaseNoProtocolo:
    async def test_a_chamada_do_teste_nao_usa_o_prazo_do_produto(self, daemon_vivo: Any,
            monkeypatch: pytest.MonkeyPatch) -> None:

        monkeypatch.setattr(ipc_client, "_prazo_do_metodo", lambda _m: 1e-6)
        monkeypatch.setattr(ipc_client, "_CONNECT_TIMEOUT_S", 1e-6)
        assert "controllers" in await _chamar(daemon_vivo.socket, "daemon.state_full")

    async def test_a_chave_speaker_some_do_estado(self, env: Any) -> None:
        await _spk(env, volume=180, uniq=MAC1)
        payload = await _chamar(env.socket, "daemon.state_full")
        assert _entrada(payload, MAC1)["speaker"]["volume"] == 180

        res = await _spk(env, release=True, uniq=MAC1)
        assert res["status"] == "ok"
        assert res["speaker"] is None
        payload = await _chamar(env.socket, "daemon.state_full")
        assert "speaker" not in _entrada(payload, MAC1)
        assert "speaker" not in (_entrada(payload, MAC1).get("inputs") or {})

    async def test_release_chega_ao_metodo_do_servico(self, env: Any) -> None:
        await _spk(env, release=True, uniq=MAC2)
        assert env.fc.pedidos == [("release", None, None, MAC2)]

    async def test_muted_false_depois_do_release_e_recusado_com_o_caminho(self,
            env: Any) -> None:
        await _spk(env, volume=180, uniq=MAC1)
        await _spk(env, release=True, uniq=MAC1)
        env.fc.pedidos.clear()

        with pytest.raises(RuntimeError, match="sem volume conhecido"):
            await _spk(env, muted=False, uniq=MAC1)

        assert env.fc.pedidos == []
        payload = await _chamar(env.socket, "daemon.state_full")
        assert "speaker" not in _entrada(payload, MAC1)

    @pytest.mark.parametrize(("pedido", "motivo"), [
        ({"muted": True, "uniq": MAC1}, "sem volume conhecido"),
        ({"release": True, "volume": 100}, "não combina"),
        ({"release": True, "muted": True}, "não combina"),
        ({"release": "sim"}, "'release' precisa ser boolean")],
        ids=["mudo-sem-volume", "release-com-volume", "release-com-mudo", "release-de-tipo-errado"])
    async def test_mudo_antes_de_qualquer_volume_e_recusado(self, daemon_vivo: Any,
            pedido: dict[str, Any], motivo: str) -> None:
        with pytest.raises(RuntimeError, match=motivo):
            await _spk(daemon_vivo, **pedido)
        assert daemon_vivo.fc.pedidos == []

    async def test_release_false_nao_devolve_nada(self, env: Any) -> None:
        res = await _spk(env, release=False, volume=90, uniq=MAC1)
        assert res["status"] == "ok"
        assert res["speaker"] == {"volume": 90, "muted": False}
        assert env.fc.pedidos == [("set", 90, None, MAC1)]

    async def test_backend_sem_o_metodo_recusa_com_motivo(self, env: Any) -> None:
        env.fc.release_speaker_volume = None  # type: ignore[assignment]
        with pytest.raises(RuntimeError, match="backend sem suporte a devolução"):
            await _spk(env, release=True)

    async def test_sem_controle_responde_sem_controle(self, env: Any) -> None:
        env.fc.aceita = False
        res = await _spk(env, release=True)
        assert res["status"] == "sem_controle"


class TestPonteDaJanela:
    def test_release_manda_a_chave_e_o_uniq(self, monkeypatch: pytest.MonkeyPatch) -> None:
        vistos: list[tuple[str, dict[str, Any]]] = []
        monkeypatch.setattr(ipc_bridge, "_safe_call", lambda metodo, params,
            **_teto: (vistos.append((metodo, params)), (True, {"status": "ok"}))[1])
        assert ipc_bridge.speaker_set(uniq=MAC1, release=True) is True
        assert vistos == [("speaker.set", {"release": True, "uniq": MAC1})]

    def test_volume_continua_indo_explicito(self, monkeypatch: pytest.MonkeyPatch) -> None:
        vistos: list[dict[str, Any]] = []
        monkeypatch.setattr(ipc_bridge, "_safe_call", lambda metodo, params,
            **_teto: (vistos.append(params), (True, {"status": "ok"}))[1])
        ipc_bridge.speaker_set(volume=180, muted=False, uniq=MAC2)
        assert vistos == [{"volume": 180, "muted": False, "uniq": MAC2}]

    def test_release_com_volume_e_erro_de_programacao(self) -> None:
        with pytest.raises(ValueError, match="não combina"):
            ipc_bridge.speaker_set(volume=100, release=True)


@pytest.fixture
def env(daemon_vivo: Any) -> Any:
    return daemon_vivo


@pytest.fixture
def cli(daemon_vivo: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    env = daemon_vivo
    monkeypatch.setattr("hefesto_dualsense4unix.cli.ipc_client.ipc_socket_path", lambda: env.socket)
    env.chamadas = []
    original = env.server._handlers["speaker.set"]

    async def _espiao(params: dict[str, Any]) -> Any:
        env.chamadas.append(params)
        return await original(params)

    env.server._handlers["speaker.set"] = _espiao
    return env


class TestCliSpeaker:
    async def test_release_chega_ao_daemon_e_solta_a_posse(self, cli: Any) -> None:
        await _spk(cli, volume=180, uniq=MAC1)

        assert await _cli("release", None, MAC1) == 0
        assert cli.fc.pedidos[-1] == ("release", None, None, MAC1)

        payload = await _chamar(cli.socket, "daemon.state_full")
        assert "speaker" not in _entrada(payload, MAC1)

    async def test_volume_em_porcentagem_vira_0_255(self, cli: Any) -> None:
        from hefesto_dualsense4unix.core.speaker_scale import volume_do_percentual

        esperado = volume_do_percentual(60)
        assert esperado < 153

        assert await _cli("volume", 60, MAC1) == 0
        assert cli.fc.pedidos == [("set", esperado, None, MAC1)]

    @pytest.mark.parametrize(("acao", "pct", "saida"), [("volume", 140, 2), ("status", None, 0)])
    async def test_volume_fora_da_faixa_nem_sai_do_terminal(self, cli: Any, acao: str,
            pct: int | None, saida: int) -> None:
        assert await _cli(acao, pct, None) == saida
        assert cli.chamadas == []

    async def test_mute_sem_volume_conhecido_e_recusado_sem_ir_ao_fio(self,
            cli: Any) -> None:

        assert await _cli("mute", None, MAC1) == 1
        assert cli.chamadas == []
        assert cli.fc.pedidos == []

    async def test_mute_com_volume_conhecido_passa(self, cli: Any) -> None:
        await _spk(cli, volume=180, uniq=MAC1)
        cli.fc.pedidos.clear()

        assert await _cli("mute", None, MAC1) == 0
        assert cli.fc.pedidos == [("set", None, True, MAC1)]
        assert cli.fc.real.speaker_state_for(MAC1) == {"volume": 180, "muted": True}

    def test_acao_invalida_sai_com_2(self) -> None:
        with pytest.raises(typer.Exit) as exc:
            cmd_speaker.speaker_cmd("desligar")
        assert exc.value.exit_code == 2

    def test_daemon_offline_sai_com_erro(self, tmp_path: Path,
            monkeypatch: pytest.MonkeyPatch) -> None:

        monkeypatch.setattr("hefesto_dualsense4unix.cli.ipc_client.ipc_socket_path",
            lambda: tmp_path / "nao-existe.sock")
        with pytest.raises(typer.Exit) as exc:
            cmd_speaker.speaker_cmd("release")
        assert exc.value.exit_code == 3

    def test_o_comando_esta_registrado_no_cli(self) -> None:
        from hefesto_dualsense4unix.cli.app import app

        nomes = {
            info.name or (info.callback.__name__ if info.callback else "")
            for info in app.registered_commands
        }
        assert "speaker" in nomes


class TestDocumentoDoProtocolo:
    def _texto(self) -> str:
        bruto = (RAIZ / "docs" / "protocol" / "ipc-unix-socket.md").read_text(encoding="utf-8")
        return " ".join(bruto.split())

    def test_a_tabela_por_byte_e_por_bit_esta_publicada(self) -> None:
        texto = self._texto()
        for linha in ("common[4]", "common[5]", "common[6]", "common[7]", "common[9]"):
            assert linha in texto
        for bit in ("flag0 0x10", "flag0 0x20", "flag0 0x40", "flag0 0x80", "flag1 0x02"):
            assert bit in texto

    def test_a_consequencia_do_botao_de_microfone_esta_escrita(self) -> None:
        texto = self._texto()
        assert "NÃO mata o botão de microfone do controle" in texto

    def test_o_release_esta_documentado_sem_promessa_de_restauracao(self) -> None:
        texto = self._texto()
        assert "release: true" in texto
        assert "devolve o CONTROLE, não o valor" in texto


SINK_CONTROLE = ("alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Wireless_Controller-00.analog-surround-40")
SINK_HDMI = "alsa_output.pci-0000_0a_00.1.hdmi-stereo"
SINK_SPDIF = "alsa_output.pci-0000_0c_00.4.iec958-stereo"
LISTA_DE_SINKS = (
    f"59\t{SINK_CONTROLE}\tPipeWire\ts16le 4ch 48000Hz\tSUSPENDED\n"
    f"61\t{SINK_SPDIF}\tPipeWire\ts32le 2ch 48000Hz\tSUSPENDED\n"
    f"9256\t{SINK_HDMI}\tPipeWire\ts16le 2ch 48000Hz\tSUSPENDED\n"
)


class _PactlS25:
    def __init__(self, *, padrao: str = SINK_HDMI, sinks: str = LISTA_DE_SINKS):
        self.padrao = padrao
        self.sinks = sinks
        self.chamadas: list[list[str]] = []

    def __call__(self, argv: list[str]) -> str:
        self.chamadas.append(list(argv))
        if argv[:2] == ["pactl", "get-default-sink"]:
            return self.padrao + "\n"
        if argv[:3] == ["pactl", "list", "sinks"]:
            return self.sinks
        if argv[:2] == ["pactl", "set-default-sink"]:
            self.padrao = argv[2]
            return ""
        return ""

    @property
    def escritas(self) -> list[list[str]]:
        return [c for c in self.chamadas if "set-default-sink" in c]


class _Tocador:
    def __init__(self, codigo: int = 0) -> None:
        self.codigo = codigo
        self.argvs: list[list[str]] = []

    def __call__(self, argv: list[str]) -> int:
        self.argvs.append(list(argv))
        return self.codigo

    @property
    def sinks_usados(self) -> list[str]:
        fora: list[str] = []
        for argv in self.argvs:
            for parte in argv:
                if parte.startswith(("--device=", "--target=")):
                    fora.append(parte.split("=", 1)[1])
        return fora


ARQUIVO_DE_SOM = "/usr/share/sounds/freedesktop/stereo/audio-volume-change.oga"


def _tocar_s25(**kwargs: Any) -> Any:
    base: dict[str, Any] = {"runner": _PactlS25(), "tocador": _Tocador(),
        "achar": _usr_bin, "ligado": True}
    base.update(kwargs)
    sink = base.pop("sink", SINK_CONTROLE)
    arquivo = base.pop("arquivo", ARQUIVO_DE_SOM)
    with patch.object(audio_saida, "arquivo_de_confirmacao", lambda: arquivo):
        return tocar_confirmacao(sink, **base)


def test_o_som_sai_no_sink_do_controle_explicitamente() -> None:
    tocador = _Tocador()
    resultado = _tocar_s25(tocador=tocador)

    assert resultado.tocou
    assert tocador.sinks_usados == [SINK_CONTROLE]
    assert SINK_HDMI not in " ".join(tocador.argvs[0])


def test_sink_fora_da_lista_viva_nao_toca_e_avisa() -> None:
    tocador = _Tocador()
    resultado = _tocar_s25(sink="alsa_output.sumiu_com_o_cabo", tocador=tocador)

    assert not resultado.tocou
    assert resultado.motivo == MOTIVO_SEM_SINK
    assert tocador.argvs == []


def test_sem_sink_atribuivel_recusa_de_saida_e_sem_tocar_em_nada() -> None:
    pactl = _PactlS25()
    tocador = _Tocador()
    resultado = _tocar_s25(sink="", runner=pactl, tocador=tocador)

    assert not resultado.tocou
    assert resultado.motivo == MOTIVO_SEM_SINK
    assert tocador.argvs == []
    assert pactl.chamadas == []


def test_argv_do_tocador_recusa_sink_vazio() -> None:
    assert argv_do_tocador("", "/tmp/s.oga", achar=_usr_bin) == []
    assert argv_do_tocador(SINK_CONTROLE, "", achar=_usr_bin) == []


@pytest.mark.parametrize(
    ("kwargs", "motivo_esperado", "porque"),
    [
        ({"sink": ""}, MOTIVO_SEM_SINK, "sem sink do controle não há onde tocar"),
        (
            {"saida_muda": True},
            MOTIVO_SAIDA_MUDA,
            "com a camada 1 muda o som não sairia e quem usa leria silêncio",
        ),
        ({"achar": lambda _n: None}, MOTIVO_SEM_TOCADOR, "sem paplay nem pw-play na máquina"),
        (
            {"tocador": _Tocador(codigo=1)},
            MOTIVO_FALHOU,
            "o tocador rodou e devolveu erro",
        ),
    ],
)
def test_quando_nao_da_para_tocar_a_interface_recebe_o_motivo(kwargs: dict[str, Any], motivo_esperado: str, porque: str) -> None:
    resultado = _tocar_s25(**kwargs)

    assert not resultado.tocou
    assert resultado.motivo == motivo_esperado
    assert resultado.recado


def test_sem_arquivo_de_som_recusa_com_recado() -> None:
    monkey_raizes = ("/lugar/que/nao/existe",)
    assert arquivo_de_confirmacao(raizes=monkey_raizes) == ""

    resultado = tocar_confirmacao(SINK_CONTROLE, ligado=True, runner=_PactlS25(),
        tocador=_Tocador(), achar=_usr_bin)
    assert RECADOS[MOTIVO_SEM_ARQUIVO]
    assert resultado.motivo in (MOTIVO_TOCOU, MOTIVO_SEM_ARQUIVO)


def test_os_dois_silencios_de_proposito_nao_viram_recado() -> None:
    assert RECADOS[MOTIVO_DESLIGADO] == ""
    assert RECADOS[MOTIVO_OCUPADO] == ""
    assert RECADOS[MOTIVO_TOCOU] == ""


def test_a_chave_de_desligar_existe_e_e_respeitada() -> None:
    assert som_ligado(carregar=dict) is True
    assert som_ligado(carregar=lambda: {audio_saida.CHAVE_PREF_SOM: False}) is False

    tocador = _Tocador()
    resultado = _tocar_s25(ligado=False, tocador=tocador)
    assert resultado.motivo == MOTIVO_DESLIGADO
    assert tocador.argvs == []


def test_um_som_por_vez_e_nao_um_por_pixel() -> None:
    chamadas: list[list[str]] = []

    def _tocador_reentrante(argv: list[str]) -> int:
        chamadas.append(list(argv))
        if len(chamadas) == 1:
            for _ in range(3):
                resultado = _tocar_s25(tocador=_tocador_reentrante)
                assert resultado.motivo == MOTIVO_OCUPADO
        return 0

    primeiro = _tocar_s25(tocador=_tocador_reentrante)

    assert primeiro.tocou
    assert len(chamadas) == 1


def test_a_trava_solta_depois_de_tocar() -> None:
    tocador = _Tocador()
    assert _tocar_s25(tocador=tocador).tocou
    assert _tocar_s25(tocador=tocador).tocou
    assert len(tocador.argvs) == 2


def test_o_som_escolhido_e_curto_e_tem_caminho_de_fallback() -> None:
    tamanhos = {"/app/share/sounds/freedesktop/stereo/audio-volume-change.oga": 5596,
        "/usr/share/sounds/freedesktop/stereo/bell.oga": 8495}
    escolhido = arquivo_de_confirmacao(tamanho=lambda c: tamanhos.get(c, 0))
    assert escolhido.endswith("audio-volume-change.oga")

    so_bell = {"/usr/share/sounds/freedesktop/stereo/bell.oga": 8495}
    assert arquivo_de_confirmacao(tamanho=lambda c: so_bell.get(c, 0)).endswith("bell.oga")
    so_alsa = {"/usr/share/sounds/alsa/Front_Center.wav": 100000}
    assert arquivo_de_confirmacao(tamanho=lambda c: so_alsa.get(c, 0)).endswith("Front_Center.wav")
    assert arquivo_de_confirmacao(tamanho=lambda _c: 0) == ""


def test_arquivo_existente_e_vazio_nao_conta_como_som() -> None:
    quebrado = {"/usr/share/sounds/freedesktop/stereo/audio-volume-change.oga": 18}
    assert arquivo_de_confirmacao(tamanho=lambda c: quebrado.get(c, 0)) == ""


def _rota_s25(pactl: _PactlS25) -> RotaDeSaida:
    return RotaDeSaida(runner=pactl, ler_memoria=str, gravar_memoria=lambda _v: None)


def test_a_troca_e_conferida_relendo_e_nao_acreditando_na_propria_escrita() -> None:
    class _PactlTeimoso(_PactlS25):
        def __call__(self, argv: list[str]) -> str:
            return "" if "set-default-sink" in argv else super().__call__(argv)

    pactl = _PactlTeimoso(padrao=SINK_HDMI)
    rota = _rota_s25(pactl)
    assert rota.mandar_para_o_controle(SINK_CONTROLE) is False


def test_estado_nao_escreve_nada() -> None:
    pactl = _PactlS25(padrao=SINK_HDMI)
    _rota_s25(pactl).estado(SINK_CONTROLE)
    assert pactl.escritas == []


def _calar_o_laco(sub: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sub, "_loop", lambda: None)


@pytest.fixture()
def ensaio(monkeypatch: pytest.MonkeyPatch) -> Pactl:
    pactl = Pactl(placas=(SINK_P1,))
    monkeypatch.setattr(af, "_rodar", pactl)
    monkeypatch.setattr(af.CaixaQueSeparaNoCabo, "subir", lambda _caixa: False)
    return pactl


@pytest.fixture()
def placa_do_p1(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fontes_de_captura, "escolher_sink", lambda sinks, uniq, conhecidos,
        usb: SINK_P1 if uniq == P1 else "")


@pytest.fixture()
def subsystem_de_pe(monkeypatch: pytest.MonkeyPatch) -> Any:
    sub = mod.AltoFalanteSubsystem(fonte_de_controles=lambda: [])
    _calar_o_laco(sub, monkeypatch)
    monkeypatch.setattr(mod, "ESPERA_DO_NUMERO_S", 0.0)

    def subir(perfil: str | None) -> Any:
        ctx = SimpleNamespace(controller=None, store=Store(perfil))
        asyncio.run(sub.start(ctx))
        return sub

    yield subir
    asyncio.run(sub.stop())


def test_o_start_fia_a_fonte_no_gerenciador_que_ele_constroi(ensaio: Pactl, subsystem_de_pe: Any) -> None:
    sub = subsystem_de_pe(escrever_perfil({P1: af.FONTE_MIX}))
    ger = sub._gerenciador

    assert ger is not None
    assert ger._fonte_por_controle is not None
    assert ger._fonte_por_controle(P1) == af.FONTE_MIX


def test_o_gerenciador_injetado_continua_vencendo(ensaio: Pactl, monkeypatch: pytest.MonkeyPatch) -> None:
    meu = mod.GerenciadorDeNosDeSom()
    sub = mod.AltoFalanteSubsystem(fonte_de_controles=lambda: [], gerenciador=meu)
    _calar_o_laco(sub, monkeypatch)
    try:
        asyncio.run(sub.start(SimpleNamespace(controller=None, store=Store(None))))
        assert sub._gerenciador is meu
    finally:
        asyncio.run(sub.stop())


def test_a_escolha_viva_chega_ao_no_sem_passar_pelo_perfil(ensaio: Pactl, placa_do_p1: None, subsystem_de_pe: Any) -> None:
    sub = subsystem_de_pe(None)
    ger = sub._gerenciador

    ger.reconciliar([cabo(P1)])
    no = ger.nos[P1]
    id_do_no = no.module_id
    assert (f"{HDMI}.monitor", no.nome) not in ensaio.loopbacks

    assert sub.escolher_a_fonte(P1, af.FONTE_MIX) is True
    ger.reconciliar([cabo(P1)])

    assert (f"{HDMI}.monitor", no.nome) in ensaio.loopbacks
    assert (f"{no.nome}.monitor", SINK_P1) in ensaio.loopbacks
    assert ger.nos[P1].module_id == id_do_no


def test_o_perfil_continua_mandando_em_quem_nao_clicou(ensaio: Pactl, placa_do_p1: None, subsystem_de_pe: Any) -> None:
    nome = escrever_perfil({P1: af.FONTE_SFX})
    sub = subsystem_de_pe(nome)
    ger = sub._gerenciador

    ger.reconciliar([cabo(P1)])
    no = ger.nos[P1]

    o_usuario_clica(P1, af.FONTE_MIX, nome)
    ger.reconciliar([cabo(P1)])

    assert (f"{HDMI}.monitor", no.nome) in ensaio.loopbacks


def test_um_nome_que_o_no_nao_sabe_tratar_nao_entra_no_fio(ensaio: Pactl, subsystem_de_pe: Any) -> None:
    sub = subsystem_de_pe(None)

    assert sub.escolher_a_fonte(P1, "hdmi") is False
    assert sub._gerenciador._fonte_por_controle(P1) == af.FONTE_PADRAO


_P1_S27 = "aabbcc000001"
_NO_DO_CONTROLE = "hefesto_mic_aabbcc"
_O_MONITOR_QUE_HERDA = "alsa_output.pci-0000_0c_00.4.iec958-stereo.monitor"
_UM_MICROFONE_DE_VERDADE = "alsa_input.pci-0000_0c_00.4.analog-stereo"


class _EleitorDeMentira:
    def __init__(self, *, ok: bool = True, alvo: str | None = None) -> None:
        self.chamadas: list[tuple[Any, ...]] = []
        self._ok = ok
        self._alvo = alvo

    def passar_o_padrao(self, *args: Any, **kwargs: Any) -> Any:
        self.chamadas.append((args, kwargs))

        class _R:
            ok = self._ok
            alvo = self._alvo
            ativo = self._alvo
            motivo = "" if self._ok else "não há microfone para onde voltar"

        return _R()


class _DaemonComEleitor:
    def __init__(self, eleitor: Any) -> None:
        self._eleitor_de_microfone = eleitor
        self.controller = _BackendVazio()

    async def _run_blocking(self, fn: Any, *args: Any) -> Any:
        return fn(*args)


class _BackendVazio:
    def describe_controllers(self) -> list[dict[str, Any]]:
        return []


def _supervisor_com(monkeypatch: pytest.MonkeyPatch, *, eleitor: Any, de_pe: list[str],
        bruto: list[str | None]) -> Any:
    sub = bt_mic.BtMicSubsystem(registro=bt_mic.RegistroDePedidosDeCanal())
    sub._gerenciador = _GerenciadorSemPonte()
    sub._backend = _BackendVazio()
    sub._daemon = _DaemonComEleitor(eleitor)
    monkeypatch.setattr(sub, "_nomes_de_pe", lambda: frozenset(de_pe))
    monkeypatch.setattr(bt_mic, "fonte_padrao_crua", lambda ler=None: bruto[0], raising=True)

    monkeypatch.setattr(bt, "nos_dualsense_bluetooth", lambda: [])
    return sub


async def _drenar_s27(sub: Any) -> None:
    for _ in range(50):
        await asyncio.sleep(0)
        em_voo = [t for t in sub._herancas_em_voo if not t.done()]
        if em_voo:
            await asyncio.gather(*em_voo)


async def _porta_do_no(sub: Any) -> Any:
    sub._laco = asyncio.get_running_loop()
    veredicto = await asyncio.to_thread(sub._devolver_a_fonte_padrao)
    await _drenar_s27(sub)
    return veredicto


async def _uma_volta_do_laco_s27(sub: Any, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    sub._laco = asyncio.get_running_loop()
    engolidas = await asyncio.to_thread(_uma_volta_do_laco, sub, monkeypatch, bt_mic)
    await _drenar_s27(sub)
    return engolidas


def _eleitor() -> _EleitorDeMentira:
    return _EleitorDeMentira(ok=True, alvo=_UM_MICROFONE_DE_VERDADE)


async def _morte(monkeypatch: pytest.MonkeyPatch, eleitor: Any, herdeiro: str | None) -> Any:
    de_pe, bruto = [_NO_DO_CONTROLE], [_NO_DO_CONTROLE]
    sub = _supervisor_com(monkeypatch, eleitor=eleitor, de_pe=de_pe, bruto=bruto)
    await _porta_do_no(sub)
    de_pe.clear()
    bruto[0] = herdeiro
    return await _porta_do_no(sub)


@pytest.mark.parametrize(
    ("bruto", "buraco", "eleito"),
    [
        (_O_MONITOR_QUE_HERDA, "monitor", _O_MONITOR_QUE_HERDA),
        ("alsa_output.usb-Sony…Speaker__sink.monitor", "monitor", None),
        ("auto_null.monitor", "vazio", "auto_null.monitor"),
        ("auto_null", "vazio", "auto_null"),
        ("@DEFAULT_SOURCE@", "vazio", "@DEFAULT_SOURCE@"),
        ("", "vazio", None),
        ("   ", "vazio", None),
        (None, "nao_sei", None),
        (_UM_MICROFONE_DE_VERDADE, "nenhum", _UM_MICROFONE_DE_VERDADE),
    ],
)
def test_a_classificacao_da_fonte_padrao(bruto: str | None, buraco: str, eleito: str | None) -> None:
    veredicto = bt_mic.a_heranca_do_no_morto(bruto, morreram=frozenset())
    assert veredicto.buraco == buraco
    if eleito is not None:
        assert veredicto.eleito == eleito


def test_o_no_morto_ainda_pedido_e_fantasma() -> None:
    veredicto = bt_mic.a_heranca_do_no_morto(_NO_DO_CONTROLE, morreram=frozenset({_NO_DO_CONTROLE}))
    assert veredicto.buraco == "fantasma"
    assert veredicto.eleito == _NO_DO_CONTROLE
    assert veredicto.aberto is True


def test_nao_sei_nunca_conta_como_buraco() -> None:
    assert bt_mic.a_heranca_do_no_morto(None, morreram=frozenset()).aberto is False


async def test_o_ciclo_nascer_e_morrer_devolve_a_fonte_padrao(monkeypatch: pytest.MonkeyPatch) -> None:
    eleitor = _eleitor()
    de_pe = [_NO_DO_CONTROLE]
    bruto: list[str | None] = [_NO_DO_CONTROLE]
    sub = _supervisor_com(monkeypatch, eleitor=eleitor, de_pe=de_pe, bruto=bruto)

    assert await _uma_volta_do_laco_s27(sub, monkeypatch) == []
    assert eleitor.chamadas == []

    de_pe.clear()
    bruto[0] = _O_MONITOR_QUE_HERDA

    assert await _uma_volta_do_laco_s27(sub, monkeypatch) == []
    assert len(eleitor.chamadas) == 1


async def test_a_devolucao_passa_pelo_eleitor_da_sessao(monkeypatch: pytest.MonkeyPatch) -> None:
    sentinela = _eleitor()
    await _morte(monkeypatch, sentinela, _O_MONITOR_QUE_HERDA)
    assert len(sentinela.chamadas) == 1
    assert sentinela.chamadas[0] == (([], []), {})


async def test_a_recusa_do_eleitor_nomeia_o_no_que_ficou(monkeypatch: pytest.MonkeyPatch) -> None:
    avisos: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(bt_mic.logger, "warning", lambda ev, **c: avisos.append((ev, c)))
    await _morte(monkeypatch, _EleitorDeMentira(ok=False), _O_MONITOR_QUE_HERDA)
    denuncias = [c for ev, c in avisos if ev == "bt_mic_heranca_do_no_morto"]
    assert len(denuncias) == 1
    assert denuncias[0]["eleito"] == _O_MONITOR_QUE_HERDA
    assert denuncias[0]["curado"] is False
    assert denuncias[0]["morreram"] == [_NO_DO_CONTROLE]


async def test_o_padrao_que_ja_e_microfone_de_verdade_nao_e_tocado(monkeypatch: pytest.MonkeyPatch) -> None:
    eleitor = _eleitor()
    await _morte(monkeypatch, eleitor, _UM_MICROFONE_DE_VERDADE)
    assert eleitor.chamadas == []


async def test_o_gatilho_e_a_morte_e_nunca_a_presenca(monkeypatch: pytest.MonkeyPatch) -> None:
    eleitor = _eleitor()
    sub = _supervisor_com(monkeypatch, eleitor=eleitor, de_pe=[_NO_DO_CONTROLE],
        bruto=[_O_MONITOR_QUE_HERDA])

    assert await _porta_do_no(sub) is None
    assert eleitor.chamadas == []


async def test_o_pactl_mudo_nao_dispara_devolucao(monkeypatch: pytest.MonkeyPatch) -> None:
    eleitor = _eleitor()
    veredicto = await _morte(monkeypatch, eleitor, None)
    assert veredicto is not None
    assert veredicto.buraco == "nao_sei"
    assert eleitor.chamadas == []


def test_o_leitor_da_fonte_padrao_nunca_levanta() -> None:
    def _explode() -> str:
        raise RuntimeError("o servidor de som não atendeu")

    assert bt_mic.fonte_padrao_crua(_explode) is None


def test_o_uniq_da_fixture_nao_vem_de_endereco_real() -> None:
    assert _P1_S27.startswith("aabbcc")


RAIZ_DOS_NOMES = Path(__file__).resolve().parents[2]
REGRAS = RAIZ_DOS_NOMES / "assets" / "wireplumber"
ROTEIRO = REGRAS / "hefesto-quem-ve-o-que.lua"
REGRA_55 = REGRAS / "55-hefesto-quem-ve-o-que.conf"
MESA_DOS_NOMES = ("aabbcc000001", "aabbcc000002", "aabbcc000003", "aabbcc000004")
SONY = " (DualSense Wireless Controller)"
VESTE = {"Alto-falante": "", "Microfone": "", "Motores": SONY}
PECAS = {
    "Alto-falante": af.descricao_do_alto_falante,
    "Microfone": bt.descricao_do_microfone,
    "Motores": eh.descricao_da_haptica,
}


@pytest.fixture
def dados(monkeypatch: pytest.MonkeyPatch) -> Any:
    nomes: dict[str, str] = {}
    monkeypatch.setattr(vestido_de_dualsense, "nome_guardado", lambda uniq: nomes.get(uniq, ""))
    assentos = {uniq: n for n, uniq in enumerate(MESA_DOS_NOMES, 1)}
    anterior = bt.registrar_numerador_de_assento(assentos.get)
    yield nomes
    bt.registrar_numerador_de_assento(anterior)


@pytest.mark.parametrize("peca", PECAS)
def test_o_nome_de_cada_peca_diz_o_jogador_e_passa_inteiro_pelo_json_do_pactl(
    peca: str, dados: dict[str, str]
) -> None:
    ditos = [PECAS[peca](uniq) for uniq in MESA_DOS_NOMES]
    assert ditos == [f"{peca} - Controle {n}{VESTE[peca]}" for n in (1, 2, 3, 4)]
    assert all(dito.isascii() for dito in ditos)
    assert PECAS[peca]("aabbcc000009") == f"{peca} - Controle{VESTE[peca]}"


@pytest.mark.parametrize("peca", PECAS)
@pytest.mark.parametrize(("dado", "no_som"), [
    ("Roxinho", "Roxinho"), ("João D'Ávila", "Joao D Avila"), ("a'b\"c=d\\e", "a b c d e"),
    ("Controle Da Sala De Estar", "Controle Da Sa"), ("紫", "Controle"),
])
def test_o_nome_dado_ao_controle_e_o_que_o_som_mostra(
    peca: str, dado: str, no_som: str, dados: dict[str, str]
) -> None:
    dados[MESA_DOS_NOMES[2]] = dado
    dito = PECAS[peca](MESA_DOS_NOMES[2])
    assert dito == f"{peca} - {no_som} 3{VESTE[peca]}"
    assert dito.isascii() and len(dito) <= vestido_de_dualsense.TETO_DO_NOME_NO_WINE
    assert bt.numero_do_rotulo(dito) == 3
    assert bt.rotulo_envelheceu(f"{peca} - Controle 3{VESTE[peca]}", dito) is (no_som != "Controle")
    assert vestido_de_dualsense.dono_do_rotulo(dito) == f"{no_som} 3"


@pytest.mark.parametrize(("peca", "dado", "voltas"), [
    ("Alto-falante", "", 0), ("Alto-falante", "Roxinho", 1), ("Motores", "", 0), ("Motores", "Roxinho", 1),
])
def test_o_nome_dado_com_o_som_parado_chega_a_peca_na_volta_seguinte(
    peca: str, dado: str, voltas: int, dados: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    uniq = MESA_DOS_NOMES[2]
    sub, ger = mod.AltoFalanteSubsystem(), GerenciadorDeNosDeSom()
    if peca == "Motores":
        motores = eh.EndpointDeHaptica(uniq=uniq, ancora=SimpleNamespace(syspath="x"))
        motores._module_id, motores.rotulo = "7", motores.rotulo_de_agora()
        sub._endpoints["m"] = motores
    else:
        ger._nos[uniq] = SimpleNamespace(descricao=PECAS[peca](uniq))
    dados[uniq] = dado
    feitas: list[Any] = []
    sub._gerenciador, sub._pela_rede, sub._assinatura = ger, True, ("parada",)
    monkeypatch.setattr(sub, "_assinatura_da_volta", lambda _g: ("parada",))
    monkeypatch.setattr(sub, "_reconciliar", feitas.append)
    monkeypatch.setattr(sub, "_esperar_a_mesa_do_som", lambda _g: True)
    sub._loop()
    assert len(feitas) == voltas


LETRAS_NO_MENU_DO_JOGO = 28


@pytest.mark.parametrize(("dado", "na_voz", "no_cru"), [
    ("", "Voz Limpa - Controle 1", "Sem filtro - Controle 1"),
    ("Roxinho", "Voz Limpa - Roxinho 1", "Sem filtro - Roxinho 1"),
    ("Controle Da Sala De Estar", "Voz Limpa - Controle Da Sa 1", "Sem filtro - Controle Da S 1"),
])
def test_o_microfone_filtrado_e_o_cru_seguem_o_padrao_da_peca_e_do_dono(
    dado: str, na_voz: str, no_cru: str, dados: dict[str, str]
) -> None:
    cru = f"hefesto_mic_{marca_do_aparelho(MESA_DOS_NOMES[0])}"
    dados[MESA_DOS_NOMES[0]] = dado
    dito = bt.descricao_do_microfone(MESA_DOS_NOMES[0])
    voz = microfone_filtrado.nome_da_voz(cru)
    assert voz.startswith("hefesto_mic_voz_")
    assert microfone_filtrado.nome_da_conversa(cru).startswith("hefesto_mic_conversa_")
    assert f'node.name = "{voz}" node.description = "{na_voz}"' in microfone_filtrado.conf_do_filtro(cru, dito)
    assert microfone_filtrado.descricao_do_canal(cru, dito) == no_cru
    assert max(len(na_voz), len(no_cru), len(dito)) <= LETRAS_NO_MENU_DO_JOGO
    assert bt.numero_do_rotulo(na_voz) == bt.numero_do_rotulo(no_cru) == 1
    assert microfone_filtrado.descricao_do_canal("hefesto_dualsense_bt_x", dito) == dito


def test_quem_roda_avulso_leva_a_marca_do_som(monkeypatch: pytest.MonkeyPatch) -> None:
    visto: list[Any] = []

    def _anota(argv: list[str], **kw: Any) -> Any:
        visto.append(kw["env"]["PULSE_PROP"])
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.delenv("PULSE_PROP", raising=False)
    monkeypatch.setattr(ks.subprocess, "run", _anota)
    monkeypatch.setattr(ks, "sys", types.SimpleNamespace(modules={}))
    assert ks._pactl(["pactl", "list", "sinks"]) == ""
    assert ["hefesto.interno=1" in dito.split() for dito in visto] == [True]


def test_a_marca_da_casa_entra_uma_vez_e_nao_chega_ao_jogo() -> None:
    for antes in ({}, {"PULSE_PROP": "media.role=game"}):
        env = dict(antes)
        ambiente_do_jogo.ver_todo_o_som(env)
        ambiente_do_jogo.ver_todo_o_som(env)
        assert env["PULSE_PROP"].split().count("hefesto.interno=1") == 1
        assert ambiente_do_jogo.ambiente_limpo(env) == antes


@pytest.mark.parametrize("entrada", [
    "src/hefesto_dualsense4unix/cli/app.py", "src/hefesto_dualsense4unix/interface/abrir.py",
])
def test_quem_e_da_casa_se_marca_antes_de_falar_com_o_som(entrada: str) -> None:
    assert "    ver_todo_o_som(os.environ)\n" in (RAIZ_DOS_NOMES / entrada).read_text(encoding="utf-8")


def test_o_basico_pergunta_ao_som_com_a_marca() -> None:
    basico = (RAIZ_DOS_NOMES / "scripts" / "o_basico.py").read_text(encoding="utf-8")
    assert basico.count('"LC_ALL": "C"') == basico.count('"PULSE_PROP": "hefesto.interno=1"') == 2


BANCADA_DO_LUA = r"""
local function objeto (id, props)
  return { ["bound-id"] = id, properties = props, ditos = {},
           update_permissions = function (self, p)
             for k, v in pairs (p) do self.ditos[k] = v end
           end }
end
local gerentes = {}
function Constraint (t) return t end
function Interest (t) return t end
function ObjectManager (t)
  local om = { tipo = t[1].type, objetos = {}, ouvintes = {} }
  function om:connect (sinal, f) self.ouvintes[sinal] = f end
  function om:activate () end
  function om:iterate ()
    local i = 0
    return function () i = i + 1; return self.objetos[i] end
  end
  function om:por (o)
    table.insert (self.objetos, o)
    if self.ouvintes["object-added"] then self.ouvintes["object-added"] (self, o) end
  end
  function om:tirar (id)
    for i, o in ipairs (self.objetos) do
      if o["bound-id"] == id then
        table.remove (self.objetos, i); self.ouvintes["object-removed"] (self, o); return
      end
    end
  end
  gerentes[om.tipo == "node" and t[1][1][3]:find ("^Stream") and "fluxo" or om.tipo] = om
  return om
end
local regra = {}
for chave, valor in (os.getenv ("REGRA") or ""):gmatch ("([^=;]+)=([^;]+)") do regra[chave] = valor end
Conf = { get_section_as_json = function (qual) return qual == "access.rules" and next (regra) and regra or nil end }
JsonUtils = { match_rules_update_properties = function (regras, props)
  local r = {}
  for k, v in pairs (props) do r[k] = v end
  for k, v in pairs (regras) do r[k] = v end
  return r, 1
end }
local ganchos = {}
function EventInterest (t) return t end
function SimpleEventHook (t) function t:register () ganchos[self.name] = self end; return t end
local function item (no)
  return no and { get_associated_proxy = function (_, qual) return qual == "node" and no or nil end }
end
local function achar (om, id)
  for _, o in ipairs (om.objetos) do if o["bound-id"] == id then return o end end
end
dofile (os.getenv ("ROTEIRO"))
local gancho = ganchos["hefesto/mostrar-o-no-que-o-fluxo-usa"]
local ditos_do_metadado = {}
gerentes.metadata:por ({
  set = function (_, id, chave, _, valor) ditos_do_metadado[id .. chave] = valor end,
  find = function (_, id, chave) return ditos_do_metadado[id .. chave] end,
})
local function ligavel (no)
  return no and { properties = no.properties }
end
local clientes = {}
local function com (props, campo)
  for chave, valor in (campo or ""):gmatch ("([^=;]+)=([^;]*)") do props[chave] = valor ~= "" and valor or nil end
  return props
end
for linha in io.lines () do
  local p = {}
  for campo in (linha .. "\t"):gmatch ("(.-)\t") do table.insert (p, campo) end
  if p[1] == "cliente" then
    local props = { ["application.name"] = p[3], ["pipewire.access"] = "unrestricted",
      ["client.api"] = p[4] ~= "" and p[4] or nil, ["hefesto.interno"] = p[5] ~= "" and p[5] or nil }
    clientes[p[2]] = objeto (tonumber (p[2]), com (props, p[6]))
    gerentes.client:por (clientes[p[2]])
  elseif p[1] == "no" then
    gerentes.node:por (objeto (tonumber (p[2]), com ({ ["node.name"] = p[3], ["media.class"] = p[4], ["object.serial"] = 1000 + p[2] }, p[5])))
  elseif p[1] == "fluxo" then
    gerentes.fluxo:por (objeto (tonumber (p[2]), com ({ ["client.id"] = p[3] }, p[4])))
  elseif p[1] == "regra" then
    for chave in pairs (regra) do regra[chave] = nil end
    com (regra, p[2])
  elseif p[1] == "marca" then
    ditos_do_metadado[p[2] .. "hefesto.conversa"] = p[3]
    ganchos["hefesto/a-conversa-marcada-muda-de-filtro"].execute ({ get_source = function ()
      return { call = function (_, ...) print ("refaz\t" .. table.concat ({ ... }, " ")) end } end })
  elseif p[1] == "regra-no-ar" then
    print ("regra\t" .. tostring (ditos_do_metadado["0hefesto.conversa"]))
  elseif p[1] == "desvia" then
    local alvo = ligavel (achar (gerentes.node, tonumber (p[3])))
    ganchos["hefesto/a-conversa-no-filtro-dela"].execute ({
      get_data = function () return alvo end,
      set_data = function (_, _, novo) alvo = novo end,
      get_subject = function () return { properties = { ["node.id"] = p[2] } } end,
      get_source = function () return { call = function ()
        return { lookup = function (_, quer)
          for _, o in ipairs (gerentes.node.objetos) do
            if o.properties[quer[1][1]] == quer[1][3] then return ligavel (o) end
          end
        end }
      end } end,
    })
    print ("alvo\t" .. tostring (alvo and alvo.properties["node.name"]))
  elseif p[1] == "elege" then
    ditos_do_metadado["0default.configured.audio.sink"] = p[3] ~= "" and '{"name":"' .. p[3] .. '"}' or nil
    local vistos, ficam = {}, nil
    for i = 4, #p do table.insert (vistos, { ["node.name"] = p[i] }) end
    Json = { Raw = function (s) return { parse = function () return { name = s:match ('"name":"([^"]*)"') } end } end,
             Object = function (o) return o end, Array = function (a) return a end }
    ganchos["hefesto/o-controle-so-e-padrao-por-escolha"].execute ({
      get_data = function () return { parse = function () return vistos end } end,
      get_properties = function () return { ["default-node.type"] = p[2] } end,
      set_data = function (_, _, novos) ficam = novos end,
    })
    local nomes = {}
    for _, o in ipairs (ficam or vistos) do table.insert (nomes, o["node.name"]) end
    print ("elegiveis\t" .. table.concat (nomes, ","))
  elseif p[1] == "escolhe" then
    local alvo = item (achar (gerentes.node, tonumber (p[3])))
    gancho.execute ({ get_data = function (_, qual) return qual == "target" and alvo or nil end,
      get_subject = function () return item (achar (gerentes.fluxo, tonumber (p[2]))) end })
  elseif p[1] == "acaba" then
    gerentes.fluxo:tirar (tonumber (p[2]))
  elseif p[1] == "sai" then
    gerentes.node:tirar (tonumber (p[2]))
    for _, c in pairs (clientes) do c.ditos[tonumber (p[2])] = nil end
  end
end
for id, c in pairs (clientes) do
  local todos = {}
  for no, dito in pairs (c.ditos) do table.insert (todos, no .. "=" .. dito) end
  print (id .. "\t" .. table.concat (todos, ","))
end
"""

RODA_O_LUA = """
import ctypes, sys
for nome in ("liblua5.4.so.0", "liblua.so.5.4", "liblua-5.4.so", "liblua5.4.so"):
    try:
        lua = ctypes.CDLL(nome)
        break
    except OSError:
        continue
else:
    raise SystemExit(3)
lua.luaL_newstate.restype = ctypes.c_void_p
lua.lua_tolstring.restype = ctypes.c_char_p
L = ctypes.c_void_p(lua.luaL_newstate())
lua.luaL_openlibs(L)
rc = lua.luaL_loadfilex(L, sys.argv[1].encode(), None) or lua.lua_pcallk(L, 0, 0, 0, ctypes.c_ssize_t(0), None)
if rc:
    raise SystemExit(lua.lua_tolstring(L, -1, None).decode())
lua.lua_close(L)
"""

PULSE = "pipewire-pulse"
MENU, JOGO_DOS_NOMES, CASA, NATIVO = 1, 2, 3, 4
CLIENTES = [("cliente", MENU, "pactl", PULSE, ""), ("cliente", JOGO_DOS_NOMES, "jogo.exe", PULSE, ""),
            ("cliente", CASA, "pactl", PULSE, "1"), ("cliente", NATIVO, "pipewire", "", "")]
PLACA_DOS_NOMES = "usb-Sony_Interactive_Entertainment_DualSense_Wireless_Controller-00"


CABO = 60


def _marca(lugar: int) -> str:
    return "APARELHO" + "ABCD"[lugar - 1] * 6


def _lacos(lugar: int, rota: str, porta: int = 0) -> list[tuple[Any, ...]]:
    b, dele = 100 * lugar, _marca(lugar)
    porta = porta or b
    entra, sai = "media.class=Stream/Input/Audio", "media.class=Stream/Output/Audio"
    placa = f"target.object={1000 + porta + 5}"
    return {
        "som": [("fluxo", b + 11, CABO, f"{entra};node.link-group=l{b};target.object=hefesto_som_{dele}"),
                ("fluxo", b + 12, CABO, f"{sai};node.link-group=l{b};{placa}")],
        "motores": [("fluxo", b + 13, CABO, f"{sai};node.name=output.hefesto-haptica-do-cabo-{dele.lower()};{placa}")],
        "caixa": [("fluxo", b + 14, CABO, f"{sai};node.name=hefesto-ponte-{dele}-caixa-saida;{placa}")],
        "canal": [("fluxo", b + 15, CABO, f"{entra};hefesto.controle={dele};target.object={1000 + porta + 6}")],
    }[rota]


def _placa(porta: int) -> dict[str, tuple[Any, ...]]:
    nome = f"{PLACA_DOS_NOMES}.{porta}.HiFi_"
    return {"placa": ("no", porta + 5, f"alsa_output.{nome}_Speaker__sink", "Audio/Sink", f"device.id={porta + 7}"),
            "entrada": ("no", porta + 6, f"alsa_input.{nome}_Mic__source", "Audio/Source", f"device.id={porta + 7}")}


def _nos(lugar: int, no_cabo: bool, rota: str = "som") -> dict[str, tuple[Any, ...]]:
    b, dele = 100 * lugar, _marca(lugar)
    pecas: dict[str, tuple[Any, ...]] = {
        "som": ("no", b + 1, f"hefesto_som_{dele}", "Audio/Sink"),
        "cru": ("no", b + 2, f"hefesto_mic_{dele}", "Audio/Source"),
        "voz": ("no", b + 3, f"hefesto_mic_voz_{dele}", "Audio/Source"),
        "motores": ("no", b + 4, f"hefesto_haptica_HEFESTO{dele}", "Audio/Sink"),
    }
    if no_cabo:
        pecas |= _placa(b) | {f"laco{n}": laco for n, laco in enumerate(_lacos(lugar, rota))}
    return pecas


def _o_que_some(tmp_path: Path, *linhas: tuple[Any, ...]) -> dict[int, set[int]]:
    return {c: {no for no, dito in ditos.items() if dito == "-"} for c, ditos in _permissoes(tmp_path, *linhas).items()}


def _rodar_o_roteiro(tmp_path: Path, *linhas: tuple[Any, ...], regra: str = "") -> list[list[str]]:
    bancada = tmp_path / "bancada.lua"
    bancada.write_text(BANCADA_DO_LUA, encoding="utf-8")
    feito = subprocess.run(
        [sys.executable, "-c", RODA_O_LUA, str(bancada)], text=True, capture_output=True, timeout=20, check=False,
        input="".join("\t".join(map(str, li)) + "\n" for li in linhas), env={**os.environ, "ROTEIRO": str(ROTEIRO), "REGRA": regra})
    if feito.returncode == 3:
        pytest.skip("não se aplica: este sistema não tem a liblua5.4, que vem com o WirePlumber")
    assert feito.returncode == 0, feito.stderr
    return [li.split("\t") for li in feito.stdout.splitlines()]


def _permissoes(tmp_path: Path, *linhas: tuple[Any, ...], regra: str = "") -> dict[int, dict[int, str]]:
    pares = _rodar_o_roteiro(tmp_path, *linhas, regra=regra)
    return {int(c): {int(n.split("=")[0]): n.split("=")[1] for n in nos.split(",") if n} for c, nos in pares}


def _filtro_da_conversa(lugar: int) -> tuple[Any, ...]:
    return ("no", 100 * lugar + 20, f"hefesto_mic_conversa_{_marca(lugar)}", "Audio/Source/Internal")


def test_o_fluxo_da_haptica_do_jogo_some_do_menu_e_fica_com_o_jogo(tmp_path: Path) -> None:
    nos, sai = _nos(1, False), "media.class=Stream/Output/Audio"
    some = _o_que_some(
        tmp_path, *CLIENTES, *PAINEIS, *nos.values(), ("fluxo", 801, JOGO_DOS_NOMES, sai),
        ("fluxo", 802, JOGO_DOS_NOMES, sai), ("escolhe", 801, nos["motores"][1]), ("escolhe", 802, nos["som"][1]))
    assert all(801 in some[menu] for menu in (MENU, PAINEL, PAINEL_PELO_BINARIO))
    assert all(801 not in some[c] for c in (JOGO_DOS_NOMES, CASA, NATIVO, PAINEL_DA_CASA))
    assert all(802 not in sumidos for sumidos in some.values())


@pytest.mark.parametrize("lugar", [1, 2, 3, 4])
def test_so_o_fluxo_marcado_vai_ao_filtro_da_conversa_do_mesmo_controle(lugar: int, tmp_path: Path) -> None:
    nos = [no for n in (1, 2, 3, 4) for no in _nos(n, n < 3).values()]
    voz, conversa = f"hefesto_mic_voz_{_marca(lugar)}", _filtro_da_conversa(lugar)
    vai = ("desvia", 801, 100 * lugar + 3)
    ditos = _rodar_o_roteiro(
        tmp_path, *nos, ("regra-no-ar",), vai, *(_filtro_da_conversa(n) for n in (4, 3, 2, 1)), vai,
        ("marca", 801, "1"), vai, ("desvia", 802, 100 * lugar + 3), ("desvia", 801, 100 * lugar + 2),
        ("sai", conversa[1]), vai)
    assert ditos == [
        ["regra", "1"], ["alvo", voz], ["alvo", voz], ["refaz", "schedule-rescan linking"],
        ["alvo", conversa[2]], ["alvo", voz], ["alvo", f"hefesto_mic_{_marca(lugar)}"], ["alvo", voz]]


def test_a_saida_do_controle_so_entra_na_eleicao_do_padrao_quando_e_a_escolhida(tmp_path: Path) -> None:
    assert SO_A_ESCOLHA_DE_AGORA
    tv, pc, cru = "alsa_output.pci-0000_09_00.1.hdmi-stereo", "alsa_output.pci-0000_0b_00.4.iec958-stereo", CONTROLE_CRU
    nos = [f"hefesto_som_{_marca(1)}", f"hefesto_haptica_HEFESTO{_marca(2)}"]
    ditos = _rodar_o_roteiro(
        tmp_path,
        ("elege", "audio.sink", tv, pc, cru, *nos),
        ("elege", "audio.sink", cru, pc, cru, *nos),
        ("elege", "audio.sink", nos[0], tv, cru, *nos),
        ("elege", "audio.sink", "", pc, cru, *nos),
        ("elege", "audio.sink", tv, cru, *nos),
        ("elege", "audio.source", tv, pc, cru, *nos))
    assert [d[1].split(",") for d in ditos if d[0] == "elegiveis"] == [
        [pc], [pc, cru], [tv, nos[0]], [pc], [cru, *nos], [pc, cru, *nos]]
    gancho = ROTEIRO.read_text(encoding="utf-8").split('"hefesto/o-controle-so-e-padrao-por-escolha"')[1]
    antes = set(re.findall(r'"(default-nodes/[^"]+)"', gancho.split("interests")[0]))
    assert antes == {"default-nodes/find-selected-default-node", "default-nodes/find-stored-default-node",
                     "default-nodes/find-best-default-node"}


def test_o_desvio_vem_depois_da_escolha_e_antes_da_ligacao() -> None:
    gancho = ROTEIRO.read_text(encoding="utf-8").split('"hefesto/a-conversa-no-filtro-dela"')[1].split("execute")[0]
    depois, antes = gancho.split("before")
    assert {"linking/find-default-target", "linking/find-best-target"} <= set(re.findall(r'"(linking/[^"]+)"', depois))
    assert '"linking/prepare-link"' in antes


@pytest.mark.parametrize("mesa", [(True,), (False,), (True, False), (True, True, False, False)])
@pytest.mark.parametrize("clientes_antes", [True, False])
def test_cada_um_ve_so_o_que_e_dele(mesa: tuple[bool, ...], clientes_antes: bool, tmp_path: Path) -> None:
    postos = [_nos(n, cabo) for n, cabo in enumerate(mesa, 1)]
    nos = [no for posto in postos for no in posto.values()]
    fora = _o_que_some(tmp_path, *(CLIENTES + nos if clientes_antes else nos + CLIENTES))
    dos = {peca: {p[peca][1] for p in postos if peca in p} for peca in ("cru", "motores", "placa", "entrada")}
    assert fora[JOGO_DOS_NOMES] == dos["cru"] | dos["entrada"]
    assert fora[MENU] == dos["cru"] | dos["entrada"] | dos["motores"] | dos["placa"]
    assert fora[CASA] == fora[NATIVO] == set()


PAINEL, PAINEL_PELO_BINARIO, PAINEL_DA_CASA = 5, 6, 7
PAINEIS = [("cliente", PAINEL, "cosmic-settings", "", ""),
           ("cliente", PAINEL_PELO_BINARIO, "Som", "", "", "application.process.binary=cosmic-settings"),
           ("cliente", PAINEL_DA_CASA, "cosmic-settings", "", "1")]


@pytest.mark.parametrize("mesa", [(True, False), (False, True, True, False)])
@pytest.mark.parametrize("clientes_antes", [True, False])
def test_o_painel_que_fala_direto_com_o_som_ve_o_mesmo_que_o_menu(
    mesa: tuple[bool, ...], clientes_antes: bool, tmp_path: Path
) -> None:
    nos = [no for n, cabo in enumerate(mesa, 1) for no in _nos(n, cabo).values()]
    todos = CLIENTES + PAINEIS
    fora = _o_que_some(tmp_path, *(todos + nos if clientes_antes else nos + todos))
    assert fora[MENU] and fora[PAINEL] == fora[PAINEL_PELO_BINARIO] == fora[MENU]
    assert fora[PAINEL_DA_CASA] == fora[NATIVO] == set()


@pytest.mark.parametrize(("sai", "volta"), [("voz", {"cru"}), ("cru", {"cru", "entrada"}), ("som", {"placa"})])
def test_sem_o_no_que_substitui_o_escondido_volta(sai: str, volta: set[str], tmp_path: Path) -> None:
    nos = _nos(1, True)
    fora = _o_que_some(tmp_path, *CLIENTES, *nos.values(), ("sai", nos[sai][1]))
    assert fora[MENU] == {nos[p][1] for p in {"cru", "entrada", "placa", "motores"} - volta}


@pytest.mark.parametrize("rota", ["som", "motores", "caixa", "canal"])
@pytest.mark.parametrize("cabo_primeiro", [True, False])
@pytest.mark.parametrize(("falta", "fica"), [("som", "placa"), ("cru", "entrada"), ("", "")])
def test_a_placa_so_some_pela_peca_do_controle_dela(
    falta: str, fica: str, cabo_primeiro: bool, rota: str, tmp_path: Path
) -> None:
    cabo, radio = _nos(1, True, rota), _nos(2, False)
    chegam = [*(no for peca, no in cabo.items() if peca != falta), *(_lacos(1, "canal") if falta == "som" else [])]
    mesa = [*chegam, *radio.values()] if cabo_primeiro else [*radio.values(), *chegam]
    fora = _o_que_some(tmp_path, *CLIENTES, *mesa)
    assert {cabo[p][1] for p in ("placa", "entrada")} - fora[MENU] == ({cabo[fica][1]} if fica else set())
    assert (cabo["entrada"][1] in fora[JOGO_DOS_NOMES]) is (fica != "entrada")


def test_o_controle_que_volta_noutra_porta_esconde_a_placa_nova(tmp_path: Path) -> None:
    nos = _nos(1, True)
    nova = _placa(700)
    volta = [*CLIENTES, *nos.values(), *(("sai", nos[p][1]) for p in ("placa", "entrada")),
             *(("acaba", nos[p][1]) for p in ("laco0", "laco1")), *nova.values()]
    dela = {no[1] for no in nova.values()}
    assert not dela & _o_que_some(tmp_path, *volta)[MENU]
    assert dela <= _o_que_some(tmp_path, *volta, *_lacos(1, "som", 700))[MENU]


def test_a_permissao_do_cliente_nunca_sobe_depois_que_ele_chega(tmp_path: Path) -> None:
    nos = _nos(1, True)
    for antes, teto in (("default_permissions=rx", {"rx"}), ("access=restricted", set())):
        vida = [*CLIENTES, ("regra", ""), *nos.values(), ("sai", nos["cru"][1])]
        assert set(_permissoes(tmp_path, *vida, regra=antes)[JOGO_DOS_NOMES].values()) == teto


@pytest.mark.parametrize(("dele", "regra"), [
    ("pipewire.access=flatpak", ""), ("pipewire.access=restricted", ""), ("pipewire.access=portal", ""),
    ("pipewire.access=", ""), ("pipewire.client.access=flatpak", ""), ("pipewire.access.effective=flatpak", ""),
    ("pipewire.sec.flatpak=true", ""), ("pipewire.snap.id=jogo", ""), ("pipewire.access.portal.app_id=org.jogo", ""),
    ("", "access=restricted"), ("", "permission_manager_name=da-casa"),
])
def test_o_cliente_restrito_fica_com_a_permissao_que_tinha(dele: str, regra: str, tmp_path: Path) -> None:
    nos = _nos(1, True)
    restrito = 6
    vida = [("cliente", restrito, "pactl", PULSE, "", dele), *nos.values(), ("fluxo", 801, restrito),
            ("escolhe", 801, nos["cru"][1]), ("acaba", 801), ("sai", nos["voz"][1]), ("sai", nos["som"][1])]
    assert _permissoes(tmp_path, *vida, regra=regra)[restrito] == {}


def test_o_no_que_volta_volta_com_a_base_do_cliente(tmp_path: Path) -> None:
    nos = _nos(1, True)
    vida = [*CLIENTES, *nos.values(), ("sai", nos["cru"][1])]
    for regra, base in (("", "all"), ("default_permissions=rx", "rx")):
        assert _permissoes(tmp_path, *vida, regra=regra)[JOGO_DOS_NOMES][nos["entrada"][1]] == base


def test_o_roteiro_que_volta_desfaz_o_que_o_morto_deixou_escondido(tmp_path: Path) -> None:
    nos = _nos(1, True)
    ditos = _permissoes(tmp_path, *CLIENTES, *nos.values())[JOGO_DOS_NOMES]
    assert ditos[nos["motores"][1]] == ditos[nos["placa"][1]] == "all"


@pytest.mark.parametrize("peca", ["cru", "entrada"])
def test_o_no_escondido_que_o_fluxo_do_jogo_usa_aparece_so_para_ele(peca: str, tmp_path: Path) -> None:
    nos = _nos(1, True)
    outro = 5
    antes = [*CLIENTES, ("cliente", outro, "outro.exe", PULSE, ""), *nos.values()]
    usa = [("fluxo", 801, JOGO_DOS_NOMES), ("escolhe", 801, nos[peca][1])]
    chega = list(_nos(2, False).values())
    todos = {nos["cru"][1], nos["entrada"][1]}
    fora = _o_que_some(tmp_path, *antes, *usa)
    assert fora[JOGO_DOS_NOMES] == todos - {nos[peca][1]} and fora[outro] == todos
    fora = _o_que_some(tmp_path, *antes, *usa, *chega)
    assert nos[peca][1] not in fora[JOGO_DOS_NOMES]
    fora = _o_que_some(tmp_path, *antes, *usa, ("acaba", 801))
    assert fora[JOGO_DOS_NOMES] == todos
    fora = _o_que_some(tmp_path, *antes, ("fluxo", 801, JOGO_DOS_NOMES), ("escolhe", 801, 999))
    assert fora[JOGO_DOS_NOMES] == todos


def test_o_no_aparece_antes_de_o_som_ligar_o_fluxo() -> None:
    roteiro = ROTEIRO.read_text(encoding="utf-8")
    assert '  after = "linking/prepare-link",\n  before = "linking/link-target",\n' in roteiro
    assert '"event.type", "=", "select-target"' in roteiro


def test_a_saida_do_computador_e_outro_controle_ninguem_esconde(tmp_path: Path) -> None:
    de_fora = [("no", 901, "alsa_output.pci-0000_01_00.1.hdmi-stereo", "Audio/Sink"),
               ("no", 902, "alsa_input.usb-Fone_Qualquer-00.mono", "Audio/Source")]
    fora = _o_que_some(tmp_path, *CLIENTES, *_nos(1, True).values(), *de_fora)
    assert not any({901, 902} & nos for nos in fora.values())


def test_a_regra_nunca_derruba_o_som() -> None:
    conf = REGRA_55.read_text(encoding="utf-8")
    assert ROTEIRO.name in conf and "requires" not in conf
    assert "type = virtual, provides = hefesto.som\n    wants = [ hefesto.quem-ve-o-que ]" in conf
    assert re.findall(r"^    (\S+) = (\S+)$", conf, re.MULTILINE)[-1] == ("hefesto.som", "required")


def test_a_regra_de_quem_ve_o_que_entra_no_install_e_sai_no_uninstall() -> None:
    poe = (RAIZ_DOS_NOMES / "scripts" / "fix_wireplumber_default_source.sh").read_text(encoding="utf-8")
    assert "    install_quem_ve_o_que || rc_quem_ve=$?\n" in poe
    tira = (RAIZ_DOS_NOMES / "uninstall.sh").read_text(encoding="utf-8")
    for posto in (f"/wireplumber.conf.d/{REGRA_55.name}", f"/wireplumber/scripts/{ROTEIRO.name}"):
        assert posto in tira


@pytest.mark.parametrize("roteiro", ["doctor.sh", "fix_wireplumber_default_source.sh"])
def test_o_roteiro_que_pergunta_ao_som_se_marca(roteiro: str) -> None:
    texto = (RAIZ_DOS_NOMES / "scripts" / roteiro).read_text(encoding="utf-8")
    assert re.search(r"^export PULSE_PROP=.*hefesto\.interno=1", texto, re.MULTILINE)


def test_o_install_enxerga_a_placa_que_o_menu_nao_mostra() -> None:
    texto = (RAIZ_DOS_NOMES / "install.sh").read_text(encoding="utf-8")
    chamadas = re.findall(r"\$\((.*?)pactl (?:list|get)", texto)
    assert len(chamadas) == 2
    assert all(antes.endswith('PULSE_PROP="hefesto.interno=1" ') for antes in chamadas)


def test_o_instalador_poe_a_regra_inteira(tmp_path: Path) -> None:
    for forma, postos in (("conf", {ROTEIRO.name, REGRA_55.name}), ("lua", set())):
        sistema, lar = tmp_path / forma / "sistema", tmp_path / forma / "lar"
        (sistema / ("wireplumber.conf.d" if forma == "conf" else "main.lua.d")).mkdir(parents=True)
        lar.mkdir()
        roteiro = RAIZ_DOS_NOMES / "scripts" / "fix_wireplumber_default_source.sh"
        feito = subprocess.run(
            ["bash", "-c", f'source "{roteiro}"; for v in 1 2; do rc=0; install_quem_ve_o_que || rc=$?; echo "$rc"; done'],
            capture_output=True, text=True, timeout=30, check=False,
            env={"HOME": str(lar), "PATH": os.environ["PATH"], "HEFESTO_WIREPLUMBER_SISTEMA": str(sistema)})
        achados = {p.name for p in lar.rglob("*quem-ve-o-que*")}
        assert achados == postos, json.dumps([forma, feito.stdout, feito.stderr])
        assert feito.stdout.split()[-1] == "3"


def test_o_uninstall_tira_as_pecas_do_som_que_o_servico_deixou(tmp_path: Path) -> None:
    texto = (RAIZ_DOS_NOMES / "uninstall.sh").read_text(encoding="utf-8")
    funcao = re.search(r"^tirar_as_pecas_do_som\(\) \{\n.*?^\}\n(?=tirar_as_pecas_do_som$)", texto, re.MULTILINE | re.DOTALL)
    assert funcao
    motores = eh.MOLDE_DO_NOME.format(marca="aabbcc000001")
    modulos = tmp_path / "modulos"
    modulos.write_text(
        f"7\tmodule-null-sink\tsink_name={motores} channels=4\t\n"
        "8\tmodule-loopback\tsource=hefesto_som_aabbcc000001.monitor sink=alsa_output.pci\t\n"
        "9\tmodule-null-sink\tsink_name=meu_som sink_properties=device.description=hefesto_\t\n"
        "10\tmodule-loopback\tsource=microfone sink=alsa_output.usb-Sony_DualSense-00\t\n", encoding="utf-8")
    for ensaio, dito in (("0", "tirou 7\ntirou 8\n"), ("1", "faria 7\nfaria 8\n")):
        feito = subprocess.run(
            ["bash", "-c", 'log() { :; }; _faria() { echo "faria ${1##* }"; }; timeout() { shift; "$@"; }\n'
             'pactl() { if [[ "$1" == list ]]; then cat "$MODULOS"; else echo "tirou $2" >&3; fi; }\n'
             + funcao[0] + "tirar_as_pecas_do_som 3>&1"], capture_output=True, text=True, timeout=20, check=False,
            env={"PATH": os.environ["PATH"], "MODULOS": str(modulos), "DRY_RUN": ensaio})
        assert feito.stdout == dito, feito.stderr


def _cena_do_separador() -> bytes:
    np = pytest.importorskip("numpy")
    t = np.arange(480 * 600) / 45_000
    som = 0.2 * np.sin(2 * np.pi * 440 * t) + 0.1 * np.sin(2 * np.pi * 1320 * t)
    golpe = np.random.default_rng(7).standard_normal(4_500) * np.exp(-np.arange(4_500) / 900)
    for inicio in range(90_000, len(t) - 4_500, 60_000):
        som[inicio : inicio + 4_500] += 0.2 * golpe
    return bytes(np.repeat(np.rint(som * 32767).clip(-32768, 32767).astype("<i2"), 2).tobytes())


@pytest.mark.parametrize(("grave", "chave", "som", "voltas"), [
    (False, lambda n: True, "0bd8ba7572d66263288347cdacf8ea33", 480),
    (False, lambda n: False, "f20bb221a4f6ace72414c3048f1cd705", 0),
    (False, lambda n: n % 200 < 120, "1fbd76df5874937c4cda9a599a068cc8", 291),
    (True, lambda n: True, "109307db51f74e14e8779ae601db2bd3", 600),
], ids=["só os efeitos", "tudo", "a chave troca", "a vibração"])
def test_o_separador_faz_uma_conta_por_relatorio_e_o_som_e_o_de_antes(
    monkeypatch: pytest.MonkeyPatch, grave: bool, chave: Any, som: str, voltas: int,
) -> None:
    np = pytest.importorskip("numpy")
    feitas = {"rfft": 0, "irfft": 0}
    contas = {nome: getattr(np.fft, nome) for nome in feitas}
    for nome, conta in contas.items():
        def contar(*a: Any, _nome: str = nome, _conta: Any = conta, **k: Any) -> Any:
            feitas[_nome] += 1
            return _conta(*a, **k)
        monkeypatch.setattr(np.fft, nome, contar)
    cena, agora = _cena_do_separador(), [0]
    separador = SeparadorDoSom(45_000, so_efeitos=lambda: chave(agora[0]), grave_do_golpe=grave)
    saida = b""
    for agora[0] in range(600):
        saida += separador.processar(cena[agora[0] * 1920 : (agora[0] + 1) * 1920])
    assert hashlib.md5(saida).hexdigest() == som
    assert feitas == {"rfft": 600, "irfft": voltas}


@pytest.mark.parametrize(("canais", "som"), [
    (2, "e3ef414c7c856bf1c5e7ecd71e7fbf4f"), (1, "394c3fe7afe9d25bcc7f3e3fcfaaa003"),
], ids=["dois canais", "um canal"])
def test_o_separador_atravessa_o_silencio_em_pedaco_torto_com_o_som_de_antes(canais: int, som: str) -> None:
    cena = _cena_do_separador()
    tudo = cena + bytes(48_000 * 4 * 6) + cena
    separador = SeparadorDoSom(48_000, canais=canais)
    saida = b"".join(separador.processar(tudo[i : i + 4_100]) for i in range(0, len(tudo), 4_100))
    assert hashlib.md5(saida).hexdigest() == som
