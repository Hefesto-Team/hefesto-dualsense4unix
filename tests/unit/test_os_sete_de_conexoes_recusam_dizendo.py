#!/usr/bin/env python3
from __future__ import annotations

import pathlib
import sys
from typing import Any

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))

PAGINA = "08-conexoes.html"

GABINETE = {
    "faces": [{"nome": "Traseira", "portas": ["1", "2"], "perto": False,
               "alto": False},
              {"nome": "Frontal", "portas": ["3"], "perto": True,
               "alto": False}],
    "portas": {"1": {"caminho": None},
               "2": {"caminho": "3-1.1.4"},
               "3": {"caminho": None}},
}

UNIQ_RADIO = "aabbcc000001"
UNIQ_CABO = "aabbcc000002"
CONECTADOS = [
    {"uniq": UNIQ_RADIO, "index": 0, "transport": "bt", "connected": True,
     "player": 1, "player_slot": 1, "is_primary": True, "battery_pct": 95},
    {"uniq": UNIQ_CABO, "index": 1, "transport": "usb", "connected": True,
     "player": None, "player_slot": 2, "is_primary": False, "battery_pct": 95},
]

CEGO = {"controle": "p1", "texto": "Régua"}

DIRIGIDO: dict[str, dict[str, Any]] = {
    "escolher-aparelho": {"caminho": "3-1.1.4"},
    "escolher-entrada": {"entrada": "1"},
    "tirar-daqui": {"entrada": "2"},
    "nova-entrada": {"face": "0"},
    "nova-extensao": {"entrada": "2"},
    "nova-face": {"valor": "Lateral"},
}

DO_GABINETE = ("escolher-aparelho", "escolher-entrada", "tirar-daqui",
               "nova-entrada", "nova-extensao", "nova-face")


class PonteDeMentira:
    def __init__(self) -> None:
        self.chamadas: list[tuple[str, tuple, dict]] = []

    def __getattr__(self, nome: str):
        def registrar(*args: Any, **kwargs: Any):
            self.chamadas.append((nome, args, kwargs))
            return True
        return registrar


@pytest.fixture
def pac():
    import pacotes

    return pacotes


@pytest.fixture
def a08():
    from pacotes import a08_conexoes

    return a08_conexoes


@pytest.fixture(autouse=True)
def gabinete_de_ensaio(a08, monkeypatch):
    from hefesto_dualsense4unix.interface.logica_do_mapa import LogicaDoMapa
    from hefesto_dualsense4unix.utils.maquina import MapaDaMesa

    monkeypatch.setattr(a08, "_LOGICA",
                        LogicaDoMapa(MapaDaMesa.model_validate(GABINETE)),
                        raising=False)


def _gesto(pac, nome: str):
    fn = pac.gesto_da_pagina(PAGINA, nome)
    assert fn is not None, f"{PAGINA}:{nome} perdeu o dono"
    return fn


def _ctx(pac):
    return pac.Contexto(state={"active_profile": "regua"}, mesa=[],
                        conectados=CONECTADOS, estados={})


@pytest.mark.parametrize("nome", DO_GABINETE)
def test_o_clique_sem_o_argumento_do_botao_recusa_dizendo(pac, nome) -> None:
    p = PonteDeMentira()
    with pytest.raises((ValueError, RuntimeError)) as caiu:
        _gesto(pac, nome)(_ctx(pac), dict(CEGO), p)

    frase = str(caiu.value).strip()
    assert len(frase) >= 20, (
        f"{nome} recusou com {frase!r} — recusar DIZENDO é regra desta casa, e "
        f"uma frase de menos de vinte letras não diz o que fazer em seguida.")
    assert p.chamadas == [], (
        f"{nome} recusou o clique E AINDA ASSIM falou com o daemon "
        f"({[c[0] for c in p.chamadas]}). Recusa que grava é o pior dos dois "
        f"mundos: a tela diz que não deu, e o disco mudou.")


def test_escolher_aparelho_guarda_na_mao_e_nao_fala_com_o_daemon(pac, a08) -> None:
    p = PonteDeMentira()
    _gesto(pac, "escolher-aparelho")(
        _ctx(pac), {**CEGO, **DIRIGIDO["escolher-aparelho"]}, p)

    assert a08._LOGICA.escolhido == "3-1.1.4", (
        "o aparelho não ficou na mão — sem isso o segundo tempo não tem o que "
        "pôr na entrada, e o gesto de dois tempos vira dois cliques mudos.")
    assert p.chamadas == [], (
        "escolher passou a gravar. Escolher é estado de TELA: gravar aqui "
        "poria no `maquina.json` uma escolha que quem usa ainda não confirmou.")


@pytest.mark.parametrize("nome", ["tirar-daqui", "nova-entrada",
                                  "nova-extensao", "nova-face"])
def test_os_quatro_que_gravam_mandam_o_gabinete_inteiro(pac, nome) -> None:
    p = PonteDeMentira()
    _gesto(pac, nome)(_ctx(pac), {**CEGO, **DIRIGIDO[nome]}, p)

    assert [c[0] for c in p.chamadas] == ["machine_declare"], (
        f"{nome} chamou {[c[0] for c in p.chamadas]}. Ele grava o desenho do "
        f"gabinete, e o caminho é um só.")
    documento = p.chamadas[0][1][0]
    assert set(documento) == {"mapa"}, (
        f"{nome} declarou {sorted(documento)} — o mapa não escreve noutra "
        f"seção do `maquina.json`.")
    assert documento["mapa"]["faces"], (
        f"{nome} mandou o mapa SEM FACES. `fundir_declaracao` troca a lista "
        f"inteira: isto apagaria do disco o gabinete que quem usa desenhou.")


def test_o_gesto_de_dois_tempos_grava_no_segundo(pac) -> None:
    p = PonteDeMentira()
    _gesto(pac, "escolher-aparelho")(
        _ctx(pac), {**CEGO, "caminho": "3-1.1.4"}, p)
    assert p.chamadas == [], "o primeiro tempo gravou"

    _gesto(pac, "escolher-entrada")(_ctx(pac), {**CEGO, "entrada": "1"}, p)
    assert [c[0] for c in p.chamadas] == ["machine_declare"]
    portas = p.chamadas[0][1][0]["mapa"]["portas"]
    assert portas["1"]["caminho"] == "3-1.1.4", (
        "o segundo tempo não pôs o aparelho na entrada clicada.")
    assert not portas["2"]["caminho"], (
        "um aparelho está em UM lugar: pôr na 1 tem de tirar da 2, no mesmo "
        "gesto. Sem isso o mesmo dongle apareceria em duas entradas.")


def test_escolher_entrada_sem_o_primeiro_tempo_recusa_dizendo(pac) -> None:
    p = PonteDeMentira()
    with pytest.raises(RuntimeError) as caiu:
        _gesto(pac, "escolher-entrada")(_ctx(pac), {**CEGO, "entrada": "1"}, p)
    assert "dois tempos" in str(caiu.value), (
        f"a recusa virou {str(caiu.value)!r} e parou de ensinar o gesto.")
    assert p.chamadas == []


@pytest.mark.parametrize("nome", DO_GABINETE)
def test_os_seis_do_gabinete_estao_declarados_sem_eco(a08, nome) -> None:
    assert nome in a08.SEM_ECO, (
        f"{nome} saiu do `SEM_ECO`. Ele grava no `maquina.json` e o daemon não "
        f"republica isso — a régua do piloto vai chamá-lo de mudo para sempre.")


def test_todo_sem_eco_desta_aba_tem_razao_escrita(a08) -> None:
    razoes = a08.RAZAO_DO_SEM_ECO
    assert set(a08.SEM_ECO) == set(razoes), (
        "o `SEM_ECO` e o dicionário das razões divergem: "
        f"{sorted(set(a08.SEM_ECO) ^ set(razoes))}")
    mudos = [nome for nome, razao in razoes.items() if len(razao.split()) < 4]
    assert mudos == [], (
        f"estes gestos estão em `SEM_ECO` e ninguém escreveu por quê: {mudos}. "
        f"Uma declaração sem razão é indistinguível de um defeito escondido — "
        f"a próxima pessoa não tem como saber se o daemon não ecoa ou se o "
        f"gesto parou de funcionar.")


def test_nenhum_dos_sete_e_o_monte_c(pac, a08) -> None:
    mentirosos = []
    for nome in DO_GABINETE:
        p = PonteDeMentira()
        try:
            _gesto(pac, nome)(_ctx(pac), {**CEGO, **DIRIGIDO[nome]}, p)
        except (ValueError, RuntimeError):
            continue
        if not p.chamadas and nome not in a08.SEM_ECO:
            mentirosos.append(nome)
    assert mentirosos == [], (
        f"{mentirosos} aceitaram o clique, não falaram com o daemon e não estão "
        f"declarados em `SEM_ECO`. Isto é o 'responde calado': a tela diz "
        f"aplicado e nada aconteceu.")
