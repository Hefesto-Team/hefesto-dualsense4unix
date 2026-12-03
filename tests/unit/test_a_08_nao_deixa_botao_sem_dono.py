#!/usr/bin/env python3
"""A 08 não desenha botão que ninguém atende (AS-QUATRO-LINHAS-DA-08-SEM-DONO-01, 08/10/2026).

Os três gestos que ficavam sem atendente (`custo-som`, `custo-vibracao`,
`custo-luz`) SAÍRAM do desenho: o som e a vibração da linha são colunas que só mostram
(`<span class="coluna">`, as cinco fixas de 02/12/2026, sem a luz). O quarto, `novo-hub`, VOLTOU
em 08/10/2026 (A-08-MOSTRA-O-DESENHO…-01) com dono: abre a pergunta curta, e o ato é da
`LogicaDoMapa`. Cada caso diz a mordida.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest


from hefesto_dualsense4unix.interface import conexoes as tela
from hefesto_dualsense4unix.interface.pacotes import GESTOS, a06_navegacao, a08_conexoes, camada

from tests.unit.test_a_secao_do_radio_transplantada import (  # noqa: F401
    U1,
    U2,
    U3,
    _campos,
    _ctx,
    _estado,
    a08,
    mesa,
)

from tests.conftest import skip_sem_gi_real

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))

SAIRAM = ("custo-som", "custo-vibracao", "custo-luz")
VOLTARAM = ("novo-hub", "novo-hub-gravar", "novo-hub-cancelar")


def _gestos(html: str) -> set[str]:
    return set(re.findall(r'data-gesto="([^"]+)"', html))


def test_a_lista_dos_sem_gesto_ficou_vazia() -> None:
    """MORDIDA: ponha `"novo-hub": "razão"` em `a08_conexoes.SEM_GESTO`."""
    assert a08_conexoes.SEM_GESTO == {}, sorted(a08_conexoes.SEM_GESTO)
    assert a06_navegacao.SEM_GESTO == {}, sorted(a06_navegacao.SEM_GESTO)


def test_os_tres_nao_estao_na_camada_nem_no_registro() -> None:
    """MORDIDA: devolva `("08-conexoes.html", "custo-som"): _T` à tabela da `camada`."""
    for g in SAIRAM:
        assert ("08-conexoes.html", g) not in camada.CAMADA, f"{g} voltou à tabela da camada"
        assert ("08-conexoes.html", g) not in GESTOS, f"{g} ganhou atendente"


def test_a_linha_do_controle_mostra_som_e_vibracao_sem_botao(
    request: pytest.FixtureRequest,
) -> None:
    """MORDIDA: troque o `<span class="coluna">` do gerador por `<button data-gesto=...>`."""
    sala = _campos(request.getfixturevalue("mesa"))["radio-sala"]
    assert not (_gestos(sala) & set(SAIRAM)), _gestos(sala) & set(SAIRAM)
    colunas = re.findall(r'<(?:span|button) class="coluna (?:som|vibra)[^"]*"[^>]*>', sala)
    assert colunas, "a linha perdeu as colunas de som e vibração"
    for tag in colunas:
        assert tag.startswith("<span") and "data-gesto" not in tag, tag
        assert 'role="img"' in tag and "aria-label=" in tag and "aria-pressed" not in tag, tag
    assert any(" off" not in t.split('"')[1] for t in colunas), "nenhuma coluna acesa"
    assert any(" off" in t.split('"')[1] for t in colunas), "nenhuma coluna apagada"
    assert 'class="coluna som alem"' in sala, "a marca além do limite sumiu"


def test_a_cena_nao_guarda_a_luz_que_a_linha_nao_desenha(request: pytest.FixtureRequest) -> None:
    """A linha de cinco colunas não desenha a luz desde 02/12/2026: a cena não a carrega, e quem
    diz se a barra está acesa é a Iluminação (`a04_iluminacao.estado_da_tira`).

    MORDIDA: devolva ``"luz": True`` aos aparelhos da cena.
    """
    pacote = request.getfixturevalue("mesa")
    estado = _estado()
    cena = pacote.cena_do_radio(_ctx(estado))
    assert cena["aparelhos"], "a cena ficou sem aparelho: a régua não mediu nada"
    assert not [a["id"] for a in cena["aparelhos"] if "luz" in a]
    assert "selo-zero" not in pacote.campos_do_radio(_ctx(estado))["radio-sala"]
    assert not hasattr(pacote, "_a_luz_acesa")


def test_nenhum_gesto_da_sala_fica_sem_atendente(request: pytest.FixtureRequest) -> None:
    """MORDIDA: acrescente `data-gesto="inventado"` a uma marca da linha."""
    sala = _campos(request.getfixturevalue("mesa"))["radio-sala"]
    sem_dono = {g for g in _gestos(sala) if ("08-conexoes.html", g) not in GESTOS}
    assert not sem_dono, f"gesto sem atendente na sala: {sorted(sem_dono)}"


def test_o_microfone_continua_botao_com_dono(request: pytest.FixtureRequest) -> None:
    """O `custo-mic` TEM atendente e fica clicável (mordida: tire-lhe o `@gesto`)."""
    assert ("08-conexoes.html", "custo-mic") in GESTOS
    assert 'data-gesto="custo-mic"' in _campos(request.getfixturevalue("mesa"))["radio-sala"]


def test_os_tres_do_hub_tem_dono_na_camada_e_no_registro() -> None:
    """MORDIDA: tire `novo-hub-gravar` do `camada.py` ou o `@gesto` dele do pacote."""
    for g in VOLTARAM:
        assert ("08-conexoes.html", g) in camada.CAMADA, f"{g} saiu da tabela da camada"
        assert ("08-conexoes.html", g) in GESTOS, f"{g} ficou sem atendente"


def test_a_face_dos_hubs_tem_o_botao_de_acrescentar_com_ou_sem_extensao() -> None:
    """MORDIDA: faça `html_do_mapa` só desenhar a face dos hubs `if houver_extensao:` (o defeito
    de antes)."""
    for extensoes in ({}, {"1": "1a"}):
        html = tela.html_do_mapa(
            [{"nome": "Traseira", "portas": [1, 2]}],
            quem_esta={}, extensoes=extensoes,
            veredito_de=lambda numero, esticada: ("", numero, ""),
            rotulos={"vazia": "vazia", "por_extensao": "ext", "nova_entrada": "nova"},
            dicas={"esticada": "", "enumera": "", "nova_entrada": ""})
        assert "Hubs e extensões" in html, "a face dos hubs sumiu"
        cabecalho = html.split("Hubs e extensões")[1].split("mm-grade")[0]
        assert 'data-gesto="novo-hub"' in cabecalho and "Acrescentar hub" in cabecalho
        assert 'aria-expanded="false"' in cabecalho and "hub-pergunta" not in html


def test_a_pagina_do_ensaio_nao_tem_os_tres_que_sairam() -> None:
    """MORDIDA: rode o gerador com o botão devolvido (`aba08.py`) e regenere o mockup."""
    pagina = (RAIZ / "mockup" / "08-conexoes.html").read_text(encoding="utf-8")
    achados = _gestos(pagina) & set(SAIRAM)
    assert not achados, f"o ensaio voltou a desenhar {sorted(achados)}"
    assert set(VOLTARAM) <= _gestos(pagina), "o desenho perdeu o botão do hub ou a pergunta"


@skip_sem_gi_real
def test_a_coluna_acesa_se_distingue_da_apagada_e_nao_parece_botao(
    request: pytest.FixtureRequest,
) -> None:
    """No WebKit: a coluna ligada é de borda cheia, a apagada tracejada, e as duas só dizem.

    MORDIDA: apague do CSS (`aba08.py`) o bloco `.radio .coluna.off` — a coluna apagada volta a
    parecer acesa.
    """
    import json

    from hefesto_dualsense4unix.interface import onde
    from tests.unit.test_a_conexoes_cabe_na_tela import _no_webkit

    sala = _campos(request.getfixturevalue("mesa"))["radio-sala"]
    classes = set(re.findall(r'<span class="(coluna (?:som|vibra)[^"]*)"', sala))
    assert any(" off" in c for c in classes) and any(" off" not in c for c in classes), classes
    pedaco = "".join(f'<span class="{c}" role="img" aria-label="x">v</span>'
                     for c in sorted(classes))
    js = ("(function(){const d=document.createElement('div');d.className='radio';"
          f"d.innerHTML={json.dumps(pedaco)};document.body.appendChild(d);"
          "return JSON.stringify([...d.querySelectorAll('.coluna')].map(x=>{"
          "const c=getComputedStyle(x);"
          "return [x.className,x.classList.contains('off'),c.borderTopStyle,c.cursor]}))})()")
    lidas = _no_webkit(onde.pagina("08-conexoes.html"), (1200, 800), [js])
    dados = lidas[-1] if isinstance(lidas[-1], list) else json.loads(lidas[-1])
    acesas = [x for x in dados if not x[1]]
    apagadas = [x for x in dados if x[1]]
    assert acesas and apagadas, dados
    assert {x[2] for x in acesas} == {"solid"}, acesas
    assert {x[2] for x in apagadas} == {"dashed"}, apagadas
    assert "pointer" not in {x[3] for x in dados}, dados
