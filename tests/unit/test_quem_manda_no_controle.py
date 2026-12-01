"""D-0112-QUEM-MANDA-NO-CONTROLE: a ordem de quem manda no controle, de cima para baixo.

O Freestyle ligado sobrepõe tudo; o modo escolhido na aba Jogar vence o do perfil do jogo até
quem usa escolher outro; o perfil do jogo vence o padrão do computador; sem perfil ativo vale o
computador, e é nele que o Salvar grava.
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon import launch_env as le
from hefesto_dualsense4unix.profiles import o_padrao_do_computador as opc
from hefesto_dualsense4unix.profiles.loader import load_profile, save_profile
from hefesto_dualsense4unix.profiles.schema import Profile
from hefesto_dualsense4unix.utils import maquina as m

APPID = 9931994
XBOX = {"kind": "gamepad", "gamepad_flavor": "xbox", "caminho": "xbox"}
DUALSENSE = {"kind": "gamepad", "gamepad_flavor": "dualsense", "caminho": "dualsense"}


def _jogo(nome: str = "Jogo X", mode: dict[str, Any] | None = None) -> Profile:
    cru: dict[str, Any] = {"name": nome, "priority": 97, "match": {
        "type": "criteria", "window_class": [f"steam_app_{APPID}"]}}
    if mode is not None:
        cru["mode"] = mode
    return Profile.model_validate(cru)


def _computador_com_o_modo(modo: dict[str, Any]) -> Any:
    assert m.gravar_o_computador({"global": {"mode": modo}})
    return opc.o_computador()


def test_o_modo_escolhido_vence_o_do_jogo_e_o_freestyle_vence_os_dois() -> None:
    """D-0112-QUEM-MANDA-NO-CONTROLE: Freestyle > modo da aba Jogar > modo do jogo.

    MORDIDA: tire o `o_modo_que_vale` do `perfil_que_vale` e o jogo volta a desfazer a escolha.
    """
    computador = _computador_com_o_modo(XBOX)
    vale = opc.perfil_que_vale(_jogo(mode=DUALSENSE), computador)
    assert vale.mode is not None and vale.mode.gamepad_flavor == "xbox"
    assert opc.perfil_que_vale(_jogo(mode=None), computador).mode.kind == "gamepad"
    freestyle = Profile.model_validate({"name": "Freestyle", "match": {"type": "any"},
                                        "mode": DUALSENSE})
    assert opc.perfil_que_vale(freestyle, computador).mode.gamepad_flavor == "dualsense"
    sem_escolha = m.ComputadorDeclarado()
    assert opc.perfil_que_vale(_jogo(mode=DUALSENSE), sem_escolha).mode.gamepad_flavor == (
        "dualsense")


def test_o_escritor_do_modo_grava_no_computador_e_com_o_freestyle_so_nele() -> None:
    """D-0112-QUEM-MANDA-NO-CONTROLE: o escritor único do modo leva a escolha ao computador.

    MORDIDA: tire a chamada de `gravar_o_modo_escolhido_no_computador` do escritor do daemon e
    o computador fica sem a escolha.
    """
    from hefesto_dualsense4unix.daemon.lifecycle import _gravar_o_modo_sob_a_trava

    save_profile(_jogo(mode=DUALSENSE))
    _gravar_o_modo_sob_a_trava("Jogo X", kind="gamepad", caminho="xbox", mascara="xbox",
                               porta="ipc")
    assert opc.o_computador().global_.mode.gamepad_flavor == "xbox"
    vista = opc.o_que_vale(load_profile("Jogo X"))
    assert vista.mode.gamepad_flavor == "xbox"

    save_profile(Profile.model_validate({"name": "Freestyle", "match": {"type": "any"}}))
    _gravar_o_modo_sob_a_trava("Freestyle", kind="native", porta="ipc")
    assert opc.o_computador().global_.mode.gamepad_flavor == "xbox", (
        "com o Freestyle ligado o modo fica só nele")
    assert load_profile("Freestyle").mode.kind == "native"


class _DaemonFalso:
    def __init__(self) -> None:
        self.aplicados: list[Any] = []
        self.config = SimpleNamespace(gamepad_emulation_enabled=True, gamepad_flavor="xbox")
        self._gamepad_device = SimpleNamespace(backend="uinput")
        self._coop_manager = None
        self.controller = SimpleNamespace()

    def is_native_mode(self) -> bool:
        return False

    def apply_profile_mode(self, mode: Any, *, profile: Any = None,
                           origin: str = "autoswitch") -> str:
        self.aplicados.append(mode)
        return "aplicado"

    def apply_profile_suppression(self, desired: bool, *, profile: Any = None,
                                  origin: str = "autoswitch") -> str:
        return "aplicado"


@pytest.mark.parametrize("escolhido,esperado", [(XBOX, "xbox"), (None, "dualsense")])
def test_o_jogo_nao_desfaz_ao_abrir_o_modo_escolhido(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, escolhido: Any, esperado: str
) -> None:
    """D-0112-QUEM-MANDA-NO-CONTROLE: o arme do lançamento aplica o modo escolhido, não o do jogo.

    MORDIDA: devolva ao `_armar_o_jogo` o `leitura.perfil` cru e o Xbox vira DualSense ao abrir.
    """
    from hefesto_dualsense4unix.profiles import manager

    if escolhido is not None:
        _computador_com_o_modo(escolhido)
    (tmp_path / "last_run").write_text(f"appid={APPID}\nepoch=1000\npid=1\n", encoding="utf-8")
    monkeypatch.setattr(le, "launch_env_dir", lambda ensure=False: tmp_path)
    perfil = _jogo(mode=DUALSENSE)
    monkeypatch.setattr(le, "_steam_profiles", lambda daemon: [(APPID, perfil)])
    monkeypatch.setattr(le, "steam_input_appids", lambda: set())
    monkeypatch.setattr(manager, "gerente_do_daemon",
                        lambda daemon, **kw: SimpleNamespace(activate=lambda *a, **k: None))
    daemon = _DaemonFalso()
    resultado = le.arm_launch_profile(daemon, base_dir=tmp_path, now=1001.0)
    assert resultado is not None and resultado["armado"] is True
    assert [getattr(modo, "gamepad_flavor", None) for modo in daemon.aplicados] == [esperado]
