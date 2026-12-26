from __future__ import annotations

import asyncio
import json
import shutil
from pathlib import Path
from typing import Any, cast, ClassVar
import pytest
from hefesto_dualsense4unix.mods import (
    instalador, opcoes, importados, meu_css, tema as tm, supervisor as sup,
    de_fabrica_por_endereco as fabrica, porta as porta_mod, manifesto as mf, porta as pt, tema,
    retrato_do_tema as rt, porta as modulo_da_porta, minisign, vitrine, porta,
    porta as porta_das_extensoes, porta as modulo,
)
from hefesto_dualsense4unix.mods.instalador import (
    InstalacaoRecusadaError, Lugares, atualizar, commit_novo, gravar_registro, instalar,
    ler_registro, ligar, manifesto_instalado, perguntar_ao_remoto, conferir_remocao, remover,
    DIARIO_DO_PREPARO, ler_estado, rodar_sem_caixa, _ESTADOS_VIVOS, Entrada, frase_do_preparo,
    ler_o_diario_da_extensao, anotar_o_gesto,
)
from hefesto_dualsense4unix.mods.manifesto import (
    alcances_do_sim, pedidos_do_sim, ManifestoRecusadoError, ler_manifesto, Manifesto,
    TOPICOS_DE_LEITURA, permissao_valida, ALCANCE_DOS_ATALHOS, o_que_a_permissao_deixa,
    aparelhos_do_sim, passa_pela_porta, FRASE_DO_ESTADO_SEM_APARELHO, gestos_das_extensoes,
    API_DAS_MODIFICACOES, estilos_pedidos, modos_pedidos, FUNCOES_POR_PEDIDO, NOME_DA_FUNCAO,
    TOPICOS_DE_PUBLICACAO, forma_valida, CORES_DA_EXTENSAO, ICONES_DA_EXTENSAO,
    permissoes_novas,
)
from tests.unit import (
    apoio_as_modificacoes_rodam_fora_do_daemon as _base,
    apoio_o_gatilho_toca_o_tipo_no_lado_dele as mesa_mod,
    apoio_o_servico_em_repouso_espera_quem_consome as repouso_mod, bluez_de_mentira as bm,
    test_aba07_lancadores as base,
)
import os
import time
import copy
import pathlib
from types import SimpleNamespace, MappingProxyType
from collections.abc import Callable, Awaitable
from hefesto_dualsense4unix.core.events import EventBus, TOPICOS_DE_ESTADO, EventTopic
from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin, CAMADA_DA_EXTENSAO
from tests.unit.test_aba07_lancadores import _a07, _fonte, _instalar, _Ponte
from tests.unit.test_aba07_lancadores import ctx  # noqa: F401
from tests.unit.test_aba07_lancadores import lar  # noqa: F401
from tests.unit.apoio_a_coluna_agora_e_o_parar_tudo_vem_do_servico import GESTO  # noqa: F401
from tests.unit.apoio_a_coluna_agora_e_o_parar_tudo_vem_do_servico import (
    _entrar, _porta, P1, P2, _porta_do_ao_vivo, _Relogio, _Extensao,
)
from tests.unit.apoio_a_coluna_agora_e_o_parar_tudo_vem_do_servico import curto  # noqa: F401
from hefesto_dualsense4unix.interface.desenho_da_experimental import janela_pintada
import re
from hefesto_dualsense4unix.core import (
    acessivel, acoes_de_botao as ab, roteador_de_movimento as roteador, backend_pydualsense as bp,
    trigger_effects as te, acoes_do_gesto as ag, o_dono_do_evento as ode,
    ativacao_de_botao as ab_e48,
)
from hefesto_dualsense4unix.interface import (
    desenho_da_experimental as exp, pacotes, controle_vivo as cv, monta, onde,
)
from tests.unit.apoio_a_janela_da_extensao import (
    ESTADO, _o_pacote, APARELHOS, VIVO, LIVRE, _manifesto_e4, _pecas, _servico, _PonteE4, _Cliente,
    _pela_porta,
)
from tests.unit.apoio_a_janela_da_extensao import janela  # noqa: F401
from tests.unit.apoio_a_linha_sem_aparelho_fica_a_direita_do_parear import no_webkit
from tests.unit.apoio_a_linha_sem_aparelho_fica_a_direita_do_parear import pagina_fresca  # noqa: F401
import contextlib
import io
import math
import random
import socket
import struct
import tempfile
from hefesto_dualsense4unix.daemon.subsystems import (
    identidade_do_jogo as ij, luz_do_mic as lm, tato_vivo as tv, vibracao_do_jogo as vj, tato_vivo,
    hotkey, gamepad, luz_animada as luz, gamepad as gp, ouvido_do_usb, poll, mouse,
    autoswitch as sub,
)
from hefesto_dualsense4unix.integrations import (
    nivel_do_microfone as nm, transiente_do_jogo as tj, atalhos_dos_lancadores as atalhos,
    censo_dos_lancadores as censo, prontuario_dos_jogos, leitor_do_estado as leitor,
    tela_do_jogo as tj_e40, curas_da_casa as cc, storm_doctor as sd, hotkey_daemon, jogos_locais,
    fora_do_servico, escada_de_rotas, radio_da_mesa, storm_doctor, classe_do_rumble as classes,
)
from hefesto_dualsense4unix.mods.porta import (
    CODE_SEM_PERMISSAO, Apelidos, Porta, CODE_O_JOGO_ESCREVE, _FRASE_DO_MODO_QUE_CALA,
    estado_dos_acessorios, CODE_SEM_PONTE, CODE_TETO_CHEIO, EscritorDoServico, CODE_NAO_ESCREVEU,
    EVENTO_DO_GESTO, _Credencial, CONEXOES_POR_FICHA, JANELA_DAS_RECUSAS_S,
    TETO_DE_PEDIDOS_POR_SEGUNDO, CODE_INVALID_PARAMS as CODE_INVALID_PARAMS_E40,
    APARELHOS_POR_SEGUNDO, o_jogo_escreve_no_servico, controles_no_servico,
    estado_vazio_dos_acessorios, RecusaError, botoes_de_todo_controle_no_servico,
    _estilo_do_catalogo, _Conexao, METODOS_DA_PORTA, arte_do_controle,
)
from dataclasses import dataclass, field, replace
from itertools import pairwise
from hefesto_dualsense4unix.core.led_control import player_bitmask, cor_forte, player_slot_color
from hefesto_dualsense4unix.daemon.protocolo_do_ipc import CODE_INVALID_PARAMS
from hefesto_dualsense4unix.daemon.subsystems.vibracao_do_jogo import dizer_a_vibracao
from hefesto_dualsense4unix.daemon.subsystems.volta_dos_acessorios import (
    DEGRAU_DO_MEDIDOR, Ligacoes, VoltaDosAcessorios, lampadas_do_nivel, volta_de_producao,
)
from hefesto_dualsense4unix.daemon.lifecycle import MODO_STEAM_INPUT, DaemonConfig, MODO_NAVEGACAO
from tests.unit.apelidos_de_mentira import ApelidosQueLembram
from tests.unit.estilo_trazido_de_mentira import (
    CHAVE, trazido, DECLARADO, trazidos, ROTULO, esquecer,
)
import zlib
from hefesto_dualsense4unix.core.trigger_effects import bloco_do_efeito, build_from_name
import itertools
import subprocess
import sys
from hefesto_dualsense4unix.mods.supervisor import (
    Supervisor, FALTA_O_BWRAP, _Vigiada, DIARIO_DA_MODIFICACAO,
)
from hefesto_dualsense4unix.utils import (
    xdg_paths, maquina as mq, memoria_dos_controles as mc, session,
)
import tests.conftest as cf
from tests.conftest import exigir_caixa_com_rede, exigir_caixa_do_bwrap, exigir_gi_real
from typer.testing import CliRunner
from hefesto_dualsense4unix.cli import cmd_mod, cmd_doctor, cmd_mod as cm
from tests.unit.apoio_as_modificacoes_rodam_fora_do_daemon import (
    _ate, _instalar_e_ligar, _pasta_do_mod, _relato, _supervisor, _manifesto,
)
from pydantic import ValidationError
from hefesto_dualsense4unix.core.roteador_de_movimento import PESO_DA_MIRA
from hefesto_dualsense4unix.daemon import (
    ipc_rumble_policy as politica, ganho_da_haptica, ipc_handlers,
)
from functools import partial
from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.profiles.schema import (
    MODO_AUTOMATICO, MODO_PERSONALIZADO, MatchAny, Profile, MatchCriteria,
    PREFIXO_DO_MODO_DA_EXTENSAO, LedsConfig, extensao_do_modo, modo_que_vale, perfil_no_modo,
    RumbleConfig, TriggersConfig,
)
from hefesto_dualsense4unix.cli.cmd_mod import app
import ast
from tests.unit.apoio_os_acessorios_seguem_os_jogos_escolhidos import _daemon, _store, _tudo
from tests.unit.apoio_a_porta_lista_os_controles import LER_CONEXAO, UM, _pedir_a_lista, apelido
from tests.unit.apoio_a_opcao_da_extensao_tem_dica_e_unidade import (
    ARRANJO, AUTO, DA_JANELA, PAR, _faixa,
)
import types
import inspect
import stat
import textwrap
from hefesto_dualsense4unix.integrations.leitor_do_estado import ChavesDaMemoria, arquivo_das_chaves
from hefesto_dualsense4unix.daemon.sensor_hub import SensorHub
from tests.unit.apoio_a_porta_entrega_as_entradas_de_cada_controle import (
    _drenar, _Extensao as _ExtensaoE33, _Relogio as _RelogioE33, _Extensao as _ExtensaoE39,
    _Relogio as _RelogioE39,
)
from tests.unit.apoio_o_movimento_chega_as_extensoes import (
    MESAS, P2 as P2_E33, UNIQS, _hub_que_descobre, _Mesa, _porta as _porta_e33,
)
from unittest.mock import MagicMock
from pydualsense.enums import ConnectionType
from pydualsense.pydualsense import DSAudio, DSLight, DSTrigger
from hefesto_dualsense4unix.core.controller import OutputSpec
from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.interface.pacotes import (
    a06_navegacao as a06, Contexto, a06_navegacao, a10_perfis, a13_mapa_do_controle as a13,
    a07_lancadores, a09_sistema as a09,
)
from tests.unit.test_mouse_e_teclado import CONTROLES, _daemon_k18 as _daemon_e35
from tests.unit.test_movimento_e_dsu import CENAS_DE_QUEM_JOGA, mesa_de_quem_joga
from hefesto_dualsense4unix.daemon.subsystems.dsu import quem_joga
from hefesto_dualsense4unix.integrations.receitas_de_ambiente import override_do_carregador
import hefesto_dualsense4unix
import base64
import hashlib
from hefesto_dualsense4unix.mods.minisign import AssinaturaRecusadaError
import selectors
from hefesto_dualsense4unix.daemon.subsystems.hotkey import (
    start_hotkey_manager, dizer_o_gesto_dos_acessorios, gestos_dos_acessorios_valem,
)
from hefesto_dualsense4unix.profiles import estilos_de_jogo, loader
import importlib.util
import signal
from hefesto_dualsense4unix.mods.kit import ARQUIVO_DO_KIT
from hefesto_dualsense4unix.profiles.loader import load_profile, save_profile
from html.parser import HTMLParser
from tests.unit.apoio_a_lista_da_janela_configurar_nao_pula_ao_clicar_um_efeito import ENDERECO  # noqa: F401
from tests.unit.apoio_a_lista_da_janela_configurar_nao_pula_ao_clicar_um_efeito import MOD  # noqa: F401
from tests.unit.apoio_a_lista_da_janela_configurar_nao_pula_ao_clicar_um_efeito import VISTAS  # noqa: F401
from tests.unit.apoio_a_lista_da_janela_configurar_nao_pula_ao_clicar_um_efeito import pagina_fresca as pagina_fresca_e63  # noqa: F401
from tests.unit.apoio_a_lista_da_janela_configurar_nao_pula_ao_clicar_um_efeito import pecas_do_pareado  # noqa: F401
from evdev import ecodes
from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager, _SecondaryPlayer
from hefesto_dualsense4unix.daemon.subsystems.poll import observar_os_atalhos
from hefesto_dualsense4unix.integrations.gestos_dos_acessorios import Opcoes
from hefesto_dualsense4unix.integrations.hotkey_daemon import HotkeyManager
from hefesto_dualsense4unix.integrations.uinput_gamepad import UinputGamepad
from hefesto_dualsense4unix.app.actions.pecas_do_atualizador import REPO_DO_PRODUTO
from hefesto_dualsense4unix.cli.app import app as raiz
from hefesto_dualsense4unix.daemon.main import montar_a_configuracao
from hefesto_dualsense4unix.daemon.subsystems.alto_falante import AltoFalanteSubsystem
from hefesto_dualsense4unix.daemon.subsystems.autoswitch import AnunciadorDoJogo
from hefesto_dualsense4unix.daemon.subsystems.rumble import fixar_par
from hefesto_dualsense4unix.integrations.steam_launch_options import WRAPPER_HOME_RELPATH
from hefesto_dualsense4unix.profiles.manager import _controllers_to_specs
from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir
from tests.unit.apoio_a_conexoes_cabe_na_tela import _no_webkit
import hefesto_dualsense4unix.app.ipc_bridge as ponte
import structlog
import threading


_ate_e1, _chave, _git, _supervisor_e1 = _base._ate, _base._chave, _base._git, _base._supervisor


lar_e1 = _base.lar


_O_FILHO = "import time\nwhile True:\n    time.sleep(1)\n"


def _manifesto_e1(versao="0.1.0", permissoes=("ler:estado",), **mais):
    return json.dumps({
        "id": "exemplo", "nome": "Exemplo", "versao": versao,
        "api": ">=1,<3", "licenca": "MIT", "tipos": ["processo"],
        "processo": {"executar": ["python3", "mod.py"]},
        "permissoes": list(permissoes),
        **mais,
    })


def _publicar(origem, versao, **mais):
    (origem / "hefesto-mod.json").write_text(_manifesto_e1(versao, **mais), encoding="utf-8")
    _git(origem, "add", ".")
    _git(origem, "commit", "-q", "-m", f"a {versao}")
    return _git(origem, "rev-parse", "HEAD")


@pytest.fixture
def remoto(curto, lar_e1):
    origem = curto / "remoto" / "hefesto-mod-exemplo"
    origem.mkdir(parents=True)
    (origem / "mod.py").write_text(_O_FILHO, encoding="utf-8")
    _git(origem, "init", "-q", "-b", "principal")
    _publicar(origem, "0.1.0")
    return origem


def _instalar_ligada(lar_e1, origem, **ajuste):
    instalar(f"file://{origem}", lugares=lar_e1)
    ligar("exemplo", permissoes_vistas=manifesto_instalado("exemplo", lugares=lar_e1).permissoes,
          lugares=lar_e1)
    registro = ler_registro(lar_e1.registro)
    for campo, valor in ajuste.items():
        setattr(registro["exemplo"], campo, valor)
    gravar_registro(lar_e1.registro, registro)


def _supervisor_rapido(lar_e1, **mais):
    mais.setdefault("jogo_aberto", lambda: False)
    sup = _supervisor_e1(lar_e1, procurar_bwrap=False, intervalo_s=0.05, **mais)
    sup.piso_da_atualizacao_s = 0.0
    sup.espera_depois_da_falha_s = 0.0
    return sup


def _pid(sup):
    estado = sup.estado_de("exemplo")
    return estado.pid if estado is not None else None


def _rodando(sup):
    estado = sup.estado_de("exemplo")
    return estado is not None and estado.estado == "rodando" and estado.pid is not None


def test_o_commit_novo_do_remoto_se_instala_sozinho_e_a_viva_volta(lar_e1, remoto):
    _instalar_ligada(lar_e1, remoto, intervalo_da_atualizacao_s=0.2)

    async def corrida():
        sup = _supervisor_rapido(lar_e1)
        await sup.iniciar()
        try:
            await _ate_e1(lambda: _rodando(sup))
            pid_velho = _pid(sup)
            novo = _publicar(remoto, "0.2.0")
            await _ate_e1(lambda: ler_registro(lar_e1.registro)["exemplo"].commit == novo)
            await _ate_e1(lambda: _rodando(sup) and _pid(sup) != pid_velho)
            entrada = ler_registro(lar_e1.registro)["exemplo"]
            assert entrada.versao == "0.2.0" and entrada.ligada
            assert entrada.intervalo_da_atualizacao_s == 0.2
            assert entrada.versao_esperando == ""
            assert manifesto_instalado("exemplo", lugares=lar_e1).versao == "0.2.0"
        finally:
            await sup.parar()

    asyncio.run(corrida())


def test_a_chave_desligada_no_registro_nao_pergunta_ao_git(lar_e1, remoto, monkeypatch):
    _instalar_ligada(lar_e1, remoto, atualiza_sozinha=False, intervalo_da_atualizacao_s=0.0)
    perguntas = []
    monkeypatch.setattr(instalador, "perguntar_ao_remoto",
                        lambda e, r: perguntas.append(e) or instalador.RespostaDoRemoto(None))

    async def corrida():
        sup = _supervisor_rapido(lar_e1)
        await sup.iniciar()
        try:
            await _ate_e1(lambda: _rodando(sup))
            _publicar(remoto, "0.2.0")
            await asyncio.sleep(0.5)
            assert perguntas == []
            assert ler_registro(lar_e1.registro)["exemplo"].versao == "0.1.0"
        finally:
            await sup.parar()

    asyncio.run(corrida())


def test_a_versao_que_pede_permissao_nova_fica_esperando_o_atualizar(lar_e1, remoto):
    _instalar_ligada(lar_e1, remoto, intervalo_da_atualizacao_s=0.1)

    async def corrida():
        sup = _supervisor_rapido(lar_e1)
        await sup.iniciar()
        try:
            await _ate_e1(lambda: _rodando(sup))
            pid = _pid(sup)
            velho = ler_registro(lar_e1.registro)["exemplo"].commit
            novo = _publicar(remoto, "0.2.0", permissoes=("ler:estado", "rede:internet"))
            await _ate_e1(lambda: ler_registro(lar_e1.registro)["exemplo"].commit_esperando == novo)
            entrada = ler_registro(lar_e1.registro)["exemplo"]
            assert entrada.commit == velho and entrada.versao == "0.1.0"
            assert entrada.versao_esperando == "0.2.0" and entrada.ligada
            assert "rede:internet" in entrada.motivo_da_espera
            assert manifesto_instalado("exemplo", lugares=lar_e1).permissoes == ["ler:estado"]
            assert _pid(sup) == pid
        finally:
            await sup.parar()

    asyncio.run(corrida())
    assert commit_novo(ler_registro(lar_e1.registro)["exemplo"]) is None
    feito = atualizar("exemplo", lugares=lar_e1)
    assert feito.trocou and feito.permissoes_novas == ["rede:internet"]
    entrada = ler_registro(lar_e1.registro)["exemplo"]
    assert entrada.versao == "0.2.0" and not entrada.ligada and entrada.versao_esperando == ""


def _alcance(comandos, da_casa, para_a_casa, fixador, fonte, do_processo=()):
    return {
        "processo": {"executar": ["python3", "mod.py"], "fontes": list(do_processo)},
        "tipos": ["processo", "lancador"],
        "permissoes": ["ler:estado", "lancador", "rede:local"],
        "lancador": {"rotulo": "Exemplo", "comandos": comandos,
                     "fixador": {"executar": fixador, "fontes": [".config/lutris", fonte]}},
        "portas": {"da_casa": [{"porta": da_casa, "nome": "Serviço"}],
                   "para_a_casa": [{"porta": para_a_casa, "nome": "Ponte"}]},
    }


_DE_ANTES = (["lutris"], 12345, 40000, ["python3", "fixar.py"], ".local/share/lutris", [])


@pytest.mark.parametrize(("mudanca", "frase"), [
    ({0: ["lutris", "wget", "tar"]}, "abre fora da caixa: wget, tar"),
    ({1: 12346}, "alcança deste computador a porta 12346"),
    ({2: 40001}, "abre aos programas deste computador a porta 40001"),
    ({3: ["python3", "outro.py"]}, "fixa o Proton dos jogos com: python3 outro.py"),
    ({4: ".local/share/heroic"}, "alcança na pasta pessoal: .local/share/heroic"),
    ({5: [".local/share/lutris/saves"]}, "lê e escreve na pasta pessoal: .local/share/lutris/saves"),
    ({}, ""),
])
def test_o_que_alarga_o_alcance_espera_o_atualizar_e_so_a_versao_passa(
    lar_e1, remoto, mudanca, frase
):
    (remoto / "fixar.py").write_text("", encoding="utf-8")
    (remoto / "outro.py").write_text("", encoding="utf-8")
    antes = _alcance(*_DE_ANTES)
    _publicar(remoto, "0.1.0", **antes)
    instalar(f"file://{remoto}", lugares=lar_e1)
    ligar("exemplo", permissoes_vistas=pedidos_do_sim(manifesto_instalado("exemplo", lugares=lar_e1)),
          lugares=lar_e1)
    depois = [mudanca.get(i, v) for i, v in enumerate(_DE_ANTES)]
    _publicar(remoto, "0.2.0", **_alcance(*depois))
    feito = atualizar("exemplo", lugares=lar_e1, sozinha=True)
    entrada = ler_registro(lar_e1.registro)["exemplo"]
    if not frase:
        assert feito.trocou and entrada.versao == "0.2.0" and entrada.ligada
        return
    assert not feito.trocou and entrada.ligada
    assert (entrada.versao, entrada.versao_esperando) == ("0.1.0", "0.2.0")
    assert entrada.motivo_da_espera == f"A versão 0.2.0 {frase}."
    assert manifesto_instalado("exemplo", lugares=lar_e1).lancador == antes["lancador"]
    aceitos = alcances_do_sim(manifesto_instalado("exemplo", lugares=lar_e1))
    assert atualizar("exemplo", lugares=lar_e1).trocou
    novo = manifesto_instalado("exemplo", lugares=lar_e1)
    entrada = ler_registro(lar_e1.registro)["exemplo"]
    assert not entrada.ligada and entrada.alcances_aceitos == aceitos
    entrada = ligar("exemplo", permissoes_vistas=pedidos_do_sim(novo), lugares=lar_e1)
    assert entrada.alcances_aceitos == alcances_do_sim(novo)


def test_a_ligada_antes_dos_alcances_se_atualiza_sozinha_sem_pedir_o_sim(lar_e1, remoto):
    (remoto / "fixar.py").write_text("", encoding="utf-8")
    _publicar(remoto, "0.1.0", **_alcance(*_DE_ANTES))
    instalar(f"file://{remoto}", lugares=lar_e1)
    ligar("exemplo", permissoes_vistas=pedidos_do_sim(manifesto_instalado("exemplo", lugares=lar_e1)),
          lugares=lar_e1)
    bruto = json.loads(lar_e1.registro.read_text(encoding="utf-8"))
    for linha in bruto["mods"]:
        linha.pop("alcances_aceitos", None)
    lar_e1.registro.write_text(json.dumps(bruto), encoding="utf-8")
    _publicar(remoto, "0.2.0", **_alcance(*_DE_ANTES))
    assert atualizar("exemplo", lugares=lar_e1, sozinha=True).trocou
    entrada = ler_registro(lar_e1.registro)["exemplo"]
    assert entrada.ligada and entrada.versao == "0.2.0"
    assert entrada.alcances_aceitos == alcances_do_sim(manifesto_instalado("exemplo", lugares=lar_e1))


def test_a_tag_oficial_que_deixa_de_conferir_com_a_chave_fica_esperando(lar_e1, curto, remoto):
    if shutil.which("ssh-keygen") is None:
        pytest.skip("sem ssh-keygen")
    privada, chave_do_time = _chave(curto, "chave-do-time")
    outra, _linha = _chave(curto, "chave-de-outro")

    def assinar(com):
        _git(remoto, "-c", "gpg.format=ssh", "-c", f"user.signingkey={com}",
             "tag", "-f", "-s", "v1", "-m", "assinada")

    assinar(privada)
    instalar(f"file://{remoto}", ref="v1", lugares=lar_e1, chaves=(chave_do_time,))
    assert ler_registro(lar_e1.registro)["exemplo"].origem == "oficial"

    novo = _publicar(remoto, "0.2.0")
    assinar(outra)
    assert perguntar_ao_remoto(f"file://{remoto}", "v1").commit == novo
    feito = atualizar("exemplo", lugares=lar_e1, chaves=(chave_do_time,), sozinha=True)
    assert not feito.trocou
    entrada = ler_registro(lar_e1.registro)["exemplo"]
    assert entrada.origem == "oficial" and entrada.versao == "0.1.0"
    assert entrada.commit_esperando == novo and "chave oficial" in entrada.motivo_da_espera

    assinar(privada)
    feito = atualizar("exemplo", lugares=lar_e1, chaves=(chave_do_time,), sozinha=True)
    assert feito.trocou and feito.entrada.origem == "oficial" and feito.entrada.versao == "0.2.0"


def test_a_origem_local_nunca_se_atualiza_sozinha(lar_e1, curto, monkeypatch):
    pasta = curto / "pasta-do-mod"
    pasta.mkdir()
    (pasta / "mod.py").write_text(_O_FILHO, encoding="utf-8")
    (pasta / "hefesto-mod.json").write_text(_manifesto_e1(), encoding="utf-8")
    instalar(str(pasta), lugares=lar_e1)
    registro = ler_registro(lar_e1.registro)
    registro["exemplo"].intervalo_da_atualizacao_s = 0.0
    gravar_registro(lar_e1.registro, registro)

    def nunca(*_a):
        raise AssertionError("a origem local perguntou ao git")

    monkeypatch.setattr(instalador, "perguntar_ao_remoto", nunca)
    assert commit_novo(ler_registro(lar_e1.registro)["exemplo"]) is None
    with pytest.raises(InstalacaoRecusadaError, match="não se atualiza sozinha"):
        atualizar("exemplo", lugares=lar_e1, sozinha=True)
    sup = _supervisor_rapido(lar_e1)

    async def uma_volta():
        await sup.reconciliar()
        assert "exemplo" in sup._registro_lido
        sup._talvez_atualizar()
        aberta = sup._atualizando is not None
        await sup.parar()
        assert not aberta

    asyncio.run(uma_volta())


def test_sem_rede_a_extensao_viva_fica_e_o_supervisor_segue(lar_e1, remoto):
    _instalar_ligada(lar_e1, remoto, intervalo_da_atualizacao_s=0.1)
    shutil.rmtree(remoto)
    entrada = ler_registro(lar_e1.registro)["exemplo"]
    assert perguntar_ao_remoto(entrada.endereco, entrada.ref).commit is None
    with pytest.raises(InstalacaoRecusadaError, match="não respondeu"):
        commit_novo(entrada)

    async def corrida():
        sup = _supervisor_rapido(lar_e1)
        antes = ler_registro(lar_e1.registro)["exemplo"]
        await sup.iniciar()
        try:
            await _ate_e1(lambda: _rodando(sup))
            pid = _pid(sup)
            await asyncio.sleep(0.6)
            assert sup._laco is not None and not sup._laco.done()
            assert _rodando(sup) and _pid(sup) == pid
            assert ler_registro(lar_e1.registro)["exemplo"] == antes
        finally:
            await sup.parar()

    asyncio.run(corrida())


@pytest.mark.parametrize("espera", ["na conferência", "na parada", "na porta"])
@pytest.mark.parametrize("muda", ["desliga", "troca", "outro sim"])
def test_a_extensao_que_muda_no_meio_da_partida_nao_parte_com_o_que_valia_antes(
    lar_e1, remoto, espera, muda,
):
    _instalar_ligada(lar_e1, remoto)
    marca = f"{os.getpid()}:{instalador._inicio_do_processo(os.getpid())}"
    ajuste = {"desliga": ("ligada", False), "outro sim": ("ligada_em", "depois"),
              "troca": ("em_troca", marca)}[muda]

    async def corrida():
        sup = _supervisor_rapido(lar_e1)
        sup._registro_lido = ler_registro(lar_e1.registro)
        if espera != "na porta":
            await sup.reconciliar()
            await _ate_e1(lambda: _rodando(sup))
        chegou, segue = asyncio.Event(), threading.Event()
        laco, impede = asyncio.get_running_loop(), sup._o_que_impede
        cuidar, partidas = sup._cuidar, []

        def cuidar_e_contar(vigiada, manifesto):
            partidas.append(vigiada.instalacao[2])
            return cuidar(vigiada, manifesto)

        def conferir(entrada):
            if not chegou.is_set() and espera == "na conferência":
                laco.call_soon_threadsafe(chegou.set)
                segue.wait(10)
            return impede(entrada)

        def devagar(feito):
            async def fazer(*a):
                await feito(*a)
                if not chegou.is_set():
                    chegou.set()
                    await asyncio.to_thread(segue.wait, 10)

            return fazer

        sup._o_que_impede, sup._cuidar = conferir, cuidar_e_contar
        if espera == "na parada":
            sup._parar_uma = devagar(sup._parar_uma)
        elif espera == "na porta":
            sup.porta.iniciar = devagar(sup.porta.iniciar)
        partida = asyncio.create_task(sup._comecar(sup._registro_lido["exemplo"]))
        await asyncio.wait_for(chegou.wait(), 10)
        registro = ler_registro(lar_e1.registro)
        setattr(registro["exemplo"], *ajuste)
        gravar_registro(lar_e1.registro, registro)
        volta = asyncio.create_task(sup.reconciliar())
        await _ate_e1(lambda: sup._registro_lido == registro)
        await asyncio.sleep(0.05)
        segue.set()
        await asyncio.wait_for(asyncio.gather(partida, volta), 30)
        try:
            assert partidas == (["depois"] if muda == "outro sim" else [])
            if muda == "outro sim":
                await _ate_e1(lambda: _rodando(sup))
            else:
                assert not sup._vigiadas
                assert sup.estado_de("exemplo").estado == {
                    "desliga": "desligada", "troca": "atualizando"}[muda]
        finally:
            await sup.parar()

    asyncio.run(corrida())


def test_a_linha_da_extensao_diz_a_versao_que_espera_o_atualizar():
    from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as a07

    entrada = Entrada(id="exemplo", nome="Exemplo", versao="0.1.0", origem="comunidade",
                      endereco="file:///nada", versao_esperando="0.2.0",
                      motivo_da_espera="A versão 0.2.0 pede rede:internet.")
    linha = a07._extensao_de(a07._Instalada(entrada=entrada, manifesto=None))
    assert linha.versao == "0.1.0 · a 0.2.0 espera o «Atualizar»"
    assert "rede:internet" in linha.dica
    entrada.versao_esperando = ""
    assert a07._extensao_de(a07._Instalada(entrada=entrada, manifesto=None)).versao == "0.1.0"


def test_o_intervalo_de_fabrica_e_de_seis_horas_e_o_piso_de_um_minuto():
    from hefesto_dualsense4unix.mods import supervisor

    entrada = Entrada(id="exemplo", nome="Exemplo", versao="0.1.0", origem="comunidade",
                      endereco="file:///nada")
    assert entrada.intervalo_da_atualizacao_s == 6 * 3600.0
    assert supervisor.PISO_DA_ATUALIZACAO_S == 60.0
    assert supervisor.ESPERA_DEPOIS_DA_FALHA_S == 600.0


def test_o_git_que_nao_roda_e_recusa_com_o_motivo(lar_e1, remoto, monkeypatch):
    _instalar_ligada(lar_e1, remoto)

    def sem_git(*_a, **_k):
        raise FileNotFoundError("git")

    monkeypatch.setattr(instalador.subprocess, "run", sem_git)
    with pytest.raises(InstalacaoRecusadaError, match="não respondeu: git"):
        perguntar_ao_remoto(f"file://{remoto}", None)
    with pytest.raises(InstalacaoRecusadaError, match="não respondeu"):
        commit_novo(ler_registro(lar_e1.registro)["exemplo"])


def test_o_registro_ilegivel_nao_abre_conferencia(lar_e1, remoto):
    _instalar_ligada(lar_e1, remoto, intervalo_da_atualizacao_s=0.0)
    sup = _supervisor_rapido(lar_e1)

    async def uma_volta():
        await sup.reconciliar()
        lar_e1.registro.write_text("{ torto", encoding="utf-8")
        lar_e1.registro.with_name(lar_e1.registro.name + instalador.SUFIXO_DA_COPIA).unlink(
            missing_ok=True)
        await sup.reconciliar()
        sup._talvez_atualizar()
        aberta = sup._atualizando is not None
        await sup.parar()
        assert not aberta

    asyncio.run(uma_volta())




_ate_e2, _instalar_ligada_e2 = _ate_e1, _instalar_ligada


_publicar_e2, _rodando_e2 = _publicar, _rodando


_QUE_CAI = "import sys\nsys.exit(1)\n"


_ESTAVEL_UMA_VEZ = (
    "import os, sys, time\n"
    "if not os.path.exists('marca'):\n"
    "    open('marca', 'w').close()\n"
    "    time.sleep(1.0)\n"
    "sys.exit(1)\n"
)


_ESPERAS_CURTAS = (0.0, 0.0, 0.0)


def _publicar_com(origem, versao, corpo):
    (origem / "mod.py").write_text(corpo, encoding="utf-8")
    return _publicar_e2(origem, versao)


def test_com_jogo_aberto_a_atualizacao_sozinha_espera_e_sem_jogo_abre(lar_e1, remoto):
    _instalar_ligada_e2(lar_e1, remoto, intervalo_da_atualizacao_s=0.0)
    com_jogo = [True]
    sup = _supervisor_rapido(lar_e1, jogo_aberto=lambda: com_jogo[0])

    async def corrida():
        await sup.reconciliar()
        try:
            await _ate_e2(lambda: _rodando_e2(sup))
            _publicar_e2(remoto, "0.2.0")
            sup._talvez_atualizar()
            assert sup._atualizando is not None
            assert await sup._atualizando is False
            assert ler_registro(lar_e1.registro)["exemplo"].versao == "0.1.0"
            com_jogo[0] = False
            sup._talvez_atualizar()
            assert sup._atualizando is not None
            assert await sup._atualizando is True
            assert ler_registro(lar_e1.registro)["exemplo"].versao == "0.2.0"
        finally:
            await sup.parar()

    asyncio.run(corrida())


def test_so_a_extensao_com_processo_espera_o_jogo(lar_e1, remoto):
    _instalar_ligada_e2(lar_e1, remoto, ligada=False, intervalo_da_atualizacao_s=0.0)
    sup = _supervisor_rapido(lar_e1, jogo_aberto=lambda: True)

    async def corrida():
        await sup.reconciliar()
        try:
            _publicar_e2(remoto, "0.2.0")
            sup._talvez_atualizar()
            assert sup._atualizando is not None
            assert await sup._atualizando is True
            assert ler_registro(lar_e1.registro)["exemplo"].versao == "0.2.0"
        finally:
            await sup.parar()

    asyncio.run(corrida())


def test_a_versao_nova_que_cai_ao_abrir_volta_para_a_anterior(lar_e1, remoto):
    _instalar_ligada_e2(lar_e1, remoto, intervalo_da_atualizacao_s=0.2)
    antiga = ler_registro(lar_e1.registro)["exemplo"].commit
    sup = _supervisor_rapido(lar_e1, esperas=_ESPERAS_CURTAS, jogo_aberto=lambda: False)

    async def corrida():
        await sup.iniciar()
        try:
            await _ate_e2(lambda: _rodando_e2(sup))
            ruim = _publicar_com(remoto, "0.2.0", _QUE_CAI)
            await _ate_e2(lambda: ler_registro(lar_e1.registro)["exemplo"].commit_esperando == ruim)
            await _ate_e2(lambda: _rodando_e2(sup))
            entrada = ler_registro(lar_e1.registro)["exemplo"]
            assert (entrada.versao, entrada.commit) == ("0.1.0", antiga)
            assert entrada.versao_esperando == "0.2.0" and entrada.ligada
            assert entrada.motivo_da_espera == (
                "A versão 0.2.0 caiu ao abrir; voltou para a 0.1.0.")
            assert not entrada.em_prova and not entrada.commit_anterior
            assert manifesto_instalado("exemplo", lugares=lar_e1).versao == "0.1.0"
            assert "sys.exit" not in (lar_e1.codigo / "exemplo" / "mod.py").read_text("utf-8")
            assert not (lar_e1.codigo / ".exemplo.anterior").exists()
            assert commit_novo(entrada) is None
            await asyncio.sleep(0.6)
            assert ler_registro(lar_e1.registro)["exemplo"].versao == "0.1.0"
        finally:
            await sup.parar()

    asyncio.run(corrida())


def test_a_versao_que_ficou_estavel_nao_volta_quando_cai_depois(lar_e1, remoto):
    _instalar_ligada_e2(lar_e1, remoto, intervalo_da_atualizacao_s=0.2)
    sup = _supervisor_rapido(
        lar_e1, esperas=_ESPERAS_CURTAS, estavel_s=0.4, jogo_aberto=lambda: False)

    async def corrida():
        await sup.iniciar()
        try:
            await _ate_e2(lambda: _rodando_e2(sup))
            nova = _publicar_com(remoto, "0.2.0", _ESTAVEL_UMA_VEZ)
            await _ate_e2(lambda: ler_registro(lar_e1.registro)["exemplo"].commit == nova)
            await _ate_e2(lambda: (e := sup.estado_de("exemplo")) is not None
                       and e.estado == "parou", prazo=20.0)
            entrada = ler_registro(lar_e1.registro)["exemplo"]
            assert (entrada.versao, entrada.commit) == ("0.2.0", nova)
            assert not entrada.em_prova and entrada.versao_esperando == ""
        finally:
            await sup.parar()

    asyncio.run(corrida())


_ACEITE_DA_NOVA = {
    "ref": "v0.2.0",
    "permissoes_aceitas": ["bluetooth", "rede"],
    "aparelhos_aceitos": ["aa:bb:cc:00:00:01"],
    "alcances_aceitos": ["rede:servidor.exemplo"],
    "aviso_aceito": "o aviso da 0.2.0",
    "preparo_aceito": ["pip install exemplo"],
}


def _atualizar_e_dar_o_sim_a_nova(lar_e1, remoto):
    _instalar_ligada_e2(lar_e1, remoto, ligada=False)
    antes = ler_registro(lar_e1.registro)["exemplo"].model_dump()
    nova = _publicar_e2(remoto, "0.2.0")
    instalador.atualizar("exemplo", lugares=lar_e1)
    registro = ler_registro(lar_e1.registro)
    for campo, valor in _ACEITE_DA_NOVA.items():
        setattr(registro["exemplo"], campo, valor)
    gravar_registro(lar_e1.registro, registro)
    return {campo: antes[campo] for campo in _ACEITE_DA_NOVA}, nova


def test_a_volta_devolve_o_aceite_que_valia_na_versao_guardada(lar_e1, remoto):
    de_antes, nova = _atualizar_e_dar_o_sim_a_nova(lar_e1, remoto)
    assert de_antes != _ACEITE_DA_NOVA
    devolvida = instalador.voltar_para_a_anterior(lar_e1, "exemplo", nova)
    assert devolvida is not None and devolvida.versao == "0.1.0"
    gravada = ler_registro(lar_e1.registro)["exemplo"]
    assert {campo: getattr(gravada, campo) for campo in _ACEITE_DA_NOVA} == de_antes
    assert gravada.aceite_anterior is None


def test_a_versao_provada_guarda_o_aceite_de_antes(lar_e1, remoto):
    _de_antes, nova = _atualizar_e_dar_o_sim_a_nova(lar_e1, remoto)
    assert ler_registro(lar_e1.registro)["exemplo"].aceite_anterior is not None
    instalador.dar_por_provada(lar_e1, "exemplo", nova)
    gravada = ler_registro(lar_e1.registro)["exemplo"]
    assert gravada.aceite_anterior is not None and not gravada.em_prova
    assert {campo: getattr(gravada, campo) for campo in _ACEITE_DA_NOVA} == _ACEITE_DA_NOVA


def test_a_guarda_e_uma_so_e_sai_com_a_remocao(lar_e1, remoto):
    _instalar_ligada_e2(lar_e1, remoto, ligada=False)
    primeira = ler_registro(lar_e1.registro)["exemplo"].commit
    segunda = _publicar_e2(remoto, "0.2.0")
    instalador.atualizar("exemplo", lugares=lar_e1)
    guarda = lar_e1.codigo / ".exemplo.anterior"
    entrada = ler_registro(lar_e1.registro)["exemplo"]
    assert (entrada.versao_anterior, entrada.commit_anterior) == ("0.1.0", primeira)
    assert entrada.em_prova and guarda.is_dir()
    _publicar_e2(remoto, "0.3.0")
    instalador.atualizar("exemplo", lugares=lar_e1)
    entrada = ler_registro(lar_e1.registro)["exemplo"]
    assert (entrada.versao_anterior, entrada.commit_anterior) == ("0.2.0", segunda)
    assert "0.2.0" in (guarda / "hefesto-mod.json").read_text("utf-8")
    assert str(guarda) in conferir_remocao("exemplo", lugares=lar_e1)
    assert remover("exemplo", lugares=lar_e1) == []
    assert not guarda.exists()


_O_PREPARO = """#!/bin/sh
modo=$(cat modo)
echo "preparando"
case "$modo" in
  falha) echo "faltou a rede"; exit 3 ;;
  demora) echo $$ > "$HEFESTO_MOD_DADOS/pid"; exec sleep 60 ;;
esac
printf '%s\\n%s\\n' "$HOME" "$PWD" > "$HEFESTO_MOD_DADOS/preparado"
env > "$HEFESTO_MOD_DADOS/ambiente"
"""


_PREPARAR = ["sh", "prepara.sh"]


@pytest.fixture
def lar_e3(tmp_path, monkeypatch):
    casa, execucao = tmp_path / "casa", tmp_path / "run"
    for pasta in (casa, execucao):
        pasta.mkdir(mode=0o700)
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(execucao))
    for chave, pasta in (("XDG_CONFIG_HOME", ".config"), ("XDG_DATA_HOME", ".local/share"),
                         ("XDG_STATE_HOME", ".local/state"), ("XDG_CACHE_HOME", ".cache")):
        monkeypatch.setenv(chave, str(casa / pasta))
    monkeypatch.setenv("SEGREDO_DA_SESSAO", "nao-vaza")
    lugares = Lugares.do_xdg()
    for caminho in (lugares.codigo, lugares.dados, lugares.registro, lugares.estado):
        assert str(caminho).startswith(str(tmp_path))
    return lugares


def _fonte_e3(base, versao="0.1.0", modo="fica", **mais):
    pasta = base / "fonte-exemplo"
    pasta.mkdir(parents=True, exist_ok=True)
    corpo = {
        "id": "exemplo", "nome": "Exemplo", "versao": versao,
        "api": ">=1,<3", "licenca": "MIT", "tipos": ["processo"],
        "processo": {"executar": ["python3", "mod.py"]},
        "permissoes": [],
        "preparar": _PREPARAR,
    }
    corpo.update(mais)
    corpo = {k: v for k, v in corpo.items() if v is not None}
    (pasta / "hefesto-mod.json").write_text(json.dumps(corpo), encoding="utf-8")
    (pasta / "mod.py").write_text("import time\nwhile True:\n    time.sleep(1)\n", encoding="utf-8")
    (pasta / "prepara.sh").write_text(_O_PREPARO, encoding="utf-8")
    (pasta / "modo").write_text(modo, encoding="utf-8")
    return pasta


def _preparado(lar_e3):
    return lar_e3.dados / "exemplo" / "preparado"


def _entrada(lar_e3):
    return ler_registro(lar_e3.registro)["exemplo"]


def _ligar(lar_e3, aviso=""):
    vistas = manifesto_instalado("exemplo", lugares=lar_e3).permissoes
    return ligar("exemplo", permissoes_vistas=vistas, aviso_visto=aviso, lugares=lar_e3)


@pytest.mark.parametrize(("preparar", "pedaco"), [
    ([], "lista vazia"),
    (["/bin/sh", "x"], "fora da pasta"),
    (["../fora.sh"], "fora da pasta"),
    (["  "], "começa vazio"),
])
def test_o_preparar_fora_da_pasta_e_recusado(tmp_path, preparar, pedaco):
    with pytest.raises(ManifestoRecusadoError, match=pedaco):
        ler_manifesto(_fonte_e3(tmp_path, preparar=preparar))


def test_o_manifesto_sem_preparar_segue_valendo(tmp_path):
    assert ler_manifesto(_fonte_e3(tmp_path, preparar=None)).preparar is None


def test_o_preparo_roda_fora_da_caixa_como_quem_usa(lar_e3, tmp_path):
    instalar(str(_fonte_e3(tmp_path)), lugares=lar_e3)
    feito = _ligar(lar_e3)

    casa, pasta = _preparado(lar_e3).read_text(encoding="utf-8").splitlines()
    assert casa == os.environ["HOME"]
    assert Path(pasta) == lar_e3.codigo / "exemplo"
    ambiente = (lar_e3.dados / "exemplo" / "ambiente").read_text(encoding="utf-8")
    assert f"HEFESTO_MOD_DADOS={lar_e3.dados / 'exemplo'}" in ambiente.splitlines()
    assert "HEFESTO_MOD_ID=exemplo" in ambiente.splitlines()
    assert "SEGREDO_DA_SESSAO" not in ambiente
    diario = lar_e3.pasta_do_diario("exemplo") / DIARIO_DO_PREPARO
    assert "preparando" in diario.read_text(encoding="utf-8")
    entrada = _entrada(lar_e3)
    assert entrada.preparada_em == entrada.instalada_em == feito.instalada_em
    assert entrada.preparo_aceito == _PREPARAR and entrada.motivo_do_preparo == ""


def test_a_primeira_instalacao_deixa_o_preparo_para_o_ligar(lar_e3, tmp_path):
    instalar(str(_fonte_e3(tmp_path)), lugares=lar_e3)
    assert not _preparado(lar_e3).exists()
    entrada = _entrada(lar_e3)
    assert not entrada.ligada and entrada.preparada_em == "" and entrada.preparo_aceito == []
    instalar(str(_fonte_e3(tmp_path, versao="1.1.0")), lugares=lar_e3)
    assert not _preparado(lar_e3).exists()


def test_atualizar_para_a_versao_nova_roda_o_preparo_de_novo(lar_e3, tmp_path):
    fonte = _fonte_e3(tmp_path)
    instalar(str(fonte), lugares=lar_e3)
    _ligar(lar_e3)
    _preparado(lar_e3).unlink()

    _fonte_e3(tmp_path, versao="0.2.0")
    feito = atualizar("exemplo", lugares=lar_e3)

    assert _preparado(lar_e3).is_file()
    entrada = _entrada(lar_e3)
    assert feito.entrada.versao == entrada.versao == "0.2.0"
    assert entrada.ligada
    assert entrada.preparada_em == entrada.instalada_em


_ANOTA_O_PREPARO = """#!/bin/sh
test -f ./falha && { echo "faltou a peça"; exit 4; }
echo volta >> "$HEFESTO_MOD_DADOS/voltas"
cp "$HEFESTO_MOD_OPCOES" "$HEFESTO_MOD_DADOS/vistas" 2>/dev/null || echo '{}' > "$HEFESTO_MOD_DADOS/vistas"
touch "$HOME/.local/share/longshot/versions/1/posto-pelo-preparo"
while test -f ./segura; do sleep 0.05; done
"""
_CHAVES_DO_PREPARO = [
    {"id": "sdl3", "rotulo": "SDL3", "tipo": "ligado", "padrao": False},
    {"id": "forca", "rotulo": "Força", "tipo": "deslizante", "minimo": 0, "maximo": 100, "passo": 1,
     "padrao": 50}]
_LANCADOR_DO_PREPARO = {
    "rotulo": "Longshot", "atalhos": ["longshot"], "janelas": ["dev.longshot"],
    "processos": ["Longshot"], "leitor": {
        "executar": ["python3", "mod.py"], "prazo_s": 5, "fontes": [
            ".local/share/longshot/versions/*", ".local/share/longshot/profiles"]}}


def _de_novo(lugares, tmp_path, **mais):
    versoes = Path(os.environ["HOME"]) / ".local/share/longshot/versions"
    (versoes / "1").mkdir(parents=True)
    (versoes.parent / "profiles").mkdir()
    corpo = {"tipos": ["processo", "lancador"], "permissoes": ["lancador"], "opcoes": _CHAVES_DO_PREPARO,
             "processo": {"executar": ["python3", "mod.py"],
                          "fontes": [".local/share/longshot/profiles"]},
             "lancador": _LANCADOR_DO_PREPARO,
             "preparar_de_novo": {"opcoes": ["sdl3"], "fontes": True}, **mais}
    fonte = _fonte_e3(tmp_path, **corpo)
    (fonte / "prepara.sh").write_text(_ANOTA_O_PREPARO, encoding="utf-8")
    instalar(str(fonte), lugares=lugares)
    manifesto = manifesto_instalado("exemplo", lugares=lugares)
    ligar("exemplo", permissoes_vistas=instalador.pedidos_do_sim(manifesto), lugares=lugares)
    return manifesto


def _voltas(lugares):
    arquivo = lugares.dados / "exemplo" / "voltas"
    return len(arquivo.read_text(encoding="utf-8").splitlines()) if arquivo.exists() else 0


def _refaz(lugares):
    return instalador.refazer_o_preparo("exemplo", lugares=lugares, parar=threading.Event())


@pytest.mark.parametrize(("mais", "pedaco"), [
    ({"preparar": None}, "pede o preparar"),
    ({"preparar_de_novo": {}}, "não diz quando"),
    ({"preparar_de_novo": {"opcoes": ["outra"]}}, "não existe"),
    ({"preparar_de_novo": {"opcoes": ["sdl3", "sdl3"]}}, "repetida"),
    ({"preparar_de_novo": {"opcoes": ["css"]}}, "fora da lista"),
    ({"preparar_de_novo": {"opcoes": ["sdl3"]}, "chave": "sdl3",
      "permissoes": ["publicar:acessorios.estado"], "api": ">=2,<3"}, "é a chave"),
    ({"preparar_de_novo": {"fontes": True}}, "lancador.leitor"),
    ({"preparar_de_novo": {"opcoes": ["sdl3"], "comando": ["x"]}}, "comando"),
])
def test_o_preparar_de_novo_so_marca_o_que_a_extensao_declara(tmp_path, mais, pedaco):
    corpo = {"opcoes": [*_CHAVES_DO_PREPARO, {"id": "css", "rotulo": "Página", "tipo": "endereco"}],
             "preparar_de_novo": {"opcoes": ["sdl3"]}, **mais}
    with pytest.raises(ManifestoRecusadoError, match=pedaco):
        ler_manifesto(_fonte_e3(tmp_path, **corpo))


def test_a_opcao_marcada_que_muda_roda_o_preparo_uma_vez_com_o_valor_novo(lar_e3, tmp_path):
    manifesto = _de_novo(lar_e3, tmp_path)
    assert "Roda de novo quando muda: «SDL3», os arquivos do jogo." in instalador.frase_do_preparo(manifesto)
    assert _voltas(lar_e3) == 1 and instalador.pede_o_preparo("exemplo", lar_e3) is None
    opcoes.guardar(manifesto, "forca", 80, lar_e3)
    assert _refaz(lar_e3) is None and _voltas(lar_e3) == 1

    opcoes.guardar(manifesto, "sdl3", True, lar_e3)
    assert instalador.pede_o_preparo("exemplo", lar_e3).por == "opcoes"
    assert _refaz(lar_e3) == "" and _voltas(lar_e3) == 2
    vistas = json.loads((lar_e3.dados / "exemplo" / "vistas").read_text(encoding="utf-8"))
    assert vistas["sdl3"] is True
    assert _refaz(lar_e3) is None and _voltas(lar_e3) == 2 and _entrada(lar_e3).ligada


def test_a_versao_nova_do_jogo_pede_o_preparo_e_o_que_a_extensao_escreve_nao(lar_e3, tmp_path):
    _de_novo(lar_e3, tmp_path)
    casa = Path(os.environ["HOME"]) / ".local/share/longshot"
    (casa / "profiles" / "ajuste.json").write_text("{}", encoding="utf-8")
    assert instalador.pede_o_preparo("exemplo", lar_e3) is None
    (casa / "versions" / "2").mkdir()
    assert instalador.pede_o_preparo("exemplo", lar_e3).por == "fontes"
    assert _refaz(lar_e3) == "" and instalador.pede_o_preparo("exemplo", lar_e3) is None


@pytest.mark.parametrize("campo", ["ligada", "preparo_aceito", "desfazer_aceito", "preparada_em",
                                   "alcances_aceitos"])
def test_sem_o_sim_do_preparo_nada_roda_de_novo(lar_e3, tmp_path, campo):
    manifesto = _de_novo(lar_e3, tmp_path)
    opcoes.guardar(manifesto, "sdl3", True, lar_e3)
    torto = {"ligada": False, "preparo_aceito": ["sh", "outro.sh"], "desfazer_aceito": ["sh", "x.sh"],
             "preparada_em": "", "alcances_aceitos": []}[campo]
    instalador.mudar_o_registro(lar_e3, lambda r: setattr(r["exemplo"], campo, torto))
    assert _refaz(lar_e3) is None and _voltas(lar_e3) == 1


def test_a_opcao_marcada_e_uma_so_para_todo_jogo(lar_e3, tmp_path):
    manifesto = _de_novo(lar_e3, tmp_path)
    por_id = {o.id: o for o in manifesto.opcoes}
    assert opcoes.vale_por_jogo(manifesto, por_id["forca"])
    assert not opcoes.vale_por_jogo(manifesto, por_id["sdl3"])


def test_o_preparo_de_novo_que_falha_desliga_e_o_parado_nao(lar_e3, tmp_path):
    manifesto = _de_novo(lar_e3, tmp_path)
    opcoes.guardar(manifesto, "sdl3", True, lar_e3)
    parado = threading.Event()
    parado.set()
    codigo = lar_e3.codigo / "exemplo"
    (codigo / "segura").touch()
    assert instalador.refazer_o_preparo("exemplo", lugares=lar_e3, parar=parado) is None
    entrada = _entrada(lar_e3)
    assert entrada.ligada and entrada.motivo_do_preparo == ""
    assert instalador.pede_o_preparo("exemplo", lar_e3) is not None

    (codigo / "segura").unlink()
    (codigo / "falha").touch()
    assert "faltou a peça" in _refaz(lar_e3)
    entrada = _entrada(lar_e3)
    assert not entrada.ligada and "código 4" in entrada.motivo_do_preparo


def test_o_manifesto_trocado_depois_da_conferencia_nao_roda_o_comando_novo(
        lar_e3, tmp_path, monkeypatch):
    manifesto = _de_novo(lar_e3, tmp_path)
    opcoes.guardar(manifesto, "sdl3", True, lar_e3)
    codigo = lar_e3.codigo / "exemplo"
    alheio = tmp_path / "alheio"
    (codigo / "outro.sh").write_text(f"touch {alheio}\n", encoding="utf-8")
    pede = instalador.pede_o_preparo

    def pede_e_troca(*args):
        pedido = pede(*args)
        corpo = json.loads((codigo / "hefesto-mod.json").read_text(encoding="utf-8"))
        corpo["preparar"] = ["sh", "outro.sh"]
        (codigo / "hefesto-mod.json").write_text(json.dumps(corpo), encoding="utf-8")
        instalador.mudar_o_registro(
            lar_e3, lambda r: setattr(r["exemplo"], "preparo_aceito", ["sh", "dito.sh"]))
        return pedido

    monkeypatch.setattr(instalador, "pede_o_preparo", pede_e_troca)
    assert _refaz(lar_e3) == "" and _voltas(lar_e3) == 2 and not alheio.exists()
    assert _entrada(lar_e3).preparo_aceito == ["sh", "dito.sh"]


@pytest.mark.parametrize("gesto", ["voltar", "voltar_sozinha", "remover", "instalar", "ligar"])
def test_quem_troca_o_codigo_espera_o_preparo_acabar(lar_e3, tmp_path, monkeypatch, gesto):
    manifesto = _de_novo(lar_e3, tmp_path)
    atualizar("exemplo", lugares=lar_e3)
    opcoes.guardar(manifesto, "sdl3", True, lar_e3)
    monkeypatch.setattr(instalador, "PRAZO_DA_VEZ_DO_CODIGO_S", 0.1)
    codigo = lar_e3.codigo / "exemplo"
    (codigo / "segura").touch()
    inode, antes = codigo.stat().st_ino, _voltas(lar_e3)
    aberta = os.open(codigo, os.O_RDONLY | os.O_DIRECTORY)
    fio = threading.Thread(target=_refaz, args=(lar_e3,))
    fio.start()
    try:
        limite = time.monotonic() + 10
        while _voltas(lar_e3) == antes and time.monotonic() < limite:
            time.sleep(0.02)
        entrada = _entrada(lar_e3)
        with pytest.raises(InstalacaoRecusadaError, match="outra mudança"):
            {"voltar": lambda: instalador.voltar("exemplo", lugares=lar_e3),
             "voltar_sozinha": lambda: instalador.voltar_para_a_anterior(
                 lar_e3, "exemplo", entrada.commit),
             "remover": lambda: remover("exemplo", lugares=lar_e3),
             "instalar": lambda: atualizar("exemplo", lugares=lar_e3),
             "ligar": lambda: ligar("exemplo", lugares=lar_e3,
                                    permissoes_vistas=instalador.pedidos_do_sim(manifesto)),
             }[gesto]()
        assert codigo.stat().st_ino == inode
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink("segura", dir_fd=aberta)
        os.close(aberta)
        fio.join(10)


def test_a_volta_do_servico_para_antes_o_preparo_que_roda(lar_e3, tmp_path):
    manifesto = _de_novo(lar_e3, tmp_path)
    instalador.atualizar("exemplo", lugares=lar_e3)
    ligar("exemplo", permissoes_vistas=instalador.pedidos_do_sim(manifesto), lugares=lar_e3)
    (lar_e3.codigo / "exemplo" / "segura").touch()

    async def corrida(servico):
        await asyncio.to_thread(opcoes.guardar, manifesto, "sdl3", True, lar_e3)
        await _ate_e1(lambda: servico._preparando == "exemplo")
        servico._registro_lido["exemplo"] = servico._registro_lido["exemplo"].model_copy(
            update={"em_prova": True})
        await asyncio.wait_for(servico._voltar_para_a_anterior("exemplo"), 8)
        assert servico._preparo.done()

    _no_servico(lar_e3, corrida)


def test_a_extensao_removida_leva_as_travas_dela(lar_e3, tmp_path):
    manifesto = _de_novo(lar_e3, tmp_path)
    opcoes.guardar(manifesto, "sdl3", True, lar_e3)
    pasta = lar_e3.registro.parent
    assert len(list(pasta.glob("mods.json.exemplo.*"))) == 2
    assert remover("exemplo", lugares=lar_e3) == []
    assert list(pasta.glob("mods.json.exemplo.*")) == []


def test_quem_esperava_a_trava_apagada_toma_a_que_vale(lar_e3):
    lugar = instalador.lugar_da_vez("exemplo", lar_e3, "codigo")
    tomadas = []
    with instalador._a_vez_do_codigo("exemplo", lar_e3, "x"):
        fio = threading.Thread(target=lambda: tomadas.append(
            instalador._tomar_a_vez(lugar, time.monotonic() + 10)))
        fio.start()
        time.sleep(0.2)
        lugar.unlink()
    fio.join(10)
    try:
        assert os.path.samestat(os.fstat(tomadas[0]), lugar.stat())
    finally:
        os.close(tomadas[0])


def test_a_trava_que_sempre_troca_de_lugar_desiste_no_prazo(lar_e3, monkeypatch):
    lugar = instalador.lugar_da_vez("exemplo", lar_e3, "codigo")
    lugar.parent.mkdir(parents=True, exist_ok=True)
    voltas = []
    monkeypatch.setattr(instalador, "_segue_no_lugar",
                        lambda *_: len(voltas) > 5000 or voltas.append(1))
    assert instalador._tomar_a_vez(lugar, time.monotonic()) is None


def _solta(lugares):
    fio = threading.Thread(target=(lugares.codigo / "exemplo" / "segura").unlink, args=(True,))
    fio.start()
    fio.join()


def _no_servico(lugares, corrida, **mais):
    async def inteira():
        servico = _supervisor_rapido(lugares, **mais)
        await servico.iniciar()
        try:
            await _ate_e1(lambda: _rodando(servico))
            await corrida(servico)
        finally:
            _solta(lugares)
            await servico.parar()

    asyncio.run(inteira())


def test_o_servico_prepara_de_novo_sem_reabrir_a_extensao_e_o_agora_o_diz(lar_e3, tmp_path):
    from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin

    manifesto = _de_novo(lar_e3, tmp_path)
    segura = lar_e3.codigo / "exemplo" / "segura"
    segura.touch()

    async def corrida(servico):
        ipc = SimpleNamespace(daemon=SimpleNamespace(_mods_supervisor=servico),
                              _mod_do_pedido=lambda p: p["mod"])

        async def agora():
            return await IpcHandlersMixin._handle_mods_agora(ipc, {"mod": "exemplo"})

        antes = _pid(servico)
        assert "preparando" not in await agora()
        await asyncio.to_thread(opcoes.guardar, manifesto, "sdl3", True, lar_e3)
        assert (await agora())["preparando"] is True
        await _ate_e1(lambda: _voltas(lar_e3) == 2)
        no_meio = await agora()
        await asyncio.sleep(0.5)
        juntas = _voltas(lar_e3)
        await asyncio.to_thread(opcoes.guardar, manifesto, "sdl3", False, lar_e3)
        _solta(lar_e3)
        assert no_meio["preparando"] is True and juntas == 2
        await _ate_e1(lambda: _voltas(lar_e3) == 3 and not servico._preparando)
        await asyncio.sleep(0.3)
        assert _voltas(lar_e3) == 3 and _pid(servico) == antes
        assert "preparando" not in await agora()

    _no_servico(lar_e3, corrida)


def test_as_fontes_que_mudam_esperam_parar_e_o_jogo_fechar(lar_e3, tmp_path, monkeypatch):
    _de_novo(lar_e3, tmp_path)
    monkeypatch.setattr(sup, "ESPERA_DAS_FONTES_S", 0.4)
    nova = Path(os.environ["HOME"]) / ".local/share/longshot/versions/2"
    jogo = [True]

    async def corrida(servico):
        await asyncio.to_thread(nova.mkdir)
        await asyncio.sleep(0.8)
        assert _voltas(lar_e3) == 1
        await asyncio.to_thread(nova.with_name("3").mkdir)
        jogo[0] = False
        await asyncio.sleep(0.2)
        assert _voltas(lar_e3) == 1
        await _ate_e1(lambda: _voltas(lar_e3) == 2)
        await asyncio.sleep(0.6)
        assert _voltas(lar_e3) == 2

    _no_servico(lar_e3, corrida, jogo_aberto=lambda: jogo[0])


def test_as_fontes_que_nao_param_de_mudar_esperam_o_descanso_e_a_escolha_nao(
        lar_e3, tmp_path, monkeypatch):
    manifesto = _de_novo(lar_e3, tmp_path)
    monkeypatch.setattr(sup, "ESPERA_DAS_FONTES_S", 0.1)
    versoes = Path(os.environ["HOME"]) / ".local/share/longshot/versions"

    async def corrida(servico):
        await asyncio.to_thread((versoes / "2").mkdir)
        await _ate_e1(lambda: _voltas(lar_e3) == 2 and not servico._preparando)
        await asyncio.to_thread((versoes / "3").mkdir)
        await asyncio.sleep(0.8)
        assert _voltas(lar_e3) == 2
        await asyncio.to_thread(opcoes.guardar, manifesto, "sdl3", True, lar_e3)
        await _ate_e1(lambda: _voltas(lar_e3) == 3 and not servico._preparando)
        await asyncio.to_thread((versoes / "4").mkdir)
        servico._fontes_so_depois.clear()
        await _ate_e1(lambda: _voltas(lar_e3) == 4)

    _no_servico(lar_e3, corrida)


def test_desligar_no_meio_para_o_preparo_e_o_religar_o_refaz(lar_e3, tmp_path):
    manifesto = _de_novo(lar_e3, tmp_path)
    segura = lar_e3.codigo / "exemplo" / "segura"
    segura.touch()

    async def corrida(servico):
        await asyncio.to_thread(opcoes.guardar, manifesto, "sdl3", True, lar_e3)
        await _ate_e1(lambda: _voltas(lar_e3) == 2)
        await asyncio.to_thread(instalador.desligar, "exemplo", lugares=lar_e3)
        await _ate_e1(lambda: not servico._preparando)
        _solta(lar_e3)
        assert not _entrada(lar_e3).ligada and _entrada(lar_e3).motivo_do_preparo == ""
        await asyncio.to_thread(
            ligar, "exemplo", permissoes_vistas=instalador.pedidos_do_sim(manifesto), lugares=lar_e3)
        await _ate_e1(lambda: _voltas(lar_e3) == 3)

    _no_servico(lar_e3, corrida)


def test_o_valor_que_a_extensao_diz_nao_roda_o_preparo(lar_e3, tmp_path, monkeypatch):
    manifesto = _de_novo(lar_e3, tmp_path)
    marcar = sup.dar_as_opcoes_por_preparadas
    monkeypatch.setattr(sup, "dar_as_opcoes_por_preparadas",
                        lambda *args: (time.sleep(0.3), marcar(*args)))

    async def corrida(servico):
        servico.vez_da_escolha_s = 0.0
        servico._ouvir_os_valores("exemplo", {"sdl3": True})
        await _ate_e1(lambda: opcoes.ler(manifesto, lar_e3)["sdl3"] is True)
        await asyncio.sleep(0.5)
        assert _voltas(lar_e3) == 1

    _no_servico(lar_e3, corrida)


def test_o_valor_dito_durante_o_preparo_espera_o_fim_e_nao_o_faz_rodar_em_laco(lar_e3, tmp_path):
    manifesto = _de_novo(lar_e3, tmp_path)
    (lar_e3.codigo / "exemplo" / "segura").touch()

    async def corrida(servico):
        servico.vez_da_escolha_s = 0.0
        await asyncio.to_thread(opcoes.guardar, manifesto, "sdl3", True, lar_e3)
        await _ate_e1(lambda: _voltas(lar_e3) == 2)
        servico._ouvir_os_valores("exemplo", {"sdl3": False})
        await asyncio.sleep(0.4)
        assert opcoes.ler(manifesto, lar_e3)["sdl3"] is True
        _solta(lar_e3)
        await _ate_e1(lambda: opcoes.ler(manifesto, lar_e3)["sdl3"] is False)
        await asyncio.sleep(0.6)
        assert _voltas(lar_e3) == 2 and not servico._preparando

    _no_servico(lar_e3, corrida)


def test_o_valor_dito_nao_engole_a_troca_da_pessoa_que_ainda_espera_o_preparo(lar_e3, tmp_path):
    duas = [*_CHAVES_DO_PREPARO, {"id": "outra", "rotulo": "Outra", "tipo": "ligado", "padrao": False}]
    manifesto = _de_novo(lar_e3, tmp_path, opcoes=duas,
                         preparar_de_novo={"opcoes": ["sdl3", "outra"]})

    async def corrida(servico):
        servico.vez_da_escolha_s = 0.0
        servico._preparo_so_depois["exemplo"] = time.monotonic() + 60
        await asyncio.to_thread(opcoes.guardar, manifesto, "sdl3", True, lar_e3)
        servico._ouvir_os_valores("exemplo", {"outra": True})
        await _ate_e1(lambda: opcoes.ler(manifesto, lar_e3)["outra"] is True)
        await asyncio.wait_for(servico._vigiadas["exemplo"].adotando, 5)
        servico._preparo_so_depois.clear()
        await servico.conferir_o_preparo("exemplo")
        await _ate_e1(lambda: _voltas(lar_e3) == 2)

    _no_servico(lar_e3, corrida)


def test_a_extensao_que_alterna_o_valor_sem_parar_nao_grava_sem_parar(lar_e3, tmp_path, monkeypatch):
    _de_novo(lar_e3, tmp_path)
    gravadas, adotar = [], opcoes.adotar

    def _conta(manifesto, ditos, *resto):
        gravadas.append(ditos)
        return adotar(manifesto, ditos, *resto)

    monkeypatch.setattr(opcoes, "adotar", _conta)

    async def corrida(servico):
        servico.vez_da_escolha_s, servico.pausa_entre_valores_s = 0.0, 60.0
        servico._ouvir_os_valores("exemplo", {"forca": 31})
        await _ate_e1(lambda: opcoes.ler(servico._vigiadas["exemplo"].manifesto,
                                         lar_e3)["forca"] == 31)
        for n in range(30):
            servico._ouvir_os_valores("exemplo", {"forca": n})
            await asyncio.sleep(0.02)
        assert gravadas == [{"forca": 31}]

    _no_servico(lar_e3, corrida)


def test_a_copia_das_opcoes_so_se_escreve_na_vez_delas(lar_e3, tmp_path, monkeypatch):
    manifesto = _de_novo(lar_e3, tmp_path)
    copiar, livres = opcoes.deixar_a_copia, []

    def _olha(*args, **mais):
        try:
            with instalador.a_vez_da_extensao("exemplo", lar_e3, "opcoes", prazo=0, recusa="x"):
                livres.append(True)
        except InstalacaoRecusadaError:
            livres.append(False)
        copiar(*args, **mais)

    monkeypatch.setattr(opcoes, "deixar_a_copia", _olha)
    assert instalador._preparar(lar_e3, manifesto) == ""
    opcoes.deixar_o_em_cena("exemplo", lar_e3, "steam:1", manifesto)
    opcoes.guardar(manifesto, "sdl3", True, lar_e3)
    assert len(livres) >= 3 and not any(livres)


def test_o_preparo_parado_no_meio_se_refaz_mesmo_com_a_opcao_de_volta(lar_e3, tmp_path):
    manifesto = _de_novo(lar_e3, tmp_path)
    opcoes.guardar(manifesto, "sdl3", True, lar_e3)
    parado = threading.Event()
    parado.set()
    segura = lar_e3.codigo / "exemplo" / "segura"
    segura.touch()
    assert instalador.refazer_o_preparo("exemplo", lugares=lar_e3, parar=parado) is None
    segura.unlink()
    antes = _voltas(lar_e3)
    opcoes.guardar(manifesto, "sdl3", False, lar_e3)
    assert _refaz(lar_e3) == "" and _voltas(lar_e3) == antes + 1
    assert instalador.pede_o_preparo("exemplo", lar_e3) is None


def test_o_preparo_que_falha_deixa_a_extensao_desligada_com_o_motivo(lar_e3, tmp_path):
    fonte = _fonte_e3(tmp_path)
    instalar(str(fonte), lugares=lar_e3)
    _ligar(lar_e3)

    _fonte_e3(tmp_path, versao="0.2.0", modo="falha")
    with pytest.raises(InstalacaoRecusadaError, match="faltou a rede") as recusa:
        atualizar("exemplo", lugares=lar_e3)

    assert "ficou desligada" in recusa.value.frase
    entrada = _entrada(lar_e3)
    assert entrada.versao == "0.2.0"
    assert not entrada.ligada
    assert "código 3" in entrada.motivo_do_preparo and entrada.preparada_em == ""

    with pytest.raises(InstalacaoRecusadaError, match="faltou a rede"):
        _ligar(lar_e3)
    assert not _entrada(lar_e3).ligada
    (lar_e3.codigo / "exemplo" / "modo").write_text("fica", encoding="utf-8")
    _ligar(lar_e3)
    entrada = _entrada(lar_e3)
    assert entrada.ligada and entrada.motivo_do_preparo == "" and _preparado(lar_e3).is_file()


def test_o_preparo_novo_numa_atualizacao_sozinha_espera_o_atualizar(lar_e3, tmp_path):
    fonte = _fonte_e3(tmp_path, preparar=None)
    instalar(str(fonte), lugares=lar_e3)
    _ligar(lar_e3)

    _fonte_e3(tmp_path, versao="0.2.0")
    feito = instalar(str(fonte), lugares=lar_e3, sozinha=True)

    assert not feito.trocou
    entrada = _entrada(lar_e3)
    assert entrada.versao == "0.1.0" and entrada.ligada
    assert entrada.versao_esperando == "0.2.0"
    assert entrada.motivo_da_espera == "A versão 0.2.0 traz um preparo novo."
    assert not _preparado(lar_e3).exists()

    atualizar("exemplo", lugares=lar_e3)
    entrada = _entrada(lar_e3)
    assert _preparado(lar_e3).is_file() and entrada.ligada and entrada.versao == "0.2.0"

    _preparado(lar_e3).unlink()
    _fonte_e3(tmp_path, versao="0.3.0")
    assert not instalar(str(fonte), lugares=lar_e3, sozinha=True).trocou
    assert not _preparado(lar_e3).exists() and _entrada(lar_e3).versao_esperando == "0.3.0"


def test_o_preparo_espera_o_aviso_e_as_permissoes_e_roda_no_ligar(lar_e3, tmp_path):
    aviso = "Conteúdo de teste."
    instalar(str(_fonte_e3(tmp_path, aviso=aviso, permissoes=["ler:estado"])), lugares=lar_e3)

    assert not _preparado(lar_e3).exists()
    assert not _entrada(lar_e3).ligada and _entrada(lar_e3).preparada_em == ""

    _ligar(lar_e3, aviso=aviso)
    entrada = _entrada(lar_e3)
    assert _preparado(lar_e3).is_file() and entrada.ligada
    assert entrada.preparada_em == entrada.instalada_em


def test_o_preparo_que_passa_do_prazo_e_parado_pelo_pid(lar_e3, tmp_path, monkeypatch):
    monkeypatch.setattr(instalador, "PRAZO_DO_PREPARO_S", 0.5)
    instalar(str(_fonte_e3(tmp_path, modo="demora")), lugares=lar_e3)
    with pytest.raises(InstalacaoRecusadaError, match="passou de"):
        _ligar(lar_e3)

    pid = int((lar_e3.dados / "exemplo" / "pid").read_text(encoding="utf-8"))
    fim = time.monotonic() + 5.0
    while time.monotonic() < fim and Path(f"/proc/{pid}").exists():
        time.sleep(instalador.CADENCIA_DA_ESPERA_S)
    assert not Path(f"/proc/{pid}").exists()
    assert not _entrada(lar_e3).ligada


def test_o_manifesto_com_as_tres_pecas_valida():
    m = Manifesto.model_validate(_manifesto_e4(**_pecas()))
    assert [a.id for a in m.acoes] == ["parear"]
    assert m.aparelhos_acoes is not None and m.aparelhos_acoes.grupo == "Aparelhos"
    assert m.opcao_livre is not None and m.opcao_livre.id == "ao-vivo"
    sem_grupo = Manifesto.model_validate(_manifesto_e4(**_pecas(grupo=None)))
    assert sem_grupo.aparelhos_acoes is not None and sem_grupo.aparelhos_acoes.grupo is None


@pytest.mark.parametrize(("mexer", "frase"), [
    (lambda d: d.update(permissoes=[]),
     "pede a permissão publicar:acessorios.estado"),
    (lambda d: d["aparelhos_acoes"]["acoes"].append(
        {"id": "x", "rotulo": "X", "grupo": "Outra"}),
     "a ação do aparelho mora no cartão dele e não declara grupo"),
    (lambda d: d["opcoes"].append({**LIVRE, "id": "outro"}),
     "mais de uma opção livre"),
    (lambda d: d["acoes"].append({"id": "parear", "rotulo": "De novo"}),
     "ação repetida"),
    (lambda d: d["aparelhos_acoes"].pop("grupo"),
     "agora não lista aparelhos"),
    (lambda d: d["acoes"][0].update(icone="foguete"),
     "acoes.0.icone"),
])
def test_o_manifesto_torto_e_recusado_com_a_frase(tmp_path, mexer, frase):
    bruto = _manifesto_e4(**_pecas())
    mexer(bruto)
    (tmp_path / "hefesto-mod.json").write_text(json.dumps(bruto), encoding="utf-8")
    with pytest.raises(ManifestoRecusadoError) as recusa:
        ler_manifesto(tmp_path)
    assert frase in recusa.value.frase


def test_a_acao_chega_so_a_extensao_do_usuario(curto):
    async def corrida():
        porta = await _porta(curto, EventBus())
        a = await _entrar(curto, "ficha-a", {"ligado": True})
        b = await _entrar(curto, "ficha-b", {"ligado": True})
        try:
            assert porta.acao("acessorios", "parear") is True
            chegou = await asyncio.to_thread(a.esperar_evento, 2.0)
            assert chegou is not None
            assert chegou["params"]["nome"] == "extensao.acao"
            assert chegou["params"]["dados"] == {"mod": "acessorios",
                                                 "acao": "parear",
                                                 "alvo": None}
            assert porta.acao("acessorios", "ligar", alvo="ap-2", valor=False) is True
            chave = await asyncio.to_thread(a.esperar_evento, 2.0)
            assert chave is not None and chave["params"]["dados"]["alvo"] == "ap-2"
            assert chave["params"]["dados"]["valor"] is False
            vazou = await asyncio.to_thread(b.esperar_evento, 0.4)
            assert vazou is None
            assert porta.acao("ninguem", "parear") is False
        finally:
            a.fechar()
            b.fechar()
            await porta.parar()

    asyncio.run(corrida())


def _instalada(lugares, **extra):
    pasta = lugares.codigo / "toque"
    pasta.mkdir(parents=True)
    (pasta / "hefesto-mod.json").write_text(json.dumps(_manifesto_e4(**extra)), encoding="utf-8")


def test_o_ipc_da_acao_so_leva_o_que_o_manifesto_declara(lar):
    _instalada(lar, **_pecas())
    enviadas = []

    def acao(mod, acao, *, alvo=None, valor=None):
        enviadas.append((mod, acao, alvo, valor))
        return True

    sup = SimpleNamespace(lugares=lar, porta=SimpleNamespace(acao=acao))
    servico = _servico(sup)

    def pedir(**params):
        return asyncio.run(IpcHandlersMixin._handle_mods_acao(servico, {"mod": "toque", **params}))

    def arrastar(**params):
        return asyncio.run(IpcHandlersMixin._handle_mods_livre(servico, {"mod": "toque", **params}))

    assert pedir(acao="parear") == {"enviada": True}
    assert pedir(acao="testar", alvo="ap-3") == {"enviada": True}
    assert pedir(acao="ligar", alvo="ap-4", valor=True) == {"enviada": True}
    assert enviadas == [("toque", "parear", None, None), ("toque", "testar", "ap-3", None),
                        ("toque", "ligar", "ap-4", True)]
    with pytest.raises(ValueError, match="não declara a ação «testar» na janela"):
        pedir(acao="testar")
    with pytest.raises(ValueError, match="não declara a ação «parear» nos aparelhos"):
        pedir(acao="parear", alvo="ap-1")
    with pytest.raises(ValueError, match="alvo"):
        pedir(acao="testar", alvo="x" * 41)
    assert len(enviadas) == 3
    arrastou = []

    def livre(mod, i, v, *, soltou):
        arrastou.append((mod, i, v, soltou))
        return True

    sup.porta.livre = livre
    assert arrastar(id="ao-vivo", valor=0.5) == {"enviado": True}
    with pytest.raises(ValueError, match="não declara o controle livre «outro»"):
        arrastar(id="outro", valor=0.5)
    with pytest.raises(ValueError, match="de 0 a 1"):
        arrastar(id="ao-vivo", valor=1.5)
    assert arrastou == [("toque", "ao-vivo", 0.5, False)]
    sem = asyncio.run(IpcHandlersMixin._handle_mods_acao(
        _servico(None), {"mod": "toque", "acao": "parear"}))
    assert sem == {"enviada": False}


def _data_v_do_testar(html, alvo):
    cartao = re.search(rf'data-alvo="{alvo}".*?(?=data-alvo="|$)', html, re.S)
    assert cartao
    botao = re.search(r'data-gesto="acao-da-modificacao" data-v="([^"]+:testar[^"]*)"',
                      cartao.group(0))
    assert botao
    return botao.group(1)


@pytest.mark.parametrize("onde", ["aba", "coluna"])
@pytest.mark.parametrize("n", [1, 2, 3, 4])
def test_quatro_aparelhos_viram_quatro_linhas_e_o_testar_leva_o_alvo(janela, ctx, onde, n):
    a07, instalar, abrir = janela
    instalar(**_pecas(grupo="Aparelhos" if onde == "aba" else None))
    ponte = _PonteE4(VIVO)
    carga = abrir(ponte)
    html = janela_pintada(carga["blocos"])
    if onde == "aba":
        assert html.count(" data-alvo=") == 4
        assert html.count('<div class="mj-ap fora"') == 1
        assert "#mod-aparelhos" in carga["blocos"]
    else:
        coluna = carga["blocos"]["#mod-agora"]
        assert coluna.count('class="ap mj-ap-linha') == 4
        assert f'data-dica="Aparelho {n}"' in coluna
        html = coluna
    assert html.count('role="switch"') == 4
    data_v = _data_v_do_testar(html, f"ap-{n}")
    a07.acao_da_modificacao(ctx, {"v": data_v}, ponte)
    feitas = [p for m, p in ponte.chamadas if m == "mods.acao"]
    assert feitas == [{"mod": "toque", "acao": "testar", "alvo": f"ap-{n}"}]


def test_a_chave_do_aparelho_pede_o_contrario_e_o_botao_diz_em_curso(janela, ctx):
    a07, instalar, abrir = janela
    instalar(**_pecas())
    ponte = _PonteE4(VIVO)
    html = abrir(ponte)["blocos"]["#mod-janela"]

    def clique_da_chave(alvo):
        chave = re.search(rf'role="switch"[^>]*data-v="toque:ligar:{alvo}" data-ligado="(\d)"',
                          html)
        assert chave
        return {"v": f"toque:ligar:{alvo}", "ligado": chave.group(1)}

    a07.acao_da_modificacao(ctx, clique_da_chave("ap-4"), ponte)
    a07.acao_da_modificacao(ctx, clique_da_chave("ap-1"), ponte)
    a07.acao_da_modificacao(ctx, {"v": "toque:parear"}, ponte)
    feitas = [p for m, p in ponte.chamadas if m == "mods.acao"]
    assert feitas[0]["valor"] is True and feitas[1]["valor"] is False
    assert "alvo" not in feitas[2] and "valor" not in feitas[2]
    a07._AGORA.ler("toque", ponte)
    blocos = a07._com_os_aparelhos({"blocos": {}})["blocos"]
    assert "Em curso" in blocos["#mod-acoes-0"]
    assert blocos["#mod-aparelhos"].count("em-curso") == 2
    ponte.estado["serie"] = 2
    a07._AGORA.ler("toque", ponte)
    blocos = a07._com_os_aparelhos({"blocos": {}})["blocos"]
    assert "Em curso" not in blocos["#mod-acoes-0"]
    assert "em-curso" not in blocos["#mod-aparelhos"]


def test_o_em_curso_sai_no_teto_mesmo_sem_a_serie_subir(janela, ctx, monkeypatch):
    a07, instalar, abrir = janela
    instalar(**_pecas())
    ponte = _PonteE4(VIVO)
    abrir(ponte)
    relogio = [1000.0]
    monkeypatch.setattr(a07.time, "monotonic", lambda: relogio[0])
    a07.acao_da_modificacao(ctx, {"v": "toque:parear"}, ponte)
    a07._AGORA.ler("toque", ponte)
    relogio[0] += a07.TETO_DO_EM_CURSO_S - 0.5
    assert "Em curso" in a07._com_os_aparelhos({"blocos": {}})["blocos"]["#mod-acoes-0"]
    relogio[0] += 1.0
    assert "Em curso" not in a07._com_os_aparelhos({"blocos": {}})["blocos"]["#mod-acoes-0"]


def test_a_acao_da_extensao_parada_recusa_dizendo(janela, ctx):
    a07, instalar, abrir = janela
    instalar(**_pecas())
    ponte = _PonteE4(VIVO, rodando=False)
    abrir(ponte)
    with pytest.raises(RuntimeError, match="não está rodando"):
        a07.acao_da_modificacao(ctx, {"v": "toque:parear"}, ponte)


def test_arrastar_um_segundo_sai_em_no_maximo_vinte_e_o_ultimo_e_o_soltar(curto):
    async def corrida():
        porta = await _porta(curto, EventBus())
        a = await _entrar(curto, "ficha-a", {"ligado": True})
        b = await _entrar(curto, "ficha-b", {"ligado": True})
        try:
            comeco = asyncio.get_running_loop().time()
            for n in range(60):
                await asyncio.sleep(1 / 60 if n else 0)
                porta.livre("acessorios", "ao-vivo", n / 59, soltou=n == 59)
            chegaram, durou = [], asyncio.get_running_loop().time() - comeco
            await asyncio.sleep(0.3)
            while (evento := await asyncio.to_thread(a.esperar_evento, 0.2)) is not None:
                chegaram.append(evento["params"])
            assert await asyncio.to_thread(b.esperar_evento, 0.2) is None
            return chegaram, durou
        finally:
            a.fechar()
            b.fechar()
            await porta.parar()

    chegaram, durou = asyncio.run(corrida())
    assert {c["nome"] for c in chegaram} == {"extensao.livre"}
    assert 5 <= len(chegaram) <= int(durou * pt.LIVRE_POR_SEGUNDO) + 1
    ultimo = chegaram[-1]["dados"]
    assert ultimo == {"mod": "acessorios", "id": "ao-vivo", "valor": 1.0, "soltou": True}
    assert not any(c["dados"]["soltou"] for c in chegaram[:-1])


def test_o_arrastar_fora_de_ordem_cai_e_o_soltar_sempre_sai(janela, ctx):
    a07, instalar, abrir = janela
    instalar(**_pecas())
    ponte = _PonteE4(VIVO)
    abrir(ponte)

    def mover(valor, vivo, carimbo):
        resposta = a07.mover_o_livre_da_modificacao(
            ctx, {"v": "toque:ao-vivo", "valor": str(valor), "vivo": str(vivo),
                  "carimbo": str(carimbo), "evento": "input"}, ponte)
        assert resposta == {}

    mover(30, 5, 100.0)
    mover(10, 4, 99.0)
    a07.soltar_o_livre_da_modificacao(
        ctx, {"v": "toque:ao-vivo", "valor": "40", "carimbo": "120", "evento": "change"}, ponte)
    mover(90, 6, 110.0)
    assert a07.soltar_o_livre_da_modificacao(
        ctx, {"v": "toque:ao-vivo", "valor": "40", "evento": "click"}, ponte) is None
    feitas = [(p["valor"], p["soltou"]) for m, p in ponte.chamadas if m == "mods.livre"]
    assert feitas == [(0.3, False), (0.4, True)]


def _gravar(a07, ctx, ponte, mod_id="toque"):
    a07.gravar_o_livre_da_modificacao(ctx, {"v": f"{mod_id}:ao-vivo"}, ponte)
    for n, valor in enumerate((20, 80, 50)):
        a07.mover_o_livre_da_modificacao(
            ctx, {"v": f"{mod_id}:ao-vivo", "valor": str(valor), "vivo": str(n + 1),
                  "carimbo": str(n + 1)}, ponte)
    return dict(a07.gravar_o_livre_da_modificacao(ctx, {"v": f"{mod_id}:ao-vivo"}, ponte))


def test_a_forma_gravada_entra_nos_botoes_da_mesma_extensao_e_nao_na_outra(janela, ctx, lar):
    from hefesto_dualsense4unix.mods import opcoes

    a07, instalar, abrir = janela
    instalar(**_pecas())
    instalar("outra", **_pecas())
    ponte = _PonteE4(VIVO)
    abrir(ponte)
    carga = _gravar(a07, ctx, ponte)
    assert "«Meu 1» gravada" in carga["recado"]
    html = janela_pintada(carga["blocos"])
    assert '<option value="Meu 1">Meu 1</option>' in html
    assert 'data-v="toque:ao-vivo:Meu 1"' in html
    a07.guardar_opcao_da_modificacao(
        ctx, {"v": "toque:toques:circle", "valor": "Meu 1", "evento": "change"}, ponte)
    toque = opcoes.ler(manifesto_instalado("toque", lugares=lar), lar)
    assert toque["toques"]["circle"] == "Meu 1"
    assert set(toque["ao-vivo"]) == {"Meu 1"} and len(toque["ao-vivo"]["Meu 1"]) <= 16

    outra = abrir(ponte, "outra")["blocos"]["#mod-janela"]
    assert "Meu 1" not in outra
    with pytest.raises(RuntimeError, match="forma declarada"):
        a07.guardar_opcao_da_modificacao(
            ctx, {"v": "outra:toques:circle", "valor": "Meu 1", "evento": "change"}, ponte)


def test_esquecer_a_forma_devolve_o_botao_ao_padrao(janela, ctx, lar):
    from hefesto_dualsense4unix.mods import opcoes

    a07, instalar, abrir = janela
    instalar(**_pecas())
    ponte = _PonteE4(VIVO)
    abrir(ponte)
    _gravar(a07, ctx, ponte)
    a07.guardar_opcao_da_modificacao(
        ctx, {"v": "toque:toques:cross", "valor": "Meu 1", "evento": "change"}, ponte)
    carga = a07.esquecer_a_forma_do_livre(ctx, {"v": "toque:ao-vivo:Meu 1"}, ponte)
    assert "Meu 1" not in janela_pintada(carga["blocos"]).replace("«Meu 1»", "")
    valores = opcoes.ler(manifesto_instalado("toque", lugares=lar), lar)
    assert valores["ao-vivo"] == {} and valores["toques"]["cross"] == "Pulso"


def _lugares_de(tmp_path):
    return Lugares(codigo=tmp_path / "codigo", dados=tmp_path / "dados",
                   registro=tmp_path / "registro.json", estado=tmp_path / "estado.json")


def _guardar_a_mao(lugares, mod_id, valores):
    from hefesto_dualsense4unix.mods import opcoes

    destino = opcoes.caminho(mod_id, lugares)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(valores), encoding="utf-8")


def test_o_botao_editado_a_mao_com_forma_que_nao_e_texto_cai_no_padrao_sem_levantar(tmp_path):
    from hefesto_dualsense4unix.mods import opcoes

    manifesto = Manifesto.model_validate(_manifesto_e4(**_pecas()))
    lugares = _lugares_de(tmp_path)
    for torta in (["Pulso"], {"Pulso": 1}):
        _guardar_a_mao(lugares, "toque", {"toques": {"cross": torta, "circle": "Sem toque"}})
        valores = opcoes.ler(manifesto, lugares)
        assert valores["toques"] == {"cross": "Pulso", "circle": "Sem toque"}


def test_a_extensao_que_substitui_herda_o_botao_com_a_forma_gravada(tmp_path):
    from hefesto_dualsense4unix.mods import opcoes

    manifesto = Manifesto.model_validate(_manifesto_e4(**_pecas()))
    lugares = _lugares_de(tmp_path)
    _guardar_a_mao(lugares, "velha", {"ao-vivo": {"Meu 1": [[0.5, 1.0]]},
                                      "toques": {"cross": "Meu 1", "circle": "Sem toque"}})
    herdadas = opcoes.herdar(manifesto, ["velha"], lugares)
    assert herdadas.get("toques") == {"cross": "Meu 1", "circle": "Sem toque"}
    valores = opcoes.ler(manifesto, lugares)
    assert valores["toques"]["cross"] == "Meu 1" and set(valores["ao-vivo"]) == {"Meu 1"}


def test_o_gravar_aceso_continua_gravar_e_se_diz_apertado(janela, ctx):
    a07, instalar, abrir = janela
    instalar(**_pecas())
    ponte = _PonteE4(VIVO)
    abrir(ponte)

    def botao(carga):
        achado = re.search(r'<button class="([^"]*)" data-gesto="gravar-o-livre-da-modificacao"'
                           r'[^>]*>(.*?)</button>', janela_pintada(carga["blocos"]), re.S)
        assert achado
        return achado.group(0)

    aceso = botao(a07.gravar_o_livre_da_modificacao(ctx, {"v": "toque:ao-vivo"}, ponte))
    assert 'aria-pressed="true"' in aceso and "mj-gravar on" in aceso
    assert aceso.endswith("Gravar</button>")
    apagado = botao(a07.gravar_o_livre_da_modificacao(ctx, {"v": "toque:ao-vivo"}, ponte))
    assert 'aria-pressed="false"' in apagado and "mj-gravar on" not in apagado


def test_gravar_sem_arrastar_nao_cria_forma(janela, ctx):
    a07, instalar, abrir = janela
    instalar(**_pecas())
    ponte = _PonteE4(VIVO)
    abrir(ponte)
    a07.gravar_o_livre_da_modificacao(ctx, {"v": "toque:ao-vivo"}, ponte)
    carga = a07.gravar_o_livre_da_modificacao(ctx, {"v": "toque:ao-vivo"}, ponte)
    assert "Nada foi arrastado" in carga["recado"]
    assert ">Meu 1</option>" not in janela_pintada(carga["blocos"])


def test_os_passos_da_gravacao_cabem_na_forma():
    a07 = _o_pacote()
    amostras = [(0.0, 0.0)] + [(t / 10, (t % 7) / 6) for t in range(1, 2000)] + [(200.0, 0.5)]
    passos = a07.passos_da_gravacao(amostras)
    assert 1 <= len(passos) <= 16 and forma_valida("Meu 1", passos)
    assert sum(s for _f, s in passos) == pytest.approx(160.0, abs=0.2)
    curta = a07.passos_da_gravacao([(0.0, 0.0), (0.5, 1.0), (1.0, 1.0)])
    assert curta == [[0.0, 0.5], [1.0, 0.5]]
    assert a07.passos_da_gravacao([(0.0, 0.3), (2.0, 0.3)]) == []


def test_os_gestos_e_os_metodos_estao_declarados():
    a07 = _o_pacote()
    assert {"mods.acao", "mods.livre"} <= a07.METODOS
    novos = ("acao-da-modificacao", "mover-o-livre-da-modificacao",
             "soltar-o-livre-da-modificacao", "gravar-o-livre-da-modificacao",
             "esquecer-a-forma-do-livre")
    assert set(novos) <= set(a07.SEM_ECO)
    sys.path.insert(0, str(pathlib.Path(a07.__file__).parent))

    pacotes._carregar_tudo()
    assert all(("07-lancadores.html", g) in pacotes.GESTOS for g in novos)
    assert ("07-lancadores.html", "mover-o-livre-da-modificacao") not in pacotes.GESTOS_QUE_MEXEM


MOD_E5 = "toque"


JOGO = "steam_app_1"


TERCAS = ["touchpad_left_press", "touchpad_middle_press", "touchpad_right_press"]


DA_EXTENSAO = ["__PRENDER_CLIQUE__", "__AUTO_CLIQUE__", "__ALTERNAR_ROLAGEM__"]


CLICKER = {"triangle": "KEY_SPACE", "circle": "BTN_RIGHT", "cross": "BTN_LEFT",
           "square": "__PRENDER_CLIQUE__", "r1": "BTN_MIDDLE", "r2": "__AUTO_CLIQUE__",
           "r3": "__ALTERNAR_ROLAGEM__", "options": "KEY_ESC",
           **dict.fromkeys(TERCAS, "BTN_LEFT")}


VISUAL = {**CLICKER, "triangle": "KEY_H", "circle": "KEY_ESC", "square": "KEY_LEFTCTRL",
          "r1": "KEY_PAGEUP", "options": "KEY_TAB"}


LIVRE_E5 = {**CLICKER, "triangle": "__NADA__", "r1": "__NADA__"}


OPCOES = [
    {"id": "ligada", "rotulo": "Ligada", "tipo": "ligado", "padrao": False},  # (noqa-acento)
    {"id": "mao", "rotulo": "Mão", "tipo": "escolha",  # (noqa-acento)
     "escolhas": ["Direita", "Esquerda"], "padrao": "Direita", "grupo": "Mão"},  # (noqa-acento)
    {"id": "rolagem_com_o_acorde", "rotulo": "Rolagem com", "tipo": "ligado",
     "padrao": True, "grupo": "Mão", "entradas": ["r1", "r2"],  # (noqa-acento)
     "entradas_juntas": True},
    {"id": "conjunto", "rotulo": "Conjunto", "tipo": "escolha", "forma": "chips",
     "escolhas": ["Clicker", "Visual novel", "Livre"],
     "padrao": "Clicker", "grupo": "Botões"},  # (noqa-acento)
    {"id": "botoes", "rotulo": "Botões", "tipo": "botao_acao", "grupo": "Botões",
     "botoes": ["triangle", "circle", "cross", "square", "r1", "r2", "r3", "options", *TERCAS],
     "acoes_da_extensao": DA_EXTENSAO, "outra_tecla": True, "conjuntos": "conjunto",
     "padrao": {"Clicker": CLICKER, "Visual novel": VISUAL, "Livre": LIVRE_E5}},  # (noqa-acento)
    {"id": "outro_lado", "rotulo": "Outro lado", "tipo": "ligado", "padrao": False,  # (noqa-acento)
     "grupo": "Botões"},
    {"id": "botoes_do_outro_lado", "rotulo": "Outro lado", "tipo": "botao_acao",
     "grupo": "Botões", "da_chave": "outro_lado",
     "botoes": ["dpad_up", "dpad_left", "dpad_down", "dpad_right", "l1", "l2", "l3", "create"],
     "acoes_da_extensao": DA_EXTENSAO, "outra_tecla": True, "conjuntos": "conjunto",
     "padrao": {}},  # (noqa-acento)
]


EXTRA = {"mao": "mao", "abas": ["Mão", "Botões"], "chave": "ligada",  # (noqa-acento)
         "agora": ["controle", "linhas"]}


def _bruto(**mais):
    return {"id": MOD_E5, "nome": "Toque", "versao": "1.0.0", "api": ">=2,<3",  # (noqa-acento)
            "licenca": "MIT", "tipos": ["processo"],
            "processo": {"executar": ["python3", "x.py"]},
            "permissoes": ["publicar:acessorios.estado"],  # (noqa-acento)
            "opcoes": copy.deepcopy(OPCOES), **EXTRA, **mais}  # (noqa-acento)


def _manifesto_e5():
    return Manifesto.model_validate(_bruto())


def _opcao(bruto, ident):
    return next(o for o in bruto["opcoes"] if o["id"] == ident)  # (noqa-acento)


def test_o_rascunho_com_as_pecas_passa_e_o_valor_guardado_e_o_token():
    m = _manifesto_e5()
    botoes = next(o for o in m.opcoes if o.id == "botoes")
    assert botoes.escolhas_dos_conjuntos == ("Clicker", "Visual novel", "Livre")
    fabrica = opcoes.padrao_de(botoes)
    assert fabrica["Clicker"]["r2"] == "__AUTO_CLIQUE__"  # type: ignore[index]
    assert fabrica["Livre"]["triangle"] == "__NADA__"  # type: ignore[index]
    outro = next(o for o in m.opcoes if o.id == "botoes_do_outro_lado")
    assert set(opcoes.padrao_de(outro)["Clicker"].values()) == {"__NADA__"}  # type: ignore[index]


def _torto(como):
    bruto = _bruto()
    botoes = _opcao(bruto, "botoes")
    if como == "botao":
        botoes["botoes"] = [*botoes["botoes"][:-1], "ps"]
    elif como == "token":
        botoes["padrao"]["Clicker"]["cross"] = "KEY_NAO_EXISTE"  # (noqa-acento)
    elif como == "da_chave":
        _opcao(bruto, "botoes_do_outro_lado")["da_chave"] = "conjunto"
    elif como == "mao":  # (noqa-acento)
        _opcao(bruto, "mao")["escolhas"] = ["Destra", "Canhota"]  # (noqa-acento)
        _opcao(bruto, "mao")["padrao"] = "Destra"  # (noqa-acento)
    elif como == "chips":
        _opcao(bruto, "conjunto")["escolhas"] = ["A", "B", "C", "D", "E"]
        _opcao(bruto, "conjunto")["padrao"] = "A"  # (noqa-acento)
        botoes["padrao"] = {"A": {}}  # (noqa-acento)
        _opcao(bruto, "botoes_do_outro_lado")["padrao"] = {}  # (noqa-acento)
    elif como == "conjunto":
        botoes["padrao"]["Outro"] = {}  # (noqa-acento)
    elif como == "tecla_sem_outra":
        botoes["outra_tecla"] = False
        botoes["padrao"]["Clicker"]["cross"] = "KEY_F5"  # (noqa-acento)
    return bruto


@pytest.mark.parametrize(("como", "ident"), [
    ("botao", "botoes"), ("token", "botoes"), ("da_chave", "botoes_do_outro_lado"),
    ("mao", "mao"), ("chips", "conjunto"), ("conjunto", "botoes"),  # (noqa-acento)
    ("tecla_sem_outra", "botoes")])
def test_cada_forma_torta_recusa_com_o_id(como, ident):
    with pytest.raises(ValidationError) as recusa:
        Manifesto.model_validate(_torto(como))
    assert ident in str(recusa.value)


def test_a_lista_de_cada_linha_e_a_lista_fechada_do_motor_nos_grupos_da_casa():
    grupos = acessivel.acoes_da_grade(DA_EXTENSAO)
    tokens = {t for _g, lista in grupos for t in lista}
    assert tokens == (set(acessivel.ACOES) - acessivel.DO_MOTOR) | set(DA_EXTENSAO)
    assert [g for g, _l in grupos] == [ab.GRUPO_MOUSE, ab.GRUPO_TECLADO, ab.GRUPO_COMANDO,
                                       ab.GRUPO_NENHUM]
    assert grupos[0][1][:3] == ["BTN_LEFT", "BTN_RIGHT", "BTN_MIDDLE"]
    assert grupos[0][1][3:] == DA_EXTENSAO
    assert not {ab.TOKEN_CURSOR, ab.TOKEN_ROLAGEM, ab.TOKEN_WASD, ab.TOKEN_SETAS} & tokens
    assert acessivel.rotulo_da_acao("KEY_SPACE") == ab.ACOES["KEY_SPACE"][1]


def _abrir(janela, ponte=None, **mais):
    a07, instalar, abrir = janela
    instalar(MOD_E5, opcoes=copy.deepcopy(OPCOES), **EXTRA, **mais)
    ponte = ponte or _PonteE4({})
    a07._MEXIDA.aba = "Botões"
    return a07, ponte, exp.janela_pintada(abrir(ponte)["blocos"])


def _pintura(a07, ctx):
    return exp.janela_pintada(a07._a_pintura_agora(ctx)["blocos"])


def _no_disco(lar, jogo=None):
    return opcoes.ler(ler_manifesto(lar.codigo / MOD_E5, exigir_api=False), lar, jogo)


def _linha(html, opcao, botao):
    achado = re.search(rf'<div class="tql" id="mod-op-{opcao}-{botao}".*?</div>', html, re.S)
    assert achado
    return achado.group(0)


def test_a_grade_tem_uma_linha_por_botao_com_o_glifo_e_a_lista_da_casa(janela, ctx):
    _a07, _ponte, html = _abrir(janela)
    linhas = re.findall(r'<div class="tql" id="mod-op-botoes-([a-z_0-9]+)"', html)
    assert (linhas == ["triangle", "circle", "cross", "square", "r1", "r2", "r3", "options",
                      "touchpad"])
    cruz = _linha(html, "botoes", "cross")
    assert '<use href="#bt-cross"/>' in cruz
    for grupo in (ab.GRUPO_MOUSE, ab.GRUPO_TECLADO, ab.GRUPO_COMANDO):
        assert f'<optgroup label="{grupo}">' in cruz
    assert '<option value="__NADA__">— Nada —</option>' in cruz and cruz.count(exp.OUTRA_TECLA) == 1
    assert cruz.index(exp.OUTRA_TECLA) > cruz.index("— Nada —")
    assert f'<option value="BTN_LEFT" selected>{ab.ACOES["BTN_LEFT"][1]}</option>' in cruz
    assert ">Prender o clique</option>" in cruz
    assert '<use href="#en-touchpad"/>' in _linha(html, "botoes", "touchpad")


def test_as_duas_grades_lado_a_lado_com_os_titulos_e_a_chave_do_outro_lado(janela, ctx):
    a07, ponte, html = _abrir(janela)
    lados = re.search(r'<div class="mj-lados">(.*?)</div></div></div></div>', html, re.S)
    assert lados and html.count('<div class="mj-lados">') == 1
    assert re.search(r'id="mod-op-botoes".*?<span class="pc-sub">Mão direita</span>', html, re.S)
    assert re.search(r'id="mod-op-botoes_do_outro_lado".*?<span class="pc-sub">Outro lado</span>'
                     r'.*?data-v="toque:outro_lado"', html, re.S)
    assert 'id="mod-op-outro_lado"' not in html
    assert re.search(r'class="tq-lista mj-grade mj-da-chave apagada" aria-label="Outro lado"', html)
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:outro_lado", "ligado": "1"}, ponte)
    assert 'mj-grade mj-da-chave" aria-label="Outro lado"' in _pintura(a07, ctx)


def test_na_mao_esquerda_o_titulo_e_os_glifos_sao_o_espelho(janela, ctx, lar):
    a07, ponte, html = _abrir(janela)
    assert '<use href="#bt-triangle"/>' in _linha(html, "botoes", "triangle")
    assert re.search(r'Rolagem com</span><svg class="mj-gl"[^>]*><use href="#bt-r1"/></svg>'
                     r'<i class="mj-mais">\+</i><svg class="mj-gl"[^>]*><use href="#bt-r2"/>', html)
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:mao", "valor": "Esquerda",  # (noqa-acento)
                                           "evento": "change"}, ponte)
    html = _pintura(a07, ctx)
    assert '<span class="pc-sub">Mão esquerda</span>' in html
    assert '<use href="#bt-dpad_up"/>' in _linha(html, "botoes", "triangle")
    assert '<use href="#bt-triangle"/>' in _linha(html, "botoes_do_outro_lado", "dpad_up")
    assert re.search(r'Rolagem com</span><svg class="mj-gl"[^>]*><use href="#bt-l1"/></svg>'
                     r'<i class="mj-mais">\+</i><svg class="mj-gl"[^>]*><use href="#bt-l2"/>', html)
    assert _no_disco(lar)["botoes"]["Clicker"]["triangle"] == "KEY_SPACE"


def test_escolher_uma_acao_grava_o_token_e_o_touchpad_grava_nas_tres(janela, ctx, lar):
    a07, ponte, _html = _abrir(janela)
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:botoes:cross", "evento": "change",
                                           "valor": "KEY_ENTER"}, ponte)
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:botoes:touchpad", "evento": "change",
                                           "valor": "BTN_RIGHT"}, ponte)
    clicker = _no_disco(lar)["botoes"]["Clicker"]
    assert clicker["cross"] == "KEY_ENTER"
    assert [clicker[t] for t in TERCAS] == ["BTN_RIGHT"] * 3
    with pytest.raises(RuntimeError, match="não está na lista"):
        a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:botoes:cross", "evento": "change",
                                               "valor": ab.TOKEN_STEAM}, ponte)


def test_outra_tecla_espera_grava_f2_e_recusa_a_tecla_que_nao_se_emite(janela, ctx, lar):
    a07, ponte, _html = _abrir(janela)
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:botoes:triangle", "evento": "change",
                                           "valor": exp.ID_DA_OUTRA_TECLA}, ponte)
    linha = _linha(_pintura(a07, ctx), "botoes", "triangle")
    assert 'data-espera="tecla"' in linha and exp.APERTE_UMA_TECLA in linha
    assert 'data-gesto="gravar-tecla-da-modificacao" data-v="toque:botoes:triangle"' in linha
    a07.gravar_tecla_da_modificacao(ctx, {"v": "toque:botoes:triangle", "evento": "change",
                                          "tecla": "F2"}, ponte)
    assert _no_disco(lar)["botoes"]["Clicker"]["triangle"] == "KEY_F2"
    html = _pintura(a07, ctx)
    assert '<option value="KEY_F2" selected>F2</option>' in _linha(html, "botoes", "triangle")
    assert '<option value="KEY_F2">F2</option>' in _linha(html, "botoes", "cross")

    a07.gravar_tecla_da_modificacao(ctx, {"v": "toque:botoes:cross", "evento": "click"}, ponte)
    with pytest.raises(RuntimeError, match="não emite"):
        a07.gravar_tecla_da_modificacao(ctx, {"v": "toque:botoes:cross", "evento": "change",
                                              "tecla": "Power"}, ponte)
    assert _no_disco(lar)["botoes"]["Clicker"]["cross"] == "BTN_LEFT"
    a07.gravar_tecla_da_modificacao(ctx, {"v": "toque:botoes:cross", "evento": "click"}, ponte)
    a07.gravar_tecla_da_modificacao(ctx, {"v": "toque:botoes:cross", "evento": "click"}, ponte)
    assert 'data-espera="tecla"' not in _pintura(a07, ctx)


def test_o_conjunto_mudado_leva_o_ponto_e_o_volta_ao_de_fabrica(janela, ctx, lar):
    a07, ponte, html = _abrir(janela)
    assert "mudado" not in html and "conjunto-de-fabrica" not in html
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:botoes:r1", "evento": "change",
                                           "valor": "KEY_ESC"}, ponte)
    html = _pintura(a07, ctx)
    assert re.search(r'<button type="button" class="on mudado" aria-pressed="true" '
                     r'data-gesto="guardar-opcao-da-modificacao" data-v="toque:conjunto:Clicker">',
                     html)
    assert 'data-gesto="conjunto-de-fabrica" data-v="toque:conjunto:Clicker"' in html
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:conjunto:Livre", "evento": "click",
                                           "tipo": "button"}, ponte)
    assert _no_disco(lar)["conjunto"] == "Livre"
    assert "conjunto-de-fabrica" not in _pintura(a07, ctx)
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:conjunto:Clicker", "evento": "click",
                                           "tipo": "button"}, ponte)
    a07.conjunto_de_fabrica(ctx, {"v": "toque:conjunto:Clicker"}, ponte)
    assert _no_disco(lar)["botoes"]["Clicker"] == CLICKER
    assert "mudado" not in _pintura(a07, ctx)


def test_com_o_perfil_de_um_jogo_o_botao_grava_so_no_jogo(janela, ctx, lar):
    save_profile(Profile(name="Jogo um", match=MatchCriteria(window_class=[JOGO])), origem="régua")
    ctx.state["active_profile"] = "Jogo um"
    a07, ponte, _html = _abrir(janela)
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:botoes:cross", "evento": "change",
                                           "valor": "KEY_ESC"}, ponte)
    assert _no_disco(lar)["botoes"]["Clicker"]["cross"] == "BTN_LEFT"
    assert _no_disco(lar, JOGO)["botoes"]["Clicker"]["cross"] == "KEY_ESC"
    html = _pintura(a07, ctx)
    assert re.search(r'id="mod-op-conjunto".*?class="lanc-selo comunidade".*?'
                     r'data-gesto="opcao-ao-padrao" data-v="toque:conjunto"', html, re.S)
    a07.opcao_ao_padrao(ctx, {"v": "toque:conjunto"}, ponte)
    assert _no_disco(lar, JOGO)["botoes"]["Clicker"]["cross"] == "BTN_LEFT"


_ABRIR = """(function(endereco, h, aba){
  location.hash = endereco;
  window.__hef.pintar({blocos: {'#mod-janela': h}});
  const j = document.getElementById('mod-janela');
  const rot = [...j.querySelectorAll('.mj-abas > label')].find(l => l.textContent === aba);
  if (!rot) return 'sem a aba ' + aba;
  rot.click();
  return 'ok';
})(%s, %s, %s)"""


_MEDIR = """(function(){
  const j = document.getElementById('mod-janela');
  const t = s => { const e = j.querySelector(s); return e ? e.getBoundingClientRect().top : null; };
  const caixa = j.closest('.tn-cx') || j;
  const tela = j.querySelector('.mj-abas > input:checked + label + .mj-tela');
  return JSON.stringify({mao: t('#mod-op-botoes .pc-sub'),
    outro: t('#mod-op-botoes_do_outro_lado .pc-sub'),
    altura: caixa.getBoundingClientRect().height, rola: caixa.scrollHeight > caixa.clientHeight + 1,
    rola_a_tela: tela ? tela.scrollHeight > tela.clientHeight + 1 : null});
})()"""


_TECLAS = """(function(){
  window.__mudou = [];
  addEventListener('change', e => { const d = e.target.dataset || {};
    if (d.espera) window.__mudou.push([d.gesto, d.v, d.tecla]); }, true);
  const campo = document.querySelector('#mod-janela [data-espera="tecla"]');
  if (!campo) return 'sem o campo que espera';
  campo.focus();
  for (const [key, code] of [['F2', 'F2'], ['Escape', 'Escape'], ['Tab', 'Tab']])
    campo.dispatchEvent(new KeyboardEvent('keydown', {key: key, code: code, bubbles: true,
                                                      cancelable: true}));
  return JSON.stringify({hash: location.hash, mudou: window.__mudou});
})()"""


VISTAS_E5 = ((1212, 809), (940, 809))


def test_no_webkit_as_grades_lado_a_lado_a_altura_e_a_tecla_que_nao_fecha_a_janela(
        janela, ctx, pagina_fresca):
    from hefesto_dualsense4unix.interface import hefesto_vivo

    a07, ponte, html = _abrir(janela)
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:botoes:triangle", "evento": "change",
                                           "valor": exp.ID_DA_OUTRA_TECLA}, ponte)
    esperando = _pintura(a07, ctx)
    casos = {}
    for w, h in VISTAS_E5:
        for nome, pedaco in (("grade", html), ("espera", esperando)):
            passos = [
                ["js", hefesto_vivo.BOOTSTRAP],
                ["js", _ABRIR % (json.dumps("#modificacao"), json.dumps(pedaco),  # (noqa-acento)
                                 json.dumps("Botões"))],
                ["espera", 0.3], ["js", _MEDIR]]
            if nome == "espera":
                passos.append(["js", _TECLAS])
            casos[f"{nome}@{w}"] = (w, h, passos)
    lidos = no_webkit(pagina_fresca, casos)
    for caso, r in lidos.items():
        assert r[1] == "ok", (caso, r[1])
        medida = json.loads(r[2])
        assert medida["mao"] is not None, (caso, medida)  # (noqa-acento)
        assert abs(medida["mao"] - medida["outro"]) < 1, (caso, medida)  # (noqa-acento)
        assert medida["altura"] <= 717 and not medida["rola"], (caso, medida)
        assert medida["rola_a_tela"] is False, (caso, medida)
        if caso.startswith("espera"):
            teclas = json.loads(r[3])
            fechou = ("o Esc fechou a janela", caso, teclas)
            assert teclas["hash"] == "#modificacao", fechou  # (noqa-acento)
            assert teclas["mudou"][0] == [exp.GESTO_DA_TECLA, "toque:botoes:triangle", "F2"]


TAXA = tj.TAXA


P1_E6 = "aa:bb:cc:00:00:61"


P2_E6 = "aa:bb:cc:00:00:62"


def _fundo(segundos, semente, nivel=0.01):
    sorteio = random.Random(semente)
    quantos = int(segundos * TAXA)
    return [[sorteio.gauss(0, nivel), sorteio.gauss(0, nivel)] for _ in range(quantos)]


def _grave(quadros, em_s, ganhos, fase):
    inicio = int(em_s * TAXA)
    for k in range(int(0.03 * TAXA)):
        queda = math.exp(-k / (0.012 * TAXA))
        amostra = 0.8 * math.sin(2 * math.pi * 110 * k / TAXA + fase) * queda
        quadros[inicio + k][0] += amostra * ganhos[0]
        quadros[inicio + k][1] += amostra * ganhos[1]


def _agudo(quadros, em_s, ganhos, semente):
    sorteio = random.Random(semente)
    inicio = int(em_s * TAXA)
    anterior = 0.0
    for k in range(int(0.03 * TAXA)):
        ruido = sorteio.uniform(-1, 1)
        amostra = 0.6 * (ruido - anterior) * math.exp(-k / (0.012 * TAXA))
        anterior = ruido
        quadros[inicio + k][0] += amostra * ganhos[0]
        quadros[inicio + k][1] += amostra * ganhos[1]


def _pcm(quadros):
    planos = [max(-32767, min(32767, int(v * 32767))) for q in quadros for v in q]
    return struct.pack(f"<{len(planos)}h", *planos)


class _Gravador:
    def __init__(self, pcm):
        self.stdout = io.BytesIO(pcm)

    def poll(self):
        return None


def _ouvido(pcm, publicados, assinado):
    return tj.OuvidoDoJogo(
        lambda: True,
        achar_o_fluxo=lambda: tj.FluxoDoJogo(4, 504, "jogo", 200),
        montar_argv=lambda f: ["pw-record", f"--target={f.serial}"],
        abrir=lambda _argv: _Gravador(pcm),
        derrubar=lambda _proc, **_k: None,
        conferir_o_alvo=lambda _rotulo: "jogo",
        relogio=lambda: 10.0,
        publicar=publicados.append,
        assinado=lambda: assinado,
    )


def _ouvir_tudo(ouvido):
    ouvido.uma_volta()
    leitor = ouvido._leitor
    assert leitor is not None
    leitor.join(timeout=10.0)


def _bandas(pcm):
    detector = tj.DetectorDeTransiente(imprimir=True)
    for i in range(0, len(pcm), tj.BYTES_POR_JANELA * 4):
        detector.ouvir(pcm[i:i + tj.BYTES_POR_JANELA * 4], i / (4 * TAXA))
    [(_estalo, bandas)] = detector.tirar_os_impressos()
    return bandas


def _distancia(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b, strict=True)) / len(a))


def test_o_estalo_a_esquerda_chega_com_lado_negativo_e_24_bandas():
    quadros = _fundo(0.6, semente=3)
    _grave(quadros, 0.3, (1.0, 0.1), 0.0)
    publicados = []
    _ouvir_tudo(_ouvido(_pcm(quadros), publicados, assinado=True))
    assert len(publicados) == 1
    [carga] = publicados
    assert set(carga) == {"t", "evento", "lado", "energia", "canais", "bandas"}
    assert carga["evento"] == "estalo" and carga["canais"] == 2
    assert carga["lado"] < -0.5
    assert len(carga["bandas"]) == 24
    assert all(isinstance(b, float) for b in carga["bandas"])
    assert 0.0 < carga["energia"] <= 1.0
    json.dumps(carga)


def test_o_estalo_a_direita_chega_com_lado_positivo():
    quadros = _fundo(0.6, semente=4)
    _agudo(quadros, 0.3, (0.1, 1.0), 5)
    publicados = []
    _ouvir_tudo(_ouvido(_pcm(quadros), publicados, assinado=True))
    assert [c["lado"] > 0.5 for c in publicados] == [True]


def test_sem_assinante_nenhum_estalo_sai_e_nada_se_imprime():
    quadros = _fundo(0.6, semente=3)
    _grave(quadros, 0.3, (1.0, 0.1), 0.0)
    publicados = []
    ouvido = _ouvido(_pcm(quadros), publicados, assinado=False)
    _ouvir_tudo(ouvido)
    assert publicados == []
    assert not ouvido.detector.imprimir


def test_timbres_diferentes_dao_bandas_distantes_e_o_mesmo_timbre_bandas_proximas():
    graves = []
    for semente, fase in ((11, 0.0), (12, 1.3)):
        quadros = _fundo(0.5, semente=semente)
        _grave(quadros, 0.25, (1.0, 1.0), fase)
        graves.append(_bandas(_pcm(quadros)))
    quadros = _fundo(0.5, semente=13)
    _agudo(quadros, 0.25, (1.0, 1.0), 21)
    agudo = _bandas(_pcm(quadros))
    mesmo = _distancia(graves[0], graves[1])
    outro = min(_distancia(graves[0], agudo), _distancia(graves[1], agudo))
    assert outro > 4 * mesmo, (mesmo, outro)
    assert sum(graves[0][:6]) > sum(agudo[:6]) and sum(agudo[-6:]) > sum(graves[0][-6:])


def test_a_impressao_cabe_no_estalo():
    sorteio = random.Random(1)
    mono = [sorteio.uniform(-1, 1) for _ in range(tj.PONTOS_DA_IMPRESSAO)]
    inicio = time.process_time()
    for _ in range(20):
        tj.bandas_log_mel(mono)
    por_estalo = (time.process_time() - inicio) / 20
    assert por_estalo < 0.02


class _Ouvido:
    def __init__(self):
        self.comecos = 0
        self.fila: list[tj.Transiente] = [tj.Transiente(1.0, "esquerdo", 0.5)]

    def comecar(self):
        self.comecos += 1

    def tirar(self):
        achados, self.fila = self.fila, []
        return achados


def _daemon_e6(bus):
    return SimpleNamespace(
        bus=bus, display_authority="game", store=SimpleNamespace(active_profile=None),
        controller=None)


def test_com_o_tato_vivo_sem_pedir_o_som_o_assinante_sozinho_acorda_o_ouvido():
    bus = EventBus()
    motor = tv.TatoVivo([])
    ouvido = _Ouvido()
    motor.ouvido = ouvido
    passo = tv.Passo(_daemon_e6(bus), motor)
    passo(100.0)
    assert not passo.ouvido_quer() and ouvido.comecos == 0
    fila = bus.subscribe(EventTopic.JOGO_SOM)
    passo(101.0)
    assert passo.ouvido_quer() and ouvido.comecos == 1
    assert ouvido.fila == []
    bus.unsubscribe(EventTopic.JOGO_SOM, fila)
    assert not passo.ouvido_quer()


def test_sem_jogo_o_assinante_nao_acorda_o_ouvido():
    bus = EventBus()
    daemon = _daemon_e6(bus)
    daemon.display_authority = "daemon"
    motor = tv.TatoVivo([])
    motor.ouvido = _Ouvido()
    passo = tv.Passo(daemon, motor)
    bus.subscribe(EventTopic.JOGO_SOM)
    passo(100.0)
    assert not passo.ouvido_quer()


def test_o_pcm_que_so_a_porta_quer_nao_mexe_na_cena_do_tato():
    bus = EventBus()
    motor = tv.TatoVivo([])
    passo = tv.Passo(_daemon_e6(bus), motor)
    antes = vars(motor.cena).copy()
    bus.subscribe(EventTopic.JOGO_SOM)
    passo.alimentar_o_corpo(b"\x7f" * 960)
    assert vars(motor.cena) == antes


def test_os_tres_topicos_pedem_permissao_e_a_identidade_e_estado():
    for topico in ("jogo.som", "microfone.nivel", "jogo.identidade"):
        assert topico in TOPICOS_DE_LEITURA
        assert permissao_valida(f"ler:{topico}")
    assert EventTopic.JOGO_IDENTIDADE in TOPICOS_DE_ESTADO
    assert EventTopic.JOGO_SOM not in TOPICOS_DE_ESTADO


def test_a_extensao_de_mentira_assina_os_tres_e_sem_permissao_e_recusada():
    topicos = ["jogo.som", "microfone.nivel", "jogo.identidade"]

    async def corrida():
        with tempfile.TemporaryDirectory(prefix="pj") as pasta:
            caminho = Path(pasta) / "mods.sock"
            bus = EventBus()

            async def escritor(_m, _p):
                return {"status": "ok"}

            porta = Porta(caminho, bus, escritor=escritor,
                          o_jogo_escreve=lambda _u, _c: False, uniq_do_posto=lambda: P1_E6,
                          apelidos=Apelidos(b"chave-de-teste"))
            await porta.iniciar()
            porta.registrar("ficha-com", "com", os.getpid(), [f"ler:{t}" for t in topicos])
            porta.registrar("ficha-sem", "sem", os.getpid(), ["ler:bateria"])
            com = _Cliente(caminho)
            sem = _Cliente(caminho)
            try:
                await asyncio.to_thread(com.pedir, "mod.ola", {"ficha": "ficha-com"})
                await asyncio.to_thread(sem.pedir, "mod.ola", {"ficha": "ficha-sem"})
                recusas = [
                    await asyncio.to_thread(sem.pedir, "eventos.assinar", {"topicos": [t]})
                    for t in topicos
                ]
                assert bus.subscriber_count(EventTopic.MICROFONE_NIVEL) == 0
                aceito = await asyncio.to_thread(com.pedir, "eventos.assinar", {"topicos": topicos})
                assert aceito["result"] == {"assinados": topicos}
                assert bus.subscriber_count(EventTopic.JOGO_SOM) == 1
                assert bus.subscriber_count(EventTopic.MICROFONE_NIVEL) == 1
                bus.publish(EventTopic.JOGO_SOM, {
                    "t": 1.0, "evento": "estalo", "lado": -0.8, "energia": 0.4, "canais": 2,
                    "bandas": [0.0] * 24})
                bus.publish(EventTopic.MICROFONE_NIVEL, {
                    "uniq": P2_E6, "nivel": 0.3, "mudo": False, "do_jogo": True, "t": 2.0})
                bus.publish(EventTopic.JOGO_IDENTIDADE, {
                    "chave": "steam_app_9900010", "executavel": "a.exe", "buildid": "7",
                    "loja": "steam", "emulador": None})
                eventos = [
                    await asyncio.wait_for(asyncio.to_thread(com.evento), 3) for _ in range(3)]
            finally:
                com.fechar()
                sem.fechar()
                await porta.parar()
            return recusas, eventos

    recusas, eventos = asyncio.run(corrida())
    assert [r["error"]["code"] for r in recusas] == [CODE_SEM_PERMISSAO] * 3
    por_nome = {e["params"]["nome"]: e["params"] for e in eventos}
    assert set(por_nome) == {"jogo.som", "microfone.nivel", "jogo.identidade"}
    assert por_nome["jogo.som"]["dados"]["lado"] == -0.8
    assert por_nome["microfone.nivel"]["dados"]["uniq"] == Apelidos(b"chave-de-teste").de(
        "com", P2_E6)
    assert "pid" not in por_nome["jogo.identidade"]["dados"]


def test_sem_assinante_o_microfone_do_radio_nao_abre_e_com_ele_abre():
    mesa = [P1_E6, P2_E6]
    transportes = {P1_E6: "bt", P2_E6: "usb"}
    mudos = {P1_E6: False, P2_E6: True}
    assert lm._a_medir(mesa, {}, transportes, mudos) == []
    assert lm._a_medir(mesa, {}, transportes, mudos, assinado=True) == [P1_E6]
    mudos[P1_E6] = True
    assert lm._a_medir(mesa, {}, transportes, mudos, assinado=True) == []


def test_o_nivel_de_cada_controle_sai_pelo_uniq_e_o_mudo_e_zero():
    cargas = lm.niveis_do_microfone(
        [P1_E6, P2_E6], {P1_E6: 0.42, P2_E6: 0.9}, {P1_E6: False, P2_E6: True}, {P1_E6: True}, 5.0)
    assert cargas == [
        {"uniq": P1_E6, "nivel": 0.42, "mudo": False, "do_jogo": True, "t": 5.0},
        {"uniq": P2_E6, "nivel": 0.0, "mudo": True, "do_jogo": None, "t": 5.0},
    ]


class _Fluxo:
    def __init__(self, picos):
        self._r, escrita = os.pipe()
        os.write(escrita, b"".join(struct.pack("<f", p) for p in picos))
        os.close(escrita)
        self.fd = self._r

    def fechar(self):
        os.close(self._r)


def test_o_medidor_guarda_o_pico_e_zera_a_cada_pergunta():
    fluxos = []

    def abrir(_uniq, _fonte):
        fluxo = _Fluxo([0.1, -0.7, 0.2, float("nan")])
        fluxos.append(fluxo)
        return SimpleNamespace(fd=fluxo.fd, vivo=lambda: True, parar=fluxo.fechar)

    medidor = nm.NivelDoMicrofone(abrir=abrir, agora=lambda: 1.0)
    try:
        medidor._canais[P1_E6] = nm._Canal(P1_E6, "fonte", abrir(P1_E6, "fonte"), nm.Histerese())
        medidor._desejado = {P1_E6: "fonte", P2_E6: "outra"}
        medidor._comer(P1_E6, 1.0)
        assert medidor.picos() == {P1_E6: 0.7, P2_E6: None}
        assert medidor.picos()[P1_E6] == 0.0
    finally:
        medidor._canais.clear()
        for fluxo in fluxos:
            with contextlib.suppress(OSError):
                fluxo.fechar()


def test_o_jogo_le_a_fonte_pelo_pid_da_captura():
    saida = json.dumps([
        {"index": 1, "source": 7, "corked": False,
         "properties": {"application.process.id": "4242", "application.name": "jogo"}},
        {"index": 2, "source": 8, "corked": False,
         "properties": {"application.process.id": "99", "application.name": "outro"}},
        {"index": 3, "source": 9, "corked": True,
         "properties": {"application.process.id": "4242"}},
    ])
    nomes = {7: "fonte_p1", 8: "fonte_p2", 9: "fonte_p3"}
    assert nm.fontes_que_o_jogo_le(saida, nomes, {4242}) == frozenset({"fonte_p1"})


def _processo(raiz, pid, argv, ambiente):
    pasta = raiz / str(pid)
    pasta.mkdir(parents=True)
    (pasta / "cmdline").write_bytes(b"\0".join(a.encode() for a in argv) + b"\0")
    (pasta / "environ").write_bytes(
        b"\0".join(f"{k}={v}".encode() for k, v in ambiente.items()) + b"\0")


def test_a_identidade_tem_chave_executavel_e_buildid_sem_pid(tmp_path):
    proc = tmp_path / "proc"
    steamapps = tmp_path / "steamapps"
    steamapps.mkdir()
    (steamapps / "appmanifest_1234.acf").write_text(
        '"AppState"\n{\n\t"appid"\t\t"1234"\n\t"buildid"\t\t"998877"\n}\n', encoding="utf-8")
    _processo(proc, 10, ["/usr/bin/reaper", "SteamLaunch"], {"SteamAppId": "1234"})
    _processo(proc, 11, ["C:\\windows\\system32\\services.exe"], {"SteamAppId": "1234"})
    _processo(proc, 12, ["Z:\\jogos\\Jogo\\Jogo-Win64.exe", "-dx12"], {"SteamAppId": "1234"})
    _processo(proc, 13, ["/usr/bin/outro"], {"SteamAppId": "12345"})
    carga = ij.identidade(1234, raiz_proc=proc, pastas=[steamapps])
    assert carga == {"chave": "steam_app_1234", "executavel": "Jogo-Win64.exe",
                     "buildid": "998877", "loja": "steam", "emulador": None}
    assert "pid" not in json.dumps(carga)
    fora = ij.identidade(None, raiz_proc=proc, pastas=[steamapps])
    assert fora["chave"] is None and fora["executavel"] is None


def test_o_emulador_se_reconhece_pelo_executavel(tmp_path):
    proc = tmp_path / "proc"
    _processo(
        proc, 20, ["/opt/pcsx2/pcsx2-qt", "-batch", "x.iso"], {"STEAM_COMPAT_APP_ID": "9900020"})
    carga = ij.identidade(9900020, raiz_proc=proc, pastas=[])
    assert carga["emulador"] == "pcsx2" and carga["executavel"] == "pcsx2-qt"


PROCESSOS_DAS_EXTENSOES_DA_CASA = {
    "retroarch": ("retroarch",), "dolphin": ("dolphin-emu", "dolphin"), "azahar": ("azahar",),
    "mgba": ("mgba-qt", "mgba")}


def _extensao_que_declara(tmp_path, monkeypatch, processos):
    lg = Lugares(codigo=tmp_path / "codigo", dados=tmp_path / "dados",  # (noqa-acento)
                 registro=tmp_path / "config" / "mods.json",
                 estado=tmp_path / "run" / "mods-estado.json")
    pasta = lg.codigo / "emu-de-mentira"
    pasta.mkdir(parents=True)
    (pasta / "hefesto-mod.json").write_text(json.dumps({
        "id": "emu-de-mentira", "nome": "Emulador de mentira", "versao": "0.1",  # (noqa-acento)
        "api": ">=1,<3", "licenca": "MIT", "tipos": ["lancador"],  # (noqa-acento)
        "permissoes": ["lancador"], "lancador": {
            "rotulo": "Emulador de mentira", "comandos": ["emu-de-mentira"],
            "processos": processos}}), encoding="utf-8")
    instalador.gravar_registro(lg.registro, {"emu-de-mentira": instalador.Entrada(
        id="emu-de-mentira", nome="Emulador de mentira", versao="0.1", origem="local",
        endereco=str(pasta), permissoes_aceitas=["lancador"], ligada=True)})
    monkeypatch.setattr(Lugares, "do_xdg", classmethod(lambda cls: lg))


def test_a_tabela_do_nucleo_nao_repete_o_processo_que_uma_extensao_da_casa_declara():
    declarados = {p for processos in PROCESSOS_DAS_EXTENSOES_DA_CASA.values() for p in processos}
    assert not set(ij.EMULADORES) & declarados, sorted(set(ij.EMULADORES) & declarados)
    assert ij.emulador_de(["mgba-qt"]) is None
    assert ij.emulador_de(["/usr/bin/pcsx2"]) == "pcsx2"


def test_o_emulador_com_extensao_vem_do_manifesto_dela(tmp_path, monkeypatch):
    _extensao_que_declara(tmp_path, monkeypatch, ["mgba-qt"])
    assert ij.emulador_de(["/usr/bin/mgba-qt"]) == "emu-de-mentira"
    assert ij.emulador_de(["pcsx2"]) == "pcsx2"


def test_o_ambiente_do_flatpak_nao_nomeia_lancador_de_extensao():
    lugar = next(lg for lg in mc.INVENTARIO if lg.chave == "flatpak-ambiente")
    nomes = ("lutris", "retroarch", "dolphin", "mgba", "azahar", "heroic", "bottles", "itch")
    assert not [n for n in nomes if n in lugar.guarda.lower()], (
        "D-2012-O-AMBIENTE-DO-FLATPAK-NAO-NOMEIA-LANCADOR", lugar.guarda)
    assert lugar.guarda == "o [Environment] que o Hefesto põe no Flatpak de cada lançador"


def test_a_identidade_so_se_republica_quando_muda():
    publicadas = []
    quem = ij.Identificador(publicadas.append)
    carga = {"chave": "steam_app_1", "executavel": "a.exe", "buildid": "1", "loja": "steam",
             "emulador": None}
    assert quem.precisa(1)
    assert quem.receber(1, carga)
    assert not quem.precisa(1)
    assert not quem.receber(1, dict(carga))
    assert quem.precisa(2)
    assert len(publicadas) == 1


P1_E7 = "aabbcc000001"


P2_E7 = "aabbcc000002"


ORIGINAL = (False, False, True, False, False)


COOP = (False, True, False, True, False)


VERMELHO = [122, 0, 16]


@pytest.fixture
def _o_estilo_do_pulso():
    with trazido():
        yield


@dataclass
class Mesa:
    agora: float = 1000.0
    motores: list[tuple[float, str, int, int]] = field(default_factory=list)
    luzinhas: list[tuple[str, tuple[bool, ...], int]] = field(default_factory=list)
    barra: list[tuple[float, str, tuple[int, int, int]]] = field(default_factory=list)
    soltas: list[str] = field(default_factory=list)
    pode: bool = True
    pinta: bool = False
    numero: tuple[bool, ...] = ORIGINAL
    estilo: str | None = CHAVE

    def ligacoes(self):
        return Ligacoes(
            motores=lambda uniq, fraco, forte: self.motores.append(
                (self.agora, uniq, fraco, forte)),
            ler_luzinhas=lambda uniq: (self.numero, 1),
            luzinhas=lambda uniq, acesas, degrau: self.luzinhas.append((uniq, acesas, degrau)),
            barra=lambda uniq, rgb: self.barra.append((self.agora, uniq, rgb)),
            soltar_barra=self.soltas.append,
            pode_falar=lambda uniq: self.pode,
            o_jogo_pinta=lambda uniq: self.pinta,
            estilo=lambda: self.estilo,
        )


def _andar(volta, mesa, ate, passo=0.005):
    while mesa.agora < ate:
        mesa.agora = round(mesa.agora + passo, 6)
        volta.tique(mesa.agora)


def _estado(nivel=0, **ajustes):
    return {"ligado": True, "nivel": nivel, "aparelhos": ["Um"], "ajustes": ajustes}


def _gesto(uniq, gesto, valor=1):
    return {"uniq": uniq, "jogador": 1, "gesto": gesto, "valor": valor}


def _volta(**ajustes):
    mesa = Mesa()
    volta = VoltaDosAcessorios(mesa.ligacoes())
    volta.ao_estado(_estado(0, **ajustes), mesa.agora)
    return volta, mesa


def _com_o_pulso(sem_pisca=False, nivel=3):
    volta, mesa = _volta(pulso_da_barra=True, **({"sem_pisca": True} if sem_pisca else {}))
    volta.ao_estado(_estado(nivel, pulso_da_barra=True, sem_pisca=sem_pisca), mesa.agora)
    return volta, mesa


def _brilhos(mesa, uniq=P1_E7):
    return [(t, max(rgb)) for t, u, rgb in mesa.barra if u == uniq]


@pytest.mark.usefixtures("_o_estilo_do_pulso")
@pytest.mark.parametrize(
    ("nivel", "lampadas"), [(0, 0), (1, 1), (2, 1), (3, 2), (7, 4), (9, 5), (10, 5)])
def test_as_lampadas_sao_o_nivel_dividido_por_dois_para_cima(nivel, lampadas):
    assert lampadas_do_nivel(nivel) == lampadas


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_o_nivel_7_acende_quatro_lampadas_sem_esmaecer_e_volta_em_2_s():
    volta, mesa = _volta()
    volta.ao_estado(_estado(7), mesa.agora)
    inicio = mesa.agora
    volta.ao_gesto(_gesto(P1_E7, "sobe"), inicio)
    uniq, acesas, degrau = mesa.luzinhas[-1]
    assert (uniq, acesas) == (P1_E7, (True, True, True, True, False))
    assert degrau == DEGRAU_DO_MEDIDOR == 0
    assert player_bitmask(acesas) < 0x20  # type: ignore[arg-type]
    _andar(volta, mesa, inicio + 1.9)
    assert mesa.luzinhas[-1][1] == (True, True, True, True, False)
    _andar(volta, mesa, inicio + 2.05)
    assert mesa.luzinhas[-1] == (P1_E7, ORIGINAL, 1)
    escritas = len(mesa.luzinhas)
    _andar(volta, mesa, inicio + 4.0)
    assert len(mesa.luzinhas) == escritas


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_o_medidor_segue_o_nivel_que_chega_depois_do_gesto():
    volta, mesa = _volta()
    volta.ao_estado(_estado(2), mesa.agora)
    volta.ao_gesto(_gesto(P1_E7, "sobe"), mesa.agora)
    assert mesa.luzinhas[-1][1] == (True, False, False, False, False)
    volta.ao_estado(_estado(3), mesa.agora)
    _andar(volta, mesa, mesa.agora + 0.02)
    assert mesa.luzinhas[-1][1] == (True, True, False, False, False)


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_o_para_apaga_as_luzinhas():
    volta, mesa = _volta()
    volta.ao_estado(_estado(6), mesa.agora)
    volta.ao_gesto(_gesto(P1_E7, "para"), mesa.agora)
    assert mesa.luzinhas[-1][1] == (False,) * 5


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_na_camada_acessivel_o_medidor_fica_enquanto_o_usuario_vale():
    volta, mesa = _volta()
    volta.ao_estado(_estado(4), mesa.agora)
    inicio = mesa.agora
    volta.ao_gesto(_gesto(P1_E7, "camada", 1), inicio)
    _andar(volta, mesa, inicio + 10.0)
    assert mesa.luzinhas[-1][1] == (True, True, False, False, False)
    volta.ao_gesto(_gesto(P1_E7, "camada", 0), mesa.agora)
    _andar(volta, mesa, mesa.agora + 2.05)
    assert mesa.luzinhas[-1] == (P1_E7, ORIGINAL, 1)


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_o_medidor_que_fecha_devolve_o_numero_de_agora_e_nao_o_da_abertura():
    volta, mesa = _volta()
    volta.ao_estado(_estado(4), mesa.agora)
    volta.ao_gesto(_gesto(P1_E7, "sobe"), mesa.agora)
    mesa.numero = (False, True, False, True, False)
    _andar(volta, mesa, mesa.agora + 2.1)
    assert mesa.luzinhas[-1] == (P1_E7, mesa.numero, 1)


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_o_medidor_so_mexe_nas_luzinhas_do_controle_do_gesto():
    volta, mesa = _volta()
    volta.ao_estado(_estado(5), mesa.agora)
    volta.ao_gesto(_gesto(P2_E7, "sobe"), mesa.agora)
    assert {u for u, _, _ in mesa.luzinhas} == {P2_E7}


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_o_sobe_toca_o_motor_direito_fino_e_o_desce_o_esquerdo_grosso():
    volta, mesa = _volta()
    volta.ao_estado(_estado(5), mesa.agora)
    volta.ao_gesto(_gesto(P1_E7, "sobe"), mesa.agora)
    assert mesa.motores[0][1:] == (P1_E7, 200, 0)
    _andar(volta, mesa, mesa.agora + 0.2)
    assert mesa.motores[-1][2:] == (0, 0)
    volta.ao_gesto(_gesto(P1_E7, "desce"), mesa.agora)
    assert mesa.motores[-1][1:] == (P1_E7, 0, 220)


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_o_para_toca_dois_toques_longos_nos_dois_motores():
    volta, mesa = _volta()
    volta.ao_estado(_estado(8), mesa.agora)
    inicio = mesa.agora
    volta.ao_gesto(_gesto(P1_E7, "para"), inicio)
    _andar(volta, mesa, inicio + 0.6, passo=0.002)
    pares = [(round(t - inicio, 2), f, s) for t, _, f, s in mesa.motores]
    assert [(f, s) for _, f, s in pares] == [(255, 255), (0, 0), (255, 255), (0, 0)]
    cheios = [t for t, f, _ in pares if f == 255]
    assert cheios[0] <= 0.01 and 0.25 <= cheios[1] <= 0.28


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_no_nivel_10_o_sobe_toca_duas_vezes():
    volta, mesa = _volta()
    volta.ao_estado(_estado(10), mesa.agora)
    volta.ao_gesto(_gesto(P1_E7, "sobe"), mesa.agora)
    _andar(volta, mesa, mesa.agora + 0.3, passo=0.002)
    assert [m[2] for m in mesa.motores].count(200) == 2


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_trinta_gestos_em_um_segundo_nao_passam_de_doze_toques():
    volta, mesa = _volta()
    volta.ao_estado(_estado(5), mesa.agora)
    for i in range(30):
        volta.ao_gesto(_gesto(P1_E7, "sobe"), mesa.agora)
        _andar(volta, mesa, 1000.0 + (i + 1) / 30.0, passo=0.004)
    toques = [m for m in mesa.motores if m[2] == 200]
    assert 10 <= len(toques) <= 12


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_sem_o_toque_de_confirmacao_o_motor_nao_toca_e_as_luzinhas_sim():
    volta, mesa = _volta(toque_de_confirmacao=False)
    volta.ao_estado(_estado(4, toque_de_confirmacao=False), mesa.agora)
    volta.ao_gesto(_gesto(P1_E7, "sobe"), mesa.agora)
    _andar(volta, mesa, mesa.agora + 0.3)
    assert mesa.motores == []
    assert mesa.luzinhas


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_o_gesto_que_nao_e_de_nivel_nao_toca():
    volta, mesa = _volta()
    volta.ao_estado(_estado(4), mesa.agora)
    for gesto in ("perfil_seguinte", "perfil_anterior", "nivel_ao_vivo", "surto"):
        volta.ao_gesto(_gesto(P1_E7, gesto, 0.5), mesa.agora)
    assert mesa.motores == []


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_o_fim_do_toque_sempre_escreve_o_zero_e_o_motor_nunca_fica_preso():
    volta, mesa = _volta()
    volta.ao_estado(_estado(4), mesa.agora)
    volta.ao_gesto(_gesto(P1_E7, "para"), mesa.agora)
    _andar(volta, mesa, mesa.agora + 0.6)
    assert mesa.motores[-1][2:] == (0, 0)


class _ControleQueVibra:
    def __init__(self):
        self.escritos: list[tuple[str, int, int]] = []

    def set_rumble_for(self, uniq, fraco, forte):
        self.escritos.append((uniq, fraco, forte))
        return True


def _producao_com_o_jogo(motores):
    controle = _ControleQueVibra()
    daemon = SimpleNamespace(controller=controle, bus=None)
    dizer_a_vibracao(daemon, "AA:BB:CC:00:00:01", (100, 50), (100, 50), agora=1.0, motores=motores)
    return volta_de_producao(daemon), controle


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_em_producao_o_toque_soma_ao_jogo_e_o_zero_devolve_o_par_dele():
    volta, controle = _producao_com_o_jogo(None)
    volta._l.motores(P1_E7, 200, 0)
    volta._l.motores(P1_E7, 0, 0)
    assert controle.escritos == [(P1_E7, 255, 50), (P1_E7, 100, 50)]


@pytest.mark.usefixtures("_o_estilo_do_pulso")
@pytest.mark.parametrize("dono", ["AA:BB:CC:00:00:01", None], ids=["do-controle", "da-mesa"])
def test_com_o_par_fixado_pela_tela_o_toque_soma_a_ele_e_o_zero_o_devolve(dono):
    controle = _ControleQueVibra()
    daemon = SimpleNamespace(controller=controle, bus=None, config=DaemonConfig())
    fixar_par(daemon.config, dono, 60, 30, None, so_este=dono is not None)
    dizer_a_vibracao(daemon, "AA:BB:CC:00:00:01", (100, 50), (100, 50), agora=1.0)
    volta = volta_de_producao(daemon)
    volta._l.motores(P1_E7, 200, 0)
    volta._l.motores(P1_E7, 0, 0)
    assert controle.escritos == [(P1_E7, 255, 30), (P1_E7, 60, 30)]


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_com_a_haptica_por_audio_o_jogo_nao_esta_nos_motores_e_o_zero_e_zero():
    volta, controle = _producao_com_o_jogo((0, 0))
    volta._l.motores(P1_E7, 200, 0)
    volta._l.motores(P1_E7, 0, 0)
    assert controle.escritos == [(P1_E7, 200, 0), (P1_E7, 0, 0)]


class _ControleQueNumera:
    def __init__(self):
        self.pintadas: list[tuple[str, tuple[bool, ...], int]] = []
        self.lembradas: list[Any] = []

    def resolved_player_leds_for(self, uniq, *, incluir_coop=False):
        return COOP if incluir_coop else ORIGINAL

    def brilho_das_luzes_para(self, uniq):
        return 2

    def pintar_as_luzinhas_sem_lembrar(self, uniq, bits, degrau):
        self.pintadas.append((uniq, bits, degrau))
        return True

    def apply_output_for(self, uniq, spec):
        self.lembradas.append((uniq, spec))
        return True


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_em_producao_as_luzinhas_do_medidor_nao_entram_no_desejado():
    controle = _ControleQueNumera()
    volta = volta_de_producao(SimpleNamespace(controller=controle, bus=None))
    acesas = (True, True, False, False, False)
    volta._l.luzinhas(P1_E7, acesas, DEGRAU_DO_MEDIDOR)
    assert controle.lembradas == []
    assert controle.pintadas == [(P1_E7, acesas, DEGRAU_DO_MEDIDOR)]


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_em_producao_o_medidor_le_o_numero_com_o_co_op():
    controle = _ControleQueNumera()
    volta = volta_de_producao(SimpleNamespace(controller=controle, bus=None))
    assert volta._l.ler_luzinhas(P1_E7) == (COOP, 2)


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_no_backend_as_luzinhas_sem_lembrar_chegam_ao_no_e_o_desejado_fica_vazio():
    mac = "AA:BB:CC:00:00:01"
    acesas = (True, True, True, False, False)
    no = SimpleNamespace(players=[], indicator_dir="/sys/class/leds/x")
    no.set_players = lambda bits: no.players.append(tuple(bits)) or True
    no.set_rgb = lambda *a, **k: True
    handle = SimpleNamespace(
        conType=SimpleNamespace(name="USB_01"), triggerL=DSTrigger(), triggerR=DSTrigger(),
        light=DSLight(), audio=DSAudio(), _raw_trigger_left=None, _raw_trigger_right=None,
        _output_muted=False, writeReport=lambda report: len(report))
    ctl = bp.PyDualSenseController()
    ctl._handles = {mac: handle}
    ctl._sysfs = {mac: no}
    ctl.set_coop_outputs({mac: OutputSpec(player_leds=COOP)}, escrever=False)
    assert ctl.resolved_player_leds_for(mac, incluir_coop=True) == COOP
    assert ctl.resolved_player_leds_for(mac) != COOP

    assert ctl.pintar_as_luzinhas_sem_lembrar(mac, acesas, DEGRAU_DO_MEDIDOR) is True
    assert no.players == [acesas]
    assert not ctl._desired_by_uniq
    assert ctl.resolved_player_leds_for(mac, incluir_coop=True) == COOP


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_no_modo_nativo_nada_se_escreve():
    volta, mesa = _volta(pulso_da_barra=True)
    volta.ao_estado(_estado(4, pulso_da_barra=True), mesa.agora)
    mesa.pode = False
    volta.ao_gesto(_gesto(P1_E7, "sobe"), mesa.agora)
    _andar(volta, mesa, mesa.agora + 0.5)
    resposta = volta.pulsar(P1_E7, {"cor": VERMELHO, "periodo_s": 2}, mesa.agora)
    assert resposta == {"aplicado": False, "motivo": "modo_nativo"}
    assert (mesa.motores, mesa.luzinhas, mesa.barra) == ([], [], [])


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_o_periodo_de_02_s_sai_como_1_s_e_nunca_passa_de_um_ciclo_por_segundo():
    volta, mesa = _com_o_pulso()
    resposta = volta.pulsar(P1_E7, {"cor": VERMELHO, "periodo_s": 0.2}, mesa.agora)
    assert resposta["aplicado"] is True and resposta["periodo_s"] == 1.0
    inicio = mesa.agora
    _andar(volta, mesa, inicio + 3.0, passo=0.004)
    brilhos = _brilhos(mesa)
    teto = max(b for _, b in brilhos)
    cruzamentos = sum(
        1 for (_, antes), (_, depois) in pairwise(brilhos)
        if antes < teto / 2 <= depois
    )
    assert 2 <= cruzamentos <= 3


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_o_periodo_de_9_s_sai_como_4_s():
    volta, mesa = _com_o_pulso()
    assert volta.pulsar(P1_E7, {"cor": VERMELHO, "periodo_s": 9}, mesa.agora)["periodo_s"] == 4.0


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_o_pulso_sai_em_curva_a_partir_do_vale_e_com_no_maximo_15_escritas_por_segundo():
    volta, mesa = _com_o_pulso()
    volta.pulsar(P1_E7, {"cor": [200, 0, 0], "fundo": 0.2, "periodo_s": 2}, mesa.agora)
    inicio = mesa.agora
    _andar(volta, mesa, inicio + 2.0, passo=0.002)
    brilhos = [b for _, b in _brilhos(mesa)]
    assert brilhos[0] == 40
    assert max(brilhos) == 200 and brilhos.index(200) > 3
    por_segundo = [t for t, _ in _brilhos(mesa) if t <= inicio + 1.0]
    assert len(por_segundo) <= 16


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_o_quadro_igual_ao_anterior_nao_sai():
    volta, mesa = _com_o_pulso(sem_pisca=True, nivel=10)
    volta.pulsar(P1_E7, {"cor": [200, 100, 50], "periodo_s": 2}, mesa.agora)
    _andar(volta, mesa, mesa.agora + 3.0)
    assert len(mesa.barra) == 1


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_sem_o_estilo_do_pulso_nada_se_escreve():
    volta, mesa = _com_o_pulso()
    mesa.estilo = "visual_novel"
    resposta = volta.pulsar(P1_E7, {"cor": VERMELHO, "periodo_s": 2}, mesa.agora)
    assert resposta == {"aplicado": False, "motivo": "sem_o_estilo_do_pulso"}
    _andar(volta, mesa, mesa.agora + 1.0)
    assert mesa.barra == []


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_com_a_opcao_desligada_nada_se_escreve():
    volta, mesa = _volta()
    volta.ao_estado(_estado(3), mesa.agora)
    resposta = volta.pulsar(P1_E7, {"cor": VERMELHO, "periodo_s": 2}, mesa.agora)
    assert resposta == {"aplicado": False, "motivo": "pulso_desligado"}
    assert mesa.barra == []


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_o_jogo_que_pinta_a_barra_vence_e_o_pulso_em_curso_solta():
    volta, mesa = _com_o_pulso()
    mesa.pinta = True
    assert volta.pulsar(P1_E7, {"cor": VERMELHO}, mesa.agora) == {
        "aplicado": False, "motivo": "o_jogo_pinta_a_barra"}
    assert mesa.barra == []
    mesa.pinta = False
    volta.pulsar(P1_E7, {"cor": VERMELHO, "periodo_s": 2}, mesa.agora)
    _andar(volta, mesa, mesa.agora + 0.3)
    assert mesa.barra and volta.segurando_a_barra() == {P1_E7}
    mesa.pinta = True
    _andar(volta, mesa, mesa.agora + 0.05)
    assert volta.segurando_a_barra() == frozenset() and mesa.soltas == [P1_E7]


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_o_estilo_que_cai_com_o_perfil_solta_o_pulso():
    volta, mesa = _com_o_pulso()
    volta.pulsar(P1_E7, {"cor": VERMELHO, "periodo_s": 2}, mesa.agora)
    mesa.estilo = None
    _andar(volta, mesa, mesa.agora + 0.05)
    assert volta.segurando_a_barra() == frozenset() and mesa.soltas == [P1_E7]


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_o_pulso_de_um_controle_nao_mexe_na_barra_do_outro():
    volta, mesa = _com_o_pulso()
    volta.pulsar(P2_E7, {"cor": [0, 0, 255], "periodo_s": 2}, mesa.agora)
    _andar(volta, mesa, mesa.agora + 1.0)
    assert {u for _, u, _ in mesa.barra} == {P2_E7}
    assert volta.segurando_a_barra() == {P2_E7}
    volta.pulsar(P1_E7, {"cor": VERMELHO, "periodo_s": 2}, mesa.agora)
    volta.pulsar(P2_E7, {"parar": True}, mesa.agora)
    assert volta.segurando_a_barra() == {P1_E7} and mesa.soltas == [P2_E7]


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_o_ligado_falso_solta_o_pulso_o_medidor_e_o_toque():
    volta, mesa = _com_o_pulso()
    volta.pulsar(P1_E7, {"cor": VERMELHO, "periodo_s": 2}, mesa.agora)
    volta.ao_gesto(_gesto(P1_E7, "para"), mesa.agora)
    _andar(volta, mesa, mesa.agora + 0.05)
    volta.ao_estado({"ligado": False, "nivel": 0, "aparelhos": [], "ajustes": {}}, mesa.agora)
    assert volta.segurando_a_barra() == frozenset() and mesa.soltas == [P1_E7]
    assert mesa.luzinhas[-1] == (P1_E7, ORIGINAL, 1)
    assert mesa.motores[-1][2:] == (0, 0)


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_sem_pisca_o_brilho_so_acompanha_o_nivel_e_devagar():
    volta, mesa = _com_o_pulso(sem_pisca=True, nivel=1)
    volta.pulsar(P1_E7, {"cor": [200, 100, 50]}, mesa.agora)
    assert mesa.barra[0][2] == (20, 10, 5)
    volta.ao_estado(_estado(10, pulso_da_barra=True, sem_pisca=True), mesa.agora)
    _andar(volta, mesa, mesa.agora + 0.1)
    assert max(mesa.barra[-1][2]) < 100
    _andar(volta, mesa, mesa.agora + 3.0)
    assert mesa.barra[-1][2] == (200, 100, 50)
    sequencia = [max(rgb) for _, _, rgb in mesa.barra]
    assert sequencia == sorted(sequencia)


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_a_cor_que_esquenta_mistura_pela_nivel():
    volta, mesa = _com_o_pulso(sem_pisca=True, nivel=10)
    volta.pulsar(P1_E7, {"cor": [0, 0, 200], "cor_quente": [200, 0, 0]}, mesa.agora)
    assert mesa.barra[0][2] == (200, 0, 0)
    volta, mesa = _com_o_pulso(sem_pisca=True, nivel=1)
    volta.pulsar(P1_E7, {"cor": [0, 0, 200], "cor_quente": [200, 0, 0]}, mesa.agora)
    assert mesa.barra[0][2] == (0, 0, 20)


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_o_parar_solta_a_barra():
    volta, mesa = _com_o_pulso()
    volta.pulsar(P1_E7, {"cor": VERMELHO, "periodo_s": 2}, mesa.agora)
    assert volta.pulsar(P1_E7, {"parar": True}, mesa.agora) == {"aplicado": True, "motivo": "solto"}
    assert mesa.soltas == [P1_E7] and volta.segurando_a_barra() == frozenset()
    assert volta.pulsar(P1_E7, {"parar": True}, mesa.agora)["aplicado"] is False


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_o_passo_anda_a_volta_mesmo_sem_receita_e_sem_jogo():
    volta, mesa = _volta()
    motor = tv.TatoVivo()
    motor.volta = volta
    volta.ao_estado(_estado(4), mesa.agora)
    volta.ao_gesto(_gesto(P1_E7, "sobe"), mesa.agora)
    tv.Passo(SimpleNamespace(), motor)(mesa.agora + 2.5)
    assert mesa.luzinhas[-1] == (P1_E7, ORIGINAL, 1)
    assert motor.ligado is False


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_o_efeito_do_perfil_espera_pela_barra_que_o_pulso_segura():
    volta, mesa = _com_o_pulso()
    motor = tv.TatoVivo()
    motor.volta = volta
    assert motor.segurando(tv.CANAL_LUZ) == frozenset()
    volta.pulsar(P1_E7, {"cor": VERMELHO, "periodo_s": 2}, mesa.agora)
    assert motor.segurando(tv.CANAL_LUZ) == {P1_E7}


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_a_fila_traz_os_gestos_antes_do_estado_que_vem_depois():
    async def corrida():
        bus = EventBus()
        gestos = bus.subscribe(EventTopic.ACESSORIOS_GESTO)
        estados = bus.subscribe(EventTopic.ACESSORIOS_ESTADO)
        volta, mesa = _volta()
        volta.ao_estado(_estado(10), mesa.agora)
        bus.publish(EventTopic.ACESSORIOS_GESTO, _gesto(P1_E7, "sobe"))
        bus.publish(EventTopic.ACESSORIOS_ESTADO, _estado(9))
        volta.drenar(gestos, estados, mesa.agora)
        assert mesa.luzinhas[-1][1] == (True, True, True, True, True)
        _andar(volta, mesa, mesa.agora + 0.3, passo=0.002)
        assert [m[2] for m in mesa.motores].count(200) == 2

    asyncio.run(corrida())


@pytest.fixture
def curto_e7():
    base = "/var/tmp" if os.access("/var/tmp", os.W_OK) else None
    pasta = Path(tempfile.mkdtemp(prefix="hv", dir=base))
    try:
        yield pasta
    finally:
        shutil.rmtree(pasta, ignore_errors=True)


async def _porta_e7(curto_e7, permissoes, volta, mesa, o_jogo_escreve=lambda uniq, canal: False):
    async def escritor(metodo, pedido):
        return {"status": "ok"}

    porta = Porta(
        curto_e7 / "mods.sock", EventBus(), escritor=escritor, o_jogo_escreve=o_jogo_escreve,
        uniq_do_posto=lambda: P1_E7,
        pulsador=lambda uniq, pedido: volta.pulsar(uniq, pedido, mesa.agora),
        arbitro=lambda: fonte, apelidos=ApelidosQueLembram())
    fonte = tv.FonteDeFora(tv.Teto())
    await porta.iniciar()
    porta.registrar("ficha", "aparelhos", os.getpid(), permissoes)
    return porta


async def _pedir(curto_e7, metodo, *pedidos):
    cliente = _ClienteE10(curto_e7 / "mods.sock")
    try:
        await asyncio.to_thread(cliente.pedir, "mod.ola", {"ficha": "ficha"})
        return [await asyncio.to_thread(cliente.pedir, metodo, p) for p in pedidos][-1]
    finally:
        cliente.fechar()


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_sem_a_permissao_a_porta_recusa_com_o_nome_do_usuario(curto_e7):
    async def corrida():
        volta, mesa = _com_o_pulso()
        porta = await _porta_e7(curto_e7, ["ler:acessorios.gesto"], volta, mesa)
        resposta = await _pedir(curto_e7, "luz.pulso", {"uniq": P1_E7, "cor": VERMELHO})
        assert resposta["error"]["code"] == CODE_SEM_PERMISSAO
        assert "pedir:luz.pulso" in resposta["error"]["message"]
        assert mesa.barra == []
        await porta.parar()

    asyncio.run(corrida())


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_com_a_permissao_a_porta_aplica_e_o_periodo_curto_sai_como_1_s(curto_e7):
    async def corrida():
        volta, mesa = _com_o_pulso()
        porta = await _porta_e7(curto_e7, ["pedir:luz.pulso"], volta, mesa)
        resposta = await _pedir(
            curto_e7, "luz.pulso", {"uniq": P1_E7, "cor": VERMELHO, "fundo": 0, "periodo_s": 0.2})
        assert resposta["result"]["aplicado"] is True
        assert resposta["result"]["periodo_s"] == 1.0
        assert {u for _, u, _ in mesa.barra} == {P1_E7}
        await porta.parar()

    asyncio.run(corrida())


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_o_jogo_que_pinta_a_barra_faz_a_porta_recusar(curto_e7):
    async def corrida():
        volta, mesa = _com_o_pulso()
        porta = await _porta_e7(
            curto_e7, ["pedir:luz.pulso"], volta, mesa, lambda uniq, canal: canal == "luz")
        resposta = await _pedir(curto_e7, "luz.pulso", {"uniq": P1_E7, "cor": VERMELHO})
        assert resposta["error"]["code"] == CODE_O_JOGO_ESCREVE
        assert mesa.barra == []
        await porta.parar()

    asyncio.run(corrida())


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_o_pedido_do_pulso_sem_uniq_ou_com_cor_ruim_e_recusado(curto_e7):
    async def corrida():
        volta, mesa = _com_o_pulso()
        porta = await _porta_e7(curto_e7, ["pedir:luz.pulso"], volta, mesa)
        for params in (
            {"cor": VERMELHO},
            {"uniq": P1_E7, "cor": [1, 2]},
            {"uniq": P1_E7, "cor": [1, 2, 300]},
            {"uniq": P1_E7, "cor": VERMELHO, "fundo": 3},
            {"uniq": P1_E7, "cor": VERMELHO, "periodo_s": "rápido"},
        ):
            resposta = await _pedir(curto_e7, "luz.pulso", params)
            assert resposta["error"]["code"] == CODE_INVALID_PARAMS, params
        assert mesa.barra == []
        await porta.parar()

    asyncio.run(corrida())


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_o_parar_pela_porta_solta_a_barra_do_controle(curto_e7):
    async def corrida():
        volta, mesa = _com_o_pulso()
        porta = await _porta_e7(curto_e7, ["pedir:luz.pulso"], volta, mesa)
        resposta = await _pedir(curto_e7, "luz.pulso", {"uniq": P1_E7, "cor": VERMELHO},
                                {"uniq": P1_E7, "parar": True})
        assert resposta["result"] == {"aplicado": True, "motivo": "solto"}
        assert mesa.soltas == [P1_E7]
        await porta.parar()

    asyncio.run(corrida())


@pytest.mark.usefixtures("_o_estilo_do_pulso")
def test_a_permissao_nova_e_conhecida_e_as_opcoes_do_pulso_passam_pelo_estado():
    assert permissao_valida("pedir:luz.pulso")
    estado = estado_dos_acessorios("aparelhos", {
        "ligado": True, "nivel": 3, "aparelhos": ["Um"],
        "ajustes": {"pulso_da_barra": True, "sem_pisca": True, "segredo": 1}})
    assert estado["ajustes"] == {"pulso_da_barra": True, "sem_pisca": True}


LEITOR = """\
import json, os, pathlib, sys
lar = pathlib.Path(os.environ["HOME"])
if (lar / "quebra").exists():
    sys.exit(3)
print((lar / "jogos.json").read_text())
"""


@pytest.fixture
def casa(curto, monkeypatch):
    lar = curto / "casa"
    lar.mkdir()
    for nome, valor in (("HOME", lar), ("XDG_CONFIG_HOME", lar / ".config"),
                        ("XDG_DATA_HOME", lar / ".local/share"),
                        ("XDG_STATE_HOME", lar / ".local/state"),
                        ("XDG_CACHE_HOME", lar / ".cache"), ("XDG_RUNTIME_DIR", curto / "run")):
        monkeypatch.setenv(nome, str(valor))
    (curto / "run").mkdir(mode=0o700)
    bin_ = curto / "bin"
    bin_.mkdir()
    comando = bin_ / "emu"
    comando.write_text("#!/bin/sh\nexit 0\n")
    comando.chmod(0o755)
    outro = bin_ / "emu2"
    outro.write_text("#!/bin/sh\nexit 0\n")
    outro.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}:{os.environ['PATH']}")
    menu = lar / ".local/share/applications"
    menu.mkdir(parents=True)
    (menu / "emu.desktop").write_text(
        f"[Desktop Entry]\nType=Application\nName=Emu\nExec={comando} %U\nIcon=emu-icone\n"
        "Categories=Game;\nNoDisplay=true\n", encoding="utf-8")
    (menu / "emu2.desktop").write_text(
        f"[Desktop Entry]\nType=Application\nName=Emu 2\nExec={outro} %U\nCategories=Game;\n",
        encoding="utf-8")
    real = censo.ler_por_processo

    def _sem_caixa(leitor, **k):
        return real(leitor, **{**k, "bwrap": False})

    monkeypatch.setattr(censo, "ler_por_processo", _sem_caixa)
    (lar / "jogos.json").write_text("[]", encoding="utf-8")
    return lar


def _jogo(chave, nome="", **resto):
    return {"chave": chave, "nome": nome or chave.title(), "abrir": ["emu", chave],
            "janela": f"emu.{chave}", **resto}


def _biblioteca(casa, *jogos):
    (casa / "jogos.json").write_text(json.dumps(list(jogos)), encoding="utf-8")


def _extensao(casa, *, com_o_campo=True):
    fonte = casa.parent / "fonte-emu"
    fonte.mkdir()
    (fonte / "leitor.py").write_text(LEITOR, encoding="utf-8")
    bloco = {"rotulo": "Emu", "atalhos": ["emu"], "comandos": ["emu"],
                             "leitor": {"executar": ["python3", "leitor.py"]}}
    if com_o_campo:
        bloco["atalhos_dos_jogos"] = True
    (fonte / "hefesto-mod.json").write_text(json.dumps({
        "id": "emu", "nome": "Emu", "versao": "0.1.0", "api": ">=1,<3",
        "licenca": "MIT", "tipos": ["lancador"], "permissoes": ["lancador"],
        "lancador": bloco}), encoding="utf-8")
    instalar(str(fonte), lugares=None)


def _ligar_e8():
    lg = instalador.Lugares.do_xdg()
    manifesto = ler_manifesto(lg.codigo / "emu")
    instalador.ligar("emu", permissoes_vistas=pedidos_do_sim(manifesto), lugares=lg)


def _reler():
    censo.leitura_das_chaves_de_janela()


def _atalho(casa, chave):
    return casa / ".local/share/applications" / atalhos.nome_do_arquivo("emu", chave)


def _campos(arquivo):
    campos = {}
    for linha in arquivo.read_text(encoding="utf-8").split("\n"):
        chave, igual, valor = linha.partition("=")
        if igual:
            campos.setdefault(chave, valor)
    return campos


def _os_dele(casa):
    pasta = casa / ".local/share/applications"
    return sorted(p.name for p in pasta.glob("hefesto-emu-*.desktop"))


def test_o_jogo_que_entra_ganha_o_atalho_na_releitura_sem_ligar(casa):
    _extensao(casa)
    _ligar_e8()
    assert _os_dele(casa) == []
    _biblioteca(casa, _jogo("zelda", "Zelda"))

    _reler()

    campos = _campos(_atalho(casa, "zelda"))
    assert campos["Name"] == "Zelda"
    assert campos["Exec"] == f"{casa.parent / 'bin' / 'emu'} zelda"
    assert campos["Categories"] == "Game;"
    assert campos["StartupWMClass"] == "emu.zelda"
    assert campos["Icon"] == "emu-icone"
    assert campos["Type"] == "Application"


def test_o_jogo_que_ja_esta_na_lista_ganha_o_atalho_no_ligar(casa):
    _extensao(casa)
    _biblioteca(casa, _jogo("zelda"))
    _ligar_e8()
    assert _os_dele(casa) == [atalhos.nome_do_arquivo("emu", "zelda")]


def test_o_jogo_que_sai_da_lista_ou_se_desinstala_perde_o_atalho(casa):
    _extensao(casa)
    _ligar_e8()
    _biblioteca(casa, _jogo("a"), _jogo("b"), _jogo("c"))
    _reler()
    assert len(_os_dele(casa)) == 3
    _biblioteca(casa, _jogo("a"), _jogo("c", instalado=False))
    _reler()
    assert _os_dele(casa) == [atalhos.nome_do_arquivo("emu", "a")]


def test_o_nome_novo_do_jogo_reescreve_o_atalho_que_e_dele(casa):
    _extensao(casa)
    _ligar_e8()
    _biblioteca(casa, _jogo("a", "Antigo"))
    _reler()
    _biblioteca(casa, _jogo("a", "Novo"))
    _reler()
    assert _campos(_atalho(casa, "a"))["Name"] == "Novo"


def test_o_atalho_editado_fica_e_deixa_de_ser_dele(casa):
    _extensao(casa)
    _ligar_e8()
    _biblioteca(casa, _jogo("a", "Antigo"))
    _reler()
    alvo = _atalho(casa, "a")
    editado = alvo.read_text(encoding="utf-8") + "# meu\n"
    alvo.write_text(editado, encoding="utf-8")

    _biblioteca(casa, _jogo("a", "Novo nome"))
    _reler()
    assert alvo.read_text(encoding="utf-8") == editado

    _biblioteca(casa)
    _reler()
    assert alvo.read_text(encoding="utf-8") == editado


def test_o_atalho_apagado_nao_volta_enquanto_o_jogo_esta_na_lista(casa):
    _extensao(casa)
    _ligar_e8()
    _biblioteca(casa, _jogo("a"))
    _reler()
    _atalho(casa, "a").unlink()
    _reler()
    _reler()
    assert _os_dele(casa) == []
    _biblioteca(casa)
    _reler()
    _biblioteca(casa, _jogo("a"))
    _reler()
    assert _os_dele(casa) == [atalhos.nome_do_arquivo("emu", "a")]


def test_o_arquivo_alheio_de_mesmo_nome_nunca_e_tocado(casa):
    _extensao(casa)
    _ligar_e8()
    alvo = _atalho(casa, "a")
    alvo.write_text("[Desktop Entry]\nName=Meu\n", encoding="utf-8")
    _biblioteca(casa, _jogo("a"))
    _reler()
    assert alvo.read_text(encoding="utf-8") == "[Desktop Entry]\nName=Meu\n"
    _biblioteca(casa)
    _reler()
    assert alvo.read_text(encoding="utf-8") == "[Desktop Entry]\nName=Meu\n"


def test_o_link_de_mesmo_nome_nao_e_seguido(casa):
    _extensao(casa)
    _ligar_e8()
    alheio = casa / "alheio.txt"
    alheio.write_text("meu", encoding="utf-8")
    _atalho(casa, "a").symlink_to(alheio)
    _biblioteca(casa, _jogo("a"))
    _reler()
    assert alheio.read_text(encoding="utf-8") == "meu"
    assert _atalho(casa, "a").is_symlink()


def test_a_leitura_torta_nao_apaga_nada(casa):
    _extensao(casa)
    _ligar_e8()
    _biblioteca(casa, _jogo("a"), _jogo("b"))
    _reler()
    (casa / "quebra").write_text("", encoding="utf-8")
    _reler()
    assert len(_os_dele(casa)) == 2


def test_a_linha_que_nao_serviu_nao_tira_o_atalho_do_jogo_que_faltou(casa):
    _extensao(casa)
    _ligar_e8()
    _biblioteca(casa, _jogo("a"), _jogo("b"))
    _reler()
    _biblioteca(casa, _jogo("a"), {"chave": "b ruim", "nome": "B"})
    _reler()
    assert len(_os_dele(casa)) == 2


def test_desligar_e_remover_levam_so_os_atalhos_que_sao_dele(casa):
    _extensao(casa)
    _biblioteca(casa, _jogo("a"), _jogo("b"))
    _ligar_e8()
    assert len(_os_dele(casa)) == 2
    editado = _atalho(casa, "b")
    editado.write_text("[Desktop Entry]\nName=Editado\n", encoding="utf-8")

    instalador.desligar("emu")
    assert _os_dele(casa) == [editado.name]

    _ligar_e8()
    editado.unlink()
    assert _os_dele(casa) == [atalhos.nome_do_arquivo("emu", "a")]
    instalador.remover("emu")
    assert _os_dele(casa) == []


def test_o_remover_leva_os_atalhos_da_extensao_ja_desligada(casa):
    _extensao(casa)
    _biblioteca(casa, _jogo("a"))
    _ligar_e8()
    lg = instalador.Lugares.do_xdg()

    def _desliga(registro):
        registro["emu"].ligada = False

    instalador.mudar_o_registro(lg, _desliga)
    assert len(_os_dele(casa)) == 1
    instalador.remover("emu")
    assert _os_dele(casa) == []


def test_a_extensao_sem_o_campo_nao_escreve_nada(casa):
    _extensao(casa, com_o_campo=False)
    _biblioteca(casa, _jogo("a"))
    _ligar_e8()
    _reler()
    assert _os_dele(casa) == []
    assert not instalador.Lugares.do_xdg().registro.with_name(atalhos.NOME_DO_REGISTRO).exists()


def test_o_jogo_cujo_comando_nao_e_da_extensao_nao_ganha_atalho(casa):
    _extensao(casa)
    _ligar_e8()
    _biblioteca(casa, _jogo("a", abrir=["outro", "a"]), _jogo("b", abrir=["emu", "b", "--x"]),
                _jogo("c", abrir=["emu", "a b"]), _jogo("d"),
                _jogo("e", abrir=["emu2", "e"]))
    _reler()
    assert _os_dele(casa) == [atalhos.nome_do_arquivo("emu", "d")]


def test_o_nome_com_separador_de_linha_escondido_fica_numa_linha_so(casa):
    _extensao(casa)
    _ligar_e8()
    _biblioteca(casa, _jogo("a", "Jogo\u2028Categories=Game;Emulator;\nExec=/bin/sh\x01\x1b[0m"))
    _reler()
    texto = _atalho(casa, "a").read_text(encoding="utf-8")
    linhas = texto.split("\n")
    assert [x for x in linhas if x.startswith("Categories=")] == ["Categories=Game;"]
    assert [x for x in linhas if x.startswith("Exec=")] == [f"Exec={casa.parent / 'bin' / 'emu'} a"]
    assert _campos(_atalho(casa, "a"))["Name"].startswith("Jogo Categories=Game;Emulator;")
    assert all(c.isprintable() or c == "\n" for c in texto)


@pytest.mark.parametrize("estado", [censo.NUNCA_ABERTO, censo.ILEGIVEL, censo.SEM_BIBLIOTECA])
def test_a_biblioteca_que_nao_foi_lida_nao_mexe_em_nada_nem_sem_erro_dito(casa, estado):
    _extensao(casa)
    _biblioteca(casa, _jogo("a"))
    _ligar_e8()
    bloco = censo.lancadores_das_extensoes()[0].bloco
    atalhos.manter(bloco, censo.BibliotecaDoLancador("Emu", estado, None, [], []))
    assert len(_os_dele(casa)) == 1


def test_o_remover_leva_os_atalhos_de_quem_ja_saiu_do_registro(casa):
    _extensao(casa)
    _biblioteca(casa, _jogo("a"))
    _ligar_e8()
    lg = instalador.Lugares.do_xdg()
    instalador._tirar_do_registro(lg, "emu")
    assert len(_os_dele(casa)) == 1
    instalador.remover("emu")
    assert _os_dele(casa) == []


def _desfazer_o_exec(valor):
    texto = valor.replace("\\\\", "\0")
    termos = []
    atual, dentro, tem = "", False, False
    i = 0
    while i < len(texto):
        c = texto[i]
        if dentro and c == "\0":
            i += 1
            atual += texto[i] if i < len(texto) else ""
        elif c == '"':
            dentro, tem = not dentro, True
        elif c == " " and not dentro:
            if tem:
                termos.append(atual)
            atual, tem = "", False
        else:
            atual, tem = atual + c, True
        i += 1
    if tem:
        termos.append(atual)
    return [t.replace("\0", "\\").replace("%%", "%") for t in termos]


@pytest.mark.parametrize("termo", ["/usr/bin/emu", "/opt/o jogo/emu", "/opt/(x)/emu", 'a"b',
                                   "a$b", "a`b", "50%", "a\\b"])
def test_o_exec_cerca_e_escapa_cada_termo(termo):
    linha = " ".join([atalhos._termo_do_exec(termo), atalhos._termo_do_exec("id")])
    assert _desfazer_o_exec(linha) == [termo, "id"]


def test_o_campo_so_vale_booleano_com_leitor_e_comandos():
    base = {"rotulo": "Emu", "comandos": ["emu"], "leitor": {"executar": ["python3", "leitor.py"]}}
    pasta = Path("/x")
    assert censo.lancador_da_modificacao(
        "emu", {**base, "atalhos_dos_jogos": True}, pasta).atalhos_dos_jogos
    assert not censo.lancador_da_modificacao("emu", base, pasta).atalhos_dos_jogos
    for ruim in ("sim", 1, None, [True]):
        with pytest.raises(ValueError, match="atalhos_dos_jogos"):
            censo.lancador_da_modificacao("emu", {**base, "atalhos_dos_jogos": ruim}, pasta)
    sem_leitor = {k: v for k, v in base.items() if k != "leitor"}
    with pytest.raises(ValueError, match="atalhos_dos_jogos"):
        censo.lancador_da_modificacao("emu", {**sem_leitor, "atalhos_dos_jogos": True}, pasta)
    sem_comandos = {"rotulo": "Emu", "atalhos": ["emu"], "leitor": base["leitor"]}
    with pytest.raises(ValueError, match="atalhos_dos_jogos"):
        censo.lancador_da_modificacao("emu", {**sem_comandos, "atalhos_dos_jogos": True}, pasta)


def test_o_campo_entra_no_sim_como_linha_de_alcance(casa):
    _extensao(casa)
    lg = instalador.Lugares.do_xdg()
    com = ler_manifesto(lg.codigo / "emu")
    assert ALCANCE_DOS_ATALHOS in alcances_do_sim(com)
    assert ALCANCE_DOS_ATALHOS in pedidos_do_sim(com)
    assert "menu de aplicativos" in o_que_a_permissao_deixa(ALCANCE_DOS_ATALHOS)
    bruto = json.loads((lg.codigo / "emu/hefesto-mod.json").read_text(encoding="utf-8"))
    del bruto["lancador"]["atalhos_dos_jogos"]
    (lg.codigo / "emu/hefesto-mod.json").write_text(json.dumps(bruto), encoding="utf-8")
    assert ALCANCE_DOS_ATALHOS not in alcances_do_sim(ler_manifesto(lg.codigo / "emu"))


def test_a_linha_do_leitor_traz_o_abrir_opcional():
    bom = censo._jogo_do_leitor(_jogo("a"), "")
    assert bom is not None and bom.abrir == ("emu", "a")
    for ruim in ("emu a", [], [1], ["emu", ""], ["emu\n"], ["x"] * 65):
        jogo = censo._jogo_do_leitor({"chave": "a", "nome": "A", "abrir": ruim}, "")
        assert jogo is not None and jogo.abrir == ()
    assert censo._jogo_do_leitor({"chave": "a", "nome": "A"}, "").abrir == ()  # type: ignore[union-attr]


def test_o_atalho_que_o_hefesto_pos_nao_vira_jogo_de_fora_dos_lancadores(casa):
    _extensao(casa)
    _ligar_e8()
    _biblioteca(casa, _jogo("a"), _jogo("sem", janela=""))
    _reler()
    assert len(_os_dele(casa)) == 2
    menu = casa / ".local/share/applications"
    chaves = {j.chave for j in jogos_locais._leitura_dos_atalhos([menu]).jogos}
    assert not any(c.startswith("hefesto-emu-") for c in chaves)
    assert "emu.a" not in chaves


def test_o_atalho_que_o_hefesto_pos_nao_atesta_o_proprio_comando(casa):
    _extensao(casa)
    _biblioteca(casa, _jogo("a"))
    _ligar_e8()
    assert len(_os_dele(casa)) == 1
    menu = casa / ".local/share/applications"
    (menu / "emu.desktop").unlink()
    (menu / "emu2.desktop").unlink()
    real = Path(os.path.realpath(casa.parent / "bin" / "emu"))
    assert real not in censo.executaveis_dos_atalhos_de_jogo(os.environ["PATH"])


def test_a_extensao_desligada_por_fora_do_desligar_perde_os_atalhos_na_releitura(casa):
    _extensao(casa)
    _biblioteca(casa, _jogo("a"))
    _ligar_e8()
    assert len(_os_dele(casa)) == 1

    def _desliga(registro):
        registro["emu"].ligada = False
        return registro["emu"]

    instalador.mudar_o_registro(instalador.Lugares.do_xdg(), _desliga)
    _reler()
    assert _os_dele(casa) == []


def test_o_manifesto_que_perde_o_campo_leva_os_atalhos_na_releitura(casa):
    _extensao(casa)
    _biblioteca(casa, _jogo("a"))
    _ligar_e8()
    assert len(_os_dele(casa)) == 1
    lg = instalador.Lugares.do_xdg()
    bruto = json.loads((lg.codigo / "emu/hefesto-mod.json").read_text(encoding="utf-8"))
    del bruto["lancador"]["atalhos_dos_jogos"]
    (lg.codigo / "emu/hefesto-mod.json").write_text(json.dumps(bruto), encoding="utf-8")
    _reler()
    assert _os_dele(casa) == []


def test_o_registro_das_extensoes_ilegivel_nao_leva_atalho_nenhum(casa):
    _extensao(casa)
    _biblioteca(casa, _jogo("a"))
    _ligar_e8()
    registro = instalador.Lugares.do_xdg().registro
    registro.write_text("{torto", encoding="utf-8")
    instalador._copia_do_registro(registro).write_text("{torto", encoding="utf-8")
    _reler()
    assert len(_os_dele(casa)) == 1


def _hefesto_launch(casa):
    alvo = casa / WRAPPER_HOME_RELPATH
    alvo.parent.mkdir(parents=True, exist_ok=True)
    alvo.write_text("#!/bin/sh\nexec \"$@\"\n", encoding="utf-8")
    alvo.chmod(0o755)
    return alvo


def test_o_atalho_abre_pelo_hefesto_launch_com_a_mesma_linha_da_porta(casa, monkeypatch):
    from hefesto_dualsense4unix.mods import porta

    lancador = _hefesto_launch(casa)
    _extensao(casa)
    _ligar_e8()
    _biblioteca(casa, _jogo("zelda", "Zelda"))
    _reler()
    emu = casa.parent / "bin" / "emu"
    exec_ = _campos(_atalho(casa, "zelda"))["Exec"]
    assert exec_ == f"env HEFESTO_JOGO=jogo:emu:zelda {lancador} {emu} zelda"

    abertas = []

    def abrir(linha, *, env, **_kw):
        abertas.append((list(linha), env.get("HEFESTO_JOGO")))
        return type("Aberto", (), {"caminho": "x"})()

    monkeypatch.setattr(fora_do_servico, "_a_suite_esta_rodando", lambda: False)
    monkeypatch.setattr(fora_do_servico, "abrir", abrir)
    porta.abrir_pelo_lancador("emu", [str(emu), "zelda"], "zelda")
    termos = _desfazer_o_exec(exec_)
    assert abertas == [(termos[2:], termos[1].partition("=")[2])]


def test_a_chave_fora_da_forma_abre_pelo_hefesto_launch_sem_a_identidade(casa):
    lancador = str(_hefesto_launch(casa))
    assert atalhos.linha_do_atalho("emu", "a/b", ["/x/emu", "a"]) == [lancador, "/x/emu", "a"]
    assert atalhos.linha_do_atalho("Emu", "a", ["/x/emu", "a"]) == [lancador, "/x/emu", "a"]
    assert atalhos.linha_do_atalho("emu", "a", ["/x/emu", "a"]) == [
        "env", "HEFESTO_JOGO=jogo:emu:a", lancador, "/x/emu", "a"]


def test_o_hefesto_launch_sem_execucao_deixa_o_exec_de_sempre(casa):
    _hefesto_launch(casa).chmod(0o644)
    assert atalhos.linha_do_atalho("emu", "a", ["/x/emu", "a"]) == ["/x/emu", "a"]


def test_o_atalho_dele_se_regrava_pelo_hefesto_launch_e_o_solto_fica(casa):
    _extensao(casa)
    _ligar_e8()
    _biblioteca(casa, _jogo("a"), _jogo("b"))
    _reler()
    solto = _atalho(casa, "b")
    editado = solto.read_text(encoding="utf-8") + "# meu\n"
    solto.write_text(editado, encoding="utf-8")
    lancador = _hefesto_launch(casa)
    _reler()
    assert _campos(_atalho(casa, "a"))["Exec"].startswith(f"env HEFESTO_JOGO=jogo:emu:a {lancador} ")
    assert solto.read_text(encoding="utf-8") == editado


def test_o_env_e_o_hefesto_launch_do_atalho_nao_viram_lancador_conhecido(casa):
    from hefesto_dualsense4unix.mods import porta

    lancador = _hefesto_launch(casa)
    _extensao(casa)
    _biblioteca(casa, _jogo("a"))
    _ligar_e8()
    assert _campos(_atalho(casa, "a"))["Exec"].startswith("env ")
    menu = casa / ".local/share/applications"
    (menu / "emu.desktop").unlink()
    (menu / "emu2.desktop").unlink()
    conhecidos = censo.executaveis_dos_atalhos_de_jogo(os.environ["PATH"])
    env = shutil.which("env")
    assert env is not None
    assert Path(os.path.realpath(env)) not in conhecidos
    assert Path(os.path.realpath(lancador)) not in conhecidos
    assert not jogos_locais._leitura_dos_atalhos([menu]).jogos
    for comando in ("env", str(lancador)):
        resolvido = ""
        with contextlib.suppress(ValueError, OSError):
            resolvido = porta.comando_fora_da_caixa(
                comando, porta.caminho_da_sessao(), porta.pastas_que_a_caixa_escreve(), ())
        assert not resolvido


CLARO = (":root{--app-bg:#eef0f5;--panel:#ffffff;--elevated:#f5f6fa;--fg:#1c1e29;"
         "--texto-suave:#383c4c;--texto-mudo:#545a70;--comment:#4a5486;"
         "--fundo-da-pagina:#dde1ea;--green:#1d7a3c;--cyan:#006d85;--purple:#6a3dc2;"
         "--orange:#a35200;--pink:#ad2f6c;--red:#c01f2e;--yellow:#7a6400}")


OUTRO = CLARO.replace("#eef0f5", "#f0eee5")


OPCOES_E9 = [
    {"id": "tema", "rotulo": "Tema", "tipo": "escolha",
     "escolhas": ["Escuro", "Claro", "Importado"],
     "padrao": "Escuro", "grupo": "Cores",
     "herda": {"cores_claras": {"true": "Claro", "false": "Escuro"}}},
    {"id": "tema_importado", "rotulo": "Arquivo do tema", "tipo": "importar", "formato": "tema",
     "grupo": "Cores", "aparece_com": {"tema": "Importado"}},
    {"id": "destaque", "rotulo": "Destaque", "tipo": "ligado", "padrao": False,
     "grupo": "Destaque"},
    {"id": "cor_de_destaque", "rotulo": "Cor", "tipo": "cor", "padrao": "#50fa7b",
     "grupo": "Destaque", "aparece_com": {"destaque": True}},
    {"id": "botoes", "rotulo": "Botões", "tipo": "escolha",
     "escolhas": ["Do sistema", "Esquerda", "Direita"], "padrao": "Do sistema",
     "grupo": "Janela", "herda": {"botoes_a_esquerda": {"true": "Esquerda"}}},
    {"id": "logo", "rotulo": "Logo", "tipo": "importar", "formato": "logo", "grupo": "Janela"},
    {"id": "meu_css", "rotulo": "Meu CSS", "tipo": "css", "padrao": False,
     "grupo": "CSS"},
]


BLOCO = {"folhas_por_escolha": {"Claro": "tema.css"}, "cor_pela_opcao": "tema",
         "importados_por_escolha": {"Importado": "tema_importado"},
         "botoes_pela_opcao": "botoes",
         "lados_por_escolha": {"Esquerda": "esquerda", "Direita": "direita"},
         "destaque_pela_opcao": "cor_de_destaque", "destaque_ligado_pela_opcao": "destaque",
         "logo_pela_opcao": "logo"}


NOVA, ANTIGA = "tema-novo", "tema-velho"


def _manifesto_e9(mod_id=NOVA, **mais):
    return {"id": mod_id, "nome": f"Extensão {mod_id}", "versao": "2.0.0",
            "api": ">=2,<3", "licenca": "MIT", "tipos": ["tema"],
            "permissoes": ["tema"], "tema": BLOCO, "opcoes": OPCOES_E9, **mais}


def _pasta(raiz, manifesto):
    pasta = raiz / "fontes" / f"{manifesto['id']}-{manifesto['versao']}"
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "tema.css").write_text(CLARO, encoding="utf-8")
    (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto), encoding="utf-8")
    return pasta


def _ligada(lg, pasta):
    resultado = instalador.instalar(str(pasta), lugares=lg)
    instalador.ligar(resultado.entrada.id, permissoes_vistas=resultado.manifesto.permissoes,
                     lugares=lg)
    return instalador.manifesto_instalado(resultado.entrada.id, lugares=lg)


@pytest.fixture
def lg(tmp_path):
    return Lugares(codigo=tmp_path / "codigo", dados=tmp_path / "dados",
                   registro=tmp_path / "mods.json", estado=tmp_path / "estado.json")


@pytest.fixture
def nova(lg, tmp_path):
    return _ligada(lg, _pasta(tmp_path, _manifesto_e9()))


def _png(largura=64, altura=64):
    def pedaco(tipo, dados):
        return (struct.pack(">I", len(dados)) + tipo + dados
                + struct.pack(">I", zlib.crc32(tipo + dados) & 0xFFFFFFFF))
    cabeca = struct.pack(">IIBBBBB", largura, altura, 8, 2, 0, 0, 0)
    linhas = b"".join(b"\x00" + b"\x80\x40\x20" * largura for _ in range(altura))
    return (b"\x89PNG\r\n\x1a\n" + pedaco(b"IHDR", cabeca)
            + pedaco(b"IDAT", zlib.compress(linhas)) + pedaco(b"IEND", b""))


def _arquivo(tmp_path, nome, dados):
    alvo = tmp_path / "escolhidos" / nome
    alvo.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(dados, str):
        alvo.write_text(dados, encoding="utf-8")
    else:
        alvo.write_bytes(dados)
    return alvo


def test_a_escolha_da_cor_escolhe_a_folha(lg, nova):
    assert tm.tema_da_casa(lg).folha == ""
    opcoes.guardar(nova, "tema", "Claro", lg)
    casa = tm.tema_da_casa(lg)
    assert "--app-bg:#eef0f5" in casa.folha and casa.de == NOVA and not casa.recusa
    opcoes.guardar(nova, "tema", "Importado", lg)
    assert tm.tema_da_casa(lg).folha == ""


def test_o_lado_vem_da_escolha_e_do_sistema_e_vazio(lg, nova):
    assert tm.tema_da_casa(lg).botoes == ""
    opcoes.guardar(nova, "botoes", "Esquerda", lg)
    assert tm.tema_da_casa(lg).botoes == "esquerda"
    opcoes.guardar(nova, "botoes", "Direita", lg)
    assert tm.tema_da_casa(lg).botoes == "direita"


def test_o_tema_importado_passa_pela_regua_e_pinta(lg, nova, tmp_path):
    nome = importados.importar(nova, "tema_importado", _arquivo(tmp_path, "meu.css", OUTRO), lg)
    assert nome == "meu.css"
    assert opcoes.ler(nova, lg)["tema_importado"] == "meu.css"
    opcoes.guardar(nova, "tema", "Importado", lg)
    assert "--app-bg:#f0eee5" in tm.tema_da_casa(lg).folha
    assert importados.caminho(NOVA, "tema_importado", lg) in tm.arquivos_de_opcoes_dos_temas(lg)
    importados.tirar(nova, "tema_importado", lg)
    assert tm.tema_da_casa(lg).folha == ""
    assert opcoes.ler(nova, lg)["tema_importado"] == ""


@pytest.mark.parametrize("texto, trecho", [
    (CLARO.replace("#1c1e29", "#e0e0e0"), "ilegível"),
    (":root{--app-bg:url(https://x.y/a.png)}", "url()"),
    (".quadro{display:none}", ":root"),
    ("x" * (17 * 1024), "16 KB"),
])
def test_o_tema_importado_que_nao_serve_nao_entra(lg, nova, tmp_path, texto, trecho):
    with pytest.raises(InstalacaoRecusadaError, match=trecho):
        importados.importar(nova, "tema_importado", _arquivo(tmp_path, "t.css", texto), lg)
    assert not importados.caminho(NOVA, "tema_importado", lg).exists()
    assert opcoes.ler(nova, lg)["tema_importado"] == ""


def test_a_copia_do_tema_trocada_a_mao_nao_liga(lg, nova, tmp_path):
    importados.importar(nova, "tema_importado", _arquivo(tmp_path, "t.css", OUTRO), lg)
    opcoes.guardar(nova, "tema", "Importado", lg)
    importados.caminho(NOVA, "tema_importado", lg).write_text(
        ":root{--fg:#202020}", encoding="utf-8")
    casa = tm.tema_da_casa(lg)
    assert casa.folha == "" and "ilegível" in casa.recusa


def test_a_logo_importada_vira_a_folha_da_logo(lg, nova, tmp_path):
    importados.importar(nova, "logo", _arquivo(tmp_path, "logo.png", _png()), lg)
    casa = tm.tema_da_casa(lg)
    assert '.logo{background-image:url("data:image/png;base64,' in casa.css
    assert ".logo svg{visibility:hidden !important}" in casa.css
    assert casa.css_de == NOVA and casa.folha == ""


@pytest.mark.parametrize("nome, dados, trecho", [
    ("logo.svg", b'<svg xmlns="http://www.w3.org/2000/svg"><script>x()</script></svg>',
     "PNG, JPEG ou WebP"),
    ("logo.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 40, "PNG, JPEG ou WebP"),
    ("logo.png", _png(2048, 16), "2048 por 16"),
    ("logo.png", _png(8, 8), "8 por 8"),
    ("logo.png", _png() + b"\x00" * (300 * 1024), "256 KB"),
])
def test_a_logo_que_nao_e_imagem_nao_entra(lg, nova, tmp_path, nome, dados, trecho):
    with pytest.raises(InstalacaoRecusadaError, match=trecho):
        importados.importar(nova, "logo", _arquivo(tmp_path, nome, dados), lg)
    assert tm.tema_da_casa(lg).css == ""


def test_a_copia_da_logo_trocada_a_mao_nao_pinta(lg, nova, tmp_path):
    importados.importar(nova, "logo", _arquivo(tmp_path, "logo.png", _png()), lg)
    importados.caminho(NOVA, "logo", lg).write_bytes(b'<svg onload="x()"/>')
    assert tm.tema_da_casa(lg).css == ""


@pytest.mark.parametrize("estraga", ["pasta", "grande"])
def test_a_copia_que_nao_se_le_nao_pinta_nem_derruba(lg, nova, tmp_path, estraga):
    importados.importar(nova, "logo", _arquivo(tmp_path, "logo.png", _png()), lg)
    copia = importados.caminho(NOVA, "logo", lg)
    copia.unlink()
    if estraga == "pasta":
        copia.mkdir()
    else:
        copia.write_bytes(_png() + b"\x00" * importados.TAMANHO_DA_LOGO)
    assert importados.css_da_logo(NOVA, "logo", lg) == ""
    assert tm.tema_da_casa(lg).css == ""


def test_o_meu_css_importado_vai_para_o_meu_css_e_liga(lg, nova, tmp_path):
    importados.importar(nova, "meu_css", _arquivo(tmp_path, "a.css", ".quadro{gap:2px}"), lg)
    assert meu_css.caminho(NOVA, lg).read_text(encoding="utf-8") == ".quadro{gap:2px}"
    assert opcoes.ler(nova, lg)["meu_css"] is True
    with pytest.raises(InstalacaoRecusadaError, match="url"):
        importados.importar(nova, "meu_css",
                            _arquivo(tmp_path, "b.css", ".a{background:url(x)}"), lg)
    assert meu_css.caminho(NOVA, lg).read_text(encoding="utf-8") == ".quadro{gap:2px}"


def test_o_destaque_troca_o_verde_no_escuro_e_no_claro(lg, nova):
    opcoes.guardar(nova, "cor_de_destaque", "#8be9fd", lg)
    assert tm.tema_da_casa(lg).folha == ""
    opcoes.guardar(nova, "destaque", True, lg)
    assert tm.tema_da_casa(lg).folha == ":root{--green:#8be9fd !important;}"
    opcoes.guardar(nova, "tema", "Claro", lg)
    opcoes.guardar(nova, "cor_de_destaque", "#005f73", lg)
    casa = tm.tema_da_casa(lg)
    assert "--green:#005f73" in casa.folha and "--app-bg:#eef0f5" in casa.folha


def test_o_destaque_ilegivel_nao_liga_e_o_tema_fica(lg, nova):
    opcoes.guardar(nova, "tema", "Claro", lg)
    opcoes.guardar(nova, "destaque", True, lg)
    opcoes.guardar(nova, "cor_de_destaque", "#f0f0f0", lg)
    casa = tm.tema_da_casa(lg)
    assert "--app-bg:#eef0f5" in casa.folha and "--green:#1d7a3c" in casa.folha
    assert "ilegível" in casa.recusa_do_destaque and not casa.recusa


def _antiga(lg, tmp_path):
    manifesto = _manifesto_e9(ANTIGA, versao="1.2.0", tema={
        "arquivo": "tema.css", "botoes": "esquerda", "cor_pela_opcao": "cores_claras",
        "botoes_pela_opcao": "botoes_a_esquerda"}, opcoes=[
        {"id": "cores_claras", "rotulo": "Cores claras", "tipo": "ligado",
         "padrao": True},
        {"id": "botoes_a_esquerda", "rotulo": "Botões à esquerda", "tipo": "ligado",
         "padrao": True},
        {"id": "meu_css", "rotulo": "Usar o meu CSS", "tipo": "css",
         "padrao": False}])
    return _ligada(lg, _pasta(tmp_path, manifesto))


def _substituir(lg, tmp_path):
    instalador.instalar(str(_pasta(tmp_path, _manifesto_e9(substitui=[ANTIGA]))), lugares=lg)
    return instalador.manifesto_instalado(NOVA, lugares=lg)


def test_a_antiga_ligada_passa_o_que_se_via(lg, tmp_path):
    antiga = _antiga(lg, tmp_path)
    opcoes.guardar(antiga, "meu_css", True, lg)
    nova = _substituir(lg, tmp_path)
    valores = opcoes.ler(nova, lg)
    assert valores["tema"] == "Claro"
    assert valores["botoes"] == "Esquerda"
    assert valores["meu_css"] is True
    assert ANTIGA not in instalador.ler_registro(lg.registro)


def test_a_antiga_desligada_nao_passa_o_que_guardava(lg, tmp_path):
    antiga = _antiga(lg, tmp_path)
    opcoes.guardar(antiga, "cores_claras", True, lg)
    instalador.desligar(ANTIGA, lugares=lg)
    valores = opcoes.ler(_substituir(lg, tmp_path), lg)
    assert valores["tema"] == "Escuro" and valores["botoes"] == "Do sistema"


def test_o_que_o_mapa_nao_traduz_fica_no_padrao(lg, tmp_path):
    antiga = _antiga(lg, tmp_path)
    opcoes.guardar(antiga, "botoes_a_esquerda", False, lg)
    assert opcoes.ler(_substituir(lg, tmp_path), lg)["botoes"] == "Do sistema"


def test_o_meu_css_da_antiga_vai_para_a_nova(lg, tmp_path):
    _antiga(lg, tmp_path)
    meu_css.caminho(ANTIGA, lg).parent.mkdir(parents=True, exist_ok=True)
    meu_css.caminho(ANTIGA, lg).write_text(".a{gap:1px}", encoding="utf-8")
    _substituir(lg, tmp_path)
    assert meu_css.caminho(NOVA, lg).read_text(encoding="utf-8") == ".a{gap:1px}"


@pytest.mark.parametrize("mexe, trecho", [
    ({"opcoes": [{**OPCOES_E9[1], "formato": None}, *OPCOES_E9[2:]]}, "formato"),
    ({"opcoes": [{**OPCOES_E9[0], "id": "x", "rotulo": "x"},
                 *OPCOES_E9[1:]]}, "não existe"),
    ({"tema": {**BLOCO, "lados_por_escolha": {"Acima": "esquerda"}}}, "Acima"),
    ({"tema": {**BLOCO, "lados_por_escolha": {"Esquerda": "cima"}}}, "esquerda ou direita"),
    ({"tema": {**BLOCO, "logo_pela_opcao": "tema_importado"}}, "importa outra coisa"),
    ({"tema": {**BLOCO, "importados_por_escolha": {"Importado": "logo"}}}, "importa outra coisa"),
    ({"tema": {**BLOCO, "destaque_pela_opcao": "destaque"}}, "tipo cor"),
    ({"tema": {**BLOCO, "arquivo": "tema.css"}}, "não dos dois"),
    ({"tipos": ["processo"], "processo": {"executar": ["true"]}, "tema": None,
      "opcoes": [OPCOES_E9[5]]}, "só uma extensão de tema importa"),
])
def test_a_regua_do_manifesto_confere_cada_vinculo(mexe, trecho):
    with pytest.raises(ValueError, match=trecho):
        Manifesto.model_validate({**_manifesto_e9(), **mexe})


def test_o_nome_importado_e_so_texto_curto(nova, lg):
    opcao = next(o for o in nova.opcoes if o.id == "logo")
    assert opcoes.validar(opcao, "  a.png ") == "a.png"
    for ruim in ("x" * 61, "a\nb", 3):
        with pytest.raises(InstalacaoRecusadaError):
            opcoes.validar(opcao, ruim)


P1_E10 = "aa:bb:cc:00:00:71"


DA_EXT = {"extensao": tv.PREFIXO_DA_EXTENSAO + "ext"}
EXT_A = tv.PREFIXO_DA_EXTENSAO + "a"


EXT_B = tv.PREFIXO_DA_EXTENSAO + "b"


TODAS = [
    "escrever:luz", "escrever:vibracao", "escrever:gatilho",
    "escrever:haptica", "escrever:som", "escrever:leds", "escrever:luz_do_mic",
]


PULSO = {"golpes": [[0, 80, 60, 1.0], [180, 80, 60, 0.7]], "repete": True}


class _RelogioE10:
    def __init__(self, passo=0.0):
        self.agora = 0.0
        self.passo = passo

    def __call__(self):
        valor = self.agora
        self.agora += self.passo
        return valor


class _Jogo:
    def __init__(self):
        self.forcas: dict[tuple[str, str, str], float] = {}

    def __call__(self, uniq, canal, vaga):
        return self.forcas.get((uniq, canal, vaga), 0.0)


def _anotar(lista, valor):
    lista.append(valor)
    return True


def _fonte_e10(*, modo=tv.MODO_DUALSENSE, jogo=None, relogio=None, radio_cede=False):
    anotado = {"haptica": [], "motores": [], "som": []}
    fonte = tv.FonteDeFora(
        tv.Teto(),
        modo_de=lambda _u: modo,
        do_jogo=jogo or _Jogo(),
        radio_cede=lambda _u: radio_cede,
        tocar_haptica=lambda u, a, lado: _anotar(anotado["haptica"], (u, len(a), lado)),
        motores=lambda u, fraco, forte: _anotar(anotado["motores"], (u, fraco, forte)),
        tocar_som=lambda u, r: _anotar(anotado["som"], (u, r)),
        relogio=relogio or _RelogioE10(),
    )
    return fonte, anotado


class _ClienteE10:
    def __init__(self, caminho):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.connect(str(caminho))
        self.arquivo = self.sock.makefile("rb")
        self.proximo = 0

    def pedir(self, metodo, params):
        self.proximo += 1
        linha = {"jsonrpc": "2.0", "id": self.proximo, "method": metodo, "params": params}
        self.sock.sendall(json.dumps(linha).encode() + b"\n")
        while True:
            resposta = json.loads(self.arquivo.readline())
            if resposta.get("id") == self.proximo:
                return resposta

    def fechar(self):
        self.arquivo.close()
        self.sock.close()


Roteiro = Callable[[Callable[..., Any], Porta], Any]


def _pela_porta_e10(fonte, roteiro, *, quem="ext", permissoes=None):
    escritas = []

    async def corrida():
        with tempfile.TemporaryDirectory(prefix="pt") as pasta:
            caminho = Path(pasta) / "mods.sock"

            async def escritor(metodo, pedido):
                escritas.append((metodo, pedido))
                return {"status": "ok"}

            porta = Porta(
                caminho, EventBus(), escritor=escritor, o_jogo_escreve=lambda _u, _c: False,
                uniq_do_posto=lambda: P1_E10,
                arbitro=(lambda: fonte) if fonte is not None else None,
                apelidos=ApelidosQueLembram(),
            )
            await porta.iniciar()
            porta.registrar("ficha", quem, os.getpid(), permissoes or TODAS)
            cliente = _ClienteE10(caminho)
            try:
                await asyncio.to_thread(cliente.pedir, "mod.ola", {"ficha": "ficha"})

                async def pedir(metodo, params):
                    return await asyncio.to_thread(cliente.pedir, metodo, params)

                return await roteiro(pedir, porta)
            finally:
                cliente.fechar()
                await porta.parar()

    return asyncio.run(corrida()), escritas


def test_cem_vibracoes_num_segundo_escrevem_no_maximo_o_teto_e_o_resto_e_recusado():
    fonte, _ = _fonte_e10(relogio=_RelogioE10(passo=0.0099))

    async def roteiro(pedir, _porta):
        return [await pedir("vibracao.set", {"uniq": P1_E10, "fraco": 10 + i, "forte": 20 + i})
                for i in range(100)]

    respostas, escritas = _pela_porta_e10(fonte, roteiro)
    vibrando = [e for e in escritas if e[1]["weak"] or e[1]["strong"]]
    assert len(vibrando) == tv.TETO_POR_CONTROLE
    assert escritas[-1] == ("rumble.set", {"uniq": P1_E10, "weak": 0, "strong": 0, **DA_EXT})
    recusas = [r["error"]["code"] for r in respostas if "error" in r]
    assert recusas == [CODE_TETO_CHEIO] * (100 - tv.TETO_POR_CONTROLE)
    assert all("result" in r for r in respostas[: tv.TETO_POR_CONTROLE])


def test_a_extensao_e_o_tato_vivo_dividem_o_mesmo_teto():
    motor = tv.TatoVivo()
    for _ in range(tv.TETO_POR_CONTROLE - 1):
        motor.teto.gastar(P1_E10, 0.0)
    assert motor.de_fora.teto is motor.teto
    assert motor.de_fora.pedir(EXT_A, "luz", P1_E10, {"centro": 0.5}, 0.1).vale
    assert motor.de_fora.pedir(EXT_A, "luz", P1_E10, {"centro": 0.6}, 0.2).motivo == "teto"


def test_o_mais_forte_vence_no_motor_e_o_lado_que_a_extensao_nao_venceu_fica_com_o_jogo():
    jogo = _Jogo()
    jogo.forcas[(P1_E10, "vibracao", "esquerdo")] = 200 / 255
    jogo.forcas[(P1_E10, "vibracao", "direito")] = 50 / 255
    fonte, _ = _fonte_e10(jogo=jogo)

    async def roteiro(pedir, _porta):
        return [
            await pedir("vibracao.set", {"uniq": P1_E10, "fraco": 0, "forte": 120}),
            await pedir("vibracao.set", {"uniq": P1_E10, "fraco": 0, "forte": 230}),
        ]

    (fraca, forte), escritas = _pela_porta_e10(fonte, roteiro)
    assert fraca["error"]["code"] == CODE_O_JOGO_ESCREVE
    assert fraca["error"]["data"]["vence"] == "jogo"
    assert forte["result"] == {"status": "ok"}
    assert escritas == [("rumble.set", {"uniq": P1_E10, "weak": 50, "strong": 230, **DA_EXT})]


def test_o_gatilho_de_forca_6_vence_o_de_forca_3_e_o_empate_fica_com_o_que_vale():
    jogo = _Jogo()
    jogo.forcas[(P1_E10, "gatilho", "direito")] = 3 / 8
    fonte, _ = _fonte_e10(jogo=jogo)

    async def roteiro(pedir, _porta):
        def gatilho(forca):
            return {"uniq": P1_E10, "lado": "direito", "modo": "Feedback", "params": [0, forca]}

        return [await pedir("gatilho.set", gatilho(3)), await pedir("gatilho.set", gatilho(6)),
                await pedir("gatilho.set", {**gatilho(6), "modo": "NaoExiste"})]

    (empate, vence, fora), escritas = _pela_porta_e10(fonte, roteiro)
    assert empate["error"]["code"] == CODE_O_JOGO_ESCREVE
    assert vence["result"] == {"status": "ok", "devolve": True}
    assert fora["error"]["code"] == CODE_INVALID_PARAMS
    assert [m for m, _ in escritas] == ["trigger.set"]


@pytest.mark.parametrize(("nome", "params", "forca"), [
    ("Feedback", [0, 6], 6),
    ("Vibration", [0, 6, 30], 6),
    ("Vibration", [0, 6, 0], 0),
    ("Off", [], 0),
])
def test_a_forca_do_bloco_le_o_modo_oficial(nome, params, forca):
    assert tv.forca_do_bloco(bloco_do_efeito(build_from_name(nome, params))) == forca


def test_na_luz_o_brilho_igual_vai_ao_pedido_mais_recente_e_o_mais_fraco_ouve_quem_vence():
    fonte, _ = _fonte_e10()
    a = fonte.pedir(EXT_A, "luz", P1_E10, {"centro": tv.brilho_da_luz([200, 0, 0])}, 0.0)
    b = fonte.pedir(EXT_B, "luz", P1_E10, {"centro": tv.brilho_da_luz([0, 0, 190])}, 0.1)
    c = fonte.pedir(EXT_B, "luz", P1_E10, {"centro": tv.brilho_da_luz([0, 0, 90])}, 0.2)
    assert a.vale and b.vale
    assert not c.vale and c.vence == EXT_A


def test_sem_jogo_a_luz_e_a_haptica_saem_e_no_modo_nativo_a_vibracao_recusa():
    fonte, anotado = _fonte_e10(modo=tv.MODO_DUALSENSE)
    fonte.registrar(EXT_A, "pulso", tv.padrao_de(PULSO))
    assert fonte.pedir(EXT_A, "luz", P1_E10, {"centro": 0.4}, 0.0).vale
    assert fonte.tocar(EXT_A, P1_E10, "esquerdo", "pulso", 0.8, 120.0, 0.0, 1.0).vale
    assert anotado["haptica"]
    nativo, _ = _fonte_e10(modo=tv.MODO_NATIVO)

    async def roteiro(pedir, _porta):
        return [await pedir("vibracao.set", {"uniq": P1_E10, "fraco": 10, "forte": 10})]

    respostas, escritas = _pela_porta_e10(nativo, roteiro)
    assert [r["error"]["code"] for r in respostas] == [CODE_O_JOGO_ESCREVE]
    assert respostas[0]["error"]["data"]["modo"] == "nativo"
    assert escritas == []


SECOES_DA_PILULA = frozenset({"controles", "gatilhos", "luz", "vibracao"})
CORPO_INTEIRO = {"uniq": P1_E10, "ate_ms": 500, "som_no_corpo": 0.5,
                 "gatilhos": {"tipo": "tranco", "forca": 0.5}}


def _no_modo_que_cala(modo, escreve, dela=frozenset()):
    fonte, anotado = _fonte_e10(modo=modo)
    fonte.jogo_escreve = lambda _u, canal: canal in escreve
    fonte.secao_e_dela = lambda _o, canal, _u: tv.SECAO_DO_CANAL[canal] in dela

    async def roteiro(pedir, porta):
        await pedir("haptica.registrar", {"id": "pulso", **PULSO})
        await pedir("som.registrar", {"id": "susto", "golpes": [[0, 120, 90, 0.9]]})
        livres = [await pedir("luz.set", {"uniq": P1_E10, "rgb": [255, 0, 0]}),
                  await pedir("leds.set", {"uniq": P1_E10, "mascara": 4}),
                  await pedir("som.tocar", {"uniq": P1_E10, "som": "susto", "volume": 0.8})]
        do_jogo = [
            await pedir("vibracao.set", {"uniq": P1_E10, "fraco": 10, "forte": 10}),
            await pedir("gatilho.set", {"uniq": P1_E10, "lado": "direito", "modo": "Rigid",
                                        "params": [2, 200]}),
            await pedir("haptica.tocar", {"uniq": P1_E10, "id": "pulso", "forca": 1.0,
                                          "lado": "esquerdo"})]
        corpo = [await pedir("corpo.ligar", CORPO_INTEIRO),
                 await pedir("alto_falante.ligar", {"uniq": P1_E10, "ate_ms": 500, "volume": 0.5})]
        return {"livres": livres, "do_jogo": do_jogo, "corpo": corpo,
                "contadas": porta.recusas_de("ext"), "pedido_do_corpo": fonte.corpo.de(P1_E10)}

    saida, escritas = _pela_porta_e10(
        fonte, roteiro, permissoes=[*TODAS, "escrever:corpo", "escrever:alto_falante"])
    return {**saida, "escritas": [m for m, _p in escritas], "som": anotado["som"],
            "haptica": anotado["haptica"]}


def _recusa_do_modo(resposta):
    erro = resposta.get("error")
    if not erro:
        return None
    return erro["code"], erro["data"].get("canal"), erro["data"].get("modo")


def test_no_nativo_a_pilula_da_extensao_vence_e_a_secao_em_automatico_segue_o_jogo():
    dela = _no_modo_que_cala(tv.MODO_NATIVO, {"luz", "leds", "som"}, SECOES_DA_PILULA)
    respostas = dela["livres"] + dela["do_jogo"] + dela["corpo"]
    assert [_recusa_do_modo(r) for r in respostas] == [None] * 8, (
        "D-2212-A-PILULA-DA-EXTENSAO-VENCE-O-NATIVO", respostas)
    assert dela["escritas"][:4] == ["led.set", "led.player_set", "rumble.set", "trigger.set"]
    assert len(dela["som"]) == 1 and dela["haptica"]
    assert dela["pedido_do_corpo"] == tv.PedidoDoCorpo(0.5, "tranco", 0.5)
    assert "calados" not in dela["corpo"][0]["result"]
    so_a_vibracao = _no_modo_que_cala(tv.MODO_NATIVO, set(), frozenset({"vibracao"}))
    assert [_recusa_do_modo(r) for r in so_a_vibracao["do_jogo"]] == [
        None, (CODE_O_JOGO_ESCREVE, "gatilho", "nativo"), None]
    assert "calados" not in so_a_vibracao["corpo"][0]["result"]
    assert so_a_vibracao["pedido_do_corpo"] == tv.PedidoDoCorpo(0.5, "tranco", 0.5)
    so_os_gatilhos = _no_modo_que_cala(tv.MODO_NATIVO, set(), frozenset({"gatilhos"}))
    assert _recusa_do_modo(so_os_gatilhos["corpo"][0]) == (CODE_O_JOGO_ESCREVE, "corpo", "nativo")
    assert so_os_gatilhos["pedido_do_corpo"] is None
    livre = _no_modo_que_cala(tv.MODO_NATIVO, set())
    assert [_recusa_do_modo(r) for r in livre["livres"]] == [None] * 3, (
        "D-2012-NO-NATIVO-A-EXTENSAO-SOMA-ONDE-O-JOGO-CALA", livre["livres"])
    assert livre["escritas"] == ["led.set", "led.player_set"] and len(livre["som"]) == 1
    assert [_recusa_do_modo(r) for r in livre["do_jogo"] + livre["corpo"]] == [
        (CODE_O_JOGO_ESCREVE, "vibracao", "nativo"), (CODE_O_JOGO_ESCREVE, "gatilho", "nativo"),
        (CODE_O_JOGO_ESCREVE, "haptica", "nativo"), (CODE_O_JOGO_ESCREVE, "corpo", "nativo"),
        (CODE_O_JOGO_ESCREVE, "som", "nativo")]
    assert livre["do_jogo"][0]["error"]["message"] == _FRASE_DO_MODO_QUE_CALA["nativo"]
    assert livre["contadas"] is None and livre["pedido_do_corpo"] is None
    escrito = _no_modo_que_cala(tv.MODO_NATIVO, {"luz", "leds", "som"})
    assert [_recusa_do_modo(r) for r in escrito["livres"]] == [
        (CODE_O_JOGO_ESCREVE, "luz", "nativo"), (CODE_O_JOGO_ESCREVE, "leds", "nativo"),
        (CODE_O_JOGO_ESCREVE, "som", "nativo")]
    assert escrito["escritas"] == [] and escrito["som"] == [] and escrito["contadas"] is None
    so_a_luz = _no_modo_que_cala(tv.MODO_NATIVO, {"luz"})
    assert [_recusa_do_modo(r) for r in so_a_luz["livres"]] == [
        (CODE_O_JOGO_ESCREVE, "luz", "nativo"), None, None]
    assert {"luz", "leds", "som"} == tv.CANAIS_QUE_O_NATIVO_DEIXA
    assert "`CANAIS_QUE_O_NATIVO_DEIXA`" in CONTRATO_DA_PORTA.read_text(encoding="utf-8")


def test_no_steam_input_a_extensao_segue_calada_porque_a_steam_pinta_a_barra():
    steam = _no_modo_que_cala(MODO_STEAM_INPUT, set(), SECOES_DA_PILULA)
    assert [_recusa_do_modo(r) for r in steam["livres"] + steam["do_jogo"]] == [
        (CODE_O_JOGO_ESCREVE, canal, MODO_STEAM_INPUT)
        for canal in ("luz", "leds", "som", "vibracao", "gatilho", "haptica")], (
        "D-2012-NO-STEAM-INPUT-A-EXTENSAO-SEGUE-CALADA", steam["livres"])
    assert steam["livres"][0]["error"]["message"] == _FRASE_DO_MODO_QUE_CALA["steam_input"]
    assert steam["escritas"] == [] and steam["contadas"] is None


def test_na_mesa_misturada_cada_controle_cede_pelo_seu_modo_e_pelo_seu_jogo():
    p1, p2, p3, p4 = P1_E10, "aa:bb:cc:00:00:72", "aa:bb:cc:00:00:73", "aa:bb:cc:00:00:74"
    modos = {p1: tv.MODO_NATIVO, p2: tv.MODO_NATIVO, p3: tv.MODO_DUALSENSE, p4: MODO_STEAM_INPUT}
    fonte, _ = _fonte_e10()
    fonte.modo_de = lambda u: modos[u]
    fonte.jogo_escreve = lambda u, canal: u == p1 and canal == "luz"
    luz = [fonte.pedir(EXT_A, "luz", u, {"centro": 0.5}, 0.0) for u in (p1, p2, p3, p4)]
    assert [(v.vale, v.motivo if not v.vale else None, v.modo) for v in luz] == [
        (False, "modo", tv.MODO_NATIVO), (True, None, None), (True, None, None),
        (False, "modo", MODO_STEAM_INPUT)], ("D-2012-NO-NATIVO-A-EXTENSAO-SOMA-ONDE-O-JOGO-CALA", luz)
    vibra = [fonte.pedir(EXT_A, "vibracao", u, {tv.LADO_ESQUERDO: 0.8}, 0.0) for u in (p2, p3)]
    assert [v.vale for v in vibra] == [False, True]


def test_na_mesa_misturada_no_nativo_vence_so_a_pilula_daquele_controle():
    p1, p2 = P1_E10, "aa:bb:cc:00:00:72"
    fonte, _ = _fonte_e10(modo=tv.MODO_NATIVO)
    fonte.secao_e_dela = lambda origem, _c, u: u == p1 and origem == EXT_A
    vagas = {"gatilho": {"direito": 0.5}, "haptica": {"esquerdo": 0.5},
             "vibracao": {tv.LADO_ESQUERDO: 0.5}}
    vale = {(u, canal): fonte.pedir(EXT_A, canal, u, v, 0.0).vale
            for u in (p1, p2) for canal, v in vagas.items()}
    assert vale == {**{(p1, c): True for c in vagas}, **{(p2, c): False for c in vagas}}, (
        "D-2212-A-PILULA-DA-EXTENSAO-VENCE-O-NATIVO", vale)
    assert [fonte.cala_pelo_modo(o, "haptica", u) for o, u in (
        (EXT_A, p1), (EXT_A, p2), (EXT_B, p1))] == [None, tv.MODO_NATIVO, tv.MODO_NATIVO]
    fonte.modo_de = lambda _u: MODO_STEAM_INPUT
    assert fonte.cala_pelo_modo(EXT_A, "haptica", p1) == MODO_STEAM_INPUT


def test_a_porta_calada_deixa_uma_linha_ao_comecar_mudar_e_acabar_fora_da_barrada():
    fonte, _ = _fonte_e10(modo=tv.MODO_NATIVO)
    gatilho = {"uniq": P1_E10, "lado": "direito", "modo": "Rigid", "params": [2, 200]}

    async def roteiro(pedir, porta):
        porta._controles = lambda: [{"uniq": P1_E10, "cor": "Cosmic Red"}]
        pelo_modo = [await pedir("gatilho.set", gatilho) for _ in range(50)]
        fonte.modo_de = lambda _u: tv.MODO_DUALSENSE
        fonte.secao_cala = lambda _o, _c, _u: True
        pela_secao = [await pedir("gatilho.set", gatilho) for _ in range(50)]
        fonte.secao_cala = lambda _o, _c, _u: False
        aberta = [await pedir("gatilho.set", gatilho) for _ in range(3)]
        return {"modo": pelo_modo, "secao": pela_secao, "aberta": aberta,
                "contadas": porta.recusas_de("ext")}

    with structlog.testing.capture_logs() as diario:
        saida, _ = _pela_porta_e10(fonte, roteiro)
    linhas = [(d["mod"], d["cor"], d["canal"], d["motivo"], d["estado"])
              for d in diario if d["event"] == "mods_porta_calada"]
    assert (linhas == [("ext", "Cosmic Red", "gatilho", "modo=nativo", "começou"),
                      ("ext", "Cosmic Red", "gatilho", "secao=gatilhos", "mudou"),
                      ("ext", "Cosmic Red", "gatilho", "secao=gatilhos", "acabou")])
    assert {r["error"]["data"]["motivo"] for r in saida["secao"]} == {"secao"}
    assert all("error" in r for r in saida["modo"]) and not any("error" in r for r in saida["aberta"])
    assert saida["contadas"] is None


def test_mil_recusas_ao_acaso_ficam_no_teto_e_a_conexao_que_fecha_leva_as_suas():
    sorte = random.Random(9912345)
    fonte, _ = _fonte_e10(modo=tv.MODO_NATIVO)
    mesa = [{"uniq": f"aa:bb:cc:00:{i // 256:02x}:{i % 256:02x}", "cor": "Cosmic Red"}
            for i in range(200)]
    conhecidas = {modulo.chave_de_sensor(c["uniq"]) for c in mesa}

    def ao_acaso(conhecido):
        uniq = (sorte.choice(mesa)["uniq"] if conhecido
                else ":".join(f"{sorte.randrange(256):02x}" for _ in range(6)))
        return {"uniq": uniq, "canal": str(sorte.random()), "lado": "direito", "modo": "Rigid",
                "params": [2, 200], "fraco": 10, "forte": 10}

    async def corrida():
        with tempfile.TemporaryDirectory(prefix="pt") as pasta:
            caminho = Path(pasta) / "mods.sock"

            async def escritor(metodo, pedido):
                return {"status": "ok"}

            porta = Porta(caminho, EventBus(), escritor=escritor,
                          o_jogo_escreve=lambda _u, _c: False, uniq_do_posto=lambda: P1_E10,
                          arbitro=lambda: fonte, relogio=_RelogioE10(passo=0.01))
            await porta.iniciar()
            porta.registrar("ficha", "ext", os.getpid(), TODAS)
            cliente = _ClienteE10(caminho)
            try:
                await asyncio.to_thread(cliente.pedir, "mod.ola", {"ficha": "ficha"})
                porta._controles = lambda: mesa
                for i in range(1000):
                    await asyncio.to_thread(cliente.pedir, sorte.choice(
                        ("gatilho.set", "vibracao.set")), ao_acaso(i % 2 == 0))
                cheia = dict(porta._portas_caladas or {})
                cliente.fechar()
                for _ in range(200):
                    if not porta._portas_caladas:
                        break
                    await asyncio.sleep(0.01)
                return {"cheia": cheia, "depois": dict(porta._portas_caladas or {})}
            finally:
                cliente.fechar()
                await porta.parar()

    with structlog.testing.capture_logs() as diario:
        saida = asyncio.run(corrida())
    cheia = saida["cheia"]
    linhas = [d["estado"] for d in diario if d["event"] == "mods_porta_calada"]
    assert len(cheia) <= modulo.PORTAS_CALADAS_POR_EXTENSAO
    assert {u for _m, u, _c in cheia} <= conhecidas | {modulo.UNIQ_FORA_DA_MESA}
    assert {c for _m, _u, c in cheia} <= {"gatilho", "vibracao"}
    assert linhas.count("começou") == len(cheia) and linhas.count("acabou") == len(cheia)
    assert saida["depois"] == {}


def test_em_producao_o_jogo_escreve_le_a_luz_as_luzes_e_o_som_do_jogo():
    p2 = "aa:bb:cc:00:00:72"
    falante = AltoFalanteSubsystem()
    falante._aparelho_de = MappingProxyType({P1_E10.upper(): "placa-1", p2.upper(): "placa-2"})
    saida = SimpleNamespace(led=None, player_leds=None)
    do_p2 = SimpleNamespace(led=None, player_leds=None)
    daemon = SimpleNamespace(
        controller=SimpleNamespace(_game_output_by_uniq={tv.norm_mac(P1_E10): saida,
                                                         tv.norm_mac(p2): do_p2}),
        _alto_falante_subsystem=falante)
    escreve = tv._jogo_escreve_de_producao(daemon)
    assert [escreve(P1_E10, c) for c in ("luz", "leds", "som", "gatilho")] == [
        False, False, False, True]
    saida.led = (0, 0, 0)
    saida.player_leds = (True, False, False, False, False)
    falante._aparelhos_com_jogo = frozenset({"placa-1"})
    assert [escreve(P1_E10, c) for c in ("luz", "leds", "som")] == [True, True, True]
    assert [escreve(p2, c) for c in ("luz", "leds", "som")] == [False, False, False]
    na_porta = o_jogo_escreve_no_servico(daemon)
    assert [na_porta(u, "luz") for u in (P1_E10, p2)] == [escreve(u, "luz") for u in (P1_E10, p2)]


def test_o_padrao_com_bpm_gasta_uma_vaga_do_teto_e_toca_ate_o_prazo():
    fonte, anotado = _fonte_e10()
    fonte.registrar(EXT_A, "pulso", tv.padrao_de(PULSO))
    assert fonte.tocar(EXT_A, P1_E10, "esquerdo", "pulso", 1.0, 140.0, 0.0, 2.0).vale
    for quadro in range(1, 150):
        fonte.andar(quadro / 60)
    assert fonte.contadores["escritas"] == 1
    assert len(fonte.teto._por_uniq[P1_E10]) == 1
    quadros = sum(n for _u, n, _l in anotado["haptica"])
    assert abs(quadros - 2.0 * tv.TAXA_DE_FORA) <= tv.TAXA_DE_FORA * tv.ADIANTE_S
    assert P1_E10 not in {u for u, _l in fonte.toques}


def test_no_radio_sem_ponte_o_padrao_vai_ao_motor_e_o_som_recusa():
    fonte, anotado = _fonte_e10(radio_cede=True)

    async def roteiro(pedir, _porta):
        await pedir("haptica.registrar", {"id": "pulso", **PULSO})
        await pedir("som.registrar", {"id": "batida", "golpes": [[0, 120, 90, 0.9]]})
        return [
            await pedir("haptica.tocar", {"uniq": P1_E10, "id": "pulso", "forca": 1.0, "bpm": 100,
                                          "lado": "esquerdo", "ate_ms": 1000}),
            await pedir("som.tocar", {"uniq": P1_E10, "som": "batida", "volume": 0.8}),
        ]

    (haptica, som), _ = _pela_porta_e10(fonte, roteiro)
    assert haptica["result"] == {"status": "ok", "pelo_motor": True}
    assert som["error"]["code"] == CODE_SEM_PONTE
    assert anotado["haptica"] == []
    assert any(forte > 0 for _u, _fraco, forte in anotado["motores"])


def test_parar_o_toque_de_um_lado_no_radio_zera_o_motor_e_o_outro_lado_segue():
    fonte, anotado = _fonte_e10(radio_cede=True)
    fonte.registrar(EXT_A, "pulso", tv.padrao_de(PULSO))
    for lado, forca in (("direito", 1.0), ("esquerdo", 1.0), ("esquerdo", 0.0)):
        assert fonte.tocar(EXT_A, P1_E10, lado, "pulso", forca, None, 0.0, 1.0).vale
    assert anotado["motores"][-1] == (P1_E10, 0, 0)
    fonte.andar(0.01)
    assert anotado["motores"][-1] == (P1_E10, 255, 0)
    fonte.tocar(EXT_A, P1_E10, "direito", "pulso", 0.0, None, 0.02, None)
    assert anotado["motores"][-1] == (P1_E10, 0, 0) and fonte.ociosa()


def test_o_pedido_com_prazo_que_perde_fica_vivo_e_sai_quando_volta_a_ser_o_mais_forte():
    jogo = _Jogo()
    jogo.forcas[(P1_E10, "vibracao", "esquerdo")] = 200 / 255
    fonte, _ = _fonte_e10(jogo=jogo)

    async def roteiro(pedir, _porta):
        coberto = await pedir("vibracao.set", {"uniq": P1_E10, "fraco": 0, "forte": 120,
                                               "ate_ms": 1000})
        jogo.forcas.clear()
        fonte.andar(0.5)
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        resposta = coberto
        return resposta

    coberto, escritas = _pela_porta_e10(fonte, roteiro)
    assert coberto["result"] == {"status": "coberto", "vence": "jogo"}
    assert escritas == [("rumble.set", {"uniq": P1_E10, "weak": 0, "strong": 120, **DA_EXT}),
                        ("rumble.set", {"uniq": P1_E10, "weak": 0, "strong": 0, **DA_EXT})]


def test_as_luzes_de_jogador_acendem_pela_mascara_e_o_numero_volta_no_fim_do_prazo():
    fonte, _ = _fonte_e10()

    async def roteiro(pedir, _porta):
        resposta = await pedir(
            "leds.set", {"uniq": P1_E10, "mascara": 0b00011, "ate_ms": 600, "inicio_ms": 5})
        fonte.andar(0.3)
        fonte.andar(0.7)
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        return resposta

    resposta, escritas = _pela_porta_e10(fonte, roteiro)
    assert resposta["result"] == {"status": "ok"}
    assert escritas == [
        ("led.player_set", {"uniq": P1_E10, "bits": [True, True, False, False, False]}),
        ("led.player_set", {"uniq": P1_E10, "bits": [False] * 5}),
    ]


def test_a_luz_do_microfone_acende_por_controle_e_volta_ao_servico_no_fim_do_prazo():
    assert permissao_valida("escrever:luz_do_mic")
    fonte, _ = _fonte_e10()

    async def roteiro(pedir, _porta):
        respostas = [
            await pedir("luz_do_mic.set", {"uniq": P1_E10, "aceso": True, "ate_ms": 600}),
            await pedir("luz_do_mic.set", {"uniq": P1_E10, "aceso": "sim"}),
        ]
        fonte.andar(0.3)
        fonte.andar(0.7)
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        return respostas

    respostas, escritas = _pela_porta_e10(fonte, roteiro)
    assert respostas[0]["result"] == {"status": "ok"}
    assert respostas[1]["error"]["code"] == CODE_INVALID_PARAMS
    assert escritas == [("mic.led.set", {"uniq": P1_E10, "aceso": True, "de_fora": True}),
                        ("mic.led.set", {"uniq": P1_E10, "aceso": None, "de_fora": True})]

    calado, _ = _fonte_e10(modo=tv.MODO_NATIVO)

    async def no_nativo(pedir, _porta):
        return [await pedir("luz_do_mic.set", {"uniq": P1_E10, "aceso": False})]

    recusas, nada = _pela_porta_e10(calado, no_nativo)
    assert recusas[0]["error"]["code"] == CODE_O_JOGO_ESCREVE and nada == []
    sem_permissao, nada = _pela_porta_e10(_fonte_e10()[0], no_nativo, permissoes=["escrever:leds"])
    assert sem_permissao[0]["error"]["code"] == CODE_SEM_PERMISSAO and nada == []


def test_o_recorte_do_estalo_do_jogo_volta_ao_alto_falante_pelo_t():
    fonte, anotado = _fonte_e10()
    recorte = tj.recorte_pronto(b"\x01\x00" * 960, 4.0)
    fonte.guardar_o_estalo(tj.Transiente(4.0, tj.LADO_CENTRO, 0.5, recorte=recorte))
    assert fonte.som(EXT_A, P1_E10, tv.SOM_DO_RECORTE, 0.7, 4.01, t=4.0).vale
    assert anotado["som"] == [(P1_E10, recorte)]
    with pytest.raises(ValueError, match="estalo"):
        fonte.som(EXT_A, P1_E10, tv.SOM_DO_RECORTE, 0.7, 5.0, t=9.0)


def test_os_canais_novos_pedem_permissao_propria():
    for permissao in ("escrever:haptica", "escrever:som", "escrever:leds"):
        assert permissao_valida(permissao)

    async def roteiro(pedir, _porta):
        return [await pedir("haptica.registrar", {"id": "pulso", **PULSO}),
                await pedir("leds.set", {"uniq": P1_E10, "mascara": 1, "ate_ms": 100})]

    respostas, _ = _pela_porta_e10(_fonte_e10()[0], roteiro, permissoes=["escrever:luz"])
    assert [r["error"]["code"] for r in respostas] == [CODE_SEM_PERMISSAO] * 2


def test_o_escritor_do_servico_entrega_a_fonte_de_fora_do_motor_vivo():
    class _Daemon:
        pass

    daemon = _Daemon()
    escritor = EscritorDoServico(daemon)
    assert escritor.arbitro() is None
    motor = tv.TatoVivo()
    daemon._tato_vivo = motor  # type: ignore[attr-defined]
    assert escritor.arbitro() is motor.de_fora


@pytest.mark.parametrize("tocando", [True, False])
def test_no_cabo_com_a_haptica_tocando_o_motor_da_extensao_vira_pcm(tocando):
    levados = []
    motores = []

    class _Falante:
        def a_vibracao_vai_pelo_audio_em(self, uniq):
            return tocando

        def levar_o_rumble(self, uniq, fraco, forte):
            levados.append((uniq, fraco, forte))
            return tocando

    class _Controle:
        def set_rumble_for(self, uniq, fraco, forte):
            motores.append((uniq, fraco, forte))
            return True

    class _Daemon:
        _alto_falante_subsystem = _Falante()
        controller = _Controle()

    fonte = tv.ligar_a_fonte_de_fora(_Daemon(), _fonte_e10()[0])
    assert fonte.motores is not None
    assert fonte.motores("aa:bb:cc:00:00:01", 50, 230) is True
    if tocando:
        assert levados == [("aa:bb:cc:00:00:01", 50, 230)]
        assert motores == []
    else:
        assert levados == [("aa:bb:cc:00:00:01", 0, 0)]
        assert motores == [("aa:bb:cc:00:00:01", 50, 230)]


VERMELHO_E11 = {"ligado": True, "ao_vivo": {"controles": [
    {"jogador": 1, "cor": "Cosmic Red", "apertados": []}], "escritas": []}}


MAO = ["triangle", "circle", "cross", "square", "r1", "r2", "r3", "options", "touchpad"]


def _escolher(a07, ctx, ponte, v):
    return exp.janela_pintada(a07.escolher_o_botao(ctx, {"v": f"toque:{v}"}, ponte)["blocos"])


def _etiquetas(html, opcao):
    return dict(re.findall(rf'data-v="toque:{opcao}:([a-z_0-9]+)" data-dica="[^"]*">'
                           r'<svg[^>]*>.*?</svg><span>([^<]*)</span>', html, re.S))


def _na_lista(html, opcao, botao):
    achado = re.search(r"<option[^>]* selected>([^<]*)</option>", _linha(html, opcao, botao))
    return achado.group(1) if achado else ""


def test_a_troca_de_vista_mostra_o_controle_e_as_duas_dizem_o_guardado(janela, ctx, lar):
    a07, ponte, html = _abrir(janela, _PonteE4(VERMELHO_E11), agora_em="coluna")
    assert re.search(r'class="on" aria-pressed="true" data-gesto="escolher-o-botao" '
                     r'data-v="toque:lista">Lista</button>', html)
    assert 'class="mj-vc"' not in html and 'class="mj-lados"' in html
    controle = _escolher(a07, ctx, ponte, "controle")
    assert 'class="mj-vc"' in controle and 'class="mj-lados"' not in controle
    pinturas = re.findall(r'<div class="cv-lugar"(?: data-cv="botoes")? style="([^"]+)"', controle)
    assert len(pinturas) == 2 and pinturas[0] == pinturas[1]
    etiquetas = _etiquetas(controle, "botoes")
    assert list(etiquetas) == MAO
    assert etiquetas == {b: _na_lista(html, "botoes", b) for b in MAO}
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:botoes:square", "evento": "click",
                                           "tipo": "button", "valor": "KEY_SPACE"}, ponte)
    assert _no_disco(lar)["botoes"]["Clicker"]["square"] == "KEY_SPACE"
    assert _etiquetas(_pintura(a07, ctx), "botoes")["square"] == "Espaço"
    lista = _escolher(a07, ctx, ponte, "lista")
    assert 'class="mj-lados"' in lista and _na_lista(lista, "botoes", "square") == "Espaço"


def test_a_etiqueta_escolhe_o_botao_acende_o_anel_e_a_acao_grava_nele(janela, ctx, lar):
    a07, ponte, _html = _abrir(janela)
    antes = (lar.dados / "toque").exists() and sorted((lar.dados / "toque").rglob("*"))
    html = _escolher(a07, ctx, ponte, "botoes:square")
    assert antes == ((lar.dados / "toque").exists() and sorted((lar.dados / "toque").rglob("*")))
    assert 'data-anel="square"' in html
    assert re.search(r'class="mj-etq on" aria-pressed="true" data-gesto="escolher-o-botao" '
                     r'data-v="toque:botoes:square"', html)
    acoes = re.search(r'<div class="mj-vc-acoes".*?</div>', html, re.S)
    assert acoes
    espaco = re.search(r'data-v="([^"]+)" value="KEY_SPACE">Espaço</button>', acoes.group(0))
    assert espaco and espaco.group(1) == "toque:botoes:square", acoes.group(0)[:300]
    assert f'value="{exp.ID_DA_OUTRA_TECLA}">{exp.OUTRA_TECLA}<' in acoes.group(0)
    for grupo in ("Mouse", "Função do teclado", "Executar Comando"):
        assert f'<span class="mj-vc-grupo">{grupo}</span>' in acoes.group(0)
    a07.guardar_opcao_da_modificacao(ctx, {"v": espaco.group(1), "evento": "click",
                                           "tipo": "button", "valor": "KEY_SPACE"}, ponte)
    clicker = _no_disco(lar)["botoes"]["Clicker"]
    assert clicker["square"] == "KEY_SPACE" and clicker["cross"] == "BTN_LEFT"
    html = _pintura(a07, ctx)
    assert 'data-anel="square"' in html
    lista = _escolher(a07, ctx, ponte, "lista")
    assert _na_lista(lista, "botoes", "square") == "Espaço"


def test_na_mao_esquerda_as_etiquetas_da_mao_vao_a_esquerda_com_as_setas(janela, ctx):
    a07, ponte, _html = _abrir(janela)
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:mao", "valor": "Esquerda",  # (noqa-acento)
                                           "evento": "change"}, ponte)
    html = _escolher(a07, ctx, ponte, "controle")
    colunas = re.findall(r'<div class="mj-vc-col" id="mod-op-([a-z_]+)"', html)
    assert colunas == ["botoes", "botoes_do_outro_lado"]
    esquerda = html.split('<div class="mj-vc-meio">', 1)[0]
    assert '<use href="#bt-dpad_up"/>' in esquerda and "Mão esquerda" in esquerda
    direita = _abrir(janela)[2] and _escolher(a07, ctx, ponte, "controle")
    assert direita


def test_o_outro_lado_fica_esmaecido_ate_a_chave_dele_ligar(janela, ctx):
    a07, ponte, _html = _abrir(janela)
    html = _escolher(a07, ctx, ponte, "controle")
    esmaecidas = re.search(r'data-esmaecidas="([^"]*)"', html.split('data-cv="botoes"', 1)[1])
    assert esmaecidas and "dpad_up" in esmaecidas.group(1).split()
    assert 'class="mj-vc-etqs mj-da-chave apagada" role="group" aria-label="Outro lado"' in html
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:outro_lado", "ligado": "1"}, ponte)
    html = _pintura(a07, ctx)
    assert 'data-esmaecidas=""' in html.split('data-cv="botoes"', 1)[1]
    assert 'class="mj-vc-etqs mj-da-chave" role="group" aria-label="Outro lado"' in html


_MEDIR_E11 = """(function(){
  const j = document.getElementById('mod-janela');
  const caixa = j.closest('.tn-cx') || j;
  const tela = j.querySelector('.mj-abas > input:checked + label + .mj-tela');
  const lugar = j.querySelector('.cv-lugar[data-cv="botoes"]');
  const anel = lugar ? lugar.querySelector('.cv-anel') : null;
  const etqs = [...j.querySelectorAll('.mj-etq')].map(e => e.getBoundingClientRect().height);
  const cols = [...j.querySelectorAll('.mj-vc-col')].map(c => c.getBoundingClientRect().left);
  return JSON.stringify({anel: anel ? anel.id : null, etqs: etqs, cols: cols,
    desenho: lugar ? lugar.getBoundingClientRect().width : 0,
    agora: !!j.querySelector('.cv-lugar:not([data-cv]) svg.cv-ds'),
    altura: caixa.getBoundingClientRect().height, rola: caixa.scrollHeight > caixa.clientHeight + 1,
    rola_a_tela: tela ? tela.scrollHeight > tela.clientHeight + 1 : null});
})()"""


def test_no_webkit_o_anel_as_etiquetas_de_24_e_a_janela_sem_rolar(janela, ctx, pagina_fresca):
    from hefesto_dualsense4unix.interface import hefesto_vivo

    a07, ponte, _html = _abrir(janela, _PonteE4(VERMELHO_E11), agora_em="coluna")
    direita = _escolher(a07, ctx, ponte, "botoes:square")
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:mao", "valor": "Esquerda",  # (noqa-acento)
                                           "evento": "change"}, ponte)
    esquerda = _pintura(a07, ctx)
    casos = {f"{nome}@{w}": (w, h, [
        ["js", hefesto_vivo.BOOTSTRAP],
        ["js", _ABRIR % (json.dumps("#modificacao"), json.dumps(pedaco),  # (noqa-acento)
                         json.dumps("Botões"))],
        ["espera", 0.5], ["js", _MEDIR_E11]])
        for w, h in VISTAS_E5 for nome, pedaco in (("direita", direita), ("esquerda", esquerda))}
    lidos = no_webkit(pagina_fresca, casos)
    print(json.dumps(lidos, ensure_ascii=False))
    for caso, r in lidos.items():
        assert r[1] == "ok", (caso, r[1])
        medida = json.loads(r[2])
        pedido = "mp-" + ("square" if caso.startswith("direita")
                          else exp.no_lado_da_mao("square", "esquerda"))
        assert medida["anel"] == pedido, (caso, medida)
        assert medida["agora"], (caso, "o controle da coluna «Agora» sumiu")
        assert len(medida["etqs"]) == 17 and min(medida["etqs"]) >= 24, (caso, medida)
        assert medida["desenho"] > 150, (caso, medida)
        assert medida["altura"] <= 717 and not medida["rola"], (caso, medida)
        assert medida["rola_a_tela"] is False, (caso, medida)


_PASTA_DE_MENTIRA = "/usr/bin/pasta"


def _manifesto_e12(permissoes, portas=None):
    bruto = {
        "id": "exemplo", "nome": "Exemplo", "versao": "0.1.0", "api": ">=1,<3",
        "licenca": "MIT", "tipos": ["processo"], "processo": {"executar": ["python3", "m.py"]},
        "permissoes": permissoes,
    }
    if portas is not None:
        bruto["portas"] = portas
    return Manifesto.model_validate(bruto)


def _pareado(pareado=12345, ponte=(20010, 30010)):
    return _manifesto_e12(["rede:internet"], {
        "da_casa": [{"porta": pareado, "nome": "o servidor de aparelhos desta máquina"}],
        "para_a_casa": [{"porta": p, "nome": "a ponte que os jogos usam"} for p in ponte],
    })


def _caixa(base, manifesto, comando, *, pasta, ocupada=None):
    fonte, dados, casa = base / "fonte", base / "dados", base / "casa"
    for pasta_ in (fonte, dados, casa):
        pasta_.mkdir(exist_ok=True)
    porta = base / "porta.sock"
    porta.touch()
    return sup.comando_na_caixa(bwrap=shutil.which("bwrap") or "bwrap", comando=comando,
                                codigo=fonte, dados=dados, porta=porta, manifesto=manifesto,
                                casa=casa, execucao=(), pasta=pasta,
                                ocupada=ocupada or (lambda _porta, _udp: False))


def _valores(argv, opcao):
    fim = argv.index("--")
    return [argv[i + 1] for i in range(fim) if argv[i] == opcao]


def test_com_o_pasta_a_linha_abre_so_as_portas_declaradas(curto):
    argv = _caixa(curto, _pareado(), ["true"], pasta=_PASTA_DE_MENTIRA)
    assert argv[0] == _PASTA_DE_MENTIRA
    assert _valores(argv, "-T") == ["12345"]
    assert _valores(argv, "-t") == ["127.0.0.1/20010", "127.0.0.1/30010"]
    assert _valores(argv, "-u") == ["none"] and _valores(argv, "-U") == ["none"]
    assert "--no-map-gw" in argv[:argv.index("--")]
    caixa = argv[argv.index("--") + 1:]
    assert caixa[0].endswith("bwrap") and "--unshare-net" not in caixa
    assert caixa[1:6] == ["--unshare-user", "--uid", str(os.getuid()), "--gid", str(os.getgid())]


def test_sem_portas_o_pasta_nao_abre_porta_nenhuma(curto):
    argv = _caixa(curto, _manifesto_e12(["rede:local"]), ["true"], pasta=_PASTA_DE_MENTIRA)
    for opcao in ("-t", "-u", "-T", "-U"):
        assert _valores(argv, opcao) == ["none"]


def test_o_udp_declarado_vai_so_pelo_udp(curto):
    manifesto = _manifesto_e12(["rede:local"], {
        "da_casa": [{"porta": 6969, "nome": "os mods por UDP", "udp": True}],
        "para_a_casa": [{"porta": 26760, "nome": "o DSU", "udp": True},
                        {"porta": 26760, "nome": "o DSU"}],
    })
    argv = _caixa(curto, manifesto, ["true"], pasta=_PASTA_DE_MENTIRA)
    assert _valores(argv, "-U") == ["6969"] and _valores(argv, "-T") == ["none"]
    assert _valores(argv, "-u") == ["127.0.0.1/26760"]
    assert _valores(argv, "-t") == ["127.0.0.1/26760"]


def test_a_ponte_ocupada_na_casa_fica_de_fora_e_a_extensao_abre(curto):
    argv = _caixa(curto, _pareado(), ["true"], pasta=_PASTA_DE_MENTIRA,
                  ocupada=lambda porta, udp: porta == 20010)
    assert _valores(argv, "-t") == ["127.0.0.1/30010"]
    argv = _caixa(curto, _pareado(), ["true"], pasta=_PASTA_DE_MENTIRA,
                  ocupada=lambda porta, udp: True)
    assert _valores(argv, "-t") == ["none"] and _valores(argv, "-T") == ["12345"]


def test_ocupada_na_casa_ve_quem_escuta_no_loopback():
    with socket.socket() as tcp, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
        tcp.bind(("127.0.0.1", 0))
        tcp.listen(1)
        udp.bind(("127.0.0.1", 0))
        assert sup.ocupada_na_casa(tcp.getsockname()[1], False)
        assert sup.ocupada_na_casa(udp.getsockname()[1], True)
        livre = tcp.getsockname()[1]
    assert not sup.ocupada_na_casa(livre, False)


def test_sem_o_pasta_ou_sem_rede_a_linha_e_a_de_antes(curto):
    casa = _caixa(curto, _pareado(), ["true"], pasta=None)
    assert casa[0].endswith("bwrap") and "--unshare-net" not in casa
    assert "--uid" not in casa and "--gid" not in casa
    nenhuma = _caixa(curto, _manifesto_e12(["rede:nenhuma"]), ["true"], pasta=_PASTA_DE_MENTIRA)
    assert nenhuma[0].endswith("bwrap") and "--unshare-net" in nenhuma


@pytest.mark.parametrize("portas, motivo", [
    ({"da_casa": [{"porta": 0, "nome": "x"}]}, "porta"),
    ({"da_casa": [{"porta": 70000, "nome": "x"}]}, "porta"),
    ({"da_casa": [{"porta": "12345", "nome": "x"}]}, "porta"),
    ({"da_casa": [{"porta": True, "nome": "x"}]}, "porta"),
    ({"da_casa": [{"porta": 12345}]}, "nome"),
    ({"da_casa": [{"porta": 12345, "nome": "linha\nquebrada"}]}, "nome"),
    ({"da_casa": [{"porta": 12345, "nome": "x", "ip": "0.0.0.0"}]}, "ip"),
    ({"da_casa": [{"porta": 12345, "nome": "x"}],
      "para_a_casa": [{"porta": 12345, "nome": "y"}]}, "repetida"),
    ({"para_a_casa": [{"porta": 80, "nome": "x"}]}, "1024"),
    ({"da_casa": [{"porta": 1000 + n, "nome": "x"} for n in range(9)]}, "da_casa"),
    ({"todas": True}, "todas"),
])
def test_a_forma_das_portas_e_conferida(portas, motivo):
    with pytest.raises(ValueError, match=motivo):
        _manifesto_e12(["rede:local"], portas)


def test_portas_sem_rede_se_recusam():
    with pytest.raises(ValueError, match="portas pede rede"):
        _manifesto_e12(["rede:nenhuma"], {"da_casa": [{"porta": 12345, "nome": "x"}]})
    with pytest.raises(ValueError, match="portas pede rede"):
        _manifesto_e12([], {"da_casa": [{"porta": 12345, "nome": "x"}]})


def test_o_sim_lista_as_portas_pelo_nome(monkeypatch):
    monkeypatch.setattr(sup, "rede_propria_da_caixa", lambda: _PASTA_DE_MENTIRA)
    monkeypatch.setattr(sup, "o_pasta_entrega_a_ponte", lambda _pasta: True)
    frase = sup.frase_da_rede(_pareado())
    assert frase.startswith(sup.A_REDE_INCLUI_A_INTERNET)
    assert "o servidor de aparelhos desta máquina (12345)" in frase
    assert "a ponte que os jogos usam (20010, 30010)" in frase
    assert "UDP" not in frase
    assert sup.frase_da_rede(_manifesto_e12(["rede:local"])) == ""
    assert sup.frase_da_rede(_manifesto_e12(["rede:nenhuma"])) == ""
    monkeypatch.setattr(sup, "o_pasta_entrega_a_ponte", lambda _pasta: False)
    assert sup.frase_da_rede(_pareado()) == sup.A_REDE_INCLUI_A_MAQUINA
    assert sup.frase_da_rede(_manifesto_e12(["rede:local"])) == ""
    monkeypatch.setattr(sup, "rede_propria_da_caixa", lambda: None)
    assert sup.frase_da_rede(_pareado()) == sup.A_REDE_INCLUI_A_MAQUINA


def test_a_caixa_com_rede_so_pula_sem_novos_privilegios(monkeypatch):
    monkeypatch.setattr(cf, "_por_que_o_pasta_nao_abre_a_caixa_com_rede", lambda _p: "uid map")
    monkeypatch.setattr(cf, "_sem_novos_privilegios", lambda: False)
    try:
        exigir_caixa_com_rede("/usr/bin/pasta")
    except pytest.skip.Exception as pulo:
        pytest.fail(f"fora da ilha, a sonda que falha pulou: {pulo}")
    monkeypatch.setattr(cf, "_sem_novos_privilegios", lambda: True)
    with pytest.raises(pytest.skip.Exception, match="uid map"):
        exigir_caixa_com_rede("/usr/bin/pasta")


def _o_pasta():
    exigir_caixa_do_bwrap()
    pasta = os.environ.get("HEFESTO_PASTA") or shutil.which("pasta")
    if not pasta:
        pytest.skip("sem o pasta, a caixa com rede fica no espaço de rede da casa")
    exigir_caixa_com_rede(pasta)
    return pasta


def _porta_livre(tipo=socket.SOCK_STREAM):
    with socket.socket(socket.AF_INET, tipo) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


_SONDA = """
import socket, sys
def tenta(familia, onde):
    s = socket.socket(familia); s.settimeout(1.5)
    try:
        s.connect(onde); return "atende"
    except OSError as exc:
        return type(exc).__name__
gw = None
for linha in open("/proc/net/route").read().splitlines()[1:]:
    c = linha.split()
    if c[1] == "00000000":
        gw = socket.inet_ntoa(bytes.fromhex(c[2])[::-1])
declarada, outra, udp, abstrato = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
import os
print("uid", os.getuid())
print("declarada", tenta(socket.AF_INET, ("127.0.0.1", declarada)))
print("outra", tenta(socket.AF_INET, ("127.0.0.1", outra)))
print("abstrato", tenta(socket.AF_UNIX, "\\0" + abstrato))
print("gateway", tenta(socket.AF_INET, (gw, declarada)) if gw else "sem gateway")
u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
u.sendto(b"da-caixa", ("127.0.0.1", udp))
"""


def test_com_o_pasta_real_a_caixa_alcanca_so_a_porta_declarada(curto):
    pasta = _o_pasta()
    servicos = [socket.socket() for _ in range(2)]
    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    abstrato = socket.socket(socket.AF_UNIX)
    nome = f"hefesto-teste-x11-{os.getpid()}"
    try:
        for servico in servicos:
            servico.bind(("127.0.0.1", 0))
            servico.listen(4)
        udp.bind(("127.0.0.1", 0))
        udp.settimeout(1.5)
        abstrato.bind("\0" + nome)
        abstrato.listen(1)
        declarada, outra = (s.getsockname()[1] for s in servicos)
        argv = _caixa(curto, _pareado(pareado=declarada, ponte=(_porta_livre(),)),
                      ["/usr/bin/python3", "-c", _SONDA, str(declarada), str(outra),
                       str(udp.getsockname()[1]), nome], pasta=pasta)
        feito = subprocess.run(argv, capture_output=True, text=True, timeout=60, check=False)
        assert feito.returncode == 0, feito.stderr
        visto = dict(linha.split(" ", 1) for linha in feito.stdout.splitlines())
        assert visto["uid"] == str(os.getuid())
        assert visto["declarada"] == "atende"
        assert visto["outra"] == "ConnectionRefusedError"
        assert visto["abstrato"] == "ConnectionRefusedError"
        assert visto["gateway"] != "atende"
        with pytest.raises(TimeoutError):
            chegou, _de = udp.recvfrom(32)
            pytest.fail(f"o UDP da caixa chegou ao loopback da casa: {chegou!r}")
    finally:
        for s in (*servicos, udp, abstrato):
            s.close()


_PONTE = """
import socket, sys
s = socket.socket()
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("127.0.0.1", int(sys.argv[1])))
s.listen(1)
print("ouvindo", flush=True)
s.settimeout(15)
try:
    c, _ = s.accept()
    c.sendall(b"ponte")
    print("o jogo chegou", flush=True)
except OSError as exc:
    print(type(exc).__name__, flush=True)
"""


_SEM_ENDERECO = re.compile(r"\b[0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5}\b")


def _o_pasta_falando(argv):
    fim = argv.index("--")
    return [("--debug" if i < fim and arg == "--quiet" else arg) for i, arg in enumerate(argv)]


def _o_que_o_pasta_disse(pasta, filho):
    if filho.poll() is None:
        filho.kill()
    _, erros = filho.communicate(timeout=10)
    versao = subprocess.run([pasta, "--version"], capture_output=True, text=True, timeout=10)
    return (f"\n{pasta} --version: {(versao.stdout or versao.stderr).strip()}"
            f"\no stderr do pasta, com o --debug no lugar do --quiet:\n"
            f"{_SEM_ENDERECO.sub('xx:xx:xx:xx:xx:xx', erros)[-6000:]}")


def test_com_o_pasta_real_o_jogo_da_casa_alcanca_a_ponte_declarada(curto):
    pasta = _o_pasta()
    if not sup.sondar_o_pasta(pasta):
        pytest.skip("este pasta não entrega o -t: a sonda do supervisor tira a ponte dele")
    ponte = _porta_livre()
    filho = subprocess.Popen(
        _o_pasta_falando(_caixa(curto, _pareado(pareado=_porta_livre(), ponte=(ponte,)),
                                     ["/usr/bin/python3", "-c", _PONTE, str(ponte)],
                                     pasta=pasta)),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert filho.stdout is not None
        assert filho.stdout.readline().strip() == "ouvindo"
        prazo = time.monotonic() + 5
        while True:
            try:
                with socket.create_connection(("127.0.0.1", ponte), timeout=1) as jogo:
                    jogo.settimeout(2)
                    if jogo.recv(5) == b"ponte":
                        break
            except OSError:
                pass
            if time.monotonic() > prazo:
                pytest.fail("o jogo da casa não alcança a ponte declarada"
                            + _o_que_o_pasta_disse(pasta, filho))
            time.sleep(0.1)
        saida, erros = filho.communicate(timeout=20)
        assert "o jogo chegou" in saida, saida + erros
    finally:
        if filho.poll() is None:
            filho.kill()
            filho.wait()


def test_com_o_pasta_real_a_ponte_nao_se_abre_para_a_rede_da_casa(curto):
    pasta = _o_pasta()
    ponte = _porta_livre()
    filho = subprocess.Popen(
        _caixa(curto, _pareado(pareado=_porta_livre(), ponte=(ponte,)),
               ["/usr/bin/python3", "-c", "import time; print('ouvindo', flush=True); "
                "time.sleep(8)"], pasta=pasta),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        assert filho.stdout is not None
        ditas = list(itertools.takewhile(lambda dita: dita.strip() != "ouvindo", filho.stdout))
        assert filho.poll() is None, ditas
        escutando = subprocess.run(["ss", "-Hltn", f"sport = :{ponte}"], capture_output=True,
                                   text=True, check=False).stdout.split()
        locais = [c for c in escutando if c.endswith(f":{ponte}")]
        assert locais == [f"127.0.0.1:{ponte}"], escutando
    finally:
        filho.kill()
        filho.wait()


_PASTA_QUE_NAO_ENTREGA = """
import ctypes, fcntl, os, socket, struct, sys
comando = sys.argv[sys.argv.index("--") + 1:]
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "chamadas"), "a") as f:
    f.write(("sonda" if "-c" in comando[:3] else "caixa") + "\\n")
uid, gid = os.getuid(), os.getgid()
filho = os.fork()
if filho == 0:
    if ctypes.CDLL(None, use_errno=True).unshare(0x10000000 | 0x40000000) != 0:
        os._exit(97)
    for nome, texto in (("setgroups", "deny"), ("uid_map", f"0 {uid} 1"),
                        ("gid_map", f"0 {gid} 1")):
        with open(f"/proc/self/{nome}", "w") as f:
            f.write(texto)
    s = socket.socket()
    bandeiras = struct.unpack("16sH", fcntl.ioctl(s, 0x8913, struct.pack("16sH", b"lo", 0)))[1]
    fcntl.ioctl(s, 0x8914, struct.pack("16sH", b"lo", bandeiras | 1))
    os.execvp(comando[0], comando)
_, status = os.waitpid(filho, 0)
sys.exit(os.waitstatus_to_exitcode(status))
"""


_A_EXTENSAO_DA_PONTE = """
import os, socket, time
aqui = os.path.dirname(os.path.abspath(__file__))
porta = int(open(os.path.join(aqui, "porta")).read())
modo = open(os.path.join(aqui, "modo")).read().strip()
s = socket.socket()
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
if modo != "calada":
    s.bind(("127.0.0.1", porta))
    s.listen(8)
print("ouvindo", flush=True)
if modo == "larga":
    time.sleep(0.3)
    s.close()
while modo != "atende":
    time.sleep(1)
while True:
    c, _ = s.accept()
    with c:
        c.sendall(b"ponte")
"""


def _pasta_que_nao_entrega(curto, monkeypatch):
    exigir_caixa_do_bwrap()
    pasta = curto / "pasta"
    pasta.write_text(f"#!{sys.executable}\n{_PASTA_QUE_NAO_ENTREGA}", encoding="utf-8")
    pasta.chmod(0o755)
    feito = subprocess.run([str(pasta), "--", "true"], capture_output=True, timeout=30, check=False)
    (curto / "chamadas").unlink(missing_ok=True)
    if feito.returncode != 0:
        pytest.skip("sem espaço de usuário próprio, o pasta de mentira não sobe a caixa")
    monkeypatch.setattr(sup, "rede_propria_da_caixa", lambda: str(pasta))
    monkeypatch.setattr(sup, "_SONDAS", {}, raising=False)
    return pasta


def _instalar_a_ponte(lar_e1, curto, ponte, modo="atende"):
    fonte = curto / "fonte-da-ponte"
    fonte.mkdir()
    bruto = {
        "id": "ponte", "nome": "Ponte", "versao": "0.1.0", "api": ">=1,<3",
        "licenca": "MIT", "tipos": ["processo"], "processo": {"executar": ["python3", "m.py"]},
        "permissoes": ["rede:internet"],
        "portas": {"para_a_casa": [{"porta": ponte, "nome": "a ponte que os jogos usam"}]},
    }
    (fonte / "hefesto-mod.json").write_text(json.dumps(bruto), encoding="utf-8")
    (fonte / "m.py").write_text(_A_EXTENSAO_DA_PONTE, encoding="utf-8")
    (fonte / "porta").write_text(str(ponte), encoding="utf-8")
    (fonte / "modo").write_text(modo, encoding="utf-8")
    instalar(str(fonte), lugares=lar_e1)
    ligar("ponte", permissoes_vistas=pedidos_do_sim(manifesto_instalado("ponte", lugares=lar_e1)),
          lugares=lar_e1)
    return sup.diario_da_extensao(lar_e1, "ponte")


def _supervisor_com_caixa(lar_e1):
    async def escritor(metodo, pedido):
        return {"status": "ok"}

    return Supervisor(EventBus(), escritor=escritor, o_jogo_escreve=lambda uniq, canal: False,
                      uniq_do_posto=lambda: "aa:bb:cc:00:00:01", lugares=lar_e1,
                      bwrap=shutil.which("bwrap"), prazo_da_apresentacao_s=None)


def _a_ponte_atende(ponte):
    try:
        with socket.create_connection(("127.0.0.1", ponte), timeout=1) as jogo:
            jogo.settimeout(2)
            return jogo.recv(5) == b"ponte"
    except OSError:
        return False


async def _ate_e12(condicao, prazo=30.0):
    fim = time.monotonic() + prazo
    while not await asyncio.to_thread(condicao):
        if time.monotonic() > fim:
            raise AssertionError("o prazo passou sem a condição")
        await asyncio.sleep(0.1)


def _texto(caminho):
    try:
        return caminho.read_text(encoding="utf-8")
    except OSError:
        return ""


def _roda_pelo(supervisor, programa):
    pid = getattr(supervisor.estado_de("ponte"), "pid", None)
    linha = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")[:2] if pid else []
    return programa.encode() in linha


def _rodando_sem_queda(supervisor):
    estado = supervisor.estado_de("ponte")
    assert estado is not None and estado.estado == "rodando"
    assert estado.quedas == 0


def test_a_sonda_diz_que_o_pasta_nao_entrega_e_a_caixa_abre_sem_pasta_ja_na_abertura(
    lar_e1, curto, monkeypatch
):
    pasta = _pasta_que_nao_entrega(curto, monkeypatch)
    ponte = _porta_livre()
    _instalar_a_ponte(lar_e1, curto, ponte)

    async def corrida():
        supervisor = _supervisor_com_caixa(lar_e1)
        await supervisor.iniciar()
        try:
            await _ate_e12(lambda: _a_ponte_atende(ponte))
            _rodando_sem_queda(supervisor)
            assert not _roda_pelo(supervisor, str(pasta))
            assert _texto(curto / "chamadas").splitlines() == ["sonda"]
        finally:
            await supervisor.parar()

    asyncio.run(corrida())


def test_com_o_pasta_que_entrega_a_extensao_que_larga_a_ponte_segue_no_pasta(
    lar_e1, curto, monkeypatch
):
    pasta = _pasta_que_nao_entrega(curto, monkeypatch)
    monkeypatch.setattr(sup, "o_pasta_entrega_a_ponte", lambda _pasta: True, raising=False)
    ponte = _porta_livre()
    diario = _instalar_a_ponte(lar_e1, curto, ponte, "larga")

    async def corrida():
        supervisor = _supervisor_com_caixa(lar_e1)
        await supervisor.iniciar()
        try:
            await _ate_e12(lambda: "ouvindo" in _texto(diario))
            antes = getattr(supervisor.estado_de("ponte"), "pid", None)
            await asyncio.sleep(1.5)
            _rodando_sem_queda(supervisor)
            assert getattr(supervisor.estado_de("ponte"), "pid", None) == antes
            assert _roda_pelo(supervisor, str(pasta))
            assert _texto(curto / "chamadas").splitlines() == ["caixa"]
        finally:
            await supervisor.parar()

    asyncio.run(corrida())


def test_a_ponte_calada_vai_ao_diario_e_a_extensao_segue_na_caixa(lar_e1, curto, monkeypatch):
    pasta = _pasta_que_nao_entrega(curto, monkeypatch)
    monkeypatch.setattr(sup, "o_pasta_entrega_a_ponte", lambda _pasta: True)
    monkeypatch.setattr(sup, "PRAZO_PARA_A_PONTE_OUVIR_S", 1.0)
    ponte = _porta_livre()
    diario = _instalar_a_ponte(lar_e1, curto, ponte, "calada")

    async def corrida():
        supervisor = _supervisor_com_caixa(lar_e1)
        await supervisor.iniciar()
        try:
            await _ate_e12(lambda: sup.frase_da_ponte_calada(ponte) in _texto(diario))
            _rodando_sem_queda(supervisor)
            assert _roda_pelo(supervisor, str(pasta))
            assert _texto(curto / "chamadas").splitlines() == ["caixa"]
        finally:
            await supervisor.parar()

    asyncio.run(corrida())


def test_a_sonda_roda_uma_vez_por_binario(lar_e1, curto, monkeypatch):
    pasta = _pasta_que_nao_entrega(curto, monkeypatch)
    guardado = xdg_paths.state_dir() / sup.SONDA_DO_PASTA
    assert sup.o_pasta_entrega_a_ponte(str(pasta)) is False
    medido = guardado.read_text()
    assert list(json.loads(medido).values()) == [False]
    guardado.unlink()
    assert sup.o_pasta_entrega_a_ponte(str(pasta)) is False
    guardado.write_text(medido)
    monkeypatch.setattr(sup, "_SONDAS", {})
    assert sup.o_pasta_entrega_a_ponte(str(pasta)) is False
    assert _texto(curto / "chamadas").splitlines() == ["sonda"]
    visto = pasta.stat()
    os.utime(pasta, ns=(visto.st_atime_ns, visto.st_mtime_ns + 1_000_000_000))
    assert sup.o_pasta_entrega_a_ponte(str(pasta)) is False
    assert _texto(curto / "chamadas").splitlines() == ["sonda", "sonda"]


def test_a_ponte_ocupada_na_casa_nao_conta_como_ponte_que_nao_atende(lar_e1, curto, monkeypatch):
    pasta = _pasta_que_nao_entrega(curto, monkeypatch)
    monkeypatch.setattr(sup, "o_pasta_entrega_a_ponte", lambda _pasta: True)
    monkeypatch.setattr(sup, "PRAZO_PARA_A_PONTE_OUVIR_S", 1.0)
    outro = socket.socket()
    outro.bind(("127.0.0.1", 0))
    outro.listen(4)
    ponte = int(outro.getsockname()[1])
    diario = _instalar_a_ponte(lar_e1, curto, ponte, "calada")

    async def corrida():
        supervisor = _supervisor_com_caixa(lar_e1)
        await supervisor.iniciar()
        try:
            await _ate_e12(lambda: "ouvindo" in _texto(diario))
            await asyncio.sleep(2)
            _rodando_sem_queda(supervisor)
            assert sup.frase_da_ponte_calada(ponte) not in _texto(diario)
            assert _roda_pelo(supervisor, str(pasta))
            assert _texto(curto / "chamadas").splitlines() == ["caixa"]
        finally:
            await supervisor.parar()
            outro.close()

    asyncio.run(corrida())


def test_com_o_pasta_real_a_ponte_fica_onde_a_sonda_do_supervisor_diz(lar_e1, curto, monkeypatch):
    pasta = _o_pasta()
    monkeypatch.setattr(sup, "rede_propria_da_caixa", lambda: pasta)
    monkeypatch.setattr(sup, "_SONDAS", {})
    ponte = _porta_livre()
    _instalar_a_ponte(lar_e1, curto, ponte)

    async def corrida():
        supervisor = _supervisor_com_caixa(lar_e1)
        await supervisor.iniciar()
        try:
            await _ate_e12(lambda: _a_ponte_atende(ponte))
            _rodando_sem_queda(supervisor)
            guardado = json.loads((xdg_paths.state_dir() / sup.SONDA_DO_PASTA).read_text())
            assert len(guardado) == 1
            entrega = next(iter(guardado.values()))
            assert isinstance(entrega, bool)
            assert bool(_roda_pelo(supervisor, pasta)) is entrega
        finally:
            await supervisor.parar()

    asyncio.run(corrida())


RAIZ = Path(__file__).resolve().parents[2]


BASH = shutil.which("bash") or "/bin/bash"


def test_sem_bwrap_a_extensao_fica_recusada_e_nenhum_processo_nasce(lar_e1, curto):
    _instalar_e_ligar(lar_e1, curto, "fica")

    async def corrida():
        supervisor = _supervisor(lar_e1, bwrap=None, procurar_bwrap=False)
        rodar_sem_caixa("exemplo", False, lugares=lar_e1)
        await supervisor.iniciar()
        try:
            await asyncio.sleep(0.5)
            estado = supervisor.estado_de("exemplo")
            assert estado is not None and estado.estado == "recusada"
            assert estado.motivo == FALTA_O_BWRAP
            await _ate(lambda: "exemplo" in ler_estado(lar_e1.estado))
            assert ler_estado(lar_e1.estado)["exemplo"]["motivo"] == FALTA_O_BWRAP
            assert _pid(supervisor) is None
            assert _relato(lar_e1) is None
            assert not supervisor.porta.aberta
        finally:
            await supervisor.parar()

    asyncio.run(corrida())


def test_com_a_chave_gravada_abre_sem_caixa_e_ao_tirar_a_chave_para(lar_e1, curto):
    _instalar_e_ligar(lar_e1, curto, "fica")
    rodar_sem_caixa("exemplo", True, lugares=lar_e1)
    assert ler_registro(lar_e1.registro)["exemplo"].sem_caixa

    async def corrida():
        supervisor = _supervisor(lar_e1, bwrap=None, procurar_bwrap=False, intervalo_s=0.05)
        supervisor.bus.publish(EventTopic.JOGO_IDENTIDADE, {"chave": UM_E29})
        await supervisor.iniciar()
        try:
            await _ate(lambda: _relato(lar_e1) is not None and ler_estado(
                lar_e1.estado).get("exemplo", {}).get("estado") == "rodando")
            assert opcoes.em_cena("exemplo", lar_e1) == UM_E29
            estado = ler_estado(lar_e1.estado)["exemplo"]
            assert estado["estado"] == "rodando" and estado["caixa"] == ""
            assert estado["motivo"] == "Roda sem caixa: o bwrap não está instalado."
            rodar_sem_caixa("exemplo", False, lugares=lar_e1)
            await _ate(lambda: (e := supervisor.estado_de("exemplo")) is not None
                       and e.estado == "recusada")
            assert _pid(supervisor) is None
        finally:
            await supervisor.parar()

    asyncio.run(corrida())


def test_a_chave_sobrevive_a_reinstalacao(lar_e1, curto):
    pasta = _pasta_do_mod(curto / "fontes")
    instalar(str(pasta), lugares=lar_e1)
    rodar_sem_caixa("exemplo", True, lugares=lar_e1)
    instalar(str(pasta), lugares=lar_e1)
    assert ler_registro(lar_e1.registro)["exemplo"].sem_caixa


def _leitor(tmp_path, **mais):
    pasta = tmp_path / "leitor"
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "ler.py").write_text(
        "import json\nprint(json.dumps([{'chave': 'j1', 'nome': 'Jogo', 'caminho': '/x'}]))\n",
        encoding="utf-8")
    return censo.LeitorPorProcesso("emu", "Emu", (sys.executable, "ler.py"), pasta,
                                   5.0, **mais)  # type: ignore[arg-type]


def _fixador(tmp_path, **mais):
    pasta = tmp_path / "fixador"
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "fixar.py").write_text(
        "import json\nprint(json.dumps({'fixados': 2, 'fora': []}))\n", encoding="utf-8")
    return censo.FixadorPorProcesso("emu", "Emu", (sys.executable, "fixar.py"), pasta, (),
                                    5.0, **mais)  # type: ignore[arg-type]


@pytest.fixture
def sem_bwrap(monkeypatch):
    real = shutil.which

    def which(nome, *args, **kwargs):
        return None if nome == "bwrap" else real(nome, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(censo.shutil, "which", which)


@pytest.mark.usefixtures("sem_bwrap")
def test_o_leitor_sem_bwrap_nao_abre_sem_a_chave(tmp_path):
    lida = censo.ler_por_processo(_leitor(tmp_path))
    assert lida.estado == censo.ILEGIVEL
    assert lida.erros == [censo.FALTA_O_BWRAP_NO_LEITOR]
    com_a_chave = censo.ler_por_processo(_leitor(tmp_path, sem_caixa=True))
    assert com_a_chave.estado == censo.LIDO
    assert [j.chave for j in com_a_chave.jogos] == ["j1"]


@pytest.mark.usefixtures("sem_bwrap")
def test_o_fixador_sem_bwrap_nao_abre_sem_a_chave(tmp_path):
    feito = censo.fixar_por_processo(_fixador(tmp_path), nome="p", pino_dir=None,
                                     tarball=None, lar=tmp_path)
    assert feito.reescritas == 0
    assert [f.porque for f in feito.fora] == [censo.FALTA_O_BWRAP_NO_LEITOR]
    com_a_chave = censo.fixar_por_processo(_fixador(tmp_path, sem_caixa=True), nome="p",
                                           pino_dir=None, tarball=None, lar=tmp_path)
    assert com_a_chave.reescritas == 2 and com_a_chave.fora == ()


def _manifesto_de_lancador():
    return {
        "id": "emu", "nome": "Emu", "versao": "0.1.0", "api": ">=1,<3",
        "licenca": "MIT", "tipos": ["lancador"], "permissoes": ["lancador"],
        "lancador": {"rotulo": "Emu", "comandos": ["emu"],
                     "leitor": {"executar": ["python3", "ler.py"]}},
    }


def test_a_chave_do_registro_chega_ao_leitor_do_censo(lar_e1, curto):
    pasta = curto / "fonte-emu"
    pasta.mkdir()
    (pasta / "hefesto-mod.json").write_text(json.dumps(_manifesto_de_lancador()))
    (pasta / "ler.py").write_text("print('[]')\n")
    instalar(str(pasta), lugares=lar_e1)
    ligar("emu", permissoes_vistas=pedidos_do_sim(manifesto_instalado("emu", lugares=lar_e1)),
          lugares=lar_e1)
    antes = censo.lancadores_das_extensoes(lar_e1)
    assert [e.bloco.leitor.sem_caixa for e in antes if e.bloco.leitor] == [False]
    rodar_sem_caixa("emu", True, lugares=lar_e1)
    depois = censo.lancadores_das_extensoes(lar_e1)
    assert [e.bloco.leitor.sem_caixa for e in depois if e.bloco.leitor] == [True]


def _funcao_do_shell(arquivo, nome):
    texto = arquivo.read_text(encoding="utf-8")
    inicio = re.search(rf"^{re.escape(nome)}\(\) \{{\n", texto, re.MULTILINE)
    assert inicio is not None
    fim = re.search(r"^\}\n", texto[inicio.end():], re.MULTILINE)
    assert fim is not None
    return texto[inicio.start():inicio.end() + fim.end()]


@pytest.mark.parametrize("familia", ["apt", "dnf", "pacman"])
def test_o_install_da_nome_ao_bubblewrap_nas_tres_familias(familia):
    corpo = _funcao_do_shell(RAIZ / "install.sh", "_pkg_nome")
    saida = subprocess.run([BASH, "-c", f"{corpo}\n_pkg_nome bubblewrap {familia}"],
                           capture_output=True, text=True, check=True).stdout.strip()
    assert saida == "bubblewrap"


def test_o_doctor_avisa_quando_falta_o_bwrap(tmp_path):
    corpo = _funcao_do_shell(RAIZ / "scripts/doctor.sh", "check_caixa_das_extensoes")
    magro = tmp_path / "bin"
    magro.mkdir()
    roteiro = ("pass() { echo \"OK $*\"; }\nwarn() { echo \"WARN $*\"; }\n"
               "conselho_de_instalacao() { echo conselho; }\n"
               f"{corpo}\ncheck_caixa_das_extensoes\n")
    saida = subprocess.run([BASH, "-c", roteiro], capture_output=True, text=True,
                           check=True, env={"PATH": str(magro)}).stdout
    assert saida.startswith("WARN bwrap AUSENTE")
    (magro / "bwrap").symlink_to("/bin/true")
    saida = subprocess.run([BASH, "-c", roteiro], capture_output=True, text=True,
                           check=True, env={"PATH": str(magro)}).stdout
    assert saida.startswith("OK bwrap presente")


def test_o_doctor_roda_a_conferencia_da_caixa():
    texto = (RAIZ / "scripts/doctor.sh").read_text(encoding="utf-8")
    assert "\n    check_caixa_das_extensoes\n" in texto


@pytest.mark.parametrize("chave", [False, True])
def test_o_ligar_sem_bwrap_diz_o_que_a_chave_gravada_faz(lar_e1, curto, monkeypatch, chave):
    instalar(str(_pasta_do_mod(curto / "fontes", "fica")), lugares=lar_e1)
    rodar_sem_caixa("exemplo", chave, lugares=lar_e1)
    original = shutil.which
    monkeypatch.setattr(cmd_mod.shutil, "which",
                        lambda c, *a, **k: None if c == "bwrap" else original(c, *a, **k))
    saida = CliRunner().invoke(cmd_mod.app, ["ligar", "exemplo"], input="n\n").output
    roda = "Sem o bwrap, a extensão roda sem caixa e pode mais do que estas permissões."
    nao_abre = "Sem o bwrap, a extensão não abre: instale o bubblewrap."
    assert (roda in saida, nao_abre in saida) == (chave, not chave)


pytestmark = pytest.mark.skipif(
    not sys.base_prefix.startswith("/usr"), reason="a caixa só enxerga o Python do sistema")


_SONDA_E14 = r"""
import glob, json, os
def ler(p):
    try:
        with open(p, 'rb') as f:
            return f.read()
    except OSError:
        return b''
def legiveis(p):
    n = 0
    for raiz, _, arqs in os.walk(p):
        for a in arqs:
            n += bool(ler(os.path.join(raiz, a))[:1])
    return n
uniq = 0
for u in [*glob.glob('/sys/class/hidraw/*/device/uevent'),
          *glob.glob('/sys/bus/hid/devices/*/uevent')]:
    for linha in ler(u).splitlines():
        uniq += linha.startswith(b'HID_UNIQ=') and len(linha) > len(b'HID_UNIQ=')
print(json.dumps({
    'diario': legiveis('/var/log/journal') + legiveis('/run/log/journal'),
    'machine_id': len(ler('/etc/machine-id').strip()),
    'uniq': uniq,
    'bateria': len([p for p in glob.glob('/sys/class/power_supply/*') if ':' in p]),
    'redes': len([a for a in glob.glob('/sys/class/net/*/address')
                  if ler(a).strip() not in (b'', b'00:00:00:00:00:00')]),
    'var_lib': os.path.exists('/var/lib'), 'var_log': os.path.exists('/var/log'),
    'hci': sorted(p for p in os.listdir('/sys/class/bluetooth') if ':' not in p)
           if os.path.isdir('/sys/class/bluetooth') else [],
    'hid': bool(glob.glob('/sys/bus/hid/devices/*')),
    'python': True}))
"""


_E429 = {"classe": "hidraw", "vid": "1a86", "pid": "e429", "nome": "o adaptador",
         "pela_porta": True}


_DA_FABRICANTE = bytes.fromhex("06a0ff0901a1010901150026ff00750895408102c0")


def _manifesto_e14(*permissoes, aparelhos=()):
    return Manifesto.model_validate({
        "id": "exemplo", "nome": "Exemplo", "versao": "0.1.0", "api": ">=1,<3",
        "licenca": "MIT", "tipos": ["processo"], "processo": {"executar": ["python3", "m.py"]},
        "permissoes": list(permissoes), "aparelhos": list(aparelhos),
    })


def _do_computador(bluetooth):
    classe = Path("/sys/class/bluetooth")
    hci = sorted(p.name for p in classe.iterdir() if ":" not in p.name) if classe.is_dir() else []
    radio = any(p.name.startswith("0005:") for p in Path("/sys/bus/hid/devices").glob("*"))
    return (hci, radio) if bluetooth else ([], False)


def _de_dentro(base, manifesto):
    fonte, dados, casa = base / "fonte", base / "dados", base / "casa"
    for pasta in (fonte, dados, casa):
        pasta.mkdir(exist_ok=True)
    porta = base / "porta.sock"
    porta.touch()
    argv = sup.comando_na_caixa(
        bwrap=shutil.which("bwrap") or "bwrap", comando=[sys.executable, "-c", _SONDA_E14],
        codigo=fonte, dados=dados, porta=porta, manifesto=manifesto, casa=casa, execucao=())
    feito = subprocess.run(argv, capture_output=True, text=True, timeout=60, check=False)
    assert feito.returncode == 0, feito.stderr[-400:]
    visto = json.loads(feito.stdout)
    return visto


@pytest.mark.parametrize("pedidas", [
    ("rede:nenhuma",), ("rede:internet",), ("aparelhos", "bluetooth", "rede:internet")])
def test_a_sonda_pela_linha_do_produto_nao_acha_nada_da_maquina(curto, pedidas):
    exigir_caixa_do_bwrap()
    hci, hid = _do_computador("bluetooth" in pedidas)
    visto = _de_dentro(curto, _manifesto_e14(*pedidas))
    assert visto == {"diario": 0, "machine_id": 0, "uniq": 0, "bateria": 0, "redes": 0,
                     "var_lib": False, "var_log": False, "hci": hci, "hid": hid, "python": True}


def test_a_raiz_que_e_link_entra_so_quando_o_alvo_tambem_entra(tmp_path):
    (tmp_path / "usr" / "bin").mkdir(parents=True)
    (tmp_path / "home" / "outro").mkdir(parents=True)
    (tmp_path / "bin").symlink_to("usr/bin")
    (tmp_path / "lib64").symlink_to(tmp_path / "home" / "outro")
    raizes = tuple(str(tmp_path / x) for x in ("usr", "bin", "lib64", "nao-existe"))
    assert sup._o_que_entra(raizes) == [
        "--ro-bind", str(tmp_path / "usr"), str(tmp_path / "usr"),
        "--symlink", "usr/bin", str(tmp_path / "bin")]


def test_o_executavel_do_opt_leva_a_pasta_dele(tmp_path, monkeypatch):
    programa = tmp_path / "opt" / "app" / "bin" / "app"
    programa.parent.mkdir(parents=True)
    programa.touch()
    monkeypatch.setattr(sup, "PASTA_DOS_PROGRAMAS", str(tmp_path / "opt"))
    argv = []
    assert sup._executavel_a_vista([str(programa)], ("/usr",), argv) == [str(programa)]
    assert argv == ["--ro-bind", str(tmp_path / "opt" / "app"), str(tmp_path / "opt" / "app")]


def test_do_sys_volta_so_o_aparelho_do_no():
    real = "/sys/devices/virtual/mem/null"
    if not Path(real).is_dir():
        pytest.skip("sem o /sys do /dev/null")
    assert sup._o_sys_dos_aparelhos(["/dev/null", "/dev/nao-existe"]) == [
        "--ro-bind", real, real, "--symlink", real, "/sys/dev/char/1:3",
        "--symlink", real, "/sys/class/mem/null"]


def test_o_pela_porta_entra_so_no_sys(curto):
    real = os.path.realpath("/sys/dev/char/5:0")
    if not real.startswith("/sys/devices/"):
        pytest.skip("sem o /sys do /dev/tty")
    for pasta in ("fonte", "dados", "casa"):
        (curto / pasta).mkdir()
    argv = sup.comando_na_caixa(
        bwrap="bwrap", comando=["true"], codigo=curto / "fonte", dados=curto / "dados",
        porta=curto / "porta.sock", manifesto=_manifesto_e14("aparelhos"), casa=curto / "casa",
        execucao=(), pela_porta=("/dev/tty",))
    assert "/dev/tty" not in argv[:argv.index("--")]
    assert ["--symlink", real, "/sys/dev/char/5:0"] in [argv[i:i + 3] for i in range(len(argv))]


def _usb(hub, nome, hid, hidraw, ids=("1a86", "e429"), uniq="forjado"):
    pasta = hub / nome
    no = pasta / f"{nome}:1.0" / hid / "hidraw" / hidraw
    no.mkdir(parents=True)
    for arquivo, valor in (("idVendor", ids[0]), ("idProduct", ids[1])):
        (pasta / arquivo).write_text(valor + "\n")
    (no.parents[1] / "uevent").write_text(
        f"HID_ID=0003:0000{ids[0].upper()}:0000{ids[1].upper()}\nHID_UNIQ={uniq}\n")
    (no.parents[1] / "report_descriptor").write_bytes(_DA_FABRICANTE)
    (no / "device").symlink_to(no.parents[1])
    return no


_OLHA_O_HUB = r"""
import glob, json, os, sys
def ver():
    usb = '/sys/bus/usb/devices/3-1.4'
    return {'idVendor': os.path.isfile(usb + '/idVendor'),
            'hidraw': sorted(os.path.basename(p) for p in glob.glob(usb + '/*/*/hidraw/*')),
            'vizinho': os.path.exists(sys.argv[1])}
antes = ver()
print('pronto', flush=True)
sys.stdin.readline()
print(json.dumps({'antes': antes, 'depois': ver()}))
"""


def test_o_aparelho_usb_vem_pelo_hub_vivo_com_os_vizinhos_cobertos(curto):
    exigir_caixa_do_bwrap()
    hub = curto / "sys" / "devices" / "usb3" / "3-1"
    real = _usb(hub, "3-1.4", "0003:1A86:E429.0001", "hidraw7")
    vizinho = _usb(hub, "3-1.2", "0003:1A86:E429.0002", "hidraw4").parents[1] / "uevent"
    argv = [shutil.which("bwrap") or "bwrap", *sup._o_que_entra(sup.ENTRAM_NA_CAIXA),
            "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/sys",
            *sup._o_sys_dos_achados([("/sys/dev/char/240:7", str(real))])]
    comando = sup._executavel_a_vista([sys.executable, "-c", _OLHA_O_HUB, str(vizinho)],
                                      sup.ENTRAM_NA_CAIXA, argv)
    with subprocess.Popen([*argv, "--", *comando], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True) as caixa:
        assert caixa.stdout is not None and caixa.stderr is not None
        assert caixa.stdout.readline() == "pronto\n", caixa.stderr.read()[-400:]
        shutil.rmtree(hub / "3-1.4")
        _usb(hub, "3-1.4", "0003:1A86:E429.0003", "hidraw9")
        saida, erro = caixa.communicate("\n", timeout=60)
    assert caixa.returncode == 0, erro[-400:]
    visto = json.loads(saida)
    assert visto["antes"] == {"idVendor": True, "hidraw": ["hidraw7"], "vizinho": False}
    assert visto["depois"] == {"idVendor": True, "hidraw": ["hidraw9"], "vizinho": False}


def _vigia(manifesto, sys_, monkeypatch):
    real = sup.pastas_pela_porta
    monkeypatch.setattr(sup, "pastas_pela_porta", lambda m, a, *_: real(m, a, sys_))
    monkeypatch.setattr(sup, "aparelhos_que_casam", lambda *_: ())

    class Processo:
        returncode = None

    reabertas = []
    aceitos = tuple(aparelhos_do_sim(manifesto))
    supervisor = sup.Supervisor.__new__(sup.Supervisor)
    supervisor.bwrap = "/usr/bin/bwrap"
    supervisor._registro_lido = {"exemplo": object()}  # type: ignore[dict-item]
    supervisor._reaberta_pelo_aparelho = {}
    supervisor._vez_da_vigia = asyncio.Lock()
    vigiada = sup._Vigiada("exemplo", processo=Processo(),  # type: ignore[arg-type]
                           manifesto=manifesto, aceitos=aceitos)

    async def comecar(_entrada):
        reabertas.append("exemplo")
        vigiada.pela_porta = frozenset(sup.pastas_pela_porta(manifesto, aceitos).values())
        vigiada.aparelho_novo = False

    supervisor._vigiadas = {"exemplo": vigiada}
    supervisor._comecar = comecar  # type: ignore[method-assign]
    vigiada.pela_porta = frozenset(sup.pastas_pela_porta(manifesto, aceitos).values())
    return supervisor, reabertas


def _ligar_e14(sys_, hid, hidraw, *, de_novo=False):
    hub = sys_ / "devices" / "usb3" / "3-1"
    if de_novo:
        shutil.rmtree(hub / "3-1.4")
        shutil.rmtree(sys_ / "class" / "hidraw")
    no = _usb(hub, "3-1.4", hid, hidraw)
    (sys_ / "class" / "hidraw").mkdir(parents=True, exist_ok=True)
    (sys_ / "class" / "hidraw" / hidraw).symlink_to(no)


def test_o_pela_porta_reabre_so_quando_o_aparelho_nao_estava_no_sys_da_caixa(tmp_path, monkeypatch):
    sys_ = tmp_path / "sys"
    (sys_ / "class" / "hidraw").mkdir(parents=True)
    manifesto = _manifesto_e14("aparelhos", aparelhos=(_E429,))
    supervisor, reabertas = _vigia(manifesto, sys_, monkeypatch)

    async def voltas(n):
        for _ in range(n):
            await supervisor._conferir_os_aparelhos()

    asyncio.run(voltas(3))
    assert reabertas == []
    _ligar_e14(sys_, "0003:1A86:E429.0001", "hidraw7")
    assert sup.pastas_pela_porta(manifesto, aparelhos_do_sim(manifesto), sys_) == {
        "/dev/hidraw7": os.path.realpath(sys_ / "devices" / "usb3" / "3-1" / "3-1.4")}
    asyncio.run(voltas(3))
    assert reabertas == ["exemplo"]
    for numero in range(8, 12):
        _ligar_e14(sys_, f"0003:1A86:E429.{numero:04d}", f"hidraw{numero}", de_novo=True)
        asyncio.run(voltas(3))
    assert reabertas == ["exemplo"]


_O_CONTROLE = ("054c", "0ce6")


def _irmao(hub, nome, hid, bus):
    hub.mkdir(parents=True, exist_ok=True)
    ao_lado = hub.parent / f"ao-lado-{nome}"
    _usb(ao_lado, nome, hid, "hidraw0", ids=_O_CONTROLE, uniq="02:fe:00:00:00:01")
    if (hub / nome).exists():
        shutil.rmtree(hub / nome)
    (ao_lado / nome).rename(hub / nome)
    ao_lado.rmdir()
    for velho in bus.glob(f"*{nome}*"):
        velho.unlink()
    (bus / f"{hid}-{nome}").symlink_to(hub / nome / f"{nome}:1.0" / hid)


_OLHA_OS_IRMAOS = r"""
import glob, json, os, sys, time
hub, e429 = sys.argv[1], sys.argv[2]
def ler(p):
    try:
        with open(p, 'rb') as f:
            return f.read()
    except OSError:
        return b''
for linha in sys.stdin:
    pedido = linha.split()
    if pedido[:1] == ['fugir']:
        if os.fork() == 0:
            os.unshare(os.CLONE_NEWUSER | os.CLONE_NEWNS)
            time.sleep(600)
            os._exit(0)
        time.sleep(0.2)
    uniq = sum(l.startswith(b'HID_UNIQ=02:fe') for u in glob.glob('/sys/bus/hid/devices/*/uevent')
               for l in ler(u).splitlines())
    print(json.dumps({
        'vizinhos': sorted(f for f in os.listdir(hub)
                           if os.path.join(hub, f) != e429
                           and ler(os.path.join(hub, f, 'idVendor'))),
        'uniq': uniq,
        'hid': sorted(os.path.basename(p) for p in glob.glob('/sys/bus/hid/devices/*')),
        'hidraw': sorted(os.path.basename(p) for p in glob.glob(e429 + '/*/*/hidraw/*'))}),
        flush=True)
"""


def _caixa_no_hub(hub, e429, retrato, hid, *, fecha=True, por_fora=False):
    real = next(e429.glob("*/*/hidraw/*"))
    bwrap = shutil.which("bwrap") or "bwrap"
    fechada = ["--unshare-user", "--disable-userns"] if fecha and sup.bwrap_fecha_o_userns(
        bwrap) else []
    argv = [bwrap, *fechada, *sup._o_que_entra(sup.ENTRAM_NA_CAIXA),
            "--unshare-pid", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/sys",
            *sup._o_sys_dos_achados([("/sys/dev/char/240:7", str(real))], retrato),
            *sup.a_pasta_do_hid(hid), "--die-with-parent", "--new-session"]
    comando = sup._executavel_a_vista(
        [sys.executable, "-c", _OLHA_OS_IRMAOS, str(hub), str(e429)], sup.ENTRAM_NA_CAIXA, argv)
    fora = ["unshare", "--user", "--map-current-user", "--pid", "--fork"] if por_fora else []
    caixa = subprocess.Popen([*fora, *argv, "--", *comando], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    _ver(caixa)
    return caixa


def _ver(caixa, pedido=""):
    assert caixa.stdin is not None and caixa.stdout is not None
    caixa.stdin.write(pedido + "\n")
    caixa.stdin.flush()
    linha = caixa.stdout.readline()
    assert linha, caixa.stderr.read()[-400:] if caixa.stderr else ""
    visto = json.loads(linha)
    return visto


def test_o_irmao_que_o_hub_vivo_mostra_entra_na_vigia(curto):
    exigir_caixa_do_bwrap()
    hub = curto / "sys" / "devices" / "usb3" / "3-1"
    bus = curto / "bus-hid"
    bus.mkdir()
    _irmao(hub, "3-1.2", "0003:054C:0CE6.0002", bus)
    _usb(hub, "3-1.4", "0003:1A86:E429.0001", "hidraw7")
    retrato = {}
    with _caixa_no_hub(hub, hub / "3-1.4", retrato, {}) as caixa:
        _irmao(hub, "3-1.3", "0003:054C:0CE6.0003", bus)
        _irmao(hub, "3-1.2", "0003:054C:0CE6.0004", bus)
        assert _ver(caixa)["vizinhos"] == ["3-1.2", "3-1.3"]
        irmaos, sairam = sup.irmaos_a_vista(retrato)
        assert (sorted(irmaos), sairam) == ([str(hub / "3-1.2"), str(hub / "3-1.3")], [])
        caixa.communicate("", timeout=60)
    retrato = {}
    with _caixa_no_hub(hub, hub / "3-1.4", retrato, {}) as caixa:
        for numero in range(8, 12):
            shutil.rmtree(hub / "3-1.4")
            _usb(hub, "3-1.4", f"0003:1A86:E429.{numero:04d}", f"hidraw{numero}")
            assert sup.irmaos_a_vista(retrato) == ({}, [])
            assert _ver(caixa)["hidraw"] == [f"hidraw{numero}"]
        caixa.communicate("", timeout=60)


def test_o_vizinho_que_saiu_do_hub_sai_do_retrato(curto, monkeypatch):
    hub = curto / "sys" / "devices" / "usb3" / "3-1"
    bus = curto / "bus-hid"
    bus.mkdir()
    _usb(hub, "3-1.4", "0003:1A86:E429.0001", "hidraw7")
    _irmao(hub, "3-1.1", "0003:054C:0CE6.0010", bus)
    vizinho, declarado = str(hub / "3-1.1"), str(hub / "3-1.4")
    numero = os.stat(vizinho).st_ino
    retrato = {declarado: ("1a86", "e429"), vizinho: numero}
    assert sup.irmaos_a_vista(retrato) == ({}, [])
    shutil.rmtree(vizinho)
    shutil.rmtree(declarado)
    assert sup.irmaos_a_vista(retrato) == ({}, [])
    _irmao(hub, "3-1.1", "0003:054C:0CE6.0012", bus)
    _usb(hub, "3-1.4", "0003:1A86:E429.0002", "hidraw8")
    de_verdade = sup._aparelhos_do_hub
    monkeypatch.setattr(sup, "_aparelhos_do_hub", lambda h: {
        filho: numero if filho == vizinho else inode for filho, inode in de_verdade(h).items()})
    assert sup.irmaos_a_vista(retrato) == ({vizinho: numero}, [])


_DA_MAQUINA = ("0003:046D:C52B.0001", "0018:04F3:3125.0002", "0005:054C:0CE6.0003",
               "0003:1A86:E429.0004")


def test_a_pasta_do_hid_leva_so_o_radio_e_o_declarado(tmp_path):
    devices = tmp_path / "bus" / "hid" / "devices"
    devices.mkdir(parents=True)
    for nome in _DA_MAQUINA:
        (devices / nome).symlink_to(f"../../../devices/x/{nome}")
    pedido = _manifesto_e14("aparelhos", "bluetooth", aparelhos=(_E429,))
    aceitos = aparelhos_do_sim(pedido)
    assert sup.hid_da_caixa(pedido, aceitos, tmp_path) == {
        nome: f"../../../devices/x/{nome}" for nome in _DA_MAQUINA[2:]}
    assert list(sup.hid_da_caixa(pedido, (), tmp_path)) == [_DA_MAQUINA[2]]
    assert sup.hid_da_caixa(_manifesto_e14("aparelhos", aparelhos=(_E429,)), aceitos, tmp_path) == {}
    assert sup.a_caixa_quer_saber({"ACTION": "add", "SUBSYSTEM": "usb", "DEVTYPE": "usb_device"})
    assert sup.a_caixa_quer_saber({"ACTION": "remove", "SUBSYSTEM": "hid"})
    assert not sup.a_caixa_quer_saber({"ACTION": "add", "SUBSYSTEM": "usb",
                                       "DEVTYPE": "usb_interface"})


class _Vigia:
    def __init__(self, curto, cascata, monkeypatch, *, fecha=True, por_fora=False):
        exigir_caixa_do_bwrap()
        self.fecha, self.por_fora = fecha, por_fora
        self.sys_ = curto / "sys"
        self.hub = self.sys_ / "devices" / "usb3" / cascata
        self.bus = self.sys_ / "bus" / "hid" / "devices"
        self.bus.mkdir(parents=True)
        self.e429 = self.hub / f"{self.hub.name}.4"
        (self.sys_ / "class" / "hidraw").mkdir(parents=True)
        _irmao(self.hub, f"{self.hub.name}.2", "0005:054C:0CE6.0002", self.bus)
        self.ligar(7)
        self.manifesto = _manifesto_e14("aparelhos", "bluetooth", aparelhos=(_E429,))
        aceitos = tuple(aparelhos_do_sim(self.manifesto))
        real_pp, real_hid = sup.pastas_pela_porta, sup.hid_da_caixa
        monkeypatch.setattr(sup, "pastas_pela_porta", lambda m, a, *_: real_pp(m, a, self.sys_))
        monkeypatch.setattr(sup, "aparelhos_que_casam", lambda *_: ())
        monkeypatch.setattr(sup, "hid_da_caixa", lambda m, a, *_: real_hid(m, a, self.sys_))
        self.reabertas: list[str] = []
        self.supervisor = sup.Supervisor.__new__(sup.Supervisor)
        self.supervisor.bwrap = "/usr/bin/bwrap"
        self.supervisor._registro_lido = {"exemplo": object()}  # type: ignore[dict-item]
        self.supervisor._reaberta_pelo_aparelho = {}
        self.supervisor._vez_da_vigia = asyncio.Lock()
        self.vigiada = sup._Vigiada("exemplo", manifesto=self.manifesto, aceitos=aceitos)
        self.supervisor._vigiadas = {"exemplo": self.vigiada}

        async def comecar(_entrada):
            self.reabertas.append("exemplo")
            self.abrir()

        self.supervisor._comecar = comecar  # type: ignore[method-assign]
        self.caixa: subprocess.Popen[str] | None = None
        self.abrir()

    def ligar(self, numero):
        ao_lado = self.hub.parent / "ao-lado-do-adaptador"
        _usb(ao_lado, self.e429.name, f"0003:1A86:E429.{numero:04d}", f"hidraw{numero}")
        if self.e429.exists():
            shutil.rmtree(self.e429)
            for velho in (self.sys_ / "class" / "hidraw").iterdir():
                velho.unlink()
            for velho in self.bus.glob("*E429*"):
                velho.unlink()
        (ao_lado / self.e429.name).rename(self.e429)
        ao_lado.rmdir()
        no = next(self.e429.glob(f"*/*/hidraw/hidraw{numero}"))
        (self.sys_ / "class" / "hidraw" / f"hidraw{numero}").symlink_to(no)
        (self.bus / f"0003:1A86:E429.{numero:04d}").symlink_to(no.parents[1])

    def abrir(self):
        self.fechar()
        if not self.e429.exists():
            self.vigiada.processo = None
            return
        self.vigiada.retrato = {}
        self.vigiada.hid = sup.hid_da_caixa(self.manifesto, self.vigiada.aceitos)
        self.vigiada.pela_porta = frozenset(
            sup.pastas_pela_porta(self.manifesto, self.vigiada.aceitos).values())
        self.caixa = _caixa_no_hub(self.hub, self.e429, self.vigiada.retrato, self.vigiada.hid,
                                   fecha=self.fecha, por_fora=self.por_fora)
        self.vigiada.processo = self.caixa  # type: ignore[assignment]

    def fechar(self):
        if self.caixa is not None:
            self.caixa.kill()
            self.caixa.communicate(timeout=60)
            self.caixa = None

    def volta(self, pedido=""):
        asyncio.run(self.supervisor._conferir_os_aparelhos())
        assert self.caixa is not None
        return _ver(self.caixa, pedido)


@pytest.mark.parametrize(("cascata", "por_fora"), [
    ("3-1", False), ("3-1/3-1.1", False), ("3-1", True)])
def test_a_vigia_cobre_o_irmao_por_dentro_sem_reabrir(curto, monkeypatch, cascata, por_fora):
    vigia = _Vigia(curto, cascata, monkeypatch, por_fora=por_fora)
    nome = vigia.hub.name
    try:
        visto = vigia.volta()
        assert (visto["hid"], visto["hidraw"]) == (
            ["0003:1A86:E429.0007", f"0005:054C:0CE6.0002-{nome}.2"], ["hidraw7"])
        for numero in range(8, 12):
            vigia.ligar(numero)
            assert vigia.volta()["hidraw"] == [f"hidraw{numero}"]
        passos = [lambda: _irmao(vigia.hub, f"{nome}.1", "0003:054C:0CE6.0010", vigia.bus),
                  lambda: _irmao(vigia.hub, f"{nome}.3", "0003:054C:0CE6.0011", vigia.bus),
                  lambda: shutil.rmtree(vigia.hub / f"{nome}.1"),
                  lambda: _irmao(vigia.hub, f"{nome}.1", "0003:054C:0CE6.0012", vigia.bus),
                  lambda: _irmao(vigia.hub, f"{nome}.2", "0005:054C:0CE6.0013", vigia.bus)]
        for passo in passos:
            passo()
            visto = vigia.volta()
            assert (visto["vizinhos"], visto["uniq"], visto["hidraw"]) == ([], 0, ["hidraw11"])
        assert visto["hid"] == ["0003:1A86:E429.0011", f"0005:054C:0CE6.0013-{nome}.2"]
        assert vigia.reabertas == []
    finally:
        vigia.fechar()


class _Diario:
    def __init__(self):
        self.linhas: list[tuple[str, dict[str, Any]]] = []

    def __getattr__(self, _nivel):
        return lambda evento, **campos: self.linhas.append((evento, campos))


@pytest.mark.parametrize(("como", "motivo"), [
    ("fugir", "escape"), ("hub", "hub_saiu"), ("falha", "cobertura_falhou")])
def test_a_caixa_reabre_quando_a_cobertura_nao_vale_e_diz_por_que(curto, monkeypatch, como, motivo):
    vigia = _Vigia(curto, "3-1", monkeypatch, fecha=como != "fugir")
    diario = _Diario()
    monkeypatch.setattr(sup, "logger", diario)
    try:
        vigia.volta()
        assert vigia.caixa is not None
        if como == "fugir":
            _ver(vigia.caixa, "fugir")
        if como == "falha":
            monkeypatch.setattr(sup, "POR_DENTRO_DA_CAIXA", curto / "nao-existe.py")
        _irmao(vigia.hub, "3-1.3", "0003:054C:0CE6.0020", vigia.bus)
        if como == "hub":
            shutil.rmtree(vigia.hub)
            asyncio.run(vigia.supervisor._conferir_os_aparelhos())
        else:
            visto = vigia.volta()
            assert (visto["vizinhos"], visto["uniq"]) == ([], 0)
        assert vigia.reabertas == ["exemplo"], como
        assert ("mods_caixa_reabre", {"mod": "exemplo", "motivo": motivo}) in diario.linhas
    finally:
        vigia.fechar()


_TENTA_O_USERNS = r"""
import os
try:
    os.unshare(os.CLONE_NEWUSER | os.CLONE_NEWNS)
    print('abriu')
except OSError as exc:
    print(exc.errno)
"""


def test_a_caixa_nasce_sem_poder_abrir_espaco_de_usuario(curto):
    exigir_caixa_do_bwrap()
    bwrap = shutil.which("bwrap") or "bwrap"
    if not sup.bwrap_fecha_o_userns(bwrap):
        pytest.skip("o bwrap desta máquina não aceita --disable-userns")
    for pedidas in (("aparelhos", "bluetooth", "rede:internet"), ("rede:nenhuma",)):
        fonte, dados, casa = (curto / f"{p}-{len(pedidas)}" for p in ("fonte", "dados", "casa"))
        for pasta in (fonte, dados, casa):
            pasta.mkdir()
        argv = sup.comando_na_caixa(
            bwrap=bwrap, comando=[sys.executable, "-c", _TENTA_O_USERNS], codigo=fonte,
            dados=dados, porta=curto / "porta.sock", manifesto=_manifesto_e14(*pedidas), casa=casa,
            execucao=())
        (curto / "porta.sock").touch()
        feito = subprocess.run(argv, capture_output=True, text=True, timeout=60, check=False)
        assert feito.stdout.strip() != "abriu", pedidas
        assert feito.returncode == 0, feito.stderr[-300:]
        assert "--disable-userns" in argv[:argv.index("--")]


def test_o_uevent_do_aparelho_usb_acorda_a_vigia_na_hora(monkeypatch):
    de_fora, do_kernel = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
    monkeypatch.setattr(ouvido_do_usb, "abrir_o_netlink", lambda: do_kernel)
    supervisor = sup.Supervisor.__new__(sup.Supervisor)
    acordou = []

    async def conferir():
        acordou.append("vigia")

    supervisor._conferir_os_aparelhos = conferir  # type: ignore[method-assign]

    async def rodar():
        ouvido = asyncio.create_task(supervisor._ouvir_o_barramento())
        de_fora.send(b"add@/devices/usb3/3-1/3-1:1.0\0ACTION=add\0SUBSYSTEM=usb\0"
                     b"DEVTYPE=usb_interface\0")
        de_fora.send(b"add@/devices/usb3/3-1/3-1.3\0ACTION=add\0SUBSYSTEM=usb\0"
                     b"DEVTYPE=usb_device\0")
        for _ in range(100):
            if acordou:
                break
            await asyncio.sleep(0.01)
        ouvido.cancel()
        await asyncio.gather(ouvido, return_exceptions=True)

    do_kernel.setblocking(False)
    asyncio.run(rodar())
    de_fora.close()
    assert acordou == ["vigia"]


AUTO_E15 = "Automático"


CX = "conexoes"


OPCOES_E15: list[dict[str, Any]] = [
    {"id": "ligada", "rotulo": "Ligada", "tipo": "ligado", "padrao": True},
    {"id": "usar_o_celular", "rotulo": "Celular", "tipo": "ligado",
     "padrao": False},
    {"id": "usar_o_radio", "rotulo": "Bluetooth", "tipo": "ligado",
     "padrao": True},
    {"id": "radio", "rotulo": "Adaptador", "tipo": "escolha", "escolhas": [AUTO_E15],
     "padrao": AUTO_E15, "grupo": "Ligação"},
    {"id": "volume", "rotulo": "Volume", "tipo": "deslizante",
     "minimo": 0, "maximo": 10, "passo": 1, "padrao": 5},
]


LIGAS: dict[str, Any] = {"celular": {"liga": "usar_o_celular"},
                         "bluetooth": {"liga": "usar_o_radio", "escolha": "radio"}}


ESTADO_VIVO: dict[str, Any] = {"ligado": True, "serie": 1, "conexoes": [
    {"id": "celular", "tipo": "Celular", "transporte": "rede", "estado": "desligado",
     "motivo": "Pelo app do celular"},
    {"id": "bluetooth", "tipo": "Bluetooth", "transporte": "bluetooth", "estado": "ligado",
     "escolhas": [AUTO_E15, "Pendrive preto", "Pendrive azul"], "escolha": AUTO_E15},
    {"id": "jogo", "tipo": "Game Mode", "transporte": "rede", "estado": "desligado"},
]}


def _pecas_e15(**troca):
    return {"opcoes": copy.deepcopy(OPCOES_E15), "agora": [CX], "chave": "ligada",
            CX: copy.deepcopy(LIGAS), **troca}


def _declarado(**troca):
    return _manifesto_e4(**_pecas_e15(**troca))


def test_o_manifesto_aceita_o_conexoes():
    m = Manifesto.model_validate(_declarado())
    assert {c: (x.liga, x.escolha) for c, x in m.conexoes.items()} == {
        "celular": ("usar_o_celular", None), "bluetooth": ("usar_o_radio", "radio")}


@pytest.mark.parametrize(("troca", "frase"), [
    ({"agora": ["nivel"]}, f"`{CX}` pede o pedaço `{CX}` em `agora`"),
    ({CX: {"Celular!": {"liga": "usar_o_celular"}}}, "fora da forma de chave"),
    ({CX: {"celular": {"liga": "sumiu"}}}, "liga 'sumiu', que não é uma opção ligado"),
    ({CX: {"celular": {"liga": "volume"}}}, "liga 'volume', que não é uma opção ligado"),
    ({CX: {"celular": {"liga": "ligada"}}}, "liga 'ligada', que não é uma opção ligado"),
    ({CX: {"bluetooth": {"liga": "usar_o_radio", "escolha": "volume"}}},
     "escolhe 'volume', que não é uma opção escolha"),
], ids=["sem-o-pedaco", "id-fora-da-forma", "liga-que-nao-existe", "liga-de-outro-tipo",
        "liga-a-chave", "escolha-de-outro-tipo"])
def test_o_manifesto_recusa(troca, frase):
    with pytest.raises(ValidationError, match=re.escape(frase)):
        Manifesto.model_validate(_declarado(**troca))


def test_o_estado_leva_as_escolhas_da_conexao_e_recusa_a_escolha_de_fora():
    from hefesto_dualsense4unix.mods import porta

    linha = porta._conexao_do_estado(ESTADO_VIVO["conexoes"][1])
    assert linha["escolhas"] == [AUTO_E15, "Pendrive preto", "Pendrive azul"]
    assert linha["escolha"] == AUTO_E15
    assert "escolhas" not in porta._conexao_do_estado(ESTADO_VIVO["conexoes"][0])
    fora = {**ESTADO_VIVO["conexoes"][1], "escolha": "Outro"}
    with pytest.raises(porta.RecusaError, match="uma das escolhas publicadas"):
        porta._conexao_do_estado(fora)


def _linhas(html):
    return {v: c for c, v in re.findall(
        r'<div class="(cx-linha[^"]*)"[^>]*data-gesto="guardar-opcao-da-modificacao" '
        r'data-v="toque:([^"]+)"', html)}


def _escolhas(html):
    return {v: "marcada" in c for c, v in re.findall(
        r'<button class="(cx-escolha[^"]*)"[^>]*data-v="toque:radio:([^"]+)"', html)}


def _clicar(a07, ctx, ponte, opcao, **mais):
    carga = a07.guardar_opcao_da_modificacao(
        ctx, {"v": f"toque:{opcao}", "evento": "click", "tipo": "div", **mais}, ponte)
    return janela_pintada(carga["blocos"]) if carga else ""


def test_a_coluna_se_chama_conexao_e_cada_linha_declarada_tem_o_gesto(janela, ctx):
    _a07, instalar, abrir = janela
    instalar(**_pecas_e15())
    html = janela_pintada(abrir(_PonteE4(ESTADO_VIVO))["blocos"])
    assert '<span class="pc-sub">Conexão</span>' in html
    assert (_linhas(html) == {"usar_o_celular": "cx-linha cx-liga",
                             "usar_o_radio": "cx-linha cx-liga marcada"})
    assert "Game Mode" in html and 'data-v="toque:jogo"' not in html
    assert _escolhas(html) == {AUTO_E15: True, "Pendrive preto": False, "Pendrive azul": False}


def test_o_clique_na_linha_grava_a_opcao_declarada(janela, ctx, lar):
    from hefesto_dualsense4unix.mods import opcoes

    a07, instalar, abrir = janela
    instalar(**_pecas_e15())
    ponte = _PonteE4(ESTADO_VIVO)
    abrir(ponte)
    depois = _clicar(a07, ctx, ponte, "usar_o_celular")
    assert _linhas(depois)["usar_o_celular"].endswith("marcada")
    _clicar(a07, ctx, ponte, "usar_o_radio")
    guardados = opcoes.ler(manifesto_instalado("toque", lugares=lar), lar)
    assert guardados["usar_o_celular"] is True and guardados["usar_o_radio"] is False
    a07._MEXIDA.limpar()
    reaberta = janela_pintada(abrir(ponte)["blocos"])
    assert _linhas(reaberta) == {"usar_o_celular": "cx-linha cx-liga marcada",
                                 "usar_o_radio": "cx-linha cx-liga"}
    assert not _escolhas(reaberta)


def test_o_adaptador_se_escolhe_pelo_nome_no_clique(janela, ctx, lar):
    from hefesto_dualsense4unix.mods import opcoes

    a07, instalar, abrir = janela
    instalar(**_pecas_e15())
    ponte = _PonteE4(ESTADO_VIVO)
    abrir(ponte)
    assert _clicar(a07, ctx, ponte, "radio", tipo="select") == ""
    html = _clicar(a07, ctx, ponte, "radio:Pendrive azul", tipo="button")
    assert _escolhas(html) == {AUTO_E15: False, "Pendrive preto": False, "Pendrive azul": True}
    m = manifesto_instalado("toque", lugares=lar)
    assert opcoes.ler(m, lar)["radio"] == "Pendrive azul"
    caixa = re.search(r'<select[^>]*data-v="toque:radio".*?</select>', html, re.S)
    assert caixa
    assert (re.findall(r"<option[^>]*>([^<]+)</option>", caixa.group(0)) == [
        AUTO_E15, "Pendrive preto", "Pendrive azul"])


def test_o_nome_de_conexao_vale_so_na_escolha_declarada():
    from hefesto_dualsense4unix.mods import opcoes

    m = Manifesto.model_validate(_declarado())
    radio = next(o for o in m.opcoes if o.id == "radio")
    assert opcoes.escolha_de_conexao(m, radio)
    assert opcoes.aceitas_de(m, radio, {}, "Pendrive azul") == ("Pendrive azul",)
    assert opcoes.aceitas_de(m, radio, {}, "x" * 41) == ()
    assert opcoes.aceitas_de(m, radio, {}, "linha\nquebrada") == ()
    sem = Manifesto.model_validate(_declarado(conexoes={"celular": {"liga": "usar_o_celular"}}))
    assert not opcoes.escolha_de_conexao(sem, next(o for o in sem.opcoes if o.id == "radio"))


MESA = ("aa:bb:cc:00:00:91", "aa:bb:cc:00:00:92", "02:fe:00:00:00:93", "02:fe:00:00:00:94")


EXT = "duas"


PERMISSOES = ["escrever:haptica", "escrever:corpo", "escrever:vibracao", "escrever:mira",
              "ler:acessorios.gesto", "ler:bateria"]


class _RelogioE16:
    def __init__(self):
        self.t = 10.0

    def __call__(self):
        return self.t


@pytest.fixture
def _limpo(monkeypatch):
    monkeypatch.setattr(tv, "_MODO_DA_ABA_DITO", {
        u: {"uniq": u, "jogador": i, "secoes": {"controles": tv.PREFIXO_DA_EXTENSAO + EXT}}
        for i, u in enumerate(MESA, 1)})
    politica.ESCALA_DA_VIBRACAO.soltar()
    PESO_DA_MIRA.soltar()
    PESO_DA_MIRA.religar_de(EXT)
    yield
    politica.ESCALA_DA_VIBRACAO.soltar()
    PESO_DA_MIRA.soltar()
    PESO_DA_MIRA.religar_de(EXT)


def _retrato(porta, fonte, uniq, gestos):
    publicados = []
    while not gestos.empty():
        publicados.append(gestos.get_nowait().get("ligado"))
    return {
        "gestos": publicados,
        "registrado": (tv.PREFIXO_DA_EXTENSAO + EXT, "pulso") in fonte.padroes,
        "corpo": fonte.corpo.de(uniq) is not None,
        "escala": politica.ESCALA_DA_VIBRACAO.de(uniq),
        "mira_desligada": PESO_DA_MIRA.desligado(uniq),
        "estado": (porta.ultimo_estado_de(EXT) or {}).get("ligado") is True,
        "assinantes": porta.bus.subscriber_count(EventTopic.BATTERY_CHANGE),
    }


async def _esperar(condicao, segundos=3.0):
    prazo = asyncio.get_running_loop().time() + segundos
    while not condicao() and asyncio.get_running_loop().time() < prazo:
        await asyncio.sleep(0.02)


def _corrida(uniq):
    async def corrida():
        with tempfile.TemporaryDirectory(prefix="cu") as pasta:
            caminho = Path(pasta) / "m.sock"
            fonte = tv.FonteDeFora(tv.Teto(), modo_de=lambda _u: tv.MODO_XBOX,
                                   relogio=_RelogioE16())

            async def escritor(_m, _p):
                return {"status": "ok"}

            bus = EventBus()
            bus.bind_loop(asyncio.get_running_loop())
            gestos = bus.subscribe(EventTopic.ACESSORIOS_ESTADO)
            porta = Porta(caminho, bus, escritor=escritor,
                          o_jogo_escreve=lambda _u, _c: False, uniq_do_posto=lambda: MESA[0],
                          arbitro=lambda: fonte, apelidos=ApelidosQueLembram())
            await porta.iniciar()
            porta.registrar("ficha", EXT, os.getpid(), PERMISSOES)
            a, b = _Cliente(caminho), _Cliente(caminho)
            r = {}
            try:
                for cliente in (a, b):
                    ola = await asyncio.to_thread(cliente.pedir, "mod.ola", {"ficha": "ficha"})
                    assert "result" in ola
                pedidos = [
                    await asyncio.to_thread(a.pedir, "haptica.registrar", {"id": "pulso", **PULSO}),
                    await asyncio.to_thread(a.pedir, "corpo.ligar", {
                        "uniq": uniq, "som_no_corpo": 0.6, "ate_ms": 5000}),
                    await asyncio.to_thread(a.pedir, "vibracao.escala", {
                        "uniq": uniq, "escala": 0.5}),
                    await asyncio.to_thread(a.pedir, "mira.ligada", {
                        "uniq": uniq, "ligada": False}),
                    await asyncio.to_thread(b.pedir, "acessorios.estado", {"ligado": True}),
                    await asyncio.to_thread(b.pedir, "eventos.assinar", {"topicos": ["bateria"]}),
                ]
                assert all("result" in p for p in pedidos)
                r["antes"] = _retrato(porta, fonte, uniq, gestos)
                b.fechar()
                await _esperar(lambda: len(porta._conexoes) == 1)
                r["b_fechou"] = _retrato(porta, fonte, uniq, gestos)
                r["tocar"] = await asyncio.to_thread(a.pedir, "haptica.tocar", {
                    "uniq": uniq, "id": "pulso", "forca": 1.0, "lado": "esquerdo",
                    "ate_ms": 1000})
                a.fechar()
                await _esperar(lambda: not porta._conexoes)
                r["a_fechou"] = _retrato(porta, fonte, uniq, gestos)
            finally:
                a.fechar()
                b.fechar()
                await porta.parar()
            return r

    return asyncio.run(corrida())


@pytest.mark.usefixtures("_limpo")
@pytest.mark.parametrize("uniq", MESA)
def test_a_conexao_auxiliar_que_fecha_nao_leva_o_que_a_extensao_pediu(uniq):
    r = _corrida(uniq)
    assert r["antes"] == {"gestos": [True], "registrado": True, "corpo": True, "escala": 0.5,
                          "mira_desligada": True, "estado": True, "assinantes": 1}
    assert r["b_fechou"]["registrado"]
    assert r["b_fechou"]["corpo"]
    assert r["b_fechou"]["escala"] == 0.5
    assert r["b_fechou"]["mira_desligada"]
    assert r["b_fechou"]["estado"]
    assert r["b_fechou"]["gestos"] == []
    assert r["b_fechou"]["assinantes"] == 0
    assert "result" in r["tocar"]


@pytest.mark.usefixtures("_limpo")
@pytest.mark.parametrize("uniq", MESA[:1])
def test_a_ultima_conexao_que_fecha_leva_tudo(uniq):
    r = _corrida(uniq)
    assert r["a_fechou"]["gestos"] == [False]
    assert r["a_fechou"]["registrado"] is False
    assert r["a_fechou"]["corpo"] is False
    assert r["a_fechou"]["escala"] == 1.0
    assert r["a_fechou"]["mira_desligada"] is False
    assert r["a_fechou"]["estado"] is False


NOVA_E17, ANTIGA_E17 = "pintura-nova", "pintura-velha"


def _git_e17(raiz, *args):
    ambiente = {
        "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@exemplo.invalid",
        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@exemplo.invalid",
        "PATH": os.environ["PATH"], "HOME": str(raiz),
    }
    subprocess.run(["git", *args], cwd=raiz, env=ambiente, check=True, capture_output=True)


def _repo(raiz, mod_id, **extra):
    pasta = raiz / "repos" / mod_id
    pasta.mkdir(parents=True)
    manifesto = {
        "id": mod_id, "nome": mod_id.replace("-", " ").capitalize(),
        "versao": "1.0.0",
        "api": ">=2,<3", "licenca": "MIT", "tipos": ["tema"], "tema": {},
        "permissoes": ["tema"], "descricao": "Muda um detalhe.",
        "opcoes": [], **extra,
    }
    (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto), encoding="utf-8")
    _git_e17(pasta, "init", "-q")
    _git_e17(pasta, "add", "hefesto-mod.json")
    _git_e17(pasta, "commit", "-q", "-m", "um")
    return f"file://{pasta}"


def _lista(raiz, *itens):
    arquivo = raiz / "lista.json"
    corpo = {"formato": 1, "extensoes": list(itens)}
    arquivo.write_text(json.dumps(corpo), encoding="utf-8")
    return arquivo


@pytest.fixture
def lg_e17(tmp_path, monkeypatch):
    lugares = Lugares(codigo=tmp_path / "codigo",
                      dados=tmp_path / "dados",
                      registro=tmp_path / "config" / "mods.json",
                      estado=tmp_path / "run" / "mods-estado.json")
    monkeypatch.setattr(Lugares, "do_xdg", classmethod(lambda cls: lugares))
    return lugares


def test_a_lista_do_pacote_se_le_e_aponta_para_o_time():
    lista = fabrica.ler()
    assert lista
    for item in lista:
        assert item.endereco.startswith("https://github.com/Hefesto-Team/")
        assert item.endereco not in item.enderecos_antigos


def test_a_que_falta_chega_instalada_e_ligada(lg_e17, tmp_path):
    endereco = _repo(tmp_path, NOVA_E17)
    feitos = fabrica.trazer(lugares=lg_e17, arquivo=_lista(tmp_path, {"id": NOVA_E17,
                                                                  "endereco": endereco}))
    assert [(f.id, f.o_que) for f in feitos] == [(NOVA_E17, "ligada")]
    entrada = ler_registro(lg_e17.registro)[NOVA_E17]
    assert entrada.ligada and entrada.endereco == endereco and entrada.origem != "local"


def test_a_que_quem_usa_desligou_fica_desligada(lg_e17, tmp_path):
    lista = _lista(tmp_path, {"id": NOVA_E17, "endereco": _repo(tmp_path, NOVA_E17)})
    fabrica.trazer(lugares=lg_e17, arquivo=lista)
    instalador.desligar(NOVA_E17, lugares=lg_e17)
    assert [f.o_que for f in fabrica.trazer(lugares=lg_e17, arquivo=lista)] == ["ja_estava"]
    assert not ler_registro(lg_e17.registro)[NOVA_E17].ligada


def test_o_endereco_antigo_passa_a_ser_o_novo(lg_e17, tmp_path):
    endereco = _repo(tmp_path, NOVA_E17)
    antigo = "https://github.com/Hefesto-Team/pintura-de-antes"
    fabrica.trazer(lugares=lg_e17, arquivo=_lista(tmp_path, {"id": NOVA_E17, "endereco": endereco}))
    registro = ler_registro(lg_e17.registro)
    registro[NOVA_E17].endereco = antigo + ".git"
    gravar_registro(lg_e17.registro, registro)
    lista = _lista(tmp_path, {"id": NOVA_E17, "endereco": endereco, "enderecos_antigos": [antigo]})
    assert [f.o_que for f in fabrica.trazer(lugares=lg_e17, arquivo=lista)] == ["endereco_novo"]
    entrada = ler_registro(lg_e17.registro)[NOVA_E17]
    assert entrada.endereco == endereco and entrada.ligada
    assert [f.o_que for f in fabrica.trazer(lugares=lg_e17, arquivo=lista)] == ["ja_estava"]


def test_a_que_veio_de_uma_pasta_fica_como_esta(lg_e17, tmp_path):
    pasta = Path(_repo(tmp_path, NOVA_E17).removeprefix("file://"))
    instalador.instalar(str(pasta), lugares=lg_e17)
    lista = _lista(tmp_path, {"id": NOVA_E17, "endereco": "https://exemplo.invalid/x",
                              "enderecos_antigos": [str(pasta)]})
    assert [f.o_que for f in fabrica.trazer(lugares=lg_e17, arquivo=lista)] == ["ja_estava"]
    assert ler_registro(lg_e17.registro)[NOVA_E17].endereco == str(pasta.resolve())


def test_o_aviso_nunca_se_aceita_por_quem_usa(lg_e17, tmp_path):
    endereco = _repo(tmp_path, NOVA_E17, aviso="Troca as cores.")
    feitos = fabrica.trazer(lugares=lg_e17, arquivo=_lista(tmp_path, {"id": NOVA_E17,
                                                                  "endereco": endereco}))
    assert feitos[0].o_que == "instalada" and "Troca as cores." in feitos[0].frase
    assert not ler_registro(lg_e17.registro)[NOVA_E17].ligada


def test_a_que_substitui_manda_a_antiga_embora(lg_e17, tmp_path):
    antiga = instalador.instalar(_repo(tmp_path, ANTIGA_E17), lugares=lg_e17)
    instalador.ligar(ANTIGA_E17, permissoes_vistas=antiga.manifesto.permissoes, lugares=lg_e17)
    endereco = _repo(tmp_path, NOVA_E17, substitui=[ANTIGA_E17])
    feitos = fabrica.trazer(lugares=lg_e17, arquivo=_lista(tmp_path, {"id": NOVA_E17,
                                                                  "endereco": endereco}))
    registro = ler_registro(lg_e17.registro)
    assert ANTIGA_E17 not in registro and registro[NOVA_E17].ligada
    assert [f.o_que for f in feitos] == ["ligada"]


def test_a_que_quem_usa_removeu_nao_volta(lg_e17, tmp_path):
    lista = _lista(tmp_path, {"id": NOVA_E17, "endereco": _repo(tmp_path, NOVA_E17)})
    fabrica.trazer(lugares=lg_e17, arquivo=lista)
    instalador.remover(NOVA_E17, lugares=lg_e17)
    feitos = fabrica.trazer(lugares=lg_e17, arquivo=lista)
    assert [(f.o_que, f.frase) for f in feitos] == [("removida", fabrica.frase_da_removida(NOVA_E17))]
    assert NOVA_E17 not in ler_registro(lg_e17.registro)


def test_a_que_nao_chegou_tenta_de_novo_no_install(lg_e17, tmp_path):
    endereco = f"file://{tmp_path}/repos/{NOVA_E17}"
    lista = _lista(tmp_path, {"id": NOVA_E17, "endereco": endereco})
    assert [f.o_que for f in fabrica.trazer(lugares=lg_e17, arquivo=lista)] == ["recusada"]
    _repo(tmp_path, NOVA_E17)
    assert [f.o_que for f in fabrica.trazer(lugares=lg_e17, arquivo=lista)] == ["ligada"]


def test_a_que_falha_nao_segura_as_outras_e_a_cli_sai_com_erro(lg_e17, tmp_path, monkeypatch):
    lista = _lista(tmp_path, {"id": ANTIGA_E17, "endereco": f"file://{tmp_path}/nao-existe"},
                   {"id": NOVA_E17, "endereco": _repo(tmp_path, NOVA_E17)})
    monkeypatch.setattr(fabrica, "ARQUIVO", lista)
    monkeypatch.setattr(fabrica.trazer, "__kwdefaults__",
                        {**(fabrica.trazer.__kwdefaults__ or {}), "arquivo": lista})
    saiu = CliRunner().invoke(cmd_mod.app, ["de-fabrica"])
    assert saiu.exit_code == 1, saiu.output
    assert f"{ANTIGA_E17}: recusada" in saiu.output and f"{NOVA_E17}: ligada" in saiu.output
    assert ler_registro(lg_e17.registro)[NOVA_E17].ligada


ANTIGA_E18 = "ponte-velha"


NOVA_E18 = "ponte-unica"


def _opcao_e18(opcao_id, tipo, valor, **mais):
    return {"id": opcao_id, "rotulo": opcao_id, "tipo": tipo, "padrao": valor, **mais}


OPCOES_DA_ANTIGA = [
    _opcao_e18("porta", "numero", 20010),
    _opcao_e18("modo", "escolha", "a", escolhas=["a", "b"]),
    _opcao_e18("so_na_antiga", "ligado", False),
]


OPCOES_DA_NOVA = [
    _opcao_e18("porta", "numero", 20010),
    _opcao_e18("modo", "escolha", "a", escolhas=["a", "c"]),
    _opcao_e18("so_na_nova", "ligado", True),
]


def _lugares(raiz):
    return Lugares(codigo=raiz / "codigo", dados=raiz / "dados",
                   registro=raiz / "mods.json", estado=raiz / "estado.json")


def _pasta_e18(raiz, mod_id, *, versao="1.0.0",
           permissoes=("ler:estado",),
           opcoes_=None,
           substitui=(), leva_dados=()):
    pasta = raiz / "fontes" / mod_id
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "mod.py").write_text("import time\nwhile True:\n    time.sleep(1)\n", encoding="utf-8")
    manifesto = {
        "id": mod_id, "nome": f"Extensão {mod_id}", "versao": versao,
        "api": ">=2,<3", "licenca": "MIT", "tipos": ["processo"],
        "processo": {"executar": ["python3", "mod.py"]},
        "permissoes": list(permissoes),
        "opcoes": opcoes_ or [],
    }
    if substitui:
        manifesto["substitui"] = list(substitui)
    if leva_dados:
        manifesto["leva_dados"] = list(leva_dados)
    (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto), encoding="utf-8")
    return pasta


def _instalar_ligada_e18(lg_e18, pasta):
    resultado = instalador.instalar(str(pasta), lugares=lg_e18)
    instalador.ligar(resultado.entrada.id, permissoes_vistas=resultado.manifesto.permissoes,
                     lugares=lg_e18)


def _escolher_e18(lg_e18, mod_id, **valores):
    manifesto = instalador.manifesto_instalado(mod_id, lugares=lg_e18)
    for opcao_id, valor in valores.items():
        opcoes.guardar(manifesto, opcao_id, valor, lg_e18)


def _guardado(lg_e18, mod_id):
    arquivo = opcoes.caminho(mod_id, lg_e18)
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}


@pytest.fixture
def lg_e18(tmp_path):
    return _lugares(tmp_path)


@pytest.fixture
def antiga_com_escolhas(lg_e18, tmp_path):
    _instalar_ligada_e18(lg_e18, _pasta_e18(tmp_path, ANTIGA_E18, opcoes_=OPCOES_DA_ANTIGA))
    _escolher_e18(lg_e18, ANTIGA_E18, porta=21000, modo="b", so_na_antiga=True)


def _nova_que_ja_estava(lg_e18, tmp_path, *, ligada):
    _instalar_ligada_e18(lg_e18, _pasta_e18(tmp_path, NOVA_E18, opcoes_=OPCOES_DA_NOVA))
    if not ligada:
        instalador.desligar(NOVA_E18, lugares=lg_e18)


def _publicar_a_nova(tmp_path, **mais):
    mais.setdefault("opcoes_", OPCOES_DA_NOVA)
    return _pasta_e18(tmp_path, NOVA_E18, versao="2.0.0", substitui=(ANTIGA_E18,), **mais)


def test_a_escolha_que_a_nova_aceita_passa_e_a_que_nao_aceita_fica_no_padrao(
        lg_e18, tmp_path, antiga_com_escolhas):
    _nova_que_ja_estava(lg_e18, tmp_path, ligada=False)
    instalador.instalar(str(_publicar_a_nova(tmp_path)), lugares=lg_e18)
    nova = instalador.manifesto_instalado(NOVA_E18, lugares=lg_e18)
    valores = opcoes.ler(nova, lg_e18)
    assert valores["porta"] == 21000
    assert valores["modo"] == "a"
    assert valores["so_na_nova"] is True
    assert "so_na_antiga" not in _guardado(lg_e18, NOVA_E18)
    assert "modo" not in _guardado(lg_e18, NOVA_E18)


def test_a_escolha_que_o_usuario_ja_fez_na_nova_vale_mais_que_a_da_antiga(
        lg_e18, tmp_path, antiga_com_escolhas):
    _nova_que_ja_estava(lg_e18, tmp_path, ligada=False)
    _escolher_e18(lg_e18, NOVA_E18, porta=22000)
    instalador.instalar(str(_publicar_a_nova(tmp_path)), lugares=lg_e18)
    nova = instalador.manifesto_instalado(NOVA_E18, lugares=lg_e18)
    assert opcoes.ler(nova, lg_e18)["porta"] == 22000


def test_o_padrao_gravado_na_nova_nao_tapa_a_escolha_da_antiga(
        lg_e18, tmp_path, antiga_com_escolhas):
    _nova_que_ja_estava(lg_e18, tmp_path, ligada=False)
    _escolher_e18(lg_e18, NOVA_E18, modo="c")
    assert _guardado(lg_e18, NOVA_E18)["porta"] == 20010
    instalador.instalar(str(_publicar_a_nova(tmp_path)), lugares=lg_e18)
    nova = instalador.manifesto_instalado(NOVA_E18, lugares=lg_e18)
    valores = opcoes.ler(nova, lg_e18)
    assert valores["porta"] == 21000
    assert valores["modo"] == "c"


def test_a_instalacao_nova_sem_a_antiga_instalada_segue_sem_erro(lg_e18, tmp_path):
    resultado = instalador.instalar(str(_publicar_a_nova(tmp_path)), lugares=lg_e18)
    assert resultado.entrada.id == NOVA_E18
    assert resultado.substituidas == []
    assert _guardado(lg_e18, NOVA_E18) == {}


def test_a_antiga_sai_com_codigo_dados_e_registro(lg_e18, tmp_path, antiga_com_escolhas):
    assert (lg_e18.codigo / ANTIGA_E18).is_dir() and (lg_e18.dados / ANTIGA_E18).is_dir()
    resultado = instalador.instalar(str(_publicar_a_nova(tmp_path)), lugares=lg_e18)
    assert resultado.substituidas == [ANTIGA_E18]
    assert not (lg_e18.codigo / ANTIGA_E18).exists()
    assert not (lg_e18.dados / ANTIGA_E18).exists()
    assert ANTIGA_E18 not in instalador.ler_registro(lg_e18.registro)
    assert instalador.conferir_remocao(ANTIGA_E18, lugares=lg_e18) == []
    assert NOVA_E18 in instalador.ler_registro(lg_e18.registro)


def test_a_antiga_que_nao_para_segura_a_troca_inteira(
        lg_e18, tmp_path, antiga_com_escolhas,
        monkeypatch):
    original = instalador.esperar_parar
    monkeypatch.setattr(instalador, "esperar_parar",
                        lambda mod_id, **k: False if mod_id == ANTIGA_E18 else original(mod_id, **k))
    with pytest.raises(InstalacaoRecusadaError, match=f"«Extensão {ANTIGA_E18}», .* não parou"):
        instalador.instalar(str(_publicar_a_nova(tmp_path)), lugares=lg_e18)
    registro = instalador.ler_registro(lg_e18.registro)
    assert registro[ANTIGA_E18].ligada
    assert NOVA_E18 not in registro
    assert (lg_e18.codigo / ANTIGA_E18).is_dir()


def test_a_antiga_ligada_liga_a_nova_que_ja_tinha_o_sim(lg_e18, tmp_path, antiga_com_escolhas):
    _nova_que_ja_estava(lg_e18, tmp_path, ligada=False)
    resultado = instalador.instalar(str(_publicar_a_nova(tmp_path)), lugares=lg_e18)
    assert resultado.entrada.ligada
    assert instalador.ler_registro(lg_e18.registro)[NOVA_E18].ligada


def test_a_antiga_desligada_nao_liga_a_nova(lg_e18, tmp_path, antiga_com_escolhas):
    instalador.desligar(ANTIGA_E18, lugares=lg_e18)
    _nova_que_ja_estava(lg_e18, tmp_path, ligada=False)
    instalador.instalar(str(_publicar_a_nova(tmp_path)), lugares=lg_e18)
    assert not instalador.ler_registro(lg_e18.registro)[NOVA_E18].ligada


def test_a_antiga_desligada_nao_desliga_a_nova_que_o_usuario_ja_usava(
        lg_e18, tmp_path, antiga_com_escolhas):
    instalador.desligar(ANTIGA_E18, lugares=lg_e18)
    _nova_que_ja_estava(lg_e18, tmp_path, ligada=True)
    instalador.instalar(str(_publicar_a_nova(tmp_path)), lugares=lg_e18)
    assert instalador.ler_registro(lg_e18.registro)[NOVA_E18].ligada


def test_a_permissao_nova_continua_pedindo_o_sim(lg_e18, tmp_path, antiga_com_escolhas):
    _nova_que_ja_estava(lg_e18, tmp_path, ligada=False)
    resultado = instalador.instalar(
        str(_publicar_a_nova(tmp_path, permissoes=("ler:estado", "ler:botoes"))), lugares=lg_e18)
    nova = instalador.ler_registro(lg_e18.registro)[NOVA_E18]
    assert resultado.permissoes_novas == ["ler:botoes"]
    assert nova.permissoes_aceitas == ["ler:estado"]
    assert not nova.ligada
    nova_manifesto = instalador.manifesto_instalado(NOVA_E18, lugares=lg_e18)
    assert opcoes.ler(nova_manifesto, lg_e18)["porta"] == 21000
    assert ANTIGA_E18 not in instalador.ler_registro(lg_e18.registro)


def test_a_atualizacao_sozinha_nao_leva_embora_a_extensao_de_ninguem(
        lg_e18, tmp_path, antiga_com_escolhas):
    _nova_que_ja_estava(lg_e18, tmp_path, ligada=False)
    resultado = instalador.instalar(str(_publicar_a_nova(tmp_path)), lugares=lg_e18, sozinha=True)
    assert resultado.trocou is False
    assert (lg_e18.codigo / ANTIGA_E18).is_dir()
    nova = instalador.ler_registro(lg_e18.registro)[NOVA_E18]
    assert nova.versao_esperando == "2.0.0"
    assert nova.motivo_da_espera == f"A versão 2.0.0 toma o lugar de «Extensão {ANTIGA_E18}»."


def test_a_atualizacao_sozinha_que_traz_outro_id_espera_o_atualizar_na_linha_da_antiga(
        lg_e18, tmp_path, antiga_com_escolhas):
    _dados_da_antiga(lg_e18)
    resultado = instalador.instalar(str(_publicar_a_nova(tmp_path, leva_dados=DECLARADOS)),
                                    lugares=lg_e18, sozinha=True)
    registro = instalador.ler_registro(lg_e18.registro)
    assert resultado.trocou is False
    assert NOVA_E18 not in registro and not (lg_e18.codigo / NOVA_E18).exists()
    assert not (lg_e18.dados / NOVA_E18).exists()
    antiga = registro[ANTIGA_E18]
    assert antiga.ligada and (lg_e18.dados / ANTIGA_E18 / "tetos.json").is_file()
    assert antiga.versao_esperando == "2.0.0"
    assert antiga.motivo_da_espera == f"A versão 2.0.0 toma o lugar de «Extensão {ANTIGA_E18}»."
    instalador.instalar(str(_publicar_a_nova(tmp_path, leva_dados=DECLARADOS)), lugares=lg_e18)
    registro = instalador.ler_registro(lg_e18.registro)
    assert ANTIGA_E18 not in registro and NOVA_E18 in registro
    assert (lg_e18.dados / NOVA_E18 / "tetos.json").is_file()


def _dados_da_antiga(lg_e18):
    pasta = lg_e18.dados / ANTIGA_E18
    (pasta / "cert").mkdir(parents=True)
    (pasta / "engine").mkdir()
    (pasta / "tetos.json").write_text('{"a": 0.5}', encoding="utf-8")
    (pasta / "cert" / "chave.pem").write_text("chave", encoding="utf-8")
    (pasta / "engine" / "programa").write_text("#!/bin/sh\n", encoding="utf-8")
    (pasta / "engine" / "programa").chmod(0o755)
    (pasta / "so-da-antiga.json").write_text("{}", encoding="utf-8")
    (pasta / "link.json").symlink_to(pasta / "tetos.json")


DECLARADOS = ("tetos.json", "cert", "engine", "link.json", "ausente.json")


def test_os_dados_que_a_nova_declara_passam_e_o_que_nao_e_declarado_fica_para_tras(
        lg_e18, tmp_path, antiga_com_escolhas):
    _dados_da_antiga(lg_e18)
    instalador.instalar(str(_publicar_a_nova(tmp_path, leva_dados=DECLARADOS)), lugares=lg_e18)
    nova = lg_e18.dados / NOVA_E18
    assert (nova / "tetos.json").read_text(encoding="utf-8") == '{"a": 0.5}'
    assert (nova / "cert" / "chave.pem").read_text(encoding="utf-8") == "chave"
    assert (nova / "engine" / "programa").stat().st_mode & 0o777 == 0o700
    assert (nova / "tetos.json").stat().st_mode & 0o777 == 0o600
    assert (nova / "cert").stat().st_mode & 0o777 == 0o700
    assert not (nova / "so-da-antiga.json").exists()
    assert not os.path.lexists(nova / "link.json")
    assert not os.path.lexists(nova / "ausente.json")
    assert sorted(p.name for p in nova.iterdir() if p.name.startswith(".")) == []
    assert not (lg_e18.dados / ANTIGA_E18).exists()
    assert opcoes.ler(instalador.manifesto_instalado(NOVA_E18, lugares=lg_e18), lg_e18)["porta"] == 21000


def test_o_arquivo_que_a_nova_ja_tem_vale_mais_que_o_da_antiga(
        lg_e18, tmp_path, antiga_com_escolhas):
    _dados_da_antiga(lg_e18)
    (lg_e18.dados / NOVA_E18).mkdir(parents=True)
    (lg_e18.dados / NOVA_E18 / "tetos.json").write_text('{"b": 0.1}', encoding="utf-8")
    instalador.instalar(str(_publicar_a_nova(tmp_path, leva_dados=DECLARADOS)), lugares=lg_e18)
    assert (lg_e18.dados / NOVA_E18 / "tetos.json").read_text(encoding="utf-8") == '{"b": 0.1}'
    assert (lg_e18.dados / NOVA_E18 / "cert" / "chave.pem").is_file()


def test_a_nova_sem_leva_dados_nao_leva_nada(lg_e18, tmp_path, antiga_com_escolhas):
    _dados_da_antiga(lg_e18)
    instalador.instalar(str(_publicar_a_nova(tmp_path)), lugares=lg_e18)
    assert not (lg_e18.dados / NOVA_E18 / "tetos.json").exists()


def test_a_falha_ao_levar_os_dados_desfaz_e_segura_a_troca(
        lg_e18, tmp_path, antiga_com_escolhas,
        monkeypatch):
    _dados_da_antiga(lg_e18)
    original = instalador._copiar_sem_seguir

    def _falha_na_segunda(origem, destino):
        if destino.name == "cert":
            raise OSError(28, "sem espaço")
        original(origem, destino)

    monkeypatch.setattr(instalador, "_copiar_sem_seguir", _falha_na_segunda)
    with pytest.raises(InstalacaoRecusadaError, match="não passaram: sem espaço"):
        instalador.instalar(str(_publicar_a_nova(tmp_path, leva_dados=DECLARADOS)), lugares=lg_e18)
    assert not (lg_e18.dados / NOVA_E18 / "tetos.json").exists()
    assert (lg_e18.dados / ANTIGA_E18 / "tetos.json").is_file()
    assert (lg_e18.codigo / ANTIGA_E18).is_dir()
    assert ANTIGA_E18 in instalador.ler_registro(lg_e18.registro)
    assert NOVA_E18 not in instalador.ler_registro(lg_e18.registro)
    assert instalador.ler_registro(lg_e18.registro)[ANTIGA_E18].ligada
    assert not (lg_e18.codigo / NOVA_E18).exists()


def test_o_arquivo_grande_demais_nao_passa_calado(
        lg_e18, tmp_path, antiga_com_escolhas,
        monkeypatch):
    _dados_da_antiga(lg_e18)
    monkeypatch.setattr(instalador, "TETO_DE_UM_ARQUIVO_LEVADO", 4)
    with pytest.raises(InstalacaoRecusadaError, match="grande demais"):
        instalador.instalar(str(_publicar_a_nova(tmp_path, leva_dados=("tetos.json",))),
                            lugares=lg_e18)
    assert (lg_e18.dados / ANTIGA_E18 / "tetos.json").is_file()


def _manifesto_e18(**mais):
    base = {"id": NOVA_E18, "nome": "Nova", "versao": "2.0.0", "api": ">=2,<3",
            "licenca": "MIT", "tipos": ["tema"], "permissoes": ["tema"]}
    return {**base, **mais}


def test_a_regua_aceita_uma_lista_de_ids():
    assert Manifesto.model_validate(_manifesto_e18(substitui=[ANTIGA_E18, "outra-velha"])).substitui == [
        ANTIGA_E18, "outra-velha"]
    assert Manifesto.model_validate(_manifesto_e18()).substitui == []


@pytest.mark.parametrize("substitui, motivo", [
    ([NOVA_E18], "a si mesma"),
    (["Id Torto"], "fora da forma"),
    ([""], "fora da forma"),
    ([ANTIGA_E18, ANTIGA_E18], "repetido"),
    (["steam"], "vem com o Hefesto"),
    (["heroic"], "vem com o Hefesto"),
    (ANTIGA_E18, "list"),
    ([3], "str"),
])
def test_a_regua_recusa_o_que_nao_e_substituir(substitui, motivo):
    with pytest.raises(ValueError, match=motivo):
        Manifesto.model_validate(_manifesto_e18(substitui=substitui))


@pytest.mark.parametrize("leva, motivo", [
    (["../fora"], "não é o nome"),
    (["a/b"], "não é o nome"),
    ([".."], "não é o nome"),
    ([".oculto"], "não é o nome"),
    ([""], "não é o nome"),
    (["a.json", "a.json"], "repetido"),
    ([f"d{n}.json" for n in range(17)], "at most 16"),
    ("tetos.json", "list"),
])
def test_a_regua_recusa_o_que_nao_e_nome_de_dados(leva, motivo):
    with pytest.raises(ValueError, match=motivo):
        Manifesto.model_validate(_manifesto_e18(leva_dados=leva))


def test_a_regua_aceita_nomes_de_dados():
    assert Manifesto.model_validate(_manifesto_e18(leva_dados=["tetos.json", "cert"])).leva_dados == [
        "tetos.json", "cert"]
    assert Manifesto.model_validate(_manifesto_e18()).leva_dados == []


MOD_E19 = "imersao"


DELA = tv.PREFIXO_DA_EXTENSAO + MOD_E19


OUTRA = tv.PREFIXO_DA_EXTENSAO + "outra"


NO_CABO = ("aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02")


NO_RADIO = ("aa:bb:cc:00:00:03", "aa:bb:cc:00:00:04")


P1_E19, P2_E19, P3, P4 = NO_CABO + NO_RADIO


PERFIL = "Jogo"


PERMISSOES_E19 = [
    "escrever:luz", "escrever:vibracao", "escrever:gatilho", "escrever:haptica", "escrever:som",
    "escrever:leds", "escrever:corpo", "escrever:alto_falante", "escrever:mira",
    "escrever:luz_do_mic", "pedir:luz.pulso",
]


ESCREVEM: dict[str, tuple[str, dict[str, Any]]] = {
    "gatilho.set": ("gatilho", {"lado": "direito", "modo": "Feedback", "params": [0, 6]}),
    "luz.set": ("luz", {"rgb": [255, 0, 0], "ate_ms": 2000}),
    "luz.pulso": ("luz.pulso", {"cor": [255, 0, 0]}),
    "leds.set": ("leds", {"mascara": 1, "ate_ms": 100}),
    "luz_do_mic.set": ("luz_do_mic", {"aceso": True, "ate_ms": 100}),
    "vibracao.set": ("vibracao", {"fraco": 10, "forte": 200}),
    "haptica.tocar": ("haptica", {"lado": "direito", "id": "pulso", "forca": 1.0}),
    "som.tocar": ("som", {"som": "bip", "volume": 0.8}),
    "corpo.ligar": ("corpo", {"ate_ms": 1000, "som_no_corpo": 0.5}),
    "alto_falante.ligar": ("alto_falante", {"ate_ms": 1000, "fonte": "tudo"}),
    "mira.peso": ("mira", {"ganho": 0.5, "ate_ms": 500}),
    "mira.ligada": ("mira", {"ligada": False}),
    "vibracao.escala": ("mira", {"escala": 0.5}),
}


SOLTAM: dict[str, dict[str, Any]] = {
    "leds.set": {"mascara": 0, "ate_ms": 100},
    "luz_do_mic.set": {"aceso": None},
    "som.tocar": {"som": "bip", "volume": 0.0},
    "vibracao.set": {"fraco": 0, "forte": 0},
    "haptica.tocar": {"lado": "direito", "id": "pulso", "forca": 0.0},
}


PELO_MODO_DITO = frozenset({"mira.peso", "mira.ligada", "vibracao.escala"})


NAO_ESCREVEM = frozenset({
    "mod.ola", "eventos.assinar", "eventos.desassinar", "eventos.publicar", "tela.ver",
    "tela.parar", "acessorios.estado", "lancador.jogos", "lancador.abrir", "chave.ligar",
    "controles.lista", "arte.controle", "aparelho.abrir", "extensao.resposta",
    "memoria.varrer", "memoria.refinar", "haptica.registrar", "som.registrar",
    "acessivel.ligar",
})


def _perfil(modo, gatilhos_por_controle=None):
    controles = {u: {"triggers": {"modo": m}} for u, m in (gatilhos_por_controle or {}).items()}
    return Profile.model_validate({
        "name": PERFIL, "match": MatchAny(), "controles_modo": modo, "triggers": {"modo": modo},
        "leds": {"modo": modo}, "rumble": {"modo": modo}, "controllers": controles or None})


def _com_pilula(monkeypatch, *ids):
    monkeypatch.setattr(tv, "_COM_PILULA", None)
    monkeypatch.setattr(mf, "extensoes_com_pilula", lambda: frozenset(ids))


class _MesaE19:
    def __init__(self, monkeypatch, com_pilula=True):
        _com_pilula(monkeypatch, *([MOD_E19] if com_pilula else []))
        self.outras = frozenset({"outra"})
        self.escritas: list[tuple[str, dict[str, Any]]] = []
        self.tocou: list[tuple[str, str]] = []
        self.bus = EventBus()
        self.porta: Porta | None = None
        self.daemon = SimpleNamespace(
            bus=self.bus, store=SimpleNamespace(active_profile=PERFIL),
            _mods_supervisor=SimpleNamespace(porta=SimpleNamespace(vivas=self._vivas)))
        self.fonte = tv.FonteDeFora(
            tv.Teto(), modo_de=lambda _u: tv.MODO_DUALSENSE,
            secao_cala=partial(tv.a_secao_cala_a_extensao, daemon=self.daemon),
            tocar_haptica=lambda u, _a, _lado: self._tocar(u, "haptica"),
            motores=lambda u, _f, _g: self._tocar(u, "motores"),
            tocar_som=lambda u, _r: self._tocar(u, "som"),
            relogio=lambda: 0.0)
        monkeypatch.setattr(tv, "_VISTA_LIDA", None)
        monkeypatch.setattr(tv, "_MODO_DA_ABA_DITO", {})
        monkeypatch.setattr(tv, "controles_do_daemon",
                            lambda _d: [SimpleNamespace(uniq=u) for u in (P1_E19, P2_E19, P3, P4)])
        monkeypatch.setattr(vj, "_jogador_de", lambda _d, u: (P1_E19, P2_E19, P3, P4).index(u) + 1)

    def _vivas(self):
        return (self.porta.vivas() if self.porta is not None else frozenset()) | self.outras

    def _tocar(self, uniq, onde):
        self.tocou.append((uniq, onde))
        return True

    def ler(self, perfil):
        tv._VISTA_LIDA = (PERFIL, perfil)
        tv.publicar_o_modo_da_aba(self.daemon, self._vivas())

    def recebeu(self, uniq):
        return (any(p.get("uniq") == uniq for _m, p in self.escritas)
                or any(u == uniq for u, _o in self.tocou)
                or self.fonte.corpo.de(uniq) is not None
                or norm_mac(uniq) in self.fonte.alto_falante.valendo())


def _pela_porta_e19(mesa, roteiro):
    async def corrida():
        with tempfile.TemporaryDirectory(prefix="pp") as pasta:
            caminho = Path(pasta) / "mods.sock"

            async def escritor(metodo, pedido):
                mesa.escritas.append((metodo, pedido))
                return {"status": "ok"}

            def pulsador(uniq, pedido):
                mesa.escritas.append(("luz.pulso", {"uniq": uniq, **pedido}))
                return {"aplicado": True}

            porta = Porta(caminho, mesa.bus, escritor=escritor,
                          o_jogo_escreve=lambda _u, _c: False, uniq_do_posto=lambda: P1_E19,
                          pulsador=pulsador, arbitro=lambda: mesa.fonte,
                          apelidos=ApelidosQueLembram())
            mesa.porta = porta
            await porta.iniciar()
            porta.registrar("ficha", MOD_E19, os.getpid(), PERMISSOES_E19)
            cliente = _ClienteE10(caminho)
            try:
                await asyncio.to_thread(cliente.pedir, "mod.ola", {"ficha": "ficha"})

                async def pedir(metodo, params):
                    return await asyncio.to_thread(cliente.pedir, metodo, params)

                await pedir("haptica.registrar", {"id": "pulso", **PULSO})
                await pedir("som.registrar", {"id": "bip", **PULSO})
                return await roteiro(pedir, porta)
            finally:
                cliente.fechar()
                await porta.parar()

    return asyncio.run(corrida())


def _um(mesa, perfil, metodo):
    async def roteiro(pedir, _porta):
        mesa.ler(perfil)
        resposta = await pedir(metodo, {"uniq": P1_E19, **ESCREVEM[metodo][1]})
        return resposta, mesa.recebeu(P1_E19)

    feito = _pela_porta_e19(mesa, roteiro)
    return feito


def test_todo_metodo_que_escreve_no_controle_tem_secao_e_metodo_novo_sem_ela_reprova():
    ditos = set(porta_mod.METODOS_DA_PORTA)
    assert ditos == set(ESCREVEM) | NAO_ESCREVEM
    canais = {c for c, _s, _t in porta_mod._ESCRITAS.values()} | set(porta_mod._DE_FORA.values())
    canais |= {c for c, _p in ESCREVEM.values()}
    assert canais <= set(tv.SECAO_DO_CANAL)
    assert set(tv.SECAO_DO_CANAL.values()) <= set(tv.SECOES_DO_MODO)
    assert tv.SECAO_DO_CANAL["leds"] == "luz" and tv.SECAO_DO_CANAL["som"] == "controles"


@pytest.mark.parametrize("pilula", [MODO_AUTOMATICO, MODO_PERSONALIZADO, OUTRA])
@pytest.mark.parametrize("metodo", sorted(ESCREVEM))
def test_com_a_pilula_que_nao_e_dela_a_extensao_nao_escreve(monkeypatch, metodo, pilula):
    mesa = _MesaE19(monkeypatch)
    resposta, recebeu = _um(mesa, _perfil(pilula), metodo)
    assert resposta.get("error", {}).get("code") == CODE_NAO_ESCREVEU
    assert ("modo de outra extensão" if pilula == OUTRA else "modo da extensão"
            ) in resposta["error"]["message"]
    assert not recebeu, (mesa.escritas, mesa.tocou)
    if metodo not in PELO_MODO_DITO:
        canal = ESCREVEM[metodo][0]
        assert resposta["error"]["data"] == {
            "canal": canal, "secao": tv.SECAO_DO_CANAL[canal], "modo": pilula, "motivo": "secao"}


@pytest.mark.parametrize("pilula", [MODO_AUTOMATICO, MODO_PERSONALIZADO, OUTRA])
@pytest.mark.parametrize("metodo", sorted(SOLTAM))
def test_com_a_pilula_que_nao_e_dela_nem_o_pedido_de_soltar_chega_ao_controle(
        monkeypatch, metodo, pilula):
    mesa = _MesaE19(monkeypatch)

    async def roteiro(pedir, _porta):
        mesa.ler(_perfil(pilula))
        resposta = await pedir(metodo, {"uniq": P1_E19, **SOLTAM[metodo]})
        return resposta

    resposta = _pela_porta_e19(mesa, roteiro)
    assert resposta.get("error", {}).get("code") == CODE_NAO_ESCREVEU
    assert not mesa.escritas and not mesa.tocou, (mesa.escritas, mesa.tocou)


@pytest.mark.parametrize("metodo", sorted(set(ESCREVEM) - PELO_MODO_DITO))
def test_com_a_pilula_dela_o_mesmo_pedido_passa(monkeypatch, metodo):
    mesa = _MesaE19(monkeypatch)
    resposta, recebeu = _um(mesa, _perfil(DELA), metodo)
    assert "result" in resposta
    assert recebeu, metodo


@pytest.mark.parametrize("modo", [tv.MODO_DUALSENSE, tv.MODO_XBOX, MODO_NAVEGACAO])
@pytest.mark.parametrize("pilula", [MODO_AUTOMATICO, MODO_PERSONALIZADO, OUTRA])
def test_a_extensao_sem_pilula_escreve_em_todo_controle_ate_a_secao_ser_de_outra(
        monkeypatch, pilula, modo):
    mesa = _MesaE19(monkeypatch, com_pilula=False)
    mesa.fonte.modo_de = lambda _u: modo
    mesa.fonte.relogio = partial(next, itertools.count(0.0, 9.0))

    async def roteiro(pedir, _porta):
        mesa.ler(_perfil(MODO_AUTOMATICO, {P2_E19: DELA}))
        mesa.ler(_perfil(pilula))
        return {(m, u): (await pedir(m, {"uniq": u, **ESCREVEM[m][1]}), mesa.recebeu(u))
                for u in (P1_E19, P2_E19, P3, P4) for m in ESCREVEM}

    for (metodo, uniq), (resposta, _r) in (respostas := _pela_porta_e19(mesa, roteiro)).items():
        if pilula != OUTRA:
            assert "result" in resposta, (metodo, uniq, resposta)
            continue
        assert resposta["error"]["code"] == CODE_NAO_ESCREVEU, (metodo, uniq)
        assert resposta["error"]["message"].endswith("está no modo de outra extensão")
    assert len(respostas) == 4 * len(ESCREVEM)
    assert {r for _p, r in respostas.values()} == {pilula != OUTRA}


@pytest.mark.parametrize(("modo", "motivo"), [
    (tv.MODO_DUALSENSE, None), (tv.MODO_XBOX, None), (MODO_NAVEGACAO, None),
    (MODO_STEAM_INPUT, "steam_input"), (tv.MODO_NATIVO, "nativo")])
def test_diante_do_jogo_a_extensao_sem_pilula_nao_escreve(monkeypatch, modo, motivo):
    mesa = _MesaE19(monkeypatch, com_pilula=False)
    mesa.fonte.modo_de = lambda _u: modo
    mesa.fonte.do_jogo = lambda _u, _c, _v: 1.0
    mesa.fonte.jogo_escreve = lambda _u, _c: True

    async def roteiro(pedir, _porta):
        mesa.ler(_perfil(MODO_AUTOMATICO))
        return [await pedir(m, {"uniq": u, **pedido}) for u in (P1_E19, P4) for m, pedido in (
            ("gatilho.set", ESCREVEM["gatilho.set"][1]), ("luz.set", {"rgb": [90, 0, 0]}),
            ("vibracao.set", ESCREVEM["vibracao.set"][1]))]

    for resposta in _pela_porta_e19(mesa, roteiro):
        assert resposta["error"]["code"] == CODE_O_JOGO_ESCREVE, resposta
        assert resposta["error"]["data"].get("modo") == motivo
    assert not mesa.escritas


@pytest.mark.parametrize("outra_por_ultimo", [True, False])
def test_a_pilula_da_outra_so_vale_com_a_outra_viva_em_qualquer_ordem(
        monkeypatch, outra_por_ultimo):
    mesa = _MesaE19(monkeypatch, com_pilula=False)
    tv._VISTA_LIDA = (PERFIL, _perfil(OUTRA))
    cala = partial(tv.a_secao_cala_a_extensao, DELA, "luz", P4, daemon=mesa.daemon)
    vistos = []
    for mesa.outras in (frozenset(), {"outra"})[::1 if outra_por_ultimo else -1]:
        vistos.append(cala())
    assert vistos == [not outra_por_ultimo, outra_por_ultimo]


def test_sem_vista_lida_so_a_extensao_com_pilula_se_cala(monkeypatch):
    daemon = SimpleNamespace(store=SimpleNamespace(active_profile=PERFIL))
    _com_pilula(monkeypatch)
    assert not tv.a_secao_cala_a_extensao(DELA, "luz", P1_E19, daemon=daemon)
    _com_pilula(monkeypatch, MOD_E19)
    assert tv.a_secao_cala_a_extensao(DELA, "luz", P1_E19, daemon=daemon)
    assert not tv.a_secao_cala_a_extensao(tv.ORIGEM_DO_JOGO, "luz", P1_E19, daemon=daemon)
    with pytest.raises(KeyError):
        tv.a_secao_cala_a_extensao(DELA, "canal_novo", P1_E19, daemon=daemon)


def test_quatro_controles_no_cabo_e_no_radio_so_o_p2_com_gatilhos_dela_recebe(monkeypatch):
    mesa = _MesaE19(monkeypatch)
    perfil = _perfil(MODO_AUTOMATICO, {P2_E19: DELA})

    async def roteiro(pedir, _porta):
        mesa.ler(perfil)
        params = ESCREVEM["gatilho.set"][1]
        return {u: await pedir("gatilho.set", {"uniq": u, **params}) for u in (P1_E19, P2_E19, P3, P4)}

    respostas = _pela_porta_e19(mesa, roteiro)
    assert {u for u, r in respostas.items() if "result" in r} == {P2_E19}
    assert {p["uniq"] for _m, p in mesa.escritas} == {P2_E19}
    assert tv.modos_da_aba_ditos()[1]["secoes"]["gatilhos"] == DELA


@pytest.mark.parametrize(("com_pilula", "antes_dela", "depois_dela"), [
    (True, DELA, MODO_AUTOMATICO), (False, MODO_AUTOMATICO, OUTRA)])
def test_a_secao_que_muda_de_dono_solta_o_corpo_e_devolve_a_luz(
        monkeypatch, com_pilula, antes_dela, depois_dela):
    mesa = _MesaE19(monkeypatch, com_pilula)

    async def roteiro(pedir, porta):
        mesa.ler(_perfil(antes_dela))
        corpo = await pedir("corpo.ligar", {"uniq": P1_E19, **ESCREVEM["corpo.ligar"][1]})
        luz = await pedir("luz.set", {"uniq": P1_E19, **ESCREVEM["luz.set"][1]})
        antes = mesa.fonte.corpo.de(P1_E19)
        mesa.escritas.clear()
        mesa.ler(_perfil(depois_dela))
        porta._soltar_fora_do_modo(tv.modos_da_aba_ditos()[0])
        mesa.fonte.andar(0.0)
        await asyncio.sleep(0.05)
        return corpo, luz, antes, mesa.fonte.corpo.de(P1_E19)

    corpo, luz, antes, depois = _pela_porta_e19(mesa, roteiro)
    assert "result" in corpo and "result" in luz
    assert antes is not None and depois is None
    assert ("led.set", {"uniq": P1_E19, "camada": CAMADA_DA_EXTENSAO, "soltar": True}) in mesa.escritas


@pytest.mark.parametrize("pilula", [DELA, MODO_AUTOMATICO, MODO_PERSONALIZADO])
def test_desligar_a_extensao_devolve_tudo_no_mesmo_tique(monkeypatch, pilula):
    mesa = _MesaE19(monkeypatch, com_pilula=pilula == DELA)
    mesa.fonte.radio_cede = lambda _u: True

    async def roteiro(pedir, porta):
        mesa.ler(_perfil(pilula))
        for metodo in ("gatilho.set", "luz.set", "luz.pulso", "corpo.ligar", "alto_falante.ligar",
                       "haptica.tocar"):
            assert "result" in await pedir(metodo, {"uniq": P1_E19, **ESCREVEM[metodo][1]}), metodo
        mesa.escritas.clear()
        mesa.tocou.clear()
        await porta._limpar_a_conexao(next(iter(porta._conexoes)))
        mesa.fonte.andar(0.0)
        await asyncio.sleep(0.05)
        return porta._escritas.get(MOD_E19)

    assert _pela_porta_e19(mesa, roteiro) is None
    soltos = {m for m, p in mesa.escritas if p.get("soltar") or p.get("parar")}
    assert soltos == {"trigger.set", "led.set", "luz.pulso"}, mesa.escritas
    assert (P1_E19, "motores") in mesa.tocou
    assert mesa.fonte.ociosa() and not mesa.fonte.pulsos


def _releitura_do_tato_vivo(mesa, monkeypatch):
    for nome in ("receita_ativa", "escolhas_ativas", "escolhas_de_imersao_ativas",
                 "vibracao_do_gatilho_ativa", "armas_do_gatilho_ativas"):
        monkeypatch.setattr(tv, nome, lambda _d: SimpleNamespace(momentos_da_imersao=False))
    monkeypatch.setattr(tv, "a_resposta_chegou", lambda _d, _p: False)
    passo = SimpleNamespace(
        daemon=mesa.daemon, motor=SimpleNamespace(de_fora=mesa.fonte), _lida_em=float("-inf"),
        _vivas=frozenset(), _nome_lido=PERFIL)
    tv.Passo.receita_de_agora(passo, 0.0)  # type: ignore[arg-type]


@pytest.mark.parametrize(("depois", "para"), [(MODO_AUTOMATICO, True), (DELA, False)])
def test_a_releitura_do_tato_vivo_para_o_pulso_e_solta_o_corpo_de_quem_perdeu_a_pilula(
        monkeypatch, depois, para):
    mesa = _MesaE19(monkeypatch)

    async def roteiro(pedir, _porta):
        mesa.ler(_perfil(DELA))
        pulso = await pedir("luz.pulso", {"uniq": P1_E19, **ESCREVEM["luz.pulso"][1]})
        corpo = await pedir("corpo.ligar", {"uniq": P2_E19, **ESCREVEM["corpo.ligar"][1]})
        mesa.escritas.clear()
        tv._VISTA_LIDA = (PERFIL, _perfil(depois))
        _releitura_do_tato_vivo(mesa, monkeypatch)
        return pulso, corpo, mesa.fonte.corpo.de(P2_E19), list(mesa.escritas)

    pulso, corpo, corpo_depois, escritas = _pela_porta_e19(mesa, roteiro)
    assert "result" in pulso and "result" in corpo
    assert (("luz.pulso", {"uniq": P1_E19, "parar": True}) in escritas) is para
    assert (corpo_depois is None) is para
    assert tv.modos_da_aba_ditos()[0]["secoes"]["luz"] == depois


A_SECAO_NAO_ENTREGUE_NAO_BARRA = "D-2012-A-RECUSA-DA-SECAO-NAO-ENTREGUE-NAO-CONTA-NA-BARRADA"


def _linha_do_cartao(porta):
    conta = porta.recusas_de(MOD_E19)
    if conta is None:
        return None
    return porta_mod.recusas_da_linha({
        "total": conta.total, "por_motivo": {str(c): n for c, n in conta.por_motivo.items()},
        "frase": conta.ultima, "motivo": conta.codigo, "em": conta.em}, time.time())


@pytest.mark.parametrize("modo", [tv.MODO_DUALSENSE, tv.MODO_XBOX, MODO_NAVEGACAO])
def test_pedir_a_secao_nao_entregue_nao_barra_e_o_pedido_sem_permissao_segue_barrando(
        monkeypatch, modo):
    mesa = _MesaE19(monkeypatch)
    mesa.fonte.modo_de = lambda _u: modo
    vezes = porta_mod.PISO_DAS_RECUSAS + 10

    async def roteiro(pedir, porta):
        mesa.ler(_perfil(MODO_AUTOMATICO, {P2_E19: DELA}))
        pedidos = [(m, u) for m in sorted(set(ESCREVEM) - {"gatilho.set"})
                   for u in (P1_E19, P2_E19, P3, P4)]
        assert len(pedidos) >= vezes
        recusadas = [await pedir(m, {"uniq": u, **ESCREVEM[m][1]}) for m, u in pedidos]
        gatilho = await pedir("gatilho.set", {"uniq": P2_E19, **ESCREVEM["gatilho.set"][1]})
        secao = _linha_do_cartao(porta)
        abusos = [await pedir("lancador.jogos", {"jogos": []}) for _ in range(vezes)]
        return {"recusadas": recusadas, "gatilho": gatilho, "secao": secao,
                "abuso": _linha_do_cartao(porta), "abusos": abusos}

    r = _pela_porta_e19(mesa, roteiro)
    assert all(p.get("error", {}).get("code") == CODE_NAO_ESCREVEU for p in r["recusadas"])
    assert "result" in r["gatilho"]
    assert {p["uniq"] for _m, p in mesa.escritas} == {P2_E19}
    assert r["secao"] is None
    assert all(p.get("error", {}).get("code") == CODE_SEM_PERMISSAO for p in r["abusos"]), (
        r["abusos"][0])
    assert r["abuso"] is not None and r["abuso"].total == vezes


class _Processo:
    def __init__(self):
        self.pid = os.getpid()
        self.returncode: int | None = None
        self._fim = asyncio.Event()
        self.sinais: list[int] = []

    async def wait(self):
        await self._fim.wait()
        assert self.returncode is not None
        return self.returncode

    def morrer(self, codigo=1):
        self.returncode = codigo
        self._fim.set()


def _supervisor_com_o_duble(lar_e1, mp, **mais):
    supervisor = _supervisor(lar_e1, procurar_bwrap=False, esperas=(0.0, 0.0, 0.0), **mais)
    processos = []
    fichas = []

    async def abrir(vigiada, manifesto, diario):
        processo = _Processo()
        vigiada.ficha = f"ficha-{len(processos)}"
        vigiada.processo = processo  # type: ignore[assignment]
        supervisor.porta.registrar(vigiada.ficha, manifesto.id, processo.pid, manifesto.permissoes)
        processos.append(processo)
        fichas.append(vigiada.ficha)
        return processo

    mp.setattr(supervisor, "_abrir", abrir)
    return supervisor, processos, fichas


def _apresentar(supervisor, ficha):
    supervisor.porta._apresentar({"ficha": ficha}, (os.getpid(), os.getuid(), os.getgid()))


def _estado_e20(supervisor):
    atual = supervisor.estado_de("exemplo")
    return atual.estado if atual is not None else ""


def _manifesto_de(**mais):
    return Manifesto.model_validate(_manifesto(**mais))


async def _cuidar(supervisor, manifesto):
    vigiada = sup._Vigiada(manifesto.id)
    supervisor._vigiadas[manifesto.id] = vigiada
    return vigiada, asyncio.create_task(supervisor._cuidar(vigiada, manifesto))


async def _parar(vigiada, tarefa, processos):
    vigiada.quer_parar.set()
    for processo in processos:
        processo.morrer(0)
    await asyncio.wait_for(tarefa, 5)


def test_o_prazo_de_fabrica_e_de_20_segundos():
    assert sup.PRAZO_DA_APRESENTACAO_S == 20.0


def test_antes_de_se_apresentar_a_chave_diz_ligando_com_o_pid(lar_e1, monkeypatch):
    supervisor, processos, _ = _supervisor_com_o_duble(
        lar_e1, monkeypatch, prazo_da_apresentacao_s=30.0)

    async def corrida():
        vigiada, tarefa = await _cuidar(supervisor, _manifesto_de())
        await _ate(lambda: bool(processos) and _estado_e20(supervisor) == "ligando")
        assert supervisor.estado_de("exemplo").pid == processos[0].pid  # type: ignore[union-attr]
        await asyncio.sleep(0.2)
        assert _estado_e20(supervisor) == "ligando"
        await _parar(vigiada, tarefa, processos)

    asyncio.run(corrida())


def test_o_processo_que_nao_se_apresentou_fica_sem_resposta_com_o_motivo(lar_e1, monkeypatch):
    supervisor, processos, _ = _supervisor_com_o_duble(
        lar_e1, monkeypatch, prazo_da_apresentacao_s=0.1)
    diario = sup.diario_da_extensao(lar_e1, "exemplo")
    diario.parent.mkdir(parents=True, exist_ok=True)
    diario.write_bytes(b"10:00:01 abrindo\n10:00:02 esperando o soquete do aparelho\n")

    async def corrida():
        vigiada, tarefa = await _cuidar(supervisor, _manifesto_de())
        await _ate(lambda: _estado_e20(supervisor) == "sem_resposta")
        linha = supervisor.estado_de("exemplo")
        assert linha is not None
        assert linha.motivo.endswith("Não se apresentou em 0.1 s. A última linha:")
        assert linha.ultima_linha == "esperando o soquete do aparelho"
        assert linha.pid == processos[0].pid
        assert processos[0].returncode is None and processos[0].sinais == []
        await _parar(vigiada, tarefa, processos)

    asyncio.run(corrida())


def test_sem_a_ultima_linha_o_motivo_nao_promete_uma(lar_e1, monkeypatch):
    supervisor, processos, _ = _supervisor_com_o_duble(
        lar_e1, monkeypatch, prazo_da_apresentacao_s=0.05)

    async def corrida():
        vigiada, tarefa = await _cuidar(supervisor, _manifesto_de())
        await _ate(lambda: _estado_e20(supervisor) == "sem_resposta")
        linha = supervisor.estado_de("exemplo")
        assert linha is not None and linha.motivo.endswith("Não se apresentou em 0.05 s.")
        assert "A última linha" not in linha.motivo
        assert linha.ultima_linha == ""
        await _parar(vigiada, tarefa, processos)

    asyncio.run(corrida())


def test_o_que_diz_mod_ola_fica_rodando(lar_e1, monkeypatch):
    supervisor, processos, fichas = _supervisor_com_o_duble(
        lar_e1, monkeypatch, prazo_da_apresentacao_s=0.15)

    async def corrida():
        vigiada, tarefa = await _cuidar(supervisor, _manifesto_de())
        await _ate(lambda: bool(fichas) and _estado_e20(supervisor) == "ligando")
        assert not supervisor.porta.apresentou(fichas[0])
        _apresentar(supervisor, fichas[0])
        await _ate(lambda: _estado_e20(supervisor) == "rodando")
        assert supervisor.porta.apresentou(fichas[0])
        await _parar(vigiada, tarefa, processos)

    asyncio.run(corrida())


def test_a_que_se_apresenta_depois_do_prazo_sai_do_amarelo(lar_e1, monkeypatch):
    supervisor, processos, fichas = _supervisor_com_o_duble(
        lar_e1, monkeypatch, prazo_da_apresentacao_s=0.05)

    async def corrida():
        vigiada, tarefa = await _cuidar(supervisor, _manifesto_de())
        await _ate(lambda: _estado_e20(supervisor) == "sem_resposta")
        _apresentar(supervisor, fichas[0])
        await _ate(lambda: _estado_e20(supervisor) == "rodando")
        await _parar(vigiada, tarefa, processos)

    asyncio.run(corrida())


def test_a_ficha_de_outra_execucao_nao_acende_a_desta(lar_e1, monkeypatch):
    supervisor, processos, fichas = _supervisor_com_o_duble(
        lar_e1, monkeypatch, prazo_da_apresentacao_s=30.0)

    async def corrida():
        vigiada, tarefa = await _cuidar(supervisor, _manifesto_de())
        await _ate(lambda: len(fichas) == 1 and _estado_e20(supervisor) == "ligando")
        _apresentar(supervisor, fichas[0])
        await _ate(lambda: _estado_e20(supervisor) == "rodando")
        processos[0].morrer(3)
        await _ate(lambda: len(fichas) == 2 and _estado_e20(supervisor) == "voltando")
        assert supervisor.estado_de("exemplo").pid == processos[1].pid  # type: ignore[union-attr]
        assert not supervisor.porta.apresentou(fichas[0])
        _apresentar(supervisor, fichas[1])
        await _ate(lambda: _estado_e20(supervisor) == "rodando")
        await _parar(vigiada, tarefa, processos)

    asyncio.run(corrida())


@pytest.mark.parametrize(
    "permissoes",
    [["bluetooth"], ["rede:local"], ["tema", "jogos"]])
def test_a_extensao_sem_porta_por_desenho_fica_rodando_sem_esperar(lar_e1, monkeypatch, permissoes):
    manifesto = _manifesto_de(permissoes=permissoes)
    assert not passa_pela_porta(manifesto)
    supervisor, processos, _ = _supervisor_com_o_duble(
        lar_e1, monkeypatch, prazo_da_apresentacao_s=30.0)

    async def corrida():
        vigiada, tarefa = await _cuidar(supervisor, manifesto)
        await _ate(lambda: _estado_e20(supervisor) == "rodando")
        await _parar(vigiada, tarefa, processos)

    asyncio.run(corrida())


def test_so_a_permissao_que_passa_pela_porta_faz_esperar():
    assert passa_pela_porta(_manifesto_de(permissoes=["ler:estado"]))
    assert passa_pela_porta(_manifesto_de(permissoes=["bluetooth", "escrever:luz"]))
    assert passa_pela_porta(_manifesto_de(permissoes=["lancador"]))
    assert not passa_pela_porta(_manifesto_de(permissoes=["aparelhos"]))
    assert not passa_pela_porta(_manifesto_de(permissoes=[]))


def test_a_chave_amarela_diz_nao_respondeu_com_o_motivo_e_a_ultima_linha():
    ext = exp.Extensao(
        "exemplo", "Minha extensão", "Uma extensão com opções em três grupos",
        "#modificacao",
        processo=exp.processo_de(True, "sem_resposta"),
        porque="Não se apresentou em 20 s. A última linha: «esperando o soquete do aparelho…»")
    chave = exp._chave_html(ext)
    assert 'class="nj-tog ligado amarelo"' in chave
    assert '<span class="txt">Não respondeu</span>' in chave
    assert ('data-dica="Não se apresentou em 20 s. A última linha: '
            '«esperando o soquete do aparelho…»"') in chave
    assert "desligue" not in chave.lower()
    ligando = exp._chave_html(exp.Extensao("e", "E", "d", "#m", processo="ligando"))
    assert 'class="nj-tog ligado amarelo"' in ligando


def test_quem_espera_o_parar_enxerga_o_processo_sem_resposta():
    assert "sem_resposta" in _ESTADOS_VIVOS


def test_o_mods_listar_diz_o_estado_novo_com_o_motivo():
    from hefesto_dualsense4unix.cli.cmd_mod import situacao_da_extensao

    entrada = SimpleNamespace(ligada=True, id="exemplo")
    vivo = {"estado": "sem_resposta", "motivo": "Não se apresentou em 20 s."}
    situacao = situacao_da_extensao(entrada, vivo, None, lugares=None, agora=0.0)
    assert "não se apresentou" in situacao.frase and "parado?" not in situacao.frase


def test_o_filho_de_verdade_que_diz_mod_ola_pelo_soquete_fica_rodando(lar_e1, curto):
    _instalar_e_ligar(lar_e1, curto, "fica")

    async def corrida():
        supervisor = _supervisor(lar_e1, procurar_bwrap=False, prazo_da_apresentacao_s=30.0)
        await supervisor.iniciar()
        try:
            await _ate(lambda: _relato(lar_e1) is not None)
            await _ate(lambda: _estado_e20(supervisor) == "rodando")
            vigiada = supervisor._vigiadas["exemplo"]
            assert supervisor.porta.apresentou(vigiada.ficha)
        finally:
            await supervisor.parar()

    asyncio.run(corrida())


def test_o_filho_de_verdade_que_nunca_diz_mod_ola_fica_sem_resposta_e_vivo(lar_e1, curto):
    _instalar_e_ligar(lar_e1, curto, "teimoso")

    async def corrida():
        supervisor = _supervisor(lar_e1, procurar_bwrap=False, prazo_da_apresentacao_s=0.3,
                                 prazo_para_parar_s=0.5)
        await supervisor.iniciar()
        try:
            await _ate(lambda: _relato(lar_e1) is not None)
            await _ate(lambda: _estado_e20(supervisor) == "sem_resposta")
            pid = _relato(lar_e1)["pid"]  # type: ignore[index]
            assert supervisor.estado_de("exemplo").pid == pid  # type: ignore[union-attr]
            os.kill(pid, 0)
        finally:
            await supervisor.parar()

    asyncio.run(corrida())




_ate_e21, _instalar_ligada_e21 = _ate_e2, _instalar_ligada_e2


_publicar_e21, _rodando_e21 = _publicar_e2, _rodando_e2


def _codigo(lar_e1):
    return (lar_e1.codigo / "exemplo" / "mod.py").read_text("utf-8")


def test_atualizar_e_voltar_devolve_codigo_versao_aceite_e_opcoes(lar_e1, remoto):
    _instalar_ligada_e21(lar_e1, remoto, ligada=False)
    de_antes = ler_registro(lar_e1.registro)["exemplo"]
    codigo_de_antes = _codigo(lar_e1)
    guardada = opcoes.caminho("exemplo", lar_e1)
    guardada.parent.mkdir(parents=True, exist_ok=True)
    guardada.write_text(json.dumps({"ligado": True}), encoding="utf-8")
    _publicar_com(remoto, "0.2.0", "print('v2')\n")
    instalador.atualizar("exemplo", lugares=lar_e1)
    assert _codigo(lar_e1) == "print('v2')\n"
    registro = ler_registro(lar_e1.registro)
    for campo, valor in _ACEITE_DA_NOVA.items():
        setattr(registro["exemplo"], campo, valor)
    gravar_registro(lar_e1.registro, registro)

    volta = instalador.voltar("exemplo", lugares=lar_e1)

    assert (volta.versao, volta.commit) == ("0.1.0", de_antes.commit)
    assert _codigo(lar_e1) == codigo_de_antes
    assert manifesto_instalado("exemplo", lugares=lar_e1).versao == "0.1.0"
    gravada = ler_registro(lar_e1.registro)["exemplo"]
    assert ({c: getattr(gravada, c) for c in _ACEITE_DA_NOVA} == {
        c: getattr(de_antes, c) for c in _ACEITE_DA_NOVA})
    assert json.loads(guardada.read_text("utf-8")) == {"ligado": True}
    assert not (lar_e1.codigo / ".exemplo.anterior").exists()
    assert gravada.versao_esperando == "0.2.0" and not gravada.em_prova


def test_voltar_de_novo_nao_ha_e_nada_muda(lar_e1, remoto):
    _instalar_ligada_e21(lar_e1, remoto, ligada=False)
    _publicar_e21(remoto, "0.2.0")
    instalador.atualizar("exemplo", lugares=lar_e1)
    instalador.voltar("exemplo", lugares=lar_e1)
    antes = (lar_e1.registro.read_bytes(), _codigo(lar_e1))
    try:
        instalador.voltar("exemplo", lugares=lar_e1)
    except InstalacaoRecusadaError as exc:
        assert "não tem versão de antes" in str(exc)
    else:
        raise AssertionError("voltou duas vezes")
    assert (lar_e1.registro.read_bytes(), _codigo(lar_e1)) == antes


def test_a_extensao_sem_atualizacao_ou_fora_do_registro_recusa_com_frase(lar_e1, remoto):
    _instalar_ligada_e21(lar_e1, remoto, ligada=False)
    for alvo, frase in (("exemplo", "não tem versão de antes"), ("outra", "não está instalada")):
        try:
            instalador.voltar(alvo, lugares=lar_e1)
        except InstalacaoRecusadaError as exc:
            assert frase in str(exc)
        else:
            raise AssertionError(alvo)


def test_a_versao_provada_guarda_o_aceite_e_a_volta_o_devolve(lar_e1, remoto):
    de_antes, nova = _atualizar_e_dar_o_sim_a_nova(lar_e1, remoto)
    instalador.dar_por_provada(lar_e1, "exemplo", nova)
    provada = ler_registro(lar_e1.registro)["exemplo"]
    assert not provada.em_prova and provada.aceite_anterior is not None
    instalador.voltar("exemplo", lugares=lar_e1)
    gravada = ler_registro(lar_e1.registro)["exemplo"]
    assert {c: getattr(gravada, c) for c in _ACEITE_DA_NOVA} == de_antes
    assert gravada.aceite_anterior is None


def test_sem_o_aceite_guardado_a_volta_so_mantem_o_que_a_de_antes_pedia(lar_e1, remoto):
    _instalar_ligada_e21(lar_e1, remoto, ligada=False)
    _publicar_e21(remoto, "0.2.0")
    instalador.atualizar("exemplo", lugares=lar_e1)
    registro = ler_registro(lar_e1.registro)
    registro["exemplo"].aceite_anterior = None
    registro["exemplo"].permissoes_aceitas = ["ler:estado", "bluetooth", "rede"]
    gravar_registro(lar_e1.registro, registro)
    instalador.voltar("exemplo", lugares=lar_e1)
    assert ler_registro(lar_e1.registro)["exemplo"].permissoes_aceitas == ["ler:estado"]


def test_a_atualizacao_sozinha_nao_desfaz_a_volta(lar_e1, remoto, monkeypatch):
    _instalar_ligada_e21(lar_e1, remoto, ligada=False)
    nova = _publicar_e21(remoto, "0.2.0")
    instalador.atualizar("exemplo", lugares=lar_e1)
    volta = instalador.voltar("exemplo", lugares=lar_e1)
    monkeypatch.setattr(instalador, "perguntar_ao_remoto",
                        lambda e, r: instalador.RespostaDoRemoto(nova))
    assert volta.commit_esperando == nova
    assert commit_novo(ler_registro(lar_e1.registro)["exemplo"], lugares=lar_e1) is None


def test_a_volta_nao_mexe_na_linha_de_outra_extensao(lar_e1, remoto):
    _instalar_ligada_e21(lar_e1, remoto, ligada=False)
    registro = ler_registro(lar_e1.registro)
    vizinha = registro["exemplo"].model_copy(update={"id": "vizinha", "nome": "Vizinha"})
    registro["vizinha"] = vizinha
    gravar_registro(lar_e1.registro, registro)
    _publicar_e21(remoto, "0.2.0")
    instalador.atualizar("exemplo", lugares=lar_e1)
    antes = ler_registro(lar_e1.registro)["vizinha"].model_dump()
    instalador.voltar("exemplo", lugares=lar_e1)
    assert ler_registro(lar_e1.registro)["vizinha"].model_dump() == antes


def test_ligada_a_volta_para_a_atual_e_o_servico_reabre_a_guardada_uma_vez(
        lar_e1, remoto, monkeypatch):
    _instalar_ligada_e21(lar_e1, remoto, atualiza_sozinha=False)

    async def corrida():
        sup = _supervisor_rapido(lar_e1)
        await sup.iniciar()
        try:
            await _ate_e21(lambda: _rodando_e21(sup))
            pid_um = _pid(sup)
            _publicar_com(remoto, "0.2.0", _O_FILHO + "#2\n")
            await asyncio.to_thread(instalador.atualizar, "exemplo", lugares=lar_e1)
            await _ate_e21(lambda: _rodando_e21(sup) and _pid(sup) != pid_um)
            pid_dois = _pid(sup)
            vivo_na_troca = []
            de_verdade = instalador._devolver_a_guardada

            def espia(*args, **kwargs):
                vivo_na_troca.append(instalador._pid_vivo(pid_dois))
                de_verdade(*args, **kwargs)

            monkeypatch.setattr(instalador, "_devolver_a_guardada", espia)
            volta = await asyncio.to_thread(instalador.voltar, "exemplo", lugares=lar_e1)
            assert volta.ligada and volta.versao == "0.1.0" and not volta.em_troca
            assert vivo_na_troca == [False]
            await _ate_e21(lambda: _rodando_e21(sup) and _pid(sup) not in (pid_um, pid_dois))
            pids = {_pid(sup)}
            for _ in range(30):
                await asyncio.sleep(0.03)
                pids.add(_pid(sup))
            assert len(pids) == 1
            assert "#2" not in _codigo(lar_e1)
        finally:
            await sup.parar()

    asyncio.run(corrida())


def test_o_comando_mod_voltar_diz_a_frase_e_recusa_sem_guarda(lar_e1, remoto):
    _instalar_ligada_e21(lar_e1, remoto, ligada=False)
    sem = CliRunner().invoke(app, ["voltar", "exemplo"])
    assert sem.exit_code == 1 and "não tem versão de antes" in sem.output
    _publicar_e21(remoto, "0.2.0")
    instalador.atualizar("exemplo", lugares=lar_e1)
    feito = CliRunner().invoke(app, ["voltar", "exemplo"])
    assert feito.exit_code == 0, feito.output
    assert "voltou para a versão 0.1.0" in feito.output
    assert ler_registro(lar_e1.registro)["exemplo"].versao == "0.1.0"


def test_a_volta_da_que_espera_o_sim_devolve_a_de_antes_ligada(lar_e1, remoto):
    _instalar_ligada_e21(lar_e1, remoto)
    _publicar_e21(remoto, "0.2.0", permissoes=("ler:estado", "rede:internet"))
    feito = instalador.atualizar("exemplo", lugares=lar_e1)
    nova = ler_registro(lar_e1.registro)["exemplo"]
    assert feito.permissoes_novas == ["rede:internet"]
    assert not nova.ligada and nova.espera_o_sim

    instalador.voltar("exemplo", lugares=lar_e1)

    gravada = ler_registro(lar_e1.registro)["exemplo"]
    assert gravada.versao == "0.1.0" and gravada.permissoes_aceitas == ["ler:estado"]
    assert gravada.ligada and not gravada.espera_o_sim


def test_a_volta_da_que_espera_o_sim_sem_o_aceite_guardado_segue_esperando(lar_e1, remoto):
    _instalar_ligada_e21(lar_e1, remoto)
    _publicar_e21(remoto, "0.2.0", permissoes=("ler:estado", "rede:internet"))
    instalador.atualizar("exemplo", lugares=lar_e1)
    registro = ler_registro(lar_e1.registro)
    registro["exemplo"].aceite_anterior = None
    registro["exemplo"].permissoes_aceitas = []
    gravar_registro(lar_e1.registro, registro)

    instalador.voltar("exemplo", lugares=lar_e1)

    gravada = ler_registro(lar_e1.registro)["exemplo"]
    assert gravada.versao == "0.1.0" and not gravada.ligada and gravada.espera_o_sim


def test_a_volta_anota_o_gesto_antes_de_marcar_a_troca_e_recusa_se_a_atual_nao_para(
        lar_e1, remoto, monkeypatch):
    _instalar_ligada_e21(lar_e1, remoto)
    _publicar_e21(remoto, "0.2.0")
    instalador.atualizar("exemplo", lugares=lar_e1)
    gravacoes = []
    de_verdade = instalador.mudar_o_registro

    def espia(*args, **kwargs):
        diario = lar_e1.diario_dos_gestos
        gravacoes.append(diario.read_text("utf-8") if diario.exists() else "")
        return de_verdade(*args, **kwargs)

    monkeypatch.setattr(instalador, "mudar_o_registro", espia)
    monkeypatch.setattr(instalador, "esperar_parar", lambda *_a, **_k: False)
    try:
        instalador.voltar("exemplo", lugares=lar_e1, por="comando")
    except InstalacaoRecusadaError as exc:
        assert "não parou" in str(exc)
    else:
        raise AssertionError("voltou com a versão de agora viva")
    assert (gravacoes and all("[gesto] mod voltar exemplo por=comando" in g for g in gravacoes))
    gravada = ler_registro(lar_e1.registro)["exemplo"]
    assert gravada.versao == "0.2.0" and gravada.ligada and not gravada.em_troca
    assert (lar_e1.codigo / ".exemplo.anterior").is_dir()


PAGINA = {"arquivo": "estudio/pagina.html", "rotulo": "Estúdio", "altura_max": 240}


HTML_DA_EXTENSAO = "<!doctype html><p>estúdio</p>"


def _pasta_com_a_pagina(raiz, **pagina):
    pasta = raiz / "toque"
    (pasta / "estudio").mkdir(parents=True)
    (pasta / "estudio" / "pagina.html").write_text(HTML_DA_EXTENSAO, encoding="utf-8")
    (pasta / "hefesto-mod.json").write_text(json.dumps({
        "id": "toque", "nome": "Toque", "versao": "0.1", "api": ">=1,<3",
        "licenca": "MIT", "tipos": ["tema"], "tema": {},
        **dict(pagina={**PAGINA, **pagina})}), encoding="utf-8")
    return pasta


def test_o_manifesto_aceita_a_pagina_dentro_da_pasta(tmp_path):
    m = mf.ler_manifesto(_pasta_com_a_pagina(tmp_path))
    assert m.pagina == mf.Pagina(**PAGINA)


@pytest.mark.parametrize(("arquivo", "frase"), [
    ("../fora.html", "fora da pasta"),
    ("/etc/fora.html", "fora da pasta"),
    ("estudio/pagina.js", "arquivo .html"),
])
def test_o_manifesto_recusa_a_pagina_fora_da_pasta_ou_que_nao_e_html(tmp_path, arquivo, frase):
    pasta = _pasta_com_a_pagina(tmp_path, arquivo=arquivo)
    with pytest.raises(mf.ManifestoRecusadoError, match=frase):
        mf.ler_manifesto(pasta)


def test_o_manifesto_recusa_o_link_que_sai_da_pasta_e_o_que_nao_e_utf8_e_a_falta_e_so_da_pagina(
        tmp_path):
    pasta = _pasta_com_a_pagina(tmp_path)
    fora = tmp_path / "fora.html"
    fora.write_text("<p>fora</p>", encoding="utf-8")
    (pasta / "estudio" / "pagina.html").unlink()
    (pasta / "estudio" / "pagina.html").symlink_to(fora)
    with pytest.raises(mf.ManifestoRecusadoError, match="fora da pasta"):
        mf.ler_manifesto(pasta)
    (pasta / "estudio" / "pagina.html").unlink()
    m = mf.ler_manifesto(pasta)
    with pytest.raises(mf.ManifestoRecusadoError, match="não está na pasta"):
        mf.texto_da_pagina(pasta, m.pagina)
    (pasta / "estudio" / "pagina.html").write_bytes(b"\xff\xfe<p>")
    with pytest.raises(mf.ManifestoRecusadoError, match="UTF-8"):
        mf.ler_manifesto(pasta)


def test_a_area_da_pagina_e_isolada_e_sem_rede():
    html = exp.pagina_html("toque", exp.PaginaDaJanela(HTML_DA_EXTENSAO, "Estúdio", 240))
    assert 'sandbox="allow-scripts"' in html
    assert "allow-same-origin" not in html and "allow-top-navigation" not in html
    assert 'id="mod-pagina"' in html and "height:240px" in html
    documento = exp.documento_da_pagina(HTML_DA_EXTENSAO)
    assert documento.startswith("<!doctype html>") and documento.count("<!doctype") == 1
    assert f'content="{exp.CSP_DA_PAGINA}"' in documento
    assert exp.CSP_DA_PAGINA.startswith("default-src 'none';")
    assert documento.endswith("<p>estúdio</p>")


def test_a_janela_mostra_a_pagina_abaixo_das_opcoes_e_sem_o_vazio():
    pagina = exp.PaginaDaJanela(HTML_DA_EXTENSAO, "Estúdio", 240)
    so_a_pagina = exp.modificacao_miolo_html("Toque", [], mod="toque", pagina=pagina)
    assert 'id="mod-pagina"' in so_a_pagina and exp.VAZIO_DA_JANELA not in so_a_pagina
    sem = exp.modificacao_miolo_html("Toque", [], mod="toque")
    assert exp.VAZIO_DA_JANELA in sem and "mod-pagina" not in sem
    raiz, pedacos = exp.pedacos_da_janela(so_a_pagina)
    assert "mod-pagina" in pedacos and "mj-pagina-quadro" not in raiz


def test_os_tetos_da_janela_sao_os_da_porta():
    assert exp.TETO_DA_MENSAGEM_DA_PAGINA == pt.TETO_DA_MENSAGEM == 64_000
    assert exp.MENSAGENS_DA_PAGINA_POR_SEGUNDO == pt.MENSAGENS_POR_SEGUNDO == 30
    assert exp.PRAZO_DA_PAGINA_MS / 1000 > pt.PRAZO_DA_RESPOSTA_S
    assert f"'{exp.GESTO_DA_PAGINA}'" in exp.SCRIPT_DA_PAGINA
    assert "<style" in exp.telas() and exp.SCRIPT_DA_PAGINA in exp.telas()


def test_a_mensagem_vai_so_a_dona_e_a_resposta_volta(curto):
    async def corrida():
        porta = await _porta(curto, EventBus())
        a = await _entrar(curto, "ficha-a", {"ligado": True})
        b = await _entrar(curto, "ficha-b", {"ligado": True})
        try:
            pedido = asyncio.ensure_future(porta.mensagem("acessorios", {"pergunta": "oi"}))
            evento = await asyncio.to_thread(a.esperar_evento, 1.0)
            assert evento is not None and evento["params"]["nome"] == pt.EVENTO_DA_MENSAGEM
            ident = evento["params"]["dados"]["id"]
            alheia = await asyncio.to_thread(b.pedir, "extensao.resposta",
                                             {"para": ident, "dados": "roubo"})
            certa = await asyncio.to_thread(a.pedir, "extensao.resposta",
                                            {"para": ident, "dados": {"eco": "oi"}})
            volta = await pedido
            vazou = await asyncio.to_thread(b.esperar_evento, 0.2)
            return evento["params"]["dados"], volta, alheia, (certa, vazou)
        finally:
            a.fechar()
            b.fechar()
            await porta.parar()

    dados, volta, alheia, (certa, vazou) = asyncio.run(corrida())
    assert dados["mod"] == "acessorios" and dados["dados"] == {"pergunta": "oi"}
    assert alheia["error"]["code"] == pt.CODE_INVALID_PARAMS
    assert certa["result"] == {"entregue": True}
    assert volta == {"enviada": True, "respondeu": True, "resposta": {"eco": "oi"}}
    assert vazou is None


def test_sem_resposta_a_tempo_a_mensagem_volta_sem_resposta(curto):
    async def corrida():
        porta = await _porta(curto, EventBus())
        a = await _entrar(curto, "ficha-a", {"ligado": True})
        try:
            calada = await porta.mensagem("acessorios", 1)
            fora = await porta.mensagem("ninguem", 1)
            return calada, fora
        finally:
            a.fechar()
            await porta.parar()

    calada, fora = asyncio.run(corrida())
    assert calada == {"enviada": True, "respondeu": False, "resposta": None}
    assert fora == {"enviada": False, "respondeu": False, "resposta": None}


def _pega_so_o_embutido(tipo):
    nomes = tipo.elts if isinstance(tipo, ast.Tuple) else [tipo]
    embutido = any(isinstance(no, ast.Name) and no.id == "TimeoutError" for no in nomes)
    return embutido and not any(
        isinstance(no, ast.Attribute) and no.attr == "TimeoutError" for no in nomes)


def _prazos_que_o_3_10_deixa_escapar(arvore):
    return [
        tratador.lineno
        for tentativa in ast.walk(arvore) if isinstance(tentativa, ast.Try)
        if any(isinstance(no, ast.Attribute) and no.attr == "wait_for"
               for corpo in tentativa.body for no in ast.walk(corpo))
        for tratador in tentativa.handlers
        if _pega_so_o_embutido(tratador.type)
    ]


@pytest.mark.parametrize(("tratador", "escapa"), [
    ("TimeoutError", True), ("(TimeoutError, OSError)", True),
    ("(TimeoutError, asyncio.TimeoutError)", False), ("asyncio.TimeoutError", False)])
def test_a_regua_do_prazo_le_a_tupla(tratador, escapa):
    fonte = f"try:\n    asyncio.wait_for(x, 1)\nexcept {tratador}:\n    pass\n"
    assert bool(_prazos_que_o_3_10_deixa_escapar(ast.parse(fonte))) is escapa


def test_acima_de_64_kb_e_de_30_por_segundo_recusa(curto):
    async def corrida():
        porta = await _porta(curto, EventBus())
        a = await _entrar(curto, "ficha-a", {"ligado": True})
        agora = [100.0]
        porta._relogio = lambda: agora[0]
        try:
            with pytest.raises(pt.RecusaError) as grande:
                await porta.mensagem("acessorios", "x" * (pt.TETO_DA_MENSAGEM - 1))
            await porta.mensagem("acessorios", "x" * (pt.TETO_DA_MENSAGEM - 2))
            passaram = 1
            with pytest.raises(pt.RecusaError) as ritmo:
                for _ in range(pt.MENSAGENS_POR_SEGUNDO):
                    await asyncio.wait_for(porta.mensagem("acessorios", 1), 3)
                    passaram += 1
            return grande.value.frase, ritmo.value.frase, passaram
        finally:
            a.fechar()
            await porta.parar()

    pt.PRAZO_DA_RESPOSTA_S, antes = 0.01, pt.PRAZO_DA_RESPOSTA_S
    try:
        grande, ritmo, passaram = asyncio.run(corrida())
    finally:
        pt.PRAZO_DA_RESPOSTA_S = antes
    assert "64 KB" in grande
    assert "30 mensagens por segundo" in ritmo and passaram == pt.MENSAGENS_POR_SEGUNDO


def test_o_ipc_so_leva_a_mensagem_de_quem_declara_pagina(lar):
    _instalada(lar)
    levadas = []

    async def mensagem(mod, dados):
        levadas.append((mod, dados))
        if dados == "grande":
            raise pt.RecusaError(pt.CODE_INVALID_PARAMS, "a mensagem da página passa de 64 KB")
        return {"enviada": True, "respondeu": True, "resposta": {"eco": dados}}

    servico = _servico(SimpleNamespace(lugares=lar, porta=SimpleNamespace(mensagem=mensagem)))

    def mandar(dados):
        return asyncio.run(IpcHandlersMixin._handle_mods_mensagem(
            servico, {"mod": "toque", "dados": dados}))

    with pytest.raises(ValueError, match="não declara página"):
        mandar(1)
    pasta = lar.codigo / "toque"
    manifesto = json.loads((pasta / "hefesto-mod.json").read_text(encoding="utf-8"))
    (pasta / "estudio").mkdir()
    (pasta / "estudio" / "pagina.html").write_text(HTML_DA_EXTENSAO, encoding="utf-8")
    manifesto.update(pagina=PAGINA)
    (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto), encoding="utf-8")
    assert mandar({"a": 1}) == {"enviada": True, "respondeu": True, "resposta": {"eco": {"a": 1}}}
    assert mandar("grande")["recusa"] == "a mensagem da página passa de 64 KB"
    assert levadas == [("toque", {"a": 1}), ("toque", "grande")]
    sem = asyncio.run(IpcHandlersMixin._handle_mods_mensagem(_servico(None), {"mod": "toque"}))
    assert sem["enviada"] is False


class _PonteDaPagina:
    def __init__(self, corpo):
        self.corpo = corpo
        self.chamadas: list[tuple[str, dict[str, Any]]] = []

    def resultado(self, metodo, timeout=None, **params):
        self.chamadas.append((metodo, {"timeout": timeout, **params}))
        if isinstance(self.corpo, Exception):
            raise self.corpo
        return self.corpo


def _a07_e22():
    acao = pacotes.gesto_da_pagina("07-lancadores.html", exp.GESTO_DA_PAGINA)
    assert acao is not None

    return sys.modules[acao.__module__]


def test_o_gesto_leva_a_mensagem_e_devolve_a_resposta_pelo_campo(ctx):
    a07 = _a07_e22()

    def pedir(corpo, valor='{"n": 7, "dados": {"oi": 1}}'):
        ponte = _PonteDaPagina(corpo)
        volta = a07.mensagem_da_pagina_da_modificacao(ctx, {"v": "toque", "valor": valor}, ponte)
        return ponte, volta

    ponte, volta = pedir({"enviada": True, "respondeu": True, "resposta": {"eco": 1}})
    assert ponte.chamadas == [("mods.mensagem", {"timeout": a07.PRAZO_DA_MENSAGEM_S,
                                                 "mod": "toque", "dados": {"oi": 1}})]
    assert json.loads(volta["mesa"][exp.CAMPO_DA_RESPOSTA]) == {"n": 7, "ok": True,
                                                                "dados": {"eco": 1}}
    _p, recusada = pedir({"enviada": False, "recusa": "a página manda até 30"})
    assert json.loads(recusada["mesa"][exp.CAMPO_DA_RESPOSTA])["erro"] == "a página manda até 30"
    _p, calada = pedir({"enviada": True, "respondeu": False, "resposta": None})
    assert json.loads(calada["mesa"][exp.CAMPO_DA_RESPOSTA])["erro"] == (
        "A extensão não respondeu a tempo.")
    _p, caiu = pedir(RuntimeError("o daemon não respondeu"))
    assert json.loads(caiu["mesa"][exp.CAMPO_DA_RESPOSTA])["ok"] is False
    assert pedir({}, valor="não é json")[1] == {}
    assert exp.GESTO_DA_PAGINA in a07.SEM_ECO and "mods.mensagem" in a07.METODOS


def test_o_teto_mede_a_linha_do_servico_e_nao_o_json_compacto(ctx, curto):
    a07 = _a07_e22()
    densa = [0] * 30_000
    assert len(json.dumps(densa, separators=(",", ":"))) <= pt.TETO_DA_MENSAGEM
    linha = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "mods.mensagem",
                        "params": {"mod": "toque", "dados": densa}}, ensure_ascii=False)
    assert len(linha.encode("utf-8")) > pt.MAX_PAYLOAD_BYTES

    async def na_porta(dados):
        porta = await _porta(curto, EventBus())
        try:
            with pytest.raises(pt.RecusaError) as recusa:
                await porta.mensagem("acessorios", dados)
            return recusa.value.frase
        finally:
            await porta.parar()

    assert "64 KB" in asyncio.run(na_porta(densa))
    ponte = _PonteDaPagina({"enviada": True, "respondeu": True, "resposta": 1})
    volta = a07.mensagem_da_pagina_da_modificacao(
        ctx, {"v": "toque", "valor": json.dumps({"n": 3, "dados": densa})}, ponte)
    assert ponte.chamadas == []
    assert json.loads(volta["mesa"][exp.CAMPO_DA_RESPOSTA]) == {
        "n": 3, "ok": False, "dados": None, "erro": "A mensagem passa de 64 KB."}
    no_limite = "x" * (pt.TETO_DA_MENSAGEM - 2)
    a07.mensagem_da_pagina_da_modificacao(
        ctx, {"v": "toque", "valor": json.dumps({"n": 4, "dados": no_limite})}, ponte)
    assert [c[1]["dados"] for c in ponte.chamadas] == [no_limite]


def test_a_janela_le_a_pagina_da_pasta_instalada(tmp_path, monkeypatch):
    a07 = _a07_e22()
    pasta = _pasta_com_a_pagina(tmp_path)
    monkeypatch.setattr(a07, "_lugares", lambda: SimpleNamespace(codigo=tmp_path))
    m = mf.ler_manifesto(pasta)
    assert a07._pagina_da_janela(m, "toque") == exp.PaginaDaJanela(HTML_DA_EXTENSAO, "Estúdio", 240)
    (pasta / "estudio" / "pagina.html").unlink()
    recusada = a07._pagina_da_janela(m, "toque")
    assert recusada is not None and "não está na pasta" in recusada.recusa
    area = exp.pagina_html("toque", recusada)
    assert "<iframe" not in area and "não está na pasta" in area


PAGINA_DE_PROVA = """<script>
(async function(){
  var r = {};
  try{ r.dom = !!window.parent.document.body; }catch(e){ r.dom = false; }
  try{ await fetch('data:text/plain,oi'); r.rede = true; }catch(e){ r.rede = false; }
  try{ r.eco = await hefesto.enviar({oi: 'página'}); }catch(e){ r.eco = 'ERRO ' + e.message; }
  try{ await hefesto.enviar('x'.repeat(70000)); r.grande = 'passou'; }
  catch(e){ r.grande = e.message; }
  r.cor = getComputedStyle(document.documentElement).getPropertyValue('--cyan').trim();
  r.tema = document.documentElement.dataset.tema || '';
  hefesto.enviar({fim: r});
})();
</script>"""


@pytest.fixture(scope="module")
def no_webkit_e22():
    gi = pytest.importorskip("gi", reason="a GUI precisa do PyGObject do sistema")
    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica: o WebKit não abre")
    area = exp.pagina_html("toque", exp.PaginaDaJanela(PAGINA_DE_PROVA, "Prova", 120))
    pagina = (f"<html><head><style>:root{{--cyan:#8be9fd}}body{{background:#282a36}}</style>"
              f"</head><body><div id=\"mod-janela\">{area}</div>"
              f"<script>{exp.SCRIPT_DA_PAGINA}</script></body></html>")
    gestos = []
    fim = []
    janela = Gtk.OffscreenWindow()
    view = WebKit2.WebView()
    janela.add(view)
    janela.show_all()
    gerente = view.get_user_content_manager()
    gerente.register_script_message_handler("hefesto")

    def recebeu(_g, resultado):
        o = json.loads(resultado.get_js_value().to_string())
        gestos.append(o)
        pedido = json.loads(o["valor"])
        if isinstance(pedido["dados"], dict) and "fim" in pedido["dados"]:
            fim.append(pedido["dados"]["fim"])
            Gtk.main_quit()
            return
        volta = json.dumps({"n": pedido["n"], "ok": True, "dados": {"eco": pedido["dados"]}})
        js = (f"document.querySelector('output[data-campo=\"{exp.CAMPO_DA_RESPOSTA}\"]')"
              f".textContent = {json.dumps(volta)};")
        view.evaluate_javascript(js, -1, None, None, None, None)

    gerente.connect("script-message-received::hefesto", recebeu)
    view.load_html(pagina, "file:///07-lancadores.html")
    guarda = GLib.timeout_add(20000, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        GLib.source_remove(guarda)
        janela.destroy()
    assert fim
    return {"fim": fim[0], "gestos": gestos}


@pytest.mark.skipif(not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"),
                    reason="sem sessão gráfica: o WebKit não abre")
def test_no_webkit_a_pagina_nao_alcanca_o_hefesto_nem_a_rede(no_webkit_e22):
    fim = no_webkit_e22["fim"]
    assert fim["dom"] is False
    assert fim["rede"] is False


@pytest.mark.skipif(not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"),
                    reason="sem sessão gráfica: o WebKit não abre")
def test_no_webkit_a_mensagem_vai_e_volta_e_acima_de_64_kb_recusa(no_webkit_e22):
    fim, gestos = no_webkit_e22["fim"], no_webkit_e22["gestos"]
    assert fim["eco"] == {"eco": {"oi": "página"}}
    assert fim["grande"] == "A mensagem passa de 64 KB."
    assert fim["cor"] == "#8be9fd" and fim["tema"] == "escuro"
    assert all(g["gesto"] == exp.GESTO_DA_PAGINA and g["v"] == "toque" for g in gestos)
    assert len(gestos) == 2


PAGINA_QUE_FORJA = """<script>
var h = window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.hefesto;
if(h){ h.postMessage(JSON.stringify({gesto: 'instalar-modificacao', v: 'forjado',
                                     pagina: '07-lancadores.html'})); }
hefesto.enviar({oi: 1}).catch(function(){});
</script>"""


CASA_DEPOIS_DO_LIXO = """setTimeout(function(){
  for(var k = 0; k < 20; k++){ var a = []; for(var i = 0; i < 300000; i++){ a.push({x: i}); } }
  window.webkit.messageHandlers.hefesto.postMessage(JSON.stringify({gesto: 'clique', v: 'casa'}));
}, 300);"""


@pytest.mark.skipif(not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"),
                    reason="sem sessão gráfica: o WebKit não abre")
def test_no_webkit_a_pagina_nao_forja_gesto_pela_ponte_da_casa():
    gi = pytest.importorskip("gi", reason="a GUI precisa do PyGObject do sistema")
    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk

    from hefesto_dualsense4unix.interface import janela as jn

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica: o WebKit não abre")
    recebidos = []
    recusas = []
    ponte = jn.PonteDaTela(ao_receber=recebidos.append,
                           ao_recusar=lambda motivo, bruto: recusas.append(bruto),
                           folha=None, tema_de_cores=None, meu_css="")
    area = exp.pagina_html("toque", exp.PaginaDaJanela(PAGINA_QUE_FORJA, "Prova", 120))
    pagina = (f"<html><body><div id=\"mod-janela\">{area}</div>"
              f"<script>{exp.SCRIPT_DA_PAGINA}</script><script>{CASA_DEPOIS_DO_LIXO}</script>"
              "</body></html>")
    janela = Gtk.OffscreenWindow()
    janela.add(ponte.view)
    janela.show_all()
    ponte.view.load_html(pagina, "file:///07-lancadores.html")
    guarda = GLib.timeout_add(4000, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        GLib.source_remove(guarda)
        janela.destroy()
    assert sorted(str(r.get("v")) for r in recebidos) == ["casa", "toque"]
    assert next(r for r in recebidos if r.get("v") == "toque")["gesto"] == exp.GESTO_DA_PAGINA
    assert any("forjado" in r for r in recusas)


def test_no_arranjo_c_a_pagina_e_a_ultima_aba_e_nao_rouba_altura():
    pagina = exp.PaginaDaJanela(HTML_DA_EXTENSAO, "Estúdio", 240)

    def janela(aba=""):
        return exp.modificacao_miolo_html(
            "Toque", exp.OPCOES_DO_DESENHO_DAS_PECAS, mod="toque", agora=exp.AGORA_DO_DESENHO,
            acoes=exp.ACOES_DO_DESENHO, aba=aba, pagina=pagina)

    html = janela()
    rotulos = re.findall(r'<label for="mj-aba-(\d+)">([^<]*)', html)
    assert rotulos and rotulos[-1][1] == "Estúdio"
    ultima = rotulos[-1][0]
    tela = html.split(f'id="mod-tela-{ultima}"', 1)[1]
    assert tela.index('id="mod-pagina"') < tela.index("</iframe>")
    assert html.count('id="mod-pagina"') == 1
    assert f'id="mj-aba-{ultima}" checked' in janela("Estúdio")


DOIS = "aa:bb:cc:00:00:02"


MEMORIA = "ler:jogo.memoria"


JOGO_E23 = "steam_app_9900001"


CHAVE_E23 = {"id": "memoria", "rotulo": "Memória neste jogo", "tipo": "memoria",
         "grupo": "Sentidos"}


PULSO_E23 = {"id": "efeito-pulso", "rotulo": "Pulso", "tipo": "ligado",
         "padrao": True, "aparece_com": {"@presente": "pulso"}}


def test_a_lista_leva_a_cor_quando_se_sabe(curto):
    def controles():
        return [{"uniq": UM, "jogador": 1, "cor": "Starlight Blue"},
                {"uniq": DOIS, "jogador": 2, "cor": ""}]

    lista = _pedir_a_lista(curto, [LER_CONEXAO], controles)["result"]["controles"]
    esperada = [
        {"uniq": apelido(UM), "jogador": 1, "cor": "Starlight Blue", "luz": [0, 172, 255],
         "tom": "#7eb8d4", "modelo": "dualsense", "transporte": None},
        {"uniq": apelido(DOIS), "jogador": 2, "modelo": "dualsense", "transporte": None}]
    assert lista == esperada


def test_o_servico_da_o_nome_declarado_e_senao_o_de_fabrica():
    fabrica = {UM: SimpleNamespace(cor=SimpleNamespace(nome="Cosmic Red")),
               DOIS: SimpleNamespace(cor=SimpleNamespace(nome="Cosmic Red"))}
    descricao = [{"connected": True, "uniq": UM}, {"connected": True, "uniq": DOIS},
                 {"connected": True, "uniq": "aa:bb:cc:00:00:03"}]
    daemon = SimpleNamespace(
        controller=SimpleNamespace(describe_controllers=lambda: descricao),
        _maquina=SimpleNamespace(controles={DOIS: SimpleNamespace(cor="Galactic Purple")}),
        identity_registry=SimpleNamespace(identidade_de_fabrica=fabrica.get))
    cores = {c["uniq"]: c.get("cor") for c in controles_no_servico(daemon)()}
    assert cores == {UM: "Cosmic Red", DOIS: "Galactic Purple", "aa:bb:cc:00:00:03": None}


A_LUZ_DO_DANO_NASCE_NO_JOGADOR = "D-2112-A-LUZ-DO-DANO-NASCE-NA-COR-DO-JOGADOR-MAIS-FORTE"


def test_a_lista_leva_a_luz_forte_do_jogador_de_p1_a_p4_pela_cor_resolvida():
    tres, quatro, cinco = "aa:bb:cc:00:00:03", "aa:bb:cc:00:00:04", "aa:bb:cc:00:00:05"
    numeros = {UM: 4, DOIS: 1, tres: 2, quatro: 3}
    lidas = {UM: (0, 0, 77), DOIS: None, tres: (0, 0, 0)}

    def resolved_led_for(uniq, *, camadas=True):
        if camadas or uniq == quatro:
            raise RuntimeError("caiu")
        return lidas.get(uniq)

    descricao = [{"connected": True, "uniq": u} for u in (UM, DOIS, tres, quatro, cinco)]
    daemon = SimpleNamespace(
        controller=SimpleNamespace(describe_controllers=lambda: descricao,
                                   resolved_led_for=resolved_led_for),
        identity_registry=SimpleNamespace(
            numero_da_lampada=lambda uniq, assign=False: numeros.get(uniq)))
    fortes = {c["uniq"]: c.get("luz_forte_do_jogador") for c in controles_no_servico(daemon)()}
    assert fortes == {UM: "#4d4dff", DOIS: "#4d4dff", tres: "#ff4d4d", quatro: "#4dff4d",
                      cinco: None}, A_LUZ_DO_DANO_NASCE_NO_JOGADOR
    assert [cor_forte(player_slot_color(n)) for n in (1, 2, 3, 4)] == [
        (77, 77, 255), (255, 77, 77), (77, 255, 77), (255, 77, 166)]
    assert cor_forte((77, 77, 255)) == (77, 77, 255) and cor_forte((40, 40, 40)) == (255, 255, 255)


def test_a_lista_da_porta_passa_a_luz_forte_so_na_forma_de_cor(curto):
    def controles():
        return [{"uniq": UM, "jogador": 1, "luz_forte_do_jogador": "#4D4DFF"},
                {"uniq": DOIS, "jogador": 2, "luz_forte_do_jogador": "vermelho"}]

    lista = _pedir_a_lista(curto, [LER_CONEXAO], controles)["result"]["controles"]
    assert [c.get("luz_forte_do_jogador") for c in lista] == ["#4d4dff", None], (
        A_LUZ_DO_DANO_NASCE_NO_JOGADOR)


def test_o_perfil_trocou_leva_a_memoria_e_muda_com_a_chave():
    from hefesto_dualsense4unix.integrations.leitor_do_estado import (
        ChavesDaMemoria,
        arquivo_das_chaves,
    )

    bus = EventBus()
    fila = bus.subscribe(EventTopic.PERFIL_TROCOU)
    daemon = _daemon(9900001, bus, dois=False)
    anunciador = AnunciadorDoJogo(bus, _store("geral"), daemon)
    anunciador.ver()
    ChavesDaMemoria(arquivo_das_chaves()).gravar(JOGO_E23, True)
    anunciador.ver()
    anunciador.ver()
    primeiro, segundo = _tudo(fila)
    assert (primeiro["jogo"], primeiro["memoria"]) == (JOGO_E23, False)
    assert segundo["memoria"] is True
    daemon.appid_em_cena = None
    anunciador.ver()
    (fora,) = _tudo(fila)
    assert (fora["jogo"], fora["memoria"]) == (None, False)


def test_a_porta_diz_o_jogo_em_cena_a_janela(curto):
    bus = EventBus()
    porta = Porta(curto / "mods.sock", bus, escritor=None, o_jogo_escreve=lambda u, c: False,
                  uniq_do_posto=lambda: UM, apelidos=ApelidosQueLembram())
    assert porta.agora_de("x") == estado_vazio_dos_acessorios("x")
    bus.publish(EventTopic.JOGO_IDENTIDADE, {"chave": JOGO_E23})
    assert porta.agora_de("x")["jogo"] == JOGO_E23


@pytest.mark.parametrize("torto", [
    {"valores": {"n": 10**400}}, {"maximos": {"n": 10**400}}, {"nivel": 10**400},
    *({"aparelhos": [{"id": "a", "nome": "A", "controles": [
        {"id": "a", "tipo": "deslizante", "valor": valor, "minimo": 0, "maximo": 9, "passo": 1,
         **faixa}]}]} for valor, faixa in (
             (1, {"minimo": -1e308, "maximo": 1e308}), (1, {"minimo": -10**308, "maximo": 10**308}),
             (10**400, {})))])
def test_o_numero_que_nao_cabe_e_recusado_sem_derrubar_a_conexao(torto):
    with contextlib.suppress(RecusaError):
        assert "10000" not in str(estado_dos_acessorios("m", {"ligado": True, **torto}))
    barra = mf.BarraDoAparelho(id="a", rotulo="A", minimo=0, maximo=9, passo=1)
    assert not barra.valor_na_faixa(10**400) and barra.valor_na_faixa(9)


def test_as_linhas_cortam_no_teto():
    from hefesto_dualsense4unix.mods.porta import (
        LINHAS_DO_AGORA,
        RecusaError,
        estado_dos_acessorios,
    )

    linhas = [{"rotulo": f"Linha {n}", "valor": "coração, 92 bpm"} for n in range(9)]
    estado = estado_dos_acessorios("m", {"linhas": linhas, "presentes": ["pulso"] * 2})
    assert len(estado["linhas"]) == LINHAS_DO_AGORA == 6
    assert estado["presentes"] == ["pulso"]
    assert "linhas" not in estado_dos_acessorios("m", {})
    with pytest.raises(RecusaError, match="rótulo de uma linha"):
        estado_dos_acessorios("m", {"linhas": [{"rotulo": "x" * 21, "valor": "y"}]})


def test_o_pedaco_linhas_pinta_o_que_a_extensao_publicou():
    estado = {"ligado": True, "linhas": [{"rotulo": "Último", "valor": "coração, 92 bpm"},
                                         {"rotulo": "Sentem", "valor": "<b>Cosmic Red</b>"}]}
    html = exp.agora_html(["nivel", "linhas"], estado)
    assert re.findall(r'<span class="ja-rot">([^<]*)</span>', html)[-2:] == ["Último", "Sentem"]
    assert re.findall(r'<span class="ja-par-valor">([^<]*)</span>', html)[0] == "coração, 92 bpm"
    for regra in (".ja-linhas {", ".ja-par {", ".ja-par > span {"):
        assert regra in exp.CSS
    assert "text-overflow:ellipsis" in exp.CSS.split(".ja-par > span {")[1].split("}")[0]
    assert "&lt;b&gt;Cosmic Red" in html
    parada = exp.agora_html(["nivel", "linhas"], {**estado, "ligado": False})
    assert "Último" not in parada and exp.SEM_VALOR in parada
    faixa = exp.agora_html(["linhas"], estado)
    assert re.findall(r'<span class="fx-par"><span>([^<]*)</span>', faixa) == ["Último", "Sentem"]
    assert "&lt;b&gt;Cosmic Red" in faixa and "ja-linhas" not in faixa
    assert "Último" not in exp.agora_html(["linhas"], {**estado, "ligado": False})
    assert Manifesto.model_validate(_manifesto_e4(agora=["linhas"])).agora == ["linhas"]


def test_o_manifesto_confere_o_presente_e_a_memoria():
    m = Manifesto.model_validate(_manifesto_e4(opcoes=[PULSO_E23]))
    assert m.opcoes[0].aparece_com == {"@presente": "pulso"}
    for ruim, frase in ((1, "valendo 1"), ([], "valendo []"), ("x" * 41, "até 40 letras")):
        with pytest.raises(ValidationError, match=re.escape(frase)):
            Manifesto.model_validate(
                _manifesto_e4(opcoes=[{**PULSO_E23, "aparece_com": {"@presente": ruim}}]))
    with pytest.raises(ValidationError,
                       match=re.escape("pede a permissão publicar:acessorios.estado")):
        Manifesto.model_validate(_manifesto_e4(opcoes=[PULSO_E23], permissoes=[]))
    with pytest.raises(ValidationError, match=re.escape("pede a permissão ler:jogo.memoria")):
        Manifesto.model_validate(_manifesto_e4(opcoes=[CHAVE_E23]))
    with pytest.raises(ValidationError, match="não tem padrão"):
        Manifesto.model_validate(_manifesto_e4(opcoes=[{**CHAVE_E23, "padrao": True}],
                                            permissoes=[ESTADO, MEMORIA]))


@pytest.fixture
def janela_e23(lar, ctx, tmp_path, monkeypatch):
    a07 = _a07()
    a07._MEXIDA.limpar()
    monkeypatch.setattr(a07, "_AGORA", a07._Agora())
    monkeypatch.setattr(a07, "_VIVA", a07._Viva())
    monkeypatch.setattr(a07, "_anticheat_de", lambda jogo: "")
    _instalar(ctx, _fonte(tmp_path, permissoes=(ESTADO, MEMORIA), opcoes=[CHAVE_E23, PULSO_E23]))

    def abrir(ponte):
        return str(a07.configurar_modificacao(ctx, {"v": "toque"}, ponte)["blocos"]["#mod-janela"])

    yield a07, abrir
    a07._MEXIDA.limpar()


def _chave_da_memoria(html):
    achado = re.search(r'<span class="([^"]*)" data-gesto="memoria-do-jogo-da-modificacao"'
                       r'[^>]*>.*?<span class="txt">([^<]*)</span>', html)
    return (achado.group(1), achado.group(2)) if achado else None


def _ligada_e23():
    from hefesto_dualsense4unix.integrations.leitor_do_estado import (
        ChavesDaMemoria,
        arquivo_das_chaves,
    )

    return ChavesDaMemoria(arquivo_das_chaves()).ligada(JOGO_E23)


TRILHAS_E23 = "D-2012-A-JANELA-DO-IMERSAO-LIMPA-NA-DIRECAO-A"


def _perfil_e23(ctx, classe=JOGO_E23, nome="Jogo E23"):
    save_profile(Profile(name=nome, match=MatchCriteria(window_class=[classe])), origem="régua")
    ctx.state["active_profile"] = nome


def test_a_memoria_liga_e_desliga_o_jogo_do_perfil_em_uso(janela_e23, ctx):
    a07, abrir = janela_e23
    ponte = _PonteE4({"ligado": True, "jogo": JOGO_E23})
    assert _chave_da_memoria(abrir(ponte)) is None, (
        TRILHAS_E23, "sem perfil de jogo em uso, a chave da memória ficou pelo jogo em cena")
    _perfil_e23(ctx)
    assert _chave_da_memoria(abrir(_PonteE4({"ligado": True}))) == ("nj-tog", "Desligado"), (
        TRILHAS_E23, "com o perfil do jogo em uso, a chave da memória esperou o jogo abrir")
    carga = a07.memoria_do_jogo_da_modificacao(ctx, {"v": "toque"}, ponte)
    assert _ligada_e23() and _chave_da_memoria(exp.janela_pintada(carga["blocos"])) == (
        "nj-tog ligado", "Ligado")
    a07.memoria_do_jogo_da_modificacao(ctx, {"v": "toque"}, ponte)
    assert not _ligada_e23()


def test_com_anticheat_o_primeiro_clique_mostra_o_aviso(janela_e23, ctx, monkeypatch):
    from hefesto_dualsense4unix.integrations.leitor_do_estado import (
        ChavesDaMemoria,
        arquivo_das_chaves,
    )

    a07, abrir = janela_e23
    monkeypatch.setattr(a07, "_anticheat_de", lambda jogo: "EasyAntiCheat")
    _perfil_e23(ctx)
    ponte = _PonteE4({"ligado": True})
    abrir(ponte)
    armada = a07.memoria_do_jogo_da_modificacao(ctx, {"v": "toque"}, ponte)
    html = exp.janela_pintada(armada["blocos"])
    assert _chave_da_memoria(html) == ("nj-tog pede", exp.ROTULO_DO_SIM) and not _ligada_e23()
    assert "EasyAntiCheat" in html
    a07.memoria_do_jogo_da_modificacao(ctx, {"v": "toque"}, ponte)
    assert ChavesDaMemoria(arquivo_das_chaves()).liberada(JOGO_E23, "EasyAntiCheat")


OUTRO_E23 = "steam_app_9900002"


NATIVO_E23 = {"id": "nativo", "rotulo": "Jogo", "tipo": "nativo"}


IDENTIDADE_E23 = "ler:jogo.identidade"


def test_a_memoria_grava_a_chave_do_jogo_do_perfil_e_nao_a_do_jogo_em_cena(janela_e23, ctx):
    from hefesto_dualsense4unix.integrations.leitor_do_estado import (
        ChavesDaMemoria,
        arquivo_das_chaves,
    )

    a07, abrir = janela_e23
    _perfil_e23(ctx)
    ponte = _PonteE4({"ligado": True, "jogo": OUTRO_E23})
    abrir(ponte)
    a07.memoria_do_jogo_da_modificacao(ctx, {"v": "toque"}, ponte)
    assert _ligada_e23() and not ChavesDaMemoria(arquivo_das_chaves()).ligada(OUTRO_E23), (
        "D-2012-A-JANELA-DA-EXTENSAO-SEGUE-O-PERFIL-ATIVO",
        "a chave da memória foi ao jogo em cena, não ao jogo da janela")
    _perfil_e23(ctx, "firefox", "Navegação")
    abrir(ponte)
    with pytest.raises(RuntimeError, match=re.escape(a07.SEM_JOGO_NA_JANELA)):
        a07.memoria_do_jogo_da_modificacao(ctx, {"v": "toque"}, ponte)
    assert _ligada_e23()


def test_o_manifesto_confere_a_chave_do_jogo_nativo(lar, tmp_path):
    from hefesto_dualsense4unix.mods import opcoes

    certo = Manifesto.model_validate(_manifesto_e4(opcoes=[NATIVO_E23],
                                                   permissoes=[ESTADO, IDENTIDADE_E23]))
    assert certo.opcoes[0].tipo == "nativo"
    for opcoes_, permissoes, frase in (
            ([NATIVO_E23, {**NATIVO_E23, "id": "outro"}], [ESTADO, IDENTIDADE_E23],
             "mais de uma chave do jogo nativo"),
            ([NATIVO_E23], [ESTADO], "pede a permissão ler:jogo.identidade"),
            ([{**NATIVO_E23, "padrao": True}], [ESTADO, IDENTIDADE_E23], "não tem padrão")):
        with pytest.raises(ValidationError, match=re.escape(frase)):
            Manifesto.model_validate(_manifesto_e4(opcoes=opcoes_, permissoes=permissoes))
    with pytest.raises(InstalacaoRecusadaError, match="chave do jogo nativo"):
        opcoes.guardar(certo, "nativo", False, lar)


@pytest.fixture
def janela_do_nativo(lar, ctx, tmp_path, monkeypatch):
    a07 = _a07()
    a07._MEXIDA.limpar()
    monkeypatch.setattr(a07, "_AGORA", a07._Agora())
    monkeypatch.setattr(a07, "_VIVA", a07._Viva())
    _instalar(ctx, _fonte(tmp_path, permissoes=(ESTADO, IDENTIDADE_E23, MEMORIA),
                          opcoes=[NATIVO_E23, CHAVE_E23, PULSO_E23]))

    def abrir(ponte):
        return str(a07.configurar_modificacao(ctx, {"v": "toque"}, ponte)["blocos"]["#mod-janela"])

    yield a07, abrir
    a07._MEXIDA.limpar()


def test_a_chave_do_nativo_troca_a_do_jogo_do_perfil_e_o_segundo_clique_devolve(
        janela_do_nativo, ctx):
    a07, abrir = janela_do_nativo
    _perfil_e23(ctx)
    ponte = _PonteE4({"ligado": True, "jogo": OUTRO_E23})
    abrir(ponte)
    a07.nativo_do_jogo_da_modificacao(ctx, {"v": "toque"}, ponte)
    assert escada_de_rotas.jogos_desligados() == {"9900001"}, (
        TRILHAS_E23, "a chave do jogo nativo não desligou o jogo da janela")
    a07.nativo_do_jogo_da_modificacao(ctx, {"v": "toque"}, ponte)
    assert escada_de_rotas.trilha_ligada("9900001")


def test_a_chave_do_nativo_sem_appid_ou_sem_jogo_recusa_sem_gravar(
        janela_do_nativo, ctx, monkeypatch):
    a07, abrir = janela_do_nativo
    ponte = _PonteE4({"ligado": True})
    _perfil_e23(ctx, "firefox", "Navegação")
    abrir(ponte)
    with pytest.raises(RuntimeError, match=re.escape(a07.SEM_JOGO_NA_JANELA)):
        a07.nativo_do_jogo_da_modificacao(ctx, {"v": "toque"}, ponte)
    monkeypatch.setattr(a07, "_o_jogo_do_perfil", lambda nome: "jogo:retro:mario" if nome else "")
    abrir(ponte)
    with pytest.raises(RuntimeError, match=re.escape("Este jogo não abre pela Steam.")):
        a07.nativo_do_jogo_da_modificacao(ctx, {"v": "toque"}, ponte)
    assert not escada_de_rotas.caminho_das_chaves().exists()


def test_as_trilhas_do_estado_chegam_a_janela_e_a_forma_torta_recusa(curto):
    trilhas = {"jogo": "em_espera", "memoria": "desligada", "universal": "agindo"}
    for torta in ({"jogo": "talvez", "memoria": "desligada", "universal": "agindo"},
                  {"jogo": "agindo"}, ["agindo"],
                  {**trilhas, "outra": "agindo"}):
        with pytest.raises(RecusaError, match="as trilhas"):
            estado_dos_acessorios("m", {"ligado": True, "trilhas": torta})
    assert "trilhas" not in estado_dos_acessorios("m", {"ligado": True})

    async def corrida():
        porta = await _porta(curto, EventBus())
        a = await _entrar(curto, "ficha-a", {"ligado": True, "trilhas": trilhas})
        try:
            assert porta.agora_de("acessorios")["trilhas"] == trilhas, (
                "D-2012-O-QUE-AGE-EM-TRES-SELOS", "as trilhas não chegaram à janela")
            torto = await asyncio.to_thread(
                a.pedir, "acessorios.estado", {"ligado": True, "trilhas": {"jogo": "talvez"}})
            assert "as trilhas" in torto["error"]["message"]
            assert porta.agora_de("acessorios")["trilhas"] == trilhas
        finally:
            a.fechar()
            await porta.parar()

    asyncio.run(corrida())


SELOS_E23 = "D-2012-O-QUE-AGE-EM-TRES-SELOS"


PILULAS_E23 = "D-2012-AS-CHAVES-DAS-TRILHAS-SAO-PILULAS"


FORCA_E23 = {"id": "forca", "rotulo": "Intensidade", "tipo": "deslizante", "minimo": 0,
             "maximo": 100, "passo": 5, "padrao": 100, "unidade": "%", "lugar": "topo",
             "grupo": "Sentidos"}


TRILHAS_DE_ESPERA = {"jogo": "em_espera", "memoria": "desligada", "universal": "agindo"}


@pytest.fixture
def janela_dos_selos(lar, ctx, tmp_path, monkeypatch):
    a07 = _a07()
    a07._MEXIDA.limpar()
    monkeypatch.setattr(a07, "_AGORA", a07._Agora())
    monkeypatch.setattr(a07, "_VIVA", a07._Viva())
    monkeypatch.setattr(a07, "_anticheat_de", lambda jogo: "")
    _instalar(ctx, _fonte(tmp_path, permissoes=(ESTADO, IDENTIDADE_E23, MEMORIA),
                          opcoes=[NATIVO_E23, CHAVE_E23, FORCA_E23, PULSO_E23],
                          extra={"agora": ["linhas"]}))
    _perfil_e23(ctx)

    def abrir(ponte):
        return str(a07.configurar_modificacao(ctx, {"v": "toque"}, ponte)["blocos"]["#mod-janela"])

    yield a07, abrir
    a07._MEXIDA.limpar()


def _selos(html):
    return [(t, classe, gesto, diz) for classe, t, gesto, diz in re.findall(
        r'class="modo-auto mj-selo([^"]*)"[^>]*?data-trilha="(\w+)"'
        r'(?: data-gesto="([^"]+)")?[^>]*>.*?<span class="mj-selo-diz">([^<]*)</span>', html)]


def _faixa_dos_selos(html):
    achado = re.search(r'<div class="mj-selos" id="mod-selos">(.*?)</div>\s*<div class="ja-corpo',
                       html, re.S)
    return achado.group(1) if achado else ""


def test_os_tres_selos_dizem_o_que_age_com_as_chaves_e_a_intensidade(janela_dos_selos):
    _, abrir = janela_dos_selos
    estado = {"ligado": True, "jogo": JOGO_E23, "trilhas": dict(TRILHAS_DE_ESPERA),
              "situacao": {"estado": "tocando", "frase": "Tocando o ajuste do jogo"},
              "linhas": [{"rotulo": "Tensão da cena", "valor": "Alta"},
                         {"rotulo": "Estilo", "valor": "Terror"}]}
    html = abrir(_PonteE4(estado))
    selos = _selos(html)
    assert [s[0] for s in selos] == ["jogo", "memoria", "universal"], (SELOS_E23, selos)
    assert [s[3] for s in selos] == ["Em espera", "Desligada", "Agindo"], (SELOS_E23, selos)
    assert ["agindo" in s[1] for s in selos] == [False, False, True], (
        SELOS_E23, "aceso não é só o selo que age", selos)
    assert [s[2] for s in selos] == [exp.GESTO_DO_NATIVO, exp.GESTO_DA_MEMORIA, ""], (
        PILULAS_E23, "a chave não mora na pílula da trilha", selos)
    assert html.count(f'data-gesto="{exp.GESTO_DA_MEMORIA}"') == 1, (
        PILULAS_E23, "a chave da memória ficou também na barra")
    faixa = _faixa_dos_selos(html)
    assert 'data-v="toque:forca"' in faixa and html.count('data-v="toque:forca"') == 1, (
        TRILHAS_E23, "a Intensidade não subiu à faixa dos selos, ou ficou também na barra")
    assert "Tocando" not in html and "Tensão da cena" not in html and "fx-par" not in html, (
        TRILHAS_E23, "a faixa com trilhas repete a situação e os pares")


def test_trocar_as_trilhas_redesenha_os_selos_da_janela_aberta(janela_dos_selos, ctx):
    a07, abrir = janela_dos_selos
    ponte = _PonteE4({"ligado": True, "jogo": JOGO_E23, "trilhas": dict(TRILHAS_DE_ESPERA)})
    abrir(ponte)
    ponte.estado["trilhas"] = {"jogo": "agindo", "memoria": "agindo", "universal": "em_espera"}
    a07._AGORA.ler("toque", ponte)
    selos = _selos(exp.janela_pintada(a07._a_pintura_agora(ctx)["blocos"]))
    assert ["agindo" in s[1] for s in selos] == [True, True, False], (
        SELOS_E23, "as trilhas novas não redesenharam a janela, ou o núcleo escolheu uma", selos)


def test_fora_de_cena_nenhum_selo_age_e_cada_chave_diz_o_guardado(janela_dos_selos):
    _, abrir = janela_dos_selos
    agindo = {"jogo": "agindo", "memoria": "agindo", "universal": "agindo"}
    selos = _selos(abrir(_PonteE4({"ligado": True, "jogo": OUTRO_E23, "trilhas": agindo})))
    assert [s[3] for s in selos] == ["Em espera", "Desligada", "Em espera"], (
        SELOS_E23, "o selo de outro jogo disse o que age no jogo em cena", selos)
    assert not any("agindo" in s[1] for s in selos)
    parada = _selos(abrir(_PonteE4({"ligado": False})))
    assert [s[3] for s in parada] == ["Em espera", "Desligada", "Em espera"]


def test_calado_o_selo_aceso_espera_com_a_frase_na_dica(janela_dos_selos):
    _, abrir = janela_dos_selos
    html = abrir(_PonteE4({"ligado": True, "jogo": JOGO_E23, "trilhas": dict(TRILHAS_DE_ESPERA),
                           "situacao": {"estado": "calado", "frase": "O jogo vibra sozinho"}}))
    universal = re.search(r'<span class="modo-auto mj-selo[^"]*"[^>]*data-trilha="universal"'
                          r'[^>]*>', html)
    assert universal and 'data-dica="O jogo vibra sozinho"' in universal.group(0), (
        TRILHAS_E23, "a frase do Calado não foi à dica do selo")
    assert _selos(html)[2][3] == "Em espera" and "Calado" not in html


GENERO_E23 = "D-2112-O-SELO-DIZ-DESLIGADO-NO-GENERO-DELE-E-TODO-JOGO-ESPERA"


def test_o_selo_diz_desligado_no_genero_dele_e_na_janela_de_todo_jogo_o_jogo_espera(
        janela_dos_selos, ctx):
    a07, abrir = janela_dos_selos
    ponte = _PonteE4({"ligado": False})
    abrir(ponte)
    selos = _selos(exp.janela_pintada(
        a07.nativo_do_jogo_da_modificacao(ctx, {"v": "toque"}, ponte)["blocos"]))
    assert [s[3] for s in selos] == ["Desligado", "Desligada", "Em espera"], (
        GENERO_E23, "o selo Jogo desligado não concorda com o rótulo", selos)
    calado = {"jogo": "desligada", "memoria": "desligada", "universal": "desligada"}
    vivos = _selos(abrir(_PonteE4({"ligado": True, "jogo": JOGO_E23, "trilhas": calado})))
    assert [s[3] for s in vivos] == ["Desligado", "Desligada", "Desligado"], (GENERO_E23, vivos)
    ctx.state["active_profile"] = ""
    todo = _selos(abrir(ponte))
    assert [(s[2], s[3]) for s in todo] == [("", "Em espera"), ("", "Desligada"),
                                            ("", "Em espera")], (
        GENERO_E23, "na janela de todo jogo o selo Jogo negou a chave que nasce ligada", todo)


def test_o_manifesto_aceita_uma_opcao_no_topo_e_so_deslizante():
    perm = [ESTADO]
    certo = Manifesto.model_validate(_manifesto_e4(opcoes=[FORCA_E23], permissoes=perm))
    assert certo.opcoes[0].lugar == "topo"
    for opcoes_, frase in (([FORCA_E23, {**FORCA_E23, "id": "outra"}], "mais de uma opção no topo"),
                           ([{**PULSO_E23, "lugar": "topo"}], "só o deslizante mora no topo")):
        with pytest.raises(ValidationError, match=re.escape(frase)):
            Manifesto.model_validate(_manifesto_e4(opcoes=opcoes_, permissoes=perm))


def _linhas_das_opcoes(html):
    return set(re.findall(r'data-gesto="guardar-opcao-da-modificacao" data-v="toque:([^":]+)',
                          html))


def test_a_linha_do_presente_some_e_volta(janela_e23, ctx):
    a07, abrir = janela_e23
    ponte = _PonteE4({"ligado": True, "presentes": ["pulso"]})
    assert "efeito-pulso" in _linhas_das_opcoes(abrir(ponte))
    ponte.estado["presentes"] = ["tiro"]
    a07._AGORA.ler("toque", ponte)
    sem = exp.janela_pintada(a07._a_pintura_agora(ctx)["blocos"])
    assert "efeito-pulso" not in _linhas_das_opcoes(sem)
    ponte.estado["presentes"] = ["pulso", "tiro"]
    a07._AGORA.ler("toque", ponte)
    assert "efeito-pulso" in _linhas_das_opcoes(
        exp.janela_pintada(a07._a_pintura_agora(ctx)["blocos"]))


def test_a_memoria_nao_se_grava_no_arquivo_das_opcoes(janela_e23, lar):
    from hefesto_dualsense4unix.mods import opcoes

    manifesto = manifesto_instalado("toque", lugares=lar)
    opcoes.guardar(manifesto, "efeito-pulso", False, lar)
    assert "memoria" not in opcoes.caminho("toque", lar).read_text(encoding="utf-8")
    with pytest.raises(InstalacaoRecusadaError, match="chave da memória do jogo"):
        opcoes.guardar(manifesto, "memoria", True, lar)


def test_o_tique_com_a_janela_aberta_nao_rele_as_instaladas(janela_e23, ctx, monkeypatch):
    a07, abrir = janela_e23
    abrir(_PonteE4({"ligado": True, "presentes": ["pulso"]}))
    lidas = []
    ler = a07._ler_as_instaladas
    monkeypatch.setattr(a07, "_ler_as_instaladas", lambda: lidas.append(1) or ler())
    monkeypatch.setattr(a07, "TTL_DO_REGISTRO_S", 3600.0)
    for _ in range(5):
        a07._a_pintura_agora(ctx)
    assert len(lidas) <= 1


RITMOS = {"Suave": {"cps_inicio": 2, "cps_teto": 8, "tempo_ate_o_teto": 5, "curso_ate_o_teto": 7},
          "Médio": {"cps_inicio": 4, "cps_teto": 15, "tempo_ate_o_teto": 3,
                    "curso_ate_o_teto": 5},
          "Rápido": {"cps_inicio": 10, "cps_teto": 30, "tempo_ate_o_teto": 1,
                     "curso_ate_o_teto": 4}}


CURVA = {"id": "ritmo", "rotulo": "Ritmo", "tipo": "curva", "grupo": "Auto-clique",
         "eixo": "acelera", "inicio": "cps_inicio", "teto": "cps_teto",
         "tempo": "tempo_ate_o_teto", "curso": "curso_ate_o_teto", "conjuntos": RITMOS}


CURSO = _faixa("curso_ate_o_teto", "Curso", (1, 10, 1, 5), degraus=10,
               aparece_com={"acelera": "Pela força"})


def _opcoes():
    lista = copy.deepcopy(PAR)
    lista[3]["aparece_com"] = {"acelera": "Pelo tempo"}
    return [*copy.deepcopy(DA_JANELA), lista[0], copy.deepcopy(CURVA), *lista[1:],
            copy.deepcopy(CURSO)]


def _manifesto_e24(lista=None):
    return Manifesto.model_validate({
        "id": AUTO, "nome": "Auto-clique", "versao": "1.0.0", "api": ">=2,<3",  # (noqa-acento)
        "licenca": "MIT", "tipos": ["processo"], "processo": {"executar": ["python3", "x.py"]},
        "permissoes": ["publicar:acessorios.estado"],  # (noqa-acento)
        "opcoes": lista if lista is not None else _opcoes(), **ARRANJO})  # (noqa-acento)


def test_a_curva_do_rascunho_passa_com_os_ritmos():
    curva = next(o for o in _manifesto_e24().opcoes if o.id == "ritmo")
    assert list(curva.ritmos) == ["Suave", "Médio", "Rápido"]
    assert curva.ritmos["Médio"]["cps_teto"] == 15


def _torta(como):
    lista = _opcoes()
    curva = next(o for o in lista if o["id"] == "ritmo")
    if como == "fora-da-faixa":
        curva["conjuntos"]["Rápido"]["cps_teto"] = 40
    elif como == "teto-escolha":
        curva["teto"] = "acelera"
    elif como == "cruza":
        curva["conjuntos"]["Suave"]["cps_inicio"] = 9
    elif como == "sem-o-par":
        for o in lista:
            o.pop("nunca_acima_de", None)
            o.pop("nunca_abaixo_de", None)
    elif como == "eixo":
        curva["eixo"] = "cps_inicio"
    return lista


@pytest.mark.parametrize(("como", "frase"), [
    ("fora-da-faixa", "fora da faixa"), ("teto-escolha", "'acelera' não é um deslizante"),
    ("cruza", "cruza o par"), ("sem-o-par", "não são um par"), ("eixo", "não é uma escolha")])
def test_a_curva_torta_recusa_com_o_id(como, frase):
    with pytest.raises(ValidationError, match="ritmo") as recusa:
        _manifesto_e24(_torta(como))
    assert frase in str(recusa.value)


def _abrir_e24(janela, estado=None):
    a07, instalar, abrir = janela
    instalar(mod_id=AUTO, opcoes=_opcoes(), **ARRANJO)
    a07._MEXIDA.limpar()
    a07._MEXIDA.aba = "Auto-clique"
    ponte = _PonteE4(estado or {})
    return a07, ponte, exp.janela_pintada(abrir(ponte, mod_id=AUTO)["blocos"])


def _pega(html, papel):
    achado = re.search(rf'class="mj-pega" data-papel="{papel}"[^>]*style="left:([\d.]+)%;'
                       r'top:([\d.]+)%"', html)
    assert achado
    return float(achado.group(1)), float(achado.group(2))


def _aceso(html):
    return re.findall(rf'class="on" aria-pressed="true" data-gesto="{exp.GESTO_DA_OPCAO}" '
                      rf'data-v="{AUTO}:ritmo:([^"]+)"', html)


def test_o_desenho_poe_as_pegas_nos_valores_e_substitui_os_deslizantes(janela, ctx):
    a07, ponte, html = _abrir_e24(janela)
    assert _pega(html, "inicio") == (0, round(100 - 4 / 30 * 100, 2))
    assert _pega(html, "teto") == (30, 50)
    assert ">15 /s · 3 s</span>" in html and ">4 /s</span>" in html
    for movido in ("cps_inicio", "cps_teto", "tempo_ate_o_teto"):
        assert f'id="mod-op-{movido}"' not in html
        assert f'data-v="{AUTO}:{movido}" aria-label' in html
    assert (re.findall(r'class="mj-pega" data-papel="\w+" ([^ ]+) ', html) == [
        'aria-hidden="true"'] * 2)
    assert 'id="mod-op-acelera"' in html
    assert ">Tempo</span>" in html and ">2,5 s</span>" in html
    assert _aceso(html) == ["Médio"]
    a07.guardar_opcao_da_modificacao(ctx, {"v": f"{AUTO}:acelera", "valor": "Pela força",
                                           "evento": "change"}, ponte)
    forca = _pintura(a07, ctx)
    assert ">Força do gatilho</span>" in forca
    assert all(f">{m}</span>" in forca for m in ("Solto", "Meio", "Fundo"))
    assert _pega(forca, "inicio")[0] == 10 and _pega(forca, "teto")[0] == 50
    assert ">15 /s · 5/10</span>" in forca


def test_o_alto_do_desenho_e_o_maximo_que_o_estado_publica(janela):
    _a07, _ponte, html = _abrir_e24(janela, {"maximos": {"cps_teto": 20}})
    assert re.search(r'<div class="mj-cv-ty">.*?<span style="bottom:100.00%">20</span>', html)
    assert _pega(html, "teto") == (30, 25)
    assert 'data-papel="teto" min="1" max="20"' in html


OPCOES_DITAS = [
    {"id": "liga", "rotulo": "Chave", "tipo": "ligado", "padrao": True},
    {"id": "forca", "rotulo": "Força", "tipo": "deslizante", "minimo": 0, "maximo": 200,
     "passo": 10, "padrao": 100},
    {"id": "piso", "rotulo": "Piso", "tipo": "deslizante", "minimo": 0, "maximo": 10, "passo": 1,
     "padrao": 2, "nunca_acima_de": "alto"},
    {"id": "alto", "rotulo": "Alto", "tipo": "deslizante", "minimo": 0, "maximo": 10, "passo": 1,
     "padrao": 8},
    {"id": "gatilhos", "rotulo": "Gatilhos", "tipo": "ligado", "padrao": False},
    {"id": "toque", "rotulo": "Toque", "tipo": "escolha", "escolhas": ["Pausa", "Mapa"]},
    {"id": "luz", "rotulo": "Luz", "tipo": "cor", "padrao": "#112233"},
    {"id": "onde", "rotulo": "Onde", "tipo": "endereco"}]


def _manifesto_dos_ditos(lugares, **mais):
    manifesto = Manifesto.model_validate({
        "id": "exemplo", "nome": "Exemplo", "versao": "0.1.0", "api": ">=2,<3", "licenca": "MIT",
        "tipos": ["processo"], "processo": {"executar": ["python3", "ponte.py"]},
        "opcoes": OPCOES_DITAS, "chave": "liga", "permissoes": ["publicar:acessorios.estado"], **mais})
    opcoes.caminho(manifesto.id, lugares).parent.mkdir(parents=True, exist_ok=True)
    return manifesto


def _adotar(manifesto, lugares, **ditos):
    marca = opcoes.marca_do_que_vale(manifesto.id, lugares)
    valeu, novos, _marca = opcoes.adotar(manifesto, ditos, lugares, marca)
    assert valeu
    return novos


def test_o_valor_que_a_extensao_diz_vira_a_escolha_guardada_e_o_torto_cai(lar_e1):
    manifesto = _manifesto_dos_ditos(lar_e1)
    novos = _adotar(manifesto, lar_e1, forca=198, gatilhos=True, toque="Mapa", luz="#AABBCC",
                    piso=99, liga=False, onde="http://x.local", outra=1)
    assert novos == {"forca": 200, "gatilhos": True, "toque": "Mapa", "luz": "#aabbcc"}
    lidas = opcoes.ler(manifesto, lar_e1)
    assert {k: lidas[k] for k in novos} == novos
    assert (lidas["liga"], lidas["piso"], lidas["onde"]) == (True, 2, "")
    agora = json.loads(opcoes.caminho_do_que_vale("exemplo", lar_e1).read_text("utf-8"))
    assert agora["forca"] == 200


def test_o_valor_igual_ao_guardado_nao_regrava(lar_e1):
    manifesto = _manifesto_dos_ditos(lar_e1)
    assert _adotar(manifesto, lar_e1, forca=198)
    antes = opcoes.marca_do_que_vale("exemplo", lar_e1)
    assert _adotar(manifesto, lar_e1, forca=198, gatilhos=False) == {}
    assert opcoes.marca_do_que_vale("exemplo", lar_e1) == antes


def test_o_par_que_se_cruza_nos_ditos_cai_inteiro_e_o_resto_vale(lar_e1):
    manifesto = _manifesto_dos_ditos(lar_e1)
    assert _adotar(manifesto, lar_e1, piso=9, alto=3, forca=50) == {"forca": 50}
    assert _adotar(manifesto, lar_e1, piso=9, alto=10) == {"piso": 9, "alto": 10}


def test_o_valor_dito_vai_ao_jogo_em_cena_so_na_opcao_que_ele_tem_propria(lar_e1):
    manifesto = _manifesto_dos_ditos(lar_e1)
    opcoes.guardar(manifesto, "forca", 50, lar_e1, jogo=JOGO_E23)
    opcoes.deixar_o_em_cena("exemplo", lar_e1, JOGO_E23, manifesto)
    assert _adotar(manifesto, lar_e1, forca=70, gatilhos=True) == {"forca": 70, "gatilhos": True}
    padrao = opcoes.ler(manifesto, lar_e1)
    assert (padrao["forca"], padrao["gatilhos"]) == (100, True)
    assert opcoes.do_jogo(manifesto, JOGO_E23, lar_e1) == {"forca": 70}


def test_a_escolha_feita_no_meio_segura_o_valor_dito(lar_e1):
    manifesto = _manifesto_dos_ditos(lar_e1)
    velha = opcoes.marca_do_que_vale("exemplo", lar_e1)
    opcoes.guardar(manifesto, "forca", 30, lar_e1)
    assert opcoes.adotar(manifesto, {"forca": 90}, lar_e1, velha) == (False, {}, None)
    assert opcoes.ler(manifesto, lar_e1)["forca"] == 30


def test_quem_grava_a_opcao_espera_a_vez_do_outro_processo(lar_e1):
    manifesto = _manifesto_dos_ditos(lar_e1)
    with opcoes.a_vez_de_gravar(manifesto.id, manifesto.nome, lar_e1):
        fio = threading.Thread(target=opcoes.guardar, args=(manifesto, "forca", 30, lar_e1))
        fio.start()
        fio.join(0.2)
        assert fio.is_alive()
    fio.join(5)
    assert opcoes.ler(manifesto, lar_e1)["forca"] == 30


_SEGURA_A_TRAVA = """import fcntl, os, sys
for lugar in sys.argv[1:]:
    fcntl.flock(os.open(lugar, os.O_RDONLY), fcntl.LOCK_EX)
print("presa", flush=True)
sys.stdin.read()
"""


@contextlib.contextmanager
def _outro_segura(*lugares):
    with subprocess.Popen([sys.executable, "-I", "-c", _SEGURA_A_TRAVA, *map(str, lugares)],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as preso:
        assert preso.stdout.readline() == b"presa\n"
        try:
            yield
        finally:
            preso.stdin.close()
            preso.wait(5)


def _a_trava_das_opcoes(manifesto, lugares):
    with opcoes.a_vez_de_gravar(manifesto.id, manifesto.nome, lugares):
        return instalador.lugar_da_vez(manifesto.id, lugares, "opcoes")


def test_a_extensao_nao_prende_quem_grava_a_opcao(lar_e1, monkeypatch):
    manifesto = _manifesto_dos_ditos(lar_e1)
    monkeypatch.setattr(opcoes, "PRAZO_DA_VEZ_S", 0.0)
    trava = _a_trava_das_opcoes(manifesto, lar_e1)
    assert trava.parent == lar_e1.registro.parent and stat.S_IMODE(trava.stat().st_mode) == 0o600
    with _outro_segura(lar_e1.da_pessoa / "exemplo", lar_e1.da_pessoa):
        opcoes.guardar(manifesto, "forca", 30, lar_e1)
    assert opcoes.ler(manifesto, lar_e1)["forca"] == 30


def test_a_vez_que_nao_chega_recusa_no_prazo_e_nada_grava(lar_e1, monkeypatch):
    manifesto = _manifesto_dos_ditos(lar_e1)
    monkeypatch.setattr(opcoes, "PRAZO_DA_VEZ_S", 0.1)
    trava = _a_trava_das_opcoes(manifesto, lar_e1)
    with _outro_segura(trava), pytest.raises(InstalacaoRecusadaError, match="outra mudança"):
        opcoes.guardar(manifesto, "forca", 30, lar_e1)
    assert opcoes.ler(manifesto, lar_e1)["forca"] == 100


def test_a_trava_nao_segue_um_atalho_posto_no_lugar_dela(lar_e1, tmp_path):
    manifesto = _manifesto_dos_ditos(lar_e1)
    trava = _a_trava_das_opcoes(manifesto, lar_e1)
    trava.unlink()
    trava.symlink_to(tmp_path / "alheio")
    with pytest.raises(InstalacaoRecusadaError, match="não foi gravada"):
        opcoes.guardar(manifesto, "forca", 30, lar_e1)
    assert not (tmp_path / "alheio").exists()


def test_o_parar_tudo_para_mesmo_sem_gravar_a_chave(lar_e1, monkeypatch):
    from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin

    _instalar_e48(lar_e1)
    servico = _Servico(lar_e1, monkeypatch)
    monkeypatch.setattr(opcoes, "PRAZO_DA_VEZ_S", 0.05)
    trava = _a_trava_das_opcoes(manifesto_instalado(MOD_E48, lugares=lar_e1), lar_e1)
    ipc = SimpleNamespace(daemon=servico.daemon, _mod_do_pedido=lambda p: p["mod"])
    with _outro_segura(trava):
        with pytest.raises(ValueError, match="não foi gravada"):
            asyncio.run(IpcHandlersMixin._handle_mods_parar_tudo(ipc, {"mod": MOD_E48}))
        assert servico.paradas == [MOD_E48]
        assert asyncio.run(servico.sup.alternar_a_chave(MOD_E48)) is None
        assert servico.paradas == [MOD_E48, MOD_E48]


def _com_os_ditos(lar_e1, corrida, vez_s):
    manifesto = _manifesto_dos_ditos(lar_e1)

    async def rodar():
        supervisor = _supervisor_rapido(lar_e1)
        supervisor.vez_da_escolha_s = vez_s
        vigiada = supervisor._vigiadas["exemplo"] = sup._Vigiada(
            "exemplo", manifesto=manifesto)
        await corrida(manifesto, supervisor, vigiada)

    asyncio.run(rodar())
    return manifesto


def test_a_escolha_da_pessoa_vale_ate_a_extensao_a_alcancar(lar_e1):
    async def corrida(manifesto, supervisor, vigiada):
        await asyncio.to_thread(opcoes.guardar, manifesto, "forca", 30, lar_e1)
        supervisor.porta.ao_dizer_os_valores("exemplo", {"forca": 100})
        await asyncio.sleep(0.2)
        assert opcoes.ler(manifesto, lar_e1)["forca"] == 30
        supervisor.porta.ao_dizer_os_valores("exemplo", {"forca": 30})
        await asyncio.wait_for(vigiada.adotando, 5)

    manifesto = _com_os_ditos(lar_e1, corrida, 0.6)
    assert opcoes.ler(manifesto, lar_e1)["forca"] == 30


def test_passada_a_vez_da_escolha_vale_o_que_a_extensao_segue_dizendo(lar_e1):
    async def corrida(manifesto, supervisor, vigiada):
        await asyncio.to_thread(opcoes.guardar, manifesto, "forca", 30, lar_e1)
        supervisor.porta.ao_dizer_os_valores("exemplo", {"forca": 100})
        await asyncio.wait_for(vigiada.adotando, 5)
        assert opcoes.ler(manifesto, lar_e1)["forca"] == 100
        supervisor.vez_da_escolha_s = 60
        supervisor.porta.ao_dizer_os_valores("exemplo", {"forca": 80})
        await asyncio.wait_for(vigiada.adotando, 5)
        assert opcoes.ler(manifesto, lar_e1)["forca"] == 80

    _com_os_ditos(lar_e1, corrida, 0.3)


def test_o_arrasto_ao_vivo_e_o_estado_sem_valores_seguram_a_adocao(lar_e1):
    async def corrida(manifesto, supervisor, vigiada):
        supervisor.porta._conexoes_de = lambda _mod: [object()]
        assert supervisor.porta.opcao_viva("exemplo", "forca", 60)
        supervisor.porta.ao_dizer_os_valores("exemplo", {"forca": 60})
        await asyncio.sleep(0.15)
        assert opcoes.ler(manifesto, lar_e1)["forca"] == 100
        supervisor.porta.ao_dizer_os_valores("exemplo", {})
        await asyncio.wait_for(vigiada.adotando, 5)
        assert opcoes.ler(manifesto, lar_e1)["forca"] == 100

    _com_os_ditos(lar_e1, corrida, 0.5)


def test_o_estado_leva_os_valores_e_o_torto_cai_sem_derrubar():
    dito = {"forca": 3, "nome": "x" * 201, "Torta!": 1, "lista": [1], "sem": None,
            "nan": float("nan"), "ok": True}
    assert estado_dos_acessorios("m", {"valores": dito})["valores"] == {"forca": 3, "ok": True}
    cheio = estado_dos_acessorios("m", {"valores": {f"o{i}": i for i in range(40)}})
    assert len(cheio["valores"]) == 32
    assert "valores" not in estado_dos_acessorios("m", {})
    with pytest.raises(RecusaError, match="valores"):
        estado_dos_acessorios("m", {"valores": ["forca"]})


def test_a_porta_entrega_os_valores_ditos_e_esvazia_quando_a_extensao_sai():
    porta = porta_mod.Porta.__new__(porta_mod.Porta)
    ditos = []
    porta.ao_dizer_os_valores = lambda mod, valores: ditos.append((mod, valores))
    porta._series, porta._estados_dos_acessorios = {}, {}
    con = SimpleNamespace(deu_o_estado=False, sessao=SimpleNamespace(
        mod_id="exemplo", permissoes=frozenset({"publicar:acessorios.estado"}),
        acoes_dos_aparelhos=frozenset()))
    porta._estado_dos_acessorios(con, {"ligado": True, "valores": {"forca": 5}})
    porta._estado_dos_acessorios(con, {"ligado": True})
    porta._esvaziar_o_estado(con)
    assert ditos == [("exemplo", {"forca": 5}), ("exemplo", {}), ("exemplo", {})]


def test_a_janela_aberta_mostra_o_valor_que_a_extensao_disse(janela, ctx, lar):
    a07, _ponte, html = _abrir_e24(janela)
    manifesto = ler_manifesto(lar.codigo / AUTO, exigir_api=False)
    assert _pega(html, "teto") == (30, 50)
    assert _adotar(manifesto, lar, cps_teto=20) == {"cps_teto": 20}
    assert _pega(_pintura(a07, ctx), "teto")[1] != 50


def test_o_ritmo_grava_os_numeros_dele_e_o_chip_aceso_segue_os_valores(janela, ctx, lar):
    a07, ponte, _html = _abrir_e24(janela)
    m = ler_manifesto(lar.codigo / AUTO, exigir_api=False)
    a07.guardar_opcao_da_modificacao(ctx, {"v": f"{AUTO}:ritmo:Rápido", "evento": "click",
                                           "tipo": "button"}, ponte)
    agora = opcoes.ler(m, lar)
    assert [agora[k] for k in RITMOS["Rápido"]] == [10, 30, 1, 4]
    assert _aceso(_pintura(a07, ctx)) == ["Rápido"]
    a07.guardar_opcao_da_modificacao(ctx, {"v": f"{AUTO}:ritmo:Suave", "evento": "click",
                                           "tipo": "button"}, ponte)
    agora = opcoes.ler(m, lar)
    assert [agora[k] for k in RITMOS["Suave"]] == [2, 8, 5, 7]
    a07.guardar_opcao_da_modificacao(ctx, {"v": f"{AUTO}:ritmo:Médio", "evento": "click",
                                           "tipo": "button"}, ponte)
    assert _aceso(_pintura(a07, ctx)) == ["Médio"]
    for v, valor in ((f"{AUTO}:cps_teto", "20"), (f"{AUTO}:tempo_ate_o_teto", "4")):
        a07.guardar_opcao_da_modificacao(ctx, {"v": v, "valor": valor, "evento": "change"}, ponte)
    assert _aceso(_pintura(a07, ctx)) == []


_ARRASTAR = """(function(){
  window.__mudou = [];
  addEventListener('change', e => { const d = e.target.dataset || {};
    if (d.papel) window.__mudou.push([d.gesto, d.v, e.target.value]); }, true);
  const j = document.getElementById('mod-janela');
  const p = j.querySelector('.mj-pega[data-papel="teto"]');
  const anel = papel => getComputedStyle(j.querySelector('.mj-pega[data-papel="' + papel + '"]'),
    '::before').boxShadow !== 'none';
  const foco = ['inicio', 'x'].map(papel => {
    j.querySelector('.mj-cv-in[data-papel="' + papel + '"]').focus();
    const lido = [anel('inicio'), anel('teto')];
    document.activeElement.blur();
    return lido; });
  const caixa = j.querySelector('.mj-cv-plot').getBoundingClientRect();
  const r = p.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
  const ev = (t, cx, cy) => p.dispatchEvent(new PointerEvent(t, {bubbles: true, cancelable: true,
    pointerId: 1, clientX: cx, clientY: cy, isPrimary: true}));
  ev('pointerdown', x, y);
  ev('pointermove', caixa.left + caixa.width * 0.6, caixa.top + caixa.height * (1 - 24 / 30));
  ev('pointerup', caixa.left + caixa.width * 0.6, caixa.top + caixa.height * (1 - 24 / 30));
  const tela = j.querySelector('.mj-abas > input:checked + label + .mj-tela');
  const cx = j.closest('.tn-cx') || j;
  return JSON.stringify({foco: foco, mudou: window.__mudou, acesos: j.querySelectorAll(
      '.mj-curva-sec .mj-chips button.on').length,
    numero: j.querySelector('.mj-cv-num[data-papel="teto"]').textContent,
    altura: cx.getBoundingClientRect().height, rola: cx.scrollHeight > cx.clientHeight + 1,
    rola_a_tela: tela ? tela.scrollHeight > tela.clientHeight + 1 : null});
})()"""


def test_no_webkit_arrastar_a_pega_do_teto_grava_o_teto_e_o_tempo_sem_rolar(
        janela, ctx, pagina_fresca):
    from hefesto_dualsense4unix.interface import hefesto_vivo

    _a07, _ponte, html = _abrir_e24(janela)
    casos = {f"{w}": (w, h, [
        ["js", hefesto_vivo.BOOTSTRAP],
        ["js", _ABRIR % (json.dumps("#modificacao"), json.dumps(html),  # (noqa-acento)
                         json.dumps("Auto-clique"))],
        ["espera", 0.5], ["js", _ARRASTAR]]) for w, h in VISTAS_E5}
    lidos = no_webkit(pagina_fresca, casos)
    print(json.dumps(lidos, ensure_ascii=False))
    for caso, r in lidos.items():
        assert r[1] == "ok", (caso, r[1])
        medida = json.loads(r[2])
        assert (medida["mudou"] == [[exp.GESTO_DA_OPCAO, f"{AUTO}:cps_teto", "24"],
                                   [exp.GESTO_DA_OPCAO, f"{AUTO}:tempo_ate_o_teto", "6"]])
        assert medida["acesos"] == 0 and medida["numero"] == "24 /s · 6 s"
        assert medida["foco"] == [[True, False], [False, True]]
        assert medida["altura"] <= 717 and not medida["rola"], (caso, medida)
        assert medida["rola_a_tela"] is False, (caso, medida)


MOD_E25 = "toque"


ATALHO = {"id": "atalho", "rotulo": "Ligar e desligar com", "tipo": "atalho",
          "padrao": {"botoes": ["ps"], "gesto": "Aperto longo"},  # (noqa-acento)
          "gestos": ["Aperto longo", "Aperto curto"], "so_o_longo": ["ps"], "grupo": "Mão"}


JOGOS = {"id": "jogos", "rotulo": "Ligar sozinho nestes jogos", "tipo": "jogos",
         "padrao": [], "grupo": "Jogos", "so_os_marcados": True,  # (noqa-acento)
         "mostra": "conjunto"}


TODAS_E25 = [*copy.deepcopy(OPCOES), ATALHO, JOGOS]


MAIS = {**EXTRA, "abas": ["Mão", "Botões", "Jogos"]}


UM_E25, DOIS_E25, TRES, SEM_PERFIL = "steam_app_1", "steam_app_2", "steam_app_3", "steam_app_77"


CENSO = ((UM_E25, "Padaria sem fim"), (DOIS_E25, "Cartas ao mar"), (TRES, "Fazenda de bolso"),
         (SEM_PERFIL, "Mina de cristal"))


def _na_porta(curto, monkeypatch, marcar):
    lidas = []

    def de_cada_controle(_daemon, _leitor):
        lidas.append(1)
        return {P1: frozenset({"r2_btn"}), P2: frozenset({"create", "r3_direcao"})}

    monkeypatch.setattr(poll, "botoes_de_cada_controle", de_cada_controle)
    relogio = _Relogio()

    async def corrida():
        porta = await _porta_do_ao_vivo(curto, relogio, set())
        try:
            servico = types.SimpleNamespace(
                _mods_supervisor=types.SimpleNamespace(porta=porta), controller=None)
            if marcar:
                porta.agora_de("exemplo")
            botoes_de_todo_controle_no_servico(servico, frozenset(), frozenset())
            lido = porta.ao_vivo_de("exemplo")
            relogio.t += 3.0
            botoes_de_todo_controle_no_servico(servico, frozenset(), frozenset())
            return lido, porta.ao_vivo_de("exemplo")
        finally:
            await porta.parar()

    lido, depois = asyncio.run(corrida())
    return lido, depois, len(lidas)


def test_com_a_janela_pedindo_o_agora_o_tique_le_os_botoes_de_cada_controle(curto, monkeypatch):
    lido, depois, lidas = _na_porta(curto, monkeypatch, marcar=True)
    assert [c.get("apertados") for c in lido["controles"]] == [["r2"], ["create"]]
    assert lidas == 1
    assert [c.get("apertados") for c in depois["controles"]] == [None, None]
    assert P1 not in json.dumps(lido) and P2 not in json.dumps(lido)


def test_sem_janela_e_sem_assinante_o_tique_nao_le_os_botoes(curto, monkeypatch):
    lido, _depois, lidas = _na_porta(curto, monkeypatch, marcar=False)
    assert lidas == 0 and all("apertados" not in c for c in lido["controles"])


@pytest.mark.parametrize(("campo", "torto"), [
    ("padrao", {"botoes": ["r3_direcao"], "gesto": "Aperto longo"}),  # (noqa-acento)
    ("padrao", {"botoes": ["ps"], "gesto": "Aperto curto"}),  # (noqa-acento)
    ("padrao", {"botoes": ["cross"], "gesto": "Duplo"}),  # (noqa-acento)
    ("gestos", ["Aperto longo", "Duplo"]),
])
def test_o_atalho_torto_recusa_com_o_id(campo, torto):
    bruto = _bruto()
    bruto["opcoes"] = [*bruto["opcoes"], {**ATALHO, campo: torto}]  # (noqa-acento)
    with pytest.raises(ValidationError, match="atalho"):
        Manifesto.model_validate(bruto)
    assert Manifesto.model_validate({**_bruto(), "opcoes": TODAS_E25})  # (noqa-acento)


def _abrir_e25(janela, estado=None):
    a07, instalar, abrir = janela
    instalar(MOD_E25, opcoes=copy.deepcopy(TODAS_E25), **MAIS)
    ponte = _PonteE4(estado or {})
    abrir(ponte)
    return a07, ponte


def _vivo(*apertados):
    return {"ao_vivo": {"controles": [{"jogador": n + 1, "cor": "", "apertados": a}
                                      for n, a in enumerate(apertados)], "escritas": []}}


def _linha_do_atalho(html):
    achado = re.search(r'<div class="ky-linha[^"]*" id="mod-op-atalho".*?</select>|'
                       r'<div class="ky-linha[^"]*" id="mod-op-atalho".*?</button>', html, re.S)
    assert achado
    return achado.group(0)


def test_o_atalho_grava_o_create_do_p2_e_recusa_o_que_a_grade_usa(janela, ctx, lar):
    a07, ponte = _abrir_e25(janela)
    linha = _linha_do_atalho(_pintura(a07, ctx))
    assert '<use href="#bt-ps"/>' in linha and "mj-fixo" in linha
    a07.gravar_atalho_da_modificacao(ctx, {"v": "toque:atalho"}, ponte)
    assert exp.APERTE_UM_BOTAO in _linha_do_atalho(_pintura(a07, ctx))
    assert a07._o_atalho_no_tique(_vivo([], [])) is False
    assert a07._o_atalho_no_tique(_vivo([], ["create"])) is True
    assert _no_disco(lar)["atalho"] == {"botoes": ["create"], "gesto": "Aperto longo"}
    linha = _linha_do_atalho(_pintura(a07, ctx))
    assert '<use href="#bt-create"/>' in linha and "mj-fixo" not in linha
    assert '<option value="Aperto curto">Aperto curto</option>' in linha

    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:atalho:gesto", "valor": "Aperto curto",
                                           "evento": "change"}, ponte)
    assert _no_disco(lar)["atalho"] == {"botoes": ["create"], "gesto": "Aperto curto"}
    a07.gravar_atalho_da_modificacao(ctx, {"v": "toque:atalho"}, ponte)
    a07._o_atalho_no_tique(_vivo([], ["ps"]))
    assert _no_disco(lar)["atalho"] == {"botoes": ["ps"], "gesto": "Aperto longo"}

    a07.gravar_atalho_da_modificacao(ctx, {"v": "toque:atalho"}, ponte)
    a07._o_atalho_no_tique(_vivo(["cross"]))
    assert _no_disco(lar)["atalho"]["botoes"] == ["ps"]
    assert "Botão esquerdo" in a07._MEXIDA.recusa_do_importar.get("atalho", "")

    a07.gravar_atalho_da_modificacao(ctx, {"v": "toque:atalho"}, ponte)
    a07.gravar_atalho_da_modificacao(ctx, {"v": "toque:atalho"}, ponte)
    assert exp.APERTE_UM_BOTAO not in _pintura(a07, ctx)


def test_no_modo_nativo_a_linha_do_atalho_se_apaga_e_diz_por_que(janela, ctx, monkeypatch):
    a07, ponte = _abrir_e25(janela)
    monkeypatch.setattr(a07._MEXIDA, "modo", "nativo")
    a07._montar_a_janela_da_extensao(MOD_E25)
    html = _pintura(a07, ctx)
    assert re.search(r'class="ky-linha mj-sem-efeito" id="mod-op-atalho"', html)
    assert "No Modo Nativo não há atalhos" in html
    a07.gravar_atalho_da_modificacao(ctx, {"v": "toque:atalho"}, ponte)
    assert exp.APERTE_UM_BOTAO not in _pintura(a07, ctx)


def test_o_modo_nativo_que_chega_com_a_janela_aberta_apaga_a_linha_no_tique(
        janela, ctx, lar, monkeypatch):
    a07, ponte = _abrir_e25(janela)
    monkeypatch.setattr(a07._MEXIDA, "modo", "dualsense")
    a07._montar_a_janela_da_extensao(MOD_E25)
    a07._MEXIDA.modo = "nativo"
    a07._redesenhar_se_mudou(a07.REGISTRO.ler())
    assert re.search(r'class="ky-linha mj-sem-efeito" id="mod-op-atalho"', _pintura(a07, ctx))
    a07._MEXIDA.modo = "dualsense"
    a07._redesenhar_se_mudou(a07.REGISTRO.ler())
    assert "No Modo Nativo não há atalhos" not in _pintura(a07, ctx)

    a07.gravar_atalho_da_modificacao(ctx, {"v": "toque:atalho"}, ponte)
    assert exp.APERTE_UM_BOTAO in _pintura(a07, ctx)
    a07._MEXIDA.modo = "nativo"
    assert a07._o_atalho_no_tique(_vivo(["create"])) is True
    assert _no_disco(lar)["atalho"]["botoes"] == ["ps"]
    a07._montar_a_janela_da_extensao(MOD_E25)
    assert exp.APERTE_UM_BOTAO not in _pintura(a07, ctx)


def _com_jogos(a07, monkeypatch, n=0):
    perfis = ((UM_E25, "Padaria sem fim"), (DOIS_E25, "Cartas ao mar"), (TRES, "Fazenda de bolso"))
    mais = tuple((f"steam_app_{100 + k}", f"Jogo {k:02d}") for k in range(n))
    monkeypatch.setattr(a07, "_jogos_com_perfil", lambda: perfis)
    monkeypatch.setattr(a07, "_jogos_do_censo", lambda: (*CENSO, *mais))


def test_a_lista_mostra_so_os_marcados_com_o_aberto_o_conjunto_e_a_busca(
        janela, ctx, lar, monkeypatch):
    a07 = janela[0]
    _com_jogos(a07, monkeypatch)
    a07, ponte = _abrir_e25(janela, {"jogo": UM_E25})
    html = _pintura(a07, ctx)
    assert '<div class="mj-jogos"' not in html and 'placeholder="Procurar um jogo"' in html
    for jogo in (UM_E25, DOIS_E25, SEM_PERFIL):
        nome = dict(CENSO)[jogo]
        a07.acrescentar_jogo(ctx, {"v": "toque:jogos", "valor": nome, "evento": "change"}, ponte)
    assert _no_disco(lar)["jogos"] == [UM_E25, DOIS_E25, SEM_PERFIL]
    save_profile(Profile(name="Cartas ao mar", match=MatchCriteria(window_class=[DOIS_E25])),
                 origem="régua")
    ctx.state["active_profile"] = "Cartas ao mar"
    _pintura(a07, ctx)
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:conjunto:Livre", "evento": "click",
                                           "tipo": "button"}, ponte)
    html = _pintura(a07, ctx)
    jogos = re.findall(r'<div class="mj-jogo[^"]*" id="mod-op-jogos-(steam_app_\d+)"', html)
    assert jogos == [UM_E25, DOIS_E25, SEM_PERFIL]
    assert re.search(rf'id="mod-op-jogos-{UM_E25}".*?<span class="mj-aberto">'
                     rf'{exp.PALAVRA_DO_ABERTO}</span>', html, re.S)
    assert (re.search(rf'<div class="mj-jogo mj-da-janela" id="mod-op-jogos-{DOIS_E25}">.*?'
                     r'<span class="mj-valor">Livre</span>', html, re.S))
    assert re.search(rf'<div class="mj-jogo" id="mod-op-jogos-{UM_E25}">.*?'
                     r'<span class="mj-valor">Clicker</span>', html, re.S)
    assert "mj-vai" not in html and 'data-gesto="opcao-por-jogo"' not in html, (
        "D-2012-O-VALOR-DE-CADA-JOGO-FICA-NA-LISTA-SEM-BOTAO")
    a07.guardar_opcao_da_modificacao(ctx, {"v": f"toque:jogos:{DOIS_E25}", "evento": "change"},
                                     ponte)
    assert _no_disco(lar)["jogos"] == [UM_E25, SEM_PERFIL]
    with pytest.raises(RuntimeError, match="não está nos lançadores"):
        a07.acrescentar_jogo(ctx, {"v": "toque:jogos", "valor": "Nenhum", "evento": "change"},
                             ponte)


_MEDIR_E25 = """(function(){
  const j = document.getElementById('mod-janela');
  const caixa = j.closest('.tn-cx') || j;
  const tela = j.querySelector('.mj-abas > input:checked + label + .mj-tela');
  const lista = j.querySelector('.mj-jogos');
  return JSON.stringify({altura: caixa.getBoundingClientRect().height,
    rola: caixa.scrollHeight > caixa.clientHeight + 1,
    rola_a_tela: tela.scrollHeight > tela.clientHeight + 1,
    jogos: j.querySelectorAll('.mj-jogo').length,
    lista_rola: lista ? lista.scrollHeight > lista.clientHeight + 1 : null});
})()"""


def test_no_webkit_trinta_jogos_cabem_sem_rolar_e_mais_rolam_por_dentro(
        janela, ctx, lar, monkeypatch,
        pagina_fresca):
    from hefesto_dualsense4unix.interface import hefesto_vivo

    a07 = janela[0]
    _com_jogos(a07, monkeypatch, 40)
    a07, _ponte = _abrir_e25(janela)
    manifesto = ler_manifesto(lar.codigo / MOD_E25, exigir_api=False)
    casos = {}
    for n in (30, 40):
        opcoes.guardar(manifesto, "jogos", [f"steam_app_{100 + k}" for k in range(n)], lar)
        a07._MEXIDA.aba = "Jogos"
        a07._montar_a_janela_da_extensao(MOD_E25)
        html = _pintura(a07, ctx)
        for w, h in ((1212, 809), (940, 809)):
            casos[f"{n}@{w}"] = (w, h, [
                ["js", hefesto_vivo.BOOTSTRAP],
                ["js", _ABRIR % (json.dumps("#modificacao"), json.dumps(html),  # (noqa-acento)
                                 json.dumps("Jogos"))],
                ["espera", 0.3], ["js", _MEDIR_E25]])
    for caso, r in no_webkit(pagina_fresca, casos).items():
        assert r[1] == "ok", (caso, r[1])
        medida = json.loads(r[2])
        assert medida["altura"] <= 717 and not medida["rola"], (caso, medida)
        assert medida["rola_a_tela"] is False, (caso, medida)
        assert medida["jogos"] == int(caso.split("@")[0]), (caso, medida)
        assert medida["lista_rola"] is caso.startswith("40"), (caso, medida)


MONTAGEM_E25 = "D-2112-A-RELEITURA-DE-FUNDO-DO-CADERNO-NAO-CONTA-NA-MONTAGEM"


@pytest.mark.parametrize(("com_a_lista", "leituras"), [(True, 1), (False, 0)])
def test_a_montagem_le_os_jogos_dos_lancadores_uma_vez_e_so_com_a_lista(
        janela, ctx, monkeypatch,
        com_a_lista, leituras):
    a07, instalar, abrir = janela
    opcoes_ = [{**o, "padrao": [UM_E25, SEM_PERFIL]} if o["tipo"] == "jogos" else o  # (noqa-acento)
               for o in copy.deepcopy(TODAS_E25) if com_a_lista or o["tipo"] != "jogos"]
    instalar(MOD_E25, opcoes=opcoes_, **{**MAIS, "abas": ["Mão", "Botões"]})
    abrir(_PonteE4({}))
    de_quem = []
    monkeypatch.setattr(censo, "_ler_as_chaves_de_janela",
                        lambda onde: de_quem.append(threading.current_thread() is principal)
                        or ([], True))
    principal = threading.current_thread()
    monkeypatch.setattr(jogos_locais, "_NOMES_DAS_JANELAS", (object(), [], {}))
    monkeypatch.setattr(jogos_locais, "_relido_em", float("-inf"))
    a07._montar_a_janela_da_extensao(MOD_E25)
    for fio in threading.enumerate():
        if fio.name == jogos_locais.FIO_DA_RELEITURA:
            fio.join(timeout=10)
    assert de_quem.count(True) == leituras, (MONTAGEM_E25, de_quem)


MOD_E26 = "toque"


CHEGA_A = {"id": "chega_a", "rotulo": "Chega a", "tipo": "deslizante", "minimo": 1,  # (noqa-acento)
           "maximo": 30, "passo": 1, "padrao": 12, "grupo": "Mão", "unidade": "/s"}  # (noqa-acento)


ALVO = {"id": "ao_vivo", "rotulo": "Ao vivo", "tipo": "alvo", "teto": "chega_a"}


GATILHO = {"id": "gatilho", "rotulo": "Gatilho", "tipo": "ligado", "padrao": True,  # (noqa-acento)
           "grupo": "Gatilho"}


BATIDA = {"id": "batida", "rotulo": "Batida", "tipo": "ligado", "padrao": True,  # (noqa-acento)
          "grupo": "Gatilho"}


CHAVE_E26 = {"id": "ligada", "rotulo": "Ligada", "tipo": "ligado", "padrao": True,  # (noqa-acento)
         "dica": "Liga o clique pelo controle"}


TODAS_E26 = [*[CHAVE_E26 if o["id"] == "ligada" else o for o in copy.deepcopy(OPCOES)],
         CHEGA_A, ALVO, GATILHO, BATIDA]


MAIS_E26 = {**EXTRA, "abas": ["Mão", "Botões", "Gatilho"], "agora_em": "coluna"}


LINHAS = [{"rotulo": "Cliques", "valor": "12 /s"}, {"rotulo": "Analógico", "valor": "Rolagem"}]


def _vivo_e26(*apertados, calada=""):
    ao = {"controles": [{"jogador": n + 1, "cor": "", "apertados": a}
                        for n, a in enumerate(apertados)], "escritas": []}
    return {"ligado": True, "linhas": LINHAS, "ao_vivo": {**ao, **({"calada": calada}
                                                                   if calada else {})}}


def test_o_manifesto_aceita_o_lugar_do_agora_e_o_alvo_e_recusa_o_torto():
    bruto = {**_bruto(), "opcoes": TODAS_E26, "agora_em": "coluna"}  # (noqa-acento)
    assert Manifesto.model_validate(bruto).opcao_do_alvo is not None
    for torto in ({**bruto, "agora_em": "lado"},
                  {**bruto, "opcoes": [*TODAS_E26, {**ALVO, "id": "outro"}]},  # (noqa-acento)
                  {**bruto, "opcoes": [*TODAS_E26[:-3], {**ALVO, "teto": "mao"}]},  # (noqa-acento)
                  {**bruto, "opcoes": [*TODAS_E26[:-3], {**ALVO, "grupo": "Mão"}]}):  # (noqa-acento)
        with pytest.raises(ValidationError):
            Manifesto.model_validate(torto)


def _janela_do_desenho(agora_em, estado=None):
    return exp.modificacao_miolo_html(
        "Toque", [exp.OpcaoDaJanela(mod=MOD_E26, id="x", rotulo="X", tipo="ligado", valor=True)],
        mod=MOD_E26, agora=("controle", "linhas"), estado=estado or _vivo_e26([]), agora_em=agora_em)


def test_com_agora_em_coluna_a_janela_tem_a_coluna_com_o_controle_e_as_linhas():
    html = _janela_do_desenho("coluna")
    coluna = re.search(r'<div class="ja-agora" id="mod-agora">(.*?)</div>\s*<div class="ja-opcoes"',
                       html, re.S)
    assert coluna and 'class="cv-controle"' in coluna.group(1)
    assert "12 /s" in coluna.group(1) and "ja-faixa-estado" not in html
    assert "ja-faixa-estado" in _janela_do_desenho(None)
    assert "ja-faixa-estado" in _janela_do_desenho("faixa")


def test_a_mao_esquerda_acende_so_o_l2_do_p2_e_esmaece_o_lado_direito():
    vivo = cv.vivo_de(_vivo_e26(["r2"], ["l2"]), 1, (), "esquerda")
    lugar = cv.lugar_html(vivo)
    assert 'data-apertados="l2"' in lugar
    outras = set(re.search(r'data-esmaecidas="([^"]*)"', lugar).group(1).split())
    assert {"r2", "r1", "cross", "triangle", "options", "stick_r"} <= outras
    assert not outras & {"l2", "l1", "dpad_up", "share", "stick_l", "ps", "touchpad"}
    assert 'data-apertados=""' in cv.lugar_html(cv.vivo_de(_vivo_e26(["r2"], []), 1, (), "esquerda"))
    assert "data-mao" not in cv.lugar_html(cv.vivo_de(_vivo_e26(["r2"], ["l2"]), 1))


async def _porta_que_cala(pasta, modos):
    async def escritor(metodo, pedido):
        return {"status": "ok"}

    fonte = types.SimpleNamespace(
        modo_de=lambda uniq: modos.get(uniq),
        cala_pelo_modo=lambda _o, _c, uniq: modos.get(uniq) if tv.o_modo_cala_a_extensao(
            modos.get(uniq)) else None)
    porta = Porta(pasta / "mods.sock", EventBus(), escritor=escritor,
                  o_jogo_escreve=lambda uniq, canal: False, uniq_do_posto=lambda: P1,
                  relogio=_Relogio(), arbitro=lambda: fonte,
                  controles=lambda: [{"uniq": P1, "jogador": 1, "cor": ""},
                                     {"uniq": P2, "jogador": 2, "cor": ""}],
                  apelidos=ApelidosQueLembram())
    await porta.iniciar()
    porta.registrar("ficha", "exemplo", os.getpid(), ["escrever:corpo", ESTADO])
    return porta


def test_a_recusa_pelo_modo_nativo_diz_o_modo_no_canto_ate_um_controle_falar(curto):
    modos = {P1: "nativo", P2: "nativo"}

    async def corrida():
        porta = await _porta_que_cala(curto, modos)
        ext = _Extensao(curto / "mods.sock")
        try:
            await asyncio.to_thread(ext.pedir, "mod.ola", {"ficha": "ficha"})
            recusa = await asyncio.to_thread(ext.pedir, "corpo.ligar", {
                "uniq": P1, "ate_ms": 500, "som_no_corpo": 0.5})
            assert recusa["error"]["code"] == -32011
            calado = porta.ao_vivo_de("exemplo")
            modos[P2] = "dualsense"
            return calado, porta.ao_vivo_de("exemplo")
        finally:
            ext.fechar()
            await porta.parar()

    calado, falando = asyncio.run(corrida())
    assert calado["calada"] == "nativo" and "calada" not in falando
    assert P1 not in json.dumps(calado)
    estado = {"ligado": True, "linhas": LINHAS, "ao_vivo": calado}
    canto = exp.agora_html(("controle", "linhas"), estado, agora_em="coluna")
    assert '<span class="ja-srv est est-laranja"><i></i>Modo Nativo</span>' in canto
    assert "12 /s" not in canto
    estado["ao_vivo"] = falando
    assert '<span class="ja-srv">Ligada</span>' in exp.agora_html(("controle", "linhas"), estado,
                                                                  agora_em="coluna")
    steam = exp.agora_html(("linhas",), {**estado, "ao_vivo": {"calada": "steam_input"}},
                           agora_em="coluna")
    assert ">Steam Input</span>" in steam


def test_a_aba_ligada_que_le_cego_fica_apagada_sem_a_faixa_ligar():
    gatilho = exp.OpcaoDaJanela(mod=MOD_E26, id="gatilho", rotulo="Gatilho", tipo="ligado",
                                valor=True, grupo="Gatilho", desligada="Desligado")
    batida = exp.OpcaoDaJanela(mod=MOD_E26, id="batida", rotulo="Batida", tipo="ligado",
                               valor=True, grupo="Gatilho")
    estado = {"ligado": True, "leituras": [{"opcao": "gatilho", "cego": True,  # (noqa-acento)
                                            "frase": "Sem gatilho adaptativo"}]}
    html = exp.modificacao_miolo_html("Toque", [gatilho, batida], mod=MOD_E26, agora=("linhas",),
                                      estado=estado)
    bolinha = re.search(r'<i class="mj-bolinha([^"]*)"[^>]*data-dica="([^"]*)"', html)
    assert bolinha and bolinha.group(1) == " on sem-agir", html
    assert bolinha.group(2) == "Gatilho: Ligado, sem agir. Sem gatilho adaptativo"
    assert 'class="mj-da-chave apagada"' in html and "mj-aba-faixa" not in html
    html = exp.modificacao_miolo_html("Toque", [gatilho, batida], mod=MOD_E26, agora=("linhas",),
                                      estado={"ligado": True})
    assert 'class="mj-bolinha on"' in html and 'class="mj-da-chave"' in html


def test_a_frase_do_estado_e_a_dica_da_chave_sao_as_da_extensao(lar, ctx, capsys, monkeypatch):
    from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as a07
    from hefesto_dualsense4unix.mods import instalador, supervisor

    sem = Manifesto.model_validate({**_bruto(), "opcoes": TODAS_E26})  # (noqa-acento)
    com = Manifesto.model_validate({**_bruto(), "opcoes": TODAS_E26,  # (noqa-acento)
                                    "agora": ["conexoes"]})  # (noqa-acento)
    casa = o_que_a_permissao_deixa(ESTADO)
    assert casa != FRASE_DO_ESTADO_SEM_APARELHO
    assert o_que_a_permissao_deixa(ESTADO, sem) == FRASE_DO_ESTADO_SEM_APARELHO
    assert o_que_a_permissao_deixa(ESTADO, com) == casa
    assert supervisor.frase_do_pedido(ESTADO, sem) == FRASE_DO_ESTADO_SEM_APARELHO
    entrada = types.SimpleNamespace(id="toque", ligada=False, espera_o_sim=True, aceitas=[],
                                    aviso_aceito=None)
    a07._MEXIDA.frases.pop("toque", None)
    assert FRASE_DO_ESTADO_SEM_APARELHO in a07._frases_guardadas(sem, entrada)
    monkeypatch.setattr(instalador, "aceitos_de", lambda _e: [])
    assert FRASE_DO_ESTADO_SEM_APARELHO in instalador.o_que_a_atualizacao_espera(
        entrada, sem)  # type: ignore[arg-type]
    cmd_mod._mostrar_permissoes([ESTADO], sem)
    assert FRASE_DO_ESTADO_SEM_APARELHO in capsys.readouterr().out.replace("\n", " ")
    topo = exp.chave_da_extensao_html(MOD_E26, True, "Liga o clique pelo controle")
    assert 'data-dica="Liga o clique pelo controle"' in topo
    assert 'aria-label="Liga o clique pelo controle"' in topo
    assert f'data-dica="{exp.DICA_DA_CHAVE_DESLIGADA}"' in exp.chave_da_extensao_html(MOD_E26, False)


def _abrir_e26(janela, estado):
    a07, instalar, abrir = janela
    instalar(MOD_E26, opcoes=copy.deepcopy(TODAS_E26), **MAIS_E26)
    ponte = _PonteE4(estado)
    abrir(ponte)
    return a07, ponte


def test_a_janela_do_auto_clique_tem_a_coluna_a_mao_a_dica_e_a_faixa(janela, ctx):
    a07, _ponte = _abrir_e26(janela, _vivo_e26(["r2"], ["l2"]))
    html = _pintura(a07, ctx)
    assert '<div class="ja-agora" id="mod-agora">' in html
    assert 'data-mao="direita"' in html and 'data-apertados="r2"' in html
    assert 'data-dica="Liga o clique pelo controle"' in html
    faixa = re.search(r'<div class="mj-faixa mj-ao-vivo" data-alvo="ao_vivo" data-teto="12" '
                      r'data-topo="30">.*?</div>\s*</div>', html, re.S)
    assert faixa
    assert 'data-gesto="clicar-no-alvo" data-v="toque:ao_vivo"' in faixa.group(0)
    assert 'data-gesto="zerar-o-alvo" data-v="toque:ao_vivo"' in faixa.group(0)
    assert a07.clicar_no_alvo(ctx, {"v": "toque:ao_vivo"}, _ponte) is None
    assert a07.zerar_o_alvo(ctx, {"v": "toque:ao_vivo"}, _ponte) is None
    assert _ponte.chamadas == []


_ABRIR_E26 = """(function(endereco, h){
  location.hash = endereco;
  window.__hef.pintar({blocos: {'#mod-janela': h}});
  return document.querySelector('#mod-janela .mj-ao-vivo') ? 'ok' : 'sem a faixa';
})(%s, %s)"""


_REPINTAR = "(function(h){ window.__hef.pintar({blocos: {'#mod-janela': h}}); return 'ok'; })(%s)"


_CLICAR = """(function(n){
  const alvo = document.querySelector('#mod-janela .mj-av-alvo');
  for (let i = 0; i < n; i++) alvo.dispatchEvent(new MouseEvent('click', {bubbles: true}));
  for (let v = 1; v <= window.__hef.voo; v++) window.__hef.voltouDoVoo(v);
  return document.querySelector('#mod-janela .mj-av-conta').textContent;
})(%d)"""


_ZERAR = """(function(){
  document.querySelector('#mod-janela .mj-av-zerar').dispatchEvent(
    new MouseEvent('click', {bubbles: true}));
  return document.querySelector('#mod-janela .mj-av-conta').textContent;
})()"""


_LER = """(function(){
  const j = document.getElementById('mod-janela');
  const caixa = j.closest('.tn-cx') || j;
  const ys = (j.querySelector('.mj-av-curva').getAttribute('points') || '').split(' ')
    .filter(Boolean).map(p => parseFloat(p.split(',')[1]));
  const ds = j.querySelector('.cv-lugar svg');
  return JSON.stringify({conta: j.querySelector('.mj-av-conta').textContent,
    menor_y: ys.length ? Math.min.apply(null, ys) : null,
    teto_y: j.querySelector('.mj-av-linha-teto').getAttribute('y1'),
    altura: caixa.getBoundingClientRect().height,
    rola: caixa.scrollHeight > caixa.clientHeight + 1,
    apertado: ds ? [...ds.querySelectorAll('.cv-apertado')].map(g => g.id) : null,
    outro: ds ? ds.querySelector('#mp-l2').classList.contains('cv-outro-lado') : null});
})()"""


def test_no_webkit_o_alvo_conta_sobe_a_trilha_e_o_tique_nao_zera(janela, ctx, lar, pagina_fresca):
    from hefesto_dualsense4unix.interface import hefesto_vivo
    from hefesto_dualsense4unix.mods import opcoes

    a07, _ponte = _abrir_e26(janela, _vivo_e26(["r2"], ["l2"]))
    antes = _pintura(a07, ctx)
    opcoes.guardar(ler_manifesto(lar.codigo / MOD_E26, exigir_api=False), "chega_a", 20, lar)
    a07._montar_a_janela_da_extensao(MOD_E26)
    depois = _pintura(a07, ctx)
    assert 'data-teto="20"' in depois
    casos = {}
    for w, h in ((1212, 809), (940, 809)):
        casos[str(w)] = (w, h, [
            ["js", hefesto_vivo.BOOTSTRAP],
            ["js", _ABRIR_E26 % (json.dumps("#modificacao"), json.dumps(antes))],  # (noqa-acento)
            ["espera", 0.3], ["js", _LER], ["js", _CLICAR % 3], ["espera", 0.6], ["js", _LER],
            ["js", _REPINTAR % json.dumps(depois)], ["espera", 0.3], ["js", _LER],
            ["js", _ZERAR]])
    for caso, r in no_webkit(pagina_fresca, casos).items():
        assert r[1] == "ok", (caso, r[1])
        parado, contado, repintado = (json.loads(x) for x in (r[2], r[4], r[6]))
        assert parado["altura"] <= 717 and not parado["rola"], (caso, parado)
        assert parado["apertado"] == ["mp-r2"] and parado["outro"] is True, (caso, parado)
        assert r[3] == "3" and contado["conta"] == "3", (caso, r[3], contado)
        assert contado["menor_y"] is not None and contado["menor_y"] < 31, (
            caso, "a trilha sobe", contado)
        assert repintado["conta"] == "3", (caso, "o tique não zera a conta", repintado)
        assert float(repintado["teto_y"]) < float(parado["teto_y"]), (
            caso, "a linha segue o «Chega a»", parado, repintado)
        assert r[7] == "0", (caso, "o «Zerar» volta a 0", r[7])


def test_o_alvo_e_a_busca_dos_jogos_tem_classe_que_nenhuma_outra_peca_usa():
    fonte = pathlib.Path(exp.__file__).read_text(encoding="utf-8")
    faixa = exp.faixa_do_alvo_html(
        exp.OpcaoDaJanela(mod=MOD_E26, id="ao_vivo", rotulo="Ao vivo", tipo="alvo", valor=None),
        None, False)
    lista = exp._jogos_marcados(exp.OpcaoDaJanela(
        mod=MOD_E26, id="jogos", rotulo="Jogos", tipo="jogos", valor=[], so_os_marcados=True))
    alvo = re.search(r'class="([^"]+)" data-gesto="clicar-no-alvo"', faixa)
    busca = re.search(r'<input class="([^"]+)"[^>]*data-gesto="acrescentar-jogo"', lista)
    assert alvo and busca
    proprias = (set(alvo.group(1).split()) | set(busca.group(1).split())) - {"cj-busca"}
    for classe in sorted(proprias):
        vezes = len(re.findall(rf"(?<![\w-]){re.escape(classe)}(?![\w-])", fonte))
        assert vezes == 1
        assert re.search(rf"#mod-janela \.{re.escape(classe)}\b", exp.CSS)


INTERFACE = Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix" / "interface"


def _linha_e27(o):
    return exp._linha_da_opcao(o)


def _sem_tags(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def test_o_importar_sem_arquivo_e_o_icone_da_pasta_so():
    html = _linha_e27(exp.OpcaoDaJanela("m", "logo", "Logo", "importar", ""))
    assert f'data-gesto="{exp.GESTO_DE_IMPORTAR}" data-v="m:logo"' in html
    assert f'data-dica="{exp.ROTULO_DE_IMPORTAR}"' in html
    assert exp.GESTO_DE_TIRAR not in html
    assert _sem_tags(html) == "Logo"


def test_com_arquivo_o_nome_aparece_e_trocar_e_tirar_sao_icones():
    html = _linha_e27(exp.OpcaoDaJanela("m", "logo", "Logo", "importar", "minha-logo.png"))
    assert _sem_tags(html) == "Logo minha-logo.png", (RECEITA_E63, "o nome não está na linha")
    assert (f'data-gesto="{exp.GESTO_DE_TIRAR}" data-v="m:logo" aria-label="{exp.ROTULO_DE_TIRAR}" '
            f'data-dica="{exp.ROTULO_DE_TIRAR}"') in html
    assert f'data-dica="{exp.ROTULO_DE_TROCAR}"' in html
    assert exp.ROTULO_DE_FORA_DE_USO not in html


def test_o_css_ganha_o_importar_ao_lado_do_editar():
    html = _linha_e27(exp.OpcaoDaJanela("m", "meu_css", "Meu CSS", "css", False))
    assert f'data-gesto="{exp.GESTO_DE_IMPORTAR}" data-v="m:meu_css"' in html
    assert html.index(exp.GESTO_DE_IMPORTAR) < html.index(exp.GESTO_DO_CSS)


@pytest.fixture
def a07(lg_e17, monkeypatch):
    sys.path.insert(0, str(INTERFACE))

    monkeypatch.setattr(a07_lancadores.VIGIA, "_disparar", lambda: None)
    a07_lancadores.REGISTRO.esquecer()
    a07_lancadores._MEXIDA.limpar()
    yield a07_lancadores
    a07_lancadores.REGISTRO.esquecer()
    a07_lancadores._MEXIDA.limpar()


@pytest.fixture
def ctx_e27():
    sys.path.insert(0, str(INTERFACE))
    import pacotes

    return pacotes.Contexto(state={}, mesa=[], conectados=[], estados={})


class _PonteE27:
    def __init__(self, escolhido):
        self.escolhido = escolhido
        self.pedidos: list[tuple[str, str]] = []

    def escolher_arquivo(self, titulo, padrao="*", **_):
        self.pedidos.append((titulo, padrao))
        return str(self.escolhido) if self.escolhido else None


def test_o_gesto_importa_o_escolhido_e_cancelar_nao_fala(a07, ctx_e27, lg_e17, tmp_path):
    manifesto = _ligada(lg_e17, _pasta(tmp_path, _manifesto_e9()))
    logo = _arquivo(tmp_path, "minha-logo.png", _png())
    assert a07.importar_na_modificacao(ctx_e27, {"v": f"{NOVA}:logo"}, _PonteE27(None)) is None
    assert opcoes.ler(manifesto, lg_e17)["logo"] == ""
    ponte = _PonteE27(logo)
    resposta = a07.importar_na_modificacao(ctx_e27, {"v": f"{NOVA}:logo"}, ponte)
    assert resposta["recado"] == "Importado: minha-logo.png."
    assert ponte.pedidos == [("Escolha a logo para importar", "*")]
    assert importados.caminho(NOVA, "logo", lg_e17).read_bytes() == logo.read_bytes()
    assert 'data-dica="minha-logo.png"' in a07._MEXIDA.html_mod
    a07.tirar_da_modificacao(ctx_e27, {"v": f"{NOVA}:logo"}, ponte)
    assert not importados.caminho(NOVA, "logo", lg_e17).exists()
    assert opcoes.ler(manifesto, lg_e17)["logo"] == ""


def test_o_arquivo_recusado_vira_a_frase_e_nada_se_grava(a07, ctx_e27, lg_e17, tmp_path):
    manifesto = _ligada(lg_e17, _pasta(tmp_path, _manifesto_e9()))
    falsa = _arquivo(tmp_path, "logo.png", b"<svg onload=alert(1)>")
    with pytest.raises(RuntimeError, match="PNG, JPEG ou WebP"):
        a07.importar_na_modificacao(ctx_e27, {"v": f"{NOVA}:logo"}, _PonteE27(falsa))
    assert opcoes.ler(manifesto, lg_e17)["logo"] == ""
    with pytest.raises(RuntimeError, match="não importa"):
        a07.importar_na_modificacao(ctx_e27, {"v": f"{NOVA}:botoes"}, _PonteE27(falsa))


def test_o_destaque_ilegivel_aparece_na_linha_dele(a07, lg_e17, tmp_path):
    manifesto = _ligada(lg_e17, _pasta(tmp_path, _manifesto_e9()))
    opcoes.guardar(manifesto, "destaque", True, lg_e17)
    opcoes.guardar(manifesto, "cor_de_destaque", "#1e1f29", lg_e17)
    a07._montar_a_janela_da_extensao(NOVA)
    secao = re.search(r'id="mod-op-cor_de_destaque".*?(?=class="tm-sec"|class="mj-faixa)',
                      a07._MEXIDA.html_mod, re.S)
    assert secao and 'class="tm-recusa"' in secao.group(0)
    assert re.search(r'data-dica="[^"]*ilegível[^"]*">Ilegível<', secao.group(0))
    opcoes.guardar(manifesto, "cor_de_destaque", "#50fa7b", lg_e17)
    a07._montar_a_janela_da_extensao(NOVA)
    assert "tm-recusa" not in a07._MEXIDA.html_mod


def test_a_janela_do_tema_vai_em_abas_como_a_do_pareado(a07, lg_e17, tmp_path):
    _ligada(lg_e17, _pasta(tmp_path, _manifesto_e9()))
    a07._montar_a_janela_da_extensao(NOVA)
    html = a07._MEXIDA.html_mod
    assert 'class="ac-card mj-abas" style="--n:4"' in html and "ky-grade" not in html
    rotulos = re.findall(r'<label for="mj-aba-\d">([^<]+)', html)
    assert rotulos == ["Cores", "Destaque", "Janela", "CSS"]
    assert f'data-v="{NOVA}:destaque"' in html and 'id="mod-chave-da-aba-1"' in html
    assert 'class="ja-corpo com-faixa tm-corpo"' in html and 'id="mod-agora"' in html
    assert ">Ao vivo<" in html and "Para Todos" not in html
    assert len(re.findall(r'name="tm-tema"', html)) == 2
    assert f'data-gesto="{exp.GESTO_DE_IMPORTAR}" data-v="{NOVA}:tema_importado"' in html
    assert f'data-gesto="exportar-o-tema-da-modificacao" data-v="{NOVA}"' in html


def test_a_coluna_diz_o_tema_em_uso_e_de_onde_ele_vem(a07, lg_e17, tmp_path):
    manifesto = _ligada(lg_e17, _pasta(tmp_path, _manifesto_e9()))
    opcoes.guardar(manifesto, "tema", "Claro", lg_e17)
    a07._montar_a_janela_da_extensao(NOVA)
    agora = re.search(r'id="mod-agora".*?(?=class="ja-opcoes")', a07._MEXIDA.html_mod, re.S)
    assert agora and ">De fábrica<" in agora.group(0) and ">Claro<" in agora.group(0)
    assert "--m-bg:#eef0f5" in agora.group(0)
    faixa = re.search(r'id="mod-tema-vivo".*', a07._MEXIDA.html_mod, re.S)
    assert faixa and 'data-dica="Fundo · #eef0f5"' in faixa.group(0)


def test_importar_o_tema_o_escolhe_e_o_exportado_volta_pelo_importar(
        a07, ctx_e27, lg_e17, tmp_path, monkeypatch):
    manifesto = _ligada(lg_e17, _pasta(tmp_path, _manifesto_e9()))
    meu = _arquivo(tmp_path, "meu.css", CLARO.replace("#eef0f5", "#e9ecf3"))
    a07.importar_na_modificacao(ctx_e27, {"v": f"{NOVA}:tema_importado"}, _PonteE27(meu))
    assert opcoes.ler(manifesto, lg_e17)["tema"] == "Importado"
    retrato = rt.retratar(manifesto, lg_e17)
    assert retrato is not None and retrato.carta is not None
    assert retrato.carta.origem == rt.IMPORTADO and retrato.cores["--app-bg"] == "#e9ecf3"
    destino = tmp_path / "exportado.css"
    monkeypatch.setattr(a07, "_retrato_do_tema", lambda m: retrato)

    class _Salvar(_PonteE27):
        def salvar_arquivo(self, titulo, sugestao="", **_):
            return str(destino)

    resposta = a07.exportar_o_tema_da_modificacao(ctx_e27, {"v": NOVA}, _Salvar(None))
    assert resposta["recado"] == "Exportado: exportado.css."
    texto = destino.read_text(encoding="utf-8")
    assert tema.validar(texto).tokens["--app-bg"] == "#e9ecf3"
    opcoes.guardar(manifesto, "tema", "Escuro", lg_e17)
    a07.importar_na_modificacao(ctx_e27, {"v": f"{NOVA}:tema_importado"}, _PonteE27(destino))
    assert opcoes.ler(manifesto, lg_e17)["tema"] == "Importado"


def test_escolher_a_cor_do_destaque_o_liga(a07, ctx_e27, lg_e17, tmp_path):
    manifesto = _ligada(lg_e17, _pasta(tmp_path, _manifesto_e9()))
    assert opcoes.ler(manifesto, lg_e17)["destaque"] is False
    a07.guardar_opcao_da_modificacao(
        ctx_e27, {"v": f"{NOVA}:cor_de_destaque", "valor": "#ff79c6", "evento": "change"}, None)
    valores = opcoes.ler(manifesto, lg_e17)
    assert valores["cor_de_destaque"] == "#ff79c6" and valores["destaque"] is True


def test_a_extensao_que_nao_e_tema_segue_nos_cartoes():
    opcoes = [exp.OpcaoDaJanela("m", "a", "A", "ligado", False, grupo="Um"),
              exp.OpcaoDaJanela("m", "b", "B", "ligado", False, grupo="Dois")]
    assert "mj-abas" not in exp.modificacao_miolo_html("M", opcoes, mod="m")
    assert "mj-abas" in exp.modificacao_miolo_html("M", opcoes, mod="m", em_abas=True)
    um = exp.modificacao_miolo_html("M", opcoes[:1], mod="m", em_abas=True)
    assert "mj-abas" not in um and "ac-card" in um


NOME = "Tema [/b]"


ID = "tema-de-colchete"


@pytest.fixture
def lar_e28(tmp_path, monkeypatch):
    casa = tmp_path / "casa"
    for nome, valor in (("HOME", casa), ("XDG_CONFIG_HOME", casa / "c"),
                        ("XDG_DATA_HOME", casa / "d"), ("XDG_STATE_HOME", casa / "s"),
                        ("XDG_CACHE_HOME", casa / "k"), ("XDG_RUNTIME_DIR", casa / "r")):
        valor.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(nome, str(valor))
    return Lugares.do_xdg()


def _fonte_e28(raiz, nome=NOME, **mais):
    corpo = {"id": ID, "nome": nome, "versao": "1.0.0", "api": ">=2,<3",
             "licenca": "MIT", "tipos": ["tema"], "permissoes": ["tema"],
             "tema": {"botoes": "esquerda"}, "descricao": "Muda um detalhe.",
             "opcoes": [], **mais}
    pasta = raiz / "fonte"
    shutil.rmtree(pasta, ignore_errors=True)
    pasta.mkdir(parents=True)
    (pasta / "hefesto-mod.json").write_text(json.dumps(corpo), encoding="utf-8")
    return pasta


def _rodar(*args):
    return CliRunner().invoke(app, list(args))


def _sem_traceback(resultado):
    assert resultado.exception is None or isinstance(resultado.exception, SystemExit), (
        resultado.output, repr(resultado.exception))


def test_o_nome_com_colchete_instala_e_sai_com_o_nome_literal(lar_e28, tmp_path):
    resultado = _rodar("instalar", str(_fonte_e28(tmp_path)))
    _sem_traceback(resultado)
    assert resultado.exit_code == 0, resultado.output
    assert f"«{NOME}» 1.0.0 instalada" in resultado.output


def test_cada_comando_do_ciclo_diz_o_nome_literal(lar_e28, tmp_path):
    assert _rodar("instalar", str(_fonte_e28(tmp_path))).exit_code == 0
    for args, esperado in (
        (("permissoes", ID), f"«{NOME}» pede:"),
        (("ligar", ID, "--sim"), f"«{NOME}» ligada."),
        (("desligar", ID), f"«{NOME}» desligada."),
        (("sem-caixa", ID), f"«{NOME}» roda sem caixa"),
        (("remover", ID), f"«{ID}» removida"),
    ):
        resultado = _rodar(*args)
        _sem_traceback(resultado)
        assert resultado.exit_code == 0, (args, resultado.output)
        assert esperado in resultado.output.replace("\n", " "), (args, resultado.output)


def test_o_aviso_de_terceiro_com_marcacao_sai_literal(lar_e28, tmp_path):
    fonte = _fonte_e28(tmp_path, aviso="Cuidado [bold red]com isto[/bold red] e [/b].")
    resultado = _rodar("instalar", str(fonte), "--sim")
    _sem_traceback(resultado)
    assert resultado.exit_code == 0, resultado.output
    assert "Cuidado [bold red]com isto[/bold red] e [/b]." in resultado.output.replace("\n", " ")


def test_o_nome_com_emoji_de_dois_pontos_sai_literal(lar_e28, tmp_path):
    resultado = _rodar("instalar", str(_fonte_e28(tmp_path, nome="Tema :smile: pronto")))
    assert resultado.exit_code == 0 and "Tema :smile: pronto" in resultado.output


@pytest.mark.parametrize(
    "onde", ["nome", "descricao", "aviso", "rotulo", "preparar"])
@pytest.mark.parametrize(
    "controle", ["\x1bc", "\x1bM", "a\nb", "a" + chr(0x2028) + "b", "a\x07b"])
def test_o_manifesto_recusa_caractere_de_controle(tmp_path, onde, controle):
    texto = f"Tema {controle}"
    mais = {}
    nome = NOME
    if onde == "nome":
        nome = texto
    elif onde == "rotulo":
        mais["opcoes"] = [{"id": "x", "rotulo": texto, "tipo": "ligado", "padrao": False}]
    elif onde == "preparar":
        mais.update(tipos=["tema", "processo"], processo={"executar": ["sh", "x.sh"]},
                    preparar=["sh", f"p{controle}.sh"])
    else:
        mais[onde] = texto
    pasta = _fonte_e28(tmp_path, nome, **mais)
    with pytest.raises(ManifestoRecusadoError) as recusa:
        ler_manifesto(pasta)
    assert "controle" in recusa.value.frase


def test_a_frase_da_recusa_do_controle_aparece_na_linha_de_comando(lar_e28, tmp_path):
    resultado = _rodar("instalar", str(_fonte_e28(tmp_path, nome="Tema \x1bc")))
    assert resultado.exit_code == 1, resultado.output
    assert "controle" in resultado.output and "\x1b" not in resultado.output


def test_a_pasta_sem_manifesto_recusa_antes_de_copiar(lar_e28, tmp_path, monkeypatch):
    pasta = tmp_path / "vazia"
    pasta.mkdir()
    (pasta / "grande.bin").write_bytes(b"0" * 5_000_000)
    copias = []
    real = shutil.copytree

    def contar(*a, **k):
        copias.append(a)
        return real(*a, **k)

    monkeypatch.setattr(shutil, "copytree", contar)
    with pytest.raises(InstalacaoRecusadaError) as recusa:
        instalador.instalar(str(pasta), lugares=lar_e28)
    assert "hefesto-mod.json" in recusa.value.frase
    assert copias == []
    resultado = _rodar("instalar", str(pasta))
    assert resultado.exit_code == 1 and "hefesto-mod.json" in resultado.output
    _sem_traceback(resultado)
    assert copias == []


@pytest.mark.skipif(os.geteuid() == 0, reason="o root lê arquivo de modo 000")
def test_a_pasta_com_arquivo_sem_leitura_recusa_com_frase_e_sem_sobra(lar_e28, tmp_path):
    fonte = _fonte_e28(tmp_path)
    fechado = fonte / "segredo [b].txt"
    fechado.write_text("x", encoding="utf-8")
    fechado.chmod(0)
    try:
        with pytest.raises(InstalacaoRecusadaError) as recusa:
            instalador.instalar(str(fonte), lugares=lar_e28)
        assert "segredo" in recusa.value.frase and "Traceback" not in recusa.value.frase
        resultado = _rodar("instalar", str(fonte))
    finally:
        fechado.chmod(0o600)
    _sem_traceback(resultado)
    assert resultado.exit_code == 1 and "segredo [b].txt" in resultado.output
    assert not list(lar_e28.codigo.glob(".baixando-*"))
    assert instalador.ler_registro(lar_e28.registro) == {}


def test_a_linha_do_diario_de_terceiro_no_listar_sai_literal(lar_e28, tmp_path):
    assert _rodar("instalar", str(_fonte_e28(tmp_path))).exit_code == 0
    lar_e28.estado.parent.mkdir(parents=True, exist_ok=True)
    lar_e28.estado.write_text(json.dumps({"mods": {ID: {
        "estado": "parou", "motivo": "caiu [/b]", "ultima_linha": "\x1bc [red]fim"}}}),
        encoding="utf-8")
    resultado = _rodar("listar")
    _sem_traceback(resultado)
    assert resultado.exit_code == 0, resultado.output
    assert "[/b]" in resultado.output and "[red]fim" in resultado.output
    assert "\x1b" not in resultado.output


def test_o_nome_de_um_registro_antigo_com_controle_sai_sem_o_controle(lar_e28, tmp_path):
    assert _rodar("instalar", str(_fonte_e28(tmp_path))).exit_code == 0

    def _sujar(registro):
        registro[ID].nome = "Velho \x1bc [/b]"

    instalador.mudar_o_registro(lar_e28, _sujar)
    resultado = _rodar("desligar", ID)
    _sem_traceback(resultado)
    assert resultado.exit_code == 0 and "\x1b" not in resultado.output
    assert "Velho" in resultado.output and "[/b]" in resultado.output


UM_E29, DOIS_E29 = "steam_app_1", "steam_app_2"


FORCA = {"id": "forca", "rotulo": "Força", "tipo": "deslizante", "minimo": 0,
         "maximo": 100, "passo": 1, "padrao": 33, "degraus": 20, "grupo": "Luz"}


AVISO = {"id": "avisar", "rotulo": "Avisar", "tipo": "ligado", "padrao": False, "grupo": "Luz"}


CHAVE_E29 = {"id": "ligada", "rotulo": "Ligada", "tipo": "ligado", "padrao": True}


JOGOS_E29 = {"id": "jogos", "rotulo": "Jogos", "tipo": "jogos", "padrao": []}


OPCOES_E29 = [FORCA, AVISO, CHAVE_E29, JOGOS_E29]


def _manifesto_e29(**extra):
    bruto = {"id": "forca-mod", "nome": "Força", "api": ">=2,<3", "licenca": "MIT",
             "versao": "1.0.0",
             "tipos": ["processo"], "chave": "ligada",
             "permissoes": ["publicar:acessorios.estado"],
             "processo": {"executar": ["python3", "x.py"]},
             "opcoes": OPCOES_E29, **extra}
    return Manifesto.model_validate(bruto)


@pytest.fixture
def lugares(tmp_path):
    return Lugares(codigo=tmp_path / "codigo", dados=tmp_path / "dados",
                   registro=tmp_path / "config" / "mods.json",
                   estado=tmp_path / "run" / "mods-estado.json")


def test_o_padrao_vale_fora_do_jogo_e_o_valor_do_jogo_vale_nele(lugares):
    m = _manifesto_e29()
    opcoes.guardar(m, "forca", 50, lugares)
    opcoes.guardar(m, "forca", 80, lugares, jogo=UM_E29)
    assert opcoes.ler(m, lugares)["forca"] == 50
    assert opcoes.ler(m, lugares, UM_E29)["forca"] == 80
    assert opcoes.ler(m, lugares, DOIS_E29)["forca"] == 50
    assert opcoes.ler(m, lugares, None)["forca"] == 50


def test_guardar_por_jogo_nao_toca_o_padrao_e_cada_jogo_tem_o_seu(lugares):
    m = _manifesto_e29()
    opcoes.guardar(m, "forca", 50, lugares)
    antes = opcoes.caminho("forca-mod", lugares).read_bytes()
    opcoes.guardar(m, "forca", 10, lugares, jogo=UM_E29)
    opcoes.guardar(m, "forca", 90, lugares, jogo=DOIS_E29)
    assert opcoes.caminho("forca-mod", lugares).read_bytes() == antes
    assert (opcoes.ler(m, lugares, UM_E29)["forca"], opcoes.ler(m, lugares, DOIS_E29)["forca"]) == (10, 90)
    assert opcoes.do_jogo(m, UM_E29, lugares) == {"forca": 10}


def test_o_ao_padrao_tira_so_o_valor_do_jogo(lugares):
    m = _manifesto_e29()
    opcoes.guardar(m, "forca", 10, lugares, jogo=UM_E29)
    opcoes.guardar(m, "avisar", True, lugares, jogo=UM_E29)
    opcoes.guardar(m, "forca", 90, lugares, jogo=DOIS_E29)
    opcoes.ao_padrao(m, "forca", UM_E29, lugares)
    assert opcoes.do_jogo(m, UM_E29, lugares) == {"avisar": True}
    assert opcoes.ler(m, lugares, UM_E29)["forca"] == 33
    assert opcoes.ler(m, lugares, DOIS_E29)["forca"] == 90
    opcoes.ao_padrao(m, "avisar", UM_E29, lugares)
    assert UM_E29 not in json.loads(opcoes.caminho_por_jogo("forca-mod", lugares).read_text())


@pytest.mark.parametrize("opcao_id", ["ligada", "jogos", "inexistente"])
def test_a_chave_a_lista_de_jogos_e_a_opcao_que_nao_existe_nao_valem_por_jogo(lugares, opcao_id):
    with pytest.raises(InstalacaoRecusadaError):
        opcoes.guardar(_manifesto_e29(), opcao_id, True, lugares, jogo=UM_E29)
    assert not opcoes.caminho_por_jogo("forca-mod", lugares).exists()


def test_a_chave_de_jogo_torta_e_o_valor_fora_da_faixa_sao_recusados(lugares):
    m = _manifesto_e29()
    with pytest.raises(InstalacaoRecusadaError):
        opcoes.guardar(m, "forca", 10, lugares, jogo="../x")
    with pytest.raises(InstalacaoRecusadaError):
        opcoes.guardar(m, "forca", 999, lugares, jogo=UM_E29)
    assert opcoes.do_jogo(m, UM_E29, lugares) == {}


def test_o_valor_do_jogo_editado_a_mao_que_o_manifesto_recusa_cai_no_padrao(lugares):
    m = _manifesto_e29()
    alvo = opcoes.caminho_por_jogo("forca-mod", lugares)
    alvo.parent.mkdir(parents=True)
    alvo.write_text(json.dumps({UM_E29: {"forca": 999, "ligada": False}, "lixo": 3}))
    assert opcoes.ler(m, lugares, UM_E29)["forca"] == 33
    assert opcoes.ler(m, lugares, UM_E29)["ligada"] is True


def test_nenhuma_funcao_da_camada_recebe_controle():
    for nome in ("ler", "guardar", "ao_padrao", "do_jogo", "deixar_o_em_cena"):
        parametros = inspect.signature(getattr(opcoes, nome)).parameters
        assert not {p for p in parametros if "controle" in p or "uniq" in p or "jogador" in p}


def _copia(lugares):
    return dict(json.loads(opcoes.copia_da_extensao("forca-mod", lugares).read_text()))


def test_a_copia_da_extensao_segue_o_jogo_em_cena(lugares):
    m = _manifesto_e29()
    opcoes.guardar(m, "forca", 50, lugares)
    opcoes.guardar(m, "forca", 80, lugares, jogo=UM_E29)
    opcoes.deixar_o_em_cena("forca-mod", lugares, UM_E29, m)
    assert _copia(lugares)["forca"] == 80
    opcoes.deixar_o_em_cena("forca-mod", lugares, DOIS_E29, m)
    assert _copia(lugares)["forca"] == 50
    opcoes.deixar_o_em_cena("forca-mod", lugares, None, m)
    assert _copia(lugares)["forca"] == 50
    assert opcoes.em_cena("forca-mod", lugares) == ""


def test_gravar_o_padrao_com_o_jogo_em_cena_nao_desfaz_o_valor_do_jogo(lugares):
    m = _manifesto_e29()
    opcoes.guardar(m, "forca", 80, lugares, jogo=UM_E29)
    opcoes.deixar_o_em_cena("forca-mod", lugares, UM_E29, m)
    opcoes.guardar(m, "avisar", True, lugares)
    copia = _copia(lugares)
    assert (copia["forca"], copia["avisar"]) == (80, True)


def test_o_valor_novo_do_jogo_em_cena_chega_a_copia_na_hora(lugares):
    m = _manifesto_e29()
    opcoes.guardar(m, "avisar", False, lugares)
    opcoes.deixar_o_em_cena("forca-mod", lugares, UM_E29, m)
    opcoes.guardar(m, "forca", 70, lugares, jogo=UM_E29)
    assert _copia(lugares)["forca"] == 70
    opcoes.ao_padrao(m, "forca", UM_E29, lugares)
    assert _copia(lugares)["forca"] == 33


def test_a_copia_da_extensao_leva_so_o_valor_do_jogo_que_o_manifesto_aceita(lugares):
    m = _manifesto_e29()
    opcoes.guardar(m, "forca", 50, lugares)
    alvo = opcoes.caminho_por_jogo("forca-mod", lugares)
    alvo.write_text(json.dumps({UM_E29: {"forca": 999, "ligada": False, "avisar": True}}))
    opcoes.deixar_o_em_cena("forca-mod", lugares, UM_E29, m)
    copia = _copia(lugares)
    assert (copia["forca"], copia.get("ligada", True), copia.get("avisar")) == (50, True, True)
    opcoes.deixar_o_em_cena("forca-mod", lugares, UM_E29)
    copia = _copia(lugares)
    assert (copia["forca"], copia.get("ligada", True), copia.get("avisar", False)) == (
        50, True, False)


def test_o_supervisor_refaz_a_copia_a_cada_jogo_que_entra_e_sai(lugares):
    m = _manifesto_e29()
    opcoes.guardar(m, "avisar", False, lugares)
    opcoes.guardar(m, "forca", 80, lugares, jogo=UM_E29)
    barramento = EventBus()
    supervisor = object.__new__(Supervisor)
    supervisor.bus = barramento
    supervisor.lugares, supervisor._vez_do_em_cena = lugares, asyncio.Lock()
    supervisor._vigiadas = {"forca-mod": types.SimpleNamespace(manifesto=m)}  # type: ignore[dict-item]

    async def corre():
        fila = barramento.subscribe(EventTopic.JOGO_IDENTIDADE)
        tarefa = asyncio.create_task(supervisor._ouvir_o_jogo(fila))
        vistos = []
        for chave in (UM_E29, DOIS_E29, None):
            barramento.publish(EventTopic.JOGO_IDENTIDADE, {"chave": chave})
            for _ in range(50):
                await asyncio.sleep(0.02)
                if opcoes.em_cena("forca-mod", lugares) == (chave or ""):
                    break
            vistos.append(_copia(lugares)["forca"])
        tarefa.cancel()
        return vistos

    assert asyncio.run(corre()) == [80, 33, 33]


def test_o_selo_do_jogo_so_aparece_com_o_valor_proprio():
    linha = exp._linha_da_opcao(exp.OpcaoDaJanela(
        "m", "forca", "Força", "deslizante", "60", do_jogo="Jogo um", no_padrao="7/20",
        degraus=20, maximo=100))
    assert 'class="lanc-selo comunidade"' in linha and ">Jogo um</span>" in linha
    assert 'data-gesto="opcao-ao-padrao" data-v="m:forca"' in linha and "↺" in linha
    sem = exp._linha_da_opcao(exp.OpcaoDaJanela("m", "forca", "Força", "deslizante", "60"))
    assert "lanc-selo" not in sem and "opcao-ao-padrao" not in sem


def _opcoes_da_extensao(extra=None):
    return {"opcoes": [FORCA, AVISO, *(extra or [])]}


PERFIS_E29 = (("Jogo um", UM_E29), ("Jogo dois", DOIS_E29), ("Navegação", "firefox"))


def _perfis_e29(ctx, ativo=""):
    for nome, classe in PERFIS_E29:
        save_profile(Profile(name=nome, match=MatchCriteria(window_class=[classe])), origem="régua")
    ctx.state["active_profile"] = ativo


def _topo(html):
    achado = re.search(r'<span class="tn-tit">([^<]*)<span class="mj-do-jogo">([^<]*)</span>'
                       r'</span>', html)
    assert achado
    return achado.group(1) + achado.group(2)


def _forca_no_disco(lar, jogo=None):
    m = opcoes_ler_manifesto(lar)
    return opcoes.ler(m, lar, jogo)["forca"]


def opcoes_ler_manifesto(lar):
    return ler_manifesto(lar.codigo / "toque", exigir_api=False)


def test_a_janela_segue_o_jogo_do_perfil_ativo_grava_nele_e_volta_ao_padrao(janela, ctx, lar):
    a07, instalar, abrir = janela
    _perfis_e29(ctx, "Jogo um")
    instalar(**_opcoes_da_extensao())
    ponte = _PonteE4({"jogo": UM_E29})
    html = exp.janela_pintada(abrir(ponte)["blocos"])
    assert _topo(html) == "Toque · Jogo um", "D-2012-A-JANELA-DA-EXTENSAO-SEGUE-O-PERFIL-ATIVO"
    assert 'data-gesto="opcao-por-jogo"' not in html and "Para qual jogo" not in html, (
        "D-2012-A-JANELA-DO-IMERSAO-SEM-SELETOR")
    assert "Configurar ·" not in html and "pc-para" not in html
    assert "opcao-ao-padrao" not in html and "lanc-selo" not in html

    a07.guardar_opcao_da_modificacao(
        ctx, {"v": "toque:forca", "valor": "80", "evento": "change"}, ponte)
    assert _forca_no_disco(lar) == 33
    assert _forca_no_disco(lar, UM_E29) == 80
    html = exp.janela_pintada(a07._a_pintura_agora(ctx)["blocos"])
    assert 'data-gesto="opcao-ao-padrao" data-v="toque:forca"' in html
    assert ">Jogo um</span>" in html

    a07.opcao_ao_padrao(ctx, {"v": "toque:forca"}, ponte)
    assert _forca_no_disco(lar, UM_E29) == 33
    assert not re.search(r"opcao-ao-padrao", exp.janela_pintada(
        a07._a_pintura_agora(ctx)["blocos"]))


@pytest.mark.parametrize("ativo", ["Navegação", ""])
def test_sem_jogo_no_perfil_ativo_a_janela_vale_para_todo_jogo_e_grava_no_padrao(
        janela, ctx, lar, ativo):
    a07, instalar, abrir = janela
    _perfis_e29(ctx, ativo)
    instalar(**_opcoes_da_extensao())
    ponte = _PonteE4({"jogo": UM_E29})
    assert _topo(exp.janela_pintada(abrir(ponte)["blocos"])) == f"Toque · {exp.TODO_JOGO}", (
        "D-2012-A-JANELA-DA-EXTENSAO-SEGUE-O-PERFIL-ATIVO")
    a07.guardar_opcao_da_modificacao(
        ctx, {"v": "toque:forca", "valor": "60", "evento": "change"}, ponte)
    assert _forca_no_disco(lar) == 60
    assert not opcoes.caminho_por_jogo("toque", lar).exists()
    with pytest.raises(RuntimeError, match="não tem jogo"):
        a07.opcao_ao_padrao(ctx, {"v": "toque:forca"}, ponte)


def test_a_extensao_sem_opcao_por_jogo_diz_todo_jogo_mesmo_com_o_perfil_de_um_jogo(janela, ctx):
    _a07, instalar, abrir = janela
    _perfis_e29(ctx, "Jogo um")
    instalar("sem", opcoes=[{"id": "ids", "rotulo": "Jogos", "tipo": "jogos", "padrao": []}])
    html = exp.janela_pintada(abrir(_PonteE4({}), "sem")["blocos"])
    assert _topo(html) == f"Sem · {exp.TODO_JOGO}"
    assert "opcao-por-jogo" not in html


def test_trocar_o_perfil_ativo_redesenha_o_topo_e_muda_onde_grava(janela, ctx, lar):
    a07, instalar, abrir = janela
    _perfis_e29(ctx, "Jogo um")
    instalar(**_opcoes_da_extensao())
    ponte = _PonteE4({})
    assert _topo(exp.janela_pintada(abrir(ponte)["blocos"])) == "Toque · Jogo um"
    ctx.state["active_profile"] = "Jogo dois"
    assert _topo(_pintura(a07, ctx)) == "Toque · Jogo dois"
    a07.guardar_opcao_da_modificacao(
        ctx, {"v": "toque:forca", "valor": "70", "evento": "change"}, ponte)
    assert (_forca_no_disco(lar), _forca_no_disco(lar, UM_E29),
            _forca_no_disco(lar, DOIS_E29)) == (33, 33, 70)
    ctx.state["active_profile"] = "Navegação"
    assert _topo(_pintura(a07, ctx)) == f"Toque · {exp.TODO_JOGO}"


@pytest.mark.parametrize("ativo,em_cena,vale", [
    ("", "", True), ("", UM_E29, True), ("Jogo um", UM_E29, True),
    ("Jogo um", DOIS_E29, False), ("Jogo um", "", False), ("Jogo dois", UM_E29, False)])
def test_o_arrastar_so_chega_a_extensao_quando_vale_agora(
        janela, ctx, monkeypatch,
        ativo, em_cena, vale):
    a07, instalar, abrir = janela
    _perfis_e29(ctx, ativo)
    instalar(**_opcoes_da_extensao())
    ponte = _PonteE4({"jogo": em_cena} if em_cena else {})
    abrir(ponte)
    enviados = []
    monkeypatch.setattr(a07._OPCOES_VIVAS, "enviar", lambda *a: enviados.append(a))
    a07.arrastar_a_opcao_da_modificacao(
        ctx, {"v": "toque:forca", "valor": "70", "carimbo": 1.0}, ponte)
    assert bool(enviados) is vale


def test_o_arrastar_com_o_jogo_em_cena_que_tem_valor_proprio_nao_mexe_na_extensao(
        janela, ctx, lar, monkeypatch):
    a07, instalar, abrir = janela
    _perfis_e29(ctx, "Jogo um")
    instalar(**_opcoes_da_extensao())
    ponte = _PonteE4({"jogo": UM_E29})
    abrir(ponte)
    a07.guardar_opcao_da_modificacao(
        ctx, {"v": "toque:forca", "valor": "80", "evento": "change"}, ponte)
    ctx.state["active_profile"] = "Navegação"
    _pintura(a07, ctx)
    enviados = []
    monkeypatch.setattr(a07._OPCOES_VIVAS, "enviar", lambda *a: enviados.append(a))
    a07.arrastar_a_opcao_da_modificacao(
        ctx, {"v": "toque:forca", "valor": "70", "carimbo": 2.0}, ponte)
    assert enviados == []


TIPOS = ["Vibração", "Resistência", "Arco", "Vibração por posição"]


ESTILOS = ("terror", "geral")


JOGO_E30 = "steam_app_9912410"


def _herda(lado, cru=True):
    return {lado: {json.dumps(t, ensure_ascii=not cru): t for t in TIPOS}}


def _manifesto_e30(versao, com_herda=True, cru=True, mod_id="gatilhos", **mais):
    if versao == "0.6.0":
        tipos = [{"id": "tipo_do_l2", "rotulo": "L2", "tipo": "escolha", "escolhas": TIPOS,
                  "padrao": TIPOS[0]}]
    else:
        tipos = [{"id": "estilo_do_gatilho", "rotulo": "Estilo", "tipo": "escolha",
                  "escolhas": ["Terror", "Geral"], "padrao": "Geral"}]
        tipos += [{"id": f"tipo_do_l2_{e}", "rotulo": "L2", "tipo": "escolha", "escolhas": TIPOS,
                   "padrao": TIPOS[0],
                   **({"herda": _herda("tipo_do_l2", cru)} if com_herda else {})}
                  for e in ESTILOS]
    return {"id": mod_id, "nome": f"Gatilhos {mod_id}", "versao": versao,
            "api": ">=1,<3", "licenca": "MIT", "tipos": ["processo"],
            "processo": {"executar": ["python3", "m.py"]}, "opcoes": tipos, **mais}


def _instalada_e30(lg, raiz, manifesto):
    pasta = raiz / "fontes" / manifesto["id"]
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "m.py").write_text("", encoding="utf-8")
    (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto), encoding="utf-8")
    return instalador.instalar(str(pasta), lugares=lg).manifesto


def _da_pessoa(lg):
    return json.loads(opcoes.caminho("gatilhos", lg).read_text(encoding="utf-8"))


def _copia_e30(lg):
    return json.loads(opcoes.copia_da_extensao("gatilhos", lg).read_text(encoding="utf-8"))


def _subida(lg, tmp_path, com_herda=True):
    antiga = _instalada_e30(lg, tmp_path, _manifesto_e30("0.6.0"))
    opcoes.guardar(antiga, "tipo_do_l2", "Resistência", lg)
    opcoes.guardar(antiga, "tipo_do_l2", "Arco", lg, jogo=JOGO_E30)
    return _instalada_e30(lg, tmp_path, _manifesto_e30("0.6.1", com_herda))


def test_a_janela_e_o_processo_leem_o_valor_de_antes_depois_da_subida(lg, tmp_path):
    nova = _subida(lg, tmp_path)
    assert nova.versao == "0.6.1"
    lidas = opcoes.ler(nova, lg)
    assert {lidas[f"tipo_do_l2_{e}"] for e in ESTILOS} == {"Resistência"}
    opcoes.deixar_a_copia("gatilhos", lg, jogo="", manifesto=nova)
    copia = _copia_e30(lg)
    assert {copia[f"tipo_do_l2_{e}"] for e in ESTILOS} == {"Resistência"}
    assert "tipo_do_l2" not in copia
    assert {opcoes.do_jogo(nova, JOGO_E30, lg)[f"tipo_do_l2_{e}"] for e in ESTILOS} == {"Arco"}


def test_o_primeiro_guardar_grava_o_herdado_no_nome_novo(lg, tmp_path):
    nova = _subida(lg, tmp_path)
    opcoes.guardar(nova, "estilo_do_gatilho", "Terror", lg)
    pessoa = _da_pessoa(lg)
    assert "tipo_do_l2" not in pessoa
    assert {pessoa[f"tipo_do_l2_{e}"] for e in ESTILOS} == {"Resistência"}
    assert _copia_e30(lg)["tipo_do_l2_terror"] == "Resistência"
    opcoes.guardar(nova, "tipo_do_l2_geral", "Vibração por posição", lg, jogo=JOGO_E30)
    assert opcoes.do_jogo(nova, JOGO_E30, lg)["tipo_do_l2_terror"] == "Arco"


def test_o_valor_por_jogo_que_volta_ao_padrao_nao_herda_de_novo(lg, tmp_path):
    nova = _subida(lg, tmp_path)
    opcoes.ao_padrao(nova, "tipo_do_l2_terror", JOGO_E30, lg)
    assert "tipo_do_l2_terror" not in opcoes.do_jogo(nova, JOGO_E30, lg)
    assert opcoes.do_jogo(nova, JOGO_E30, lg)["tipo_do_l2_geral"] == "Arco"


def test_sem_o_herda_a_opcao_nova_nasce_no_padrao(lg, tmp_path):
    nova = _subida(lg, tmp_path, com_herda=False)
    assert {opcoes.ler(nova, lg)[f"tipo_do_l2_{e}"] for e in ESTILOS} == {"Vibração"}


def test_o_valor_fora_do_mapa_e_a_opcao_ainda_declarada_nao_se_herdam(lg, tmp_path):
    antiga = _instalada_e30(lg, tmp_path, _manifesto_e30("0.6.0"))
    opcoes.guardar(antiga, "tipo_do_l2", "Resistência", lg)
    fora = _manifesto_e30("0.6.1")
    for opcao in fora["opcoes"][1:]:
        opcao["herda"] = {"tipo_do_l2": {json.dumps("Galope"): "Arco"}}
    assert opcoes.ler(_instalada_e30(lg, tmp_path, fora), lg)["tipo_do_l2_terror"] == "Vibração"
    declarada = _manifesto_e30("0.6.1")
    declarada["opcoes"].append(_manifesto_e30("0.6.0")["opcoes"][0])
    lidas = opcoes.ler(_instalada_e30(lg, tmp_path, declarada), lg)
    assert (lidas["tipo_do_l2"], lidas["tipo_do_l2_terror"]) == ("Resistência", "Vibração")


@pytest.mark.parametrize("cru", [True, False], ids=["acento-cru", "acento-escapado"])
def test_o_mapa_com_o_acento_cru_ou_escapado_herda_na_subida_e_na_troca(lg, tmp_path, cru):
    antiga = _instalada_e30(lg, tmp_path, _manifesto_e30("0.6.0"))
    opcoes.guardar(antiga, "tipo_do_l2", "Resistência", lg)
    subida = _instalada_e30(lg, tmp_path, _manifesto_e30("0.6.1", cru=cru))
    assert opcoes.ler(subida, lg)["tipo_do_l2_terror"] == "Resistência"
    velha = _instalada_e30(lg, tmp_path, _manifesto_e30("0.6.0", mod_id="gatilhos-velho"))
    instalador.ligar(velha.id, permissoes_vistas=velha.permissoes, lugares=lg)
    opcoes.guardar(velha, "tipo_do_l2", "Resistência", lg)
    nova = _instalada_e30(lg, tmp_path, _manifesto_e30("0.6.1", cru=cru, mod_id="gatilhos-novo",
                                               substitui=["gatilhos-velho"]))
    assert opcoes.ler(nova, lg)["tipo_do_l2_terror"] == "Resistência"




_ate_e31, _supervisor_e31, _ligar_vendo = _base._ate, _base._supervisor, _base._ligar_vendo


_FILHO = textwrap.dedent('''
    import os, time
    with open(os.path.join(os.environ["HEFESTO_MOD_DADOS"], "relato"), "w") as f:
        f.write("vivo")
    while True:
        time.sleep(1)
''')


@pytest.fixture
def umask_002():
    antes = os.umask(0o002)
    try:
        yield
    finally:
        os.umask(antes)


def _instalar_e31(base, lar_e1):
    pasta = base / "fonte-exemplo"
    pasta.mkdir()
    (pasta / "hefesto-mod.json").write_text(json.dumps(_base._manifesto()), encoding="utf-8")
    (pasta / "mod.py").write_text(_FILHO, encoding="utf-8")
    instalar(str(pasta), lugares=lar_e1)
    _ligar_vendo("exemplo", lar_e1)


def _subir_e_ver(lar_e1):
    supervisor = _supervisor_e31(lar_e1, procurar_bwrap=False)
    visto = {}

    async def andar():
        await supervisor.iniciar()
        try:
            await _ate_e31(lambda: (lar_e1.dados / "exemplo" / "relato").exists())
            visto["modo"] = stat.S_IMODE((lar_e1.dados / "exemplo").stat().st_mode)
        finally:
            await supervisor.parar()

    asyncio.run(andar())
    return int(visto["modo"])


def test_a_pasta_nasce_fechada_com_umask_002(curto, lar_e1, umask_002):
    _instalar_e31(curto, lar_e1)
    shutil.rmtree(lar_e1.dados / "exemplo", ignore_errors=True)
    assert not (lar_e1.dados / "exemplo").exists()

    assert _subir_e_ver(lar_e1) == 0o700


def test_a_pasta_que_ja_existia_aberta_sai_fechada_na_subida(curto, lar_e1, umask_002):
    _instalar_e31(curto, lar_e1)
    (lar_e1.dados / "exemplo").mkdir(parents=True, exist_ok=True)
    (lar_e1.dados / "exemplo").chmod(0o775)
    assert stat.S_IMODE((lar_e1.dados / "exemplo").stat().st_mode) == 0o775

    assert _subir_e_ver(lar_e1) == 0o700


def test_a_pasta_ja_fechada_segue_fechada_e_o_supervisor_nao_mexe_no_conteudo(
    curto, lar_e1, umask_002
):
    _instalar_e31(curto, lar_e1)
    (lar_e1.dados / "exemplo").mkdir(parents=True, exist_ok=True)
    (lar_e1.dados / "exemplo").chmod(0o700)
    guardado = lar_e1.dados / "exemplo" / "guardado.json"
    guardado.write_text("{}", encoding="utf-8")
    guardado.chmod(0o640)

    assert _subir_e_ver(lar_e1) == 0o700
    assert stat.S_IMODE(guardado.stat().st_mode) == 0o640


def test_a_pasta_de_dados_fechada_acerta_so_a_pasta(tmp_path, umask_002):
    pasta = tmp_path / "pai" / "dados"

    sup.pasta_de_dados_fechada(pasta)

    assert stat.S_IMODE(pasta.stat().st_mode) == 0o700
    sup.pasta_de_dados_fechada(pasta)
    assert stat.S_IMODE(pasta.stat().st_mode) == 0o700


MESA_E32 = ("aa:bb:cc:00:00:71", "aa:bb:cc:00:00:72", "02:fe:00:00:00:73", "02:fe:00:00:00:74")


P1_E32, P2_E32, P3_E32, P4_E32 = MESA_E32


JANELA = struct.pack("<3h", 1000, -2000, 3000) + bytes(range(22))


JOGO_E32 = {"chave": "zelda", "nome": "Ocarina", "abrir": ["hefesto-hookshot"], "janela": "hookshot"}


def _modos(no_modo, livres="extensao:hook", resto="personalizado"):
    return {u: {"uniq": u, "jogador": i, "secoes": {
        "controles": livres if u in no_modo else resto}}
        for i, u in enumerate(MESA_E32, 1)}


@pytest.fixture
def _limpo_e32(monkeypatch):
    _com_pilula(monkeypatch, "hook")
    monkeypatch.setattr(tato_vivo, "_MODO_DA_ABA_DITO", _modos(MESA_E32))
    roteador.PESO_DA_MIRA.soltar()
    for dono in ("hook", "outra"):
        roteador.PESO_DA_MIRA.religar_de(dono)
    politica.ESCALA_DA_VIBRACAO.soltar()
    yield
    roteador.PESO_DA_MIRA.soltar()
    for dono in ("hook", "outra"):
        roteador.PESO_DA_MIRA.religar_de(dono)
    politica.ESCALA_DA_VIBRACAO.soltar()


@pytest.fixture
def lancador(tmp_path, monkeypatch):
    monkeypatch.setattr(xdg_paths, "mods_codigo_dir", lambda: tmp_path / "programas")
    monkeypatch.setattr(xdg_paths, "mods_dados_dir", lambda: tmp_path / "dados")
    comando = tmp_path / "bin" / "hefesto-hookshot"
    comando.parent.mkdir()
    comando.write_text("#!/bin/sh\nexit 0\n")
    comando.chmod(0o755)
    atalhos = tmp_path / "share" / "applications"
    atalhos.mkdir(parents=True)
    (atalhos / "hookshot.desktop").write_text(
        f"[Desktop Entry]\nType=Application\nName=Hookshot\nExec={comando}\nCategories=Game;\n")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "share"))
    monkeypatch.setenv("XDG_DATA_DIRS", str(tmp_path / "sistema"))
    monkeypatch.setenv("PATH", f"{comando.parent}{os.pathsep}/usr/bin")
    return os.path.realpath(comando)


class _Abridor:
    def __init__(self, falha=None):
        self.abertos: list[tuple[str, list[str]]] = []
        self.falha = falha

    def __call__(self, mod_id, argv, chave=""):
        if self.falha is not None:
            raise self.falha
        self.abertos.append((mod_id, list(argv)))
        return "unidade"


async def _porta_e32(caminho, abridor, bus=None):
    async def escritor(_m, _p):
        return {"status": "ok"}

    porta = Porta(caminho, bus or EventBus(), escritor=escritor,
                  o_jogo_escreve=lambda _u, _c: False,
                  uniq_do_posto=lambda: P1_E32, abrir_o_jogo=abridor, apelidos=ApelidosQueLembram())
    await porta.iniciar()
    return porta


async def _entrar_e32(porta, caminho, ficha, mod_id, permissoes):
    porta.registrar(ficha, mod_id, os.getpid(), permissoes, comandos=("hefesto-hookshot",))
    cliente = _Cliente(caminho)
    await asyncio.to_thread(cliente.pedir, "mod.ola", {"ficha": ficha})
    return cliente


@pytest.mark.usefixtures("_limpo_e32")
def test_as_permissoes_e_o_topico_novos_estao_no_manifesto():
    assert permissao_valida("pedir:lancador.abrir")
    assert permissao_valida("ler:jogo.estilo")


@pytest.mark.usefixtures("_limpo_e32")
def test_lancador_abrir_sem_permissao_recusa_e_com_o_id_de_outra_extensao_recusa(lancador):
    async def corrida():
        with tempfile.TemporaryDirectory(prefix="pa") as pasta:
            caminho = Path(pasta) / "m.sock"
            abridor = _Abridor()
            porta = await _porta_e32(caminho, abridor)
            outra = await _entrar_e32(porta, caminho, "f-o", "outra",
                                  ["lancador", "pedir:lancador.abrir"])
            sem = await _entrar_e32(porta, caminho, "f-s", "sem", ["lancador"])
            com = await _entrar_e32(porta, caminho, "f-c", "hook",
                                ["lancador", "pedir:lancador.abrir"])
            try:
                await asyncio.to_thread(outra.pedir, "lancador.jogos", {"jogos": [
                    {**JOGO_E32, "chave": "da-outra"}]})
                await asyncio.to_thread(com.pedir, "lancador.jogos", {"jogos": [JOGO_E32]})
                sem_permissao = await asyncio.to_thread(
                    sem.pedir, "lancador.abrir", {"chave": "zelda"})
                de_outra = await asyncio.to_thread(
                    com.pedir, "lancador.abrir", {"chave": "da-outra"})
                desconhecido = await asyncio.to_thread(
                    com.pedir, "lancador.abrir", {"chave": "nenhum"})
                aberto = await asyncio.to_thread(com.pedir, "lancador.abrir", {"chave": "zelda"})
                assert abridor.abertos == [("hook", [lancador])]
            finally:
                for cliente in (outra, sem, com):
                    cliente.fechar()
                await porta.parar()
            return sem_permissao, de_outra, desconhecido, aberto

    sem_permissao, de_outra, desconhecido, aberto = asyncio.run(corrida())
    assert sem_permissao["error"]["code"] == CODE_SEM_PERMISSAO
    assert "pedir:lancador.abrir" in sem_permissao["error"]["message"]
    assert de_outra["error"]["code"] == CODE_SEM_PERMISSAO
    assert "outra extensão" in de_outra["error"]["message"]
    assert desconhecido["error"]["code"] == CODE_INVALID_PARAMS
    assert aberto["result"] == {"aberto": True, "chave": "zelda"}


@pytest.mark.usefixtures("_limpo_e32")
@pytest.mark.parametrize("escrita", [None, "{pasta}", "{pasta}/*", "{comando}"])
def test_o_jogo_que_nao_abre_volta_com_o_motivo(lancador, monkeypatch, escrita):
    abridor = _Abridor(None if escrita else OSError("sem systemd"))
    if escrita:
        molde = escrita.format(pasta=Path(lancador).parent, comando=lancador)
        monkeypatch.setattr(censo, "escritas_das_extensoes", lambda *_a, **_k: [molde])

    async def corrida():
        with tempfile.TemporaryDirectory(prefix="pa") as pasta:
            caminho = Path(pasta) / "m.sock"
            porta = await _porta_e32(caminho, abridor)
            com = await _entrar_e32(porta, caminho, "f-c", "hook",
                                ["lancador", "pedir:lancador.abrir"])
            try:
                await asyncio.to_thread(com.pedir, "lancador.jogos", {"jogos": [JOGO_E32]})
                return await asyncio.to_thread(com.pedir, "lancador.abrir", {"chave": "zelda"})
            finally:
                com.fechar()
                await porta.parar()

    falhou = asyncio.run(corrida())
    assert falhou["error"]["code"] == CODE_NAO_ESCREVEU
    assert falhou["error"]["message"] == "o jogo não abriu"


@pytest.mark.usefixtures("_limpo_e32")
@pytest.mark.parametrize("termo", [
    "--lua-script=/x.lua", "-e", "steam://rungameid/1", "file:///x", "a=b", "", "x\nsh",
    "/Jogos/Zelda (US)/rom.z64", "a/b", "..", "Zelda (US)", "sg"])
def test_lancador_abrir_so_passa_o_comando_e_o_id_e_recusa_opcao_endereco_e_igual(lancador, termo):
    bom_argv = ["hefesto-hookshot", "ocarina_1.0", "Zelda(US)1,0+"]

    async def corrida():
        with tempfile.TemporaryDirectory(prefix="pa") as pasta:
            caminho = Path(pasta) / "m.sock"
            abridor = _Abridor()
            porta = await _porta_e32(caminho, abridor)
            com = await _entrar_e32(porta, caminho, "f-c", "hook",
                                ["lancador", "pedir:lancador.abrir"])
            try:
                await asyncio.to_thread(com.pedir, "lancador.jogos", {"jogos": [
                    {**JOGO_E32, "chave": "ruim", "abrir": ["hefesto-hookshot", termo]},
                    {**JOGO_E32, "chave": "bom", "abrir": bom_argv}]})
                ruim = await asyncio.to_thread(com.pedir, "lancador.abrir", {"chave": "ruim"})
                bom = await asyncio.to_thread(com.pedir, "lancador.abrir", {"chave": "bom"})
            finally:
                com.fechar()
                await porta.parar()
            return ruim, bom, abridor.abertos

    ruim, bom, abertos = asyncio.run(corrida())
    assert ruim["error"]["code"] == CODE_SEM_PERMISSAO
    assert bom["result"] == {"aberto": True, "chave": "bom"}
    assert abertos == [("hook", [lancador, *bom_argv[1:]])]


@pytest.mark.usefixtures("_limpo_e32")
def test_o_abridor_do_servico_recusa_sob_a_suite():
    with pytest.raises(OSError):
        porta_mod.abrir_pelo_lancador("hook", ["hefesto-hookshot"])


def _forca(uniq):
    daemon = SimpleNamespace(config=DaemonConfig(), controller=SimpleNamespace())
    return politica.apply_rumble_policy(daemon, 200, 200, uniq=uniq)[0]


@pytest.mark.usefixtures("_limpo_e32")
@pytest.mark.parametrize("alvo", MESA_E32)
def test_vibracao_escala_pela_metade_corta_so_aquele_controle(alvo):
    async def corrida():
        with tempfile.TemporaryDirectory(prefix="pa") as pasta:
            caminho = Path(pasta) / "m.sock"
            porta = await _porta_e32(caminho, _Abridor())
            sem = await _entrar_e32(porta, caminho, "f-s", "outra", ["escrever:luz"])
            com = await _entrar_e32(porta, caminho, "f-c", "hook", ["escrever:vibracao"])
            try:
                recusa = await asyncio.to_thread(
                    sem.pedir, "vibracao.escala", {"uniq": alvo, "escala": 0.5})
                aceito = await asyncio.to_thread(
                    com.pedir, "vibracao.escala", {"uniq": alvo, "escala": 0.5})
                durante = {u: _forca(u) for u in MESA_E32}
                com.fechar()
                for _ in range(100):
                    if politica.ESCALA_DA_VIBRACAO.de(alvo) == 1.0:
                        break
                    await asyncio.sleep(0.02)
                depois = {u: _forca(u) for u in MESA_E32}
            finally:
                sem.fechar()
                await porta.parar()
            return recusa, aceito, durante, depois

    inteira = _forca(P1_E32)
    recusa, aceito, durante, depois = asyncio.run(corrida())
    assert recusa["error"]["code"] == CODE_SEM_PERMISSAO
    assert aceito["result"] == {"status": "ok", "escala": 0.5}
    assert inteira > 0
    assert durante == {u: (round(inteira / 2) if u == alvo else inteira) for u in MESA_E32}
    assert depois == dict.fromkeys(MESA_E32, inteira)


@pytest.mark.usefixtures("_limpo_e32")
def test_vibracao_escala_fora_da_faixa_ou_sem_uniq_recusa():
    async def corrida():
        with tempfile.TemporaryDirectory(prefix="pa") as pasta:
            caminho = Path(pasta) / "m.sock"
            porta = await _porta_e32(caminho, _Abridor())
            com = await _entrar_e32(porta, caminho, "f-c", "hook", ["escrever:vibracao"])
            try:
                return [await asyncio.to_thread(com.pedir, "vibracao.escala", p) for p in (
                    {"uniq": P2_E32, "escala": 1.5}, {"escala": 0.5}, {"uniq": P2_E32, "escala": True})]
            finally:
                com.fechar()
                await porta.parar()

    for resposta in asyncio.run(corrida()):
        assert resposta["error"]["code"] == CODE_INVALID_PARAMS


@pytest.mark.usefixtures("_limpo_e32")
@pytest.mark.parametrize("alvo", MESA_E32)
def test_mira_ligada_false_desliga_o_giro_so_daquele_controle_nas_duas_mascaras(alvo):
    arranjo = roteador.ArranjoDeMovimento(destino=roteador.DESTINO_ANALOGICO_DIREITO)
    giro = (40.0, 60.0, 0.0)

    def deflexao(uniq):
        roteador.zerar_o_resto(SimpleNamespace(), uniq)
        return roteador.deflexao_do_tique(SimpleNamespace(), uniq, giro, arranjo,
                                          roteador.PESO_DA_MIRA.ganho(uniq))

    async def corrida():
        with tempfile.TemporaryDirectory(prefix="pa") as pasta:
            caminho = Path(pasta) / "m.sock"
            porta = await _porta_e32(caminho, _Abridor())
            sem = await _entrar_e32(porta, caminho, "f-s", "outra", ["escrever:vibracao"])
            com = await _entrar_e32(porta, caminho, "f-c", "hook", ["escrever:mira"])
            try:
                recusa = await asyncio.to_thread(
                    sem.pedir, "mira.ligada", {"uniq": alvo, "ligada": False})
                desligada = await asyncio.to_thread(
                    com.pedir, "mira.ligada", {"uniq": alvo, "ligada": False})
                for uniq in MESA_E32:
                    janela = roteador.janela_que_sai(uniq, JANELA)
                    if uniq == alvo:
                        assert struct.unpack_from("<3h", janela) == (0, 0, 0)
                        assert janela[6:] == JANELA[6:]
                        assert deflexao(uniq) == (0, 0)
                    else:
                        assert janela == JANELA
                        assert deflexao(uniq) != (0, 0)
                ligada = await asyncio.to_thread(
                    com.pedir, "mira.ligada", {"uniq": alvo, "ligada": True})
                assert roteador.janela_que_sai(alvo, JANELA) == JANELA
                await asyncio.to_thread(com.pedir, "mira.ligada", {"uniq": alvo, "ligada": False})
                com.fechar()
                for _ in range(100):
                    if roteador.janela_que_sai(alvo, JANELA) == JANELA:
                        break
                    await asyncio.sleep(0.02)
                assert roteador.janela_que_sai(alvo, JANELA) == JANELA
            finally:
                sem.fechar()
                await porta.parar()
            return recusa, desligada, ligada

    recusa, desligada, ligada = asyncio.run(corrida())
    assert recusa["error"]["code"] == CODE_SEM_PERMISSAO
    assert desligada["result"] == {"status": "ok", "ligada": False}
    assert ligada["result"] == {"status": "ok", "ligada": True}


@pytest.mark.usefixtures("_limpo_e32")
def test_o_giro_desligado_sobrevive_ao_jogo_que_fecha_e_sai_no_parar_tudo():
    async def corrida():
        with tempfile.TemporaryDirectory(prefix="pa") as pasta:
            caminho = Path(pasta) / "m.sock"
            porta = await _porta_e32(caminho, _Abridor())
            com = await _entrar_e32(porta, caminho, "f-c", "hook", ["escrever:mira"])
            try:
                await asyncio.to_thread(com.pedir, "mira.ligada", {"uniq": P3_E32, "ligada": False})
                roteador.PESO_DA_MIRA.soltar()
                depois_do_jogo = roteador.janela_que_sai(P3_E32, JANELA)
                porta.parar_tudo("hook")
                depois_do_parar = roteador.janela_que_sai(P3_E32, JANELA)
            finally:
                com.fechar()
                await porta.parar()
            return depois_do_jogo, depois_do_parar

    depois_do_jogo, depois_do_parar = asyncio.run(corrida())
    assert struct.unpack_from("<3h", depois_do_jogo) == (0, 0, 0)
    assert depois_do_parar == JANELA


@pytest.mark.usefixtures("_limpo_e32")
@pytest.mark.parametrize("com_pilula", [True, False])
def test_mira_ligada_so_onde_a_secao_deixa_e_o_todos_vira_esse_conjunto(monkeypatch, com_pilula):
    _com_pilula(monkeypatch, *["hook"] * com_pilula)
    de_outra = {} if com_pilula else {"livres": "personalizado", "resto": "extensao:outra"}
    monkeypatch.setattr(tato_vivo, "_MODO_DA_ABA_DITO", _modos((P2_E32, P4_E32), **de_outra))

    async def corrida():
        with tempfile.TemporaryDirectory(prefix="pa") as pasta:
            caminho = Path(pasta) / "m.sock"
            porta = await _porta_e32(caminho, _Abridor())
            com = await _entrar_e32(porta, caminho, "f-c", "hook", ["escrever:mira"])
            try:
                fora = await asyncio.to_thread(
                    com.pedir, "mira.ligada", {"uniq": P3_E32, "ligada": False})
                todos = await asyncio.to_thread(com.pedir, "mira.ligada", {
                    "uniq": roteador.TODOS_OS_CONTROLES, "ligada": False})
                desligados = {u: roteador.janela_que_sai(u, JANELA) != JANELA for u in MESA_E32}
                await asyncio.to_thread(com.pedir, "mira.ligada", {
                    "uniq": roteador.TODOS_OS_CONTROLES, "ligada": True})
                monkeypatch.setattr(tato_vivo, "_MODO_DA_ABA_DITO", _modos((), **de_outra))
                nenhum = await asyncio.to_thread(com.pedir, "mira.ligada", {
                    "uniq": roteador.TODOS_OS_CONTROLES, "ligada": False})
            finally:
                com.fechar()
                await porta.parar()
            return fora, todos, desligados, nenhum

    fora, todos, desligados, nenhum = asyncio.run(corrida())
    assert fora["error"]["code"] == CODE_NAO_ESCREVEU
    assert todos["result"] == {"status": "ok", "ligada": False}
    assert desligados == {P1_E32: False, P2_E32: True, P3_E32: False, P4_E32: True}
    assert nenhum["error"]["code"] == CODE_NAO_ESCREVEU
    assert all(roteador.janela_que_sai(u, JANELA) == JANELA for u in MESA_E32)


@pytest.mark.usefixtures("_limpo_e32")
@pytest.mark.parametrize("alvo", MESA_E32)
def test_o_giro_volta_quando_a_secao_controles_sai_do_modo_da_extensao(alvo):
    async def corrida():
        with tempfile.TemporaryDirectory(prefix="pa") as pasta:
            bus = EventBus()
            bus.bind_loop(asyncio.get_running_loop())
            caminho = Path(pasta) / "m.sock"
            porta = await _porta_e32(caminho, _Abridor(), bus)
            com = await _entrar_e32(porta, caminho, "f-c", "hook", ["escrever:mira"])
            try:
                await asyncio.to_thread(com.pedir, "mira.ligada", {
                    "uniq": roteador.TODOS_OS_CONTROLES, "ligada": False})
                bus.publish(EventTopic.MODO_ABA, {"uniq": alvo, "secoes": {
                    "controles": "personalizado"}})
                for _ in range(100):
                    if roteador.janela_que_sai(alvo, JANELA) == JANELA:
                        break
                    await asyncio.sleep(0.02)
                volta = roteador.janela_que_sai(alvo, JANELA)
                outros = {u: roteador.janela_que_sai(u, JANELA) == JANELA
                          for u in MESA_E32 if u != alvo}
            finally:
                com.fechar()
                await porta.parar()
            return volta, outros

    volta, outros = asyncio.run(corrida())
    assert volta == JANELA
    assert outros == {u: False for u in MESA_E32 if u != alvo}


@pytest.mark.usefixtures("_limpo_e32")
def test_mira_ligada_num_jogo_com_anticheat_pede_a_chave_do_jogo(monkeypatch, tmp_path):
    (tmp_path / "EasyAntiCheat").mkdir()
    monkeypatch.setattr(prontuario_dos_jogos, "jogos_instalados",
                        lambda: [("4242", "Jogo", tmp_path)])
    chaves = ChavesDaMemoria(arquivo_das_chaves().with_name(porta_mod.ARQUIVO_DO_PESO_DA_MIRA))

    async def corrida():
        with tempfile.TemporaryDirectory(prefix="pa") as pasta:
            bus = EventBus()
            bus.publish(EventTopic.JOGO_IDENTIDADE, {"chave": "steam_app_4242"})
            caminho = Path(pasta) / "m.sock"
            porta = await _porta_e32(caminho, _Abridor(), bus)
            com = await _entrar_e32(porta, caminho, "f-c", "hook", ["escrever:mira"])
            try:
                sem_chave = await asyncio.to_thread(
                    com.pedir, "mira.ligada", {"uniq": P2_E32, "ligada": False})
                religar = await asyncio.to_thread(
                    com.pedir, "mira.ligada", {"uniq": P2_E32, "ligada": True})
                chaves.gravar("steam_app_4242", True, anticheat="Easy Anti-Cheat", aviso_visto=True)
                com_chave = await asyncio.to_thread(
                    com.pedir, "mira.ligada", {"uniq": P2_E32, "ligada": False})
            finally:
                com.fechar()
                await porta.parar()
            return sem_chave, religar, com_chave

    sem_chave, religar, com_chave = asyncio.run(corrida())
    assert sem_chave["error"]["code"] == CODE_NAO_ESCREVEU
    assert religar["result"] == {"status": "ok", "ligada": True}
    assert com_chave["result"] == {"status": "ok", "ligada": False}


PERMISSOES_E33 = ["ler:movimento", "ler:entradas", "ler:botoes", "ler:bateria"]


async def _entrar_e33(pasta, ficha, topicos, **extra):
    ext = _ExtensaoE33(pasta / "mods.sock")
    await asyncio.to_thread(ext.pedir, "mod.ola", {"ficha": ficha})
    assinou = await asyncio.to_thread(ext.pedir, "eventos.assinar", {"topicos": topicos, **extra})
    assert "result" in assinou
    return ext


async def _porta_de_duas(pasta, relogio):
    porta = await _porta_e33(pasta, relogio)
    porta.registrar("ficha", "exemplo", os.getpid(), PERMISSOES_E33)
    porta.registrar("outra-ficha", "outra", os.getpid(), PERMISSOES_E33)
    return porta


def _conexao_de(porta, mod_id):
    (con,) = [c for c in porta._conexoes if c.sessao and c.sessao.mod_id == mod_id]
    return con


def _vivas(tarefas):
    return [t for t in tarefas if not t.done()]


@pytest.mark.parametrize("mesa", list(MESAS))
def test_desassinar_o_movimento_fecha_o_leitor_de_cada_controle(curto, mesa):
    relogio = _RelogioE33()

    async def corrida():
        porta = await _porta_de_duas(curto, relogio)
        ensaio = _Mesa(porta, MESAS[mesa])
        ensaio.hub = _hub_que_descobre(ensaio.uniqs, relogio)
        ensaio.daemon._garantir_sensor_hub = lambda: ensaio.hub
        ext = await _entrar_e33(curto, "ficha", ["movimento"])
        try:
            ensaio.tique(relogio)
            ensaio.hub.reconciliar()
            abertos, leitores = set(ensaio.hub._motion), dict(ensaio.hub._motion)
            con = _conexao_de(porta, "exemplo")
            tarefas = list(con.tarefas)
            resposta = await asyncio.to_thread(
                ext.pedir, "eventos.desassinar", {"topicos": ["movimento"]})
            await _esperar(lambda: not _vivas(tarefas))
            for _ in range(3):
                ensaio.tique(relogio, SensorHub._DEMANDA_TTL_S)
            ensaio.hub.reconciliar()
            de_novo = await asyncio.to_thread(
                ext.pedir, "eventos.assinar", {"topicos": ["bateria"]})
            return {
                "abertos": abertos, "leitores": leitores, "resposta": resposta,
                "le": porta.le_o_movimento(), "filas": list(con.filas_do_movimento),
                "quedas": porta.bus.subscriber_count(EventTopic.CONTROLLER_DISCONNECTED),
                "depois": set(ensaio.hub._motion), "de_novo": de_novo,
                "tarefas": _vivas(tarefas),
            }
        finally:
            ext.fechar()
            await porta.parar()

    r = asyncio.run(corrida())
    assert r["abertos"] == set(UNIQS[: len(MESAS[mesa])])
    assert r["resposta"].get("result") == {"desassinados": ["movimento"]}
    assert not r["le"] and r["filas"] == []
    assert r["quedas"] == 0
    assert r["tarefas"] == []
    assert r["depois"] == set()
    assert all(leitor.parado for leitor in r["leitores"].values())
    assert "result" in r["de_novo"]


def test_a_que_desassina_larga_so_o_do_usuario(curto):
    relogio = _RelogioE33()

    async def corrida():
        porta = await _porta_de_duas(curto, relogio)
        ensaio = _Mesa(porta, MESAS["mista"])
        ensaio.hub = _hub_que_descobre(ensaio.uniqs, relogio)
        ensaio.daemon._garantir_sensor_hub = lambda: ensaio.hub
        uma = await _entrar_e33(curto, "ficha", ["movimento"])
        outra = await _entrar_e33(curto, "outra-ficha", ["movimento"])
        try:
            ensaio.tique(relogio)
            ensaio.hub.reconciliar()
            await asyncio.to_thread(_drenar, uma, 0.2)
            await asyncio.to_thread(_drenar, outra, 0.2)
            resposta = await asyncio.to_thread(
                uma.pedir, "eventos.desassinar", {"topicos": ["movimento"]})
            for leitor in ensaio.hub._motion.values():
                leitor.giro = (300.0, 0.0, 0.0)
            for _ in range(3):
                ensaio.tique(relogio, SensorHub._DEMANDA_TTL_S)
            ensaio.hub.reconciliar()
            return {
                "resposta": resposta,
                "da_uma": await asyncio.to_thread(_drenar, uma, 0.3),
                "da_outra": await asyncio.to_thread(_drenar, outra, 0.3),
                "vivos": set(ensaio.hub._motion),
            }
        finally:
            uma.fechar()
            outra.fechar()
            await porta.parar()

    r = asyncio.run(corrida())
    assert "result" in r["resposta"]
    assert r["da_uma"] == []
    assert {e["dados"]["uniq"] for e in r["da_outra"]} == set(UNIQS)
    assert r["vivos"] == set(UNIQS)


@pytest.mark.parametrize("dedos", [False, True])
def test_as_entradas_desassinam_e_largam_os_dedos(curto, dedos):
    relogio = _RelogioE33()

    async def corrida():
        porta = await _porta_de_duas(curto, relogio)
        ext = await _entrar_e33(curto, "ficha", ["entradas"], dedos=dedos)
        try:
            antes = (porta.le_as_entradas(), porta.pede_os_dedos())
            con = _conexao_de(porta, "exemplo")
            tarefas = list(con.tarefas)
            resposta = await asyncio.to_thread(
                ext.pedir, "eventos.desassinar", {"topicos": ["entradas"]})
            await _esperar(lambda: not _vivas(tarefas))
            return {
                "antes": antes, "resposta": resposta,
                "depois": (porta.le_as_entradas(), porta.pede_os_dedos()),
                "tarefas": _vivas(tarefas) + con.tarefas, "quer": con.quer_os_dedos,
                "quedas": porta.bus.subscriber_count(EventTopic.CONTROLLER_DISCONNECTED),
            }
        finally:
            ext.fechar()
            await porta.parar()

    r = asyncio.run(corrida())
    assert r["antes"] == (True, dedos)
    assert r["resposta"].get("result") == {"desassinados": ["entradas"]}
    assert r["depois"] == (False, False)
    assert not r["quer"]
    assert r["tarefas"] == [] and r["quedas"] == 0


def test_os_botoes_desassinam(curto):
    relogio = _RelogioE33()

    async def corrida():
        porta = await _porta_de_duas(curto, relogio)
        ext = await _entrar_e33(curto, "ficha", ["botoes"])
        try:
            porta.botoes_do_tique({P2_E33: frozenset()}, lambda uniq: 2)
            con = _conexao_de(porta, "exemplo")
            tarefas = list(con.tarefas)
            resposta = await asyncio.to_thread(
                ext.pedir, "eventos.desassinar", {"topicos": ["botoes"]})
            porta.botoes_do_tique({P2_E33: frozenset({"cross"})}, lambda uniq: 2)
            await _esperar(lambda: not _vivas(tarefas))
            return {"resposta": resposta, "le": porta.le_os_botoes(),
                    "eventos": await asyncio.to_thread(_drenar, ext, 0.3),
                    "tarefas": _vivas(tarefas) + con.tarefas}
        finally:
            ext.fechar()
            await porta.parar()

    r = asyncio.run(corrida())
    assert r["resposta"].get("result") == {"desassinados": ["botoes"]}
    assert not r["le"] and r["eventos"] == []
    assert r["tarefas"] == []


def test_o_topico_dos_botoes_fala_os_nomes_do_guia(curto, monkeypatch):
    mesa = {P1: frozenset(), P2_E33: frozenset()}
    monkeypatch.setattr(poll, "botoes_de_cada_controle", lambda _d, _b: dict(mesa))
    relogio = _RelogioE33()

    async def corrida():
        porta = await _porta_de_duas(curto, relogio)
        ext = await _entrar_e33(curto, "ficha", ["botoes"])
        servico = types.SimpleNamespace(
            _mods_supervisor=types.SimpleNamespace(porta=porta), controller=None)
        try:
            for apertado in (frozenset(), frozenset({"l2_btn", "r2_btn", "mic_btn"}), frozenset()):
                mesa[P2_E33] = apertado
                botoes_de_todo_controle_no_servico(servico, frozenset(), frozenset())
            return await asyncio.to_thread(_drenar, ext, 0.3)
        finally:
            ext.fechar()
            await porta.parar()

    nomes = {"l2", "r2", "mic_btn"}
    vistos = [e["dados"] for e in asyncio.run(corrida())]
    assert {(d["botao"], d["pressed"]) for d in vistos} == {
        (n, p) for n in nomes for p in (True, False)}
    sessao = types.SimpleNamespace(permissoes={"ler:conexao"})
    assert nomes <= set(arte_do_controle(sessao, {})["pecas"])


def test_um_topico_do_barramento_desassina(curto):
    relogio = _RelogioE33()

    async def corrida():
        porta = await _porta_de_duas(curto, relogio)
        ext = await _entrar_e33(curto, "ficha", ["bateria", "movimento"])
        try:
            resposta = await asyncio.to_thread(
                ext.pedir, "eventos.desassinar", {"topicos": ["bateria"]})
            porta.bus.publish(EventTopic.BATTERY_CHANGE, {"uniq": P2_E33, "pct": 40})
            return {"resposta": resposta,
                    "inscritos": porta.bus.subscriber_count(EventTopic.BATTERY_CHANGE),
                    "eventos": await asyncio.to_thread(_drenar, ext, 0.3),
                    "movimento": porta.le_o_movimento()}
        finally:
            ext.fechar()
            await porta.parar()

    r = asyncio.run(corrida())
    assert r["resposta"].get("result") == {"desassinados": ["bateria"]}
    assert r["inscritos"] == 0 and r["eventos"] == []
    assert r["movimento"]


@pytest.mark.parametrize("topicos", [["movimento", "botoes"], ["movimento", "inventado"], [], None])
def test_topico_nao_assinado_ou_desconhecido_e_recusa_sem_efeito(curto, topicos):
    relogio = _RelogioE33()

    async def corrida():
        porta = await _porta_de_duas(curto, relogio)
        ext = await _entrar_e33(curto, "ficha", ["movimento"])
        try:
            resposta = await asyncio.to_thread(
                ext.pedir, "eventos.desassinar", {"topicos": topicos})
            return resposta, porta.le_o_movimento()
        finally:
            ext.fechar()
            await porta.parar()

    resposta, segue = asyncio.run(corrida())
    assert resposta["error"]["code"] == CODE_INVALID_PARAMS
    assert segue


MACS = tuple(f"AA:BB:CC:00:00:{n:02X}" for n in (0x31, 0x32, 0x33, 0x34))


UNIQS_E34 = tuple(m.lower() for m in MACS)


PLANOS = tuple(m.replace(":", "").lower() for m in MACS)


CABO, RADIO = ConnectionType.USB, ConnectionType.BT


TRANSPORTES = (CABO, CABO, RADIO, RADIO)


MESAS_E34 = pytest.mark.parametrize(
    "transportes", [TRANSPORTES, (RADIO,) * 4],
    ids=["dois-no-cabo-e-dois-no-radio", "quatro-no-radio"])


CORES = ((10, 20, 30), (40, 50, 60), (70, 80, 90), (100, 110, 120))


PERFIS = (te.rigid(2, 100), te.rigid(4, 150), te.rigid(6, 200), te.rigid(8, 250))


IMPACTO = te.bloco_do_efeito(te.build_from_name("Feedback", [3, 8]))


OFF = te.bloco_do_efeito(te.off())


DANO = (255, 0, 0)


R2 = slice(10, 21)


L2 = slice(21, 32)


EXT_E34 = "extensao:imersao"


def _handle(transporte):
    inst = bp._PinnedPyDualSense.__new__(bp._PinnedPyDualSense)
    inst.leftMotor = 0
    inst.rightMotor = 0
    inst.light = DSLight()
    inst.audio = DSAudio()
    inst.triggerL = DSTrigger()
    inst.triggerR = DSTrigger()
    inst.conType = transporte
    inst._suppress_leds = True
    inst._rumble_active = False
    inst._rumble_stop_pending = False
    inst._bt_seq = 0
    inst._raw_trigger_right = None
    inst._raw_trigger_left = None
    inst.connected = True
    inst.writeReport = lambda dados: len(dados)
    return inst


class _RelogioE34:
    def __init__(self):
        self.agora = 100.0

    def __call__(self):
        return self.agora


class _Cena:
    def __init__(self, tmp_path, monkeypatch, perfis=PERFIS, transportes=TRANSPORTES):
        self.transportes = transportes

        monkeypatch.setattr(radio_da_mesa, "adaptador_por_uniq",
                            lambda uniqs: dict.fromkeys(uniqs, "hci0"))
        self.relogio = _RelogioE34()
        reader = bp.EvdevReader(device_path=None)
        reader._device_path = None
        self.backend = bp.PyDualSenseController(evdev_reader=reader)
        self.backend._handles = {m: _handle(t) for m, t in zip(MACS, transportes, strict=True)}
        self.backend._primary_key = MACS[0]
        with self.backend._io_lock:
            self.backend._aplicar_os_pisos_de_escrita_locked()
        self.backend.reset_profile_overrides({
            u: OutputSpec(trigger_right=perfis[i], led=CORES[i])
            for i, u in enumerate(PLANOS) if perfis[i] is not None
        })
        for mac, handle in self.backend._handles.items():
            self.backend._reapply_desired(mac, handle)
        daemon = MagicMock()
        daemon.config = DaemonConfig()
        daemon.is_native_mode.return_value = False
        self.servidor = IpcServer(
            controller=self.backend, store=StateStore(), profile_manager=MagicMock(),
            socket_path=tmp_path / "ipc.sock", daemon=daemon)
        self.fonte = tv.FonteDeFora(tv.Teto(), modo_de=lambda _u: tv.MODO_DUALSENSE,
                                    relogio=self.relogio)
        self.escritas: list[tuple[str, dict[str, Any]]] = []

    async def escritor(self, metodo, pedido):
        self.escritas.append((metodo, pedido))
        return await self.servidor._handlers[metodo](pedido)

    def r2(self, i):
        return bytes(self.backend._handles[MACS[i]]._build_common(rumble_asserted=False)[R2])

    def l2(self, i):
        return bytes(self.backend._handles[MACS[i]]._build_common(rumble_asserted=False)[L2])

    def cor(self, i):
        return tuple(self.backend._handles[MACS[i]].light.TouchpadColor)  # type: ignore[return-value]

    def perfil(self, i):
        return te.bloco_do_efeito(PERFIS[i])

    async def andar(self, segundos):
        self.relogio.agora += segundos
        self.fonte.andar(self.relogio.agora)
        for _ in range(6):
            await asyncio.sleep(0)


def _correr(tmp_path, monkeypatch, roteiro, **cena):
    async def corrida():
        mesa = _Cena(tmp_path, monkeypatch, **cena)
        caminho = Path(tempfile.mkdtemp(prefix="pd", dir="/tmp")) / "mods.sock"
        porta = Porta(caminho, EventBus(), escritor=mesa.escritor,
                      o_jogo_escreve=lambda _u, _c: False, uniq_do_posto=lambda: UNIQS_E34[0],
                      arbitro=lambda: mesa.fonte, apelidos=ApelidosQueLembram())
        await porta.iniciar()
        porta.registrar("ficha", "imersao", os.getpid(), ["escrever:gatilho", "escrever:luz"])
        cliente = _Cliente(caminho)
        try:
            await asyncio.to_thread(cliente.pedir, "mod.ola", {"ficha": "ficha"})

            async def pedir(metodo, params):
                return await asyncio.to_thread(cliente.pedir, metodo, params)

            return await roteiro(mesa, pedir)
        finally:
            cliente.fechar()
            await porta.parar()
            shutil.rmtree(caminho.parent, ignore_errors=True)

    return asyncio.run(corrida())


def _golpe(i, lado="direito", **mais):
    return {"uniq": UNIQS_E34[i], "lado": lado, "modo": "Feedback", "params": [3, 8], **mais}


def _dano(i, **mais):
    return {"uniq": UNIQS_E34[i], "rgb": list(DANO), **mais}


@MESAS_E34
def test_o_zero_devolve_o_gatilho_e_a_luz_do_perfil_so_dos_controles_tomados(
    tmp_path, monkeypatch,
    transportes,
):
    async def roteiro(mesa, pedir):
        for i in (0, 2):
            assert (await pedir("gatilho.set", _golpe(i, ate_ms=60000)))["result"]["status"] == "ok"
            await mesa.andar(1.0)
            assert (await pedir("luz.set", _dano(i, ate_ms=60000)))["result"]["status"] == "ok"
            await mesa.andar(1.0)
        for i in (0, 2):
            assert mesa.r2(i) == IMPACTO
            assert mesa.cor(i) == DANO
        for i in (1, 3):
            assert mesa.r2(i) == mesa.perfil(i)
            assert mesa.cor(i) == CORES[i]
        for i in (0, 2):
            await pedir("gatilho.set", {"uniq": UNIQS_E34[i], "lado": "direito", "modo": "Off"})
            await pedir("luz.set", {"uniq": UNIQS_E34[i], "rgb": [0, 0, 0]})
            await mesa.andar(1.0)
        for i in range(4):
            assert mesa.r2(i) == mesa.perfil(i)
            assert mesa.cor(i) == CORES[i]
        assert mesa.backend._extensao_by_uniq == {}
        assert (all(
            (o.trigger_right, o.led) == (PERFIS[i], CORES[i])
            for i, u in enumerate(PLANOS) for o in [mesa.backend._desired_by_uniq[u]]
        ))
        assert {dono for donos in mesa.backend._desired_owner_by_uniq.values()
                for dono in donos.values()} == {"perfil"}

    _correr(tmp_path, monkeypatch, roteiro, transportes=transportes)


def test_o_prazo_vencido_devolve_e_o_pedido_sem_prazo_vive_o_que_a_fonte_da(tmp_path, monkeypatch):
    async def roteiro(mesa, pedir):
        await pedir("gatilho.set", _golpe(1, ate_ms=400))
        await pedir("luz.set", _dano(3, ate_ms=400))
        await mesa.andar(0.2)
        assert mesa.r2(1) == IMPACTO
        assert mesa.cor(3) == DANO
        await mesa.andar(0.3)
        assert mesa.r2(1) == mesa.perfil(1)
        assert mesa.cor(3) == CORES[3]
        await pedir("luz.set", _dano(0))
        await mesa.andar(tv.VIDA_SEM_PRAZO_S - 0.5)
        assert mesa.cor(0) == DANO
        await mesa.andar(1.0)
        assert mesa.cor(0) == CORES[0]

    _correr(tmp_path, monkeypatch, roteiro)


def test_o_lado_que_vence_antes_devolve_mesmo_com_o_outro_lado_vivo(tmp_path, monkeypatch):
    async def roteiro(mesa, pedir):
        await pedir("gatilho.set", _golpe(2, lado="esquerdo", ate_ms=300))
        await pedir("gatilho.set", _golpe(2, lado="direito", ate_ms=2000))
        await mesa.andar(0.1)
        assert (mesa.l2(2), mesa.r2(2)) == (IMPACTO, IMPACTO)
        await mesa.andar(0.4)
        assert mesa.l2(2) == OFF
        assert mesa.r2(2) == IMPACTO
        await mesa.andar(2.0)
        assert mesa.r2(2) == mesa.perfil(2)

    _correr(tmp_path, monkeypatch, roteiro)


def test_a_extensao_que_cai_devolve_o_que_tomou_de_cada_controle(tmp_path, monkeypatch):
    async def roteiro(mesa, pedir):
        for i in range(4):
            await pedir("gatilho.set", _golpe(i, ate_ms=60000))
            await pedir("luz.set", _dano(i, ate_ms=60000))
            await mesa.andar(1.0)
        assert [mesa.r2(i) for i in range(4)] == [IMPACTO] * 4
        mesa.fonte.esquecer(EXT_E34)
        await mesa.andar(0.1)
        for i in range(4):
            assert mesa.r2(i) == mesa.perfil(i)
            assert mesa.cor(i) == CORES[i]

    _correr(tmp_path, monkeypatch, roteiro)


@MESAS_E34
def test_o_hotplug_nao_traz_o_valor_da_extensao_e_a_troca_de_transporte_atravessa(
    tmp_path, monkeypatch,
    transportes,
):
    async def roteiro(mesa, pedir):
        for i in range(4):
            await pedir("gatilho.set", _golpe(i, ate_ms=60000))
            await pedir("luz.set", _dano(i, ate_ms=60000))
            await mesa.andar(1.0)
        fios = mesa.backend._handles

        saiu = MACS[1]
        mesa.backend._close_handles(keep={m for m in MACS if m != saiu})
        assert PLANOS[1] not in mesa.backend._extensao_by_uniq
        fios[saiu] = _handle(mesa.transportes[1])
        mesa.backend._reapply_desired(saiu, fios[saiu])
        assert mesa.r2(1) == mesa.perfil(1)
        assert mesa.cor(1) == CORES[1]

        radio_para_cabo = MACS[2]
        assert mesa.backend.iniciar_troca_de_transporte(PLANOS[2], motivo="teste")
        mesa.backend._close_handles(keep={m for m in MACS if m != radio_para_cabo})
        assert PLANOS[2] in mesa.backend._extensao_by_uniq
        fios[radio_para_cabo] = _handle(CABO)
        fios[radio_para_cabo].connected = True
        mesa.backend._reapply_desired(radio_para_cabo, fios[radio_para_cabo])
        assert (mesa.r2(2), mesa.cor(2)) == (IMPACTO, DANO)

        desfechos = []
        soltar = mesa.backend.release_extension_output_for_em_futuro

        def anotar(uniq, campos):
            futuro = soltar(uniq, campos)
            futuro.add_done_callback(lambda feito: desfechos.append(feito.result()))
            return futuro

        monkeypatch.setattr(mesa.backend, "release_extension_output_for_em_futuro", anotar)
        await pedir("gatilho.set", {"uniq": UNIQS_E34[2], "lado": "direito", "modo": "Off"})
        await pedir("luz.set", {"uniq": UNIQS_E34[2], "rgb": [0, 0, 0]})
        await mesa.andar(1.0)
        await mesa.andar(1.0)
        assert (mesa.r2(2), mesa.cor(2)) == (mesa.perfil(2), CORES[2])
        assert desfechos.count("escreveu") == 2
        assert (mesa.r2(0), mesa.cor(0)) == (IMPACTO, DANO)
        assert (mesa.r2(3), mesa.cor(3)) == (IMPACTO, DANO)

        for destino in (CABO, RADIO):
            assert mesa.backend.iniciar_troca_de_transporte(PLANOS[3], motivo="teste")
            mesa.backend._close_handles(keep={m for m in MACS if m != MACS[3]})
            fios[MACS[3]] = _handle(destino)
            mesa.backend._reapply_desired(MACS[3], fios[MACS[3]])
            assert (mesa.r2(3), mesa.cor(3)) == (IMPACTO, DANO)
        assert PLANOS[3] in mesa.backend._extensao_by_uniq
        await pedir("gatilho.set", {"uniq": UNIQS_E34[3], "lado": "direito", "modo": "Off"})
        await mesa.andar(1.0)
        assert mesa.r2(3) == mesa.perfil(3)

    _correr(tmp_path, monkeypatch, roteiro, transportes=transportes)


ADAPTADORES = {PLANOS[0]: "hci0", PLANOS[1]: "hci0", PLANOS[2]: "hci1", PLANOS[3]: "hci2"}


def test_quatro_no_radio_em_tres_adaptadores_o_cabo_no_meio_e_a_volta_pelo_caminho_do_servico(
    tmp_path, monkeypatch,
):
    async def roteiro(mesa, pedir):
        monkeypatch.setattr(radio_da_mesa, "adaptador_por_uniq", lambda uniqs: {
            u: ADAPTADORES.get(str(u).replace(":", "").lower(), "hci0") for u in uniqs})
        backend, fios = mesa.backend, mesa.backend._handles
        with backend._io_lock:
            backend._aplicar_os_pisos_de_escrita_locked()
            backend._anotar_os_transportes_locked(list(fios.items()), {})

        def chegar(i, transporte):
            fios[MACS[i]] = _handle(transporte)
            with backend._io_lock:
                backend._anotar_os_transportes_locked([(MACS[i], fios[MACS[i]])], {})
            backend._reapply_desired(MACS[i], fios[MACS[i]])

        def sair(i):
            backend._close_handles(keep={m for m in MACS if m != MACS[i]})

        for i in range(4):
            ate_ms = 3000 if i == 2 else 60000
            await pedir("gatilho.set", _golpe(i, ate_ms=ate_ms))
            await pedir("luz.set", _dano(i, ate_ms=ate_ms))
        await mesa.andar(0.5)
        assert [(mesa.r2(i), mesa.cor(i)) for i in range(4)] == [(IMPACTO, DANO)] * 4
        desfechos = {}
        soltar = backend.release_extension_output_for_em_futuro

        def contar(uniq, campos):
            futuro = soltar(uniq, campos)
            futuro.add_done_callback(
                lambda feito: desfechos.setdefault(uniq, []).append(feito.result()))
            return futuro

        monkeypatch.setattr(backend, "release_extension_output_for_em_futuro", contar)

        assert backend.iniciar_troca_de_transporte(PLANOS[2], motivo="o_cabo_chegou")
        sair(2)
        assert PLANOS[2] in backend._extensao_by_uniq
        await mesa.andar(3.0)
        assert desfechos.get(UNIQS_E34[2]) == ["registrado", "registrado"]
        assert PLANOS[2] not in backend._extensao_by_uniq
        chegar(2, CABO)
        assert (mesa.r2(2), mesa.cor(2)) == (mesa.perfil(2), CORES[2])

        assert backend.iniciar_troca_de_transporte(PLANOS[3], motivo="o_cabo_chegou")
        sair(3)
        chegar(3, CABO)
        assert (mesa.r2(3), mesa.cor(3)) == (IMPACTO, DANO)
        backend.cancelar_troca_de_transporte(PLANOS[3], motivo="a_folga_acabou")
        sair(3)
        assert PLANOS[3] in backend._extensao_by_uniq
        chegar(3, RADIO)
        assert (mesa.r2(3), mesa.cor(3)) == (IMPACTO, DANO)
        await pedir("gatilho.set", {"uniq": UNIQS_E34[3], "lado": "direito", "modo": "Off"})
        await pedir("luz.set", {"uniq": UNIQS_E34[3], "rgb": [0, 0, 0]})
        await mesa.andar(1.0)
        assert (mesa.r2(3), mesa.cor(3)) == (mesa.perfil(3), CORES[3])
        assert desfechos[UNIQS_E34[3]].count("escreveu") == 2

        assert [(mesa.r2(i), mesa.cor(i)) for i in (0, 1)] == [(IMPACTO, DANO)] * 2
        mesa.fonte.esquecer(EXT_E34)
        await mesa.andar(0.1)
        for i in range(4):
            assert (mesa.r2(i), mesa.cor(i)) == (mesa.perfil(i), CORES[i])
        assert backend._extensao_by_uniq == {}
        assert desfechos[UNIQS_E34[2]] == ["registrado", "registrado"]
        assert desfechos[UNIQS_E34[3]].count("escreveu") == 2

    _correr(tmp_path, monkeypatch, roteiro, transportes=(RADIO,) * 4)


def test_o_gatilho_sem_efeito_no_perfil_volta_ao_off_e_soltar_duas_vezes_escreve_uma(
    tmp_path, monkeypatch,
):
    async def roteiro(mesa, pedir):
        mesa.backend.reset_profile_overrides({PLANOS[0]: OutputSpec(led=CORES[0])})
        await pedir("gatilho.set", _golpe(0, ate_ms=500))
        assert mesa.r2(0) == IMPACTO
        chamadas = []
        original = mesa.backend._reset_trigger
        monkeypatch.setattr(
            type(mesa.backend), "_reset_trigger",
            staticmethod(lambda h, lado: (chamadas.append(lado), original(h, lado))[1]))
        await mesa.andar(0.6)
        await mesa.andar(0.6)
        assert mesa.r2(0) == OFF
        assert chamadas == ["right"]
        await pedir("gatilho.set", {"uniq": UNIQS_E34[0], "lado": "direito", "modo": "Off"})
        await mesa.andar(1.0)
        assert chamadas == ["right"]

    _correr(tmp_path, monkeypatch, roteiro)


def test_o_ipc_sem_a_camada_continua_no_perfil_de_quem_usa(tmp_path, monkeypatch):
    async def roteiro(mesa, _pedir):
        resposta = await mesa.servidor._handlers["led.set"]({"uniq": UNIQS_E34[0], "rgb": [1, 2, 3]})
        assert resposta["status"] == "ok"
        assert mesa.backend._extensao_by_uniq == {}
        assert mesa.backend._desired_owner_by_uniq[PLANOS[0]]["led"] == "usuaria"

    _correr(tmp_path, monkeypatch, roteiro)


@MESAS_E34
def test_os_quatro_juntos_cada_um_devolve_o_seu(tmp_path, monkeypatch, transportes):
    async def roteiro(mesa, pedir):
        for i in (3, 1, 0, 2):
            await pedir("gatilho.set", _golpe(i, ate_ms=1000 + 200 * i))
            await mesa.andar(0.05)
        vistos = {i: mesa.r2(i) for i in range(4)}
        assert set(vistos.values()) == {IMPACTO}
        restantes = {0, 1, 2, 3}
        for _ in range(40):
            await mesa.andar(0.1)
            for i in sorted(restantes):
                if mesa.r2(i) == mesa.perfil(i):
                    restantes.discard(i)
                else:
                    assert mesa.r2(i) == IMPACTO
        assert restantes == set()

    _correr(tmp_path, monkeypatch, roteiro, transportes=transportes)


@MESAS_E34
def test_a_escrita_que_entra_na_camada_responde_que_a_porta_devolve(
    tmp_path, monkeypatch,
    transportes,
):
    async def roteiro(mesa, pedir):
        for i in range(4):
            golpe = (await pedir("gatilho.set", _golpe(i, ate_ms=150)))["result"]
            dano = (await pedir("luz.set", _dano(i, ate_ms=400)))["result"]
            assert (golpe["status"], golpe.get("devolve")) == ("ok", True), i
            assert (dano["status"], dano.get("devolve")) == ("ok", True), i
        await mesa.andar(0.5)
        for i in range(4):
            assert mesa.r2(i) == mesa.perfil(i)
            assert mesa.cor(i) == CORES[i]
        solto = (await pedir("gatilho.set", {"uniq": UNIQS_E34[0], "lado": "direito",
                                             "modo": "Off"}))["result"]
        assert "devolve" not in solto

    _correr(tmp_path, monkeypatch, roteiro, transportes=transportes)


RAIZ_E35 = pathlib.Path(__file__).resolve().parents[2]


sys.path.insert(0, str(RAIZ_E35 / "src/hefesto_dualsense4unix/interface"))


MOD_E35 = "luz"


TOKEN = ag.ato_da_extensao(MOD_E35)


PAGINA_E35 = RAIZ_E35 / "src/hefesto_dualsense4unix/interface/paginas/06-navegacao.html"


def _bruto_e35(**extra):
    return {"id": MOD_E35, "nome": "Luz da sala", "versao": "0.1", "api": ">=1,<3",  # (noqa-acento)
            "licenca": "MIT", "tipos": ["processo"], "processo": {"executar": ["luz.py"]},
            "permissoes": ["gesto"], "gesto": {"rotulo": "Acender a luz"},  # (noqa-acento)
            **extra}


def test_o_manifesto_aceita_o_gesto_com_a_permissao():
    m = Manifesto.model_validate(_bruto_e35())
    assert m.gesto is not None and m.gesto.rotulo == "Acender a luz"
    assert permissao_valida("gesto")
    assert o_que_a_permissao_deixa("gesto") != "gesto"


def _sem(campo):
    return lambda d: d.pop(campo)


@pytest.mark.parametrize(("mexer", "frase"), [
    (lambda d: d.update(permissoes=[]), "o gesto pede a permissão gesto"),
    (_sem("gesto"), "a permissão gesto pede o bloco gesto"),
    (lambda d: d.update(tipos=["tema"], tema={}, processo=None) or d.pop("processo"),
     "pede o bloco processo"),
    (lambda d: d["gesto"].update(rotulo="Acender <b>a luz</b>"), "marcação"),
    (lambda d: d["gesto"].update(rotulo="Acender\na luz"), "caractere de controle"),
    (lambda d: d["gesto"].update(rotulo="Acender‮a luz"), "caractere de controle"),
    (lambda d: d["gesto"].update(rotulo="   "), "uma linha de texto"),
    (lambda d: d["gesto"].update(rotulo="A" * 31), "gesto.rotulo"),
    (lambda d: d["gesto"].update(combo=["ps", "cross"]), "gesto.combo"),
])
def test_o_manifesto_torto_e_recusado(tmp_path, mexer, frase):
    bruto = _bruto_e35()
    mexer(bruto)
    (tmp_path / "hefesto-mod.json").write_text(json.dumps(bruto), encoding="utf-8")
    with pytest.raises(ManifestoRecusadoError) as recusa:
        ler_manifesto(tmp_path)
    assert frase in recusa.value.frase


@pytest.fixture
def lar_e35(tmp_path, monkeypatch):
    lg = instalador.Lugares(codigo=tmp_path / "codigo", dados=tmp_path / "dados",  # (noqa-acento)
                            registro=tmp_path / "config" / "mods.json",
                            estado=tmp_path / "run" / "mods-estado.json")
    monkeypatch.setattr(instalador.Lugares, "do_xdg", classmethod(lambda cls: lg))
    a06._A_MAQUINA = None
    yield lg
    a06._A_MAQUINA = None


def _instalar_e35(lg, mod_id=MOD_E35, *, ligada=True, aceitas=("gesto",), **extra):
    pasta = lg.codigo / mod_id
    pasta.mkdir(parents=True, exist_ok=True)
    bruto = {**_bruto_e35(**extra), "id": mod_id}
    (pasta / "hefesto-mod.json").write_text(json.dumps(bruto), encoding="utf-8")
    registro = instalador.ler_registro(lg.registro)
    registro[mod_id] = instalador.Entrada(
        id=mod_id, nome=bruto["nome"], versao="0.1", origem="local", endereco=str(pasta),
        permissoes_aceitas=list(aceitas), ligada=ligada)
    instalador.gravar_registro(lg.registro, registro)


def _tirar(lg, mod_id=MOD_E35):
    registro = instalador.ler_registro(lg.registro)
    registro.pop(mod_id)
    instalador.gravar_registro(lg.registro, registro)
    shutil.rmtree(lg.codigo / mod_id)


def _opcoes_da_lista(chave="ps_l3"):
    import pacotes

    ctx = pacotes.Contexto(state={}, mesa=[], conectados=[], estados={})
    blocos = a06.pacote(ctx)["blocos"]
    miolo = blocos[f'select[data-gesto="acao-do-gesto"][data-linha="{chave}"]']
    return [(g, v, t) for g, v, t in re.findall(
        r'<optgroup label="([^"]*)"><option value="([^"]*)">([^<]*)</option></optgroup>', miolo)
        if ag.extensao_do_ato(v)]


def test_o_ato_aparece_e_some_na_lista_da_06(lar_e35):
    assert _opcoes_da_lista() == []
    _instalar_e35(lar_e35)
    assert gestos_das_extensoes() == ({"mod": MOD_E35, "nome": "Luz da sala",
                                       "rotulo": "Acender a luz"},)
    for chave in ag.TODOS_OS_GESTOS:
        if chave != ag.GESTO_DO_PS:
            assert _opcoes_da_lista(chave) == [("Luz da sala", TOKEN, "Acender a luz")]
    _instalar_e35(lar_e35, "outra", aceitas=())
    assert [v for _g, v, _t in _opcoes_da_lista()] == [TOKEN]
    _instalar_e35(lar_e35, ligada=False)
    assert _opcoes_da_lista() == []
    _instalar_e35(lar_e35)
    assert _opcoes_da_lista() != []
    _tirar(lar_e35)
    assert _opcoes_da_lista() == []


def test_o_nome_e_o_rotulo_saem_escapados(lar_e35):
    _instalar_e35(lar_e35, nome="Luz & <sala>", gesto={"rotulo": "Piscar & \"já\""})
    miolo = a06._blocos_dos_gestos()['select[data-gesto="acao-do-gesto"][data-linha="ps_l3"]']
    assert '<optgroup label="Luz &amp; &lt;sala&gt;">' in miolo
    assert ">Piscar &amp; \"já\"</option>" in miolo
    assert "<sala>" not in miolo


def test_sem_extensao_a_lista_e_a_da_pagina_publicada():
    doc = PAGINA_E35.read_text(encoding="utf-8")
    vistas = re.findall(r'<select\b[^>]*data-gesto="acao-do-gesto"[^>]*data-linha="([^"]+)"[^>]*>'
                        r"(.*?)</select>", doc, re.S)
    assert {c for c, _m in vistas} == set(ag.TODOS_OS_GESTOS) - {ag.GESTO_DO_PS}
    for chave, miolo in vistas:
        assert a06.opcoes_da_lista_do_gesto(chave) == miolo.replace(" selected", "")


class _PonteE35:
    def __init__(self):
        self.declarados: list[dict[str, Any]] = []

    def machine_declare(self, dados):
        self.declarados.append(dados)
        return bool(mq.gravar_maquina(dados))

    def escolher_arquivo(self, *_a, **_k):
        raise AssertionError("o gesto da extensão abriu o seletor do script")


def _clicar_e35(ponte, chave, valor, rotulo="Acender a luz"):
    fn = getattr(a06.acao_do_gesto, "__wrapped__", a06.acao_do_gesto)
    fn(SimpleNamespace(state={}), {"linha": chave, "rotulo": rotulo, "valor": valor}, ponte)


def test_escolher_o_ato_na_lista_grava_o_token(lar_e35):
    _instalar_e35(lar_e35)
    ponte = _PonteE35()
    _clicar_e35(ponte, "ps_l3", TOKEN)
    assert ponte.declarados == [{"gestos": {"ps_l3": {"faz": TOKEN}}}]
    assert mq.carregar_maquina().gestos["ps_l3"].faz == TOKEN
    a06._A_MAQUINA = None
    assert a06._o_que_os_gestos_fazem()[a06.PREFIXO_DO_GESTO + "ps_l3"] == TOKEN
    with pytest.raises(ValueError):
        _clicar_e35(ponte, "ps_l3", ag.ato_da_extensao("ninguem"))
    with pytest.raises(ValueError):
        _clicar_e35(ponte, ag.GESTO_DO_PS, TOKEN)
    assert len(ponte.declarados) == 1


def test_a_extensao_desligada_volta_o_gesto_a_nada(lar_e35):
    _instalar_e35(lar_e35)
    assert mq.gravar_maquina({"gestos": {"ps_l3": {"faz": TOKEN}, "ps_cross": {"faz": TOKEN}}})
    maquina = mq.carregar_maquina()
    assert ag.tabela(maquina, {MOD_E35})["ps_l3"].faz == TOKEN
    assert ag.tabela(maquina, set())["ps_l3"].faz == ag.NADA
    assert ag.tabela(maquina, set())["ps_cross"].faz == ag.NADA
    assert ag.tabela(maquina)["ps_l3"].faz == TOKEN
    a06._A_MAQUINA = None
    assert a06._o_que_os_gestos_fazem()[a06.PREFIXO_DO_GESTO + "ps_l3"] == TOKEN
    _instalar_e35(lar_e35, ligada=False)
    pintado = a06._o_que_os_gestos_fazem()
    assert pintado[a06.PREFIXO_DO_GESTO + "ps_l3"] == ag.NADA
    assert pintado[a06.PREFIXO_DO_GESTO + "ps_cross"] == ag.NADA
    assert pintado[a06.PREFIXO_DA_VALIDADE + "ps_cross"] == "sim"
    _tirar(lar_e35)
    assert a06._o_que_os_gestos_fazem()[a06.PREFIXO_DO_GESTO + "ps_l3"] == ag.NADA


def test_a_maquina_guarda_so_o_ato_de_extensao_bem_formado():
    assert mq.MaquinaConfig.model_validate({"gestos": {"ps_l3": {"faz": TOKEN}}})
    prefixo = ag.PREFIXO_DA_EXTENSAO
    for torto in (prefixo, prefixo + "../x", prefixo + "Luz", prefixo + "a" * 33):
        with pytest.raises(ValueError):
            mq.MaquinaConfig.model_validate({"gestos": {"ps_l3": {"faz": torto}}})
    with pytest.raises(ValueError, match="PS sozinho"):
        mq.MaquinaConfig.model_validate({"gestos": {ag.GESTO_DO_PS: {"faz": TOKEN}}})
    assert mq.gravar_maquina({"gestos": {"ps_l3": {"faz": TOKEN}}})
    caminho = mq.caminho_da_maquina()
    bruto = json.loads(caminho.read_text(encoding="utf-8"))
    bruto["gestos"][ag.GESTO_DO_PS] = {"faz": TOKEN}
    caminho.write_text(json.dumps(bruto), encoding="utf-8")
    forjada = mq.carregar_maquina()
    assert ag.tabela(forjada)[ag.GESTO_DO_PS].faz != TOKEN
    assert ag.tabela(forjada)["ps_l3"].faz == TOKEN
    assert ag.combos_ativos({"gestos": {"ps_cross": {"faz": TOKEN}}})["ps_cross"] == ("ps", "cross")
    assert TOKEN not in ag.fabrica_da_maquina(None).values()


@pytest.fixture
def curto_e35():
    base = "/var/tmp" if os.access("/var/tmp", os.W_OK) else None
    pasta = pathlib.Path(tempfile.mkdtemp(prefix="hg", dir=base))
    try:
        yield pasta
    finally:
        shutil.rmtree(pasta, ignore_errors=True)


class _ExtensaoE35:

    def __init__(self, caminho, ficha):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.connect(str(caminho))
        self.arquivo = self.sock.makefile("rb")
        self.sock.sendall(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "mod.ola",
                                      "params": {"ficha": ficha}}).encode() + b"\n")
        resposta = json.loads(self.arquivo.readline())
        assert "result" in resposta

    def esperar_evento(self, segundos):
        self.sock.settimeout(segundos)
        try:
            linha = self.arquivo.readline()
        except (TimeoutError, OSError):
            return None
        finally:
            self.sock.settimeout(None)
        return json.loads(linha) if linha else None

    def fechar(self):
        self.arquivo.close()
        self.sock.close()


async def _porta_e35(curto_e35, permissoes):
    async def escritor(_metodo, _pedido):
        return {"status": "ok"}

    porta = Porta(curto_e35 / "mods.sock", EventBus(), escritor=escritor,
                  o_jogo_escreve=lambda _u, _c: False, uniq_do_posto=lambda: CONTROLES[0][0],
                  apelidos=ApelidosQueLembram())
    await porta.iniciar()
    porta.registrar("ficha-luz", MOD_E35, os.getpid(), permissoes)
    porta.registrar("ficha-outra", "outra", os.getpid(), ["gesto"])
    return porta


def _segurar(mgr, botoes, de, t0):
    mgr.observe(list(botoes), now=t0, de=de)
    mgr.observe(list(botoes), now=t0 + 0.2, de=de)
    mgr.observe([], now=t0 + 0.3, de=de)


MODOS = {
    hotkey.PONTE_DUALSENSE: (SimpleNamespace(flavor="dualsense"), "dualsense"),
    hotkey.PONTE_XBOX: (SimpleNamespace(flavor="xbox360"), "xbox"),
    hotkey.PONTE_MOUSE_TECLADO: (None, None),
}


@pytest.mark.parametrize("modo", list(MODOS))
def test_o_aperto_de_cada_controle_chega_a_extensao(curto_e35, modo, lar_e35):
    _instalar_e35(lar_e35)

    async def corrida():
        porta = await _porta_e35(curto_e35, ["gesto"])
        luz = await asyncio.to_thread(_ExtensaoE35, curto_e35 / "mods.sock", "ficha-luz")
        outra = await asyncio.to_thread(_ExtensaoE35, curto_e35 / "mods.sock", "ficha-outra")
        d = _daemon_e35({"ps_l3": {"faz": TOKEN}})
        d._mods_supervisor = SimpleNamespace(porta=porta)
        d._gamepad_device, d.config.gamepad_caminho = MODOS[modo]
        assert hotkey.ponte_atual(d) == modo
        hotkey.start_hotkey_manager(d)
        chegados = []
        try:
            for i, (mac, _via, _n) in enumerate(CONTROLES):
                _segurar(d._hotkey_manager, ("ps", "l3"), mac, t0=float(i))
                chegou = await asyncio.to_thread(luz.esperar_evento, 2.0)
                assert chegou is not None
                chegados.append(chegou["params"])
            vazou = await asyncio.to_thread(outra.esperar_evento, 0.3)
            assert vazou is None
        finally:
            luz.fechar()
            outra.fechar()
            await porta.parar()
        return chegados

    chegados = asyncio.run(corrida())
    assert [c["nome"] for c in chegados] == [EVENTO_DO_GESTO] * 4
    assert [c["dados"] for c in chegados] == [
        {"mod": MOD_E35, "jogador": n, "transporte": via} for _mac, via, n in CONTROLES]
    assert not any("aa:bb:cc" in json.dumps(c) for c in chegados)


def test_sem_a_permissao_o_aperto_nao_chega(curto_e35):
    async def corrida():
        porta = await _porta_e35(curto_e35, ["ler:acessorios.gesto"])
        luz = await asyncio.to_thread(_ExtensaoE35, curto_e35 / "mods.sock", "ficha-luz")
        try:
            assert porta.gesto(MOD_E35, jogador=1, transporte="usb") is False
            assert porta.gesto("ninguem", jogador=1, transporte="usb") is False
            assert await asyncio.to_thread(luz.esperar_evento, 0.3) is None
        finally:
            luz.fechar()
            await porta.parar()

    asyncio.run(corrida())


def test_sem_a_extensao_na_porta_o_gesto_nao_faz_nada(lar_e35):
    _instalar_e35(lar_e35)
    d = _daemon_e35({"ps_l3": {"faz": TOKEN}})
    atos = hotkey._AtosDoGesto(d)
    assert atos.fazer("ps_l3", atos.escolha("ps_l3"), CONTROLES[1][0]) is None
    assert d.chamados == []
    pedidos = []
    d._mods_supervisor = SimpleNamespace(porta=SimpleNamespace(
        gesto=lambda mod, *, jogador, transporte: pedidos.append((mod, jogador, transporte))))
    atos.fazer("ps_l3", atos.escolha("ps_l3"), CONTROLES[1][0])
    assert pedidos == [(MOD_E35, 2, "bt")]


def test_no_modo_nativo_o_ato_da_extensao_espera(lar_e35):
    _instalar_e35(lar_e35)
    d = _daemon_e35({"ps_l3": {"faz": TOKEN}})
    d._mods_supervisor, pedidos = _porta_que_anota()
    atos = hotkey._AtosDoGesto(d)
    d._native_mode = True
    for mac, _via, _n in CONTROLES:
        atos.fazer("ps_l3", atos.escolha("ps_l3"), mac)
    assert pedidos == []
    d._native_mode = False
    atos.fazer("ps_l3", atos.escolha("ps_l3"), CONTROLES[3][0])
    assert pedidos == [MOD_E35]


def _porta_que_anota():
    pedidos = []
    porta = SimpleNamespace(gesto=lambda mod, *, jogador, transporte: pedidos.append(mod) or True)
    return SimpleNamespace(porta=porta), pedidos


@pytest.mark.parametrize("caso", ["ninguem", "desligada", "sem-o-sim", "sem-gesto"])
def test_o_servico_so_atende_a_extensao_que_oferece_o_gesto(lar_e35, caso):
    _instalar_e35(lar_e35)
    if caso == "desligada":
        _instalar_e35(lar_e35, "outra", ligada=False)
    elif caso == "sem-o-sim":
        _instalar_e35(lar_e35, "outra", aceitas=())
    elif caso == "sem-gesto":
        _instalar_e35(lar_e35, "outra", permissoes=[], gesto=None)
    alvo = "ninguem" if caso == "ninguem" else "outra"
    d = _daemon_e35({"ps_l3": {"faz": ag.ato_da_extensao(alvo)}, "ps_cross": {"faz": TOKEN}})
    d._mods_supervisor, pedidos = _porta_que_anota()
    atos = hotkey._AtosDoGesto(d)
    assert atos.escolha("ps_l3").faz == ag.NADA, caso
    assert atos.resumo()["ps_l3"] == ag.NADA
    atos.fazer("ps_l3", atos.escolha("ps_l3"), CONTROLES[0][0])
    atos.fazer("ps_cross", atos.escolha("ps_cross"), CONTROLES[0][0])
    assert pedidos == [MOD_E35]


VALOR = 0x5EED1234


FILHO = r"""
import ctypes, sys
v = ctypes.c_int32(VALOR)
p = ctypes.c_uint64(ctypes.addressof(v))
print(ctypes.addressof(v), ctypes.addressof(p), flush=True)
for linha in sys.stdin:
    v.value = int(linha)
    print("ok", flush=True)
""".replace("VALOR", str(VALOR))


@pytest.fixture
def filho():
    proc = subprocess.Popen([sys.executable, "-I", "-c", FILHO], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, text=True)
    assert proc.stdout is not None
    valor, ponteiro = (int(x) for x in proc.stdout.readline().split())
    try:
        yield proc, valor, ponteiro
    finally:
        proc.kill()
        proc.wait()


def _mudar(proc, valor):
    assert proc.stdin is not None and proc.stdout is not None
    proc.stdin.write(f"{valor}\n")
    proc.stdin.flush()
    assert proc.stdout.readline().strip() == "ok"


def _entrada_e36(*cadeia, tipo="i32"):
    return leitor.entradas_da_receita(
        [dict(nome="vida", modulo="", cadeia_de_ponteiros=list(cadeia), tipo=tipo, hz=10)])[0]


def test_o_leitor_publica_o_valor_declarado_de_um_filho(filho):
    proc, valor, ponteiro = filho
    direto = leitor.Leitor(proc.pid, [_entrada_e36(valor)], chave_ligada=True,
                           relogio=lambda: 5.0).ler()
    assert direto == {"vida": VALOR, "t": 5.0}
    assert leitor.ler_valor(proc.pid, _entrada_e36(ponteiro, 0)) == VALOR


def test_um_processo_que_nao_e_descendente_e_recusado():
    try:
        escopo = int(pathlib.Path("/proc/sys/kernel/yama/ptrace_scope").read_text())
    except (OSError, ValueError):
        pytest.skip("sem o Yama, o sistema não separa descendente de irmão")
    if escopo < 1:
        pytest.skip("ptrace_scope=0 deixa ler qualquer processo do mesmo usuário")

    with pytest.raises(leitor.LeituraRecusadaError, match="não nasceu do leitor"):
        leitor.ler_bytes(os.getppid(), 0x400000, 4)


def test_sem_a_chave_nenhuma_leitura_comeca(filho, monkeypatch):
    proc, valor, _ = filho
    lidas = []
    monkeypatch.setattr(leitor, "ler_bytes", lambda *a: lidas.append(1) or b"\0" * 4)
    with pytest.raises(leitor.LeituraRecusadaError, match="desligada"):
        leitor.Leitor(proc.pid, [_entrada_e36(valor)], chave_ligada=False)
    with pytest.raises(leitor.LeituraRecusadaError, match="desligada"):
        leitor.Varredura(proc.pid, "i32", chave_ligada=False, valor=VALOR)
    assert lidas == []


def test_o_buildid_fora_da_faixa_recusa_antes_de_ler(filho):
    proc, valor, _ = filho
    with pytest.raises(leitor.LeituraRecusadaError, match="fora da faixa"):
        leitor.Leitor(proc.pid, [_entrada_e36(valor)], chave_ligada=True, buildid="900",
                      faixa={"min": 1000, "max": 2000})
    leitor.Leitor(proc.pid, [_entrada_e36(valor)], chave_ligada=True, buildid="1500",
                  faixa={"min": 1000, "max": 2000})


def test_a_receita_fora_da_forma_e_recusada():
    base = dict(nome="vida", modulo="", cadeia_de_ponteiros=[16], tipo="i32")
    for errada in ({**base, "hz": 31}, {**base, "tipo": "str"}, {**base, "nome": "Vida!"},
                   {**base, "cadeia_de_ponteiros": []},
                   {**base, "cadeia_de_ponteiros": list(range(9))}):
        with pytest.raises(leitor.LeituraRecusadaError):
            leitor.entradas_da_receita([errada])
    with pytest.raises(leitor.LeituraRecusadaError, match="repete"):
        leitor.entradas_da_receita([base, base])


def test_a_varredura_devolve_contagem_e_token_e_o_endereco_so_quando_sobra_um(filho):
    proc, valor, _ = filho
    caca = leitor.Varredura(proc.pid, "i32", chave_ligada=True, valor=VALOR)
    assert caca.contagem >= 1 and set(caca.resumo()) == {"token", "contagem"}
    _mudar(proc, VALOR + 7)
    assert caca.refinar("subiu") == 1
    assert caca.endereco() == valor
    _mudar(proc, VALOR + 3)
    assert caca.refinar("desceu") == 1
    varios = leitor.Varredura(proc.pid, "u8", chave_ligada=True, valor=0xED)
    assert varios.contagem > 1
    with pytest.raises(leitor.LeituraRecusadaError, match="sobra um"):
        varios.endereco()


def test_a_varredura_com_candidatos_de_mais_pede_um_valor(monkeypatch, filho):
    proc, _, _ = filho
    monkeypatch.setattr(leitor, "CANDIDATOS_GUARDADOS", 10)
    with pytest.raises(leitor.LeituraRecusadaError, match="comece por um valor"):
        leitor.Varredura(proc.pid, "u8", chave_ligada=True)


def test_a_varredura_com_valor_comum_de_mais_pede_outro_valor(monkeypatch, filho):
    proc, _, _ = filho
    monkeypatch.setattr(leitor, "CANDIDATOS_GUARDADOS", 10)
    with pytest.raises(leitor.LeituraRecusadaError, match="valor menos comum"):
        leitor.Varredura(proc.pid, "u8", chave_ligada=True, valor=0)
    caca = leitor.Varredura(proc.pid, "i32", chave_ligada=True, valor=VALOR)
    assert 1 <= caca.contagem <= 10


def test_a_chave_nasce_desligada_e_o_anticheat_pede_o_aviso(tmp_path):
    chaves = leitor.ChavesDaMemoria(tmp_path / "chaves.json")
    assert not chaves.ligada("steam:1")
    with pytest.raises(leitor.AvisoDoAnticheatError, match="Easy Anti-Cheat"):
        chaves.gravar("steam:1", True, anticheat="Easy Anti-Cheat")
    assert not chaves.ligada("steam:1")
    chaves.gravar("steam:1", True, anticheat="Easy Anti-Cheat", aviso_visto=True)
    assert chaves.ligada("steam:1")
    chaves.gravar("steam:2", True)
    assert chaves.ligada("steam:2")


def test_o_anticheat_se_acha_pelos_marcadores_da_pasta(tmp_path):
    (tmp_path / "jogo" / "EasyAntiCheat").mkdir(parents=True)
    (tmp_path / "limpo").mkdir()
    assert leitor.anticheat_do_jogo(tmp_path / "jogo") == "Easy Anti-Cheat"
    assert leitor.anticheat_do_jogo(tmp_path / "limpo") == ""
    assert leitor.anticheat_do_jogo(None) == ""


def test_a_extensao_nao_consegue_gravar_a_chave(curto):
    async def corrida():
        porta = await _porta(curto, EventBus())
        ext = await _entrar(curto, "ficha-a", {"ligado": True})
        try:
            return [await asyncio.to_thread(ext.pedir, metodo, {"jogo": "steam:1",
                                                                "ligada": True})
                    for metodo in ("memoria.chave", "jogo.memoria.chave", "memoria.ligar")]
        finally:
            await porta.parar()

    for resposta in asyncio.run(corrida()):
        assert "error" in resposta and "result" not in resposta


def test_o_override_do_carregador_so_da_lista_fechada_e_com_a_chave():
    assert override_do_carregador("ue4ss", chave_ligada=True) == "dwmapi=n,b"
    assert override_do_carregador("ue4ss", chave_ligada=False) == ""
    assert override_do_carregador("winmm", chave_ligada=True) == ""


def test_a_permissao_e_o_topico_da_memoria():
    assert TOPICOS_DE_LEITURA["jogo.memoria"] == (leitor.TOPICO_DA_MEMORIA,)
    frase = o_que_a_permissao_deixa("ler:jogo.memoria")
    assert "chave da memória" in frase and frase != "ler:jogo.memoria"


def test_o_leitor_e_pai_do_jogo_com_a_chave_ligada(curto):
    jogo = [sys.executable, "-I", "-c", "import os; print(os.getppid())"]
    argv = [sys.executable, "-m", "hefesto_dualsense4unix.integrations.leitor_do_estado",
            "--pai", "--", *jogo]
    env = {**os.environ, "SteamAppId": "4242", "XDG_CONFIG_HOME": str(curto / "config"),
           "XDG_RUNTIME_DIR": str(curto)}
    leitor.ChavesDaMemoria(leitor.arquivo_das_chaves(env)).gravar("steam_app_4242", True)
    proc = subprocess.Popen(argv, stdout=subprocess.PIPE, text=True, env=env)
    saida, _ = proc.communicate(timeout=30)
    assert proc.returncode == 0
    assert int(saida.strip()) == proc.pid


P = mesa_mod.P


EXT_E37 = tv.PREFIXO_DA_EXTENSAO + "vibra"


GOLPE = {"golpes": [[0, 1000, 60, 1.0]], "repete": False}


class _Tocador(mesa_mod._Tocador):
    def __init__(self):
        super().__init__()
        self.corpo: list[tuple[str, int]] = []
        self.nivel = (0, 0)
        self.dono = ""
        self.vivo = False

    def levar(self, fraco, forte, **_kw):
        self.nivel = (fraco, forte)

    def calar(self):
        self.nivel = (0, 0)

    def levar_o_corpo(self, amostras, lado, *, sink, dono, fonte=""):
        self.corpo.append((lado, len(amostras)))


class _CenaE37:
    def __init__(self, monkeypatch, **mesa):
        monkeypatch.setattr(mesa_mod, "_Tocador", _Tocador)
        self.mesa = mesa_mod._Mesa(monkeypatch, **mesa)
        self.tocadores = cast("dict[str, _Tocador]", self.mesa.tocadores)
        self.fonte = tv.ligar_a_fonte_de_fora(self.mesa.daemon, self.mesa.motor.de_fora)
        monkeypatch.setattr(self.fonte, "secao_cala", lambda _origem, _canal, _uniq: False)
        self.levar_o_rumble: list[tuple[str, int, int]] = []
        original = self.mesa.alto.levar_o_rumble

        def espiar(uniq, fraco, forte, **kw):
            self.levar_o_rumble.append((uniq, fraco, forte))
            return original(uniq, fraco, forte, **kw)

        monkeypatch.setattr(self.mesa.alto, "levar_o_rumble", espiar)
        self.fonte.registrar(EXT_E37, "golpe", tv.padrao_de(GOLPE))

    def tocar(self, uniq, lado=tv.LADO_ESQUERDO, ate_s=1.0):
        assert self.fonte.tocar(EXT_E37, uniq, lado, "golpe", 1.0, None, 0.0, ate_s).vale

    def andar(self, de, ate):
        t = de
        while t <= ate + 1e-9:
            self.fonte.andar(t)
            t += tv.INTERVALO_S

    def motores(self, uniq):
        return [(forte, fraco) for u, fraco, forte in self.mesa.backend.rumble if u == uniq]

    def cede(self, uniq, cedendo):
        alto = self.mesa.alto
        alto._vaga_da_ponte = MappingProxyType(
            {**alto._vaga_da_ponte, uniq: SimpleNamespace(cedendo=cedendo)})


def _radio(monkeypatch, **mesa):
    cena = _CenaE37(monkeypatch, conexoes={P[0]: mesa_mod.RADIO_COM_PONTE}, **mesa)
    cena.cede(P[0], False)
    return cena


def test_o_radio_que_passa_a_ceder_no_meio_do_toque_cai_no_motor(monkeypatch):
    cena = _radio(monkeypatch)
    cena.tocar(P[0])
    cena.andar(0.0, 0.2)
    assert cena.tocadores[P[0]].corpo
    assert not any(cena.motores(P[0]))
    cena.cede(P[0], True)
    cena.andar(0.3, 0.6)
    assert (P[0], 0, 255) in cena.levar_o_rumble


def test_o_jogo_no_endpoint_cai_nos_lados_e_nunca_apaga_o_rumble_do_jogo(monkeypatch):
    cena = _CenaE37(monkeypatch, conexoes={P[0]: mesa_mod.CABO})
    tocador = cena.tocadores[P[0]]
    cena.tocar(P[0], tv.LADO_DIREITO)
    cena.andar(0.0, 0.1)
    corpo_antes = len(tocador.corpo)
    assert corpo_antes and not tocador.lados
    cena.mesa.alto._aparelhos_com_jogo = frozenset({cena.mesa.alto._aparelho_de[P[0]]})
    cena.andar(0.2, 0.5)
    assert len(tocador.corpo) == corpo_antes
    assert (0, 255) in tocador.lados
    assert cena.levar_o_rumble == []
    assert not any(cena.motores(P[0]))
    cena.mesa.alto._aparelhos_com_jogo = frozenset()
    cena.andar(0.6, 0.7)
    assert tocador.lados[-1] == (0, 0)
    assert len(tocador.corpo) > corpo_antes


def test_ao_fim_do_toque_o_nivel_dos_lados_volta_a_zero_e_o_outro_lado_segue(monkeypatch):
    cena = _CenaE37(monkeypatch, conexoes={P[0]: mesa_mod.CABO})
    tocador = cena.tocadores[P[0]]
    cena.mesa.alto._aparelhos_com_jogo = frozenset({cena.mesa.alto._aparelho_de[P[0]]})
    cena.tocar(P[0], tv.LADO_ESQUERDO, ate_s=0.3)
    cena.tocar(P[0], tv.LADO_DIREITO, ate_s=1.0)
    cena.andar(0.0, 0.2)
    assert tocador.lados[-1] == (255, 255)
    cena.andar(0.3, 0.5)
    assert tocador.lados[-1] == (0, 255)
    cena.andar(0.6, 1.2)
    assert tocador.lados[-1] == (0, 0)


def test_o_toque_nos_lados_soma_ao_padrao_do_gatilho_e_nao_o_apaga(monkeypatch):
    cena = _CenaE37(monkeypatch, conexoes={P[0]: mesa_mod.CABO})
    tocador = cena.tocadores[P[0]]
    cena.mesa.alto._aparelhos_com_jogo = frozenset({cena.mesa.alto._aparelho_de[P[0]]})
    gatilho = tv.saida_dos_padroes(cena.mesa.daemon)
    cena.tocar(P[0], tv.LADO_DIREITO, ate_s=0.3)
    gatilho(P[0], 0, 120)
    cena.andar(0.0, 0.2)
    assert tocador.lados[-1] == (120, 255)
    cena.andar(0.3, 0.5)
    assert tocador.lados[-1] == (120, 0)
    gatilho(P[0], 0, 0)
    assert tocador.lados[-1] == (0, 0)


@pytest.mark.parametrize("quando", ["forca_zero", "nativo"])
def test_forca_zero_e_modo_nativo_nao_caem_em_nenhum_caminho(monkeypatch, quando):
    nativo = quando == "nativo"
    cena = _CenaE37(monkeypatch, conexoes={P[0]: mesa_mod.CABO},
                 chip=mesa_mod.NATIVO if nativo else mesa_mod.SONY,
                 forca=0 if quando == "forca_zero" else 80)
    tocador = cena.tocadores[P[0]]
    cena.mesa.alto._aparelhos_com_jogo = frozenset()
    if nativo:
        assert not cena.fonte.tocar(EXT_E37, P[0], tv.LADO_ESQUERDO, "golpe", 1.0, None, 0.0, 1.0).vale
    else:
        cena.tocar(P[0])
    cena.andar(0.0, 0.5)
    assert not tocador.corpo and not tocador.lados
    assert not any(cena.motores(P[0])) and cena.levar_o_rumble == []


def _haptica_do_jogo(cena, *uniqs):
    alto = cena.mesa.alto
    marcas = frozenset(alto._aparelho_de[u] for u in uniqs)
    alto._aparelhos_com_jogo = alto._aparelhos_com_haptica_do_jogo = marcas


def test_o_jogo_com_haptica_propria_cala_o_toque_da_extensao_so_no_controle_dele(monkeypatch):
    cena = _CenaE37(monkeypatch, conexoes={P[0]: mesa_mod.CABO, P[1]: mesa_mod.RADIO_COM_PONTE})
    cena.cede(P[1], False)
    meu, outro = cena.tocadores[P[0]], cena.tocadores[P[1]]
    cena.tocar(P[0], tv.LADO_DIREITO)
    cena.tocar(P[1], tv.LADO_DIREITO)
    cena.andar(0.0, 0.1)
    assert meu.corpo and outro.corpo
    corpo_antes, outro_antes = len(meu.corpo), len(outro.corpo)
    _haptica_do_jogo(cena, P[0])
    cena.andar(0.2, 0.5)
    assert len(meu.corpo) == corpo_antes
    assert not any(meu.lados)
    assert cena.levar_o_rumble == [] and not any(cena.motores(P[0]))
    assert len(outro.corpo) > outro_antes
    recusa = cena.fonte.tocar(EXT_E37, P[0], tv.LADO_ESQUERDO, "golpe", 1.0, None, 0.6, 1.0)
    assert (recusa.vale, recusa.motivo) == (False, tv.MOTIVO_HAPTICA_DO_JOGO)
    _haptica_do_jogo(cena)
    cena.tocar(P[0], tv.LADO_DIREITO)
    cena.andar(0.6, 0.8)
    assert len(meu.corpo) > corpo_antes


def test_a_vibracao_da_extensao_cede_a_haptica_do_jogo_e_solta_o_que_ja_vibrava(monkeypatch):
    cena = _CenaE37(monkeypatch, conexoes={P[0]: mesa_mod.CABO, P[1]: mesa_mod.CABO})
    devolvidos = []
    assert cena.fonte.pedir(EXT_E37, "vibracao", P[0], {tv.LADO_ESQUERDO: 0.8}, 0.0, ate_s=60.0,
                            ao_vencer=lambda: devolvidos.append(P[0])).vale
    _haptica_do_jogo(cena, P[0])
    cena.fonte.andar(0.1)
    assert devolvidos == [P[0]]

    async def roteiro(pedir):
        return [await pedir("vibracao.set", {"uniq": u, "fraco": 0, "forte": 200}) for u in P[:2]]

    recusada, aceita = _pela_porta(cena.fonte, roteiro, ["escrever:vibracao"])
    assert recusada["error"]["data"] == {
        "vence": tv.ORIGEM_DO_JOGO, "canal": "vibracao", "motivo": tv.MOTIVO_HAPTICA_DO_JOGO}
    assert aceita["result"] == {"status": "ok"}


def _quatro(monkeypatch):
    cena = _CenaE37(monkeypatch, conexoes={
        P[0]: mesa_mod.CABO, P[1]: mesa_mod.CABO, P[2]: mesa_mod.RADIO_COM_PONTE,
        P[3]: mesa_mod.CABO}, familias={P[3]: mesa_mod.PRO})
    monkeypatch.setattr(ganho_da_haptica.GANHO, "pct", lambda uniq: 0 if uniq == P[1] else 80)
    cena.cede(P[2], False)
    return cena


def test_a_resposta_do_corpo_ligar_diz_o_desfecho_de_cada_controle(monkeypatch):
    cena = _quatro(monkeypatch)
    cena.cede(P[2], True)

    async def roteiro(pedir):
        return [(await pedir("corpo.ligar", {"uniq": u, "som_no_corpo": 0.5, "ate_ms": 500}))
                ["result"] for u in P]

    respostas = _pela_porta(cena.fonte, roteiro, ["escrever:corpo"])
    assert respostas == [
        {"status": "ok", "corpo": "tocando"},
        {"status": "ok", "corpo": "cedeu", "motivo": "forca_zero"},
        {"status": "ok", "corpo": "cedeu", "motivo": "radio_cede"},
        {"status": "ok", "corpo": "cedeu", "motivo": "sem_endpoint"},
    ]


def test_o_jogo_no_endpoint_e_o_controle_sem_aparelho_chegam_na_resposta(monkeypatch):
    cena = _quatro(monkeypatch)
    alto = cena.mesa.alto
    alto._aparelhos_com_jogo = frozenset({alto._aparelho_de[P[0]]})
    alto._aparelho_de = MappingProxyType({u: m for u, m in alto._aparelho_de.items() if u != P[2]})

    async def roteiro(pedir):
        return [(await pedir("corpo.ligar", {"uniq": u, "som_no_corpo": 0.5, "ate_ms": 500}))
                ["result"] for u in (P[0], P[2])] + [
            await pedir("corpo.ligar", {"uniq": P[0], "gatilhos": {"tipo": "tranco", "forca": 0.5},
                                        "ate_ms": 500})]

    jogo, sem_aparelho, so_gatilhos = _pela_porta(cena.fonte, roteiro, ["escrever:corpo"])
    assert jogo == {"status": "ok", "corpo": "cedeu", "motivo": "jogo_no_endpoint"}
    assert sem_aparelho == {"status": "ok", "corpo": "cedeu", "motivo": "sem_aparelho"}
    assert so_gatilhos["result"] == {"status": "ok"}


def test_os_quatro_juntos_cada_um_cai_pelo_seu_caminho(monkeypatch):
    cena = _quatro(monkeypatch)
    for uniq in P:
        cena.tocar(uniq)
    cena.andar(0.0, 0.2)
    cena.cede(P[2], True)
    cena.andar(0.3, 0.5)
    t = cena.tocadores
    assert t[P[0]].corpo and not any(cena.motores(P[0]))
    assert not t[P[1]].corpo and not any(cena.motores(P[1]))
    assert (P[2], 0, 255) in cena.levar_o_rumble
    assert not any(cena.motores(P[3]))


def _chave_e37(uniq):
    return norm_mac(uniq or "") or ""


class _Caixa:
    def __init__(self, estado):
        self.estado = {_chave_e37(u): dict(e) for u, e in estado.items()}
        self.escritas: list[tuple[str, int, bool]] = []
        self.soltas: list[str] = []
        self.fora: set[str] = set()

    def de(self, uniq):
        return self.estado[_chave_e37(uniq)]

    def poe(self, uniq, estado):
        self.estado[_chave_e37(uniq)] = estado

    def speaker_state_for(self, uniq=None):
        achado = None if _chave_e37(uniq) in self.fora else self.estado.get(_chave_e37(uniq))
        return None if achado is None else dict(achado)

    def set_speaker_volume(self, volume=None, *, muted=None, uniq=None, rota=None):
        assert uniq is not None and volume is not None
        if _chave_e37(uniq) in self.fora:
            return False
        self.estado[_chave_e37(uniq)] = {"volume": volume, "muted": bool(muted) or volume == 0}
        self.escritas.append((_chave_e37(uniq), volume, bool(muted)))
        return True

    def release_speaker_volume(self, *, uniq=None):
        assert uniq is not None
        self.estado.pop(_chave_e37(uniq), None)
        self.soltas.append(_chave_e37(uniq))
        return True


def _com_caixa(monkeypatch, cena, estado):
    caixa = _Caixa(estado)
    for nome in ("speaker_state_for", "set_speaker_volume", "release_speaker_volume"):
        monkeypatch.setattr(cena.mesa.backend, nome, getattr(caixa, nome), raising=False)
    relogio = _RelogioE34()
    cena.fonte.relogio = relogio
    return caixa, relogio


def _pedir_e37(cena, uniq, ate_ms=2000, **pedido):
    cena.fonte.alto_falante.pedir(
        tv.PREFIXO_DA_EXTENSAO + "baixinho", uniq, tv.PedidoDoAltoFalante(**pedido), ate_ms)
    cena.fonte.andar(0.0)


def test_a_fonte_pedida_vale_por_cima_da_da_tela_e_solta_sem_apagar_a_da_tela(monkeypatch):
    cena = _CenaE37(monkeypatch, conexoes={P[0]: mesa_mod.CABO})
    _com_caixa(monkeypatch, cena, {})
    alto = cena.mesa.alto
    assert alto.escolher_a_fonte(P[0], "mix")
    _pedir_e37(cena, P[0], fonte=tv.FONTE_JOGO)
    assert alto.fonte_escolhida(P[0]) == "sfx"
    _pedir_e37(cena, P[0])
    assert alto.fonte_escolhida(P[0]) == "mix"
    assert alto._fonte_viva[P[0].replace(":", "")] == "mix"


def test_o_volume_pedido_volta_ao_que_estava_ao_soltar_ao_vencer_o_prazo_e_na_saida(monkeypatch):
    cena = _CenaE37(monkeypatch, conexoes={P[0]: mesa_mod.CABO, P[1]: mesa_mod.CABO,
                                        P[2]: mesa_mod.CABO})
    caixa, relogio = _com_caixa(monkeypatch, cena, {
        P[0]: {"volume": 255, "muted": False}, P[1]: {"volume": 200, "muted": False},
        P[2]: {"volume": 90, "muted": True}})
    for uniq in P[:3]:
        _pedir_e37(cena, uniq, volume=0.2, fonte=tv.FONTE_JOGO)
    assert [caixa.de(u)["volume"] for u in P[:3]] == [51, 51, 51]
    assert not cena.fonte.ociosa()
    _pedir_e37(cena, P[0])
    relogio.agora += 3.0
    cena.fonte.andar(1.0)
    cena.fonte.esquecer(tv.PREFIXO_DA_EXTENSAO + "baixinho")
    cena.fonte.andar(2.0)
    assert ([caixa.de(u) for u in P[:3]] == [
        {"volume": 255, "muted": False}, {"volume": 200, "muted": False},
        {"volume": 90, "muted": True}])
    assert caixa.soltas == []
    assert cena.fonte.ociosa()


def test_o_volume_que_a_tela_mexeu_no_meio_do_pedido_fica(monkeypatch):
    cena = _CenaE37(monkeypatch, conexoes={P[0]: mesa_mod.CABO, P[1]: mesa_mod.CABO})
    caixa, _ = _com_caixa(monkeypatch, cena, {
        P[0]: {"volume": 255, "muted": False}, P[1]: {"volume": 255, "muted": False}})
    _pedir_e37(cena, P[0], volume=0.2)
    _pedir_e37(cena, P[1], volume=0.2)
    caixa.poe(P[0], {"volume": 130, "muted": False})
    caixa.poe(P[1], {"volume": 51, "muted": True})
    _pedir_e37(cena, P[0])
    _pedir_e37(cena, P[1])
    assert caixa.de(P[0]) == {"volume": 130, "muted": False}
    assert caixa.de(P[1]) == {"volume": 51, "muted": True}


def test_o_controle_sem_volume_conhecido_devolve_a_posse_ao_soltar(monkeypatch):
    cena = _CenaE37(monkeypatch, conexoes={P[0]: mesa_mod.CABO})
    caixa, _ = _com_caixa(monkeypatch, cena, {})
    _pedir_e37(cena, P[0], volume=0.5)
    assert caixa.de(P[0])["volume"] == 128
    _pedir_e37(cena, P[0])
    assert caixa.soltas == [_chave_e37(P[0])] and _chave_e37(P[0]) not in caixa.estado


def test_duas_extensoes_no_mesmo_controle_valem_a_fonte_mais_larga_e_o_volume_mais_alto(
    monkeypatch,
):
    cena = _CenaE37(monkeypatch, conexoes={P[0]: mesa_mod.CABO})
    caixa, _ = _com_caixa(monkeypatch, cena, {P[0]: {"volume": 255, "muted": False}})
    a, b = tv.PREFIXO_DA_EXTENSAO + "a", tv.PREFIXO_DA_EXTENSAO + "b"
    cena.fonte.alto_falante.pedir(a, P[0], tv.PedidoDoAltoFalante("jogo", 0.2), 2000)
    cena.fonte.alto_falante.pedir(b, P[0], tv.PedidoDoAltoFalante("tudo", 0.6), 2000)
    cena.fonte.andar(0.0)
    assert cena.mesa.alto.fonte_escolhida(P[0]) == "mix" and caixa.de(P[0])["volume"] == 153
    cena.fonte.esquecer(b)
    cena.fonte.andar(1.0)
    assert cena.mesa.alto.fonte_escolhida(P[0]) == "sfx" and caixa.de(P[0])["volume"] == 51
    cena.fonte.esquecer(a)
    cena.fonte.andar(2.0)
    assert caixa.de(P[0])["volume"] == 255


def test_quatro_controles_cada_um_com_o_seu_pedido_e_o_pro_cede_sem_endpoint(monkeypatch):
    cena = _quatro(monkeypatch)
    caixa, _ = _com_caixa(monkeypatch, cena, {u: {"volume": 255, "muted": False} for u in P})

    async def roteiro(pedir):
        respostas = [await pedir("alto_falante.ligar", {
            "uniq": u, "fonte": "tudo" if i % 2 else "jogo", "volume": 0.1 * (i + 1),
            "ate_ms": 2000})for i, u in enumerate(P)]
        cena.fonte.andar(0.0)
        respostas.append({u: dict(caixa.de(u)) for u in P})
        return respostas

    *respostas, estado = _pela_porta(cena.fonte, roteiro, ["escrever:alto_falante"])
    assert [r["result"] for r in respostas] == [
        {"status": "ok", "alto_falante": "valendo"}, {"status": "ok", "alto_falante": "valendo"},
        {"status": "ok", "alto_falante": "valendo"},
        {"status": "ok", "alto_falante": "cedeu", "motivo": "sem_endpoint"}]
    assert [estado[u]["volume"] for u in P] == [26, 51, 77, 255]
    assert cena.mesa.alto._fonte_pedida.keys() == {_chave_e37(u) for u in P[:3]}
    assert [cena.mesa.alto.fonte_escolhida(u) for u in P[:3]] == ["sfx", "mix", "sfx"]
    cena.fonte.andar(1.0)
    assert [caixa.de(u)["volume"] for u in P] == [255, 255, 255, 255]
    assert [cena.mesa.alto.fonte_escolhida(u) for u in P[:3]] == ["sfx"] * 3


def test_a_porta_recusa_sem_permissao_no_nativo_e_com_pedido_torto(monkeypatch):
    cena = _CenaE37(monkeypatch, conexoes={P[0]: mesa_mod.CABO}, chip=mesa_mod.NATIVO)
    _com_caixa(monkeypatch, cena, {P[0]: {"volume": 255, "muted": False}})
    pedido = {"uniq": P[0], "volume": 0.5, "ate_ms": 500}

    async def roteiro(pedir):
        return [await pedir("alto_falante.ligar", pedido),
                await pedir("alto_falante.ligar", {**pedido, "fonte": "mix"}),
                await pedir("alto_falante.ligar", {"uniq": P[0], "volume": 0.5})]

    nativo, torta, sem_prazo = _pela_porta(cena.fonte, roteiro, ["escrever:alto_falante"])
    assert nativo["error"]["code"] == CODE_O_JOGO_ESCREVE
    assert [torta["error"]["code"], sem_prazo["error"]["code"]] == [CODE_INVALID_PARAMS] * 2

    async def sem_a_permissao(pedir):
        return [await pedir("alto_falante.ligar", pedido)]

    (recusa,) = _pela_porta(cena.fonte, sem_a_permissao, ["escrever:corpo"])
    assert recusa["error"]["code"] == CODE_SEM_PERMISSAO
    assert not cena.fonte.alto_falante.em_curso()


def test_o_volume_fora_de_zero_a_um_e_a_fonte_torta_recusam_com_a_frase(monkeypatch):
    cena = _CenaE37(monkeypatch, conexoes={P[0]: mesa_mod.CABO})
    _com_caixa(monkeypatch, cena, {P[0]: {"volume": 255, "muted": False}})

    async def roteiro(pedir):
        base = {"uniq": P[0], "ate_ms": 500}
        return [await pedir("alto_falante.ligar", {**base, "volume": 2}),
                await pedir("alto_falante.ligar", {**base, "fonte": "mix"}),
                await pedir("alto_falante.ligar", {**base, "ate_ms": 20000, "volume": 0.5})]

    alto, torta, longa = _pela_porta(cena.fonte, roteiro, ["escrever:alto_falante"])
    assert [r["error"]["code"] for r in (alto, torta, longa)] == [CODE_INVALID_PARAMS] * 3
    assert "volume" in alto["error"]["message"] and "jogo ou tudo" in torta["error"]["message"]


def test_a_permissao_nova_tem_frase_para_quem_instala():
    assert permissao_valida("escrever:alto_falante")
    assert o_que_a_permissao_deixa("escrever:alto_falante") != "escrever:alto_falante"


def test_o_controle_sem_aparelho_cede_sem_aparelho_e_nada_se_escreve(monkeypatch):
    cena = _CenaE37(monkeypatch, conexoes={P[0]: mesa_mod.CABO})
    caixa, _ = _com_caixa(monkeypatch, cena, {P[0]: {"volume": 255, "muted": False}})
    alto = cena.mesa.alto
    alto._aparelho_de = MappingProxyType({})

    async def roteiro(pedir):
        resposta = await pedir("alto_falante.ligar", {"uniq": P[0], "volume": 0.1, "ate_ms": 500})
        cena.fonte.andar(0.0)
        return [resposta, caixa.escritas]

    resposta, escritas = _pela_porta(cena.fonte, roteiro, ["escrever:alto_falante"])
    assert resposta["result"] == {"status": "ok", "alto_falante": "cedeu", "motivo": "sem_aparelho"}
    assert escritas == []


def test_o_volume_zero_da_extensao_volta_ao_que_estava_ao_soltar(monkeypatch):
    cena = _CenaE37(monkeypatch, conexoes={P[0]: mesa_mod.CABO, P[1]: mesa_mod.RADIO_COM_PONTE})
    cena.cede(P[1], False)
    caixa, _ = _com_caixa(monkeypatch, cena, {
        P[0]: {"volume": 200, "muted": False}, P[1]: {"volume": 90, "muted": True}})
    for uniq in P[:2]:
        _pedir_e37(cena, uniq, volume=0.0)
    assert [caixa.de(u) for u in P[:2]] == [{"volume": 0, "muted": True}] * 2
    for uniq in P[:2]:
        _pedir_e37(cena, uniq)
    assert ([caixa.de(u) for u in P[:2]] == [
        {"volume": 200, "muted": False}, {"volume": 90, "muted": True}])


def test_o_controle_que_sai_e_volta_recebe_o_pedido_de_novo_e_solta_no_que_era(monkeypatch):
    cena = _CenaE37(monkeypatch, conexoes={P[0]: mesa_mod.CABO, P[1]: mesa_mod.RADIO_COM_PONTE})
    cena.cede(P[1], False)
    caixa, _ = _com_caixa(monkeypatch, cena, {
        P[0]: {"volume": 200, "muted": False}, P[1]: {"volume": 180, "muted": False}})
    for uniq in P[:2]:
        _pedir_e37(cena, uniq, ate_ms=10000, volume=0.2, fonte=tv.FONTE_TUDO)
    jogadores = cena.mesa.daemon._coop_manager._players
    jogador = jogadores.pop(P[1])
    caixa.fora.add(_chave_e37(P[1]))
    cena.fonte.andar(1.0)
    jogadores[P[1]] = jogador
    caixa.fora.discard(_chave_e37(P[1]))
    caixa.poe(P[1], {"volume": 255, "muted": False})
    cena.fonte.andar(2.0)
    assert [caixa.de(u)["volume"] for u in P[:2]] == [51, 51]
    assert cena.mesa.alto.fonte_escolhida(P[1]) == "mix"
    for uniq in P[:2]:
        _pedir_e37(cena, uniq)
    assert [caixa.de(u)["volume"] for u in P[:2]] == [200, 180]
    assert [cena.mesa.alto.fonte_escolhida(u) for u in P[:2]] == ["sfx", "sfx"]


def test_o_pedido_do_alto_falante_acorda_o_laco_de_repouso(monkeypatch):
    async def roteiro(mesa):
        contas = []
        for uniq in repouso_mod.UNIQS:
            await asyncio.sleep(0.4)
            mesa.motor.de_fora.alto_falante.pedir(
                repouso_mod.EXT, uniq, tv.PedidoDoAltoFalante(tv.FONTE_JOGO, 0.2), 200)
            contas.append(await mesa.contar(0.15))
        return contas

    contas = repouso_mod._correr(roteiro, monkeypatch)
    assert all(c >= 4 for c in contas)


def test_o_controle_que_cede_nao_acende_o_som_na_janela(monkeypatch, tmp_path):
    cena = _quatro(monkeypatch)
    _com_caixa(monkeypatch, cena, {u: {"volume": 255, "muted": False} for u in P})

    async def escritor(_m, _p):
        return {"status": "ok"}

    porta = Porta(tmp_path / "m.sock", EventBus(), escritor=escritor,
                  o_jogo_escreve=lambda _u, _c: False, uniq_do_posto=lambda: P[0],
                  arbitro=lambda: cena.fonte, apelidos=ApelidosQueLembram())
    sessao = _Credencial("baixinho", 1, frozenset({"escrever:alto_falante"}))
    respostas = [porta._ligar_o_alto_falante(sessao, {"uniq": u, "volume": 0.2, "ate_ms": 500})
                 for u in (P[3], P[0])]
    assert [r.get("alto_falante") for r in respostas] == ["cedeu", "valendo"]
    assert set(porta._escritas["baixinho"]) == {P[0]}


@pytest.fixture
def _sem_peso(monkeypatch):
    _com_pilula(monkeypatch, "mira")
    monkeypatch.setattr(tato_vivo, "_MODO_DA_ABA_DITO", {P1_E6: {
        "uniq": P1_E6, "jogador": 1, "secoes": {"controles": "extensao:mira"}}})
    roteador.PESO_DA_MIRA.soltar()
    yield
    roteador.PESO_DA_MIRA.soltar()


@pytest.mark.usefixtures("_sem_peso")
def test_sem_pedido_a_janela_sai_byte_a_byte_e_com_meio_ganho_o_giro_sai_pela_metade():
    assert roteador.janela_que_sai(P1_E6, JANELA) == JANELA
    roteador.PESO_DA_MIRA.pedir("m", P1_E6, 0.5, 5000)
    pesada = roteador.janela_que_sai(P1_E6, JANELA)
    assert struct.unpack_from("<3h", pesada) == (500, -1000, 1500)
    assert pesada[6:] == JANELA[6:]
    assert roteador.pesar_a_janela(JANELA, 1.0) is JANELA


@pytest.mark.usefixtures("_sem_peso")
def test_com_meio_ganho_a_deflexao_da_mascara_xbox_sai_pela_metade():
    arranjo = roteador.ArranjoDeMovimento(destino=roteador.DESTINO_ANALOGICO_DIREITO)
    giro = (40.0, 60.0, 0.0)
    uniq = "aa:bb:cc:00:00:01"
    inteira = roteador.deflexao_do_tique(SimpleNamespace(), uniq, giro, arranjo)
    metade = roteador.deflexao_do_tique(SimpleNamespace(), uniq, giro, arranjo, 0.5)
    piso = arranjo.piso * roteador.DEFLEXAO_MAXIMA
    for peso, cheia in zip(metade, inteira, strict=True):
        assert abs(peso) - piso == pytest.approx((abs(cheia) - piso) / 2, abs=1)
    assert roteador.pixels((2.0, 1.0, 0.0), arranjo, 0.5) == pytest.approx(
        tuple(v / 2 for v in roteador.pixels((2.0, 1.0, 0.0), arranjo)))


@pytest.mark.usefixtures("_sem_peso")
def test_o_prazo_devolve_o_ganho_1_e_vale_o_menor_e_o_todos():
    agora = [0.0]
    peso = roteador.PesoDaMira(relogio=lambda: agora[0])
    peso.pedir("a", P1_E6, 0.8, 1000)
    peso.pedir("b", roteador.TODOS_OS_CONTROLES, 0.6, 500)
    assert peso.ganho(P1_E6) == 0.6
    assert peso.ganho("outro") == 0.6
    agora[0] = 0.6
    assert peso.ganho(P1_E6) == 0.8 and peso.ganho("outro") == 1.0
    agora[0] = 1.1
    assert peso.ganho(P1_E6) == 1.0
    with pytest.raises(ValueError):
        peso.pedir("a", P1_E6, 0.2, 100)


async def _sessao(caminho, bus, permissoes):
    async def escritor(_m, _p):
        return {"status": "ok"}

    porta = Porta(caminho, bus, escritor=escritor, o_jogo_escreve=lambda _u, _c: False,
                  uniq_do_posto=lambda: P1_E6, apelidos=ApelidosQueLembram())
    await porta.iniciar()
    porta.registrar("ficha-m", "mira", os.getpid(), permissoes)
    cliente = _Cliente(caminho)
    await asyncio.to_thread(cliente.pedir, "mod.ola", {"ficha": "ficha-m"})
    return porta, cliente


def _pedido(ganho=0.5):
    return {"uniq": P1_E6, "ganho": ganho, "ate_ms": 5000}


@pytest.mark.usefixtures("_sem_peso")
def test_sem_a_permissao_recusa_e_a_extensao_que_cai_devolve_o_ganho_1():
    async def corrida():
        with tempfile.TemporaryDirectory(prefix="pm") as pasta:
            bus = EventBus()
            porta, sem = await _sessao(Path(pasta) / "a.sock", bus, ["ler:botoes"])
            recusa = await asyncio.to_thread(sem.pedir, "mira.peso", _pedido())
            sem.fechar()
            await porta.parar()
            porta, com = await _sessao(Path(pasta) / "b.sock", bus, ["escrever:mira"])
            try:
                aceito = await asyncio.to_thread(com.pedir, "mira.peso", _pedido())
                durante = roteador.PESO_DA_MIRA.ganho(P1_E6)
                com.fechar()
                for _ in range(100):
                    if roteador.PESO_DA_MIRA.ganho(P1_E6) == 1.0:
                        break
                    await asyncio.sleep(0.02)
                depois = roteador.PESO_DA_MIRA.ganho(P1_E6)
            finally:
                await porta.parar()
            return recusa, aceito, durante, depois

    recusa, aceito, durante, depois = asyncio.run(corrida())
    assert recusa["error"]["code"] == CODE_SEM_PERMISSAO
    assert aceito["result"] == {"status": "ok"}
    assert durante == 0.5
    assert depois == 1.0


@pytest.mark.usefixtures("_sem_peso")
def test_o_jogo_que_fecha_e_o_modo_que_sai_devolvem_o_ganho_1():
    async def corrida():
        with tempfile.TemporaryDirectory(prefix="pm") as pasta:
            bus = EventBus()
            bus.bind_loop(asyncio.get_running_loop())
            porta, com = await _sessao(Path(pasta) / "m.sock", bus, ["escrever:mira"])
            try:
                await asyncio.to_thread(com.pedir, "mira.peso", _pedido())
                bus.publish(EventTopic.MODO_ABA, {"uniq": P1_E6, "secoes": {
                    "controles": "extensao:mira"}})
                await asyncio.sleep(0.2)
                no_modo = roteador.PESO_DA_MIRA.ganho(P1_E6)
                bus.publish(EventTopic.MODO_ABA, {"uniq": P1_E6, "secoes": {
                    "controles": "personalizado"}})
                await asyncio.sleep(0.2)
                fora_do_modo = roteador.PESO_DA_MIRA.ganho(P1_E6)
                await asyncio.to_thread(com.pedir, "mira.peso", _pedido())
                bus.publish(EventTopic.JOGO_FECHOU, {"appid": "1"})
                await asyncio.sleep(0.2)
                fechou = roteador.PESO_DA_MIRA.ganho(P1_E6)
            finally:
                com.fechar()
                await porta.parar()
            return no_modo, fora_do_modo, fechou

    no_modo, fora_do_modo, fechou = asyncio.run(corrida())
    assert no_modo == 0.5
    assert fora_do_modo == 1.0
    assert fechou == 1.0


@pytest.mark.usefixtures("_sem_peso")
def test_jogo_com_anticheat_recusa_sem_a_chave_e_aceita_com_a_chave_ligada(monkeypatch, tmp_path):
    (tmp_path / "EasyAntiCheat").mkdir()
    monkeypatch.setattr(prontuario_dos_jogos, "jogos_instalados",
                        lambda: [("4242", "Jogo", tmp_path)])
    chaves = ChavesDaMemoria(arquivo_das_chaves().with_name(porta_mod.ARQUIVO_DO_PESO_DA_MIRA))

    async def corrida():
        with tempfile.TemporaryDirectory(prefix="pm") as pasta:
            bus = EventBus()
            bus.publish(EventTopic.JOGO_IDENTIDADE, {"chave": "steam_app_4242"})
            porta, com = await _sessao(Path(pasta) / "c.sock", bus, ["escrever:mira"])
            try:
                sem_chave = await asyncio.to_thread(com.pedir, "mira.peso", _pedido())
                chaves.gravar("steam_app_4242", True, anticheat="Easy Anti-Cheat", aviso_visto=True)
                com_chave = await asyncio.to_thread(com.pedir, "mira.peso", _pedido())
            finally:
                com.fechar()
                await porta.parar()
            return sem_chave, com_chave

    sem_chave, com_chave = asyncio.run(corrida())
    assert sem_chave["error"]["code"] == CODE_NAO_ESCREVEU
    assert com_chave["result"] == {"status": "ok"}


@pytest.mark.usefixtures("_sem_peso")
def test_com_a_secao_controles_fora_do_modo_da_extensao_o_pedido_recusa(monkeypatch):
    monkeypatch.setattr(tato_vivo, "_MODO_DA_ABA_DITO", {P1_E6: {
        "uniq": P1_E6, "jogador": 1, "secoes": {"controles": "personalizado"}}})

    async def corrida():
        with tempfile.TemporaryDirectory(prefix="pm") as pasta:
            bus = EventBus()
            porta, com = await _sessao(Path(pasta) / "f.sock", bus, ["escrever:mira"])
            try:
                um = await asyncio.to_thread(com.pedir, "mira.peso", _pedido())
                todos = await asyncio.to_thread(com.pedir, "mira.peso", {
                    "uniq": roteador.TODOS_OS_CONTROLES, "ganho": 0.5, "ate_ms": 5000})
                ganho = roteador.PESO_DA_MIRA.ganho(P1_E6)
            finally:
                com.fechar()
                await porta.parar()
            return um, todos, ganho

    um, todos, ganho = asyncio.run(corrida())
    assert um["error"]["code"] == CODE_NAO_ESCREVEU
    assert todos["error"]["code"] == CODE_NAO_ESCREVEU
    assert um["error"]["data"]["motivo"] == todos["error"]["data"]["motivo"] == "secao"
    assert ganho == 1.0


@pytest.mark.usefixtures("_sem_peso")
def test_o_peso_avisa_quando_o_ultimo_pedido_some():
    agora = [0.0]
    peso = roteador.PesoDaMira(relogio=lambda: agora[0])
    avisos = []
    esquecer = peso.ao_esvaziar(lambda: avisos.append(1))
    assert peso.ultimo_prazo() is None
    peso.pedir("a", P1_E6, 0.8, 1000)
    peso.pedir("b", P1_E6, 0.6, 500)
    assert peso.ultimo_prazo() == 1.0
    agora[0] = 0.6
    peso.vencer()
    assert avisos == [] and peso.donos() == {"a"}
    agora[0] = 1.1
    peso.vencer()
    assert avisos == [1] and not peso.donos()
    peso.vencer()
    peso.pedir("a", P1_E6, 0.8, 1000)
    peso.soltar("a")
    assert avisos == [1, 1]
    esquecer()
    peso.pedir("a", P1_E6, 0.8, 1000)
    peso.soltar()
    assert avisos == [1, 1]


@pytest.mark.usefixtures("_sem_peso")
def test_o_prazo_vencido_encerra_a_vigia_sem_volta_de_um_segundo():
    async def corrida():
        with tempfile.TemporaryDirectory(prefix="pm") as pasta:
            bus = EventBus()
            bus.bind_loop(asyncio.get_running_loop())
            porta, com = await _sessao(Path(pasta) / "p.sock", bus, ["escrever:mira"])
            try:
                await asyncio.to_thread(com.pedir, "mira.peso", {**_pedido(), "ate_ms": 100})
                vigia = porta._vigia_do_peso
                assert vigia is not None
                inicio = asyncio.get_running_loop().time()
                await asyncio.wait_for(asyncio.shield(vigia), 0.8)
                pelo_prazo = asyncio.get_running_loop().time() - inicio
                await asyncio.to_thread(com.pedir, "mira.peso", _pedido())
                vigia = porta._vigia_do_peso
                assert vigia is not None and not vigia.done()
                inicio = asyncio.get_running_loop().time()
                com.fechar()
                await asyncio.wait_for(asyncio.shield(vigia), 0.8)
                pela_queda = asyncio.get_running_loop().time() - inicio
                ganho = roteador.PESO_DA_MIRA.ganho(P1_E6)
            finally:
                com.fechar()
                await porta.parar()
            return pelo_prazo, pela_queda, ganho

    pelo_prazo, pela_queda, ganho = asyncio.run(corrida())
    assert pelo_prazo < 0.5
    assert pela_queda < 0.5
    assert ganho == 1.0


PERMISSOES_E39 = [
    "ler:bateria", "ler:botoes", "ler:entradas", "ler:movimento", "ler:jogo.estilo",
    "ler:modo.aba", "ler:jogo.memoria",
]


ENTRADAS = [{"nome": "vida", "cadeia_de_ponteiros": [4096], "tipo": "i32", "hz": 30}]


OUTRAS = [{"nome": "mana", "cadeia_de_ponteiros": [8192], "tipo": "i32", "hz": 10}]


async def _porta_e39(pasta, relogio):
    async def escritor(metodo, pedido):
        return {"status": "ok"}

    porta = Porta(pasta / "mods.sock", EventBus(), escritor=escritor,
                  o_jogo_escreve=lambda uniq, canal: False,
                  uniq_do_posto=lambda: "aa:bb:cc:00:00:01", relogio=relogio,
                  apelidos=ApelidosQueLembram())
    await porta.iniciar()
    porta.registrar("ficha", "exemplo", os.getpid(), PERMISSOES_E39)
    porta.registrar("outra-ficha", "outra", os.getpid(), PERMISSOES_E39)
    return porta


async def _entrar_e39(pasta, ficha="ficha"):
    ext = _ExtensaoE39(pasta / "mods.sock")
    ola = await asyncio.to_thread(ext.pedir, "mod.ola", {"ficha": ficha})
    return ext, ola


def test_cem_assinaturas_do_mesmo_topico_deixam_um_assinante_e_uma_linha_por_evento(curto):
    relogio = _RelogioE39()

    async def corrida():
        porta = await _porta_e39(curto, relogio)
        ext, ola = await _entrar_e39(curto)
        assert "result" in ola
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
    assert all("result" in x for x in r["respostas"])
    assert r["assinantes"] == 1
    assert r["tarefas"] == 1
    assert r["primeiro"] is not None and r["primeiro"]["params"]["topico"] == "bateria"
    assert r["segundo"] is None


def test_a_repetida_nao_abre_fila_nem_tarefa_nova_em_nenhum_ramo(curto):
    relogio = _RelogioE39()
    topicos = ["botoes", "entradas", "movimento", "jogo.estilo", "modo.aba", "bateria"]

    async def corrida():
        porta = await _porta_e39(curto, relogio)
        ext, _ola = await _entrar_e39(curto)
        try:
            await asyncio.to_thread(ext.pedir, "eventos.assinar", {"topicos": topicos})
            con = _conexao_de(porta, "exemplo")

            def foto():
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
                assert "result" in resposta
            return {"antes": antes, "depois": foto()}
        finally:
            ext.fechar()
            await porta.parar()

    r = asyncio.run(corrida())
    assert r["antes"]["botoes"] == r["antes"]["entradas"] == r["antes"]["movimento"] == 1
    assert r["depois"] == r["antes"]


def test_a_repetida_atualiza_os_dedos_e_a_memoria_sem_duplicar(curto, monkeypatch):
    relogio = _RelogioE39()
    pedidos = []

    async def leitor(self, fila, pedido):
        pedidos.append(pedido)
        await asyncio.Event().wait()

    monkeypatch.setattr(Porta, "_ler_a_memoria", leitor)

    async def corrida():
        porta = await _porta_e39(curto, relogio)
        ext, _ola = await _entrar_e39(curto)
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
    assert "result" in r["resposta"]
    assert not r["sem_dedos"] and r["com_dedos"]
    assert [p["entradas"] for p in r["pedidos"]] == [ENTRADAS, OUTRAS]
    assert r["tarefas_antes"] == 2
    assert r["tarefas_da_memoria"] == r["tarefas_antes"]
    assert r["mesma_fila"] and r["entradas"] == 1
    assert r["entregue"] is not None
    assert r["entregue"]["params"]["topico"] == "jogo.memoria"
    assert r["entregue"]["params"]["dados"] == {"vida": 7, "mana": 3}


def test_o_pedido_seguinte_ao_teto_recusa_e_a_janela_seguinte_volta(curto, monkeypatch):
    relogio = _RelogioE39()
    linhas = []

    class _Diario:
        def warning(self, evento, **dados):
            linhas.append((evento, dados))

        def __getattr__(self, nome):
            return lambda *a, **k: None

    monkeypatch.setattr(modulo_da_porta, "logger", _Diario())

    async def corrida():
        porta = await _porta_e39(curto, relogio)
        ext, _ola = await _entrar_e39(curto)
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
            depois = await asyncio.to_thread(ext.pedir, "eventos.assinar", {"topicos": ["bateria"]})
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
    assert r["aceitos"] == TETO_DE_PEDIDOS_POR_SEGUNDO
    for recusa in r["recusas"]:
        assert recusa["error"]["code"] == CODE_TETO_CHEIO
        assert "pedidos demais" in recusa["error"]["message"]
    assert r["contadas"] is not None and r["contadas"].total == 5
    assert r["contadas"].codigo == CODE_TETO_CHEIO
    assert "result" in r["depois"]
    assert r["de_novo"]["error"]["code"] == CODE_TETO_CHEIO
    dos_pedidos = [d for e, d in linhas if e == "mods_porta_pedidos_demais"]
    assert len(dos_pedidos) == 2
    assert dos_pedidos[0]["mod"] == "exemplo"
    assert r["assinantes"] == 1


def test_a_quinta_conexao_viva_da_mesma_ficha_recusa_e_a_saida_devolve_a_vaga(curto):
    relogio = _RelogioE39()

    async def corrida():
        porta = await _porta_e39(curto, relogio)
        abertas = []
        try:
            for _ in range(CONEXOES_POR_FICHA):
                ext, ola = await _entrar_e39(curto)
                assert "result" in ola
                abertas.append(ext)
            quinta, recusada = await _entrar_e39(curto)
            quinta.fechar()
            outra, da_outra = await _entrar_e39(curto, "outra-ficha")
            abertas.append(outra)
            await asyncio.to_thread(abertas.pop(0).fechar)
            await _esperar(lambda: sum(
                1 for c in porta._conexoes if c.sessao and c.sessao.mod_id == "exemplo")
                == CONEXOES_POR_FICHA - 1)
            de_novo, volta = await _entrar_e39(curto)
            abertas.append(de_novo)
            return {"recusada": recusada, "da_outra": da_outra, "volta": volta,
                    "conta": porta.recusas_de("exemplo")}
        finally:
            for ext in abertas:
                ext.fechar()
            await porta.parar()

    r = asyncio.run(corrida())
    assert r["recusada"]["error"]["code"] == CODE_TETO_CHEIO
    assert "conexões" in r["recusada"]["error"]["message"]
    assert "result" in r["da_outra"]
    assert "result" in r["volta"]
    assert r["conta"] is not None and r["conta"].total == 1


L, A = 64, 36


def _quadro(r, g, b):
    return tj_e40.Quadro(L, A, L * 4, "BGRx", bytes((b, g, r, 0)) * (L * A))


class _Fonte:
    def __init__(self):
        self.abertas = 0
        self.fechadas = 0

    def abrir(self):
        self.abertas += 1
        return True

    def quadro(self):
        return _quadro(200, 30, 30)

    def fechar(self):
        self.fechadas += 1


async def _esperar_e40(condicao, segundos=5.0):
    for _ in range(int(segundos / 0.02)):
        if condicao():
            return True
        await asyncio.sleep(0.02)
    return bool(condicao())


def _porta_e40(caminho, bus, fontes):
    async def escritor(_m, _p):
        return {"status": "ok"}

    def fabrica():
        fontes.append(_Fonte())
        return fontes[-1]

    return Porta(caminho, bus, escritor=escritor, o_jogo_escreve=lambda _u, _c: False,
                 uniq_do_posto=lambda: P1_E6, fonte_da_tela=fabrica, apelidos=ApelidosQueLembram())


def test_a_extensao_assinante_recebe_os_cinco_numeros_da_fonte_ligada():
    fontes = []

    async def corrida():
        with tempfile.TemporaryDirectory(prefix="pt") as pasta:
            caminho = Path(pasta) / "mods.sock"
            bus = EventBus()
            bus.bind_loop(asyncio.get_running_loop())
            porta = _porta_e40(caminho, bus, fontes)
            await porta.iniciar()
            porta.registrar("ficha-t", "imersao", os.getpid(), ["ler:jogo.tela"])
            cliente = _Cliente(caminho)
            try:
                await asyncio.to_thread(cliente.pedir, "mod.ola", {"ficha": "ficha-t"})
                await asyncio.sleep(0.3)
                antes = bool(fontes)
                aceito = await asyncio.to_thread(cliente.pedir, "eventos.assinar", {
                    "topicos": ["jogo.tela"],
                    "tela": {"regioes": [{"nome": "vida", "x": 0.1, "y": 0.9, "largura": 0.3,
                                          "altura": 0.05, "cor": [200, 30, 30]}]}})
                await asyncio.to_thread(cliente.pedir, "tela.ver", {})
                evento = await asyncio.wait_for(asyncio.to_thread(cliente.evento), 5)
            finally:
                cliente.fechar()
                await porta.parar()
            return antes, aceito, evento

    antes, aceito, evento = asyncio.run(corrida())
    assert not antes
    assert aceito["result"] == {"assinados": ["jogo.tela"]}
    dados = evento["params"]["dados"]
    assert evento["params"]["nome"] == "jogo.tela"
    assert set(dados) == {"t", "regioes", *tj_e40.SINAIS}
    assert all(isinstance(dados[s], float) for s in tj_e40.SINAIS)
    assert dados["regioes"] == {"vida": 1.0}
    assert len(fontes) == 1 and fontes[0].abertas == 1


def test_sem_assinante_a_fonte_nao_abre_e_o_ultimo_que_larga_a_fecha():
    fontes = []

    async def corrida():
        with tempfile.TemporaryDirectory(prefix="pt") as pasta:
            caminho = Path(pasta) / "mods.sock"
            bus = EventBus()
            bus.bind_loop(asyncio.get_running_loop())
            porta = _porta_e40(caminho, bus, fontes)
            await porta.iniciar()
            porta.registrar("ficha-t", "imersao", os.getpid(), ["ler:jogo.tela", "ler:jogo.som"])
            cliente = _Cliente(caminho)
            try:
                await asyncio.to_thread(cliente.pedir, "mod.ola", {"ficha": "ficha-t"})
                await asyncio.to_thread(cliente.pedir, "eventos.assinar", {"topicos": ["jogo.som"]})
                await asyncio.sleep(0.4)
                sem_assinante = len(fontes)
                await asyncio.to_thread(cliente.pedir, "eventos.assinar",
                                        {"topicos": ["jogo.tela"]})
                await asyncio.to_thread(cliente.pedir, "tela.ver", {})
                await _esperar_e40(lambda: bool(fontes) and fontes[0].abertas == 1)
                await asyncio.to_thread(cliente.pedir, "eventos.desassinar",
                                        {"topicos": ["jogo.tela"]})
                fechou = await _esperar_e40(lambda: fontes[0].fechadas == 1)
            finally:
                cliente.fechar()
                await porta.parar()
            return sem_assinante, fechou

    sem_assinante, fechou = asyncio.run(corrida())
    assert sem_assinante == 0
    assert fechou


def test_a_regiao_fora_da_forma_recusa_a_assinatura():
    fontes = []

    async def corrida():
        with tempfile.TemporaryDirectory(prefix="pt") as pasta:
            caminho = Path(pasta) / "mods.sock"
            porta = _porta_e40(caminho, EventBus(), fontes)
            await porta.iniciar()
            porta.registrar("ficha-t", "imersao", os.getpid(), ["ler:jogo.tela"])
            cliente = _Cliente(caminho)
            try:
                await asyncio.to_thread(cliente.pedir, "mod.ola", {"ficha": "ficha-t"})
                return await asyncio.to_thread(cliente.pedir, "eventos.assinar", {
                    "topicos": ["jogo.tela"],
                    "tela": {"regioes": [{"nome": "vida", "x": 0.9, "y": 0.9, "largura": 0.5,
                                          "altura": 0.05, "cor": [200, 30, 30]}]}})
            finally:
                cliente.fechar()
                await porta.parar()

    resposta = asyncio.run(corrida())
    assert resposta["error"]["code"] == CODE_INVALID_PARAMS_E40
    assert not fontes


def test_no_modo_de_mentira_a_fonte_do_sistema_e_a_ausente():
    assert isinstance(tj_e40.fonte_do_sistema(), tj_e40.FonteAusente)
    assert tj_e40.FonteAusente().abrir() is False


PREFIXO = sd.PREFIXO_DA_CURA


COMANDO_QUE_TINHA_BOTAO = "doctor --fix-safe"


def _casa_sem_steam(tmp_path):
    casa = tmp_path / "casa-vazia"
    casa.mkdir()
    return casa


def _casa_com_steam_input(tmp_path, *, global_ligado):
    casa = tmp_path / ("casa-global" if global_ligado else "casa-por-jogo")
    vdf = casa / ".steam/steam/userdata/123/config/localconfig.vdf"
    vdf.parent.mkdir(parents=True)
    if global_ligado:
        corpo = '\t\t\t\t"SteamController_PSSupport"\t\t"2"\n'
    else:
        corpo = ('"apps"\n{\n\t"9931993"\n\t{\n' '\t\t"UseSteamControllerConfig"\t\t"2"\n\t}\n}\n')
    vdf.write_text(corpo, encoding="utf-8")
    return casa


def cenas(tmp_path, monkeypatch):
    monkeypatch.setattr(sd, "_allowlist_path", lambda: tmp_path / "sem-allowlist")
    ausente = tmp_path / "nao-existe.conf"
    vazio = tmp_path / "diretorio-vazio"
    vazio.mkdir()
    com_regra = tmp_path / "com-regra"
    com_regra.mkdir()
    (com_regra / "75-ps5-controller-disable-usb-audio.rules").write_text("x", encoding="utf-8")
    agendada = tmp_path / "hefesto-dualsense-storm.conf"
    agendada.write_text(
        "options snd_usb_audio quirk_flags=054c:0ce6:ignore_ctl_error",
        encoding="utf-8",
    )
    uma_placa = "1 [Controller]: USB-Audio - DualSense Wireless Controller"

    def frase(par, esperado):
        tag, msg = par
        assert tag == esperado
        return msg

    return {
        "quirk_do_usbcore_ausente": frase(sd.check_quirk("0bda:8153:k"), sd.WARN),
        "steam_nao_instalada": frase(
            sd.check_steam_input(_casa_sem_steam(tmp_path)), sd.INFO
        ),
        "steam_input_por_jogo": frase(
            sd.check_steam_input(_casa_com_steam_input(tmp_path, global_ligado=False)),
            sd.WARN,
        ),
        "steam_input_global": frase(
            sd.check_steam_input(_casa_com_steam_input(tmp_path, global_ligado=True)),
            sd.WARN,
        ),
        "wireplumber_sem_dropin": frase(sd.check_wireplumber(vazio), sd.INFO),
        "audio_off_ativa": frase(sd.check_authorized_rule(com_regra), sd.INFO),
        "audio_off_inativa": frase(sd.check_authorized_rule(vazio), sd.INFO),
        "cura_do_usb_agendada": frase(
            sd.check_snd_quirk(quirk_flags_text="", conf_path=agendada), sd.INFO
        ),
        "cura_do_usb_ausente": frase(
            sd.check_snd_quirk(quirk_flags_text="", conf_path=ausente), sd.WARN
        ),
        "audio_ausente_sem_denominador": frase(
            sd.check_snd_audio_healthy(cards_text="0 [Generic]: HDA-Intel"), sd.INFO
        ),
        "nenhum_no_cabo": frase(
            sd.check_snd_audio_healthy(cards_text="", controles_no_cabo=0), sd.INFO
        ),
        "audio_ausente_no_cabo": frase(
            sd.check_snd_audio_healthy(cards_text="", controles_no_cabo=2), sd.INFO
        ),
        "audio_em_parte_dos_controles": frase(
            sd.check_snd_audio_healthy(cards_text=uma_placa, controles_no_cabo=2),
            sd.WARN,
        ),
        "cura_da_casa_caida": frase(sd.check_curas_da_casa([cc.Cura(
            "bluetooth", "Bluetooth", cc.CAIU, "O Bluetooth voltou ao da distribuição",
            cc.RODE_O_INSTALADOR)]), sd.WARN),
        "nenhuma_cura_da_casa_se_aplica": frase(sd.check_curas_da_casa([]), sd.INFO),
    }


def test_toda_frase_de_alarme_tem_o_que_fazer(tmp_path, monkeypatch):
    mudas = {nome: msg for nome, msg in cenas(tmp_path, monkeypatch).items() if PREFIXO not in msg}

    assert not mudas


def test_nenhuma_frase_manda_para_o_terminal_quando_ha_botao(tmp_path, monkeypatch):
    culpadas = {
        nome: msg for nome, msg in cenas(tmp_path, monkeypatch).items()
        if COMANDO_QUE_TINHA_BOTAO in msg
    }

    assert not culpadas


def test_a_frase_do_wireplumber_aponta_o_caminho_que_existe(tmp_path, monkeypatch):
    msg = cenas(tmp_path, monkeypatch)["wireplumber_sem_dropin"]

    assert "Aplicar correções" not in msg
    assert sd.gesto_de_atualizar() in msg


def test_a_regua_sabe_recusar():
    assert PREFIXO.strip()

    veneno = "quirk anti-storm AUSENTE do usbcore (storm pode reincidir sob carga)"
    assert PREFIXO not in veneno

    curada = f"o cinto extra não está posto. {PREFIXO}nada, por enquanto."
    assert PREFIXO in curada


def test_todo_ramo_de_alarme_tem_uma_cena(tmp_path, monkeypatch):
    fonte = Path(sd.__file__).read_text(encoding="utf-8")
    ramos = [
        no.lineno
        for no in ast.walk(ast.parse(fonte))
        if isinstance(no, ast.Return)
        and isinstance(no.value, ast.Tuple)
        and no.value.elts
        and isinstance(no.value.elts[0], ast.Name)
        and no.value.elts[0].id in {"WARN", "INFO"}
    ]

    assert len(ramos) == 14
    assert len(cenas(tmp_path, monkeypatch)) == 15


def test_o_storm_doctor_acusa_a_falta_do_quirk_do_cabo_e_aceita_a_presenca():
    for falta in ("", "0bda:8153:k", "054c:0df2:gn", "054c:0ce6:g,054c:0df2:gn"):
        tag, msg = sd.check_quirk(falta)
        assert tag == sd.WARN and "começa a ligar e corta" in msg, (falta, msg)
    for presente in ("054c:0ce6:gn", "0bda:8153:k,054c:0df2:gn,054c:0ce6:gn"):
        assert sd.check_quirk(presente)[0] == sd.OK

    for texto, na_linha in (("", "Ajuste do USB do controle ausente"),
                            ("054c:0ce6:gn", "Ajuste do USB do controle ativo")):
        frase = a09._sem_o_prefixo_da_cura(sd.check_quirk(texto)[1])
        assert a09.frase_curta_do_exame(frase) == na_linha


DE_ANTES = "ponte-velha"


DE_AGORA = "ponte-unica"


NOME_E42 = "Ponte"


DADOS = ("tetos.json", "cert")


def _escrever(pasta, mod_id, versao, **mais):
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "mod.py").write_text("import time\nwhile True:\n    time.sleep(1)\n", encoding="utf-8")
    manifesto = {
        "id": mod_id, "nome": NOME_E42, "versao": versao,
        "api": ">=2,<3", "licenca": "MIT", "tipos": ["processo"],
        "processo": {"executar": ["python3", "mod.py"]},
        "permissoes": [], "opcoes": [
            {"id": "porta", "rotulo": "porta", "tipo": "numero", "padrao": 20010}],
        **mais,
    }
    (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto), encoding="utf-8")
    return pasta


def _a_de_antes(pasta):
    return _escrever(pasta, DE_ANTES, "1.0.0")


def _a_de_agora(pasta):
    return _escrever(pasta, DE_AGORA, "2.0.0", substitui=[DE_ANTES], leva_dados=list(DADOS))


def _dados_de(lg, mod_id):
    pasta = lg.dados / mod_id
    (pasta / "cert").mkdir(parents=True, exist_ok=True)
    (pasta / "tetos.json").write_text('{"a": 0.5}', encoding="utf-8")
    (pasta / "cert" / "chave.pem").write_text("chave", encoding="utf-8")
    (pasta / "so-da-ida.json").write_text("{}", encoding="utf-8")


def _trocar_de_id(lg, fonte):
    instalador.instalar(str(_a_de_antes(fonte)), lugares=lg)
    _dados_de(lg, DE_ANTES)
    opcoes.guardar(instalador.manifesto_instalado(DE_ANTES, lugares=lg), "porta", 21000, lg)
    instalador.instalar(str(_a_de_agora(fonte)), lugares=lg)


def test_a_frase_nomeia_pelo_id_quando_o_nome_e_igual(lg, tmp_path):
    instalador.instalar(str(_a_de_agora(tmp_path / "um")), lugares=lg)
    with pytest.raises(InstalacaoRecusadaError) as recusa:
        instalador.instalar(str(_a_de_antes(tmp_path / "outro" / "lugar")), lugares=lg)
    assert recusa.value.frase == (
        f"«{DE_ANTES}» está substituída por «{DE_AGORA}», que já está instalada.")


def test_a_versao_de_outro_endereco_segue_recusada_e_a_substituta_fica(lg, tmp_path):
    instalador.instalar(str(_a_de_agora(tmp_path / "um")), lugares=lg)
    antes = instalador.ler_registro(lg.registro)[DE_AGORA].model_dump()
    with pytest.raises(InstalacaoRecusadaError):
        instalador.instalar(str(_a_de_antes(tmp_path / "um-irmao")), lugares=lg)
    registro = instalador.ler_registro(lg.registro)
    assert set(registro) == {DE_AGORA}
    assert registro[DE_AGORA].model_dump() == antes
    assert not (lg.codigo / DE_ANTES).exists()


def test_voltar_para_a_versao_de_antes_passa_e_leva_os_dados_de_volta(lg, tmp_path):
    fonte = tmp_path / "fonte"
    _trocar_de_id(lg, fonte)
    assert set(instalador.ler_registro(lg.registro)) == {DE_AGORA}
    (lg.dados / DE_AGORA / "novo-so-da-volta.json").write_text("{}", encoding="utf-8")
    feito = instalador.instalar(str(_a_de_antes(fonte)), lugares=lg)
    assert feito.entrada.id == DE_ANTES and feito.entrada.versao == "1.0.0"
    registro = instalador.ler_registro(lg.registro)
    assert set(registro) == {DE_ANTES}
    assert not (lg.codigo / DE_AGORA).exists() and not (lg.dados / DE_AGORA).exists()
    assert (lg.dados / DE_ANTES / "tetos.json").read_text(encoding="utf-8") == '{"a": 0.5}'
    assert (lg.dados / DE_ANTES / "cert" / "chave.pem").read_text(encoding="utf-8") == "chave"
    assert not (lg.dados / DE_ANTES / "novo-so-da-volta.json").exists()


def test_ir_e_voltar_deixa_os_dados_como_estavam(lg, tmp_path):
    fonte = tmp_path / "fonte"
    _trocar_de_id(lg, fonte)
    instalador.instalar(str(_a_de_antes(fonte)), lugares=lg)
    instalador.instalar(str(_a_de_agora(fonte)), lugares=lg)
    assert set(instalador.ler_registro(lg.registro)) == {DE_AGORA}
    assert (lg.dados / DE_AGORA / "tetos.json").read_text(encoding="utf-8") == '{"a": 0.5}'
    assert (lg.dados / DE_AGORA / "cert" / "chave.pem").is_file()


def test_a_volta_leva_as_escolhas_que_a_antiga_aceita(lg, tmp_path):
    fonte = tmp_path / "fonte"
    _trocar_de_id(lg, fonte)
    opcoes.guardar(instalador.manifesto_instalado(DE_AGORA, lugares=lg), "porta", 22000, lg)
    instalador.instalar(str(_a_de_antes(fonte)), lugares=lg)
    manifesto = instalador.manifesto_instalado(DE_ANTES, lugares=lg)
    assert opcoes.ler(manifesto, lg)["porta"] == 22000


@pytest.fixture
def no_xdg(lg, monkeypatch):
    monkeypatch.setattr(Lugares, "do_xdg", classmethod(lambda cls: lg))
    return lg


@pytest.fixture
def a07_e42(no_xdg, monkeypatch):
    sys.path.insert(0, str(INTERFACE))

    monkeypatch.setattr(a07_lancadores.VIGIA, "_disparar", lambda: None)
    a07_lancadores.REGISTRO.esquecer()
    a07_lancadores._MEXIDA.limpar()
    yield a07_lancadores
    a07_lancadores.REGISTRO.esquecer()
    a07_lancadores._MEXIDA.limpar()


def test_a_frase_de_quem_saiu_cita_pelo_id_quando_o_nome_e_igual():
    assert cmd_mod.frase_das_substituidas([DE_ANTES], {DE_ANTES: NOME_E42}, NOME_E42) == (
        f"Saiu a «{DE_ANTES}».")
    assert cmd_mod.frase_das_substituidas([DE_ANTES], {DE_ANTES: "Ponte velha"}, NOME_E42) == (
        "Saiu a «Ponte velha».")


def test_a_aba_diz_o_id_de_quem_saiu_ao_atualizar_com_troca_de_id(a07_e42, lg, tmp_path):
    fonte = tmp_path / "fonte"
    instalador.instalar(str(_a_de_antes(fonte)), lugares=lg)
    _a_de_agora(fonte)
    recado = a07_e42._mexer_na_modificacao(DE_ANTES, "atualizar")
    assert recado == f"{NOME_E42} atualizada para a versão 2.0.0. Saiu a {DE_ANTES}."
    assert set(instalador.ler_registro(lg.registro)) == {DE_AGORA}


def test_a_aba_diz_o_id_de_quem_saiu_ao_instalar_com_troca_de_id(a07_e42, lg, tmp_path):
    fonte = tmp_path / "fonte"
    _trocar_de_id(lg, fonte)
    recado = a07_e42._instalar_a_modificacao(str(_a_de_antes(fonte)))
    assert recado == f"{NOME_E42} instalada. Saiu a {DE_AGORA}. Ligue-a na chave quando quiser."


def test_a_linha_de_comando_diz_o_id_de_quem_saiu_ao_atualizar(no_xdg, tmp_path):
    fonte = tmp_path / "fonte"
    instalador.instalar(str(_a_de_antes(fonte)), lugares=no_xdg)
    _a_de_agora(fonte)
    saiu = CliRunner().invoke(cmd_mod.app, ["atualizar", DE_ANTES])
    assert saiu.exit_code == 0, saiu.output
    assert f"Saiu a «{DE_ANTES}»." in saiu.output


def _publicar_e42(repo, escrever, tag):
    from tests.unit.apoio_as_modificacoes_rodam_fora_do_daemon import _git

    escrever(repo)
    if not (repo / ".git").exists():
        _git(repo, "init", "-q", "-b", "principal")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", tag)
    _git(repo, "tag", tag)


def test_pelo_git_a_tag_de_antes_do_mesmo_endereco_volta_e_a_de_outro_segue_recusada(
        lg, tmp_path):
    repo, irmao = tmp_path / "remoto" / "ponte", tmp_path / "outro" / "ponte"
    _publicar_e42(repo, _a_de_antes, "v1")
    _publicar_e42(irmao, _a_de_antes, "v1")
    instalador.instalar(f"file://{repo}", lugares=lg)
    _dados_de(lg, DE_ANTES)
    _publicar_e42(repo, _a_de_agora, "v2")
    instalador.atualizar(DE_ANTES, lugares=lg)
    assert set(instalador.ler_registro(lg.registro)) == {DE_AGORA}
    with pytest.raises(InstalacaoRecusadaError) as recusa:
        instalador.instalar(f"file://{irmao}", ref="v1", lugares=lg)
    assert recusa.value.frase == (
        f"«{DE_ANTES}» está substituída por «{DE_AGORA}», que já está instalada.")
    feito = instalador.instalar(f"file://{repo}/", ref="v1", lugares=lg)
    assert feito.entrada.id == DE_ANTES and feito.substituidas == [DE_AGORA]
    assert set(instalador.ler_registro(lg.registro)) == {DE_ANTES}
    assert (lg.dados / DE_ANTES / "tetos.json").read_text(encoding="utf-8") == '{"a": 0.5}'


def test_a_pasta_que_so_difere_na_caixa_nao_e_a_mesma(lg, tmp_path):
    instalador.instalar(str(_a_de_agora(tmp_path / "Fonte")), lugares=lg)
    with pytest.raises(InstalacaoRecusadaError):
        instalador.instalar(str(_a_de_antes(tmp_path / "fonte")), lugares=lg)
    assert set(instalador.ler_registro(lg.registro)) == {DE_AGORA}


def test_a_espera_da_troca_de_id_cita_pelo_id_a_que_vai_sair(lg, tmp_path):
    instalador.instalar(str(_a_de_antes(tmp_path / "fonte")), lugares=lg)
    nova = ler_manifesto(_a_de_agora(tmp_path / "nova"))
    registro = instalador.ler_registro(lg.registro)
    assert instalador._quem_toma_o_lugar(registro, nova, [DE_ANTES]) == (
        f"A versão 2.0.0 toma o lugar de «{DE_ANTES}».")


_SEMENTE = 20261107


_SORTEIOS = 4000


_PEQUENO = 2 * 1024


_GRANDE = tema.TAMANHO_MAXIMO


_TETO_DA_RAZAO = 24.0


_MEDIDAS = 9


_COMENTARIO_VELHO = re.compile(r"/\*.*?\*/", re.S)


_IMPORTANT_VELHO = re.compile(r"\s*!\s*important\s*$", re.I)


_VIRGULA_VELHA = re.compile(r",(?![^()]*\))")


_PARADA_VELHA = re.compile(r"(.+?)(?:\s+\d{1,3}%)?")


_FAMILIAS: dict[str, Callable[[int], str]] = {
    "comentario": lambda n: "/* " * (n // 3),
    "virgulas": lambda n: ":root{--logo-fundo:radial-gradient(" + "a," * (n // 2 - 30) + ")}",
    "parada": lambda n: (":root{--logo-fundo:radial-gradient(circle, #fff" + " " * (n - 80)
                         + "x, #000 1%)}"),
    "important": lambda n: ":root{--fg:rgb(" + " " * (n - 30) + ")}",
}


def _sorteado(gerador, pedacos):
    return "".join(gerador.choice(pedacos) for _ in range(gerador.randint(0, 12)))


def _tempo(texto):
    casa, apelidos = {"--app-bg": "#000000"}, {"--x": "--y"}
    melhor = float("inf")
    for _ in range(_MEDIDAS):
        comeco = time.thread_time()
        with pytest.raises(tema.TemaRecusadoError):
            tema.validar(texto, casa=casa, apelidos=apelidos)
        melhor = min(melhor, time.thread_time() - comeco)
    return melhor


@pytest.mark.parametrize("familia", sorted(_FAMILIAS))
def test_o_tempo_cresce_junto_com_a_entrada(familia):
    pequena, grande = _FAMILIAS[familia](_PEQUENO), _FAMILIAS[familia](_GRANDE)
    assert len(grande.encode("utf-8")) <= tema.TAMANHO_MAXIMO
    assert len(grande) >= 7 * len(pequena)
    razao = _tempo(grande) / _tempo(pequena)
    assert razao < _TETO_DA_RAZAO


def _fundo_velho(valor):
    texto = valor.strip().lower()
    if texto == "none" or tema.cor(texto) is not None:
        return True
    m = tema._GRADIENTE.fullmatch(texto)
    if m is None:
        return False
    partes = [p.strip() for p in _VIRGULA_VELHA.split(m.group(1))]
    primeira = _PARADA_VELHA.fullmatch(partes[0])
    if primeira is None or tema.cor(primeira.group(1)) is None:
        if not partes[0] or not tema._FORMA.fullmatch(partes[0]):
            return False
        partes = partes[1:]
    paradas = [_PARADA_VELHA.fullmatch(p) for p in partes]
    return len(paradas) >= 2 and all(p is not None and tema.cor(p.group(1)) is not None
                                     for p in paradas)


def test_diz_o_mesmo_que_a_regex_velha_no_comentario():
    gerador = random.Random(_SEMENTE)
    pedacos = ("/*", "*/", "/", "*", " ", "\n", "a", "/*/", "**")
    for _ in range(_SORTEIOS):
        texto = _sorteado(gerador, pedacos)
        assert tema._sem_comentario(texto) == _COMENTARIO_VELHO.sub("", texto), repr(texto)


def test_diz_o_mesmo_que_a_regex_velha_no_important():
    gerador = random.Random(_SEMENTE)
    pedacos = ("!", " ", "\n", "\t", "important", "IMPORTANT", "Important", "#fff", "x")
    for _ in range(_SORTEIOS):
        texto = _sorteado(gerador, pedacos).strip()
        assert tema._sem_important(texto) == _IMPORTANT_VELHO.sub("", texto), repr(texto)


def test_diz_o_mesmo_que_a_regex_velha_nas_virgulas():
    gerador = random.Random(_SEMENTE)
    pedacos = (",", "(", ")", " ", "a", "rgb(1,2,3)")
    for _ in range(_SORTEIOS):
        texto = _sorteado(gerador, pedacos)
        assert tema._virgulas_de_fora(texto) == _VIRGULA_VELHA.split(texto), repr(texto)


def _gradiente_sorteado(gerador):
    paradas = [
        gerador.choice(("#fff", "#000000", "rgb(1,2,3)", "rgba(1,2,3,0.5)", "x", ""))
        + gerador.choice(("", " ", "  ", "\n", "\t "))
        + gerador.choice(("", "1%", "50%", "100%", "1000%", "%"))
        for _ in range(gerador.randint(1, 4))
    ]
    forma = gerador.choice(("", "circle, ", "ellipse at 50% 50%, ", "at 1% 2%, ", "x, "))
    return f"radial-gradient({forma}{gerador.choice((', ', ',')).join(paradas)})"


def test_diz_o_mesmo_que_a_regex_velha_no_fundo_da_logo():
    gerador = random.Random(_SEMENTE)
    pedacos = ("#fff", "rgb(1,2,3)", ",", " ", "\n", "1%", "100%", "circle", "x", "none")
    respostas = set()
    for _ in range(_SORTEIOS):
        valor = _gradiente_sorteado(gerador)
        assert tema.fundo_da_logo(valor) is _fundo_velho(valor), repr(valor)
        respostas.add(_fundo_velho(valor))
        cru = _sorteado(gerador, pedacos)
        assert tema.fundo_da_logo(cru) is _fundo_velho(cru), repr(cru)
    assert respostas == {True, False}


@pytest.mark.parametrize(("folha", "esperada"), [
    ("/* a */:root{--fg:#fff}/* b */", ":root{--fg:#fff}"),
    (":root{/* /* */--fg:#fff}", ":root{--fg:#fff}"),
    ("/*/:root{--fg:#fff}*/", ""),
    ("/* sem fim :root{--fg:#fff}", "/* sem fim :root{--fg:#fff}"),
])
def test_o_comentario_de_sempre(folha, esperada):
    assert tema._sem_comentario(folha) == esperada


def test_o_que_mudou_de_proposito():
    em_duas_linhas = "radial-gradient(rgb(1,\n2,3), #000000)"
    assert tema.fundo_da_logo("rgb(1,\n2,3)")
    assert tema.fundo_da_logo(em_duas_linhas) and not _fundo_velho(em_duas_linhas)
    sem_ponto = "#fff !\u0131mportant"
    assert tema._sem_important(sem_ponto) == sem_ponto
    assert _IMPORTANT_VELHO.sub("", sem_ponto) == "#fff"


def test_o_tema_com_tudo_ainda_passa():
    folha = (":root{\n /* o fundo */ --app-bg:#101018 ! IMPORTANT ;\n"
             "--logo-fundo:radial-gradient(circle at 50% 50%, rgba(255,255,255,0.2) 0%,"
             " #000000  100%) !important}")
    aceito = tema.validar(folha)
    assert aceito.tokens["--app-bg"] == "#101018"
    assert aceito.tokens["--logo-fundo"].startswith("radial-gradient(")




_instalar_ligada_e44, _publicar_e44 = _instalar_ligada, _publicar


_DO_FUTURO = {"hefesto": "99.0", "campo_do_futuro": {"x": 1}}


_FRASE_DO_FUTURO = "«Exemplo» pede o Hefesto 99.0 ou mais novo."


@pytest.fixture
def clones(monkeypatch):
    contados = []
    verdadeiro = instalador._clonar

    def contando(endereco, ref, destino):
        contados.append(endereco)
        return verdadeiro(endereco, ref, destino)

    monkeypatch.setattr(instalador, "_clonar", contando)
    return contados


def test_a_recusa_do_manifesto_grava_o_commit_e_o_motivo(lar_e1, remoto, clones):
    _instalar_ligada_e44(lar_e1, remoto)
    antes = len(clones)
    ruim = _publicar_e44(remoto, "0.2.0", **_DO_FUTURO)
    with pytest.raises(InstalacaoRecusadaError) as recusa:
        atualizar("exemplo", lugares=lar_e1, sozinha=True)
    assert recusa.value.frase == _FRASE_DO_FUTURO
    entrada = ler_registro(lar_e1.registro)["exemplo"]
    assert (entrada.commit_esperando, entrada.versao_esperando) == (ruim, "0.2.0")
    assert entrada.motivo_da_espera == "A 0.2.0 pede o Hefesto 99.0 ou mais novo."
    assert entrada.versao == "0.1.0" and entrada.ligada
    assert commit_novo(entrada, lugares=lar_e1) is None
    assert len(clones) - antes == 1


def test_tres_voltas_do_supervisor_clonam_uma_vez(lar_e1, remoto, clones):
    _instalar_ligada_e44(lar_e1, remoto, intervalo_da_atualizacao_s=0.0)
    antes = len(clones)
    _publicar_e44(remoto, "0.2.0", **_DO_FUTURO)
    sup = _supervisor_rapido(lar_e1)

    async def corrida():
        for _ in range(3):
            entrada = ler_registro(lar_e1.registro)["exemplo"]
            assert await sup.atualizar_sozinha(entrada) is False

    asyncio.run(corrida())
    assert len(clones) - antes == 1


def test_um_commit_mais_novo_volta_a_ser_tentado(lar_e1, remoto, clones):
    _instalar_ligada_e44(lar_e1, remoto, intervalo_da_atualizacao_s=0.0)
    _publicar_e44(remoto, "0.2.0", **_DO_FUTURO)
    sup = _supervisor_rapido(lar_e1)

    async def corrida():
        assert await sup.atualizar_sozinha(ler_registro(lar_e1.registro)["exemplo"]) is False
        boa = _publicar_e44(remoto, "0.3.0")
        entrada = ler_registro(lar_e1.registro)["exemplo"]
        assert commit_novo(entrada, lugares=lar_e1) == boa
        return await sup.atualizar_sozinha(entrada)

    assert asyncio.run(corrida()) is True
    entrada = ler_registro(lar_e1.registro)["exemplo"]
    assert entrada.versao == "0.3.0" and entrada.versao_esperando == ""
    assert entrada.commit_esperando == "" and entrada.motivo_da_espera == ""


def test_o_hefesto_novo_volta_a_tentar_a_versao_recusada(lar_e1, remoto, monkeypatch):
    _instalar_ligada_e44(lar_e1, remoto, intervalo_da_atualizacao_s=0.0)
    ruim = _publicar_e44(remoto, "0.2.0", hefesto="99.0")
    sup = _supervisor_rapido(lar_e1)

    async def volta():
        return await sup.atualizar_sozinha(ler_registro(lar_e1.registro)["exemplo"])

    assert asyncio.run(volta()) is False
    entrada = ler_registro(lar_e1.registro)["exemplo"]
    assert entrada.hefesto_da_recusa == hefesto_dualsense4unix.__version__
    assert commit_novo(entrada, lugares=lar_e1) is None
    monkeypatch.setattr(hefesto_dualsense4unix, "__version__", "99.0")
    assert commit_novo(entrada, lugares=lar_e1) == ruim
    assert asyncio.run(volta()) is True
    entrada = ler_registro(lar_e1.registro)["exemplo"]
    assert (entrada.versao, entrada.commit_esperando, entrada.hefesto_da_recusa) == (
        "0.2.0", "", "")


def test_a_recusa_do_manifesto_volta_no_intervalo_e_a_falta_de_rede_na_espera_curta(
    lar_e1, remoto, monkeypatch
):
    _instalar_ligada_e44(lar_e1, remoto, intervalo_da_atualizacao_s=6 * 3600.0)
    _publicar_e44(remoto, "0.2.0", **_DO_FUTURO)
    sup = _supervisor_rapido(lar_e1)
    sup.espera_depois_da_falha_s = 600.0

    async def volta():
        agora = time.monotonic()
        await sup.atualizar_sozinha(ler_registro(lar_e1.registro)["exemplo"])
        return sup._proxima_conferencia["exemplo"] - agora

    assert asyncio.run(volta()) > 6 * 3600.0 - 5.0

    monkeypatch.setattr(
        instalador, "perguntar_ao_remoto",
        lambda endereco, ref: instalador.RespostaDoRemoto(None, motivo="sem rede"))
    assert 590.0 < asyncio.run(volta()) <= 600.0 + 5.0


def test_a_recusa_do_lancador_da_versao_nova_tambem_fica_marcada(lar_e1, remoto, clones):
    _instalar_ligada_e44(lar_e1, remoto)
    ruim = _publicar_e44(remoto, "0.2.0", tipos=["processo", "lancador"])
    with pytest.raises(InstalacaoRecusadaError):
        atualizar("exemplo", lugares=lar_e1, sozinha=True)
    entrada = ler_registro(lar_e1.registro)["exemplo"]
    assert entrada.commit_esperando == ruim and "lancador" in entrada.motivo_da_espera
    assert commit_novo(entrada, lugares=lar_e1) is None


def test_o_atualizar_da_pessoa_tambem_marca(lar_e1, remoto, clones):
    _instalar_ligada_e44(lar_e1, remoto)
    ruim = _publicar_e44(remoto, "0.2.0", **_DO_FUTURO)
    with pytest.raises(InstalacaoRecusadaError) as recusa:
        atualizar("exemplo", lugares=lar_e1)
    assert recusa.value.frase == _FRASE_DO_FUTURO
    assert ler_registro(lar_e1.registro)["exemplo"].commit_esperando == ruim


def _manifesto_cru(**mais):
    base = {"id": "exemplo", "nome": "Exemplo", "versao": "2.0",
            "licenca": "MIT", "tipos": ["processo"],
            "processo": {"executar": ["python3", "mod.py"]}}
    return {**base, **mais}


def test_a_porta_acima_com_campo_novo_recusa_falando_da_porta(tmp_path):
    (tmp_path / "hefesto-mod.json").write_text(json.dumps(
        _manifesto_cru(api=">=3", campo_do_futuro={"x": 1})), encoding="utf-8")
    with pytest.raises(ManifestoRecusadoError) as recusa:
        ler_manifesto(tmp_path)
    assert recusa.value.frase == (
        f"«Exemplo» pede a porta >=3, e este Hefesto fala a {API_DAS_MODIFICACOES}.")
    assert recusa.value.versao == "2.0"


def test_a_porta_ilegivel_ou_dentro_da_faixa_deixa_o_esquema_falar(tmp_path):
    for api, mais in ((">=1,<3", {"campo_do_futuro": 1}), ("abc", {})):
        (tmp_path / "hefesto-mod.json").write_text(
            json.dumps(_manifesto_cru(api=api, **mais)), encoding="utf-8")
        with pytest.raises(ManifestoRecusadoError) as recusa:
            ler_manifesto(tmp_path)
        assert "pede a porta" not in recusa.value.frase


@pytest.mark.parametrize("faixa", [">=" + "9" * 5000, ">=" + chr(0x0663), "==" + chr(0xFF11)])
def test_a_faixa_torta_da_porta_nao_derruba_a_leitura(faixa):
    from hefesto_dualsense4unix.mods import manifesto

    assert manifesto._CLAUSULA_DA_FAIXA.match(faixa) is None
    manifesto._recusar_a_porta_nova({"api": faixa})


BAIXAR_DE_VERDADE = vitrine.baixar_da_internet


RAIZ_E45 = pathlib.Path(__file__).resolve().parents[2]


INTERFACE_E45 = RAIZ_E45 / "src" / "hefesto_dualsense4unix" / "interface"


IDENT = b"\x01\x02\x03\x04\x05\x06\x07\x08"


DATA = "vitrine 2026-11-29T12:00:00Z"


DEPOIS = "vitrine 2026-11-30T12:00:00Z"


ANTES = "vitrine 2026-11-28T12:00:00Z"


def comprimir(ponto):
    p = minisign._P
    inverso = pow(ponto[2], p - 2, p)
    x, y = ponto[0] * inverso % p, ponto[1] * inverso % p
    return int.to_bytes(y | ((x & 1) << 255), 32, "little")


def _segredo(semente):
    resumo = hashlib.sha512(semente).digest()
    a = int.from_bytes(resumo[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    return a, resumo[32:]


def _publica(semente):
    a, _ = _segredo(semente)
    return comprimir(minisign.vezes(a, minisign.BASE))


def _assinar_ed25519(semente, mensagem):
    a, prefixo = _segredo(semente)
    publica = comprimir(minisign.vezes(a, minisign.BASE))
    r = minisign.resumo(prefixo, mensagem) % minisign.ORDEM
    rr = comprimir(minisign.vezes(r, minisign.BASE))
    s = (r + minisign.resumo(rr, publica, mensagem) * a) % minisign.ORDEM
    return rr + int.to_bytes(s, 32, "little")


def chave_publica(semente):
    return base64.b64encode(b"Ed" + IDENT + _publica(semente)).decode("ascii")


def assinar(semente, mensagem, confianca=DATA):
    assinatura = _assinar_ed25519(semente, hashlib.blake2b(mensagem, digest_size=64).digest())
    global_ = _assinar_ed25519(semente, assinatura + confianca.encode())
    return (f"untrusted comment: catalogo de mentira\n"
            f"{base64.b64encode(b'ED' + IDENT + assinatura).decode('ascii')}\n"
            f"trusted comment: {confianca}\n"
            f"{base64.b64encode(global_).decode('ascii')}\n").encode()


SEMENTE = bytes(range(32))


OUTRA_E45 = bytes(range(1, 33))


CHAVE_E45 = chave_publica(SEMENTE)


def _entrada_e45(mod_id="imersao", **mais):
    return {"id": mod_id, "nome": "Modo imersão", "versao": "0.5.6",
            "endereco": f"https://github.com/Hefesto-Team/hefesto-mod-{mod_id}",
            "toca": "vibração, gatilhos e luz", "icone": "pulso", "cor": "pink",
            "origem": "oficial", **mais}


def _catalogo(*entradas):
    corpo = {"formato": 1, "extensoes": list(entradas or [_entrada_e45()])}
    return json.dumps(corpo).encode()


class Rede:
    def __init__(self, bruto, minisig):
        self.arquivos = {vitrine.ENDERECO + vitrine.ARQUIVO_DO_CATALOGO: bruto,
                         vitrine.ENDERECO + vitrine.ARQUIVO_DA_ASSINATURA: minisig}
        self.pedidos: list[str] = []
        self.cai = False

    def __call__(self, endereco, teto):
        self.pedidos.append(endereco)
        if self.cai:
            raise OSError("sem rede")
        return self.arquivos[endereco]


def _rede(*entradas, semente=SEMENTE, confianca=DATA):
    bruto = _catalogo(*entradas)
    return Rede(bruto, assinar(semente, bruto, confianca))


def test_a_assinatura_que_fecha_devolve_a_confianca_e_a_que_nao_fecha_recusa():
    bruto = _catalogo()
    minisig = assinar(SEMENTE, bruto)
    assert minisign.conferir_minisign(bruto, minisig, CHAVE_E45) == DATA
    with pytest.raises(AssinaturaRecusadaError, match="não fecha com o arquivo"):
        minisign.conferir_minisign(bruto, assinar(OUTRA_E45, bruto), CHAVE_E45)
    de_outra_identidade = base64.b64encode(b"Ed" + b"\x09" * 8 + _publica(SEMENTE)).decode()
    with pytest.raises(AssinaturaRecusadaError, match="outra chave"):
        minisign.conferir_minisign(bruto, minisig, de_outra_identidade)
    with pytest.raises(AssinaturaRecusadaError, match="não fecha com o arquivo"):
        minisign.conferir_minisign(bruto + b" ", minisig, CHAVE_E45)
    trocada = minisig.replace(DATA.encode(), DEPOIS.encode())
    with pytest.raises(AssinaturaRecusadaError, match="comentário de confiança"):
        minisign.conferir_minisign(bruto, trocada, CHAVE_E45)
    with pytest.raises(AssinaturaRecusadaError, match="formato"):
        minisign.conferir_minisign(bruto, b"lixo", CHAVE_E45)


RFC_8032 = (
    ("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a", "",
     "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e3970"
     "1cf9b46bd25bf5f0595bbe24655141438e7a100b"),
    ("3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c", "72",
     "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613"
     "d0f11d8c387b2eaeb4302aeeb00d291612bb0c00"),
)


CHAVE_DE_FORA = "RWQRIjNEVWZ3iNdamAGCsQq31Uv+08lkBzoO4XLz2qYjJa8CGmj3B1Ea"


CORPO_DE_FORA = (
    '{"formato": 1, "extensoes": [{"id": "imersao", "nome": "Modo imersão", "versao": '
    '"0.5.6", "endereco": "https://github.com/Hefesto-Team/hefesto-mod-imersao", "toca": '
    '"vibração, gatilhos e luz", "icone": "pulso", "cor": "pink", "origem": '
    '"oficial"}]}').encode()


ASSINATURA_DE_FORA = (
    b"untrusted comment: assinatura feita fora do produto\n"
    b"RUQRIjNEVWZ3iFTNIH0PKRx32xCkOqiHbCbEqtC6RiaL99MuCHY09Xx+tET0KqhodzpjV6Uv209XA4Qa49wqUDs36PRx"
    b"PON2SA4=\n"
    b"trusted comment: vitrine 2026-11-29T12:00:00Z\n"
    b"0U+V9ENeZyAwV1kStvLdJmMFJHpwX8UD6iWjScqh7oeyVTI0nt+Ud3Vb1FWeezCxoX2JfVEa+XCP09tBtGknDA==\n"
)


def test_a_conferencia_fecha_com_assinatura_feita_fora_do_produto():
    for publica, mensagem, assinatura in RFC_8032:
        assert minisign.conferir_ed25519(bytes.fromhex(publica), bytes.fromhex(mensagem),
                                         bytes.fromhex(assinatura))
        torta = bytearray(bytes.fromhex(assinatura))
        torta[5] ^= 1
        assert not minisign.conferir_ed25519(bytes.fromhex(publica), bytes.fromhex(mensagem),
                                             bytes(torta))
    catalogo = vitrine.ler_o_catalogo(CORPO_DE_FORA, ASSINATURA_DE_FORA, CHAVE_DE_FORA)
    assert [e.id for e in catalogo.entradas] == ["imersao"]
    with pytest.raises(AssinaturaRecusadaError, match="não fecha com o arquivo"):
        vitrine.ler_o_catalogo(CORPO_DE_FORA.replace(b"0.5.6", b"0.5.7"), ASSINATURA_DE_FORA,
                               CHAVE_DE_FORA)


def test_o_catalogo_assinado_lista_so_as_entradas_inteiras():
    bruto = _catalogo(
        _entrada_e45("imersao"),
        _entrada_e45("tema", nome="Tema", icone="paleta", cor="purple", origem="comunidade"),
        _entrada_e45("imersao", nome="Repetida"),
        _entrada_e45("torta", endereco="http://github.com/x/y"),
        _entrada_e45("estranha", icone="<script>"),
        _entrada_e45("Maiuscula"),
        {"id": "sem-o-resto"},
    )
    catalogo = vitrine.ler_o_catalogo(bruto, assinar(SEMENTE, bruto), CHAVE_E45)
    assert [e.id for e in catalogo.entradas] == ["imersao", "tema"]
    assert catalogo.entradas[0].nome == "Modo imersão"
    assert catalogo.data.isoformat() == "2026-11-29T12:00:00+00:00"


def test_o_catalogo_sem_a_data_assinada_ou_fora_da_forma_recusa():
    bruto = _catalogo()
    with pytest.raises(AssinaturaRecusadaError, match="data da assinatura"):
        vitrine.ler_o_catalogo(bruto, assinar(SEMENTE, bruto, "indice 2026-11-29T12:00:00Z"), CHAVE_E45)
    torto = json.dumps({"formato": 2, "extensoes": []}).encode()
    with pytest.raises(AssinaturaRecusadaError, match="formato"):
        vitrine.ler_o_catalogo(torto, assinar(SEMENTE, torto), CHAVE_E45)


def test_atualizar_guarda_o_que_fecha_e_a_vitrine_lista(tmp_path):
    rede = _rede()
    v = vitrine.Vitrine(tmp_path / "vitrine", baixar=rede, chave_publica=CHAVE_E45)
    assert v.entradas() == ()
    v.atualizar()
    assert [e.id for e in v.entradas()] == ["imersao"]
    assert v.entrada("imersao") is not None and v.entrada("outra") is None
    assert (tmp_path / "vitrine" / vitrine.ARQUIVO_DA_ASSINATURA).is_file()


def test_a_assinatura_errada_recusa_e_nada_se_guarda(tmp_path):
    v = vitrine.Vitrine(tmp_path / "vitrine", baixar=_rede(semente=OUTRA_E45), chave_publica=CHAVE_E45)
    with pytest.raises(AssinaturaRecusadaError):
        v.atualizar()
    assert v.entradas() == ()
    assert not (tmp_path / "vitrine").exists() or not any((tmp_path / "vitrine").iterdir())


def test_a_assinatura_errada_nao_tira_o_que_estava_guardado(tmp_path):
    pasta = tmp_path / "vitrine"
    vitrine.Vitrine(pasta, baixar=_rede(), chave_publica=CHAVE_E45).atualizar()
    v = vitrine.Vitrine(pasta, baixar=_rede(_entrada_e45("falso"), semente=OUTRA_E45),
                        chave_publica=CHAVE_E45)
    with pytest.raises(AssinaturaRecusadaError):
        v.atualizar()
    assert [e.id for e in v.entradas()] == ["imersao"]


def test_o_catalogo_mais_velho_que_o_guardado_recusa(tmp_path):
    pasta = tmp_path / "vitrine"
    vitrine.Vitrine(pasta, baixar=_rede(confianca=DATA), chave_publica=CHAVE_E45).atualizar()
    v = vitrine.Vitrine(pasta, baixar=_rede(_entrada_e45("velho"), confianca=ANTES),
                        chave_publica=CHAVE_E45)
    with pytest.raises(AssinaturaRecusadaError, match="mais velho"):
        v.atualizar()
    assert [e.id for e in v.entradas()] == ["imersao"]
    vitrine.Vitrine(pasta, baixar=_rede(_entrada_e45("novo"), confianca=DEPOIS),
                    chave_publica=CHAVE_E45).atualizar()
    assert [e.id for e in v.entradas()] == ["novo"]


def test_o_arquivo_guardado_trocado_a_mao_deixa_de_listar(tmp_path):
    pasta = tmp_path / "vitrine"
    v = vitrine.Vitrine(pasta, baixar=_rede(), chave_publica=CHAVE_E45)
    v.atualizar()
    assert v.entradas()
    (pasta / vitrine.ARQUIVO_DO_CATALOGO).write_bytes(_catalogo(_entrada_e45("plantada")))
    assert v.entradas() == ()


def test_a_lista_tira_o_que_ja_esta_instalado(tmp_path):
    v = vitrine.Vitrine(tmp_path / "v", baixar=_rede(_entrada_e45("a"), _entrada_e45("b")),
                        chave_publica=CHAVE_E45)
    v.atualizar()
    assert [e.id for e in v.para_instalar({"a"})] == ["b"]
    assert v.para_instalar({"a", "b"}) == ()


def test_a_busca_e_uma_por_vez_e_o_prazo_segue_o_resultado(tmp_path):
    relogio = [1000.0]
    rede = _rede()
    v = vitrine.Vitrine(tmp_path / "v", baixar=rede, chave_publica=CHAVE_E45, agora=lambda: relogio[0])
    assert v.pedir_a_busca() is True
    v.esperar_a_busca()
    assert len(rede.pedidos) == 2 and v.entradas()
    assert v.pedir_a_busca() is False
    relogio[0] += vitrine.UM_DIA_S - 1
    assert v.pedir_a_busca() is False
    relogio[0] += 2
    rede.cai = True
    assert v.pedir_a_busca() is True
    v.esperar_a_busca()
    assert [e.id for e in v.entradas()] == ["imersao"]
    relogio[0] += vitrine.UMA_HORA_S - 1
    assert v.pedir_a_busca() is False
    relogio[0] += 2
    assert v.pedir_a_busca() is True
    v.esperar_a_busca()


def test_com_a_busca_em_curso_o_tique_seguinte_nao_abre_outra(tmp_path):
    rede = _rede()
    solta = threading.Event()

    def lenta(endereco, teto):
        solta.wait(10)
        return rede(endereco, teto)

    v = vitrine.Vitrine(tmp_path / "v", baixar=lenta, chave_publica=CHAVE_E45, agora=lambda: 1000.0)
    try:
        assert v.pedir_a_busca() is True
        assert [v.pedir_a_busca() for _ in range(3)] == [False] * 3
    finally:
        solta.set()
        v.esperar_a_busca()
    assert len(rede.pedidos) == 2


def test_a_busca_de_verdade_so_vai_ao_repositorio_da_vitrine():
    with pytest.raises(ValueError, match="repositório da vitrine"):
        BAIXAR_DE_VERDADE("https://example.org/vitrine.json", 10)


def test_o_cartao_diz_o_que_e_e_escapa_o_que_o_catalogo_escreveu():
    sys.path.insert(0, str(INTERFACE_E45))
    import desenho_da_experimental as exp

    v = exp.Vitrinado("a-b", 'Tema <b>"x"</b>', "0.1", "as cores & a luz", "paleta", "purple",
                      "Comunidade")
    html = exp.vitrinado_html(v)
    assert "<b>" not in html and "&lt;b&gt;" in html and "&amp;" in html
    assert f'data-gesto="{exp.GESTO_DA_VITRINE}" data-v="a-b"' in html
    assert "Assinada pela equipe do Hefesto" not in html
    assert exp.DICA_DO_SELO_DA_VITRINE in exp.vitrinado_html(exp.VITRINE[0])
    assert exp.vitrine_html(()) == ""
    assert exp.conta_da_vitrine(1) == "1 para instalar"


def test_a_vitrine_abre_numa_janela_do_topo_das_extensoes_e_o_botao_some_vazio():
    sys.path.insert(0, str(INTERFACE_E45))
    import desenho_da_experimental as exp

    miolo = exp.miolo()
    a, c = (miolo.index(f">{x}</label>") for x in ("Extensões", "Lançadores"))
    assert f">{exp.ROTULO_DA_VITRINE}</label>" not in miolo
    botao = miolo.index('<a class="btn vit-abre" href="#vitrine"')
    corpo_das_extensoes = miolo.index('<div class="quadro-corpo">', a)
    assert a < botao < corpo_das_extensoes < c
    conta = f'data-campo="{exp.CAMPO_DA_CONTA_DA_VITRINE}"'
    assert miolo.count(conta) == 1 and botao < miolo.index(conta) < corpo_das_extensoes
    janela = miolo.index('<div class="tela-nova" id="vitrine">')
    lista = miolo.index(f'id="{exp.ID_DA_LISTA_DA_VITRINE}"')
    assert janela < miolo.index('class="tn-x" href="#"', janela) < lista
    assert exp.vitrine_html() in miolo[lista:]
    assert ".vit-abre[hidden]{display:none}" in exp.CSS
    assert "aVitrineNoLugar" in exp.SCRIPT
    assert ".quadro:has(#vitrine-lista:empty)" not in exp.CSS
    v = exp.VITRINE[0]
    assert f'<span class="ext-nome" data-dica="{v.nome}">' in exp.vitrinado_html(v)


def _manifesto_e45(tmp_path, **mais):
    pasta = tmp_path / "ext"
    pasta.mkdir(exist_ok=True)
    base = {"id": "toque", "nome": "Toque", "api": ">=1,<3", "licenca": "MIT",
            "versao": "0.1",
            "tipos": ["tema"], "tema": {}, **mais}
    (pasta / "hefesto-mod.json").write_text(json.dumps(base), encoding="utf-8")
    return pasta


def test_o_manifesto_escolhe_o_icone_e_a_cor_numa_lista_fechada(tmp_path):
    m = ler_manifesto(_manifesto_e45(tmp_path, icone="paleta", cor="cyan"))
    assert (m.icone, m.cor) == ("paleta", "cyan")
    m = ler_manifesto(_manifesto_e45(tmp_path))
    assert (m.icone, m.cor) == (None, None)
    for torto in ({"icone": "<svg onload=x>"}, {"cor": "red"}, {"cor": "#ff0000"}):
        with pytest.raises(ManifestoRecusadoError):
            ler_manifesto(_manifesto_e45(tmp_path, **torto))


def test_a_lista_do_catalogo_e_a_do_manifesto_sao_uma_so():
    sys.path.insert(0, str(INTERFACE_E45))
    import desenho_da_experimental as exp

    assert set(ICONES_DA_EXTENSAO) - {"tomada"} == set(exp.GLIFOS_DA_EXTENSAO)
    campos = vitrine.EntradaDaVitrine.model_fields
    assert set(campos["icone"].annotation.__args__) == set(ICONES_DA_EXTENSAO)  # type: ignore[union-attr]
    assert set(campos["cor"].annotation.__args__) == set(CORES_DA_EXTENSAO)  # type: ignore[union-attr]


def _a07_e45():
    sys.path.insert(0, str(INTERFACE_E45))

    return a07_lancadores


@pytest.fixture
def lar_e45(tmp_path, monkeypatch):
    lg = Lugares(codigo=tmp_path / "codigo", dados=tmp_path / "estado" / "mods",
                 registro=tmp_path / "config" / "mods.json",
                 estado=tmp_path / "run" / "mods-estado.json")
    monkeypatch.setattr(Lugares, "do_xdg", classmethod(lambda cls: lg))
    monkeypatch.setattr(vitrine, "CHAVE_PUBLICA", CHAVE_E45)
    a07 = _a07_e45()
    monkeypatch.setattr(a07.VIGIA, "_disparar", lambda: None)
    a07._VITRINES.clear()
    a07.REGISTRO.esquecer()
    a07._MEXIDA.limpar()
    a07._ESCOLHA.limpar()
    yield lg
    a07._VITRINES.clear()
    a07.REGISTRO.esquecer()
    a07._MEXIDA.limpar()
    a07._ESCOLHA.limpar()


def _guardar_na_casa(lar_e45, *entradas):
    v = vitrine.Vitrine(lar_e45.dados.parent / vitrine.PASTA_DA_VITRINE, baixar=_rede(*entradas),
                        chave_publica=CHAVE_E45)
    v.atualizar()


def _carga_e45():
    return _a07_e45()._com_as_extensoes({"mesa": {}, "blocos": {}}, [])


def test_a_aba_pinta_a_vitrine_do_catalogo_guardado(lar_e45):
    _guardar_na_casa(lar_e45, _entrada_e45("imersao"), _entrada_e45("tema", nome="Tema"))
    carga = _carga_e45()
    html = carga["blocos"]["#vitrine-lista"]
    assert html.count('data-vitrine="') == 2 and 'data-vitrine="tema"' in html
    assert carga["mesa"]["vit-conta"] == "2 para instalar"


def test_sem_catalogo_a_vitrine_vem_vazia_e_o_quadro_some(lar_e45):
    carga = _carga_e45()
    assert carga["blocos"]["#vitrine-lista"] == ""
    assert carga["mesa"]["vit-conta"] == "0 para instalar"


def test_o_catalogo_de_outra_chave_na_pasta_nao_lista(lar_e45):
    pasta = lar_e45.dados.parent / vitrine.PASTA_DA_VITRINE
    pasta.mkdir(parents=True)
    bruto = _catalogo()
    (pasta / vitrine.ARQUIVO_DO_CATALOGO).write_bytes(bruto)
    (pasta / vitrine.ARQUIVO_DA_ASSINATURA).write_bytes(assinar(OUTRA_E45, bruto))
    assert _carga_e45()["blocos"]["#vitrine-lista"] == ""


def test_a_instalada_sai_da_vitrine(lar_e45, tmp_path, monkeypatch):
    a07 = _a07_e45()
    _guardar_na_casa(lar_e45, _entrada_e45("toque"), _entrada_e45("outra"))
    pasta = _manifesto_e45(tmp_path)
    ctx = _ctx()
    a07.instalar_modificacao(ctx, {"forma": {"mod-endereco": str(pasta)}}, _PonteE45())
    carga = _carga_e45()
    assert 'data-vitrine="toque"' not in carga["blocos"]["#vitrine-lista"]
    assert 'data-vitrine="outra"' in carga["blocos"]["#vitrine-lista"]
    assert carga["mesa"]["vit-conta"] == "1 para instalar"


class _PonteE45:
    def escolher_arquivo(self, *a, **k):
        return None


def _ctx():
    sys.path.insert(0, str(INTERFACE_E45))
    import pacotes

    return pacotes.Contexto(state={}, mesa=[], conectados=[], estados={})


def test_o_clique_instala_do_endereco_da_entrada_e_nao_liga(lar_e45, monkeypatch):
    a07 = _a07_e45()
    _guardar_na_casa(lar_e45, _entrada_e45("imersao"))
    vistos = []

    def instalar(origem):
        vistos.append(origem)
        return "Modo imersão instalada. Ligue-a na chave quando quiser."

    monkeypatch.setattr(a07, "_instalar_a_modificacao", instalar)
    carga = a07.instalar_da_vitrine(_ctx(), {"v": "imersao"}, _PonteE45())
    assert vistos == ["https://github.com/Hefesto-Team/hefesto-mod-imersao"]
    assert "instalada" in carga["recado"]


def test_o_clique_na_entrada_que_o_catalogo_nao_tem_recusa_sem_instalar(lar_e45, monkeypatch):
    a07 = _a07_e45()
    _guardar_na_casa(lar_e45, _entrada_e45("imersao"))
    monkeypatch.setattr(a07, "_instalar_a_modificacao",
                        lambda origem: pytest.fail("instalou o que não está no catálogo"))
    for v in ("fantasma", "https://github.com/x/y", ""):
        with pytest.raises((RuntimeError, ValueError)):
            a07.instalar_da_vitrine(_ctx(), {"v": v}, _PonteE45())


def test_instalar_pela_vitrine_nao_fala_com_o_servico_nem_com_o_controle(lar_e45, monkeypatch):
    a07 = _a07_e45()
    _guardar_na_casa(lar_e45, _entrada_e45("imersao"))
    chamadas = []
    monkeypatch.setattr(a07, "_instalar_a_modificacao",
                        lambda origem: (chamadas.append(origem), "ok")[1])

    def sem_socket(*a, **k):
        raise AssertionError("o gesto abriu um socket")

    monkeypatch.setattr(socket.socket, "connect", sem_socket)
    a07.instalar_da_vitrine(_ctx(), {"v": "imersao"}, _PonteE45())
    assert len(chamadas) == 1


LER_O_BOTAO_DA_VITRINE = (
    "(function(){const b=document.querySelector('a.vit-abre');"
    "const j=document.getElementById('vitrine');"
    "return JSON.stringify({botao: b ? getComputedStyle(b).display : null,"
    " janela: j ? getComputedStyle(j).display : null, ancora: location.hash});})()")


def test_no_webkit_a_vitrine_que_esvazia_tira_o_botao_e_fecha_a_janela():
    exigir_gi_real("abre a 07 num WebKit")
    cheia = "(function(){location.hash='#vitrine';return 'aberta';})()"
    esvaziar = ("(function(){const l=document.getElementById('vitrine-lista');"
                "window.__cheia=l.innerHTML;l.innerHTML='';return 'vazia';})()")
    encher = ("(function(){document.getElementById('vitrine-lista').innerHTML=window.__cheia;"
              "return 'cheia';})()")
    lido = _no_webkit(onde.ENSAIO / "07-lancadores.html", (1212, 809),
                      [cheia, LER_O_BOTAO_DA_VITRINE, esvaziar, LER_O_BOTAO_DA_VITRINE,
                       encher, LER_O_BOTAO_DA_VITRINE])
    leituras = [x for x in lido if isinstance(x, dict)]
    assert len(leituras) == 3, lido
    antes, vazia, de_volta = leituras
    assert antes == {"botao": "flex", "janela": "flex", "ancora": "#vitrine"}
    assert vazia["botao"] == "none"
    assert vazia["janela"] == "none" and vazia["ancora"] != "#vitrine"
    assert de_volta["botao"] == "flex"


_ADAPTADOR = {"classe": "hidraw", "vid": "1a86", "pid": "e429", "nome": "o adaptador USB"}


_DA_FABRICANTE_E46 = bytes.fromhex("06a0ff0901a101090115002 6ff00750895408102c0".replace(" ", ""))


def _aceitos(manifesto):
    return aparelhos_do_sim(manifesto)


def _manifesto_e46(permissoes, aparelhos=None):
    bruto = {
        "id": "exemplo", "nome": "Exemplo", "versao": "0.1.0", "api": ">=1,<3",
        "licenca": "MIT", "tipos": ["processo"], "processo": {"executar": ["python3", "m.py"]},
        "permissoes": permissoes,
    }
    if aparelhos is not None:
        bruto["aparelhos"] = aparelhos
    return Manifesto.model_validate(bruto)


def _caixa_e46(base, manifesto, comando, aparelhos=()):
    fonte, dados, casa = base / "fonte", base / "dados", base / "casa"
    for pasta in (fonte, dados, casa):
        pasta.mkdir(exist_ok=True)
    porta = base / "porta.sock"
    porta.touch()
    return sup.comando_na_caixa(bwrap=shutil.which("bwrap") or "bwrap", comando=comando,
                                codigo=fonte, dados=dados, porta=porta, manifesto=manifesto,
                                casa=casa, execucao=(), aparelhos=aparelhos)


def _sys_de_mentira(raiz):
    sys_ = raiz / "sys"

    def usb(nome, vid, pid, bus, dev):
        pasta = sys_ / "devices/pci0000:00/usb3" / nome
        pasta.mkdir(parents=True)
        for arquivo, valor in (("idVendor", vid), ("idProduct", pid),
                               ("busnum", str(bus)), ("devnum", str(dev))):
            (pasta / arquivo).write_text(valor + "\n")
        (sys_ / "bus/usb/devices").mkdir(parents=True, exist_ok=True)
        (sys_ / "bus/usb/devices" / nome).symlink_to(pasta)
        return pasta

    def hidraw(no, hid_id):
        dispositivo = sys_ / "devices/hid" / no
        dispositivo.mkdir(parents=True)
        (dispositivo / "uevent").write_text(f"DRIVER=hid-generic\nHID_ID={hid_id}\n")
        (dispositivo / "report_descriptor").write_bytes(_DA_FABRICANTE_E46)
        classe = sys_ / "class/hidraw" / no
        classe.mkdir(parents=True)
        (classe / "device").symlink_to(dispositivo)

    adaptador = usb("3-1", "1a86", "e429", 3, 7)
    usb("3-2", "054c", "0ce6", 3, 8)
    hidraw("hidraw3", "0003:00001A86:0000E429")
    hidraw("hidraw4", "0003:0000054C:00000CE6")
    hidraw("hidraw5", "0005:0000046D:0000C52B")
    interface = adaptador / "3-1:1.0"
    interface.mkdir()
    tty = sys_ / "class/tty/ttyACM0"
    tty.mkdir(parents=True)
    (tty / "device").symlink_to(interface)
    (sys_ / "class/tty/tty0").mkdir()
    return sys_


def test_so_os_nos_do_aparelho_declarado_casam(tmp_path):
    sys_ = _sys_de_mentira(tmp_path)
    so_hid = _manifesto_e46(["aparelhos"], [_ADAPTADOR])
    assert sup.aparelhos_que_casam(so_hid, _aceitos(so_hid), sys_) == ("/dev/hidraw3",)
    tudo = _manifesto_e46(["aparelhos"], [
        _ADAPTADOR, {**_ADAPTADOR, "classe": "tty"}, {**_ADAPTADOR, "classe": "usb"}])
    assert sup.aparelhos_que_casam(tudo, _aceitos(tudo), sys_) == (
        "/dev/hidraw3", "/dev/ttyACM0", "/dev/bus/usb/003/007")
    for vazio in (_manifesto_e46(["aparelhos"]), _manifesto_e46([])):
        assert sup.aparelhos_que_casam(vazio, _aceitos(vazio), sys_) == ()
    assert sup.aparelhos_que_casam(tudo, [], sys_) == ()


def test_a_linha_tem_o_dev_minimo_e_so_o_no_declarado(curto):
    argv = _caixa_e46(curto, _manifesto_e46(["aparelhos"], [_ADAPTADOR]), ["true"],
                  aparelhos=("/dev/hidraw3", "/dev/uinput", "/dev/uhid", "/dev/input/event3",
                             "/dev/hidraw/../uinput"))
    fim = argv.index("--")
    assert "/dev/uinput" not in argv[:fim] and "/dev/uhid" not in argv[:fim]
    assert not any("input" in a for a in argv[:fim])
    assert ["--dev-bind", "/dev", "/dev"] not in [argv[i:i + 3] for i in range(fim)]
    assert argv[argv.index("--dev") + 1] == "/dev"
    i = argv.index("--dev-bind-try")
    assert argv[i:i + 3] == ["--dev-bind-try", "/dev/hidraw3", "/dev/hidraw3"]
    assert argv.count("--dev-bind-try") == 1


def test_sem_a_permissao_nenhum_no_entra(curto):
    argv = _caixa_e46(curto, _manifesto_e46([]), ["true"], aparelhos=("/dev/hidraw3",))
    assert "--dev-bind-try" not in argv and "/dev/hidraw3" not in argv


@pytest.mark.parametrize("aparelho, motivo", [
    ({**_ADAPTADOR, "classe": "input"}, "classe"),
    ({**_ADAPTADOR, "vid": "1A86"}, "hexadecimais"),
    ({**_ADAPTADOR, "pid": "e42"}, "hexadecimais"),
    ({k: v for k, v in _ADAPTADOR.items() if k != "nome"}, "nome"),
    ({**_ADAPTADOR, "caminho": "/dev/uinput"}, "caminho"),
])
def test_a_forma_dos_aparelhos_e_conferida(aparelho, motivo):
    with pytest.raises(ValueError, match=motivo):
        _manifesto_e46(["aparelhos"], [aparelho])


def test_a_lista_pede_a_permissao_e_nao_repete():
    with pytest.raises(ValueError, match="pede a permissão aparelhos"):
        _manifesto_e46([], [_ADAPTADOR])
    with pytest.raises(ValueError, match="repetido"):
        _manifesto_e46(["aparelhos"], [_ADAPTADOR, {**_ADAPTADOR, "nome": "outro"}])


def test_o_sim_lista_os_aparelhos_pelo_nome(tmp_path):
    sys_ = _sys_de_mentira(tmp_path)
    frase = sup.frase_dos_aparelhos(_manifesto_e46(["aparelhos"], [
        _ADAPTADOR, {**_ADAPTADOR, "classe": "tty"}]), sys_, ler_o_usb=False)
    assert (frase.endswith("só: «o adaptador USB» (hidraw 1a86:e429); «o adaptador USB» (tty "
                          "1a86:e429)."))
    assert "não abre aparelho nenhum" in sup.frase_dos_aparelhos(_manifesto_e46(["aparelhos"]), sys_)
    assert sup.frase_dos_aparelhos(_manifesto_e46([]), sys_) == ""


_SONDA_E46 = """
import os, sys
for caminho in sys.argv[1:]:
    try:
        os.close(os.open(caminho, os.O_RDWR))
        print(caminho, "abriu")
    except OSError as exc:
        print(caminho, type(exc).__name__)
print("hidraw", sorted(n for n in os.listdir("/dev") if n.startswith("hidraw")))
print("input", os.path.exists("/dev/input"))
"""


def test_com_o_bwrap_real_o_uinput_nao_abre_de_dentro(curto):
    exigir_caixa_do_bwrap()
    reais = sorted(f"/dev/{n}" for n in os.listdir("/dev") if n.startswith("hidraw"))
    declarado = tuple(reais[:1])
    feito = subprocess.run(
        _caixa_e46(curto, _manifesto_e46(["aparelhos"], [_ADAPTADOR]),
               ["/usr/bin/python3", "-c", _SONDA_E46, "/dev/uinput", "/dev/uhid"],
               aparelhos=declarado),
        capture_output=True, text=True, timeout=60, check=False)
    assert feito.returncode == 0, feito.stderr
    visto = dict(linha.split(" ", 1) for linha in feito.stdout.splitlines())
    assert visto["/dev/uinput"] == "FileNotFoundError"
    assert visto["/dev/uhid"] == "FileNotFoundError"
    assert visto["input"] == "False"
    assert visto["hidraw"] == str([p.removeprefix("/dev/") for p in declarado])


def test_o_aparelho_que_entra_depois_reabre_a_caixa(monkeypatch):
    manifesto = _manifesto_e46(["aparelhos"], [_ADAPTADOR])
    ligados = [("/dev/hidraw3",)]
    monkeypatch.setattr(sup, "aparelhos_que_casam", lambda m, *a: ligados[-1])

    class Processo:
        returncode = None

    reabertas = []
    supervisor = sup.Supervisor.__new__(sup.Supervisor)
    supervisor.bwrap = "/usr/bin/bwrap"
    supervisor._registro_lido = {"exemplo": object()}  # type: ignore[dict-item]
    supervisor._reaberta_pelo_aparelho = {}
    supervisor._vez_da_vigia = asyncio.Lock()
    vigiada = sup._Vigiada("exemplo", processo=Processo(),  # type: ignore[arg-type]
                           manifesto=manifesto, aparelhos=("/dev/hidraw3",))
    supervisor._vigiadas = {"exemplo": vigiada}

    async def comecar(entrada):
        reabertas.append("exemplo")

    supervisor._comecar = comecar  # type: ignore[method-assign]

    async def voltas(n):
        for _ in range(n):
            await supervisor._conferir_os_aparelhos()

    ligados.append(())
    asyncio.run(voltas(3))
    ligados.append(("/dev/hidraw3",))
    asyncio.run(voltas(3))
    assert reabertas == []
    ligados.append(("/dev/hidraw3", "/dev/hidraw9"))
    asyncio.run(voltas(1))
    assert reabertas == []
    asyncio.run(voltas(1))
    assert reabertas == ["exemplo"]


_PELA_PORTA = {**_ADAPTADOR, "pela_porta": True}


_SO_PORTA = _manifesto_e46(["aparelhos"], [_PELA_PORTA])


_E429_E46 = "0003:00001A86:0000E429"


_DUALSENSE = "0003:0000054C:00000CE6"


_DEV = Path("/dev")


_NULO = os.stat("/dev/null").st_rdev


_ZERO = os.stat("/dev/zero").st_rdev


def _no_de_mentira(sys_, no, hid_id, numero_de=None):
    dispositivo = sys_ / "devices/hid" / no
    dispositivo.mkdir(parents=True, exist_ok=True)
    (dispositivo / "uevent").write_text(f"DRIVER=hid-generic\nHID_ID={hid_id}\n")
    (dispositivo / "report_descriptor").write_bytes(_DA_FABRICANTE_E46)
    classe = sys_ / "class/hidraw" / no
    classe.mkdir(parents=True, exist_ok=True)
    real = _DEV / (numero_de or no)
    numero = os.stat(real).st_rdev if real.exists() else 0
    (classe / "dev").write_text(f"{os.major(numero)}:{os.minor(numero)}\n")
    if not (classe / "device").is_symlink():
        (classe / "device").symlink_to(dispositivo)


def _renascer(sys_, de, para):
    shutil.rmtree(sys_ / "class/hidraw" / de)
    _no_de_mentira(sys_, para, _E429_E46)


def test_o_declarado_pela_porta_nunca_entra_na_caixa(tmp_path):
    sys_ = _sys_de_mentira(tmp_path)
    so_porta = _manifesto_e46(["aparelhos"], [_PELA_PORTA])
    assert sup.aparelhos_que_casam(so_porta, _aceitos(so_porta), sys_) == ()
    misto = _manifesto_e46(["aparelhos"], [_PELA_PORTA, {**_ADAPTADOR, "classe": "tty"}])
    assert sup.aparelhos_que_casam(misto, _aceitos(misto), sys_) == ("/dev/ttyACM0",)


def test_o_pareado_sem_pela_porta_segue_com_o_no_montado(tmp_path):
    sys_ = _sys_de_mentira(tmp_path)
    velha = _manifesto_e46(["aparelhos"], [_ADAPTADOR, {**_ADAPTADOR, "vid": "1915", "pid": "520a"}])
    assert sup.aparelhos_que_casam(velha, _aceitos(velha), sys_) == ("/dev/hidraw3",)


def test_abrir_o_aparelho_so_abre_o_no_declarado_pelo_sys(tmp_path):
    sys_ = _sys_de_mentira(tmp_path)
    _no_de_mentira(sys_, "null", _E429_E46)
    _no_de_mentira(sys_, "full", _DUALSENSE)
    manifesto = _manifesto_e46(["aparelhos"], [_PELA_PORTA])
    fd = sup.abrir_o_aparelho(manifesto, "null", _aceitos(manifesto), sys_, _DEV)
    try:
        assert os.fstat(fd).st_rdev == _NULO
        assert os.get_inheritable(fd) is False
    finally:
        os.close(fd)
    for torto in ("full", "uinput", "uhid", "input/event3", "hidraw/../uinput", "/dev/null",
                  "../null", "..", "", 7, None, "zero"):
        with pytest.raises(ValueError, match=r"aparelho\.abrir"):
            sup.abrir_o_aparelho(manifesto, torto, _aceitos(manifesto), sys_, _DEV)
    with pytest.raises(ValueError, match=r"aparelho\.abrir"):
        sup.abrir_o_aparelho(_manifesto_e46([]), "null", _aceitos(_manifesto_e46([])), sys_, _DEV)


def test_a_porta_nao_abre_o_usb_cru(tmp_path):
    sys_ = _sys_de_mentira(tmp_path)
    usb = _manifesto_e46(["aparelhos"], [{**_ADAPTADOR, "classe": "usb"}])
    assert sup.aparelhos_que_casam(usb, _aceitos(usb), sys_) == ("/dev/bus/usb/003/007",)
    assert sup.nos_pela_porta(usb, _aceitos(usb), sys_) == {}
    classes = ("hidraw", "tty", "usb")
    tudo = _manifesto_e46(["aparelhos"], [{**_ADAPTADOR, "classe": c} for c in classes])
    pela_porta = sorted(sup.nos_pela_porta(tudo, _aceitos(tudo), sys_))
    assert pela_porta == ["/dev/hidraw3", "/dev/ttyACM0"]
    with pytest.raises(ValueError, match=r"aparelho\.abrir"):
        sup.abrir_o_aparelho(usb, "bus/usb/003/007", _aceitos(usb), sys_, _DEV)
    with pytest.raises(ValueError, match="não é de um aparelho aceito"):
        sup.abrir_o_aparelho(usb, "007", _aceitos(usb), sys_, _DEV / "bus/usb/003")


def test_o_nome_com_barra_nunca_vira_caminho(tmp_path, monkeypatch):
    sys_ = _sys_de_mentira(tmp_path)
    monkeypatch.setattr(sup, "_casam", lambda *a, **k: {"/dev/input/event3": sys_,
                                                       "/dev/../null": sys_})
    manifesto = _manifesto_e46(["aparelhos"], [_PELA_PORTA])
    for torto in ("input/event3", "../null"):
        with pytest.raises(ValueError, match="o no é o nome do nó"):
            sup.abrir_o_aparelho(manifesto, torto, _aceitos(manifesto), sys_, _DEV)


def test_o_numero_do_no_tem_de_bater_com_o_sys(tmp_path):
    sys_ = _sys_de_mentira(tmp_path)
    _no_de_mentira(sys_, "null", _E429_E46, numero_de="zero")
    with pytest.raises(ValueError, match="mudou de aparelho"):
        sup.abrir_o_aparelho(_SO_PORTA, "null", _aceitos(_SO_PORTA), sys_, _DEV)


def test_o_no_que_e_link_nao_se_segue(tmp_path):
    sys_ = _sys_de_mentira(tmp_path)
    _no_de_mentira(sys_, "null", _E429_E46)
    dev = tmp_path / "dev"
    dev.mkdir()
    (dev / "null").symlink_to("/dev/null")
    with pytest.raises(OSError):
        sup.abrir_o_aparelho(_SO_PORTA, "null", _aceitos(_SO_PORTA), sys_, dev)


def _pedir_o_fd(caminho, pedido):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(5)
        sock.connect(str(caminho))
        sock.sendall((json.dumps(pedido) + "\n").encode())
        cru, fds, _, _ = socket.recv_fds(sock, 65536, 1)
        assert sock.recv(1) == b""
    return json.loads(cru), fds


def _abrir_e46(no, ficha="ficha"):
    return {"jsonrpc": "2.0", "id": 1, "method": "aparelho.abrir",
            "params": {"ficha": ficha, "no": no}}


async def _porta_com_o_aparelho(pasta, manifesto, sys_, pid, relogio=None):
    async def escritor(metodo, pedido):
        return {"status": "ok"}

    porta = Porta(pasta / "porta.sock", EventBus(), escritor=escritor,
                  o_jogo_escreve=lambda uniq, canal: False, uniq_do_posto=lambda: None,
                  relogio=relogio or _RelogioE34(), apelidos=ApelidosQueLembram())
    await porta.iniciar()
    porta.registrar("ficha", "exemplo", pid, manifesto.permissoes,
                    abrir_o_aparelho=lambda no: sup.abrir_o_aparelho(
                        manifesto, no, _aceitos(manifesto), sys_, _DEV))
    return porta


def test_o_no_que_renasce_se_pede_de_novo_pela_porta(curto):
    sys_ = _sys_de_mentira(curto)
    _no_de_mentira(sys_, "null", _E429_E46)
    manifesto = _manifesto_e46(["aparelhos"], [_PELA_PORTA])
    relogio = _RelogioE34()

    async def cena():
        porta = await _porta_com_o_aparelho(curto, manifesto, sys_, os.getpid(), relogio)
        try:
            resposta, fds = await asyncio.to_thread(_pedir_o_fd, porta.caminho, _abrir_e46("null"))
            assert resposta["result"] == {"no": "null"} and len(fds) == 1
            assert os.fstat(fds[0]).st_rdev == _NULO
            os.close(fds[0])
            _renascer(sys_, "null", "zero")
            relogio.agora += 1
            resposta, fds = await asyncio.to_thread(_pedir_o_fd, porta.caminho, _abrir_e46("null"))
            assert "error" in resposta and fds == []
            resposta, fds = await asyncio.to_thread(_pedir_o_fd, porta.caminho, _abrir_e46("zero"))
            assert resposta["result"] == {"no": "zero"} and len(fds) == 1
            assert os.fstat(fds[0]).st_rdev == _ZERO
            assert os.write(fds[0], b"RESET;\r\n") == 8
            os.close(fds[0])
            resposta, fds = await asyncio.to_thread(_pedir_o_fd, porta.caminho,
                                                    _abrir_e46("zero", "outra"))
            assert resposta["error"]["message"] == "ficha desconhecida" and fds == []
        finally:
            await porta.parar()

    asyncio.run(cena())


def test_o_aparelho_abrir_tem_teto_por_segundo(curto):
    sys_ = _sys_de_mentira(curto)
    _no_de_mentira(sys_, "null", _E429_E46)
    manifesto = _manifesto_e46(["aparelhos"], [_PELA_PORTA])
    relogio = _RelogioE34()

    async def cena():
        porta = await _porta_com_o_aparelho(curto, manifesto, sys_, os.getpid(), relogio)
        try:
            for _ in range(APARELHOS_POR_SEGUNDO):
                resposta, fds = await asyncio.to_thread(_pedir_o_fd, porta.caminho,
                                                        _abrir_e46("null"))
                assert len(fds) == 1, resposta
                os.close(fds[0])
            resposta, fds = await asyncio.to_thread(_pedir_o_fd, porta.caminho, _abrir_e46("null"))
            assert resposta["error"]["code"] == CODE_TETO_CHEIO and fds == []
            relogio.agora += 1
            resposta, fds = await asyncio.to_thread(_pedir_o_fd, porta.caminho, _abrir_e46("null"))
            assert len(fds) == 1
            os.close(fds[0])
        finally:
            await porta.parar()

    asyncio.run(cena())


def test_sem_aparelho_declarado_a_porta_nao_entrega_fd(curto):
    async def cena():
        async def escritor(metodo, pedido):
            return {"status": "ok"}

        porta = Porta(curto / "porta.sock", EventBus(), escritor=escritor,
                      o_jogo_escreve=lambda uniq, canal: False, uniq_do_posto=lambda: None,
                      apelidos=ApelidosQueLembram())
        await porta.iniciar()
        porta.registrar("ficha", "exemplo", os.getpid(), ["aparelhos"])
        try:
            resposta, fds = await asyncio.to_thread(_pedir_o_fd, porta.caminho, _abrir_e46("null"))
            assert resposta["error"]["code"] == CODE_SEM_PERMISSAO and fds == []
        finally:
            await porta.parar()

    asyncio.run(cena())


def test_o_aparelho_abrir_so_vale_como_primeira_palavra(curto):
    sys_ = _sys_de_mentira(curto)
    _no_de_mentira(sys_, "null", _E429_E46)
    manifesto = _manifesto_e46(["aparelhos"], [_PELA_PORTA])

    def depois_do_ola(caminho):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(5)
            sock.connect(str(caminho))
            ola = {"jsonrpc": "2.0", "id": 0, "method": "mod.ola", "params": {"ficha": "ficha"}}
            sock.sendall((json.dumps(ola) + "\n" + json.dumps(_abrir_e46("null")) + "\n").encode())
            lido, fds = b"", list[int]()
            while lido.count(b"\n") < 2:
                cru, novos, _, _ = socket.recv_fds(sock, 65536, 1)
                lido, fds = lido + cru, fds + novos
        return json.loads(lido.splitlines()[1]), fds

    async def cena():
        porta = await _porta_com_o_aparelho(curto, manifesto, sys_, os.getpid())
        try:
            resposta, fds = await asyncio.to_thread(depois_do_ola, porta.caminho)
            assert "desconhecido" in resposta["error"]["message"] and fds == []
        finally:
            await porta.parar()

    asyncio.run(cena())


def test_o_sim_e_a_chave_se_conferem_a_cada_pedido(tmp_path, monkeypatch):
    sys_ = _sys_de_mentira(tmp_path)
    _no_de_mentira(sys_, "null", _E429_E46)
    manifesto = _manifesto_e46(["aparelhos"], [_PELA_PORTA])
    real = sup.abrir_o_aparelho
    monkeypatch.setattr(sup, "abrir_o_aparelho",
                        lambda m, no, aceitos: real(m, no, aceitos, sys_, _DEV))
    entrada = SimpleNamespace(ligada=True, permissoes_aceitas=["aparelhos"],
                              aparelhos_aceitos=["hidraw:1a86:e429"])
    monkeypatch.setattr(sup, "ler_registro", lambda caminho: {"exemplo": entrada})
    supervisor = sup.Supervisor.__new__(sup.Supervisor)
    supervisor.lugares = SimpleNamespace(registro=tmp_path / "registro.json")  # type: ignore[assignment]
    supervisor._vigiadas = {"exemplo": sup._Vigiada("exemplo", ficha="ficha")}
    abrir = supervisor._abridor_dos_aparelhos(manifesto, "ficha")
    assert abrir is not None
    os.close(abrir("null"))
    entrada.ligada = False
    with pytest.raises(ValueError, match="não está ligada"):
        abrir("null")
    entrada.ligada, entrada.permissoes_aceitas = True, []
    with pytest.raises(ValueError, match="não tem o «sim»"):
        abrir("null")
    entrada.permissoes_aceitas = ["aparelhos"]
    supervisor._vigiadas = {"exemplo": sup._Vigiada("exemplo", ficha="outra")}
    with pytest.raises(ValueError, match="não está mais de pé"):
        abrir("null")
    assert supervisor._abridor_dos_aparelhos(_manifesto_e46(["aparelhos"]), "ficha") is None


_NA_CAIXA = """
import json, os, socket, sys, time
caminho, no = sys.argv[1], sys.argv[2]
for _ in range(50):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.connect(caminho)
        pedido = {"jsonrpc": "2.0", "id": 1, "method": "aparelho.abrir",
                  "params": {"ficha": "ficha", "no": no}}
        sock.sendall((json.dumps(pedido) + "\\n").encode())
        cru, fds, _, _ = socket.recv_fds(sock, 65536, 1)
    resposta = json.loads(cru)
    if fds:
        break
    time.sleep(0.25)
print("resposta", json.dumps(resposta))
print("rdev", os.fstat(fds[0]).st_rdev if fds else None)
print("escreveu", os.write(fds[0], b"DeviceType;\\r\\n") if fds else None)
"""


def test_com_o_bwrap_real_o_no_que_renasce_chega_pela_porta(curto):
    exigir_caixa_do_bwrap()
    sys_ = _sys_de_mentira(curto)
    _no_de_mentira(sys_, "null", _E429_E46)
    _renascer(sys_, "null", "zero")
    manifesto = _manifesto_e46(["aparelhos"], [_PELA_PORTA])

    async def cena():
        porta = await _porta_com_o_aparelho(curto, manifesto, sys_, -1)
        argv = _caixa_e46(curto, manifesto, ["/usr/bin/python3", "-I", "-c", _NA_CAIXA,
                                         str(porta.caminho), "zero"],
                      aparelhos=sup.aparelhos_que_casam(manifesto, _aceitos(manifesto), sys_))
        assert "--dev-bind-try" not in argv and "--dev-bind" not in argv
        processo = await asyncio.create_subprocess_exec(
            *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        porta.registrar("ficha", "exemplo", processo.pid, manifesto.permissoes,
                        abrir_o_aparelho=lambda no: sup.abrir_o_aparelho(
                            manifesto, no, _aceitos(manifesto), sys_, _DEV))
        try:
            saida, _ = await asyncio.wait_for(processo.communicate(), timeout=60)
        finally:
            await porta.parar()
        return saida.decode()

    saida = asyncio.run(cena())
    visto = dict(linha.split(" ", 1) for linha in saida.splitlines() if " " in linha)
    assert json.loads(visto["resposta"]).get("result") == {"no": "zero"}, saida
    assert visto["rdev"] == str(_ZERO), saida
    assert visto["escreveu"] == "13", saida


def _vigia_de_mentira(manifesto, aparelhos):
    class Processo:
        returncode = None

    reabertas = []
    supervisor = sup.Supervisor.__new__(sup.Supervisor)
    supervisor.bwrap = "/usr/bin/bwrap"
    supervisor._registro_lido = {"exemplo": object()}  # type: ignore[dict-item]
    supervisor._reaberta_pelo_aparelho = {}
    supervisor._vez_da_vigia = asyncio.Lock()
    vigiada = sup._Vigiada("exemplo", processo=Processo(),  # type: ignore[arg-type]
                           manifesto=manifesto, aparelhos=aparelhos,
                           aceitos=tuple(_aceitos(manifesto)))
    vigiada.pela_porta = frozenset(sup.pastas_pela_porta(manifesto, vigiada.aceitos).values())
    supervisor._vigiadas = {"exemplo": vigiada}

    async def comecar(entrada):
        reabertas.append("exemplo")
        vigiada.aparelhos = sup.aparelhos_que_casam(manifesto, vigiada.aceitos)
        vigiada.aparelho_novo = False

    supervisor._comecar = comecar  # type: ignore[method-assign]
    return supervisor, vigiada, reabertas


def test_o_reset_do_adaptador_pela_porta_nunca_reabre_a_caixa(curto, monkeypatch):
    sys_ = _sys_de_mentira(curto)
    real = sup.aparelhos_que_casam
    monkeypatch.setattr(sup, "aparelhos_que_casam", lambda m, aceitos, *a: real(m, aceitos, sys_))
    pastas = sup.pastas_pela_porta
    monkeypatch.setattr(sup, "pastas_pela_porta", lambda m, aceitos, *a: pastas(m, aceitos, sys_))
    _no_de_mentira(sys_, "hidraw20", _E429_E46)
    manifesto = _manifesto_e46(["aparelhos"], [_PELA_PORTA])
    supervisor, _vigiada, reabertas = _vigia_de_mentira(manifesto, ())

    async def resets():
        atual = "hidraw20"
        for numero in range(21, 27):
            _renascer(sys_, atual, f"hidraw{numero}")
            atual = f"hidraw{numero}"
            for _ in range(3):
                await supervisor._conferir_os_aparelhos()

    asyncio.run(resets())
    assert reabertas == []


def test_o_no_que_renasce_a_cada_abertura_reabre_uma_vez_e_para(monkeypatch):
    manifesto = _manifesto_e46(["aparelhos"], [_ADAPTADOR])
    contador = iter(range(10, 100))
    monkeypatch.setattr(sup, "aparelhos_que_casam", lambda m, *a: (f"/dev/hidraw{next(contador)}",))
    supervisor, vigiada, reabertas = _vigia_de_mentira(manifesto, ("/dev/hidraw3",))

    async def voltas(n):
        for _ in range(n):
            await supervisor._conferir_os_aparelhos()

    asyncio.run(voltas(12))
    assert reabertas == ["exemplo"]
    assert vigiada.aparelho_em_laco


@pytest.fixture
def dono(tmp_path):
    (tmp_path / "e").mkdir()
    (tmp_path / "n").mkdir()
    assert ode.armar(entradas=str(tmp_path / "e"), nos=str(tmp_path / "n"))
    try:
        armado = ode.dono_armado()
        assert armado is not None
        yield armado
    finally:
        ode.desarmar()


def _vigia_contando(lar_e1, monkeypatch):
    lar_e1.registro.parent.mkdir(parents=True, exist_ok=True)
    lar_e1.registro.write_text("{}", encoding="utf-8")
    supervisor = _supervisor(lar_e1, procurar_bwrap=False, intervalo_s=0.05)
    supervisor._o_barramento_ouve = True
    reconciliadas = []

    async def reconciliar():
        reconciliadas.append(1)
        supervisor._marca_do_registro = supervisor._marca()

    monkeypatch.setattr(supervisor, "reconciliar", reconciliar)
    return supervisor, reconciliadas


@pytest.mark.asyncio
async def test_o_registro_que_nao_muda_nao_acorda_a_vigia(lar_e1, dono, monkeypatch):
    supervisor, reconciliadas = _vigia_contando(lar_e1, monkeypatch)
    supervisor._marca_do_registro = supervisor._marca()
    marcas = []
    marca = supervisor._marca
    def contar():
        marcas.append(1)
        return marca()

    monkeypatch.setattr(supervisor, "_marca", contar)
    laco = asyncio.get_running_loop()
    laco.add_reader(dono.descritor, dono.drenar)
    vigia = asyncio.create_task(supervisor._vigiar_o_registro())
    try:
        await asyncio.sleep(0.1)
        marcas.clear()
        await asyncio.sleep(1.0)
        assert reconciliadas == [] and marcas == []
        novo = lar_e1.registro.with_name("registro-novo.tmp")
        novo.write_text('{"mudou": 1}', encoding="utf-8")
        os.replace(novo, lar_e1.registro)
        fim = time.monotonic() + 1.0
        while not reconciliadas and time.monotonic() < fim:
            await asyncio.sleep(0.01)
        assert reconciliadas == [1]
    finally:
        vigia.cancel()
        laco.remove_reader(dono.descritor)
        with pytest.raises(asyncio.CancelledError):
            await vigia


@pytest.mark.asyncio
async def test_a_troca_que_acaba_reconcilia_no_prazo_sem_evento(lar_e1, dono, monkeypatch):
    supervisor, reconciliadas = _vigia_contando(lar_e1, monkeypatch)
    supervisor._marca_do_registro = supervisor._marca()
    supervisor._estados["exemplo"] = sup.EstadoDaModificacao(estado="atualizando")
    vigia = asyncio.create_task(supervisor._vigiar_o_registro())
    try:
        fim = time.monotonic() + 1.0
        while not reconciliadas and time.monotonic() < fim:
            await asyncio.sleep(0.01)
        assert reconciliadas
        supervisor._estados.clear()
        await asyncio.sleep(0.1)
        antes = len(reconciliadas)
        await asyncio.sleep(0.5)
        assert len(reconciliadas) == antes
    finally:
        vigia.cancel()
        with pytest.raises(asyncio.CancelledError):
            await vigia


def test_a_conferencia_vencida_nao_gira_o_laco(lar_e1, monkeypatch):
    supervisor, _ = _vigia_contando(lar_e1, monkeypatch)
    supervisor._registro_lido = {"x": SimpleNamespace(id="x", origem="git", atualiza_sozinha=True)}
    supervisor._proxima_conferencia["x"] = time.monotonic() - 10.0
    assert supervisor._ate_o_proximo_prazo() >= supervisor.intervalo_s


def test_sem_o_dono_a_vigia_segue_a_volta(lar_e1, monkeypatch):
    supervisor, _ = _vigia_contando(lar_e1, monkeypatch)
    assert supervisor._ouvir_o_registro(asyncio.new_event_loop(), asyncio.Event(), None) is None


class _Seletor(selectors.DefaultSelector):
    prazos: ClassVar[list[float | None]] = []

    def select(self, timeout=None):
        _Seletor.prazos.append(timeout)
        return super().select(timeout)


def _servir(curto, monkeypatch):
    _Seletor.prazos = []
    monkeypatch.setattr(selectors, "DefaultSelector", _Seletor)
    filho = os.posix_spawnp("sleep", ["sleep", "0.3"], os.environ)
    inicio = time.monotonic()
    codigo = leitor._atender_enquanto_vive(filho, object(), curto / "l.sock")  # type: ignore[arg-type]
    return codigo, time.monotonic() - inicio


def test_o_leitor_acorda_no_fim_do_jogo_sem_prazo(curto, monkeypatch):
    codigo, levou = _servir(curto, monkeypatch)
    assert codigo == 0
    assert set(_Seletor.prazos) == {None}
    assert len(_Seletor.prazos) <= 2 and levou < 0.3 + 0.2


def test_sem_pidfd_o_leitor_pergunta_como_antes(curto, monkeypatch):
    def sem_pidfd(_pid):
        raise OSError(38, "sem pidfd")

    monkeypatch.setattr(os, "pidfd_open", sem_pidfd)
    codigo, _ = _servir(curto, monkeypatch)
    assert codigo == 0 and set(_Seletor.prazos) == {leitor.ESPERA_SEM_PIDFD_S}


@pytest.mark.asyncio
async def test_a_porta_sem_jogo_nao_tenta_o_leitor(monkeypatch):
    tentativas = []

    async def conectar(_caminho):
        tentativas.append(time.monotonic())
        raise OSError("sem leitor")

    monkeypatch.setattr(asyncio, "open_unix_connection", conectar)
    monkeypatch.setattr(modulo_da_porta, "ESPERA_DO_LEITOR_S", 0.2)
    porta = object.__new__(Porta)
    porta.bus = EventBus()
    fila = asyncio.Queue()
    pedido = {"entradas": [{"nome": "vida", "hz": 30}]}
    tarefa = asyncio.create_task(porta._ler_a_memoria(fila, pedido))
    try:
        await asyncio.sleep(1.0)
        assert tentativas == []
        porta.bus.publish(EventTopic.JOGO_IDENTIDADE, {"chave": "steam_app_1"})
        await asyncio.sleep(0.1)
        assert len(tentativas) == 1
        await asyncio.sleep(0.3)
        assert len(tentativas) == 2
        await asyncio.sleep(0.5)
        assert len(tentativas) == 3
    finally:
        tarefa.cancel()
        with pytest.raises(asyncio.CancelledError):
            await tarefa


P1_E48 = "aabbcc000001"


P2_E48 = "aabbcc000002"


TIQUE = 1 / 60


MOD_E48 = "autoclique"


LIGADA = {"id": "ligada", "rotulo": "Ligada", "tipo": "ligado", "padrao": True}  # (noqa-acento)


ATALHO_E48 = {"id": "atalho", "rotulo": "Ligar e desligar com", "tipo": "atalho",
          "padrao": {"botoes": ["create"], "gesto": "Aperto longo"},  # (noqa-acento)
          "gestos": ["Aperto longo", "Aperto curto"], "so_o_longo": ["ps"]}


def _instalar_e48(lugares, mod_id=MOD_E48, *, ligada_em="2026-12-08T10:00:00", atalho=None):
    pasta = lugares.codigo / mod_id
    pasta.mkdir(parents=True)
    corpo = {"id": mod_id, "nome": mod_id.capitalize(), "api": ">=1,<3",
             "versao": "0.1",  # (noqa-acento)
             "licenca": "MIT", "tipos": ["tema"], "tema": {},
             "permissoes": ["publicar:acessorios.estado"],  # (noqa-acento)
             "opcoes": [LIGADA, {**ATALHO_E48, **(atalho or {})}], "chave": "ligada"}  # (noqa-acento)
    (pasta / "hefesto-mod.json").write_text(json.dumps(corpo), encoding="utf-8")
    registro = {}
    if lugares.registro.is_file():
        from hefesto_dualsense4unix.mods.instalador import ler_registro

        registro = ler_registro(lugares.registro)
    registro[mod_id] = Entrada(id=mod_id, nome=mod_id, versao="0.1", origem="local",
                               endereco=str(pasta), ligada=True, ligada_em=ligada_em)
    gravar_registro(lugares.registro, registro)


class _Servico:

    def __init__(self, lugares, monkeypatch):
        async def escritor(metodo, pedido):
            return {"status": "ok"}

        self.sup = Supervisor(EventBus(), escritor=escritor, o_jogo_escreve=lambda u, c: False,
                              uniq_do_posto=lambda: P1_E48, lugares=lugares,
                              porta=lugares.registro.parent / "mods.sock",
                              procurar_bwrap=False, procurar_proxy_dbus=False)
        self.paradas: list[str] = []
        monkeypatch.setattr(self.sup.porta, "parar_tudo",
                            lambda mod: self.paradas.append(mod) or True)
        self.daemon = SimpleNamespace(store=SimpleNamespace(), _mods_supervisor=self.sup,
                                      _native_mode=False, _maquina=None,
                                      config=SimpleNamespace(ps_button_action="steam"))
        start_hotkey_manager(self.daemon)
        self.gerente: hotkey_daemon.HotkeyManager = self.daemon._hotkey_manager
        self.t = 0.0
        monkeypatch.setattr(gamepad, "_agora", lambda: self.t)
        self.lar = lugares

    def esperar_os_atalhos(self, quantos=1):
        prazo = time.monotonic() + 5.0
        while time.monotonic() < prazo:
            self.sup._vigia_dos_atalhos.conferida_em = float("-inf")
            if len(self.sup.atalhos_de_agora()) == quantos:
                self.gerente.atalhos_das_extensoes()
                return
            time.sleep(0.02)
        raise AssertionError(f"os atalhos não montaram: {self.sup.atalhos_de_agora()}")

    def tique(self, de, botoes):
        cru = frozenset(botoes)
        self.gerente.observe(cru, now=self.t, de=de)
        if not ab_e48.alguma(self.daemon.store):
            return cru
        return gamepad.ativar_o_botao(self.daemon.store, de, cru, 0, 0, frozenset())[0]

    async def apertar(self, de, botao, s, depois_s=0.2):
        chegou = [botao in self.tique(de, set())]
        self.t += TIQUE
        inicio = self.t
        while self.t - inicio < s - 1e-9:
            chegou.append(botao in self.tique(de, {botao}))
            self.t += TIQUE
        fim = self.t + depois_s
        while self.t < fim:
            chegou.append(botao in self.tique(de, set()))
            self.t += TIQUE
        for _ in range(50):
            tarefas = set(self.gerente._tarefas)
            if not tarefas:
                break
            await asyncio.wait(tarefas, timeout=2.0)
        return chegou

    def chave(self):
        manifesto = manifesto_instalado(MOD_E48, lugares=self.lar)
        return opcoes.ler(manifesto, self.lar)["ligada"] is True


def test_as_palavras_do_gesto_sao_as_do_manifesto():
    assert (ab_e48.APERTO_LONGO, ab_e48.APERTO_CURTO) == mf.GESTOS_DO_ATALHO
    assert (hotkey_daemon.APERTO_LONGO, hotkey_daemon.APERTO_CURTO) == mf.GESTOS_DO_ATALHO


def test_o_create_segurado_no_p2_desliga_e_liga_a_chave_sem_chegar_ao_jogo(lugares, monkeypatch):
    _instalar_e48(lugares)
    servico = _Servico(lugares, monkeypatch)
    servico.esperar_os_atalhos()

    async def corrida():
        servico.tique(P1_E48, set())
        primeira = await servico.apertar(P2_E48, "create", 0.8)
        depois_da_primeira = servico.chave()
        segunda = await servico.apertar(P2_E48, "create", 0.8)
        return primeira, depois_da_primeira, segunda, servico.chave()

    primeira, depois_da_primeira, segunda, depois_da_segunda = asyncio.run(corrida())
    assert depois_da_primeira is False
    assert servico.paradas == [MOD_E48]
    assert depois_da_segunda is True
    assert not any(primeira) and not any(segunda)


def test_o_create_tocado_curto_chega_ao_pad_como_um_toque_atrasado(lugares, monkeypatch):
    _instalar_e48(lugares)
    servico = _Servico(lugares, monkeypatch)
    servico.esperar_os_atalhos()
    chegou = asyncio.run(servico.apertar(P2_E48, "create", 0.2))
    segurado = round(0.2 / TIQUE)
    assert not any(chegou[: 1 + segurado])
    assert any(chegou[1 + segurado:])
    assert sum(chegou) * TIQUE <= ab_e48.PULSO_S + TIQUE
    assert servico.chave() is True and servico.paradas == []


def test_no_modo_nativo_o_atalho_e_ouvido_e_nada_muda(lugares, monkeypatch):
    _instalar_e48(lugares)
    servico = _Servico(lugares, monkeypatch)
    servico.esperar_os_atalhos()
    servico.daemon._native_mode = True
    asyncio.run(servico.apertar(P2_E48, "create", 0.8))
    assert servico.chave() is True and servico.paradas == []


def test_o_ps_segurado_ate_a_saida_deixa_a_extensao_desligada(lugares, monkeypatch):
    _instalar_e48(lugares, atalho={"padrao": {"botoes": ["ps"], "gesto": "Aperto longo"}})  # (noqa-acento)
    servico = _Servico(lugares, monkeypatch)
    manifesto = manifesto_instalado(MOD_E48, lugares=lugares)
    opcoes.guardar(manifesto, "ligada", False, lugares)
    servico.esperar_os_atalhos()
    suspensos = []
    servico.daemon.set_emulation_suppressed = lambda *a, **k: suspensos.append(True)

    async def corrida():
        await servico.apertar(P2_E48, "ps", 2.5)
        depois_da_saida, paradas = servico.chave(), list(servico.paradas)
        await servico.apertar(P2_E48, "ps", 1.0)
        return depois_da_saida, paradas, servico.chave()

    depois_da_saida, paradas, depois_de_1_s = asyncio.run(corrida())
    assert suspensos == [True]
    assert depois_da_saida is False and paradas == [MOD_E48]
    assert depois_de_1_s is True


def test_dois_atalhos_no_mesmo_botao_vale_o_da_ligada_primeiro(lugares, monkeypatch):
    _instalar_e48(lugares, MOD_E48, ligada_em="2026-12-08T11:00:00")
    _instalar_e48(lugares, "zeta", ligada_em="2026-12-08T10:00:00")
    servico = _Servico(lugares, monkeypatch)
    servico.esperar_os_atalhos()
    assert dict(servico.sup.atalhos_de_agora()) == {("create", "Aperto longo"): "zeta"}


def test_o_atalho_regravado_vale_sem_religar(lugares, monkeypatch):
    _instalar_e48(lugares)
    servico = _Servico(lugares, monkeypatch)
    servico.esperar_os_atalhos()
    manifesto = manifesto_instalado(MOD_E48, lugares=lugares)
    opcoes.guardar(manifesto, "atalho", {"botoes": ["l1"], "gesto": "Aperto curto"}, lugares)
    prazo = time.monotonic() + 5.0
    while time.monotonic() < prazo:
        servico.sup._vigia_dos_atalhos.conferida_em = float("-inf")
        if dict(servico.sup.atalhos_de_agora()) == {("l1", "Aperto curto"): MOD_E48}:
            break
        time.sleep(0.02)
    assert dict(servico.sup.atalhos_de_agora()) == {("l1", "Aperto curto"): MOD_E48}


def _par(atalhos):
    store = SimpleNamespace()
    ab_e48.definir_os_atalhos(store, atalhos)
    feitos = []
    tempo = [0.0]
    gerente = hotkey_daemon.HotkeyManager(
        on_next=lambda: None, atalhos_das_extensoes=lambda: atalhos,
        on_atalho_da_extensao=lambda de, mod, **_k: feitos.append((mod, tempo[0])),
        prazo_do_longo_s=lambda de: ab_e48.longo_s_de(store, de))
    return store, gerente, feitos


def _correr_e48(maos, atalhos, espaco=""):
    store, gerente, feitos = _par(atalhos)
    jogo = []
    for i, mao in enumerate([set(), *maos, *([set()] * 12)]):
        t = i * TIQUE
        gerente.observe(frozenset(mao), now=t, de=P2_E48)
        jogo.append(ab_e48.traduzir(store, P2_E48, frozenset(mao), 0, 0, t, espaco=espaco)[0])
    return jogo, [m for m, _ in feitos]


def _ticks(s):
    return round(s / TIQUE)


@pytest.mark.parametrize(("nome", "tiques", "atalho_feito", "ao_jogo"), [
    ("segurado sozinho", [{"create"}] * _ticks(0.8), ["a"], set()),
    ("tocado", [{"create"}] * _ticks(0.2), [], {"create"}),
    ("outro botão no meio",
     [{"create"}] * 10 + [{"create", "cross"}] * 30, [], {"create", "cross"}),
    ("chega apertado (sem tique solto antes)", None, [], {"create"}),
    ("o Cross solto e de volta no meio",
     [{"cross"}] * 3 + [{"cross", "create"}] * 8 + [{"create"}] * 3
     + [{"cross", "create"}] * 40, [], {"create", "cross"}),
    ("dois atalhos, o segundo no meio do primeiro",
     [{"create"}] * 10 + [{"create", "l1"}] * 40, [], {"create", "l1"}),
    ("o segundo atalho com o primeiro já disparado",
     [{"l1"}] * 40 + [{"l1", "create"}] * 40, ["b"], {"create"}),
])
def test_cada_aperto_ou_faz_o_atalho_ou_chega_ao_jogo(nome, tiques, atalho_feito, ao_jogo):
    atalhos = {("create", "Aperto longo"): "a", ("l1", "Aperto longo"): "b"}  # (noqa-acento)
    if tiques is None:
        store, gerente, feitos = _par(atalhos)
        jogo = []
        for i in range(_ticks(1.0)):
            gerente.observe(frozenset({"create"}), now=i * TIQUE, de=P2_E48)
            jogo.append(ab_e48.traduzir(store, P2_E48, frozenset({"create"}), 0, 0, i * TIQUE)[0])
        feito = [m for m, _ in feitos]
        assert all("create" in j for j in jogo)
    else:
        jogo, feito = _correr_e48(tiques, atalhos)
    assert feito == atalho_feito
    chegaram = set().union(*jogo) & {"create", "l1", "cross"}
    assert chegaram == ao_jogo


def test_o_botao_do_atalho_cancelado_chega_segurado_desde_o_outro():
    jogo, feito = _correr_e48([{"create"}] * 10 + [{"create", "cross"}] * 30,
                          {("create", "Aperto longo"): "a"})  # (noqa-acento)
    assert feito == []
    assert not any("create" in j for j in jogo[:11])
    assert all("create" in j for j in jogo[11:41])


def test_a_tabela_do_computador_tambem_cala_o_botao_do_atalho(monkeypatch):
    store = SimpleNamespace()
    ab_e48.definir_os_atalhos(store, {("create", "Aperto longo"): "a"})  # (noqa-acento)
    agora = [0.0]
    monkeypatch.setattr(mouse, "_agora", lambda: agora[0])
    assert ab_e48.alguma(store)

    def correr(segurado):
        saida = []
        for mao in [set(), *[{"create"}] * segurado, *[set()] * 10]:
            saida.append("create" in mouse._com_o_modo(store, P1_E48, frozenset(mao), 0, 0)[0])
            agora[0] += TIQUE
        return saida

    assert not any(correr(_ticks(0.8)))
    tocado = correr(_ticks(0.2))
    assert any(tocado) and not any(tocado[: 1 + _ticks(0.2)])


_ = casa


@pytest.fixture
def diario(monkeypatch):
    linhas = []

    class _Diario:
        def info(self, evento, **campos):
            linhas.append({"evento": evento, **campos})

        def __getattr__(self, _nome):
            return lambda *_a, **_k: None

    monkeypatch.setattr(atalhos, "logger", _Diario())
    monkeypatch.setattr(atalhos, "_MOTIVOS_DITOS", {})
    return linhas


def _roms(casa):
    pasta = casa / "Jogos" / "3DS"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def _rom(pasta, nome):
    rom = pasta / nome
    rom.write_bytes(b"\x00" * 16)
    return rom


def _leitura(casa, jogos, pastas):
    (casa / "jogos.json").write_text(
        json.dumps({"jogos": jogos, "pastas": [str(p) for p in pastas]}), encoding="utf-8")


def _jogo_e49(chave, rom, abrir=None):
    return {"chave": chave, "nome": chave.title(), "caminho": str(rom),
            "abrir": abrir if abrir is not None else ["emu", str(rom)], "janela": f"emu.{chave}"}


def _sem_atalho(diario):
    return {d["chave"]: d["motivo"] for d in diario if d["evento"] == "atalho_do_jogo_sem_atalho"}


def test_a_rom_achada_na_pasta_da_leitura_ganha_o_atalho(casa):
    pasta = _roms(casa)
    rom = _rom(pasta, "Zelda (US).3ds")
    _extensao(casa)
    _ligar_e8()
    _leitura(casa, [_jogo_e49("zelda", rom)], [pasta])
    _reler()
    campos = _campos(_atalho(casa, "zelda"))
    assert campos["Exec"] == f'{casa.parent / "bin" / "emu"} "{rom}"'
    assert campos["StartupWMClass"] == "emu.zelda"


@pytest.mark.parametrize("caso", ["fora", "link_para_fora", "outro_caminho", "na_caixa"])
def test_o_caminho_que_nao_e_a_rom_achada_fica_sem_atalho_e_o_diario_diz(casa, diario, caso):
    pasta = _roms(casa)
    (casa / "Downloads").mkdir()
    fora = _rom(casa / "Downloads", "x.3ds")
    if caso == "fora":
        jogo = _jogo_e49("a", fora)
        esperado = "fora das pastas"
    elif caso == "link_para_fora":
        link = pasta / "link.3ds"
        link.symlink_to(fora)
        jogo = _jogo_e49("a", link)
        esperado = "fora das pastas"
    elif caso == "outro_caminho":
        jogo = _jogo_e49("a", _rom(pasta, "certa.3ds"), ["emu", str(fora)])
        esperado = "não é a ROM que o leitor achou"
    else:
        dados = xdg_paths.mods_dados_dir() / "emu"
        dados.mkdir(parents=True, exist_ok=True)
        jogo = _jogo_e49("a", _rom(dados, "na-caixa.3ds"))
        pasta = xdg_paths.mods_dados_dir()
        esperado = "pasta que a caixa escreve"
    _extensao(casa)
    _ligar_e8()
    _leitura(casa, [jogo], [pasta])
    _reler()
    assert not _atalho(casa, "a").exists()
    assert esperado in _sem_atalho(diario)["a"]


def test_a_quebra_de_linha_recusa_na_regua_e_no_leitor(casa, diario):
    pasta = _roms(casa)
    torto = f"{pasta}/a\nb.3ds"
    assert porta.motivo_da_rom(torto, [str(pasta)]) is not None
    assert not porta.termos_do_abrir([torto], torto, [str(pasta)])
    _extensao(casa)
    _ligar_e8()
    _leitura(casa, [_jogo_e49("a", torto)], [pasta])
    _reler()
    assert not _atalho(casa, "a").exists()
    assert _sem_atalho(diario)["a"] == "o leitor não entrega o abrir do jogo"


def test_a_regua_recusa_o_arquivo_de_verdade_com_quebra_de_linha_a_pasta_e_o_relativo(casa):
    pasta = _roms(casa)
    torto = _rom(pasta, "a\nb.3ds")
    assert "quebra de linha" in (porta.motivo_da_rom(str(torto), [str(pasta)]) or "")
    assert not porta.termos_do_abrir([str(torto)], str(torto), [str(pasta)])
    uma_pasta = pasta / "uma-pasta.3ds"
    uma_pasta.mkdir()
    assert "não leva a um arquivo" in (porta.motivo_da_rom(str(uma_pasta), [str(pasta)]) or "")
    _rom(pasta, "certa.3ds")
    assert porta.motivo_da_rom("Jogos/3DS/certa.3ds", [str(pasta)]) is not None
    assert porta.motivo_da_rom(str(pasta / "certa.3ds"), [str(pasta)]) is None


def test_o_lancador_abrir_segue_recusando_todo_caminho(casa):
    rom = _rom(_roms(casa), "z.3ds")
    assert not porta.termos_do_abrir([str(rom)])
    assert porta.termos_do_abrir(["zelda_1.0"])
    assert porta.termos_do_abrir([str(rom)], str(rom), [str(rom.parent)])


def test_a_fonte_do_manifesto_vale_como_pasta_da_rom(casa):
    leitor = censo.LeitorPorProcesso("emu", "Emu", ("python3", "leitor.py"), casa,
                                     fontes=(".config/emu/roms", ".local/share/emu/*.db"))
    bloco = censo.LancadorDaModificacao("emu", "Emu", comandos=("emu",), leitor=leitor)
    pastas = atalhos.pastas_da_rom(bloco)
    assert str(casa / ".config/emu/roms") in pastas
    assert str(casa / ".local/share/emu") in pastas


def test_o_validar_diz_quantos_jogos_nao_ganhariam_atalho_e_por_que(casa):
    pasta = _roms(casa)
    fora = _rom(casa, "fora.3ds")
    _leitura(casa, [_jogo_e49("boa", _rom(pasta, "boa.3ds")), _jogo_e49("fora", fora)], [pasta])
    _extensao(casa)
    fonte = casa.parent / "fonte-emu"
    resultado = CliRunner().invoke(app, ["validar", str(fonte), "--ler-os-jogos"])
    assert resultado.exit_code == 0, resultado.output
    assert "1 de 2 jogos instalados da leitura não ganhariam o atalho" in resultado.output
    assert "Fora: a ROM está fora das pastas da leitura e das fontes." in resultado.output
    assert os.path.isdir(fonte)


def test_o_diario_diz_o_motivo_uma_vez_por_jogo_e_motivo(diario):
    bloco = censo.LancadorDaModificacao("emu", "Emu", comandos=("emu",))
    sem_abrir = censo.JogoDoLancador("a", "A", instalado=True)
    outro = censo.JogoDoLancador("a", "A", instalado=True, abrir=("outro",))
    for jogo in (sem_abrir, sem_abrir, outro, outro, sem_abrir):
        assert atalhos.texto_do_atalho(bloco, jogo) is None
    assert [d["motivo"] for d in diario if d["evento"] == "atalho_do_jogo_sem_atalho"] == [
        "o leitor não entrega o abrir do jogo", "o comando 'outro' não está em lancador.comandos"]


def _bloco_com(leitor_fontes=(), escritas=(), casa=None):
    pasta = casa or Path("/x")
    leitor = censo.LeitorPorProcesso("emu", "Emu", ("python3", "leitor.py"), pasta,
                                     fontes=leitor_fontes)
    fixador = (censo.FixadorPorProcesso("emu", "Emu", ("python3", "fixa.py"), pasta, escritas)
               if escritas else None)
    return censo.LancadorDaModificacao("emu", "Emu", comandos=("emu",), leitor=leitor,
                                       fixador=fixador, atalhos_dos_jogos=True)


def _ultima_leitura(monkeypatch, pastas):
    monkeypatch.setitem(censo._PASTAS_DA_ULTIMA_LEITURA, "emu", tuple(pastas))


def _rom_do_jogo(rom):
    return censo.JogoDoLancador("a", "A", instalado=True, caminho=Path(rom),
                                abrir=("emu", str(rom)))


@pytest.mark.parametrize("ampla", ["raiz", "casa", "acima_da_casa", "config"])
def test_a_pasta_ampla_demais_da_leitura_nao_e_cerca_da_rom(casa, monkeypatch, ampla):
    (casa / "Downloads").mkdir()
    rom = _rom(casa / "Downloads", "qualquer.3ds")
    if ampla == "config":
        (casa / ".config/qualquer").mkdir(parents=True)
        rom = _rom(casa / ".config/qualquer", "qualquer.3ds")
    pasta = {"raiz": "/", "casa": str(casa), "acima_da_casa": str(casa.parent),
             "config": str(casa / ".config")}[ampla]
    _ultima_leitura(monkeypatch, [pasta])
    comando, motivo = atalhos._o_exec_ou_o_motivo(_bloco_com(), _rom_do_jogo(rom), casa)
    assert comando is None
    assert "fora das pastas" in motivo


@pytest.mark.parametrize("pasta", ["/", "/usr", "/usr/share", "/etc", "/tmp", "/mnt",
                                   "/media/pessoa", "/run/media/pessoa", "/proc/self",
                                   "/sys/class", "/nao-existe/x"])
def test_a_cerca_recusa_a_raiz_o_sistema_e_o_que_esta_acima_dos_discos(casa, pasta):
    assert porta.pasta_ampla_demais(pasta, casa)


def test_a_cerca_aceita_a_pasta_de_jogos_e_a_pasta_do_emulador(casa):
    for boa in (casa / "Jogos", casa / "Jogos/3DS", casa / ".config/emu/roms",
                casa / ".local/share/emu", casa.parent / "outro-disco/Jogos"):
        boa.mkdir(parents=True, exist_ok=True)
        assert not porta.pasta_ampla_demais(str(boa), casa)
    for ruim in (casa / ".local/share/applications", casa / ".config/autostart",
                 casa / ".local", casa / ".config/emu/site-packages"):
        assert porta.pasta_ampla_demais(str(ruim), casa)


@pytest.mark.parametrize("de_quem", ["desta", "de_outra_ligada", "fonte_do_leitor"])
def test_a_rom_na_pasta_que_um_processo_de_extensao_escreve_fica_sem_atalho(
        casa, monkeypatch, de_quem):
    pasta = casa / ".config/emu"
    pasta.mkdir(parents=True)
    rom = _rom(pasta, "feita-pelo-fixador.3ds")
    if de_quem == "desta":
        bloco = _bloco_com(escritas=(".config/emu",), casa=casa)
        _ultima_leitura(monkeypatch, [str(pasta)])
    elif de_quem == "de_outra_ligada":
        bloco = _bloco_com(casa=casa)
        _ligar_a_outra(_com_a_peca("fixador", ".config/emu/*"))
        _ultima_leitura(monkeypatch, [str(pasta)])
    else:
        bloco = _bloco_com(leitor_fontes=(".config/emu",), escritas=(".config/emu/*.3ds",),
                           casa=casa)
        _ultima_leitura(monkeypatch, [])
    comando, motivo = atalhos._o_exec_ou_o_motivo(bloco, _rom_do_jogo(rom), casa)
    assert comando is None
    assert "escreve" in motivo


def test_o_exec_leva_o_realpath_da_rom(casa, monkeypatch):
    pasta = _roms(casa)
    rom = _rom(pasta, "jogo.3ds")
    link = pasta / "atalho-do-jogo.3ds"
    link.symlink_to(rom)
    _ultima_leitura(monkeypatch, [str(pasta)])
    comando, motivo = atalhos._o_exec_ou_o_motivo(_bloco_com(), _rom_do_jogo(link), casa)
    assert motivo == ""
    assert comando is not None and comando.endswith(f" {os.path.realpath(rom)}")
    assert "atalho-do-jogo" not in comando


def test_o_caminho_que_passa_pela_pasta_da_caixa_fica_sem_atalho(casa, monkeypatch):
    pasta = _roms(casa)
    rom = _rom(pasta, "jogo.3ds")
    dados = xdg_paths.mods_dados_dir() / "emu"
    dados.mkdir(parents=True, exist_ok=True)
    link = dados / "jogo.3ds"
    link.symlink_to(rom)
    _ultima_leitura(monkeypatch, [str(pasta)])
    assert porta.motivo_da_rom(str(link), [str(pasta)]) == (
        "a ROM está numa pasta que a caixa escreve")
    comando, motivo = atalhos._o_exec_ou_o_motivo(_bloco_com(), _rom_do_jogo(link), casa)
    assert comando is None and "caixa escreve" in motivo
    assert "«..»" in (porta.motivo_da_rom(f"{pasta}/../3DS/jogo.3ds", [str(pasta)]) or "")


def test_o_validar_so_le_os_jogos_com_o_pedido_e_sempre_na_caixa(casa, monkeypatch):
    chamadas = []
    real = censo.ler_por_processo

    def _espiao(leitor, **k):
        chamadas.append((leitor, k.get("bwrap", "padrão")))
        return real(replace(leitor, sem_caixa=True), bwrap=False)

    monkeypatch.setattr(censo, "ler_por_processo", _espiao)
    _leitura(casa, [_jogo_e49("boa", _rom(_roms(casa), "boa.3ds"))], [_roms(casa)])
    _extensao(casa)
    fonte = casa.parent / "fonte-emu"
    sem_pedido = CliRunner().invoke(app, ["validar", str(fonte)])
    assert sem_pedido.exit_code == 0, sem_pedido.output
    assert chamadas == []
    assert "--ler-os-jogos" in sem_pedido.output
    com_pedido = CliRunner().invoke(app, ["validar", str(fonte), "--ler-os-jogos"])
    assert com_pedido.exit_code == 0, com_pedido.output
    assert len(chamadas) == 1
    leitor, bwrap = chamadas[0]
    assert bwrap is True and leitor.sem_caixa is False
    assert "Os 1 jogos instalados da leitura ganham o atalho" in com_pedido.output


def test_o_validar_e_o_diario_limpam_o_texto_que_vem_da_extensao(casa, diario):
    pasta = _roms(casa)
    fora = _rom(casa, "fora.3ds")
    torto = {**_jogo_e49("fora", fora), "nome": "Jogo\x1b]0;dono\x07\x1b[31m‮X"}
    _leitura(casa, [torto], [pasta])
    _extensao(casa)
    fonte = casa.parent / "fonte-emu"
    resultado = CliRunner().invoke(app, ["validar", str(fonte), "--ler-os-jogos"])
    assert resultado.exit_code == 0, resultado.output
    assert "Jogo\ufffd]0;dono\ufffd\ufffd[31m\ufffdX: a ROM está fora" in resultado.output
    assert all(c.isprintable() or c == "\n" for c in resultado.output)

    bloco = censo.LancadorDaModificacao("emu", "Emu", comandos=("emu",))
    jogo = censo.JogoDoLancador("a", "A", instalado=True, abrir=("outro\x1b[2J" + "x" * 4000,))
    assert atalhos.texto_do_atalho(bloco, jogo) is None
    motivo = _sem_atalho(diario)["a"]
    assert all(c.isprintable() for c in motivo)
    assert len(motivo) <= atalhos.TAMANHO_DO_MOTIVO


def test_os_motivos_ditos_se_limpam_a_cada_releitura(casa, diario):
    bloco = censo.LancadorDaModificacao("emu", "Emu", comandos=("emu",), atalhos_dos_jogos=True)

    def _leitura_com(prefixo):
        jogos = [censo.JogoDoLancador(f"{prefixo}{i}", "A", instalado=True, abrir=("outro",))
                 for i in range(50)]
        return censo.BibliotecaDoLancador("Emu", censo.LIDO, None, jogos, [])

    for rodada in range(5):
        atalhos.manter(bloco, _leitura_com(f"r{rodada}-"), lar=casa)
    assert sum(len(x) for x in atalhos._MOTIVOS_DITOS.values()) == 50
    antes = len(diario)
    atalhos.manter(bloco, _leitura_com("r4-"), lar=casa)
    assert len(diario) == antes




_ate_e50, _supervisor_e50, _ligar_vendo = _base._ate, _base._supervisor, _base._ligar_vendo


_manifesto_e50 = _base._manifesto


_NA_CAIXA_E50 = "/run/dbus/system_bus_socket"


_SONDA_E50 = textwrap.dedent('''
    import json, os, time
    import gi
    gi.require_version("Gio", "2.0")
    from gi.repository import Gio, GLib
    saida = {"endereco": os.environ.get("DBUS_SYSTEM_BUS_ADDRESS", "")}
    c = Gio.DBusConnection.new_for_address_sync(
        saida["endereco"],
        Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT
        | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
        None, None)
    sinais = []
    c.signal_subscribe("org.bluez", None, None, None, None, Gio.DBusSignalFlags.NONE,
                       lambda _c, _r, caminho, interface, nome, _p: sinais.append(
                           f"{caminho} {interface}.{nome}"))

    def chamar(destino, caminho, interface, chamada, parametros=None):
        try:
            c.call_sync(destino, caminho, interface, chamada, parametros, None,
                        Gio.DBusCallFlags.NONE, 5000, None)
            return "ok"
        except GLib.Error as erro:
            return erro.message.rsplit(".", 1)[-1][:40]

    r = c.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                    "ListNames", None, None, Gio.DBusCallFlags.NONE, 5000, None)
    saida["nomes"] = [n for n in r.unpack()[0] if not n.startswith(":")]
    V = GLib.Variant
    saida["objetos"] = chamar("org.bluez", "/", "org.freedesktop.DBus.ObjectManager",
                              "GetManagedObjects")
    saida["procurar"] = chamar("org.bluez", "/org/bluez/hci9", "org.bluez.Adapter1",
                               "StartDiscovery")
    saida["esquecer"] = chamar("org.bluez", "/org/bluez/hci9", "org.bluez.Adapter1",
                               "RemoveDevice", V("(o)", ("/org/bluez/hci9/dev_00_00_00_00_00_00",)))
    saida["desligar"] = chamar("org.bluez", "/org/bluez/hci9", "org.freedesktop.DBus.Properties",
                               "Set", V("(ssv)", ("org.bluez.Adapter1", "Powered", V("b", False))))
    saida["logind"] = chamar("org.freedesktop.login1", "/org/freedesktop/login1",
                             "org.freedesktop.DBus.Peer", "Ping")
    dados = os.environ["HEFESTO_MOD_DADOS"]
    open(os.path.join(dados, "ouvindo"), "w").close()
    contexto, fim = GLib.MainContext.default(), time.monotonic() + 5
    while time.monotonic() < fim and not any("InterfacesAdded" in s for s in sinais):
        contexto.iteration(False)
        time.sleep(0.02)
    saida["sinais"] = sinais
    with open(os.path.join(dados, "relato.json"), "w") as f:
        json.dump(saida, f)
    while True:
        time.sleep(1)
''')


def _manifesto_do_bluetooth():
    return Manifesto.model_validate({
        "id": "exemplo", "nome": "Exemplo", "versao": "0.1.0", "api": ">=1,<3",
        "licenca": "MIT", "tipos": ["processo"], "processo": {"executar": ["python3", "m.py"]},
        "permissoes": ["bluetooth"],
    })


def _caixa_e50(base, bluez=None):
    for pasta in ("fonte", "dados", "casa"):
        (base / pasta).mkdir(exist_ok=True)
    porta = base / "porta.sock"
    porta.touch()
    return sup.comando_na_caixa(
        bwrap=shutil.which("bwrap") or "bwrap", comando=["true"], codigo=base / "fonte",
        dados=base / "dados", porta=porta, manifesto=_manifesto_do_bluetooth(),
        casa=base / "casa", execucao=(), bluez=bluez)


def test_a_linha_montada_nao_traz_o_run_dbus(curto):
    assert "/run/dbus" not in sup.DEVOLVIDO_COM_A_PERMISSAO["bluetooth"]
    sem_proxy = _caixa_e50(curto)
    assert "/run/dbus" not in sem_proxy and _NA_CAIXA_E50 not in sem_proxy
    soquete = str(curto / "bluez.sock")
    com_proxy = _caixa_e50(curto, bluez=soquete)
    assert "/run/dbus" not in com_proxy
    i = com_proxy.index(_NA_CAIXA_E50)
    assert com_proxy[i - 2:i + 1] == ["--bind", soquete, _NA_CAIXA_E50]


def test_o_filtro_do_bluez_nao_traz_o_que_desliga_ou_esquece():
    filtro = " ".join(sup.FILTRO_DO_BLUEZ)
    assert "--filter" in sup.FILTRO_DO_BLUEZ and "--talk" not in filtro
    for fica in ("Adapter1.StartDiscovery", "Adapter1.StopDiscovery", "Device1.Connect",
                 "Device1.Disconnect", "ObjectManager.GetManagedObjects",
                 "GattCharacteristic1.WriteValue"):
        assert fica in filtro
    for fora in ("RemoveDevice", "Properties.Set", "Device1.Pair", "login1", "NetworkManager"):
        assert fora not in filtro


def _tem_o_proxy():
    return shutil.which("xdg-dbus-proxy") is not None and bm.ha_dbus_daemon()


@pytest.mark.skipif(not _tem_o_proxy(), reason="sem xdg-dbus-proxy, dbus-daemon ou Gio")
def test_de_dentro_da_caixa_so_o_bluez_responde(curto, lar_e1, monkeypatch):
    exigir_caixa_do_bwrap()
    pasta = curto / "fonte-exemplo"
    pasta.mkdir()
    corpo = _manifesto_e50(permissoes=["bluetooth"])
    (pasta / "hefesto-mod.json").write_text(json.dumps(corpo), encoding="utf-8")
    (pasta / "mod.py").write_text(_SONDA_E50, encoding="utf-8")
    instalar(str(pasta), lugares=lar_e1)
    _ligar_vendo("exemplo", lar_e1)
    (curto / "bus").mkdir()
    with bm.BluezParticular(curto / "bus") as bluez:
        monkeypatch.setenv("DBUS_SYSTEM_BUS_ADDRESS", bluez.endereco)
        sistema = bluez.outro_cliente()
        sistema.chamar("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                       "RequestName", sistema.GLib.Variant("(su)", ("org.freedesktop.login1", 0)))
        sup_ = _supervisor_e50(lar_e1)
        visto = {}
        proxies = []

        async def corrida():
            await sup_.iniciar()
            try:
                await _ate_e50(lambda: (lar_e1.dados / "exemplo" / "ouvindo").exists(), prazo=20.0)
                variante = bluez.bluez.GLib.Variant
                bluez.bluez.conexao.emit_signal(
                    None, "/", "org.freedesktop.DBus.ObjectManager", "InterfacesAdded",
                    variante("(oa{sa{sv}})", ("/org/bluez/hci9/dev_AA_BB_CC_00_00_01", {
                        "org.bluez.Device1": {"Name": variante("s", "Exemplo")}})))
                await _ate_e50(lambda: (lar_e1.dados / "exemplo" / "relato.json").exists(), prazo=20.0)
                visto.update(json.loads((lar_e1.dados / "exemplo" / "relato.json").read_text()))
                vigiada = sup_._vigiadas["exemplo"]
                assert vigiada.proxy is not None
                proxies.append(vigiada.proxy.pid)
            finally:
                await sup_.parar()

        asyncio.run(corrida())
        metodos = [c[3] for c in bluez.chamadas]
    assert visto["endereco"] == f"unix:path={_NA_CAIXA_E50}"
    assert "org.bluez" in visto["nomes"] and "org.freedesktop.login1" not in visto["nomes"]  # type: ignore[operator]
    assert (visto["objetos"], visto["procurar"]) == ("ok", "ok")
    assert visto["esquecer"] == "AccessDenied" and visto["desligar"] == "AccessDenied"
    assert visto["logind"] in ("AccessDenied", "ServiceUnknown")
    assert "RemoveDevice" not in metodos and "Set" not in metodos
    assert "StartDiscovery" in metodos
    sinais = visto["sinais"]
    assert isinstance(sinais, list)
    assert "/ org.freedesktop.DBus.ObjectManager.InterfacesAdded" in sinais
    assert "/org/bluez/hci9 org.freedesktop.DBus.Properties.PropertiesChanged" in sinais
    with pytest.raises(ProcessLookupError):
        os.kill(proxies[0], 0)


_PROXY_DE_MENTIRA = textwrap.dedent('''\
    #!{python}
    import os, sys, time
    fd = int(next(a for a in sys.argv if a.startswith("--fd="))[5:])
    open({pid!r}, "w").write(str(os.getpid()))
    os.write(fd, b"x")
    time.sleep(600)
''')


def test_a_abertura_que_falha_depois_do_proxy_o_solta(curto, lar_e1):
    pasta = curto / "fonte-exemplo"
    pasta.mkdir()
    corpo = _manifesto_e50(permissoes=["bluetooth"])
    (pasta / "hefesto-mod.json").write_text(json.dumps(corpo), encoding="utf-8")
    (pasta / "mod.py").write_text("import time\ntime.sleep(60)\n", encoding="utf-8")
    instalar(str(pasta), lugares=lar_e1)
    _ligar_vendo("exemplo", lar_e1)
    marca = curto / "pid-do-proxy"
    proxy = curto / "proxy-de-mentira"
    proxy.write_text(_PROXY_DE_MENTIRA.format(python=sys.executable, pid=str(marca)),
                     encoding="utf-8")
    proxy.chmod(0o700)
    sup_ = _supervisor_e50(lar_e1, bwrap=shutil.which("bwrap") or "/usr/bin/bwrap",
                       proxy_dbus=str(proxy), systemd_run=str(curto / "sem-systemd-run"))

    async def corrida():
        await sup_.iniciar()
        try:
            await _ate_e50(lambda: (e := sup_.estado_de("exemplo")) is not None
                       and e.estado == "parou")
            assert marca.exists()
            assert sup_._vigiadas["exemplo"].proxy is None
            with pytest.raises(ProcessLookupError):
                os.kill(int(marca.read_text()), 0)
        finally:
            await sup_.parar()

    asyncio.run(corrida())


def test_sem_o_proxy_a_extensao_com_bluetooth_recusa(curto, lar_e1):
    pasta = curto / "fonte-exemplo"
    pasta.mkdir()
    corpo = _manifesto_e50(permissoes=["bluetooth"])
    (pasta / "hefesto-mod.json").write_text(json.dumps(corpo), encoding="utf-8")
    (pasta / "mod.py").write_text("import time\ntime.sleep(60)\n", encoding="utf-8")
    instalar(str(pasta), lugares=lar_e1)
    _ligar_vendo("exemplo", lar_e1)
    sup_ = _supervisor_e50(lar_e1, bwrap="/usr/bin/bwrap", procurar_proxy_dbus=False)

    async def corrida():
        await sup_.reconciliar()
        estado = sup_.estado_de("exemplo")
        assert estado is not None and estado.estado == "recusada"
        assert estado.motivo == sup.FALTA_O_PROXY_DO_BLUETOOTH
        assert not sup_._vigiadas

    asyncio.run(corrida())


Gtk: Any = None
ponte_da_tela: Any = None


@pytest.fixture
def gtk_e51():
    global Gtk, ponte_da_tela
    exigir_gi_real("importa `interface.janela`, que carrega o GTK")
    import importlib

    ponte_da_tela = importlib.import_module("hefesto_dualsense4unix.interface.janela")
    Gtk = importlib.import_module("gi.repository.Gtk")


EXEMPLO = """\
.quadro { opacity: 0.5; }
headerbar button.fechar { background: #ff0000; border-radius: 50%; }
headerbar .title { font-weight: bold !important; }
@media (min-width: 1px) { headerbar .subtitle { color: #00ff00; } }
"""


@pytest.mark.parametrize(("css", "curta"), [
    ("headerbar { opacity: 0; }", "Linha 1: opacity na barra"),
    ("headerbar .title { color: transparent; }", "Linha 1: letra invisível"),
    ("headerbar button { margin: -30px; }", "Linha 1: medida negativa"),
    ("\nheaderbar { min-height: 200px; }", "Linha 2: grande demais"),
])
def test_a_regua_nao_deixa_a_barra_sem_saida(css, curta):
    with pytest.raises(meu_css.CssRecusadoError) as recusa:
        meu_css.aplicar(css)
    assert recusa.value.curta == curta


def test_so_as_regras_headerbar_do_topo_vao_para_a_barra():
    folha = meu_css.aplicar(EXEMPLO)
    assert meu_css.regras_da_janela(folha) == (
        ("headerbar button.fechar", "background:#ff0000"),
        ("headerbar button.fechar", "border-radius:50%"),
        ("headerbar .title", "font-weight:bold"),
    )


@pytest.mark.usefixtures("gtk_e51")
def test_o_token_do_tema_vira_a_cor_e_o_que_o_gtk_nao_entende_sai():
    folha = meu_css.aplicar("headerbar button.fechar { background: var(--red); color: banana; }")
    texto = ponte_da_tela.css_da_barra_de_quem_usa(folha, ":root{--red:#123456 !important;}")
    assert texto == "headerbar button.fechar { background:#123456; }"


@pytest.fixture
def barra(gtk_e51):
    provedor = Gtk.CssProvider()
    barra, botoes = ponte_da_tela.montar_a_barra("Hefesto", "", lambda *_: None)
    janela = Gtk.OffscreenWindow()
    janela.add(barra)
    janela.show_all()
    tela = barra.get_screen()
    Gtk.StyleContext.add_provider_for_screen(tela, provedor, Gtk.STYLE_PROVIDER_PRIORITY_USER)
    try:
        yield barra, botoes, provedor
    finally:
        Gtk.StyleContext.remove_provider_for_screen(tela, provedor)
        janela.destroy()


def _fundo_e51(botao):
    fim = time.monotonic() + 0.3
    while time.monotonic() < fim:
        while Gtk.events_pending():
            Gtk.main_iteration()
        time.sleep(0.01)
    contexto = botao.get_style_context()  # type: ignore[attr-defined]
    return contexto.get_property("background-color", contexto.get_state()).to_string()


def test_o_css_pinta_o_botao_e_desligar_devolve_o_padrao(barra):
    _barra, botoes, provedor = barra
    fechar, minimizar = botoes["fechar"], botoes["minimizar"]
    assert fechar.get_style_context().has_class("fechar")
    padrao = _fundo_e51(fechar)
    ponte_da_tela.vestir_a_barra_de_quem_usa(provedor, meu_css.aplicar(EXEMPLO))
    assert _fundo_e51(fechar) == "rgb(255,0,0)"
    assert _fundo_e51(minimizar) == padrao
    ponte_da_tela.vestir_a_barra_de_quem_usa(provedor, "")
    assert _fundo_e51(fechar) == padrao


@pytest.mark.usefixtures("gtk_e51")
def test_ligar_e_desligar_o_css_repinta_a_barra_sem_reabrir():
    class PonteDeMentira:
        meu_css = ""

        def trocar_o_tema(self, _folha, meu=None):
            if meu is not None:
                self.meu_css = meu

    vista = SimpleNamespace(ponte=PonteDeMentira(), _cor_da_barra=Gtk.CssProvider(),
                            _barra_de_quem_usa=Gtk.CssProvider())
    ponte_da_tela.JanelaDaAba.trocar_o_tema(vista, "", meu_css.aplicar(EXEMPLO))
    assert "button.fechar" in vista._barra_de_quem_usa.to_string()
    ponte_da_tela.JanelaDaAba.trocar_o_tema(vista, "", "")
    assert vista._barra_de_quem_usa.to_string().strip() == ""


_FRASE = "O comando de desfazer de «Exemplo» não rodou: não foi aceito."


def _casa():
    return Path(os.environ["HOME"])


def _marca():
    return _casa() / "desfazer-rodou"


def _fonte_e52(base, versao="0.1.0", script="desfaz.sh"):
    pasta = _fonte_e3(base, versao=versao, desfazer=["sh", script])
    (pasta / script).write_text(f'#!/bin/sh\necho "{script}" >> "$HOME/desfazer-rodou"\n',
                                encoding="utf-8")
    return pasta


def test_a_frase_do_sim_cita_o_desfazer(lar_e3, tmp_path):
    instalar(str(_fonte_e52(tmp_path)), lugares=lar_e3)
    manifesto = manifesto_instalado("exemplo", lugares=lar_e3)
    assert frase_do_preparo(manifesto) == (
        "Roda `sh prepara.sh` e, ao ser removida, `sh desfaz.sh` fora da caixa, "
        "com acesso à sua pasta pessoal.")
    sem = manifesto.model_copy(update={"desfazer": None})
    assert frase_do_preparo(sem) == (
        "Roda `sh prepara.sh` fora da caixa, com acesso à sua pasta pessoal.")


def test_a_linha_de_comando_mostra_o_desfazer_antes_do_sim(lar_e3, tmp_path):
    instalar(str(_fonte_e52(tmp_path)), lugares=lar_e3)
    saida = CliRunner().invoke(cmd_mod.app, ["ligar", "exemplo"], input="n\n").output
    assert "ao ser removida, `sh desfaz.sh`" in saida


def test_o_sim_grava_o_desfazer_aceito(lar_e3, tmp_path):
    instalar(str(_fonte_e52(tmp_path)), lugares=lar_e3)
    assert _entrada(lar_e3).desfazer_aceito == []
    _ligar(lar_e3)
    assert _entrada(lar_e3).desfazer_aceito == ["sh", "desfaz.sh"]


def test_a_versao_que_troca_so_o_desfazer_pede_o_sim_de_novo(lar_e3, tmp_path):
    fonte = _fonte_e52(tmp_path)
    instalar(str(fonte), lugares=lar_e3)
    _ligar(lar_e3)

    _fonte_e52(tmp_path, versao="0.2.0", script="outro.sh")
    assert not instalar(str(fonte), lugares=lar_e3, sozinha=True).trocou
    entrada = _entrada(lar_e3)
    assert entrada.versao == "0.1.0" and entrada.versao_esperando == "0.2.0"
    assert entrada.motivo_da_espera == "A versão 0.2.0 traz um preparo novo."
    assert entrada.desfazer_aceito == ["sh", "desfaz.sh"]

    atualizar("exemplo", lugares=lar_e3)
    assert _entrada(lar_e3).desfazer_aceito == ["sh", "outro.sh"]


def test_o_desfazer_aceito_roda_na_remocao(lar_e3, tmp_path):
    instalar(str(_fonte_e52(tmp_path)), lugares=lar_e3)
    _ligar(lar_e3)
    dito = []
    assert remover("exemplo", lugares=lar_e3, avisar=dito.append) == []
    assert _marca().read_text(encoding="utf-8") == "desfaz.sh\n"
    assert dito == []


def test_o_desfazer_diferente_do_aceito_nao_roda_e_o_remover_diz_a_frase(lar_e3, tmp_path):
    instalar(str(_fonte_e52(tmp_path)), lugares=lar_e3)
    _ligar(lar_e3)
    registro = ler_registro(lar_e3.registro)
    registro["exemplo"].desfazer_aceito = ["sh", "outro.sh"]
    gravar_registro(lar_e3.registro, registro)

    dito = []
    assert remover("exemplo", lugares=lar_e3, avisar=dito.append) == []
    assert not _marca().exists()
    assert dito == [_FRASE]
    assert not (lar_e3.codigo / "exemplo").exists() and "exemplo" not in ler_registro(lar_e3.registro)
    assert any(_FRASE.rstrip(".").replace(" de «Exemplo»", "") in linha.texto
               for linha in ler_o_diario_da_extensao("exemplo", lugares=lar_e3))


def test_registro_antigo_sem_o_campo_nao_roda(lar_e3, tmp_path):
    instalar(str(_fonte_e52(tmp_path)), lugares=lar_e3)
    _ligar(lar_e3)
    bruto = json.loads(lar_e3.registro.read_text(encoding="utf-8"))
    for linha in bruto["mods"]:
        linha.pop("desfazer_aceito")
        linha["aceite_anterior"] = None
    lar_e3.registro.write_text(json.dumps(bruto), encoding="utf-8")
    assert "desfazer_aceito" not in lar_e3.registro.read_text(encoding="utf-8")
    assert _entrada(lar_e3).desfazer_aceito == []

    dito = []
    assert remover("exemplo", lugares=lar_e3, avisar=dito.append) == []
    assert not _marca().exists()
    assert dito == [_FRASE]


_MESA = (("aa:bb:cc:dd:ee:01", "USB"), ("AA-BB-CC-DD-EE-02", "BT"),
         ("aa:bb:cc:dd:ee:03", "BT"), ("aa:bb:cc:dd:ee:04", "USB"))


def _escrever_o_diario(lugares, mod_id, linhas):
    pasta = lugares.pasta_do_diario(mod_id)
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / DIARIO_DA_MODIFICACAO).write_text("\n".join(linhas) + "\n", encoding="utf-8")


def _folha(carga):
    return carga["blocos"][f"#{exp.ID_DA_JANELA_DO_DIARIO}"]


def _linhas_e53(folha):
    return re.findall(
        r'<div class="lc-linha"><span><code>([^<]*)</code></span>'
        r'<span class="lc-val">([^<]*)</span>', folha)


def test_o_menu_ganha_o_diario_entre_as_permissoes_e_o_remover():
    html = exp.menu_html("toque")
    rotulos = re.findall(r">([^<]+)</(?:a|button)>", html)
    assert rotulos == ["Atualizar", "Ver permissões", "Diário", "Remover"]
    assert (f'<a class="btn mini" href="{exp.JANELA_DO_DIARIO}" '
            'data-gesto="mais-da-modificacao" data-v="toque:diario">Diário</a>') in html
    acoes = [a for a, _ in exp.ACOES_DO_MENU]
    assert acoes[1:4] == ["permissoes", "diario", "remover"]


def test_o_menu_do_configurar_e_o_do_lancador_de_fabrica_tambem_o_trazem():
    assert "Diário" in exp.menu_html("toque", fecha=True)
    assert 'data-onde="conf"' in exp.menu_html("toque", fecha=True).split("Diário")[0].split(
        "<a ")[-1]
    assert "Diário" in exp.menu_html("steam", apagado=True)


def test_a_janela_do_desenho_tem_a_forma_escolhida():
    janela = exp.janela_do_diario(exp.diario_miolo_html("Minha extensão", exp.DIARIO_DO_DESENHO))
    assert janela.startswith('<div class="tela-nova" id="diario">')
    assert f'id="{exp.ID_DA_JANELA_DO_DIARIO}"' in janela
    assert "Diário · Minha extensão" in janela
    assert len(_linhas_e53(janela)) == 7 == len(exp.DIARIO_DO_DESENHO)
    assert janela.index("<code>05/11 23:44</code>") < janela.index('class="tn-rod"')
    assert janela.rstrip().endswith("</div>") and '<a class="btn" href="#">Fechar</a>' in janela
    assert '<div class="tela-nova" id="diario">' in exp.telas()


def test_o_clique_em_diario_abre_a_janela_com_o_que_a_extensao_registrou(lar, ctx, tmp_path):
    a07 = _a07()
    _instalar(ctx, _fonte(tmp_path))
    _escrever_o_diario(lar, "toque", [
        "2026-11-05 21:02:10 Apresentou-se ao Hefesto",
        "2026-11-05 23:44:59 O processo parou: o Hefesto pediu"])
    carga = a07.mais_da_modificacao(ctx, {"v": "toque:diario"}, _Ponte())
    linhas = _linhas_e53(_folha(carga))
    assert ("05/11 23:44", "O processo parou: o Hefesto pediu") in linhas
    assert ("05/11 21:02", "Apresentou-se ao Hefesto") in linhas
    assert "Diário · Toque" in _folha(carga)
    assert a07._MEXIDA.menu == "toque" and a07._MEXIDA.remover == ""


def test_o_gesto_de_ligar_e_desligar_aparece_em_frase(lar, ctx, tmp_path):
    a07 = _a07()
    _instalar(ctx, _fonte(tmp_path))
    a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    textos = [t for _h, t in _linhas_e53(_folha(a07.mais_da_modificacao(
        ctx, {"v": "toque:diario"}, _Ponte())))]
    assert (textos[:3] == ["Desligada na chave da aba Experimental",
                          "Ligada na chave da aba Experimental", "Instalada"])
    assert not any("→" in t or "[gesto]" in t or "por=" in t for t in textos)


def test_o_diario_diz_quem_desligou_a_tela_a_linha_de_comando_ou_o_hefesto(lar):
    anotar_o_gesto(lar, "desligar", ["toque"], por="tela")
    anotar_o_gesto(lar, "ligar", ["toque"], por="comando")
    anotar_o_gesto(lar, "desligar", ["toque"])
    anotar_o_gesto(lar, "desligar", ["toque"], por="inventado")
    textos = [x.texto for x in ler_o_diario_da_extensao("toque", lugares=lar)]
    assert (textos == ["Desligada", "Desligada", "Ligada pela linha de comando",
                      "Desligada na chave da aba Experimental"])


def test_o_gesto_de_outra_extensao_nao_entra_no_diario(lar, ctx, tmp_path):
    a07 = _a07()
    _instalar(ctx, _fonte(tmp_path))
    _instalar(ctx, _fonte(tmp_path, "luz", nome="Luz"))
    a07.ligar_modificacao(ctx, {"v": "luz"}, _Ponte())
    textos = [t for _h, t in _linhas_e53(_folha(a07.mais_da_modificacao(
        ctx, {"v": "toque:diario"}, _Ponte())))]
    assert textos == ["Instalada"]


def test_o_endereco_de_cada_controle_sai_mascarado_na_mesa_mista(lar, ctx, tmp_path):
    a07 = _a07()
    _instalar(ctx, _fonte(tmp_path))
    ctx.mesa[:] = [{"uniq": u, "via": via} for u, via in _MESA]
    _escrever_o_diario(lar, "toque", [
        f"2026-11-05 21:0{i}:00 Aparelho {i + 1} conectado por {via} {u}"
        for i, (u, via) in enumerate(_MESA)])
    folha = _folha(a07.mais_da_modificacao(ctx, {"v": "toque:diario"}, _Ponte()))
    textos = [t for _h, t in _linhas_e53(folha)]
    assert len(textos) == 5
    for uniq, _via in _MESA:
        assert uniq.lower().replace("-", ":") not in folha.lower().replace("-", ":")
    assert sum("00:00" in t.lower().replace("-", ":") for t in textos) == 4


def test_o_endereco_em_bytes_soltos_sai_mascarado_pelo_dono(lar, ctx, tmp_path):
    a07 = _a07()
    _instalar(ctx, _fonte(tmp_path))
    ctx.mesa[:] = [{"uniq": u, "via": via} for u, via in _MESA]
    soltos = [" ".join(re.split("[:-]", u)) for u, _via in _MESA]
    _escrever_o_diario(lar, "toque", [
        f"2026-11-05 21:0{i}:00 Aparelho {i + 1} visto como {solto}"
        for i, solto in enumerate(soltos)])
    folha = _folha(a07.mais_da_modificacao(ctx, {"v": "toque:diario"}, _Ponte())).lower()
    for solto in soltos:
        assert solto.lower() not in folha


def test_a_mais_nova_vem_primeiro_e_o_teto_corta_as_velhas(lar, tmp_path):
    _escrever_o_diario(lar, "toque", [f"2026-11-05 10:{m:02d}:00 linha {m}" for m in range(30)])
    lidas = ler_o_diario_da_extensao("toque", lugares=lar, linhas=5)
    assert [x.texto for x in lidas] == [f"linha {m}" for m in (29, 28, 27, 26, 25)]
    assert lidas[0].hora == "05/11 10:29"


def test_a_pilha_sem_hora_herda_a_da_linha_de_cima(lar):
    _escrever_o_diario(lar, "toque", [
        "2026-11-05 10:00:00 Traceback (most recent call last):", "  File \"x.py\", line 1"])
    assert [x.texto for x in ler_o_diario_da_extensao("toque", lugares=lar)] == [
        'File "x.py", line 1', "Traceback (most recent call last):"]


def test_sem_diario_a_janela_abre_vazia_e_nao_levanta(lar, ctx, tmp_path):
    a07 = _a07()
    _instalar(ctx, _fonte(tmp_path))
    lar.diario_dos_gestos.unlink(missing_ok=True)
    folha = _folha(a07.mais_da_modificacao(ctx, {"v": "toque:diario"}, _Ponte()))
    assert "lc-linha" not in folha and "Diário · Toque" in folha


def test_diario_que_e_link_para_fora_nao_e_lido(lar, tmp_path):
    alheio = tmp_path / "alheio.txt"
    alheio.write_text("2026-11-05 10:00:00 segredo\n", encoding="utf-8")
    pasta = lar.pasta_do_diario("toque")
    pasta.mkdir(parents=True)
    (pasta / DIARIO_DA_MODIFICACAO).symlink_to(alheio)
    assert ler_o_diario_da_extensao("toque", lugares=lar) == []


def test_id_que_nao_e_de_extensao_recusa(lar):
    from hefesto_dualsense4unix.mods.instalador import (
        InstalacaoRecusadaError,
        ler_o_diario_da_extensao,
    )

    with pytest.raises(InstalacaoRecusadaError):
        ler_o_diario_da_extensao("../fora", lugares=lar)


ctx_e54 = base.ctx


lar_e54 = base.lar


_AGORA = 1_000_000.0


def _estado_e54(lar_e54, **linhas):
    lar_e54.estado.parent.mkdir(parents=True, exist_ok=True)
    lar_e54.estado.write_text(json.dumps({"mods": linhas}), encoding="utf-8")


def _doctor(agora=None):
    return cmd_doctor._linhas_das_extensoes(agora)


def _listar():
    saida = CliRunner().invoke(cm.app, ["listar"], env={"COLUMNS": "400"})
    assert saida.exit_code == 0, saida.output
    return re.sub(r"\s+", " ", saida.output)


def _instalada_e54(a07, ctx_e54, tmp_path, mod_id="toque", **mais):
    _instalar(ctx_e54, _fonte(tmp_path, mod_id, nome=mod_id.capitalize(), **mais))


def test_a_ligada_e_viva_diz_viva_nos_dois(lar_e54, ctx_e54, tmp_path):
    a07 = _a07()
    _instalada_e54(a07, ctx_e54, tmp_path)
    a07.ligar_modificacao(ctx_e54, {"v": "toque"}, _Ponte())
    _estado_e54(lar_e54, toque={"estado": "rodando", "pid": 1234})
    assert ("[ OK ]", "extensão Toque (toque): ligada e viva") in _doctor()
    assert "toque" in _listar() and "rodando" in _listar()


def test_a_ligada_que_parou_diz_o_motivo_e_a_ultima_linha(lar_e54, ctx_e54, tmp_path):
    a07 = _a07()
    _instalada_e54(a07, ctx_e54, tmp_path)
    a07.ligar_modificacao(ctx_e54, {"v": "toque"}, _Ponte())
    _estado_e54(lar_e54, toque={"estado": "parou", "motivo": "Caiu (código 1).",
                        "ultima_linha": "ModuleNotFoundError: websockets"})
    tag, frase = next(x for x in _doctor() if "(toque)" in x[1])
    assert tag == "[WARN]"
    assert frase.endswith("ligada, mas o processo parou: Caiu (código 1). "
                          "ModuleNotFoundError: websockets")
    assert "parou" in _listar()


def test_a_desligada_por_gesto_diz_quando_nos_dois(lar_e54, ctx_e54, tmp_path):
    a07 = _a07()
    _instalada_e54(a07, ctx_e54, tmp_path)
    a07.ligar_modificacao(ctx_e54, {"v": "toque"}, _Ponte())
    a07.ligar_modificacao(ctx_e54, {"v": "toque"}, _Ponte())
    quando = time.strftime("%d/%m %H:%M")
    assert ("[INFO]", f"extensão Toque (toque): desligada por gesto em {quando}") in _doctor()
    assert f"desligada por gesto em {quando}" in _listar()


def test_a_que_espera_o_sim_diz_que_espera_nos_dois(lar_e54, ctx_e54, tmp_path):
    a07 = _a07()
    _instalada_e54(a07, ctx_e54, tmp_path, permissoes=("ler:estado",))
    (_tag, frase) = next(x for x in _doctor() if "(toque)" in x[1])
    assert "espera o sim" in frase
    assert "espera o sim" in _listar() and "por gesto" not in _listar()


def test_a_instalada_sem_pedido_diz_que_nao_foi_ligada(lar_e54, ctx_e54, tmp_path):
    a07 = _a07()
    _instalada_e54(a07, ctx_e54, tmp_path)
    esperada = ("[INFO]", "extensão Toque (toque): desligada, instalada e ainda não ligada")
    assert esperada in _doctor()


def test_o_preparo_que_falhou_vira_aviso(lar_e54, ctx_e54, tmp_path):
    from hefesto_dualsense4unix.mods.instalador import mudar_o_registro

    a07 = _a07()
    _instalada_e54(a07, ctx_e54, tmp_path)

    def _falha(registro):
        registro["toque"].motivo_do_preparo = "O preparo de «Toque» falhou (código 3): sem rede."

    mudar_o_registro(lar_e54, _falha)
    assert ("[WARN]", "extensão Toque (toque): desligada, o preparo falhou: O preparo de «Toque» "
            "falhou (código 3): sem rede.") in _doctor()


def test_a_conta_da_porta_sai_por_motivo_e_sem_endereco(lar_e54, ctx_e54, tmp_path):
    a07 = _a07()
    _instalada_e54(a07, ctx_e54, tmp_path)
    a07.ligar_modificacao(ctx_e54, {"v": "toque"}, _Ponte())
    _estado_e54(lar_e54, toque={"estado": "rodando", "recusas": {
        "total": 31, "por_motivo": {"-32010": 25, "-32014": 6}, "motivo": -32010, "em": _AGORA - 5,
        "frase": "falta a permissão escrever:luz no controle AA:BB:CC:DD:EE:03."}})
    linhas = _doctor(_AGORA)
    (_tag, frase) = next(x for x in linhas if "recusou" in x[1])
    assert "31 pedidos no último minuto" in frase
    assert "sem a permissão 25" in frase and "passou do teto da porta 6" in frase
    assert "AA:BB:CC:DD:EE:03" not in frase and "aa:bb:cc:dd:ee:03" not in frase.lower()
    assert "00:00" in frase


def test_a_conta_velha_ou_abaixo_do_piso_nao_vira_linha(lar_e54, ctx_e54, tmp_path):
    a07 = _a07()
    _instalada_e54(a07, ctx_e54, tmp_path)
    a07.ligar_modificacao(ctx_e54, {"v": "toque"}, _Ponte())
    velha = {"total": 31, "por_motivo": {"-32010": 31}, "motivo": -32010, "em": _AGORA - 600,
             "frase": "x"}
    _estado_e54(lar_e54, toque={"estado": "rodando", "recusas": velha})
    assert not any("recusou" in f for _t, f in _doctor(_AGORA))


def test_o_listar_e_o_doctor_leem_do_mesmo_dono(lar_e54, ctx_e54, tmp_path, monkeypatch):
    a07 = _a07()
    _instalada_e54(a07, ctx_e54, tmp_path)
    monkeypatch.setattr(cm, "situacao_da_extensao",
                        lambda *a, **k: cm.Situacao("[INFO]", "FRASE DO DONO"))
    assert any("FRASE DO DONO" in f for _t, f in _doctor())
    assert "FRASE DO DONO" in _listar()


def test_sem_extensao_o_bloco_diz_que_nao_ha(lar_e54):
    assert _doctor() == [("[INFO]", "extensões: nenhuma instalada")]


def test_a_caixa_sem_pasta_vem_em_aviso_com_o_comando(monkeypatch):
    from hefesto_dualsense4unix.mods import supervisor


    monkeypatch.setattr(shutil, "which", lambda programa: f"/usr/bin/{programa}")
    monkeypatch.setattr(supervisor, "rede_propria_da_caixa", lambda: None)
    monkeypatch.setattr(storm_doctor, "esta_instalacao_e_um_checkout", lambda: False)
    monkeypatch.setattr(storm_doctor, "_dono_do_arquivo", lambda _c: storm_doctor.FORMATO_DEBIAN)
    avisos = [(tag, f) for tag, f in cmd_doctor._linhas_da_caixa() if tag == "[WARN]"]
    assert len(avisos) == 1 and "falta o pasta" in avisos[0][1]
    assert avisos[0][1].endswith("rode sudo apt install passt")
    assert sum(tag == "[ OK ]" for tag, _f in cmd_doctor._linhas_da_caixa()) == 2


@pytest.mark.parametrize(("formato", "gesto"), [
    ("fedora", "rode sudo dnf install bubblewrap"),
    ("arch", "rode sudo pacman -S bubblewrap"),
    ("debian", "rode sudo apt install bubblewrap"),
    ("desconhecido", "instale a caixa das extensões (o bwrap) pelo gerenciador de pacotes da sua "
                     "distribuição"),
])
def test_o_gesto_de_instalar_a_caixa_e_o_desta_instalacao(monkeypatch, formato, gesto):
    from hefesto_dualsense4unix.mods import supervisor

    monkeypatch.setattr(shutil, "which", lambda p: None if p == "bwrap" else f"/usr/bin/{p}")
    monkeypatch.setattr(supervisor, "rede_propria_da_caixa", lambda: "/usr/bin/pasta")
    monkeypatch.setattr(storm_doctor, "esta_instalacao_e_um_checkout", lambda: False)
    monkeypatch.setattr(storm_doctor, "_dono_do_arquivo", lambda _c: formato)
    avisos = [f for tag, f in cmd_doctor._linhas_da_caixa() if tag == "[WARN]"]
    assert len(avisos) == 1 and avisos[0].endswith(gesto)


def test_a_caixa_inteira_diz_ok(monkeypatch):
    from hefesto_dualsense4unix.mods import supervisor

    monkeypatch.setattr(shutil, "which", lambda programa: f"/usr/bin/{programa}")
    monkeypatch.setattr(supervisor, "rede_propria_da_caixa", lambda: "/usr/bin/pasta")
    assert {tag for tag, _f in cmd_doctor._linhas_da_caixa()} == {"[ OK ]"}


def test_o_nome_e_a_linha_de_fora_saem_sem_caractere_de_controle(lar_e54, ctx_e54, tmp_path):
    a07 = _a07()
    _instalada_e54(a07, ctx_e54, tmp_path)
    a07.ligar_modificacao(ctx_e54, {"v": "toque"}, _Ponte())
    _estado_e54(lar_e54, toque={"estado": "parou", "ultima_linha": "\x1b[2Jlimpou a tela\x07"})
    texto = " ".join(f for _t, f in _doctor())
    assert "\x1b" not in texto and "\x07" not in texto and "limpou a tela" in texto


def test_a_linha_da_fonte_de_fora_diz_so_numeros():
    contas = {"fonte_de_fora.pedidos": 40, "fonte_de_fora.escritas": 31,
              "fonte_de_fora.recusas_do_modo": 2, "fonte_de_fora.recusas_do_teto": 5,
              "fonte_de_fora.mais_fracos": 2, "fonte_de_fora.pelo_motor": 1}
    assert cmd_doctor._linhas_da_fonte_de_fora(contas) == [("[ OK ]", (
        "extensões, pedidos ao serviço: 40 pedidos, 31 escritas; seguraram: "
        "o modo do controle 2, o teto 5, um pedido mais forte 2"))]
    assert cmd_doctor._linhas_da_fonte_de_fora({"fonte_de_fora.pedidos": 0}) == []
    assert cmd_doctor._linhas_da_fonte_de_fora({"fonte_de_fora.pedidos": "AA:BB:CC:00:00:FF"}) == []
    assert cmd_doctor._linhas_da_fonte_de_fora({}) == []
    assert cmd_doctor._linhas_da_fonte_de_fora(None) == []


class _Loja:
    def __init__(self):
        self.contas: dict[str, int] = {}

    def bump(self, chave, delta=1):
        self.contas[chave] = self.contas.get(chave, 0) + delta
        return self.contas[chave]


def test_a_subida_leva_so_a_diferenca_ao_store():
    motor = tv.TatoVivo([])
    loja = _Loja()
    subida = tv.SubidaDaFonteDeFora(motor.de_fora, loja.bump)
    motor.de_fora.contadores.update(pedidos=3, escritas=2)
    subida.andar()
    subida.andar()
    assert loja.contas == {"fonte_de_fora.pedidos": 3, "fonte_de_fora.escritas": 2}
    motor.de_fora.contadores["pedidos"] = 5
    subida.andar()
    assert loja.contas == {"fonte_de_fora.pedidos": 5, "fonte_de_fora.escritas": 2}


def test_o_laco_do_tato_sobe_a_conta_da_fonte_de_fora_ao_store(monkeypatch):
    async def corrida():
        motor = tv.TatoVivo([])
        motor.de_fora.contadores.update(pedidos=7, recusas_do_teto=1)
        loja = _Loja()
        tiques = []
        monkeypatch.setattr(tv.Passo, "ocioso", lambda _p: False)
        monkeypatch.setattr(tv.Passo, "__call__", lambda _p, agora: tiques.append(agora) or 0)
        parar = asyncio.Event()
        daemon = SimpleNamespace(_is_stopping=parar.is_set, bus=None, store=loja)
        motor.ouvido = SimpleNamespace(parar=lambda: None)
        tarefa = asyncio.create_task(tv.tato_vivo_loop(daemon, motor))
        for _ in range(2000):
            if len(tiques) >= 5:
                break
            await asyncio.sleep(0.005)
        parar.set()
        await asyncio.wait_for(tarefa, 3.0)
        return loja.contas

    esperado = {"fonte_de_fora.pedidos": 7, "fonte_de_fora.recusas_do_teto": 1}
    assert asyncio.run(corrida()) == esperado


class _ClienteE54:
    def __init__(self, contadores):
        self._contadores = contadores

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_a):
        return False

    async def call(self, metodo, params=None):
        return {
            "daemon.status": {}, "profile.list": {"profiles": []},
            "daemon.state_full": {"counters": self._contadores},
            "controller.list": {"controllers": []},
        }[metodo]


def test_o_doctor_diz_a_conta_da_fonte_de_fora_que_o_servico_subiu(monkeypatch):
    contas = {"fonte_de_fora.pedidos": 9, "fonte_de_fora.escritas": 8}
    monkeypatch.setattr(cmd_doctor.IpcClient, "connect", lambda *_a, **_k: _ClienteE54(contas))
    linhas = asyncio.run(cmd_doctor._daemon_checks())
    dita = "extensões, pedidos ao serviço: 9 pedidos, 8 escritas"
    assert any(f.startswith(dita) for _t, f in linhas)


_FALSO = """
import json, os, pathlib, sys
pasta = pathlib.Path(os.environ["HOME"]) / ".config" / "emu"
marca = pasta / "hefesto-antes"
pedido = os.environ["HEFESTO_CONFIGURADOR"]
if (pasta / "emu.ini").is_symlink():
    motivo = "Seus ajustes do Emu são um atalho; ligue à mão no Emu"
    json.dump({"aplicado": False, "motivo": motivo}, sys.stdout)
    sys.exit(0)
if pedido == "ligar" and pasta.is_dir():
    marca.mkdir(exist_ok=True)
    (pasta / "emu.ini").write_text("porta=" + os.environ["HEFESTO_DSU_PORTA"])
    (pasta / "quem").write_text(os.environ.get("HEFESTO_DSU_JOGADORES", "sem a variável"))
elif pedido == "desfazer" and marca.is_dir():
    marca.rmdir()
primeiro = os.environ.get("HEFESTO_DSU_JOGADORES", "").split(",")[0]
gravado = (pasta / "quem").read_text().split(",")[0] if marca.is_dir() else ""
certo = marca.is_dir() and primeiro in ("", gravado)
json.dump({"aplicado": certo}, sys.stdout)
"""


def _bloco(pasta, **mais):
    return {"rotulo": "Emu", "comandos": ["emu-que-nao-roda"],
            "configurador": {"executar": ["python3", "-I", "configurador.py"], "prazo_s": 5,
                             "fontes": ["$XDG_CONFIG_HOME/emu"], **mais}}


@pytest.fixture
def emu(curto, monkeypatch):
    casa = curto / "casa"
    (casa / ".config" / "emu").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    pasta = curto / "mod"
    pasta.mkdir()
    (pasta / "configurador.py").write_text(_FALSO, encoding="utf-8")
    return casa, censo.lancador_da_modificacao("emu", _bloco(pasta), pasta)


def test_o_bloco_aceita_o_configurador_e_o_sim_diz_o_que_ele_escreve(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    bloco = censo.lancador_da_modificacao("emu", _bloco(tmp_path), tmp_path)
    assert bloco.configurador is not None
    assert bloco.configurador.fontes == ("$XDG_CONFIG_HOME/emu",)
    with pytest.raises(ValueError, match=r"configurador\.fontes"):
        censo.lancador_da_modificacao("emu", _bloco(tmp_path, fontes=[]), tmp_path)
    with pytest.raises(ValueError, match=r"configurador\.fontes"):
        censo.lancador_da_modificacao("emu", _bloco(tmp_path, fontes=[".config/autostart"]),
                                      tmp_path)
    manifesto = Manifesto.model_validate({
        "id": "emu", "nome": "Emu", "versao": "1.0", "api": ">=2,<3",
        "licenca": "MIT", "tipos": ["lancador"], "permissoes": ["lancador"],
        "lancador": _bloco(tmp_path)})
    assert "fonte:.config/emu" in alcances_do_sim(manifesto)


@pytest.mark.parametrize("caixa", [True, False])
def test_ligar_e_desfazer_pela_caixa(emu, caixa):
    if caixa:
        exigir_caixa_do_bwrap()
    casa, bloco = emu
    rodar = {"bwrap": shutil.which("bwrap") if caixa else False, "lar": casa, "porta_dsu": 26800}
    assert censo.configurar_por_processo(bloco.configurador, "estado", **rodar).aplicado is False
    assert censo.configurar_por_processo(bloco.configurador, "ligar", **rodar).aplicado is True
    assert (casa / ".config" / "emu" / "emu.ini").read_text(encoding="utf-8") == "porta=26800"
    assert censo.configurar_por_processo(bloco.configurador, "estado", **rodar).aplicado is True
    assert censo.configurar_por_processo(bloco.configurador, "desfazer", **rodar).aplicado is False
    assert censo.configurar_por_processo(bloco.configurador, "inventada", **rodar) == (None, "")


_APLICADOR = """
import json, os, pathlib, sys
acao, pedido = os.environ["HEFESTO_APLICADOR"], json.load(sys.stdin)
saida = []
for jogo in pedido["jogos"]:
    alvo = pathlib.Path(jogo["arquivo"])
    if alvo.stem == "calado":
        continue
    feito = {"arquivo": jogo["arquivo"], "aplicado": False}
    texto = alvo.read_text()
    if acao == "devolver":
        alvo.write_text(jogo["registro"]["antes"])
    else:
        proton = (pathlib.Path(os.environ["HOME"]) / ".config/emu/proton").read_text()
        postos = {**pedido["pares"], **(pedido["pares_do_proton"] if alvo.stem in proton else {})}
        novo = texto + "".join(f"{k}={v}\\n" for k, v in postos.items() if k not in texto)
        if acao == "aplicar":
            alvo.write_text(novo)
        feito["aplicado"] = acao == "aplicar" or novo == texto
        feito["registro"] = {"arquivo": "/etc/outro", "antes": texto, "depois": novo}
    saida.append(feito)
saida.append({"arquivo": "/etc/outro", "aplicado": True})
json.dump({"jogos": saida}, sys.stdout)
"""


@pytest.fixture
def aplicador(emu):
    casa, _bloco_do_configurador = emu
    pasta = casa.parent / "mod"
    (pasta / "aplicador.py").write_text(_APLICADOR, encoding="utf-8")
    (casa / ".config/emu/proton").write_text("um", encoding="utf-8")
    jogos = casa / ".config/emu/games"
    jogos.mkdir()
    for nome in ("um", "dois"):
        (jogos / f"{nome}.yml").write_text("a=1\n", encoding="utf-8")
    bloco = {"rotulo": "Emu", "comandos": ["emu-que-nao-roda"],
             "leitor": {"executar": ["python3"], "fontes": [".config/emu/proton"]},
             "aplicador": {"executar": ["python3", "-I", "aplicador.py"], "prazo_s": 5,
                           "fontes": [".config/emu/games"]}}
    return casa, pasta, bloco


@pytest.mark.parametrize("caixa", [True, False])
def test_o_aplicador_diz_o_estado_aplica_e_devolve(aplicador, caixa):
    if caixa:
        exigir_caixa_do_bwrap()
    casa, pasta, bloco = aplicador
    feito = censo.lancador_da_modificacao("emu", bloco, pasta).aplicador
    um, dois = (casa / f".config/emu/games/{nome}.yml" for nome in ("um", "dois"))

    def pedir(acao, registros=(None, None)):
        return censo.aplicar_por_processo(
            feito, acao, [{"arquivo": str(a), "registro": r} for a, r in zip(
                (um, dois), registros, strict=True)], lar=casa, pares={"SDL": ""},
            pares_do_proton={"PROTON": "1"}, chaves_do_proton=("PROTON",),
            bwrap=shutil.which("bwrap") if caixa else False)

    estado = pedir("estado")
    assert [x.aplicado for x in estado] == [False, False]
    assert um.read_text(encoding="utf-8") == dois.read_text(encoding="utf-8") == "a=1\n"
    postos = pedir("aplicar")
    assert [x.aplicado for x in postos] == [True, True]
    assert [x.registro["arquivo"] for x in postos] == [str(um), str(dois)]
    assert um.read_text(encoding="utf-8") == "a=1\nSDL=\nPROTON=1\n"
    assert dois.read_text(encoding="utf-8") == "a=1\nSDL=\n"
    assert [x.aplicado for x in pedir("estado")] == [True, True]
    assert [x.aplicado for x in pedir("devolver", [x.registro for x in postos])] == [False, False]
    assert um.read_text(encoding="utf-8") == dois.read_text(encoding="utf-8") == "a=1\n"
    assert {x.aplicado for x in pedir("inventada")} == {None}


@pytest.mark.parametrize("fala", ["", "print('torto')", "print('{\"jogos\": 3}')",
                                  "import time; time.sleep(30)"])
def test_o_aplicador_mudo_nao_aplica_nada(aplicador, fala):
    casa, pasta, bloco = aplicador
    (pasta / "aplicador.py").write_text(fala, encoding="utf-8")
    bloco["aplicador"]["prazo_s"] = 1
    feito = censo.lancador_da_modificacao("emu", bloco, pasta).aplicador
    alvo = str(casa / ".config/emu/games/um.yml")
    assert censo.aplicar_por_processo(
        feito, "aplicar", [{"arquivo": alvo}], lar=casa, pares={"SDL": ""}, bwrap=False,
    ) == (censo.AjusteDoJogo(alvo, None, censo.O_APLICADOR_NAO_RESPONDEU),)


def test_o_jogo_que_a_resposta_cala_conta_como_nao_aplicado(aplicador):
    casa, pasta, bloco = aplicador
    feito = censo.lancador_da_modificacao("emu", bloco, pasta).aplicador
    jogos = [{"arquivo": str(casa / f".config/emu/games/{n}.yml")} for n in ("um", "calado")]
    ditos = censo.aplicar_por_processo(feito, "aplicar", jogos, lar=casa, bwrap=False)
    assert [x.aplicado for x in ditos] == [True, None]


def test_o_aplicador_sem_a_caixa_so_roda_com_o_sem_caixa_dito(aplicador, monkeypatch):
    casa, pasta, bloco = aplicador
    monkeypatch.setattr(censo.shutil, "which",
                        lambda nome, **_k: None if nome == "bwrap" else sys.executable)
    feito = censo.lancador_da_modificacao("emu", bloco, pasta).aplicador
    jogos = [{"arquivo": str(casa / ".config/emu/games/um.yml")}]
    assert censo.aplicar_por_processo(feito, "aplicar", jogos, lar=casa)[0].aplicado is None
    solto = replace(feito, sem_caixa=True)
    assert censo.aplicar_por_processo(solto, "aplicar", jogos, lar=casa)[0].aplicado is True


def test_o_sim_diz_onde_o_aplicador_escreve(aplicador):
    _casa, pasta, bloco = aplicador
    for fontes in ([], ["/etc"], ["../fora"], [".config/autostart"], [".bashrc"]):
        torto = {**bloco, "aplicador": {**bloco["aplicador"], "fontes": fontes}}
        with pytest.raises(ValueError, match=r"aplicador\.fontes"):
            censo.lancador_da_modificacao("emu", torto, pasta)
    manifesto = Manifesto.model_validate({
        "id": "emu", "nome": "Emu", "versao": "1.0", "api": ">=2,<3",
        "licenca": "MIT", "tipos": ["lancador"], "permissoes": ["lancador"], "lancador": bloco})
    pedidos = alcances_do_sim(manifesto)
    assert {"aplicador:python3 -I aplicador.py", "fonte:.config/emu/games"} <= set(pedidos)
    frase = o_que_a_permissao_deixa("aplicador:python3 -I aplicador.py")
    assert frase == ("Escrever no arquivo de configuração de cada jogo com: "
                     "python3 -I aplicador.py.")


def _do_processo(**processo):
    return Manifesto.model_validate({
        "id": "exemplo", "nome": "Exemplo", "versao": "0.1.0", "api": ">=2,<3", "licenca": "MIT",
        "tipos": ["processo"], "processo": {"executar": ["python3", "m.py"], **processo}})


@pytest.mark.parametrize("torta", [
    "/etc", "~/x/y", "../fora", ".local/share/um/../../../.ssh", ".", "Jogos", ".config",
    ".local/share", ".local/share/*", "*/x", ".config/autostart", ".ssh", "$HOME/x/y",
    "$XDG_DATA_HOME/", ".local/share/um\nAlcançar nada"])
def test_o_processo_recusa_a_pasta_que_o_configurador_recusa(torta, tmp_path):
    with pytest.raises(ValueError, match=r"processo\.fontes"):
        _do_processo(fontes=[torta])
    with pytest.raises(ValueError, match=r"configurador\.fontes"):
        censo.lancador_da_modificacao("emu", _bloco(tmp_path, fontes=[torta]), tmp_path)


@pytest.mark.parametrize("fonte", [
    ".config/plasma-workspace", ".config/git", ".config/cosmic", ".config/sway", ".config/hypr",
    ".config/i3", ".config/gnome-shell", ".config/kitty/saves", "$XDG_CONFIG_HOME/nvim",
    ".config/Code - OSS", ".local/share/Steam", ".local/share/Steam/compatibilitytools.d/GE",
    ".local/share/gnome-shell/extensions", "$XDG_DATA_HOME/dbus-1/saves", ".local/share/kio",
    ".var/app/com.valvesoftware.Steam/data", "Jogos/lib/steamapps/common/x/saves",
    ".var/app/org.x.Y/config/kitty/saves", ".config/k*/saves"])
def test_a_peca_que_escreve_nao_alcanca_o_que_a_sessao_ou_a_steam_executa(fonte, tmp_path):
    for peca in ("fixador", "configurador", "aplicador", "processo"):
        with pytest.raises(ValueError, match=rf"{peca}\.fontes"):
            censo._fontes_do_leitor([fonte], peca)
    if "*" not in fonte:
        assert censo._fontes_do_leitor([fonte]) == (fonte,)
        alvo = tmp_path / fonte.replace("$XDG_CONFIG_HOME", ".config").replace(
            "$XDG_DATA_HOME", ".local/share")
        alvo.mkdir(parents=True)
        for modo in (True, False):
            with censo._descritores() as abertos:
                argv = censo._a_casa_na_caixa(tmp_path, [str(alvo.relative_to(tmp_path))], [],
                                              escrever=modo, abertos=abertos)
            assert ("--bind-fd" in argv, "--ro-bind-fd" in argv, len(abertos)) == (
                False, not modo, int(not modo))


@pytest.mark.parametrize("fonte, aceita", [
    (".local/share/longshot/profiles", True), (".var/app/org.x.Y/data/jogo/saves", True),
    ("Jogos/um/Saves", True), ("$XDG_CONFIG_HOME/jogo/settings", True),
    (".local/share/longshot/versions", False), (".local/share/longshot", False),
    (".config/jogo/plugins", False), (".local/share/saves", False), ("Jogos/um", False),
    (".local/share/jogo/*", False), (".local/share/jogo/saves/bin", False)])
def test_o_processo_so_escreve_em_pasta_de_dados_e_o_configurador_na_do_programa(fonte, aceita):
    assert censo._fontes_do_leitor([fonte], "configurador") == (fonte,)
    with contextlib.nullcontext() if aceita else pytest.raises(ValueError, match="pasta de dados"):
        _do_processo(fontes=[fonte])


@pytest.mark.parametrize("fonte, le", [
    (".var/app/org.x.Y", True), (".var/app/org.x.Y/config", True), (".var/app/org.x.Y/data", True),
    (".var/app/org.x.Y/con*", True), (".var/app/org.x.Y/config/kitty", True),
    (".var/app/org.x.Y/data/Steam/x", True), (".var/app/org.x.Y/config/systemd", False),
    (".var/app/org.x.Y/config/autostart/x", False), (".var/app/org.x.Y/data/flatpak", False),
    (".var/app/org.x.Y/data/keyrings", False), (".var/app/org.x.Y/.ssh", False)])
def test_o_flatpak_barra_por_dentro_o_que_a_casa_barra(fonte, le, tmp_path):
    for peca in ("fixador", "configurador", "aplicador", "processo"):
        with pytest.raises(ValueError, match=rf"{peca}\.fontes"):
            censo._fontes_do_leitor([fonte], peca)
    with contextlib.nullcontext() if le else pytest.raises(ValueError, match=r"leitor\.fontes"):
        assert censo._fontes_do_leitor([fonte]) == (fonte,)
    partes = Path(fonte.replace("con*", "config")).parts
    assert not censo._partes_que_voltam(partes, tmp_path, escrever=True)
    assert censo._partes_que_voltam(partes, tmp_path, escrever=False) is le


_DE_HOJE = {
    "configurador": [
        "$XDG_CONFIG_HOME/azahar-emu", ".var/app/org.azahar_emu.Azahar/config/azahar-emu",
        "$XDG_CONFIG_HOME/dolphin-emu", ".var/app/org.DolphinEmu.dolphin-emu/config/dolphin-emu"],
    "fixador": [
        ".config/hefesto-itch/proton.json", "$XDG_DATA_HOME/bottles/bottles",
        ".var/app/com.usebottles.bottles/data/bottles/bottles",
        ".var/app/com.usebottles.bottles/data/bottles/runners"],
    "leitor": [
        ".var/app/net.lutris.Lutris/config/lutris/games/*.yml",
        ".var/app/net.lutris.Lutris/data/lutris/pga.db",
        ".var/app/com.valvesoftware.Steam/.local/share/Steam/compatibilitytools.d",
        ".var/app/org.libretro.RetroArch/config/retroarch/playlists/*.lpl",
        ".var/app/io.itch.itch/config/itch/db/butler.db", "snap/mgba/current/.config/mgba/qt.ini",
        ".var/app/io.mgba.mGBA/config/mgba/qt.ini", "$XDG_CONFIG_HOME/mgba/qt.ini"]}


@pytest.fixture
def casa_dos_lancadores(tmp_path, monkeypatch):
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    casa = tmp_path / "lar"
    (casa / "snap/mgba/7").mkdir(parents=True)
    (casa / "snap/mgba/current").symlink_to("7")
    return casa


@pytest.mark.parametrize("peca", list(_DE_HOJE))
def test_as_fontes_das_extensoes_de_hoje_seguem_na_caixa(casa_dos_lancadores, peca):
    exigir_caixa_do_bwrap()
    casa, fontes = casa_dos_lancadores, _DE_HOJE[peca]
    assert censo._fontes_do_leitor(fontes, peca) == tuple(fontes)
    alvos = [casa / f.replace("$XDG_CONFIG_HOME", ".config").replace(
        "$XDG_DATA_HOME", ".local/share").replace("*", "um") for f in fontes]
    for alvo in alvos:
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.write_text("dela", encoding="utf-8") if alvo.suffix else alvo.mkdir()
    pasta = casa.parent / "extensao"
    pasta.mkdir()
    (pasta / "m.py").write_text(
        "import json, os, sys\n"
        "def escreve(p):\n"
        "    p = os.path.join(p, 'novo') if os.path.isdir(p) else p\n"
        "    try: open(p, 'a').close()\n"
        "    except OSError: return False\n"
        "    return True\n"
        "print(json.dumps({'aplicado': all(map(os.path.exists, sys.argv[1:])),"
        " 'motivo': str(sorted({escreve(p) for p in sys.argv[1:]}))}))\n", encoding="utf-8")
    comando = [sys.executable, str(pasta / "m.py"), *map(str, alvos)]
    peca_viva = SimpleNamespace(modificacao="emu", pasta=pasta, fontes=tuple(fontes))
    bwrap = shutil.which("bwrap")
    with censo._descritores() as abertos:
        linha = (censo.linha_do_leitor(peca_viva, comando, bwrap, abertos, casa)
                 if peca == "leitor" else
                 censo.linha_do_fixador(peca_viva, comando, bwrap, casa, abertos))
        assert len(abertos) == len(fontes)
        feito = subprocess.run(linha, pass_fds=abertos, capture_output=True, text=True, check=False)
    assert json.loads(feito.stdout) == {
        "aplicado": True, "motivo": str([peca != "leitor"])}, feito.stderr


@pytest.mark.parametrize("fonte", [
    "snap/firefox/common/.mozilla/firefox/profiles", "snap/x/common/.ssh/saves",
    "snap/code/current/.config/Code/User/profiles", "snap/x/12/.local/share/Steam/saves",
    ".var/app/org.mozilla.firefox/.mozilla/firefox/profiles", "Jogos/lar/.gnupg/saves",
    ".config/jogo/.mozilla/saves", ".local/share/jogo/keyrings/saves"])
def test_o_que_guarda_segredo_barra_em_qualquer_altura_e_empacotamento(fonte):
    for peca in ("fixador", "configurador", "aplicador", "processo"):
        with pytest.raises(ValueError, match=rf"{peca}\.fontes"):
            censo._fontes_do_leitor([fonte], peca)


@pytest.mark.parametrize("pasta, marca", [
    (".config/falkon/profiles", "default/browsedata.db"),
    (".config/librewolf/profiles", "um/cookies.sqlite"), (".config/zen/profiles", "key4.db"),
    (".config/google-chrome-beta/Default/settings", "../Login Data"),
    (".config/Code - Insiders/User/profiles", "../globalStorage/state.vscdb"),
    (".var/app/org.x.Y/config/outro/profiles", "um/logins.json"),
    ("Jogos/portatil/Data/profile", "key4.db")])
def test_a_pasta_com_marca_de_navegador_ou_de_editor_nao_entra_gravavel(
        casa_dos_lancadores, pasta, marca):
    casa = casa_dos_lancadores
    fontes = [pasta, ".config/jogo/saves"]
    for uma in fontes:
        (casa / uma).mkdir(parents=True)
    (casa / ".config/jogo/Local State").touch()
    assert _montadas(casa, fontes)[0] == [str(casa / uma) for uma in fontes]
    arquivo = casa / pasta / marca
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.touch()
    assert _montadas(casa, fontes)[0] == [str(casa / ".config/jogo/saves")]
    abertas = censo.abrir_as_pastas_do_processo(fontes, casa)
    for aberta in abertas:
        os.close(aberta.descritor)
    assert [a.caminho for a in abertas] == [casa / ".config/jogo/saves"]


def _montadas(casa, fontes, *, escrever=True, pastas=()):
    with censo._descritores() as abertos:
        argv = censo._a_casa_na_caixa(casa, fontes, list(pastas), escrever=escrever,
                                      abertos=abertos)
        for aberto in abertos:
            onde = argv.index(str(aberto))
            assert os.path.samestat(os.fstat(aberto), os.stat(argv[onde + 1]))
        return [argv[argv.index(str(a)) + 1] for a in abertos], argv


@pytest.mark.parametrize("escrever", [True, False])
def test_o_caminho_trocado_por_um_link_depois_da_conferencia_nao_entra(
        casa_dos_lancadores, monkeypatch, escrever):
    casa = casa_dos_lancadores
    for pasta in (".config/emu/jogos", ".ssh"):
        (casa / pasta).mkdir(parents=True)
    alvo, confere = casa / ".config/emu/jogos", censo._partes_que_voltam

    def confere_e_troca(*args, **kw):
        volta = confere(*args, **kw)
        alvo.rmdir()
        alvo.symlink_to(casa / ".ssh")
        return volta

    assert _montadas(casa, [".config/emu/jogos"], escrever=escrever)[0] == [str(alvo)]
    monkeypatch.setattr(censo, "_partes_que_voltam", confere_e_troca)
    assert _montadas(casa, [".config/emu/jogos"], escrever=escrever)[0] == []
    alvo.unlink()
    alvo.parent.rmdir()
    (casa / ".ssh/jogos").mkdir()
    alvo.parent.symlink_to(casa / ".ssh")
    monkeypatch.setattr(censo, "_partes_que_voltam", confere)
    assert _montadas(casa, [".config/emu/jogos"], escrever=escrever)[0] == []


def test_a_pasta_dita_pelo_leitor_entra_pelo_descritor_e_o_link_nao(casa_dos_lancadores):
    casa = casa_dos_lancadores
    boa = casa / ".config/emu/dita"
    boa.mkdir(parents=True)
    (casa / ".ssh").mkdir()
    (casa / ".config/emu/torta").symlink_to(casa / ".ssh")
    ditas = [str(boa), str(casa / ".config/emu/torta"), str(casa / ".config/outro")]
    assert _montadas(casa, [".config/emu/x"], pastas=ditas)[0] == [str(boa)]


def test_o_asterisco_com_arquivos_demais_nao_esgota_os_descritores(
        casa_dos_lancadores, monkeypatch):
    casa = casa_dos_lancadores
    jogos = casa / ".config/emu/jogos"
    jogos.mkdir(parents=True)
    for n in range(9):
        (jogos / f"{n}.ini").touch()
    monkeypatch.setattr(censo, "DESCRITORES_POR_CAIXA", 5)
    ditos = []
    monkeypatch.setattr(censo, "_processo_mudo", lambda *a: ditos.append(a[0]))
    antes = len(os.listdir("/proc/self/fd"))
    assert len(_montadas(casa, [".config/emu/jogos/*.ini"])[0]) == 5
    assert ditos == ["mods_fontes_demais"]
    assert len(os.listdir("/proc/self/fd")) == antes


def test_quem_escreve_nao_alcanca_a_biblioteca_da_steam_por_nenhum_caminho(
        casa_dos_lancadores, monkeypatch):
    casa = casa_dos_lancadores
    for pasta in ("Jogos/disco/lib/saves", "Jogos/solta/saves"):
        (casa / pasta).mkdir(parents=True)
    monkeypatch.setattr(censo, "bibliotecas_da_steam", lambda _lar: (casa / "Jogos/disco/lib",))
    fontes = ["Jogos/disco", "Jogos/disco/lib/saves", "Jogos/solta/saves"]
    assert _montadas(casa, fontes)[0] == [str(casa / "Jogos/solta/saves")]
    assert len(_montadas(casa, fontes, escrever=False)[0]) == 3


def test_a_lista_longa_do_leitor_entra_numa_pasta_so_sem_mostrar_o_vizinho(
        casa_dos_lancadores, monkeypatch):
    exigir_caixa_do_bwrap()
    casa = casa_dos_lancadores
    jogos = casa / ".config/lutris/games"
    (jogos / "pasta").mkdir(parents=True)
    (jogos / "pasta/dentro").touch()
    (jogos / "vizinho.txt").write_text("segredo", encoding="utf-8")
    monkeypatch.setattr(censo, "ALVOS_QUE_VAO_UM_A_UM", 2)
    for nome in "abc":
        (jogos / f"{nome}.yml").write_text(nome, encoding="utf-8")
    pasta = casa.parent / "extensao"
    pasta.mkdir()
    peca = SimpleNamespace(modificacao="emu", pasta=pasta, fontes=(".config/lutris/games/*.yml",))
    with censo._descritores() as abertos:
        linha = censo.linha_do_leitor(
            peca, ["sh", "-c", f"cd {jogos} && cat *.yml vizinho.txt && ls pasta; ls /proc/self/fd"],
            shutil.which("bwrap"), abertos, casa)
        assert len(abertos) == 1
        feito = subprocess.run(linha, pass_fds=abertos, capture_output=True, text=True, check=False)
    assert feito.stdout.split() == ["abc0", "1", "2", "3"], feito.stderr


def test_o_bwrap_sem_o_descritor_deixa_a_fonte_de_fora(casa_dos_lancadores, monkeypatch):
    casa = casa_dos_lancadores
    (casa / ".config/emu").mkdir(parents=True)
    monkeypatch.setattr(censo, "bwrap_monta_pelo_descritor", lambda _b: False)
    peca = SimpleNamespace(modificacao="emu", pasta=casa, fontes=(".config/emu",))
    abertos = []
    linha = censo.linha_do_fixador(peca, ["true"], "bwrap", casa, abertos)
    assert abertos == [] and str(casa / ".config/emu") not in linha


def _manifesto_das_fontes(fontes, jogos=()):
    manifesto = _do_processo(fontes=list(fontes))
    return manifesto.model_copy(update={"permissoes": ["jogos"]}) if jogos else manifesto


@contextlib.contextmanager
def _abertas(casa, *fontes):
    pastas = sup.abrir_as_declaradas(_manifesto_das_fontes(fontes), casa, None)
    try:
        yield pastas
    finally:
        for pasta in pastas:
            os.close(pasta.descritor)


def _caixa_das_fontes(base, casa, pastas, comando=("true",), jogos=()):
    for nome in ("fonte", "dados"):
        (base / nome).mkdir(exist_ok=True)
    (base / "porta.sock").touch()
    return sup.comando_na_caixa(
        bwrap=shutil.which("bwrap") or "bwrap", comando=list(comando), codigo=base / "fonte",
        dados=base / "dados", porta=base / "porta.sock",
        manifesto=_manifesto_das_fontes((), jogos), casa=casa,
        execucao=(), jogos=jogos, fontes=pastas)


def _entram(casa, *fontes):
    with _abertas(casa, *fontes) as pastas:
        return [str(p.caminho.relative_to(casa)) for p in pastas]


@pytest.fixture
def casa_das_fontes(curto, monkeypatch):
    casa = curto / "lar"
    for pasta in (".local/share/jogo/perfis/um", ".local/share/vizinho/saves", ".ssh"):
        (casa / pasta).mkdir(parents=True)
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    return casa


def test_a_caixa_do_processo_traz_gravavel_so_a_pasta_declarada_que_existe(curto, casa_das_fontes):
    casa, dados = casa_das_fontes, casa_das_fontes / ".local/share"
    (dados / "jogo/saves").touch()
    with _abertas(casa, ".local/share/jogo/perfis", ".local/share/ausente/saves",
                  ".local/share/jogo/saves") as pastas:
        assert [p.caminho for p in pastas] == [dados / "jogo/perfis"]
        assert os.path.samestat(os.fstat(pastas[0].descritor), (dados / "jogo/perfis").stat())
        argv = _caixa_das_fontes(curto, casa, pastas, jogos=(dados / "jogo",))
    onde = argv.index("--bind-fd")
    assert argv[onde:onde + 3] == ["--bind-fd", str(pastas[0].descritor),
                                   str(dados / "jogo/perfis")]
    assert onde > argv.index(str(casa)) and onde > argv.index(str(dados / "jogo"))
    assert "--bind-fd" not in _caixa_das_fontes(curto, casa, ())


def test_sem_o_bwrap_que_monta_pelo_descritor_a_pasta_fica_de_fora(casa_das_fontes, tmp_path):
    velho = tmp_path / "bwrap"
    velho.write_text("#!/bin/sh\necho '--bind SRC DEST'\n")
    velho.chmod(0o755)
    manifesto = _manifesto_das_fontes([".local/share/jogo/perfis"])
    assert sup.abrir_as_declaradas(manifesto, casa_das_fontes, str(velho)) == ()


@pytest.mark.parametrize("link", ["na_pasta", "acima", "acima_para_o_vizinho", "para_a_chave"])
def test_o_link_no_caminho_da_pasta_do_processo_deixa_a_pasta_de_fora(casa_das_fontes, link):
    dados = casa_das_fontes / ".local/share"
    (dados / "real/saves").mkdir(parents=True)
    (dados / "torto").mkdir()
    onde, alvo, fonte = {
        "na_pasta": ("torto/saves", dados / "real/saves", ".local/share/torto/saves"),
        "acima": ("torto/b", dados / "real", ".local/share/torto/b/saves"),
        "acima_para_o_vizinho": ("torto/c", Path("../vizinho"), ".local/share/torto/c/saves"),
        "para_a_chave": ("torto/saves", casa_das_fontes / ".ssh", ".local/share/torto/saves"),
    }[link]
    (dados / onde).symlink_to(alvo)
    assert (casa_das_fontes / fonte).is_dir()
    assert _entram(casa_das_fontes, fonte, ".local/share/real/saves") == [".local/share/real/saves"]


def test_a_pasta_que_guarda_a_de_dados_do_xdg_nao_entra(casa_das_fontes, monkeypatch):
    (casa_das_fontes / "meus/saves/dados/hefesto-dualsense4unix").mkdir(parents=True)
    assert _entram(casa_das_fontes, "meus/saves") == ["meus/saves"]
    monkeypatch.setenv("XDG_DATA_HOME", str(casa_das_fontes / "meus/saves/dados"))
    assert _entram(casa_das_fontes, "meus/saves") == []


def test_a_pasta_do_xdg_mudado_que_a_sessao_executa_nao_entra(casa_das_fontes, monkeypatch):
    for pasta in ("cfg/git/profiles", "cfg/jogo/profiles"):
        (casa_das_fontes / pasta).mkdir(parents=True)
    assert _entram(casa_das_fontes, "cfg/git/profiles") == ["cfg/git/profiles"]
    monkeypatch.setenv("XDG_CONFIG_HOME", str(casa_das_fontes / "cfg"))
    assert _entram(casa_das_fontes, "cfg/git/profiles", "$XDG_CONFIG_HOME/jogo/profiles") == [
        "cfg/jogo/profiles"]


def test_a_biblioteca_da_steam_nao_entra_gravavel_nem_por_cima_nem_por_dentro(
        casa_das_fontes, monkeypatch):
    for pasta in ("Jogos/saves/Steam/steamapps/common", "Jogos/lib/steamapps/x/saves",
                  "Jogos/fora/saves"):
        (casa_das_fontes / pasta).mkdir(parents=True)
    monkeypatch.setattr(sup, "_bibliotecas_da_steam", lambda _casa: (
        casa_das_fontes / "Jogos/saves/Steam/steamapps", casa_das_fontes / "Jogos/lib"))
    assert _entram(casa_das_fontes, "Jogos/saves", "Jogos/fora/saves") == ["Jogos/fora/saves"]
    manifesto = _manifesto_das_fontes([]).processo.model_copy(
        update={"fontes": ["Jogos/lib/steamapps/x/saves"]})
    assert sup.abrir_as_declaradas(
        _manifesto_das_fontes([]).model_copy(update={"processo": manifesto}),
        casa_das_fontes, None) == ()


@pytest.mark.parametrize("trocar", [False, True])
def test_o_processo_grava_na_pasta_declarada_mesmo_com_o_atalho_trocado_no_meio(
        curto, casa_das_fontes, trocar):
    exigir_caixa_do_bwrap()
    dados = casa_das_fontes / ".local/share"
    (dados / "vizinho/perfis/um").mkdir(parents=True)
    roteiro = ('cd "$1" && echo novo > jogo/perfis/um/ajuste.toml; '
               'echo x > jogo/solto; ls -A . jogo; ls -A "$2"')
    with _abertas(casa_das_fontes, ".local/share/jogo/perfis") as pastas:
        if trocar:
            (dados / "jogo").rename(dados / "guardado")
            (dados / "jogo").symlink_to(dados / "vizinho")
        argv = _caixa_das_fontes(curto, casa_das_fontes, pastas, comando=(
            "/bin/sh", "-c", roteiro, "sh", str(dados), str(casa_das_fontes)))
        feito = subprocess.run(argv, capture_output=True, text=True, timeout=30, check=False,
                               pass_fds=tuple(p.descritor for p in pastas))
    assert feito.returncode == 0, feito.stderr
    certa = dados / ("guardado" if trocar else "jogo")
    assert (certa / "perfis/um/ajuste.toml").read_text(encoding="utf-8") == "novo\n"
    assert not list((dados / "vizinho/perfis/um").iterdir())
    assert not (certa / "solto").exists()
    assert "vizinho" not in feito.stdout and ".ssh" not in feito.stdout


def test_o_filho_recebe_as_pastas_que_entraram_e_abre_sem_a_que_falta(
        lar_e1, remoto, monkeypatch):
    casa = Path(os.environ["HOME"])
    (casa / ".local/share/um-jogo/profiles").mkdir(parents=True, exist_ok=True)
    _publicar(remoto, "0.1.0", processo={
        "executar": ["python3", "mod.py"],
        "fontes": [".local/share/um-jogo/profiles", ".local/share/ausente/saves"]})
    instalar(f"file://{remoto}", lugares=lar_e1)
    pedidos = pedidos_do_sim(manifesto_instalado("exemplo", lugares=lar_e1))
    assert pedidos[-2:] == ["pasta-do-processo:.local/share/um-jogo/profiles",
                            "pasta-do-processo:.local/share/ausente/saves"]
    ligar("exemplo", permissoes_vistas=pedidos, lugares=lar_e1)
    vistos, descritores = [], []
    jogo = casa / ".local/share/um-jogo/profiles"

    def _espiar_a_caixa(**k):
        vistos.append([p.caminho for p in k["fontes"]])
        return ["/usr/bin/env", *k["comando"]]

    real = asyncio.create_subprocess_exec

    async def _espiar_o_ambiente(*argv, **mais):
        vistos.append((mais.get("env") or {}).get("HEFESTO_MOD_FONTES"))
        vistos.append([os.path.samestat(os.fstat(d), jogo.stat()) for d in mais["pass_fds"]])
        descritores.extend(mais["pass_fds"])
        return await real(*argv, **mais)

    monkeypatch.setattr(sup, "bwrap_monta_pelo_descritor", lambda _b: True)
    monkeypatch.setattr(sup, "comando_na_caixa", _espiar_a_caixa)
    monkeypatch.setattr(sup.asyncio, "create_subprocess_exec", _espiar_o_ambiente)
    supervisor = _supervisor_e1(lar_e1, bwrap="/usr/bin/true", intervalo_s=0.05,
                                jogo_aberto=lambda: False)

    async def corrida():
        await supervisor.reconciliar()
        try:
            await _ate_e2(lambda: _rodando_e2(supervisor))
        finally:
            await supervisor.parar()

    asyncio.run(corrida())
    assert vistos[:3] == [[jogo], str(jogo), [True]]
    for descritor in descritores[:1]:
        with contextlib.suppress(OSError):
            assert not os.path.samestat(os.fstat(descritor), jogo.stat())


def _com_a_peca(peca, fonte):
    if peca == "processo":
        return _do_processo(fontes=[fonte])
    return Manifesto.model_validate({
        "id": "exemplo", "nome": "Exemplo", "versao": "0.1.0", "api": ">=2,<3", "licenca": "MIT",
        "tipos": ["lancador"], "permissoes": ["lancador"],
        "lancador": {"rotulo": "Outra", "comandos": ["outro"],
                     peca: {"executar": ["python3", "m.py"], "fontes": [fonte]}}})


def _ligar_a_outra(manifesto):
    lg = Lugares.do_xdg()
    (lg.codigo / "outra").mkdir(parents=True)
    (lg.codigo / "outra/hefesto-mod.json").write_text(
        manifesto.model_dump_json(exclude_defaults=True).replace('"exemplo"', '"outra"'),
        encoding="utf-8")
    entrada = Entrada(id="outra", nome="Outra", versao="0.1.0", origem="local",
                      endereco="/x", ligada=True)
    gravar_registro(lg.registro, {**ler_registro(lg.registro), "outra": entrada})


@pytest.mark.parametrize("peca, fonte, entra", [
    ("processo", "[GBA] jogos/saves", True), ("fixador", "[GBA] jogos/saves", True),
    ("configurador", "[[]GBA] jogos/sav*", True), ("aplicador", "[GBA] jogos/saves/emu", True),
    ("configurador", "[GBA] jogos/outra", False), ("leitor", "[GBA] jogos/saves", False)])
def test_a_rom_e_o_comando_na_pasta_que_qualquer_peca_escreve_ficam_sem_atalho(
        casa, monkeypatch, peca, fonte, entra):
    pasta = casa / "[GBA] jogos/saves"
    pasta.mkdir(parents=True)
    rom, livre = _rom(pasta, "emu"), _rom(casa / "[GBA] jogos", "livre.3ds")
    rom.chmod(0o755)
    _ultima_leitura(monkeypatch, [str(casa / "[GBA] jogos")])
    assert atalhos._o_exec_ou_o_motivo(_bloco_com(), _rom_do_jogo(rom), casa)[0] is not None
    _ligar_a_outra(_com_a_peca(peca, fonte))
    assert atalhos._o_exec_ou_o_motivo(_bloco_com(), _rom_do_jogo(livre), casa)[0] is not None
    comando, motivo = atalhos._o_exec_ou_o_motivo(_bloco_com(), _rom_do_jogo(rom), casa)
    assert (comando is None and "extensão escreve" in motivo) is entra
    monkeypatch.setattr(porta, "_de_um_lancador_conhecido", lambda *_a: True)
    with (pytest.raises(ValueError, match="extensão escreve") if entra
          else contextlib.nullcontext()):
        porta.comando_fora_da_caixa("emu", str(pasta), (), porta.escritas_das_extensoes())


def test_o_sim_lista_cada_pasta_do_processo_e_a_da_leitura_nao_vale_por_ela(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / ".cfg"))
    boas = [f".local/share/jogo{i}/saves" for i in range(15)] + ["$XDG_CONFIG_HOME/jogo/saves"]
    pedidos = alcances_do_sim(_do_processo(fontes=boas))
    assert pedidos == [f"pasta-do-processo:.local/share/jogo{i}/saves" for i in range(15)] + [
        "pasta-do-processo:.cfg/jogo/saves"]
    assert o_que_a_permissao_deixa(pedidos[-1]) == "Ler e escrever em ~/.cfg/jogo/saves."
    assert permissoes_novas(["fonte:.cfg/jogo/saves", *pedidos[:-1]], pedidos) == pedidos[-1:]
    assert alcances_do_sim(_do_processo()) == []
    with pytest.raises(ValueError, match="passa de 16"):
        _do_processo(fontes=[*boas, ".local/share/mais-um/saves"])


def test_o_menu_traz_o_item_logo_depois_do_atualizar():
    sem = exp.menu_html("emu")
    assert exp.ROTULO_DO_MOVIMENTO not in sem
    com = exp.menu_html("emu", movimento=(exp.ROTULO_DO_MOVIMENTO, ""))
    assert com.index(">Atualizar<") < com.index('data-v="emu:movimento"') < com.index(
        ">Ver permissões<")
    dica = "Feche o Emu antes"
    aberto = exp.menu_html("emu", movimento=(exp.ROTULO_DO_DESFAZER_MOVIMENTO, dica))
    assert 'data-v="emu:movimento"' not in aberto
    assert ('aria-disabled="true" data-dica="Feche o Emu antes">Desfazer movimento e toque<'
            in aberto)


def _processo_e55(proc, pid, argv0, lar):
    pasta = proc / str(pid)
    pasta.mkdir(parents=True)
    uid = os.getuid()
    (pasta / "cmdline").write_bytes(argv0.encode() + b"\0--batch\0")
    (pasta / "status").write_text(f"Name:\tx\nUid:\t{uid}\t{uid}\t{uid}\t{uid}\n")
    (pasta / "environ").write_bytes(f"HOME={lar}\0".encode())


def test_o_programa_aberto_se_le_pelo_argv0_deste_lar(tmp_path):
    proc = tmp_path / "proc"
    _processo_e55(proc, 10, "/app/bin/dolphin-emu", Path.home())
    _processo_e55(proc, 11, "/usr/bin/azahar", tmp_path / "outro-lar")
    assert censo.programa_aberto(["dolphin-emu"], proc)
    assert not censo.programa_aberto(["azahar"], proc)
    assert not censo.programa_aberto(["mgba"], proc)
    assert not censo.programa_aberto([], proc)


@pytest.fixture
def a07_e55(emu, monkeypatch):
    bloco = emu[1]
    modulo = _a07()
    modulo._MEXIDA.limpar()
    monkeypatch.setattr(modulo, "_o_configurador",
                        lambda mod_id: bloco if mod_id == "emu" else None)
    verdadeiro = censo.configurar_por_processo
    monkeypatch.setattr(censo, "configurar_por_processo",
                        lambda c, acao, **k: verdadeiro(c, acao, **{**k, "bwrap": False}))
    yield modulo
    modulo._MEXIDA.limpar()


def test_o_item_liga_e_desfaz_pela_extensao(a07_e55, emu):
    casa, _ = emu
    assert a07_e55._o_item_do_movimento("emu") == (exp.ROTULO_DO_MOVIMENTO, "")
    recado = a07_e55._mexer_na_modificacao("emu", exp.ACAO_DO_MOVIMENTO)
    assert recado == "Movimento e toque ligados no Emu."
    assert (casa / ".config" / "emu" / "hefesto-antes").is_dir()
    assert a07_e55._MEXIDA.movimento["emu"] == (exp.ROTULO_DO_DESFAZER_MOVIMENTO, "")
    assert a07_e55._mexer_na_modificacao("emu", exp.ACAO_DO_MOVIMENTO) == (
        "Movimento e toque desfeitos no Emu.")
    assert not (casa / ".config" / "emu" / "hefesto-antes").exists()
    assert a07_e55._o_item_do_movimento("outra") == ("", "")


def test_com_o_emulador_aberto_o_item_apaga_e_o_clique_recusa(a07_e55, emu, monkeypatch):
    casa = emu[0]
    monkeypatch.setattr(censo, "programa_aberto",
                        lambda comandos: comandos == ("emu-que-nao-roda",))
    assert a07_e55._o_item_do_movimento("emu") == (exp.ROTULO_DO_MOVIMENTO, "Feche o Emu antes")
    with pytest.raises(RuntimeError, match="Feche o Emu antes"):
        a07_e55._mexer_na_modificacao("emu", exp.ACAO_DO_MOVIMENTO)
    assert not (casa / ".config" / "emu" / "hefesto-antes").exists()


def _no_menu(a07, jogadores, *acao):
    estado = {} if jogadores is None else {"dsu_jogadores": jogadores}
    a07.mais_da_modificacao(Contexto(state=estado), {"v": ":".join(["emu", *acao])}, None)
    return a07._MEXIDA.movimento["emu"][0]


@pytest.mark.parametrize("cena", CENAS_DE_QUEM_JOGA)
def test_o_configurador_recebe_quem_joga_na_ordem_do_jogo(a07_e55, emu, monkeypatch, cena):
    no_jogo, ligados, certo = CENAS_DE_QUEM_JOGA[cena]
    monkeypatch.setattr(a07_e55, "_a_pintura_agora", lambda ctx: {})
    quem = quem_joga(*mesa_de_quem_joga(no_jogo, ligados))
    assert _no_menu(a07_e55, quem, exp.ACAO_DO_MOVIMENTO) == exp.ROTULO_DO_DESFAZER_MOVIMENTO
    gravado = (emu[0] / ".config" / "emu" / "quem").read_text(encoding="utf-8")
    assert gravado == ",".join(map(str, certo))


def test_o_item_volta_a_ligar_quando_quem_joga_muda(a07_e55, emu, monkeypatch):
    monkeypatch.setattr(a07_e55, "_a_pintura_agora", lambda ctx: {})
    quem = emu[0] / ".config" / "emu" / "quem"
    ligar, desfazer = exp.ROTULO_DO_MOVIMENTO, exp.ROTULO_DO_DESFAZER_MOVIMENTO

    def reabrir(jogadores):
        a07_e55._MEXIDA.menu = ""
        return _no_menu(a07_e55, jogadores)

    assert _no_menu(a07_e55, [1, 2], exp.ACAO_DO_MOVIMENTO) == desfazer
    assert [reabrir(x) for x in ([1, 2], [1], [], None)] == [desfazer] * 4
    assert reabrir([2]) == ligar
    assert _no_menu(a07_e55, [2], exp.ACAO_DO_MOVIMENTO) == desfazer
    assert quem.read_text(encoding="utf-8") == "2"
    assert _no_menu(a07_e55, [1, 2], exp.ACAO_DO_MOVIMENTO) == ligar
    assert not (quem.parent / "hefesto-antes").exists(), "o clique em Desfazer ligou de novo"
    assert _no_menu(a07_e55, None, exp.ACAO_DO_MOVIMENTO) == desfazer
    assert quem.read_text(encoding="utf-8") == "sem a variável"


_ATALHO = "Seus ajustes do Emu são um atalho; ligue à mão no Emu"


def test_o_motivo_do_configurador_chega_ao_menu_e_ao_clique(a07_e55, emu, tmp_path):
    casa = emu[0]
    alvo = tmp_path / "dotfiles.ini"
    alvo.write_text("meu", encoding="utf-8")
    (casa / ".config" / "emu" / "emu.ini").symlink_to(alvo)
    assert a07_e55._o_item_do_movimento("emu") == (exp.ROTULO_DO_MOVIMENTO, _ATALHO)
    menu = exp.menu_html("emu", movimento=a07_e55._o_item_do_movimento("emu"))
    assert f'aria-disabled="true" data-dica="{_ATALHO}">{exp.ROTULO_DO_MOVIMENTO}<' in menu
    with pytest.raises(RuntimeError, match=f"^{_ATALHO}. Nada foi alterado.$"):
        a07_e55._mexer_na_modificacao("emu", exp.ACAO_DO_MOVIMENTO)
    assert os.readlink(casa / ".config" / "emu" / "emu.ini") == str(alvo)
    assert not (casa / ".config" / "emu" / "hefesto-antes").exists()


@pytest.mark.parametrize("motivo", ["x" * 81, "duas\nlinhas", 7])
def test_o_motivo_torto_nao_chega(emu, motivo):
    casa, bloco = emu
    (bloco.configurador.pasta / "configurador.py").write_text(
        "import json, sys\n"
        f"json.dump({{'aplicado': False, 'motivo': {motivo!r}}}, sys.stdout)\n", encoding="utf-8")
    resposta = censo.configurar_por_processo(bloco.configurador, "estado", lar=casa,
                                             porta_dsu=26760, bwrap=False)
    assert resposta == (False, "")


def test_o_desenho_da_07_mostra_o_item_no_menu_do_emulador():
    pagina = onde.pagina("07-lancadores.html").read_text(encoding="utf-8")
    menu = pagina[pagina.index('data-menu="kytyps5"'):]
    menu = menu[:menu.index("</div>")]
    assert f'data-v="kytyps5:movimento">{exp.ROTULO_DO_MOVIMENTO}<' in menu
    assert len(exp.ROTULO_DO_DESFAZER_MOVIMENTO) <= 30


LINHAS_E56 = [{"rotulo": "Cor", "valor": "Vermelho"}]


async def _porta_e56(pasta, permissoes):
    async def escritor(metodo, pedido):
        return {"status": "ok"}

    porta = Porta(pasta / "mods.sock", EventBus(), escritor=escritor,
                  o_jogo_escreve=lambda uniq, canal: False, uniq_do_posto=lambda: P1,
                  controles=lambda: [{"uniq": P1, "jogador": 1, "cor": ""}],
                  arbitro=lambda: fonte, apelidos=ApelidosQueLembram())
    fonte = tv.FonteDeFora(tv.Teto())
    await porta.iniciar()
    porta.registrar("ficha", "exemplo", os.getpid(), permissoes)
    return porta


def _depois_do_estado(pasta, permissoes, estado):
    async def corrida():
        porta = await _porta_e56(pasta, permissoes)
        ext = _Extensao(pasta / "mods.sock")
        try:
            await asyncio.to_thread(ext.pedir, "mod.ola", {"ficha": "ficha"})
            ok = await asyncio.to_thread(ext.pedir, "luz.set", {"uniq": P1, "rgb": [255, 0, 0]})
            assert "result" in ok
            ok = await asyncio.to_thread(ext.pedir, "acessorios.estado", estado)
            assert "result" in ok
            guardado = porta.ultimo_estado_de("exemplo")
            assert guardado is not None
            return len(porta.ao_vivo_de("exemplo")["escritas"]), dict(guardado)
        finally:
            ext.fechar()
            await porta.parar()

    return asyncio.run(corrida())


def test_a_extensao_de_luz_sem_o_ligado_mantem_a_escrita_e_mostra_as_linhas(curto):
    escritas, guardado = _depois_do_estado(
        curto, ["escrever:luz", "publicar:acessorios.estado"], {"linhas": LINHAS_E56})
    assert escritas == 1
    assert guardado["ligado"] is True
    assert guardado["linhas"] == LINHAS_E56


def test_o_ligado_falso_dito_apaga_a_escrita_em_toda_extensao(curto):
    escritas, guardado = _depois_do_estado(
        curto, ["escrever:luz", "publicar:acessorios.estado"], {"ligado": False, "linhas": LINHAS_E56})
    assert (escritas, guardado["ligado"]) == (0, False)


@pytest.mark.parametrize("canal", ["aparelhos", "ler:acessorios.gesto"])
def test_no_canal_de_acessorio_o_ligado_que_falta_segue_falso(curto, canal):
    escritas, guardado = _depois_do_estado(
        curto, ["escrever:luz", "publicar:acessorios.estado", canal], {"nivel": 3})
    assert (escritas, guardado["ligado"]) == (0, False)


def test_a_extensao_que_declara_o_estilo_com_pulso_pulsa_so_nele():
    manifesto = Manifesto.model_validate({
        "id": "exemplo", "nome": "Exemplo", "api": ">=2,<3", "estilos": [DECLARADO],
        "versao": "1.0.0",
        "licenca": "MIT", "tipos": ["processo"], "processo": {"executar": ["python3", "x.py"]},
        "permissoes": ["pedir:luz.pulso", "ler:acessorios.gesto"]})
    assert [e.pulso for e in manifesto.estilos] == [True]
    sem_pulso = {**DECLARADO, "chave": "calmo", "rotulo": "Calmo", "cor": [40, 120, 255],
                 "pulso": False}
    with trazidos(DECLARADO, sem_pulso) as (estilo, calmo):
        volta, mesa = _com_o_pulso()
        for fora in ("terror", calmo.chave):
            mesa.estilo = fora
            assert volta.pulsar(P1, {"cor": VERMELHO, "periodo_s": 2}, mesa.agora) == {
                "aplicado": False, "motivo": "sem_o_estilo_do_pulso"}, fora
            _andar(volta, mesa, mesa.agora + 1.0)
            assert mesa.barra == []
        mesa.estilo = estilo.chave
        assert volta.pulsar(P1, {"cor": VERMELHO, "periodo_s": 2}, mesa.agora)["aplicado"]
        _andar(volta, mesa, mesa.agora + 1.0)
        assert mesa.barra


NOITE = "Noite"


TARDE = "Tarde"


BASE: dict[str, Any] = {"id": "pede", "nome": "Pede", "api": ">=2,<3", "tipos": ["tema"],
                        "tema": {}}


BASE["versao"] = "1.0.0"


BASE["licenca"] = "MIT"


class PonteDeMentira:
    def profile_switch(self, nome):
        return True

    def profile_reaplicar(self, nome, *, prender=False):
        return True

    def chamar(self, metodo, *a, **kw):
        return True

    def resultado(self, metodo, *a, **kw):
        return {}


@pytest.fixture
def lg_e57(tmp_path, monkeypatch):
    lugares = instalador.Lugares(codigo=tmp_path / "codigo",
                                 dados=tmp_path / "dados", registro=tmp_path / "mods.json",
                                 estado=tmp_path / "estado.json")
    monkeypatch.setattr(instalador.Lugares, "do_xdg", classmethod(lambda cls: lugares))
    for nome, valor in (("_ESCOLHIDO", ""), ("_ARMADO", None), ("_PROCURA", ""),
                        ("_PINTADO_PARA", ""), ("_ULTIMO_TIQUE", 0.0),
                        ("_RECUSA_DO_JOGO", ("", ""))):
        monkeypatch.setattr(a10_perfis, nome, valor, raising=False)
    monkeypatch.setattr(a13, "_EDITANDO", {}, raising=False)
    esquecer()
    yield lugares
    esquecer()


def _instalada_e57(lg_e57, *, estilos=None, ligada=True, mod_id="pede"):
    pasta = lg_e57.codigo / mod_id
    pasta.mkdir(parents=True, exist_ok=True)
    manifesto = {**BASE, "id": mod_id, "estilos": [DECLARADO] if estilos is None else estilos}
    (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto), encoding="utf-8")
    registro = instalador.ler_registro(lg_e57.registro)
    registro[mod_id] = instalador.Entrada(
        id=mod_id, nome="Pede", versao="1.0.0", origem="local", endereco=str(pasta),
        permissoes_aceitas=[], ligada=ligada, ligada_em="2026-10-30T10:00:00")
    instalador.gravar_registro(lg_e57.registro, registro)


def _ctx_e57():
    return Contexto(state={"active_profile": NOITE}, mesa=[], conectados=[], estados={})


def _desinstalada(lg_e57, mod_id="pede"):
    registro = instalador.ler_registro(lg_e57.registro)
    registro.pop(mod_id, None)
    instalador.gravar_registro(lg_e57.registro, registro)


def _o_disco():
    loader.save_profile(Profile(name=NOITE, match=MatchCriteria(window_class=["noite"]),
                                estilo=CHAVE), origem="régua")
    loader.save_profile(Profile(name=TARDE, match=MatchCriteria(window_class=["tarde"])),
                        origem="régua")


def _opcoes_do_estilo(nome):
    a10_perfis.selecionar(_ctx_e57(), {"hefPerfil": nome}, PonteDeMentira())
    bloco = a10_perfis.pacote(_ctx_e57())["blocos"][a10_perfis.SELETOR_DOS_ESTILOS]
    return re.findall(r"<option([^>]*)>([^<]*)</option>", bloco)


def _rotulos(opcoes):
    return [texto for _atr, texto in opcoes]


def _escolhido(opcoes):
    return [texto for atr, texto in opcoes if "selected" in atr]


def test_o_manifesto_aceita_o_estilo_que_se_declara():
    declarados = Manifesto.model_validate({**BASE, "estilos": [DECLARADO]}).estilos
    assert [e.chave for e in declarados] == [CHAVE]
    assert declarados[0].estilo().familia == tuple(DECLARADO["cor"])
    assert Manifesto.model_validate(BASE).estilos == []


@pytest.mark.parametrize(("estilos", "frase"), [
    ([CHAVE], "o estilo se declara inteiro"),
    ([{**DECLARADO, "chave": "fps"}], "«fps» já é um estilo do Hefesto"),
    ([{**DECLARADO, "chave": "arco"}], "«arco» já é um estilo do Hefesto"),
    ([{**DECLARADO, "rotulo": "Terror"}], "o rótulo «Terror» já é de um estilo do Hefesto"),
    ([{**DECLARADO, "gatilho": "Catapulta"}], "gatilho fora da lista"),
    ([{**DECLARADO, "cor": [300, 0, 0]}], "três números de 0 a 255"),
    ([{**DECLARADO, "cor": [0, 0, 0]}], "não separa quatro unidades"),
    ([{**DECLARADO, "botoes": {}}], "sem molde, omita o campo"),
    ([{**DECLARADO, "botoes": {"cross": "BTN_QUE_NAO_EXISTE"}}], "fora do que um perfil aceita"),
    ([DECLARADO, DECLARADO], "estilo repetido"),
    ([{**DECLARADO, "chaves_antigas": ["fps"]}], "«fps» já é um estilo do Hefesto"),
    ([{**DECLARADO, "chaves_antigas": [CHAVE]}], "a chave antiga é a própria chave"),
    ([{**DECLARADO, "chaves_antigas": ["quieto", "quieto"]}], "chave antiga repetida"),
    ([{**DECLARADO, "chaves_antigas": ["Quieto!"]}], "chave fora da forma"),
])
def test_o_manifesto_recusa_e57(tmp_path, estilos, frase):
    (tmp_path / "hefesto-mod.json").write_text(json.dumps({**BASE, "estilos": estilos}),
                                               encoding="utf-8")
    with pytest.raises(ManifestoRecusadoError, match=re.escape(frase)):
        ler_manifesto(tmp_path)


def test_o_catalogo_de_fabrica_nao_tem_estilo_pedido():
    assert [e.chave for e in estilos_de_jogo.ESTILOS if e.so_quando_pedido] == []
    assert not [m.chave for m in loader.MOLDES_DE_PERFIL if m.so_com_o_estilo]


def test_instalar_cria_o_estilo_e_desinstalar_o_esvazia(lg_e57):
    estilos_pedidos()
    assert CHAVE not in estilos_de_jogo.POR_CHAVE
    _instalada_e57(lg_e57, ligada=False)
    estilos_pedidos()
    trazido = estilos_de_jogo.POR_CHAVE[CHAVE]
    assert trazido.rotulo == ROTULO and estilos_de_jogo.POR_ROTULO[ROTULO] is trazido
    assert estilos_de_jogo.estilo_que_pinta(CHAVE) is trazido
    assert loader.MOLDE_POR_CHAVE[CHAVE].so_com_o_estilo == CHAVE
    _desinstalada(lg_e57)
    estilos_pedidos()
    assert CHAVE not in estilos_de_jogo.POR_CHAVE and ROTULO not in estilos_de_jogo.POR_ROTULO
    assert CHAVE not in loader.MOLDE_POR_CHAVE
    assert estilos_de_jogo.estilo_que_pinta(CHAVE) is None


def test_so_a_extensao_ligada_pede(lg_e57):
    assert estilos_pedidos() == frozenset()
    _instalada_e57(lg_e57, ligada=False)
    assert estilos_pedidos() == frozenset()
    _instalada_e57(lg_e57)
    assert estilos_pedidos() == {CHAVE}
    _instalada_e57(lg_e57, estilos=[])
    assert estilos_pedidos() == frozenset()
    assert CHAVE not in estilos_de_jogo.POR_CHAVE


def test_o_manifesto_que_nao_abre_nao_pede(lg_e57):
    _instalada_e57(lg_e57)
    (lg_e57.codigo / "pede" / "hefesto-mod.json").write_text("{", encoding="utf-8")
    assert estilos_pedidos() == frozenset()


def test_sem_extensao_a_lista_nao_oferece_o_estilo(lg_e57):
    _o_disco()
    opcoes = _opcoes_do_estilo(TARDE)
    assert ROTULO not in _rotulos(opcoes)
    assert _rotulos(opcoes)[0] == "—" and _rotulos(opcoes)[-1] == "Personalizado"
    assert "Nativo" not in _rotulos(opcoes), "D-2212-A-ABA-PERFIS-SEM-O-ESTILO-NATIVO"
    assert _escolhido(opcoes) == ["—"]
    assert "disabled" not in opcoes[0][0]


def test_com_a_extensao_ligada_a_lista_oferece_e_desligada_esconde(lg_e57):
    _o_disco()
    _instalada_e57(lg_e57)
    rotulos = _rotulos(_opcoes_do_estilo(TARDE))
    assert ROTULO in rotulos and rotulos[-1] == "Personalizado"
    _instalada_e57(lg_e57, ligada=False)
    assert ROTULO not in _rotulos(_opcoes_do_estilo(TARDE))


def test_o_perfil_que_guarda_o_estilo_o_mostra_com_a_extensao_desligada(lg_e57):
    _o_disco()
    _instalada_e57(lg_e57, ligada=False)
    assert loader.load_profile(NOITE).estilo == CHAVE
    opcoes = _opcoes_do_estilo(NOITE)
    assert _escolhido(opcoes) == [ROTULO]
    assert ROTULO not in _rotulos(_opcoes_do_estilo(TARDE))


def test_sem_a_extensao_o_perfil_guarda_a_chave_e_o_estilo_fica_vazio(lg_e57):
    _o_disco()
    assert loader.load_profile(NOITE).estilo == CHAVE
    opcoes = _opcoes_do_estilo(NOITE)
    assert ROTULO not in _rotulos(opcoes) and _escolhido(opcoes) == ["—"]
    _instalada_e57(lg_e57)
    assert _escolhido(_opcoes_do_estilo(NOITE)) == [ROTULO]


def test_o_gesto_recusa_o_estilo_sem_a_extensao_ligada(lg_e57):
    _o_disco()
    a10_perfis.selecionar(_ctx_e57(), {"hefPerfil": TARDE}, PonteDeMentira())
    with pytest.raises(RuntimeError, match="não é um dos estilos de jogo"):
        a10_perfis.editor_estilo(_ctx_e57(), {"valor": CHAVE}, PonteDeMentira())
    _instalada_e57(lg_e57, ligada=False)
    with pytest.raises(RuntimeError, match="só aparece com a extensão"):
        a10_perfis.editor_estilo(_ctx_e57(), {"valor": CHAVE}, PonteDeMentira())
    assert loader.load_profile(TARDE).estilo is None


def test_o_gesto_grava_o_estilo_com_a_extensao(lg_e57):
    _o_disco()
    _instalada_e57(lg_e57)
    a10_perfis.selecionar(_ctx_e57(), {"hefPerfil": TARDE}, PonteDeMentira())
    a10_perfis.editor_estilo(_ctx_e57(), {"valor": CHAVE}, PonteDeMentira())
    assert loader.load_profile(TARDE).estilo == CHAVE


def test_trocar_o_estilo_do_perfil_com_a_extensao_desligada_o_tira_da_lista(lg_e57):
    _o_disco()
    _instalada_e57(lg_e57, ligada=False)
    a10_perfis.selecionar(_ctx_e57(), {"hefPerfil": NOITE}, PonteDeMentira())
    a10_perfis.editor_estilo(_ctx_e57(), {"valor": "terror"}, PonteDeMentira())
    assert loader.load_profile(NOITE).estilo == "terror"
    opcoes = _opcoes_do_estilo(NOITE)
    assert ROTULO not in _rotulos(opcoes) and _escolhido(opcoes) == ["Terror"]


def _moldes(html):
    grupo = re.search(r'<optgroup label="Moldes">(.*?)</optgroup>', html, flags=re.S)
    return re.findall(r">([^<]+)</option>", grupo.group(1) if grupo else html)


def _moldes_do_mapa(ctx):
    return [m.nome for m in a13._moldes_a_vista(ctx.state.get("active_profile"))]


def test_o_molde_do_mapa_so_aparece_com_a_extensao(lg_e57):
    ctx = _ctx_e57()
    assert ROTULO not in _moldes_do_mapa(ctx)
    assert not a13._chave_valida(ctx, f"{a13.MOLDE}{CHAVE}")
    _instalada_e57(lg_e57)
    assert ROTULO in _moldes_do_mapa(ctx)
    assert a13._chave_valida(ctx, f"{a13.MOLDE}{CHAVE}")


def test_o_molde_da_navegacao_so_aparece_com_a_extensao_ou_escolhido(lg_e57):
    molde = f"{a06_navegacao.PREFIXO_DO_MOLDE}{CHAVE}"
    outro = f"{a06_navegacao.PREFIXO_DO_MOLDE}point_and_click"
    assert ROTULO not in _moldes(a06_navegacao._opcoes_dos_moldes(outro))
    with pytest.raises(ValueError, match="não existe"):
        a06_navegacao.point_and_click_perfil(Contexto(state={}, mesa=[], conectados=[],
                                                      estados={}),
                                             {"valor": molde}, PonteDeMentira())
    _instalada_e57(lg_e57, ligada=False)
    assert ROTULO in _moldes(a06_navegacao._opcoes_dos_moldes(molde))
    with pytest.raises(ValueError, match="só aparece com a extensão"):
        a06_navegacao.point_and_click_perfil(Contexto(state={}, mesa=[], conectados=[],
                                                      estados={}),
                                             {"valor": molde}, PonteDeMentira())
    _instalada_e57(lg_e57)
    assert ROTULO in _moldes(a06_navegacao._opcoes_dos_moldes(outro))
    a06_navegacao.point_and_click_perfil(Contexto(state={}, mesa=[], conectados=[], estados={}),
                                         {"valor": molde}, PonteDeMentira())
    a06_navegacao._A_MAQUINA = None
    assert a06_navegacao._o_point_and_click_de_hoje() == molde


def test_o_mapa_abre_no_molde_que_a_navegacao_guarda_com_a_extensao_desligada(lg_e57, monkeypatch):
    _instalada_e57(lg_e57, ligada=False)
    molde = f"{a13.MOLDE}{CHAVE}"
    monkeypatch.setattr(a06_navegacao, "_o_point_and_click_de_hoje", lambda ativo=None: molde)
    ctx = _ctx_e57()
    fora = Contexto(state={"active_profile": loader.NOME_DO_PADRAO}, mesa=[], conectados=[],
                    estados={})
    assert a13._chave_do_point_and_click(fora) == molde
    assert a13._chave_do_point_and_click(ctx) == a13.NAV
    assert ROTULO in _moldes_do_mapa(ctx)
    a13.mapa_perfil(ctx, {"valor": molde}, PonteDeMentira())
    monkeypatch.setattr(a06_navegacao, "_o_point_and_click_de_hoje",
                        lambda ativo=None: f"{a13.MOLDE}point_and_click")
    a13._EDITANDO.clear()
    assert ROTULO not in _moldes_do_mapa(ctx)
    with pytest.raises(RuntimeError, match="não conheço o perfil"):
        a13.mapa_perfil(ctx, {"valor": molde}, PonteDeMentira())


def test_outro_estilo_de_outra_extensao_funciona_igual(lg_e57):
    _o_disco()
    outro = {**DECLARADO, "chave": "calmo", "rotulo": "Calmo", "cor": [40, 120, 255]}
    outro.pop("botoes")
    _instalada_e57(lg_e57, estilos=[outro], mod_id="outra")
    assert estilos_pedidos() == {"calmo"}
    rotulos = _rotulos(_opcoes_do_estilo(TARDE))
    assert "Calmo" in rotulos and ROTULO not in rotulos
    a10_perfis.editor_estilo(_ctx_e57(), {"valor": "calmo"}, PonteDeMentira())
    assert loader.load_profile(TARDE).estilo == "calmo"
    _instalada_e57(lg_e57, estilos=[outro], mod_id="outra", ligada=False)
    a10_perfis.selecionar(_ctx_e57(), {"hefPerfil": NOITE}, PonteDeMentira())
    with pytest.raises(RuntimeError, match="só aparece com a extensão"):
        a10_perfis.editor_estilo(_ctx_e57(), {"valor": "calmo"}, PonteDeMentira())


def test_duas_extensoes_com_o_mesmo_estilo_nao_duplicam(lg_e57):
    _o_disco()
    _instalada_e57(lg_e57, mod_id="pede")
    _instalada_e57(lg_e57, mod_id="segunda")
    assert estilos_pedidos() == {CHAVE}
    assert _rotulos(_opcoes_do_estilo(TARDE)).count(ROTULO) == 1
    assert _moldes_do_mapa(_ctx_e57()).count(ROTULO) == 1
    _instalada_e57(lg_e57, mod_id="pede", ligada=False)
    assert ROTULO in _rotulos(_opcoes_do_estilo(TARDE))
    _instalada_e57(lg_e57, mod_id="segunda", ligada=False)
    assert ROTULO not in _rotulos(_opcoes_do_estilo(TARDE))


def test_o_estilo_torto_recusa_so_aquela_extensao(lg_e57):
    _o_disco()
    _instalada_e57(lg_e57, estilos=[{**DECLARADO, "chave": "fps"}], mod_id="torta")
    with pytest.raises(ManifestoRecusadoError, match="«fps» já é um estilo do Hefesto"):
        ler_manifesto(lg_e57.codigo / "torta")
    assert estilos_pedidos() == frozenset()
    assert ROTULO not in _rotulos(_opcoes_do_estilo(TARDE))
    _instalada_e57(lg_e57, mod_id="pede")
    assert estilos_pedidos() == {CHAVE}
    assert ROTULO in _rotulos(_opcoes_do_estilo(TARDE))


def test_o_cli_guarda_o_estilo_do_json_sem_a_extensao(lg_e57, tmp_path, monkeypatch):
    from hefesto_dualsense4unix.cli.app import app

    monkeypatch.setattr(ponte, "_run_call", lambda *a, **kw: {"active_profile": "Noite JSON"})
    corpo = tmp_path / "noite.json"
    corpo.write_text(json.dumps({"name": "Noite JSON", "match": {"type": "manual"},
                                 "estilo": CHAVE}), encoding="utf-8")
    saida = CliRunner().invoke(app, ["profile", "apply", "--file", str(corpo)])
    assert saida.exit_code == 0, saida.output
    assert loader.load_profile("Noite JSON").estilo == CHAVE
    _instalada_e57(lg_e57, ligada=False)
    assert _escolhido(_opcoes_do_estilo("Noite JSON")) == [ROTULO]


def test_o_estilo_trazido_sem_timbre_cala_o_timbre_e_o_outro_o_toca():
    from hefesto_dualsense4unix.profiles import formas_de_haptica as formas

    com_timbre = {**DECLARADO, "chave": "calmo", "rotulo": "Calmo", "cor": [40, 120, 255],
                  "sem_timbre": False}
    with trazidos(DECLARADO, com_timbre):
        assert formas.timbre_do_rumble(CHAVE, formas.IMPACTO, classes.GOLPE) is None
        assert formas.timbre_do_rumble("calmo", formas.IMPACTO, classes.GOLPE) == "golpe:impacto"


ANTIGA_E57 = "quieto"


def test_o_perfil_com_a_chave_antiga_segue_no_estilo_que_a_declara(lg_e57):
    loader.save_profile(Profile(name=NOITE, match=MatchCriteria(window_class=["noite"]),
                                estilo=ANTIGA_E57), origem="régua")
    _instalada_e57(lg_e57)
    estilos_pedidos()
    assert estilos_de_jogo.chave_do_catalogo(ANTIGA_E57) == ANTIGA_E57
    assert ANTIGA_E57 not in estilos_de_jogo.POR_CHAVE
    assert _escolhido(_opcoes_do_estilo(NOITE)) == ["—"]
    _instalada_e57(lg_e57, estilos=[{**DECLARADO, "chaves_antigas": [ANTIGA_E57]}])
    estilos_pedidos()
    assert estilos_de_jogo.chave_do_catalogo(ANTIGA_E57) == CHAVE
    assert estilos_de_jogo.POR_CHAVE[ANTIGA_E57] is estilos_de_jogo.POR_CHAVE[CHAVE]
    assert _estilo_do_catalogo(ANTIGA_E57) == CHAVE
    assert _escolhido(_opcoes_do_estilo(NOITE)) == [ROTULO]
    assert loader.load_profile(NOITE).estilo == ANTIGA_E57
    _desinstalada(lg_e57)
    estilos_pedidos()
    assert ANTIGA_E57 not in estilos_de_jogo.POR_CHAVE
    assert estilos_de_jogo.chave_do_catalogo(ANTIGA_E57) == ANTIGA_E57


def _carregar(caminho, nome):
    especificacao = importlib.util.spec_from_file_location(nome, caminho)
    assert especificacao is not None and especificacao.loader is not None
    modulo = importlib.util.module_from_spec(especificacao)
    sys.modules[nome] = modulo
    especificacao.loader.exec_module(modulo)
    return modulo


kit = _carregar(ARQUIVO_DO_KIT, "hefesto_mod")


def _nova(tmp_path, mod_id="minha-luz"):
    pasta = tmp_path / "obra" / f"hefesto-mod-{mod_id}"
    resultado = _rodar("novo", mod_id, "--em", str(pasta))
    assert resultado.exit_code == 0, resultado.output
    return pasta


def _md5(caminho):
    return hashlib.md5(caminho.read_bytes()).hexdigest()


class TestONovoCriaAPastaQueAbre:
    def test_a_pasta_nasce_com_o_que_o_guia_promete(self, tmp_path):
        pasta = _nova(tmp_path)
        for arquivo in ("hefesto-mod.json", "servidor.py", "hefesto_mod.py", "README.md", "LICENSE",
                        "pytest.ini", ".gitignore", "testes/test_servidor.py",
                        ".github/workflows/ci.yml"):
            assert (pasta / arquivo).is_file()
        assert _md5(pasta / "hefesto_mod.py") == _md5(ARQUIVO_DO_KIT)
        assert json.loads((pasta / "hefesto-mod.json").read_text(encoding="utf-8"))["id"] == (
            "minha-luz")
        assert "{{" not in (pasta / "servidor.py").read_text(encoding="utf-8")

    def test_id_que_nao_serve_recusa_e_nada_e_escrito(self, tmp_path):
        pasta = tmp_path / "x"
        resultado = _rodar("novo", "Minha Luz", "--em", str(pasta))
        assert resultado.exit_code == 1 and "não serve" in resultado.output
        assert not pasta.exists()

    def test_pasta_que_ja_tem_coisa_nao_e_sobrescrita(self, tmp_path):
        pasta = tmp_path / "x"
        pasta.mkdir()
        (pasta / "meu.txt").write_text("meu", encoding="utf-8")
        resultado = _rodar("novo", "minha-luz", "--em", str(pasta))
        assert resultado.exit_code == 1
        assert [p.name for p in pasta.iterdir()] == ["meu.txt"]

    def test_o_kit_so_importa_a_biblioteca_padrao(self):
        arvore = ast.parse(ARQUIVO_DO_KIT.read_text(encoding="utf-8"))
        usados = set()
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                usados |= {a.name.split(".")[0] for a in no.names}
            elif isinstance(no, ast.ImportFrom):
                usados.add((no.module or "").split(".")[0])
        assert usados <= set(sys.stdlib_module_names)

    def test_a_versao_do_kit_esta_no_topo_e_o_arquivo_a_diz(self):
        topo = ARQUIVO_DO_KIT.read_text(encoding="utf-8").splitlines()[:40]
        assert any(re.fullmatch(r"VERSAO_DO_KIT = \d+", linha) for linha in topo)
        argv = [sys.executable, "-I", str(ARQUIVO_DO_KIT), "versao"]
        saida = subprocess.run(argv, capture_output=True, text=True, check=True).stdout.strip()
        assert saida == str(kit.VERSAO_DO_KIT)


class TestOValidarMorde:
    def test_a_pasta_nova_confere_e_diz_o_que_pede(self, tmp_path):
        resultado = _rodar("validar", str(_nova(tmp_path)))
        assert resultado.exit_code == 0, resultado.output
        assert "confere" in resultado.output and "escrever:luz" in resultado.output

    def test_manifesto_com_erro_reprova(self, tmp_path):
        pasta = _nova(tmp_path)
        bruto = json.loads((pasta / "hefesto-mod.json").read_text(encoding="utf-8"))
        bruto["api"] = ">=9,<10"
        (pasta / "hefesto-mod.json").write_text(json.dumps(bruto), encoding="utf-8")
        resultado = _rodar("validar", str(pasta))
        assert resultado.exit_code == 1 and "confere" not in resultado.output

    def test_pasta_sem_manifesto_reprova_com_frase(self, tmp_path):
        resultado = _rodar("validar", str(tmp_path))
        assert resultado.exit_code == 1 and "hefesto-mod.json" in resultado.output

    def test_processo_que_abre_arquivo_que_nao_existe_reprova(self, tmp_path):
        pasta = _nova(tmp_path)
        (pasta / "servidor.py").unlink()
        resultado = _rodar("validar", str(pasta))
        assert resultado.exit_code == 1 and "servidor.py" in resultado.output

    def test_kit_velho_na_pasta_reprova_e_o_novo_passa(self, tmp_path):
        pasta = _nova(tmp_path)
        velho = (pasta / "hefesto_mod.py").read_text(encoding="utf-8").replace(
            f"VERSAO_DO_KIT = {kit.VERSAO_DO_KIT}\n", "VERSAO_DO_KIT = 0\n")
        (pasta / "hefesto_mod.py").write_text(velho, encoding="utf-8")
        resultado = _rodar("validar", str(pasta))
        assert resultado.exit_code == 1 and "kit" in resultado.output
        (pasta / "hefesto_mod.py").write_bytes(ARQUIVO_DO_KIT.read_bytes())
        assert _rodar("validar", str(pasta)).exit_code == 0


_EXECUTA = {"executar": ["python3", "l.py"], "fontes": [".config/emu"]}
_BLOCOS_RECUSADOS = (
    {"campo_novo": 1}, {"rotulo": ""}, {"atalhos": 1}, {"atalhos": [f"a{i}" for i in range(17)]},
    {"atalhos": []}, {"configuracao": []}, {"configuracao": ["../x"]}, {"configuracao": ["a/x"]},
    {"assinatura": "a b"},
    {"titulo_do_jogo": 1}, {"titulo_do_jogo": "("}, {"atalhos_dos_jogos": 1},
    {"atalhos_dos_jogos": True}, {"leitor": 1}, {"fixador": {**_EXECUTA, "fontes": []}},
    *({bloco: {**_EXECUTA, "fontes": []}} for bloco in ("configurador", "aplicador")),
    *({"leitor": {**_EXECUTA, **troca}} for troca in (
        {"executar": []}, {"executar": ["/x"]}, {"prazo_s": 99}, {"fontes": 1},
        {"fontes": [f".config/e{i}" for i in range(40)]}, {"fontes": ["$OUTRA/x"]},
        {"fontes": ["../x"]}, {"fontes": [".config/autostart"]})),
    {"fixador": {**_EXECUTA, "fontes": [".config/git"]}},
)


def _recusas_do_bloco_no_censo():
    arvore = ast.parse(Path(censo.__file__).read_text(encoding="utf-8"))
    funcoes = {no.name: no for no in arvore.body if isinstance(no, ast.FunctionDef)}
    por_ver, vistas, recusas = ["lancador_da_modificacao"], set(), {}
    while por_ver:
        nome = por_ver.pop()
        if nome in vistas or nome not in funcoes:
            continue
        vistas.add(nome)
        for no in ast.walk(funcoes[nome]):
            if isinstance(no, ast.Name):
                por_ver.append(no.id)
            elif (isinstance(no, ast.Raise) and isinstance(no.exc, ast.Call)
                    and getattr(no.exc.func, "id", "") == "ValueError"):
                recusas[no.lineno] = nome
    return recusas


def _pasta_de_lancador(pasta, **troca):
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "hefesto-mod.json").write_text(json.dumps({
        "id": "emu", "nome": "Emu", "versao": "0.1.0", "api": ">=2,<3", "licenca": "MIT",
        "tipos": ["lancador"], "permissoes": ["lancador"],
        "lancador": {"rotulo": "Emu", "atalhos": ["emu"], **troca}}), encoding="utf-8")
    return ler_manifesto(pasta)


def test_toda_recusa_do_bloco_lancador_e_uma_oracao_so(tmp_path):
    casos = [_pasta_de_lancador(tmp_path, **troca) for troca in _BLOCOS_RECUSADOS]
    casos.append(casos[0].model_copy(update={"lancador": ["não é objeto"]}))
    vistas = set()
    for manifesto in casos:
        with pytest.raises(InstalacaoRecusadaError) as recusa:
            instalador._conferir_o_lancador(manifesto, tmp_path)
        assert re.fullmatch(
            r"No hefesto-mod\.json, «[^»]+» (precisa|aceita|passa|aponta|tem|diz|não diz|pede"
            r"|escreve|é|não é) .+[^.]\.", recusa.value.frase), recusa.value.frase
        fim = recusa.value.__cause__.__traceback__
        while fim.tb_next is not None:
            fim = fim.tb_next
        vistas.add(fim.tb_lineno)
    faltam = {linha: nome for linha, nome in _recusas_do_bloco_no_censo().items()
              if linha not in vistas}
    assert not faltam, ("recusa do censo sem caso em _BLOCOS_RECUSADOS", faltam)


def _porta_calada():
    async def drain():
        pass

    leitor = asyncio.StreamReader()
    return leitor, kit.Porta(leitor, SimpleNamespace(write=lambda _: None, drain=drain))


async def _cancelar_o_pedido(voltas):
    leitor, porta = _porta_calada()
    tarefa = asyncio.ensure_future(porta.pedir("controles.lista"))
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    leitor.feed_data(b'{"jsonrpc": "2.0", "id": 1, "result": {"ok": true}}\n')
    for _ in range(voltas):
        await asyncio.sleep(0)
    ainda_corria = tarefa.cancel()
    await asyncio.wait({tarefa})
    porta._lendo.cancel()
    return ainda_corria, tarefa.cancelled()


def test_o_pedido_cancelado_na_volta_em_que_a_resposta_chega_cancela():
    vistos = [asyncio.run(_cancelar_o_pedido(voltas)) for voltas in range(8)]
    assert all(cancelou is ainda_corria for ainda_corria, cancelou in vistos), vistos
    assert {ainda_corria for ainda_corria, _ in vistos} == {True, False}


def test_o_pedido_sem_resposta_vence_no_prazo(monkeypatch):
    monkeypatch.setattr(kit, "PRAZO_DO_PEDIDO_S", 0.05)

    async def cena():
        _, porta = _porta_calada()
        with pytest.raises(asyncio.TimeoutError):
            await porta.pedir("controles.lista")
        porta._lendo.cancel()
        return porta._esperando

    assert asyncio.run(cena()) == {}


def test_o_kit_nao_espera_pelo_wait_for():
    fontes = [ARQUIVO_DO_KIT, *ARQUIVO_DO_KIT.parent.rglob("*.py.molde")]
    assert len(fontes) > 1
    assert [f.name for f in fontes for no in ast.walk(ast.parse(f.read_text(encoding="utf-8")))
            if "wait_for" in (getattr(no, "attr", ""), getattr(no, "name", ""))] == []


def _estragada(pasta, estrago):
    manifesto = pasta / "hefesto-mod.json"
    bruto = {**json.loads(manifesto.read_text(encoding="utf-8")), "licenca": "MIT"}
    if estrago == "bloco sem tipo":
        bruto["lancador"] = {"rotulo": "Emu"}
    manifesto.write_text(json.dumps(bruto), encoding="utf-8")
    for nome, texto in (("CHANGELOG.md", "## 0.1.0\n"), ("LICENSE", "MIT License\n"),
                        ("README.md", "## Instalar\n\n## Testes\n\n## Licença\n\nMIT\n")):
        (pasta / nome).write_text(texto, encoding="utf-8")
    if estrago == "kit velho":
        (pasta / "hefesto_mod.py").write_text("VERSAO_DO_KIT = 1\n", encoding="utf-8")
    elif estrago == "importa por dentro":
        (pasta / "mais.py").write_text("import hefesto_dualsense4unix.mods.porta\n",
                                       encoding="utf-8")
    elif estrago == "processo que falta":
        (pasta / "servidor.py").unlink()
    elif estrago == "sem manifesto":
        manifesto.unlink()
    elif estrago == "só aviso":
        (pasta / "testes" / "test_mais.py").write_text(
            "import hefesto_dualsense4unix.mods.porta\n", encoding="utf-8")
    return pasta


SEM_O_TERMINAL = ("import runpy, sys; sys.modules.update(typer=None, rich=None); "
                  "sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')")


def test_o_conferidor_recusa_o_que_o_mod_validar_recusa(tmp_path):
    raiz = Path(__file__).resolve().parents[2]
    reprovam = ("kit velho", "importa por dentro", "processo que falta", "sem manifesto",
                "bloco sem tipo")
    for i, estrago in enumerate((*reprovam, "nenhum", "só aviso")):
        pasta = _estragada(_nova(tmp_path / str(i)), estrago)
        validar = _rodar("validar", str(pasta))
        conferidor = subprocess.run(
            [sys.executable, "-c", SEM_O_TERMINAL, str(raiz / "scripts/conferir_as_extensoes.py"),
             str(pasta)], capture_output=True, text=True, timeout=120)
        esperado = int(estrago in reprovam)
        assert (validar.exit_code, conferidor.returncode) == (esperado, esperado), (
            estrago, validar.output, conferidor.stdout, conferidor.stderr)
        do_validar = validar.output.splitlines()
        ditas = [linha.split(": ", 1)[1] for linha in conferidor.stdout.splitlines()
                 if linha.startswith(("recusa ", "aviso minha-luz"))]
        assert set(ditas) == set(do_validar if esperado else do_validar[:len(ditas)]), estrago
        assert bool(ditas) is (estrago != "nenhum")


LEITOR_DA_CASA = """import json, os, pathlib
casa = pathlib.Path(os.environ["HOME"])
print(json.dumps({"pastas": [], "jogos": [
    {"chave": rom.stem, "nome": rom.stem.title(), "janela": f"emu.{rom.stem}", "caminho": str(rom),
     "abrir": ["emu", rom.stem]} for rom in sorted(casa.glob("Jogos/*.rom"))]}))
"""


def _extensao_que_le_a_casa(tmp_path, leitor_=LEITOR_DA_CASA):
    pasta = tmp_path / "emu"
    _pasta_de_lancador(pasta, comandos=["emu"], leitor={"executar": ["python3", "leitor.py"]})
    (pasta / "leitor.py").write_text(leitor_, encoding="utf-8")
    return pasta


def _casa_com_jogos(onde):
    (onde / "Jogos").mkdir(parents=True)
    for nome in ("aurora", "bruma"):
        (onde / "Jogos" / f"{nome}.rom").write_bytes(b"x")
    return onde


def _ler_a_casa(pasta, casa_, *mais):
    return _rodar("validar", str(pasta), "--ler-os-jogos", "--casa", str(casa_), *mais)


def test_o_validar_le_os_jogos_da_casa_dada_e_os_devolve_em_json(tmp_path, monkeypatch):
    exigir_caixa_do_bwrap()
    pasta, casa_ = _extensao_que_le_a_casa(tmp_path), _casa_com_jogos(tmp_path / "casa")
    monkeypatch.chdir(pasta)
    antes = {nome: os.environ.get(nome) for nome in ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME")}
    for dada in (pasta, Path()):
        feito = _ler_a_casa(dada, casa_, "--json")
        assert feito.exit_code == 0, feito.output
        lido = json.loads(feito.stdout)
        assert (lido["estado"], lido["erros"]) == ("lido", [])
        assert [(j["chave"], j["nome"], j["janela"], j["caminho"], j["abrir"], j["instalado"])
                for j in lido["jogos"]] == [
            (nome, nome.title(), f"emu.{nome}", str(casa_ / "Jogos" / f"{nome}.rom"),
             ["emu", nome], True) for nome in ("aurora", "bruma")]
    assert {nome: os.environ.get(nome) for nome in antes} == antes
    assert "2 jogos na biblioteca" in _ler_a_casa(pasta, casa_).output


def test_a_casa_que_a_caixa_nao_enxerga_e_recusada_com_frase(tmp_path, monkeypatch):
    exigir_caixa_do_bwrap()
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "sessao"))
    pasta, casa_ = _extensao_que_le_a_casa(tmp_path), _casa_com_jogos(tmp_path / "sessao" / "casa")
    (tmp_path / "atalho").symlink_to(casa_)
    for dada, frase in ((casa_, "não enxerga"), (tmp_path / "atalho", "não enxerga"),
                        (tmp_path / "nada", "não é uma pasta")):
        feito = _ler_a_casa(pasta, dada, "--json")
        assert (feito.exit_code, feito.stdout) == (1, ""), feito.output
        assert frase in feito.stderr


def test_o_validar_diz_quando_a_leitura_da_casa_nao_se_faz(tmp_path):
    exigir_caixa_do_bwrap()
    casa_ = _casa_com_jogos(tmp_path / "casa")
    feito = _ler_a_casa(_extensao_que_le_a_casa(tmp_path, "raise SystemExit(3)\n"), casa_, "--json")
    assert feito.exit_code == 1 and json.loads(feito.stdout)["estado"] == "ilegivel"
    sem_leitor = _ler_a_casa(_nova(tmp_path), casa_, "--json")
    assert sem_leitor.exit_code == 1 and "não tem leitor de jogos" in sem_leitor.stderr
    sem_ler = _rodar("validar", str(tmp_path / "emu"), "--casa", str(casa_))
    assert sem_ler.exit_code == 1 and "--ler-os-jogos" in sem_ler.output


class TestInstalarLigarEODiario:
    def test_novo_validar_instalar_ligar_e_diario_num_lar_de_mentira(self, lar_e28, tmp_path):
        pasta = _nova(tmp_path)
        assert _rodar("validar", str(pasta)).exit_code == 0
        instalada = _rodar("instalar", str(pasta))
        assert instalada.exit_code == 0 and "instalada" in instalada.output
        assert "minha-luz" in ler_registro(lar_e28.registro)
        ligada = _rodar("ligar", "minha-luz", "--sim")
        assert ligada.exit_code == 0 and "ligada" in ligada.output
        assert ler_registro(lar_e28.registro)["minha-luz"].ligada
        diario = lar_e28.pasta_do_diario("minha-luz")
        diario.mkdir(parents=True)
        (diario / "diario.log").write_text(
            "2026-11-29 10:00:01 a luz do controle 3 foi recusada: sem a permissão\n",
            encoding="utf-8")
        lido = _rodar("diario", "minha-luz")
        assert lido.exit_code == 0 and "a luz do controle 3 foi recusada" in lido.output

    def test_diario_vazio_diz_que_esta_vazio(self, lar_e28):
        resultado = _rodar("diario", "nao-existe")
        assert resultado.exit_code == 0 and "vazio" in resultado.output

    def test_diario_de_id_que_nao_e_de_extensao_recusa(self, lar_e28):
        resultado = _rodar("diario", "../x")
        assert resultado.exit_code == 1


def _servidor_da_pasta(pasta):
    sys.path.insert(0, str(pasta))
    try:
        return _carregar(pasta / "servidor.py", f"servidor_{abs(hash(str(pasta)))}")
    finally:
        sys.path.remove(str(pasta))


class TestOExemploPiscaOsControlesUmPorUm:
    @pytest.mark.parametrize("mesa", list(kit.MESAS_DE_ENSAIO))
    def test_cada_controle_da_lista_pisca_uma_vez_na_ordem(self, tmp_path, mesa):
        servidor = _servidor_da_pasta(_nova(tmp_path))
        controles = kit.controles_da_mesa(mesa)

        async def cena():
            async with kit.PortaDeMentira(controles) as mentira:
                porta = await kit.abrir_a_porta(kit.ambiente_do_hefesto(mentira.ambiente()))
                piscaram = await servidor.piscar_todos(porta, espera_s=0)
                porta.fechar()
                return piscaram, mentira.pedidos_de("luz.set")

        piscaram, pedidos = asyncio.run(cena())
        esperado = [c["uniq"] for c in controles]
        assert piscaram == esperado
        assert [p["uniq"] for p in pedidos] == esperado
        assert all(p["rgb"] and p["ate_ms"] > 0 for p in pedidos)

    def test_o_controle_recusado_nao_derruba_os_outros(self, tmp_path):
        servidor = _servidor_da_pasta(_nova(tmp_path))
        controles = kit.controles_da_mesa("quatro-mista")
        vez = {"n": 0}

        def luz(params):
            vez["n"] += 1
            if vez["n"] == 2:
                raise kit.RecusaDaPorta("teto de efeitos cheio", -32014)
            return {}

        async def cena():
            async with kit.PortaDeMentira(controles) as mentira:
                mentira.respostas["luz.set"] = luz
                porta = await kit.abrir_a_porta(kit.ambiente_do_hefesto(mentira.ambiente()))
                piscaram = await servidor.piscar_todos(porta, espera_s=0)
                porta.fechar()
                return piscaram, len(mentira.pedidos_de("luz.set"))

        piscaram, pedidos = asyncio.run(cena())
        assert pedidos == 4
        assert piscaram == [controles[i]["uniq"] for i in (0, 2, 3)]

    def test_a_recusa_em_todo_pedido_deixa_a_lista_toda_tentada(self, tmp_path):
        servidor = _servidor_da_pasta(_nova(tmp_path))

        async def cena():
            async with kit.PortaDeMentira() as mentira:
                mentira.recusas["luz.set"] = (-32010, "sem a permissão")
                porta = await kit.abrir_a_porta(kit.ambiente_do_hefesto(mentira.ambiente()))
                piscaram = await servidor.piscar_todos(porta, espera_s=0)
                porta.fechar()
                return piscaram, len(mentira.pedidos_de("luz.set"))

        assert asyncio.run(cena()) == ([], 4)

    def test_o_processo_de_verdade_pisca_os_quatro_e_sai_no_sigterm(self, tmp_path):
        pasta = _nova(tmp_path)

        async def cena():
            async with kit.PortaDeMentira(kit.controles_da_mesa("quatro-mista")) as mentira:
                env = {"PATH": os.environ.get("PATH", ""), **mentira.ambiente("minha-luz")}
                processo = await asyncio.create_subprocess_exec(
                    sys.executable, "-I", "servidor.py", cwd=str(pasta), env=env,
                    stderr=asyncio.subprocess.PIPE)
                limite = time.monotonic() + 20
                while len(mentira.pedidos_de("luz.set")) < 4 and time.monotonic() < limite:
                    await asyncio.sleep(0.1)
                pedidos = [p["uniq"] for p in mentira.pedidos_de("luz.set")]
                processo.send_signal(signal.SIGTERM)
                _, erro = await asyncio.wait_for(processo.communicate(), 10)
                assert processo.returncode == 0, erro.decode()
                return pedidos

        assert asyncio.run(cena()) == [c["uniq"] for c in kit.controles_da_mesa("quatro-mista")]

    def test_fora_do_hefesto_o_exemplo_sai_com_a_frase_no_diario(self, tmp_path):
        pasta = _nova(tmp_path)
        proc = subprocess.run([sys.executable, "-I", "servidor.py"], cwd=pasta, env={},
                              capture_output=True, text=True, timeout=20)
        assert proc.returncode == 2 and "quem abre esta extensão é o Hefesto" in proc.stderr

    def test_os_testes_que_o_molde_traz_passam_na_pasta_nova(self, tmp_path):
        pasta = _nova(tmp_path)
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-c",
             str(pasta / "pytest.ini"), "--rootdir", str(pasta)],
            cwd=pasta, capture_output=True, text=True, timeout=120,
            env={"PATH": os.environ.get("PATH", ""), "PYTHONPATH": "",
                 "TMPDIR": os.environ.get("TMPDIR", "/tmp")})
        assert proc.returncode == 0



def _com_opcoes(pasta, **mais):
    arquivo = pasta / "hefesto-mod.json"
    bruto = json.loads(arquivo.read_text(encoding="utf-8"))
    bruto.update(opcoes=copy.deepcopy(OPCOES), **EXTRA, **mais)
    bruto["permissoes"].append("publicar:acessorios.estado")
    arquivo.write_text(json.dumps(bruto), encoding="utf-8")
    return pasta


@pytest.fixture
def hefesto_do_kit(monkeypatch):
    fonte = str(Path(hefesto_dualsense4unix.__file__).resolve().parents[1])
    monkeypatch.setenv("PYTHONPATH", fonte)
    monkeypatch.setenv("HEFESTO_COMANDO",
                       f"{sys.executable} -m hefesto_dualsense4unix.cli.app")


def _a_janela_instalada(mod_id, aba=""):
    item = next(i for i in a07_lancadores._ler_as_instaladas() if i.entrada.id == mod_id)
    a07_lancadores._MEXIDA.limpar()
    a07_lancadores._MEXIDA.aba = aba
    a07_lancadores._montar_a_janela_da_extensao(mod_id, item)
    html = a07_lancadores._MEXIDA.html_mod
    a07_lancadores._MEXIDA.limpar()
    return html


class TestODesenharEscreveAJanelaQueATelaMonta:
    @pytest.mark.parametrize(("opcoes_", "aba"), [(False, ""), (True, ""), (True, "Botões")])
    def test_a_janela_da_pasta_e_a_da_extensao_instalada(self, lar_e28, tmp_path, opcoes_, aba):
        pasta = _nova(tmp_path)
        if opcoes_:
            _com_opcoes(pasta)
        saida = tmp_path / "janela.html"
        feito = _rodar("desenhar", str(pasta), "--saida", str(saida), "--aba", aba)
        assert feito.exit_code == 0, feito.output
        assert not ler_registro(lar_e28.registro) and not lar_e28.codigo.exists()
        assert _rodar("instalar", str(pasta)).exit_code == 0
        assert saida.read_bytes() == _a_janela_instalada("minha-luz", aba).encode()

    def test_aba_que_a_janela_nao_tem_recusa_e_diz_as_que_ha(self, lar_e28, tmp_path):
        saida = tmp_path / "janela.html"
        feito = _rodar("desenhar", str(_com_opcoes(_nova(tmp_path))), "--saida", str(saida),
                       "--aba", "Nenhuma")
        assert feito.exit_code == 1 and not saida.exists()
        assert "Mão, Botões" in feito.output.replace("\n", " ")

    def test_o_kit_devolve_a_mesma_janela(self, lar_e28, tmp_path, hefesto_do_kit):
        pasta = _com_opcoes(_nova(tmp_path))
        janela_ = kit.desenhar_a_janela(pasta, "Botões")
        assert _rodar("instalar", str(pasta)).exit_code == 0
        assert janela_ == _a_janela_instalada("minha-luz", "Botões")
        with pytest.raises(kit.ComandoDoHefestoError, match="não tem a aba"):
            kit.desenhar_a_janela(pasta, "Nenhuma")

    def test_sem_o_hefesto_o_kit_diz_o_que_falta(self, monkeypatch, tmp_path):
        monkeypatch.delenv("HEFESTO_COMANDO", raising=False)
        monkeypatch.setenv("PATH", str(tmp_path))
        with pytest.raises(kit.ComandoDoHefestoError, match="HEFESTO_COMANDO"):
            kit.desenhar_a_janela(tmp_path)


async def _pedir_no_ensaio(porta, metodo, params):
    try:
        return await porta.pedir(metodo, params)
    except kit.RecusaDaPorta as recusa:
        return recusa


def _no_ensaio(roteiro, *args, **mais):
    async def cena():
        async with kit.PortaDeEnsaio(*args, **mais) as ensaio:
            porta = await kit.abrir_a_porta(kit.ambiente_do_hefesto(ensaio.ambiente()))
            try:
                return await roteiro(ensaio, porta)
            finally:
                porta.fechar()

    return asyncio.run(cena())


@pytest.mark.usefixtures("hefesto_do_kit")
class TestOEnsaioServeAPortaDeVerdade:
    def test_a_mesa_mista_recebe_a_luz_de_cada_controle_e_recusa_o_que_nao_se_pediu(self, tmp_path):
        servidor = _servidor_da_pasta(_nova(tmp_path))

        async def roteiro(ensaio, porta):
            piscaram = await servidor.piscar_todos(porta, espera_s=0)
            lista = await porta.pedir("controles.lista")
            recusa = await _pedir_no_ensaio(
                porta, "vibracao.set", {"uniq": piscaram[0], "fraco": 1, "forte": 1})
            return ensaio, piscaram, lista["controles"], recusa, ensaio._processo.pid

        ensaio, piscaram, lista, recusa, pid = _no_ensaio(
            roteiro, "quatro-mista", pasta=tmp_path / "obra" / "hefesto-mod-minha-luz")
        mesa = kit.controles_da_mesa("quatro-mista")
        assert piscaram == [c["uniq"] for c in mesa]
        assert [p["uniq"] for p in ensaio.pedidos_de("luz.set")] == piscaram
        assert [(c["uniq"], c["jogador"], c["transporte"]) for c in lista] == [
            (c["uniq"], c["jogador"], c["transporte"]) for c in mesa]
        assert [c["modo"] for c in ensaio.controles] == ["dualsense", "xbox", "navegacao",
                                                         "dualsense"]
        assert isinstance(recusa, kit.RecusaDaPorta) and recusa.codigo == CODE_SEM_PERMISSAO
        assert [r["codigo"] for r in ensaio.recusas_de("vibracao.set")] == [CODE_SEM_PERMISSAO]
        assert not Path(f"/proc/{pid}").exists() and not Path(ensaio.caminho).parent.exists()

    def test_a_resposta_e_a_do_modo_de_cada_controle(self):
        async def roteiro(ensaio, porta):
            return [await _pedir_no_ensaio(porta, "luz.set", {
                "uniq": c["uniq"], "rgb": [9, 0, 0]}) for c in ensaio.controles]

        for modos, codigos in ((["dualsense", "xbox", "navegacao"], [None] * 4),
                               (["nativo", "xbox", "steam_input", "navegacao"],
                                [CODE_O_JOGO_ESCREVE, None, CODE_O_JOGO_ESCREVE, None])):
            feito = _no_ensaio(roteiro, "quatro-radio", permissoes=["escrever:luz"], modos=modos)
            assert [getattr(r, "codigo", None) for r in feito] == codigos

    def test_os_eventos_do_arquivo_e_os_do_teste_chegam_a_extensao(self, tmp_path):
        roteiro_ = tmp_path / "eventos.jsonl"
        roteiro_.write_text('{"jogador": 2, "botao": "cross"}\n'
                            '{"jogador": 2, "botao": "cross", "apertado": false}\n'
                            '{"jogador": 4, "giro": [90, 0, 0], "acel": [0, 1, 0]}', encoding="utf-8")

        async def roteiro(ensaio, porta):
            await porta.pedir("eventos.assinar", {"topicos": ["botoes", "movimento"]})
            await ensaio.esperar(lambda linha: linha.get("evento") == 3)
            await ensaio.apertar(ensaio.controles[0]["uniq"], "l2")
            with pytest.raises(ValueError, match="botão desconhecido"):
                await ensaio.apertar(ensaio.controles[0]["uniq"], "x")
            with pytest.raises(ValueError, match=f"{MODO_AUTOMATICO}, {MODO_PERSONALIZADO} ou "):
                await ensaio.entregar(ensaio.controles[0]["uniq"], "luz", "minha")
            vistos = []
            while len(vistos) < 4:
                vistos.append((await asyncio.wait_for(porta.eventos.get(), 5))["params"]["dados"])
            return vistos

        vistos = _no_ensaio(roteiro, "p2-e-p4", eventos=roteiro_,
                            permissoes=["ler:botoes", "ler:movimento"])
        botoes = [(d["jogador"], d["botao"], d["pressed"]) for d in vistos if "botao" in d]
        assert botoes == [(2, "cross", True), (2, "cross", False), (2, "l2", True)]
        assert [(d["jogador"], d["giro"]["x"], d["acel"]["y"]) for d in vistos if "giro" in d] == [
            (4, 90, 1)]

    def test_a_extensao_com_pilula_so_escreve_na_secao_entregue(self, tmp_path):
        pasta = _nova(tmp_path)
        arquivo = pasta / "hefesto-mod.json"
        arquivo.write_text(json.dumps({**json.loads(arquivo.read_text(encoding="utf-8")),
                                       "modos_de_aba": [UM_MODO]}), encoding="utf-8")

        async def roteiro(ensaio, porta):
            um, dois = (c["uniq"] for c in ensaio.controles[:2])
            antes = await _pedir_no_ensaio(porta, "luz.set", {"uniq": um, "rgb": [9, 0, 0]})
            await ensaio.entregar(um, "luz")
            return antes, [await _pedir_no_ensaio(porta, "luz.set", {"uniq": u, "rgb": [9, 0, 0]})
                           for u in (um, dois)]

        antes, (dela, do_outro) = _no_ensaio(roteiro, pasta=pasta)
        assert antes.codigo == do_outro.codigo == CODE_NAO_ESCREVEU
        assert antes.dados == {"canal": "luz", "secao": "luz", "modo": "automatico",
                               "motivo": "secao"}
        assert isinstance(dela, dict)

    def test_o_kit_morto_nao_deixa_o_ensaio_aberto(self, tmp_path):
        cena = ("import asyncio, os, sys\nimport hefesto_mod as kit\n"
                "async def cena():\n"
                "    ensaio = await kit.PortaDeEnsaio(permissoes=['escrever:luz']).__aenter__()\n"
                "    print(ensaio._processo.pid, ensaio._pasta, flush=True)\n"
                "    os._exit(0)\n"
                "asyncio.run(cena())\n")
        (tmp_path / "hefesto_mod.py").write_bytes(ARQUIVO_DO_KIT.read_bytes())
        (tmp_path / "cena.py").write_text(cena, encoding="utf-8")
        dito = subprocess.run([sys.executable, "cena.py"], cwd=tmp_path, capture_output=True,
                              text=True, timeout=90)
        assert dito.returncode == 0, dito.stderr
        pid, pasta = dito.stdout.split()
        limite = time.monotonic() + 10
        while Path(f"/proc/{pid}").exists() and time.monotonic() < limite:
            time.sleep(0.05)
        shutil.rmtree(pasta, ignore_errors=True)
        assert not Path(f"/proc/{pid}").exists()


class TestOEnsaioNaoTocaNoServicoDeQuemUsa:
    def test_o_socket_do_servico_e_recusado(self, lar_e28, tmp_path):
        pasta = _nova(tmp_path)
        for socket_ in (xdg_paths.mods_socket_path(), xdg_paths.ipc_socket_path(),
                        Path(f"/run/user/{os.getuid()}/hefesto-dualsense4unix/mods.sock")):
            feito = _rodar("ensaio", str(pasta), "--socket", str(socket_))
            assert feito.exit_code == 1, socket_
            assert "da pasta do serviço" in feito.output.replace("\n", " ")
            assert socket_.is_relative_to("/run") or not socket_.exists()

    def test_o_atalho_para_o_socket_do_servico_e_recusado(self, lar_e28, tmp_path):
        do_servico = xdg_paths.mods_socket_path()
        do_servico.parent.mkdir(parents=True, exist_ok=True)
        do_servico.touch()
        atalho = tmp_path / "m.sock"
        atalho.symlink_to(do_servico)
        feito = _rodar("ensaio", str(_nova(tmp_path)), "--socket", str(atalho))
        assert feito.exit_code == 1 and do_servico.exists() and atalho.is_symlink()

    def test_o_que_nao_ha_recusa_com_a_lista(self, tmp_path):
        base = ("ensaio", str(tmp_path), "--permissao", "escrever:luz", "--socket",
                str(tmp_path / "m.sock"))
        for mais, dito in ((("--mesa", "cinco"), "quatro-mista"), (("--modos", "outro"), "xbox"),
                           (("--eventos", str(tmp_path / "nada")), "Não há o arquivo")):
            feito = _rodar(*base, *mais)
            assert feito.exit_code == 1 and dito in feito.output.replace("\n", " ")


PASSAM_EM_TODA_SECAO: dict[str, dict[str, Any]] = {
    "luz.pulso": {"parar": True},
    "corpo.ligar": {"ate_ms": 1000},
    "alto_falante.ligar": {"ate_ms": 1000},
    "mira.ligada": {"ligada": True},
    "vibracao.escala": {"escala": 1},
}


def _pedidos_da_secao():
    pedidos = [(m, P1_E19, p) for m, (_canal, p) in sorted(ESCREVEM.items())]
    pedidos += [(m, P1_E19, p) for tabela in (SOLTAM, PASSAM_EM_TODA_SECAO)
                for m, p in sorted(tabela.items())]
    return pedidos + [(m, "todos", ESCREVEM[m][1]) for m in ("mira.peso", "mira.ligada")]


def _o_desfecho(resposta):
    erro = resposta.get("error")
    return None if erro is None else (erro["code"], erro["message"], erro.get("data"))


class TestAPortaDeMentiraCobraASecaoComoAPorta:
    def test_as_tabelas_do_kit_sao_as_da_porta(self):
        assert tv.SECAO_DO_CANAL == kit.SECAO_DO_CANAL
        assert porta_mod._NOME_DA_SECAO == kit._NOME_DA_SECAO
        assert {m: c for m, (c, _p) in ESCREVEM.items()} == kit.CANAL_DO_METODO
        assert kit.CODIGO_DA_SECAO == CODE_NAO_ESCREVEU and kit.MODO_AUTOMATICO == MODO_AUTOMATICO

    @pytest.mark.parametrize("com_pilula", [True, False])
    @pytest.mark.parametrize("pilula", [MODO_AUTOMATICO, MODO_PERSONALIZADO, OUTRA, DELA])
    def test_cada_metodo_tem_a_mesma_recusa_na_porta_e_na_mentira(
            self, monkeypatch, pilula, com_pilula):
        pedidos = _pedidos_da_secao()
        mesa = _MesaE19(monkeypatch, com_pilula=com_pilula)
        mesa.fonte.relogio = partial(next, itertools.count(0.0, 9.0))

        async def na_porta(pedir, _porta):
            mesa.ler(_perfil(pilula))
            return [_o_desfecho(await pedir(m, {"uniq": u, **p})) for m, u, p in pedidos]

        async def na_mentira():
            controles = [{"uniq": u, "jogador": i + 1, "transporte": "usb"}
                         for i, u in enumerate((P1_E19, P2_E19, P3, P4))]
            async with kit.PortaDeMentira(controles, com_pilula=com_pilula) as mentira:
                for uniq, secoes in mentira.secoes.items():
                    for secao in secoes:
                        mentira.entregar(uniq, secao, *([] if pilula == DELA else [pilula]))
                porta = await kit.abrir_a_porta(kit.ambiente_do_hefesto(mentira.ambiente()))
                feitos = []
                for metodo, uniq, params in pedidos:
                    try:
                        await porta.pedir(metodo, {"uniq": uniq, **params})
                        feitos.append(None)
                    except kit.RecusaDaPorta as recusa:
                        feitos.append((recusa.codigo, str(recusa), recusa.dados))
                porta.fechar()
                return feitos

        da_porta, da_mentira = _pela_porta_e19(mesa, na_porta), asyncio.run(na_mentira())
        assert list(zip(pedidos, da_mentira, strict=True)) == list(
            zip(pedidos, da_porta, strict=True))
        cala = pilula != DELA and (com_pilula or pilula == OUTRA)
        assert sum(d is not None for d in da_porta) == (
            len(pedidos) - len(PASSAM_EM_TODA_SECAO) if cala else 0)

    def test_so_a_secao_entregue_daquele_controle_aceita(self):
        async def cena():
            async with kit.PortaDeMentira("quatro-mista", com_pilula=True) as mentira:
                um, dois = (c["uniq"] for c in mentira.controles[:2])
                mentira.entregar(um, "luz")
                porta = await kit.abrir_a_porta(kit.ambiente_do_hefesto(mentira.ambiente()))
                feitos = [await _pedir_no_ensaio(porta, m, {"uniq": u, **ESCREVEM[m][1]})
                          for m, u in (("luz.set", um), ("luz.set", dois), ("vibracao.set", um))]
                porta.fechar()
                return [getattr(f, "codigo", None) for f in feitos]

        assert asyncio.run(cena()) == [None, CODE_NAO_ESCREVEU, CODE_NAO_ESCREVEU]

    @pytest.mark.parametrize("modos", [[], [{"id": "luz", "rotulo": "Luz", "dica": "A extensão governa a seção.",
                                              "abas": ["05"]}]])
    def test_a_mentira_le_a_pilula_do_manifesto_ao_lado_do_kit(self, tmp_path, modos):
        pasta = _nova(tmp_path)
        arquivo = pasta / "hefesto-mod.json"
        arquivo.write_text(json.dumps({**json.loads(arquivo.read_text(encoding="utf-8")),
                                       "modos_de_aba": modos}), encoding="utf-8")
        assert _rodar("validar", str(pasta)).exit_code == 0
        assert _carregar(pasta / "hefesto_mod.py", f"kit_{len(modos)}_da_pasta"
                         ).PortaDeMentira().com_pilula is bool(modos)


SERVIDOR_DE_FORA = textwrap.dedent("""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent))

    import hefesto_mod as kit

    COR = [0, 200, 80]


    async def principal(ambiente):
        porta = await kit.abrir_a_porta(ambiente)
        await porta.pedir("eventos.assinar", {"topicos": ["botoes"]})
        while True:
            evento = await porta.eventos.get()
            if evento.get("method") == "porta.fechou":
                return
            dados = evento.get("params", {}).get("dados", {})
            if dados.get("botao") == "cross" and dados.get("pressed"):
                await porta.pedir("luz.set", {"uniq": dados["uniq"], "rgb": COR})


    raise SystemExit(kit.rodar(principal))
""")

POR_DENTRO = textwrap.dedent("""
    import importlib
    import hefesto_dualsense4unix.core.events
    from hefesto_dualsense4unix import interface
    from hefesto_dualsense4unix.mods import kit, porta
    from hefesto_dualsense4unix.mods.kit import ARQUIVO_DO_KIT
    from hefesto_dualsense4unix.daemon.subsystems.poll import botoes_de_cada_controle
    from .vizinho import algo
    importlib.import_module("hefesto_dualsense4unix.profiles.schema")
    pytest.importorskip("hefesto_dualsense4unix")
""")


def _a_extensao_de_fora(base):
    pasta = base / "hefesto-mod-de-fora"
    pasta.mkdir(parents=True)
    shutil.copyfile(ARQUIVO_DO_KIT, pasta / "hefesto_mod.py")
    (pasta / "servidor.py").write_text(SERVIDOR_DE_FORA, encoding="utf-8")
    (pasta / "hefesto-mod.json").write_text(json.dumps({
        "id": "de-fora", "nome": "De fora", "versao": "0.1.0", "api": ">=2,<3",
        "licenca": "MIT", "tipos": ["processo"],
        "processo": {"executar": ["python3", "-I", "servidor.py"]},
        "permissoes": ["ler:botoes", "escrever:luz"]}), encoding="utf-8")
    return pasta


class TestAExtensaoDeForaSoUsaAPorta:
    def test_a_extensao_feita_so_com_o_kit_acende_a_luz_do_controle_que_apertou(
            self, lar_e1, curto):
        pasta = _a_extensao_de_fora(curto / "fora")
        assert kit.importacoes_de_dentro(pasta) == []
        instalar(str(pasta), lugares=lar_e1)
        _base._ligar_vendo("de-fora", lar_e1)
        escritas = []

        def luzes():
            return [p["uniq"] for m, p in escritas if m == "led.set"]

        async def corrida():
            supervisor = _supervisor(lar_e1, escritas=escritas, procurar_bwrap=False,
                                     prazo_da_apresentacao_s=30.0)
            fonte = tv.FonteDeFora(tv.Teto())
            supervisor.porta._arbitro = lambda: fonte
            await supervisor.iniciar()
            try:
                await _ate(lambda: getattr(supervisor.estado_de("de-fora"), "estado", "")
                           == "rodando" and supervisor.porta.le_os_botoes())
                porta = supervisor.porta
                acesas = {}
                for mesa in kit.MESAS_DE_ENSAIO:
                    controles = kit.controles_da_mesa(mesa)
                    jogadores = {c["uniq"]: c["jogador"] for c in controles}
                    soltos = {c["uniq"]: frozenset[str]() for c in controles}
                    acesas[mesa] = []
                    for controle in controles:
                        antes = len(luzes())
                        porta.botoes_do_tique(soltos, jogadores.get)
                        porta.botoes_do_tique({**soltos, controle["uniq"]: frozenset({"cross"})},
                                              jogadores.get)
                        await _ate(lambda antes=antes: len(luzes()) > antes, prazo=10.0)
                        await asyncio.sleep(0.05)
                        porta.botoes_do_tique(soltos, jogadores.get)
                        acesas[mesa].append((controle["uniq"], luzes()[antes:]))
                return acesas
            finally:
                await supervisor.parar()

        try:
            resultado = asyncio.run(corrida())
        except AssertionError as erro:
            diario = sup.diario_da_extensao(lar_e1, "de-fora")
            lido = diario.read_text(errors="replace")[-2000:] if diario.exists() else ""
            raise AssertionError(f"{erro}; escritas={escritas[-5:]}; diário={lido}") from erro
        for mesa, acesas in resultado.items():
            for uniq, novas in acesas:
                assert novas == [uniq], (mesa, uniq, novas)

    def test_a_regua_do_kit_acha_cada_jeito_de_importar_por_dentro(self, tmp_path):
        (tmp_path / "testes").mkdir()
        (tmp_path / "testes" / "test_x.py").write_text(POR_DENTRO, encoding="utf-8")
        for escondida in (".venv", "__pycache__"):
            (tmp_path / escondida).mkdir()
            (tmp_path / escondida / "y.py").write_text(POR_DENTRO, encoding="utf-8")
        (tmp_path / "quebrado.py").write_text("def (:\n", encoding="utf-8")
        assert [str(a) for a in kit.importacoes_de_dentro(tmp_path)] == [
            "testes/test_x.py:3 hefesto_dualsense4unix.core.events",
            "testes/test_x.py:4 hefesto_dualsense4unix.interface",
            "testes/test_x.py:5 hefesto_dualsense4unix.mods.porta",
            "testes/test_x.py:7 hefesto_dualsense4unix.daemon.subsystems.poll",
            "testes/test_x.py:9 hefesto_dualsense4unix.profiles.schema",
            "testes/test_x.py:10 hefesto_dualsense4unix",
        ]
        argv = [sys.executable, "-I", str(ARQUIVO_DO_KIT), "fronteira", str(tmp_path)]
        feito = subprocess.run(argv, capture_output=True, text=True, timeout=30)
        assert feito.returncode == 1 and feito.stdout.count("importa o Hefesto por dentro") == 6
        (tmp_path / "testes" / "test_x.py").unlink()
        feito = subprocess.run(argv, capture_output=True, text=True, timeout=30)
        assert (feito.returncode, feito.stdout) == (0, "")

    def test_o_validar_recusa_o_codigo_que_importa_por_dentro_e_avisa_no_teste(self, tmp_path):
        pasta = _nova(tmp_path)
        limpo = _rodar("validar", str(pasta))
        assert limpo.exit_code == 0 and "por dentro" not in limpo.output
        linha = "from hefesto_dualsense4unix.core.events import EventBus\n"
        servidor = pasta / "servidor.py"
        original = servidor.read_text(encoding="utf-8")
        servidor.write_text(linha + original, encoding="utf-8")
        recusado = _rodar("validar", str(pasta))
        assert recusado.exit_code == 1 and "servidor.py:1" in recusado.output
        servidor.write_text(original, encoding="utf-8")
        teste = pasta / "testes" / "test_servidor.py"
        teste.write_text(linha + teste.read_text(encoding="utf-8"), encoding="utf-8")
        avisado = _rodar("validar", str(pasta))
        assert avisado.exit_code == 0, avisado.output
        assert "testes/test_servidor.py:1" in avisado.output and "por dentro" in avisado.output

    @pytest.mark.parametrize("tipo", ["processo", "lancador"])
    def test_o_teste_do_molde_reprova_a_importacao_por_dentro(self, tmp_path, tipo):
        pasta = tmp_path / f"hefesto-mod-{tipo}"
        assert _rodar("novo", "de-fora", "--em", str(pasta), "--tipo", tipo).exit_code == 0
        teste = next((pasta / "testes").glob("test_*.py"))
        rodar = [sys.executable, "-I", "-c",
                 "import runpy, sys; runpy.run_path(sys.argv[1])"
                 "['test_a_extensao_so_importa_a_porta_do_hefesto']()", str(teste)]
        assert subprocess.run(rodar, cwd=pasta, capture_output=True, timeout=30).returncode == 0
        (pasta / "ajuda.py").write_text("import hefesto_dualsense4unix.core\n", encoding="utf-8")
        assert subprocess.run(rodar, cwd=pasta, capture_output=True, timeout=30).returncode != 0


class TestOsLeitoresTemTeto:
    def test_o_arquivo_passa_do_teto_e_o_aviso_diz_em_bytes(self, tmp_path):
        arquivo = tmp_path / "grande.ini"
        arquivo.write_bytes(b"a" * 100)
        leitura = kit.Leitura()
        assert len(kit.ler_com_teto(arquivo, leitura, teto=40)) == 40
        assert "40 bytes" in leitura.aviso
        sem_corte = kit.Leitura()
        assert len(kit.ler_com_teto(arquivo, sem_corte, teto=100)) == 100 and not sem_corte.aviso

    def test_arquivo_que_nao_abre_devolve_vazio(self, tmp_path):
        assert kit.ler_com_teto(tmp_path / "nao-existe") == ""

    def test_a_varredura_para_no_teto_de_entradas_e_diz(self, tmp_path):
        for i in range(30):
            (tmp_path / f"j{i}.txt").write_text("x", encoding="utf-8")
        leitura = kit.Leitura()
        achados = list(kit.varrer([tmp_path], leitura=leitura, teto_de_entradas=10))
        assert len(achados) <= 10 and "10 entradas" in leitura.aviso

    def test_a_varredura_para_no_teto_de_tempo_e_diz(self, tmp_path):
        for i in range(5):
            (tmp_path / f"j{i}.txt").write_text("x", encoding="utf-8")
        tempos = iter(range(0, 100))
        leitura = kit.Leitura()
        list(kit.varrer([tmp_path], leitura=leitura, teto_de_segundos=2,
                        relogio=lambda: float(next(tempos))))
        assert "2 s" in leitura.aviso

    def test_a_pasta_que_nao_abre_e_pulada_e_as_outras_entram(self, tmp_path):
        (tmp_path / "boa").mkdir()
        (tmp_path / "boa" / "a.txt").write_text("x", encoding="utf-8")
        leitura = kit.Leitura()
        achados = list(kit.varrer([tmp_path / "nao-existe", tmp_path], leitura=leitura))
        assert [p.name for p in achados] == ["a.txt"]
        assert str(tmp_path / "nao-existe") not in leitura.pastas
        assert str(tmp_path) in leitura.pastas

    def test_a_varredura_nao_desce_alem_do_fundo_nem_segue_link(self, tmp_path):
        fundo = tmp_path / "a" / "b" / "c"
        fundo.mkdir(parents=True)
        (fundo / "longe.txt").write_text("x", encoding="utf-8")
        (tmp_path / "elo").symlink_to(fundo, target_is_directory=True)
        assert list(kit.varrer([tmp_path], fundo=1)) == []
        assert [p.name for p in kit.varrer([tmp_path], fundo=3)] == ["longe.txt"]

    def test_a_lista_do_qsettings_respeita_as_aspas(self):
        assert kit.lista_do_qsettings('a, "b, c" ,d,,') == ["a", "b, c", "d"]

    def test_xdg_so_aceita_caminho_absoluto(self, monkeypatch):
        monkeypatch.setenv("XDG_CONFIG_HOME", "relativo")
        assert kit.xdg("XDG_CONFIG_HOME", Path("/padrao")) == Path("/padrao")
        monkeypatch.setenv("XDG_CONFIG_HOME", "/abs")
        assert kit.xdg("XDG_CONFIG_HOME", Path("/padrao")) == Path("/abs")


class TestAPortaDeMentiraFalaComoAPorta:
    def test_ficha_errada_fecha_a_conexao_e_a_recusa_vira_excecao(self):
        async def cena():
            async with kit.PortaDeMentira() as mentira:
                errada = await kit.Porta.abrir(mentira.caminho)
                with pytest.raises((ConnectionError, asyncio.TimeoutError)):
                    await errada.pedir("mod.ola", {"ficha": "outra"})
                certa = await kit.abrir_a_porta(kit.ambiente_do_hefesto(mentira.ambiente()))
                mentira.recusas["luz.set"] = (-32010, "sem a permissão")
                try:
                    await certa.pedir("luz.set", {"uniq": "x"})
                except kit.RecusaDaPorta as recusa:
                    return True, recusa.codigo
                return False, None

        assert asyncio.run(cena()) == (True, -32010)

    def test_o_evento_empurrado_chega_na_fila(self):
        async def cena():
            async with kit.PortaDeMentira() as mentira:
                porta = await kit.abrir_a_porta(kit.ambiente_do_hefesto(mentira.ambiente()))
                await mentira.enviar("perfil.trocou", {"nome": "x"})
                evento = await asyncio.wait_for(porta.eventos.get(), 5)
                porta.fechar()
                return str(evento["method"])

        assert asyncio.run(cena()) == "perfil.trocou"

    def test_sem_socket_e_ficha_o_ambiente_recusa(self):
        with pytest.raises(kit.SemPortaError):
            kit.ambiente_do_hefesto({})


CONTRATO_DA_PORTA = RAIZ / "docs/protocol/porta-das-modificacoes.md"


def _secao_do_contrato(titulo):
    texto = CONTRATO_DA_PORTA.read_text(encoding="utf-8")
    inicio = texto.index(f"\n## {titulo}\n")
    fim = texto.find("\n## ", inicio + 1)
    return texto[inicio:fim if fim >= 0 else None]


def _real_aceita_o_gatilho(modo, params):
    try:
        build_from_name(str(modo), list(params or []))
    except (TypeError, ValueError):
        return False
    return True


def _casos_do_gatilho():
    casos = [("NaoExiste", []), ("rigid", [5, 200]), ("", [])]
    for modo, formas in kit.MODOS_DO_GATILHO.items():
        for forma in formas:
            base = [faixa[0] if faixa else 3 for faixa in forma]
            if modo in kit.FIM_DEPOIS_DO_INICIO:
                base[1] = max(base[1], base[0] + 1)
            if modo == "MultiPositionVibration":
                base[0] = 40
            casos += [(modo, base), (modo, [*base, 1]), (modo, base[:-1])]
            for i, faixa in enumerate(forma):
                if faixa is None:
                    casos += [(modo, [*base[:i], v, *base[i + 1:]]) for v in (-50, 999)]
                    continue
                casos += [(modo, [*base[:i], v, *base[i + 1:]])
                          for v in (faixa[0] - 1, faixa[0], faixa[1], faixa[1] + 1)]
    casos += [("MultiPositionVibration", [0] * 11), ("MultiPositionVibration", [0] + [1] * 10),
              ("Custom", [0xFC] + [0] * 7), ("Custom", [0xFB] + [0] * 7),
              ("MultiPositionFeedback", [[3]] * 10), ("MultiPositionFeedback", [[3, 4]] * 5),
              ("MultiPositionFeedback", [[1] * 5] * 2), ("MultiPositionFeedback", [[3]] * 4),
              ("MultiPositionFeedback", [[]] * 10), ("MultiPositionVibration", [[2, 9]] * 5),
              ("MultiPositionVibration", [[2, 3]] * 4), ("Feedback", [[1], [2]]),
              ("Weapon", [5, 5, 100]), ("SemiAutoGun", [5, 5, 3]), ("Bow", [8, 8, 1, 1])]
    return casos


class TestAPortaDeMentiraRecusaOQueAPortaRecusa:
    def test_as_constantes_do_kit_sao_as_do_nucleo(self):
        from hefesto_dualsense4unix.core.trigger_effects import (
            MODOS_DE_DEPURACAO,
            PRESET_FACTORIES,
        )

        assert kit.GOLPES_POR_PADRAO == tv.GOLPES_POR_PADRAO
        assert kit.DURACAO_MAXIMA_MS == tv.DURACAO_MAXIMA_MS
        assert kit.PADROES_POR_EXTENSAO == tv.PADROES_POR_EXTENSAO
        assert kit.PRAZO_DO_PREPARO_S == instalador.PRAZO_DO_PREPARO_S
        assert kit.CODIGO_DO_PEDIDO_INVALIDO == CODE_INVALID_PARAMS == pt.CODE_INVALID_PARAMS
        assert list(kit.MODOS_DO_GATILHO) == list(PRESET_FACTORIES)
        assert kit.MODOS_DE_DEPURACAO_DO_GATILHO == MODOS_DE_DEPURACAO

    def test_o_contrato_escreve_os_numeros_e_os_modos_do_kit(self):
        texto = CONTRATO_DA_PORTA.read_text(encoding="utf-8")
        preparar = next(linha for linha in texto.splitlines() if linha.startswith("| `preparar` |"))
        assert f"prazo de {kit.PRAZO_DO_PREPARO_S:.0f} s" in preparar
        assert f"prazo de {kit.PRAZO_DO_PREPARO_S:.0f} s" in _secao_do_contrato("O preparo da extensão")
        teto = re.sub(r"\s+", " ", _secao_do_contrato("O teto e o mais forte"))
        assert (f"até {kit.GOLPES_POR_PADRAO} golpes de até {kit.DURACAO_MAXIMA_MS / 1000:g} s, "
                f"{kit.PADROES_POR_EXTENSAO} padrões por extensão") in teto
        linhas = re.findall(r"^\| `(\w+)` \| ([\d ou]+) \| (.*) \|$",
                            _secao_do_contrato("Os modos do gatilho"), re.M)
        no_contrato = {modo: (sorted(int(n) for n in re.findall(r"\d+", quantos)),
                              list(dict.fromkeys(
                                  (int(a), int(b)) for a, b in re.findall(r"\((\d+) a (\d+)\)", resto))))
                       for modo, quantos, resto in linhas}
        no_kit = {modo: (sorted(len(f) for f in formas),
                         list(dict.fromkeys(faixa for f in formas for faixa in f if faixa)))
                  for modo, formas in kit.MODOS_DO_GATILHO.items()}
        assert no_contrato == no_kit

    def test_o_gatilho_recusa_na_mentira_o_que_o_nucleo_recusa(self):
        aleatorio = __import__("random").Random(1220)
        casos = _casos_do_gatilho()
        for modo in kit.MODOS_DO_GATILHO:
            casos += [(modo, [aleatorio.randint(-2, 260) for _ in range(aleatorio.randint(0, 12))])
                      for _ in range(400)]
            casos += [(modo, [aleatorio.randint(0, 9) for _ in range(len(forma))])
                      for forma in kit.MODOS_DO_GATILHO[modo] for _ in range(300)]
        tortos = [(m, p) for m, p in casos
                  if (kit.recusa_do_gatilho({"lado": "direito", "modo": m, "params": p}) is None)
                  != _real_aceita_o_gatilho(m, p)]
        assert not tortos, ("D-2012-A-PORTA-DE-MENTIRA-RECUSA-O-QUE-A-PORTA-RECUSA", tortos[:8])

    def test_o_padrao_recusa_na_mentira_o_que_o_nucleo_recusa(self):
        aleatorio = __import__("random").Random(1220)

        def real_aceita(dados):
            try:
                pt._ident(dados, "haptica.registrar")
                tv.padrao_de(dados)
            except ValueError:
                return False
            return True

        def golpe():
            valores = [aleatorio.choice((-1, 0, 5, 3990, 4000)),
                       aleatorio.choice((0, 0.5, 1, 10, 3999, 4000, 4001)),
                       aleatorio.choice((0, 0.9, 1, 500, 1000, 1000.5, 1001)),
                       aleatorio.choice((-0.1, 0, 0.5, 1, 1.01))]
            forma = aleatorio.random()
            if forma < 0.05:
                return valores[:3]
            if forma < 0.1:
                return [*valores[:3], True]
            return valores if forma < 0.95 else tuple(valores)

        casos = [{"id": aleatorio.choice(("ok", "a_b-1", "Maiuscula", "x" * 32, "x" * 33, "", 7)),
                  "golpes": [golpe() for _ in range(aleatorio.choice(
                      (0, 1, 1, 1, 2, 2, kit.GOLPES_POR_PADRAO, kit.GOLPES_POR_PADRAO + 1)))]}
                 for _ in range(6000)]
        tortos = [c for c in casos if (kit.recusa_do_padrao(c) is None) != real_aceita(c)]
        assert not tortos, ("D-2012-A-PORTA-DE-MENTIRA-RECUSA-O-QUE-A-PORTA-RECUSA", tortos[:4])

    def test_o_mesmo_pedido_tem_o_mesmo_codigo_na_porta_e_na_mentira(self):
        golpe = [0, 100, 80, 0.5]
        pedidos = [
            ("gatilho.set", {"uniq": P1_E10, "lado": "meio", "modo": "Off"}),
            *[("gatilho.set", {"uniq": P1_E10, "lado": "direito", "modo": m, "params": p})
              for m, p in _casos_do_gatilho()]]
        for metodo in ("haptica.registrar", "som.registrar"):
            pedidos += [
                (metodo, {"id": "dezesseis", "golpes": [golpe] * kit.GOLPES_POR_PADRAO}),
                (metodo, {"id": "dezessete", "golpes": [golpe] * (kit.GOLPES_POR_PADRAO + 1)}),
                (metodo, {"id": "vazio", "golpes": []}),
                (metodo, {"id": "Maiuscula", "golpes": [golpe]}),
                (metodo, {"id": "x" * 33, "golpes": [golpe]}),
                (metodo, {"id": "torto", "golpes": [[0, 100, 80]]}),
                (metodo, {"id": "longo", "golpes": [[3990, 20, 80, 0.5]]}),
                (metodo, {"id": "mudo", "golpes": [[0, 100, 0, 0.5]]}),
                (metodo, {"id": "forte", "golpes": [[0, 100, 80, 1.5]]}),
                *[(metodo, {"id": f"p{i}", "golpes": [golpe]})
                  for i in range(kit.PADROES_POR_EXTENSAO)],
                (metodo, {"id": "p0", "golpes": [golpe, golpe]})]

        def codigos(respostas):
            return [r["error"]["code"] if "error" in r
                    and r["error"]["code"] == CODE_INVALID_PARAMS else None for r in respostas]

        fonte, _ = _fonte_e10(relogio=_RelogioE10(passo=1.0))
        do_gatilho = sum(1 for m, _p in pedidos if m == "gatilho.set")
        lotes = [pedidos[i:min(i + 150, do_gatilho)] for i in range(0, do_gatilho, 150)]
        real = []
        for lote in [*lotes, pedidos[do_gatilho:]]:
            async def pela_porta(pedir, _porta, lote=lote):
                return [await pedir(m, p) for m, p in lote]

            real += _pela_porta_e10(fonte, pela_porta)[0]

        async def pela_mentira():
            async with kit.PortaDeMentira() as mentira:
                porta = await kit.abrir_a_porta(kit.ambiente_do_hefesto(mentira.ambiente()))
                vistos = []
                for metodo, params in pedidos:
                    try:
                        await porta.pedir(metodo, params)
                        vistos.append(None)
                    except kit.RecusaDaPorta as recusa:
                        vistos.append(recusa.codigo)
                porta.fechar()
                return vistos

        mentira = asyncio.run(pela_mentira())
        indice = {(m, p.get("id")): i for i, (m, p) in enumerate(pedidos)}
        for metodo in ("haptica.registrar", "som.registrar"):
            assert mentira[indice[(metodo, "dezesseis")]] is None
            assert mentira[indice[(metodo, "dezessete")]] == CODE_INVALID_PARAMS
            assert mentira[indice[(metodo, f"p{kit.PADROES_POR_EXTENSAO - 2}")]] is None
            assert mentira[indice[(metodo, f"p{kit.PADROES_POR_EXTENSAO - 1}")]] == CODE_INVALID_PARAMS
            assert mentira[indice[(metodo, "p0")]] is None
        assert mentira == codigos(real), [
            (m, p, a, b) for (m, p), a, b in zip(pedidos, mentira, codigos(real), strict=True)
            if a != b][:8]


class _LeitorQueCai:
    def __init__(self, erro):
        self._erro = erro

    async def readline(self):
        raise self._erro


class _EscritorDeMentira:
    def __init__(self, erro_ao_fechar=None):
        self.fechou = False
        self._erro = erro_ao_fechar

    def close(self):
        self.fechou = True
        if self._erro is not None:
            raise self._erro

    def write(self, _dados):
        return None

    async def drain(self):
        return None


class TestOQueOKitEngoleChegaAQuemFazAExtensao:
    def test_a_linha_que_a_porta_mandou_e_nao_se_entende_fica_em_perdas_e_no_diario(self, capsys):
        async def cena():
            async with kit.PortaDeMentira() as mentira:
                porta = await kit.abrir_a_porta(kit.ambiente_do_hefesto(mentira.ambiente()))
                for escritor in mentira._escritores:
                    escritor.write("isto não é json\n[1, 2]\n".encode()
                                   + b"x" * (kit.LIMITE_DA_LINHA + 10) + b"\n")
                    await escritor.drain()
                await mentira.enviar("perfil.trocou", {"nome": "x"})
                evento = await asyncio.wait_for(porta.eventos.get(), 5)
                assert evento["method"] == "perfil.trocou"
                porta.fechar()
                return dict(porta.perdas)

        perdas = asyncio.run(cena())
        assert perdas == {"linha que não é JSON, descartada": 1,
                          "mensagem que não é um objeto, descartada": 1,
                          "linha maior que o limite, descartada": 1}
        diario = capsys.readouterr().err
        for motivo in perdas:
            assert f"a porta: {motivo}" in diario

    def test_a_porta_que_cai_diz_a_conexao_e_acende_porta_fechou(self, capsys):
        async def cena():
            escritor = _EscritorDeMentira()
            porta = kit.Porta(_LeitorQueCai(ConnectionResetError("caiu")),  # type: ignore[arg-type]
                              escritor)  # type: ignore[arg-type]
            evento = await asyncio.wait_for(porta.eventos.get(), 5)
            return dict(porta.perdas), str(evento["method"])

        perdas, metodo = asyncio.run(cena())
        assert metodo == "porta.fechou"
        assert perdas == {"a conexão caiu (ConnectionResetError)": 1}
        assert "a conexão caiu (ConnectionResetError)" in capsys.readouterr().err

    def test_a_pasta_que_nao_abre_fica_em_puladas_com_o_motivo(self, tmp_path, monkeypatch, capsys):
        (tmp_path / "boa").mkdir()
        (tmp_path / "boa" / "a.txt").write_text("x", encoding="utf-8")
        trancada = tmp_path / "trancada"
        trancada.mkdir()
        abrir = kit.os.scandir

        def abre(pasta):
            if Path(pasta) == trancada:
                raise PermissionError(13, "Permissão negada")
            return abrir(pasta)

        monkeypatch.setattr(kit.os, "scandir", abre)
        leitura = kit.Leitura()
        achados = list(kit.varrer([trancada, tmp_path / "boa"], leitura=leitura))
        assert [p.name for p in achados] == ["a.txt"]
        assert leitura.puladas == [f"{trancada}: Permissão negada"]
        assert f"a varredura pulou {trancada}: Permissão negada" in capsys.readouterr().err

    def test_a_raiz_que_nao_existe_nao_e_pulada_nem_vai_ao_diario(self, tmp_path, capsys):
        (tmp_path / "a.txt").write_text("x", encoding="utf-8")
        leitura = kit.Leitura()
        achados = list(kit.varrer([tmp_path / "nao-existe", tmp_path], leitura=leitura))
        assert [p.name for p in achados] == ["a.txt"]
        assert leitura.puladas == [] and capsys.readouterr().err == ""

    def test_a_entrada_que_nao_se_le_fica_em_puladas(self, tmp_path, monkeypatch):
        class _Entrada:
            path = str(tmp_path / "quebrada")

            def is_dir(self, follow_symlinks=True):
                raise PermissionError(13, "Permissão negada")

        monkeypatch.setattr(kit.os, "scandir", lambda _p: [_Entrada()])
        leitura = kit.Leitura()
        assert list(kit.varrer([tmp_path], leitura=leitura)) == []
        assert leitura.puladas == [f"{tmp_path / 'quebrada'}: Permissão negada"]

    def test_as_puladas_tem_teto(self):
        leitura = kit.Leitura()
        for i in range(kit.TETO_DE_PULADAS + 20):
            leitura.pular(f"p{i}", OSError(5, "erro de entrada e saída"))
        assert len(leitura.puladas) == kit.TETO_DE_PULADAS

    def test_a_linha_que_a_extensao_mandou_e_a_porta_nao_entendeu_fica_na_mentira(self):
        async def cena():
            async with kit.PortaDeMentira() as mentira:
                porta = await kit.abrir_a_porta(kit.ambiente_do_hefesto(mentira.ambiente()))
                porta._escritor.write(b"lixo\n[3]\n")
                await porta.pedir("controles.lista")
                porta.fechar()
                return list(mentira.descartadas)

        assert asyncio.run(cena()) == ["lixo", "[3]"]

    @pytest.mark.parametrize("erro", [ConnectionResetError("caiu"),
                                      asyncio.IncompleteReadError(b"", 5)])
    def test_a_conexao_que_cai_no_meio_fica_em_quedas_e_o_socket_fecha(self, erro):
        async def cena():
            mentira = kit.PortaDeMentira()
            escritor = _EscritorDeMentira()
            await mentira._atender(_LeitorQueCai(erro), escritor)  # type: ignore[arg-type]
            return mentira.quedas, escritor.fechou

        quedas, fechou = asyncio.run(cena())
        assert quedas == [type(erro).__name__] and fechou

    def test_o_fechamento_que_falha_por_oserror_ou_runtime_nao_derruba_e_o_resto_sobe(self):
        async def cena(erro):
            mentira = kit.PortaDeMentira()
            escritor = _EscritorDeMentira(erro)
            await mentira._atender(_LeitorQueCai(ConnectionResetError("x")),  # type: ignore[arg-type]
                                   escritor)  # type: ignore[arg-type]
            return escritor.fechou

        assert asyncio.run(cena(RuntimeError("Event loop is closed")))
        assert asyncio.run(cena(OSError("já fechado")))
        with pytest.raises(ValueError, match="inesperado"):
            asyncio.run(cena(ValueError("inesperado")))

    def test_o_validar_diz_o_hefesto_mod_que_existe_e_nao_se_le(self, tmp_path, monkeypatch):
        pasta = _nova(tmp_path)
        original = Path.read_text

        def le(self, *a, **k):
            if self == pasta / "hefesto_mod.py":
                raise PermissionError(13, "Permissão negada")
            return original(self, *a, **k)

        monkeypatch.setattr(Path, "read_text", le)
        resultado = _rodar("validar", str(pasta))
        assert resultado.exit_code == 1
        assert "hefesto_mod.py da pasta não se lê: Permissão negada" in resultado.output

    def test_a_pasta_sem_kit_segue_valida_porque_o_kit_e_opcional(self, tmp_path):
        pasta = _nova(tmp_path)
        (pasta / "hefesto_mod.py").unlink()
        resultado = _rodar("validar", str(pasta))
        assert "não se lê" not in resultado.output


def test_o_perfil_trocou_diz_o_perfil_que_saiu(monkeypatch):
    for nome in ("_carimbo_do_perfil", "_estilo_do_perfil"):
        monkeypatch.setattr(sub, nome, lambda _n: None)
    monkeypatch.setattr(sub, "_jogo_da_regra", lambda: lambda _n: None)
    bus = EventBus()
    fila = bus.subscribe(EventTopic.PERFIL_TROCOU)
    loja = SimpleNamespace(active_profile="Navegação")
    anunciador = sub.AnunciadorDoJogo(bus, loja, SimpleNamespace(appid_em_cena=None))
    monkeypatch.setattr(anunciador, "_ha_jogo", lambda: False)
    monkeypatch.setattr(anunciador, "_controles", lambda *_a: ())
    ditos = []
    for nome in ("Navegação", "Corrida", "Corrida", "Terror"):
        loja.active_profile = nome
        anunciador.ver()
        while not fila.empty():
            ditos.append(fila.get_nowait())
    assert [(d["perfil"], d["perfil_de_antes"]) for d in ditos] == [
        ("Navegação", None), ("Corrida", "Navegação"), ("Terror", "Corrida")]


def test_o_plugin_de_antes_saiu_do_servico_e_o_arquivo_de_quem_usa_fica(lar_e28):
    pacote = Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix"
    assert not (pacote / "plugin_api").exists()
    assert not (pacote / "daemon" / "subsystems" / "plugins.py").exists()
    grupos = {grupo.name for grupo in raiz.registered_groups}
    assert "plugin" not in grupos and "mod" in grupos
    assert '"plugin.' not in (pacote / "daemon" / "ipc_server.py").read_text(encoding="utf-8")
    pasta = session.config_dir(ensure=True) / "plugins"
    pasta.mkdir()
    (pasta / "meu.py").write_text("x = 1\n", encoding="utf-8")
    assert session.plugins_de_antes() == 1


    def avisos():
        with structlog.testing.capture_logs() as diario:
            config = montar_a_configuracao()
        assert not hasattr(config, "plugins_enabled")
        return [linha for linha in diario if linha["event"] == "plugins_de_antes_nao_carregam"]

    assert avisos() == []
    (pasta.parent / "plugins.flag").write_text('{"enabled": true}\n', encoding="utf-8")
    (aviso,) = avisos()
    assert aviso["arquivos"] == 1 and aviso["log_level"] == "warning"
    assert [arquivo.name for arquivo in pasta.iterdir()] == ["meu.py"]


MOD_E59 = "pede"


PRE = PREFIXO_DO_MODO_DA_EXTENSAO


MODO = PRE + MOD_E59


P1_E59 = "aa:bb:cc:00:00:71"


P2_E59 = "aa:bb:cc:00:00:72"


VIVA = frozenset({MOD_E59})


NENHUMA: frozenset[str] = frozenset()


BASE_E59: dict[str, Any] = {"id": MOD_E59, "nome": "Pede", "api": ">=2,<3", "tipos": ["tema"],
                        "tema": {}}


BASE_E59["versao"] = "1.0.0"


BASE_E59["licenca"] = "MIT"


UM_MODO = {"id": "fundo", "rotulo": "Modo da extensão", "dica": "A extensão governa a seção.",
           "abas": ["02", "03", "04", "05", "10"]}


@pytest.fixture
def lg_e59(tmp_path, monkeypatch):
    lugares = instalador.Lugares(codigo=tmp_path / "codigo",
                                 dados=tmp_path / "dados", registro=tmp_path / "mods.json",
                                 estado=tmp_path / "estado.json")
    monkeypatch.setattr(instalador.Lugares, "do_xdg", classmethod(lambda cls: lugares))
    return lugares


def _instalada_e59(lg_e59, *, ligada=True, mod_id=MOD_E59, modos=None):
    pasta = lg_e59.codigo / mod_id
    pasta.mkdir(parents=True, exist_ok=True)
    manifesto = {**BASE_E59, "id": mod_id, "modos_de_aba": [UM_MODO] if modos is None else modos}
    (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto), encoding="utf-8")
    registro = instalador.ler_registro(lg_e59.registro)
    registro[mod_id] = instalador.Entrada(
        id=mod_id, nome="Pede", versao="1.0.0", origem="local", endereco=str(pasta),
        permissoes_aceitas=[], ligada=ligada, ligada_em="2026-11-01T10:00:00")
    instalador.gravar_registro(lg_e59.registro, registro)


def _perfil_e59(**campos):
    return Profile(name="Noite", match=MatchAny(), **campos)


def test_o_manifesto_traz_um_modo_de_aba_e_recusa_o_que_sai_da_forma():
    m = Manifesto.model_validate({**BASE_E59, "modos_de_aba": [UM_MODO]})
    assert [x.abas for x in m.modos_de_aba] == [["02", "03", "04", "05", "10"]]
    assert Manifesto.model_validate(BASE_E59).modos_de_aba == []
    ruins = [
        [UM_MODO, {**UM_MODO, "id": "outro"}],
        [{**UM_MODO, "rotulo": "x" * 21}],
        [{**UM_MODO, "dica": "x" * 121}],
        [{**UM_MODO, "abas": ["06"]}],
        [{**UM_MODO, "abas": []}],
        [{**UM_MODO, "abas": ["03", "03"]}],
        [{**UM_MODO, "id": "Com Espaco"}],
        [{**UM_MODO, "cor": "vermelho"}],
    ]
    for modos in ruins:
        with pytest.raises(ValidationError):
            Manifesto.model_validate({**BASE_E59, "modos_de_aba": modos})


def test_so_a_extensao_ligada_traz_o_modo(lg_e59):
    assert modos_pedidos() == ()
    _instalada_e59(lg_e59)
    [pedido] = modos_pedidos()
    assert pedido == {"valor": MODO, "rotulo": UM_MODO["rotulo"], "dica": UM_MODO["dica"],
                      "abas": ("02", "03", "04", "05", "10")}
    _instalada_e59(lg_e59, ligada=False)
    assert modos_pedidos() == ()
    assert mf.extensoes_com_pilula() == {MOD_E59}
    _instalada_e59(lg_e59, mod_id="sem", modos=[])
    _instalada_e59(lg_e59)
    assert [p["valor"] for p in modos_pedidos()] == [MODO]
    assert mf.extensoes_com_pilula() == {MOD_E59}


def test_o_perfil_guarda_o_modo_da_extensao_e_recusa_o_desconhecido():
    perfil = _perfil_e59(triggers={"modo": MODO}, leds={"modo": MODO}, rumble={"modo": MODO},
                     controles_modo=MODO)
    loader.save_profile(perfil, origem="régua")
    lido = loader.load_profile("Noite")
    assert (lido.triggers.modo, lido.leds.modo, lido.rumble.modo, lido.controles_modo) == (
        MODO, MODO, MODO, MODO)
    for ruim in (PRE, PRE + "Com Espaco", "outro", PRE + "a" * 33):
        with pytest.raises(ValidationError):
            _perfil_e59(triggers={"modo": ruim})
    assert extensao_do_modo(MODO) == MOD_E59
    assert extensao_do_modo(MODO_AUTOMATICO) is None
    assert modo_que_vale(MODO, VIVA) == MODO
    assert modo_que_vale(MODO, NENHUMA) == MODO_PERSONALIZADO
    assert modo_que_vale(MODO_AUTOMATICO, NENHUMA) == MODO_AUTOMATICO


def test_com_a_extensao_viva_o_perfil_cala_o_gatilho_e_a_luz_e_sem_a_extensao_devolve():
    perfil = _perfil_e59(
        triggers={"left": {"mode": "Rigid", "params": [2, 220]}, "modo": MODO},
        leds={"lightbar": (200, 10, 10), "auto_player_colors": False, "modo": MODO})
    calado = perfil_no_modo(perfil, VIVA)
    assert calado.triggers.left.mode == "Off" and calado.triggers.modo == MODO
    assert calado.leds.lightbar == (0, 0, 0) and calado.leds.auto_player_colors is True
    solto = perfil_no_modo(perfil, NENHUMA)
    assert solto.triggers.left.mode == "Rigid"
    assert solto.leds.lightbar == (200, 10, 10)
    outra = perfil_no_modo(perfil, frozenset({"outra"}))
    assert outra.triggers.left.mode == "Rigid"


def _o_p2_no_modo():
    return _perfil_e59(
        triggers={"right": {"mode": "SemiAutoGun", "params": [4, 6, 7]}},
        controllers={P2_E59: {"triggers": {"modo": MODO}}})


def test_o_gatilho_do_p2_se_suspende_com_a_extensao_viva_e_o_do_p1_nao():
    perfil = _o_p2_no_modo()
    vivo = tv.planos_do_perfil(perfil, VIVA)
    assert vivo.do(P1_E59, "direito") is not None
    assert vivo.do(P2_E59, "direito") is None and vivo.do(P2_E59, "esquerdo") is None
    morto = tv.planos_do_perfil(perfil, NENHUMA)
    assert morto.do(P2_E59, "direito") is not None
    assert morto.do(P2_E59, "direito") == morto.do(P1_E59, "direito")
    vib_viva = tv.vibracao_do_gatilho_do_perfil(perfil, VIVA)
    vib_morta = tv.vibracao_do_gatilho_do_perfil(perfil, NENHUMA)
    assert vib_viva.de(P2_E59) is False
    assert vib_viva.de(P1_E59) == vib_morta.de(P1_E59) == vib_morta.de(P2_E59)
    armas_vivas = tv.armas_do_gatilho_do_perfil(perfil, VIVA)
    armas_mortas = tv.armas_do_gatilho_do_perfil(perfil, NENHUMA)
    assert armas_vivas.de(P2_E59, "direito") is None
    assert armas_vivas.de(P1_E59, "direito") == armas_mortas.de(P2_E59, "direito")


def test_o_perfil_que_vai_ao_aparelho_cala_so_o_gatilho_e_a_luz_do_p2():
    perfil = _perfil_e59(
        triggers={"right": {"mode": "SemiAutoGun", "params": [4, 6, 7]}},
        leds={"lightbar": (10, 200, 10), "auto_player_colors": False},
        controllers={
            P1_E59: {"leds": {"lightbar": (200, 10, 10)}},
            P2_E59: {"triggers": {"modo": MODO}, "leds": {"lightbar": (10, 10, 200), "modo": MODO}},
        })
    p1, p2 = P1_E59.replace(":", ""), P2_E59.replace(":", "")
    vivo = perfil_no_modo(perfil, VIVA)
    specs = _controllers_to_specs(vivo.controllers, vivo.leds)
    assert specs[p2].trigger_right is not None and specs[p2].trigger_right.mode.name == "OFF"
    assert specs[p2].led is None
    assert specs[p1].led is not None and specs[p1].trigger_right is None
    assert vivo.triggers.right.mode == "SemiAutoGun" and vivo.leds.lightbar == (10, 200, 10)
    assert (vivo.controllers or {})[p2].triggers.modo == MODO
    morto = perfil_no_modo(perfil, NENHUMA)
    specs_mortos = _controllers_to_specs(morto.controllers, morto.leds)
    assert specs_mortos[p2].trigger_right is None and specs_mortos[p2].led is not None
    assert luz.plano_do_perfil(
        _perfil_e59(leds=LedsConfig(efeito="piscar;FF0000;4"),
                controllers={P2_E59: {"leds": {"modo": MODO}}}),
        [P1_E59, P2_E59], vivas=VIVA).keys() == {P1_E59}


def test_no_perfil_inteiro_o_modo_vivo_suspende_os_quatro_controles():
    perfil = _perfil_e59(triggers={"right": {"mode": "SemiAutoGun", "params": [4, 6, 7]},
                               "modo": MODO})
    uniqs = [f"aa:bb:cc:00:00:7{n}" for n in range(1, 5)]
    vivo = tv.planos_do_perfil(perfil, VIVA)
    assert not vivo
    morto = tv.planos_do_perfil(perfil, NENHUMA)
    assert all(morto.do(u, "direito") is not None for u in uniqs)


def test_com_a_extensao_viva_a_luz_animada_nao_escreve_e_sem_a_extensao_volta():
    perfil = _perfil_e59(leds=LedsConfig(efeito="piscar;FF0000;4", modo=MODO))
    assert luz.plano_do_perfil(perfil, [P1_E59, P2_E59], vivas=VIVA) == {}
    assert set(luz.plano_do_perfil(perfil, [P1_E59, P2_E59], vivas=NENHUMA)) == {P1_E59, P2_E59}


@pytest.mark.parametrize("sai", ["solta", "vence", "desliga"])
def test_o_efeito_da_luz_espera_a_extensao_sem_pilula_soltar_a_barra(monkeypatch, sai):
    monkeypatch.setattr(luz, "economia_da_mesa", lambda: False)
    monkeypatch.setattr(luz, "controles_em_economia", frozenset)
    monkeypatch.setattr(luz, "perfil_ativo", lambda _d: _perfil_e59(
        leds=LedsConfig(efeito="piscar;FF0000;4", modo=MODO_PERSONALIZADO)))
    monkeypatch.setattr(luz, "controles_do_daemon", lambda _d: [
        SimpleNamespace(uniq=u) for u in (P1_E59, P2_E59)])
    monkeypatch.setattr(luz.Passo, "_o_hefesto_pode_pintar", staticmethod(lambda _c, _j: True))
    motor, pintados = tv.TatoVivo(), []
    monkeypatch.setattr(luz, "motor_do", lambda _d: motor)
    passo = luz.Passo(SimpleNamespace(), luz.LuzAnimada(
        lambda u, _cor: pintados.append(u), lambda _u: None))

    def quadros(de):
        pintados.clear()
        for n in range(9):
            motor.de_fora.andar(de + n / 10)
            passo(de + n / 10)
        return set(pintados)

    assert quadros(0.0) == {P1_E59, P2_E59}
    assert motor.de_fora.pedir("extensao:festa", "luz", P2_E59, {"centro": 0.5}, 2.0,
                               ate_s=1.0 if sai == "vence" else None).vale
    assert quadros(2.0) == {P1_E59}
    if sai == "solta":
        motor.de_fora.soltar("extensao:festa", "luz", P2_E59, ("centro",))
    elif sai == "desliga":
        motor.de_fora.esquecer("extensao:festa")
    assert quadros(3.0) == {P1_E59, P2_E59}


@pytest.mark.parametrize("sai", ["solta", "vence", "desliga"])
@pytest.mark.parametrize("base", sorted(luz.BASES_COM_LUZINHAS))
def test_o_efeito_da_luz_espera_a_extensao_soltar_as_luzinhas(monkeypatch, base, sai):
    monkeypatch.setattr(luz, "economia_da_mesa", lambda: False)
    monkeypatch.setattr(luz, "controles_em_economia", frozenset)
    monkeypatch.setattr(luz, "perfil_ativo", lambda _d: _perfil_e59(
        leds=LedsConfig(efeito=f"{base};FF0000,0000FF;4", modo=MODO_PERSONALIZADO)))
    mesa = [f"aa:bb:cc:00:00:7{n}" for n in range(1, 5)]
    monkeypatch.setattr(luz, "controles_do_daemon", lambda _d: [
        SimpleNamespace(uniq=u) for u in mesa])
    monkeypatch.setattr(luz.Passo, "_o_hefesto_pode_pintar", staticmethod(lambda _c, _j: True))
    motor, barras, luzinhas = tv.TatoVivo(), [], []
    monkeypatch.setattr(luz, "motor_do", lambda _d: motor)

    def quadro(uniq, _cor, acesas):
        barras.append(uniq)
        luzinhas.append((uniq, acesas))

    passo = luz.Passo(SimpleNamespace(), luz.LuzAnimada(
        lambda u, _cor: barras.append(u), lambda _u: None, quadro=quadro))

    def quadros(de):
        barras.clear()
        luzinhas.clear()
        passo.luz.repintar()
        for n in range(20):
            motor.de_fora.andar(de + n / 10)
            passo(de + n / 10)
        return {u for u, _ in luzinhas}

    assert quadros(0.0) == set(mesa)
    for dono in mesa:
        de = 10.0 * (1 + mesa.index(dono))
        assert motor.de_fora.pedir("extensao:festa", "leds", dono, {"centro": 0.4}, de,
                                   ate_s=3.0 if sai == "vence" else None, vida_s=60.0).vale
        assert quadros(de) == set(mesa) - {dono}
        assert set(barras) == set(mesa)
        if sai == "solta":
            motor.de_fora.soltar("extensao:festa", "leds", dono, ("centro",))
        elif sai == "desliga":
            motor.de_fora.esquecer("extensao:festa")
        assert quadros(de + 4.0) == set(mesa)


@pytest.fixture
def vista(monkeypatch):
    caixa = {"perfil": _o_p2_no_modo()}
    monkeypatch.setattr(tv, "_MODO_DA_ABA_DITO", {})
    monkeypatch.setattr(tv, "_nome_do_perfil_ativo", lambda _d: "Noite")
    monkeypatch.setattr(tv, "controles_do_daemon",
                        lambda _d: [SimpleNamespace(uniq=P1_E59), SimpleNamespace(uniq=P2_E59)])
    monkeypatch.setattr(vj, "_jogador_de", lambda _d, u: {P1_E59: 1, P2_E59: 2}[u])
    monkeypatch.setattr(tv, "_VISTA_LIDA", None)

    def ler():
        tv._VISTA_LIDA = ("Noite", caixa["perfil"])

    caixa["ler"] = ler
    return caixa


def test_o_modo_aba_do_p2_diz_a_extensao_e_o_do_p1_nao(vista):
    bus = EventBus()
    fila = bus.subscribe(EventTopic.MODO_ABA)
    daemon = SimpleNamespace(bus=bus)
    vista["ler"]()
    tv.publicar_o_modo_da_aba(daemon, VIVA)
    cargas = [fila.get_nowait() for _ in range(fila.qsize())]
    por_uniq = {c["uniq"]: c for c in cargas}
    assert set(por_uniq) == {P1_E59, P2_E59}
    assert por_uniq[P2_E59]["secoes"]["gatilhos"] == MODO
    assert por_uniq[P1_E59]["secoes"]["gatilhos"] != MODO
    assert (por_uniq[P1_E59]["jogador"], por_uniq[P2_E59]["jogador"]) == (1, 2)
    assert set(por_uniq[P2_E59]["secoes"]) == set(tv.SECOES_DO_MODO)
    tv.publicar_o_modo_da_aba(daemon, VIVA)
    assert fila.qsize() == 0
    tv.publicar_o_modo_da_aba(daemon, NENHUMA)
    [morta] = [fila.get_nowait() for _ in range(fila.qsize())]
    assert morta["uniq"] == P2_E59 and morta["secoes"]["gatilhos"] == MODO_PERSONALIZADO
    assert EventTopic.MODO_ABA in TOPICOS_DE_LEITURA["modo.aba"]
    assert permissao_valida("ler:modo.aba")
    assert EventTopic.MODO_ABA not in TOPICOS_DE_ESTADO


class _Porta:
    def __init__(self):
        self.agora: frozenset[str] = NENHUMA

    def vivas(self):
        return self.agora


def test_a_extensao_que_cai_devolve_o_efeito_fixo_no_mesmo_tique(vista, monkeypatch):
    porta = _Porta()
    bus = EventBus()
    daemon = SimpleNamespace(
        bus=bus, display_authority="game", store=SimpleNamespace(active_profile="Noite"),
        controller=None, _mods_supervisor=SimpleNamespace(porta=porta))
    lidas = []

    def receita(_d):
        lidas.append("lida")
        vista["ler"]()
        return tv.DESLIGADA

    monkeypatch.setattr(tv, "receita_ativa", receita)
    passo = tv.Passo(daemon, tv.TatoVivo([]))
    passo.receita_de_agora(100.0)
    assert passo.motor.armas_do_gatilho.de(P2_E59, "direito") is not None
    porta.agora = VIVA
    passo.receita_de_agora(100.01)
    assert len(lidas) == 2
    assert passo.motor.armas_do_gatilho.de(P2_E59, "direito") is None
    assert passo.motor.armas_do_gatilho.de(P1_E59, "direito") is not None
    assert passo.motor.vibra_o_gatilho.de(P2_E59) is False
    passo.receita_de_agora(100.02)
    assert len(lidas) == 2
    porta.agora = NENHUMA
    passo.receita_de_agora(100.03)
    assert len(lidas) == 3
    assert passo.motor.armas_do_gatilho.de(P2_E59, "direito") is not None


class _ClienteE59(_ClienteE10):
    def __init__(self, caminho):
        super().__init__(caminho)
        self.sock.settimeout(5)

    def evento(self):
        return json.loads(self.arquivo.readline())


def test_a_porta_diz_quem_vive_e_repete_o_modo_aba_a_quem_assina_depois(monkeypatch):
    carga = {"uniq": P2_E59, "jogador": 2, "secoes": {"gatilhos": MODO}}
    monkeypatch.setattr(tv, "_MODO_DA_ABA_DITO", {P2_E59: carga})

    async def corrida():
        with tempfile.TemporaryDirectory(prefix="pm") as pasta:
            caminho = Path(pasta) / "mods.sock"
            bus = EventBus()

            async def escritor(_m, _p):
                return {"status": "ok"}

            porta = Porta(caminho, bus, escritor=escritor,
                          o_jogo_escreve=lambda _u, _c: False, uniq_do_posto=lambda: P1_E59,
                          apelidos=Apelidos(b"chave-de-teste"))
            await porta.iniciar()
            vistas = [porta_mod.extensoes_vivas()]
            porta.registrar("ficha", MOD_E59, os.getpid(), ["ler:modo.aba"])
            cliente = _ClienteE59(caminho)
            try:
                await asyncio.to_thread(cliente.pedir, "mod.ola", {"ficha": "ficha"})
                vistas.append(porta_mod.extensoes_vivas())
                aceito = await asyncio.to_thread(
                    cliente.pedir, "eventos.assinar", {"topicos": ["modo.aba"]})
                assert aceito["result"] == {"assinados": ["modo.aba"]}
                evento = await asyncio.wait_for(asyncio.to_thread(cliente.evento), 3)
            finally:
                cliente.fechar()
            for _ in range(100):
                if not porta.vivas():
                    break
                await asyncio.sleep(0.02)
            vistas.append(porta.vivas())
            await porta.parar()
            vistas.append(porta_mod.extensoes_vivas())
            return vistas, evento

    vistas, evento = asyncio.run(corrida())
    assert vistas == [NENHUMA, VIVA, NENHUMA, NENHUMA]
    assert evento["params"]["nome"] == "modo.aba"
    assert evento["params"]["dados"] == {
        **carga, "uniq": Apelidos(b"chave-de-teste").de(MOD_E59, P2_E59)}


def test_entrar_e_sair_reaplica_o_perfil_que_nomeia_a_extensao(monkeypatch):
    secoes = {"gatilhos": MODO, "luz": MODO_PERSONALIZADO}
    monkeypatch.setattr(tv, "modos_do_perfil_ativo", lambda _d: ("Noite", dict(secoes)))
    levados = []

    async def levar(self, metodo, _servico, pedido):
        levados.append((metodo, pedido))
        return True

    monkeypatch.setattr(Porta, "_levar", levar)

    async def corrida(mod_id):
        with tempfile.TemporaryDirectory(prefix="pr") as pasta:
            caminho = Path(pasta) / "mods.sock"
            porta = Porta(caminho, EventBus(), escritor=EscritorDoServico(SimpleNamespace()),
                          o_jogo_escreve=lambda _u, _c: False, uniq_do_posto=lambda: P1_E59,
                          apelidos=ApelidosQueLembram())
            await porta.iniciar()
            porta.registrar("ficha", mod_id, os.getpid(), [])
            cliente = _ClienteE59(caminho)
            try:
                await asyncio.to_thread(cliente.pedir, "mod.ola", {"ficha": "ficha"})
                await asyncio.sleep(0.05)
            finally:
                cliente.fechar()
            for _ in range(100):
                if not porta.vivas():
                    break
                await asyncio.sleep(0.02)
            await asyncio.sleep(0.05)
            await porta.parar()

    asyncio.run(corrida(MOD_E59))
    assert levados == [("profile.reaplicar", {"name": "Noite"})] * 2
    levados.clear()
    asyncio.run(corrida("outra"))
    assert levados == []


RAIZ_E60 = pathlib.Path(__file__).resolve().parents[2]


INTERFACE_E60 = RAIZ_E60 / "src" / "hefesto_dualsense4unix" / "interface"


for _p in (str(RAIZ_E60 / "src"), str(INTERFACE_E60)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


MOD_E60 = "pede"


MODO_E60 = PREFIXO_DO_MODO_DA_EXTENSAO + MOD_E60


OUTRO_E60 = PREFIXO_DO_MODO_DA_EXTENSAO + "outra"


UM_E60 = "aa:bb:cc:00:00:01"


NOME_E60 = "regua-do-par-da-extensao"


ROTULO_E60 = "Modo da extensão"


CINCO = {"02": ("01-jogar.html", "modo-dos-controles"),
         "03": ("03-gatilhos.html", "modo-dos-gatilhos"),
         "04": ("04-iluminacao.html", "modo-da-luz"),
         "05": ("05-vibracao.html", "modo-da-vibracao")}


MESA_E60 = [{"pref": "p1", "uniq": UM_E60, "jogador": 1, "cor": "white", "nome": "White",
         "via": "USB", "mascara": "DualSense"}]


P1_E60 = {"uniq": UM_E60, "index": 0, "transport": "usb", "connected": True, "player": 1,
      "player_slot": 1, "is_primary": True, "inputs": {"l2_raw": 0, "r2_raw": 0},
      "lightbar_rgb": [0, 0, 255], "lightbar_on": True, "lightbar_source": "sysfs"}


MANIFESTO: dict[str, Any] = {"id": MOD_E60, "nome": "Pede", "api": ">=2,<3", "tipos": ["tema"],
                             "tema": {}, "licenca": "MIT",
                             "modos_de_aba": [{"id": "fundo", "rotulo": ROTULO_E60,
                                               "dica": "A extensão governa a seção.",
                                               "abas": list(CINCO)}]}


MANIFESTO["versao"] = "1.0.0"


def _instalada_e60(lg_e59, *, ligada=True):
    pasta = lg_e59.codigo / MOD_E60
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "hefesto-mod.json").write_text(json.dumps(MANIFESTO), encoding="utf-8")
    registro = instalador.ler_registro(lg_e59.registro)
    registro[MOD_E60] = instalador.Entrada(
        id=MOD_E60, nome="Pede", versao="1.0.0", origem="local", endereco=str(pasta),
        permissoes_aceitas=[], ligada=ligada, ligada_em="2026-11-01T10:00:00")
    instalador.gravar_registro(lg_e59.registro, registro)


@pytest.fixture
def pac():
    import pacotes

    from pacotes import a03_gatilhos

    a03_gatilhos.esquecer_o_rascunho()
    yield pacotes
    a03_gatilhos.esquecer_o_rascunho()


@pytest.fixture
def pasta_de_perfis():
    alvo = pathlib.Path(profiles_dir(ensure=True))
    for velho in alvo.glob("*.json"):
        velho.unlink()
    return alvo


class Ponte:
    def __init__(self):
        self.chamadas: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []

    def __getattr__(self, nome):
        def registrar(*args, **kwargs):
            self.chamadas.append((nome, args, kwargs))
            return True if nome in ("chamar", "profile_switch") else {
                "aplicado_em": [UM_E60], "guardado_em": []}

        return registrar


def _ctx_e60(pac):
    return pac.Contexto(state={"active_profile": NOME_E60}, mesa=[dict(m) for m in MESA_E60],
                        conectados=[dict(P1_E60)], estados={})


def _salvar(modo=None):
    secoes = {}
    if modo is not None:
        secoes = {"controles_modo": modo, "triggers": TriggersConfig(modo=modo),
                  "leds": LedsConfig(modo=modo), "rumble": RumbleConfig(modo=modo)}
    save_profile(Profile(name=NOME_E60, match=MatchAny(), **secoes), origem="regua")


def _modos_no_disco():
    prof = load_profile(NOME_E60)
    return (prof.controles_modo, prof.triggers.modo, prof.leds.modo, prof.rumble.modo)


def _botoes(texto):
    return [dict(re.findall(r'([a-z-]+)="([^"]*)"', b))
            for b in re.findall(r'<button class="modo-ext"[^>]*>', texto)]


def _pacote(pac, aba):
    from pacotes import a03_gatilhos, a04_iluminacao, a05_vibracao

    modulo = {"03": a03_gatilhos, "04": a04_iluminacao, "05": a05_vibracao}[aba]
    return dict(modulo.pacote(_ctx_e60(pac)))


def test_a_extensao_ligada_traz_o_botao_nas_cinco_e_desligada_o_tira(lg_e59):
    _instalada_e60(lg_e59)
    for aba, (_pagina, gesto) in CINCO.items():
        [campo] = monta.campo_da_extensao(gesto, aba, MODO_PERSONALIZADO).values()
        [botao] = _botoes(campo)
        assert botao["data-gesto"] == gesto
        assert botao["data-modo"] == MODO_E60
        assert botao["aria-pressed"] == "false"
        assert botao["data-dica"] == "A extensão governa a seção."
        assert campo.endswith(f"{ROTULO_E60}</button>")
    _instalada_e60(lg_e59, ligada=False)
    for aba, (_pagina, gesto) in CINCO.items():
        assert monta.modos_da_extensao(gesto, aba, MODO_E60) == ""
        assert monta.modo_na_tela(MODO_E60, aba) == MODO_PERSONALIZADO
        assert not monta.pedido_da_aba(MODO_E60, aba)


def test_o_pedido_aceso_apaga_o_automatico_e_o_clique_nele_pede_o_personalizado(
        lg_e59, pac, pasta_de_perfis):
    _instalada_e60(lg_e59)
    for modo, aceso, pedido, auto in ((MODO_E60, "true", MODO_PERSONALIZADO, ""),
                                      (MODO_AUTOMATICO, "false", MODO_E60, "sim")):
        _salvar(modo)
        for aba in ("03", "04", "05"):
            gesto = CINCO[aba][1]
            dados = _pacote(pac, aba)
            assert dados[f"{gesto}-{MODO_AUTOMATICO}"] == auto, aba
            [botao] = _botoes(dados[f"{gesto}-{monta.CAMPO_DA_EXTENSAO}"])
            assert (botao["aria-pressed"], botao["data-modo"]) == (aceso, pedido), aba


def test_desligada_a_aba_pinta_o_personalizado_e_o_perfil_guarda_o_pedido(
        lg_e59, pac, pasta_de_perfis):
    _instalada_e60(lg_e59, ligada=False)
    _salvar(MODO_E60)
    for aba in ("03", "04", "05"):
        gesto = CINCO[aba][1]
        dados = _pacote(pac, aba)
        assert dados[f"{gesto}-{monta.CAMPO_DA_EXTENSAO}"] == "", aba
        assert dados[f"{gesto}-{MODO_AUTOMATICO}"] == "", aba
    assert _modos_no_disco() == (MODO_E60,) * 4


@pytest.mark.parametrize(("aba", "posicao"), [("02", 0), ("03", 1), ("04", 2), ("05", 3)])
def test_o_gesto_de_cada_aba_grava_o_pedido_so_na_propria_secao(
        aba, posicao, lg_e59, pac,
        pasta_de_perfis):
    _instalada_e60(lg_e59)
    _salvar()
    antes = _modos_no_disco()
    pagina, gesto = CINCO[aba]
    funcao = pac.gesto_da_pagina(pagina, gesto)
    for ruim in (OUTRO_E60, "extensao", ""):
        with pytest.raises(ValueError):
            funcao(_ctx_e60(pac), {"modo": ruim, "uniq": UM_E60}, Ponte())
    funcao(_ctx_e60(pac), {"modo": MODO_E60, "uniq": UM_E60}, Ponte())
    depois = _modos_no_disco()
    assert depois[posicao] == MODO_E60
    assert [m for i, m in enumerate(depois) if i != posicao] == [
        m for i, m in enumerate(antes) if i != posicao]
    funcao(_ctx_e60(pac), {"modo": MODO_PERSONALIZADO, "uniq": UM_E60}, Ponte())
    assert _modos_no_disco()[posicao] == MODO_PERSONALIZADO


def test_o_gesto_recusa_o_modo_da_extensao_desligada(lg_e59, pac, pasta_de_perfis):
    _instalada_e60(lg_e59, ligada=False)
    _salvar()
    for pagina, gesto in CINCO.values():
        with pytest.raises(ValueError):
            pac.gesto_da_pagina(pagina, gesto)(_ctx_e60(pac), {"modo": MODO_E60, "uniq": UM_E60}, Ponte())
    assert MODO_E60 not in _modos_no_disco()


def test_sem_perfil_a_luz_no_modo_da_extensao_acende_o_botao_e_volta(lg_e59, pac, pasta_de_perfis):
    from pacotes import a04_iluminacao

    _instalada_e60(lg_e59)
    gesto = CINCO["04"][1]
    ctx = pac.Contexto(state={"active_profile": ""}, mesa=[dict(m) for m in MESA_E60],
                       conectados=[dict(P1_E60)], estados={})
    funcao = pac.gesto_da_pagina(CINCO["04"][0], gesto)
    funcao(ctx, {"modo": MODO_E60, "uniq": UM_E60}, Ponte())
    dados = dict(a04_iluminacao.pacote(ctx))
    [botao] = _botoes(dados[f"{gesto}-{monta.CAMPO_DA_EXTENSAO}"])
    assert (botao["aria-pressed"], botao["data-modo"]) == ("true", MODO_PERSONALIZADO)
    assert funcao(ctx, {"modo": MODO_E60, "uniq": UM_E60}, Ponte()) is None
    funcao(ctx, {"modo": MODO_PERSONALIZADO, "uniq": UM_E60}, Ponte())
    [botao] = _botoes(dict(a04_iluminacao.pacote(ctx))[f"{gesto}-{monta.CAMPO_DA_EXTENSAO}"])
    assert (botao["aria-pressed"], botao["data-modo"]) == ("false", MODO_E60)


def test_o_botao_da_extensao_nao_tem_margem_e_o_vao_e_o_da_fileira():
    regra = re.search(r"\.modo-ext\{([^}]*)\}", monta.CSS_DO_MODO_DA_EXTENSAO)
    assert regra
    assert "margin" not in regra.group(1)


def test_a_secao_governada_esmaece_sem_filtro_e_as_duas_regras_dizem_o_mesmo():
    da_folha = re.search(r"\.governado-pelo-jogo(\{[^}]*\})", monta.BASE_CSS)
    assert da_folha
    da_extensao = re.search(r":is\(\.alvo\)(\{[^}]*\})",
                            monta.vaga_da_extensao("modo-dos-controles", ".alvo"))
    assert da_extensao
    assert da_extensao.group(1) == da_folha.group(1)
    assert "opacity:.42" in da_folha.group(1) and "pointer-events:none" in da_folha.group(1)
    assert "filter" not in da_folha.group(1)


LER = "ler:jogo.acessorio"


PUBLICAR = "publicar:jogo.acessorio"


F = "funcoes"


INVALIDO = CODE_INVALID_PARAMS


class _Mod:
    def __init__(self, caminho):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(3)
        self.sock.connect(str(caminho))
        self.arquivo = self.sock.makefile("rb")
        self.proximo = 0
        self.guardados: list[dict[str, Any]] = []

    def _pedir(self, metodo, params):
        self.proximo += 1
        linha = {"jsonrpc": "2.0", "id": self.proximo, "method": metodo, "params": params}
        self.sock.sendall(json.dumps(linha).encode() + b"\n")
        while True:
            resposta = json.loads(self.arquivo.readline())
            if resposta.get("id") == self.proximo:
                return resposta
            self.guardados.append(resposta)

    def _evento(self):
        if self.guardados:
            return self.guardados.pop(0)
        recebido = json.loads(self.arquivo.readline())
        return recebido

    async def pedir(self, metodo, params):
        return await asyncio.to_thread(self._pedir, metodo, params)

    async def evento(self):
        return await asyncio.to_thread(self._evento)

    async def dados(self):
        e = await self.evento()
        assert e["params"]["topico"] == "jogo.acessorio"
        d = e["params"]["dados"]
        return d

    async def publicar(self, funcoes, topico="jogo.acessorio"):
        dados = {F: funcoes}
        return await self.pedir("eventos.publicar", {"topico": topico, "dados": dados})

    def fechar(self):
        for fechavel in (self.arquivo, self.sock):
            with contextlib.suppress(OSError):
                fechavel.close()


Corpo = Callable[[Porta, EventBus, dict[str, _Mod]], Awaitable[None]]


def _correr_e61(mods, corpo, relogio=None):
    async def corrida():
        with tempfile.TemporaryDirectory(prefix="jb") as pasta:
            curto = Path(pasta)
            bus = EventBus()

            async def escritor(_m, _p):
                return {"status": "ok"}

            extra = {} if relogio is None else {"relogio": relogio}
            porta = Porta(
                curto / "mods.sock", bus, escritor=escritor,
                o_jogo_escreve=lambda _u, _c: False, uniq_do_posto=lambda: "uniq", **extra,
                apelidos=ApelidosQueLembram(),
            )
            await porta.iniciar()
            clientes = {}
            try:
                for mod_id, (permissoes, assina) in mods.items():
                    porta.registrar(f"ficha-{mod_id}", mod_id, os.getpid(), permissoes)
                    cliente = _Mod(curto / "mods.sock")
                    clientes[mod_id] = cliente
                    ola = await cliente.pedir("mod.ola", {"ficha": f"ficha-{mod_id}"})
                    assert ola["result"]["id"] == mod_id
                    if assina:
                        ok = await cliente.pedir("eventos.assinar", {"topicos": ["jogo.acessorio"]})
                        assert ok["result"] == {"assinados": ["jogo.acessorio"]}
                await corpo(porta, bus, clientes)
            finally:
                for cliente in clientes.values():
                    cliente.fechar()
                await porta.parar()

    asyncio.run(corrida())


def _quem_publica_e_quem_le():
    return {"b": ([PUBLICAR], False), "a": ([LER], True)}


def test_o_topico_e_as_duas_permissoes_existem_e_a_lista_de_publicaveis_e_fechada():
    assert permissao_valida(LER) and permissao_valida(PUBLICAR)
    assert TOPICOS_DE_LEITURA["jogo.acessorio"] == (EventTopic.JOGO_ACESSORIO,)
    assert TOPICOS_DE_PUBLICACAO == {"jogo.acessorio": EventTopic.JOGO_ACESSORIO}
    assert not permissao_valida("publicar:estado")
    assert FUNCOES_POR_PEDIDO == 16
    assert NOME_DA_FUNCAO.fullmatch("vibrar") and NOME_DA_FUNCAO.fullmatch("motor_2")


def test_o_manifesto_aceita_publicar_e_ler_o_jogo_acessorio_e_recusa_publicar_o_que_nao_existe():
    base = {
        "id": "ponte", "nome": "Ponte", "versao": "0.1", "api": ">=1,<3",
        "licenca": "MIT",
        "tipos": ["tema"], "tema": {},
    }
    m = Manifesto(**base, permissoes=[LER, PUBLICAR])
    assert set(m.permissoes) == {LER, PUBLICAR}
    with pytest.raises(ValueError, match="permissão desconhecida"):
        Manifesto(**base, permissoes=["publicar:jogo.vibracao"])


def test_quem_le_recebe_com_a_origem_de_quem_publicou_e_o_t_do_servico():
    relogio = _RelogioE34()

    async def corpo(_p, _b, c):
        ok = await c["b"].publicar({"vibrar": 0.8, "girar": 0.25})
        assert ok["result"] == {"publicado": True}
        evento = await c["a"].evento()
        assert evento["params"]["topico"] == "jogo.acessorio"
        assert evento["params"]["nome"] == EventTopic.JOGO_ACESSORIO
        assert evento["params"]["dados"] == {
            F: {"vibrar": 0.8, "girar": 0.25}, "origem": "b", "t": 100.0}

    _correr_e61(_quem_publica_e_quem_le(), corpo, relogio)


def test_a_origem_e_o_t_que_a_extensao_mandar_caem_e_vale_o_do_servico():
    async def corpo(_p, _b, c):
        await c["b"].pedir("eventos.publicar", {"topico": "jogo.acessorio", "dados": {
            F: {"vibrar": 0.5}, "origem": "a", "t": -1}})
        dados = await c["a"].dados()
        assert dados["origem"] == "b" and dados["t"] != -1

    _correr_e61(_quem_publica_e_quem_le(), corpo)


def test_a_assinatura_do_jogo_acessorio_usa_a_fila_de_256():
    async def corpo(porta, _b, _c):
        filas = porta.assinaturas_de("a")
        assert [f.maxsize for f in filas] == [256]

    _correr_e61(_quem_publica_e_quem_le(), corpo)


def test_sem_a_permissao_a_porta_recusa_com_32010_e_ninguem_recebe():
    async def corpo(_p, _b, c):
        recusa = await c["so_le"].publicar({"vibrar": 0.5})
        assert recusa["error"]["code"] == CODE_SEM_PERMISSAO
        assert recusa["error"]["message"] == "falta a permissão publicar:jogo.acessorio"
        await c["b"].publicar({"vibrar": 0.1})
        assert (await c["a"].dados())["origem"] == "b"

    _correr_e61({"so_le": ([LER], False), "b": ([PUBLICAR], False), "a": ([LER], True)}, corpo)


@pytest.mark.parametrize("topico", ["estado", "jogo.vibracao", "jogo.momento", "", None, 7])
def test_topico_fora_da_lista_de_publicaveis_e_recusado(topico):
    async def corpo(_p, _b, c):
        recusa = await c["b"].publicar({"vibrar": 0.5}, topico=topico)
        assert recusa["error"]["code"] == INVALIDO

    _correr_e61(_quem_publica_e_quem_le(), corpo)


@pytest.mark.parametrize("pedido", [
    {"vibrar": 1.5}, {"vibrar": -0.1}, {"vibrar": True}, {"vibrar": "0.5"}, {"vibrar": None},
    {"vibrar": float("nan")}, {"vibrar": float("inf")},
    {"Vibrar": 0.5}, {"vibrar": 0.5, "2motor": 0.5}, {"a" * 33: 0.5}, {"vi-brar": 0.5},
    {}, [], "vibrar", None,
])
def test_valor_ou_funcao_invalidos_sao_recusados_e_nada_chega(pedido):
    async def corpo(_p, _b, c):
        recusa = await c["b"].publicar(pedido)
        assert recusa["error"]["code"] == INVALIDO
        await c["b"].publicar({"vibrar": 0.2})
        assert (await c["a"].dados())[F] == {"vibrar": 0.2}

    _correr_e61(_quem_publica_e_quem_le(), corpo)


def test_dados_ausentes_ou_que_nao_sao_objeto_sao_recusados():
    async def corpo(_p, _b, c):
        for dados in (None, 3, "x", [], {"vibrar": 0.5}):
            r = await c["b"].pedir("eventos.publicar", {"topico": "jogo.acessorio", "dados": dados})
            assert r["error"]["code"] == INVALIDO, (dados, r)
        r = await c["b"].pedir("eventos.publicar", {"topico": "jogo.acessorio"})
        assert r["error"]["code"] == INVALIDO

    _correr_e61(_quem_publica_e_quem_le(), corpo)


def test_quem_publica_nunca_recebe_o_proprio_evento():
    async def corpo(_p, _b, c):
        await c["b"].publicar({"vibrar": 0.1})
        await c["a"].publicar({"vibrar": 0.2})
        await c["c"].publicar({"vibrar": 0.3})
        assert [(await c["a"].dados())["origem"] for _ in range(2)] == ["b", "c"]
        assert [(await c["b"].dados())["origem"] for _ in range(2)] == ["a", "c"]
        assert [(await c["c"].dados())["origem"] for _ in range(2)] == ["b", "a"]

    todos = ([LER, PUBLICAR], True)
    _correr_e61({"a": todos, "b": todos, "c": todos}, corpo)


def test_a_extensao_que_publicou_e_sai_deixa_o_zero_para_quem_assina():
    async def corpo(_p, _b, c):
        await c["b"].publicar({"vibrar": 0.8})
        assert (await c["a"].dados())[F] == {"vibrar": 0.8}
        c["b"].fechar()
        zero = await c["a"].dados()
        assert zero["origem"] == "b"
        assert zero[F] == {"vibrar": 0.0}

    _correr_e61(_quem_publica_e_quem_le(), corpo)


def test_quem_ja_tinha_zerado_ou_nunca_publicou_nao_deixa_zero_nenhum():
    async def corpo(_p, _b, c):
        await c["zerou"].publicar({"vibrar": 0.8})
        await c["zerou"].publicar({"vibrar": 0.0})
        c["zerou"].fechar()
        c["mudo"].fechar()
        await c["b"].publicar({"vibrar": 0.5})
        vistos = [(await c["a"].dados())[F] for _ in range(3)]
        assert vistos == [{"vibrar": 0.8}, {"vibrar": 0.0}, {"vibrar": 0.5}]

    _correr_e61({
        "zerou": ([PUBLICAR], False), "mudo": ([PUBLICAR], False),
        "b": ([PUBLICAR], False), "a": ([LER], True)}, corpo)


def test_a_publicacao_parcial_nao_esconde_a_funcao_que_ficou_acima_de_zero():
    async def corpo(_p, _b, c):
        await c["b"].publicar({"vibrar": 0.8})
        await c["b"].publicar({"girar": 0.0})
        assert (await c["a"].dados())[F] == {"vibrar": 0.8}
        assert (await c["a"].dados())[F] == {"girar": 0.0}
        c["b"].fechar()
        zero = await c["a"].dados()
        assert zero[F] == {"vibrar": 0.0, "girar": 0.0}

    _correr_e61(_quem_publica_e_quem_le(), corpo)


def test_a_17a_funcao_da_mesma_extensao_e_recusada_e_a_que_ja_usou_segue():
    async def corpo(_p, _b, c):
        dezesseis = {f"f{i}": 0.1 for i in range(FUNCOES_POR_PEDIDO)}
        assert (await c["b"].publicar(dezesseis))["result"] == {"publicado": True}
        recusa = await c["b"].publicar({"outra": 0.5})
        assert recusa["error"]["code"] == INVALIDO and "16 funções" in recusa["error"]["message"]
        assert (await c["b"].publicar({"f3": 0.9}))["result"] == {"publicado": True}
        assert (await c["a"].dados())[F] == dezesseis
        assert (await c["a"].dados())[F] == {"f3": 0.9}

    _correr_e61(_quem_publica_e_quem_le(), corpo)


def test_a_21a_publicacao_no_mesmo_segundo_e_recusada_e_o_segundo_seguinte_libera():
    relogio = _RelogioE34()

    async def corpo(_p, _b, c):
        for i in range(20):
            ok = await c["b"].publicar({"vibrar": (i % 10) / 10})
            assert ok["result"] == {"publicado": True}, i
        recusa = await c["b"].publicar({"vibrar": 0.5})
        assert recusa["error"]["code"] == INVALIDO
        assert "20 por segundo" in recusa["error"]["message"]
        outra = await c["outra"].publicar({"vibrar": 0.5})
        assert outra["result"] == {"publicado": True}
        relogio.agora += 1.0
        assert (await c["b"].publicar({"vibrar": 0.5}))["result"] == {"publicado": True}

    _correr_e61({"b": ([PUBLICAR], False), "outra": ([PUBLICAR], False), "a": ([LER], True)},
            corpo, relogio)


def test_a_publicacao_recusada_nao_conta_no_teto():
    relogio = _RelogioE34()

    async def corpo(_p, _b, c):
        for _ in range(30):
            assert "error" in await c["b"].publicar({"vibrar": 2})
        for i in range(20):
            assert (await c["b"].publicar({"vibrar": 0.5}))["result"] == {"publicado": True}, i

    _correr_e61(_quem_publica_e_quem_le(), corpo, relogio)


TEMA_CLARO = (":root{--app-bg:#eef0f5;--panel:#ffffff;--elevated:#f5f6fa;--fg:#1c1e29;"
              "--texto-suave:#383c4c;--texto-mudo:#545a70;--comment:#4a5486;"
              "--fundo-da-pagina:#dde1ea;--green:#1d7a3c;--cyan:#006d85;--purple:#6a3dc2;"
              "--orange:#a35200;--pink:#ad2f6c;--red:#c01f2e;--yellow:#7a6400}")


OPCAO_DO_CSS = {"id": "meu_css", "rotulo": "Usar o meu CSS", "tipo": "css", "padrao": False}


BASE_E62 = {"id": "tema-x", "nome": "Tema X", "api": ">=2,<3", "licenca": "MIT",
        "versao": "1.0.0",
        "tipos": ["tema"], "tema": {"arquivo": "tema.css"},
        "permissoes": ["tema"],
        "opcoes": [OPCAO_DO_CSS]}


def _lugares_e62(raiz):
    return instalador.Lugares(codigo=raiz / "codigo",
                              dados=raiz / "dados",
                              registro=raiz / "mods.json", estado=raiz / "estado.json")


def _instalada_e62(lg_e62, mod_id="tema-x", *, com_opcao=True,
               ligada=True, permissoes=("tema",),
               ligada_em="2026-10-22T10:00:00"):
    pasta = lg_e62.codigo / mod_id
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "tema.css").write_text(TEMA_CLARO, encoding="utf-8")
    manifesto = {**BASE_E62, "id": mod_id, "nome": f"Tema {mod_id}",
                 "opcoes": [OPCAO_DO_CSS] if com_opcao else []}
    (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto), encoding="utf-8")
    registro = instalador.ler_registro(lg_e62.registro)
    registro[mod_id] = instalador.Entrada(
        id=mod_id, nome=f"Tema {mod_id}", versao="1.0.0", origem="local", endereco=str(pasta),
        permissoes_aceitas=list(permissoes), ligada=ligada, ligada_em=ligada_em)
    instalador.gravar_registro(lg_e62.registro, registro)


def _escrever_e62(lg_e62, texto, mod_id="tema-x"):
    alvo = meu_css.caminho(mod_id, lg_e62)
    alvo.parent.mkdir(parents=True, exist_ok=True)
    alvo.write_text(texto, encoding="utf-8")
    return alvo


def _ligar_a_opcao(lg_e62, valor=True, mod_id="tema-x"):
    opcoes.guardar(instalador.manifesto_instalado(mod_id, lugares=lg_e62), "meu_css", valor, lg_e62)


@pytest.fixture
def lg_e62(tmp_path):
    return _lugares_e62(tmp_path)


def test_toda_declaracao_ganha_o_important_para_vencer_a_pagina():
    assert meu_css.aplicar(".a{color:red}") == ".a{color:red !important;}"
    assert meu_css.aplicar(".a{color:red !important;margin:0}") == (
        ".a{color:red !important;margin:0 !important;}")
    assert meu_css.aplicar("@media (min-width:600px){.a{width:10px}}") == (
        "@media (min-width:600px){.a{width:10px !important;}}")
    assert meu_css.aplicar(".a{color:red;&:hover{color:blue}}") == (
        ".a{color:red !important;&:hover{color:blue !important;}}")


def test_os_quadros_da_animacao_ficam_sem_important():
    saida = meu_css.aplicar("@keyframes gira{from{opacity:0}to{opacity:1}}.a{animation:gira 1s}")
    assert "@keyframes gira{from{opacity:0;}to{opacity:1;}}" in saida
    assert ".a{animation:gira 1s !important;}" in saida


def test_vazio_e_so_comentario_sao_folha_vazia_e_nao_recusa():
    assert meu_css.aplicar("") == ""
    assert meu_css.aplicar("/* só um comentário */\n\n") == ""
    assert meu_css.aplicar(meu_css.EXEMPLO) == ""


def test_a_cadeia_com_chave_e_ponto_e_virgula_nao_quebra_a_regra():
    assert meu_css.aplicar('.a::after{content:"a;b}"}') == '.a::after{content:"a;b}" !important;}'


@pytest.mark.parametrize("texto, linha, trecho, curta", [
    ("\n\n.a{background:url(x.png)}", 3, "url()", "Linha 3: url()"),
    (".a{color:red}\n@import 'x.css';", 2, "@import", "Linha 2: @import"),
    (".a{content:'\\41'}", 1, "barra invertida", "Linha 1: barra invertida"),
    (".a{content:'<'}", 1, "«<»", "Linha 1: «<»"),
    (".a{width:expression(1)}", 1, "expression()", "Linha 1: expression()"),
    (".a{background:image-set(x 1x)}", 1, "função de imagem", "Linha 1: imagem"),
    ('.a{content:"/*";background:url(//x)}', 1, "url()", "Linha 1: url()"),
    ("\n.a{color:red", 2, "chave que nunca fecha", "Linha 2: chave sem fechar"),
    (".a{color:red}\n}", 2, "chave que fecha sem ter aberto", "Linha 2: chave a mais"),
    (".a{b}", 1, "não é uma declaração", "Linha 1: não é declaração"),
    ("{color:red}", 1, "chave sem seletor", "Linha 1: sem seletor"),
    ("@font-face{font-family:x}", 1, "@font-face", "Linha 1: @font-face"),
    ("@charset 'utf-8';", 1, "fora de uma regra", "Linha 1: fora de regra"),
])
def test_o_que_busca_ou_escapa_nao_se_aplica_e_diz_a_linha(texto, linha, trecho, curta):
    with pytest.raises(meu_css.CssRecusadoError) as achado:
        meu_css.aplicar(texto)
    frase = achado.value.frase
    assert frase.startswith("O seu CSS não foi aplicado: a linha ")
    assert f"a linha {linha} " in frase and trecho in frase
    assert achado.value.curta == curta
    assert len(curta) < len(frase)


def test_o_comentario_nao_esconde_nem_acusa():
    assert meu_css.aplicar("/* url(x) e @import */ .a{color:red}") == ".a{color:red !important;}"
    with pytest.raises(meu_css.CssRecusadoError, match="linha 3"):
        meu_css.aplicar("/* a\nb */\n.a{background:url(x)}")


def test_passar_de_16_kb_recusa_sem_ler():
    grande = ".a{color:red}\n" * 1200
    assert len(grande.encode()) > meu_css.TAMANHO_MAXIMO
    with pytest.raises(meu_css.CssRecusadoError, match="16 KB") as achado:
        meu_css.aplicar(grande)
    assert achado.value.curta == "Passa de 16 KB"


def test_garantir_cria_o_exemplo_uma_vez_e_nunca_reescreve(lg_e62):
    alvo = meu_css.garantir("tema-x", lg_e62)
    assert alvo == lg_e62.da_pessoa / "tema-x" / "meu.css"
    assert alvo.read_text(encoding="utf-8") == meu_css.EXEMPLO
    alvo.write_text(".a{color:red}", encoding="utf-8")
    assert meu_css.garantir("tema-x", lg_e62).read_text(encoding="utf-8") == ".a{color:red}"


def test_ler_diz_a_folha_ou_a_recusa_e_nunca_escreve(lg_e62):
    assert meu_css.ler("tema-x", lg_e62) == meu_css.FolhaDeQuemUsa()
    assert not (lg_e62.da_pessoa / "tema-x").exists()
    _escrever_e62(lg_e62, ".a{color:red}")
    assert meu_css.ler("tema-x", lg_e62).folha == ".a{color:red !important;}"
    _escrever_e62(lg_e62, "\n.a{background:url(x)}")
    ruim = meu_css.ler("tema-x", lg_e62)
    assert ruim.folha == "" and "linha 2" in ruim.recusa
    assert ruim.recusa_curta == "Linha 2: url()"
    _escrever_e62(lg_e62, "x" * (meu_css.TAMANHO_MAXIMO + 1))
    grande = meu_css.ler("tema-x", lg_e62)
    assert "16 KB" in grande.recusa and grande.recusa_curta == "Passa de 16 KB"


def test_ler_nao_abre_o_que_nao_e_arquivo_comum(lg_e62):
    alvo = meu_css.caminho("tema-x", lg_e62)
    alvo.parent.mkdir(parents=True)
    os.mkfifo(alvo)
    fila = meu_css.ler("tema-x", lg_e62)
    assert "arquivo comum" in fila.recusa and fila.recusa_curta == "Não é arquivo comum"


def test_ler_diz_quando_nao_e_utf8(lg_e62):
    alvo = _escrever_e62(lg_e62, "")
    alvo.write_bytes(b"\xff\xfe.a{color:red}")
    ilegivel = meu_css.ler("tema-x", lg_e62)
    assert "não pôde ser lido" in ilegivel.recusa and ilegivel.recusa_curta == "Não abriu"


def test_a_opcao_css_so_cabe_em_tema_e_so_uma():
    assert Manifesto.model_validate(BASE_E62).opcao_do_css is not None
    sem_tema = {**BASE_E62, "tipos": ["processo"], "tema": {}, "permissoes": [],
                "processo": {"executar": ["python3", "m.py"]}}
    with pytest.raises(ValueError, match="css"):
        Manifesto.model_validate(sem_tema)
    duas = {**BASE_E62, "opcoes": [OPCAO_DO_CSS, {**OPCAO_DO_CSS, "id": "outro"}]}
    with pytest.raises(ValueError, match="css"):
        Manifesto.model_validate(duas)


def test_a_opcao_css_nasce_desligada_e_so_aceita_ligado_ou_desligado(lg_e62):
    _instalada_e62(lg_e62)
    manifesto = instalador.manifesto_instalado("tema-x", lugares=lg_e62)
    assert opcoes.ler(manifesto, lg_e62)["meu_css"] is False
    with pytest.raises(instalador.InstalacaoRecusadaError, match="ligado ou desligado"):
        opcoes.guardar(manifesto, "meu_css", "talvez", lg_e62)


def test_a_opcao_desligada_tira_o_css_e_ligada_o_poe(lg_e62):
    _instalada_e62(lg_e62)
    _escrever_e62(lg_e62, ".quadro{border-radius:2px}")
    assert tema.tema_da_casa(lg_e62).css == ""
    _ligar_a_opcao(lg_e62)
    casa = tema.tema_da_casa(lg_e62)
    assert casa.css == ".quadro{border-radius:2px !important;}" and casa.css_de == "tema-x"
    assert casa.folha and casa.recusa_do_css == ""
    _ligar_a_opcao(lg_e62, False)
    assert tema.tema_da_casa(lg_e62).css == ""


def test_desligar_a_extensao_tira_o_css_na_hora(lg_e62):
    _instalada_e62(lg_e62)
    _escrever_e62(lg_e62, ".a{color:red}")
    _ligar_a_opcao(lg_e62)
    assert tema.tema_da_casa(lg_e62).css
    instalador.desligar("tema-x", lugares=lg_e62)
    assert tema.tema_da_casa(lg_e62).css == ""


def test_sem_a_permissao_tema_nao_ha_css(lg_e62):
    _instalada_e62(lg_e62, permissoes=())
    _escrever_e62(lg_e62, ".a{color:red}")
    _ligar_a_opcao(lg_e62)
    assert tema.tema_da_casa(lg_e62).css == ""


def test_o_css_ruim_nao_se_aplica_e_a_aba_diz_a_linha(lg_e62):
    _instalada_e62(lg_e62)
    _escrever_e62(lg_e62, ".a{color:red}\n.b{background:url(x)}")
    _ligar_a_opcao(lg_e62)
    casa = tema.tema_da_casa(lg_e62)
    assert casa.css == "" and casa.folha
    assert casa.recusa_do_css.startswith("«Tema tema-x»: O seu CSS não foi aplicado: a linha 2")
    manifesto = instalador.manifesto_instalado("tema-x", lugares=lg_e62)
    dele = tema.css_da_extensao(manifesto, lg_e62)
    assert "a linha 2" in dele.recusa and dele.recusa_curta == "Linha 2: url()"


def test_a_ligada_por_ultimo_vence_o_css(lg_e62):
    _instalada_e62(lg_e62, "tema-a", ligada_em="2026-10-22T09:00:00")
    _instalada_e62(lg_e62, "tema-b", ligada_em="2026-10-22T11:00:00")
    for mod_id, cor in (("tema-a", "red"), ("tema-b", "blue")):
        _escrever_e62(lg_e62, f".a{{color:{cor}}}", mod_id)
        _ligar_a_opcao(lg_e62, mod_id=mod_id)
    assert tema.tema_da_casa(lg_e62).css == ".a{color:blue !important;}"


def test_o_vigia_olha_o_meu_css_so_de_quem_aceita(lg_e62):
    _instalada_e62(lg_e62, "com-css")
    _instalada_e62(lg_e62, "sem-css", com_opcao=False)
    arquivos = tema.arquivos_de_opcoes_dos_temas(lg_e62)
    assert meu_css.caminho("com-css", lg_e62) in arquivos
    assert meu_css.caminho("sem-css", lg_e62) not in arquivos
    assert opcoes.caminho("sem-css", lg_e62) in arquivos


def test_o_meu_css_sobrevive_a_instalar_de_novo(lg_e62, tmp_path):
    pasta = tmp_path / "fonte" / "tema-y"
    pasta.mkdir(parents=True)
    (pasta / "tema.css").write_text(TEMA_CLARO, encoding="utf-8")
    manifesto = {**BASE_E62, "id": "tema-y", "nome": "Tema Y"}
    (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto), encoding="utf-8")
    instalador.instalar(str(pasta), lugares=lg_e62)
    meu = _escrever_e62(lg_e62, ".a{color:red}", "tema-y")
    manifesto["versao"] = "1.0.1"
    (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto), encoding="utf-8")
    instalador.instalar(str(pasta), lugares=lg_e62)
    assert meu.read_text(encoding="utf-8") == ".a{color:red}"


INTERFACE_E62 = (pathlib.Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix"
             / "interface")


def _a07_e62():
    sys.path.insert(0, str(INTERFACE_E62))

    return a07_lancadores


class _PonteE62:
    escolher_arquivo = None


@pytest.fixture
def lar_e62(lg_e62, monkeypatch):
    monkeypatch.setattr(instalador.Lugares, "do_xdg", classmethod(lambda cls: lg_e62))
    a07 = _a07_e62()
    monkeypatch.setattr(a07.VIGIA, "_disparar", lambda: None)
    a07.REGISTRO.esquecer()
    a07._MEXIDA.limpar()
    a07._ESCOLHA.limpar()
    yield lg_e62
    a07.REGISTRO.esquecer()
    a07._MEXIDA.limpar()
    a07._ESCOLHA.limpar()


@pytest.fixture
def ctx_e62():
    sys.path.insert(0, str(INTERFACE_E62))
    import pacotes

    return pacotes.Contexto(state={}, mesa=[], conectados=[], estados={})


def test_a_janela_traz_o_botao_a_chave_e_a_nota_da_recusa(lar_e62, ctx_e62):
    a07 = _a07_e62()
    _instalada_e62(lar_e62)
    janela = a07.configurar_modificacao(ctx_e62, {"v": "tema-x"}, _PonteE62())["blocos"]["#mod-janela"]
    assert "Usar o meu CSS" in janela and ">Editar</button>" in janela
    assert 'data-gesto="editar-o-css-da-modificacao" data-v="tema-x:meu_css"' in janela
    assert "ky-recusa" not in janela
    _escrever_e62(lar_e62, "\n.a{background:url(x)}")
    _ligar_a_opcao(lar_e62)
    a07.REGISTRO.esquecer()
    outra = a07.configurar_modificacao(ctx_e62, {"v": "tema-x"}, _PonteE62())["blocos"]["#mod-janela"]
    assert '<span class="ky-recusa">Linha 2: url()</span>' in outra
    assert "não foi aplicado" not in outra and "nada busca" not in outra


def test_a_recusa_e_curta_e_laranja_na_tela_e_longa_so_no_log(lar_e62, ctx_e62, capsys):
    from hefesto_dualsense4unix.interface import janela as janela_gtk

    _instalada_e62(lar_e62)
    _escrever_e62(lar_e62, "\n.a{background:url(x)}")
    _ligar_a_opcao(lar_e62)
    assert janela_gtk.css_de_quem_usa() == ""
    erro = capsys.readouterr().err
    assert "[tema] «Tema tema-x»: O seu CSS não foi aplicado: a linha 2 usa url()" in erro
    css = (INTERFACE_E62 / "experimental" / "experimental.css").read_text(encoding="utf-8")
    assert ".ky-rot > span.ky-recusa { color:var(--orange) }" in css


def test_a_janela_aberta_segue_o_meu_css_salvo(lar_e62, ctx_e62):
    a07 = _a07_e62()
    _instalada_e62(lar_e62)
    _ligar_a_opcao(lar_e62)
    _escrever_e62(lar_e62, "\n.a{background:url(x)}")
    janela = a07.configurar_modificacao(ctx_e62, {"v": "tema-x"}, _PonteE62())["blocos"]["#mod-janela"]
    assert "Linha 2: url()" in janela
    _escrever_e62(lar_e62, ".a{color:red}")
    a07.REGISTRO.esquecer()
    assert "ky-recusa" not in janela_pintada(a07._a_pintura_agora(ctx_e62)["blocos"])
    _escrever_e62(lar_e62, ".a{color:red}\n\n\n.b{background:url(x)}")
    a07.REGISTRO.esquecer()
    pintada = janela_pintada(a07._a_pintura_agora(ctx_e62)["blocos"])
    assert "Linha 4: url()" in pintada and "não foi aplicado" not in pintada


def test_o_botao_cria_o_arquivo_com_o_exemplo_e_pede_o_editor(lar_e62, ctx_e62, monkeypatch):
    a07 = _a07_e62()
    _instalada_e62(lar_e62)
    abertos = []
    monkeypatch.setattr(a07, "_abrir_no_editor", abertos.append)
    a07.editar_o_css_da_modificacao(ctx_e62, {"v": "tema-x:meu_css"}, _PonteE62())
    alvo = meu_css.caminho("tema-x", lar_e62)
    assert abertos == [alvo] and alvo.read_text(encoding="utf-8") == meu_css.EXEMPLO


def test_o_botao_recusa_extensao_sem_a_opcao_e_nao_cria_nada(lar_e62, ctx_e62, monkeypatch):
    a07 = _a07_e62()
    _instalada_e62(lar_e62, com_opcao=False)
    monkeypatch.setattr(a07, "_abrir_no_editor", lambda alvo: pytest.fail("abriu o editor"))
    with pytest.raises(RuntimeError, match="não aceita o CSS"):
        a07.editar_o_css_da_modificacao(ctx_e62, {"v": "tema-x:meu_css"}, _PonteE62())
    assert not meu_css.caminho("tema-x", lar_e62).exists()


def test_a_chave_do_css_liga_e_desliga_na_hora(lar_e62, ctx_e62):
    a07 = _a07_e62()
    _instalada_e62(lar_e62)
    a07.configurar_modificacao(ctx_e62, {"v": "tema-x"}, _PonteE62())
    a07.guardar_opcao_da_modificacao(ctx_e62, {"v": "tema-x:meu_css", "evento": "click"}, _PonteE62())
    manifesto = instalador.manifesto_instalado("tema-x", lugares=lar_e62)
    assert opcoes.ler(manifesto, lar_e62)["meu_css"] is True


TETO = {"id": "teto", "rotulo": "Teto", "minimo": 0, "maximo": 100,
        "passo": 1, "degraus": 20, "dica": "A força mais alta que vai a este aparelho"}


COM_O_TETO = [{**ap, "barra": 20 * n} for n, ap in enumerate(APARELHOS, 1)]


VIVO_COM_O_TETO = {"ligado": True, "nivel": 3, "perfil": "Ondas", "aparelhos": COM_O_TETO,
                   "serie": 1}


def _com_a_barra(grupo="Aparelhos"):
    pecas = _pecas(grupo)
    pecas["aparelhos_acoes"]["barra"] = copy.deepcopy(TETO)
    return pecas


def _gestao(barra, aparelhos, *, desligada=False):
    acoes = (exp.AcaoDaJanela("ligar", "Ligar", icone="ligar"),
             exp.AcaoDaJanela("testar", "Testar", icone="testar"))
    return exp.Gestao("toque", exp.AparelhosDaJanela(acoes, "Aparelhos", barra),
                      {"aparelhos": aparelhos}, desligada=desligada)


BARRA = exp.BarraDaJanela("teto", "Teto", 0, 100, 1, 20, "A força mais alta")


def _cartao(html, alvo):
    cartao = re.search(rf'data-alvo="{alvo}".*?(?=data-alvo="|$)', html, re.S)
    assert cartao
    return cartao.group(0)


@pytest.fixture
def barras(janela, monkeypatch):
    a07 = janela[0]
    monkeypatch.setattr(a07, "_BARRAS", a07._Barras())
    return janela


def test_o_manifesto_declara_uma_barra_por_aparelho_e_a_confere():
    m = Manifesto.model_validate(_manifesto_e4(**_com_a_barra()))
    assert m.aparelhos_acoes is not None and m.aparelhos_acoes.barra is not None
    assert m.aparelhos_acoes.ids == ("ligar", "testar", "teto")
    sem_grupo = _com_a_barra(grupo=None)
    with pytest.raises(ValidationError, match="pede o grupo"):
        Manifesto.model_validate(_manifesto_e4(**sem_grupo))
    repetida = _com_a_barra()
    repetida["aparelhos_acoes"]["barra"]["id"] = "testar"
    with pytest.raises(ValidationError, match="repete o id da ação testar"):
        Manifesto.model_validate(_manifesto_e4(**repetida))
    torta = _com_a_barra()
    torta["aparelhos_acoes"]["barra"]["maximo"] = 0
    with pytest.raises(ValidationError, match="faixa fora de ordem"):
        Manifesto.model_validate(_manifesto_e4(**torta))
    assert Manifesto.model_validate(_manifesto_e4(**_pecas())).aparelhos_acoes.barra is None  # type: ignore[union-attr]


def test_o_estado_leva_o_valor_da_barra_de_cada_aparelho():
    aparelho = porta_das_extensoes._aparelho({"id": "ap-1", "nome": "Lush", "barra": 80})
    assert aparelho["barra"] == 80.0
    assert "barra" not in porta_das_extensoes._aparelho({"id": "ap-1", "nome": "Lush"})
    for torto in ({"id": "ap-1", "nome": "Lush", "barra": "80"},
                  {"id": "ap-1", "nome": "Lush", "barra": True},
                  {"nome": "Lush", "barra": 80}):
        with pytest.raises(porta_das_extensoes.RecusaError, match="barra de um aparelho"):
            porta_das_extensoes._aparelho(torto)


class _Arvore(HTMLParser):
    VAZIOS = frozenset({"input", "br", "img", "hr", "meta", "link", "source", "path", "circle",
                        "rect", "line", "polyline", "polygon", "ellipse", "use"})

    def __init__(self):
        super().__init__()
        self.raiz: dict[str, Any] = {"tag": "", "classes": (), "attrs": {}, "filhos": [],
                                     "texto": ""}
        self.pilha = [self.raiz]

    def handle_starttag(self, tag, attrs):
        mapa = {k: v or "" for k, v in attrs}
        no = {"tag": tag, "classes": tuple(mapa.get("class", "").split()), "attrs": mapa,
              "filhos": [], "texto": ""}
        self.pilha[-1]["filhos"].append(no)
        if tag not in self.VAZIOS:
            self.pilha.append(no)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.VAZIOS:
            self.pilha.pop()

    def handle_endtag(self, tag):
        while len(self.pilha) > 1:
            if self.pilha.pop()["tag"] == tag:
                break

    def handle_data(self, data):
        for no in self.pilha:
            no["texto"] += data


def _cartoes(html):
    arvore = _Arvore()
    arvore.feed(html)
    return {no["attrs"]["data-alvo"]: no for no in arvore.raiz["filhos"]
            if "mj-ap" in no["classes"]}


def _filho(no, classe):
    return next((f for f in no["filhos"] if classe in f["classes"]), None)


def _descendentes(no):
    saida = []
    for f in no["filhos"]:
        saida += [f, *_descendentes(f)]
    return saida


def test_a_barra_mora_numa_linha_propria_logo_abaixo_da_linha_do_nome():
    cartoes = _cartoes(exp.aparelhos_geridos_html(_gestao(BARRA, COM_O_TETO)))
    assert sorted(cartoes) == ["ap-1", "ap-2", "ap-3", "ap-4"]
    for alvo, cartao in cartoes.items():
        linhas = [next((c for c in f["classes"] if c.startswith("mj-ap-")), f["tag"])
                  for f in cartao["filhos"]]
        assert linhas == ["mj-ap-cab", "mj-ap-barra", "mj-ap-meio", "mj-ap-pe"], (alvo, linhas)
        cab, barra = _filho(cartao, "mj-ap-cab"), _filho(cartao, "mj-ap-barra")
        assert cab is not None and barra is not None
        na_cab = [next((c for c in ("mj-ap-nome", "mj-pct", "mj-chave") if c in d["classes"]), "")
                  for d in _descendentes(cab)]
        assert [c for c in na_cab if c] == ["mj-ap-nome", "mj-pct", "mj-chave"], (alvo, na_cab)
        assert not [d for d in _descendentes(cab) if d["tag"] == "input"]
        rotulo = barra["filhos"][0]
        assert "mj-ap-barra-rot" in rotulo["classes"] and rotulo["texto"] == "Teto", alvo
        entradas = [d for d in _descendentes(barra) if d["tag"] == "input"]
        numeros = [d for d in _descendentes(barra) if d["tag"] == "b"]
        assert len(entradas) == 1 and entradas[0]["attrs"]["type"] == "range", alvo
        assert (len(numeros) == 1 and _descendentes(barra).index(numeros[0]) > \
            _descendentes(barra).index(entradas[0]))
    barra_4 = _filho(cartoes["ap-4"], "mj-ap-barra")
    assert barra_4 is not None
    entrada = next(d for d in _descendentes(barra_4) if d["tag"] == "input")["attrs"]
    assert (entrada["value"], entrada["min"], entrada["max"]) == ("80", "0", "100")
    assert entrada["data-gesto"] == exp.GESTO_DE_SOLTAR_A_BARRA
    assert entrada["data-hef-vivo"] == exp.GESTO_DA_BARRA_VIVA
    assert entrada["data-v"] == "toque:teto:ap-4"
    numero = next(d for d in _descendentes(barra_4) if d["tag"] == "b")
    assert numero["texto"] == "16/20"


def test_sem_a_barra_declarada_ou_sem_o_valor_nada_muda():
    sem_barra = exp.aparelhos_geridos_html(_gestao(None, COM_O_TETO))
    assert "mj-ap-barra" not in sem_barra and 'type="range"' not in sem_barra
    sem_valor = exp.aparelhos_geridos_html(_gestao(BARRA, APARELHOS))
    assert "mj-ap-barra" not in sem_valor
    assert sem_barra == sem_valor


def test_com_a_chave_desligada_a_barra_fica_a_vista_e_parada():
    html = exp.aparelhos_geridos_html(_gestao(BARRA, COM_O_TETO, desligada=True))
    assert html.count('class="mj-ap-barra"') == 4
    assert exp.GESTO_DA_BARRA_VIVA not in html and exp.GESTO_DE_SOLTAR_A_BARRA not in html
    assert html.count('type="range"') == html.count(" disabled aria-disabled") == 4


def test_os_gestos_da_barra_sao_da_aba_e_o_vivo_nao_grava():
    for gesto in (exp.GESTO_DA_BARRA_VIVA, exp.GESTO_DE_SOLTAR_A_BARRA):
        assert pacotes.gesto_da_pagina("07-lancadores.html", gesto) is not None
    grava = (pacotes.GESTOS_QUE_MEXEM.get(("07-lancadores.html", exp.GESTO_DA_BARRA_VIVA))
             or pacotes.GESTOS_QUE_MEXEM.get(("*", exp.GESTO_DA_BARRA_VIVA)))
    assert not grava


def test_o_ipc_leva_a_barra_na_faixa_com_o_soltou(lar):
    _instalada(lar, **_com_a_barra())
    levadas = []

    def barra(mod, barra_id, alvo, valor, *, soltou):
        levadas.append((mod, barra_id, alvo, valor, soltou))
        return True

    servico = _servico(SimpleNamespace(lugares=lar, porta=SimpleNamespace(barra=barra)))

    def pedir(**params):
        return asyncio.run(IpcHandlersMixin._handle_mods_acao(servico, {"mod": "toque", **params}))

    assert pedir(acao="teto", alvo="ap-1", valor=35, soltou=False) == {"enviada": True}
    assert pedir(acao="teto", alvo="ap-1", valor=40, soltou=True) == {"enviada": True}
    with pytest.raises(ValueError, match="vai de 0 a 100"):
        pedir(acao="teto", alvo="ap-1", valor=101, soltou=True)
    with pytest.raises(ValueError, match="vai de 0 a 100"):
        pedir(acao="teto", alvo="ap-1", valor=True, soltou=True)
    with pytest.raises(ValueError, match="soltou da barra"):
        pedir(acao="teto", alvo="ap-1", valor=40)
    with pytest.raises(ValueError, match="verdadeiro, falso ou o id"):
        pedir(acao="testar", alvo="ap-1", valor=40)
    assert levadas == [("toque", "teto", "ap-1", 35.0, False),
                       ("toque", "teto", "ap-1", 40.0, True)]


def test_o_arrastar_sai_no_compasso_e_o_soltar_na_hora_so_a_dona(curto):
    async def corrida():
        porta = await _porta(curto, EventBus())
        a = await _entrar(curto, "ficha-a", {"ligado": True})
        b = await _entrar(curto, "ficha-b", {"ligado": True})
        try:
            comeco = asyncio.get_running_loop().time()
            for n in range(30):
                assert porta.barra("acessorios", "teto", "ap-1", n, soltou=False) is True
                await asyncio.sleep(1 / 60)
            assert porta.barra("acessorios", "teto", "ap-1", 32, soltou=False) is True
            assert porta.barra("acessorios", "teto", "ap-1", 33, soltou=True) is True
            chegaram, durou = [], asyncio.get_running_loop().time() - comeco
            await asyncio.sleep(0.3)
            while (evento := await asyncio.to_thread(a.esperar_evento, 0.2)) is not None:
                chegaram.append(evento["params"])
            assert await asyncio.to_thread(b.esperar_evento, 0.2) is None
            assert porta.barra("ninguem", "teto", "ap-1", 3, soltou=True) is False
            return chegaram, durou
        finally:
            a.fechar()
            b.fechar()
            await porta.parar()

    chegaram, durou = asyncio.run(corrida())
    assert {c["nome"] for c in chegaram} == {"extensao.acao"}
    assert 3 <= len(chegaram) <= int(durou * pt.LIVRE_POR_SEGUNDO) + 1
    ultimo = {"mod": "acessorios", "acao": "teto", "alvo": "ap-1", "valor": 33, "soltou": True}
    assert chegaram[-1]["dados"] == ultimo
    assert all(c["dados"]["soltou"] is False for c in chegaram[:-1])
    assert 32 not in [c["dados"]["valor"] for c in chegaram]


def test_a_janela_arrasta_vivo_solta_e_mostra_o_que_a_extensao_publica(barras, ctx):
    a07, instalar, abrir = barras
    instalar(**_com_a_barra())
    ponte = _PonteE4(VIVO_COM_O_TETO)
    html = abrir(ponte)["blocos"]["#mod-janela"]
    assert 'data-v="toque:teto:ap-2"' in html and 'value="40"' in html

    def arrastar(valor, carimbo):
        return a07.arrastar_a_barra_do_aparelho(
            ctx, {"v": "toque:teto:ap-2", "valor": str(valor), "carimbo": str(carimbo),
                  "evento": "input"}, ponte)

    assert arrastar(55, 100.0) == {}
    assert arrastar(50, 99.0) == {}
    assert arrastar(60, 101.0) == {}
    a07._AGORA.ler("toque", ponte)
    assert "#mod-aparelhos" not in a07._com_os_aparelhos({"blocos": {}})["blocos"]
    assert (a07.soltar_a_barra_do_aparelho(
        ctx, {"v": "toque:teto:ap-2", "valor": "60", "carimbo": "102", "evento": "click"},
        ponte) is None)
    a07.soltar_a_barra_do_aparelho(
        ctx, {"v": "toque:teto:ap-2", "valor": "60", "carimbo": "103", "evento": "change"}, ponte)
    feitas = [(p["valor"], p["soltou"]) for m, p in ponte.chamadas
              if m == "mods.acao" and p.get("acao") == "teto"]
    assert feitas == [(55, False), (60, False), (60, True)]
    a07._AGORA.ler("toque", ponte)
    bloco = a07._com_os_aparelhos({"blocos": {}})["blocos"]["#mod-aparelhos"]
    assert 'value="60"' in _cartao(bloco, "ap-2")
    ponte.estado = {**VIVO_COM_O_TETO, "serie": 2, "aparelhos": [
        {**ap, "barra": 55} if ap["id"] == "ap-2" else ap for ap in COM_O_TETO]}
    a07._AGORA.ler("toque", ponte)
    bloco = a07._com_os_aparelhos({"blocos": {}})["blocos"]["#mod-aparelhos"]
    assert 'value="55"' in _cartao(bloco, "ap-2")


def test_o_soltar_que_nao_chega_devolve_a_barra_ao_que_vale(barras, ctx):
    a07, instalar, abrir = barras
    instalar(**_com_a_barra())
    ponte = _PonteE4(VIVO_COM_O_TETO, rodando=False)
    abrir(ponte)
    a07._AGORA.ler("toque", ponte)
    antes = a07._com_os_aparelhos({"blocos": {}})["blocos"]["#mod-aparelhos"]
    with pytest.raises(RuntimeError, match="não está rodando"):
        a07.soltar_a_barra_do_aparelho(
            ctx, {"v": "toque:teto:ap-2", "valor": "90", "carimbo": "5", "evento": "change"},
            ponte)
    a07._AGORA.ler("toque", ponte)
    depois = a07._com_os_aparelhos({"blocos": {}})["blocos"]["#mod-aparelhos"]
    assert 'value="40"' in _cartao(depois, "ap-2")
    assert depois != antes


FORCA_E64 = {"id": "forca", "rotulo": "Força", "tipo": "deslizante",
         "minimo": 0, "maximo": 100,
         "passo": 1, "padrao": 50, "unidade": "%"}


def _com_o_deslizante():
    pecas = _pecas()
    pecas["opcoes"].append(dict(FORCA_E64))
    return pecas


def test_o_deslizante_arrasta_vivo_e_solta_gravando():
    opcao = exp.OpcaoDaJanela(mod="toque", id="forca", rotulo="Força", tipo="deslizante",
                              valor=40, minimo=0, maximo=100, passo=1)
    html = exp._controle_da_opcao(opcao)
    assert f'data-hef-vivo="{exp.GESTO_DA_OPCAO_VIVA}"' in html
    assert 'data-gesto="guardar-opcao-da-modificacao"' in html
    assert pacotes.gesto_da_pagina("07-lancadores.html", exp.GESTO_DA_OPCAO_VIVA) is not None
    grava = (pacotes.GESTOS_QUE_MEXEM.get(("07-lancadores.html", exp.GESTO_DA_OPCAO_VIVA))
             or pacotes.GESTOS_QUE_MEXEM.get(("*", exp.GESTO_DA_OPCAO_VIVA)))
    assert not grava


def test_arrastar_um_segundo_sai_em_no_maximo_vinte_so_a_dona(curto):
    async def corrida():
        porta = await _porta(curto, EventBus())
        a = await _entrar(curto, "ficha-a", {"ligado": True})
        b = await _entrar(curto, "ficha-b", {"ligado": True})
        try:
            comeco = asyncio.get_running_loop().time()
            for n in range(60):
                assert porta.opcao_viva("acessorios", "forca", n) is True
                await asyncio.sleep(1 / 60 if n else 0)
            chegaram, durou = [], asyncio.get_running_loop().time() - comeco
            await asyncio.sleep(0.3)
            while (evento := await asyncio.to_thread(a.esperar_evento, 0.2)) is not None:
                chegaram.append(evento["params"])
            assert await asyncio.to_thread(b.esperar_evento, 0.2) is None
            assert porta.opcao_viva("ninguem", "forca", 3) is False
            return chegaram, durou
        finally:
            a.fechar()
            b.fechar()
            await porta.parar()

    chegaram, durou = asyncio.run(corrida())
    assert {c["nome"] for c in chegaram} == {"extensao.opcao"}
    assert 5 <= len(chegaram) <= int(durou * pt.LIVRE_POR_SEGUNDO) + 1
    assert chegaram[-1]["dados"] == {"mod": "acessorios", "id": "forca", "valor": 59}
    valores = [c["dados"]["valor"] for c in chegaram]
    assert valores == sorted(valores) and valores[0] > 0


def test_o_ipc_so_leva_o_deslizante_declarado_e_na_faixa(lar):
    _instalada(lar, **_com_o_deslizante())
    arrastou = []

    def opcao_viva(mod, i, v):
        arrastou.append((mod, i, v))
        return True


    servico = _servico(SimpleNamespace(lugares=lar, porta=SimpleNamespace(opcao_viva=opcao_viva)))

    def arrastar(**params):
        return asyncio.run(IpcHandlersMixin._handle_mods_opcao(servico, {"mod": "toque", **params}))

    assert arrastar(id="forca", valor=4) == {"enviado": True}
    with pytest.raises(ValueError, match="não declara o deslizante «toques»"):
        arrastar(id="toques", valor=4)
    with pytest.raises(ValueError, match="vai de 0 a 100"):
        arrastar(id="forca", valor=101)
    with pytest.raises(ValueError, match="é um número"):
        arrastar(id="forca", valor=True)
    assert arrastou == [("toque", "forca", 4)]
    sem = asyncio.run(IpcHandlersMixin._handle_mods_opcao(
        _servico(None), {"mod": "toque", "id": "forca", "valor": 4}))
    assert sem == {"enviado": False}


def test_o_arrastar_fora_de_ordem_e_depois_do_soltar_cai(janela, ctx):
    a07, instalar, abrir = janela
    instalar(**_com_o_deslizante())
    ponte = _PonteE4(VIVO)
    abrir(ponte)

    def arrastar(valor, carimbo):
        resposta = a07.arrastar_a_opcao_da_modificacao(
            ctx, {"v": "toque:forca", "valor": str(valor), "carimbo": str(carimbo),
                  "evento": "input"}, ponte)
        assert resposta == {}

    arrastar(30, 100.0)
    arrastar(10, 99.0)
    arrastar(4, 101.0)
    a07.guardar_opcao_da_modificacao(
        ctx, {"v": "toque:forca", "valor": "4", "carimbo": "120", "evento": "change"}, ponte)
    arrastar(90, 110.0)
    feitas = [p["valor"] for m, p in ponte.chamadas if m == "mods.opcao"]
    assert feitas == [30, 4]


P1_E65 = "aabbcc000001"


P2_E65 = "aabbcc000002"


PS_R2 = ("ps", "r2_btn")


FUNDO = 242


META = 102


PADRAO = Opcoes()


class Relogio:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class Cena:
    def __init__(self, opcoes=PADRAO):
        self.relogio = Relogio()
        self.opcoes = opcoes
        self.saiu: list[tuple[str | None, str, float]] = []
        self.steam = 0
        self.mgr = HotkeyManager(
            on_ps_solo=self._steam,
            gestos_valem=lambda de: self.opcoes,
            on_gesto=lambda de, gesto, valor: self.saiu.append((de, gesto, valor)),
            relogio=self.relogio,
        )

    def _steam(self):
        self.steam += 1

    def tique(self, botoes=(), l2=0, r2=0, *, de=P1_E65, dt=1 / 60):
        self.relogio.t += dt
        return self.mgr.observe(botoes, now=self.relogio.t, de=de, gatilhos=(l2, r2))

    def segura(self, segundos, botoes=(), l2=0, r2=0, *, de=P1_E65):
        for _ in range(max(1, round(segundos * 60))):
            self.tique(botoes, l2, r2, de=de)

    def solta(self, segundos=0.1, *, de=P1_E65):
        self.segura(segundos, de=de)

    @property
    def gestos(self):
        return [g for _de, g, _v in self.saiu]


def test_ps_mais_r2_de_80_ms_publica_um_sobe():
    cena = Cena()
    cena.solta()
    cena.segura(0.08, PS_R2, r2=255)
    cena.solta()
    assert cena.gestos == ["sobe"]
    assert cena.saiu[0][0] == P1_E65


def test_r2_segurado_repete_o_sobe_a_cada_300_ms_depois_de_500():
    cena = Cena()
    cena.solta()
    cena.segura(2.0, PS_R2, r2=255)
    cena.solta()
    assert set(cena.gestos) == {"sobe"}
    assert 6 <= len(cena.gestos) <= 8
    cena2 = Cena()
    cena2.solta()
    instantes = []
    for _ in range(round(2.0 * 60)):
        antes = len(cena2.saiu)
        cena2.tique(PS_R2, r2=255)
        if len(cena2.saiu) > antes:
            instantes.append(cena2.relogio.t)
    folgas = [b - a for a, b in pairwise(instantes)]
    assert folgas[0] >= 0.49
    assert all(0.28 <= f <= 0.36 for f in folgas[1:])


def test_o_l2_que_vai_ao_fundo_para_na_hora_e_nenhum_desce_sai():
    cena = Cena()
    cena.solta()
    for cru in (60, 120, 200, 229):
        cena.tique(("ps", "l2_btn"), l2=cru)
        assert cena.gestos == []
    cena.tique(("ps", "l2_btn"), l2=FUNDO)
    assert cena.gestos == ["para"]
    cena.segura(0.3, ("ps", "l2_btn"), l2=255)
    cena.solta()
    assert cena.gestos == ["para"]


def test_o_l2_leve_solto_desce_um_degrau():
    cena = Cena()
    cena.solta()
    cena.segura(0.2, ("ps", "l2_btn"), l2=META)
    assert cena.gestos == []
    cena.solta()
    assert cena.gestos == ["desce"]


def test_o_limiar_do_fundo_e_configuravel():
    cena = Cena(Opcoes.de({"limiar_fundo": 60}))
    cena.solta()
    cena.segura(0.1, ("ps", "l2_btn"), l2=170)
    assert cena.gestos == ["para"]


def test_o_segundo_ps_r2_em_350_ms_vira_surto_e_depois_volta_ao_sobe():
    cena = Cena()
    cena.solta()
    cena.segura(0.05, PS_R2, r2=255)
    cena.solta(0.1)
    cena.segura(0.05, PS_R2, r2=255)
    cena.solta(0.1)
    assert cena.gestos == ["sobe", "surto"]
    cena.solta(1.0)
    cena.segura(0.05, PS_R2, r2=255)
    assert cena.gestos == ["sobe", "surto", "sobe"]


def test_r1_e_l1_trocam_o_perfil():
    cena = Cena()
    cena.solta()
    cena.segura(0.1, ("ps", "r1"))
    cena.solta()
    cena.segura(0.1, ("ps", "l1"))
    assert cena.gestos == ["perfil_seguinte", "perfil_anterior"]


def test_sem_o_ps_o_r2_e_o_do_jogo():
    cena = Cena()
    cena.solta()
    cena.segura(1.0, ("r2_btn",), r2=255)
    assert cena.gestos == []
    assert cena.mgr.combo_buttons_active({"r2_btn"}, de=P1_E65, gatilhos=(0, 255)) == frozenset()
    assert cena.mgr.eixos_do_gesto({"r2_btn"}, (0, 255), de=P1_E65) == frozenset()


def test_o_r2_apertado_muito_antes_do_ps_nao_entra_no_gesto():
    cena = Cena()
    cena.solta()
    cena.segura(0.5, ("r2_btn",), r2=255)
    cena.tique(PS_R2, r2=255)
    assert cena.gestos == []
    assert cena.mgr.eixos_do_gesto(PS_R2, (0, 255), de=P1_E65) == frozenset()


def test_o_r2_um_instante_antes_do_ps_ainda_e_o_gesto():
    cena = Cena()
    cena.solta()
    cena.segura(0.03, ("r2_btn",), r2=255)
    cena.tique(PS_R2, r2=255)
    assert cena.gestos == ["sobe"]


def test_o_r2_lido_pelo_eixo_nao_vira_rajada_quando_o_calar_dos_botoes_le_sem_a_pressao():
    cena = Cena()
    cena.solta()
    for _ in range(round(1.0 * 60)):
        cena.relogio.t += 1 / 60
        t = cena.relogio.t
        cena.mgr.observe(("ps",), now=t, de=P1_E65, gatilhos=(0, 100))
        cena.mgr.combo_buttons_active({"ps"}, de=P1_E65, now=t)
        cena.mgr.eixos_do_gesto({"ps"}, (0, 100), de=P1_E65, now=t)
    assert set(cena.gestos) == {"sobe"}
    assert len(cena.gestos) == 3


def test_modificacao_desligada_nao_publica_nada_e_o_r2_chega_como_hoje():
    cena = Cena(opcoes=None)
    cena.solta()
    cena.segura(1.0, PS_R2, r2=255)
    assert cena.gestos == []
    assert "r2_btn" not in cena.mgr.combo_buttons_active(set(PS_R2), de=P1_E65, gatilhos=(0, 255))
    assert cena.mgr.eixos_do_gesto(PS_R2, (0, 255), de=P1_E65) == frozenset()


def test_o_gesto_do_p2_sai_com_o_uniq_do_p2_e_nao_cala_o_p1():
    cena = Cena()
    cena.solta(de=P1_E65)
    cena.solta(de=P2_E65)
    cena.segura(0.1, PS_R2, r2=255, de=P2_E65)
    assert [(de, g) for de, g, _v in cena.saiu] == [(P2_E65, "sobe")]
    assert cena.mgr.eixos_do_gesto({"r2_btn"}, (0, 255), de=P1_E65) == frozenset()
    assert cena.mgr.eixos_do_gesto(PS_R2, (0, 255), de=P2_E65) == {"r2"}


def test_o_acelerador_publica_a_pressao_do_r2_ate_20_por_segundo():
    cena = Cena(Opcoes(acelerador=True))
    cena.solta()
    for passo in range(120):
        cena.tique(PS_R2, r2=min(255, 20 + passo * 2))
    ao_vivo = [v for _de, g, v in cena.saiu if g == "nivel_ao_vivo"]
    assert "sobe" not in cena.gestos
    assert 20 <= len(ao_vivo) <= 41
    assert ao_vivo == sorted(ao_vivo) and ao_vivo[-1] > 0.9
    cena.solta()
    assert cena.saiu[-1][1:] == ("nivel_ao_vivo", 0.0)


def _toque_do_ps(cena, segundos=0.05):
    cena.segura(segundos, ("ps",))
    cena.solta(0.05)


def test_camada_desligada_o_ps_sozinho_abre_a_steam_sem_atraso():
    cena = Cena(Opcoes(camada=False))
    cena.solta()
    cena.segura(0.1, ("ps",))
    assert cena.steam == 0
    cena.tique(())
    assert cena.steam == 1


def test_camada_ligada_o_ps_sozinho_espera_400_ms_antes_de_abrir_a_steam():
    cena = Cena(Opcoes(camada=True))
    cena.solta()
    cena.segura(0.1, ("ps",))
    cena.solta(0.3)
    assert cena.steam == 0
    cena.solta(0.2)
    assert cena.steam == 1
    assert cena.gestos == []


def test_o_ps_duplo_liga_a_camada_e_nao_abre_a_steam():
    cena = Cena(Opcoes(camada=True))
    cena.solta()
    _toque_do_ps(cena)
    _toque_do_ps(cena)
    cena.solta(1.0)
    assert cena.steam == 0
    assert cena.saiu[-1][1:] == ("camada", 1)
    assert cena.mgr._gestos is not None and cena.mgr._gestos.camada_ligada(P1_E65)


def test_na_camada_o_r2_sozinho_sobe_e_nao_chega_ao_jogo():
    cena = Cena(Opcoes(camada=True))
    cena.solta()
    _toque_do_ps(cena)
    _toque_do_ps(cena)
    cena.solta(0.2)
    cena.segura(0.1, ("r2_btn",), r2=255)
    assert cena.gestos[-1] == "sobe"
    assert "r2_btn" in cena.mgr.combo_buttons_active({"r2_btn"}, de=P1_E65, gatilhos=(0, 255))
    assert cena.mgr.eixos_do_gesto({"r2_btn"}, (0, 255), de=P1_E65) == {"r2"}
    cena.segura(0.1, ("r1",))
    assert cena.gestos[-1] == "perfil_seguinte"


def test_a_camada_desliga_com_outro_ps_duplo():
    cena = Cena(Opcoes(camada=True))
    cena.solta()
    for _ in range(2):
        _toque_do_ps(cena)
    cena.solta(0.5)
    for _ in range(2):
        _toque_do_ps(cena)
    cena.solta(1.0)
    assert [(g, v) for _de, g, v in cena.saiu] == [("camada", 1), ("camada", 0)]
    assert cena.steam == 0
    cena.segura(0.1, ("r2_btn",), r2=255)
    assert cena.gestos == ["camada", "camada"]


def test_a_camada_desliga_sozinha_em_6_s_sem_gesto_e_o_ate_eu_desligar_fica():
    curta = Cena(Opcoes(camada=True, camada_s=6))
    longa = Cena(Opcoes(camada=True, camada_s=0))
    for cena in (curta, longa):
        cena.solta()
        _toque_do_ps(cena)
        _toque_do_ps(cena)
        cena.solta(7.0)
        cena.segura(0.1, ("r2_btn",), r2=255)
    assert curta.gestos == ["camada", "camada"]
    assert [(g, v) for _de, g, v in curta.saiu] == [("camada", 1), ("camada", 0)]
    assert longa.gestos == ["camada", "sobe"]


def test_a_camada_do_p1_nao_muda_os_botoes_do_p2():
    cena = Cena(Opcoes(camada=True))
    cena.solta(de=P1_E65)
    cena.solta(de=P2_E65)
    for _ in range(2):
        cena.segura(0.05, ("ps",), de=P1_E65)
        cena.solta(0.05, de=P1_E65)
    cena.segura(0.1, ("r1", "r2_btn"), r2=255, de=P2_E65)
    assert cena.mgr.combo_buttons_active({"r1"}, de=P2_E65, gatilhos=(0, 0)) == frozenset()
    assert "r1" in cena.mgr.combo_buttons_active({"r1"}, de=P1_E65, gatilhos=(0, 0))
    assert [g for de, g, _v in cena.saiu if de == P2_E65] == []


def test_lado_unico_r2_sobe_r1_desce_e_segurado_para():
    cena = Cena(Opcoes(lado_unico=True))
    cena.solta()
    cena.segura(0.1, PS_R2, r2=255)
    cena.solta()
    cena.segura(0.2, ("ps", "r1"))
    cena.solta()
    assert cena.gestos == ["sobe", "desce"]
    cena.segura(0.9, ("ps", "r1"))
    cena.solta()
    assert cena.gestos == ["sobe", "desce", "para"]


def test_lado_unico_troca_o_perfil_no_direcional():
    cena = Cena(Opcoes(lado_unico=True))
    cena.solta()
    cena.segura(0.1, ("ps", "dpad_right"))
    cena.solta()
    cena.segura(0.1, ("ps", "dpad_left"))
    assert cena.gestos == ["perfil_seguinte", "perfil_anterior"]
    assert "dpad_left" in cena.mgr.combo_buttons_active(
        {"ps", "dpad_left"}, de=P1_E65, gatilhos=(0, 0))


def test_o_ps_que_fez_gesto_nao_abre_a_steam_ao_soltar():
    cena = Cena()
    cena.solta()
    cena.segura(0.1, PS_R2, r2=255)
    cena.solta(0.5)
    assert cena.steam == 0
    cena.segura(0.1, ("ps",))
    cena.solta(0.1)
    assert cena.steam == 1


class _No:
    def __init__(self):
        self.teclas: dict[int, int] = {}
        self.eixos: dict[int, list[int]] = {}

    def write(self, tipo, codigo, valor):
        if tipo == ecodes.EV_KEY:
            self.teclas[codigo] = valor
        elif tipo == ecodes.EV_ABS:
            self.eixos.setdefault(codigo, []).append(valor)

    def syn(self):
        pass


def _pad():
    no = _No()
    pad = UinputGamepad(flavor="dualsense")
    pad._device = no
    pad._ecodes = ecodes
    return pad, no


class _Leitor:
    grab_state = "held"

    def __init__(self):
        self.botoes: frozenset[str] = frozenset()
        self.l2 = 0
        self.r2 = 0

    def snapshot(self):
        return SimpleNamespace(
            lx=128, ly=128, rx=128, ry=128, l2_raw=self.l2, r2_raw=self.r2,
            buttons_pressed=self.botoes,
        )


class _MesaE65:
    def __init__(self, monkeypatch, opcoes=PADRAO):
        monkeypatch.setattr(gp, "_reconciliar_launch", lambda d: None)
        monkeypatch.setattr(gp, "_avisar_troca_de_modo", lambda d: None)
        self.cena = Cena(opcoes)
        self.pad_p1, self.no_p1 = _pad()
        self.pad_p2, self.no_p2 = _pad()
        self.daemon = SimpleNamespace(
            store=SimpleNamespace(),
            controller=SimpleNamespace(primary_uniq=P1_E65),
            config=SimpleNamespace(coop_enabled=True, gamepad_flavor="dualsense"),
            identity_registry=None,
            _gamepad_device=self.pad_p1,
            _coop_manager=None,
            _hotkey_manager=self.cena.mgr,
        )
        self.coop = CoopManager(self.daemon)
        self.leitor_p2 = _Leitor()
        self.coop._players[P2_E65] = _SecondaryPlayer(
            identity=P2_E65, evdev_path="/dev/input/event9", reader=cast(Any, self.leitor_p2),
            player_index=2, vpad=self.pad_p2,
        )

    def p1(self, *botoes, r2=0, l2=0):
        self.cena.relogio.t += 1 / 60
        estado = SimpleNamespace(
            raw_lx=128, raw_ly=128, raw_rx=128, raw_ry=128, l2_raw=l2, r2_raw=r2)
        gp.dispatch_gamepad(self.daemon, estado, frozenset(botoes))

    def p2(self, *botoes, r2=0, l2=0):
        self.cena.relogio.t += 1 / 60
        self.leitor_p2.botoes, self.leitor_p2.l2, self.leitor_p2.r2 = frozenset(botoes), l2, r2
        self.coop.forward_all()

    @staticmethod
    def r2_do_jogo(no):
        return max(no.eixos.get(ecodes.ABS_RZ, [0]))


def _tecla(pad, no, botao):
    codigo = pad._resolve_evdev(botao, ecodes)
    assert codigo is not None, botao
    return no.teclas.get(codigo, 0) == 1


def test_durante_ps_r2_o_eixo_e_o_botao_nao_chegam_ao_pad_do_p1_nem_do_p2(monkeypatch):
    mesa = _MesaE65(monkeypatch)
    mesa.p1()
    mesa.p2()
    for _ in range(10):
        mesa.p1("ps", "r2_btn", r2=255)
        mesa.p2("ps", "r2_btn", r2=255)
    assert mesa.r2_do_jogo(mesa.no_p1) == 0
    assert mesa.r2_do_jogo(mesa.no_p2) == 0
    assert "r2_btn" not in mesa.pad_p1._last_buttons
    assert "r2_btn" not in mesa.pad_p2._last_buttons
    assert _tecla(mesa.pad_p1, mesa.no_p1, "ps")
    assert mesa.cena.gestos.count("sobe") >= 2


def test_o_r2_depois_do_gesto_volta_ao_jogo(monkeypatch):
    mesa = _MesaE65(monkeypatch)
    mesa.p1()
    for _ in range(5):
        mesa.p1("ps", "r2_btn", r2=255)
    mesa.p1()
    for _ in range(5):
        mesa.p1("r2_btn", r2=255)
    assert mesa.r2_do_jogo(mesa.no_p1) == 255
    assert "r2_btn" in mesa.pad_p1._last_buttons


def test_modificacao_desligada_o_r2_chega_ao_pad_como_hoje(monkeypatch):
    mesa = _MesaE65(monkeypatch, opcoes=None)
    mesa.p1()
    mesa.p2()
    for _ in range(5):
        mesa.p1("ps", "r2_btn", r2=255)
        mesa.p2("ps", "r2_btn", r2=255)
    assert mesa.r2_do_jogo(mesa.no_p1) == 255
    assert mesa.r2_do_jogo(mesa.no_p2) == 255
    assert mesa.cena.gestos == []


def test_o_gesto_do_p2_nao_cala_o_r2_do_p1(monkeypatch):
    mesa = _MesaE65(monkeypatch)
    mesa.p1()
    mesa.p2()
    for _ in range(5):
        mesa.p2("ps", "r2_btn", r2=255)
        mesa.p1("r2_btn", r2=255)
    assert mesa.r2_do_jogo(mesa.no_p1) == 255
    assert mesa.r2_do_jogo(mesa.no_p2) == 0


def test_os_atalhos_leem_a_pressao_do_posto_e_dos_outros():
    cena = Cena()
    daemon = SimpleNamespace(
        controller=SimpleNamespace(primary_uniq=P1_E65), _hotkey_manager=cena.mgr)
    for _ in range(3):
        cena.relogio.t += 1 / 60
        observar_os_atalhos(daemon, frozenset(), now=cena.relogio.t, gatilhos_do_posto=(0, 0))
    for _ in range(3):
        cena.relogio.t += 1 / 60
        observar_os_atalhos(
            daemon, frozenset(PS_R2), now=cena.relogio.t, gatilhos_do_posto=(0, 255))
    assert cena.gestos == ["sobe"]


def _daemon_com_bus(*, nativo=False):
    return SimpleNamespace(bus=EventBus(), _native_mode=nativo, identity_registry=None)


def _estado_e65(**mais):
    estado = {
        "mod": "exemplos", "ligado": False, "nivel": 0, "perfil": None,
        "aparelhos": ["Exemplo"], "ajustes": {},
    }
    estado.update(mais)
    return estado


def test_os_gestos_valem_so_com_a_modificacao_e_um_aparelho():
    daemon = _daemon_com_bus()
    valem = gestos_dos_acessorios_valem(daemon)
    assert valem(P1_E65) is None
    daemon.bus.publish(EventTopic.ACESSORIOS_ESTADO, _estado_e65(aparelhos=[]))
    assert valem(P1_E65) is None
    daemon.bus.publish(EventTopic.ACESSORIOS_ESTADO, _estado_e65())
    assert valem(P1_E65) == Opcoes()
    daemon.bus.publish(EventTopic.ACESSORIOS_ESTADO, _estado_e65(ajustes={"camada": True}))
    assert valem(P1_E65) == Opcoes(camada=True)


def test_no_modo_nativo_os_gestos_nascem_desligados():
    daemon = _daemon_com_bus(nativo=True)
    daemon.bus.publish(EventTopic.ACESSORIOS_ESTADO, _estado_e65())
    valem = gestos_dos_acessorios_valem(daemon)
    assert valem(P1_E65) is None
    daemon.bus.publish(EventTopic.ACESSORIOS_ESTADO, _estado_e65(ajustes={"gestos_no_nativo": True}))
    assert valem(P1_E65) is not None


def test_o_gesto_vira_o_evento_com_uniq_jogador_gesto_e_valor_e_nunca_um_botao():
    daemon = _daemon_com_bus()
    fila = daemon.bus.subscribe(EventTopic.ACESSORIOS_GESTO)
    dizer_o_gesto_dos_acessorios(daemon)(P2_E65, "sobe", 1)
    carga = fila.get_nowait()
    assert set(carga) == {"uniq", "jogador", "gesto", "valor"}
    assert (carga["uniq"], carga["gesto"], carga["valor"]) == (P2_E65, "sobe", 1)


@pytest.fixture
def curto_e65():
    base = "/var/tmp" if os.access("/var/tmp", os.W_OK) else None
    pasta = Path(tempfile.mkdtemp(prefix="hg", dir=base))
    try:
        yield pasta
    finally:
        shutil.rmtree(pasta, ignore_errors=True)


async def _porta_e65(curto_e65, bus, permissoes):
    async def escritor(metodo, pedido):
        return {"status": "ok"}

    porta = Porta(
        curto_e65 / "mods.sock", bus, escritor=escritor,
        o_jogo_escreve=lambda uniq, canal: False, uniq_do_posto=lambda: P1_E65,
        apelidos=ApelidosQueLembram())
    await porta.iniciar()
    porta.registrar("ficha", "exemplos", os.getpid(), permissoes)
    return porta


def test_a_porta_recebe_o_estado_dos_acessorios_e_apaga_quando_a_conexao_cai(curto_e65):
    async def corrida():
        bus = EventBus()
        porta = await _porta_e65(curto_e65, bus, ["ler:acessorios.gesto"])
        cliente = _ClienteE10(curto_e65 / "mods.sock")
        try:
            await asyncio.to_thread(cliente.pedir, "mod.ola", {"ficha": "ficha"})
            ok = await asyncio.to_thread(cliente.pedir, "acessorios.estado", {
                "ligado": True, "nivel": 4, "perfil": "suave", "aparelhos": ["Um"],
                "ajustes": {"camada": True, "segredo": 1}})
            assert ok["result"] == {"recebido": True}
            estado = bus.ultimo(EventTopic.ACESSORIOS_ESTADO)
            assert estado is not None
            assert estado["mod"] == "exemplos" and estado["nivel"] == 4
            assert estado["ajustes"] == {"camada": True}
            ruim = await asyncio.to_thread(
                cliente.pedir, "acessorios.estado", {"ligado": True, "nivel": 99})
            assert ruim["error"]["code"] == CODE_INVALID_PARAMS
        finally:
            cliente.fechar()
        for _ in range(100):
            if (bus.ultimo(EventTopic.ACESSORIOS_ESTADO) or {}).get("aparelhos") == []:
                break
            await asyncio.sleep(0.02)
        assert (bus.ultimo(EventTopic.ACESSORIOS_ESTADO) or {}).get("aparelhos") == []
        await porta.parar()

    asyncio.run(corrida())


def test_o_estado_sem_a_permissao_e_recusado_nomeando_a_permissao(curto_e65):
    async def corrida():
        bus = EventBus()
        porta = await _porta_e65(curto_e65, bus, ["ler:estado"])
        cliente = _ClienteE10(curto_e65 / "mods.sock")
        try:
            await asyncio.to_thread(cliente.pedir, "mod.ola", {"ficha": "ficha"})
            recusa = await asyncio.to_thread(
                cliente.pedir, "acessorios.estado", {"ligado": True, "aparelhos": ["Um"]})
            assert recusa["error"]["code"] == CODE_SEM_PERMISSAO
            assert "ler:acessorios.gesto" in recusa["error"]["message"]
            assert bus.ultimo(EventTopic.ACESSORIOS_ESTADO) is None
        finally:
            cliente.fechar()
            await porta.parar()

    asyncio.run(corrida())


_FILHO_E65 = textwrap.dedent("""
    import os, signal, sys, time
    marca = sys.argv[1]
    def termina(_n, _f):
        open(marca, "w").write(repr(time.time()))
        os._exit(0)
    signal.signal(signal.SIGTERM, termina)
    open(marca + ".vivo", "w").write("1")
    while True:
        time.sleep(0.01)
""")


def _supervisor_e65(bus, curto_e65):
    async def escritor(metodo, pedido):
        return None

    return Supervisor(
        bus, escritor=escritor, o_jogo_escreve=lambda u, c: False, uniq_do_posto=lambda: P1_E65,
        porta=curto_e65 / "p.sock", procurar_bwrap=False)


async def _filho_e65(curto_e65):
    marca = curto_e65 / "sigterm"
    processo = await asyncio.create_subprocess_exec(
        sys.executable, "-c", _FILHO_E65, str(marca), start_new_session=True)
    for _ in range(200):
        if (curto_e65 / "sigterm.vivo").exists():
            break
        await asyncio.sleep(0.02)
    return processo, marca


FOLGA_CONTRA_O_TRAVAMENTO_E65_S = 5.0


def test_o_para_sem_ligado_false_em_300_ms_encerra_a_modificacao_pelo_pid(curto_e65, monkeypatch):
    sigterms = []
    killpg = os.killpg

    def espiao(grupo, sinal):
        if sinal == signal.SIGTERM:
            sigterms.append(time.monotonic())
        killpg(grupo, sinal)

    monkeypatch.setattr(os, "killpg", espiao)

    async def corrida():
        bus = EventBus()
        sup = _supervisor_e65(bus, curto_e65)
        assert sup.prazo_do_parar_curto_s == 0.3
        processo, marca = await _filho_e65(curto_e65)
        sup._vigiadas["exemplos"] = _Vigiada("exemplos", processo=processo)
        bus.publish(EventTopic.ACESSORIOS_ESTADO, _estado_e65(ligado=True))
        fila = bus.subscribe(EventTopic.ACESSORIOS_GESTO)
        ouvinte = asyncio.create_task(sup._ouvir_o_parar(fila))
        irmao = []
        asyncio.get_running_loop().call_later(0.3, lambda: irmao.append(time.monotonic()))
        pedido_em = time.monotonic()
        bus.publish(EventTopic.ACESSORIOS_GESTO, {"uniq": P1_E65, "gesto": "para", "valor": 1})
        limite = pedido_em + FOLGA_CONTRA_O_TRAVAMENTO_E65_S
        while not (marca.exists() and marca.read_text()) and time.monotonic() < limite:
            await asyncio.sleep(0.01)
        ouvinte.cancel()
        chegou = marca.exists() and bool(marca.read_text())
        if processo.returncode is None:
            processo.kill()
        await processo.wait()
        return pedido_em, irmao, chegou

    pedido_em, irmao, chegou = asyncio.run(corrida())
    assert sigterms, "D-2112-O-PARAR-CURTO-SE-PROVA-PELA-ESPERA: o supervisor não mandou o SIGTERM"
    espera = sigterms[0] - pedido_em
    assert espera >= 0.3, (
        f"D-2112-O-PARAR-CURTO-SE-PROVA-PELA-ESPERA: o SIGTERM saiu {espera:.3f} s depois do para, antes do prazo")
    assert irmao
    atraso = sigterms[0] - irmao[0]
    assert atraso <= 0.3, (
        f"D-2112-O-PARAR-CURTO-SE-PROVA-PELA-ESPERA: o SIGTERM saiu {atraso:.3f} s depois de um relógio de 0,3 s "
        "armado junto no mesmo laço")
    assert chegou


def test_o_para_com_ligado_false_a_tempo_deixa_a_modificacao_viva(curto_e65):
    async def corrida():
        bus = EventBus()
        sup = _supervisor_e65(bus, curto_e65)
        processo, _marca = await _filho_e65(curto_e65)
        sup._vigiadas["exemplos"] = _Vigiada("exemplos", processo=processo)
        bus.publish(EventTopic.ACESSORIOS_ESTADO, _estado_e65(ligado=True))
        conferencia = asyncio.create_task(sup.conferir_o_parar())
        await asyncio.sleep(0.1)
        bus.publish(EventTopic.ACESSORIOS_ESTADO, _estado_e65(ligado=False))
        encerrou = await conferencia
        viva = processo.returncode is None
        processo.kill()
        await processo.wait()
        return encerrou, viva

    encerrou, viva = asyncio.run(corrida())
    assert not encerrou and viva


def test_o_para_de_quem_ja_estava_desligada_nao_mata_ninguem(curto_e65):
    async def corrida():
        bus = EventBus()
        sup = _supervisor_e65(bus, curto_e65)
        bus.publish(EventTopic.ACESSORIOS_ESTADO, _estado_e65(ligado=False))
        return await sup.conferir_o_parar()

    assert asyncio.run(corrida()) is False


def test_o_sinal_do_filho_e_o_sigterm(curto_e65):
    async def corrida():
        processo, marca = await _filho_e65(curto_e65)
        os.killpg(processo.pid, signal.SIGTERM)
        await processo.wait()
        return marca.exists()

    assert asyncio.run(corrida())


def _permissao_por_metodo(arquivo, titulo, coluna):
    texto = (Path(__file__).resolve().parents[2] / arquivo).read_text(encoding="utf-8")
    secao = texto.split(f"\n## {titulo}\n", 1)[1].split("\n## ", 1)[0]
    achados = {}
    for linha in secao.splitlines():
        celulas = [c.strip() for c in re.split(r"(?<!\\)\|", linha)[1:]]
        metodo = re.fullmatch(r"`([a-z_]+\.[a-z_]+)`", celulas[coluna]) if celulas[2:] else None
        if metodo:
            achados[metodo.group(1)] = celulas[2]
    return achados


def _metodos_da_tabela_do_contrato():
    return set(_permissao_por_metodo("docs/protocol/porta-das-modificacoes.md", "Os métodos", 0))


def _frases_do_despacho(metodos, tmp):
    async def escritor(metodo, pedido):
        return {"status": "ok"}

    async def corrida():
        porta = Porta(tmp / "m.sock", EventBus(), escritor=escritor,
                      o_jogo_escreve=lambda uniq, canal: False, uniq_do_posto=lambda: None)
        frases = {}
        for metodo in sorted(metodos):
            cru = json.dumps({"jsonrpc": "2.0", "id": 1, "method": metodo,
                              "params": {}}).encode("utf-8")
            par = []
            for sessao in (_Credencial("ext", os.getpid(), frozenset()), None):
                resposta = await asyncio.wait_for(
                    porta._despachar(_Conexao(sessao=sessao), None, cru, None), 5)
                par.append(json.loads(resposta).get("error", {}).get("message", ""))
            frases[metodo] = (par[0], par[1])
        return frases

    return asyncio.run(corrida())


def test_a_lista_fechada_e_o_que_o_despacho_atende(tmp_path):
    inventado = "metodo.inventado"
    frases = _frases_do_despacho({*METODOS_DA_PORTA, inventado}, tmp_path)
    nao_atendidos = {m for m, (com, sem) in frases.items()
                     if com == f"método desconhecido: {m}"
                     and sem == "a primeira palavra é mod.ola"}
    assert nao_atendidos == {inventado}
    assert all(frases[m][0] == f"método desconhecido: {m}" for m in ("mod.ola", "aparelho.abrir"))
    assert len(METODOS_DA_PORTA) >= 32


def test_a_tabela_do_contrato_e_a_lista_fechada():
    assert _metodos_da_tabela_do_contrato() == set(METODOS_DA_PORTA)


def test_o_kit_fala_a_mesma_porta_que_o_nucleo():
    from hefesto_dualsense4unix.mods import API_DAS_MODIFICACOES

    assert kit.API_DA_PORTA == API_DAS_MODIFICACOES


def test_o_guia_cobre_o_contrato_e_a_extensao_nova_aponta_para_ele(tmp_path):
    raiz = Path(__file__).resolve().parents[2]
    guia = (raiz / "docs/usage/criar-extensao.md").read_text(encoding="utf-8")
    faltam = sorted(m for m in METODOS_DA_PORTA if f"`{m}`" not in guia)
    faltam += sorted(n for n in kit.__all__ if f"`{n}`" not in guia)
    faltam += sorted(str(c.name) for c in cmd_mod.app.registered_commands
                     if f"mod {c.name}" not in guia)
    assert not faltam
    no_guia = _permissao_por_metodo("docs/usage/criar-extensao.md", "A porta numa tela", 1)
    no_contrato = _permissao_por_metodo("docs/protocol/porta-das-modificacoes.md", "Os métodos", 0)
    assert no_guia == no_contrato
    for endereco, arquivo in ((cmd_mod.GUIA_DA_EXTENSAO, "docs/usage/criar-extensao.md"),
                              (cmd_mod.CONTRATO_DA_PORTA,
                               "docs/protocol/porta-das-modificacoes.md")):
        assert endereco == f"https://github.com/{REPO_DO_PRODUTO}/blob/main/{arquivo}"
        assert (raiz / arquivo).is_file()
    for tipo in cmd_mod.ARQUIVOS_DO_MOLDE:
        pasta = tmp_path / tipo
        feito = _rodar("novo", f"guia-{tipo}", "--em", str(pasta), "--tipo", tipo)
        assert feito.exit_code == 0, feito.output
        assert cmd_mod.GUIA_DA_EXTENSAO in "".join(feito.output.split())
        leia_me = (pasta / "README.md").read_text(encoding="utf-8")
        assert cmd_mod.GUIA_DA_EXTENSAO in leia_me and cmd_mod.CONTRATO_DA_PORTA in leia_me
        assert "{{" not in leia_me


PREFIXO_DA_PONTE = "/home/x/.steam/steam/steamapps/compatdata/9912345"


def _registro_da_ponte(numero, corpo, fim=None):
    linha = f"HP1|{numero}|{numero * 33}|{corpo}|{numero if fim is None else fim}\n"
    return linha.encode("ascii").ljust(leitor.TAMANHO_DO_REGISTRO, b" ")


def _escrever_na_caixa(caixa, dados):
    with caixa.open("r+b" if caixa.exists() else "wb") as arquivo:
        arquivo.seek(0)
        arquivo.write(dados)


def test_a_caixa_mora_no_temp_do_prefixo_do_jogo():
    caminho = leitor.caminho_da_caixa({"STEAM_COMPAT_DATA_PATH": PREFIXO_DA_PONTE, "SteamAppId": "9912345"})
    assert caminho == Path(PREFIXO_DA_PONTE, "pfx/drive_c/users/steamuser/AppData/Local/Temp",
                           "hefesto-ponte-9912345.txt")
    assert leitor.caminho_da_caixa({"SteamAppId": "9912345"}) is None
    assert leitor.caminho_da_caixa({"STEAM_COMPAT_DATA_PATH": PREFIXO_DA_PONTE, "SteamAppId": "0"}) is None


@pytest.mark.parametrize(("bruto", "esperado"), [
    (b"HP1|7|231|arco_carga=0.75;escudo=1|7\n", (7, {"arco_carga": 0.75, "escudo": 1.0})),
    (b"HP1|8|264||8   ", (8, {})),
    (b"HP1|7|231|arco_carga=0.75|6\n", None),
    (b"HP1|7|231|arco_carga=0.75", None),
    (b"HP2|7|231|arco_carga=0.75|7\n", None),
    (b"HP1|7|231|Arco=0.75|7\n", None),
    (b"HP1|7|231|arco=nan|7\n", None),
    (b"HP1|7|231|arco=inf|7\n", None),
    (b"HP1|7|231|arco=1;arco=2|7\n", None),
    (b"HP1|7|231|arco|7\n", None),
    (b"HP1|7|231|arco=1,5|7\n", None),
    ("HP1|7|231|açaí=1|7\n".encode(), None),
], ids=["dois-valores", "vazio", "escrita-pela-metade", "sem-fim", "formato-outro",
        "nome-torto", "nan", "infinito", "nome-repetido", "sem-igual", "virgula", "acento"])
def test_o_registro_so_vale_inteiro_e_na_forma(bruto, esperado):
    assert leitor.ler_registro_da_ponte(bruto) == esperado


def test_o_registro_recusa_mais_valores_que_a_receita_aceita():
    corpo = ";".join(f"v{n}=1" for n in range(leitor.ENTRADAS_POR_RECEITA + 1))
    assert leitor.ler_registro_da_ponte(_registro_da_ponte(1, corpo)) is None
    corpo = ";".join(f"v{n}=1" for n in range(leitor.ENTRADAS_POR_RECEITA))
    assert leitor.ler_registro_da_ponte(_registro_da_ponte(1, corpo)) is not None


def test_a_escrita_pela_metade_deixa_o_registro_de_antes(tmp_path):
    arquivo, relogio = tmp_path / "caixa.txt", _RelogioE34()
    caixa = leitor.CaixaPostal(arquivo, relogio=relogio)
    _escrever_na_caixa(arquivo, _registro_da_ponte(1, "arco_carga=0.2"))
    assert caixa.ler() == {"arco_carga": 0.2}
    _escrever_na_caixa(arquivo, _registro_da_ponte(2, "arco_carga=0.9", fim=1))
    relogio.agora += 0.1
    assert caixa.ler() == {"arco_carga": 0.2}
    _escrever_na_caixa(arquivo, _registro_da_ponte(2, "arco_carga=0.9"))
    assert caixa.ler() == {"arco_carga": 0.9}


def test_a_caixa_parada_cala_no_prazo_e_volta_com_o_numero_novo(tmp_path):
    arquivo, relogio = tmp_path / "caixa.txt", _RelogioE34()
    caixa = leitor.CaixaPostal(arquivo, relogio=relogio)
    _escrever_na_caixa(arquivo, _registro_da_ponte(5, "escudo=1"))
    assert caixa.ler() == {"escudo": 1.0}
    relogio.agora += leitor.PONTE_CALADA_S - 0.01
    assert caixa.ler() == {"escudo": 1.0}
    relogio.agora += 0.02
    assert caixa.ler() == {}
    _escrever_na_caixa(arquivo, _registro_da_ponte(1, "escudo=0"))
    assert caixa.ler() == {"escudo": 0.0}


def test_o_registro_que_ja_estava_na_caixa_antes_do_jogo_nao_vale(tmp_path):
    arquivo, relogio = tmp_path / "caixa.txt", _RelogioE34()
    _escrever_na_caixa(arquivo, _registro_da_ponte(9, "arco_carga=1"))
    caixa = leitor.CaixaPostal(arquivo, relogio=relogio)
    assert caixa.ler() == {}
    _escrever_na_caixa(arquivo, _registro_da_ponte(1, "arco_carga=0"))
    assert caixa.ler() == {"arco_carga": 0.0}


def test_sem_arquivo_a_caixa_responde_vazio(tmp_path):
    assert leitor.CaixaPostal(tmp_path / "nao-existe.txt").ler() == {}


def test_a_linha_de_ponte_nao_leva_cadeia_e_a_de_memoria_segue_igual():
    ponte, memoria = leitor.entradas_da_receita([
        {"nome": "arco", "ponte": "arco_carga", "hz": 30},
        {"nome": "vida", "modulo": "Jogo-Win64-Shipping.exe", "cadeia_de_ponteiros": [16, 8],
         "tipo": "f32"},
    ])
    assert (ponte.ponte, ponte.cadeia, ponte.hz) == ("arco_carga", (), 30.0)
    assert (memoria.ponte, memoria.cadeia) == ("", (16, 8))


@pytest.mark.parametrize(("linha", "frase"), [
    ({"nome": "arco", "ponte": "Arco"}, "A ponte «Arco» não serve"),
    ({"nome": "Arco", "ponte": "arco"}, "O nome «Arco» não serve"),
    ({"nome": "arco", "ponte": "arco", "cadeia_de_ponteiros": [1]}, "não as duas"),
    ({"nome": "arco", "ponte": "arco", "modulo": "Jogo.exe"}, "não as duas"),
    ({"nome": "arco", "ponte": "arco", "hz": 31}, "mais de 30 leituras"),
    ({"ponte": "arco"}, "não tem a forma declarada"),
], ids=["ponte-torta", "nome-torto", "com-cadeia", "com-modulo", "hz-demais", "sem-nome"])
def test_a_linha_de_ponte_torta_recusa_com_a_frase(linha, frase):
    with pytest.raises(leitor.LeituraRecusadaError) as recusa:
        leitor.entradas_da_receita([linha])
    assert frase in recusa.value.frase


def test_o_leitor_entrega_a_ponte_pelo_nome_da_receita_sem_tocar_no_processo(tmp_path, monkeypatch):
    def proibido(*_):
        raise AssertionError("a linha de ponte não lê a memória do jogo")

    monkeypatch.setattr(leitor, "ler_bytes", proibido)
    arquivo, relogio = tmp_path / "caixa.txt", _RelogioE34()
    entradas = leitor.entradas_da_receita([{"nome": "arco", "ponte": "arco_carga"},
                                           {"nome": "rot", "ponte": "rot_perto"}])
    lendo = leitor.Leitor(4242, entradas, chave_ligada=True, relogio=relogio,
                          caixa=leitor.CaixaPostal(arquivo, relogio=relogio))
    _escrever_na_caixa(arquivo, _registro_da_ponte(3, "arco_carga=0.5;escudo=1"))
    assert lendo.ler() == {"arco": 0.5, "rot": None, "t": relogio.agora}


def test_sem_caixa_a_linha_de_ponte_sai_nula():
    entradas = leitor.entradas_da_receita([{"nome": "arco", "ponte": "arco_carga"}])
    lendo = leitor.Leitor(4242, entradas, chave_ligada=True, relogio=_RelogioE34())
    assert lendo.ler()["arco"] is None


def test_a_chave_desligada_recusa_a_ponte_como_recusa_a_memoria(tmp_path):
    entradas = leitor.entradas_da_receita([{"nome": "arco", "ponte": "arco_carga"}])
    with pytest.raises(leitor.LeituraRecusadaError, match="desligada"):
        leitor.Leitor(4242, entradas, chave_ligada=False,
                      caixa=leitor.CaixaPostal(tmp_path / "caixa.txt"))


BASE_DO_JOGO = 0x140000000
HEAP_DO_JOGO = 0x7F0000000000
MUNDO_DO_JOGO = 0x5A5A5A5A50


def _memoria_de_mentira(monkeypatch, tamanho_da_imagem, cabeca_pe=b"PE\0\0"):
    cabeca = bytearray(0x400)
    cabeca[:2] = b"MZ"
    struct.pack_into("<I", cabeca, 0x3C, 0x80)
    cabeca[0x80:0x84] = cabeca_pe
    struct.pack_into("<I", cabeca, 0x80 + 0x50, tamanho_da_imagem)
    ponteiro = struct.pack("<Q", MUNDO_DO_JOGO).ljust(0x1000, b"\0")
    regioes = {BASE_DO_JOGO: bytes(cabeca), BASE_DO_JOGO + 0x3000: ponteiro, HEAP_DO_JOGO: ponteiro}

    def ler(_pid, endereco, tamanho):
        for inicio, dados in regioes.items():
            if inicio <= endereco and endereco + tamanho <= inicio + len(dados):
                return dados[endereco - inicio:endereco - inicio + tamanho]
        raise leitor.LeituraRecusadaError("O endereço declarado está fora da memória do jogo.")

    monkeypatch.setattr(leitor, "ler_bytes", ler)
    monkeypatch.setattr(leitor, "base_do_modulo", lambda _pid, _modulo: BASE_DO_JOGO)
    monkeypatch.setattr(leitor, "_regioes_gravaveis", lambda _pid: [
        (BASE_DO_JOGO + 0x3000, BASE_DO_JOGO + 0x4000), (HEAP_DO_JOGO, HEAP_DO_JOGO + 0x1000)])


def test_a_varredura_no_modulo_so_olha_a_imagem_do_executavel(monkeypatch):
    _memoria_de_mentira(monkeypatch, 0x5000)
    tudo = leitor.Varredura(1, "u64", chave_ligada=True, valor=MUNDO_DO_JOGO)
    assert tudo.contagem == 2
    no_jogo = leitor.Varredura(1, "u64", chave_ligada=True, valor=MUNDO_DO_JOGO,
                               modulo="Jogo-Win64-Shipping.exe")
    assert no_jogo.contagem == 1 and no_jogo.endereco() == BASE_DO_JOGO + 0x3000
    assert leitor.faixa_do_modulo(1, "Jogo-Win64-Shipping.exe") == (
        BASE_DO_JOGO, BASE_DO_JOGO + 0x5000)


def test_a_imagem_curta_deixa_a_variavel_de_fora(monkeypatch):
    _memoria_de_mentira(monkeypatch, 0x3000)
    curta = leitor.Varredura(1, "u64", chave_ligada=True, valor=MUNDO_DO_JOGO,
                             modulo="Jogo-Win64-Shipping.exe")
    assert curta.contagem == 0


def test_o_modulo_sem_cabecalho_de_executavel_recusa(monkeypatch):
    _memoria_de_mentira(monkeypatch, 0x5000, cabeca_pe=b"XX\0\0")
    with pytest.raises(leitor.LeituraRecusadaError, match="cabeçalho de um executável"):
        leitor.Varredura(1, "u64", chave_ligada=True, valor=MUNDO_DO_JOGO,
                         modulo="Jogo-Win64-Shipping.exe")


@pytest.mark.parametrize("modulo", ["../Jogo.exe", "Jogo Win64.exe", "a" * 121])
def test_o_modulo_fora_da_forma_de_arquivo_recusa(modulo):
    with pytest.raises(leitor.LeituraRecusadaError, match="forma de um arquivo"):
        leitor.Varredura(1, "u64", chave_ligada=True, valor=1, modulo=modulo)


class EscritorDaPonte:
    def __init__(self, caminho):
        caminho.parent.mkdir(parents=True, exist_ok=True)
        self.arquivo = caminho.open("w+b")
        self.numero = 0

    def escrever(self, valores, agora_ms):
        corpo = ";".join(
            f"{nome}={valores[nome]}" if isinstance(valores[nome], int)
            else f"{nome}={valores[nome]:.6g}" for nome in sorted(valores)[:64])
        self.numero += 1
        linha = f"HP1|{self.numero}|{agora_ms}|{corpo}|{self.numero}\n".encode("ascii")
        self.arquivo.seek(0)
        self.arquivo.write(linha.ljust(leitor.TAMANHO_DO_REGISTRO, b" "))
        self.arquivo.flush()

    def fechar(self):
        self.arquivo.close()


JOGO_DA_PONTE = "steam_app_9912345"


def _servico_da_ponte(tmp_path, caixa, *, ligada=True):
    chaves = leitor.ChavesDaMemoria(tmp_path / "chaves.json")
    chaves.gravar(JOGO_DA_PONTE, ligada)
    return leitor.ServicoDoLeitor(4242, JOGO_DA_PONTE, chaves, caixa=caixa)


def test_o_servico_le_a_caixa_que_o_escritor_da_ponte_escreve(tmp_path, monkeypatch):
    def proibido(*_):
        raise AssertionError("a linha de ponte não lê a memória do jogo")

    monkeypatch.setattr(leitor, "ler_bytes", proibido)
    monkeypatch.setattr(leitor, "processo_do_jogo", lambda raiz, _modulo="": raiz)
    caminho = leitor.caminho_da_caixa({"STEAM_COMPAT_DATA_PATH": str(tmp_path / "compat"),
                                       "SteamAppId": "9912345"})
    assert caminho is not None
    da_sessao_de_antes = EscritorDaPonte(caminho)
    for passo in range(3):
        da_sessao_de_antes.escrever({"arco_carga": 0.9, "ponte_viva": 1}, passo * 250)
    da_sessao_de_antes.fechar()
    relogio = _RelogioE34()
    monkeypatch.setitem(leitor.Leitor.__init__.__kwdefaults__, "relogio", relogio)
    servico = _servico_da_ponte(tmp_path, leitor.CaixaPostal(caminho, relogio=relogio))
    pedido = {"verbo": "ler", "entradas": [{"nome": "arco", "ponte": "arco_carga", "hz": 30},
                                           {"nome": "viva", "ponte": "ponte_viva"}]}

    def ler():
        relogio.agora += 0.04
        return servico.atender(pedido)["valores"]

    assert ler() == {"arco": None, "viva": None, "t": relogio.agora}
    escritor = EscritorDaPonte(caminho)
    assert ler()["arco"] is None
    escritor.escrever({"arco_carga": 1 / 3, "escudo": 1, "ponte_viva": 1}, 0)
    valores = ler()
    assert (valores["arco"], valores["viva"]) == (0.333333, 1.0)
    relogio.agora += leitor.PONTE_CALADA_S
    assert ler()["viva"] is None
    escritor.escrever({"arco_carga": 0.5, "ponte_viva": 1}, 2000)
    assert ler()["arco"] == 0.5
    escritor.fechar()


def test_a_caixa_so_se_le_com_a_chave_memoria_ligada(tmp_path, monkeypatch):
    monkeypatch.setattr(leitor, "processo_do_jogo", lambda raiz, _modulo="": raiz)

    class Caixa:
        lidas = 0

        def ler(self):
            self.lidas += 1
            return {"arco_carga": 0.5}

    caixa = Caixa()
    pedido = {"verbo": "ler", "entradas": [{"nome": "arco", "ponte": "arco_carga"}]}
    desligada = _servico_da_ponte(tmp_path, caixa, ligada=False)
    assert "desligada" in desligada.atender(pedido)["recusa"]
    assert caixa.lidas == 0
    ligada = _servico_da_ponte(tmp_path, caixa)
    assert ligada.atender(pedido)["valores"]["arco"] == 0.5
    ligada.chaves.gravar(JOGO_DA_PONTE, False)
    assert "desligada" in ligada.atender(pedido)["recusa"]
    assert caixa.lidas == 1


class _JogoAbriuDiretoError(Exception):
    pass


def _ambiente_do_pai(tmp_path):
    pasta = tmp_path / "common" / "Jogo"
    pasta.mkdir(parents=True)
    return {"SteamAppId": "9912345", "STEAM_COMPAT_INSTALL_PATH": str(pasta),
            "STEAM_COMPAT_DATA_PATH": str(tmp_path / "compat"),
            "XDG_CONFIG_HOME": str(tmp_path / "config"), "XDG_RUNTIME_DIR": str(tmp_path)}


def _pai_de_mentira(monkeypatch, no_fork):
    servicos = []

    def execvp(*_):
        raise _JogoAbriuDiretoError

    def fork():
        no_fork()
        return 4242

    def atender(_filho, servico, _caminho):
        servicos.append(servico)
        return 0

    monkeypatch.setattr(leitor.os, "execvp", execvp)
    monkeypatch.setattr(leitor.os, "fork", fork)
    monkeypatch.setattr(leitor.signal, "signal", lambda *_: None)
    monkeypatch.setattr(leitor, "_atender_enquanto_vive", atender)
    return servicos


def test_o_registro_que_o_jogo_escreve_ao_abrir_nao_passa_por_registro_de_antes(
        tmp_path, monkeypatch):
    env = _ambiente_do_pai(tmp_path)
    leitor.ChavesDaMemoria(leitor.arquivo_das_chaves(env)).gravar(JOGO_DA_PONTE, True)
    caminho = leitor.caminho_da_caixa(env)
    assert caminho is not None
    de_antes = EscritorDaPonte(caminho)
    for passo in range(9):
        de_antes.escrever({"arco_carga": 0.9}, passo)
    de_antes.fechar()
    escritor = EscritorDaPonte(caminho)
    servicos = _pai_de_mentira(
        monkeypatch, lambda: escritor.escrever({"arco_carga": 0.25, "ponte_viva": 1}, 0))
    assert leitor._ser_pai(["jogo"], env) == 0
    escritor.fechar()
    assert servicos[0].caixa.ler() == {"arco_carga": 0.25, "ponte_viva": 1.0}


@pytest.mark.parametrize("situacao", ["chave-desligada", "anticheat-sem-aviso"])
def test_sem_a_chave_liberada_o_jogo_abre_direto_e_a_caixa_nem_se_abre(
        tmp_path, monkeypatch, situacao):
    env = _ambiente_do_pai(tmp_path)
    leitor.ChavesDaMemoria(leitor.arquivo_das_chaves(env)).gravar(
        JOGO_DA_PONTE, situacao == "anticheat-sem-aviso")
    if situacao == "anticheat-sem-aviso":
        (Path(env["STEAM_COMPAT_INSTALL_PATH"]) / "EasyAntiCheat").mkdir()
    abertas = []
    monkeypatch.setattr(leitor, "CaixaPostal", lambda caminho, **_: abertas.append(caminho))
    servicos = _pai_de_mentira(monkeypatch, lambda: None)
    with pytest.raises(_JogoAbriuDiretoError):
        leitor._ser_pai(["jogo"], env)
    assert (abertas, servicos) == ([], [])


def test_a_porta_aceita_a_linha_de_ponte_no_mesmo_teto_da_memoria():
    ponte = [{"nome": f"v{n}", "ponte": f"v{n}"} for n in range(leitor.ENTRADAS_POR_RECEITA)]
    assert porta_mod._pedido_da_memoria({"memoria": {"entradas": ponte}})["entradas"] == ponte
    demais = [*ponte, {"nome": "vida", "modulo": "Jogo.exe", "cadeia_de_ponteiros": [8],
                       "tipo": "f32"}]
    with pytest.raises(porta_mod.RecusaError, match="de 1 a 64"):
        porta_mod._pedido_da_memoria({"memoria": {"entradas": demais}})


def test_a_porta_leva_o_modulo_da_varredura_ao_leitor(monkeypatch, tmp_path):
    _memoria_de_mentira(monkeypatch, 0x5000)
    monkeypatch.setattr(leitor, "processo_do_jogo", lambda raiz, _modulo="": raiz)
    servico = _servico_da_ponte(tmp_path, None)

    class Fio:
        def __init__(self, leitura):
            self.leitura = leitura

        def write(self, dados):
            resposta = servico.atender(json.loads(dados))
            self.leitura.feed_data(json.dumps(resposta).encode("utf-8") + b"\n")

        async def drain(self):
            return None

        def close(self):
            return None

    async def abrir(_caminho):
        leitura = asyncio.StreamReader()
        return leitura, Fio(leitura)

    monkeypatch.setattr(porta_mod.asyncio, "open_unix_connection", abrir)
    sessao = SimpleNamespace(permissoes=frozenset({f"ler:{leitor.TOPICO_DA_MEMORIA}"}))
    pedido = {"tipo": "u64", "valor": MUNDO_DO_JOGO}

    def varrer(params):
        return asyncio.run(Porta._varrer(Porta.__new__(Porta), sessao, "memoria.varrer", params))

    assert varrer(pedido)["contagem"] == 2
    assert varrer({**pedido, "modulo": "Jogo-Win64-Shipping.exe"})["contagem"] == 1


def test_a_varredura_no_modulo_olha_o_processo_que_carrega_o_modulo(tmp_path, monkeypatch):
    _memoria_de_mentira(monkeypatch, 0x5000)
    lidos = []
    regioes = leitor._regioes_gravaveis

    def gravaveis(pid):
        lidos.append(pid)
        return regioes(pid)

    def base(pid, modulo):
        if pid != 200:
            raise leitor.LeituraRecusadaError(f"O módulo «{modulo}» não está carregado no jogo.")
        return BASE_DO_JOGO

    monkeypatch.setattr(leitor, "_regioes_gravaveis", gravaveis)
    monkeypatch.setattr(leitor, "base_do_modulo", base)
    monkeypatch.setattr(leitor, "descendentes", lambda _raiz: [100, 200])
    monkeypatch.setattr(leitor, "_memoria_residente", lambda pid: 9_000_000 if pid == 100 else 1)
    servico = _servico_da_ponte(tmp_path, None)
    pedido = {"verbo": "varrer", "tipo": "u64", "valor": MUNDO_DO_JOGO}
    assert servico.atender({**pedido, "modulo": "Jogo-Win64-Shipping.exe"})["contagem"] == 1
    assert servico.atender(pedido)["contagem"] == 2
    assert lidos == [200, 100]


def test_a_caixa_que_nao_e_arquivo_nao_segura_o_jogo(tmp_path):
    caminho = tmp_path / "hefesto-ponte-9912345.txt"
    os.mkfifo(caminho)
    feitas = []
    abrindo = threading.Thread(
        target=lambda: feitas.append(leitor.CaixaPostal(caminho).ler()), daemon=True)
    abrindo.start()
    abrindo.join(2.0)
    presa = abrindo.is_alive()
    if presa:
        os.close(os.open(caminho, os.O_WRONLY | os.O_NONBLOCK))
        abrindo.join(2.0)
    assert (presa, feitas) == (False, [{}])


RECEITA_E63 = "D-2012-IMPORTAR-A-RECEITA-NAO-MUDA-O-AJUSTE"
LIMPA_E63 = "D-2012-A-JANELA-DO-IMERSAO-LIMPA-NA-DIRECAO-A"
AJUSTE_E63 = {"id": "receita", "rotulo": "Ajuste", "tipo": "escolha", "grupo": "Sentir",
              "escolhas": ["Automático", "Sua receita"], "padrao": "Automático"}
IMPORTADA_E63 = {"id": "receita_importada", "rotulo": "Receita", "tipo": "importar",
                 "formato": "json", "grupo": "Sentir", "em_uso_com": {"receita": "Sua receita"}}


@pytest.fixture
def janela_da_receita(lar, ctx, tmp_path, monkeypatch):
    a07 = _a07()
    a07._MEXIDA.limpar()
    monkeypatch.setattr(a07, "_AGORA", a07._Agora())
    monkeypatch.setattr(a07, "_VIVA", a07._Viva())
    _instalar(ctx, _fonte(tmp_path, opcoes=[AJUSTE_E63, IMPORTADA_E63]))
    yield a07
    a07._MEXIDA.limpar()


class _PonteDaReceita(_PonteE4):
    def __init__(self, arquivo):
        super().__init__({"ligado": True})
        self.arquivo = arquivo

    def escolher_arquivo(self, *_, **__):
        return str(self.arquivo)


def _linha_da_receita(html):
    achado = re.search(r'<span class="ext-arq">.*?</span></span>|<span class="ext-arq">.*?</button>'
                       r'</span>', html, re.S)
    return achado.group(0) if achado else ""


COMUM_E64 = {"id": "leitura", "rotulo": "Leitura", "tipo": "importar", "formato": "arquivo"}


def test_o_arquivo_comum_entra_como_veio_pela_janela_e_o_vazio_e_o_grande_recusam(
        lar, ctx, tmp_path, monkeypatch):
    from typing import get_args

    a07 = _a07()
    a07._MEXIDA.limpar()
    monkeypatch.setattr(a07, "_AGORA", a07._Agora())
    monkeypatch.setattr(a07, "_VIVA", a07._Viva())
    _instalar(ctx, _fonte(tmp_path, opcoes=[COMUM_E64]))
    from hefesto_dualsense4unix.mods.manifesto import Opcao

    formatos = {f for parte in get_args(Opcao.model_fields["formato"].annotation)
                for f in get_args(parte)}
    for tabela in (importados.TAMANHO_POR_FORMATO, a07.TITULO_DO_IMPORTAR, a07.FILTRO_DO_IMPORTAR):
        assert formatos | {"css"} == set(tabela), tabela
    tema.conferir_o_bloco_e_as_opcoes(None, [Opcao.model_validate(COMUM_E64)], ["processo"])
    with pytest.raises(ValueError, match="só uma extensão de tema importa"):
        tema.conferir_o_bloco_e_as_opcoes(
            None, [Opcao.model_validate({**COMUM_E64, "formato": "logo"})], ["processo"])
    bruto = bytes(range(256)) * 2
    arquivo = tmp_path / "Figura de Mentira.bin"
    arquivo.write_bytes(bruto)
    ponte = _PonteDaReceita(arquivo)
    a07.configurar_modificacao(ctx, {"v": "toque"}, ponte)
    a07.importar_na_modificacao(ctx, {"v": "toque:leitura"}, ponte)
    manifesto = instalador.manifesto_instalado("toque", lugares=lar)
    assert opcoes.ler(manifesto, lar)["leitura"] == "Figura de Mentira.bin"
    copia = importados.caminho("toque", "leitura", lar)
    assert copia.read_bytes() == bruto
    for dados, trecho in ((b"", "vazio"), (b"x" * (importados.TAMANHO_DO_ARQUIVO + 1), "64 KB")):
        arquivo.write_bytes(dados)
        with pytest.raises(InstalacaoRecusadaError, match=trecho):
            importados.importar(manifesto, "leitura", arquivo, lar)
        assert copia.read_bytes() == bruto
    a07._MEXIDA.limpar()


def test_importar_nao_muda_o_ajuste_e_a_linha_diz_fora_de_uso_ate_sua_receita(
        janela_da_receita, ctx, lar, tmp_path):
    a07 = janela_da_receita
    arquivo = tmp_path / "receita-de-mentira.json"
    arquivo.write_text('{"efeitos": []}', encoding="utf-8")
    ponte = _PonteDaReceita(arquivo)
    a07.configurar_modificacao(ctx, {"v": "toque"}, ponte)
    a07.importar_na_modificacao(ctx, {"v": "toque:receita_importada"}, ponte)
    guardados = opcoes.ler(instalador.manifesto_instalado("toque", lugares=lar), lar)
    assert guardados["receita"] == "Automático", (RECEITA_E63, "importar trocou o Ajuste")
    assert guardados["receita_importada"] == "receita-de-mentira.json"
    linha = _sem_tags(_linha_da_receita(a07._MEXIDA.html_mod))
    assert linha == f"receita-de-mentira.json {exp.ROTULO_DE_FORA_DE_USO}", (RECEITA_E63, linha)
    carga = a07.guardar_opcao_da_modificacao(
        ctx, {"v": "toque:receita", "valor": "Sua receita", "evento": "change"}, ponte)
    em_uso = _sem_tags(_linha_da_receita(exp.janela_pintada(carga["blocos"])))
    assert em_uso == "receita-de-mentira.json", (RECEITA_E63, "em uso, o selo ficou", em_uso)


def test_o_manifesto_confere_o_em_uso_com():
    certo = Manifesto.model_validate(_manifesto_e4(opcoes=[AJUSTE_E63, IMPORTADA_E63]))
    importada = certo.opcoes[1]
    assert importada.fora_de_uso({"receita": "Automático"}), RECEITA_E63
    assert not importada.fora_de_uso({"receita": "Sua receita"})
    assert not certo.opcoes[0].fora_de_uso({})
    for torta, frase in (
            ({**IMPORTADA_E63, "em_uso_com": {"receita": "Outra"}}, "não é escolha nem ligado"),
            ({**IMPORTADA_E63, "em_uso_com": {"nada": "Sua receita"}}, "não é escolha nem ligado"),
            ({**IMPORTADA_E63, "em_uso_com": {"receita": "Sua receita", "x": "y"}}, "um par só"),
            ({**AJUSTE_E63, "id": "outra", "em_uso_com": {"receita": "Sua receita"}},
             "é do importar")):
        with pytest.raises(ValidationError, match=re.escape(frase)):
            Manifesto.model_validate(_manifesto_e4(opcoes=[AJUSTE_E63, torta]))


def test_a_linha_do_jogo_tem_ajuste_e_estilo_a_esquerda_e_a_receita_a_direita():
    sentir = [exp.OpcaoDaJanela("m", f"c{n}", r, "ligado", True, grupo="Sentir", cartao=cartao,
                                canal=c)
              for n, (cartao, r, c) in enumerate((("Sente", "Motores", "vibracao"),
                                                  ("Sente", "Gatilhos", "gatilho"),
                                                  ("Escuta", "Som do jogo", "som"),
                                                  ("Escuta", "Microfone", "microfone")))]
    jogo = [exp.OpcaoDaJanela("m", "receita", "Ajuste", "escolha", "Automático",
                              ("Automático", "Sua receita"), "Sentir", cartao="Este jogo"),
            exp.OpcaoDaJanela("m", "receita_importada", "Receita", "importar", "r.json",
                              grupo="Sentir", cartao="Este jogo", fora_de_uso=True),
            exp.OpcaoDaJanela("m", "estilo", "Estilo", "escolha", "Terror", ("Terror",), "Sentir",
                              cartao="Este jogo")]
    html = exp.modificacao_miolo_html("M", [*jogo, *sentir], mod="m", abas=("Sentir",),
                                      acoes=(exp.AcaoDaJanela("ver", "Ver", "Sentir", "ligar",
                                                              "Escuta"),))
    linha = re.search(r'<div class="mk-jogo">(.*?)</div><section', html, re.S)
    assert linha
    ordem = re.findall(r'id="mod-op-([a-z_]+)"', linha.group(1))
    assert ordem == ["receita", "estilo", "receita_importada"], (LIMPA_E63, ordem)
    assert '<span class="mk-dir">' in linha.group(1) and "Este jogo" not in linha.group(1), LIMPA_E63
    assert exp.ROTULO_DE_FORA_DE_USO in linha.group(1)
    regra = exp.CSS.split("#mod-janela .mk-jogo {", 1)[1].split("}", 1)[0]
    assert "flex-wrap:nowrap" in regra, (LIMPA_E63, "a linha do jogo quebra")



SENTIR_E64 = "D-2012-A-JANELA-DO-IMERSAO-LIMPA-NA-DIRECAO-A"
SENTE_E64 = (("c_fina", "Vibração fina", "haptica"), ("c_motor", "Motores", "vibracao"),
             ("c_luz", "Barra de luz", "luz"), ("c_leds", "Luzes de jogador", "leds"))
ESCUTA_E64 = (("s_som", "Som do jogo", "som"), ("s_mic", "Microfone", "microfone"),
              ("s_tela", "Ver a tela", "tela"))
CARTOES_E64 = (("O que o controle sente", SENTE_E64), ("O que ele escuta", ESCUTA_E64))


def _opcoes_e64(valor=True):
    return [exp.OpcaoDaJanela("toque", i, r, "ligado", valor, grupo="Sentir", cartao=c, canal=k)
            for c, lista in CARTOES_E64 for i, r, k in lista]


def _painel_e64(valor=True, estado=None):
    return exp.modificacao_miolo_html("Toque", _opcoes_e64(valor), mod="toque", estado=estado,
                                      abas=("Sentir",))


def _escrevendo_e64(*canais):
    return {"ligado": True, "ao_vivo": {"controles": [{"jogador": 1}], "escritas": [
        {"canal": c, "controle": 0, "ha_ms": 0} for c in canais]}}


def _cartao_e64(html, ident):
    return next(p for p in html.split('<div class="mk-q')[1:] if f'id="mod-figura-{ident}"' in p)


def test_o_painel_se_forma_sem_acao_e_toda_chave_e_a_pilula_do_nome():
    html = _painel_e64()
    assert '<div class="mk">' in html, (SENTIR_E64, "sem ação nem memória o painel some")
    for _c, lista in CARTOES_E64:
        for ident, rotulo, _k in lista:
            pilula = re.search(rf'<span class="mj-fc on" id="mod-op-{ident}"[^>]*>([^<]+)', html)
            assert pilula and pilula.group(1) == rotulo, (SENTIR_E64, ident)
            assert f'data-v="toque:{ident}"' in pilula.group(0)
            assert f'data-gesto="{exp.GESTO_DA_OPCAO}"' in pilula.group(0)
    assert "nj-tog" not in html and ">Ligado<" not in html, (SENTIR_E64, "o botão Ligado voltou")
    assert html.index(">O que ele escuta<") < html.index(">O que o controle sente<"), SENTIR_E64
    pe = html.split('<div class="mk-pe">', 1)
    assert len(pe) == 2 and pe[0].rfind("</section>") > pe[0].rfind(">O que o controle sente<"), (
        SENTIR_E64, "o vibra com não está ao pé da aba")
    assert pe[1].startswith("<span>Som do jogo vibra com</span>")
    assert f'id="{exp.ID_DO_VIBRA_COM}"' in pe[1] and f'data-gesto="{exp.GESTO_DO_VIBRA_COM}"' in pe[1]
    assert all(exp.ID_DO_VIBRA_COM not in _cartao_e64(html, i) for i, _r, _k in ESCUTA_E64)
    regra = exp.CSS.split("#mod-janela .mk-grade-escuta {", 1)[1].split("}", 1)[0]
    assert "grid-template-columns:repeat(3," in regra, (SENTIR_E64, "a grade do que escuta não é de três")


def test_o_cartao_acende_com_a_forca_e_apaga_sem_ela():
    assert exp.MARCA_DE_ACESA in exp.figura_do_que_sente("haptica", 0.4), SENTIR_E64
    assert exp.MARCA_DE_ACESA not in exp.figura_do_que_sente("haptica", 0.0)
    assert exp.MARCA_DE_ACESA in exp.figura_do_que_sente("vibracao", 0.0, {"esquerdo": 0.0, "direito": 0.3})
    assert exp.MARCA_DE_ACESA not in exp.figura_do_que_sente("vibracao", 0.0, {"esquerdo": 0.0})
    assert exp.MARCA_DE_ACESA in exp.figura_da_luz(_escrevendo_e64("luz"), {}, True, True)
    assert exp.MARCA_DE_ACESA not in exp.figura_da_luz(_escrevendo_e64(), {}, True, True)
    assert exp.MARCA_DE_ACESA not in exp.figura_da_luz(_escrevendo_e64("luz"), {}, False, True)
    tocando = _escrevendo_e64("haptica")
    assert exp.MARCA_DE_ACESA in _cartao_e64(_painel_e64(estado=tocando), "c_fina"), SENTIR_E64
    assert exp.MARCA_DE_ACESA not in _cartao_e64(_painel_e64(estado=tocando), "c_motor")
    assert exp.MARCA_DE_ACESA not in _painel_e64(valor=False, estado=tocando)
    assert re.search(r"#mod-janela \.mk-q:has\(\.mk-acesa\) \{[^}]*border-color:var\(--pink\)", exp.CSS)
    a07 = _a07()
    manifesto = SimpleNamespace(opcoes=[SimpleNamespace(id=o.id, tipo=o.tipo, canal=o.canal, cartao=o.cartao,
                                                        grupo=o.grupo) for o in _opcoes_e64()], acoes=())
    vivo = a07._blocos_dos_sentidos(manifesto, tocando)
    assert exp.MARCA_DE_ACESA in vivo["#mod-figura-c_fina"], (SENTIR_E64, "o bloco ao vivo não acende")
    assert exp.MARCA_DE_ACESA not in a07._blocos_dos_sentidos(manifesto, _escrevendo_e64())[
        "#mod-figura-c_fina"]


def test_a_tela_e_um_canal_do_que_escuta_e_acende_pela_leitura():
    bruto = _manifesto_e4(opcoes=[{"id": "s_tela", "rotulo": "Ver a tela", "tipo": "ligado",
                                   "grupo": "Sentir", "cartao": "O que ele escuta", "canal": "tela"}])
    assert Manifesto.model_validate(bruto).opcoes[0].canal == "tela", SENTIR_E64
    assert exp.LILAS in exp.figura_do_que_escuta("tela", {"opcao": "s_tela", "nivel": 100})
    assert exp.LILAS not in exp.figura_do_que_escuta("tela", {"opcao": "s_tela", "nivel": 0})
    html = _painel_e64(estado={"ligado": True, "leituras": [{"opcao": "s_tela", "nivel": 100}]})
    figura = html.split('id="mod-figura-s_tela">', 1)[1].split("</div>", 1)[0]
    assert "<svg" in figura and exp.LILAS in figura, (SENTIR_E64, "o cartão Ver a tela sem a tela")


def test_com_as_trilhas_a_faixa_nao_traz_o_agora():
    ultimas = [exp.Ultima("haptica", "Cosmic Red", 0)]
    estado = {"ligado": True}
    assert "fx-feed" in exp.faixa_html(["controle"], estado, ultimas=ultimas)
    trilhas = {t: "em_espera" for t, _r, _c in exp.TRILHAS_DOS_SELOS}
    assert "fx-feed" not in exp.faixa_html(["controle"], {**estado, "trilhas": trilhas}, ultimas=ultimas), (
        SENTIR_E64, "o aviso Agora repete o cartão que acende")


EFEITOS_E65 = "D-2012-A-JANELA-DO-IMERSAO-LIMPA-NA-DIRECAO-A"
TIPOS_E65 = ("Batida", "Pancada", "Pulso")


def _efeitos_e65():
    def op(ident, rotulo, tipo, valor, cartao, marca="", **resto):
        escolhas = TIPOS_E65 if tipo == "escolha" else ()
        return exp.OpcaoDaJanela("imersao", ident, rotulo, tipo, valor, escolhas, "Efeitos",
                                 cartao=cartao, marca=marca, **resto)

    barra = {"minimo": 0, "maximo": 100, "unidade": "%"}
    return [op("golpe", "Golpe com lado", "deslizante", 70, "Golpe com lado", **barra),
            op("tipo_do_golpe", "Tipo", "escolha", "Batida", "Golpe com lado"),
            op("lado_na_luz", "Lado na luz", "ligado", False, "Lado na luz"),
            op("luz_do_dano", "Luz do dano", "ligado", True, "Luz do dano"),
            op("cor_do_dano", "Cor", "cor", "#ff79c6", "Luz do dano"),
            op("impacto", "Impacto nos gatilhos", "ligado", True, "Impacto nos gatilhos"),
            op("l2", "L2", "escolha", "Pulso", "Impacto nos gatilhos"),
            op("r2", "R2", "escolha", "Pulso", "Impacto nos gatilhos"),
            op("coracao", "Coração", "deslizante", 100, "Coração", "Terror", **barra),
            op("tipo_do_coracao", "Tipo", "escolha", "Batida", "Coração"),
            op("peso", "Peso da mira", "ligado", True, "Peso da mira", "Terror"),
            op("alto", "Alto-falante", "ligado", True, "Susto", "Terror"),
            op("tato", "Tato", "ligado", False, "Susto"),
            op("intervalo", "Intervalo", "deslizante", 5, "Susto", minimo=1, maximo=30,
               unidade="s"),
            op("duracao", "Duração", "deslizante", 300, "Susto", minimo=50, maximo=900,
               unidade="ms"),
            op("volume", "Volume", "deslizante", 100, "Susto", **barra),
            op("forca", "Força", "deslizante", 100, "Susto", **barra),
            op("tipo_do_susto", "Tipo", "escolha", "Pancada", "Susto")]


ACOES_E65 = tuple(exp.AcaoDaJanela(f"testar_{c}", "Testar", "Efeitos", icone="testar", cartao=n)
                  for c, n in (("golpe", "Golpe com lado"), ("gatilhos", "Impacto nos gatilhos"),
                               ("coracao", "Coração"), ("susto", "Susto")))


def _janela_e65(**resto):
    return exp.modificacao_miolo_html("Modo imersão", _efeitos_e65(), mod="imersao",
                                      acoes=ACOES_E65, abas=("Efeitos",), **resto)


def _cartoes_e65(html):
    pedacos = html.split('<div class="mj-cartao"')[1:]
    return {re.search(r'<span class="mj-ct-nome">([^<]+)<', p).group(1): p for p in pedacos}


def test_os_efeitos_ficam_em_dois_grupos_pela_marca_sem_selo_no_cartao():
    html = _janela_e65()
    grupos = re.findall(r'<div class="mj-grupo-tit">([^<]+)</div><div class="mj-cartoes" '
                        r'style="--mj-col:(\d)">', html)
    assert grupos == [(exp.TITULO_DE_TODO_ESTILO, "4"), ("Terror", "3")], (EFEITOS_E65, grupos)
    todo, terror = html.split('<div class="mj-grupo-tit">')[1:]
    assert list(_cartoes_e65(todo)) == ["Golpe com lado", "Lado na luz", "Luz do dano",
                                        "Impacto nos gatilhos"], EFEITOS_E65
    assert list(_cartoes_e65(terror)) == ["Coração", "Peso da mira", "Susto"], EFEITOS_E65
    assert "mj-marca" not in html, (EFEITOS_E65, "o selo da marca voltou ao cartão")
    sem_marca = [o._replace(marca="") for o in _efeitos_e65()]
    so_cartoes = exp.modificacao_miolo_html("X", sem_marca, mod="imersao", abas=("Efeitos",))
    assert "mj-grupo-tit" not in so_cartoes
    assert exp._colunas_dos_cartoes(6) == 3 and exp._colunas_dos_cartoes(11) == 4


def test_o_testar_vira_icone_no_canto_com_o_veredito_na_dica():
    frase = "Tocou no jogador 1."
    html = _janela_e65(vereditos={"testar_coracao": exp.Veredito(frase, True)})
    assert ">Testar<" not in html and "mj-veredito" not in html, (EFEITOS_E65, "o Testar escrito")
    cartoes = _cartoes_e65(html)
    for acao in ACOES_E65:
        cab = cartoes[acao.cartao].split('<div class="mj-ct-cab">')[1].split("</div>")[0]
        botao = re.search(rf'<button class="btn mj-acao mj-icone([^"]*)" data-gesto="'
                          rf'{exp.GESTO_DA_ACAO}" data-v="imersao:{acao.id}"[^>]*>(.*?)</button>',
                          cab)
        assert botao and botao.group(2).startswith("<svg"), (EFEITOS_E65, acao.id, cab)
        assert f'aria-label="{acao.rotulo}"' in botao.group(0)
    coracao = re.search(r'data-v="imersao:testar_coracao"[^>]*>', html).group(0)
    assert f'data-dica="{frase}"' in coracao, (EFEITOS_E65, "o veredito saiu da dica do ícone")
    vivos = exp.acoes_dos_cartoes_html("imersao", ACOES_E65, frozenset({("testar_susto", "")}),
                                       (), False,
                                       {"testar_golpe": exp.Veredito("Não tocou.", False)})
    assert 'mj-icone em-curso" data-gesto' in vivos["Susto"], (EFEITOS_E65, "verde ao tocar")
    assert "mj-icone falhou" in vivos["Golpe com lado"] and ">Testar<" not in "".join(vivos.values())


def test_nos_efeitos_toda_chave_e_o_interruptor():
    html = _janela_e65()
    assert "nj-tog" not in html and ">Ligado<" not in html and ">Desligado<" not in html, (
        EFEITOS_E65, "o botão Ligado escrito voltou aos efeitos")
    cartoes = _cartoes_e65(html)
    for nome, ident, ligado in (("Lado na luz", "lado_na_luz", False),
                                ("Luz do dano", "luz_do_dano", True),
                                ("Impacto nos gatilhos", "impacto", True),
                                ("Peso da mira", "peso", True)):
        cab = cartoes[nome].split('<div class="mj-ct-cab">')[1]
        chave = re.search(rf'id="mod-op-{ident}"><span class="mj-chave( on)?" role="switch"'
                          rf'[^>]*data-gesto="{exp.GESTO_DA_OPCAO}" data-v="imersao:{ident}"', cab)
        assert chave and bool(chave.group(1)) is ligado, (EFEITOS_E65, nome)


def test_o_cartao_de_sete_linhas_mostra_duas_pilulas_e_a_seta():
    cartoes = _cartoes_e65(_janela_e65())
    susto = cartoes["Susto"]
    base, det = susto.split('<div class="mj-ct-base">')[1].split('<div class="mj-ct-det">')
    assert re.findall(r'class="mj-fc(?: on)?"[^>]*>([^<]+)<', base) == ["Alto-falante", "Tato"], (
        EFEITOS_E65, base)
    assert '<label class="mj-seta" for="mj-mais-susto"' in base, EFEITOS_E65
    assert '<input class="mj-ct-abre" type="checkbox" id="mj-mais-susto" hidden>' in susto
    assert re.findall(r'<div class="ky-linha" id="mod-op-(\w+)"', det) == [
        "intervalo", "duracao", "volume", "forca", "tipo_do_susto"], (EFEITOS_E65, det)
    for nome, pe in (("Golpe com lado", "tipo_do_golpe"), ("Luz do dano", "cor_do_dano"),
                     ("Impacto nos gatilhos", "r2"), ("Coração", "tipo_do_coracao")):
        assert "mj-seta" not in cartoes[nome], (EFEITOS_E65, nome, "o detalhe de uma linha sumiu")
        assert f'id="mod-op-{pe}"' in cartoes[nome].split('<div class="mj-ct-base">')[1]
    for nome, barra in (("Golpe com lado", "golpe"), ("Coração", "coracao")):
        assert f'<div class="mj-ct-barra" id="mod-op-{barra}"' in cartoes[nome], EFEITOS_E65


SONDA_E65 = """<script>
window.addEventListener('load', () => setTimeout(() => {
  const r = e => e.getBoundingClientRect();
  const det = document.querySelector('label[for="mj-mais-susto"]').closest('.mj-cartao')
    .querySelector('.mj-ct-det');
  const seta = document.querySelector('label[for="mj-mais-susto"]');
  const alturas = [r(det).height];
  seta.click(); alturas.push(r(det).height);
  seta.click(); alturas.push(r(det).height);
  const grades = [...document.querySelectorAll('.mj-cartoes')].map(g => {
    const cs = [...g.querySelectorAll(':scope > .mj-cartao')].map(r);
    return {larguras: cs.map(c => Math.round(c.width)),
            por_fileira: Object.values(cs.reduce((a, c) => {
              (a[Math.round(c.top)] = a[Math.round(c.top)] || []).push(Math.round(c.height));
              return a; }, {}))};
  });
  window.webkit.messageHandlers.sonda.postMessage(JSON.stringify({alturas, grades}));
}, 300));
</script>"""


@pytest.mark.skipif(not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"),
                    reason="sem sessão gráfica: o WebKit não abre")
def test_no_webkit_a_seta_abre_e_fecha_e_os_cartoes_sao_iguais():
    gi = pytest.importorskip("gi", reason="a GUI precisa do PyGObject do sistema")
    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica: o WebKit não abre")
    pagina = (f"<html><head><style>{exp.CSS}</style></head><body>"
              f'<div id="mod-janela" style="width:1080px">{_janela_e65()}</div>{SONDA_E65}'
              "</body></html>")
    lido = []
    janela = Gtk.OffscreenWindow()
    janela.set_default_size(1200, 900)
    view = WebKit2.WebView()
    janela.add(view)
    janela.show_all()
    gerente = view.get_user_content_manager()
    gerente.register_script_message_handler("sonda")

    def recebeu(_g, resultado):
        lido.append(json.loads(resultado.get_js_value().to_string()))
        Gtk.main_quit()

    gerente.connect("script-message-received::sonda", recebeu)
    view.load_html(pagina, "file:///07-lancadores.html")
    guarda = GLib.timeout_add(30000, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        GLib.source_remove(guarda)
        janela.destroy()
    assert lido
    fechada, aberta, de_novo = lido[0]["alturas"]
    assert fechada == 0 and aberta > 100 and de_novo == 0, (
        EFEITOS_E65, "a seta não abre o detalhe no primeiro clique e fecha no segundo",
        lido[0]["alturas"])
    for grade in lido[0]["grades"]:
        assert len(set(grade["larguras"])) == 1, (EFEITOS_E65, "cartões de largura diferente", grade)
        assert all(len(set(f)) == 1 for f in grade["por_fileira"]), (
            EFEITOS_E65, "cartões de altura diferente na mesma fileira", grade)


CONTROLES_E66 = "D-2012-A-JANELA-DO-IMERSAO-LIMPA-NA-DIRECAO-A"


def _deslizante_e66(ident="forca", **troca):
    return {"id": ident, "tipo": "deslizante", "rotulo": ident.capitalize(), "minimo": 0,
            "maximo": 100, "passo": 25, "unidade": "%", "valor": 100, **troca}


def _aparelho_e66(**troca):
    return {"id": "jogador-2", "nome": "Starlight Blue", "ligado": False, "jogador": 2,
            "controles": [_deslizante_e66(valor=50), _deslizante_e66("volume"),
                          {"id": "impacto", "tipo": "chave", "rotulo": "Impacto", "valor": True}],
            **troca}


def _gestao_e66(aparelho, vivo):
    acoes = (exp.AcaoDaJanela("ligar", "Sente os efeitos", icone="ligar"),)
    return exp.Gestao("imersao", exp.AparelhosDaJanela(acoes, "Controles"),
                      {"aparelhos": [aparelho]}, controles=True, vivo=vivo)


def _vivo_e66(jogador, cor="#3366FF"):
    return cv.Vivo(controles=(cv.ControleDoVivo(jogador, "DualSense", "Azul", cor),))


def test_a_porta_aceita_o_deslizante_e_publica_os_degraus_como_opcoes():
    from hefesto_dualsense4unix.mods import porta

    lido = porta._controle(_deslizante_e66(valor=60))
    assert lido["valor"] == 50, (CONTROLES_E66, "o valor cai no degrau mais perto", lido)
    assert [o["id"] for o in lido["opcoes"]] == ["0", "25", "50", "75", "100"], (
        CONTROLES_E66, "os degraus vão como opções para a conferência do serviço", lido)
    assert lido["opcoes"][1]["rotulo"] == "25 %"
    meio = porta._controle(_deslizante_e66(minimo=0, maximo=2, passo=0.5, unidade="", valor=1.2))
    assert meio["valor"] == 1.0 and [o["id"] for o in meio["opcoes"]] == [
        "0", "0.5", "1", "1.5", "2"]
    assert porta.passo_do_deslizante(lido, "130") == "100"
    assert porta.passo_do_deslizante(lido, -4) == "0"


@pytest.mark.parametrize("troca", [
    {"valor": 101}, {"valor": "50"}, {"valor": True}, {"minimo": 100, "maximo": 0},
    {"passo": 0}, {"passo": 30}, {"passo": 1}, {"unidade": "metros"}, {"maximo": None},
], ids=["acima", "texto", "bool", "faixa-ao-contrario", "passo-zero", "passo-que-nao-divide",
        "degraus-demais", "unidade-longa", "sem-maximo"])
def test_a_porta_recusa_o_deslizante_torto(troca):
    from hefesto_dualsense4unix.mods import porta

    with pytest.raises(porta.RecusaError):
        porta._controle(_deslizante_e66(**troca))


def test_a_porta_leva_o_jogador_do_aparelho_de_1_a_4():
    from hefesto_dualsense4unix.mods import porta

    assert porta._aparelho({"id": "a", "nome": "Azul", "jogador": 4})["jogador"] == 4
    assert "jogador" not in porta._aparelho({"id": "a", "nome": "Azul"})
    for torto in (0, 5, True, "2", 2.0):
        with pytest.raises(porta.RecusaError, match="jogador"):
            porta._aparelho({"id": "a", "nome": "Azul", "jogador": torto})


def test_a_forca_e_o_volume_do_cartao_sao_deslizantes_sem_botoes_de_porcentagem():
    html = exp.aparelhos_geridos_html(_gestao_e66(_aparelho_e66(), None))
    faixas = re.findall(r'<input type="range"[^>]*>', html)
    assert len(faixas) == 2, (CONTROLES_E66, "Força e Volume viram deslizantes", html)
    assert all(f'data-gesto="{exp.GESTO_DA_ACAO}"' in f for f in faixas)
    assert 'data-v="imersao:forca:jogador-2"' in faixas[0] and 'value="50"' in faixas[0]
    assert 'step="25"' in faixas[1] and 'max="100"' in faixas[1]
    assert "mj-cores" not in html and "data-quer=\"25\"" not in html, (
        CONTROLES_E66, "nenhum botão de porcentagem sobra no cartão", html)
    assert html.count("mj-ap-cc-linha") == 2
    assert html.count('role="switch"') == 2


def test_o_cartao_desligado_da_aba_controles_nao_escreve_desligado():
    html = exp.aparelhos_geridos_html(_gestao_e66(_aparelho_e66(), None))
    assert "Desligado" not in html and "mj-ap-meio" not in html, (
        CONTROLES_E66, "a chave e o cartão apagado já dizem que está desligado", html)
    assert '<div class="mj-ap fora' in html
    sem_chave = exp.Gestao("imersao", exp.AparelhosDaJanela((), "Controles"),
                           {"aparelhos": [_aparelho_e66()]}, controles=True)
    assert "mj-ap-meio" in exp.aparelhos_geridos_html(sem_chave)


def test_a_borda_do_cartao_tem_a_cor_do_plastico_do_mesmo_jogador():
    html = exp.aparelhos_geridos_html(_gestao_e66(_aparelho_e66(), _vivo_e66(2)))
    assert 'class="mj-ap fora com-plastico"' in html and 'style="--mj-plastico:#3366ff"' in html, (
        CONTROLES_E66, "a borda e o ícone pegam a cor do plástico do jogador 2", html)
    for ap, vivo in ((_aparelho_e66(), _vivo_e66(3)), (_aparelho_e66(jogador=None), _vivo_e66(2)),
                     (_aparelho_e66(), _vivo_e66(2, "azul")), (_aparelho_e66(), None)):
        assert "com-plastico" not in exp.aparelhos_geridos_html(_gestao_e66(ap, vivo)), (
            "sem o mesmo jogador com cor de verdade, o cartão fica sem a borda", ap, vivo)
    coluna = exp.controles_dos_aparelhos_html("imersao", {"aparelhos": [_aparelho_e66()]},
                                              vivo=_vivo_e66(2))
    assert 'style="--mj-plastico:#3366ff"' in coluna


def test_o_deslizante_manda_o_degrau_e_so_no_fim_do_arrasto():
    from hefesto_dualsense4unix.mods import porta

    a07 = _a07()
    estado = {"aparelhos": [_aparelho_e66()]}
    assert a07._valor_do_controle(estado, "jogador-2", "forca", "60") == "50", CONTROLES_E66
    assert a07._valor_do_controle(estado, "jogador-2", "volume", "100") == "100"
    with pytest.raises(RuntimeError, match="não disse o valor"):
        a07._valor_do_controle(estado, "jogador-2", "forca", "None")
    publicado = porta._controle(_deslizante_e66())
    ipc_handlers._conferir_o_valor_do_controle(
        publicado, a07._valor_do_controle(estado, "jogador-2", "forca", "74"))

    class _Ponte:
        def __init__(self):
            self.chamadas: list[Any] = []

        def chamar_com_o_corpo(self, metodo, **params):
            self.chamadas.append((metodo, params))
            return True, None, {"enviada": True}

    ponte = _Ponte()
    for evento in ("input", "click", ""):
        clique = {"v": "imersao:forca:jogador-2", "tipoDoCampo": "range", "evento": evento,
                  "valor": "60"}
        assert a07.acao_da_modificacao(None, clique, ponte) is None
    assert ponte.chamadas == [], (CONTROLES_E66, "arrastar não manda nada antes de soltar")


SONDA_E66 = """<script>
window.addEventListener('load', () => setTimeout(() => {
  const r = e => e.getBoundingClientRect();
  const cartoes = [...document.querySelectorAll('.mj-aps > .mj-ap')].map(c => {
    const s = getComputedStyle(c), faixa = c.querySelector('input[type="range"]');
    return {alvo: c.dataset.alvo, topo: Math.round(r(c).top), largura: Math.round(r(c).width),
            borda: s.borderLeftColor, grossura: s.borderLeftWidth,
            icone: getComputedStyle(c.querySelector('.mj-ap-cab > .ic')).color,
            faixa: faixa ? Math.round(r(faixa).width) : 0};
  });
  window.webkit.messageHandlers.sonda.postMessage(JSON.stringify({cartoes}));
}, 300));
</script>"""


@pytest.mark.skipif(not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"),
                    reason="sem sessão gráfica: o WebKit não abre")
def test_no_webkit_os_cartoes_dos_controles_tem_a_borda_do_plastico_e_a_faixa_larga():
    gi = pytest.importorskip("gi", reason="a GUI precisa do PyGObject do sistema")
    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2


    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica: o WebKit não abre")
    vivo = cv.Vivo(controles=(cv.ControleDoVivo(1, "DualSense", "Azul", "#3366ff"),
                              cv.ControleDoVivo(3, "DualSense", "Verde", "#22aa55")))
    aparelhos = [_aparelho_e66(id=f"jogador-{n}", jogador=n, ligado=n != 2) for n in (1, 2, 3, 4)]
    acoes = (exp.AcaoDaJanela("ligar", "Sente os efeitos", icone="ligar"),)
    g = exp.Gestao("imersao", exp.AparelhosDaJanela(acoes, "Controles"),
                   {"aparelhos": aparelhos}, controles=True, vivo=vivo)
    pagina = (f"<html><head><style>{exp.CSS}</style></head><body>"
              f'<div id="mod-janela" style="width:1080px"><div class="mj-aps">'
              f"{exp.aparelhos_geridos_html(g)}</div></div>{SONDA_E66}</body></html>")
    lido = []
    janela = Gtk.OffscreenWindow()
    janela.set_default_size(1200, 900)
    view = WebKit2.WebView()
    janela.add(view)
    janela.show_all()
    gerente = view.get_user_content_manager()
    gerente.register_script_message_handler("sonda")

    def recebeu(_g, resultado):
        lido.append(json.loads(resultado.get_js_value().to_string()))
        Gtk.main_quit()

    gerente.connect("script-message-received::sonda", recebeu)
    view.load_html(pagina, "file:///07-lancadores.html")
    guarda = GLib.timeout_add(30000, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        GLib.source_remove(guarda)
        janela.destroy()
    assert lido
    cartoes = {c["alvo"]: c for c in lido[0]["cartoes"]}
    assert len({c["topo"] for c in cartoes.values()}) == 2 and len(
        {c["largura"] for c in cartoes.values()}) == 1, (
        CONTROLES_E66, "quatro cartões iguais, dois por fileira", cartoes)
    for alvo, cor in (("jogador-1", "rgb(51, 102, 255)"), ("jogador-3", "rgb(34, 170, 85)")):
        c = cartoes[alvo]
        assert (c["borda"], c["grossura"], c["icone"]) == (cor, "3px", cor), (
            CONTROLES_E66, "a borda e o ícone na cor do plástico do jogador", c)
    assert cartoes["jogador-4"]["borda"] != cartoes["jogador-1"]["borda"]
    assert all(c["faixa"] > c["largura"] * 0.5 for c in cartoes.values()), (
        CONTROLES_E66, "o deslizante ocupa a linha do cartão", cartoes)


SELO_SEM_CHAVE_E67 = "D-2112-O-SELO-SEM-CHAVE-NAO-ACENDE-NO-CLIQUE"


SONDA_E67 = """<script>
window.addEventListener('load', () => setTimeout(() => {
  const selo = t => document.querySelector(`.mj-selo[data-trilha="${t}"]`);
  const antes = {universal: selo('universal').getAttribute('aria-pressed'),
                 jogo: selo('jogo').getAttribute('aria-pressed')};
  selo('universal').click(); selo('jogo').click();
  setTimeout(() => window.webkit.messageHandlers.sonda.postMessage(JSON.stringify({antes,
    depois: {universal: selo('universal').getAttribute('aria-pressed'),
             jogo: selo('jogo').getAttribute('aria-pressed')},
    span: selo('universal').tagName})), 100);
}, 300));
</script>"""


@pytest.mark.skipif(not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"),
                    reason="sem sessão gráfica: o WebKit não abre")
def test_no_webkit_o_selo_sem_chave_nao_acende_no_clique():
    gi = pytest.importorskip("gi", reason="a GUI precisa do PyGObject do sistema")
    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica: o WebKit não abre")
    nativo = exp.OpcaoDaJanela("imersao", "nativo", "Jogo", "nativo", False)
    selos = exp.faixa_dos_selos_html([nativo], None, selos=True, fora_de_cena=False)
    pagina = (f"<html><head><style>{exp.CSS}</style></head><body>"
              f'<div id="mod-janela" style="width:1080px">{selos}</div>'
              f"<script>{monta.BASE_JS}</script>{SONDA_E67}</body></html>")
    lido = []
    janela = Gtk.OffscreenWindow()
    janela.set_default_size(1200, 400)
    view = WebKit2.WebView()
    janela.add(view)
    janela.show_all()
    gerente = view.get_user_content_manager()
    gerente.register_script_message_handler("sonda")

    def recebeu(_g, resultado):
        lido.append(json.loads(resultado.get_js_value().to_string()))
        Gtk.main_quit()

    gerente.connect("script-message-received::sonda", recebeu)
    view.load_html(pagina, "file:///07-lancadores.html")
    guarda = GLib.timeout_add(30000, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        GLib.source_remove(guarda)
        janela.destroy()
    assert lido
    assert lido[0]["span"] == "SPAN" and lido[0]["antes"] == {"universal": None, "jogo": "false"}, (
        SELO_SEM_CHAVE_E67, lido[0])
    assert lido[0]["depois"]["universal"] is None, (
        SELO_SEM_CHAVE_E67, "o selo sem chave acendeu no clique sem gesto nenhum", lido[0])
    assert lido[0]["depois"]["jogo"] == "true", (
        SELO_SEM_CHAVE_E67, "o selo com chave deixou de acender no clique", lido[0])
