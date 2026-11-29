"""O apagado das abas 06 e 08 e do topo segue a regra da casa (sprint
O-APAGADO-DAS-ABAS-06-08-E-DO-TOPO-SEGUE-A-REGRA-DA-CASA-01).

D-09S-BOTAO-SEM-TRABALHO e D-1610-O-CINZA-SAI-DA-LETRA: o apagado tem a borda e a letra do
`monta.CSS_FOLHA` e a opacidade dele. Quatro regras locais passavam por cima: o `.btn.apagado` da 06
(`.4`), o `.soltar`/`.lampada` e o `.btn.apagado` da 08 (`.5` e `.55`), o `.seg button:disabled`
do topo (a letra do aceso, sem opacidade) e o `pointer-events:none` do mini apagado dos lançadores.

A régua lê o CSS de cada página desenhada (`mockup/`): toda regra cujo seletor fala de `apagado`
ou de `.seg button:disabled` declara a opacidade da casa ou nenhuma, a letra `var(--fg)` do
`:disabled` só vem com a opacidade, e o mini apagado dos lançadores nunca perde o clique. A mordida
roda o detector sobre o defeito de cada regra e exige que ele reprove.
"""
from __future__ import annotations

import pathlib
import re
import sys

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
INTERFACE = RAIZ / "src" / "hefesto_dualsense4unix" / "interface"
sys.path.insert(0, str(INTERFACE))

import monta

PAGINAS = [
    "01-jogar.html", "02-controles.html", "03-gatilhos.html", "04-iluminacao.html",
    "05-vibracao.html", "06-navegacao.html", "07-lancadores.html", "08-conexoes.html",
    "09-sistema.html", "10-perfis.html",
]
REGRA = re.compile(r"([^{}]+)\{([^{}]*)\}")
SELETOR_DO_APAGADO = re.compile(r"apagado|\.seg button:disabled")
OPACIDADE = re.compile(r"(?<![-\w])opacity\s*:\s*([\d.]+)")
LETRA_DO_ACESO = re.compile(r"(?<![-\w])color\s*:\s*var\(--fg\)")


def _opacidade_da_casa() -> float:
    regra = re.search(r"\.btn\.apagado,\.seg button\.apagado\{([^}]*)\}", monta.CSS_FOLHA)
    assert regra, "a regra do apagado saiu do `monta.CSS_FOLHA`"
    achada = OPACIDADE.search(regra.group(1))
    assert achada, "a regra do apagado da casa perdeu a opacidade"
    return float(achada.group(1))


def _infracoes(css: str, casa: float) -> list[str]:
    fora = []
    for seletor, corpo in REGRA.findall(re.sub(r"/\*.*?\*/", "", css, flags=re.S)):
        seletor = " ".join(seletor.split())
        if not SELETOR_DO_APAGADO.search(seletor):
            continue
        opaca = OPACIDADE.search(corpo)
        if opaca and abs(float(opaca.group(1)) - casa) > 1e-3:
            fora.append(f"{seletor}: opacidade {opaca.group(1)} em vez de {casa}")
        if (LETRA_DO_ACESO.search(corpo) and not opaca and ":disabled" in seletor
                and not seletor.endswith(":hover")):
            fora.append(f"{seletor}: a letra do aceso, sem a opacidade da casa")
    return fora


def _perde_o_clique(css: str) -> list[str]:
    return [" ".join(s.split()) for s, c in REGRA.findall(css)
            if re.search(r"\.lf\b[^,]*\.apagado", s) and "pointer-events" in c]


def _css(aba: str) -> str:
    texto = (RAIZ / "mockup" / aba).read_text(encoding="utf-8")
    return "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", texto, flags=re.S))


@pytest.mark.parametrize("aba", PAGINAS)
def test_nenhuma_regra_do_apagado_foge_da_opacidade_da_casa(aba: str) -> None:
    casa = _opacidade_da_casa()
    assert _infracoes(_css(aba), casa) == []


def test_o_topo_apaga_o_botao_desligado_pela_regra_da_casa() -> None:
    topo = (INTERFACE / "topo.html").read_text(encoding="utf-8")
    regra = re.search(r"\.seg button:disabled\{([^}]*)\}", topo)
    assert regra, "o `.seg button:disabled` saiu do topo.html"
    opaca = OPACIDADE.search(regra.group(1))
    assert opaca, "o botão desligado do topo voltou a ter a letra do aceso"
    assert float(opaca.group(1)) == _opacidade_da_casa()


def test_o_mini_apagado_dos_lancadores_recebe_o_clique() -> None:
    assert _perde_o_clique(_css("07-lancadores.html")) == []


def test_a_casa_cobre_o_soltar_e_a_lampada_da_08_com_a_mesma_opacidade() -> None:
    casa = _opacidade_da_casa()
    regra = re.search(r"\.lampada\.apagado,\.soltar\.apagado\{([^}]*)\}", monta.CSS_FOLHA)
    assert regra, "o `.soltar`/`.lampada` apagados da 08 perderam a regra da casa"
    opaca = OPACIDADE.search(regra.group(1))
    assert opaca and float(opaca.group(1)) == casa


@pytest.mark.parametrize("defeito", [
    ".btn.apagado,.btn.apagado:hover { opacity:.4;cursor:not-allowed;background:none }",
    ".radio .soltar.apagado,.radio .lampada.apagado{cursor:not-allowed;opacity:.5}",
    ".btn.apagado{border-color:var(--border-forte);color:var(--fg);opacity:.55;cursor:help}",
    ".seg button:disabled{border-color:var(--border-sutil);color:var(--fg);cursor:not-allowed}",
])
def test_a_regua_morde_cada_regra_local_que_passava_por_cima(defeito: str) -> None:
    assert _infracoes(defeito, _opacidade_da_casa()), defeito


def test_a_regua_morde_o_clique_barrado_do_mini_apagado() -> None:
    assert _perde_o_clique(".lf .btn.mini.apagado { pointer-events:none }")
