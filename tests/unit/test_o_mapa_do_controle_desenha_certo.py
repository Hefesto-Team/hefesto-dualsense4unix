"""O Mapa do controle desenha o controle certo, na pintura dos cartões da Gestão (02/12/2026).

Medido no motor do produto (o WebKit, numa janela fora da tela), no desenho e no publicado, nas duas
larguras da régua: em repouso nenhuma peça acende, nem com todas as linhas mudadas; focar a linha
da Cruz acende só a Cruz, e o botão apertado e a linha escolhida acendem só a peça deles; o desenho
é em contorno (só os analógicos, o Share e o Options têm miolo); o logo do PS fica no meio dos dois
analógicos; nenhum glifo de tecla sai da tecla e nenhuma letra fica solta; todo glifo se lê a 3:1
contra o que fica por baixo, em todo modelo e com a peça acesa; e a página não rola. O glifo do
desenho é o dos cartões (`test_d4_o_desenho_do_mapa_e_o_dos_cartoes_da_gestao`), não o da linha.
MORDIDA: a página sem o `css_do_contraste` reprova o glifo no White.
"""
from __future__ import annotations

import json
from typing import Any

import pytest

from tests.conftest import exigir_gi_real

exigir_gi_real("abre o mapa do controle num WebKit")

from hefesto_dualsense4unix.interface import onde

TAMANHOS = [(1212, 809), (1920, 1080)]
PAGINAS = [False, True]

MEDIR = r"""
(function(){
  const $ = s => document.querySelector(s), id = s => document.getElementById(s);
  const ds = $('svg.ds');
  const linhas = [...document.querySelectorAll('.b2')];
  const pecas = [...new Set(linhas.map(
    b => [...b.classList].find(c => c.startsWith('item-')).slice(5)))];
  const geo = ':scope > :is(path,rect,circle,ellipse), :scope > g.miolo > ellipse';
  const fundo = ':scope > :is(path,rect,circle), :scope > g.miolo > ellipse';
  const pinturas = () => Object.fromEntries(pecas.map(p => [p,
    [...id('mp-' + p).querySelectorAll(geo)]
      .map(e => getComputedStyle(e).fill + '|' + getComputedStyle(e).stroke).join(';')]));
  const rosa = 'rgb(255, 121, 198)';
  const acesas = () => Object.entries(pinturas()).filter(([, v]) => v.includes(rosa))
    .map(([p]) => p).sort();
  const caixa = e => e.getBoundingClientRect();
  const centro = e => { const r = caixa(e); return [r.left + r.width / 2, r.top + r.height / 2]; };
  const pintado = p => {
    const g = id('mp-' + p), [x, y] = centro(g.querySelector(fundo));
    return [...g.querySelectorAll(geo)].some(e => {
      const c = getComputedStyle(e);
      if (c.fill === 'none' || /rgba\(.*, 0\)$/.test(c.fill) || +c.opacity === 0) return false;
      const pt = ds.createSVGPoint(); pt.x = x; pt.y = y;
      return e.isPointInFill(pt.matrixTransform(e.getScreenCTM().inverse()));
    });
  };
  const glifos = [...ds.querySelectorAll('[id^="mp-glifo-"]')].map(g => g.id.slice(9));
  const luz = s => {
    const v = (s.match(/[\d.]+/g) || []).slice(0, 3).map(Number).map(c => {
      c /= 255; return c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4; });
    return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]; };
  const contraste = (a, b) => {
    const [x, y] = [luz(a), luz(b)].sort((p, q) => q - p); return (x + .05) / (y + .05); };
  const painel = getComputedStyle(ds.closest('.cx')).backgroundColor;
  const tintas = e => { const f = getComputedStyle(e).fill, u = f.match(/url\("?#([^")]+)"?\)/);
    return u ? [...id(u[1]).querySelectorAll('rect')].map(r => getComputedStyle(r).fill) : [f]; };
  const sob = g => {
    const [x, y] = centro(g), peca = id('mp-' + g.id.slice(9));
    const cheias = !peca ? [] : [...peca.querySelectorAll(geo)].filter(e => {
      const c = getComputedStyle(e);
      if (c.fill === 'none' || /rgba\(.*, 0\)$/.test(c.fill) || +c.opacity === 0) return false;
      const pt = ds.createSVGPoint(); pt.x = x; pt.y = y;
      return e.isPointInFill(pt.matrixTransform(e.getScreenCTM().inverse()));
    });
    return cheias.length ? tintas(cheias[cheias.length - 1]) : [painel];
  };
  const leitura_do_glifo = p => { const g = id('mp-glifo-' + p), cor = getComputedStyle(g).color;
    return [p, +Math.min(...sob(g).map(f => contraste(cor, f))).toFixed(2)]; };
  const com_peca = glifos.filter(p => id('mp-' + p));
  const leitura = {};
  linhas.forEach(b => b.dataset.estado = '');
  leitura.repouso = acesas();
  const neutras = pinturas();
  linhas.forEach(b => b.dataset.estado = 'muda');
  leitura.muda = acesas();
  leitura.muda_mudou = Object.keys(neutras).filter(p => pinturas()[p] !== neutras[p]);
  linhas.forEach(b => b.dataset.estado = '');
  leitura.ativos = document.querySelectorAll(
    '.b2[data-estado~="on"], .b2[data-estado~="pisca"]').length;
  $('.b2.item-cross').focus();
  leitura.foco_cruz = acesas();
  document.activeElement.blur();
  leitura.solta = acesas();
  $('.b2.item-dpad_up').dataset.estado = 'pisca';
  leitura.pisca = acesas();
  $('.b2.item-dpad_up').dataset.estado = '';
  $('.b2[data-b="l1"]').dataset.estado = 'muda on';
  leitura.on = acesas();
  $('.b2[data-b="l1"]').dataset.estado = '';
  leitura.com_miolo = pecas.filter(p => pintado(p)).sort();
  const todos = [...new Set([...document.querySelectorAll('svg.ds style')]
    .map(s => s.textContent).join('')
    .match(/svg\[data-colorway="[^"]+"\]/g).map(s => s.slice(19, -2)))];
  leitura.modelos = todos.length;
  leitura.contraste = {};
  for (const cw of ['', ...todos]) {
    ds.dataset.colorway = cw;
    leitura.contraste[cw] = glifos.map(leitura_do_glifo);
  }
  ds.dataset.colorway = todos[0];
  leitura.aceso = linhas.filter(b => id('mp-glifo-' + [...b.classList].find(
      c => c.startsWith('item-')).slice(5))).map(b => {
    b.dataset.estado = 'on';
    const lido = leitura_do_glifo([...b.classList].find(c => c.startsWith('item-')).slice(5));
    b.dataset.estado = '';
    return lido; });
  const anel = p => centro($('#mp-' + p + ' > path.peca'));
  const L = anel('stick_l'), R = anel('stick_r'), ps = centro(id('mp-glifo-ps'));
  leitura.ps = {dx: ps[0] - (L[0] + R[0]) / 2, dy: ps[1] - (L[1] + R[1]) / 2,
    raio: caixa($('#mp-stick_l > path.peca')).height / 2};
  const dentro = (a, b) => a.left >= b.left - .5 && a.right <= b.right + .5
    && a.top >= b.top - .5 && a.bottom <= b.bottom + .5;
  leitura.glifo_fora = com_peca.filter(p => !['share', 'options'].includes(p))
    .filter(p => !dentro(caixa(id('mp-glifo-' + p)), caixa(id('mp-' + p).querySelector(fundo))));
  leitura.glifos = glifos;
  leitura.letra_solta = [...ds.querySelectorAll('text')]
    .filter(t => !t.closest('[id^="mp-glifo-"]') && getComputedStyle(t).display !== 'none')
    .map(t => t.textContent.trim());
  leitura.rola = document.scrollingElement.scrollHeight - innerHeight;
  return JSON.stringify(leitura);
})()
"""

PRONTA = "document.readyState === 'complete' && document.fonts.status === 'loaded' ? 'ok' : ''"


def _no_webkit(uri: str, tamanho: tuple[int, int]) -> dict[str, Any]:
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import Gdk, GLib, Gtk, WebKit2

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica — o WebKit não abre")
    respostas: list[str] = []
    view = WebKit2.WebView()
    janela = Gtk.OffscreenWindow()
    janela.set_default_size(*tamanho)
    view.set_size_request(*tamanho)
    janela.add(view)
    janela.show_all()

    def respondeu(v: Any, res: Any, _u: Any = None) -> None:
        try:
            respostas.append(v.evaluate_javascript_finish(res).to_string())
        except Exception as erro:
            respostas.append(f"ERRO {erro}")
        Gtk.main_quit()

    def pronta(v: Any, res: Any, _u: Any = None) -> None:
        try:
            ok = v.evaluate_javascript_finish(res).to_string() == "ok"
        except Exception:
            ok = False
        if ok:
            GLib.timeout_add(250, lambda: view.evaluate_javascript(
                MEDIR, -1, None, None, None, respondeu, None) and False)
        else:
            GLib.timeout_add(20, perguntar)

    def perguntar() -> bool:
        view.evaluate_javascript(PRONTA, -1, None, None, None, pronta, None)
        return False

    def carregou(_v: Any, evento: Any) -> None:
        if evento == WebKit2.LoadEvent.FINISHED:
            view.grab_focus()
            foco = Gdk.Event.new(Gdk.EventType.FOCUS_CHANGE)
            foco.focus_change.in_ = 1
            foco.focus_change.window = janela.get_window()
            view.send_focus_change(foco)
            perguntar()

    view.connect("load-changed", carregou)
    view.load_uri(uri)
    guarda = GLib.timeout_add(40000, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        GLib.source_remove(guarda)
        janela.destroy()
    assert respostas and respostas[0].startswith("{"), f"o WebKit não mediu o mapa: {respostas}"
    return dict(json.loads(respostas[0]))


_LIDO: dict[tuple[bool, tuple[int, int]], dict[str, Any]] = {}


def _mapa(publicado: bool, tamanho: tuple[int, int]) -> dict[str, Any]:
    if (publicado, tamanho) not in _LIDO:
        uri = onde.pagina("mapa-do-controle.html", publicado=publicado).as_uri()
        _LIDO[(publicado, tamanho)] = _no_webkit(uri, tamanho)
    return _LIDO[(publicado, tamanho)]


@pytest.fixture(params=[(p, t) for p in PAGINAS for t in TAMANHOS],
                ids=lambda v: f"{'publicado' if v[0] else 'desenho'}-{v[1][0]}")
def lido(request: pytest.FixtureRequest) -> dict[str, Any]:
    return _mapa(*request.param)


def test_em_repouso_nada_acende(lido: dict[str, Any]) -> None:
    assert lido["repouso"] == [] and lido["ativos"] == 0, lido["repouso"]
    assert lido["muda"] == [], f"a linha mudada acende a peça: {lido['muda']}"
    assert lido["muda_mudou"] == [], f"a linha mudada pinta a peça: {lido['muda_mudou']}"


def test_so_acende_a_peca_em_uso(lido: dict[str, Any]) -> None:
    assert lido["foco_cruz"] == ["cross"], lido["foco_cruz"]
    assert lido["solta"] == [], lido["solta"]
    assert lido["pisca"] == ["dpad_up"], lido["pisca"]
    assert lido["on"] == ["l1"], lido["on"]


def test_o_desenho_e_em_contorno_em_todo_modelo(lido: dict[str, Any]) -> None:
    assert lido["com_miolo"] == ["options", "share", "stick_l", "stick_r"], lido["com_miolo"]
    assert lido["modelos"] >= 20, f"a régua leu só {lido['modelos']} modelos de plástico"


def test_o_ps_fica_no_meio_dos_analogicos(lido: dict[str, Any]) -> None:
    folga = lido["ps"]["raio"] / 10
    assert abs(lido["ps"]["dx"]) < folga and abs(lido["ps"]["dy"]) < folga, lido["ps"]


def test_nenhum_glifo_solto(lido: dict[str, Any]) -> None:
    fora = [g for g in lido["glifo_fora"] if g not in ("ps", "mic")]
    assert fora == [], f"glifo fora da tecla: {fora}"
    assert lido["letra_solta"] == [], f"letra fora de glifo no desenho: {lido['letra_solta']}"


def test_o_mapa_nao_rola(lido: dict[str, Any]) -> None:
    assert lido["rola"] <= 0, lido["rola"]


def test_o_glifo_se_le_em_todo_plastico_e_com_a_peca_acesa(lido: dict[str, Any]) -> None:
    """Prova da D-0312-O-GLIFO-DO-MAPA-TEM-PISO-DE-CONTRASTE."""
    assert lido["modelos"] >= 20, f"a régua leu só {lido['modelos']} modelos de plástico"
    for cw, pares in lido["contraste"].items():
        assert len(pares) >= 17, pares
        fracos = [(p, c) for p, c in pares if c < 3]
        assert not fracos, f"glifo apagado no modelo {cw or 'sem plástico'}: {fracos}"
    fracos = [(p, c) for p, c in lido["aceso"] if c < 3]
    assert len(lido["aceso"]) >= 17 and not fracos, f"glifo apagado com a peça acesa: {fracos}"


@pytest.mark.parametrize(("cor", "fundos"), [
    ("#5f5f60", ["#21222c"]), ("#f8f8f2", ["#e4e0d8"]), ("#f8f8f2", ["#8fbf3a"]),
    ("#1a1a1c", ["#21222c"]), ("#c8102e", ["#21222c"]), ("#f8f8f2", ["#5a5a64", "#8a8a96"]),
])
def test_a_cor_que_se_le_guarda_a_matiz_e_alcanca_o_piso(cor: str, fundos: list[str]) -> None:
    """Prova da D-0312-O-GLIFO-DO-MAPA-TEM-PISO-DE-CONTRASTE."""
    import colorsys

    from hefesto_dualsense4unix.interface import mapa

    def matiz(hexa: str) -> tuple[float, float]:
        h, _l, sat = colorsys.rgb_to_hls(*(int(hexa[k:k + 2], 16) / 255 for k in (1, 3, 5)))
        return h, sat

    lida = mapa.cor_que_se_le(cor, fundos)
    assert min(mapa._contraste(lida, f) for f in fundos) >= mapa.PISO_DO_GLIFO == 3.0
    if min(mapa._contraste(cor, f) for f in fundos) >= 3:
        assert lida == cor, "a cor que já se lê não se mexe"
    elif matiz(cor)[1] > .1:
        assert abs(matiz(lida)[0] - matiz(cor)[0]) < .02, (cor, lida)
