"""O mapa diz os canais da porta das extensões (D-2911-O-MAPA-TEM-UMA-LINHA-POR-CANAL-DA-PORTA).

A porta (`mods/manifesto.py`) oferece tópicos de leitura e canais de escrita, e o caminho de cada um
muda com o transporte do controle. Cada um tem uma linha `plataforma.porta.<canal>` no mapa, com o
canal do cabo, o do rádio e a confiança pelo que foi medido: `parcial` e `inferido-do-codigo`
enquanto só há prova de régua. Tópico ou escrita novos no manifesto sem linha reprovam aqui.
"""

from __future__ import annotations

import csv
import pathlib
import re
from collections.abc import Mapping, Sequence

import pytest

from hefesto_dualsense4unix.mods import manifesto

RAIZ = pathlib.Path(__file__).resolve().parents[2]

MAPA = RAIZ / "docs" / "data" / "mapa-controles.csv"

PREFIXO = "plataforma.porta."

CANAIS = frozenset({"hidraw", "uhid", "evdev", "sysfs", "dbus", "alsa-pipewire", "outro"})


def _linhas_do_dualsense() -> dict[str, dict[str, str]]:
    with MAPA.open(encoding="utf-8", newline="") as arquivo:
        return {r["chave"]: r for r in csv.DictReader(arquivo) if r["controle"] == "dualsense"}


def chave_da_leitura(topico: str) -> str:
    return PREFIXO + topico.replace(".", "_")


def chave_da_escrita(canal: str) -> str:
    return PREFIXO + "escrever_" + canal


def escritas_do_manifesto() -> list[str]:
    return [k.split(":", 1)[1] for k in manifesto._O_QUE_DEIXA if k.startswith("escrever:")]


def sem_linha(
    topicos: Sequence[str], escritas: Sequence[str], linhas: Mapping[str, object],
) -> list[str]:
    """As chaves do mapa que a porta pede e que não existem."""
    pedidas = [chave_da_leitura(t) for t in topicos] + [chave_da_escrita(e) for e in escritas]
    return [chave for chave in pedidas if chave not in linhas]


def test_todo_topico_de_leitura_da_porta_tem_linha_no_mapa() -> None:
    """Prova da D-2911-O-MAPA-TEM-UMA-LINHA-POR-CANAL-DA-PORTA."""
    faltam = sem_linha(list(manifesto.TOPICOS_DE_LEITURA), [], _linhas_do_dualsense())
    assert faltam == [], f"a porta lê e o mapa não tem linha: {faltam}"


def test_toda_escrita_do_manifesto_tem_linha_no_mapa() -> None:
    escritas = escritas_do_manifesto()
    obrigatorias = {"luz", "vibracao", "gatilho", "haptica", "som", "leds", "corpo", "mira"}
    assert obrigatorias <= set(escritas)
    faltam = sem_linha([], escritas, _linhas_do_dualsense())
    assert faltam == [], f"a porta escreve e o mapa não tem linha: {faltam}"


def test_topico_novo_de_mentira_reprova() -> None:
    topicos = [*manifesto.TOPICOS_DE_LEITURA, "mentira.nova"]
    assert sem_linha(topicos, [], _linhas_do_dualsense()) == [chave_da_leitura("mentira.nova")]


def test_escrita_nova_de_mentira_reprova() -> None:
    escritas = [*escritas_do_manifesto(), "mentira"]
    assert sem_linha([], escritas, _linhas_do_dualsense()) == [chave_da_escrita("mentira")]


def test_a_regua_morde_sem_a_linha() -> None:
    linhas = _linhas_do_dualsense()
    sem_a_do_som = {k: v for k, v in linhas.items() if k != chave_da_leitura("jogo.som")}
    assert sem_linha(list(manifesto.TOPICOS_DE_LEITURA), [], sem_a_do_som) == [
        chave_da_leitura("jogo.som")]


def _as_da_porta() -> list[dict[str, str]]:
    achadas = [r for k, r in _linhas_do_dualsense().items() if k.startswith(PREFIXO)]
    assert len(achadas) >= len(manifesto.TOPICOS_DE_LEITURA) + len(escritas_do_manifesto()), (
        "a régua leu menos linhas da porta do que há canais: passaria por vacuidade")
    return achadas


def test_toda_linha_da_porta_diz_o_canal_do_cabo_e_o_do_radio() -> None:
    for r in _as_da_porta():
        assert r["cabo_canal"] in CANAIS and r["radio_canal"] in CANAIS, r["chave"]
        assert r["cabo_codigo_ref"] and r["radio_codigo_ref"], r["chave"]


def test_a_confianca_e_a_do_que_foi_medido() -> None:
    for r in _as_da_porta():
        for lado in ("cabo", "radio"):
            forte = r[f"{lado}_aciona"] == "sim" or r[f"{lado}_de_onde_sei"] == "medido"
            assert not forte or r["teste_que_morde"], (
                f"{r['chave']} [{lado}]: afirmação forte sem teste que morda")
            assert r[f"{lado}_aciona"] in {"parcial", "não", "sim"}, r["chave"]
            assert r[f"{lado}_de_onde_sei"] in {"inferido-do-codigo", "medido"}, r["chave"]


def test_o_canal_da_linha_que_segue_outra_e_o_da_outra() -> None:
    linhas = _linhas_do_dualsense()
    seguidas = 0
    for r in _as_da_porta():
        achou = re.search(r"mesmo caminho da linha `([a-z_.]+)`", r["cabo_detalhe"])
        if achou is None:
            continue
        seguidas += 1
        dona = linhas[achou.group(1)]
        assert (r["cabo_canal"], r["radio_canal"]) == (dona["cabo_canal"], dona["radio_canal"]), (
            f"{r['chave']} diz seguir `{dona['chave']}` e os canais divergem")
    assert seguidas >= 10, "a régua achou poucas linhas que seguem outra"


@pytest.mark.parametrize("canal,cabo,radio", [
    ("jogo_som", "alsa-pipewire", "alsa-pipewire"),
    ("microfone_nivel", "alsa-pipewire", "alsa-pipewire"),
    ("escrever_haptica", "alsa-pipewire", "hidraw"),
    ("escrever_leds", "hidraw", "hidraw"),
    ("escrever_som", "alsa-pipewire", "hidraw"),
    ("jogo_identidade", "outro", "outro"),
])
def test_o_caminho_de_cada_canal_do_que_o_codigo_faz(canal: str, cabo: str, radio: str) -> None:
    r = _linhas_do_dualsense()[PREFIXO + canal]
    assert (r["cabo_canal"], r["radio_canal"]) == (cabo, radio)
