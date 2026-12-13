#!/usr/bin/env python3
from __future__ import annotations

import pathlib
import sys
from typing import Any

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
INTERFACE = RAIZ / "src" / "hefesto_dualsense4unix" / "interface"


for _caminho in (str(RAIZ / "src"), str(INTERFACE)):
    if _caminho not in sys.path:
        sys.path.insert(0, _caminho)

from hefesto_dualsense4unix.integrations import steam_input_ponte as ponte
from hefesto_dualsense4unix.integrations import steam_launch_options as slo
from hefesto_dualsense4unix.interface.pacotes import Contexto, confirmacao
from hefesto_dualsense4unix.interface.pacotes import a01_jogar as aba

from tests.unit.apoio_ponte_steam_input_01_a_lista_que_so_preservava import _vdf


APPID = "999000001"
OUTRO = "999000002"

MESA_DE_QUATRO = [
    {"pref": f"p{n}", "jogador": n, "uniq": f"aa:bb:cc:00:00:0{n}",
     "transporte": transporte, "via": via, "cor": "", "nome": ""}
    for n, (transporte, via) in enumerate(
        [("usb", "USB"), ("bt", "BT"), ("usb", "USB"), ("bt", "BT")], start=1)
]
UM_CONTROLE = MESA_DE_QUATRO[0]


CONTA = "1000"


def _configset(*appids: str) -> str:
    corpo = "\n".join(
        f'\t"{a}"\n\t{{\n\t\t"autosave"\t\t"1"\n\t}}' for a in appids
    )
    return f'"controller_config"\n{{\n{corpo}\n}}\n'


def instalar_o_vigia(casa: pathlib.Path, *, manter_steam_input: bool = False,
                     habilitado: bool = True) -> pathlib.Path:
    import re

    pasta = casa / ".config" / "systemd" / "user"
    pasta.mkdir(parents=True, exist_ok=True)
    texto = (RAIZ / "assets" / "hefesto-steam-input-guard.service").read_text(
        encoding="utf-8")
    if manter_steam_input:
        texto = re.sub(r"(?m)^ExecStart=.*__SCRIPT__.*\n", "", texto)
    for marcador, caminho in (("__SCRIPT__", "scripts/disable_steam_input.sh"),
                              ("__SENTINELA__", "sentinela_do_wrapper.py"),
                              ("__PROTON_PIN__", "proton_pin.py"),
                              ("__OPCOES_POR_JOGO__", "opcoes_por_jogo.py"),
                              ("__SHADERS_DA_STEAM__", "shaders_da_steam.py")):
        texto = texto.replace(marcador, str(RAIZ / caminho))
    (pasta / "hefesto-steam-input-guard.service").write_text(texto, encoding="utf-8")
    for tipo, quer in (("path", "default.target.wants"), ("timer", "timers.target.wants")):
        unidade = pasta / f"hefesto-steam-input-guard.{tipo}"
        unidade.write_bytes(
            (RAIZ / "assets" / f"hefesto-steam-input-guard.{tipo}").read_bytes())
        if habilitado:
            (pasta / quer).mkdir(exist_ok=True)
            (pasta / quer / unidade.name).symlink_to(unidade)
    return pasta


@pytest.fixture
def lar(tmp_path, monkeypatch):
    casa = tmp_path / "lar"
    steam = casa / ".steam" / "steam"
    vdf = steam / "userdata" / CONTA / "config" / "localconfig.vdf"
    vdf.parent.mkdir(parents=True)
    vdf.write_text(
        _vdf(canonica={"424242": "%command%"}, viva={APPID: "0", OUTRO: "0"}),
        encoding="utf-8",
    )
    configs = (steam / "steamapps" / "common" / "Steam Controller Configs"
               / CONTA / "config")
    configs.mkdir(parents=True)
    (configs / "configset_controller_dualsense.vdf").write_text(
        _configset(APPID, OUTRO), encoding="utf-8")

    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(casa / ".config"))
    instalar_o_vigia(casa)
    return vdf


@pytest.fixture(autouse=True)
def _steam_fechada(monkeypatch):
    for dono in (slo, ponte):
        monkeypatch.setattr(dono, "steam_running", lambda: False)
        monkeypatch.setattr(dono, "steam_game_running", lambda: False)

    def _nunca(*a: Any, **kw: Any) -> Any:
        raise AssertionError("o gesto tentou FECHAR a Steam sem a régua mandar")

    for mata_steam in ("with_steam_closed", "stop_steam", "reopen_steam"):
        monkeypatch.setattr(slo, mata_steam, _nunca)


@pytest.fixture(autouse=True)
def _vigia_limpa():
    aba.VIGIA_DO_STEAM_INPUT._dado = None
    aba.VIGIA_DO_STEAM_INPUT._quando = 0.0
    confirmacao.desarmar()
    yield
    aba.VIGIA_DO_STEAM_INPUT._dado = None
    aba.VIGIA_DO_STEAM_INPUT._quando = 0.0
    confirmacao.desarmar()


def _ctx(com_jogo: bool = True) -> Contexto:
    state: dict[str, Any] = {
        "connected": True,
        "native_mode": True,
        "gamepad_emulation": {"enabled": False, "flavor": "dualsense",
                              "caminho": "dualsense"},
    }
    if com_jogo:
        state["window_detect_last_class"] = f"steam_app_{APPID}"
    return Contexto(state=state, mesa=[], conectados=[], estados={})


def _valor(vdf: pathlib.Path, appid: str) -> str | None:
    texto = vdf.read_text(encoding="utf-8")
    viva = ponte.arvore_viva(ponte.ler_arvores(texto))
    if viva is None:
        return None
    achado = viva.chaves.get(appid)
    return achado[0] if achado is not None else None


def _ponte_de_pe() -> None:
    slo.add_appid_to_steam_input_allowlist(APPID)
    ponte.garantir_ponte(allowlist=[APPID])
    aba.VIGIA_DO_STEAM_INPUT.esquecer()
    aba.VIGIA_DO_STEAM_INPUT.ler()


