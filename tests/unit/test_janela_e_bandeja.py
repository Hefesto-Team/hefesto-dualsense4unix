from __future__ import annotations

import asyncio
import gzip
import hashlib
import io
import itertools
import os
import pwd
import re
import socket
import sys
import tarfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tests.conftest import exigir_gi_real

exigir_gi_real("importa o `interface.hefesto_vivo` e a bandeja, que carregam o GTK")

from hefesto_dualsense4unix.app import ipc_bridge, tray
from hefesto_dualsense4unix.app.actions import (
    atualizador as at, home_actions as ha, pecas_do_atualizador as pa,
    recarga_do_install as recarga, versao_ao_abrir as va,
)
from hefesto_dualsense4unix.app.arranque import de_outro_confinamento
from hefesto_dualsense4unix.core import ativacao_de_botao as ab, escritor_cru as ec
from hefesto_dualsense4unix.integrations import (
    cor_do_plastico as cp, desktop_notifications as dn, mapa_das_portas, ondas_de_som,
    proton_pin as pp, registro_da_instalacao as rdi, tela_do_jogo,
)
from hefesto_dualsense4unix.integrations.censo_do_barramento import Aparelho, Barramento, Censo
from hefesto_dualsense4unix.interface import (
    abrir, controle_vivo as cv, desenho_da_experimental as exp, frases_banidas, gerar,
    hefesto_vivo as hv, janela as jn, mesa_viva, regua_do_mockup as regua,
)
from gi.repository import Gtk  # isort: skip
from hefesto_dualsense4unix.interface.pacotes import (
    GESTOS_QUE_MEXEM, a05_vibracao as a05, a07_lancadores as a07, a08_conexoes as a08,
    a09_sistema as a09, em_fundo, nome_do_jogador as nj, primeiros_passos as passos,
)
from hefesto_dualsense4unix.mods import porta as modulo_da_porta
from hefesto_dualsense4unix.utils import maquina
from hefesto_dualsense4unix.utils.maquina import FaceDeclarada, MapaDaMesa, PortaDeclarada
from tests.unit.apoio_a_coluna_agora_e_o_parar_tudo_vem_do_servico import (  # noqa: F401
    P1, P2, _Extensao, _porta_do_ao_vivo, _Relogio, curto,
)
from tests.unit.test_aba07_lancadores import ctx, lar  # noqa: F401
from tests.unit.test_extensoes import _PonteE4 as _Ponte, janela  # noqa: F401
from gi.repository import Gdk, GdkPixbuf, WebKit2
from hefesto_dualsense4unix.app.actions.config import secao_mesa, secao_orcamento
from hefesto_dualsense4unix.profiles import sanidade
from hefesto_dualsense4unix.profiles.schema import ProfileAtivacaoConfig
from hefesto_dualsense4unix.utils.xdg_paths import config_dir, state_dir
import hefesto_dualsense4unix
import json
import subprocess

JOGADORES = (1, 2, 3, 4)
HOSTIL = 'x"><img src=x onerror=alert(1)>'
AZUL, ROXO, VERMELHO, BRANCO = (f"aa:bb:cc:00:00:0{n}" for n in (1, 2, 3, 4))


class _PonteQueAnota:
    def __init__(self):
        self.chamadas: list[tuple[str, tuple[Any, ...]]] = []

    def __getattr__(self, nome):
        return lambda *a: self.chamadas.append((nome, a)) or (True, {"status": "ok"})


class _DaemonQueCai:
    def __init__(self, pasta):
        self.caminho, self.aceitas = str(pasta / "s"), 0
        self._srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._srv.bind(self.caminho)
        self._srv.listen(4)
        threading.Thread(target=self._aceitar, daemon=True).start()

    def _aceitar(self):
        while True:
            try:
                conn, _ = self._srv.accept()
            except OSError:
                return
            self.aceitas += 1
            with conn, conn.makefile("rb") as arq:
                if linha := arq.readline():
                    pedido = {"jsonrpc": "2.0", "id": json.loads(linha)["id"], "result": {"ok": 1}}
                    conn.sendall(json.dumps(pedido).encode() + b"\n")

    def desligar(self):
        self._srv.close()


def _no_sysfs(pasta, **arquivos):
    pasta.mkdir(parents=True)
    for nome, valor in arquivos.items():
        (pasta / nome).write_text(valor)


def test_o_leitor_da_tela_fecha_a_tag_no_sinal_certo():
    clique = '<a href="#" onclick="if (history.length > 1) {history.back()}">Cancelar</a>'
    assert frases_banidas.texto_visivel(clique).split() == ["Cancelar"]
    assert frases_banidas.texto_visivel("<a data-x='a > b' href=\"#\">Guardar</a>").split() == [
        "Guardar"]


def test_o_jogo_dispensado_cala_o_aviso_do_wrapper(monkeypatch):
    sem_wrapper = {"gamepad_emulation": {"wrapper_used": False},
                   "window_detect_current_class": "steam_app_9921738"}
    monkeypatch.setattr(ha, "o_usuario_ja_respondeu_sobre", lambda _a: False)
    assert ha.aviso_do_wrapper(sem_wrapper) == ha.WRAPPER_MISSING_TEXT
    monkeypatch.setattr(ha, "o_usuario_ja_respondeu_sobre", lambda _a: True)
    assert ha.aviso_do_wrapper(sem_wrapper) is None


@pytest.mark.parametrize("flavor", ["xbox", "dualsense"])
def test_o_aparelho_uhid_e_um_dualsense_vivo_em_todo_modo(flavor):
    estado = {"gamepad_emulation": {"enabled": True, "flavor": flavor, "backend": "uhid"}}
    assert ha.mascara_viva(estado) == "dualsense"
    assert ha.mascara_do_aparelho(estado) == "dualsense"


def test_o_selo_do_pintor_casa_com_o_proprio_elemento():
    cravados = regua._campos_cravados(
        '<div data-controle="p1">'
        '<b data-campo="degrau" data-hef-alvo="classe" data-hef-quando="a">A</b>'
        '<b data-campo="degrau" data-hef-alvo="classe" data-hef-quando="b">B</b>'
        '</div><span data-campo="solto">x</span>')
    vivos = [("degrau", "p1", "classe", "", True), ("degrau", "p1", "classe", "", False),
             ("solto", "", "texto", "x", False)]
    assert regua._selos_alinhados(cravados, vivos) == [True, False, False]
    assert regua._selos_alinhados(cravados, [vivos[1], vivos[0], vivos[2]]) == [
        False, True, False]


def test_a_regua_le_o_vazio_como_travessao_e_o_atributo_vazio_como_vazio():
    assert regua._como_a_tela_escreveria("") == regua.TRAVESSAO
    assert regua._como_a_tela_escreveria(None) == regua.TRAVESSAO
    campo = regua._Campo(chave="desenho", dono="p1", alvo="atributo", valor="")
    assert regua._declarado_neste_elemento(campo, regua.TRAVESSAO) == ""


def test_a_montagem_da_aba_que_ficou_para_tras_nao_avisa():
    avisou, soltar = threading.Event(), threading.Event()
    montagem = em_fundo.Montagem(avisar=avisou.set)
    montagem.pedir("09-sistema.html", lambda: soltar.wait(5) and {"valor": 1})
    montagem.pedir("10-perfis.html", lambda: None)
    soltar.set()
    assert not avisou.wait(0.3)


def test_so_as_tres_copias_mais_novas_da_configuracao_ficam():
    config_dir().mkdir(parents=True, exist_ok=True)
    (config_dir() / "gui_preferences.json").write_text("{}")
    feitas = [va.guardar_a_configuracao(f"{n:040x}") for n in range(5)]
    pasta = state_dir() / va.PASTA_DAS_COPIAS
    ficaram = sorted(p.name for p in pasta.iterdir())
    assert va.COPIAS_GUARDADAS == 3 and ficaram == sorted(f.name for f in feitas)[-3:]
    assert (pasta / ficaram[-1] / "gui_preferences.json").read_text() == "{}"


def test_cada_marco_da_abertura_se_anota_uma_vez():
    piloto = SimpleNamespace(_abertura={})
    hv._marcar_a_abertura(piloto, "estado")
    primeiro = piloto._abertura["estado"]
    hv._marcar_a_abertura(piloto, "estado")
    hv._marcar_a_abertura(piloto, "")
    assert piloto._abertura == {"estado": primeiro}
    hv._marcar_a_abertura(SimpleNamespace(), "estado")


def test_o_servico_mudo_diz_que_demorou_e_o_parado_diz_desligado():
    ipc_bridge._O_DESFECHO_DO_FIO.estado = ipc_bridge.MUDO
    erro = ipc_bridge.erro_sem_resposta()
    assert isinstance(erro, ipc_bridge.ServicoDemorouError)
    assert str(erro) == ipc_bridge.FRASE_DO_SERVICO_QUE_DEMOROU
    outro = []
    fio = threading.Thread(target=lambda: outro.append(ipc_bridge.desfecho_da_ultima_chamada()))
    fio.start()
    fio.join()
    assert outro == [ipc_bridge.ATENDEU]
    ipc_bridge._O_DESFECHO_DO_FIO.estado = ipc_bridge.PARADO
    assert str(ipc_bridge.erro_sem_resposta()) == ipc_bridge.FRASE_DO_SERVICO_PARADO
    ipc_bridge._O_DESFECHO_DO_FIO.estado = ipc_bridge.ATENDEU


def test_as_paginas_se_geram_quando_faltam_ou_quando_a_fonte_mudou(tmp_path, monkeypatch):
    feitas = []
    monkeypatch.setattr(gerar, "gerar", feitas.append)
    for nome in gerar.PAGINAS.values():
        (tmp_path / nome).write_text("x")
    assert gerar.garantir(tmp_path, em_dia=True) is False
    os.utime(tmp_path / gerar.BASE, (1, 1))
    assert gerar.garantir(tmp_path) is False
    assert gerar.garantir(tmp_path, em_dia=True) is True
    assert feitas == [tmp_path]


def _lancador(pasta, texto, monkeypatch):
    lancador = pasta / recarga.bandeja.LANCADOR_DO_PAINEL
    lancador.write_text(texto)
    lancador.chmod(0o755)
    monkeypatch.setenv("PATH", str(pasta))


def test_a_janela_da_troca_nasce_na_tela_e_na_aba_pedida(tmp_path, monkeypatch):
    _lancador(tmp_path, "#!/bin/sh\n", monkeypatch)
    abertas = []
    assert recarga.abrir_a_janela({"WAYLAND_DISPLAY": "w"}, "04-iluminacao.html",
                                  abrir=lambda argv, env, **_k: abertas.append((argv, env))
                                  ) == "janela: fechada e reaberta"
    (argv, env), = abertas
    assert argv[1:] == ["--abre", "04-iluminacao.html"]
    assert env["HEFESTO_NA_TELA"] == "1" and env["WAYLAND_DISPLAY"] == "w"


def test_o_lancador_que_nao_executa_nao_se_confunde_com_o_ausente(tmp_path, monkeypatch):
    bandeja = recarga.bandeja
    _lancador(tmp_path, "HEFESTO_NA_TELA=1 true\n", monkeypatch)

    def recusa(*_a, **_k):
        raise OSError(8, "Exec format error")

    assert recarga.abrir_a_janela({}, "", abrir=recusa) == (
        "janela: fechada, e o lançador não abriu (Exec format error)")
    monkeypatch.setenv("PATH", str(tmp_path / "vazio"))
    monkeypatch.setenv("HOME", str(tmp_path / "lar"))
    assert "não achei o lançador" in recarga.abrir_a_janela({}, "", abrir=recusa)
    ditos = []
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setattr(bandeja.console, "print", lambda texto, *_a, **_k: ditos.append(texto))
    bandeja.abrir_o_painel()
    assert ditos and "não abriu" in ditos[0]


def test_o_install_sem_janela_aberta_diz_e_nao_abre_nenhuma(monkeypatch):
    monkeypatch.setattr(recarga, "janelas_abertas", lambda: [])
    monkeypatch.setattr(recarga.bandeja, "bandejas_da_sessao", lambda: [])
    abertas = []
    frases = recarga.recarregar(abrir=lambda _t, a: abertas.append(a) or "",
                                subir_a_bandeja=lambda: False)
    assert frases == ["janela: nenhuma aberta", "ícone na bandeja: desligado pela escolha"]
    assert abertas == []


@pytest.mark.parametrize(("frase", "palavra"), [
    ("O texto ficaria ilegível: «--fg» sobre «--app-bg» dá 1,2.", "Ilegível"),
    ("O arquivo não foi gravado: Permissão negada.", "Não gravou"),
    ("O arquivo não foi apagado: Permissão negada.", "Não apagou"),
    ("O tema não troca cor nenhuma.", "Não ligou"),
])
def test_a_palavra_curta_da_recusa_diz_o_que_nao_aconteceu(frase, palavra):
    assert exp.recusa_curta(frase) == palavra
    assert f">{palavra}</span>" in exp.nota_curta(frase)


def test_os_descartados_chegam_com_o_rotulo_da_secao(monkeypatch):
    monkeypatch.setattr(ipc_bridge, "_safe_call", lambda *a, **k: (
        True, {"ok": True, "descartados": ["mesa", "orcamento"]}))
    assert ipc_bridge.machine_declare_detalhado({"mesa": {"linha_de_visada": "livre"}}) == (
        True, None, (secao_mesa.TITULO, secao_orcamento.TITULO))


@pytest.mark.parametrize("jogador", JOGADORES)
def test_o_nome_livre_se_escreve_como_texto_na_conexoes(jogador):
    c = {"nome": HOSTIL, "via": "USB", "jogador": jogador, "uniq": f"aa:bb:cc:00:00:0{jogador}"}
    for saida in (a08.rotulo_curto_do_controle(c), a08.rotulo_do_controle(c)):
        assert "<img" not in saida


def test_a_extensao_que_o_servico_roda_e_do_produto(monkeypatch):
    ambientes = {7: b"PATH=/usr/bin\0HEFESTO_MOD_ID=toque\0", 8: b"PATH=/usr/bin\0"}
    monkeypatch.setattr(ec, "_ler_do_proc", lambda pid, _nome: ambientes[pid])
    assert ec._e_extensao(7) is True and ec._e_extensao(8) is False


def test_fechar_a_janela_por_erro_devolve_o_controle_em_teste(monkeypatch):
    a05.parar_o_teste()
    ponte = _PonteQueAnota()
    monkeypatch.setattr(hv, "ponte", ponte)
    a05._EM_TESTE.add(AZUL)
    try:
        with pytest.raises(RuntimeError), hv._o_processo_da_janela():
            raise RuntimeError("a janela caiu")
    finally:
        a05.parar_o_teste()
    assert ("rumble_passthrough", (True, AZUL)) in ponte.chamadas


def test_o_canal_do_estado_reconecta_uma_vez_quando_o_daemon_reinicia(monkeypatch):
    pasta = Path(__import__("tempfile").mkdtemp(prefix="fio", dir="/tmp"))
    daemon = _DaemonQueCai(pasta)
    monkeypatch.setattr(mesa_viva, "socket_do_daemon", lambda: daemon.caminho)
    canal = mesa_viva.CanalDoEstado(timeout=1.0)
    try:
        assert canal.pedir("daemon.state_full") == {"ok": 1}
        assert canal.pedir("daemon.state_full") == {"ok": 1}
        assert daemon.aceitas == 2
    finally:
        canal.fechar()
        daemon.desligar()
        __import__("shutil").rmtree(pasta, ignore_errors=True)


def test_as_edicoes_do_ghost_e_do_astro_bot_se_reconhecem():
    for gravado in ("Ghost of Yōtei Limited Edition", "ghost of yotei limited edition"):
        achada = cp.cor_do_nome(gravado)
        assert achada is not None and achada.codigo == "Z7"
    cor = cp.cor_do_codigo("ZC")
    assert cor is not None and cor.nome == "Astro Bot Joyful Limited Edition"


def test_a_janela_so_avisa_quando_a_parada_muda():
    avisos = []
    vista = hv.AVistaDaJanela(mudou=lambda: avisos.append(vista.parada))
    vista.focou(True)
    vista.focou(True)
    vista.pagina(False)
    vista.pagina(True)
    vista.focou(False)
    assert avisos == [False, True]


def _mesa(*controles):
    return {"controllers": [{"uniq": u, "connected": True, "player_slot": n, "transport": v}
                            for u, n, v in controles]}


def test_sem_foco_a_mesa_que_muda_chega_a_gestao_com_o_numero_do_servico(monkeypatch):
    monkeypatch.setattr(hv, "SEGUNDOS_DA_MESA_SEM_FOCO", 0.02)
    sem_o_roxo = _mesa((AZUL, 1, "usb"), (VERMELHO, 2, "usb"), (BRANCO, 3, "bt"))
    de_volta = _mesa((VERMELHO, 3, "usb"), (AZUL, 1, "usb"), (ROXO, 2, "bt"), (BRANCO, 4, "bt"))
    agora, leituras, avisos = [sem_o_roxo], [0], []
    leitor = _leitor_parado(agora, leituras, avisar=lambda: avisos.append(1))
    try:
        antes = leituras[0]
        _esperar(lambda: leituras[0] >= antes + 2)
        parado, antes = leitor.ultimo()[2], leituras[0]
        _esperar(lambda: leituras[0] >= antes + 4)
        assert leitor.ultimo()[2] == parado
        agora[0] = de_volta
        _esperar(lambda: leitor.ultimo()[2] != parado)
        st = leitor.ultimo()[0]
    finally:
        leitor.parar(esperar_s=1.0)
    mesa = mesa_viva.mesa_do_estado(st, {})
    assert {m["uniq"]: (m["pref"], m["jogador"]) for m in mesa} == {
        AZUL: ("p1", 1), ROXO: ("p2", 2), VERMELHO: ("p3", 3), BRANCO: ("p4", 4)}
    assert avisos


def _esperar(condicao):
    fim = time.monotonic() + 3.0
    while not condicao():
        assert time.monotonic() < fim
        time.sleep(0.005)


def _leitor_parado(agora, leituras, **k):
    def ler():
        leituras[0] += 1
        return {**agora[0], "inputs": leituras[0]}

    leitor = hv.LeitorDoEstado(ler, intervalo=0.01, declarar_foco=lambda _a: {}, **k)
    leitor.comecar()
    try:
        _esperar(lambda: leitor.ultimo()[0] is not None)
    except AssertionError:
        leitor.parar(esperar_s=1.0)
        raise
    leitor.pausar()
    return leitor


def _na_mao(n, giro=0.0, **mais):
    return {"uniq": f"aa:bb:cc:00:00:0{n}", "connected": True, "transport": ("usb", "bt")[n % 2],
            "hz_movimento": 628.0, "hz_voz": None,
            "inputs": {"lx": 128, "buttons": [], "gyro": {"x": giro, "y": 0.0, "z": 0.0},
                       "accel": {"x": 0.0, "y": 0.99, "z": 0.1}}, **mais}


def _leitor_no_relogio():
    mesa = [{"controllers": [_na_mao(n) for n in JOGADORES]}]
    agora = [100.0]
    leitor = hv.LeitorDoEstado(lambda: mesa[0], declarar_foco=lambda _a: {}, relogio=lambda: agora[0])
    leitor._uma_leitura()

    def ler(controles, passou=0.1):
        antes, mesa[0] = leitor.ultimo()[2], {"controllers": controles}
        agora[0] += passou
        leitor._uma_leitura()
        assert leitor.ultimo()[0] is mesa[0]
        return leitor.ultimo()[2] - antes

    return ler


O_TREMOR_REPINTA_POR_SEGUNDO = "D-3112-O-TREMOR-DO-CONTROLE-PARADO-REPINTA-A-TELA-UMA-VEZ-POR-SEGUNDO"


def test_o_tremor_do_controle_parado_repinta_uma_vez_por_segundo():
    ler, novas = _leitor_no_relogio(), 0
    for volta in range(50):
        sinal = (-1) ** volta
        novas += ler([_na_mao(n, 0.9 * sinal, hz_movimento=628.0 + 3 * sinal) for n in JOGADORES])
    assert 4 <= novas <= 5, O_TREMOR_REPINTA_POR_SEGUNDO
    assert ler([_na_mao(n) for n in JOGADORES], 1.1) == 1


@pytest.mark.parametrize("jogador", JOGADORES)
def test_o_que_muda_de_verdade_aparece_na_mesma_leitura(jogador):
    lento = _na_mao(jogador)["inputs"]
    for mudou in ({"inputs": {**lento, "gyro": {"x": 2.1, "y": 0.0, "z": 0.0}}},
                  {"inputs": {**lento, "accel": {"x": 0.0, "y": 0.96, "z": 0.1}}},
                  {"inputs": {**lento, "buttons": ["cross"]}}, {"inputs": {**lento, "lx": 131}},
                  {"hz_movimento": 0.0}, {"hz_movimento": None}, {"hz_voz": 50.0}):
        ler = _leitor_no_relogio()
        mesa = [_na_mao(n) for n in JOGADORES]
        mesa[jogador - 1].update(mudou)
        assert ler(mesa) == 1, mudou
        assert ler(mesa) == 0


def test_o_tremor_da_tela_tem_a_faixa_do_que_a_porta_manda():
    assert {
        "gyro": modulo_da_porta.FAIXA_MORTA_DO_GIRO, "accel": modulo_da_porta.FAIXA_MORTA_DA_ACEL,
        **dict.fromkeys(("lx", "ly", "rx", "ry"), modulo_da_porta.FAIXA_MORTA_DO_EIXO)} == hv.FAIXA_DO_TREMOR


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def _geracoes(estados):
    agora, lido = [100.0], [None]
    leitor = hv.LeitorDoEstado(lambda: lido[0], declarar_foco=lambda _a: {}, relogio=lambda: agora[0])
    vistas = []
    for lido[0] in estados:
        leitor._uma_leitura()
        vistas.append(leitor.ultimo()[2])
        agora[0] += 0.1
    return vistas[-1] - vistas[0]


def _o_servico_com_o_jogo(volta, o_que):
    st = json.loads((FIXTURES / "state_full_quatro_controles.json").read_text(encoding="utf-8"))
    idade, relatos = round(0.1 * volta, 1), 25 * volta
    st["gamepad_emulation"]["filas_do_gadget"] = [{"fundura": volta % 2, "idade_ms": 0.7 * (volta % 2)}]
    st["window_detect_useful_age_sec"] = idade
    st["rumble_ff"].update(dict.fromkeys(("plays", "nao_nulos", "paradas"), 6 * volta))
    for pad in st["rumble_ff"]["per_vpad"]:
        pad["visto_ha_s"] = {k: v + idade for k, v in pad["visto_ha_s"].items()}
        pad.update(rumble_no_fisico_ha_s=5.0 + idade, motion_forwards=relatos, motion_hz=240.0 + volta % 7,
                   motion_amostras={"lidos": relatos}, reports_perdidos=volta, reports_estragados=volta)
        pad.update(dict.fromkeys(("output_count", "ff_parada_sdl_count", "lightbar_replicas"), 6 * volta))
        for relato in pad["ff_ultimos_reports"]:
            relato["ha_s"] += idade
    so_este = json.loads((FIXTURES / "state_full_quatro_controles.json").read_text(encoding="utf-8"))
    if o_que == "tudo":
        return st
    if o_que in st:
        return {**so_este, o_que: st[o_que]}
    if o_que in st["rumble_ff"]:
        return {**so_este, "rumble_ff": {**so_este["rumble_ff"], o_que: st["rumble_ff"][o_que]}}
    for pad, andou in zip(so_este["rumble_ff"]["per_vpad"], st["rumble_ff"]["per_vpad"], strict=True):
        pad[o_que] = andou[o_que]
    return so_este


@pytest.mark.parametrize(("o_que", "novas"), [
    ("tudo", 4), ("visto_ha_s", 0), ("ff_ultimos_reports", 4), ("rumble_no_fisico_ha_s", 4),
    ("motion_forwards", 4), ("motion_hz", 4), ("motion_amostras", 4), ("reports_perdidos", 4),
    ("reports_estragados", 4), ("window_detect_useful_age_sec", 4), ("gamepad_emulation", 4),
    ("output_count", 4), ("ff_parada_sdl_count", 4), ("lightbar_replicas", 4), ("plays", 4),
    ("nao_nulos", 4), ("paradas", 4)])
def test_a_idade_e_a_conta_que_o_servico_soma_nao_repintam_a_cada_leitura(o_que, novas):
    assert _geracoes([_o_servico_com_o_jogo(v, o_que) for v in range(50)]) in (novas, novas + bool(novas))


def test_o_analogico_solto_do_aparelho_gravado_nao_repinta_a_cada_leitura():
    with gzip.open(FIXTURES / "hid_capture_usb.bin", "rt", encoding="utf-8") as gravado:
        relatos = [json.loads(linha) for linha in gravado][1:]
    solto = [{e: r[e] for e in ("lx", "ly", "rx", "ry")} for r in relatos if r["lx"] in (121, 122)]
    assert sum(a != b for a, b in itertools.pairwise(solto)) > 200
    assert 0 < _geracoes([{"controllers": [{"inputs": s}]} for s in solto]) <= len(solto) / 10


def test_a_vibracao_que_chega_ao_motor_aparece_na_mesma_leitura():
    idades = [None, 0.1, 0.2, 0.3, 0.1, None]
    estados = [{"rumble_ff": {"per_vpad": [{"rumble_no_fisico_ha_s": i}]}} for i in idades]
    assert [_geracoes(par) for par in itertools.pairwise(estados)] == [1, 0, 0, 1, 1]


@pytest.mark.parametrize("muda", ["ponte", "bateria", "carga"])
def test_sem_foco_a_ponte_e_a_bateria_que_mudam_chegam_a_janela(monkeypatch, muda):
    monkeypatch.setattr(hv, "SEGUNDOS_DA_MESA_SEM_FOCO", 0.02)
    branco = {**_mesa((BRANCO, 4, "bt"))["controllers"][0], "battery_pct": 90,
              "battery_state": "discharging"}
    sem_uniq = [{"connected": True, "player_slot": None, "transport": "usb"},
                {"connected": True, "player_slot": 3, "transport": "usb"}]
    antes = {"controllers": [branco, *sem_uniq],
             "radio_governador": {"aa:bb:cc:00:00:10": {"pontes": []}}}
    depois = {**antes, "controllers": [
        {**branco, **{"bateria": {"battery_pct": 100},
                      "carga": {"battery_state": "charging"}}.get(muda, {})}, *sem_uniq]}
    if muda == "ponte":
        depois["radio_governador"] = {"aa:bb:cc:00:00:10": {"pontes": [
            {"uniq": BRANCO, "tipo": "som", "hz": 77.6, "cedendo": False}]}}
    agora, leituras = [antes], [0]
    leitor = _leitor_parado(agora, leituras)
    try:
        inicio = leituras[0]
        _esperar(lambda: leituras[0] >= inicio + 3)
        parado = leitor.ultimo()[2]
        agora[0] = depois
        _esperar(lambda: leitor.ultimo()[2] != parado)
    finally:
        leitor.parar(esperar_s=1.0)
    assert leitor.ultimo()[0]["controllers"][0] == depois["controllers"][0]
    assert leitor.ultimo()[0]["radio_governador"] == depois["radio_governador"]


@pytest.mark.parametrize("mudou", [True, False])
def test_a_janela_parada_repinta_so_quando_a_mesa_muda(mudou):
    armados = []
    piloto = hv.Piloto.__new__(hv.Piloto)
    piloto.__dict__.update(
        pronto=True, _escondida=True, args=SimpleNamespace(), _repouso_pintado=True,
        _tiques_em_repouso=hv.TIQUES_ATE_O_REPOUSO, _tique_armado=False, _geracao_vista=4,
        _estado_vivo=SimpleNamespace(ultimo=lambda: ({}, None, 5 if mudou else 4)),
        _agendar_o_tique=lambda ms, fn: armados.append(ms), _pintura_no_ar=True, _pulados_por_voo=0)
    assert piloto._tique() is mudou
    assert bool(armados) is mudou and piloto._repouso_pintado is not mudou


def test_quem_oferece_o_exe_no_linux_nao_conta_como_nativo():
    lancamentos = {"0": {"executable": "Outro.exe", "config": {"oslist": "windows"}},
                   "1": {"executable": "Outro", "config": {"oslist": "linux"}},
                   "2": {"executable": "Comum"}}
    assert pp._executaveis_no_linux({"appinfo": {"config": {"launch": lancamentos}}}) == (
        "Outro", "Comum")


@pytest.mark.parametrize("jogador", JOGADORES)
def test_o_nome_gravado_na_maquina_vence_o_do_bluetooth(jogador):
    endereco = f"aa:bb:cc:00:00:0{jogador}"
    assert maquina.gravar_o_nome_do_controle(endereco, "Ana")
    antigo = SimpleNamespace(nome="Antigo", endereco=endereco.upper(), conectado=True,
                             icone="input-gaming", classe=None, modalias="")
    assert nj.nomes_dos_aparelhos((antigo,)) == {nj.mac(endereco): "Ana"}


def test_o_aviso_dito_uma_vez_nao_se_repete(monkeypatch):
    from jeepney import MessageType
    from jeepney.io import blocking

    resposta = SimpleNamespace(header=SimpleNamespace(message_type=MessageType.method_return),
                               body=(1,))
    conexao = SimpleNamespace(send_and_get_reply=lambda *_a, **_k: resposta, close=lambda: None)
    monkeypatch.setenv(dn.AVISO_DE_VERDADE_NA_SUITE, "1")
    monkeypatch.setattr(blocking, "open_dbus_connection", lambda **_k: conexao)
    monkeypatch.setattr(dn.barramento_do_sistema, "sessao_de_pe", lambda *_a: True)
    dn.reset_once_cache()
    try:
        assert dn.notify("a", once_key="x") is True
        assert dn.notify("a", once_key="x") is False
    finally:
        dn.reset_once_cache()


def test_a_fila_nao_conta_a_bateria_do_controle_como_a_do_pc(tmp_path):
    _no_sysfs(tmp_path / "ps-controller-battery-aa", scope="Device", type="Battery",
              status="Discharging", capacity="5")
    assert at.falta_energia(tmp_path) == ""
    _no_sysfs(tmp_path / "BAT0", type="Battery", status="Discharging", capacity="20")
    assert at.falta_energia(tmp_path) == "ligue na tomada: a bateria está em 20%"


def test_sem_display_nenhum_a_bandeja_pergunta(monkeypatch):
    monkeypatch.setattr(tray, "Gdk", SimpleNamespace(
        Display=SimpleNamespace(get_default=lambda: None)))
    assert tray.AppTray._ha_tela_para_perguntar() is True


def _bandeja(**k):
    return tray.AppTray(on_show_window=lambda: None, on_quit=lambda: None,
                        on_list_profiles=lambda: [], on_switch_profile=lambda _n: True, **k)


def test_a_bandeja_que_pinta_o_modo_nao_pede_a_troca():
    pedidos = []
    bandeja = _bandeja(on_set_modo=pedidos.append)
    bandeja._chamar_sem_cair = pedidos.append  # type: ignore[method-assign]
    bandeja._pintando_o_modo = True
    bandeja._ao_escolher_o_modo(SimpleNamespace(get_active=lambda: True), True)
    assert pedidos == []


def test_sem_resposta_do_dbus_a_bandeja_nao_avisa(monkeypatch):
    avisos = []
    monkeypatch.setattr(tray, "statusnotifierwatcher_available", lambda: None)
    monkeypatch.setattr(tray, "_bandeja_xembed_de_pe", lambda: False)
    monkeypatch.setattr(tray.AppTray, "_maybe_notify_tray_missing",
                        staticmethod(lambda: avisos.append("aviso")))
    bandeja = _bandeja(on_sem_hospedeiro=lambda: avisos.append("sem"))
    assert bandeja._probe_watcher_with_retries(tray._WATCHER_PROBE_RETRIES - 1) is False
    assert avisos == []


def test_a_escolha_da_tela_nao_conta_o_writeback(tmp_path, monkeypatch):
    for nome, estado in (("card0-HDMI-A-1", "disconnected"), ("card0-DP-2", "unknown"),
                         ("card0-eDP-1", "connected"), ("card0-Writeback-1", "unknown"),
                         ("card1-HDMI-A-1", "connected")):
        _no_sysfs(tmp_path / nome, status=estado)
    monkeypatch.setattr(tela_do_jogo, "RAIZ_DRM", tmp_path)
    assert tela_do_jogo.conectores() == {"DP-2": True, "HDMI-A-1": True, "eDP-1": True}


def test_os_perfis_do_disco_se_conferem_uma_vez_por_assinatura(monkeypatch):
    perguntas = []
    monkeypatch.setattr(sanidade, "verificar_perfis_do_disco", lambda: perguntas.append(1) or [])
    monkeypatch.setattr(a09, "_PERFIS", {})
    assert a09.linhas_dos_perfis() == [] and a09.linhas_dos_perfis() == []
    assert perguntas == [1]


def test_o_recorte_da_foto_nao_sai_da_pagina():
    r = hv.RESPIRO_DA_FOTO_PX
    assert hv.recorte_da_foto({"x0": 4, "y0": 0, "x1": 50, "y1": 10}, 1.0, 1212, 809) == (
        0, 0, 46 + 2 * r, 10 + 2 * r)


@pytest.mark.parametrize(("pedido", "forma"), [
    ("salvar", "gesto"), ("salvar@p2", "gesto@linha"), ("salvar@p2=1", "gesto@linha=valor")])
def test_a_prova_clique_diz_a_forma_do_endereco(pedido, forma):
    assert hv._forma_do_endereco(pedido) == forma


def test_a_prova_clique_diz_o_alvo_escondido(capsys):
    alvos = []
    pendentes = ["seletor", "salvar"]
    for nome, resposta in (("seletor", hv.ACHEI_ESCONDIDO), ("salvar", "achou")):
        hv._a_resposta_do_clique(alvos, pendentes, "01-jogar.html", nome, resposta, None)
    assert capsys.readouterr().out.splitlines() == [
        "[prova] o alvo «seletor» está escondido em 01-jogar.html: o clique foi sem ninguém o ver"]
    assert alvos == [] and pendentes == [] and f"'{hv.ACHEI_ESCONDIDO}'" in hv.SELETOR


def test_a_linha_que_ja_tem_hora_nao_ganha_outra():
    disco = io.BytesIO()
    fila = abrir._FilaDoDiario(disco)
    try:
        fila.write(b"2026-11-06T19:48:34.123456 [info] x\nsem hora\n")
        assert fila.escoar(6.0)
        com, sem = disco.getvalue().decode().splitlines()
    finally:
        fila.close()
    assert com == "2026-11-06T19:48:34.123456 [info] x"
    assert sem.endswith(" sem hora") and sem[:4].isdigit()


def test_o_modulo_do_proprio_snap_nao_e_de_outro_confinamento(monkeypatch):
    monkeypatch.setenv("SNAP", "/snap/hefesto/3")
    assert de_outro_confinamento("/snap/hefesto/3/lib/x.so") is False
    monkeypatch.delenv("SNAP")
    assert de_outro_confinamento("/snap/hefesto/3/lib/x.so") is True
    assert de_outro_confinamento("/usr/lib/x.so") is False


def test_a_velocidade_dita_so_vale_na_entrada_vazia(monkeypatch):
    monkeypatch.setattr(mapa_das_portas, "serial_do_no", lambda _no: "")
    teclado = Aparelho(no="/sys/de-mentira/9-1", nome_do_kernel="9-1", vid="1111", pid="0001",
                       produto="Teclado de prova", especie="Teclado", classe="03",
                       subclasse="01", protocolo="01", velocidade_mbps=480.0)
    censo = Censo(aparelhos=(teclado,), barramentos=(
        Barramento(no="/sys/usb9", nome_do_kernel="usb9", velocidade_mbps=480.0),))
    mapa = MapaDaMesa(faces=[FaceDeclarada(nome="Frente", portas=["1", "2"])],
                      portas={"1": PortaDeclarada(caminho="9-1", usb=3),
                              "2": PortaDeclarada(usb=3)})
    ensaio = mapa_das_portas.mesa_do_motor(mapa, censo)
    usb = {e.n: e.usb for f in ensaio.mesa.faces for e in f.entradas}
    assert (usb["1"], usb["2"]) == (2, 3)


def test_os_primeiros_passos_voltam_so_no_boot_do_reinicio_pendente(tmp_path):
    raiz = tmp_path / "raiz"
    (raiz / "etc/udev/rules.d").mkdir(parents=True)
    (raiz / rdi.REGRA_DO_CABO).write_text("x")
    (raiz / rdi.REGRA_DO_VIRTUAL).write_text("x")
    registro = rdi.montar(["/etc/sudoers.d/49-hefesto-bt-ponte: mover controle"],
                          ["o grupo hefesto"], [], "reiniciar", raiz=raiz)
    registro.boot = "boot-a"
    marca = passos.Marca(regras=registro.gravadas())
    assert passos.deve_abrir(registro, marca, "boot-a") is True
    assert passos.deve_abrir(registro, marca, "boot-b") is False


def test_o_desenho_acende_so_o_que_a_extensao_escreveu_no_controle_escolhido():
    estado = {"ligado": True, "limiar": 4, "ao_vivo": {
        "controles": [{"jogador": 1, "cor": "Starlight Blue"}, {"jogador": 2, "cor": "White"}],
        "escritas": [{"canal": "gatilho", "controle": 0, "ha_ms": 300},
                     {"canal": "luz", "controle": 1, "ha_ms": 200},
                     {"canal": "som", "controle": 0, "ha_ms": 1900}]}}
    assert cv.vivo_de(estado, None, [1, 3, 6]).acesos == frozenset({"gatilho"})
    assert cv.vivo_de(estado, 1, [1, 3, 6]).acesos == frozenset({"luz"})


@pytest.mark.parametrize(("ritmo", "tempos"), [
    ("gravado", [0.0, 0.2, 0.5]), ("rapido", [0.0, 0.1, 0.25]), ("devagar", [0.0, 0.4, 1.0])])
def test_o_botao_toca_a_sequencia_no_ritmo_e_com_intervalo_minimo(ritmo, tempos):
    passos_ = [{"botao": "cross", "ms": 200}, {"botao": "circle", "ms": 300},
               {"botao": "square", "ms": 0}]
    tocada = ab.pronta_para_tocar({"passos": passos_, "ritmo": ritmo})
    assert [t for _b, t in tocada.passos] == pytest.approx(tempos)
    curta = ab.pronta_para_tocar({"passos": [{"botao": "cross", "ms": 1},
                                             {"botao": "circle", "ms": 0}]})
    assert curta.passos[1][1] == pytest.approx(ab.INTERVALO_MINIMO_S)


def test_o_reinicio_pronto_fica_gravado():
    andamento = at._Andamento([], {}, {})
    at._rodar_o_servico(andamento, lambda: True, lambda: True)
    assert at._ler_json(at._estado() / at.ARQUIVO_DO_ANDAMENTO)["reinicio"]["selo"] == at.PRONTA


def test_a_versao_se_compara_por_partes():
    assert at.ordem("5.9") < at.ordem("5.10")
    assert at.ordem("11-7") < at.ordem("11-12")
    assert at.Versoes("5.9", "5.10").tem_nova()
    assert not at.Versoes("5.10", "5.9").tem_nova()


def test_o_teto_do_mods_acao_cobre_o_prazo_da_resposta_lido_da_porta(monkeypatch):
    monkeypatch.setattr(modulo_da_porta, "PRAZO_DA_RESPOSTA_S", 3.0)
    assert ipc_bridge.teto("mods.acao") == 3.0 + ipc_bridge.FOLGA_DA_RESPOSTA_DA_EXTENSAO_S
    assert ipc_bridge.teto("mods.agora") == ipc_bridge.TETO_PADRAO_S


@pytest.fixture
def casa(tmp_path, monkeypatch):
    lar = tmp_path / "casa"
    for var, sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_STATE_HOME", ".local/state"),
                     ("XDG_CACHE_HOME", ".cache"), ("XDG_DATA_HOME", ".local/share"),
                     ("XDG_RUNTIME_DIR", "run")):
        (lar / sub).mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(var, str(lar / sub))
    monkeypatch.setenv("HOME", str(lar))
    return lar


class _RespostaDaRede(io.BytesIO):
    def __init__(self, dado):
        super().__init__(dado)
        self.headers = {"Content-Length": str(len(dado))}


def test_o_download_so_fica_com_a_soma_publicada(tmp_path, monkeypatch):
    dado = b"x" * 300_000
    monkeypatch.setattr(pa.urllib.request, "urlopen", lambda *_a, **_k: _RespostaDaRede(dado))
    destino, url = tmp_path / "m.tar.gz", "https://exemplo.invalid/m"
    pa._baixar(url, destino, at.Passo(), hashlib.sha256(dado).hexdigest())
    assert destino.read_bytes() == dado
    destino.unlink()
    with pytest.raises(at.EtapaFalhouError, match="sha256"):
        pa._baixar(url, destino, at.Passo(), "0" * 64)
    assert not destino.exists() and not list(tmp_path.glob("*.hefesto-download"))


def test_o_ativo_sem_soma_publicada_nao_se_baixa():
    release = {"assets": [{"name": "MangoHud-0.8.5.tar.gz", "browser_download_url": "u"}]}
    with pytest.raises(at.EtapaFalhouError):
        pa._ativo(release, pa._e_o_binario_do_mangohud)
    release["assets"][0]["digest"] = "sha256:" + "b" * 64
    assert pa._ativo(release, pa._e_o_binario_do_mangohud) == (
        "MangoHud-0.8.5.tar.gz", "u", "b" * 64)


def _tar_do_umu(caminho, *, fora=False, elo="umu-run",
                tipo=tarfile.SYMTYPE):
    with tarfile.open(caminho, "w") as tar:
        for nome, conteudo in (("umu/umu-run", b"#!/bin/sh\n"), *([("../fora", b"x")] if fora else [])):
            info = tarfile.TarInfo(nome)
            info.size, info.mode = len(conteudo), 0o755
            tar.addfile(info, io.BytesIO(conteudo))
        info = tarfile.TarInfo("umu/umu_run.py")
        info.type, info.linkname = tipo, elo
        tar.addfile(info)
    return caminho


@pytest.mark.parametrize(("fora", "elo", "tipo"), [
    (True, "umu-run", tarfile.SYMTYPE), (False, "../../fora", tarfile.SYMTYPE),
    (False, "/etc/hostname", tarfile.SYMTYPE), (False, "../fora", tarfile.LNKTYPE)])
def test_o_umu_recusa_o_pacote_que_aponta_para_fora(casa, tmp_path, fora, elo, tipo):
    dados = {"tar": str(_tar_do_umu(tmp_path / "mau.tar", fora=fora, elo=elo, tipo=tipo)),
             "tag": "9.9"}
    with pytest.raises(at.EtapaFalhouError, match="de fora"):
        pa._instalar_o_umu(at.Passo(), dados)
    assert not (casa / "fora").exists() and not (pa._pasta_do_umu() / "9.9").exists()


def test_o_umu_de_fora_do_hefesto_nao_se_troca(casa, tmp_path):
    alheio = casa / ".local" / "bin" / "umu-run"
    alheio.parent.mkdir(parents=True)
    alheio.write_text("#!/bin/sh\n", encoding="utf-8")
    dados = {"tar": str(_tar_do_umu(tmp_path / "u.tar")), "tag": "1.4.4"}
    dados.update(pa._instalar_o_umu(at.Passo(), dados))
    with pytest.raises(at.EtapaFalhouError, match="não é do Hefesto"):
        pa._aplicar_o_umu(at.Passo(), dados)
    assert not alheio.is_symlink()


def test_o_ajudante_vai_por_sudo_que_nunca_pede_senha(tmp_path, monkeypatch):
    ajudante = tmp_path / "atualizador-raiz"
    ajudante.touch()
    monkeypatch.setattr(pa, "AJUDANTE", ajudante)
    chamados = []
    monkeypatch.setattr(pa, "_comando", lambda argv, **_k: chamados.append(list(argv)) or (0, "ok"))
    pa._raiz("apt-baixar", "nvidia")
    assert chamados == [["sudo", "-n", str(ajudante), "apt-baixar", "nvidia"]]


def _peca(feito, ident, falha_em=""):
    def etapa(nome):
        def fazer(_passo, _dados):
            feito.append(f"{ident}:{nome}")
            if nome == falha_em:
                raise at.EtapaFalhouError(f"{ident} quebrou no {nome}")
            return {nome: True}
        return fazer

    return at.Peca(ident, ident.upper(), "dica", "todos", lambda rede: at.Versoes("1.0", "1.1" if rede else None),
                   etapa("baixar"), etapa("instalar"), etapa("aplicar"), None)


def _rodar_a_fila(lista, **k):
    servico = []
    at.conferir(rede=True, lista=lista)
    rc = at.rodar([p.id for p in lista], lista=lista, reiniciar=lambda: servico.append("reiniciar") or True,
                  reabrir=lambda: servico.append("reabrir") or True, steam_aberta=lambda: False,
                  dormir=k.pop("dormir", lambda _s: None), jogo_aberto=k.pop("jogo_aberto", lambda: False), **k)
    return rc, servico


def test_a_peca_que_falha_nao_para_as_outras_e_diz_o_porque(casa):
    feito = []
    rc, servico = _rodar_a_fila([_peca(feito, "a", falha_em="instalar"), _peca(feito, "b")])
    assert rc == 1 and "b:aplicar" in feito and "a:aplicar" not in feito
    a = at.ler_o_andamento()["pecas"][0]
    assert (a["selo"], a["motivo"]) == (at.FALHOU, "a quebrou no instalar")
    assert a["etapas"] == {"baixar": "feito", "instalar": "erro", "aplicar": ""}
    assert servico == ["reiniciar", "reabrir"]


def test_com_jogo_aberto_a_fila_espera_ele_fechar(casa):
    feito = []
    lista = [_peca(feito, "a")]
    rc, servico = _rodar_a_fila(lista, jogo_aberto=lambda: True, prazo_do_jogo_s=0.0)
    assert (rc, feito, servico) == (2, [], [])
    assert at.ler_o_andamento()["fase"] == at.PARADO
    tempo = [0.0]
    perguntas = iter([True, True])
    rc, _ = _rodar_a_fila(lista, jogo_aberto=lambda: next(perguntas, False), relogio=lambda: tempo[0],
                          dormir=lambda _s: tempo.__setitem__(0, tempo[0] + 5.0))
    assert rc == 0 and feito == ["a:baixar", "a:instalar", "a:aplicar"]


def _sequencia(botao, passos):
    return ab.montar(ProfileAtivacaoConfig.model_validate({"sequencia": {botao: {"passos": passos}}}))


def _tocar(store, uniq, quadros=40):
    return [ab.traduzir(store, uniq, frozenset({"l1"} if i < 3 else ()), 0, 0, 100.0 + i * 0.01)[0]
            for i in range(quadros)]


@pytest.mark.parametrize("jogador", JOGADORES)
def test_a_sequencia_sai_na_ordem_e_o_botao_que_dispara_nao_chega_ao_jogo(jogador):
    store = SimpleNamespace()
    ab.definir_ativo(store, _sequencia("l1", [{"botao": "cross", "ms": 80},
                                              {"botao": "circle", "ms": 120}, {"botao": "r1", "ms": 0}]))
    saida = _tocar(store, f"aabbcc00000{jogador}")
    ordem = [n for n in ("cross", "circle", "r1") if any(n in b for b in saida)]
    primeiro = {n: next(i for i, b in enumerate(saida) if n in b) for n in ordem}
    assert ordem == ["cross", "circle", "r1"] and primeiro["cross"] < primeiro["circle"] < primeiro["r1"], "entrada.sequencia"
    assert all("l1" not in b for b in saida)


@pytest.mark.parametrize("dono", JOGADORES)
def test_a_sequencia_da_peca_vale_so_no_controle_dela(dono):
    perfil = _sequencia("l1", [{"botao": "cross", "ms": 0}])
    store = SimpleNamespace()
    ab.definir_ativo(store, perfil, {f"aabbcc00000{dono}": _sequencia("l1", [{"botao": "square", "ms": 0}])})
    for jogador in JOGADORES:
        tocou = frozenset().union(*_tocar(store, f"aabbcc00000{jogador}", 6))
        esperado = "square" if jogador == dono else "cross"
        assert esperado in tocou and ({"cross", "square"} - {esperado}).isdisjoint(tocou)


@pytest.mark.parametrize("dono", JOGADORES)
def test_a_gravacao_ouve_so_o_controle_pedido(dono):
    store = SimpleNamespace()
    ab.gravar_iniciar(store, f"aabbcc00000{dono}", 10.0)
    for jogador in JOGADORES:
        if jogador != dono:
            assert ab.traduzir(store, f"aabbcc00000{jogador}", frozenset({"cross"}), 0, 0, 10.1)[0] == {"cross"}
    ab.traduzir(store, f"aabbcc00000{dono}", frozenset({"circle"}), 0, 0, 10.2)
    assert [p["botao"] for p in ab.gravar_parar(store)] == ["circle"]


def test_cada_escrita_leva_o_valor_que_foi_ao_controle(curto):
    relogio = _Relogio()

    async def corrida():
        porta = await _porta_do_ao_vivo(curto, relogio, set(), ("escrever:vibracao", "escrever:leds"))
        ext = _Extensao(curto / "mods.sock")
        try:
            await asyncio.to_thread(ext.pedir, "mod.ola", {"ficha": "ficha"})
            direito = {"uniq": P1, "lado": "direito", "modo": "Rigid", "params": [0, 40]}
            for metodo, params in (
                    ("vibracao.set", {"uniq": P1, "fraco": 51, "forte": 255}),
                    ("gatilho.set", {**direito, "lado": "esquerdo", "params": [0, 255]}),
                    ("gatilho.set", direito),
                    ("luz.set", {"uniq": P2, "rgb": [255, 140, 0], "brilho": 0.6}),
                    ("leds.set", {"uniq": P2, "mascara": 0b11000})):
                assert "result" in await asyncio.to_thread(ext.pedir, metodo, params)
            escritas = porta.ao_vivo_de("exemplo")["escritas"]
            relogio.t += 3
            await asyncio.to_thread(ext.pedir, "gatilho.set", direito)
            return escritas, porta.ao_vivo_de("exemplo")["escritas"]
        finally:
            ext.fechar()
            await porta.parar()

    escritas, depois = asyncio.run(corrida())
    valores = {(e["canal"], e["controle"]): e.get("valor") for e in escritas}
    assert valores[("vibracao", 0)] == {"esquerdo": 1.0, "direito": 0.2}
    gatilho = valores[("gatilho", 0)]
    assert gatilho is not None and gatilho["l2"] > gatilho["r2"] > 0
    assert valores[("luz", 1)] == {"cor": "#FF8C00", "brilho": 0.6}
    assert valores[("leds", 1)] == {"mascara": 0b11000}
    assert [set(e["valor"]) for e in depois if e["canal"] == "gatilho"] == [{"r2"}]


SENTE_DO_MOLDE = (("canal_haptica", "Vibração fina", "haptica"), ("canal_motor", "Motores", "vibracao"),
                  ("canal_gatilho", "Gatilhos", "gatilho"), ("canal_luz", "Barra de luz", "luz"),
                  ("canal_leds", "Luzes de jogador", "leds"), ("canal_som", "Alto-falante", "som"))
ESCUTA_DO_MOLDE = (("sentido_som", "Som do jogo", "som"), ("sentido_vibracao", "Vibração do jogo", "vibracao"),
                   ("sentido_microfone", "Microfone", "microfone"), ("sentido_parado", "Controle parado", "mira"),
                   ("sentido_golpe", "Golpe no gatilho", "gatilho"))
CARTOES_DA_SENTIR = (("O que o controle sente", SENTE_DO_MOLDE), ("O que ele escuta", ESCUTA_DO_MOLDE))
APAGADA = "var(--panel)"


def _escritas(*escritas):
    return {"ligado": True, "ao_vivo": {"controles": [{"jogador": 1}, {"jogador": 2}],
                                       "escritas": list(escritas)}}


def _luz_de(estado, barra=True, luzes=True,
            tintas=None):
    html = exp.figura_da_luz(estado, tintas or {}, barra, luzes)
    return [(re.findall(r'class="tira-luz esq"[^>]*style="background:([^;]+);', a)[0],
             a.count('<rect class="on" ')) for a in html.split('<div class="aceso')[1:]]


def _w(canal, controle=0, valor=None, ha=0):
    onde = {"todos": True} if controle is None else {"controle": controle}
    return {"canal": canal, **onde, "ha_ms": ha, **({} if valor is None else {"valor": valor})}


def test_a_chave_desligada_apaga_a_peca_mesmo_com_a_escrita_chegando():
    estado = {"ligado": True, "ao_vivo": {"controles": [{"jogador": 1, "cor": "White"}],
                                         "escritas": [_w(c, ha=50) for _i, _r, c in SENTE_DO_MOLDE]},
              "leituras": [{"opcao": i, "nivel": 90} for i, _r, _c in ESCUTA_DO_MOLDE]}
    for valor in (True, False):
        opcoes = [exp.OpcaoDaJanela("imersao", i, r, "ligado", valor, grupo="Sentir", cartao=cartao, canal=c)
                  for cartao, lista in CARTOES_DA_SENTIR for i, r, c in lista]
        html = exp.modificacao_miolo_html(
            "Modo imersão", [*opcoes, exp.OpcaoDaJanela("imersao", "estilo", "Estilo", "escolha", "Terror",
                                                       grupo="Sentir", cartao="Este jogo")],
            mod="imersao", estado=estado, abas=("Sentir",), acoes=(exp.AcaoDaJanela(
                "ver_a_tela", "Ver a tela", "Sentir", "ligar", "O que ele escuta"),))
        figuras = [p.split('class="mk-q', 1)[0] for p in html.split('id="mod-figura-')[1:]]
        acesas = [any(c in f for c in (exp.ROSA, exp.LILAS, exp.VERDE, exp.LUZ,
                                       f'fill="{exp.CLARO}"'))
                  or "acesa" in f for f in figuras]
        assert acesas == [valor] * 10 and html.count(" apagada") == (0 if valor else 10)


def test_a_barra_e_as_luzes_de_jogador_acendem_so_com_a_escrita_delas_e_no_controle_dela():
    nada = [(APAGADA, 0), (APAGADA, 0)]
    assert _luz_de(_escritas()) == nada
    so_a_barra = _escritas(_w("luz", 1, ha=40))
    assert _luz_de(so_a_barra, tintas={2: "#123456"}) == [(APAGADA, 0), ("#123456", 0)]
    assert _luz_de(so_a_barra, barra=False) == nada
    so_as_luzes = _escritas(_w("leds", ha=40))
    assert _luz_de(so_as_luzes) == [(APAGADA, 1), (APAGADA, 0)]
    assert _luz_de(so_as_luzes, luzes=False) == nada
    todos = _escritas(_w("luz", None, ha=40), _w("leds", None, ha=40))
    assert [t != APAGADA and n > 0 for t, n in _luz_de(todos)] == [True, True]
    assert _luz_de(_escritas(_w("luz", ha=exp.JANELA_DA_ESCRITA_MS))) == nada
    assert _luz_de({**so_a_barra, "ligado": False}) == nada


def test_cada_peca_mostra_o_lado_e_a_forca_que_a_escrita_levou():
    def raios(html):
        return [int(r) for r in re.findall(rf'r="(\d+)" fill="{re.escape(exp.ROSA)}"', html)]

    def figura(e, canal):
        return exp.figura_do_que_sente(canal, exp.forcas_do_estado(e).get(canal, 0.0),
                                       exp.lados_do_estado(e).get(canal))

    motores = _escritas(_w("vibracao", 1, {"esquerdo": 1.0, "direito": 0.2}))
    assert raios(figura(motores, "vibracao")) == [44, 9]
    arcos = figura(_escritas(_w("gatilho", 0, {"l2": 0.8, "r2": 0.0})), "gatilho")
    assert arcos.count(f'stroke="{exp.ROSA}"') == 1 and arcos.count(f'fill="{exp.CLARO}" stroke') == 1
    luz = _escritas(_w("luz", 1, {"cor": "#ff8c00", "brilho": 0.6}), _w("leds", 0, {"mascara": 0b00011}))
    assert _luz_de(luz, tintas={2: "#123456"}) == [(APAGADA, 2), ("#FF8C00", 0)]
    html = exp.figura_da_luz(luz, {}, True, True)
    assert "background:#FF8C00;color:#FF8C00;opacity:0.6" in html
    assert re.findall(r"<rect(?: class=\"on\")? ", html.split('<div class="aceso')[1])[:3] == [
        '<rect class="on" ', '<rect class="on" ', '<rect ']
    assert _luz_de(_escritas(_w("luz", 0, {"cor": "#FF8C00", "brilho": 0})))[0][0] == APAGADA
    sem = _escritas(*[_w(c) for c in ("vibracao", "gatilho", "som")])
    for canal in ("vibracao", "gatilho", "som"):
        assert figura(sem, canal) == exp.figura_do_que_sente(canal, 1.0)
    misto = _escritas(_w("vibracao", 0, {"esquerdo": 0.0, "direito": 0.2}), _w("vibracao", 1))
    assert raios(figura(misto, "vibracao")) == [44, 44]
    torto = _escritas(_w("vibracao", 0, {"esquerdo": 7, "direito": "x", "cor": "azul", "mascara": True}))
    assert figura(torto, "vibracao") == exp.figura_do_que_sente("vibracao", 1.0)


def test_a_cor_da_barra_vem_do_controle_e_a_luz_apagada_nao_vale():
    assert a07._tintas_da_mesa({"controllers": [
        {"uniq": AZUL, "player_slot": 1, "lightbar_rgb": [0, 128, 255], "lightbar_on": True},
        {"uniq": ROXO, "player_slot": 2, "lightbar_rgb": [10, 20, 30], "lightbar_on": False},
        {"uniq": VERMELHO, "player_slot": 3, "lightbar_rgb": None}]}) == {1: "#0080FF"}


def test_o_vibra_com_grava_em_todo_controle_pelo_gesto_dos_motores(janela, ctx, monkeypatch):
    pacote, instalar, abrir = janela
    instalar(agora=["controle", "linhas"], abas=["Sentir"],
             opcoes=[{"id": i, "rotulo": r, "tipo": "ligado", "padrao": True, "grupo": "Sentir",
                      "cartao": cartao, "canal": c} for cartao, lista in CARTOES_DA_SENTIR for i, r, c in lista],
             acoes=[{"id": "ver_a_tela", "rotulo": "Ver a tela", "grupo": "Sentir", "icone": "ligar",
                     "cartao": "O que ele escuta"}])
    guardado = {}
    monkeypatch.setattr(pacote.perfil, "ativo_que_vale", lambda _nome: {"controllers": {
        u: {"rumble": {"vibra_com": v}} for u, v in guardado.items()}})

    class _Servico(_Ponte):
        def rumble_motores_set(self, **params):
            self.chamadas.append(("rumble.motores.set", params))
            guardado[params["uniq"]] = params["vibra_com"]
            return True, {"status": "ok", "vibra_com": params["vibra_com"]}

    p = _Servico()
    abrir(p)
    assert 'id="mod-vibra-com"' in pacote._MEXIDA.html_mod
    with pytest.raises(RuntimeError, match="Nenhum controle"):
        pacote.vibra_com_da_modificacao(ctx, {"v": "toque:so_efeitos"}, p)
    ctx.state["controllers"] = [{"uniq": AZUL}, {"uniq": ROXO}]
    pacote.vibra_com_da_modificacao(ctx, {"v": "toque:so_efeitos"}, p)
    assert [x for m, x in p.chamadas if m == "rumble.motores.set"] == [
        {"vibra_com": "so_efeitos", "uniq": u} for u in (AZUL, ROXO)]
    assert GESTOS_QUE_MEXEM[("07-lancadores.html", exp.GESTO_DO_VIBRA_COM)] == "rumble_motores_set"
    for mais, acesos in ((None, ["Só efeitos"]), ("efeitos_e_musica", ["Só efeitos", "Efeitos e música"])):
        if mais:
            guardado[ROXO] = mais
        pacote._resposta(None, ctx.state)
        tique = pacote._com_os_aparelhos({"blocos": {}})["blocos"]["#mod-vibra-com"]
        assert re.findall(r'class="mk-op on"[^>]*>([^<]+)', tique) == acesos
    with pytest.raises(RuntimeError, match="não é uma escolha"):
        pacote.vibra_com_da_modificacao(ctx, {"v": "toque:tudo_alto"}, p)


CENARIO = (200, 40, 120)
LARGURA, ALTURA = 400, 300


class _PaginaQueSoPintaInteira(Gtk.DrawingArea):
    def __init__(self):
        super().__init__()
        self.set_size_request(LARGURA, ALTURA)
        self.connect("draw", self._pintar)

    def get_zoom_level(self):
        return 1.0

    def _pintar(self, _area, cr):
        x0, y0, x1, y1 = cr.clip_extents()
        if x1 - x0 >= LARGURA and y1 - y0 >= ALTURA:
            cr.set_source_rgb(*(c / 255 for c in CENARIO))
            cr.paint()
        return False


def _rodar(segundos):
    fim = time.monotonic() + segundos
    while time.monotonic() < fim:
        while Gtk.events_pending():
            Gtk.main_iteration()
        time.sleep(0.005)


@pytest.fixture(params=[Gtk.OffscreenWindow, Gtk.Window])
def cena(request):
    giro, janela = jn.GiroDaEspera(_PaginaQueSoPintaInteira()), request.param()
    janela.add(giro.camada)
    janela.show_all()
    _rodar(0.1)
    try:
        yield janela, giro
    finally:
        giro.soltar()
        janela.destroy()


def _cores_em_volta_do_centro(janela):
    foto = (janela.get_pixbuf() if isinstance(janela, Gtk.OffscreenWindow)
            else Gdk.pixbuf_get_from_window(janela.get_window(), 0, 0, LARGURA, ALTURA))
    cru, passo, canais = foto.get_pixels(), foto.get_rowstride(), foto.get_n_channels()
    meio = jn.TAMANHO_DO_GIRO_PX // 2
    cx, cy = LARGURA // 2, ALTURA // 2 + jn.DESCIDA_DO_CENTRO_PX
    return [tuple(cru[y * passo + x * canais:][:3])
            for y in range(cy - meio, cy + meio) for x in range(cx - meio, cx + meio)]


def test_o_giro_aparece_sobre_o_cenario_sem_quadrado_em_volta(cena):
    janela, giro = cena
    giro._mostrar()
    _rodar(0.3)
    cores = _cores_em_volta_do_centro(janela)
    assert giro.visivel
    assert cores[0] == cores[-1] == CENARIO
    assert len(set(cores)) > 1
    giro.soltar()
    _rodar(0.1)
    assert set(_cores_em_volta_do_centro(janela)) == {CENARIO}


_O_GIRO_SEM_O_CAIRO = """
import json, sys, time
sys.modules.update({"cairo": None, "gi._gi_cairo": None})
from hefesto_dualsense4unix.interface import janela as jn
from gi.repository import Gtk
class Pagina(Gtk.EventBox):
    zoom = 1.0
    def get_zoom_level(self): return self.zoom
pagina, cor, ajustes, saida = Pagina(), Gtk.CssProvider(), Gtk.Settings.get_default(), []
cor.load_from_data(b"box{background:rgb(200,40,120);}")
pagina.set_size_request(400, 300)
fundo = Gtk.Box()
fundo.get_style_context().add_provider(cor, 900)
pagina.add(fundo)
giro, tela = jn.GiroDaEspera(pagina), Gtk.OffscreenWindow()
tela.add(giro.camada)
tela.show_all()
def ver(espera):
    fim = time.monotonic() + espera
    while time.monotonic() < fim:
        while Gtk.events_pending(): Gtk.main_iteration()
        time.sleep(0.005)
    foto = tela.get_pixbuf()
    cru, passo, n = foto.get_pixels(), foto.get_rowstride(), foto.get_n_channels()
    pontos = [(x, y) for y in range(300) for x in range(400) if tuple(cru[(i := y * passo + x * n):i + 3]) != (200, 40, 120)]
    return cru, [f(p[i] for p in pontos) for i in (0, 1) for f in (min, max)] if pontos else []
for zoom, anima in ((1.0, True), (0.5, True), (1.0, False)):
    pagina.zoom = zoom
    ajustes.set_property("gtk-enable-animations", anima)
    limpa = ver(0.2)[1]
    giro._mostrar()
    ver(0.3)
    fotos = [ver(0.07) for _ in range(6)]
    giro.soltar()
    saida.append([limpa, len({c for c, _ in fotos}), fotos[0][1], ver(0.2)[1]])
print(json.dumps(saida))
"""


def test_sem_o_cairo_o_giro_aparece_anda_para_com_menos_movimento_e_some():
    feito = subprocess.run([sys.executable, "-c", _O_GIRO_SEM_O_CAIRO], capture_output=True, text=True, timeout=60,
                           env=dict(os.environ, PYTHONPATH=str(Path(jn.__file__).parents[2])), check=False)
    assert feito.returncode == 0 and "Error" not in feito.stderr, feito.stderr[-600:]
    for (limpa, quadros, caixa, solta), (escala, anda) in zip(
            json.loads(feito.stdout), ((1, True), (0.5, True), (1, False)), strict=True):
        assert limpa == solta == [] and (quadros > 2 if anda else quadros == 1)
        x0, x1, y0, y1 = caixa
        lado, descida = jn.TAMANHO_DO_GIRO_PX * escala, jn.DESCIDA_DO_CENTRO_PX * escala
        assert 0.75 * lado < x1 - x0 < lado and 0.75 * lado < y1 - y0 < lado
        assert abs((x0 + x1) / 2 - 200) <= 1.5 and abs((y0 + y1) / 2 - 150 - descida) <= 1.5


def test_nenhum_arquivo_do_produto_cita_o_cairo_nem_desenha_no_sinal_draw():
    fonte = Path(hefesto_dualsense4unix.__file__).parent
    com = re.compile(r"""cairo|connect(_after)?\(\s*["']draw""", re.I)
    assert [str(f) for f in fonte.rglob("*.py") if com.search(f.read_text(encoding="utf-8"))] == []


class _OPilotoSubiuError(Exception):
    pass


def test_o_piloto_instrumento_nao_sobe_no_lar_nem_no_runtime_da_sessao_de_verdade(
        tmp_path, monkeypatch):
    lar, run, conta = tmp_path / "lar", tmp_path / "run", tmp_path / "conta"
    for pasta in (lar, run, conta):
        pasta.mkdir()
    (tmp_path / "atalho").symlink_to(conta)
    uid, sessao = 4242, "/run/user/4242"
    for ambiente in ({"HOME": str(lar), "XDG_RUNTIME_DIR": sessao},
                     {"HOME": str(lar), "XDG_RUNTIME_DIR": sessao + "/"}, {"HOME": str(lar)},
                     {"HOME": str(conta), "XDG_RUNTIME_DIR": str(run)},
                     {"HOME": str(tmp_path / "atalho"), "XDG_RUNTIME_DIR": str(run)},
                     {"XDG_RUNTIME_DIR": str(run)}):
        with pytest.raises(SystemExit, match=r"GUARDA: .*rodar\.sh.*HTML solto"):
            hv.recusar_a_sessao_de_verdade(ambiente, uid=uid, lar_da_conta=str(conta))
    hv.recusar_a_sessao_de_verdade({"HOME": str(lar), "XDG_RUNTIME_DIR": str(run)}, uid=uid,
                                   lar_da_conta=str(conta))
    subiu = []

    def anota(nome, volta=None):
        return lambda *_a, **_k: subiu.append(nome) or volta

    def _piloto(_args):
        subiu.append("piloto")
        raise _OPilotoSubiuError

    def rodar(erro, *argv, **ambiente):
        subiu.clear()
        monkeypatch.setattr(sys, "argv", ["hefesto_vivo.py", *argv])
        for nome, valor in ambiente.items():
            monkeypatch.setenv(nome, valor)
        with pytest.raises(erro) as saida:
            hv.main()
        return saida

    monkeypatch.setattr(hv, "Piloto", _piloto)
    monkeypatch.setattr(gerar, "garantir", anota("páginas"))
    monkeypatch.setattr(ondas_de_som, "ligar", anota("ondas"))
    monkeypatch.setattr(hv, "declarar_a_raiz_de_mentira", anota("raiz", tmp_path))
    monkeypatch.setattr(hv, "_relatar_a_raiz_recusada", lambda _pasta: None)
    monkeypatch.delenv("HEFESTO_NA_TELA", raising=False)
    oculta, real = ("--oculta", "--abre", "01-jogar"), f"/run/user/{os.getuid()}"
    rodar(SystemExit, *oculta, HOME=str(lar), XDG_RUNTIME_DIR=real).match("GUARDA: o XDG_RUNTIME_DIR")
    assert subiu == []
    lar_real = pwd.getpwuid(os.getuid()).pw_dir
    rodar(SystemExit, *oculta, HOME=lar_real, XDG_RUNTIME_DIR=str(run)).match("GUARDA: o HOME")
    assert subiu == []
    rodar(_OPilotoSubiuError, *oculta, HOME=str(lar))
    assert subiu == ["ondas", "raiz", "páginas", "piloto"]
    rodar(_OPilotoSubiuError, "--abre", "01-jogar", XDG_RUNTIME_DIR=real, HEFESTO_NA_TELA="1")
    assert subiu == ["ondas", "páginas", "piloto"]
    monkeypatch.delenv("HEFESTO_NA_TELA")
    solto = tmp_path / "solto.html"
    solto.write_text("<p>solto</p>", encoding="utf-8")
    monkeypatch.setattr(hv, "fotografar_o_html_solto", anota("solto", 0))
    saida = rodar(SystemExit, "--oculta", "--abre", str(solto), "--foto", str(tmp_path / "solto.png"))
    assert (saida.value.code, subiu) == (0, ["solto"])


def test_a_janela_pinta_pelo_processador_e_respeita_a_escolha_de_fora(monkeypatch):
    from hefesto_dualsense4unix.interface import abrir

    chave, vistos = "WEBKIT_SKIA_ENABLE_CPU_RENDERING", []
    monkeypatch.delenv(chave, raising=False)
    monkeypatch.setattr(
        abrir, "garantir_tela_de_mentira", lambda: vistos.append(os.environ.pop(chave)))
    for nome in ("diario_da_janela", "achar_o_piloto"):
        monkeypatch.setattr(abrir, nome, lambda: None)
    abrir.abrir([])
    os.environ[chave] = "0"
    abrir.abrir([])
    assert vistos == ["1", "0"]


def _caminho_gtk(*nos):
    caminho = Gtk.WidgetPath()
    for tipo, nome, classes in nos:
        indice = caminho.append_type(tipo)
        caminho.iter_set_object_name(indice, nome)
        for classe in classes:
            caminho.iter_add_class(indice, classe)
    return caminho


def _fundo_gtk(caminho, estado=None):
    estado = Gtk.StateFlags.NORMAL if estado is None else estado
    contexto = Gtk.StyleContext()
    contexto.set_path(caminho)
    contexto.set_state(estado)
    return str(contexto.get_property("background-color", estado).to_string())


def _rgba(valor):
    cor = Gdk.RGBA()
    assert cor.parse(valor)
    return str(cor.to_string())


@pytest.fixture
def temas_gtk():
    ajustes = Gtk.Settings.get_default()
    antes = (ajustes.get_property("gtk-theme-name"),
             ajustes.get_property("gtk-application-prefer-dark-theme"))
    yield ajustes
    ajustes.set_property("gtk-theme-name", antes[0])
    ajustes.set_property("gtk-application-prefer-dark-theme", antes[1])
    for provedor in jn._PECAS_DA_TELA:
        provedor.load_from_data(b"")


A_DICA_NATIVA_VESTE_A_CAIXA_DA_DICA_DA_CASA = "D-2112-A-DICA-NATIVA-VESTE-A-CAIXA-DA-DICA-DA-CASA"


def test_a_lista_da_escolha_e_a_dica_nativa_saem_nas_cores_da_casa_em_todo_tema_gtk(temas_gtk):
    rola = ((Gtk.ScrolledWindow, "scrolledwindow", ("frame",)), (Gtk.TreeView, "treeview", ("view",)))
    lista = _caminho_gtk((Gtk.Window, "window", ("background", "solid-csd")),
                         (WebKit2.WebView, "webkitwebview", ()),
                         (Gtk.Window, "window", ("background",)), *rola)
    do_dialogo = _caminho_gtk((Gtk.FileChooserDialog, "window", ("background",)), *rola)
    dica = _caminho_gtk((Gtk.Window, "tooltip", ("background",)))
    casa = jn._tema_das_mods.tokens_da_casa()
    claro = ":root{--panel:#f4f4f8;--fg:#1d1e26;--sel-bg:rgba(120,80,200,0.2)}"
    cenarios = (("Adwaita", True), ("HighContrast", False), ("Adwaita", False))
    for folha, panel, selecao in (("", casa["--panel"], casa["--sel-bg"]),
                                  (claro, "#f4f4f8", "rgba(120,80,200,0.2)")):
        for nome, escuro in cenarios:
            temas_gtk.set_property("gtk-theme-name", nome)
            temas_gtk.set_property("gtk-application-prefer-dark-theme", escuro)
            do_tema = (_fundo_gtk(do_dialogo), _fundo_gtk(dica))
            css = jn.vestir_as_pecas_gtk(Gtk.CssProvider(), folha)
            assert css["barra"].startswith(f"headerbar {{ background: {panel}")
            assert _fundo_gtk(lista) == _rgba(panel)
            assert _fundo_gtk(lista, Gtk.StateFlags.SELECTED) == _rgba(selecao)
            assert _fundo_gtk(do_dialogo) == do_tema[0]
            assert _fundo_gtk(dica) == _rgba("#1b1c25") != do_tema[1]
            jn._PECAS_DA_TELA[0].load_from_data(b"")


AS_PECAS_DE_UM_TESTE = """
from hefesto_dualsense4unix.interface import janela as jn
from gi.repository import Gtk


def test_veste_a_tela():
    jn.vestir_as_pecas_gtk(Gtk.CssProvider(), "")
    assert "tooltip" in jn._PECAS_DA_TELA[0].to_string()


def test_o_seguinte_acha_a_tela_sem_as_pecas_do_anterior():
    assert [p.to_string().strip() for p in jn._PECAS_DA_TELA] == [""]
"""


def test_as_pecas_gtk_que_um_teste_veste_nao_chegam_ao_seguinte(tmp_path):
    raiz = Path(__file__).resolve().parents[2]
    (tmp_path / "test_pecas.py").write_text(AS_PECAS_DE_UM_TESTE, encoding="utf-8")
    ambiente = {k: v for k, v in os.environ.items() if k not in ("PYTEST_ADDOPTS", "PYTEST_CURRENT_TEST")}
    feito = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "tests.conftest", "-c", os.devnull,
         "--rootdir", str(tmp_path), str(tmp_path / "test_pecas.py")],
        cwd=raiz, env=ambiente, capture_output=True, text=True, timeout=240)
    assert "2 passed" in feito.stdout


_SESSAO_DE_MENTIRA = """
import json, sys, gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
from hefesto_dualsense4unix.interface import tema_da_sessao as tema
ajustes = Gtk.Settings.get_default()
ajustes.set_property("gtk-theme-name", sys.argv[1])
devolveu = tema.adotar_o_tema_da_sessao()
adotado = ajustes.get_property("gtk-theme-name")
tema.pedir_a_variante_escura()
caminho = Gtk.WidgetPath()
for nome, classe in (("window", "background"), ("treeview", "view")):
    indice = caminho.append_type(Gtk.Widget)
    caminho.iter_set_object_name(indice, nome)
    caminho.iter_add_class(indice, classe)
contexto = Gtk.StyleContext()
contexto.set_path(caminho)
cor = contexto.get_property("background-color", Gtk.StateFlags.NORMAL)
print(json.dumps({"devolveu": devolveu, "adotado": adotado, "final": ajustes.get_property("gtk-theme-name"),
                  "luz": 0.2126 * cor.red + 0.7152 * cor.green + 0.0722 * cor.blue}))
"""


def _abrir_na_sessao(lar, gsettings, aberto):
    for arquivo, texto in (("cfg/glib-2.0/settings/keyfile",
                            f"[org/gnome/desktop/interface]\ngtk-theme='{gsettings}'\n"),
                           ("dados/themes/MeuTema/gtk-3.0/gtk.css", "window { background-color: #ffffff; }\n")):
        (lar / arquivo).parent.mkdir(parents=True, exist_ok=True)
        (lar / arquivo).write_text(texto, encoding="utf-8")
    ambiente = {k: v for k, v in os.environ.items() if k not in ("WAYLAND_DISPLAY", "GTK_THEME")}
    ambiente.update(HOME=str(lar), XDG_CONFIG_HOME=str(lar / "cfg"), XDG_DATA_HOME=str(lar / "dados"),
                    GSETTINGS_BACKEND="keyfile", GDK_BACKEND="x11",
                    PYTHONPATH=str(Path(hefesto_dualsense4unix.__file__).parents[1]))
    feito = subprocess.run([sys.executable, "-c", _SESSAO_DE_MENTIRA, aberto], env=ambiente,
                           capture_output=True, text=True, timeout=60, check=False)
    assert feito.returncode == 0
    return dict(json.loads(feito.stdout.strip().splitlines()[-1]))


O_TEMA_QUE_NAO_EXISTE_NAO_E_DA_SESSAO = "D-2112-O-TEMA-QUE-NAO-EXISTE-NAO-E-ESCOLHA-DA-SESSAO"


def test_o_alto_contraste_que_a_sessao_entregou_fica_e_escurece_com_a_casa(tmp_path):
    contraste = _abrir_na_sessao(tmp_path, "Adwaita", "HighContrast")
    assert (contraste["devolveu"], contraste["adotado"]) == ("", "HighContrast")
    assert contraste["final"] == "HighContrastInverse" and contraste["luz"] < 0.3
    for de_dentro in ("Adwaita", "HighContrast", "HighContrastInverse"):
        assert _abrir_na_sessao(tmp_path, "Adwaita", de_dentro)["luz"] < 0.3
    for sem_tema in ("Adwaita", "TemaQueNaoExiste"):
        cosmic = _abrir_na_sessao(tmp_path, "MeuTema", sem_tema)
        assert (cosmic["devolveu"], cosmic["adotado"]) == ("MeuTema", "MeuTema")


O_TAMANHO_PEDIDO_PASSA_SEM_LIMITE = "D-2112-O-TAMANHO-PEDIDO-POR-QUEM-CHAMA-PASSA-SEM-O-LIMITE-DA-TELA"

A_VISTA_NASCE_COMO_SEMPRE_NASCEU = "D-2112-A-VISTA-NASCE-COM-A-FOLGA-DE-UMA-BARRA-COMO-SEMPRE-NASCEU"


def _janela_na_tela(area, pedido=None,
                    de_quem_usa=None):
    barra, _botoes = jn.montar_a_barra("Hefesto", "DualSense4Unix", lambda *_a: None,
                                       cor=Gtk.CssProvider())
    janela = Gtk.Window()
    vista = Gtk.DrawingArea()
    janela.add(vista)
    medida = jn.vestir_a_janela_na_tela(janela, barra, area, pedido, de_quem_usa)
    janela.show_all()
    _rodar(0.4)
    real = {"pedida": medida["vista"], "piso": medida["piso"], "barra": barra.get_allocated_height(),
            "vista": (vista.get_allocated_width(), vista.get_allocated_height())}
    janela.destroy()
    return real


def test_a_janela_nasce_com_a_barra_medida_e_dentro_da_area_util_da_tela():
    ajustes = Gtk.Settings.get_default()
    fonte = ajustes.get_property("gtk-font-name")
    de_quem_usa = Gtk.CssProvider()
    de_quem_usa.load_from_data(b"headerbar { padding-top: 12px; padding-bottom: 12px; }")
    tela = Gdk.Screen.get_default()
    try:
        for letra, meu in (("Sans 10", None), ("Noto Serif 14", None), ("Sans 10", de_quem_usa)):
            ajustes.set_property("gtk-font-name", letra)
            grande = _janela_na_tela((1920, 1080), None, meu)
            assert grande["vista"][1] == jn.PISO_DA_VISTA + grande["barra"]
            assert grande["vista"] == grande["pedida"]
            assert jn.tamanho_que_cabe(100, *grande["vista"]) == 100
            pequena = _janela_na_tela((1366, 736), None, meu)
            assert pequena["barra"] + pequena["vista"][1] == 736
            assert pequena["vista"] == pequena["pedida"] == (
                jn.LARGURA_DO_DESENHO, 736 - pequena["barra"])
            assert _janela_na_tela((1366, 736), (1500, 900))["vista"] == (1500, 900)
    finally:
        ajustes.set_property("gtk-font-name", fonte)
        Gtk.StyleContext.remove_provider_for_screen(tela, de_quem_usa)

    monitor = SimpleNamespace(get_workarea=lambda: SimpleNamespace(width=1366, height=736))
    falsa = SimpleNamespace(get_primary_monitor=lambda: monitor, get_monitor=lambda _n: None)
    assert jn.area_util(None, falsa) == (1366, 736)


def test_a_janela_que_sai_encerra_o_processo_web(monkeypatch):
    feito = []
    vista = SimpleNamespace(terminate_web_process=lambda: feito.append("encerrar"))
    monkeypatch.setattr(jn.Gtk, "main_quit", lambda: feito.append("sair"))
    monkeypatch.setattr(jn, "_PAGINAS_NO_AR", jn.weakref.WeakSet())
    for fechar, esperado in ((True, ["encerrar", "sair"]), (False, ["encerrar"])):
        feito.clear()
        tela = jn.JanelaDaAba.__new__(jn.JanelaDaAba)
        tela.__dict__.update(view=vista, _saindo=False, _fim_dito=True, _motivo_pedido=None)
        jn._PAGINAS_NO_AR.add(tela)
        if fechar:
            tela._ao_destruir(None)
        jn._encerrar_as_paginas()
        assert feito == esperado


def test_tres_fotos_seguidas_soltam_a_tela_e_a_pagina_e_a_morte_pedida_nao_recarrega(tmp_path):
    solto, mortas = tmp_path / "s.html", []
    solto.write_text("<p>solto</p>", encoding="utf-8")
    for n in range(3):
        foto = hv.FotoDoHtmlSolto(solto, str(tmp_path / "s.png"))
        foto.tela.view.connect("web-process-terminated", lambda *_a: mortas.append(1))
        Gtk.main()
        assert (foto.rc, len(mortas), foto.tela.mortes) == (0, n + 1, []), foto.motivo
        assert foto.tela in jn._PAGINAS_NO_AR
        assert foto.tela.janela not in Gtk.Window.list_toplevels()


@pytest.fixture
def na_janela():
    ajustes, telas = Gtk.Settings.get_default(), []
    nomes = ("gtk-enable-animations", "gtk-xft-dpi")
    antes = [(nome, ajustes.get_property(nome)) for nome in nomes]

    def esperar(chegou):
        fim = time.monotonic() + 30
        while not chegou and time.monotonic() < fim:
            _rodar(0.02)
        assert chegou
        return chegou.pop()

    def abrir(pagina, tamanho=None, oculta=True):
        chegou = []
        tela = jn.JanelaDaAba(arquivo=gerar.PASTA / pagina, titulo_esperado="", oculta=oculta, tamanho=tamanho,
                              ao_carregar=lambda: chegou.append(1))
        telas.append(tela)
        esperar(chegou)

        def ir(outra):
            tela.view.load_uri((gerar.PASTA / outra).as_uri())
            esperar(chegou)

        def ler(roteiro):
            lido = []
            tela.ponte.perguntar(f"JSON.stringify({roteiro})", lambda texto, _erro: lido.append(texto))
            return json.loads(esperar(lido))

        return SimpleNamespace(tela=tela, ir=ir, ler=ler)

    yield SimpleNamespace(abrir=abrir, ajustes=ajustes)
    for tela in telas:
        tela.encerrar_a_pagina()
        tela.janela.destroy()
    for nome, valor in antes:
        ajustes.set_property(nome, valor)


A_PASSAGEM_MAIS_LONGA = """(function(){
  document.body.insertAdjacentHTML('beforeend', '<button class="modo-auto"><i class="p"></i></button>');
  var mais = 0;
  document.querySelectorAll('*').forEach(function(e){ ['', '::before', '::after'].forEach(function(p){
    var c = getComputedStyle(e, p || null);
    (c.transitionDuration + ',' + c.transitionDelay).split(',').forEach(function(x){ mais = Math.max(mais, parseFloat(x)); });
  }); });
  return [matchMedia('(prefers-reduced-motion:reduce)').matches, mais, getComputedStyle(document.body).scrollBehavior];
})()"""

AS_COM_ANIMACAO = ("07-lancadores.html", "08-conexoes.html", "mapa-do-radio.html")


def test_toda_tela_troca_de_estado_na_hora_quando_o_sistema_pede_menos_movimento(na_janela):
    paginas = sorted({*gerar.PAGINAS.values(), *AS_COM_ANIMACAO})
    assert len(paginas) == 14
    aberta = na_janela.abrir(paginas[0])
    for calmo, quais in ((False, (gerar.BASE, *AS_COM_ANIMACAO)), (True, paginas)):
        na_janela.ajustes.set_property("gtk-enable-animations", not calmo)
        lido = {}
        for pagina in quais:
            aberta.ir(pagina)
            lido[pagina] = aberta.ler(A_PASSAGEM_MAIS_LONGA)
        assert [p for p, (pediu, mais, rola) in lido.items()
                if (pediu, mais <= 0.01, rola) != (calmo, calmo, "auto")] == []


AS_PECAS_QUE_SE_MEXEM = """(function(){
  document.body.insertAdjacentHTML('beforeend', '<div id="mod-janela"><b class="nj-tog ligado amarelo"><i class="pino">.</i></b>'
    + '<b class="est-amarelo"><i>.</i></b><b class="vivo"><svg></svg></b><b class="mj-acao em-curso">.</b><b class="mj-cores em-curso">.</b></div>');
  return document.getAnimations().map(function(a){ return a.animationName; }).filter(function(n){ return /^mj-/.test(n); }).sort();
})()"""


def test_a_luz_a_onda_e_o_pulso_da_experimental_param_quando_o_sistema_pede_menos_movimento(na_janela):
    aberta, lido = na_janela.abrir("07-lancadores.html"), []
    for calmo in (False, True):
        na_janela.ajustes.set_property("gtk-enable-animations", not calmo)
        aberta.ir("07-lancadores.html")
        lido.append(aberta.ler(AS_PECAS_QUE_SE_MEXEM))
    assert lido == [["mj-correr", "mj-piscar", "mj-piscar", "mj-pulso", "mj-pulso"], []]


O_QUE_ANDA_SEM_FIM = """(function(){
  var fora = [], partes = function(t){ return t.split(/,(?![^(]*\\))/).map(function(x){ return x.trim(); }); };
  (function ver(regras){ Array.prototype.forEach.call(regras, function(r){
    if(r.cssRules && r.cssRules.length) ver(r.cssRules);
    if(!r.style || !r.style.animationName) return;
    var voltas = partes(r.style.animationIterationCount), curvas = partes(r.style.animationTimingFunction);
    partes(r.style.animationName).forEach(function(n, i){
      if(voltas[i % voltas.length] === 'infinite' && !/^steps\\(/.test(curvas[i % curvas.length])) fora.push(n); });
  }); })(Array.prototype.concat.apply([], Array.prototype.map.call(document.styleSheets, function(f){
    return Array.prototype.slice.call(f.cssRules); })));
  document.getAnimations({subtree: true}).forEach(function(a){
    if(a.playState === 'running' && a.effect.getTiming().iterations === Infinity
       && a.effect.getKeyframes().some(function(k){ return !/^steps\\(/.test(k.easing); })) fora.push(a.animationName || a.id); });
  return fora;
})()"""

CONTAR_OS_QUADROS = """(function(){ var pedir = window.requestAnimationFrame.bind(window);
  window.quadros = 0;
  window.requestAnimationFrame = function(f){ window.quadros++; return pedir(f); }; return true; })()"""


def test_com_a_mesa_parada_nenhuma_pagina_anima_sem_fim_nem_pede_quadro(na_janela):
    aberta, achado = na_janela.abrir(gerar.BASE), {}
    aberta.ler("""(function(){ var f = document.createElement('style'); f.textContent =
      '@media all{.x{animation:a 1s linear infinite}} .y{animation:b 1s,c 1s steps(4) infinite}'
      + '@keyframes a{to{opacity:0}} @keyframes d{to{opacity:.5}} body{animation:d 1s infinite}';
      document.head.appendChild(f); return 1; })()""")
    assert sorted(set(aberta.ler(O_QUE_ANDA_SEM_FIM))) == ["a", "d"]
    for pagina in sorted({*gerar.PAGINAS.values(), *AS_COM_ANIMACAO}):
        aberta.ir(pagina)
        aberta.ler(CONTAR_OS_QUADROS)
        _rodar(0.2)
        antes = aberta.ler("window.quadros")
        _rodar(0.2)
        achado[pagina] = (aberta.ler(O_QUE_ANDA_SEM_FIM), aberta.ler("window.quadros") - antes)
    assert len(achado) == 14
    assert {p: v for p, v in achado.items() if v != ([], 0)} == {}


SO_COM_MOVIMENTO = re.compile(
    r"@media\s*\(prefers-reduced-motion:\s*no-preference\)\s*\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}")


def test_animacao_nova_so_entra_onde_o_sistema_nao_pede_menos_movimento():
    solta = "@keyframes x{to{opacity:1}}"
    assert SO_COM_MOVIMENTO.sub("", "@media (prefers-reduced-motion:no-preference){a{b:c}" + solta + "}" + solta) == solta
    so_transicao = sorted({*gerar.PAGINAS.values()} - {*AS_COM_ANIMACAO})
    assert len(so_transicao) == 11
    assert [p for p in so_transicao if "@keyframes" in SO_COM_MOVIMENTO.sub(
        "", (gerar.PASTA / p).read_text(encoding="utf-8"))] == []


@pytest.fixture
def texto_do_sistema(na_janela, monkeypatch):
    monkeypatch.delenv("GDK_DPI_SCALE", raising=False)

    def pedir(ponto, escala=None):
        if escala is None:
            monkeypatch.delenv("GDK_DPI_SCALE", raising=False)
        else:
            monkeypatch.setenv("GDK_DPI_SCALE", escala)
        na_janela.ajustes.set_property("gtk-xft-dpi", 72 * 1024)
        na_janela.ajustes.set_property("gtk-xft-dpi", ponto * 1024)
        if ponto < 0:
            Gdk.Screen.get_default().set_resolution(-1)
        _rodar(0.3)
        return Gdk.Screen.get_default().get_resolution()

    yield pedir
    monkeypatch.undo()


A_VISTA_DA_PAGINA = """(function(){ var m = document.querySelector('.miolo');
  return [innerWidth >= 1212, innerHeight >= 809, m.scrollHeight <= m.clientHeight + 1, m.scrollWidth <= m.clientWidth + 1]; })()"""


def test_com_o_texto_grande_do_sistema_a_vista_mostra_o_desenho_inteiro(na_janela, texto_do_sistema):
    grande = (1515, 1012)
    assert texto_do_sistema(96) == 96
    normal, larga = na_janela.abrir(gerar.BASE), na_janela.abrir("08-conexoes.html", grande)
    assert (normal.tela.tamanho_aplicado, larga.tela.tamanho_aplicado) == (100, 100)
    for ponto, escala, resolucao, na_padrao, na_grande in (
            (120, None, 120, 80, 100), (96, None, 96, 100, 100), (96, "1.25", 120, 80, 100),
            (120, "1.25", 150, 64, 80), (-1, None, -1, 100, 100)):
        assert texto_do_sistema(ponto, escala) == resolucao
        assert (normal.tela.tamanho_aplicado, larga.tela.tamanho_aplicado) == (na_padrao, na_grande)
        for aberta in (normal, larga):
            assert aberta.ler(A_VISTA_DA_PAGINA) == [True] * 4, (ponto, escala)
        fator = resolucao / 96 if resolucao > 0 else 1
        lado = round(jn.TAMANHO_DO_GIRO_PX * na_padrao / 100 * fator)
        assert jn.GiroDaEspera._medida(SimpleNamespace(_view=normal.tela.view))[0] == lado
    Gdk.Screen.get_default().set_resolution(120)
    assert normal.tela.tamanho_aplicado == 80
    normal.tela.janela.destroy()
    texto_do_sistema(96)
    assert (normal.tela.tamanho_aplicado, larga.tela.tamanho_aplicado) == (80, 100)


def test_a_janela_nasce_maior_com_o_texto_grande_e_ainda_dentro_da_tela(texto_do_sistema):
    assert texto_do_sistema(120) == 120
    folgada = _janela_na_tela((1920, 1200))
    assert folgada["vista"] == folgada["pedida"] == (1515, 1012 + folgada["barra"])
    assert folgada["piso"] == (758, 505 + folgada["barra"])
    justa = _janela_na_tela((1366, 736))
    assert justa["vista"] == justa["pedida"] == (1366, 736 - justa["barra"])


def test_o_texto_grande_ligado_com_a_janela_no_menor_tamanho_a_faz_crescer(na_janela, texto_do_sistema, monkeypatch):
    monkeypatch.setattr(jn, "janela_proibida_na_tela", lambda: False)
    assert texto_do_sistema(96) == 96
    aberta = na_janela.abrir(gerar.BASE, (606, 404), oculta=False)
    assert (aberta.tela.vista()[0], aberta.tela.tamanho_aplicado) == (606, 50)
    for ponto, largura in ((120, 758), (96, 606)):
        assert texto_do_sistema(ponto) == ponto
        assert aberta.tela.janela.get_size_request()[0] == largura
        assert aberta.tela.janela.get_allocated_width() >= largura


def test_o_recorte_da_foto_segue_o_texto_grande_do_sistema(texto_do_sistema, tmp_path):
    solto, foto = tmp_path / "s.html", tmp_path / "s.png"
    solto.write_text("<body style='margin:0;background:#000'><p id='x' style='position:absolute;left:400px;top:200px;"
                     "margin:0;width:200px;height:100px;background:rgb(200,40,120)'></p>", encoding="utf-8")
    assert texto_do_sistema(120) == 120
    tirada = hv.FotoDoHtmlSolto(solto, str(foto), seletor="#x", vista=(1515, 1012))
    Gtk.main()
    assert tirada.rc == 0, tirada.motivo
    lida, r = GdkPixbuf.Pixbuf.new_from_file(str(foto)), hv.RESPIRO_DA_FOTO_PX
    assert (lida.get_width(), lida.get_height()) == (round((200 + 2 * r) * 1.25), round((100 + 2 * r) * 1.25))
    meio = lida.get_height() // 2 * lida.get_rowstride() + lida.get_width() // 2 * lida.get_n_channels()
    assert tuple(lida.get_pixels()[meio:][:3]) == CENARIO
