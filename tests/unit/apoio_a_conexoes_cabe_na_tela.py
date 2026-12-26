from __future__ import annotations

import gc
import json
import re
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import exigir_gi_real



RAIZ = Path(__file__).resolve().parents[2]


ESPERA_POR_CONDICAO = True
QUIETO_MS = 60
QUIETO_NA_CARGA_MS = 300
TETO_DA_ESPERA_S = 20.0
SEM_PROGRESSO_S = 60.0
INTERVALO_DO_POLL_MS = 15
_ABERTOS: dict[tuple[int, int], tuple[Any, Any]] = {}
_REUSANDO = [False]

_QUIETO_JS = """(function(){
const w = window;
if (!w.__quieto) {
  w.__quieto = {t: performance.now()};
  new MutationObserver(function(){ w.__quieto.t = performance.now(); }).observe(
    document.documentElement, {subtree: true, childList: true, attributes: true,
                               characterData: true});
  return 'armado';
}
const correndo = (document.getAnimations ? document.getAnimations() : []).filter(function(a){
  if (a.playState !== 'running' || a.id === 'lt-volta') { return false; }
  const e = a.effect ? a.effect.getComputedTiming() : null;
  return !(e && e.iterations === Infinity);
}).length;
const parado = performance.now() - w.__quieto.t;
return (document.readyState === 'complete' && correndo === 0 && parado >= MINIMO)
  ? 'quieto' : 'ocupado';
})()"""


INTERFACE = RAIZ / "src/hefesto_dualsense4unix/interface"
CHAVE_QUE_DIZ_O_ESTADO = "nj-tog"


def _classes_dos_botoes() -> list[str]:
    fontes = [*INTERFACE.glob("*.py"), *INTERFACE.glob("*.js"), *INTERFACE.glob("experimental/*.*")]
    textos = [f.read_text(encoding="utf-8") for f in fontes]
    listas = [m for t in textos for m in re.findall(r'<button\b[^>]*?class="([^"]*)"|["\'](btn [^"\'<>]*)["\']', t)]
    return sorted({c for par in listas for c in " ".join(par).split() if re.fullmatch(r"[a-z][\w-]*", c)}
                  - {"on", "off", "ligado", CHAVE_QUE_DIZ_O_ESTADO})


LER_O_VERMELHO = r"""(function(){
  var DE_BOTAO = new Set(CLASSES_DOS_BOTOES);
  var BOTOES = 'button, .btn, .btn-conf, .tn-x, a[data-gesto], summary, [role="button"], input[type="button"]';
  var PROPS = ['color', 'background-color', 'border-top-color', 'border-right-color', 'border-bottom-color', 'border-left-color',
    'box-shadow', 'fill', 'stroke'];
  var ESTADO = /:(hover|focus-visible|focus-within|focus|active|checked|disabled|link|visited)|::?(before|after)/g;
  function vermelho(cor){
    var m = /^rgba?\(([^)]+)\)/.exec(cor); if(!m) return false;
    var n = m[1].split(/[ ,\/]+/).map(Number), r = n[0]/255, g = n[1]/255, b = n[2]/255;
    if(n.length > 3 && n[3] === 0) return false;
    var alto = Math.max(r, g, b), baixo = Math.min(r, g, b), d = alto - baixo, l = (alto + baixo)/2;
    if(!d) return false;
    var h = alto === r ? ((g - b)/d + 6) % 6 : alto === g ? (b - r)/d + 2 : (r - g)/d + 4;
    return (h*60 <= 15 || h*60 >= 345) && d/(1 - Math.abs(2*l - 1)) > 0.5;
  }
  function daCor(el, valor){
    var p = document.createElement('i'); p.style.color = valor; el.appendChild(p);
    var c = getComputedStyle(p).color; p.remove(); return c;
  }
  function amostra(b, e, x){
    return e !== b && x === 'background-color' && /background:(?!var\(--red)/.test(e.getAttribute('style') || '');
  }
  function doPlastico(el, cor){ return daCor(el, 'var(--plastico, transparent)') === cor; }
  var ESTADOS = '.nj-tog, .est, .selo';
  var botoes = Array.from(document.querySelectorAll(BOTOES + ', ' + ESTADOS)).filter(function(b){ return !b.matches('.guia .tom'); }), acesos = [], regras = [];
  botoes.forEach(function(b){
    [b].concat(Array.from(b.querySelectorAll('*'))).forEach(function(e){ [null, '::before', '::after'].forEach(function(p){
      var s = getComputedStyle(e, p); if(p && s.content === 'none') return;
      PROPS.forEach(function(x){ if(amostra(b, e, x)) return;
        if(/^border/.test(x) && parseFloat(s.getPropertyValue(x.replace('color', 'width'))) === 0) return;
        (s.getPropertyValue(x).match(/rgba?\([^)]*\)/g) || []).forEach(function(c){
          if(vermelho(c) && !doPlastico(e, c)) acesos.push((b.getAttribute('class') || b.tagName) + ' ' + e.tagName + (p || '') + ' ' + x + ' ' + c); }); }); }); });
  });
  function noBotao(seletor){
    var partes = seletor.trim().split(/\s*([\s>+~])\s*(?![^(\[]*[)\]])/);
    return partes.some(function(c, i){ return i % 2 === 0 && !/[+~]/.test(partes[i + 1] || '')
      && (/^button\b/.test(c) || (c.replace(/:(not|has)\(.*\)/g, '').match(/\.[\w-]+/g) || []).some(function(k){ return DE_BOTAO.has(k.slice(1)); })); });
  }
  function dono(seletor){
    if(noBotao(seletor)) return document.body;
    var fim = seletor.trim().split(/[\s>+~]+(?![^(\[]*[)\]])/).pop().replace(ESTADO, '').replace(/:not\([^)]*\)/g, '').replace(/\[[^\]]*\]/g, '');
    fim = fim.replace(/\.[\w-]+/g, function(c){ return document.querySelector(c) ? c : ''; }) || '*';
    if(fim === '*') return null;
    try { return botoes.find(function(b){ return b.matches(fim); }) || null; }
    catch(e){ return null; }
  }
  function varrer(lista){ Array.from(lista).forEach(function(r){
    if(r.cssRules && !r.selectorText) return varrer(r.cssRules);
    if(!r.selectorText) return;
    r.selectorText.split(/,(?![^(]*\))/).forEach(function(s){
      var b = dono(s); if(!b) return;
      ['color', 'background-color', 'border-color', 'border-top-color', 'background', 'border', 'box-shadow', 'fill', 'stroke'].forEach(function(x){
        var v = r.style.getPropertyValue(x); if(!v || v.indexOf('--plastico') >= 0) return;
        (v.match(/var\([^()]*(?:\([^()]*\))?[^()]*\)|rgba?\([^)]*\)|#[0-9a-f]{3,8}\b|\b(?:red|crimson|firebrick|darkred)\b/gi) || []).forEach(function(c){
          if(vermelho(daCor(b, c))) regras.push(s.trim() + ' ' + x + ':' + c); }); }); }); }); }
  Array.from(document.styleSheets).forEach(function(f){ varrer(f.cssRules); });
  return JSON.stringify({botoes: botoes.length, vermelhos: Array.from(new Set(acesos.concat(regras)))});
})()""".replace("CLASSES_DOS_BOTOES", json.dumps(_classes_dos_botoes()))
CLARO_DOS_ESTADOS = "--red:#c01f2e;--orange:#a35200;--yellow:#7a6400;--green:#1d7a3c;--texto-mudo:#545a70;"
LER_A_COR_DO_ESTADO = r"""(function(){
  return JSON.stringify(Object.fromEntries(Array.from(document.querySelectorAll('[data-prova]')).map(function(e){
    var alvo = e.querySelector('.tm-recusa, .nj-tog, .est'), ponto = alvo.querySelector('.pino, i'), s = getComputedStyle(alvo);
    return [e.dataset.prova, [s.color].concat(ponto ? [getComputedStyle(ponto).backgroundColor] : [],
      alvo.matches('.nj-tog') ? [s.borderTopColor] : [])]; })));
})()"""


@pytest.fixture(scope="module", autouse=True)
def um_webview_por_modulo() -> Any:
    _REUSANDO[0] = True
    try:
        yield
    finally:
        _REUSANDO[0] = False
        _fechar_os_webviews()


def _fechar_os_webviews() -> None:
    abertos = list(_ABERTOS.values())
    _ABERTOS.clear()
    if not abertos:
        return
    for _view, janela in abertos:
        janela.destroy()
    _recolher()


def _recolher() -> None:
    gc.collect()
    from gi.repository import Gtk

    while Gtk.events_pending():
        Gtk.main_iteration_do(False)


def _no_webkit(pagina: Path, tamanho: tuple[int, int], passos: list[str]) -> list[Any]:
    if _REUSANDO[0]:
        return _no_webkit_sem_recolher(pagina, tamanho, passos)
    try:
        return _no_webkit_sem_recolher(pagina, tamanho, passos)
    finally:
        _recolher()


def _a_view_de(tamanho: tuple[int, int]) -> tuple[Any, Any, bool]:
    from gi.repository import Gtk, WebKit2

    if _REUSANDO[0] and tamanho in _ABERTOS:
        view, janela = _ABERTOS[tamanho]
        return view, janela, False
    view = WebKit2.WebView()
    janela = Gtk.OffscreenWindow()
    janela.set_default_size(*tamanho)
    view.set_size_request(*tamanho)
    janela.add(view)
    janela.show_all()
    if _REUSANDO[0]:
        _ABERTOS[tamanho] = (view, janela)
    return view, janela, not _REUSANDO[0]


def _no_webkit_sem_recolher(pagina: Path, tamanho: tuple[int, int],
                            passos: list[str]) -> list[Any]:
    import time


    exigir_gi_real("abre a página num WebKit")
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica — o WebKit não abre")
    from hefesto_dualsense4unix.interface import hefesto_vivo

    respostas: list[str] = []
    view, janela, destruir = _a_view_de(tamanho)
    fila = [hefesto_vivo.BOOTSTRAP, *passos]
    inicio = time.monotonic()
    ultimo = [inicio]
    diario: list[str] = []
    parou: list[str] = []
    mortes: list[str] = []
    acabou = [False]
    geracao = [0]
    carga_viva = [False]

    def vale(desta: int) -> bool:
        return not acabou[0] and desta == geracao[0]

    def progrediu(o_que: str = "") -> None:
        ultimo[0] = time.monotonic()
        if o_que:
            diario.append(f"{ultimo[0] - inicio:.1f}s {o_que}")

    def encerrar(motivo: str) -> None:
        if not parou:
            parou.append(motivo)
        Gtk.main_quit()

    def depois_de_aquietar(minimo_ms: int, seguir: Any) -> None:
        if not ESPERA_POR_CONDICAO:
            GLib.idle_add(lambda: seguir() or False)
            return
        limite = time.monotonic() + TETO_DA_ESPERA_S
        js = _QUIETO_JS.replace("MINIMO", str(minimo_ms))
        seguidas = [0]
        desta = geracao[0]

        def pergunta() -> bool:
            if not vale(desta):
                return False

            def respondeu(v: Any, res: Any, _u: Any = None) -> None:
                if not vale(desta):
                    return
                try:
                    quieto = v.evaluate_javascript_finish(res).to_string() == "quieto"
                except Exception:
                    quieto = True
                progrediu()
                seguidas[0] = seguidas[0] + 1 if quieto else 0
                if seguidas[0] >= 2:
                    seguir()
                elif time.monotonic() >= limite:
                    encerrar(f"o DOM não aquietou em {TETO_DA_ESPERA_S:g} s")
                else:
                    GLib.timeout_add(INTERVALO_DO_POLL_MS, pergunta)

            view.evaluate_javascript(js, -1, None, None, None, respondeu, None)
            return False

        GLib.timeout_add(INTERVALO_DO_POLL_MS, pergunta)

    def seguinte() -> bool:
        if acabou[0]:
            return False
        if not fila:
            Gtk.main_quit()
            return False

        desta = geracao[0]

        def respondeu(v: Any, res: Any, _u: Any = None) -> None:
            if not vale(desta):
                return
            try:
                respostas.append(v.evaluate_javascript_finish(res).to_string())
            except Exception as erro:
                respostas.append(f"ERRO {erro}")
            progrediu(f"resposta {len(respostas)}")
            depois_de_aquietar(QUIETO_MS, seguinte)

        view.evaluate_javascript(fila.pop(0), -1, None, None, None, respondeu, None)
        return False

    def carregou(_v: Any, evento: Any) -> None:
        progrediu(f"carga {evento.value_nick}")
        if evento == WebKit2.LoadEvent.STARTED:
            carga_viva[0] = True
        elif evento == WebKit2.LoadEvent.FINISHED and carga_viva[0]:
            carga_viva[0] = False
            depois_de_aquietar(QUIETO_NA_CARGA_MS, seguinte)

    def morreu(_v: Any, motivo: Any) -> None:
        nome = getattr(motivo, "value_nick", None) or str(motivo)
        mortes.append(nome)
        progrediu(f"processo web morreu ({nome})")
        if len(mortes) > 1:
            encerrar(f"o processo web morreu duas vezes ({', '.join(mortes)})")
            return
        geracao[0] += 1
        carga_viva[0] = False
        respostas.clear()
        fila[:] = [hefesto_vivo.BOOTSTRAP, *passos]
        view.load_uri(pagina.as_uri())

    def vigiar() -> bool:
        if acabou[0]:
            return False
        if time.monotonic() - ultimo[0] >= SEM_PROGRESSO_S:
            encerrar(f"{SEM_PROGRESSO_S:g} s sem progresso")
            return False
        return True

    ligacoes = [view.connect("load-changed", carregou),
                view.connect("web-process-terminated", morreu),
                view.connect("notify::estimated-load-progress", lambda *_a: progrediu())]
    view.load_uri(pagina.as_uri())
    GLib.timeout_add(1000, vigiar)
    try:
        Gtk.main()
    finally:
        acabou[0] = True
        for ligacao in ligacoes:
            view.disconnect(ligacao)
        if destruir:
            janela.destroy()
        if parou and not destruir:
            _ABERTOS.pop(tamanho, None)
            janela.destroy()
    assert not parou and len(respostas) == len(passos) + 1, (
        f"o WebKit parou no meio ({parou[0] if parou else 'sem motivo'}) depois de "
        f"{len(respostas)} de {len(passos) + 1} respostas: {diario}")
    return [json.loads(x) if x.startswith("{") else x for x in respostas[1:]]


PERTO, LONGE = "aa:bb:cc:00:00:0a", "aa:bb:cc:00:00:0b"


