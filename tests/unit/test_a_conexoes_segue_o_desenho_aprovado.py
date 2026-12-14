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
      var icone = b.querySelector('svg'), r = icone && icone.getBoundingClientRect();
      return {texto: palavra && getComputedStyle(palavra).display !== 'none' ? palavra.textContent.trim() : '',
              nome: b.getAttribute('aria-label'), dica: b.getAttribute('data-dica'),
              icone: !!r && r.width > 0 && r.height > 0,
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


def test_o_diagnostico_na_faixa_e_so_o_icone_com_o_nome_na_dica_e_cabe_no_cartao(lido):
    botoes = lido[7]
    assert botoes
    for b in botoes:
        assert b["texto"] == "" and b["icone"] and b["cabe"], b
        assert b["nome"] == "Diagnóstico" and b["dica"], b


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


ACERVO = (
    (("controle", "Cosmic Red", "#ae335a"), ("fone",), ("controle", "Starlight Blue", "#7eb8d4"),
     ("caixa",)),
    (("controle", "Galactic Purple", "#74588e"), ("controle", "White", "#e4e0d8"), ("fone",),
     ("controle", "Nova Pink", "#e35b8c")),
    (("controle", "Sterling Silver", "#b9bcc3"), ("controle", "Gray Camouflage", "#8a8f88"),
     ("controle", "Chroma Teal", "#3fb6a8"), ("controle", "Cobalt Blue", "#3f64b0")),
    (("controle", "Midnight Black", "#4a4b55"), ("caixa",), ("controle", "Volcanic Red", "#9e2f3c"),
     ("controle", "Ice Blue", "#a9cfe0")),
    (("controle", "Chroma Indigo", "#4b4f9c"), ("controle", "Chroma Pearl", "#e8e2d6"), ("fone",),
     ("controle", "Cosmic Red", "#ae335a")),
)
ENTRADAS = ("Entrada 4", "Entrada 4.4", "Entrada 4.1.4", "Entrada 9", "Entrada 2.1")
CONTAS = [(adaptadores, aparelhos) for adaptadores in range(1, 6) for aparelhos in range(5)]
JOGADORES_MISTOS = (2, 4, 1)


def cena_com(contas: tuple[int, ...], no_cabo: int | None = None) -> dict:
    from hefesto_dualsense4unix.interface import aba08

    base = aba08.CENA_CRUA_DO_RADIO
    molde = {a["tipo"]: a for a in base["aparelhos"] if a["id"] in ("P1", "S1", "F1")}
    lugares, aparelhos, jogadores = [], [], list(JOGADORES_MISTOS if no_cabo else ())
    for i, quantos in enumerate(contas):
        lid = f"L{i + 1}"
        lugares.append({**base["lugares"][0], "id": lid, "lugar": lid, "entrada": ENTRADAS[i]})
        for j, item in enumerate(ACERVO[i][:quantos]):
            if item[0] != "controle":
                aparelhos.append({**molde[item[0]], "id": f"{item[0]}-{lid}-{j}", "lugar": lid})
                continue
            n = jogadores.pop(0) if jogadores else len(aparelhos) + 1
            aparelhos.append({**molde["controle"], "id": f"P{lid}{j}", "lugar": lid,
                              "rotulo": f"Player {n}", "cor_nome": item[1], "cor": item[2]})
    if no_cabo:
        aparelhos.append({"id": f"cabo-p{no_cabo}", "aparelho": f"cabo-p{no_cabo}",
                          "tipo": "controle", "lugar": "L1", "nome": "", "desligado": True,
                          "rotulo": f"Player {no_cabo}", "usb": True, "jogador": no_cabo,
                          "cor": "#e4e0d8", "cor_nome": "White", "esperando": False, "fixo": True})
    ids = {lug["id"] for lug in lugares}
    return {**base, "lugares": lugares, "aparelhos": aparelhos, "proposta": None, "enlaces": {},
            "evitados": [e for e in base["evitados"] if e["lugar"] in ids],
            "canais_medidos": dict.fromkeys(ids, True)}


EXTERNO = {"name": "Pro Controller", "vid": "057e", "pid": "2009", "driver": "hid-nintendo",
           "bus": "bluetooth", "uniq": "aa:bb:cc:00:00:01", "player_slot": 3}


def a_linha_do_externo() -> str:
    from hefesto_dualsense4unix.interface import mesa_viva
    from hefesto_dualsense4unix.interface.pacotes import Contexto
    from hefesto_dualsense4unix.utils.maquina import MaquinaConfig

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(mesa_viva, "_declaracao_do_disco", lambda: MaquinaConfig.model_validate({}))
        return a08._html_dos_externos(Contexto(state={"connected": True}, mesa=[], conectados=[],
                                               externos=[EXTERNO]))


def os_campos(cena: dict, externo: str) -> dict:
    return {**{k: v for k, v in a08.campos_da_secao(cena).items() if isinstance(v, (str, list))},
            "externos-lista": externo}


APLICAR = r"""(function(campos, cartoes){
  Object.keys(cartoes).forEach(function(pref){
    var alvo = document.querySelector('.gc-item.gc-' + pref),
        molde = document.querySelector('.gc-item.gc-' + cartoes[pref][0]);
    if(!alvo || !molde || alvo.dataset.copiaDe === cartoes[pref][0]) return;
    var c = molde.cloneNode(true);
    c.className = 'gc-item gc-' + pref; c.setAttribute('data-controle', pref);
    c.dataset.copiaDe = cartoes[pref][0];
    c.querySelectorAll('[for]').forEach(function(e){ e.setAttribute('for', 'gc-' + pref); });
    var num = c.querySelector('.gc-num span'); if(num) num.textContent = pref.toUpperCase();
    c.querySelectorAll('[data-colorway]').forEach(function(e){ e.setAttribute('data-colorway', cartoes[pref][1]); });
    alvo.replaceWith(c);
  });
  Object.keys(campos).forEach(function(k){
    document.querySelectorAll('[data-campo="' + k + '"]').forEach(function(e, i){
      var alvo = e.getAttribute('data-hef-alvo'), v = Array.isArray(campos[k]) ? campos[k][i] : campos[k];
      if(v === undefined) return;
      if(alvo === null) e.textContent = v;
      else if(alvo === 'html') e.innerHTML = v;
      else if(alvo === 'atributo') e.setAttribute(e.getAttribute('data-hef-atributo'), v);
      else if(alvo === 'classe'){
        var quando = e.getAttribute('data-hef-quando');
        e.classList.toggle(e.getAttribute('data-hef-classe'), quando === null ? !!v : v === quando);
      }
    });
  });
  return 'ok';
})"""

CARTOES = {"p3": ("p2", "white"), "p4": ("p2", "galactic-purple")}
CARTOES_MISTOS = {"p3": ("p1", "white"), "p1": ("p2", "cosmic-red"), "p4": ("p2", "galactic-purple")}

MEDIR = r"""(function(){
  function uma(){
    var m = document.querySelector('.miolo'), d = document.documentElement, fim = m.getBoundingClientRect().bottom;
    var linhas = Array.prototype.slice.call(document.querySelectorAll('.radio .pistas .ar-linha'));
    return {pede: m.scrollHeight, tem: m.clientHeight, doc_pede: d.scrollHeight, doc_tem: d.clientHeight,
      mapa: linhas.length, mapa_a_vista: linhas.filter(function(l){
        var r = l.getBoundingClientRect(); return r.width > 0 && r.height > 0 && r.bottom <= fim; }).length};
  }
  var g = document.getElementById('cx8-2'), r = document.getElementById('cx8-3');
  g.checked = true; r.checked = true; var duas = uma();
  g.checked = false; var so_radio = uma(); g.checked = true;
  return JSON.stringify({duas: duas, so_radio: so_radio,
    aperto: document.getElementById('rd-secao').getAttribute('data-aperto'),
    outros: document.querySelectorAll('.radio .pistas .ar-do.outros .ar-linha').length,
    lugares: document.querySelectorAll('.radio .sala > .lugar').length,
    externo: Array.prototype.filter.call(document.querySelectorAll('.gc .ext-linha'), function(e){
      return e.getBoundingClientRect().height > 0 && e.textContent.indexOf('o Hefesto só vê') >= 0; }).length,
    linhas: document.querySelectorAll('.radio .sala > .lugar .aparelhos > .linha').length});
})()"""


def medir_a_cena(cena: dict, externo: str, cartoes: dict = CARTOES) -> str:
    return (f"(function(){{ {APLICAR}({json.dumps(os_campos(cena, externo))}, {json.dumps(cartoes)});"
            f" return {MEDIR}; }})()")


@pytest.fixture(scope="module")
def medidas() -> list:
    if not PAGINA.exists():
        pytest.skip("a 08 não foi gerada")
    externo = a_linha_do_externo()
    passos = [medir_a_cena(cena_com((k,) * n), externo) for n, k in CONTAS]
    passos += [medir_a_cena(cena_com(contas, no_cabo=3), externo, CARTOES_MISTOS)
               for contas in ((1, 1, 1), (2, 1, 2), (4, 4, 4, 4, 4))]
    return [json.loads(r) if isinstance(r, str) else r
            for r in _no_webkit(PAGINA, (1212, 810), passos)]


@pytest.mark.parametrize("i", range(len(CONTAS) + 3),
                         ids=[f"{n}x{k}" for n, k in CONTAS] + ["misto-3", "misto-5ap", "misto-5x4"])
def test_a_conta_cabe_sem_rolar_com_as_duas_abertas_e_so_com_o_radio(medidas, i):
    m = medidas[i]
    assert m["outros"] >= 3 and m["externo"] == 1, m
    for vista in (m["duas"], m["so_radio"]):
        assert vista["pede"] <= vista["tem"] and vista["doc_pede"] <= vista["doc_tem"], m
        assert vista["mapa"] == vista["mapa_a_vista"] > 0, m
    if i < len(CONTAS):
        n, k = CONTAS[i]
        assert (m["lugares"], m["linhas"]) == (n, n * k), m


def passar_em_toda_linha(cena: dict, externo: str) -> str:
    return (f"(function(){{ {APLICAR}({json.dumps(os_campos(cena, externo))}, {json.dumps(CARTOES)});"
            " return JSON.stringify({aperto: document.getElementById('rd-secao').dataset.aperto,"
            f" colunas: getComputedStyle(document.querySelector('.radio .ar-do:not(.outros)')).gridTemplateColumns,"
            f" linhas: JSON.parse({TODA_LINHA_QUE_TOMA_CANAL})}}); }})()")


@pytest.fixture(scope="module")
def sob_o_ponteiro() -> list:
    if not PAGINA.exists():
        pytest.skip("a 08 não foi gerada")
    externo = a_linha_do_externo()
    passos = [passar_em_toda_linha(cena_com((k,) * n), externo) for n, k in ((3, 1), (3, 4), (5, 4))]
    return [json.loads(r) if isinstance(r, str) else r for r in _no_webkit(PAGINA, (1212, 810), passos)]


@pytest.mark.parametrize("i", range(3), ids=["sem-aperto", "aperto-1", "aperto-2"])
def test_no_mapa_de_duas_colunas_toda_linha_que_perde_canal_mostra_quem_tira(sob_o_ponteiro, i):
    lido = sob_o_ponteiro[i]
    assert lido["aperto"] == str(i), lido["aperto"]
    assert (len(lido["colunas"].split()) == 2) == (i > 0), lido["colunas"]
    linhas = lido["linhas"]
    assert linhas and any(ln["donos_a_vista"] for ln in linhas), linhas
    for ln in linhas:
        assert ln["falas"] and sorted(ln["baloes"]) == sorted(ln["falas"]), ln
        assert all(re.fullmatch(r".+ tira \d+ canais?", f) for f in ln["baloes"]), ln
        assert ln["sombreados"] == ln["canais"] > 0, ln
        assert ln["formas"] == ln["donos_a_vista"], ln


COM_O_PAINEL_DE_CONECTAR = """(function(){
  document.getElementById('rd-b-conectar').click();
  var painel = document.getElementById('rd-painel').getBoundingClientRect();
  var nomes = Array.from(document.querySelectorAll('.radio .sala .linha .quem .nome')).filter(function(e){
    return e.getClientRects().length && (e.value || e.placeholder); });
  var cabe = function(e){
    var st = getComputedStyle(e), regua = document.createElement('span');
    regua.style.cssText = 'position:absolute;visibility:hidden;white-space:pre;font:' + st.font;
    regua.textContent = e.value || e.placeholder; document.body.appendChild(regua);
    var w = regua.getBoundingClientRect().width; regua.remove();
    return w <= e.clientWidth - parseFloat(st.paddingLeft) - parseFloat(st.paddingRight) + 1; };
  return JSON.stringify({aberto: document.querySelector('#rd-painel[data-tipo="conectar"].aberto') !== null,
    nomes: nomes.length,
    cortados: nomes.filter(function(e){ return !cabe(e); }).map(function(e){ return e.value || e.placeholder; }),
    sob_o_painel: nomes.filter(function(e){ return e.getBoundingClientRect().right > painel.left + 1; }).length});
})()"""


@pytest.mark.parametrize("contas", [(1, 1, 4), (5, 5, 5, 5, 5)], ids=["tres", "cinco"])
def test_com_o_painel_de_conectar_aberto_o_nome_de_cada_controle_se_le_inteiro(contas):
    if not PAGINA.exists():
        pytest.skip("a 08 não foi gerada")
    cena = cena_com(tuple(min(k, 4) for k in contas))
    passo = (f"(function(){{ {APLICAR}({json.dumps(os_campos(cena, a_linha_do_externo()))}, {json.dumps(CARTOES)});"
             f" return {COM_O_PAINEL_DE_CONECTAR}; }})()")
    lido = _no_webkit(PAGINA, (1212, 810), [passo])[0]
    lido = json.loads(lido) if isinstance(lido, str) else lido
    assert lido["aberto"] and lido["nomes"] > 0, lido
    assert lido["cortados"] == [] and lido["sob_o_painel"] == 0, lido
