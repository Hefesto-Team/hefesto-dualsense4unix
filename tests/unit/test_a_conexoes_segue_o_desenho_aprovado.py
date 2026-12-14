from __future__ import annotations

import itertools
import json
import re

import pytest

from hefesto_dualsense4unix.interface import onde
from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08
from tests.unit.apoio_a_conexoes_cabe_na_tela import _no_webkit

PAGINA = onde.PUBLICADO / "08-conexoes.html"
VISTA = (1212, 809)

PASSAR = r"""(function(x, y, alvo){
  var velho = window.__sob || null;
  var novo = alvo || document.elementFromPoint(x, y);
  var o = {bubbles: true, cancelable: true, clientX: x, clientY: y, view: window};
  if(velho && velho !== novo && document.contains(velho))
    velho.dispatchEvent(new MouseEvent('mouseout', Object.assign({}, o, {relatedTarget: novo})));
  if(novo && velho !== novo)
    novo.dispatchEvent(new MouseEvent('mouseover', Object.assign({}, o, {relatedTarget: velho})));
  window.__sob = novo;
  return novo;
})"""

ESTADO = r"""(function(){
  var p = document.querySelector('.radio .pistas'), base = p.getBoundingClientRect();
  var formas = Array.prototype.map.call(p.querySelectorAll('svg.ar-liga polygon'), function(f){
    return f.getAttribute('points').split(' ').map(function(xy){ return xy.split(',').map(Number); });
  });
  return JSON.stringify({foco: p.hasAttribute('data-foco'), formas: formas,
    baloes: p.querySelectorAll('.ar-balao').length, w: base.width, h: base.height});
})()"""

ABRIR = "(function(){ document.getElementById('cx8-3').checked = true; return 'aberta'; })()"
GESTAO = "(function(){ document.getElementById('cx8-2').checked = true; return 'aberta'; })()"

COM_DONO = ("Array.prototype.filter.call(document.querySelectorAll('.radio .ar-linha[data-tira]'),"
            " function(x){ return x.getBoundingClientRect().width > 0"
            " && Object.keys(JSON.parse(x.dataset.tira)).some(function(k){"
            " return document.querySelector('.radio .ar-linha[data-id=\"' + k + '\"]'); }); })")

POUSAR = ("(function(){"
          f" var l = {COM_DONO}[0];"
          " var b = l.getBoundingClientRect();"
          f" ({PASSAR})(b.left + b.width / 2, b.top + b.height / 2, null);"
          f" return {ESTADO}; }})()")

REPINTAR = ("(function(){ var p = document.querySelector('.radio .pistas');"
            " p.innerHTML = p.innerHTML.replace(/<svg class=\"ar-liga\"[\\s\\S]*?<\\/svg>/g, '')"
            ".replace(/<span class=\"ar-balao\"[^>]*>[^<]*<\\/span>/g, '');"
            " window.__sob = null; return 'repintou'; })()")

NO_VAO = ("(function(){"
          f" var ls = {COM_DONO};"
          " var a = ls[0].getBoundingClientRect();"
          f" ({PASSAR})(a.left + a.width / 2, a.top + a.height / 2, null);"
          " var b = ls.filter(function(x){ return x.getBoundingClientRect().top > a.bottom + 1; })[0]"
          ".getBoundingClientRect();"
          f" ({PASSAR})(a.left + a.width / 2, (a.bottom + b.top) / 2, null);"
          f" return {ESTADO}; }})()")

DIAGNOSTICO = r"""(function(){
  return JSON.stringify(Array.prototype.map.call(
    document.querySelectorAll('.gc-item:not(.off) .gc-diag'), function(b){
      var palavra = b.querySelector('span');
      return {texto: palavra && getComputedStyle(palavra).display !== 'none' ? palavra.textContent.trim() : '',
              cabe: b.clientWidth > 0 && b.scrollWidth <= b.clientWidth};
    }));
})()"""


SEM_MOUSE = (f"(function(){{ {ABRIR}; ({PASSAR})(2, 2, document.body);"
             r""" var fora = document.querySelector('.radio .ar-do.outros');
  var palavras = [], it = document.createTreeWalker(fora, NodeFilter.SHOW_TEXT);
  while(it.nextNode()){
    var n = it.currentNode, pai = n.parentElement, b = pai.getBoundingClientRect();
    if(n.textContent.trim() && b.width > 0 && b.height > 0 && !pai.closest('.descobrir'))
      palavras.push(n.textContent.trim());
  }
  var vistos = function(sel){ return Array.prototype.filter.call(document.querySelectorAll(sel),
    function(e){ var r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; }).length; };
  return JSON.stringify({palavras: palavras, detalhes: vistos('.radio .onda-detalhe'),
    baloes: vistos('.radio .pistas .ar-balao'),
    fontes: fora.querySelectorAll('.ar-linha .onda[data-fonte]').length,
    vista: fora.getBoundingClientRect().height}); })()""")

SOB_A_FONTE = r"""(function(){
  var f = document.querySelector('.radio .ar-do.outros .onda[data-fonte]');
  f.click();
  return JSON.stringify(Array.prototype.filter.call(document.querySelectorAll('.radio .onda-detalhe'),
    function(e){ var r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; })
    .map(function(e){ return e.closest('.onda').dataset.fonte === f.dataset.fonte; }));
})()"""

SALA = r"""(function(){
  return JSON.stringify(Array.prototype.map.call(document.querySelectorAll('.radio .sala > .lugar'),
    function(l){ var r = l.getBoundingClientRect();
      return {aberto: l.classList.contains('aberto'), topo: r.top, fundo: r.bottom, esq: r.left,
              grupo: !!document.querySelector('.radio .ar-grupo[data-grupo="' + l.dataset.id + '"]')
                && document.querySelector('.radio .ar-grupo[data-grupo="' + l.dataset.id + '"]')
                   .getBoundingClientRect().height > 0}; }));
})()"""

SETA = ("(function(){ var s = document.querySelectorAll('.radio .sala > .lugar .abre-lugar');"
        f" s[0].click(); var um = {SALA}; s[0].click(); return JSON.stringify([JSON.parse(um),"
        f" JSON.parse({SALA})]); }})()")

SECOES = r"""(function(){
  return JSON.stringify(['cx8-2', 'cx8-3'].map(function(id){
    var i = document.getElementById(id), c = i.closest('.quadro').querySelector(':scope > .quadro-corpo');
    return {tipo: i.type, aberta: i.checked, altura: c.getBoundingClientRect().height};
  }));
})()"""

SETAS = ("(function(){ var passos = [];"
         " ['cx8-2', 'cx8-3'].forEach(function(id){"
         " var seta = document.querySelector('label.quadro-titulo[for=\"' + id + '\"]');"
         f" seta.click(); passos.push(JSON.parse({SECOES}));"
         f" seta.click(); passos.push(JSON.parse({SECOES})); }});"
         " return JSON.stringify(passos); })()")

TODA_LINHA_QUE_TOMA_CANAL = ("(function(){ var lidas = [];"
                             " Array.prototype.forEach.call("
                             "document.querySelectorAll('.radio .ar-linha[data-tira]'), function(l){"
                             " l.scrollIntoView({block: 'center'}); var b = l.getBoundingClientRect();"
                             " if(!(b.width > 0)) return;"
                             f" ({PASSAR})(b.left + b.width / 2, b.top + b.height / 2, null);"
                             " var p = document.querySelector('.radio .pistas'), tira = JSON.parse(l.dataset.tira);"
                             " var donos = Object.keys(tira).filter(function(d){"
                             " return l.querySelector('.ar-faixa i.p[data-dono=\"' + d + '\"]'); });"
                             " var vistos = donos.filter(function(d){"
                             " return Array.prototype.some.call(document.querySelectorAll("
                             "'.radio .ar-linha[data-id=\"' + d + '\"], .radio .onda[data-fonte=\"' + d + '\"]'),"
                             " function(x){ var r = x.getBoundingClientRect(); return r.width > 0 && r.height > 0; }); });"
                             " lidas.push({id: l.dataset.id, falas: donos.map(function(d){ return tira[d]; }),"
                             " baloes: Array.prototype.map.call(p.querySelectorAll('.ar-balao'),"
                             " function(x){ return x.textContent; }),"
                             " formas: p.querySelectorAll('svg.ar-liga polygon').length, donos_a_vista: vistos.length,"
                             " canais: donos.reduce(function(n, d){"
                             " return n + l.querySelectorAll('.ar-faixa i.p[data-dono=\"' + d + '\"]').length; }, 0),"
                             " sombreados: l.querySelectorAll('.ar-faixa i.tirado').length}); });"
                             f" ({PASSAR})(2, 2, document.body); return JSON.stringify(lidas); }})()")

ROLA = r"""(function(){
  ['cx8-2', 'cx8-3'].forEach(function(id){ document.getElementById(id).checked = true; });
  var m = document.querySelector('.miolo');
  return JSON.stringify({pede: m.scrollHeight, tem: m.clientHeight,
    linhas: document.querySelectorAll('.radio .sala > .lugar .linha').length});
})()"""


def _um_adaptador_com(controles: int) -> str:
    cena = {"lugares": [{"id": "L1", "nome": "A"}],
            "aparelhos": [{"id": f"c{i}", "tipo": "controle", "lugar": "L1", "nome": "",
                           "rotulo": "DualSense", "cor": "", "mic": False, "ponte": None,
                           "alem": False, "esperando": False, "fixo": False, "luz": True,
                           "hz_mov": 500.0, "sinal": -40} for i in range(controles)],
            "evitados": [], "canais_medidos": {}, "vizinhos": [], "wifi": [], "portas": [],
            "procurando": a08.PROCURAR_DESLIGADO}
    campos = a08.campos_da_secao(cena)
    return ("(function(c){ Object.keys(c).forEach(function(k){"
            " document.querySelector('[data-campo=\"' + k + '\"][data-hef-alvo=\"html\"]').innerHTML"
            f" = c[k]; }}); return {ROLA}; }})("
            + json.dumps({k: campos[k] for k in ("radio-sala", "espectro-canais")}) + ")")


@pytest.fixture(scope="module")
def lido() -> list:
    if not PAGINA.exists():
        pytest.skip("a 08 não foi gerada")
    respostas = _no_webkit(PAGINA, VISTA, [SECOES, ABRIR, POUSAR, ESTADO, REPINTAR, ESTADO, NO_VAO,
                                         GESTAO, DIAGNOSTICO, SEM_MOUSE, SOB_A_FONTE, SALA, SETA,
                                         SETAS, TODA_LINHA_QUE_TOMA_CANAL,
                                         *[_um_adaptador_com(n) for n in range(5)]])
    return [json.loads(r) if isinstance(r, str) and r.startswith(("{", "[")) else r
            for r in [*respostas[1:], respostas[0]]]


def test_os_culpados_voltam_depois_que_o_servico_repinta_as_faixas(lido):
    antes, depois = lido[2], lido[4]
    assert antes["baloes"] and antes["formas"]
    assert depois["baloes"] == antes["baloes"]
    assert len(depois["formas"]) == len(antes["formas"])


def test_o_vao_entre_duas_linhas_nao_apaga_o_realce(lido):
    assert lido[5]["foco"] and lido[5]["baloes"]


def test_o_trapezio_sai_de_quem_se_ve_e_nunca_do_canto(lido):
    estado = lido[1]
    assert estado["formas"]
    for forma in estado["formas"]:
        (x0, y0), (x1, _y1) = forma[0], forma[1]
        assert x1 > x0
        assert 0 <= x0 <= estado["w"] and 0 <= y0 <= estado["h"], forma


def test_o_diagnostico_mostra_a_palavra_e_cabe_no_cartao(lido):
    botoes = lido[7]
    assert botoes
    for b in botoes:
        assert b["texto"] == "Diagnóstico" and b["cabe"], b


def test_sem_o_ponteiro_nenhuma_palavra_das_fontes_de_fora_aparece(lido):
    sem = lido[8]
    assert sem["fontes"] and sem["vista"] > 0, sem
    assert sem["palavras"] == [] and sem["detalhes"] == 0 and sem["baloes"] == 0, sem


def test_sob_o_ponteiro_aparece_so_o_detalhe_da_fonte_apontada(lido):
    assert lido[9] == [True]


def test_os_adaptadores_nascem_abertos_um_sobre_o_outro(lido):
    sala = lido[10]
    assert len(sala) > 1
    assert all(c["aberto"] and c["grupo"] for c in sala), sala
    for cima, baixo in itertools.pairwise(sala):
        assert baixo["topo"] >= cima["fundo"] and baixo["esq"] == cima["esq"], sala


def test_a_seta_fecha_e_reabre_so_a_propria_caixa(lido):
    fechou, reabriu = lido[11]
    assert [c["aberto"] for c in fechou] == [False] + [True] * (len(fechou) - 1)
    assert all(c["aberto"] for c in reabriu)


def test_as_duas_secoes_nascem_abertas(lido):
    nasceu = lido[-1]
    assert [s["tipo"] for s in nasceu] == ["checkbox", "checkbox"], nasceu
    assert all(s["aberta"] and s["altura"] > 0 for s in nasceu), nasceu


def test_cada_seta_fecha_e_reabre_so_a_propria_secao(lido):
    gestao_fechou, gestao_abriu, radio_fechou, radio_abriu = lido[12]
    assert [s["aberta"] for s in gestao_fechou] == [False, True], gestao_fechou
    assert [s["aberta"] for s in radio_fechou] == [True, False], radio_fechou
    for aberta in (gestao_abriu, radio_abriu):
        assert all(s["aberta"] and s["altura"] > 0 for s in aberta), aberta


def test_toda_linha_do_mapa_que_toma_canal_mostra_a_etiqueta_e_a_faixa_sombreada(lido):
    linhas = lido[13]
    assert linhas and any(ln["donos_a_vista"] for ln in linhas), linhas
    for ln in linhas:
        assert ln["falas"] and sorted(ln["baloes"]) == sorted(ln["falas"]), ln
        assert all(re.fullmatch(r".+ tira \d+ canais?", f) for f in ln["baloes"]), ln
        assert ln["sombreados"] == ln["canais"] > 0, ln
        assert ln["formas"] == ln["donos_a_vista"], ln


def test_um_adaptador_com_ate_quatro_controles_cabe_sem_rolar_com_as_duas_secoes_abertas(lido):
    medidas = lido[14:19]
    assert [m["linhas"] for m in medidas] == [0, 1, 2, 3, 4], medidas
    assert all(m["pede"] <= m["tem"] for m in medidas), medidas
