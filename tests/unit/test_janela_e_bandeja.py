from __future__ import annotations

import asyncio
import hashlib
import io
import os
import pwd
import re
import socket
import sys
import tarfile
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tests.conftest import exigir_gi_real

exigir_gi_real("importa o `interface.hefesto_vivo` e a bandeja, que carregam o GTK")

from hefesto_dualsense4unix.app import ipc_bridge, tray
from hefesto_dualsense4unix.app.actions import atualizador as at
from hefesto_dualsense4unix.app.actions import home_actions as ha
from hefesto_dualsense4unix.app.actions import pecas_do_atualizador as pa
from hefesto_dualsense4unix.app.actions import recarga_do_install as recarga
from hefesto_dualsense4unix.app.actions import versao_ao_abrir as va
from hefesto_dualsense4unix.app.arranque import de_outro_confinamento
from hefesto_dualsense4unix.core import ativacao_de_botao as ab
from hefesto_dualsense4unix.core import escritor_cru as ec
from hefesto_dualsense4unix.core import modos
from hefesto_dualsense4unix.integrations import cor_do_plastico as cp
from hefesto_dualsense4unix.integrations import desktop_notifications as dn
from hefesto_dualsense4unix.integrations import mapa_das_portas, ondas_de_som, tela_do_jogo
from hefesto_dualsense4unix.integrations import proton_pin as pp
from hefesto_dualsense4unix.integrations import registro_da_instalacao as rdi
from hefesto_dualsense4unix.integrations.censo_do_barramento import Aparelho, Barramento, Censo
from hefesto_dualsense4unix.interface import abrir, gerar, mesa_viva
from hefesto_dualsense4unix.interface import controle_vivo as cv
from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from hefesto_dualsense4unix.interface import frases_banidas
from hefesto_dualsense4unix.interface import hefesto_vivo as hv
from hefesto_dualsense4unix.interface import janela as jn
from gi.repository import Gtk  # isort: skip
from hefesto_dualsense4unix.interface import regua_do_mockup as regua
from hefesto_dualsense4unix.interface.pacotes import a05_vibracao as a05
from hefesto_dualsense4unix.interface.pacotes import GESTOS_QUE_MEXEM
from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as a07
from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08
from hefesto_dualsense4unix.interface.pacotes import a09_sistema as a09
from hefesto_dualsense4unix.interface.pacotes import em_fundo
from hefesto_dualsense4unix.interface.pacotes import nome_do_jogador as nj
from hefesto_dualsense4unix.interface.pacotes import primeiros_passos as passos
from hefesto_dualsense4unix.mods import porta as modulo_da_porta
from hefesto_dualsense4unix.utils import maquina
from hefesto_dualsense4unix.utils.maquina import FaceDeclarada, MapaDaMesa, PortaDeclarada
from tests.unit.apoio_a_coluna_agora_e_o_parar_tudo_vem_do_servico import (  # noqa: F401
    P1,
    P2,
    _Extensao,
    _porta_do_ao_vivo,
    _Relogio,
    curto,
)
from tests.unit.test_aba07_lancadores import ctx, lar  # noqa: F401
from tests.unit.test_extensoes import _PonteE4 as _Ponte, janela  # noqa: F401

TRANSPORTES = ("usb", "bt")
JOGADORES = (1, 2, 3, 4)
MODOS = (modos.NO_SERVICO_DUALSENSE, modos.NO_SERVICO_XBOX, modos.NO_SERVICO_NAVEGACAO)
HOSTIL = 'x"><img src=x onerror=alert(1)>'


class _PonteQueAnota:
    def __init__(self) -> None:
        self.chamadas: list[tuple[str, tuple[Any, ...]]] = []

    def rumble_stop(self, uniq: str | None = None) -> bool:
        self.chamadas.append(("rumble_stop", (uniq,)))
        return True

    def rumble_passthrough(self, enabled: bool = True, uniq: str | None = None) -> bool:
        self.chamadas.append(("rumble_passthrough", (enabled, uniq)))
        return True

    def haptica_testar(self, uniq: str, ligado: bool) -> tuple[bool, dict[str, Any] | None]:
        self.chamadas.append(("haptica_testar", (uniq, ligado)))
        return True, {"status": "ok"}


class _DaemonQueCai:
    def __init__(self, pasta: Path) -> None:
        self.caminho = str(pasta / "s")
        self.aceitas = 0
        self._srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._srv.bind(self.caminho)
        self._srv.listen(4)
        threading.Thread(target=self._aceitar, daemon=True).start()

    def _aceitar(self) -> None:
        import json

        while True:
            try:
                conn, _ = self._srv.accept()
            except OSError:
                return
            self.aceitas += 1
            with conn, conn.makefile("rb") as arq:
                linha = arq.readline()
                if linha:
                    pedido = json.loads(linha)
                    conn.sendall((json.dumps({"jsonrpc": "2.0", "id": pedido["id"],
                                              "result": {"ok": 1}}) + "\n").encode())

    def desligar(self) -> None:
        self._srv.close()


def _no_sysfs(pasta: Path, **arquivos: str) -> None:
    pasta.mkdir(parents=True)
    for nome, valor in arquivos.items():
        (pasta / nome).write_text(valor)


def test_o_leitor_da_tela_fecha_a_tag_no_sinal_certo() -> None:
    clique = '<a href="#" onclick="if (history.length > 1) {history.back()}">Cancelar</a>'
    assert frases_banidas.texto_visivel(clique).split() == ["Cancelar"]
    assert frases_banidas.texto_visivel("<a data-x='a > b' href=\"#\">Guardar</a>").split() == [
        "Guardar"]


def test_o_jogo_dispensado_cala_o_aviso_do_wrapper(monkeypatch: pytest.MonkeyPatch) -> None:
    sem_wrapper = {"gamepad_emulation": {"wrapper_used": False},
                   "window_detect_current_class": "steam_app_9921738"}
    monkeypatch.setattr(ha, "o_usuario_ja_respondeu_sobre", lambda _a: False)
    assert ha.aviso_do_wrapper(sem_wrapper) == ha.WRAPPER_MISSING_TEXT
    monkeypatch.setattr(ha, "o_usuario_ja_respondeu_sobre", lambda _a: True)
    assert ha.aviso_do_wrapper(sem_wrapper) is None


@pytest.mark.parametrize("flavor", ["xbox", "dualsense"])
def test_o_aparelho_uhid_e_um_dualsense_vivo_em_todo_modo(flavor: str) -> None:
    estado = {"gamepad_emulation": {"enabled": True, "flavor": flavor, "backend": "uhid"}}
    assert ha.mascara_viva(estado) == "dualsense"
    assert ha.mascara_do_aparelho(estado) == "dualsense"


def test_o_selo_do_pintor_casa_com_o_proprio_elemento() -> None:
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


def test_a_regua_le_o_vazio_como_travessao_e_o_atributo_vazio_como_vazio() -> None:
    assert regua._como_a_tela_escreveria("") == regua.TRAVESSAO
    assert regua._como_a_tela_escreveria(None) == regua.TRAVESSAO
    campo = regua._Campo(chave="desenho", dono="p1", alvo="atributo", valor="")
    assert regua._declarado_neste_elemento(campo, regua.TRAVESSAO) == ""


def test_a_montagem_da_aba_que_ficou_para_tras_nao_avisa() -> None:
    avisou, soltar = threading.Event(), threading.Event()
    montagem = em_fundo.Montagem(avisar=avisou.set)
    montagem.pedir("09-sistema.html", lambda: soltar.wait(5) and {"valor": 1})
    montagem.pedir("10-perfis.html", lambda: None)
    soltar.set()
    assert not avisou.wait(0.3)


def test_so_as_tres_copias_mais_novas_da_configuracao_ficam() -> None:
    from hefesto_dualsense4unix.utils.xdg_paths import config_dir, state_dir

    config_dir().mkdir(parents=True, exist_ok=True)
    (config_dir() / "gui_preferences.json").write_text("{}")
    feitas = [va.guardar_a_configuracao(f"{n:040x}") for n in range(5)]
    assert all(f is not None for f in feitas)
    pasta = state_dir() / va.PASTA_DAS_COPIAS
    ficaram = sorted(p.name for p in pasta.iterdir())
    assert len(ficaram) == va.COPIAS_GUARDADAS == 3
    assert ficaram == sorted(f.name for f in feitas if f)[-3:]
    assert (pasta / ficaram[-1] / "gui_preferences.json").read_text() == "{}"


def test_cada_marco_da_abertura_se_anota_uma_vez() -> None:
    piloto = SimpleNamespace(_abertura={})
    hv._marcar_a_abertura(piloto, "estado")
    primeiro = piloto._abertura["estado"]
    hv._marcar_a_abertura(piloto, "estado")
    hv._marcar_a_abertura(piloto, "")
    assert piloto._abertura == {"estado": primeiro}
    hv._marcar_a_abertura(SimpleNamespace(), "estado")


def test_o_servico_mudo_diz_que_demorou_e_o_parado_diz_desligado() -> None:
    ipc_bridge._O_DESFECHO_DO_FIO.estado = ipc_bridge.MUDO
    erro = ipc_bridge.erro_sem_resposta()
    assert isinstance(erro, ipc_bridge.ServicoDemorouError)
    assert str(erro) == ipc_bridge.FRASE_DO_SERVICO_QUE_DEMOROU
    outro: list[str] = []
    fio = threading.Thread(target=lambda: outro.append(ipc_bridge.desfecho_da_ultima_chamada()))
    fio.start()
    fio.join()
    assert outro == [ipc_bridge.ATENDEU]
    ipc_bridge._O_DESFECHO_DO_FIO.estado = ipc_bridge.PARADO
    assert str(ipc_bridge.erro_sem_resposta()) == ipc_bridge.FRASE_DO_SERVICO_PARADO
    ipc_bridge._O_DESFECHO_DO_FIO.estado = ipc_bridge.ATENDEU


def test_as_paginas_se_geram_quando_faltam_ou_quando_a_fonte_mudou(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    feitas: list[Path] = []
    monkeypatch.setattr(gerar, "gerar", feitas.append)
    for nome in gerar.PAGINAS.values():
        (tmp_path / nome).write_text("x")
    assert gerar.garantir(tmp_path, em_dia=True) is False
    os.utime(tmp_path / gerar.BASE, (1, 1))
    assert gerar.garantir(tmp_path) is False
    assert gerar.garantir(tmp_path, em_dia=True) is True
    assert feitas == [tmp_path]


def test_a_janela_da_troca_nasce_na_tela_e_na_aba_pedida(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bandeja = recarga.bandeja
    pasta = tmp_path / "bin"
    pasta.mkdir()
    (pasta / bandeja.LANCADOR_DO_PAINEL).write_text("#!/bin/sh\n")
    (pasta / bandeja.LANCADOR_DO_PAINEL).chmod(0o755)
    monkeypatch.setenv("PATH", str(pasta))
    abertas: list[tuple[list[str], dict[str, str]]] = []
    assert recarga.abrir_a_janela({"WAYLAND_DISPLAY": "w"}, "04-iluminacao.html",
                                  abrir=lambda argv, env, **_k: abertas.append((argv, env))
                                  ) == "janela: fechada e reaberta"
    (argv, env), = abertas
    assert argv[1:] == ["--abre", "04-iluminacao.html"]
    assert env["HEFESTO_NA_TELA"] == "1" and env["WAYLAND_DISPLAY"] == "w"


def test_o_lancador_que_nao_executa_nao_se_confunde_com_o_ausente(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bandeja = recarga.bandeja
    lancador = tmp_path / bandeja.LANCADOR_DO_PAINEL
    lancador.write_text("HEFESTO_NA_TELA=1 true\n")
    lancador.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))

    def recusa(*_a: object, **_k: object) -> None:
        raise OSError(8, "Exec format error")

    frase = recarga.abrir_a_janela({}, "", abrir=recusa)
    assert frase == "janela: fechada, e o lançador não abriu (Exec format error)"
    monkeypatch.setenv("PATH", str(tmp_path / "vazio"))
    monkeypatch.setenv("HOME", str(tmp_path / "lar"))
    assert "não achei o lançador" in recarga.abrir_a_janela({}, "", abrir=recusa)
    ditos: list[str] = []
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setattr(bandeja.console, "print", lambda texto, *_a, **_k: ditos.append(texto))
    bandeja.abrir_o_painel()
    assert ditos and "não abriu" in ditos[0]


def test_o_install_sem_janela_aberta_diz_e_nao_abre_nenhuma(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(recarga, "janelas_abertas", lambda: [])
    monkeypatch.setattr(recarga.bandeja, "bandejas_da_sessao", lambda: [])
    abertas: list[str] = []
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
def test_a_palavra_curta_da_recusa_diz_o_que_nao_aconteceu(frase: str, palavra: str) -> None:
    assert exp.recusa_curta(frase) == palavra
    assert f">{palavra}</span>" in exp.nota_curta(frase)


def test_os_descartados_chegam_com_o_rotulo_da_secao(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.app.actions.config import secao_mesa, secao_orcamento

    monkeypatch.setattr(ipc_bridge, "_safe_call", lambda *a, **k: (
        True, {"ok": True, "descartados": ["mesa", "orcamento"]}))
    assert ipc_bridge.machine_declare_detalhado({"mesa": {"linha_de_visada": "livre"}}) == (
        True, None, (secao_mesa.TITULO, secao_orcamento.TITULO))


@pytest.mark.parametrize("jogador", JOGADORES)
def test_o_nome_livre_se_escreve_como_texto_na_conexoes(jogador: int) -> None:
    c = {"nome": HOSTIL, "via": "USB", "jogador": jogador, "uniq": f"aa:bb:cc:00:00:0{jogador}"}
    for saida in (a08.rotulo_curto_do_controle(c), a08.rotulo_do_controle(c)):
        assert "<img" not in saida, saida


def test_a_extensao_que_o_servico_roda_e_do_produto(monkeypatch: pytest.MonkeyPatch) -> None:
    ambientes = {7: b"PATH=/usr/bin\0HEFESTO_MOD_ID=toque\0", 8: b"PATH=/usr/bin\0"}
    monkeypatch.setattr(ec, "_ler_do_proc", lambda pid, _nome: ambientes[pid])
    assert ec._e_extensao(7) is True and ec._e_extensao(8) is False


def test_fechar_a_janela_por_erro_devolve_o_controle_em_teste(
        monkeypatch: pytest.MonkeyPatch) -> None:
    a05.parar_o_teste()
    ponte = _PonteQueAnota()
    monkeypatch.setattr(hv, "ponte", ponte)
    a05._EM_TESTE.add("aa:bb:cc:00:00:01")
    try:
        with pytest.raises(RuntimeError), hv._o_processo_da_janela():
            raise RuntimeError("a janela caiu")
    finally:
        a05.parar_o_teste()
    assert ("rumble_passthrough", (True, "aa:bb:cc:00:00:01")) in ponte.chamadas


def test_o_canal_do_estado_reconecta_uma_vez_quando_o_daemon_reinicia(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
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


def test_as_edicoes_do_ghost_e_do_astro_bot_se_reconhecem() -> None:
    for gravado in ("Ghost of Yōtei Limited Edition", "ghost of yotei limited edition"):
        achada = cp.cor_do_nome(gravado)
        assert achada is not None and achada.codigo == "Z7"
    cor = cp.cor_do_codigo("ZC")
    assert cor is not None and cor.nome == "Astro Bot Joyful Limited Edition"


def test_a_janela_so_avisa_quando_a_parada_muda() -> None:
    avisos: list[bool] = []
    vista = hv.AVistaDaJanela(mudou=lambda: avisos.append(vista.parada))
    vista.focou(True)
    vista.focou(True)
    vista.pagina(False)
    vista.pagina(True)
    vista.focou(False)
    assert avisos == [False, True]


def _controle_da_mesa(uniq: str, numero: int, via: str) -> dict[str, Any]:
    return {"uniq": uniq, "connected": True, "player_slot": numero, "transport": via}


AZUL, ROXO, VERMELHO, BRANCO = (f"aa:bb:cc:00:00:0{n}" for n in (1, 2, 3, 4))


def test_sem_foco_a_mesa_que_muda_chega_a_gestao_com_o_numero_do_servico(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hv, "SEGUNDOS_DA_MESA_SEM_FOCO", 0.02)
    sem_o_roxo = {"controllers": [_controle_da_mesa(AZUL, 1, "usb"),
                                  _controle_da_mesa(VERMELHO, 2, "usb"),
                                  _controle_da_mesa(BRANCO, 3, "bt")]}
    de_volta = {"controllers": [_controle_da_mesa(VERMELHO, 3, "usb"),
                                _controle_da_mesa(AZUL, 1, "usb"),
                                _controle_da_mesa(ROXO, 2, "bt"),
                                _controle_da_mesa(BRANCO, 4, "bt")]}
    agora = [sem_o_roxo]
    leituras = [0]
    avisos: list[int] = []

    def ler() -> dict[str, Any]:
        leituras[0] += 1
        return {**agora[0], "inputs": leituras[0]}

    leitor = hv.LeitorDoEstado(ler, intervalo=0.01, declarar_foco=lambda _a: {},
                               avisar=lambda: avisos.append(1))
    leitor.comecar()
    try:
        _esperar(lambda: leitor.ultimo()[0] is not None)
        leitor.pausar()
        antes = leituras[0]
        _esperar(lambda: leituras[0] >= antes + 2)
        parado, antes = leitor.ultimo()[2], leituras[0]
        _esperar(lambda: leituras[0] >= antes + 4)
        assert leitor.ultimo()[2] == parado, \
            "sem foco, a leitura que não muda a mesa não repinta a janela"
        agora[0] = de_volta
        _esperar(lambda: leitor.ultimo()[2] != parado)
        st = leitor.ultimo()[0]
    finally:
        leitor.parar(esperar_s=1.0)
    mesa = mesa_viva.mesa_do_estado(st, {})
    assert {m["uniq"]: (m["pref"], m["jogador"]) for m in mesa} == {
        AZUL: ("p1", 1), ROXO: ("p2", 2), VERMELHO: ("p3", 3), BRANCO: ("p4", 4)}, \
        "o cartão de cada controle tem o número do serviço, e nenhum lugar fica vazio"
    assert avisos, "a mesa nova avisa a janela parada"


def _esperar(condicao: Any, teto_s: float = 3.0) -> None:
    import time

    fim = time.monotonic() + teto_s
    while not condicao():
        assert time.monotonic() < fim, "o leitor não chegou lá a tempo"
        time.sleep(0.005)


@pytest.mark.parametrize("muda", ["ponte", "bateria", "carga"])
def test_sem_foco_a_ponte_e_a_bateria_que_mudam_chegam_a_janela(
        monkeypatch: pytest.MonkeyPatch, muda: str) -> None:
    monkeypatch.setattr(hv, "SEGUNDOS_DA_MESA_SEM_FOCO", 0.02)
    branco = {**_controle_da_mesa(BRANCO, 4, "bt"), "battery_pct": 90,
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
    agora = [antes]
    leituras = [0]

    def ler() -> dict[str, Any]:
        leituras[0] += 1
        return {**agora[0], "inputs": leituras[0]}

    leitor = hv.LeitorDoEstado(ler, intervalo=0.01, declarar_foco=lambda _a: {})
    leitor.comecar()
    try:
        _esperar(lambda: leitor.ultimo()[0] is not None)
        leitor.pausar()
        inicio = leituras[0]
        _esperar(lambda: leituras[0] >= inicio + 3)
        parado = leitor.ultimo()[2]
        agora[0] = depois
        _esperar(lambda: leitor.ultimo()[2] != parado)
    finally:
        leitor.parar(esperar_s=1.0)
    assert leitor.ultimo()[0]["controllers"][0] == depois["controllers"][0]
    assert leitor.ultimo()[0]["radio_governador"] == depois["radio_governador"], \
        "sem foco, a vaga do som que sobe e a bateria que muda chegam à janela parada"


@pytest.mark.parametrize("mudou", [True, False])
def test_a_janela_parada_repinta_so_quando_a_mesa_muda(mudou: bool) -> None:
    armados: list[int] = []
    piloto = hv.Piloto.__new__(hv.Piloto)
    piloto.pronto, piloto._escondida, piloto.args = True, True, SimpleNamespace()
    piloto._repouso_pintado, piloto._tiques_em_repouso = True, hv.TIQUES_ATE_O_REPOUSO
    piloto._tique_armado, piloto._geracao_vista = False, 4
    piloto._estado_vivo = SimpleNamespace(ultimo=lambda: ({}, None, 5 if mudou else 4))
    piloto._agendar_o_tique = lambda ms, fn: armados.append(ms)
    piloto._pintura_no_ar, piloto._pulados_por_voo = True, 0
    assert piloto._tique() is mudou
    assert bool(armados) is mudou and piloto._repouso_pintado is not mudou


def test_quem_oferece_o_exe_no_linux_nao_conta_como_nativo() -> None:
    lancamentos = {"0": {"executable": "Outro.exe", "config": {"oslist": "windows"}},
                   "1": {"executable": "Outro", "config": {"oslist": "linux"}},
                   "2": {"executable": "Comum"}}
    assert pp._executaveis_no_linux({"appinfo": {"config": {"launch": lancamentos}}}) == (
        "Outro", "Comum")


@pytest.mark.parametrize("jogador", JOGADORES)
def test_o_nome_gravado_na_maquina_vence_o_do_bluetooth(
        jogador: int, monkeypatch: pytest.MonkeyPatch) -> None:
    endereco = f"aa:bb:cc:00:00:0{jogador}"
    monkeypatch.setattr(nj, "_DA_MAQUINA", None)
    assert maquina.gravar_o_nome_do_controle(endereco, "Ana")
    antigo = SimpleNamespace(nome="Antigo", endereco=endereco.upper(), conectado=True,
                             icone="input-gaming", classe=None, modalias="")
    assert nj.nomes_dos_aparelhos((antigo,)) == {nj.mac(endereco): "Ana"}


def test_o_aviso_dito_uma_vez_nao_se_repete(monkeypatch: pytest.MonkeyPatch) -> None:
    from jeepney import MessageType
    from jeepney.io import blocking

    class _Conexao:
        def send_and_get_reply(self, _msg: Any, timeout: float = 0) -> Any:
            return SimpleNamespace(header=SimpleNamespace(
                message_type=MessageType.method_return), body=(1,))

        def close(self) -> None:
            pass

    monkeypatch.setenv(dn.AVISO_DE_VERDADE_NA_SUITE, "1")
    monkeypatch.setattr(blocking, "open_dbus_connection", lambda **_k: _Conexao())
    monkeypatch.setattr(dn.barramento_do_sistema, "sessao_de_pe", lambda *_a: True)
    dn.reset_once_cache()
    try:
        assert dn.notify("a", once_key="x") is True
        assert dn.notify("a", once_key="x") is False
    finally:
        dn.reset_once_cache()


def test_a_fila_nao_conta_a_bateria_do_controle_como_a_do_pc(tmp_path: Path) -> None:
    _no_sysfs(tmp_path / "ps-controller-battery-aa", scope="Device", type="Battery",
              status="Discharging", capacity="5")
    assert at.falta_energia(tmp_path) == ""
    _no_sysfs(tmp_path / "BAT0", type="Battery", status="Discharging", capacity="20")
    assert at.falta_energia(tmp_path) == "ligue na tomada: a bateria está em 20%"


def test_sem_display_nenhum_a_bandeja_pergunta(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tray, "Gdk", SimpleNamespace(
        Display=SimpleNamespace(get_default=lambda: None)))
    assert tray.AppTray._ha_tela_para_perguntar() is True


def _bandeja(**k: Any) -> tray.AppTray:
    return tray.AppTray(on_show_window=lambda: None, on_quit=lambda: None,
                        on_list_profiles=lambda: [], on_switch_profile=lambda _n: True, **k)


def test_a_bandeja_que_pinta_o_modo_nao_pede_a_troca() -> None:
    pedidos: list[Any] = []
    bandeja = _bandeja(on_set_modo=pedidos.append)
    bandeja._chamar_sem_cair = pedidos.append  # type: ignore[method-assign]
    bandeja._pintando_o_modo = True
    bandeja._ao_escolher_o_modo(SimpleNamespace(get_active=lambda: True), True)
    assert pedidos == []


def test_sem_resposta_do_dbus_a_bandeja_nao_avisa(monkeypatch: pytest.MonkeyPatch) -> None:
    avisos: list[str] = []
    monkeypatch.setattr(tray, "statusnotifierwatcher_available", lambda: None)
    monkeypatch.setattr(tray, "_bandeja_xembed_de_pe", lambda: False)
    monkeypatch.setattr(tray.AppTray, "_maybe_notify_tray_missing",
                        staticmethod(lambda: avisos.append("aviso")))
    bandeja = _bandeja(on_sem_hospedeiro=lambda: avisos.append("sem"))
    assert bandeja._probe_watcher_with_retries(tray._WATCHER_PROBE_RETRIES - 1) is False
    assert avisos == []


def test_a_escolha_da_tela_nao_conta_o_writeback(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for nome, estado in (("card0-HDMI-A-1", "disconnected"), ("card0-DP-2", "unknown"),
                         ("card0-eDP-1", "connected"), ("card0-Writeback-1", "unknown"),
                         ("card1-HDMI-A-1", "connected")):
        _no_sysfs(tmp_path / nome, status=estado)
    monkeypatch.setattr(tela_do_jogo, "RAIZ_DRM", tmp_path)
    assert tela_do_jogo.conectores() == {"DP-2": True, "HDMI-A-1": True, "eDP-1": True}


def test_os_perfis_do_disco_se_conferem_uma_vez_por_assinatura(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.profiles import sanidade

    perguntas: list[int] = []
    monkeypatch.setattr(sanidade, "verificar_perfis_do_disco", lambda: perguntas.append(1) or [])
    monkeypatch.setattr(a09, "_PERFIS", {})
    assert a09.linhas_dos_perfis() == [] and a09.linhas_dos_perfis() == []
    assert perguntas == [1]


def test_o_recorte_da_foto_nao_sai_da_pagina() -> None:
    r = hv.RESPIRO_DA_FOTO_PX
    assert hv.recorte_da_foto({"x0": 4, "y0": 0, "x1": 50, "y1": 10}, 1.0, 1212, 809) == (
        0, 0, 46 + 2 * r, 10 + 2 * r)


@pytest.mark.parametrize(("pedido", "forma"), [
    ("salvar", "gesto"), ("salvar@p2", "gesto@linha"), ("salvar@p2=1", "gesto@linha=valor")])
def test_a_prova_clique_diz_a_forma_do_endereco(pedido: str, forma: str) -> None:
    assert hv._forma_do_endereco(pedido) == forma


def test_a_prova_clique_diz_o_alvo_escondido(capsys: pytest.CaptureFixture[str]) -> None:
    alvos: list[hv.AlvoSemElemento] = []
    pendentes = ["seletor", "salvar"]
    for nome, resposta in (("seletor", hv.ACHEI_ESCONDIDO), ("salvar", "achou")):
        hv._a_resposta_do_clique(alvos, pendentes, "01-jogar.html", nome, resposta, None)
    assert capsys.readouterr().out.splitlines() == [
        "[prova] o alvo «seletor» está escondido em 01-jogar.html: o clique foi sem ninguém o ver"]
    assert alvos == [] and pendentes == [] and f"'{hv.ACHEI_ESCONDIDO}'" in hv.SELETOR


def test_a_linha_que_ja_tem_hora_nao_ganha_outra() -> None:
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


def test_o_modulo_do_proprio_snap_nao_e_de_outro_confinamento(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SNAP", "/snap/hefesto/3")
    assert de_outro_confinamento("/snap/hefesto/3/lib/x.so") is False
    monkeypatch.delenv("SNAP")
    assert de_outro_confinamento("/snap/hefesto/3/lib/x.so") is True
    assert de_outro_confinamento("/usr/lib/x.so") is False


def test_a_velocidade_dita_so_vale_na_entrada_vazia(monkeypatch: pytest.MonkeyPatch) -> None:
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


def test_os_primeiros_passos_voltam_so_no_boot_do_reinicio_pendente(tmp_path: Path) -> None:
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


def test_o_desenho_acende_so_o_que_a_extensao_escreveu_no_controle_escolhido() -> None:
    estado = {"ligado": True, "limiar": 4, "ao_vivo": {
        "controles": [{"jogador": 1, "cor": "Starlight Blue"}, {"jogador": 2, "cor": "White"}],
        "escritas": [{"canal": "gatilho", "controle": 0, "ha_ms": 300},
                     {"canal": "luz", "controle": 1, "ha_ms": 200},
                     {"canal": "som", "controle": 0, "ha_ms": 1900}]}}
    assert cv.vivo_de(estado, None, [1, 3, 6]).acesos == frozenset({"gatilho"})
    assert cv.vivo_de(estado, 1, [1, 3, 6]).acesos == frozenset({"luz"})


@pytest.mark.parametrize(("ritmo", "tempos"), [
    ("gravado", [0.0, 0.2, 0.5]), ("rapido", [0.0, 0.1, 0.25]), ("devagar", [0.0, 0.4, 1.0])])
def test_o_botao_toca_a_sequencia_no_ritmo_e_com_intervalo_minimo(
        ritmo: str, tempos: list[float]) -> None:
    passos_ = [{"botao": "cross", "ms": 200}, {"botao": "circle", "ms": 300},
               {"botao": "square", "ms": 0}]
    tocada = ab.pronta_para_tocar({"passos": passos_, "ritmo": ritmo})
    assert [t for _b, t in tocada.passos] == pytest.approx(tempos)
    curta = ab.pronta_para_tocar({"passos": [{"botao": "cross", "ms": 1},
                                             {"botao": "circle", "ms": 0}]})
    assert curta.passos[1][1] == pytest.approx(ab.INTERVALO_MINIMO_S)


def test_o_reinicio_pronto_fica_gravado() -> None:
    andamento = at._Andamento([], {}, {})
    at._rodar_o_servico(andamento, lambda: True, lambda: True)
    assert at._ler_json(at._estado() / at.ARQUIVO_DO_ANDAMENTO)["reinicio"]["selo"] == at.PRONTA


def test_a_versao_se_compara_por_partes() -> None:
    assert at.ordem("5.9") < at.ordem("5.10")
    assert at.ordem("11-7") < at.ordem("11-12")
    assert at.Versoes("5.9", "5.10").tem_nova()
    assert not at.Versoes("5.10", "5.9").tem_nova()


def test_o_teto_do_mods_acao_cobre_o_prazo_da_resposta_lido_da_porta(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(modulo_da_porta, "PRAZO_DA_RESPOSTA_S", 3.0)
    assert ipc_bridge.teto("mods.acao") == 3.0 + ipc_bridge.FOLGA_DA_RESPOSTA_DA_EXTENSAO_S
    assert ipc_bridge.teto("mods.agora") == ipc_bridge.TETO_PADRAO_S


@pytest.fixture
def casa(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    lar = tmp_path / "casa"
    for var, sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_STATE_HOME", ".local/state"),
                     ("XDG_CACHE_HOME", ".cache"), ("XDG_DATA_HOME", ".local/share"),
                     ("XDG_RUNTIME_DIR", "run")):
        (lar / sub).mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(var, str(lar / sub))
    monkeypatch.setenv("HOME", str(lar))
    return lar


class _RespostaDaRede(io.BytesIO):
    def __init__(self, dado: bytes) -> None:
        super().__init__(dado)
        self.headers = {"Content-Length": str(len(dado))}

    def __enter__(self) -> _RespostaDaRede:
        return self

    def __exit__(self, *_a: object) -> None:
        self.close()


def test_o_download_so_fica_com_a_soma_publicada(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dado = b"x" * 300_000
    monkeypatch.setattr(pa.urllib.request, "urlopen", lambda *_a, **_k: _RespostaDaRede(dado))
    destino = tmp_path / "m.tar.gz"
    pa._baixar("https://exemplo.invalid/m", destino, at.Passo(), hashlib.sha256(dado).hexdigest())
    assert destino.read_bytes() == dado
    destino.unlink()
    with pytest.raises(at.EtapaFalhouError, match="sha256"):
        pa._baixar("https://exemplo.invalid/m", destino, at.Passo(), "0" * 64)
    assert not destino.exists() and not list(tmp_path.glob("*.hefesto-download"))


def test_o_ativo_sem_soma_publicada_nao_se_baixa() -> None:
    release = {"assets": [{"name": "MangoHud-0.8.5.tar.gz", "browser_download_url": "u"}]}
    with pytest.raises(at.EtapaFalhouError):
        pa._ativo(release, pa._e_o_binario_do_mangohud)
    release["assets"][0]["digest"] = "sha256:" + "b" * 64
    assert pa._ativo(release, pa._e_o_binario_do_mangohud) == (
        "MangoHud-0.8.5.tar.gz", "u", "b" * 64)


def _tar_do_umu(caminho: Path, *, fora: bool = False, elo: str = "umu-run",
                tipo: bytes = tarfile.SYMTYPE) -> Path:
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
def test_o_umu_recusa_o_pacote_que_aponta_para_fora(
        casa: Path, tmp_path: Path, fora: bool, elo: str, tipo: bytes) -> None:
    dados = {"tar": str(_tar_do_umu(tmp_path / "mau.tar", fora=fora, elo=elo, tipo=tipo)),
             "tag": "9.9"}
    with pytest.raises(at.EtapaFalhouError, match="de fora"):
        pa._instalar_o_umu(at.Passo(), dados)
    assert not (casa / "fora").exists() and not (pa._pasta_do_umu() / "9.9").exists()


def test_o_umu_de_fora_do_hefesto_nao_se_troca(casa: Path, tmp_path: Path) -> None:
    alheio = casa / ".local" / "bin" / "umu-run"
    alheio.parent.mkdir(parents=True)
    alheio.write_text("#!/bin/sh\n", encoding="utf-8")
    dados = {"tar": str(_tar_do_umu(tmp_path / "u.tar")), "tag": "1.4.4"}
    dados.update(pa._instalar_o_umu(at.Passo(), dados))
    with pytest.raises(at.EtapaFalhouError, match="não é do Hefesto"):
        pa._aplicar_o_umu(at.Passo(), dados)
    assert not alheio.is_symlink()


def test_o_ajudante_vai_por_sudo_que_nunca_pede_senha(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ajudante = tmp_path / "atualizador-raiz"
    ajudante.touch()
    monkeypatch.setattr(pa, "AJUDANTE", ajudante)
    chamados: list[list[str]] = []
    monkeypatch.setattr(pa, "_comando", lambda argv, **_k: chamados.append(list(argv)) or (0, "ok"))
    pa._raiz("apt-baixar", "nvidia")
    assert chamados == [["sudo", "-n", str(ajudante), "apt-baixar", "nvidia"]]


def _peca(feito: list[str], ident: str, falha_em: str = "") -> at.Peca:
    def etapa(nome: str) -> Any:
        def fazer(_passo: at.Passo, _dados: dict[str, Any]) -> dict[str, Any]:
            feito.append(f"{ident}:{nome}")
            if nome == falha_em:
                raise at.EtapaFalhouError(f"{ident} quebrou no {nome}")
            return {nome: True}
        return fazer

    return at.Peca(ident, ident.upper(), "dica", "todos", lambda rede: at.Versoes("1.0", "1.1" if rede else None),
                   etapa("baixar"), etapa("instalar"), etapa("aplicar"), None)


def _rodar_a_fila(lista: list[at.Peca], **k: Any) -> tuple[int, list[str]]:
    servico: list[str] = []
    at.conferir(rede=True, lista=lista)
    rc = at.rodar([p.id for p in lista], lista=lista, reiniciar=lambda: servico.append("reiniciar") or True,
                  reabrir=lambda: servico.append("reabrir") or True, steam_aberta=lambda: False,
                  dormir=k.pop("dormir", lambda _s: None), jogo_aberto=k.pop("jogo_aberto", lambda: False), **k)
    return rc, servico


def test_a_peca_que_falha_nao_para_as_outras_e_diz_o_porque(casa: Path) -> None:
    feito: list[str] = []
    rc, servico = _rodar_a_fila([_peca(feito, "a", falha_em="instalar"), _peca(feito, "b")])
    assert rc == 1 and "b:aplicar" in feito and "a:aplicar" not in feito
    a = at.ler_o_andamento()["pecas"][0]
    assert (a["selo"], a["motivo"]) == (at.FALHOU, "a quebrou no instalar")
    assert a["etapas"] == {"baixar": "feito", "instalar": "erro", "aplicar": ""}
    assert servico == ["reiniciar", "reabrir"]


def test_com_jogo_aberto_a_fila_espera_ele_fechar(casa: Path) -> None:
    feito: list[str] = []
    lista = [_peca(feito, "a")]
    rc, servico = _rodar_a_fila(lista, jogo_aberto=lambda: True, prazo_do_jogo_s=0.0)
    assert (rc, feito, servico) == (2, [], [])
    assert at.ler_o_andamento()["fase"] == at.PARADO
    tempo = [0.0]
    perguntas = iter([True, True])
    rc, _ = _rodar_a_fila(lista, jogo_aberto=lambda: next(perguntas, False), relogio=lambda: tempo[0],
                          dormir=lambda _s: tempo.__setitem__(0, tempo[0] + 5.0))
    assert rc == 0 and feito == ["a:baixar", "a:instalar", "a:aplicar"]


def _sequencia(botao: str, passos: list[dict[str, Any]]) -> Any:
    from hefesto_dualsense4unix.profiles.schema import ProfileAtivacaoConfig

    return ab.montar(ProfileAtivacaoConfig.model_validate({"sequencia": {botao: {"passos": passos}}}))


def _tocar(store: Any, uniq: str, quadros: int = 40) -> list[frozenset[str]]:
    return [ab.traduzir(store, uniq, frozenset({"l1"} if i < 3 else ()), 0, 0, 100.0 + i * 0.01)[0]
            for i in range(quadros)]


@pytest.mark.parametrize("jogador", JOGADORES)
def test_a_sequencia_sai_na_ordem_e_o_botao_que_dispara_nao_chega_ao_jogo(jogador: int) -> None:
    store = SimpleNamespace()
    ab.definir_ativo(store, _sequencia("l1", [{"botao": "cross", "ms": 80},
                                              {"botao": "circle", "ms": 120}, {"botao": "r1", "ms": 0}]))
    saida = _tocar(store, f"aabbcc00000{jogador}")
    ordem = [n for n in ("cross", "circle", "r1") if any(n in b for b in saida)]
    primeiro = {n: next(i for i, b in enumerate(saida) if n in b) for n in ordem}
    assert ordem == ["cross", "circle", "r1"] and primeiro["cross"] < primeiro["circle"] < primeiro["r1"], (
        "entrada.sequencia")
    assert all("l1" not in b for b in saida)


@pytest.mark.parametrize("dono", JOGADORES)
def test_a_sequencia_da_peca_vale_so_no_controle_dela(dono: int) -> None:
    perfil = _sequencia("l1", [{"botao": "cross", "ms": 0}])
    store = SimpleNamespace()
    ab.definir_ativo(store, perfil, {f"aabbcc00000{dono}": _sequencia("l1", [{"botao": "square", "ms": 0}])})
    for jogador in JOGADORES:
        tocou = frozenset().union(*_tocar(store, f"aabbcc00000{jogador}", 6))
        esperado = "square" if jogador == dono else "cross"
        assert esperado in tocou and ({"cross", "square"} - {esperado}).isdisjoint(tocou), (jogador, tocou)


@pytest.mark.parametrize("dono", JOGADORES)
def test_a_gravacao_ouve_so_o_controle_pedido(dono: int) -> None:
    store = SimpleNamespace()
    ab.gravar_iniciar(store, f"aabbcc00000{dono}", 10.0)
    for jogador in JOGADORES:
        if jogador != dono:
            assert ab.traduzir(store, f"aabbcc00000{jogador}", frozenset({"cross"}), 0, 0, 10.1)[0] == {"cross"}
    ab.traduzir(store, f"aabbcc00000{dono}", frozenset({"circle"}), 0, 0, 10.2)
    assert [p["botao"] for p in ab.gravar_parar(store)] == ["circle"]


def test_cada_escrita_leva_o_valor_que_foi_ao_controle(curto: Path) -> None:
    relogio = _Relogio()

    async def corrida() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        porta = await _porta_do_ao_vivo(curto, relogio, set(), ("escrever:vibracao", "escrever:leds"))
        ext = _Extensao(curto / "mods.sock")
        try:
            await asyncio.to_thread(ext.pedir, "mod.ola", {"ficha": "ficha"})
            for metodo, params in (
                    ("vibracao.set", {"uniq": P1, "fraco": 51, "forte": 255}),
                    ("gatilho.set", {"uniq": P1, "lado": "esquerdo", "modo": "Rigid", "params": [0, 255]}),
                    ("gatilho.set", {"uniq": P1, "lado": "direito", "modo": "Rigid", "params": [0, 40]}),
                    ("luz.set", {"uniq": P2, "rgb": [255, 140, 0], "brilho": 0.6}),
                    ("leds.set", {"uniq": P2, "mascara": 0b11000})):
                assert "result" in await asyncio.to_thread(ext.pedir, metodo, params), metodo
            escritas = porta.ao_vivo_de("exemplo")["escritas"]
            relogio.t += 3
            await asyncio.to_thread(ext.pedir, "gatilho.set", {
                "uniq": P1, "lado": "direito", "modo": "Rigid", "params": [0, 40]})
            return escritas, porta.ao_vivo_de("exemplo")["escritas"]
        finally:
            ext.fechar()
            await porta.parar()

    escritas, depois = asyncio.run(corrida())
    valores = {(e["canal"], e["controle"]): e.get("valor") for e in escritas}
    assert valores[("vibracao", 0)] == {"esquerdo": 1.0, "direito": 0.2}
    gatilho = valores[("gatilho", 0)]
    assert gatilho is not None and gatilho["l2"] > gatilho["r2"] > 0, gatilho
    assert valores[("luz", 1)] == {"cor": "#FF8C00", "brilho": 0.6}
    assert valores[("leds", 1)] == {"mascara": 0b11000}
    assert [set(e["valor"]) for e in depois if e["canal"] == "gatilho"] == [{"r2"}], \
        "o L2 escrito há mais que o aceso não volta junto com o R2"


SENTE_DO_MOLDE = (("canal_haptica", "Vibração fina", "haptica"), ("canal_motor", "Motores", "vibracao"),
                  ("canal_gatilho", "Gatilhos", "gatilho"), ("canal_luz", "Barra de luz", "luz"),
                  ("canal_leds", "Luzes de jogador", "leds"), ("canal_som", "Alto-falante", "som"))
ESCUTA_DO_MOLDE = (("sentido_som", "Som do jogo", "som"), ("sentido_vibracao", "Vibração do jogo", "vibracao"),
                   ("sentido_microfone", "Microfone", "microfone"), ("sentido_parado", "Controle parado", "mira"),
                   ("sentido_golpe", "Golpe no gatilho", "gatilho"))
CARTOES_DA_SENTIR = (("O que o controle sente", SENTE_DO_MOLDE), ("O que ele escuta", ESCUTA_DO_MOLDE))
APAGADA = "var(--panel)"


def _escritas(*escritas: dict[str, Any]) -> dict[str, Any]:
    return {"ligado": True, "ao_vivo": {"controles": [{"jogador": 1}, {"jogador": 2}],
                                       "escritas": list(escritas)}}


def _luz_de(estado: dict[str, Any], barra: bool = True, luzes: bool = True,
            tintas: dict[int, str] | None = None) -> list[tuple[str, int]]:
    html = exp.figura_da_luz(estado, tintas or {}, barra, luzes)
    return [(re.findall(r'class="tira-luz esq"[^>]*style="background:([^;]+);', a)[0],
             a.count('<rect class="on" ')) for a in html.split('<div class="aceso')[1:]]


def test_a_chave_desligada_apaga_a_peca_mesmo_com_a_escrita_chegando() -> None:
    estado = {"ligado": True, "ao_vivo": {"controles": [{"jogador": 1, "cor": "White"}],
                                         "escritas": [{"canal": c, "controle": 0, "ha_ms": 50}
                                                      for _i, _r, c in SENTE_DO_MOLDE]},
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
        assert acesas == [valor] * 10 and html.count(" apagada") == (0 if valor else 10), (valor, acesas)


def test_a_barra_e_as_luzes_de_jogador_acendem_so_com_a_escrita_delas_e_no_controle_dela() -> None:
    assert _luz_de(_escritas()) == [(APAGADA, 0), (APAGADA, 0)]
    so_a_barra = _escritas({"canal": "luz", "controle": 1, "ha_ms": 40})
    assert _luz_de(so_a_barra, tintas={2: "#123456"}) == [(APAGADA, 0), ("#123456", 0)]
    assert _luz_de(so_a_barra, barra=False) == [(APAGADA, 0), (APAGADA, 0)]
    so_as_luzes = _escritas({"canal": "leds", "controle": 0, "ha_ms": 40})
    assert _luz_de(so_as_luzes) == [(APAGADA, 1), (APAGADA, 0)]
    assert _luz_de(so_as_luzes, luzes=False) == [(APAGADA, 0), (APAGADA, 0)]
    todos = _escritas({"canal": "luz", "todos": True, "ha_ms": 40}, {"canal": "leds", "todos": True, "ha_ms": 40})
    assert [t != APAGADA and n > 0 for t, n in _luz_de(todos)] == [True, True]
    assert _luz_de(_escritas({"canal": "luz", "controle": 0, "ha_ms": exp.JANELA_DA_ESCRITA_MS})) == [
        (APAGADA, 0), (APAGADA, 0)]
    assert _luz_de({**so_a_barra, "ligado": False}) == [(APAGADA, 0), (APAGADA, 0)]


def test_cada_peca_mostra_o_lado_e_a_forca_que_a_escrita_levou() -> None:
    def raios(html: str) -> list[int]:
        return [int(r) for r in re.findall(rf'r="(\d+)" fill="{re.escape(exp.ROSA)}"', html)]

    def figura(e: dict[str, Any], canal: str) -> str:
        return exp.figura_do_que_sente(canal, exp.forcas_do_estado(e).get(canal, 0.0),
                                       exp.lados_do_estado(e).get(canal))

    motores = _escritas({"canal": "vibracao", "controle": 1, "ha_ms": 0, "valor": {"esquerdo": 1.0, "direito": 0.2}})
    assert raios(figura(motores, "vibracao")) == [44, 9]
    arcos = figura(_escritas({"canal": "gatilho", "controle": 0, "ha_ms": 0, "valor": {"l2": 0.8, "r2": 0.0}}),
                   "gatilho")
    assert arcos.count(f'stroke="{exp.ROSA}"') == 1 and arcos.count(f'fill="{exp.CLARO}" stroke') == 1
    luz = _escritas({"canal": "luz", "controle": 1, "ha_ms": 0, "valor": {"cor": "#ff8c00", "brilho": 0.6}},
                    {"canal": "leds", "controle": 0, "ha_ms": 0, "valor": {"mascara": 0b00011}})
    assert _luz_de(luz, tintas={2: "#123456"}) == [(APAGADA, 2), ("#FF8C00", 0)]
    html = exp.figura_da_luz(luz, {}, True, True)
    assert "background:#FF8C00;color:#FF8C00;opacity:0.6" in html
    assert re.findall(r"<rect(?: class=\"on\")? ", html.split('<div class="aceso')[1])[:3] == [
        '<rect class="on" ', '<rect class="on" ', '<rect '], "a máscara acende os dois pontos da esquerda"
    apagada = _escritas({"canal": "luz", "controle": 0, "ha_ms": 0, "valor": {"cor": "#FF8C00", "brilho": 0}})
    assert _luz_de(apagada)[0][0] == APAGADA, "brilho zero escrito é barra apagada"
    sem = _escritas(*[{"canal": c, "controle": 0, "ha_ms": 0} for c in ("vibracao", "gatilho", "som")])
    for canal in ("vibracao", "gatilho", "som"):
        assert figura(sem, canal) == exp.figura_do_que_sente(canal, 1.0), canal
    misto = _escritas({"canal": "vibracao", "controle": 0, "ha_ms": 0, "valor": {"esquerdo": 0.0, "direito": 0.2}},
                      {"canal": "vibracao", "controle": 1, "ha_ms": 0})
    assert raios(figura(misto, "vibracao")) == [44, 44], "a escrita sem o valor conta como antes"
    torto = _escritas({"canal": "vibracao", "controle": 0, "ha_ms": 0,
                       "valor": {"esquerdo": 7, "direito": "x", "cor": "azul", "mascara": True}})
    assert figura(torto, "vibracao") == exp.figura_do_que_sente("vibracao", 1.0)


def test_a_cor_da_barra_vem_do_controle_e_a_luz_apagada_nao_vale() -> None:
    assert a07._tintas_da_mesa({"controllers": [
        {"uniq": "aa:bb:cc:00:00:01", "player_slot": 1, "lightbar_rgb": [0, 128, 255], "lightbar_on": True},
        {"uniq": "aa:bb:cc:00:00:02", "player_slot": 2, "lightbar_rgb": [10, 20, 30], "lightbar_on": False},
        {"uniq": "aa:bb:cc:00:00:03", "player_slot": 3, "lightbar_rgb": None}]}) == {1: "#0080FF"}


def test_o_vibra_com_grava_em_todo_controle_pelo_gesto_dos_motores(
        janela: Any, ctx: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    pacote, instalar, abrir = janela
    instalar(agora=["controle", "linhas"], abas=["Sentir"],
             opcoes=[{"id": i, "rotulo": r, "tipo": "ligado", "padrao": True, "grupo": "Sentir",
                      "cartao": cartao, "canal": c} for cartao, lista in CARTOES_DA_SENTIR for i, r, c in lista],
             acoes=[{"id": "ver_a_tela", "rotulo": "Ver a tela", "grupo": "Sentir", "icone": "ligar",
                     "cartao": "O que ele escuta"}])
    guardado: dict[str, str] = {}
    monkeypatch.setattr(pacote.perfil, "ativo_que_vale", lambda _nome: {"controllers": {
        u: {"rumble": {"vibra_com": v}} for u, v in guardado.items()}})

    class _Servico(_Ponte):
        def rumble_motores_set(self, **params: Any) -> tuple[bool, dict[str, Any]]:
            self.chamadas.append(("rumble.motores.set", params))
            guardado[params["uniq"]] = params["vibra_com"]
            return True, {"status": "ok", "vibra_com": params["vibra_com"]}

    p = _Servico()
    abrir(p)
    assert 'id="mod-vibra-com"' in pacote._MEXIDA.html_mod
    with pytest.raises(RuntimeError, match="Nenhum controle"):
        pacote.vibra_com_da_modificacao(ctx, {"v": "toque:so_efeitos"}, p)
    ctx.state["controllers"] = [{"uniq": "aa:bb:cc:00:00:01"}, {"uniq": "aa:bb:cc:00:00:02"}]
    pacote.vibra_com_da_modificacao(ctx, {"v": "toque:so_efeitos"}, p)
    assert [x for m, x in p.chamadas if m == "rumble.motores.set"] == [
        {"vibra_com": "so_efeitos", "uniq": "aa:bb:cc:00:00:01"},
        {"vibra_com": "so_efeitos", "uniq": "aa:bb:cc:00:00:02"}]
    assert GESTOS_QUE_MEXEM[("07-lancadores.html", exp.GESTO_DO_VIBRA_COM)] == "rumble_motores_set"
    for mais, acesos in ((None, ["Só efeitos"]), ("efeitos_e_musica", ["Só efeitos", "Efeitos e música"])):
        if mais:
            guardado["aa:bb:cc:00:00:02"] = mais
        pacote._resposta(None, ctx.state)
        tique = pacote._com_os_aparelhos({"blocos": {}})["blocos"]["#mod-vibra-com"]
        assert re.findall(r'class="mk-op on"[^>]*>([^<]+)', tique) == acesos
    with pytest.raises(RuntimeError, match="não é uma escolha"):
        pacote.vibra_com_da_modificacao(ctx, {"v": "toque:tudo_alto"}, p)


CENARIO = (200, 40, 120)
LARGURA, ALTURA = 400, 300


class _PaginaQueSoPintaInteira(Gtk.DrawingArea):
    def __init__(self) -> None:
        super().__init__()
        self.set_size_request(LARGURA, ALTURA)
        self.connect("draw", self._pintar)

    def get_zoom_level(self) -> float:
        return 1.0

    def _pintar(self, _area: Any, cr: Any) -> bool:
        x0, y0, x1, y1 = cr.clip_extents()
        if x1 - x0 >= LARGURA and y1 - y0 >= ALTURA:
            cr.set_source_rgb(*(c / 255 for c in CENARIO))
            cr.paint()
        return False


def _rodar(segundos: float) -> None:
    fim = time.monotonic() + segundos
    while time.monotonic() < fim:
        while Gtk.events_pending():
            Gtk.main_iteration()
        time.sleep(0.005)


@pytest.fixture
def cena() -> Iterator[tuple[Any, Any]]:
    pagina = _PaginaQueSoPintaInteira()
    giro = jn.GiroDaEspera(pagina)
    janela = Gtk.OffscreenWindow()
    janela.add(getattr(giro, "camada", pagina))
    janela.show_all()
    _rodar(0.1)
    try:
        yield janela, giro
    finally:
        giro.soltar()
        janela.destroy()


def _cores_em_volta_do_centro(janela: Any) -> list[tuple[int, int, int]]:
    foto = janela.get_pixbuf()
    cru, passo, canais = foto.get_pixels(), foto.get_rowstride(), foto.get_n_channels()
    meio = jn.TAMANHO_DO_GIRO_PX // 2
    cx, cy = LARGURA // 2, ALTURA // 2 + jn.DESCIDA_DO_CENTRO_PX
    return [tuple(cru[y * passo + x * canais:][:3])
            for y in range(cy - meio, cy + meio) for x in range(cx - meio, cx + meio)]


def test_o_giro_aparece_sobre_o_cenario_sem_quadrado_em_volta(cena: tuple[Any, Any]) -> None:
    janela, giro = cena
    giro._mostrar()
    _rodar(0.3)
    cores = _cores_em_volta_do_centro(janela)
    assert giro.visivel
    assert cores[0] == cores[-1] == CENARIO, (cores[0], cores[-1])
    assert len(set(cores)) > 1, "o giro não foi desenhado"
    giro.soltar()
    _rodar(0.1)
    assert set(_cores_em_volta_do_centro(janela)) == {CENARIO}, "o giro ficou na tela"


class _OPilotoSubiuError(Exception):
    pass


def test_o_piloto_instrumento_nao_sobe_no_lar_nem_no_runtime_da_sessao_de_verdade(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lar, run, conta = tmp_path / "lar", tmp_path / "run", tmp_path / "conta"
    for pasta in (lar, run, conta):
        pasta.mkdir()
    (tmp_path / "atalho").symlink_to(conta)
    uid = 4242
    sessao = f"/run/user/{uid}"
    for ambiente in ({"HOME": str(lar), "XDG_RUNTIME_DIR": sessao},
                     {"HOME": str(lar), "XDG_RUNTIME_DIR": sessao + "/"},
                     {"HOME": str(lar)},
                     {"HOME": str(conta), "XDG_RUNTIME_DIR": str(run)},
                     {"HOME": str(tmp_path / "atalho"), "XDG_RUNTIME_DIR": str(run)},
                     {"XDG_RUNTIME_DIR": str(run)}):
        with pytest.raises(SystemExit, match=r"GUARDA: .*rodar\.sh.*HTML solto"):
            hv.recusar_a_sessao_de_verdade(ambiente, uid=uid, lar_da_conta=str(conta))
    hv.recusar_a_sessao_de_verdade({"HOME": str(lar), "XDG_RUNTIME_DIR": str(run)}, uid=uid,
                                   lar_da_conta=str(conta))

    subiu: list[str] = []

    def _piloto(_args: Any) -> None:
        subiu.append("piloto")
        raise _OPilotoSubiuError

    monkeypatch.setattr(hv, "Piloto", _piloto)
    monkeypatch.setattr(gerar, "garantir", lambda *_a, **_k: subiu.append("páginas"))
    monkeypatch.setattr(ondas_de_som, "ligar", lambda *_a, **_k: subiu.append("ondas"))
    monkeypatch.setattr(hv, "declarar_a_raiz_de_mentira", lambda: subiu.append("raiz") or tmp_path)
    monkeypatch.setattr(hv, "_relatar_a_raiz_recusada", lambda _pasta: None)
    monkeypatch.delenv("HEFESTO_NA_TELA", raising=False)
    monkeypatch.setattr(sys, "argv", ["hefesto_vivo.py", "--oculta", "--abre", "01-jogar"])
    monkeypatch.setenv("HOME", str(lar))
    monkeypatch.setenv("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    with pytest.raises(SystemExit, match="GUARDA: o XDG_RUNTIME_DIR"):
        hv.main()
    assert subiu == [], "o piloto passou da guarda com o runtime da sessão de verdade"
    monkeypatch.setenv("HOME", pwd.getpwuid(os.getuid()).pw_dir)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(run))
    with pytest.raises(SystemExit, match="GUARDA: o HOME"):
        hv.main()
    assert subiu == [], "o piloto passou da guarda com o lar da conta"
    monkeypatch.setenv("HOME", str(lar))
    with pytest.raises(_OPilotoSubiuError):
        hv.main()
    assert subiu == ["ondas", "raiz", "páginas", "piloto"]

    subiu.clear()
    monkeypatch.setenv("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    monkeypatch.setenv("HEFESTO_NA_TELA", "1")
    monkeypatch.setattr(sys, "argv", ["hefesto_vivo.py", "--abre", "01-jogar"])
    with pytest.raises(_OPilotoSubiuError):
        hv.main()
    assert subiu == ["ondas", "páginas", "piloto"], "a janela do produto, na tela, caiu na guarda"

    subiu.clear()
    monkeypatch.delenv("HEFESTO_NA_TELA")
    solto = tmp_path / "solto.html"
    solto.write_text("<p>solto</p>", encoding="utf-8")
    monkeypatch.setattr(hv, "fotografar_o_html_solto", lambda *_a: subiu.append("solto") or 0)
    monkeypatch.setattr(sys, "argv", ["hefesto_vivo.py", "--oculta", "--abre", str(solto),
                                      "--foto", str(tmp_path / "solto.png")])
    with pytest.raises(SystemExit) as saida:
        hv.main()
    assert (saida.value.code, subiu) == (0, ["solto"]), "o HTML solto caiu na guarda"


def _caminho_gtk(*nos: tuple[Any, str, tuple[str, ...]]) -> Any:
    caminho = Gtk.WidgetPath()
    for tipo, nome, classes in nos:
        indice = caminho.append_type(tipo)
        caminho.iter_set_object_name(indice, nome)
        for classe in classes:
            caminho.iter_add_class(indice, classe)
    return caminho


def _fundo_gtk(caminho: Any, estado: Any = None) -> str:
    estado = Gtk.StateFlags.NORMAL if estado is None else estado
    contexto = Gtk.StyleContext()
    contexto.set_path(caminho)
    contexto.set_state(estado)
    return str(contexto.get_property("background-color", estado).to_string())


def _rgba(valor: str) -> str:
    from gi.repository import Gdk

    cor = Gdk.RGBA()
    assert cor.parse(valor), valor
    return str(cor.to_string())


@pytest.fixture
def temas_gtk() -> Iterator[Any]:
    ajustes = Gtk.Settings.get_default()
    antes = (ajustes.get_property("gtk-theme-name"),
             ajustes.get_property("gtk-application-prefer-dark-theme"))
    yield ajustes
    ajustes.set_property("gtk-theme-name", antes[0])
    ajustes.set_property("gtk-application-prefer-dark-theme", antes[1])
    for provedor in jn._PECAS_DA_TELA:
        provedor.load_from_data(b"")


A_DICA_NATIVA_VESTE_A_CAIXA_DA_DICA_DA_CASA = "D-2112-A-DICA-NATIVA-VESTE-A-CAIXA-DA-DICA-DA-CASA"


def test_a_lista_da_escolha_e_a_dica_nativa_saem_nas_cores_da_casa_em_todo_tema_gtk(
        temas_gtk: Any) -> None:
    from gi.repository import WebKit2

    lista = _caminho_gtk((Gtk.Window, "window", ("background", "solid-csd")),
                         (WebKit2.WebView, "webkitwebview", ()),
                         (Gtk.Window, "window", ("background",)),
                         (Gtk.ScrolledWindow, "scrolledwindow", ("frame",)),
                         (Gtk.TreeView, "treeview", ("view",)))
    do_dialogo = _caminho_gtk((Gtk.FileChooserDialog, "window", ("background",)),
                              (Gtk.ScrolledWindow, "scrolledwindow", ("frame",)),
                              (Gtk.TreeView, "treeview", ("view",)))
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
            assert _fundo_gtk(lista) == _rgba(panel), (nome, escuro, folha)
            assert _fundo_gtk(lista, Gtk.StateFlags.SELECTED) == _rgba(selecao), (nome, escuro)
            assert _fundo_gtk(do_dialogo) == do_tema[0], "a lista do diálogo de arquivo mudou"
            assert _fundo_gtk(dica) == _rgba("#1b1c25") != do_tema[1], (
                A_DICA_NATIVA_VESTE_A_CAIXA_DA_DICA_DA_CASA, nome, escuro)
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


def test_as_pecas_gtk_que_um_teste_veste_nao_chegam_ao_seguinte(tmp_path: Path) -> None:
    import subprocess

    raiz = Path(__file__).resolve().parents[2]
    (tmp_path / "test_pecas.py").write_text(AS_PECAS_DE_UM_TESTE, encoding="utf-8")
    ambiente = {k: v for k, v in os.environ.items() if k not in ("PYTEST_ADDOPTS", "PYTEST_CURRENT_TEST")}
    feito = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "tests.conftest", "-c", os.devnull,
         "--rootdir", str(tmp_path), str(tmp_path / "test_pecas.py")],
        cwd=raiz, env=ambiente, capture_output=True, text=True, timeout=240)
    assert "2 passed" in feito.stdout, feito.stdout[-3000:]


_SESSAO_DE_MENTIRA = """
import json, sys
import gi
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


def _abrir_na_sessao(lar: Path, gsettings: str, aberto: str) -> dict[str, Any]:
    import json
    import subprocess

    import hefesto_dualsense4unix

    chaves = lar / "cfg" / "glib-2.0" / "settings" / "keyfile"
    chaves.parent.mkdir(parents=True, exist_ok=True)
    chaves.write_text(f"[org/gnome/desktop/interface]\ngtk-theme='{gsettings}'\n", encoding="utf-8")
    tema_instalado = lar / "dados" / "themes" / "MeuTema" / "gtk-3.0" / "gtk.css"
    tema_instalado.parent.mkdir(parents=True, exist_ok=True)
    tema_instalado.write_text("window { background-color: #ffffff; }\n", encoding="utf-8")
    ambiente = {k: v for k, v in os.environ.items() if k not in ("WAYLAND_DISPLAY", "GTK_THEME")}
    ambiente.update(HOME=str(lar), XDG_CONFIG_HOME=str(lar / "cfg"), XDG_DATA_HOME=str(lar / "dados"),
                    GSETTINGS_BACKEND="keyfile", GDK_BACKEND="x11",
                    PYTHONPATH=str(Path(hefesto_dualsense4unix.__file__).parents[1]))
    feito = subprocess.run([sys.executable, "-c", _SESSAO_DE_MENTIRA, aberto], env=ambiente,
                           capture_output=True, text=True, timeout=60, check=False)
    assert feito.returncode == 0, feito.stderr[-2000:]
    return dict(json.loads(feito.stdout.strip().splitlines()[-1]))


O_TEMA_QUE_NAO_EXISTE_NAO_E_DA_SESSAO = "D-2112-O-TEMA-QUE-NAO-EXISTE-NAO-E-ESCOLHA-DA-SESSAO"


def test_o_alto_contraste_que_a_sessao_entregou_fica_e_escurece_com_a_casa(tmp_path: Path) -> None:
    contraste = _abrir_na_sessao(tmp_path, "Adwaita", "HighContrast")
    assert (contraste["devolveu"], contraste["adotado"]) == ("", "HighContrast"), contraste
    assert contraste["final"] == "HighContrastInverse" and contraste["luz"] < 0.3, contraste
    for de_dentro in ("Adwaita", "HighContrast", "HighContrastInverse"):
        assert _abrir_na_sessao(tmp_path, "Adwaita", de_dentro)["luz"] < 0.3, de_dentro
    for sem_tema in ("Adwaita", "TemaQueNaoExiste"):
        cosmic = _abrir_na_sessao(tmp_path, "MeuTema", sem_tema)
        assert (cosmic["devolveu"], cosmic["adotado"]) == ("MeuTema", "MeuTema"), (
            O_TEMA_QUE_NAO_EXISTE_NAO_E_DA_SESSAO, sem_tema, cosmic)


O_TAMANHO_PEDIDO_PASSA_SEM_LIMITE = "D-2112-O-TAMANHO-PEDIDO-POR-QUEM-CHAMA-PASSA-SEM-O-LIMITE-DA-TELA"

A_VISTA_NASCE_COMO_SEMPRE_NASCEU = "D-2112-A-VISTA-NASCE-COM-A-FOLGA-DE-UMA-BARRA-COMO-SEMPRE-NASCEU"


def _janela_na_tela(area: tuple[int, int], pedido: tuple[int, int] | None = None,
                    de_quem_usa: Any = None) -> dict[str, Any]:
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


def test_a_janela_nasce_com_a_barra_medida_e_dentro_da_area_util_da_tela() -> None:
    ajustes = Gtk.Settings.get_default()
    fonte = ajustes.get_property("gtk-font-name")
    de_quem_usa = Gtk.CssProvider()
    de_quem_usa.load_from_data(b"headerbar { padding-top: 12px; padding-bottom: 12px; }")
    from gi.repository import Gdk

    tela = Gdk.Screen.get_default()
    try:
        for letra, com_o_css_de_quem_usa in (("Sans 10", False), ("Noto Serif 14", False),
                                              ("Sans 10", True)):
            ajustes.set_property("gtk-font-name", letra)
            meu = de_quem_usa if com_o_css_de_quem_usa else None
            grande = _janela_na_tela((1920, 1080), None, meu)
            assert grande["vista"][1] == jn.PISO_DA_VISTA + grande["barra"], (
                A_VISTA_NASCE_COMO_SEMPRE_NASCEU, letra, grande)
            assert grande["vista"] == grande["pedida"], (letra, grande)
            assert jn.tamanho_que_cabe(100, *grande["vista"]) == 100, (letra, grande)
            pequena = _janela_na_tela((1366, 736), None, meu)
            assert pequena["barra"] + pequena["vista"][1] == 736, (letra, pequena)
            assert pequena["vista"] == pequena["pedida"] == (
                jn.LARGURA_DO_DESENHO, 736 - pequena["barra"]), pequena
            assert _janela_na_tela((1366, 736), (1500, 900))["vista"] == (1500, 900), (
                O_TAMANHO_PEDIDO_PASSA_SEM_LIMITE)
    finally:
        ajustes.set_property("gtk-font-name", fonte)
        Gtk.StyleContext.remove_provider_for_screen(tela, de_quem_usa)

    class _Monitor:
        def get_workarea(self) -> Any:
            return SimpleNamespace(width=1366, height=736)

    falsa = SimpleNamespace(get_primary_monitor=_Monitor, get_monitor=lambda _n: None)
    assert jn.area_util(None, falsa) == (1366, 736)
