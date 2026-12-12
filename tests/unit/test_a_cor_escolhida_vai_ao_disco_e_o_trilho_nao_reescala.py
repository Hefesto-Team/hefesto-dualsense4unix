from __future__ import annotations

import json
import pathlib
import sys

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
for _p in (str(RAIZ / "src"), str(RAIZ / "src" / "hefesto_dualsense4unix" / "interface")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

UNIQ = "aa:bb:cc:00:00:01"
CHAVE = "aabbcc000001"

MESA = [{"pref": "p1", "uniq": UNIQ, "jogador": 1, "cor": "white",
         "nome": "White", "via": "USB", "transporte": "usb"}]

ACESO = {"uniq": UNIQ, "index": 0, "transport": "usb", "connected": True,
         "player": 1, "player_slot": 1, "is_primary": True,
         "lightbar_rgb": [0, 0, 255], "lightbar_on": True,
         "lightbar_source": "sysfs"}

FORA_DA_GUIA = (40, 80, 180)


@pytest.fixture
def a04():
    from pacotes import a04_iluminacao

    return a04_iluminacao


@pytest.fixture
def pac():
    import pacotes

    return pacotes


def _ctx(pac, *, perfil="regua", aceso=None):
    corpo = dict(ACESO)
    if aceso is not None:
        corpo.update(aceso)
    return pac.Contexto(state={"active_profile": perfil},
                        mesa=list(MESA), conectados=[corpo], estados={})


class PonteDeMentira:
    def __init__(self) -> None:
        self.corpo = {"aplicado_em": [UNIQ], "guardado_em": []}
        self.chamadas: list[tuple[str, tuple, dict]] = []

    def __getattr__(self, nome: str):
        def registrar(*args, **kwargs):
            self.chamadas.append((nome, args, kwargs))
            return True if nome == "chamar" else self.corpo

        return registrar


def _semear(nome: str, *, campos: dict | None = None, brilho_global: float = 1.0):
    from hefesto_dualsense4unix.profiles.loader import save_profile
    from hefesto_dualsense4unix.profiles.schema import (
        ControllerOverrides,
        LedsConfig,
        MatchAny,
        Profile,
    )

    prof = Profile(
        name=nome,
        match=MatchAny(),
        leds=LedsConfig(lightbar=FORA_DA_GUIA, lightbar_brightness=brilho_global),
        controllers={CHAVE: ControllerOverrides(leds=LedsConfig(**(campos or {})))},
    )
    return save_profile(prof, origem="regua")


def _do_disco(caminho) -> dict:
    return json.loads(pathlib.Path(caminho).read_text(encoding="utf-8"))


def _cor_no_disco(caminho) -> list | None:
    dado = _do_disco(caminho)
    return ((dado.get("controllers") or {}).get(CHAVE, {}).get("leds") or {}).get("lightbar")


def test_clicar_num_tom_grava_a_cor_no_override_do_usuario(pac, a04):
    caminho = _semear("regua", campos={"lightbar_brightness": 0.49})
    assert _cor_no_disco(caminho) is None, "o semeado tem de nascer SEM cor"

    a04.cor(_ctx(pac), {"uniq": UNIQ, "hex": "FF8000",
                        "tipo": "button", "evento": "click"}, PonteDeMentira())

    assert _cor_no_disco(caminho) == [255, 128, 0]


def test_a_cor_gravada_leva_a_procedencia_do_numero_de_hoje(pac, a04):
    caminho = _semear("regua")
    a04.cor(_ctx(pac), {"uniq": UNIQ, "hex": "FF8000",
                        "tipo": "button", "evento": "click"}, PonteDeMentira())

    leds = _do_disco(caminho)["controllers"][CHAVE]["leds"]
    assert leds["lightbar_para_o_numero"] == 1


def test_gravar_a_cor_preserva_o_brilho_que_ja_estava(pac, a04):
    caminho = _semear("regua", campos={"lightbar_brightness": 0.49})
    a04.cor(_ctx(pac), {"uniq": UNIQ, "hex": "FF8000",
                        "tipo": "button", "evento": "click"}, PonteDeMentira())

    leds = _do_disco(caminho)["controllers"][CHAVE]["leds"]
    assert leds["lightbar_brightness"] == pytest.approx(0.49)
    assert leds["lightbar"] == [255, 128, 0]


def test_apagar_a_barra_pelo_trilho_tambem_grava(pac, a04):
    caminho = _semear("regua", campos={"lightbar": [255, 128, 0]})
    a04.brilho(_ctx(pac), {"uniq": UNIQ, "valor": "0",
                           "tipo": "input", "evento": "change"}, PonteDeMentira())

    leds = _do_disco(caminho)["controllers"][CHAVE]["leds"]
    assert leds["lightbar_brightness"] == 0.0
    assert _cor_no_disco(caminho) == [255, 128, 0]


def test_o_trilho_de_brilho_nao_grava_cor(pac, a04):
    caminho = _semear("regua", campos={"lightbar_brightness": 0.5})
    a04.brilho(_ctx(pac), {"uniq": UNIQ, "valor": "70",
                           "tipo": "input", "evento": "change"}, PonteDeMentira())

    assert _cor_no_disco(caminho) is None


def _rgb_que_saiu(ponte: PonteDeMentira) -> tuple:
    nome, args, _kwargs = ponte.chamadas[-1]
    assert nome == "led_set_detalhado", ponte.chamadas
    return tuple(args[0])


def test_o_trilho_manda_a_cor_do_disco_e_nao_a_luz_acesa(pac, a04):
    _semear("regua", campos={"lightbar": list(FORA_DA_GUIA),
                             "lightbar_brightness": 0.5})
    ponte = PonteDeMentira()
    a04.brilho(_ctx(pac, aceso={"lightbar_rgb": [20, 40, 90]}),
               {"uniq": UNIQ, "valor": "70", "tipo": "input", "evento": "change"},
               ponte)

    assert _rgb_que_saiu(ponte) == FORA_DA_GUIA
    assert ponte.chamadas[-1][2]["brightness"] == pytest.approx(0.70)


def test_arrastar_dez_vezes_nao_escurece_a_cor(pac, a04):
    _semear("regua", campos={"lightbar": list(FORA_DA_GUIA),
                             "lightbar_brightness": 0.5})
    aceso = [20, 40, 90]
    for _ in range(10):
        ponte = PonteDeMentira()
        a04.brilho(_ctx(pac, aceso={"lightbar_rgb": list(aceso)}),
                   {"uniq": UNIQ, "valor": "50", "tipo": "input",
                    "evento": "change"}, ponte)
        saiu = _rgb_que_saiu(ponte)
        aceso = [max(0, min(255, int(c * 0.5))) for c in saiu]

    assert saiu == FORA_DA_GUIA
    assert aceso == [20, 40, 90], "a barra escureceu de volta em volta"


def test_a_cor_guardada_le_o_cru_e_devolve_none_quando_nao_ha(a04):
    assert a04._a_cor_guardada({}, UNIQ) is None
    assert a04._a_cor_guardada({"controllers": {CHAVE: {"leds": {}}}}, UNIQ) is None
    assert a04._a_cor_guardada(
        {"controllers": {CHAVE: {"leds": {"lightbar_brightness": 0.5}}}}, UNIQ) is None
    assert a04._a_cor_guardada(
        {"controllers": {CHAVE: {"leds": {"lightbar": [1, 2, 3]}}}}, UNIQ) == (1, 2, 3)


def test_perfil_ativo_sem_arquivo_no_disco_nao_derruba_o_gesto(pac, a04):
    ponte = PonteDeMentira()
    a04.cor(_ctx(pac, perfil="perfil-que-nao-existe"),
            {"uniq": UNIQ, "hex": "FF8000", "tipo": "button", "evento": "click"},
            ponte)

    assert _rgb_que_saiu(ponte) == (255, 128, 0)
