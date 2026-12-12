from __future__ import annotations

import gc
import json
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
  if (a.playState !== 'running') { return false; }
  const e = a.effect ? a.effect.getComputedTiming() : null;
  return !(e && e.iterations === Infinity);
}).length;
const parado = performance.now() - w.__quieto.t;
return (document.readyState === 'complete' && correndo === 0 && parado >= MINIMO)
  ? 'quieto' : 'ocupado';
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


