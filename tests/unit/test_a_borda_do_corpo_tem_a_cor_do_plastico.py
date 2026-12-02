#!/usr/bin/env python3
"""A borda do corpo de todo controle desenhado tem a cor do plástico dele, no WebKit.

Regra: D-A-BORDA-E-A-IDENTIDADE-DA-PECA; a referência é a folha das cores, dona do traço de 0,42
(o Mapa do controle passou ao desenho em contorno em 02/12/2026 e segue medido aqui). A régua
troca o `data-colorway` de cada desenho das páginas (P1 a P4,
cabo e rádio) por modelos dentro e fora do desenho e pelo vazio, e pergunta ao `getComputedStyle`:
o traço do corpo é a `--z-casca-solida` do modelo (o neutro sem modelo; o lugar vazio vira
conectado), com a largura da folha, e nenhuma camada `.oculta` apagada aparece por cima (era o
cinza da «Testar o controle» até 01/12/2026). Na «Testar o controle», o já apertado fica com a
cor dele, distinta do plástico.
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "scripts"))

PAGINAS = (
    "04-iluminacao.html",
    "05-vibracao.html",
    "08-conexoes.html",
    "calibrar-sensores.html",
    "mapa-do-controle.html",
)
MODELOS = ("cosmic-red", "starlight-blue", "nova-pink", "sterling-silver", "midnight-black", "")
NEUTRO = "rgb(58, 63, 75)"
COR_DO_VISTO = "rgb(189, 147, 249)"

ROTEIRO = """
(function(){
  const fora = {desenhos: [], visto: []};
  const svgs = Array.from(document.querySelectorAll('svg')).filter(
    s => s.querySelector('.z-casca > .corpo'));
  for (const sv of svgs) {
    const original = sv.getAttribute('data-colorway');
    const lugar = sv.closest('[data-conectado]');
    const conectado = lugar ? lugar.getAttribute('data-conectado') : null;
    if (lugar) lugar.setAttribute('data-conectado', 'sim');
    for (const m of MODELOS_AQUI) {
      sv.setAttribute('data-colorway', m);
      const c = getComputedStyle(sv.querySelector('.z-casca > .corpo'));
      const ocultas = Array.from(sv.querySelectorAll('.oculta')).filter(
        x => !x.classList.contains('acesa') && !x.classList.contains('marcada')
          && parseFloat(getComputedStyle(x).opacity) > 0);
      fora.desenhos.push({id: (sv.querySelector('.z-casca') || {}).id || '', modelo: m,
        solida: getComputedStyle(sv).getPropertyValue('--z-casca-solida').trim(),
        traco: c.stroke, largura: c.strokeWidth,
        ocultas: ocultas.map(x => x.id)});
      if (sv.closest('#testar-controle')) {
        const p = sv.querySelector('#tc-cross .peca');
        fora.visto.push({modelo: m, fill: p ? getComputedStyle(p).fill : ''});
      }
    }
    if (original === null) sv.removeAttribute('data-colorway');
    else sv.setAttribute('data-colorway', original);
    if (lugar) lugar.setAttribute('data-conectado', conectado);
  }
  return JSON.stringify(fora);
})()
"""


def _rgb(hexa: str) -> str:
    h = hexa.lstrip("#")
    return f"rgb({int(h[0:2], 16)}, {int(h[2:4], 16)}, {int(h[4:6], 16)})"


def _medir(pagina: pathlib.Path) -> dict:
    gi = pytest.importorskip("gi", reason="a GUI precisa do PyGObject do sistema")
    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica — o WebKit não abre")
    roteiro = ROTEIRO.replace("MODELOS_AQUI", json.dumps(list(MODELOS)))
    saiu: list[str] = []
    janela = Gtk.OffscreenWindow()
    view = WebKit2.WebView()
    view.set_size_request(1212, 809)
    janela.add(view)
    janela.show_all()

    def guardou(v: object, res: object) -> None:
        try:
            saiu.append(v.evaluate_javascript_finish(res).to_string())
        except Exception as e:  # pragma: no cover
            saiu.append(f"ERRO {e}")
        Gtk.main_quit()

    def carregou(v: object, evento: object) -> None:
        if evento == WebKit2.LoadEvent.FINISHED:
            v.evaluate_javascript(roteiro, -1, None, None, None, guardou)

    view.connect("load-changed", carregou)
    view.load_uri(pagina.as_uri())
    guarda = GLib.timeout_add(30000, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        GLib.source_remove(guarda)
        janela.destroy()
    assert saiu, f"o WebKit não respondeu em 30 s em {pagina.name}"
    assert not saiu[0].startswith("ERRO"), saiu[0]
    return dict(json.loads(saiu[0]))


@pytest.fixture(scope="module")
def medidas() -> dict[str, dict]:
    return {nome: _medir(RAIZ / "mockup" / nome) for nome in PAGINAS}


def test_o_traco_que_a_regua_cobra_e_o_da_folha() -> None:
    """A largura que a régua cobra é a que a folha das cores escreve na borda do plástico."""
    import gerar_cores_do_dualsense as g

    assert f"stroke-width:{g.TRACO_DA_BORDA};" in g.BORDA_DO_PLASTICO
    assert f"0{g.TRACO_DA_BORDA}px" == "0.42px"
    assert g.NEUTRO_DA_BORDA == "#3a3f4b"


@pytest.mark.parametrize("nome", PAGINAS)
def test_a_borda_do_corpo_e_o_plastico_de_cada_modelo(medidas: dict[str, dict], nome: str) -> None:
    desenhos = medidas[nome]["desenhos"]
    assert desenhos, f"{nome}: sem desenho do controle, a régua passaria com qualquer tela"
    com_cor = 0
    for d in desenhos:
        quem = f"{nome} · {d['id']} · {d['modelo'] or 'sem modelo lido'}"
        solida = d["solida"]
        if solida.startswith("url("):
            continue
        esperado = _rgb(solida) if re.fullmatch(r"#[0-9a-fA-F]{6}", solida) else NEUTRO
        com_cor += esperado != NEUTRO
        assert d["traco"] == esperado, (
            f"{quem}: a borda do corpo saiu {d['traco']}, e o plástico é {esperado}")
        assert d["largura"] == "0.42px", (
            f"{quem}: a borda do corpo tem {d['largura']}, e a folha das cores manda 0.42px")
        assert not d["ocultas"], (
            f"{quem}: camadas de recurso apagadas aparecem por cima do corpo: {d['ocultas']}")
    assert com_cor >= len({d["id"] for d in desenhos}), (
        f"{nome}: quase nenhum desenho mediu um plástico; a régua mediria só o neutro")


def test_o_ja_apertado_da_janela_testar_fica_com_a_cor_dele(medidas: dict[str, dict]) -> None:
    visto = medidas["08-conexoes.html"]["visto"]
    assert len(visto) == len(MODELOS), "a janela «Testar o controle» sumiu da 08"
    for v in visto:
        assert v["fill"] == COR_DO_VISTO, (
            f"o botão já apertado com o plástico {v['modelo'] or 'sem modelo'} saiu {v['fill']}: "
            "o plástico cobriu a cor do já apertado")
