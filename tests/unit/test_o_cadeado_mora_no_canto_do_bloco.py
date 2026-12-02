#!/usr/bin/env python3
"""A RÉGUA DA POSIÇÃO: o cadeado do perfil mora no canto do bloco Status.

PEDIDO, 08/09/2026, olhando a aba Jogar: o «não trocar de perfil» vai para o
canto superior direito do bloco, como o banco de provas da aba Navegação.

Ele ficava solto LOGO ABAIXO da fileira de modos, dentro do bloco **Modo**, e
ali lia como um QUINTO modo: na coluna dos modos, no fluxo de leitura dos modos,
sem ser modo nenhum — é uma trava sobre o perfil.

O MODELO É O QUE O USUÁRIO APONTOU: o *"Banco de provas: o mapa do controle ↗"* da
Navegação (`aba06.py`), no canto superior direito do bloco, na linha do título.
**A coisa que pertence ao bloco mas não é o miolo dele mora no canto.**

POR QUE GEOMETRIA, e não a ordem no fonte
------------------------------------------
A régua que o gerador tinha media a ORDEM no arquivo  (noqa-acento: verbo medir)
— *"o cadeado vem depois de
`so-desligado`"* — e por isso REPROVOU esta mudança como se fosse defeito. A régua
respondia sobre a ordem do fonte, não sobre o lugar na tela. Aqui a pergunta é
feita ao motor: *onde esta caixa está desenhada, em pixels, dentro do bloco?*

O GESTO NÃO PODE MUDAR, e é metade desta régua
-----------------------------------------------
Mudança de POSIÇÃO que muda comportamento é mudança escondida. Por isso os casos
vêm em par: um mede onde a trava está, o outro mede que o `data-gesto`, o
`data-campo`, o alvo de pintura e a dica continuam os mesmos — e que a trava nasce
APAGADA, porque acendê-la no desenho afirmaria uma escolha que o usuário não fez.

A LÍNGUA MUDOU EM 19/09/2026 E ESTA RÉGUA FOI ATRÁS (`TRAVA-PILULA-01`)
-----------------------------------------------------------------------
A trava era `<label class="cadeado">` com um `<input type="checkbox">` dentro, e
virou `<button class="cadeado">` com a gramática do `.sw` da aba Controles — a
razão está escrita no dono, em `a01_jogar._cadeado`: *"um checkbox tem DOIS
estados e o produto tem três"*. O que esta régua mediu deixou de existir, e cada
medida foi reapontada para o que existe HOJE:

===========================  =======================  ==========================
o que se mediu                o que virou              por quê
===========================  =======================  ==========================
`cad.querySelector(input)`    o próprio `.cadeado`     não há mais `<input>`
`caixa.dataset.hefAlvo`       `classe` (era `marcado`) o alvo trocou com a tag
`caixa.checked`               a classe `ligada`        a pílula acende, não marca
`input`/`label` associados    `closest('[data-gesto]')` é como o piloto resolve
`lineHeight` do rótulo        as caixas de um `Range`  `normal` num botão é `NaN`
===========================  =======================  ==========================

**O `NaN` ERA UM VERDE DISFARÇADO DE VERMELHO, e vale anotar:**
`parseFloat('normal')` é `NaN`, e `NaN == 1` é falso — a régua reprovava. Se a
comparação fosse `!= 2` a régua teria PASSADO sobre uma medida que não existe. Medir
quebra de linha pelas caixas de um `Range` sobre o nó de texto responde a
pergunta de verdade, e em qualquer `display`.

A MORDIDA
---------
Mova o `<button class="cadeado">` de volta para depois das duas seções
`hef-modo`, regere e publique. Caem os casos de posição — a trava aparece abaixo
do título e à esquerda —, e os de gesto continuam passando, que é justamente o
que prova que eles medem coisas diferentes.
"""
from __future__ import annotations

import pathlib
import sys

import pytest

from tests.unit.pagina_pronta import abrir

RAIZ = pathlib.Path(__file__).resolve().parents[2]
INTERFACE = RAIZ / "src" / "hefesto_dualsense4unix" / "interface"
for _caminho in (str(RAIZ / "src"), str(INTERFACE)):
    if _caminho not in sys.path:
        sys.path.insert(0, _caminho)

CHROME = pathlib.Path("/usr/bin/google-chrome")
JOGAR = INTERFACE / "paginas" / "01-jogar.html"  # (noqa-acento)
DESENHO = RAIZ / "mockup" / "01-jogar.html"
PAGINAS = {"publicada": JOGAR, "desenho": DESENHO}


def _em_trabalho() -> bool:
    arquivo = RAIZ / "mockup" / "DIVERGENCIAS.md"
    if not arquivo.exists():
        return False
    corpo = arquivo.read_text(encoding="utf-8").split("\n---\n", 1)[-1]
    return "\n## 01-jogar.html" in f"\n{corpo}"


def _altura_do_desenho() -> int:
    """A altura que o gerador dá ao `.cadeado`, LIDA no dono (`aba01.py`)."""
    import re

    fonte = (INTERFACE / "aba01.py").read_text(encoding="utf-8")
    achado = re.search(
        r"\.quadro-topo > \.cadeado,\.quadro-topo > \.canto\{(?:[^}]*;)?"
        r"height:(\d+px|var\(--h-acao\))", fonte)
    assert achado, "o `.cadeado` do gerador perdeu a altura — a régua ficaria cega"
    valor = achado.group(1)
    if valor.startswith("var"):
        topo = (INTERFACE / "topo.html").read_text(encoding="utf-8")
        token = re.search(r"--h-acao:(\d+px)", topo)
        assert token, "o `--h-acao` saiu do topo — a régua ficaria cega"
        valor = token.group(1)
    return int(valor[:-2])

O_QUE_O_MOTOR_DESENHA = """() => {
  const cad = document.querySelector('.cadeado');
  if (!cad) return {erro: 'a página não tem `.cadeado`'};
  const topo = cad.closest('.quadro-topo');
  const bloco = cad.closest('.quadro');
  if (!bloco) return {erro: 'o cadeado não está dentro de nenhum `.quadro`'};
  const titulo = bloco.querySelector('.quadro-titulo');
  const corpo = bloco.querySelector('.quadro-corpo');
  const modos = [...bloco.querySelectorAll('.hef-modo')];
  const cx = cad.getBoundingClientRect();
  const bx = bloco.getBoundingClientRect();
  const tx = titulo.getBoundingClientRect();
  // QUEM RECEBE O CLIQUE é quem o piloto acha com `closest`, e não um filho:
  // desde 19/09 o `data-gesto` mora no PRÓPRIO `<button class="cadeado">`.
  const dono = cad.closest('[data-gesto]');
  // A QUEBRA DE LINHA, medida pelas caixas que o nó de TEXTO ocupa. O
  // `lineHeight` de um `<button>` é `normal`, e `parseFloat('normal')` é `NaN`.
  const texto = [...cad.childNodes].find(
    n => n.nodeType === 3 && n.textContent.trim());
  const range = document.createRange();
  if (texto) range.selectNodeContents(texto);
  return {
    // ONDE ELE ESTÁ
    na_linha_do_titulo: topo !== null,
    dentro_de_alguma_secao_do_interruptor:
      modos.some(m => m.contains(cad)),
    dentro_do_corpo: corpo ? corpo.contains(cad) : false,
    titulo_do_bloco: (titulo.textContent || '').trim(),
    // as distâncias que dizem "canto superior direito", medidas contra o BLOCO
    folga_a_direita: Math.round(bx.right - cx.right),
    folga_a_esquerda: Math.round(cx.left - bx.left),
    // o topo do cadeado contra o topo do título: mesma linha = mesma altura
    desvio_vertical_do_titulo: Math.round(
      (cx.top + cx.height / 2) - (tx.top + tx.height / 2)),
    altura_do_cadeado: Math.round(cx.height),
    altura_do_titulo: Math.round(tx.height),
    altura_do_topo: topo ? Math.round(topo.getBoundingClientRect().height) : null,
    linhas_de_texto: texto ? range.getClientRects().length : null,
    // O GESTO — a metade que a mudança de posição não pode ter mexido
    gesto: dono ? dono.dataset.gesto : null,
    o_dono_do_gesto_e_o_proprio: dono === cad,
    campo: cad.dataset.campo || null,
    alvo: cad.dataset.hefAlvo || null,
    classe_que_acende: cad.dataset.hefClasse || null,
    acende_quando: cad.dataset.hefQuando || null,
    aceso_de_nascenca: cad.classList.contains(cad.dataset.hefClasse || 'on'),
    tem_dica: (cad.getAttribute('data-dica') || cad.getAttribute('title') || '').length > 0,
    rotulo: (cad.textContent || '').trim(),
  };
}"""

O_CAMINHO_DO_CLIQUE = """() => {
  window.__recados = [];
  const ouvir = (ev) => {
    const alvo = ev.target.closest('[data-gesto]');
    window.__recados.push({
      tipo: ev.type,
      gesto: alvo ? alvo.dataset.gesto : null,
      // `false` quer dizer que o clique caiu num FILHO, e que só o `closest` o
      // levou ao dono — é o que o pontinho tem de provar.
      no_proprio_cadeado: ev.target.classList.contains('cadeado'),
    });
  };
  document.addEventListener('click', ouvir, true);
  document.addEventListener('change', ouvir, true);
  const cx = document.querySelector('.cadeado').getBoundingClientRect();
  return {largura: cx.width, altura: cx.height};
}"""


@pytest.fixture(scope="module", params=sorted(PAGINAS))
def medido(request: pytest.FixtureRequest) -> dict:
    """O que o Chrome desenha na aba Jogar — a PUBLICADA, que o produto carrega,"""
    if not CHROME.exists():
        pytest.skip("sem o Chrome do sistema — a régua não tem motor")
    pagina = PAGINAS[request.param]
    assert pagina.is_file(), (
        f"{pagina} não existe — a aba Jogar é o alvo desta régua, e sem a aba "
        f"todos os casos passariam por ausência")

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        nav = pw.chromium.launch(executable_path=str(CHROME), args=["--no-sandbox"])
        try:
            pg = nav.new_page(viewport={"width": 1600, "height": 900})
            abrir(pg, pagina.as_uri())
            saida = pg.evaluate(O_QUE_O_MOTOR_DESENHA)
        finally:
            nav.close()
    assert "erro" not in saida, saida.get("erro")
    return {**saida, "_pagina": request.param}


def test_o_cadeado_esta_no_bloco_status(medido: dict) -> None:
    """É o bloco **Status**, o que carrega o interruptor, e não outro com um canto livre.

    D-2810-O-CADEADO-MORA-NO-CANTO-DO-STATUS: o bloco Modo virou o Status no desenho de 27/10,
    e o publicado o seguiu em 28/10.
    """
    assert medido["titulo_do_bloco"].startswith("Status"), (
        f"o cadeado está no bloco {medido['titulo_do_bloco']!r}. O canto dele é o do "
        f"bloco Status, que é onde a trava de perfil pertence.")


def test_o_cadeado_esta_na_linha_do_titulo(medido: dict) -> None:
    """Na linha do título, e não no miolo — que é o que o tira de "quinto modo"."""
    assert medido["na_linha_do_titulo"], (
        "o cadeado não está no `.quadro-topo`. Embaixo dos modos ele lê como um "
        "quinto modo — foi o que se viu.")
    assert not medido["dentro_do_corpo"], (
        "o cadeado está dentro do `.quadro-corpo`, isto é, no miolo do bloco.")


def test_o_cadeado_esta_encostado_na_direita(medido: dict) -> None:
    """*"canto superior DIREITO"* — e a medida é contra o bloco, não um número."""
    assert medido["folga_a_esquerda"] > medido["folga_a_direita"] * 5, (
        f"o cadeado não está encostado na direita: sobra "
        f"{medido['folga_a_esquerda']}px à esquerda e "
        f"{medido['folga_a_direita']}px à direita.")


def test_o_cadeado_nao_empurrou_a_linha_do_titulo(medido: dict) -> None:
    """A altura do `.quadro-topo` continua sendo a do título — 17px."""
    if medido["_pagina"] == "publicada" and _em_trabalho():
        pytest.skip("01-jogar está à frente do publicado (`mockup/DIVERGENCIAS.md`): a pílula de "
                    "34 px chega à publicada no `--publicar`, ato da costura")
    assert medido["altura_do_cadeado"] == _altura_do_desenho(), (
        f"o «Modo Freestyle» mede {medido['altura_do_cadeado']}px e o "
        f"gerador diz {_altura_do_desenho()}px")
    assert medido["desvio_vertical_do_titulo"] == 0, (
        "o botão saiu do centro da linha do título")
    assert medido["linhas_de_texto"] == 1, (
        f"o rótulo do cadeado quebrou em {medido['linhas_de_texto']} linhas — "
        f"duas linhas aqui estouram a altura do título e derrubam o bloco.")


def test_o_cadeado_fica_fora_das_duas_secoes_do_interruptor(medido: dict) -> None:
    """`so-ligado` e `so-desligado` trocam com o Hefesto; o cadeado vale nos dois.

    Dentro de um desses a caixa sumiria justamente no Modo Nativo, onde a troca
    automática de perfil continua valendo — e sumiria em SILÊNCIO. Era o
    requisito que a régua velha do gerador defendia, e ele não mudou; o que
    mudou foi como se mede.
    """
    assert not medido["dentro_de_alguma_secao_do_interruptor"], (
        "o cadeado está dentro de uma seção `hef-modo` — ele sumiria da tela "
        "na outra posição do interruptor.")


def test_o_gesto_do_cadeado_atravessou_a_mudanca(medido: dict) -> None:
    """Mudou o LUGAR e mais nada: o endereço do clique e o da pintura são os mesmos."""
    from hefesto_dualsense4unix.interface.pacotes.a01_jogar import CADEADO_LIGADO

    assert medido["gesto"] == "cadeado", (
        f"o endereço do clique virou {medido['gesto']!r} — a trava mudaria de "
        f"cor e não mudaria nada no produto")
    assert medido["o_dono_do_gesto_e_o_proprio"], (
        "o `data-gesto` saiu do `.cadeado` e foi parar num ancestral: o piloto "
        "acharia o elemento errado com o `closest`, e a piscada verde do recibo "
        "acenderia em cima de outra coisa")
    assert medido["campo"] == "cadeado", (
        f"o endereço da pintura virou {medido['campo']!r} — a trava deixaria de "
        f"dizer o que o daemon guardou")
    assert medido["alvo"] == "classe", (
        f"o alvo de pintura virou {medido['alvo']!r}; a trava é uma pílula "
        f"desde 19/09, e quem acende pílula é o alvo `classe`")
    assert medido["classe_que_acende"] == "ligada", (
        f"a classe da pintura virou {medido['classe_que_acende']!r}; sem a classe o "
        f"piloto acende `on`, e a folha desta aba pinta `.cadeado.ligada`")
    assert medido["acende_quando"] == CADEADO_LIGADO, (
        f"a pílula acende com {medido['acende_quando']!r} e o dono emite "
        f"{CADEADO_LIGADO!r}. Vazio é pior: o alvo `classe` sem "
        f"`data-hef-quando` é BOOLEANO, e a trava acenderia também com "
        f"`DESLIGADO` e com o travessão")


def test_a_palavra_e_a_da_janela_antiga(medido: dict) -> None:
    """O rótulo e a dica continuam os que quem usa já leu — texto de tela não se reescreve aqui."""
    from hefesto_dualsense4unix.interface.pacotes.a01_jogar import CADEADO_ROTULO

    assert medido["rotulo"] == CADEADO_ROTULO, (
        f"o rótulo na tela é {medido['rotulo']!r} e o dono diz "
        f"{CADEADO_ROTULO!r}")
    assert medido["tem_dica"], "o cadeado ficou sem a razão na dica"


def test_o_cadeado_nasce_apagado(medido: dict) -> None:
    """Destravado é o padrão do produto; acendê-lo afirmaria uma escolha do usuário."""
    assert medido["aceso_de_nascenca"] is False, (
        "o cadeado nasce aceso — o desenho afirmaria uma escolha que ninguém fez")


def test_o_clique_no_rotulo_chega_ao_dono_do_gesto() -> None:
    """CLICAR NO TEXTO e no pontinho chega ao `data-gesto` — e em `click`.

    Desde f0e0783f9 a Jogar espera os Primeiros passos e não aceita clique até eles ficarem
    prontos: a régua pinta a seção deles como o pintor pinta com os passos feitos.
    """
    if not CHROME.exists():
        pytest.skip("sem o Chrome do sistema — a régua não tem motor")
    from playwright.sync_api import sync_playwright

    from hefesto_dualsense4unix.interface.pacotes.a01_jogar import (
        CAMPO_DOS_PRIMEIROS_PASSOS,
        PRIMEIROS_PASSOS_PRONTOS,
    )

    with sync_playwright() as pw:
        nav = pw.chromium.launch(executable_path=str(CHROME), args=["--no-sandbox"])
        try:
            pg = nav.new_page(viewport={"width": 1600, "height": 900})
            abrir(pg, JOGAR.as_uri(), seletor=".cadeado")
            assert pg.evaluate("""([campo, pronto]) => {
              const e = document.querySelector(`[data-campo="${campo}"]`);
              if (!e || e.dataset.hefQuando !== pronto) return false;
              e.classList.add(e.dataset.hefClasse);
              return true;
            }""", [CAMPO_DOS_PRIMEIROS_PASSOS, PRIMEIROS_PASSOS_PRONTOS]), (
                "a seção dos Primeiros passos saiu da página ou mudou o endereço")
            caixa = pg.evaluate(O_CAMINHO_DO_CLIQUE)
            pg.click(".cadeado", position={"x": caixa["largura"] - 6,
                                           "y": caixa["altura"] / 2})
            pg.click(".cadeado .p", timeout=3000)
            recados = pg.evaluate("() => window.__recados")
        finally:
            nav.close()

    assert len(recados) == 2, (
        f"a régua esperava dois eventos (o texto e o pontinho) e viu "
        f"{len(recados)}: {recados!r}")
    assert [r["gesto"] for r in recados] == ["cadeado", "cadeado"], (
        f"um dos cliques não chegou ao dono do gesto: {recados!r}. O clique no "
        f"pontinho depende do `closest`; o do texto, de o `data-gesto` estar no "
        f"elemento que recebe o clique")
    assert [r["tipo"] for r in recados] == ["click", "click"], (
        f"a trava emitiu {[r['tipo'] for r in recados]!r}. O gesto "
        f"`a01_jogar.cadeado` filtra por `click` porque um `<button>` não emite "
        f"`change` — um `change` aqui quer dizer que a caixa voltou, e com a caixa "
        f"a dupla entrega do mesmo gesto")
    assert [r["no_proprio_cadeado"] for r in recados] == [True, False], (
        f"a régua está medindo a si mesma: {recados!r}. O primeiro clique tem "
        f"de cair no PRÓPRIO `.cadeado` (o texto) e o segundo num FILHO (o "
        f"pontinho) — se os dois caem no mesmo elemento, o `closest` nunca foi "
        f"exercitado e este caso daria verde sobre um pontinho que o piloto "
        f"não alcança")
