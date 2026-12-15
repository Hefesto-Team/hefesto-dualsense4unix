from __future__ import annotations

import asyncio
import json
import os
import pathlib
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core.events import EventBus, EventTopic
from hefesto_dualsense4unix.daemon import launch_env
from hefesto_dualsense4unix.daemon.subsystems import identidade_do_jogo as ij
from hefesto_dualsense4unix.daemon.subsystems.autoswitch import AnunciadorDoJogo
from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo
from hefesto_dualsense4unix.integrations import jogos_locais
from hefesto_dualsense4unix.mods import instalador, opcoes
from hefesto_dualsense4unix.mods.instalador import Lugares, instalar
from hefesto_dualsense4unix.mods.manifesto import (
    CHAVE_DE_JOGO,
    Manifesto,
    chave_do_jogo,
    ler_manifesto,
    loja_da_chave,
    pedidos_do_sim,
)
from hefesto_dualsense4unix.profiles.loader import regra_do_jogo, save_profile
from hefesto_dualsense4unix.profiles.schema import Profile
from tests.unit.apoio_as_modificacoes_rodam_fora_do_daemon import curto  # noqa: F401
from tests.unit.apoio_o_jogo_sem_appid_tambem_esta_em_cena import MESAS, _servico

EMU = "emu"
JANELA_DO_EMULADOR = "emu-qt"
LEITOR = """\
import os, pathlib
print((pathlib.Path(os.environ["HOME"]) / "jogos.json").read_text())
"""
JOGOS = [
    {"chave": "SLUS-20946", "nome": "Okami", "titulo_do_jogo": "Okami"},
    {"chave": "SLUS-21050", "nome": "Shadow of the Colossus",
     "titulo_do_jogo": "Shadow of the Colossus"},
]
OKAMI = f"jogo:{EMU}:SLUS-20946"


@pytest.fixture
def casa(curto: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    lar = curto / "casa"
    lar.mkdir()
    for nome, valor in (("HOME", lar), ("XDG_CONFIG_HOME", lar / ".config"),
                        ("XDG_DATA_HOME", lar / ".local/share"),
                        ("XDG_STATE_HOME", lar / ".local/state"),
                        ("XDG_CACHE_HOME", lar / ".cache"), ("XDG_RUNTIME_DIR", curto / "run")):
        monkeypatch.setenv(nome, str(valor))
    (curto / "run").mkdir(mode=0o700)
    (lar / ".local/share/applications").mkdir(parents=True)
    bin_ = curto / "bin"
    bin_.mkdir()
    comando = bin_ / EMU
    comando.write_text("#!/bin/sh\nexit 0\n")
    comando.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}:{os.environ['PATH']}")
    real = censo.ler_por_processo
    monkeypatch.setattr(censo, "ler_por_processo",
                        lambda leitor, **k: real(leitor, **{**k, "bwrap": False}))
    (lar / "jogos.json").write_text(json.dumps(JOGOS), encoding="utf-8")
    fonte = curto / "fonte-emu"
    fonte.mkdir()
    (fonte / "leitor.py").write_text(LEITOR, encoding="utf-8")
    (fonte / "hefesto-mod.json").write_text(json.dumps({
        "id": EMU, "nome": "Emu", "versao": "0.1.0", "api": ">=1,<3",  # (noqa-acento)
        "licenca": "MIT", "tipos": ["lancador"], "permissoes": ["lancador"],  # (noqa-acento)
        "lancador": {"rotulo": "Emu", "atalhos": [EMU], "comandos": [EMU],
                     "janelas": [JANELA_DO_EMULADOR],
                     "leitor": {"executar": ["python3", "leitor.py"]}}}), encoding="utf-8")
    instalar(str(fonte), lugares=None)
    lg = Lugares.do_xdg()
    instalador.ligar(EMU, permissoes_vistas=pedidos_do_sim(ler_manifesto(lg.codigo / EMU)),
                     lugares=lg)
    caderno = jogos_locais.jogos_com_janela()
    monkeypatch.setattr(jogos_locais, "jogos_de_janela_prontos", lambda: caderno)
    return lar


def _o_perfil_de(nome: str) -> str:
    jogo = next(j for j in jogos_locais.jogos_de_janela_prontos() if j.nome == nome)
    regra = regra_do_jogo(jogo)
    assert regra is not None, "premissa: o jogo do emulador com título tem regra própria"
    save_profile(Profile(name=nome, match=regra, priority=80))
    return nome


def _ultimo(fila: Any) -> dict[str, Any]:
    vistos = []
    while not fila.empty():
        vistos.append(fila.get_nowait())
    assert vistos, "o anunciador não disse nada"
    return dict(vistos[-1])


def test_a_chave_tem_as_duas_formas_e_um_dono_so() -> None:
    assert CHAVE_DE_JOGO.match("steam_app_9900010")
    assert chave_do_jogo(EMU, "SLUS-20946") == OKAMI and CHAVE_DE_JOGO.match(OKAMI)
    assert chave_do_jogo(EMU, "lutris:12") == "", "a forma é a do hefesto-launch"
    assert launch_env.e_jogo_de_fora(OKAMI) and not launch_env.e_jogo_de_fora("steam_app_9")
    assert (loja_da_chave("steam_app_9900010"), loja_da_chave(OKAMI)) == ("steam", EMU)
    for torta in ("../x", "jogo:Emu:x", "jogo:emu:", "jogo:emu: x", "jogo:emu:x\n", "steam_app_"):
        assert not CHAVE_DE_JOGO.match(torta), torta
        assert loja_da_chave(torta) is None, torta
    assert chave_do_jogo("Emu Grande", "x") == ""


@pytest.mark.parametrize("mesa", sorted(MESAS))
def test_o_perfil_trocou_traz_a_chave_do_jogo_do_emulador_nos_quatro(
        casa: Path, mesa: str) -> None:
    nome = _o_perfil_de("Okami")
    d = _servico(MESAS[mesa], "game", None)
    bus = EventBus()
    fila = bus.subscribe(EventTopic.PERFIL_TROCOU)
    AnunciadorDoJogo(bus, SimpleNamespace(active_profile=nome), d).ver()
    dito = _ultimo(fila)
    assert dito["jogo"] == OKAMI
    assert [c["jogo"] for c in dito["controles"]] == [OKAMI] * 4

    sem_jogo: dict[str, int] = {}
    bus2 = EventBus()
    fila2 = bus2.subscribe(EventTopic.PERFIL_TROCOU)
    AnunciadorDoJogo(bus2, SimpleNamespace(active_profile=nome), d, sem_jogo.get).ver()
    assert [c["jogo"] for c in _ultimo(fila2)["controles"]] == [OKAMI] * 4


def test_o_jogo_identidade_traz_a_chave_e_a_loja_da_extensao(
        casa: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    nome = _o_perfil_de("Shadow of the Colossus")
    d = _servico(MESAS["2 e 2"], "game", None)
    d.store.set_active_profile(nome)
    voltas = iter([False, True])
    d._is_stopping = lambda: next(voltas)  # type: ignore[method-assign]
    bus = EventBus()
    fila = bus.subscribe(EventTopic.JOGO_IDENTIDADE)
    d.bus = bus
    monkeypatch.setattr(ij, "INTERVALO_S", 0.0)
    asyncio.run(ij.identidade_do_jogo_loop(d))  # type: ignore[arg-type]
    carga = _ultimo(fila)
    assert carga["chave"] == f"jogo:{EMU}:SLUS-21050"
    assert carga["loja"] == EMU and carga["buildid"] is None


def test_a_identidade_da_chave_da_extensao_com_o_executavel_da_janela() -> None:
    carga = ij.identidade(None, jogo=OKAMI, executavel="/opt/pcsx2/pcsx2-qt")
    assert carga == {"chave": OKAMI, "executavel": "pcsx2-qt", "buildid": None, "loja": EMU,
                     "emulador": "pcsx2"}
    assert ij.identidade(None, jogo="../x")["chave"] is None


def _manifesto_com_forca() -> Manifesto:
    return Manifesto.model_validate({
        "id": "forca-mod", "nome": "Força", "api": ">=2,<3", "licenca": "MIT",
        "versao": "1.0.0", "tipos": ["processo"],  # (noqa-acento)
        "processo": {"executar": ["python3", "x.py"]},
        "opcoes": [{"id": "forca", "rotulo": "Força", "tipo": "deslizante",  # (noqa-acento)
                    "minimo": 0, "maximo": 100, "passo": 1, "padrao": 33},  # (noqa-acento)
                   {"id": "jogos", "rotulo": "Jogos", "tipo": "jogos",  # (noqa-acento)
                    "padrao": [OKAMI]}]})  # (noqa-acento)


def test_o_valor_por_jogo_do_emulador_chega_a_copia_das_opcoes(tmp_path: pathlib.Path) -> None:
    lugares = Lugares(codigo=tmp_path / "codigo", dados=tmp_path / "dados",  # (noqa-acento)
                      registro=tmp_path / "config" / "mods.json",
                      estado=tmp_path / "run" / "mods-estado.json")
    m = _manifesto_com_forca()
    opcoes.guardar(m, "forca", 50, lugares)
    opcoes.guardar(m, "forca", 80, lugares, jogo=OKAMI)
    opcoes.guardar(m, "jogos", [OKAMI, "steam_app_9900010"], lugares)
    opcoes.deixar_o_em_cena("forca-mod", lugares, OKAMI, m)
    copia = json.loads(opcoes.copia_da_extensao("forca-mod", lugares).read_text())
    assert copia["forca"] == 80
    assert copia["jogos"] == [OKAMI, "steam_app_9900010"]
    assert opcoes.em_cena("forca-mod", lugares) == OKAMI


@pytest.mark.parametrize("mesa", sorted(MESAS))
def test_o_jogo_da_steam_segue_como_hoje(mesa: str, tmp_path: pathlib.Path) -> None:
    d = _servico(MESAS[mesa], "game", 9900010)
    bus = EventBus()
    fila = bus.subscribe(EventTopic.PERFIL_TROCOU)
    AnunciadorDoJogo(bus, SimpleNamespace(active_profile=None), d).ver()
    dito = _ultimo(fila)
    assert dito["jogo"] == "steam_app_9900010"
    assert [c["jogo"] for c in dito["controles"]] == ["steam_app_9900010"] * 4
    carga = ij.identidade(9900010, raiz_proc=tmp_path, pastas=[])
    assert (carga["chave"], carga["loja"]) == ("steam_app_9900010", "steam")


def test_a_janela_da_extensao_fria_lista_o_jogo_do_emulador_com_perfil(
        casa: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as a07

    nome = _o_perfil_de("Okami")
    monkeypatch.setattr(jogos_locais, "_NOMES_DAS_JANELAS", None)
    assert (OKAMI, nome) in a07._jogos_com_perfil()


HOOKSHOT = "jogo:hookshot:hookshot-ocarina-of-time"


def _janela_em_foco(d: Any, classe: str) -> None:
    d.store.record_window_detect_read("x11", classe)
    assert d.store.window_detect_current_class == classe


def _dito_com(d: Any, perfil: str, jogo_de: Any = None) -> dict[str, Any]:
    bus = EventBus()
    fila = bus.subscribe(EventTopic.PERFIL_TROCOU)
    AnunciadorDoJogo(bus, SimpleNamespace(active_profile=perfil), d, jogo_de).ver()
    return _ultimo(fila)


@pytest.mark.parametrize("mesa", sorted(MESAS))
def test_o_jogo_sem_appid_se_nomeia_pela_janela_que_a_extensao_declarou(
        casa: Path, monkeypatch: pytest.MonkeyPatch, mesa: str) -> None:
    caderno = [*jogos_locais.jogos_de_janela_prontos(), jogos_locais.JogoLocal(
        appid="", nome="Zelda", fonte="hookshot", lancador="Hookshot", chave="hookshot",
        jogo=HOOKSHOT)]
    monkeypatch.setattr(jogos_locais, "jogos_de_janela_prontos", lambda: caderno)
    d = _servico(MESAS[mesa], "game", None)
    _janela_em_foco(d, "Hookshot")
    dito = _dito_com(d, "Meu Zelda renomeado")
    assert dito["jogo"] == HOOKSHOT and dito["em_cena"] is True
    assert [c["jogo"] for c in dito["controles"]] == [HOOKSHOT] * 4
    sem_jogo: dict[str, int] = {}
    assert [c["jogo"] for c in _dito_com(d, "Meu Zelda renomeado", sem_jogo.get)[
        "controles"]] == [HOOKSHOT] * 4

    _janela_em_foco(d, "outro-programa")
    assert _dito_com(d, "Meu Zelda renomeado")["jogo"] is None
    _janela_em_foco(d, "hookshot")
    d._game_signal = SimpleNamespace(authority="daemon")
    fora = _dito_com(d, "Meu Zelda renomeado")
    assert fora["jogo"] is None and fora["em_cena"] is False


def _porta_com(jogos: dict[str, list[dict[str, Any]]], vivas: tuple[str, ...]) -> Any:
    from hefesto_dualsense4unix.mods.porta import Porta

    porta = object.__new__(Porta)
    porta._jogos_dos_lancadores = jogos
    porta._conexoes = [SimpleNamespace(sessao=SimpleNamespace(mod_id=m)) for m in vivas]
    return porta


def test_o_jogo_que_a_extensao_entregou_pelo_lancador_jogos_se_nomeia_pela_janela(
        casa: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    jogos = {"hookshot": [{"chave": "hookshot-ocarina-of-time", "nome": "Zelda",
                           "abrir": ["hefesto-hookshot"], "janela": "hookshot"}]}
    assert _porta_com(jogos, ("hookshot",)).jogo_da_janela("HookShot") == HOOKSHOT
    assert _porta_com(jogos, ()).jogo_da_janela("hookshot") is None
    assert _porta_com(jogos, ("hookshot",)).jogo_da_janela("") is None
    torto = {"hookshot": [{**jogos["hookshot"][0], "chave": "a b"}]}
    assert _porta_com(torto, ("hookshot",)).jogo_da_janela("hookshot") is None

    monkeypatch.setattr(jogos_locais, "jogos_de_janela_prontos", lambda: [])
    for mesa in sorted(MESAS):
        d = _servico(MESAS[mesa], "game", None)
        d._mods_supervisor = SimpleNamespace(porta=_porta_com(jogos, ("hookshot",)))
        _janela_em_foco(d, "hookshot")
        dito = _dito_com(d, "Qualquer")
        assert dito["jogo"] == HOOKSHOT
        assert [c["jogo"] for c in dito["controles"]] == [HOOKSHOT] * 4


def _identidade_de(d: Any, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    voltas = iter([False, True])
    d._is_stopping = lambda: next(voltas)
    d.bus = EventBus()
    fila = d.bus.subscribe(EventTopic.JOGO_IDENTIDADE)
    monkeypatch.setattr(ij, "INTERVALO_S", 0.0)
    asyncio.run(ij.identidade_do_jogo_loop(d))
    return _ultimo(fila)


@pytest.mark.parametrize("fonte", ["caderno", "porta"])
def test_o_perfil_trocou_e_o_jogo_identidade_dizem_o_mesmo_jogo_da_janela(
        casa: Path, monkeypatch: pytest.MonkeyPatch, fonte: str) -> None:
    caderno = [jogos_locais.JogoLocal(appid="", nome="Zelda", fonte="hookshot",
                                      lancador="Hookshot", chave="hookshot", jogo=HOOKSHOT)]
    jogos = {"hookshot": [{"chave": "hookshot-ocarina-of-time", "nome": "Zelda",
                           "janela": "hookshot"}]}
    monkeypatch.setattr(jogos_locais, "jogos_de_janela_prontos",
                        lambda: caderno if fonte == "caderno" else [])
    d = _servico(MESAS["2 e 2"], "game", None)
    d._mods_supervisor = SimpleNamespace(porta=_porta_com(jogos, ("hookshot",)))
    d.store.set_active_profile("Meu Zelda renomeado")
    _janela_em_foco(d, "Hookshot")
    assert _dito_com(d, "Meu Zelda renomeado")["jogo"] == HOOKSHOT
    carga = _identidade_de(d, monkeypatch)
    assert (carga["chave"], carga["loja"]) == (HOOKSHOT, "hookshot")

    _janela_em_foco(d, "outro-programa")
    assert _dito_com(d, "Meu Zelda renomeado")["jogo"] is None
    assert _identidade_de(d, monkeypatch)["chave"] is None


@pytest.mark.parametrize("mesa", sorted(MESAS))
def test_a_janela_do_jogo_que_so_a_extensao_declara_entra_em_cena(
        monkeypatch: pytest.MonkeyPatch, mesa: str) -> None:
    from hefesto_dualsense4unix.daemon.subsystems import tato_vivo

    monkeypatch.setattr(jogos_locais, "jogos_de_janela_prontos", lambda: [])
    jogos = {"qualquer-lancador": [{"chave": "um-jogo", "nome": "Um jogo",
                                    "janela": "Janela-Do-Jogo"}]}
    d = _servico(MESAS[mesa], "daemon", None)
    _janela_em_foco(d, "janela-do-jogo")
    d._mods_supervisor = SimpleNamespace(porta=_porta_com(jogos, ("qualquer-lancador",)))
    assert d._janela_de_jogo_em_foco() is True
    assert tato_vivo.ha_jogo(d) is True
    assert tato_vivo.jogo_do_ouvido(d) == "janela:janela-do-jogo"

    d._mods_supervisor = SimpleNamespace(porta=_porta_com(jogos, ()))
    assert d._janela_de_jogo_em_foco() is False
    assert tato_vivo.ha_jogo(d) is False and tato_vivo.jogo_do_ouvido(d) == ""
    d._mods_supervisor = None
    assert d._janela_de_jogo_em_foco() is False
