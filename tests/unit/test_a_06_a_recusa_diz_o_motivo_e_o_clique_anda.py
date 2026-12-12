#!/usr/bin/env python3
from __future__ import annotations

import pathlib
import sys

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))


from hefesto_dualsense4unix.app.actions.mouse_actions import (
    BLOQUEIO_DO_MOUSE_EM_PORTUGUES,
    frase_da_recusa_do_mouse,
)
from hefesto_dualsense4unix.integrations.uinput_mouse import (
    DEFAULT_MOUSE_SPEED,
    MOUSE_SPEED_MAX,
    MOUSE_SPEED_MIN,
    SCROLL_SPEED_MIN,
)

UNIQ = "aa:bb:cc:00:00:01"
FALSO = {"uniq": UNIQ, "player": 1, "connected": True, "transport": "usb",
         "battery_pct": 90, "is_primary": True, "inputs": {}, "audio": {},
         "speaker": {}}
MESA = [{"pref": "p1", "jogador": 1, "uniq": UNIQ, "nome": "Régua",
         "via": "USB", "cor": "cosmic-red", "mascara": "DualSense"}]


class _Ponte:
    def __init__(self, corpo: dict | None = None, muda: bool = False) -> None:
        self.corpo = corpo if corpo is not None else {"status": "ok"}
        self.muda = muda
        self.chamadas: list[tuple[str, dict]] = []

    def resultado(self, metodo: str, **params: object) -> dict:
        self.chamadas.append((metodo, dict(params)))
        if self.muda:
            raise RuntimeError(f"o daemon não respondeu a {metodo}")
        return dict(self.corpo)


def _ctx(**mouse: object):
    from pacotes import Contexto

    estado: dict = {"active_profile": "regua", "controllers": [FALSO],
                    "mode": "desktop"}
    if mouse:
        estado["mouse_emulation"] = dict(mouse)
    return Contexto(state=estado, mesa=MESA, conectados=[FALSO])


@pytest.mark.parametrize("bloqueio", sorted(BLOQUEIO_DO_MOUSE_EM_PORTUGUES))
def test_a_velocidade_recusada_diz_por_que(bloqueio: str) -> None:
    from pacotes import a06_navegacao as mod

    ponte = _Ponte({"status": "failed", "bloqueio": bloqueio})
    with pytest.raises(RuntimeError) as caiu:
        mod.vel_cursor(_ctx(speed=6), {"gesto": "vel-cursor", "valor": "7"}, ponte)
    assert str(caiu.value) == frase_da_recusa_do_mouse({"bloqueio": bloqueio}), (
        f"a tela diria {caiu.value!r}, e o produto traduz esse motivo como "
        f"{frase_da_recusa_do_mouse({'bloqueio': bloqueio})!r}")


def test_a_recusa_sem_motivo_nao_vira_queda_de_linha() -> None:
    from pacotes import a06_navegacao as mod

    ponte = _Ponte({"status": "failed"})
    with pytest.raises(RuntimeError) as caiu:
        mod.vel_cursor(_ctx(speed=6), {"gesto": "vel-cursor", "valor": "7"}, ponte)
    assert str(caiu.value) == frase_da_recusa_do_mouse({}), caiu.value


def test_sem_resposta_continua_sendo_sem_resposta() -> None:
    from pacotes import a06_navegacao as mod

    with pytest.raises(RuntimeError, match="não respondeu"):
        mod.vel_cursor(_ctx(speed=6), {"gesto": "vel-cursor", "valor": "7"},
                       _Ponte(muda=True))


def test_o_ok_nao_reclama_de_nada() -> None:
    from pacotes import a06_navegacao as mod

    ponte = _Ponte({"status": "ok", "enabled": True})
    mod.vel_cursor(_ctx(speed=6), {"gesto": "vel-cursor", "valor": "7"}, ponte)
    assert ponte.chamadas == [
        ("mouse.emulation.set", {"speed": 7, "origin": "manual"})]


def test_o_teclado_recusado_diz_o_estado_que_o_daemon_devolveu() -> None:
    from pacotes import a06_navegacao as mod

    ponte = _Ponte({"status": "failed", "enabled": False,
                    "keyboard_emulation": {"enabled": True,
                                           "bloqueio": "modo_jogo"}})
    with pytest.raises(RuntimeError) as caiu:
        mod.teclado(_ctx(), {"valor": mod.TECLADO_DESATIVADO}, ponte)
    assert "modo jogo" in str(caiu.value), caiu.value


def test_o_teclado_recusado_sem_bloco_nao_culpa_o_hefesto_de_estar_morto() -> None:
    from pacotes import a06_navegacao as mod

    ponte = _Ponte({"status": "failed"})
    with pytest.raises(RuntimeError) as caiu:
        mod.teclado(_ctx(), {"valor": mod.TECLADO_DESATIVADO}, ponte)
    assert "pode estar desligado" not in str(caiu.value), caiu.value
    assert "não disse por quê" in str(caiu.value), caiu.value


def test_a_barra_sem_numero_reprova_e_nao_manda_nada() -> None:
    from pacotes import a06_navegacao as mod

    ponte = _Ponte()
    with pytest.raises(RuntimeError, match="ficou como estava"):
        mod.vel_cursor(_ctx(speed=6), {"gesto": "vel-cursor"}, ponte)
    with pytest.raises(RuntimeError, match="Arraste o cursor da barra"):
        mod.vel_cursor(_ctx(speed=6), {"gesto": "vel-cursor"}, ponte)
    assert ponte.chamadas == [], (
        "a barra sem número chegou a falar com o daemon — o pedido em branco "
        f"virou uma chamada: {ponte.chamadas}")


def test_dois_arrastes_mandam_os_dois_numeros() -> None:
    from pacotes import a06_navegacao as mod

    ctx, ponte = _ctx(speed=DEFAULT_MOUSE_SPEED), _Ponte()
    for numero in (9, 4, 11):
        mod.vel_cursor(ctx, {"gesto": "vel-cursor", "valor": str(numero)}, ponte)
    assert [p["speed"] for _m, p in ponte.chamadas] == [9, 4, 11]


def test_a_barra_nao_consulta_o_tique() -> None:
    from pacotes import a06_navegacao as mod

    ponte = _Ponte()
    mod.vel_cursor(_ctx(speed=3), {"gesto": "vel-cursor", "valor": "10"}, ponte)
    assert ponte.chamadas[0][1]["speed"] == 10


def test_a_barra_apara_na_faixa_e_a_faixa_tem_dono() -> None:
    from pacotes import a06_navegacao as mod

    ponte = _Ponte()
    mod.vel_cursor(_ctx(), {"gesto": "vel-cursor",
                           "valor": str(MOUSE_SPEED_MAX + 5)}, ponte)
    mod.vel_cursor(_ctx(), {"gesto": "vel-cursor",
                           "valor": str(MOUSE_SPEED_MIN - 5)}, ponte)
    assert [p["speed"] for _m, p in ponte.chamadas] == [
        MOUSE_SPEED_MAX, MOUSE_SPEED_MIN]


def test_a_rolagem_tem_a_faixa_do_usuario() -> None:
    from pacotes import a06_navegacao as mod

    ponte = _Ponte()
    mod.vel_rolagem(_ctx(), {"gesto": "vel-rolagem",
                            "valor": str(SCROLL_SPEED_MIN - 3)}, ponte)
    assert ponte.chamadas[0][1]["scroll_speed"] == SCROLL_SPEED_MIN


