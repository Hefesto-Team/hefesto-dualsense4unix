"""O número ao lado da barra segue o polegar sem esperar o tique (sprint
O-NUMERO-DA-BARRA-SEGUE-O-POLEGAR-SEM-ESPERAR-O-TIQUE-01).

O número ao lado de uma barra (o volume da Controles, a intensidade dos Gatilhos, o brilho da
Iluminação, a força da Vibração, a velocidade da Navegação, a mira da Calibrar) só mudava quando o
tique trazia o campo: a barra já estava no valor novo e o número ficava no velho até o tique, e um
tique entre o arrasto e a gravação o devolvia ao valor velho.

A cura é a da ponte comum, `hefesto_vivo.BOOTSTRAP`: o `input` da barra escreve o próprio número (o
`.num` ou o `.n` da mesma caixa, a barra solta ou dentro do `.trilho`), e a pintura não escreve o
número de uma barra que está sob o dedo (a mesma guarda do valor da barra). O ensaio acha o par
pelo desenho de cada aba (o seletor da barra e o do número, no menor bloco que tem os dois), não
pela regra da ponte, e conta três instantes: o arrasto, o tique que chega com o valor velho com a
barra sob o dedo, e o tique depois de soltar.

AS MORDIDAS (29/11/2026): tirar o ouvinte do `input` reprova o primeiro instante em todas as abas;
tirar a guarda `trilho_do_numero` reprova o segundo; a ponte que só olha o `.num` irmão da barra
reprova a 02, a 04 e a Calibrar. A barra cheia (o `.cheio` do `.trilho`, na 02 e na 04) segue a
mesma regra (A-BARRA-CHEIA-SEGUE-O-POLEGAR-NO-BRILHO-E-NO-VOLUME-01): sem a escrita no `input` ou
sem a guarda da largura, a régua da barra cheia reprova.
"""
from __future__ import annotations

import json

import pytest

PAGINAS = {
    "02-controles.html": ('input.puxa-vol[data-volume="alto-falante"]', '[data-campo="alto-num"]'),
    "03-gatilhos.html": ('.g2-int > input[type="range"]', ".num"),
    "04-iluminacao.html": ("input.puxador", '.num[data-campo="brilho"]'),
    "05-vibracao.html": ('.motor > input[type="range"]', ".num"),
    "06-navegacao.html": ('.campo-num > input[type="range"]', ".num"),
    "calibrar-sensores.html": ('label.desl > input[type="range"]', '[data-campo$="-num"]'),
}

ENSAIO = r"""
(function(BARRA, NUMERO){
  function numero_de(r){
    for(let c = r.parentElement; c && c !== document.body; c = c.parentElement){
      const n = c.querySelector(NUMERO);
      if(n) return n;
    }
    return null;
  }
  const trilhos = Array.from(document.querySelectorAll(BARRA)).filter(function(r){
    const n = numero_de(r);
    return r.offsetWidth > 0 && n && /^\d+%?$/.test(n.textContent.trim());
  });
  if(!trilhos.length) return JSON.stringify({sem_barra: true});
  const r = trilhos[0];
  const num = numero_de(r);
  const velho = num.textContent.trim();
  const unidade = velho.endsWith('%') ? '%' : '';
  const antes = r.value;
  r.stepUp();
  if(r.value === antes) r.stepDown();
  const novo = r.value;
  r.value = antes;
  const cheio = r.parentElement.querySelector(':scope > .cheio');
  const largura = function(){ return cheio ? cheio.style.width : null; };
  const tique = function(){
    const mesa = {}; mesa[num.dataset.campo] = velho;
    if(cheio) mesa[cheio.dataset.campo] = antes;
    window.__hef.pintar({mesa: mesa});
  };
  tique();
  const larguraVelha = largura();
  r.focus();
  r.value = novo;
  r.dispatchEvent(new Event('input', {bubbles: true}));
  const noArrasto = num.textContent.trim();
  const larguraNoArrasto = largura();
  tique();
  const tiqueSobODedo = num.textContent.trim();
  const larguraSobODedo = largura();
  r.blur();
  tique();
  return JSON.stringify({velho: velho, novo: novo + unidade, barras: trilhos.length,
                         no_arrasto: noArrasto, tique_sob_o_dedo: tiqueSobODedo,
                         tique_depois_de_soltar: num.textContent.trim(),
                         cheio: cheio ? {velha: larguraVelha, nova: novo + '%',
                                         no_arrasto: larguraNoArrasto,
                                         sob_o_dedo: larguraSobODedo,
                                         depois_de_soltar: largura()} : null});
})(__BARRA__, __NUMERO__)
"""


def _no_webkit(aba: str, barra: str, numero: str) -> dict:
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
        ensaio = ENSAIO.replace("__BARRA__", json.dumps(barra))
        ensaio = ensaio.replace("__NUMERO__", json.dumps(numero))
        v.evaluate_javascript(ensaio, -1, None, None, None, mediu)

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


@pytest.mark.parametrize("aba", sorted(PAGINAS))
def test_o_numero_acompanha_a_barra_no_arrasto_e_o_tique_o_corrige_so_depois(aba: str) -> None:
    lido = _no_webkit(aba, *PAGINAS[aba])
    assert not lido.get("sem_barra"), f"{aba}: nenhuma barra com número ao lado"
    assert lido["no_arrasto"] == lido["novo"], (
        f"{aba}: a barra foi para {lido['novo']} e o número ficou em {lido['no_arrasto']}")
    assert lido["tique_sob_o_dedo"] == lido["novo"], (
        f"{aba}: um tique com o valor velho ({lido['velho']}) devolveu o número com a barra "
        f"sob o dedo: {lido['tique_sob_o_dedo']}")
    assert lido["tique_depois_de_soltar"] == lido["velho"], (
        f"{aba}: solta a barra, o tique deixou de corrigir o número: "
        f"{lido['tique_depois_de_soltar']}")


@pytest.mark.parametrize("aba", ["02-controles.html", "04-iluminacao.html"])
def test_a_barra_cheia_acompanha_o_polegar_e_o_tique_a_corrige_so_depois(aba: str) -> None:
    cheio = _no_webkit(aba, *PAGINAS[aba]).get("cheio")
    assert cheio, f"{aba}: a barra do ensaio não tem o `.cheio` no `.trilho`"
    assert cheio["no_arrasto"] == cheio["nova"], (
        f"{aba}: o polegar foi a {cheio['nova']} e a barra cheia ficou em {cheio['no_arrasto']}")
    assert cheio["sob_o_dedo"] == cheio["nova"], (
        f"{aba}: um tique com o valor velho devolveu a barra cheia sob o dedo: "
        f"{cheio['sob_o_dedo']}")
    assert cheio["depois_de_soltar"] == cheio["velha"], (
        f"{aba}: solta a barra, o tique deixou de corrigir a barra cheia: "
        f"{cheio['depois_de_soltar']}")
