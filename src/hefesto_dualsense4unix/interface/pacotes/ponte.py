#!/usr/bin/env python3
from __future__ import annotations

from typing import Any

from hefesto_dualsense4unix.app import ipc_bridge as _b

led_set = _b.led_set
led_set_detalhado = _b.led_set_detalhado
player_leds_set = _b.player_leds_set
player_leds_set_detalhado = _b.player_leds_set_detalhado
player_led_brightness_set_detalhado = _b.player_led_brightness_set_detalhado
identity_number_set = _b.identity_number_set

trigger_set = _b.trigger_set
trigger_set_checked = _b.trigger_set_checked
trigger_set_detalhado = _b.trigger_set_detalhado
trigger_reset_detalhado = _b.trigger_reset_detalhado

rumble_set = _b.rumble_set
rumble_set_checked = _b.rumble_set_checked
rumble_stop = _b.rumble_stop
rumble_stop_checked = _b.rumble_stop_checked
rumble_passthrough = _b.rumble_passthrough
rumble_policy_set_checked = _b.rumble_policy_set_checked
rumble_policy_custom = _b.rumble_policy_custom
rumble_motores_set = _b.rumble_motores_set

mic_set = _b.mic_set
mic_set_detalhado = _b.mic_set_detalhado
mic_canal_set = _b.mic_canal_set
mic_canal_set_detalhado = _b.mic_canal_set_detalhado
mic_volume_set = _b.mic_volume_set
mic_volume_set_detalhado = _b.mic_volume_set_detalhado
speaker_set = _b.speaker_set
speaker_set_detalhado = _b.speaker_set_detalhado

sensor_set_detalhado = _b.sensor_set_detalhado

mira_set_detalhado = _b.mira_set_detalhado

profile_list = _b.profile_list
profile_switch = _b.profile_switch
freestyle_set = _b.freestyle_set
machine_declare = _b.machine_declare

daemon_state_full = _b.daemon_state_full
daemon_status_basic = _b.daemon_status_basic


TETOS = _b.TETOS
teto = _b.teto


def chamar(metodo: str, timeout: float | None = None, **params: Any) -> bool:
    ok, _ = _b._safe_call(metodo, params, timeout=timeout or teto(metodo))
    return bool(ok)


def chamar_detalhado(metodo: str, **params: Any) -> tuple[bool, str | None]:
    ok, motivo, corpo = _b._call_checked_detalhado(
        metodo, params, timeout=teto(metodo)
    )
    return ok, motivo or _b._recusa_no_corpo(corpo)


def chamar_com_o_corpo(metodo: str, **params: Any) -> tuple[bool, str | None, Any]:
    ok, motivo, corpo = _b._call_checked_detalhado(metodo, params, timeout=teto(metodo))
    return ok, motivo or _b._recusa_no_corpo(corpo), corpo


def profile_reaplicar(nome: str, *, prender: bool = False) -> dict[str, Any] | None:
    params: dict[str, Any] = {"name": nome}
    if prender:
        params["prender"] = True
    ok, r = _b._safe_call(
        "profile.reaplicar", params, timeout=teto("profile.reaplicar")
    )
    return r if ok and isinstance(r, dict) else None


def resultado(metodo: str, timeout: float | None = None, **params: Any) -> Any:
    ok, r = _b._safe_call(metodo, params, timeout=timeout or teto(metodo))
    if not ok:
        raise RuntimeError(f"o daemon não respondeu a {metodo}")
    return r


def escolher_arquivo(titulo: str, padrao: str = "*", **_: Any) -> str | None:
    raise RuntimeError(
        f"escolher_arquivo({titulo!r}) foi chamado fora da janela. Só o piloto "
        f"pode abrir o seletor do sistema — ele substitui esta função ao subir.")


def salvar_arquivo(titulo: str, sugestao: str = "", **_: Any) -> str | None:
    raise RuntimeError(
        f"salvar_arquivo({titulo!r}) foi chamado fora da janela. Só o piloto "
        f"pode abrir o seletor do sistema — ele substitui esta função ao subir.")


def dentro_da_janela() -> bool:
    return getattr(escolher_arquivo, "__module__", __name__) != __name__


haptica_testar = _b.haptica_testar
