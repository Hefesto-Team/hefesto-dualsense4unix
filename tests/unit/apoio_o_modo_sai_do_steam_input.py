#!/usr/bin/env python3
from __future__ import annotations

import pathlib
import re
from typing import Any

import pytest


from hefesto_dualsense4unix.app.actions.jogar import painel
from hefesto_dualsense4unix.app.actions.mode_transition import MODE_GAMEPAD
from hefesto_dualsense4unix.daemon import ipc_server, launch_env
from hefesto_dualsense4unix.daemon.ipc_handlers import origem_do_pedido
from hefesto_dualsense4unix.daemon.subsystems.gamepad import ORIGENS_GESTO_DO_USUARIO
from hefesto_dualsense4unix.integrations import steam_input_ponte as ponte
from hefesto_dualsense4unix.integrations import steam_launch_options as slo
from hefesto_dualsense4unix.integrations.virtual_pad import (
    modo_do_par,
    normalizar_caminho,
    par_do_modo,
)
from hefesto_dualsense4unix.interface import pacotes
from hefesto_dualsense4unix.interface.pacotes import Contexto
from hefesto_dualsense4unix.interface.pacotes import a01_jogar as aba
from hefesto_dualsense4unix.interface.pacotes import a09_sistema, camada
from tests.unit.apoio_steam_input_01_o_chip_que_acende_por_jogo import (  # noqa: F401
    APPID,
    _steam_fechada,
    _valor,
    _vigia_limpa,
    lar,
)


@pytest.fixture
def vdf(lar):
    return lar


UM_CONTROLE = {"pref": "p1", "jogador": 1, "uniq": "aa:bb:cc:00:00:01",
               "transporte": "bt", "via": "BT", "cor": "", "nome": ""}

_ATENDIDOS = frozenset(re.findall(
    r'"([a-z_.]+)":\s*self\._handle_',
    pathlib.Path(ipc_server.__file__).read_text(encoding="utf-8")))


class DaemonDeMentira:
    def __init__(self, state: dict[str, Any], *mudo: str,
                 jogo_aberto: bool = False) -> None:
        self.state = state
        self.mudo = set(mudo)
        self.jogo_aberto = jogo_aberto
        self.chamadas: list[str] = []

    def chamar(self, metodo: str, timeout: float | None = None, **params: Any) -> bool:
        self.chamadas.append(metodo)
        if metodo in self.mudo or metodo not in _ATENDIDOS:
            return False
        if metodo == "native.mode.set":
            if not isinstance(params.get("enabled"), bool):
                return False
            self.state["native_mode"] = params["enabled"]
            return True
        if metodo == "gamepad.emulation.set":
            return self._emulacao(params)
        if metodo == "desktop.arranjo.apply" and params.get("arranjo"):
            self.state["desktop_arranjo"] = params["arranjo"]
        return True

    def _emulacao(self, params: dict[str, Any]) -> bool:
        enabled = params.get("enabled")
        if not isinstance(enabled, bool):
            return False
        caminho = params.get("caminho")
        if caminho is not None and normalizar_caminho(caminho) is None:
            return False
        if self.jogo_aberto and origem_do_pedido(params) not in ORIGENS_GESTO_DO_USUARIO:
            return True
        vpad = self.state.setdefault("gamepad_emulation", {})
        vpad["enabled"] = enabled
        flavor = params.get("flavor")
        if enabled and (caminho is not None or flavor is not None):
            novo, mascara = par_do_modo(modo_do_par(normalizar_caminho(caminho or ""),
                                                    flavor or caminho))
            vpad["caminho"], vpad["flavor"] = novo or "dualsense", mascara
        return True


@pytest.fixture(autouse=True)
def _servico_de_mentira(monkeypatch):
    monkeypatch.setattr(a09_sistema, "ativar_o_servico", lambda: False)


@pytest.fixture(autouse=True)
def _sem_pendencia():
    aba._ESCOLHA.clear()
    aba._ROTULO.clear()
    yield
    aba._ESCOLHA.clear()
    aba._ROTULO.clear()


def _ctx(*, aberto: bool, caminho: str = "dualsense", modo: str = "gamepad",
         mesa: bool = True) -> Contexto:
    state: dict[str, Any] = {
        "connected": True,
        "native_mode": modo == "native",
        "gamepad_emulation": {"enabled": modo == "gamepad", "flavor": "dualsense",
                              "caminho": caminho},
    }
    if aberto:
        state["window_detect_last_class"] = f"steam_app_{APPID}"
    return Contexto(state=state, mesa=[dict(UM_CONTROLE)] if mesa else [],
                    conectados=[], estados={})


def _o_marker_do_ultimo_jogo(monkeypatch) -> None:
    monkeypatch.setattr(launch_env, "launch_session_appid", lambda **kw: None)
    monkeypatch.setattr(launch_env, "read_last_run_marker",
                        lambda *a, **kw: (int(APPID), 1))


def _a_maquina(monkeypatch, *, jogo_aberto: bool, steam_aberta: bool) -> None:
    da_steam = jogo_aberto and steam_aberta
    for dono in (slo, ponte):
        monkeypatch.setattr(dono, "steam_running", lambda: steam_aberta)
        monkeypatch.setattr(dono, "steam_game_running", lambda: da_steam)
    _o_marker_do_ultimo_jogo(monkeypatch)


def _ponte_de_pe() -> None:
    slo.add_appid_to_steam_input_allowlist(APPID)
    ponte.garantir_ponte(allowlist=[APPID])
    aba.VIGIA_DO_STEAM_INPUT.esquecer()
    aba.VIGIA_DO_STEAM_INPUT.ler()


def _parar_a_vigia(monkeypatch) -> None:
    aba.VIGIA_DO_STEAM_INPUT.ler()
    monkeypatch.setattr(aba.VIGIA_DO_STEAM_INPUT, "_disparar", lambda: None)


def _aceso(ctx: Contexto) -> str:
    fora = aba.pacote(ctx)
    acesos = [c for c in (fora["modo-aceso"], fora["steam-input-aceso"]) if c]
    assert len(acesos) <= 1, f"dois chips acesos juntos: {acesos}"
    return acesos[0] if acesos else ""


def _clicar(chave: str, ctx: Contexto, daemon: DaemonDeMentira) -> Any:
    gesto = pacotes.gesto_da_pagina(aba.PAGINA, f"modo-{chave}")
    assert gesto is not None, f"o chip «{chave}» não tem gesto registrado"
    rotulo = aba._rotulo_do_chip(chave)
    try:
        if camada.no_nativo(ctx.state) and TABELA_DA_SPRINT[chave][0] in painel.MODOS_LIGADOS:
            interruptor = pacotes.gesto_da_pagina(aba.PAGINA, "hefesto")
            assert interruptor is not None, "o interruptor não tem gesto registrado"
            interruptor(ctx, {"modo": MODE_GAMEPAD, "texto": "Ligado"}, daemon)
        return gesto(ctx, {"texto": rotulo}, daemon)
    except RuntimeError as recusa:
        pytest.fail(f"o clique em «{rotulo}» RECUSOU: {recusa}")


TABELA_DA_SPRINT = {
    "dualsense": ("gamepad", "dualsense", False),
    "xbox": ("gamepad", "xbox", False),
    "nintendo": ("gamepad", None, False),
    "navegacao": ("desktop", None, False),
    "nativo": ("native", None, False),
    "steam": ("native", None, True),
}


