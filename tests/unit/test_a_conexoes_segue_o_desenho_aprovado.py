from __future__ import annotations

import json

import pytest

from hefesto_dualsense4unix.interface import onde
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

POUSAR = ("(function(){"
          " var l = Array.prototype.filter.call(document.querySelectorAll('.radio .ar-linha[data-tira]'),"
          " function(x){ return x.getBoundingClientRect().width > 0; })[0];"
          " var b = l.getBoundingClientRect();"
          f" ({PASSAR})(b.left + b.width / 2, b.top + b.height / 2, null);"
          f" return {ESTADO}; }})()")

REPINTAR = ("(function(){ var p = document.querySelector('.radio .pistas');"
            " p.innerHTML = p.innerHTML.replace(/<svg class=\"ar-liga\"[\\s\\S]*?<\\/svg>/g, '')"
            ".replace(/<span class=\"ar-balao\"[^>]*>[^<]*<\\/span>/g, '');"
            " window.__sob = null; return 'repintou'; })()")

NO_VAO = ("(function(){ var ls = Array.prototype.filter.call("
          "document.querySelectorAll('.radio .ar-linha[data-tira]'),"
          " function(x){ return x.getBoundingClientRect().width > 0; });"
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


@pytest.fixture(scope="module")
def lido() -> list:
    if not PAGINA.exists():
        pytest.skip("a 08 não foi gerada")
    respostas = _no_webkit(PAGINA, VISTA, [ABRIR, POUSAR, ESTADO, REPINTAR, ESTADO, NO_VAO, GESTAO,
                                         DIAGNOSTICO])
    return [json.loads(r) if isinstance(r, str) and r.startswith(("{", "[")) else r
            for r in respostas]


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
