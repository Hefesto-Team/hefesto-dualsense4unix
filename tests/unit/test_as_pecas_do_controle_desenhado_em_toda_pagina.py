"""As peças do controle desenhado, em toda página publicada que o desenha, no WebKit fora da tela.

Em cada desenho e cada peça (PS, mudo, touchpad, Create, Options, direções, símbolos, L1, R1,
L2, R2, os analógicos, que são o L3 e o R3, e a barra de luz): em repouso nada aceso e nenhum
alvo de clique pintado; cada glifo no centro do furo (ou do alvo, quando o glifo é o botão),
dentro da `TOLERANCIA_PX`, medido com o desenho aberto em 1160 px; no gesto da página acende o
que se vê da peça, nenhuma outra e nunca o alvo; ao apagar, volta ao repouso.
A MORDIDA: pintar o `.peca` do PS em `a08_conexoes.css_dos_vistos` reprova o gesto na 08.
"""
from __future__ import annotations

import gc
import json
import pathlib
from typing import Any

import pytest

from tests.conftest import exigir_gi_real

exigir_gi_real("abre as páginas publicadas num WebKit fora da tela")

PAGINAS = (pathlib.Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix"
           / "interface" / "paginas")  # (noqa-acento)
PECAS = ("ps", "mic", "touchpad", "share", "options", "dpad_up", "dpad_down", "dpad_left",
         "dpad_right", "cross", "circle", "triangle", "square", "l1", "r1", "l2", "r2",
         "stick_l", "stick_r", "lightbar")
LARGURA_NATURAL = 1160
TOLERANCIA_PX = 8.0
AO_LADO_DE_PROPOSITO = {"dpad_up": (0, -1), "dpad_down": (0, 1), "dpad_left": (-1, 0),
                        "dpad_right": (1, 0), "share": (0, -1), "options": (0, -1),
                        "mic": (0, 1)}
LONGE_DO_FURO_PX = 40.0
FAMILIAS_COM_GESTO = ("teste", "acionador", "vivo", "mapa")


def _paginas_com_o_desenho() -> list[str]:
    return sorted(p.name for p in PAGINAS.glob("*.html")
                  if 'data-entrada="ps"' in p.read_text(encoding="utf-8"))


MEDIDOR = r"""
(function(){
  const FORMAS = 'path,rect,circle,ellipse,polygon,polyline,line,text';
  const REALCE = ['rgb(255, 121, 198)', 'rgb(189, 147, 249)', 'rgb(139, 233, 253)'];
  const PECAS = %(pecas)s;
  const LARGURA = %(largura)d;
  const P = {};
  function tinta(c){ return !!c && c !== 'none' && c !== 'transparent'
                            && !/rgba\([^)]*,\s*0\)$/.test(c); }
  function visivel(f){
    const cs = getComputedStyle(f);
    if (cs.display === 'none' || cs.visibility === 'hidden') return false;
    for (let a = f; a && a.nodeType === 1 && a.tagName !== 'svg'; a = a.parentElement)
      if (parseFloat(getComputedStyle(a).opacity) === 0) return false;
    return tinta(cs.fill) || (tinta(cs.stroke) && parseFloat(cs.strokeWidth) > 0);
  }
  function abrir(el){
    const janela = el.closest('.tela-nova');
    if (janela && getComputedStyle(janela).display === 'none')
      janela.style.setProperty('display', 'block', 'important');
  }
  function avista(el){
    for (let a = el; a && a.nodeType === 1; a = a.parentElement) {
      const cs = getComputedStyle(a);
      if (cs.display === 'none' || cs.visibility === 'hidden') return false;
    }
    return true;
  }
  function familia(svg){
    if (svg.closest('#testar-controle')) return 'teste';
    if (svg.closest('#acionador')) return 'acionador';
    if (svg.classList.contains('cv-ds')) return 'vivo';
    if (svg.closest('.mapa') && document.querySelector('.mapa .item-ps')) return 'mapa';
    return 'parado';
  }
  function desenhos(){
    return [...document.querySelectorAll('svg')]
      .filter(s => s.querySelector('g[data-entrada="ps"]') && !s.closest('template'))
      .map(s => ({svg: s, pref: s.querySelector('g[data-entrada="ps"]').id.slice(0, -2),
                  familia: familia(s)}));
  }
  function caixa(els, svg){
    let x1 = 1e9, y1 = 1e9, x2 = -1e9, y2 = -1e9, n = 0;
    for (const e of els) {
      const r = e.getBoundingClientRect();
      if (!r.width && !r.height) continue;
      n++; x1 = Math.min(x1, r.left); y1 = Math.min(y1, r.top);
      x2 = Math.max(x2, r.right); y2 = Math.max(y2, r.bottom);
    }
    if (!n) return null;
    const vb = svg.viewBox.baseVal;
    const u = new DOMPoint((x1 + x2) / 2, (y1 + y2) / 2)
      .matrixTransform(svg.getScreenCTM().inverse());
    return [(u.x - vb.x) * LARGURA / vb.width, (u.y - vb.y) * LARGURA / vb.width];
  }
  function alvos(svg, g, p){
    return [...g.querySelectorAll('.sem-tinta'),
            ...svg.querySelectorAll('.alvo.a-' + p + ' *')].filter(f => f.matches(FORMAS));
  }
  function acesa(e, p){
    const motivos = [];
    for (const x of [e, ...e.querySelectorAll('*')]) {
      if (x.matches(FORMAS) && x.classList.contains('sem-tinta')) continue;
      const cs = getComputedStyle(x);
      const formas = x.matches(FORMAS) ? [x] : [...x.querySelectorAll(FORMAS)];
      const vistas = formas.filter(f => !f.classList.contains('sem-tinta') && visivel(f));
      if (cs.filter && cs.filter.includes('drop-shadow') && vistas.length && p !== 'lightbar')
        motivos.push('brilho em ' + (x.id || x.tagName));
      if (x.matches(FORMAS) && vistas.length
          && (REALCE.includes(cs.fill) || REALCE.includes(cs.stroke)))
        motivos.push('realce ' + cs.fill + ' em ' + (x.id || x.getAttribute('class') || x.tagName));
    }
    return motivos;
  }
  function assinatura(e){
    let s = '';
    for (const x of [e, ...e.querySelectorAll('*')]) {
      const cs = getComputedStyle(x);
      s += [cs.fill, cs.stroke, cs.filter, cs.color, cs.opacity, cs.display].join('|') + ';';
    }
    let h = 0;
    for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0;
    return h;
  }
  P.medir = function(comCentro){
    return desenhos().map((d, i) => {
      const svg = d.svg, k = svg.getBoundingClientRect();
      const linha = {n: i, pref: d.pref, familia: d.familia, largura: k.width,
                     a_vista: avista(svg), px: svg.getScreenCTM().a * svg.viewBox.baseVal.width
                                               / LARGURA, pecas: {}};
      for (const p of PECAS) {
        const g = svg.querySelector('#' + CSS.escape(d.pref + p));
        const gl = svg.querySelector('#' + CSS.escape(d.pref + 'glifo-' + p));
        if (!g) { linha.pecas[p] = null; continue; }
        const a = alvos(svg, g, p);
        linha.pecas[p] = {acesa: [...acesa(g, p), ...(gl ? acesa(gl, p) : [])],
                          alvo_pintado: a.filter(visivel).map(f => (f.id
                            || f.getAttribute('class')) + ' ' + getComputedStyle(f).fill),
                          assinatura: [assinatura(g), gl ? assinatura(gl) : 0]};
      }
      if (!comCentro || !linha.a_vista) return linha;
      const estilo = svg.getAttribute('style');
      for (const [k, v] of [['width', LARGURA + 'px'], ['height', 'auto'], ['max-width', 'none'],
                           ['flex', 'none']])
        svg.style.setProperty(k, v, 'important');
      for (const p of PECAS) {
        const g = svg.querySelector('#' + CSS.escape(d.pref + p));
        const gl = svg.querySelector('#' + CSS.escape(d.pref + 'glifo-' + p));
        if (!g) continue;
        const m = linha.pecas[p];
        const furo = [...g.querySelectorAll(FORMAS)]
          .filter(f => !f.classList.contains('sem-tinta') && visivel(f));
        const glifo = gl ? [...gl.querySelectorAll(FORMAS)].filter(visivel) : [];
        m.tem_glifo = !!gl;
        m.furo_e_o_alvo = !furo.length;
        m.furo = caixa(furo.length ? furo : alvos(svg, g, p), svg);
        m.glifo = glifo.length ? caixa(glifo, svg) : null;
      }
      if (estilo === null) svg.removeAttribute('style'); else svg.setAttribute('style', estilo);
      return linha;
    });
  };
  P.estilo = function(campo, css){
    document.querySelectorAll('style[data-campo="' + campo + '"]')
      .forEach(s => s.textContent = css);
  };
  P.vivo = function(html){
    const velho = document.querySelector('#mod-janela .cv-lugar');
    const t = document.createElement('div');
    t.innerHTML = html;
    const novo = t.querySelector('.cv-lugar');
    const ds = velho && velho.querySelector('svg.cv-ds');
    if (ds) novo.appendChild(ds);
    if (velho) velho.replaceWith(novo);
    else document.getElementById('mod-janela').appendChild(novo);
  };
  P.estado = function(peca, palavra, liga){
    document.querySelectorAll('.mapa .item-' + peca).forEach(b => {
      const ps = (b.getAttribute('data-estado') || '').split(' ').filter(w => w && w !== palavra);
      if (liga) ps.push(palavra);
      b.setAttribute('data-estado', ps.join(' '));
    });
  };
  P.preparar = function(repouso){
    const s = document.createElement('style');
    s.textContent = '*,*::before,*::after{transition:none !important;animation:none !important}';
    document.head.appendChild(s);
    for (const [campo, css] of Object.entries(repouso.estilos)) P.estilo(campo, css);
    if (document.getElementById('cv-molde') && document.getElementById('mod-janela'))
      P.vivo(repouso.vivo);
    document.querySelectorAll('.mapa [class*="item-"][data-estado]').forEach(b => {
      b.setAttribute('data-estado', (b.getAttribute('data-estado') || '').split(' ')
        .filter(w => w && w !== 'on' && w !== 'pisca').join(' '));
    });
    return 'ok';
  };
  P.abrir = function(){ desenhos().forEach(d => abrir(d.svg)); return 'ok'; };
  P.passo = function(gesto){
    const r = JSON.stringify(P.medir(false));
    if (gesto) P[gesto.f](...gesto.a);
    return r;
  };
  window.__pecas = P;
  return 'ok';
})()
"""


def _gestos() -> tuple[dict[str, Any], dict[str, list[dict[str, Any]]]]:
    """O repouso de cada gesto e, por família, as peças que cada gesto acende: o CSS que o
    gerador da 08 escreve no teste e no acionador, o lugar do controle vivo que o pacote da 07
    escreve, e o `data-estado` que o pacote do Mapa escreve na linha do botão."""
    from hefesto_dualsense4unix.core.curva_do_analogico import BOTOES_DO_TESTE
    from hefesto_dualsense4unix.interface import controle_vivo as cv
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08

    def rascunho(botao: str) -> Any:
        return a08._Rascunho(alvo="aa:bb:cc:00:00:a1", chave="a1", nome="Acionador",
                             controle="aabbcc000001", teclas=[[30, "Tecla 1", botao]])

    def css(campo: str, texto: str) -> dict[str, Any]:
        return {"f": "estilo", "a": [campo, texto]}

    vazio = {"teste-brilho": a08.css_dos_vistos(frozenset()),
             "acionador-brilho": a08.css_do_brilho(None)}
    familias: dict[str, list[dict[str, Any]]] = {f: [] for f in FAMILIAS_COM_GESTO}
    for botao in BOTOES_DO_TESTE:
        familias["teste"].append({
            "nome": f"teste {botao}", "pecas": [a08.PECA_DO_BOTAO_DO_TESTE.get(botao, botao)],
            "acende": css("teste-brilho", a08.css_dos_vistos(frozenset({botao}))),
            "apaga": css("teste-brilho", vazio["teste-brilho"])})
    botoes = dict.fromkeys([(p, motor) for p, motor, _ in a08._botoes_do_desenho()]
                           + [("ps", "ps")])
    for peca, motor in botoes:
        familias["acionador"].append({
            "nome": f"acionador {motor}", "pecas": [peca],
            "acende": css("acionador-brilho", a08.css_do_brilho(rascunho(motor))),
            "apaga": css("acionador-brilho", vazio["acionador-brilho"])})
    repouso_vivo = cv.lugar_html(cv.Vivo())
    for canal, pecas in cv.PECAS_DO_CANAL.items():
        nossas = [p for p in pecas if p in PECAS]
        if nossas:
            aceso = cv.lugar_html(cv.Vivo(acesos=frozenset({canal})))
            familias["vivo"].append({"nome": f"vivo {canal}", "pecas": nossas,
                                     "acende": {"f": "vivo", "a": [aceso]},
                                     "apaga": {"f": "vivo", "a": [repouso_vivo]}})
    for peca in PECAS:
        for palavra in ("on", "pisca"):
            familias["mapa"].append({"nome": f"mapa {peca} {palavra}", "pecas": [peca],
                                     "item": peca,
                                     "acende": {"f": "estado", "a": [peca, palavra, True]},
                                     "apaga": {"f": "estado", "a": [peca, palavra, False]}})
    return {"estilos": vazio, "vivo": repouso_vivo}, familias


def _na_pagina(pagina: str, passos: list[str]) -> list[str]:
    """Os passos, um por vez, na página publicada num WebKit fora da tela."""
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica: o WebKit não abre")
    respostas: list[str] = []
    view = WebKit2.WebView()
    janela = Gtk.OffscreenWindow()
    janela.set_default_size(1400, 1000)
    janela.add(view)
    janela.show_all()
    fila = list(passos)

    def seguinte() -> bool:
        if not fila:
            Gtk.main_quit()
            return False

        def respondeu(v: Any, res: Any, _u: Any = None) -> None:
            try:
                respostas.append(v.evaluate_javascript_finish(res).to_string())
            except Exception as erro:
                respostas.append(f"ERRO {erro}")
            GLib.timeout_add(40, seguinte)

        view.evaluate_javascript(fila.pop(0), -1, None, None, None, respondeu, None)
        return False

    def carregou(_v: Any, evento: Any) -> None:
        if evento == WebKit2.LoadEvent.FINISHED:
            GLib.timeout_add(300, seguinte)

    view.connect("load-changed", carregou)
    view.load_uri((PAGINAS / pagina).as_uri())
    guarda = GLib.timeout_add(120000, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        GLib.source_remove(guarda)
        janela.destroy()
        gc.collect()
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
    assert len(respostas) == len(passos), f"o WebKit parou no meio de {pagina}: {respostas[-1:]}"
    erros = [r for r in respostas if r.startswith("ERRO")]
    assert not erros, f"{pagina}: {erros[0]}"
    return respostas


def medir_as_paginas() -> dict[str, dict[str, Any]]:
    """Por página: o repouso com o centro, e cada gesto aceso e apagado."""
    repouso, familias = _gestos()
    medido: dict[str, dict[str, Any]] = {}
    for pagina in _paginas_com_o_desenho():
        texto = (PAGINAS / pagina).read_text(encoding="utf-8")
        presentes = [f for f in FAMILIAS_COM_GESTO
                     if {"teste": 'id="testar-controle"', "acionador": 'id="acionador"',
                         "vivo": 'id="cv-molde"', "mapa": 'class="b2 item-ps'}[f] in texto]
        gestos = [g for f in presentes for g in familias[f]
                  if "item" not in g or f'item-{g["item"]}' in texto]
        abrir = [MEDIDOR % {"pecas": json.dumps(PECAS), "largura": LARGURA_NATURAL},
                 f"__pecas.preparar({json.dumps(repouso)})", "__pecas.abrir()",
                 "JSON.stringify(__pecas.medir(true))"]
        roteiro = [f"__pecas.passo({json.dumps(g['acende'])})" for g in gestos[:1]]
        for i, atual in enumerate(gestos):
            seguinte = gestos[i + 1]["acende"] if i + 1 < len(gestos) else None
            roteiro.append(f"__pecas.passo({json.dumps(atual['apaga'])})")
            roteiro.append(f"__pecas.passo({json.dumps(seguinte)})")
        respostas = _na_pagina(pagina, abrir + roteiro)
        apos = [json.loads(r) for r in respostas[len(abrir) + 1:]]
        medido[pagina] = {
            "repouso": json.loads(respostas[3]), "familias": presentes,
            "gestos": [{**g, "aceso": apos[2 * i], "apagado": apos[2 * i + 1]}
                       for i, g in enumerate(gestos)]}
    return medido


@pytest.fixture(scope="module")
def medidas() -> dict[str, dict[str, Any]]:
    return medir_as_paginas()


def _rotulo(pagina: str, d: dict[str, Any]) -> str:
    return f"{pagina} [{d['pref'] or 'sem prefixo'}, {d['familia']}]"


def _a_vista(medida: list[dict[str, Any]], familia: str | None = None) -> list[dict[str, Any]]:
    """Os desenhos que a página mostra (o do controle desligado some com ele), da família."""
    return [d for d in medida if d["a_vista"] and familia in (None, d["familia"])]


def test_toda_pagina_que_desenha_o_controle_entra_com_todas_as_pecas(
        medidas: dict[str, dict[str, Any]]) -> None:
    assert len(medidas) >= 7, f"as páginas com o controle sumiram da régua: {sorted(medidas)}"
    faltas = []
    for pagina, m in medidas.items():
        assert _a_vista(m["repouso"]), f"{pagina} tem o desenho no texto e nenhum à vista"
        for d in _a_vista(m["repouso"]):
            assert d["largura"] > 0, f"{_rotulo(pagina, d)} não se desenhou"
            faltas += [f"{_rotulo(pagina, d)}: {p}" for p, v in d["pecas"].items() if v is None]
    assert not faltas, "peças que o desenho não tem:\n" + "\n".join(faltas)


def test_cada_familia_com_gesto_acende_alguma_peca(medidas: dict[str, dict[str, Any]]) -> None:
    vistas = {f for m in medidas.values() for f in m["familias"]}
    assert vistas == set(FAMILIAS_COM_GESTO), (
        f"um gesto de acender ficou sem página: {sorted(set(FAMILIAS_COM_GESTO) - vistas)}")
    for pagina, m in medidas.items():
        desenhadas = {d["familia"] for d in _a_vista(m["repouso"])}
        assert set(m["familias"]) <= desenhadas, (
            f"{pagina}: o gesto de {sorted(set(m['familias']) - desenhadas)} não achou o desenho")


def test_em_repouso_nenhuma_peca_acesa(medidas: dict[str, dict[str, Any]]) -> None:
    acesas = []
    for pagina, m in medidas.items():
        for d in _a_vista(m["repouso"]):
            for p, v in d["pecas"].items():
                if v and (v["acesa"] or v["alvo_pintado"]):
                    acesas.append(f"{_rotulo(pagina, d)} {p}: {v['acesa'] + v['alvo_pintado']}")
    assert not acesas, "peças acesas sem ninguém apertar:\n" + "\n".join(acesas)


def _fora_do_lugar(p: str, dx: float, dy: float) -> str:
    """Vazio quando o glifo está no lugar: no centro do furo, ou, no que mora ao lado de
    propósito, do lado declarado, alinhado no outro eixo e perto do furo."""
    lado = AO_LADO_DE_PROPOSITO.get(p)
    if lado is None:
        return "" if max(abs(dx), abs(dy)) <= TOLERANCIA_PX else "fora do centro"
    ao_longo = dx * lado[0] + dy * lado[1]
    de_banda = abs(dx * lado[1]) + abs(dy * lado[0])
    if not TOLERANCIA_PX < ao_longo <= LONGE_DO_FURO_PX:
        return f"fora do lado {lado} declarado"
    return "" if de_banda <= TOLERANCIA_PX else "desalinhado do furo"


def test_cada_simbolo_no_lugar_do_furo(medidas: dict[str, dict[str, Any]]) -> None:
    tortos, medidos = [], 0
    for pagina, m in medidas.items():
        for d in _a_vista(m["repouso"]):
            for p, v in d["pecas"].items():
                if v and v["tem_glifo"] and not (v["glifo"] and v["furo"]):
                    tortos.append(f"{_rotulo(pagina, d)} {p}: o glifo não se desenha")
                if not v or not v["glifo"] or not v["furo"]:
                    continue
                medidos += 1
                dx, dy = (v["glifo"][i] - v["furo"][i] for i in (0, 1))
                defeito = _fora_do_lugar(p, dx, dy)
                if defeito:
                    tortos.append(f"{_rotulo(pagina, d)} {p}: {defeito}, o glifo a {dx:+.1f}, "
                                  f"{dy:+.1f} px do {'alvo' if v['furo_e_o_alvo'] else 'furo'}")
    assert medidos >= 150, f"só {medidos} glifos medidos: a régua mede pouco"
    assert not tortos, (f"glifos fora do lugar (tolerância {TOLERANCIA_PX:g} px no desenho de "
                        f"{LARGURA_NATURAL} px):\n" + "\n".join(tortos))


def test_acender_acende_o_que_se_ve_e_nunca_o_alvo(medidas: dict[str, dict[str, Any]]) -> None:
    defeitos, gestos = [], 0
    for pagina, m in medidas.items():
        for g in m["gestos"]:
            for d in _a_vista(g["aceso"], g["nome"].split()[0]):
                gestos += 1
                rotulo = f"{_rotulo(pagina, d)} no gesto «{g['nome']}»"
                for p, v in d["pecas"].items():
                    if not v:
                        continue
                    if v["alvo_pintado"]:
                        defeitos.append(f"{rotulo}: o alvo do clique de {p} se pinta "
                                        f"{v['alvo_pintado']}")
                    if p in g["pecas"] and not v["acesa"]:
                        defeitos.append(f"{rotulo}: {p} não acende nada que se vê")
                    if p not in g["pecas"] and v["acesa"]:
                        defeitos.append(f"{rotulo}: {p} acende junto ({v['acesa']})")
    assert gestos >= 50, f"só {gestos} gestos medidos: a régua mede pouco"
    assert not defeitos, "\n".join(defeitos)


def test_apagar_volta_ao_repouso(medidas: dict[str, dict[str, Any]]) -> None:
    sobras = []
    for pagina, m in medidas.items():
        base = {d["n"]: d for d in m["repouso"]}
        for g in m["gestos"]:
            for d in _a_vista(g["apagado"], g["nome"].split()[0]):
                for p, v in d["pecas"].items():
                    if v and v["assinatura"] != base[d["n"]]["pecas"][p]["assinatura"]:
                        sobras.append(f"{_rotulo(pagina, d)} {p} depois de «{g['nome']}»")
    assert not sobras, "peças que não voltaram ao repouso ao apagar:\n" + "\n".join(sobras)
