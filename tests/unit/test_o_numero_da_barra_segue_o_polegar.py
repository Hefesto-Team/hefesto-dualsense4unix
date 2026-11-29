"""O número ao lado da barra segue o polegar sem esperar o tique (sprint
O-NUMERO-DA-BARRA-SEGUE-O-POLEGAR-SEM-ESPERAR-O-TIQUE-01).

O `.num` ao lado de uma barra (a velocidade da Navegação, a intensidade dos Gatilhos, a força da
Vibração) só mudava quando o tique trazia o campo: a barra já estava no valor novo e o número
ficava no velho até o tique, e um tique entre o arrasto e a gravação o devolvia ao valor velho.

A cura é a da ponte comum, `hefesto_vivo.BOOTSTRAP`: o `input` da barra escreve o número irmão, e a
pintura não escreve o número de uma barra que está sob o dedo (a mesma guarda do valor da barra).
O ensaio abre cada desenho num WebKit, instala a ponte e conta três instantes: o arrasto, o tique
que chega com o valor velho com a barra sob o dedo, e o tique depois de soltar.

AS MORDIDAS (executadas em 29/11/2026): tirar o ouvinte do `input` reprova o primeiro instante;
tirar a guarda `trilho_do_numero` reprova o segundo.
"""
from __future__ import annotations

import json

import pytest

PAGINAS = ["03-gatilhos.html", "05-vibracao.html", "06-navegacao.html"]

ENSAIO = r"""
(function(){
  const trilhos = Array.from(document.querySelectorAll('input[type="range"]')).filter(function(r){
    const n = r.parentElement && r.parentElement.querySelector(':scope > .num');
    return n && /^\d+$/.test(n.textContent.trim());
  });
  if(!trilhos.length) return JSON.stringify({sem_barra: true});
  const r = trilhos[0];
  const num = r.parentElement.querySelector(':scope > .num');
  const velho = num.textContent.trim();
  const antes = r.value;
  r.stepUp();
  if(r.value === antes) r.stepDown();
  const novo = r.value;
  r.value = antes;
  const tique = function(){
    const mesa = {}; mesa[num.dataset.campo] = velho;
    window.__hef.pintar({mesa: mesa});
  };
  r.focus();
  r.value = novo;
  r.dispatchEvent(new Event('input', {bubbles: true}));
  const noArrasto = num.textContent.trim();
  tique();
  const tiqueSobODedo = num.textContent.trim();
  r.blur();
  tique();
  return JSON.stringify({velho: velho, novo: novo, barras: trilhos.length,
                         no_arrasto: noArrasto, tique_sob_o_dedo: tiqueSobODedo,
                         tique_depois_de_soltar: num.textContent.trim()});
})()
"""


def _no_webkit(aba: str) -> dict:
    gi = pytest.importorskip("gi", reason="a GUI precisa do PyGObject do sistema")
    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica — o WebKit não abre")

    from hefesto_dualsense4unix.interface import hefesto_vivo, onde

    saiu: list[str] = []
    janela = Gtk.OffscreenWindow()
    janela.set_default_size(1180, 900)
    view = WebKit2.WebView()
    janela.add(view)
    janela.show_all()

    def mediu(v, res):
        try:
            saiu.append(v.evaluate_javascript_finish(res).to_string())
        except Exception as e:
            saiu.append(f"ERRO na medida: {e}")
        Gtk.main_quit()

    def instalou(v, res):
        try:
            v.evaluate_javascript_finish(res)
        except Exception as e:
            saiu.append(f"ERRO no bootstrap: {e}")
            Gtk.main_quit()
            return
        v.evaluate_javascript(ENSAIO, -1, None, None, None, mediu)

    def carregou(v, evento):
        if evento == WebKit2.LoadEvent.FINISHED:
            v.evaluate_javascript(hefesto_vivo.BOOTSTRAP, -1, None, None, None, instalou)

    view.connect("load-changed", carregou)
    view.load_uri(onde.pagina(aba).as_uri())
    guarda = GLib.timeout_add(20000, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        GLib.source_remove(guarda)
    assert saiu, "o WebKit não respondeu em 20 s"
    assert not saiu[0].startswith("ERRO"), saiu[0]
    return json.loads(saiu[0])


@pytest.mark.parametrize("aba", PAGINAS)
def test_o_numero_acompanha_a_barra_no_arrasto_e_o_tique_o_corrige_so_depois(aba: str) -> None:
    lido = _no_webkit(aba)
    assert not lido.get("sem_barra"), f"{aba}: nenhuma barra com número ao lado"
    assert lido["no_arrasto"] == lido["novo"], (
        f"{aba}: a barra foi para {lido['novo']} e o número ficou em {lido['no_arrasto']}")
    assert lido["tique_sob_o_dedo"] == lido["novo"], (
        f"{aba}: um tique com o valor velho ({lido['velho']}) devolveu o número com a barra "
        f"sob o dedo: {lido['tique_sob_o_dedo']}")
    assert lido["tique_depois_de_soltar"] == lido["velho"], (
        f"{aba}: solta a barra, o tique deixou de corrigir o número: "
        f"{lido['tique_depois_de_soltar']}")
