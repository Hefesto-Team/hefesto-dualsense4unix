from __future__ import annotations

import asyncio
import json
import pathlib
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))

from hefesto_dualsense4unix.core import modos
from hefesto_dualsense4unix.core.virtual_motion import REGISTRO
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.schema import MatchAny, MatchCriteria, MatchManual, Profile
from hefesto_dualsense4unix.cli.app import app
from hefesto_dualsense4unix.daemon import launch_env
from hefesto_dualsense4unix.daemon import lifecycle
from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.interface.pacotes import a10_perfis
from hefesto_dualsense4unix.profiles import o_padrao_do_computador as opc
from hefesto_dualsense4unix.profiles.autoswitch import AutoSwitcher
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_computador
from hefesto_dualsense4unix.profiles.schema import MatchCriteria
from hefesto_dualsense4unix.testing import FakeController
from hefesto_dualsense4unix.utils import maquina
from hefesto_dualsense4unix.utils import session
from typer.testing import CliRunner
from unittest.mock import MagicMock
import hashlib
import pacotes
import structlog

TRANSPORTES = ("usb", "bt")
JOGADORES = (1, 2, 3, 4)
MODOS = (modos.NO_SERVICO_DUALSENSE, modos.NO_SERVICO_XBOX, modos.NO_SERVICO_NAVEGACAO)


def _uniq(jogador: int) -> str:
    return f"aa:bb:cc:00:00:0{jogador}"


def _mesa(n: int = 4) -> list[dict[str, Any]]:
    return [{"pref": f"p{j}", "uniq": _uniq(j), "jogador": j, "cor": "white", "nome": "White",
             "via": "USB" if j % 2 else "BT", "transporte": TRANSPORTES[(j + 1) % 2],
             "alvo": j == 1} for j in range(1, n + 1)]


class _Ponte:
    def __init__(self, corpo: dict | None = None, aceita: bool = True) -> None:
        self.corpo = corpo if corpo is not None else {"status": "ok"}
        self.aceita = aceita
        self.chamadas: list[tuple[str, Any]] = []

    def resultado(self, metodo: str, **params: Any) -> dict:
        self.chamadas.append((metodo, dict(params)))
        return dict(self.corpo)

    def chamar(self, metodo: str, *a: Any, **kw: Any) -> Any:
        self.chamadas.append((metodo, kw))
        return True

    def machine_declare(self, dados: dict[str, Any]) -> Any:
        self.chamadas.append(("machine_declare", dados))
        return (True, None) if self.aceita else (False, "o daemon não respondeu")

    def profile_reaplicar(self, nome: str, *, prender: bool = False) -> bool:
        self.chamadas.append(("profile_reaplicar", nome))
        return True

    def profile_switch(self, nome: str) -> bool:
        self.chamadas.append(("profile_switch", nome))
        return True

    def metodos(self) -> list[str]:
        return [m for m, _ in self.chamadas]


@pytest.fixture
def ponte() -> _Ponte:
    return _Ponte()


@pytest.fixture
def pasta(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    alvo = tmp_path / "profiles"
    alvo.mkdir()
    monkeypatch.setattr(loader, "profiles_dir", lambda ensure=False: alvo)
    return alvo


@pytest.fixture
def registro() -> Any:
    REGISTRO.limpar()
    yield REGISTRO
    REGISTRO.limpar()


def _ctx(ativo: str | None = "", n: int = 4, **state: Any) -> Any:

    mesa = _mesa(n)
    return pacotes.Contexto(state={"active_profile": ativo, **state}, mesa=mesa,
                            conectados=list(mesa), estados={})


@pytest.mark.parametrize("politica", ["economia", "max"])
def test_a_forca_da_vibracao_por_controle_nao_apaga_o_efeito_escolhido(politica: str) -> None:
    from hefesto_dualsense4unix.app.draft_config import DraftConfig, RumbleDraft

    escolhas = {"motor_forte_pct": 50, "haptica": 80, "efeito_haptico": "guarda"}
    for jogador in JOGADORES:
        chave = _uniq(jogador).replace(":", "")
        prof = Profile.model_validate({"name": "E", "match": {"type": "criteria"},
                                       "rumble": {"policy": "balanceado"},
                                       "controllers": {chave: {"rumble": escolhas}}})
        draft = DraftConfig.from_profile(prof)
        pedido = RumbleDraft.model_validate({**draft.rumble.model_dump(), "policy": politica})
        secao = draft.with_controller_rumble(chave, pedido).source_controllers[chave].rumble
        assert secao.model_dump(exclude_unset=True) == {**escolhas, "policy": politica}
        volta = RumbleDraft.model_validate({**draft.rumble.model_dump(), "policy": "balanceado"})
        limpo = draft.with_controller_rumble(chave, volta).source_controllers[chave].rumble
        assert limpo.model_dump(exclude_unset=True) == escolhas


SECOES_CHEIAS: dict[str, dict[str, Any]] = {
    "mouse": {"enabled": True, "speed": 3, "scroll_speed": 2, "point_and_click": "molde:visual_novel"},
    "mic": {"button_toggles_system": False, "volume": 40, "muted": True, "gain": 30},
    "speaker": {"volume": 90, "muted": True, "rota": 2, "fonte": "sfx", "volume_padrao": True},
    "rumble": {"passthrough": False, "policy": "custom", "custom_mult": 0.7, "modo": "personalizado"},
}


@pytest.mark.parametrize("secao", SECOES_CHEIAS)
def test_o_salvar_sem_escolher_nada_devolve_a_secao_inteira(secao: str) -> None:
    from hefesto_dualsense4unix.app.draft_config import DraftConfig

    prof = Profile.model_validate({"name": "E", "match": {"type": "any"}, **SECOES_CHEIAS})
    antes = getattr(prof, secao)
    assert set(SECOES_CHEIAS[secao]) == set(type(antes).model_fields)
    assert getattr(DraftConfig.from_profile(prof).to_profile("E"), secao) == antes
    sem = Profile.model_validate({"name": "E", "match": {"type": "any"}})
    assert DraftConfig.from_profile(sem).to_profile("E").mouse is None


@pytest.mark.parametrize("jogador", JOGADORES)
def test_o_mudo_antigo_do_alto_falante_nao_cala_o_controle(pasta: Path, jogador: int) -> None:
    chave = _uniq(jogador).replace(":", "")
    som = {"volume": 102, "muted": True, "rota": 2, "fonte": "sfx"}
    (pasta / "e.json").write_text(json.dumps({
        "name": "E", "match": {"type": "any"}, "speaker": {"volume": 90, "muted": True},
        "controllers": {chave: {"speaker": som}}}), encoding="utf-8")
    pedidos: dict[str | None, tuple[int, bool]] = {}
    gerente = ProfileManager(
        controller=object(),
        speaker_applier=lambda volume, muted, *, uniq=None, **_k: pedidos.update(
            {uniq: (volume, muted)}))
    lido = loader.load_profile("E")
    gerente.apply_speaker(lido)
    gerente.apply_controller_speakers(lido)
    assert pedidos == {None: (90, False), chave: (102, False)}
    loader.save_profile(lido)
    gravado = json.loads((pasta / "e.json").read_text(encoding="utf-8"))
    assert gravado["controllers"][chave]["speaker"] == {**som, "muted": False}


def test_o_coop_local_de_fabrica_ganha_o_match_novo_uma_vez_e_o_editado_fica(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    velho = {"name": "coop_local", "match": {"type": "criteria", "window_class": []},
             "leds": {"lightbar": [0, 200, 120]},
             "mode": {"kind": "gamepad", "gamepad_flavor": "xbox", "coop": True}}
    novo = {**velho, "match": {"type": "criteria", "window_title_regex": ".*Cuphead.*"},
            "priority": 45}
    origem = tmp_path / "assets"
    origem.mkdir()
    (origem / "coop_local.json").write_text(json.dumps(novo), encoding="utf-8")
    monkeypatch.setattr(loader, "_DEFAULT_SEED_SOURCE_DIRS", (origem,))
    for nome, match, migra in (("fabrica", velho["match"], True),
                               ("editado", {"type": "criteria", "window_class": ["x"]}, False),
                               ("any", {"type": "any"}, False)):
        destino = tmp_path / nome
        destino.mkdir()
        (destino / "coop_local.json").write_text(json.dumps({**velho, "match": match}))
        assert loader.migrate_coop_local_match(dest_dir=destino) == (
            ["coop_local.json"] if migra else [])
        dado = json.loads((destino / "coop_local.json").read_text(encoding="utf-8"))
        assert dado["match"] == (novo["match"] if migra else match)
        assert loader.migrate_coop_local_match(dest_dir=destino) == []


@pytest.mark.parametrize("nome", [None, ""])
def test_sem_perfil_ativo_a_luz_le_o_efeito_do_computador_em_cada_controle(nome: Any) -> None:
    from hefesto_dualsense4unix.daemon.subsystems import luz_animada as luz

    assert opc.gravar("luz", {"leds": {"efeito": "respirar;ff0000;4"}}) == opc.COMPUTADOR
    opc.gravar("luz", {"leds": {"efeito": "chama;00ff00;6"}}, uniq=_uniq(2))
    perfil = luz.perfil_ativo(SimpleNamespace(store=SimpleNamespace(active_profile=nome)))
    assert perfil is not None
    plano = luz.plano_do_perfil(perfil, [_uniq(j) for j in JOGADORES])
    assert {u: p.efeito.base for u, p in plano.items()} == {
        _uniq(1): "respirar", _uniq(2): "chama", _uniq(3): "respirar", _uniq(4): "respirar"}


def test_o_padrao_da_aba_volta_os_atalhos_do_computador_e_os_gestos() -> None:

    from hefesto_dualsense4unix.utils.maquina import gravar_o_computador

    gesto = pacotes.gesto_da_pagina("06-navegacao.html", "padrao-da-aba")
    assert gravar_o_computador({"global": {"key_bindings": {"r1": ["KEY_F11"]},
                                           "teclado_emulado": True}})
    ponte = _Ponte()
    gesto(_ctx(""), {}, ponte)
    assert o_computador().global_.key_bindings is None
    assert o_computador().global_.teclado_emulado is None
    assert {"machine_declare", "mouse.emulation.set"} <= set(ponte.metodos())
    with pytest.raises(RuntimeError, match="os gestos não"):
        gesto(_ctx(""), {}, _Ponte(aceita=False))


def test_o_perfil_solto_leva_os_sensores_de_cada_controle_ao_padrao(
    pasta: Path, registro: Any,
) -> None:

    for jogador in JOGADORES:
        registro.definir(_uniq(jogador), giroscopio=False, acelerometro=jogador % 2 == 0)
        registro.definir_touchpad(_uniq(jogador), ligado=False)
    gerente = ProfileManager(controller=object(),
                             store=SimpleNamespace(set_active_profile=lambda nome: None))
    gerente.soltar_o_perfil()
    assert registro.desligados() == {}
    assert registro.touchpad_desligados() == frozenset()


@pytest.fixture
def disco_do_estilo(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:

    guardado: dict[str, Any] = {"perfil": Profile(name="Ficticio03", match=MatchAny())}
    monkeypatch.setattr(loader, "load_all_profiles", lambda *a, **k: [guardado["perfil"]])
    monkeypatch.setattr(loader, "load_profile", lambda nome, *a, **k: guardado["perfil"])
    monkeypatch.setattr(loader, "save_profile",
                        lambda prof, *a, **k: guardado.__setitem__("perfil", prof))
    monkeypatch.setattr(a10_perfis, "_ESCOLHIDO", "Ficticio03", raising=False)
    monkeypatch.setattr(a10_perfis, "_ARMADO", None, raising=False)
    return guardado


def _estilo(rotulo: str) -> None:
    from hefesto_dualsense4unix.interface.pacotes import Contexto, a10_perfis
    from hefesto_dualsense4unix.profiles.estilos_de_jogo import POR_ROTULO

    mesa = _mesa(2)
    valor = POR_ROTULO[rotulo].chave if rotulo in POR_ROTULO else a10_perfis.ID_DE_SEM_ESTILO
    a10_perfis.editor_estilo(Contexto(state={"active_profile": None}, mesa=mesa,
                                      conectados=mesa, estados={}), {"valor": valor}, _Ponte())


EXT = "extensao:imersao"


def _secoes(p: Profile) -> tuple[Any, ...]:
    dele = p.controllers.get(_uniq(1).replace(":", ""))
    return (p.triggers.modo, p.leds.modo, p.rumble.modo, p.controles_modo,
            dele.triggers.modo if dele and dele.triggers else None)


def test_trocar_de_estilo_nunca_tira_a_secao_entregue_a_extensao(
    disco_do_estilo: dict[str, Any],
) -> None:
    from hefesto_dualsense4unix.profiles import schema as s

    disco_do_estilo["perfil"] = Profile(
        name="Ficticio03", match=MatchAny(), estilo="acao", controles_modo=EXT,
        triggers=s.TriggersConfig(modo=EXT), leds=s.LedsConfig(modo=EXT),
        rumble=s.RumbleConfig(modo=EXT),
        controllers={_uniq(1): s.ControllerOverrides(triggers=s.TriggersConfig(modo=EXT))})
    for rotulo in ("Aventura", "Personalizado", "—", "Terror", "Point and click", "—"):
        _estilo(rotulo)
        assert _secoes(disco_do_estilo["perfil"]) == (EXT,) * 5, rotulo
    assert disco_do_estilo["perfil"].estilo is None, "o «—» grava o perfil sem estilo"


def test_o_perfil_com_o_estilo_nativo_carrega_sem_estilo_e_a_segunda_carga_nao_muda(
    pasta: Path,
) -> None:

    cru = {"name": "Ficticio03", "match": {"type": "any"}, "estilo": "nativo",
           "triggers": {"modo": EXT}, "leds": {"modo": "personalizado"}, "rumble": {"modo": EXT}}
    arquivo, velhas = pasta / "ficticio03.json", pasta / loader.HISTORICO_DIR_NAME / "ficticio03"
    arquivo.write_text(json.dumps(cru), encoding="utf-8")
    assert loader.o_estilo_que_saiu_vira_sem_estilo(pasta) == ["ficticio03.json"]
    gravado = json.loads(arquivo.read_text(encoding="utf-8"))
    assert (gravado["estilo"], gravado["triggers"]["modo"], gravado["rumble"]["modo"],
            gravado["leds"]["modo"], gravado["controles_modo"]) == (
        None, EXT, EXT, "automatico", "automatico"), (
        "gatilho.modo e luz.modo: sem a extensão, o Automático deixa o jogo decidir", gravado)
    assert [json.loads(a.read_text())["estilo"] for a in velhas.glob("*.json")] == ["nativo"]
    md5 = hashlib.md5(arquivo.read_bytes()).hexdigest()
    assert loader.o_estilo_que_saiu_vira_sem_estilo(pasta) == []
    assert hashlib.md5(arquivo.read_bytes()).hexdigest() == md5
    assert len(list(velhas.glob("*.json"))) == 1
    assert loader.perfil_do_cru(cru).estilo is None and loader.perfil_do_cru(cru).triggers.modo == EXT


def test_o_volume_do_mic_do_perfil_vai_num_fio_proprio_e_a_ultima_ativacao_vence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import threading

    from hefesto_dualsense4unix.daemon.lifecycle import Daemon
    from hefesto_dualsense4unix.integrations import audio_control
    from hefesto_dualsense4unix.profiles.manager import PEDIDOS_DO_VOLUME_DO_MIC

    chamadas: list[tuple[str, str, int]] = []
    solta = threading.Event()
    monkeypatch.setattr(audio_control, "fonte_de_captura_do_uniq", lambda uniq, **_k: uniq)
    monkeypatch.setattr(audio_control, "definir_volume_da_captura", lambda v, *, fonte: (
        chamadas.append((threading.current_thread().name, str(fonte), v)), solta.wait(5))[1])
    daemon = Daemon(controller=FakeController(transport="bt"))  # type: ignore[arg-type]
    for volume in (10, 20, 30):
        for jogador in JOGADORES:
            daemon.apply_profile_mic(volume + jogador, None, uniq=_uniq(jogador))
    assert not chamadas or len(chamadas) <= len(JOGADORES)
    solta.set()
    assert PEDIDOS_DO_VOLUME_DO_MIC.esperar(5.0)
    assert {fio for fio, _f, _v in chamadas} == {"hefesto-volume-do-mic"}
    for jogador in JOGADORES:
        assert [v for _fio, f, v in chamadas if f == _uniq(jogador)][-1] == 30 + jogador


def test_o_historico_do_perfil_lista_e_devolve_a_versao_pela_linha_de_comando(
    pasta: Path,
) -> None:


    def salvar(prioridade: int) -> None:
        loader.save_profile(Profile(name="ficticio03", priority=prioridade,
                                    match=MatchCriteria(window_class=["ficticio03"])))

    salvar(10)
    assert "sem histórico" in CliRunner().invoke(app, ["profile", "historico", "ficticio03"]).output
    falhou = CliRunner().invoke(app, ["profile", "restore", "ficticio03"])
    assert falhou.exit_code == 1 and "profile historico ficticio03" in falhou.output
    salvar(191)
    salvar(20)
    assert "191" in CliRunner().invoke(app, ["profile", "historico", "ficticio03"]).output
    primeira = loader.listar_historico("ficticio03")[0].name
    feito = CliRunner().invoke(app, ["profile", "restore", "ficticio03", "--em", primeira])
    assert feito.exit_code == 0 and "restaurado" in feito.output
    assert json.loads((pasta / "ficticio03.json").read_text(encoding="utf-8"))["priority"] == 10


@pytest.fixture
def a10(monkeypatch: pytest.MonkeyPatch) -> Any:

    for atributo, valor in (("_ESCOLHIDO", ""), ("_ARMADO", None), ("_PROCURA", ""),
                            ("_PINTADO_PARA", ""), ("_ULTIMO_TIQUE", 0.0)):
        monkeypatch.setattr(a10_perfis, atributo, valor, raising=False)
    return a10_perfis


def _no_disco(nome: str) -> Profile:
    return next(x for x in loader.load_all_profiles() if x.name == nome)


@pytest.mark.parametrize("mascara", ["xbox", "nintendo", None])
def test_o_perfil_criado_para_o_jogo_diz_o_nome_e_herda_so_a_mascara_confirmada(
    a10: Any, mascara: str | None,
) -> None:
    from hefesto_dualsense4unix.profiles.schema import MatchCriteria, PonteConfirmada

    loader.save_profile(Profile(name="Antes", priority=50,
                                match=MatchCriteria(window_class=["steam_app_9924912"]),
                                ponte=PonteConfirmada(kind="gamepad", gamepad_flavor=mascara)))
    emulador = ("pcsx2", "PCSX2-qt")
    assert a10.criar_para_o_jogo(_ctx(None, 0), _Ponte(), classes=emulador,
                                 nome_do_jogo="Metal Slug") == "Perfil criado: Metal Slug"
    assert _no_disco("Metal Slug").nome_do_jogo == "Metal Slug"
    assert _no_disco("Metal Slug").mode is None
    assert a10.pacote(_ctx(None, 0))["editor.jogo"] == "Metal Slug"
    a10.criar_para_o_jogo(_ctx(None, 0), _Ponte(), classes=("steam_app_9924912",),
                          nome_do_jogo="Elden Ring")
    perfil = _no_disco("Elden Ring")
    assert perfil.ponte is None
    assert (perfil.mode.gamepad_flavor if perfil.mode else None) == mascara


def test_o_perfil_para_compartilhar_sai_sem_endereco_nem_ponte_e_segue_o_jogador(
    tmp_path: Path,
) -> None:
    import re

    from hefesto_dualsense4unix.interface.pacotes import Contexto, rodape
    from hefesto_dualsense4unix.profiles import schema
    from hefesto_dualsense4unix.utils import session as sessao

    enderecos = [_uniq(j).replace(":", "") for j in JOGADORES]
    loader.save_profile(Profile.model_validate({
        "name": "ensaio", "match": {"type": "manual"}, "criado_em": "2026-11-01T10:00:00+00:00",
        "ponte": {"kind": "gamepad", "confirmada_em": "2026-11-03T10:00:00+00:00"},
        "controllers": {m: {"leds": {"lightbar": [n, 2, 3]}} for n, m in enumerate(enderecos, 1)}}))
    sessao.save_last_profile("ensaio")
    sessao.save_active_marker("ensaio")
    destino = tmp_path / "fora.json"
    ligados = [{"uniq": _uniq(3), "player_slot": 1}, {"uniq": _uniq(1), "player_slot": 3}]
    rodape.exportar(Contexto(state={"connected": True}, mesa=[], conectados=ligados, estados={}),
                    {"v": "compartilhar"}, SimpleNamespace(salvar_arquivo=lambda *a, **k: str(destino)))
    texto = destino.read_text(encoding="utf-8")
    assert not set(re.findall(r'"([0-9a-f]{12})"', texto)) & set(enderecos)
    assert '"ponte"' not in texto and "criado_em" not in texto
    luz = {schema.jogador_da_chave(k): v["leds"]["lightbar"][0]
           for k, v in json.loads(texto)["controllers"].items()}
    assert luz == {1: 3, 2: 2, 3: 1, 4: 4}


def test_o_perfil_ilegivel_aparece_com_o_motivo_na_lista_e_no_doctor(pasta: Path) -> None:


    (pasta / "quebrado.json").write_text('{"name": "Q', encoding="utf-8")
    (pasta / "vazio.json").write_text("", encoding="utf-8")
    (pasta / "binario.json").write_bytes(b"\xff\xfe\x00\x01")
    (pasta / "bom.json").write_text(json.dumps({"name": "Bom", "match": {"type": "any"}}))
    assert dict(loader.perfis_ilegiveis()) == {
        "binario.json": "o arquivo não é texto UTF-8", "vazio.json": "o arquivo está vazio",
        "quebrado.json": "o JSON está cortado ou inválido (linha 1, coluna 10)"}
    saida = " ".join(CliRunner().invoke(app, ["profile", "list"]).output.split())
    assert "vazio.json: ilegível: o arquivo está vazio" in saida
    doctor = CliRunner().invoke(app, ["doctor", "--perfis"])
    assert doctor.exit_code == 1 and doctor.output.count("ilegível:") == 3
    assert CliRunner().invoke(app, ["profile", "delete", "vazio", "--yes"]).exit_code == 0
    assert list((pasta / ".historico" / "vazio").glob("*.json"))


@pytest.mark.parametrize("como", ["tela", "religar", "navegacao", "config"])
def test_o_teclado_ligado_por_qualquer_caminho_recebe_a_tabela_do_perfil(
    monkeypatch: pytest.MonkeyPatch, como: str,
) -> None:
    from dataclasses import replace

    from hefesto_dualsense4unix.integrations.uinput_keyboard import (
        SUPPORTED_KEYS,
        UinputKeyboardDevice,
    )
    from hefesto_dualsense4unix.utils.session import ARRANJO_NAVEGACAO

    codigos = tuple(SUPPORTED_KEYS)
    eventos: list[str] = []
    no = SimpleNamespace(emit=lambda ev, v, syn=True: v and eventos.append(codigos[ev[1]]),
                         syn=lambda: None, destroy=lambda: None)
    modulo = SimpleNamespace(Device=lambda *a, **k: no,
                             **{nome: (1, i) for i, nome in enumerate(codigos)})
    monkeypatch.setitem(sys.modules, "uinput", modulo)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.uinput_keyboard.fake_mode_enabled", lambda: False)

    class _Daemon(Daemon):
        def _start_keyboard_emulation(self) -> bool:
            if self._keyboard_device is None and self.config.keyboard_emulation_enabled:
                self._keyboard_device = UinputKeyboardDevice()
                self._keyboard_device.start()
            return self._keyboard_device is not None

        def _stop_keyboard_emulation(self) -> None:
            self._keyboard_device = None

        def set_mouse_emulation(self, *a: Any, **k: Any) -> bool:
            return True

        set_emulation_suppressed = set_mouse_emulation

    loader.save_profile(Profile.model_validate({"name": "F11", "match": {"type": "any"},
                                                "button_actions": {"dpad_up": "KEY_F11"}}))
    d = _Daemon(controller=FakeController(transport="usb"),
                config=DaemonConfig(keyboard_emulation_enabled=False))
    d._mouse_device = SimpleNamespace(set_button_actions=lambda *a: None)
    d._arranjo_do_desktop = ARRANJO_NAVEGACAO
    d.store.set_active_profile("F11")
    if como == "navegacao":
        assert d.definir_o_status_da_navegacao(True, origin="manual")["teclado"] is True
    elif como == "config":
        d.reload_config(replace(d.config, keyboard_emulation_enabled=True))
    else:
        for ligado in ((True, False, True) if como == "religar" else (True,)):
            d.set_keyboard_emulation(ligado)
    d._keyboard_device.dispatch(frozenset({"dpad_up"}))
    assert eventos == ["KEY_F11"]


def test_o_perfil_de_outra_versao_continua_na_lista_sem_mudar_o_arquivo(
    monkeypatch: pytest.MonkeyPatch, pasta: Path,
) -> None:

    espiao = MagicMock()
    monkeypatch.setattr(loader, "logger", espiao)
    monkeypatch.setattr(loader, "_CAMPOS_JA_AVISADOS", set())
    monkeypatch.setattr(loader, "_PRIORIDADES_JA_AVISADAS", set())
    base = {"version": 1, "match": {"type": "criteria", "window_class": ["jogo"]}}
    for nome, extra in (("bom", {}), ("futuro", {"version": 2}), ("alto", {"priority": 999}),
                        ("novo", {"campo_novo": 1, "leds": {"efeito_novo": "x"}})):
        (pasta / f"{nome}.json").write_text(json.dumps({**base, "name": nome, **extra}))
    antes = {a.name: a.read_bytes() for a in pasta.glob("*.json")}
    assert {p.name: p.priority for p in loader.load_all_profiles()} == {
        "bom": 0, "alto": 200, "novo": 0}
    assert loader.perfis_de_versao_mais_nova() == [
        loader.PerfilDeVersaoMaisNova("futuro", "futuro.json", 2)]
    with pytest.raises(loader.PerfilDeVersaoMaisNovaError):
        loader.load_profile("futuro")
    avisos = {c.args[0]: c.kwargs for c in espiao.warning.call_args_list}
    assert avisos["profile_campo_desconhecido"]["campos"] == ["campo_novo", "leds.efeito_novo"]
    assert "profile_prioridade_grampeada" in avisos
    assert {a.name: a.read_bytes() for a in pasta.glob("*.json")} == antes


def test_o_manifesto_regravado_nao_muda_a_assinatura_e_o_jogo_novo_muda(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import os

    from hefesto_dualsense4unix.integrations import jogos_locais

    steamapps = tmp_path / "steamapps"
    steamapps.mkdir()
    monkeypatch.setattr(jogos_locais, "pastas_steamapps", lambda home=None: [steamapps])
    monkeypatch.setattr(jogos_locais, "atalhos_das_contas", lambda home=None: [])
    (steamapps / "appmanifest_9900010.acf").write_text('"AppState"\n{\n}\n')
    antes = jogos_locais.assinatura_da_biblioteca()
    for vez in range(3):
        (steamapps / "t.tmp").write_text(f'"AppState"\n{{\n"x" "{vez}"\n}}\n')
        os.replace(steamapps / "t.tmp", steamapps / "appmanifest_9900010.acf")
        assert jogos_locais.assinatura_da_biblioteca() == antes
    (steamapps / "appmanifest_9900020.acf").write_text('"AppState"\n{\n}\n')
    assert jogos_locais.assinatura_da_biblioteca() != antes


@pytest.mark.parametrize("mascara", ["dualsense", "xbox"])
@pytest.mark.parametrize(("estilo", "esperado"), [
    ("point_and_click", ("desktop", "point_and_click", None)),
    ("visual_novel", ("desktop", "navegacao", None)),
    ("fps", ("gamepad", None, "mascara")), (None, ("gamepad", None, "mascara"))])
def test_o_jogo_sem_mode_segue_o_estilo_e_a_mascara_do_computador(
    mascara: str, estilo: str | None, esperado: tuple,
) -> None:
    from hefesto_dualsense4unix.profiles.manager import o_modo_do_jogo_sem_mode
    from hefesto_dualsense4unix.profiles.schema import ProfileModeConfig

    perfil = Profile.model_validate({"name": "J", "estilo": estilo, "match": {
        "type": "criteria", "window_class": ["steam_app_9942229"]}})
    modo = o_modo_do_jogo_sem_mode(perfil, None, lambda: mascara)
    assert (modo.kind, modo.arranjo, modo.gamepad_flavor) == tuple(
        mascara if x == "mascara" else x for x in esperado)
    escrito = ProfileModeConfig(kind="gamepad")
    assert o_modo_do_jogo_sem_mode(perfil, escrito) is escrito
    if esperado[0] == "desktop":
        assert lifecycle._o_modo_do_jogo_sem_arme(perfil, None) == o_modo_do_jogo_sem_mode(
            perfil, None)


def test_o_leitor_do_jogo_em_cena_le_a_trava_do_lancamento_antes_do_sinal() -> None:
    import time

    from hefesto_dualsense4unix.daemon.subsystems import autoswitch as sub

    agora = int(time.time())
    servico = SimpleNamespace(appid_em_cena=9951101, _pad_travado_pelo_lancamento=(9951202, agora))
    leitor = sub._o_jogo_em_cena_do_servico(servico)
    assert leitor() == 9951202
    for trava in (None, (True, agora), (9951202, "x"), (9951202, agora - 3600)):
        servico._pad_travado_pelo_lancamento = trava
        assert leitor() == 9951101


def test_com_jogo_ativo_o_point_and_click_grava_no_jogo_sem_perfil_novo() -> None:

    from tests.conftest import exigir_gi_real

    exigir_gi_real("o pacote do mapa do controle carrega o GTK")
    from hefesto_dualsense4unix.interface.pacotes import Contexto
    from hefesto_dualsense4unix.interface.pacotes import a13_mapa_do_controle as a13

    loader.save_profile(Profile.model_validate({
        "name": "Jogo", "match": {"type": "manual"}, "priority": 80, "estilo": "point_and_click",
        "mode": {"kind": "desktop", "arranjo": "point_and_click"}}))
    loader.save_profile(Profile.model_validate({
        "name": "Solto", "match": {"type": "manual"}, "button_actions": {"r2": "KEY_J"}}))
    assert maquina.gravar_o_computador({"global": {"mouse": {"point_and_click": "perfil:Solto"}}})
    mesa = _mesa(2)
    ctx = Contexto(state={"active_profile": "Jogo", "mouse_emulation": {"enabled": True}},
                   mesa=mesa, conectados=[{"uniq": m["uniq"]} for m in mesa])
    ponte = MagicMock()
    ponte.resultado.return_value = {"status": "ok"}
    a13._largar()
    try:
        assert a13._chave_do_point_and_click(ctx) == a13.NAV
        assert a13.pacote(ctx)["mesa"]["guarda-em"] == "Jogo"
        a13.mapa_botao(ctx, {"b": "l2"}, ponte)
        a13.mapa_escolher(ctx, {"v": f"{a13.ACAO}:KEY_SPACE"}, ponte)
        a13.mapa_guardar(ctx, {}, ponte)
    finally:
        a13._largar()
    jogo = loader.load_profile("Jogo")
    assert jogo.button_actions == {"r2": "KEY_J", "l2": "KEY_SPACE"}
    assert jogo.mouse.point_and_click == "perfil:Jogo"
    assert sorted(p.name for p in loader.load_all_profiles()) == ["Jogo", "Solto"]
    ponte.profile_reaplicar.assert_called_once_with("Jogo")


@pytest.mark.parametrize("valendo", ["Ficticio07", "Ficticio03"])
def test_remover_o_perfil_que_vale_pergunta_e_passa_ao_do_computador_antes_de_apagar(
    a10: Any, valendo: str,
) -> None:
    for i, nome in enumerate(("Ficticio03", "Ficticio07", loader.NOME_DO_PADRAO)):
        loader.save_profile(Profile(name=nome, match=MatchAny(), priority=100 - i))
    a10._ESCOLHIDO = "Ficticio07"
    no_disco: list[bool] = []
    ponte = _Ponte({"active_profile": loader.NOME_DO_PADRAO})
    ponte.resultado = lambda m, **k: (  # type: ignore[method-assign]
        ponte.chamadas.append((m, k.get("name"))),
        no_disco.append(loader.perfil_em_disco("Ficticio07") is not None), {"status": "ok"})[2]
    with pytest.raises(RuntimeError, match="Apagar “Ficticio07”"):
        a10.remover(_ctx(valendo, 0), {}, ponte)
    assert loader.perfil_em_disco("Ficticio07") is not None and ponte.chamadas == []
    a10.remover(_ctx(valendo, 0), {}, ponte)
    troca = [("profile.switch", loader.NOME_DO_PADRAO)] if valendo == "Ficticio07" else []
    assert ponte.chamadas == [*troca, ("launch_env.refresh", {})]
    assert no_disco == [True] * len(troca)
    assert loader.perfil_em_disco("Ficticio07") is None
    assert loader.perfil_em_disco("Ficticio03") is not None


def test_o_padrao_antigo_do_usuario_muda_de_nome_sem_perder_linha_e_uma_vez_so(
    tmp_path: Path,
) -> None:

    disco = tmp_path / "p"
    disco.mkdir()
    dele = {"name": loader.NOME_ANTIGO_DO_PADRAO, "match": {"type": "any"}, "priority": 1,
            "leds": {"lightbar": [40, 80, 180]},
            "controllers": {"aabbcc000001": {"rumble": {"policy": "max"}}}}
    antigo = disco / loader.ARQUIVO_ANTIGO_DO_PADRAO
    antigo.write_text(json.dumps(dele), encoding="utf-8")
    session.save_last_profile(loader.NOME_ANTIGO_DO_PADRAO)
    assert loader.migrate_default_profile_name(disco) == loader.NOME_DO_PADRAO
    novo = json.loads((disco / loader.ARQUIVO_DO_PADRAO).read_text(encoding="utf-8"))
    assert novo == {**dele, "name": loader.NOME_DO_PADRAO}
    assert json.loads((disco / loader.BACKUP_DO_PADRAO).read_text(encoding="utf-8")) == dele
    assert sorted(p.name for p in disco.glob("*.json")) == [loader.ARQUIVO_DO_PADRAO]
    assert session.load_last_profile() == loader.NOME_DO_PADRAO
    antigo.write_text(json.dumps(dele), encoding="utf-8")
    assert loader.migrate_default_profile_name(disco) is None


CADA_JOGO = "D-2112-CADA-JOGO-ABRE-NO-SEU-MODO"
APPID_DO_JOGO_B = 9912345


def _jogo_b(mode: dict | None = None, ponte: dict | None = None, nome: str = "J") -> Profile:
    return Profile.model_validate({
        "name": nome, "priority": 80, "mode": mode, "ponte": ponte,
        "match": {"type": "criteria", "window_class": [f"steam_app_{APPID_DO_JOGO_B}"]}})


@pytest.mark.parametrize("mascara", ["xbox", "dualsense"])
def test_o_modo_salvo_no_jogo_vence_o_do_computador_e_o_freestyle_vence_todos(
    mascara: str,
) -> None:

    outra = "dualsense" if mascara == "xbox" else "xbox"
    do_jogo = {"kind": "gamepad", "gamepad_flavor": outra}
    jogo = _jogo_b(do_jogo)
    livre = Profile.model_validate({"name": "Freestyle", "match": {"type": "any"}, "mode": do_jogo})
    so_a_ponte = _jogo_b(ponte={"kind": "gamepad", "gamepad_flavor": outra})
    nativo = _jogo_b(ponte={"kind": "native"})
    da_area = _jogo_b(ponte={"kind": "desktop"})
    assert opc.perfil_que_vale(jogo, maquina.ComputadorDeclarado()).mode.gamepad_flavor == outra
    assert maquina.gravar_o_computador({"global": {"mode": {
        "kind": "gamepad", "gamepad_flavor": mascara, "caminho": mascara}}})
    computador = opc.o_computador()
    assert opc.perfil_que_vale(jogo, computador).mode.gamepad_flavor == outra, CADA_JOGO
    da_ponte = opc.perfil_que_vale(so_a_ponte, computador).mode
    assert (da_ponte.kind, da_ponte.gamepad_flavor) == ("gamepad", outra), CADA_JOGO
    assert opc.o_modo_que_vale(nativo, computador).kind == "native", CADA_JOGO
    assert opc.perfil_que_vale(da_area, computador).mode.gamepad_flavor == mascara
    assert opc.perfil_que_vale(_jogo_b(), computador).mode.gamepad_flavor == mascara
    assert opc.perfil_que_vale(livre, computador).mode.gamepad_flavor == outra


def test_o_jogo_sem_mode_abre_na_ponte_confirmada_e_nao_no_modo_do_jogo_anterior(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:

    from hefesto_dualsense4unix.daemon import launch_env as le

    assert maquina.gravar_o_computador({"global": {"mode": {
        "kind": "gamepad", "gamepad_flavor": "xbox", "caminho": "xbox"}}})
    jogo = _jogo_b(ponte={"kind": "gamepad", "gamepad_flavor": "dualsense"})
    (tmp_path / "last_run").write_text(
        f"appid={APPID_DO_JOGO_B}\nepoch=1000\npid=1\n", encoding="utf-8")
    monkeypatch.setattr(le, "launch_env_dir", lambda ensure=False: tmp_path)
    monkeypatch.setattr(le, "materialize_launch_env", lambda daemon: None)
    monkeypatch.setattr(le, "steam_input_appids", lambda path=None: set())
    monkeypatch.setattr(le, "_steam_profiles", lambda d: [(APPID_DO_JOGO_B, jogo)])
    aplicados: list[Any] = []

    def aplicar(mode: Any, *, profile: Any = None, origin: str = "") -> str:
        aplicados.append((mode, origin))
        daemon.config.gamepad_flavor = mode.gamepad_flavor
        return "aplicado"

    daemon = SimpleNamespace(
        config=SimpleNamespace(gamepad_emulation_enabled=True, gamepad_flavor="xbox"),
        _gamepad_device=SimpleNamespace(backend="uhid"), _coop_manager=None,
        controller=SimpleNamespace(), is_native_mode=lambda: False,
        apply_profile_mode=aplicar)
    with structlog.testing.capture_logs() as diario:
        resultado = le.arm_launch_profile(daemon, base_dir=tmp_path, now=1001.0)
    assert [(m.kind, m.gamepad_flavor, o) for m, o in aplicados] == [
        ("gamepad", "dualsense", "launch")], CADA_JOGO
    assert resultado is not None and resultado["ponte_do_carimbo"] is True
    assert resultado["ponte"] == "gamepad/dualsense"
    assert "ponte_confirmada_diverge_do_perfil" not in [r["event"] for r in diario]
    assert opc.o_modo_que_vale(jogo, opc.o_computador()).gamepad_flavor == "dualsense", CADA_JOGO


@pytest.mark.parametrize("transporte", TRANSPORTES)
@pytest.mark.parametrize(("kind", "caminho"), [
    ("gamepad", "dualsense"), ("gamepad", "xbox"), ("native", None)])
def test_o_modo_escolhido_com_jogo_aberto_grava_so_no_jogo_e_sem_jogo_no_computador(
    monkeypatch: pytest.MonkeyPatch, kind: str, caminho: str | None, transporte: str,
) -> None:

    monkeypatch.setattr(launch_env, "steam_input_appids", lambda *_a, **_k: set())
    navegacao = {"kind": "desktop", "gamepad_flavor": None, "caminho": None,
                 "arranjo": None}
    assert maquina.gravar_o_computador({"global": {"mode": navegacao}})
    d = Daemon(controller=FakeController(transport=transporte), config=DaemonConfig())
    for aberto, ativo in ((APPID_DO_JOGO_B, "Jogo B"), (None, "Jogo B"), (None, None)):
        loader.save_profile(_jogo_b(nome="Jogo B"), origem="régua")
        monkeypatch.setattr(launch_env, "launch_session_appid",
                            lambda aberto=aberto, **_k: aberto)
        d.store.set_active_profile(ativo)
        assert d.gravar_o_modo_escolhido(kind, caminho=caminho, porta="controle") == ativo
        modo = opc.o_computador().global_.mode
        no_computador = (modo.kind, modo.caminho)
        if ativo:
            assert no_computador == ("desktop", None), (CADA_JOGO, aberto)
            salvo = loader.load_profile("Jogo B").mode
            assert (salvo.kind, salvo.caminho) == (kind, caminho), CADA_JOGO
        else:
            assert no_computador == (kind, caminho)


def test_o_perfil_corrompido_avisa_uma_vez_e_a_maquina_ilegivel_vai_para_o_lado(
    pasta: Path,
) -> None:


    (pasta / "ruim.json").write_text("[1,", encoding="utf-8")
    arquivo = maquina.caminho_da_maquina()
    arquivo.write_text('{"version": 1, "computador": {"glob', encoding="utf-8")
    with structlog.testing.capture_logs() as diario:
        for _ in range(3):
            loader.load_all_profiles()
            loader.perfil_em_disco("ruim")
        assert maquina.gravar_o_computador({}) and maquina.gravar_o_computador({})
    assert [r["event"] for r in diario].count("profile_invalid") == 1
    assert [p.read_text() for p in arquivo.parent.glob(f"{arquivo.name}.ilegivel-*")] == [
        '{"version": 1, "computador": {"glob']
    assert maquina.carregar_maquina().version == 1


def test_o_perfil_do_jogo_que_nao_entrou_diz_o_campo_exigido_e_o_observado() -> None:
    from hefesto_dualsense4unix.profiles.porque_nao_entrou import (
        frase_do_perfil_que_nao_entrou,
        perfis_que_nao_entraram,
    )

    janela = {"wm_class": "steam_app_9967153", "wm_name": "F", "exe_basename": "wine64-preloader"}
    deste = Profile(name="F3", match=MatchCriteria(window_class=["steam_app_9967153"],
                                                   process_name=["F3.exe", "G.exe"]))
    (achado,) = perfis_que_nao_entraram(janela, [deste, Profile(name="T", match=MatchAny())])
    assert achado.e_regra_deste_jogo and [r.campo for r in achado.reprovados] == ["process_name"]
    frase = frase_do_perfil_que_nao_entrou(achado)
    assert 'O seu perfil "F3" é deste jogo' in frase and "nome do processo" in frase
    assert '"F3.exe" ou "G.exe"' in frase and '"wine64-preloader"' in frase


def test_cada_jogo_do_emulador_ganha_a_regra_da_janela_com_o_titulo() -> None:
    from hefesto_dualsense4unix.integrations.jogos_locais import JogoLocal

    def janela(titulo: str, classe: str = "pcsx2-qt") -> dict:
        return {"wm_class": classe, "wm_name": f"{titulo} | PCSX2", "exe_basename": classe}

    for titulo in ("Okami", "Gran Turismo 4"):
        regra = loader.regra_do_jogo(JogoLocal(appid="", nome=titulo, fonte="emu",
                                               titulo=titulo, janelas=("pcsx2-qt",)))
        assert regra.window_title_regex == loader.titulo_que_casa(titulo)
        assert regra.matches(janela(titulo)) and not regra.matches(janela("Demo"))
        assert not regra.matches(janela(titulo, "firefox"))


def _chave_e_assinatura(indice: bytes, confianca: str) -> tuple[str, bytes]:
    import base64

    from hefesto_dualsense4unix.mods import minisign as ms

    def comprimir(ponto: ms.Ponto) -> bytes:
        inverso = pow(ponto[2], ms._P - 2, ms._P)
        x, y = ponto[0] * inverso % ms._P, ponto[1] * inverso % ms._P
        return int.to_bytes(y | ((x & 1) << 255), 32, "little")

    resumo = hashlib.sha512(bytes(range(32))).digest()
    a = (int.from_bytes(resumo[:32], "little") & ((1 << 254) - 8)) | (1 << 254)
    publica = comprimir(ms.vezes(a, ms.BASE))

    def ed25519(mensagem: bytes) -> bytes:
        r = ms.resumo(resumo[32:], mensagem) % ms.ORDEM
        rr = comprimir(ms.vezes(r, ms.BASE))
        return rr + int.to_bytes((r + ms.resumo(rr, publica, mensagem) * a) % ms.ORDEM, 32, "little")

    ident = bytes(range(1, 9))
    assinatura = ed25519(hashlib.blake2b(indice, digest_size=64).digest())
    linhas = ("untrusted comment: de mentira", base64.b64encode(b"ED" + ident + assinatura).decode(),
              f"trusted comment: {confianca}",
              base64.b64encode(ed25519(assinatura + confianca.encode())).decode())
    return base64.b64encode(b"Ed" + ident + publica).decode(), ("\n".join(linhas) + "\n").encode()


def test_a_ponte_da_comunidade_cria_o_perfil_e_poe_o_jogo_na_lista_do_steam_input(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:

    from hefesto_dualsense4unix.profiles import perfis_da_comunidade as pc

    arquivo = "perfis/steam_app_42/j.json"
    bruto = json.dumps({"name": "J", "version": 1,
                        "match": {"type": "criteria", "window_class": ["steam_app_42"]},
                        "ponte": {"kind": "gamepad", "gamepad_flavor": "xbox",
                                  "steam_input": True}}).encode()
    indice = json.dumps({"formato": 1, "receitas": [], "perfis": [{
        "chave": "steam_app_42", "arquivo": arquivo, "tamanho": len(bruto),
        "sha256": hashlib.sha256(bruto).hexdigest()}]}).encode()
    chave, assinatura = _chave_e_assinatura(indice, "indice 2026-12-05T12:00:00Z")
    monkeypatch.setattr(pc, "CHAVE_PUBLICA", chave)
    servidor = {pc.ARQUIVO_DO_INDICE: indice, arquivo: bruto, pc.ARQUIVO_DA_ASSINATURA: assinatura}
    lista = tmp_path / "lista.txt"
    lista.write_text("# minha\n7\n", encoding="utf-8")
    busca = pc.buscar_o_perfil_da_comunidade(
        "42", baixar=lambda e, teto: servidor[e[len(pc.ENDERECO):]][:teto],
        dest_dir=tmp_path, home=tmp_path / "lar", lista_do_steam_input=lista)
    assert busca.desfecho == "criada" and busca.lista_do_steam_input == "adicionado"
    gravado = json.loads((tmp_path / busca.arquivo).read_text())
    assert gravado["mode"] == {"kind": "gamepad", "gamepad_flavor": "xbox"}
    assert lista.read_text().startswith("# minha\n7\n") and lista.read_text().split()[-1] == "42"


def test_a_chave_do_programa_e_a_que_assina_as_receitas_publicadas() -> None:
    import base64

    from hefesto_dualsense4unix.mods.minisign import conferir_ed25519
    from hefesto_dualsense4unix.profiles import perfis_da_comunidade as pc

    publica = base64.b64decode(pc.CHAVE_PUBLICA)
    assinada = base64.b64decode(
        "RUTyFRrFpe6l0+ZZErTUy43yBGcfdrmQbSm1Q87ZYYFqov9tyWVRRPumB2z+"
        "tdakuY3IG45Afw2Oe29Q+k2URUqduMwg3GlcWwY=")
    da_data = base64.b64decode(
        "ivh9pG8VGV5Na7XHw94fgFoZtmc8u4tNzsHtEXYsX3kElqwF90r9j0RA2jv7"
        "iRSi3NN8s7fKcqlFZ24rmFsaBg==")
    data = b"indice 2026-12-25T10:25:13Z"
    assert assinada[2:10] == publica[2:10]
    assert conferir_ed25519(publica[10:], assinada[10:] + data, da_data)


def test_a_escolha_do_modo_no_jogo_carimba_a_ponte_uma_vez(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.profiles.schema import (
        MatchCriteria,
        PonteConfirmada,
        ProfileModeConfig,
    )

    monkeypatch.setattr(launch_env, "launch_session_appid", lambda **_k: 9924691)
    monkeypatch.setattr(launch_env, "_jogo_na_autoridade", lambda _d: True)
    monkeypatch.setattr(launch_env, "steam_input_appids", lambda *_a, **_k: set())
    loader.save_profile(Profile(
        name="Jogo C", match=MatchCriteria(window_class=["steam_app_9924691"]),
        mode=ProfileModeConfig(kind="gamepad", caminho="dualsense"),
        ponte=PonteConfirmada(kind="gamepad", gamepad_flavor="dualsense",
                              confirmada_por="silencio", confirmada_em="2026-10-01T19:00:00-03:00")),
        origem="régua")
    d = Daemon(controller=FakeController(transport="bt"), config=DaemonConfig())
    d.store.set_active_profile("Jogo C")
    versoes = len(loader.listar_historico("Jogo C"))
    for _ in range(2):
        assert d.gravar_o_modo_escolhido("gamepad", caminho="xbox", porta="ipc") == "Jogo C"
    ponte = loader.load_profile("Jogo C").ponte
    assert (ponte.gamepad_flavor, ponte.confirmada_por) == ("xbox", "escolha_do_usuario")
    assert len(loader.listar_historico("Jogo C")) == versoes + 1


def test_a_politica_de_vibracao_do_perfil_volta_a_de_antes_em_cadeia() -> None:

    d = Daemon(controller=FakeController(), config=DaemonConfig())
    d.config.rumble_policy = "economia"
    d.apply_profile_rumble_policy("max", None)
    d.apply_profile_rumble_policy("custom", 0.5)
    assert (d.config.rumble_policy, d.config.rumble_policy_custom_mult) == ("custom", 0.5)
    d.apply_profile_rumble_policy(None, None)
    assert d.config.rumble_policy == "economia" and not d._rumble_policy_from_profile


def test_o_sensor_desligado_zera_so_a_sua_faixa_na_janela_que_vai_ao_vpad(registro: Any) -> None:
    from hefesto_dualsense4unix.core import physical_report_reader as prr
    from hefesto_dualsense4unix.core.virtual_motion import (
        FAIXA_ACELEROMETRO,
        FAIXA_GIROSCOPIO,
        TAMANHO_DA_JANELA,
    )

    viva = bytes(range(1, TAMANHO_DA_JANELA + 1))
    saidas: list[bytes] = []
    leitor = prr.PhysicalReportReader(path_provider=lambda: None, jogo_aberto=lambda: True,
                                      vpad=SimpleNamespace(forward_motion=lambda j, **_: saidas.append(j)))
    leitor._uniq_aberto = _uniq(1)
    REGISTRO.definir(_uniq(1), giroscopio=False)
    leitor._emit(viva, 1.0)
    assert saidas[-1][FAIXA_GIROSCOPIO] == bytes(6)
    assert saidas[-1][FAIXA_ACELEROMETRO] == viva[FAIXA_ACELEROMETRO]
    assert saidas[-1][12:] == viva[12:] and leitor._last_window == viva


def test_a_sanidade_acusa_o_coringa_por_cima_e_o_empate_so_de_quem_disputa_janela() -> None:
    from hefesto_dualsense4unix.profiles.sanidade import verificar_perfis

    def p(nome: str, prio: int, **m: Any) -> Profile:
        return Profile(name=nome, priority=prio,
                       match=MatchCriteria(**m) if m else MatchAny())

    def regras(*perfis: Profile) -> dict[str, tuple[str, ...]]:
        return {a.regra: a.perfis for a in verificar_perfis(list(perfis))}

    achados = regras(p("desktop_do_usuario", 80), p("f3", 80, window_class=["x"]))
    assert "catch_all_vence_especifico" in achados
    assert "catch_all_vence_especifico" not in regras(p("desktop_do_usuario", 10),
                                                      p("f3", 80, window_class=["x"]))
    assert regras(p("a", 50, window_class=["steam_app_1"]),
                  p("b", 50, window_class=["STEAM_APP_1"]))["prioridades_empatadas"] == ("a", "b")
    assert "prioridades_empatadas" not in regras(p("a", 50, window_class=["steam_app_1"]),
                                                 p("b", 50, window_class=["steam_app_2"]))


def test_o_modo_do_perfil_espera_a_trava_do_gesto_manual_e_entra_uma_vez(
        monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.daemon.state_store import MANUAL_PROFILE_LOCK_SEC
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import EMU_APLICADO

    agora = [10_000.0]
    monkeypatch.setattr(lifecycle.time, "monotonic", lambda: agora[0])
    d = lifecycle.Daemon(controller=FakeController(), config=lifecycle.DaemonConfig())
    feitos: list[Any] = []
    monkeypatch.setattr(d, "set_gamepad_emulation_desfecho",
                        lambda on, flavor=None, *, origin="": feitos.append((flavor, origin))
                        or EMU_APLICADO)
    d._emu_manual_ts = agora[0]
    d.config.gamepad_emulation_enabled = True
    d._gamepad_device = SimpleNamespace(flavor="xbox")
    perfil = Profile.model_validate({"name": "J", "match": {"type": "criteria",
                                     "window_class": ["steam_app_9931993"]}, "priority": 80,
                                     "mode": {"kind": "gamepad", "gamepad_flavor": "dualsense"}})
    d.store.set_active_profile("J")
    assert d.apply_profile_mode(perfil.mode, profile=perfil, origin="autoswitch") == \
        "adiado_lock_manual"
    agora[0] += MANUAL_PROFILE_LOCK_SEC - 1
    d._drenar_modo_pendente()
    assert feitos == [] and d._mode_pendente is not None
    agora[0] += 2
    for _ in range(3):
        d._drenar_modo_pendente()
    assert feitos == [("dualsense", "profile")] and d._mode_pendente is None


def _secao_do_modo(chave: str) -> dict[str, Any]:
    return {"native": {"kind": "native"},
            "navegacao": {"kind": "desktop", "arranjo": "navegacao"}}.get(
        chave, {"kind": "gamepad", "gamepad_flavor": chave, "caminho": chave})


def _o_daemon_no_modo(chave: str) -> Daemon:
    d = Daemon(controller=FakeController(), config=DaemonConfig())
    if chave == "native":
        d._native_mode = True
        d.store.set_native_mode_active(True, origin="manual")
    elif chave == "navegacao":
        d._arranjo_do_perfil = "navegacao"
    else:
        d._gamepad_device = SimpleNamespace(flavor=chave)
        d.config.gamepad_emulation_enabled = True
        d.config.gamepad_caminho = d.config.gamepad_flavor = chave
    return d


@pytest.mark.parametrize(("em_vigor", "guardado"), [
    ("dualsense", "xbox"), ("xbox", "dualsense"), ("native", "xbox"), ("navegacao", "dualsense")])
def test_ligar_e_desligar_o_freestyle_nao_troca_o_modo_nem_o_modo_guardado_no_perfil_que_volta(
    monkeypatch: pytest.MonkeyPatch, em_vigor: str, guardado: str,
) -> None:
    from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
    from hefesto_dualsense4unix.profiles.manager import gerente_do_daemon
    from hefesto_dualsense4unix.profiles.schema import ProfileModeConfig

    for nome, regra in ((loader.NOME_DO_PADRAO, {"type": "any"}),
                        ("Avatar", {"type": "criteria", "window_class": ["steam_app_9948488"]})):
        loader.save_profile(Profile.model_validate(
            {"name": nome, "match": regra, "mode": _secao_do_modo(guardado)}), origem="régua")
    session.save_last_profile("Avatar")
    d = _o_daemon_no_modo(em_vigor)
    pedidos: list[Any] = []
    monkeypatch.setattr(d, "apply_profile_mode", lambda mode, **_k: pedidos.append(mode) or "aplicado")
    server = IpcServer(controller=d.controller, store=d.store,
                       profile_manager=gerente_do_daemon(d, store=d.store), daemon=d)

    assert asyncio.run(server._handle_freestyle_set({"ligado": True}))["freestyle_ligado"] is True
    assert asyncio.run(server._handle_freestyle_set({"ligado": False}))["freestyle_ligado"] is False

    vale = ProfileModeConfig.model_validate(_secao_do_modo(em_vigor))
    assert pedidos == [vale, vale]
    assert loader.load_profile(loader.NOME_DO_PADRAO).mode == vale
    assert loader.load_profile("Avatar").mode == ProfileModeConfig.model_validate(
        _secao_do_modo(guardado))


def test_desligar_o_freestyle_depois_do_jogo_volta_ao_ultimo_jogo_e_nao_a_escolha_antiga() -> None:
    from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
    from hefesto_dualsense4unix.profiles.manager import ProfileManager

    loader.save_profile(Profile(name=loader.NOME_DO_PADRAO, match=MatchAny()), origem="régua")
    for nome, appid in (("Avatar", 9948488), ("Outro Jogo", 9948489)):
        loader.save_profile(Profile(name=nome, priority=80, match=MatchCriteria(
            window_class=[f"steam_app_{appid}"])))
    controle = FakeController()
    controle.connect()
    store = StateStore()
    gerente = ProfileManager(controller=controle, store=store)
    server = IpcServer(controller=controle, store=store, profile_manager=gerente, daemon=None)
    gerente.activate("Avatar", origin="manual")
    session.lembrar_o_ultimo_jogo("Outro Jogo")

    asyncio.run(server._handle_freestyle_set({"ligado": True}))
    asyncio.run(server._handle_freestyle_set({"ligado": False}))

    assert store.active_profile == "Outro Jogo"
    assert session.o_nome_que_o_boot_restaura(
        freestyle_ligado=False, appid_em_cena=None) == "Outro Jogo"


def test_o_freestyle_desligado_nao_entra_pelo_lancamento_nem_pelo_reaplicar() -> None:
    from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
    from hefesto_dualsense4unix.profiles.manager import OFreestyleDesligadoError, ProfileManager

    loader.save_profile(Profile(name=loader.NOME_DO_PADRAO, match=MatchAny()), origem="régua")
    loader.save_profile(Profile(name="Avatar", priority=80,
                                match=MatchCriteria(window_class=["steam_app_9948488"])))
    session.save_freestyle_ligado(False)
    controle = FakeController()
    controle.connect()
    store = StateStore()
    gerente = ProfileManager(controller=controle, store=store)
    server = IpcServer(controller=controle, store=store, profile_manager=gerente, daemon=None)
    gerente.activate("Avatar", origin="manual")
    with pytest.raises(OFreestyleDesligadoError):
        gerente.activate(loader.NOME_DO_PADRAO, origin="launch")
    with pytest.raises(OFreestyleDesligadoError):
        asyncio.run(server._handle_profile_reaplicar({"name": loader.NOME_DO_PADRAO}))
    assert store.active_profile == "Avatar"


@pytest.mark.parametrize("segura", ["nada", "trava", "nativo", "jogo"])
def test_o_controle_conectado_ativa_o_perfil_de_evento_so_sem_quem_segure(segura: str) -> None:

    from hefesto_dualsense4unix.core.events import EventBus
    from hefesto_dualsense4unix.daemon.subsystems.eventos_do_perfil import EventosDoPerfil

    store = MagicMock(active_profile="Navegação", native_mode_active=segura == "nativo")
    store.manual_profile_lock_active.return_value = segura == "trava"
    daemon = SimpleNamespace(bus=EventBus(), store=store,
                             appid_em_cena=9924912 if segura == "jogo" else None)
    ativados: list[str] = []

    async def ativar(nome: str) -> None:
        ativados.append(nome)

    perfis = [Profile(name=n, match=MatchManual(), alvo="eventos", evento=e, priority=p)
              for n, e, p in (("A", "controle_conectado", 0), ("B", "controle_conectado", 5),
                              ("C", "cena", 9))]
    motor = EventosDoPerfil(daemon, ativar, lambda: perfis)
    assert asyncio.run(motor.ao_conectar()) is (segura == "nada")
    assert ativados == (["B"] if segura == "nada" else [])


def test_o_que_vale_junta_campo_a_campo_o_jogo_por_cima_do_computador() -> None:

    with pytest.raises(ValueError, match="do jogo"):
        maquina.gravar_o_computador(
            {"controles": {"aabbcc000002": {"remapeamento": {"cross": "circle"}}}})
    assert maquina.gravar_o_computador({
        "global": {"leds": {"lightbar": [10, 20, 200], "lightbar_brightness": 0.5},
                   "rumble": {"policy": "max"}, "button_actions": {"cross": "KEY_ENTER"}}})
    jogo = Profile.model_validate({"name": "X", "match": {"type": "criteria",
                                   "window_class": ["x"]}, "leds": {"lightbar": [255, 0, 0]},
                                   "button_actions": {"circle": "KEY_ESC"}})
    vista = opc.perfil_que_vale(jogo, opc.o_computador())
    assert (vista.leds.lightbar, vista.leds.lightbar_brightness) == ((255, 0, 0), 0.5)
    assert vista.rumble.policy == "max"
    assert vista.button_actions == {"cross": "KEY_ENTER", "circle": "KEY_ESC"}


def test_o_efeito_do_computador_vale_sem_perfil_e_no_freestyle_e_a_forca_em_todos() -> None:
    dele = "aabbcc000002"
    assert maquina.gravar_o_computador({"controles": {dele: {"rumble": {
        "efeito_haptico": "motor_de_epoca", "efeito_imersao": "batida", "haptica": 40,
        "motor_forte_pct": 50}}}})
    jogo, freestyle = (Profile.model_validate({"name": n, "match": {"type": "manual"}})
                       for n in ("X", loader.NOME_DO_PADRAO))
    for vista, vale in ((opc.o_que_vale(jogo), False), (opc.o_que_vale(freestyle), True),
                        (opc.o_perfil_sem_perfil_ativo(), True)):
        rumble = vista.controllers[dele].rumble
        assert (rumble.haptica, rumble.motor_forte_pct) == (40, 50)
        assert (rumble.efeito_haptico, rumble.efeito_imersao) == (
            ("motor_de_epoca", "batida") if vale else (None, None))


def test_com_o_freestyle_ligado_a_janela_do_jogo_nao_troca_e_apagado_troca() -> None:

    loader.save_profile(Profile(name=loader.NOME_DO_PADRAO, match=MatchAny()))
    loader.save_profile(Profile(name="F7", priority=80,
                                match=MatchCriteria(window_class=["steam_app_9931993"])))
    controle = FakeController()
    controle.connect()
    store = StateStore()
    gerente = ProfileManager(controller=controle, store=store)
    gerente.activate(loader.NOME_DO_PADRAO, origin="manual")
    vigia = AutoSwitcher(manager=gerente, window_reader=lambda: {}, store=store)
    jogo = {"wm_class": "steam_app_9931993", "wm_name": "F7"}
    for t in (31.0, 31.6, 60.0):
        vigia._tick(jogo, t)
    assert (store.active_profile, store.freestyle_ligado) == (loader.NOME_DO_PADRAO, True)
    gerente.apagar_o_freestyle(None)
    for t in (61.0, 61.6):
        vigia._tick(jogo, t)
    assert store.active_profile == "F7"


def test_o_degrau_caro_alinha_o_modo_sem_carimbar_a_ponte() -> None:
    from hefesto_dualsense4unix.integrations import ponte_escada as pe
    from hefesto_dualsense4unix.integrations import ponte_tentativa as pt

    d = SimpleNamespace()
    setattr(d, pt.ATRIBUTO_DA_TENTATIVA, pt.Tentativa(
        appid=9900099, epoch=1000, degrau=pe.ESCADA[1], ultimo_gesto=0.0, viu_o_jogo=True,
        gestos=2))
    passo = pt.avancar_por_gesto(d, jogo_vivo=True, agora=1.0)
    assert passo.motivo == pt.PASSO_ESCADA_ACABOU and passo.pulados and pt.em_curso(d) is None
    tique = pt.tique(d, jogo_vivo=True, agora=1.0)
    assert (tique.alinhar, tique.carimbar) == (pe.ESCADA[1].ponte, None)


@pytest.mark.parametrize("vivo", [9949958, None])
def test_a_janela_de_fora_so_tira_o_perfil_do_jogo_quando_ele_fecha(vivo: int | None) -> None:

    for nome, classe, prio in (("f4", "steam_app_9949958", 97), ("kodi", "kodi", 50)):
        loader.save_profile(Profile(name=nome, priority=prio,
                                    match=MatchCriteria(window_class=[classe])))
    controle = FakeController()
    controle.connect()
    store = StateStore()
    sw = AutoSwitcher(manager=ProfileManager(controller=controle, store=store),
                      window_reader=lambda: {}, store=store, jogo_vivo_reader=lambda: vivo)
    for t in (0.0, 1.0):
        sw._tick({"wm_class": "steam_app_9949958", "wm_name": "F4"}, t)
    for i in range(20):
        sw._tick({"wm_class": "kodi", "wm_name": "Kodi"}, 1.5 + i / 2)
    assert store.active_profile == ("f4" if vivo else "kodi")


def test_a_ponte_confirmada_compara_modo_mascara_e_steam_input_e_recusa_mascara_solta() -> None:
    from pydantic import ValidationError

    from hefesto_dualsense4unix.profiles.schema import PonteConfirmada, ProfileModeConfig

    ponte = PonteConfirmada(kind="gamepad", gamepad_flavor="dualsense", steam_input=True)
    modo = ProfileModeConfig(kind="gamepad", gamepad_flavor="dualsense")
    assert ponte.mesma_ponte(modo, na_allowlist=True)
    assert not ponte.mesma_ponte(modo, na_allowlist=False)
    assert not ponte.mesma_ponte(ProfileModeConfig(kind="gamepad", gamepad_flavor="xbox"),
                                 na_allowlist=True)
    with pytest.raises(ValidationError, match="só vale com kind='gamepad'"):
        PonteConfirmada(kind="native", gamepad_flavor="xbox")


def test_o_terror_duplica_o_som_e_abre_o_microfone_menos_onde_ha_fone() -> None:
    from hefesto_dualsense4unix.profiles.manager import PontesDoSom, ProfileManager
    from hefesto_dualsense4unix.profiles.schema import MODO_AUTOMATICO

    mesa = [_uniq(j) for j in JOGADORES]
    fontes: list[Any] = []
    abertos: list[str] = []
    som: list[Any] = []
    pontes = PontesDoSom(conectados=lambda: list(mesa), fone=lambda u: u == mesa[1],
                         jogo_no_alto_falante=lambda u: False,
                         escolher_a_fonte=lambda u, f: fontes.append((u, f)) or True,
                         abrir_o_microfone=lambda u: abertos.append(u) or True, do_estilo={})
    gerente = ProfileManager(controller=FakeController(), store=StateStore(),
                             speaker_applier=lambda v, m, *, uniq=None, **_k: som.append(uniq)
                             or True, mic_applier=lambda *a, **k: True, som_do_estilo=pontes)
    relato = gerente.apply_som_do_estilo(Profile(name="t", match=MatchAny(), estilo="terror",
                                                 controles_modo=MODO_AUTOMATICO))
    assert abertos == mesa and som == [u for u in mesa if u != mesa[1]]
    assert (mesa[1], "mix") not in fontes and relato[f"som_estilo:{mesa[1]}"] == "ignorado_com_fone"


def test_o_layout_do_ds4windows_vira_botoes_luz_e_zona_morta_no_perfil() -> None:
    from hefesto_dualsense4unix.integrations import layout_de_outro_programa as lop

    def xml(corpo: str) -> str:
        return f'<?xml version="1.0"?>\n<DS4Windows>{corpo}</DS4Windows>'

    base = {"name": "J", "version": 1, "match": {"type": "any"}}
    layout = lop.layout_do_ds4windows(xml(
        "<Color>10,200,30</Color><LSDeadZone>13</LSDeadZone><Control><Button>"
        "<Cross>B Button</Cross><Circle>A Button</Circle></Button></Control>"))
    perfil = Profile.model_validate(layout.aplicar(base))
    assert perfil.remapeamento == {"cross": "circle", "circle": "cross"}
    assert (perfil.leds.lightbar, perfil.analogicos.zona_morta) == ((10, 200, 30), 10)
    gatilho = '<Control><Button><Cross Trigger="5">B Button</Cross></Button></Control>'
    assert lop.layout_do_ds4windows(xml(gatilho)).vazio


def test_o_rodape_e_o_boot_dao_o_mesmo_perfil_e_o_ultimo_jogo_vence_a_escolha() -> None:
    from hefesto_dualsense4unix.daemon.connection import _o_nome_que_o_boot_restaura
    from hefesto_dualsense4unix.interface.pacotes import rodape

    for nome, classe in (("Azahar", "zathura"), ("Avatar", "steam_app_2")):
        loader.save_profile(Profile(name=nome, match=MatchCriteria(window_class=[classe])))
    session.save_last_profile("Azahar")
    session.save_freestyle_ligado(False)
    for esperado in ("Azahar", "Avatar"):
        if esperado == "Avatar":
            session.lembrar_o_ultimo_jogo("Avatar")
        assert rodape.perfil_do_rodape(None) == esperado
        assert _o_nome_que_o_boot_restaura(None, appid_em_cena=None) == esperado
    assert rodape.perfil_do_rodape({"active_profile": "Azahar"}) == "Azahar"


def _atalho(menu: Path, nome: str, resto: str) -> None:
    menu.mkdir(parents=True, exist_ok=True)
    (menu / f"{nome}.desktop").write_text(
        f"[Desktop Entry]\nName={nome}\nCategories=Game;\n{resto}\n", encoding="utf-8")


def _troca(janela: dict[str, str]) -> tuple[AutoSwitcher, StateStore]:
    controle, store = FakeController(), StateStore()
    controle.connect()
    return AutoSwitcher(manager=ProfileManager(controller=controle, store=store),
                        window_reader=lambda: janela, store=store), store


def test_o_atalho_do_lancador_nao_vira_perfil_e_o_jogo_que_ele_abre_vira(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.daemon.subsystems import identidade_do_jogo as ij
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    menu = tmp_path / ".local/share/applications"
    _atalho(menu, "Abre Jogos", "StartupWMClass=abre-jogos\nMimeType=x-scheme-handler/abre;")
    _atalho(menu, "Loja", "StartupWMClass=Rare")
    _atalho(menu, "minigalaxy", "Exec=/opt/loja")
    jogo = censo.JogoDoLancador(chave="j", nome="Jogo de Mentira", janela="jogo-de-mentira")
    monkeypatch.setattr(censo, "leitura_das_chaves_de_janela",
                        lambda lar=None: ([("Abre Jogos", jogo)], True))
    assert loader.semear_perfis_dos_jogos(home=tmp_path).criados == ("jogo_de_mentira.json",)
    monkeypatch.setattr(ij, "_jogos_do_caderno", lambda: loader._ler_as_fontes_dos_jogos(tmp_path)[0])
    assert [ij.e_janela_de_jogo(None, c) for c in ("abre-jogos", "jogo-de-mentira")] == [False, True]
    sw, store = _troca({})
    for vez, (classe, ultimo) in enumerate((("abre-jogos", None), ("jogo-de-mentira", "Jogo de Mentira"))):
        for t in (vez, vez + 0.6):
            sw._tick({"wm_class": classe, "wm_name": "J"}, t)
        assert (store.active_profile, session.o_ultimo_jogo()) == (ultimo, ultimo)


def test_o_perfil_semeado_do_lancador_sai_com_copia_e_o_editado_fica(tmp_path: Path) -> None:
    from hefesto_dualsense4unix.integrations.jogos_locais import JogoLocal

    menu, pasta = tmp_path / ".local/share/applications", loader.profiles_dir(ensure=True)
    nascidos = [JogoLocal(appid="", nome=nome, fonte="desktop", chave=classe)
                for nome, classe in (("Abre Jogos", "abre-jogos"), ("Outro Abre", "outro-abre"))]
    for jogo in nascidos:
        _atalho(menu, jogo.nome, f"StartupWMClass={jogo.chave}\nMimeType=x-scheme-handler/a;")
    assert len(loader.semear_perfis_dos_jogos(jogos=nascidos).criados) == 2
    semeado = (pasta / "abre_jogos.json").read_bytes()
    loader.save_profile(loader.load_profile("Outro Abre").model_copy(update={"priority": 70}))
    session.lembrar_o_ultimo_jogo("Abre Jogos")
    sw, store = _troca({"wm_class": "terminal"})
    sw.manager.activate("Abre Jogos", origin="system")
    loader.semear_perfis_dos_jogos(home=tmp_path)
    assert sorted(a.name for a in pasta.glob("*abre*.json")) == ["outro_abre.json"]
    assert [c.read_bytes() for c in (pasta / ".historico/abre_jogos").glob("*.json")] == [semeado]
    assert (session._ultimo_jogo_cru(), loader.perfis_de_jogo_semeados()) == (None, {})
    sw._tick(sw._ler_fora_do_laco(), 0.0)
    assert store.active_profile is None


def _feito_a_mao(nome: str, janelas: list[str], **regra: object) -> None:
    loader.save_profile(Profile(name=nome, priority=60,
                                match=MatchCriteria(window_class=janelas, **regra)))


def _de_lancador(nome: str, chave: str) -> object:
    from hefesto_dualsense4unix.integrations.jogos_locais import JogoLocal

    return JogoLocal(appid="", nome=nome, fonte="lancador", lancador="Monta",
                     chave=f"org.exemplo.{chave}", jogo=f"jogo:monta:{chave.lower()}")


def test_o_perfil_que_ja_casa_a_janela_do_jogo_de_lancador_e_o_dono_dele() -> None:
    pasta, jogo = loader.profiles_dir(ensure=True), _de_lancador("Jogo de Nome Comprido", "Jogo")
    _feito_a_mao("Meu Jogo", ["janela-antiga", "org.exemplo.Jogo"])
    antes = (pasta / "meu_jogo.json").read_bytes()
    for _ in range(2):
        assert loader.semear_perfis_dos_jogos(jogos=[jogo]).criados == ()
    assert [(a.name, a.read_bytes()) for a in pasta.glob("*.json")] == [("meu_jogo.json", antes)]
    assert loader.jogo_do_perfil(loader.load_profile("Meu Jogo"), [jogo]) == "jogo:monta:jogo"
    sw, store = _troca({})
    for t in (0.0, 0.6):
        sw._tick({"wm_class": "org.exemplo.Jogo", "wm_name": "J"}, t)
    assert store.active_profile == "Meu Jogo"


def test_o_perfil_de_outra_janela_de_titulo_ou_de_processo_nao_e_o_dono_do_jogo() -> None:
    jogo = _de_lancador("Jogo de Nome Comprido", "Jogo")
    _feito_a_mao("De Outra Janela", ["org.exemplo.Outro"])
    _feito_a_mao("De Um Titulo", ["org.exemplo.Jogo"], window_title_regex="Fase 2")
    _feito_a_mao("De Um Processo", ["org.exemplo.Jogo"], process_name=["jogo.exe"])
    [linha] = loader.semear_perfis_dos_jogos(jogos=[jogo]).linhas
    assert (linha.desfecho, linha.arquivo) == ("criado", "jogo_de_nome_comprido.json")
    for nome in ("De Outra Janela", "De Um Titulo", "De Um Processo"):
        assert loader.jogo_do_perfil(loader.load_profile(nome), [jogo]) == ""


def test_o_perfil_so_da_janela_do_jogo_ganha_do_que_a_tem_entre_outras() -> None:
    um, dois = _de_lancador("Jogo Um", "Um"), _de_lancador("Jogo Dois", "Dois")
    _feito_a_mao("A Dos Dois", ["org.exemplo.Um", "org.exemplo.Dois"])
    _feito_a_mao("So Do Dois", ["org.exemplo.Dois"])
    donos = loader._donos_dos_jogos(loader.profiles_dir(), [um, dois])
    assert (donos["jogo:monta:um"], donos["jogo:monta:dois"]) == ("a_dos_dois.json",
                                                                 "so_do_dois.json")
    assert loader.semear_perfis_dos_jogos(jogos=[um, dois]).criados == ()
    assert loader.jogo_do_perfil(loader.load_profile("A Dos Dois"), [dois, um]) == "jogo:monta:dois"


def test_o_jogo_que_mudou_de_janela_segue_com_o_perfil_dele(tmp_path: Path) -> None:
    menu, pasta = tmp_path / ".local/share/applications", loader.profiles_dir(ensure=True)
    _atalho(menu, "Jogo de Mentira", "StartupWMClass=nome-velho")
    assert loader.semear_perfis_dos_jogos(home=tmp_path).criados == ("jogo_de_mentira.json",)
    editado = loader.load_profile("Jogo de Mentira").model_copy(update={"estilo": "aventura"})
    loader.save_profile(editado)
    antes = (pasta / "jogo_de_mentira.json").read_bytes()
    (menu / "Jogo de Mentira.desktop").unlink()
    _atalho(menu, "Jogo de Mentira", "StartupWMClass=org.exemplo.Novo")
    for desfecho in ("reapontado", "ja_semeado"):
        [linha] = loader.semear_perfis_dos_jogos(home=tmp_path).linhas
        assert (linha.desfecho, linha.arquivo) == (desfecho, "jogo_de_mentira.json")
    perfil = loader.load_profile("Jogo de Mentira")
    assert perfil.estilo == "aventura"
    assert perfil.match.window_class == ["nome-velho", "org.exemplo.Novo"]
    copias = [c.read_bytes() for c in (pasta / ".historico/jogo_de_mentira").glob("*.json")]
    assert antes in copias
    sw, store = _troca({})
    for t in (0.0, 0.6):
        sw._tick({"wm_class": "org.exemplo.Novo", "wm_name": "J"}, t)
    assert store.active_profile == "Jogo de Mentira"


@pytest.mark.parametrize("match", [
    {"type": "any"},
    {"type": "criteria", "window_class": ["outro-jogo"]},
    {"type": "criteria", "window_class": ["x"], "window_title_regex": "Fase"},
    {"type": "criteria", "window_class": ["x"], "process_name": ["x"]},
])
def test_o_perfil_que_nao_e_do_jogo_que_mudou_nao_ganha_a_janela(
        tmp_path: Path, match: dict[str, object]) -> None:
    menu, pasta = tmp_path / ".local/share/applications", loader.profiles_dir(ensure=True)
    _atalho(menu, "Outro", "StartupWMClass=outro-jogo")
    _atalho(menu, "Jogo de Mentira", "StartupWMClass=org.exemplo.Novo")
    alvo = pasta / "jogo_de_mentira.json"
    alvo.write_text(json.dumps({"name": "Jogo de Mentira", "match": match}), encoding="utf-8")
    antes = alvo.read_bytes()
    linhas = loader.semear_perfis_dos_jogos(home=tmp_path).linhas
    assert "nome_ocupado" in [x.desfecho for x in linhas] and alvo.read_bytes() == antes


def test_o_jogo_conhecido_que_registra_link_ganha_perfil_e_o_programa_desconhecido_nao(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo
    from hefesto_dualsense4unix.integrations import jogos_locais, quem_o_jogo_le

    share, steam = tmp_path / ".local/share", tmp_path / ".local/share/Steam/steamapps"
    nomes, pasta = ("Jogo da Loja", "Jogo do Catalogo", "Abre Jogos"), loader.profiles_dir(ensure=True)
    for nome in nomes:
        _atalho(share / "applications", nome, f"StartupWMClass={nome[-4:]}\nExec=/{nome[-4:]}\n"
                "MimeType=x-scheme-handler/a;")
    steam.mkdir(parents=True)
    (steam / "appmanifest_9912345.acf").write_text(
        '"AppState"\n{\n"appid" "9912345"\n"name" "Jogo da Loja"\n}\n', encoding="utf-8")
    monkeypatch.setattr(jogos_locais, "atalhos_de_fora",
                        lambda home=None: [SimpleNamespace(appid="9912346", nome="Abre Jogos")])
    do_catalogo = censo.JogoDoLancador("j", "Jogo do Catálogo", instalado=True)
    monkeypatch.setattr(censo, "biblioteca_de", lambda nome, lar=None: censo.BibliotecaDoLancador(
        nome, censo.LIDO, None, [do_catalogo]))
    _atalho(share / "applications", "Emulador Puro", "StartupWMClass=puro\nCategories=Game;Emulator;")
    antes = [jogos_locais.JogoLocal("", "Jogo da Loja", "desktop", chave="Loja"),
             jogos_locais.JogoLocal("", "Emulador Puro", "desktop", chave="puro"),
             jogos_locais.JogoLocal("9912346", "Abre Jogos", "steam")]
    assert len(loader.semear_perfis_dos_jogos(jogos=antes).criados) == 3
    vdf = steam / "libraryfolders.vdf"
    for fora_do_ar, ficam in ((True, 4), (False, 2)):
        vdf.write_text(f'"path" "{tmp_path / "disco"}"\n' if fora_do_ar else "", encoding="utf-8")
        loader.semear_perfis_dos_jogos(home=tmp_path)
        assert len(list(pasta.glob("*.json"))) == ficam
    assert sorted(a.name for a in pasta.glob("*.json")) == ["jogo_da_loja.json", "jogo_do_catalogo.json"]
    monkeypatch.setenv("XDG_DATA_HOME", str(share))
    monkeypatch.setattr(jogos_locais, "jogos_de_janela_prontos",
                        lambda: loader._ler_as_fontes_dos_jogos(tmp_path)[0])
    for pid, nome in enumerate(nomes):
        (tmp_path / f"proc/{pid}").mkdir(parents=True)
        (tmp_path / f"proc/{pid}/cmdline").write_text(f"/{nome[-4:]}\0")
    assert [quem_o_jogo_le._abre_links(str(tmp_path / "proc"), pid) for pid in range(3)] == [
        False, False, True]


def _extensao(nome: str, tipos: list[str], **lancador: object) -> None:
    from hefesto_dualsense4unix.mods import instalador

    lg, mod = instalador.Lugares.do_xdg(), "extensao-ficticia"
    (lg.codigo / mod).mkdir(parents=True)
    (lg.codigo / mod / "servico.py").write_text("", encoding="utf-8")
    (lg.codigo / mod / "hefesto-mod.json").write_text(json.dumps({
        "id": mod, "nome": nome, "versao": "0.1", "api": ">=1,<3", "licenca": "MIT",
        "tipos": tipos, "permissoes": ["lancador"] if lancador else [],
        **({"processo": {"executar": ["python3", "servico.py"]}} if "processo" in tipos else {}),
        **({"lancador": {"rotulo": nome, **lancador}} if lancador else {})}), encoding="utf-8")
    instalador.gravar_registro(lg.registro, {mod: instalador.Entrada(
        id=mod, nome=nome, versao="0.1", origem="local", endereco="/x", ligada=bool(lancador),
        permissoes_aceitas=["lancador"] if lancador else [])})


@pytest.mark.parametrize("caso", ["porta", "leitor", "emulador", "mod"])
def test_da_extensao_so_entram_os_jogos_cada_um_com_o_nome_dele(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caso: str) -> None:
    from hefesto_dualsense4unix.daemon.subsystems import identidade_do_jogo as ij
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo
    from hefesto_dualsense4unix.integrations.jogos_locais import JogoLocal
    from hefesto_dualsense4unix.mods import porta
    from hefesto_dualsense4unix.profiles import jogo_desinstalado

    menu, pasta = tmp_path / ".local/share/applications", loader.profiles_dir(ensure=True)
    _atalho(menu, "Extensao Ficticia", "StartupWMClass=ficticia-qt")
    if caso == "emulador":
        _atalho(menu, "Outro Emulador", "StartupWMClass=outro-qt\nCategories=Game;Emulator;")
    emuladores = [JogoLocal("", nome, "desktop", chave=classe) for nome, classe in (
        ("Extensao Ficticia", "ficticia-qt"), ("Outro Emulador", "outro-qt"))]
    assert len(loader.semear_perfis_dos_jogos(jogos=emuladores).criados) == 2
    loader.save_profile(loader.load_profile("Outro Emulador").model_copy(update={"priority": 70}))
    jogos = [{"chave": c, "nome": n, "abrir": ["ficticia"], "titulo_do_jogo": n, "janela": (
        "ficticia-qt" if caso == "emulador" else f"janela-{c}")} for c, n in (("a", "Jogo Um"), ("b", "Jogo Dois"))]
    leitor = {} if caso == "porta" else {"leitor": {"executar": ["python3", "servico.py"]}}
    monkeypatch.setattr(censo, "ler_por_processo", lambda ler, **k: censo.biblioteca_da_porta("F", jogos))
    monkeypatch.setattr(censo, "_JOGOS_DA_PORTA", {})
    if caso == "mod":
        _extensao("Extensão Ficticia", ["processo"])
    else:
        _extensao("Extensao Ficticia", ["lancador", *(["processo"] if caso == "porta" else [])],
                  comandos=["ficticia"], janelas=["ficticia-qt"], **leitor)
    monkeypatch.setattr(jogo_desinstalado, "_DOS_LANCADORES", lambda: ())

    def assinaturas() -> tuple[object, ...]:
        return jogo_desinstalado.assinatura_da_semeadura(), censo.assinatura_das_bibliotecas()

    vistas = assinaturas()
    if caso == "porta":
        sessao = SimpleNamespace(permissoes={"lancador"}, comandos=frozenset({"ficticia"}), mod_id="extensao-ficticia")
        porta.Porta._jogos_do_lancador(SimpleNamespace(_jogos_dos_lancadores={}), sessao, {"jogos": jogos})
        assert all(depois != antes for depois, antes in zip(assinaturas(), vistas, strict=True))
    if caso == "leitor":
        (menu / "Extensao Ficticia.desktop").unlink()
    loader.semear_perfis_dos_jogos(home=tmp_path)
    dela = [] if caso == "mod" else ["jogo_dois.json", "jogo_um.json"]
    assert sorted(a.name for a in pasta.glob("*.json")) == [*dela, "outro_emulador.json"]
    assert [loader.load_profile(a[:-5]).name for a in dela] == ["Jogo Dois", "Jogo Um"][:len(dela)]
    assert list((pasta / ".historico/extensao_ficticia").glob("*.json"))
    monkeypatch.setattr(ij, "_jogos_do_caderno", lambda: loader._ler_as_fontes_dos_jogos(tmp_path)[0])
    assert ij.e_janela_de_jogo(None, "ficticia-qt") is (caso in ("porta", "emulador"))
    semeados = loader.perfis_de_jogo_semeados()
    monkeypatch.setattr(censo, "_JOGOS_DA_PORTA", {})
    loader.semear_perfis_dos_jogos(home=tmp_path)
    assert (loader.perfis_de_jogo_semeados(), len(semeados)) == (semeados, len(dela))


def test_o_jogo_sem_perfil_proprio_liga_o_modo_jogo_e_a_janela_de_fora_o_solta() -> None:

    loader.save_profile(Profile(name="viajante", match=MatchAny(), priority=5))
    controle = FakeController()
    controle.connect()
    store = StateStore()
    pedidos: list[tuple[str, str]] = []
    sw = AutoSwitcher(
        manager=ProfileManager(controller=controle, store=store), window_reader=lambda: {},
        store=store, modo_jogo_padrao_applier=lambda *, wm_class="": pedidos.append(
            ("liga", wm_class)) or "aplicado",
        modo_jogo_padrao_reverter=lambda *, wm_class="": pedidos.append(
            ("solta", wm_class)) or "aplicado")
    for t in (0.0, 0.6):
        sw._tick({"wm_class": "steam_app_9942223", "wm_name": "J"}, t)
    assert pedidos == [("liga", "steam_app_9942223")] * 2 and store.active_profile is None
    sw._tick({"wm_class": "firefox", "wm_name": "F"}, 1.2)
    assert pedidos[-1] == ("solta", "firefox")


def test_a_intensidade_do_gatilho_de_cada_controle_chega_ao_controlador() -> None:

    publicadas: list[Any] = []
    controle = FakeController(transport="usb")
    controle.set_trigger_scales = lambda scales=None: publicadas.append(scales and dict(scales))
    controle.connect()
    perfil = Profile.model_validate({"name": "J", "match": {"type": "any"}, "controllers": {
        _uniq(j): {"triggers": {"intensidade": f}} for j, f in ((1, 0.5), (2, 1.0), (4, 2.0))}})
    ProfileManager(controller=controle).apply(perfil)
    assert publicadas == [{_uniq(1).replace(":", ""): 0.5, _uniq(4).replace(":", ""): 2.0}]


def test_a_acessibilidade_da_navegacao_so_grava_no_guardar(ponte: _Ponte) -> None:
    import pacotes.a06_navegacao as a06


    a06._AC_RASCUNHO.clear()
    a06._AC_ESCOPO.clear()
    a06._AC_QUEM["uniq"] = ""
    loader.save_profile(Profile(name="Ensaio", match=MatchAny()))
    ctx = _ctx("Ensaio")

    def clica(gesto: str, **o: Any) -> Any:
        return pacotes.gesto_da_pagina("06-navegacao.html", gesto)(ctx, o, ponte)

    clica("ac-liga", ac="ativacao.alternar", v="l1")
    for _ in range(12):
        clica("ac-passo", ac="ativacao.repique_ms", v="+")
    assert ponte.chamadas == [] and loader.load_profile("Ensaio").ativacao is None
    clica("ac-guarda")
    assert o_computador().global_.ativacao.repique_ms == 120 and a06._AC_RASCUNHO == {}
