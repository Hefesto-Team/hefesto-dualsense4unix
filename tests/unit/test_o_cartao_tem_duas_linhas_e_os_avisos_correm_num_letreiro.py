"""A 08: o cartão em duas linhas (desenho e título; Diagnóstico e Apoia iguais, lado a lado) e
os avisos num letreiro que corre por ``transform`` e some sem aviso; o microfone e o «Visto
como» passam ao Diagnóstico (01/12/2026). A página num WebKit fora da tela, nas duas larguras.

MORDIDAS (01/12/2026, md5 conferido): sem o ``grid-template-columns`` do ``.gc-pe``, reprova a
segunda linha; sem o ``padding-left:100%`` do ``.lt-trilho``, reprova o começo do letreiro; sem o
``_o_cartao_de_agora`` no ``_ficha_de_agora``, reprova o Diagnóstico; com o «Tudo certo» de volta
no ``html_das_dicas`` vazio, reprova a linha que some; sem a máscara da lista do Apoia, reprova o
nome que esmaece antes da seta.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import dicas_da_conexao as dicas
from hefesto_dualsense4unix.interface.conexoes import html_das_dicas, segundos_do_letreiro
from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08
from tests.conftest import skip_sem_gi_real
from tests.unit.test_a_conexoes_cabe_na_tela import (  # noqa: F401
    _no_webkit,
    _pintar_as_dicas,
    um_webview_por_modulo,
)

RAIZ = Path(__file__).resolve().parents[2]
DESENHO = RAIZ / "mockup" / "08-conexoes.html"
TAMANHOS = ((1212, 809), (940, 809))
UNIQ = "aa:bb:cc:00:00:01"


def _painel(n: int) -> Any:
    acao = dicas.Acao(dicas.MAPA, dicas.ROTULO_VER_NO_MAPA, href=dicas.PAGINA_DO_MAPA)
    return dicas.montar([dicas.Dica(chave=f"d{i}", icone=dicas.ICONE_AJUDA, titulo=f"Aviso {i}",
                                    nivel=dicas.GRAVE if i == 0 else dicas.AJUSTE, acao=acao,
                                    detalhe=f"detalhe {i}") for i in range(n)])


@pytest.mark.parametrize("n", [1, 2, 3, 4, 5])
def test_os_avisos_correm_numa_linha_so(n: int) -> None:
    html = html_das_dicas(_painel(n))
    vistos = min(n, dicas.CARTOES_VISIVEIS)
    assert html.count('class="letreiro ') == 1 and html.count('class="lt-trilho"') == 1, html
    assert html.count('<section class="cartao-dica') == vistos, html
    assert f"lt-n{vistos}" in html and f"--lt-n:{vistos}" in html
    assert f"--lt-dur:{segundos_do_letreiro(_painel(n).visiveis)}s" in html
    for i in range(vistos):
        assert f'style="--lt-i:{i}"' in html, f"o aviso {i} não sabe a vez dele"
    for saiu in ("dicas-fileira", "cartao-certo", "cartao-vago", "nada-a-mudar"):
        assert saiu not in html, f"`{saiu}` voltou"


def test_sem_aviso_a_linha_some() -> None:
    assert html_das_dicas(_painel(0)) == ""


def test_a_volta_cresce_com_os_avisos() -> None:
    tempos = [segundos_do_letreiro(_painel(n).visiveis) for n in range(1, 5)]
    assert tempos == sorted(tempos) and tempos[0] < tempos[-1], tempos


def test_o_letreiro_corre_por_transform_para_no_ponteiro_e_troca_um_a_um_sem_movimento() -> None:
    html = DESENHO.read_text(encoding="utf-8")
    folha = "".join(re.findall(r"<style[^>]*>(.*?)</style>", html, re.S))
    assert "@keyframes lt-corre{from{transform:translateX(0)}to{transform:translateX(-100%)}}" \
        in folha
    assert (".letreiro:hover .lt-trilho,.letreiro:focus-within .lt-trilho"
            "{animation-play-state:paused}") in folha
    reduzido = folha[folha.index("@media (prefers-reduced-motion:reduce){\n    .lt-trilho"):]
    reduzido = reduzido[:reduzido.index("\n  }")]
    assert "animation:none" in reduzido and "lt-vez-2" in reduzido
    for n in range(2, dicas.CARTOES_VISIVEIS + 1):
        assert f"@keyframes lt-vez-{n}{{" in folha, f"falta a vez de {n} avisos"
    regra = folha[folha.index(".letreiro{"):folha.index(".lt-trilho{")]
    assert "var(--orange)" in regra and "var(--red)" not in regra
    assert "var(--red)" not in folha[folha.index(".cartao-dica{"):folha.index(".cd-acao{")]


def test_o_cartao_nao_tem_mais_as_linhas_e_tem_os_dois_botoes() -> None:
    html = DESENHO.read_text(encoding="utf-8")
    for campo in ("est-mic", "est-som", "est-modo", "est-visto"):
        assert f'data-campo="{campo}"' not in html, f"a linha `{campo}` voltou ao cartão"
    pes = re.findall(r'<div class="gc-pe">(.*?)</div>\n', html)
    assert len(pes) == 4, len(pes)
    for pe in pes:
        assert pe.index('class="btn gc-diag"') < pe.index('class="btn gc-apoio"')
        assert 'data-gesto="apoio-de"' in pe and 'data-campo="apoio-opcoes"' in pe
        assert ">Apoia<" not in pe, "a palavra «Apoia» voltou ao cartão"


def test_o_nome_que_nao_cabe_no_apoia_esmaece_antes_da_seta() -> None:
    """A lista não tem reticências no WebKit: o nome longo («DualSense · P2») era cortado no meio
    da letra, colado na seta. A máscara esmaece o fim do texto antes da seta."""
    html = DESENHO.read_text(encoding="utf-8")
    folha = "".join(re.findall(r"<style[^>]*>(.*?)</style>", html, re.S))
    regra = re.search(r"\.gc-apoio select\{([^}]*)\}", folha)
    assert regra is not None, "a regra da lista do Apoia sumiu"
    corpo = regra.group(1)
    padding = re.search(r"padding:0 (\d+)px 0 \d+px", corpo)
    mascara = re.search(r"(?<!-)mask-image:linear-gradient\(to left,transparent (\d+)px,#000 "
                        r"(\d+)px\)", corpo)
    assert padding and mascara, f"o fim do nome não esmaece antes da seta: {corpo!r}"
    assert int(mascara.group(1)) >= int(padding.group(1)) < int(mascara.group(2)), corpo
    assert "-webkit-mask-image:" + mascara.group(0)[len("mask-image:"):] in corpo, \
        "o WebKitGTK lê a máscara com o prefixo"


def test_o_que_saiu_do_cartao_aparece_no_diagnostico(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.interface.pacotes import Contexto

    entrada = {"uniq": UNIQ, "transport": "bt", "connected": True, "battery_pct": 70,
               "hz_movimento": 250.0, "speaker": {"muted": False}}
    ctx = Contexto(state={"native_mode": False}, conectados=[entrada],
                   mesa=[{"uniq": UNIQ, "pref": "p1", "jogador": 1, "nome": "Cosmic Red",
                          "cor": "", "via": "BT", "mascara": "Xbox 360"}])
    monkeypatch.setattr(a08, "_declaracao", lambda recarregar=False: None)
    monkeypatch.setattr(a08, "modo_da_fileira", lambda st: "Xbox")
    a08.comecar_o_diagnostico(UNIQ, agora=0.0)
    try:
        lista = a08.campos_do_diagnostico(ctx, agora=0.1)["diagnostico-lista"]
    finally:
        a08._DIAGNOSTICO = None
    assert f"<b>{a08.TITULO_DO_MICROFONE}</b>" in lista and a08.MIC_SEM_PONTE in lista
    assert f"<b>{a08.TITULO_DO_VISTO}</b>" in lista
    assert "Xbox 360 · Modo de conexão: Xbox" in lista


_LER = r"""(function(){
const r = e => { const b = e.getBoundingClientRect();
  return {l: b.left, r: b.right, t: b.top, b: b.bottom, w: b.width, h: b.height}; };
const l = document.querySelector('.letreiro');
const trilho = l ? l.querySelector('.lt-trilho') : null;
const cartoes = [...document.querySelectorAll('.gc .gc-item[data-controle]')]
  .filter(e => e.getBoundingClientRect().width > 0);
const pes = cartoes.filter(c => !c.classList.contains('off')).map(c =>
  [...c.querySelectorAll('.gc-pe > *')].map(r));
const vazios = [...document.querySelectorAll('.gc .gc-item.off')].map(e => {
  const n = e.querySelector('.gc-nome');
  return {cartao: r(e), nome: n ? r(n) : null, controle: e.dataset.controle};
});
const gc = document.querySelector('.gc');
return JSON.stringify({
  letreiro: l ? r(l) : null, grade: gc ? r(gc) : null,
  avisos: trilho ? [...trilho.children].map(r) : [],
  animacao: trilho ? getComputedStyle(trilho).animationName : '',
  cartoes: cartoes.map(r), pes: pes, vazios: vazios});
})()"""


def _no_quadro(fracao: float) -> str:
    return ("(function(){const t=document.querySelector('.lt-trilho');if(!t)return 'sem';"
            "const d=parseFloat(getComputedStyle(t.parentElement).getPropertyValue('--lt-dur'));"
            "const a=t.getAnimations()[0];if(!a)return 'parado';a.pause();"
            f"a.currentTime={fracao}*d*1000;return 'ok';}})()")


def _medir(tamanho: tuple[int, int], n: int, fracao: float) -> dict[str, Any]:
    lidas = _no_webkit(DESENHO, tamanho, [
        _pintar_as_dicas(html_das_dicas(_painel(n), a08.icone_da_dica)), _no_quadro(fracao),
        _LER])
    leitura = lidas[2]
    assert isinstance(leitura, dict), leitura
    return leitura


def _defeitos_do_cartao(leitura: dict[str, Any]) -> list[str]:
    defeitos = []
    alturas = {round(c["h"]) for c in leitura["cartoes"]}
    if len(leitura["cartoes"]) != 4 or max(alturas) - min(alturas) > 1:
        defeitos.append(f"os cartões não têm a mesma altura: {sorted(alturas)}")
    for i, pe in enumerate(leitura["pes"]):
        if len(pe) != 2:
            defeitos.append(f"o cartão {i + 1} tem {len(pe)} peças na segunda linha")
            continue
        a, b = pe
        if abs(a["w"] - b["w"]) > 1 or abs(a["h"] - b["h"]) > 1 or abs(a["t"] - b["t"]) > 1:
            defeitos.append(f"cartão {i + 1}: o Diagnóstico ({a['w']:.0f}x{a['h']:.0f}) e o "
                            f"Apoia ({b['w']:.0f}x{b['h']:.0f}) não são iguais, lado a lado")
        if b["l"] < a["r"]:
            defeitos.append(f"cartão {i + 1}: o Apoia não está ao lado do Diagnóstico")
    if not leitura["vazios"]:
        defeitos.append("o desenho perdeu o lugar sem controle")
    for v in leitura["vazios"]:
        c, nome = v["cartao"], v["nome"]
        dx = (nome["l"] + nome["r"]) / 2 - (c["l"] + c["r"]) / 2
        dy = (nome["t"] + nome["b"]) / 2 - (c["t"] + c["b"]) / 2
        if abs(dx) > 2 or abs(dy) > 2:
            defeitos.append(f"{v['controle']}: o nome está {dx:.0f}px, {dy:.0f}px fora do centro")
    return defeitos


@skip_sem_gi_real
@pytest.mark.parametrize("tamanho", TAMANHOS)
def test_o_cartao_tem_duas_linhas_e_os_quatro_a_mesma_altura(tamanho: tuple[int, int]) -> None:
    defeitos = _defeitos_do_cartao(_medir(tamanho, 3, 0.3))
    assert defeitos == [], "\n".join(defeitos) + "\n" + json.dumps(tamanho)


@skip_sem_gi_real
@pytest.mark.parametrize("tamanho", TAMANHOS)
def test_o_letreiro_e_uma_linha_acima_dos_cartoes_e_corre_para_a_esquerda(
        tamanho: tuple[int, int]) -> None:
    comeco = _medir(tamanho, 3, 0.0)
    meio = _medir(tamanho, 3, 0.3)
    faixa, grade = meio["letreiro"], meio["grade"]
    assert faixa is not None and abs(faixa["h"] - 46) <= 1, faixa
    assert faixa["b"] <= grade["t"], "o letreiro não está acima dos cartões"
    assert meio["animacao"] == "lt-corre", f"o letreiro não corre: {meio['animacao']!r}"
    assert comeco["avisos"][0]["l"] >= faixa["r"] - 2, "o 1º aviso não entra pela direita"
    assert meio["avisos"][0]["l"] < comeco["avisos"][0]["l"], "o letreiro não andou"
    topos = {round(a["t"]) for a in meio["avisos"]}
    assert len(topos) == 1, f"os avisos não estão numa linha só: {sorted(topos)}"
    fins = [a["r"] for a in meio["avisos"]]
    assert fins == sorted(fins), "os avisos não vêm um depois do outro"
