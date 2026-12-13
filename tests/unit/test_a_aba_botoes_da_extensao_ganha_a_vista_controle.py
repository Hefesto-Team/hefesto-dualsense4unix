from __future__ import annotations

import json
import pathlib
import re
from typing import Any

from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import (  # noqa: F401
    ctx,
    lar,
)
from tests.unit.test_a_janela_da_extensao_age_e_gere_os_aparelhos import (  # noqa: F401
    _Ponte,
    janela,
)
from tests.unit.test_a_janela_das_extensoes_desenha_os_botoes_que_viram_acao import (
    _ABRIR,
    VISTAS,
    _abrir,
    _linha,
    _no_disco,
    _pintura,
)
from tests.unit.apoio_a_linha_sem_aparelho_fica_a_direita_do_parear import (  # noqa: F401
    no_webkit,
    pagina_fresca,
)

VERMELHO = {"ligado": True, "ao_vivo": {"controles": [
    {"jogador": 1, "cor": "Cosmic Red", "apertados": []}], "escritas": []}}
MAO = ["triangle", "circle", "cross", "square", "r1", "r2", "r3", "options", "touchpad"]


def _escolher(a07: Any, ctx: Any, ponte: _Ponte, v: str) -> str:
    return exp.janela_pintada(a07.escolher_o_botao(ctx, {"v": f"toque:{v}"}, ponte)["blocos"])


def _etiquetas(html: str, opcao: str) -> dict[str, str]:
    return dict(re.findall(rf'data-v="toque:{opcao}:([a-z_0-9]+)" data-dica="[^"]*">'
                           r'<svg[^>]*>.*?</svg><span>([^<]*)</span>', html, re.S))


def _na_lista(html: str, opcao: str, botao: str) -> str:
    achado = re.search(r"<option selected>([^<]*)</option>", _linha(html, opcao, botao))
    return achado.group(1) if achado else ""


def test_a_troca_de_vista_mostra_o_controle_e_as_duas_dizem_o_guardado(
        janela: Any, ctx: Any, lar: Any) -> None:
    a07, ponte, html = _abrir(janela, _Ponte(VERMELHO), agora_em="coluna")
    assert re.search(r'class="on" aria-pressed="true" data-gesto="escolher-o-botao" '
                     r'data-v="toque:lista">Lista</button>', html)
    assert 'class="mj-vc"' not in html and 'class="mj-lados"' in html
    controle = _escolher(a07, ctx, ponte, "controle")
    assert 'class="mj-vc"' in controle and 'class="mj-lados"' not in controle
    pinturas = re.findall(r'<div class="cv-lugar"(?: data-cv="botoes")? style="([^"]+)"', controle)
    assert len(pinturas) == 2 and pinturas[0] == pinturas[1], "o plástico do controle do desenho"
    etiquetas = _etiquetas(controle, "botoes")
    assert list(etiquetas) == MAO, etiquetas
    assert etiquetas == {b: _na_lista(html, "botoes", b) for b in MAO}
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:botoes:square", "evento": "click",
                                           "tipo": "button", "valor": "Espaço"}, ponte)
    assert _no_disco(lar)["botoes"]["Clicker"]["square"] == "KEY_SPACE"
    assert _etiquetas(_pintura(a07, ctx), "botoes")["square"] == "Espaço"
    lista = _escolher(a07, ctx, ponte, "lista")
    assert 'class="mj-lados"' in lista and _na_lista(lista, "botoes", "square") == "Espaço"


def test_a_etiqueta_escolhe_o_botao_acende_o_anel_e_a_acao_grava_nele(
        janela: Any, ctx: Any, lar: Any) -> None:
    a07, ponte, _html = _abrir(janela)
    antes = (lar.dados / "toque").exists() and sorted((lar.dados / "toque").rglob("*"))
    html = _escolher(a07, ctx, ponte, "botoes:square")
    assert antes == ((lar.dados / "toque").exists() and sorted((lar.dados / "toque").rglob("*")))
    assert 'data-anel="square"' in html
    assert re.search(r'class="mj-etq on" aria-pressed="true" data-gesto="escolher-o-botao" '
                     r'data-v="toque:botoes:square"', html)
    acoes = re.search(r'<div class="mj-vc-acoes".*?</div>', html, re.S)
    assert acoes, "sem as ações do botão escolhido"
    espaco = re.search(r'data-v="([^"]+)" value="Espaço">Espaço</button>', acoes.group(0))
    assert espaco and espaco.group(1) == "toque:botoes:square", acoes.group(0)[:300]
    assert acoes.group(0).count(exp.OUTRA_TECLA) == 2, "«Outra tecla…» no fim, uma vez"
    for grupo in ("Mouse", "Função do teclado", "Executar Comando"):
        assert f'<span class="mj-vc-grupo">{grupo}</span>' in acoes.group(0), grupo
    a07.guardar_opcao_da_modificacao(ctx, {"v": espaco.group(1), "evento": "click",
                                           "tipo": "button", "valor": "Espaço"}, ponte)
    clicker = _no_disco(lar)["botoes"]["Clicker"]
    assert clicker["square"] == "KEY_SPACE" and clicker["cross"] == "BTN_LEFT"
    html = _pintura(a07, ctx)
    assert 'data-anel="square"' in html, "o botão escolhido fica depois de gravar"
    lista = _escolher(a07, ctx, ponte, "lista")
    assert _na_lista(lista, "botoes", "square") == "Espaço"


def test_na_mao_esquerda_as_etiquetas_da_mao_vao_a_esquerda_com_as_setas(
        janela: Any, ctx: Any) -> None:
    a07, ponte, _html = _abrir(janela)
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:mao", "valor": "Esquerda",  # (noqa-acento)
                                           "evento": "change"}, ponte)
    html = _escolher(a07, ctx, ponte, "controle")
    colunas = re.findall(r'<div class="mj-vc-col" id="mod-op-([a-z_]+)"', html)
    assert colunas == ["botoes", "botoes_do_outro_lado"], colunas
    esquerda = html.split('<div class="mj-vc-meio">', 1)[0]
    assert '<use href="#bt-dpad_up"/>' in esquerda and "Mão esquerda" in esquerda
    direita = _abrir(janela)[2] and _escolher(a07, ctx, ponte, "controle")
    assert direita


def test_o_outro_lado_fica_esmaecido_ate_a_chave_dele_ligar(
        janela: Any, ctx: Any) -> None:
    a07, ponte, _html = _abrir(janela)
    html = _escolher(a07, ctx, ponte, "controle")
    esmaecidas = re.search(r'data-esmaecidas="([^"]*)"', html.split('data-cv="botoes"', 1)[1])
    assert esmaecidas and "dpad_up" in esmaecidas.group(1).split(), esmaecidas
    assert 'class="mj-vc-etqs mj-da-chave apagada" role="group" aria-label="Outro lado"' in html
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:outro_lado", "ligado": "1"}, ponte)
    html = _pintura(a07, ctx)
    assert 'data-esmaecidas=""' in html.split('data-cv="botoes"', 1)[1]
    assert 'class="mj-vc-etqs mj-da-chave" role="group" aria-label="Outro lado"' in html


_MEDIR = """(function(){
  const j = document.getElementById('mod-janela');
  const caixa = j.closest('.tn-cx') || j;
  const tela = j.querySelector('.mj-abas > input:checked + label + .mj-tela');
  const lugar = j.querySelector('.cv-lugar[data-cv="botoes"]');
  const anel = lugar ? lugar.querySelector('.cv-anel') : null;
  const etqs = [...j.querySelectorAll('.mj-etq')].map(e => e.getBoundingClientRect().height);
  const cols = [...j.querySelectorAll('.mj-vc-col')].map(c => c.getBoundingClientRect().left);
  return JSON.stringify({anel: anel ? anel.id : null, etqs: etqs, cols: cols,
    desenho: lugar ? lugar.getBoundingClientRect().width : 0,
    agora: !!j.querySelector('.cv-lugar:not([data-cv]) svg.cv-ds'),
    altura: caixa.getBoundingClientRect().height, rola: caixa.scrollHeight > caixa.clientHeight + 1,
    rola_a_tela: tela ? tela.scrollHeight > tela.clientHeight + 1 : null});
})()"""


def test_no_webkit_o_anel_as_etiquetas_de_24_e_a_janela_sem_rolar(
        janela: Any, ctx: Any, pagina_fresca: pathlib.Path) -> None:
    from hefesto_dualsense4unix.interface import hefesto_vivo

    a07, ponte, _html = _abrir(janela, _Ponte(VERMELHO), agora_em="coluna")
    direita = _escolher(a07, ctx, ponte, "botoes:square")
    a07.guardar_opcao_da_modificacao(ctx, {"v": "toque:mao", "valor": "Esquerda",  # (noqa-acento)
                                           "evento": "change"}, ponte)
    esquerda = _pintura(a07, ctx)
    casos = {f"{nome}@{w}": (w, h, [
        ["js", hefesto_vivo.BOOTSTRAP],
        ["js", _ABRIR % (json.dumps("#modificacao"), json.dumps(pedaco),  # (noqa-acento)
                         json.dumps("Botões"))],
        ["espera", 0.5], ["js", _MEDIR]])
        for w, h in VISTAS for nome, pedaco in (("direita", direita), ("esquerda", esquerda))}
    lidos = no_webkit(pagina_fresca, casos)
    print(json.dumps(lidos, ensure_ascii=False))
    for caso, r in lidos.items():
        assert r[1] == "ok", (caso, r[1])
        medida = json.loads(r[2])
        pedido = "mp-" + ("square" if caso.startswith("direita")
                          else exp.no_lado_da_mao("square", "esquerda"))
        assert medida["anel"] == pedido, (caso, medida)
        assert medida["agora"], (caso, "o controle da coluna «Agora» sumiu")
        assert len(medida["etqs"]) == 17 and min(medida["etqs"]) >= 24, (caso, medida)
        assert medida["desenho"] > 150, (caso, medida)
        assert medida["altura"] <= 717 and not medida["rola"], (caso, medida)
        assert medida["rola_a_tela"] is False, (caso, medida)
