"""O Mapa do controle desenha o controle certo, na pintura dos cartões da Gestão (02/12/2026).

Medido no motor do produto (o WebKit, numa janela fora da tela), no desenho e no publicado, nas duas
larguras da régua: em repouso nenhuma peça acende, nem com todas as linhas mudadas; focar a linha
da Cruz acende só a Cruz, e o botão apertado e a linha escolhida acendem só a peça deles; o desenho
é em contorno vestido (miolo cheio só nos analógicos, no Share e no Options; nas outras, o forro a
meia luz); o PS fica no meio dos analógicos; nenhum glifo sai da tecla nem fica letra solta; todo
glifo se lê a 3:1 sobre o que fica por baixo, em todo modelo e aceso; e a página não rola. O glifo
é o dos cartões (`test_d4_o_desenho_do_mapa_e_o_dos_cartoes_da_gestao`), não o da linha.
MORDIDA: a folha com o símbolo pela conta da borda (2,2:1) reprova o glifo no White.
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
  const LUZES = @LUZES@;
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
  const pintado = (p, cheio) => {
    const g = id('mp-' + p), [x, y] = centro(g.querySelector(fundo));
    return [...g.querySelectorAll(geo)].some(e => {
      const c = getComputedStyle(e);
      if (c.fill === 'none' || /rgba\(.*, 0\)$/.test(c.fill) || +c.opacity === 0) return false;
      if (cheio !== (+c.fillOpacity === 1)) return false;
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
    if (!u) return [f];
    const molde = id(u[1]);
    return [...molde.querySelectorAll('rect')].map(r => getComputedStyle(r).fill)
      .concat([...molde.querySelectorAll('stop')].map(r => getComputedStyle(r).stopColor)); };
  const mistura = (f, t, a) => { const n = s => (s.match(/[\d.]+/g) || []).slice(0, 3).map(Number);
    const [p, q] = [n(f), n(t)];
    return 'rgb(' + p.map((c, i) => Math.round(c * (1 - a) + q[i] * a)).join(', ') + ')'; };
  const sob = g => {
    const [x, y] = centro(g);
    const camadas = [...ds.querySelectorAll(':is(path,rect,circle,ellipse,polygon)')].filter(e => {
      const c = getComputedStyle(e);
      if (e.closest('[id^="mp-glifo-"], defs, .alvo')) return false;
      if (c.fill === 'none' || /rgba\(.*, 0\)$/.test(c.fill) || +c.fillOpacity === 0) return false;
      let o = 1; for (let n = e; n && n !== ds; n = n.parentNode) o *= +getComputedStyle(n).opacity;
      if (o === 0) return false;
      const pt = ds.createSVGPoint(); pt.x = x; pt.y = y;
      return e.isPointInFill(pt.matrixTransform(e.getScreenCTM().inverse()));
    });
    let fundos = [painel];
    for (const e of camadas) {
      const a = +getComputedStyle(e).fillOpacity;
      fundos = fundos.flatMap(f => tintas(e).map(t => mistura(f, t, a)));
    }
    return fundos;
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
  leitura.com_miolo = pecas.filter(p => pintado(p, true)).sort();
  leitura.com_forro = pecas.filter(p => pintado(p, false)).sort();
  leitura.pecas = pecas;
  leitura.vestido = !!ds.querySelector('.forro');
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
  const ao_lado = p => { const g = caixa(id('mp-glifo-' + p)), k = caixa(id('mp-' + p));
    return {dx: +((g.left + g.width / 2) - (k.left + k.width / 2)).toFixed(2),
      vao: +Math.max(g.top - k.bottom, k.top - g.bottom, 0).toFixed(2),
      altura: +g.height.toFixed(2)}; };
  leitura.ao_lado = Object.fromEntries(leitura.glifo_fora.map(p => [p, ao_lado(p)]));
  leitura.letra_solta = [...ds.querySelectorAll('text')]
    .filter(t => !t.closest('[id^="mp-glifo-"]') && getComputedStyle(t).display !== 'none')
    .map(t => t.textContent.trim());
  leitura.rola = document.scrollingElement.scrollHeight - innerHeight;
  const barra = id('mp-lightbar');
  leitura.luz = LUZES.concat(['']).map(c => { barra.style.color = c;
    return [...barra.querySelectorAll('.peca')].map(p => getComputedStyle(p).fill); });
  leitura.luz_apagada = getComputedStyle(document.body).getPropertyValue('--luz-apagada').trim();
  return JSON.stringify(leitura);
})()
"""

LUZES = ["rgb(255, 0, 0)", "rgb(0, 200, 0)", "rgb(255, 160, 0)", "rgb(160, 0, 255)"]
MEDIR = MEDIR.replace("@LUZES@", json.dumps(LUZES))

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


def test_o_desenho_e_em_contorno_vestido_em_todo_modelo(lido: dict[str, Any]) -> None:
    assert lido["com_miolo"] == ["options", "share", "stick_l", "stick_r"], lido["com_miolo"]
    assert set(lido["pecas"]) >= PECAS_DE_ANEL, lido["pecas"]
    if not lido["vestido"]:
        declaradas = (onde.ENSAIO / "DIVERGENCIAS.md").read_text(encoding="utf-8")
        assert "\n## mapa-do-controle.html\n" in declaradas, (
            "o Mapa publicado está careca sem estar declarado em trabalho no DIVERGENCIAS.md")
        return
    carecas = sorted(PECAS_DE_ANEL - set(lido["com_forro"]))
    assert not carecas, f"peças de anel sem o forro: {carecas}"
    assert lido["modelos"] >= 20, f"a régua leu só {lido['modelos']} modelos de plástico"


def test_o_ps_fica_no_meio_dos_analogicos(lido: dict[str, Any]) -> None:
    """O logo vem do desenho dos cartões (02/12/2026): a 518 px fica a 1,4 px para o lado e a
    1,8 px para cima do meio dos analógicos; a folga é o dobro disso, 1/9 do raio do analógico."""
    folga = lido["ps"]["raio"] / 9
    assert abs(lido["ps"]["dx"]) < folga and abs(lido["ps"]["dy"]) < folga, lido["ps"]


PECAS_DE_ANEL = {"triangle", "circle", "square", "cross", "dpad_up", "dpad_right", "dpad_down",
                 "dpad_left", "l1", "l2", "r1", "r2", "touchpad"}

GLIFO_AO_LADO_DA_PECA = {"ps": "o logo é a própria peça, sem tecla em volta",
                         "mic": "nomeia a barra do mudo, logo abaixo, como nos cartões"}


def test_nenhum_glifo_solto(lido: dict[str, Any]) -> None:
    fora = [g for g in lido["glifo_fora"] if g not in GLIFO_AO_LADO_DA_PECA]
    assert fora == [], f"glifo fora da tecla: {fora}"
    assert lido["letra_solta"] == [], f"letra fora de glifo no desenho: {lido['letra_solta']}"
    mic = lido["ao_lado"]["mic"]
    assert abs(mic["dx"]) < 1 and mic["vao"] < mic["altura"], (
        f"o glifo do microfone ficou solto, longe da barra do mudo: {mic}")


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


def test_a_barra_de_luz_tem_a_luz_de_cada_controle(lido: dict[str, Any]) -> None:
    """A barra pinta a cor que o campo `luz-cor` escreve (o `style.color` da ponte), a luz de cada
    controle, e sem cor fica apagada. MORDIDA: com o `fill` pelo `--luz`, que o chip de exemplo
    crava ao abrir, a barra ficava #0000ff com qualquer controle (05/12/2026)."""
    if not lido["vestido"]:
        return
    *acesas, apagada = lido["luz"]
    for cor, pintou in zip(LUZES, acesas, strict=True):
        assert set(pintou) == {cor}, f"com a luz {cor} a barra pintou {pintou}"
    h = lido["luz_apagada"].lstrip("#")
    assert set(apagada) == {f"rgb({int(h[:2], 16)}, {int(h[2:4], 16)}, {int(h[4:], 16)})"}, apagada
