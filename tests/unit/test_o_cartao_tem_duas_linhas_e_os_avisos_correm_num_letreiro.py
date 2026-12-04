"""A 08: o cartão em duas linhas (desenho e título; o nome e o Diagnóstico, lado a lado) e
os avisos num letreiro que corre por ``transform`` e some sem aviso; o microfone e o «Visto
como» passam ao Diagnóstico (01/12/2026). A página num WebKit fora da tela, nas duas larguras.

MORDIDAS (01/12/2026, md5 conferido): sem o ``grid-template-columns`` do ``.gc-pe``, reprova a
segunda linha; sem o ``padding-left:100%`` do ``.lt-trilho``, reprova o começo do letreiro; sem o
``_o_cartao_de_agora`` no ``_ficha_de_agora``, reprova o Diagnóstico; com o «Tudo certo» de volta
no ``html_das_dicas`` vazio, reprova a linha que some. Desde 02/12/2026 o cartão não tem a caixa
do apoio, que saiu do produto: a segunda linha é o nome de quem joga e o Diagnóstico.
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


def test_o_cartao_nao_tem_mais_as_linhas_e_tem_o_nome_e_o_diagnostico() -> None:
    """Prova da D-0212-O-CARTAO-DA-GESTAO-TEM-O-NOME-E-O-DIAGNOSTICO.

    MORDIDA: devolva uma caixa `gc-apoio` ao pé do cartão em `aba08.py` → reprova."""
    html = DESENHO.read_text(encoding="utf-8")
    for campo in ("est-mic", "est-som", "est-modo", "est-visto", "apoio-opcoes", "numero-dica"):
        assert f'data-campo="{campo}"' not in html, f"a linha `{campo}` voltou ao cartão"
    pes = re.findall(r'<div class="gc-pe">(.*?)</div>', html, re.S)
    assert len(pes) == 4, len(pes)
    for pe in pes:
        assert pe.index('class="gc-dono"') < pe.index('class="btn gc-diag"')
        assert len(re.findall(r"<(?:input|a|select|button)\b", pe)) == 2, pe
    assert "gc-apoio" not in html and 'data-gesto="apoio-de"' not in html
    assert ">Apoia<" not in html and ">Apoio<" not in html, "o apoio voltou ao cartão"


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
        if abs(a["h"] - b["h"]) > 1 or abs(a["t"] - b["t"]) > 1 or a["w"] <= b["w"]:
            defeitos.append(f"cartão {i + 1}: o nome ({a['w']:.0f}x{a['h']:.0f}) e o "
                            f"Diagnóstico ({b['w']:.0f}x{b['h']:.0f}) não estão na mesma linha, "
                            "com o nome mais largo")
        if b["l"] < a["r"]:
            defeitos.append(f"cartão {i + 1}: o Diagnóstico não está ao lado do nome")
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


_RELOGIO_DO_TRILHO = ("(function(){const t=document.querySelector('.lt-trilho');"
                      "const a=t&&t.getAnimations()[0];return a?a.currentTime:-1;})()")


@skip_sem_gi_real
def test_o_letreiro_segue_de_onde_estava_quando_os_avisos_se_repintam() -> None:
    """Os avisos que mudam trocam o trilho inteiro (o ``data-hef-alvo="html"``); o letreiro
    segue do mesmo ponto, e não do começo
    (O-LETREIRO-SEGUE-DE-ONDE-ESTAVA-QUANDO-OS-AVISOS-SE-REPINTAM-01).

    Só o campo que declara ``data-hef-volta`` paga a leitura das animações, que força o estilo
    no meio da pintura de cada campo html.

    MORDIDAS (04/12/2026, md5 conferido): sem o ``devolver_os_relogios`` no ``escrever`` do html
    em ``hefesto_vivo.py``, ou sem o ``data-hef-volta`` do letreiro em ``conexoes.py``, o trilho
    novo volta a 0 ms → reprova."""
    dur = segundos_do_letreiro(_painel(3).visiveis) * 1000
    lidas = _no_webkit(DESENHO, TAMANHOS[0], [
        _pintar_as_dicas(html_das_dicas(_painel(3), a08.icone_da_dica)), _no_quadro(0.5),
        _RELOGIO_DO_TRILHO,
        _pintar_as_dicas(html_das_dicas(_painel(4), a08.icone_da_dica)), _RELOGIO_DO_TRILHO])
    antes, depois = float(lidas[2]), float(lidas[4])
    assert abs(antes - 0.5 * dur) < 50, (antes, dur)
    assert abs(depois - antes) < 2000, f"o letreiro recomeçou: estava em {antes:.0f} ms, " \
        f"voltou a {depois:.0f} ms"
