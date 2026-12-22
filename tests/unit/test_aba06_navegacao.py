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
from hefesto_dualsense4unix.core import modos
from hefesto_dualsense4unix.integrations.uinput_mouse import (
    DEFAULT_MOUSE_SPEED,
    MOUSE_SPEED_MAX,
    MOUSE_SPEED_MIN,
    SCROLL_SPEED_MIN,
)

TRANSPORTES = ("usb", "bt")
JOGADORES = (1, 2, 3, 4)
MODOS = (modos.NO_SERVICO_DUALSENSE, modos.NO_SERVICO_XBOX, modos.NO_SERVICO_NAVEGACAO)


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


def _ctx(transporte: str = "usb", jogador: int = 1, modo: str = modos.NO_SERVICO_DUALSENSE,
         **mouse: object):
    from pacotes import Contexto

    uniq = f"aa:bb:cc:00:00:0{jogador}"
    controle = {"uniq": uniq, "player": jogador, "connected": True, "transport": transporte,
                "battery_pct": 90, "is_primary": jogador == 1, "inputs": {}, "audio": {},
                "speaker": {}}
    mesa = [{"pref": f"p{jogador}", "jogador": jogador, "uniq": uniq, "nome": "Régua",
             "via": "USB" if transporte == "usb" else "Bluetooth", "cor": "cosmic-red",
             "mascara": "DualSense"}]
    emulacao = ({"enabled": False} if modo == modos.NO_SERVICO_NAVEGACAO
                else {"enabled": True, "flavor": modo})
    estado: dict = {"active_profile": "regua", "controllers": [controle], "mode": "desktop",
                    "gamepad_emulation": emulacao}
    if mouse:
        estado["mouse_emulation"] = dict(mouse)
    return Contexto(state=estado, mesa=mesa, conectados=[controle])


@pytest.fixture
def mod():
    from pacotes import a06_navegacao

    return a06_navegacao


@pytest.mark.parametrize("transporte", TRANSPORTES)
@pytest.mark.parametrize("jogador", JOGADORES)
@pytest.mark.parametrize("bloqueio", sorted(BLOQUEIO_DO_MOUSE_EM_PORTUGUES))
def test_a_velocidade_recusada_diz_por_que(mod, bloqueio: str, jogador: int, transporte: str) -> None:
    ponte = _Ponte({"status": "failed", "bloqueio": bloqueio})
    with pytest.raises(RuntimeError) as caiu:
        mod.vel_cursor(_ctx(transporte, jogador, speed=6), {"gesto": "vel-cursor", "valor": "7"}, ponte)
    assert str(caiu.value) == frase_da_recusa_do_mouse({"bloqueio": bloqueio})


def test_a_recusa_sem_motivo_nao_vira_queda_de_linha(mod) -> None:
    ponte = _Ponte({"status": "failed"})
    with pytest.raises(RuntimeError) as caiu:
        mod.vel_cursor(_ctx(speed=6), {"gesto": "vel-cursor", "valor": "7"}, ponte)
    assert str(caiu.value) == frase_da_recusa_do_mouse({})


def test_sem_resposta_continua_sendo_sem_resposta(mod) -> None:
    with pytest.raises(RuntimeError, match="não respondeu"):
        mod.vel_cursor(_ctx(speed=6), {"gesto": "vel-cursor", "valor": "7"}, _Ponte(muda=True))


@pytest.mark.parametrize("transporte", TRANSPORTES)
@pytest.mark.parametrize("jogador", JOGADORES)
@pytest.mark.parametrize("modo", MODOS)
def test_o_ok_manda_a_velocidade_pedida_sem_reclamar(mod, modo: str, jogador: int, transporte: str) -> None:
    ponte = _Ponte({"status": "ok", "enabled": True})
    mod.vel_cursor(_ctx(transporte, jogador, modo, speed=6), {"gesto": "vel-cursor", "valor": "7"}, ponte)
    assert ponte.chamadas == [("mouse.emulation.set", {"speed": 7, "origin": "manual"})]


def test_o_teclado_recusado_diz_o_estado_que_o_daemon_devolveu(mod) -> None:
    ponte = _Ponte({"status": "failed", "enabled": False,
                    "keyboard_emulation": {"enabled": True, "bloqueio": "modo_jogo"}})
    with pytest.raises(RuntimeError) as caiu:
        mod.teclado(_ctx(), {"valor": mod.TECLADO_DESATIVADO}, ponte)
    assert "modo jogo" in str(caiu.value)


def test_o_teclado_recusado_sem_bloco_nao_culpa_o_hefesto_de_estar_morto(mod) -> None:
    ponte = _Ponte({"status": "failed"})
    with pytest.raises(RuntimeError) as caiu:
        mod.teclado(_ctx(), {"valor": mod.TECLADO_DESATIVADO}, ponte)
    assert "pode estar desligado" not in str(caiu.value)
    assert "não disse por quê" in str(caiu.value)


def test_a_barra_sem_numero_reprova_e_nao_manda_nada(mod) -> None:
    ponte = _Ponte()
    with pytest.raises(RuntimeError, match="ficou como estava"):
        mod.vel_cursor(_ctx(speed=6), {"gesto": "vel-cursor"}, ponte)
    with pytest.raises(RuntimeError, match="Arraste o cursor da barra"):
        mod.vel_cursor(_ctx(speed=6), {"gesto": "vel-cursor"}, ponte)
    assert ponte.chamadas == []


def test_dois_arrastes_mandam_os_dois_numeros(mod) -> None:
    ctx, ponte = _ctx(speed=DEFAULT_MOUSE_SPEED), _Ponte()
    for numero in (9, 4, 11):
        mod.vel_cursor(ctx, {"gesto": "vel-cursor", "valor": str(numero)}, ponte)
    assert [p["speed"] for _m, p in ponte.chamadas] == [9, 4, 11]


def test_a_barra_manda_o_numero_dela_e_nao_o_do_tique(mod) -> None:
    ponte = _Ponte()
    mod.vel_cursor(_ctx(speed=3), {"gesto": "vel-cursor", "valor": "10"}, ponte)
    assert ponte.chamadas[0][1]["speed"] == 10


def test_a_barra_apara_o_cursor_na_faixa_do_produto(mod) -> None:
    ponte = _Ponte()
    mod.vel_cursor(_ctx(), {"gesto": "vel-cursor", "valor": str(MOUSE_SPEED_MAX + 5)}, ponte)
    mod.vel_cursor(_ctx(), {"gesto": "vel-cursor", "valor": str(MOUSE_SPEED_MIN - 5)}, ponte)
    assert [p["speed"] for _m, p in ponte.chamadas] == [MOUSE_SPEED_MAX, MOUSE_SPEED_MIN]


def test_a_rolagem_apara_na_faixa_do_produto(mod) -> None:
    ponte = _Ponte()
    mod.vel_rolagem(_ctx(), {"gesto": "vel-rolagem", "valor": str(SCROLL_SPEED_MIN - 3)}, ponte)
    assert ponte.chamadas[0][1]["scroll_speed"] == SCROLL_SPEED_MIN


def test_o_clique_do_touchpad_mostra_so_o_ponto_da_sua_posicao() -> None:
    import re

    from hefesto_dualsense4unix.interface import onde
    from hefesto_dualsense4unix.interface.desenho_da_experimental import sprite_dos_botoes
    from hefesto_dualsense4unix.utils.repo_files import encontrar_glifo

    arquivo = encontrar_glifo("touchpad.svg")
    assert arquivo is not None
    xs = sorted(float(x) for x in re.findall(r'<circle[^>]*\scx="([\d.]+)"', arquivo.read_text(encoding="utf-8")))
    assert len(xs) == 3, "o touchpad.svg não tem mais os três pontos dos cliques"
    motores = ("touchpad_left_press", "touchpad_middle_press", "touchpad_right_press")
    no_mapa = ("tp_esq", "tp_meio", "tp_dir")
    for i, x in enumerate(xs):
        for pagina, ancora, depois in (("06-navegacao.html", f'data-gesto="linha-de-botao" data-linha="{motores[i]}"', False),
                                       ("mapa-do-controle.html", f'data-b="{no_mapa[i]}"', True)):
            doc = onde.pagina(pagina, publicado=True).read_text(encoding="utf-8")
            em = doc.find(ancora)
            assert em > 0, f"{pagina} perdeu a linha {ancora}"
            comeco = doc.find("<svg", em) if depois else doc.rfind("<svg", 0, em)
            svg = doc[comeco:doc.find("</svg>", comeco)]
            pontos = [float(c) for c in re.findall(r'<circle[^>]*\scx="([\d.]+)"', svg)]
            assert pontos == [x], f"{pagina}: {ancora} mostra os pontos {pontos}, e só o {x} é dele"
        sprite = sprite_dos_botoes()
        simbolo = sprite.split(f'id="bt-{motores[i]}"', 1)[1].split("</symbol>", 1)[0]
        pontos = [float(c) for c in re.findall(r'<circle[^>]*\scx="([\d.]+)"', simbolo)]
        assert pontos == [x] and "<rect" not in simbolo, (
            f"a Experimental desenha {motores[i]} com os pontos {pontos}, e só o {x} é dele")
