from __future__ import annotations

import dataclasses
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
        " var lidos = []; [1, 0, 0].forEach(function(i){ s[i].click();"
        f" lidos.push(JSON.parse({SALA})); }}); return JSON.stringify(lidos); }})()")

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

@pytest.fixture(scope="module")
def lido() -> list:
    if not PAGINA.exists():
        pytest.skip("a 08 não foi gerada")
    respostas = _no_webkit(PAGINA, VISTA, [SECOES, ABRIR, POUSAR, ESTADO, REPINTAR, ESTADO, NO_VAO,
                                         GESTAO, DIAGNOSTICO, SEM_MOUSE, SOB_A_FONTE, SALA, SETA,
                                         SETAS])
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


def test_os_adaptadores_nascem_em_sanfona_um_sobre_o_outro(lido):
    sala = lido[10]
    assert len(sala) > 1
    assert [c["aberto"] for c in sala].count(True) == 1 and all(c["grupo"] for c in sala), sala
    for cima, baixo in itertools.pairwise(sala):
        assert baixo["topo"] >= cima["fundo"] and baixo["esq"] == cima["esq"], sala


def test_a_seta_abre_so_a_propria_caixa_e_fecha_as_outras(lido):
    segunda, primeira, nenhuma = ([c["aberto"] for c in sala] for sala in lido[11])
    n = len(segunda)
    assert segunda == [False, True] + [False] * (n - 2), segunda
    assert primeira == [True] + [False] * (n - 1), primeira
    assert nenhuma == [False] * n, "a seta do aberto fecha a própria caixa"


AVISO = r"""(function(){
  var l = document.querySelector('.letreiro'), t = l.querySelector('.lt-trilho');
  var c = l.getBoundingClientRect(), p = t.querySelector('.cartao-dica').getBoundingClientRect();
  var a = t.getAnimations().filter(function(x){ return x.animationName === 'lt-corre'; })[0];
  return JSON.stringify({caixa: c.width, esq: p.left - c.left, dir: p.right - c.left,
                         dentro: Math.min(p.right, c.right) - Math.max(p.left, c.left),
                         largura: p.width, tempo: a ? a.currentTime : null});
})()"""

FECHAR_E_REABRIR = ("(function(){ document.getElementById('cx8-3').checked = true;"
                    " void document.querySelector('.letreiro').offsetWidth; return 'fechada'; })()")

def _na_entrada(fracao: float) -> str:
    return r"""(function(){
  var l = document.querySelector('.letreiro'), t = l.querySelector('.lt-trilho');
  var a = t.getAnimations().filter(function(x){ return x.animationName === 'lt-corre'; })[0];
  var dur = a.effect.getComputedTiming().duration;
  a.currentTime = dur * (parseFloat(getComputedStyle(t).paddingLeft) - FRACAO * l.clientWidth)
                  / t.offsetWidth;
  var campo = document.querySelector('[data-campo="dicas"]');
  window.__hef.pintar({mesa: {dicas: campo.innerHTML.replace('</h4>', '</h4> ')}});
  return 'repintou';
})()""".replace("FRACAO", str(fracao))


ENTRADAS = (0.6, 0.92)


@pytest.fixture(scope="module")
def avisos() -> list:
    if not PAGINA.exists():
        pytest.skip("a 08 não foi gerada")
    passos = [AVISO, FECHAR_E_REABRIR, GESTAO, AVISO]
    for fracao in ENTRADAS:
        passos += [_na_entrada(fracao), AVISO]
    respostas = _no_webkit(PAGINA, VISTA, passos)
    return [json.loads(r) if isinstance(r, str) and r.startswith("{") else r for r in respostas]


@pytest.mark.parametrize("vez", [0, 3], ids=["ao-abrir-a-aba", "ao-reabrir-a-gestao"])
def test_a_faixa_dos_avisos_nunca_nasce_vazia(avisos, vez):
    aviso = avisos[vez]
    assert aviso["dentro"] >= min(aviso["largura"], aviso["caixa"]) / 2, aviso


@pytest.mark.parametrize("i", range(len(ENTRADAS)), ids=["cabe", "ainda-entrando"])
def test_a_repintura_dos_avisos_segue_de_onde_estava(avisos, i):
    aviso = avisos[5 + 2 * i]
    assert aviso["esq"] >= (ENTRADAS[i] - 0.1) * aviso["caixa"], aviso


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


SEM_PONTE = "nada tocando neste controle agora"


def _o_controle_da_tarde(ponte: str | None, sem_ponte: str = SEM_PONTE) -> dict:
    return {"id": "aa:bb:cc:00:00:c1", "tipo": "controle", "lugar": "L1", "nome": "Azul",
            "rotulo": "Player 1", "cor": "#7eb8d4", "mic": True, "ponte": ponte,
            "haptica_no_ar": ponte is not None, "pede_ponte": True, "sem_ponte": sem_ponte,
            "alem": False, "esperando": False, "fixo": False, "luz": True, "hz_mov": 250.0,
            "hz_voz": 100.0, "sinal": -40}


def _a_cena_da_tarde(ponte: str | None, sem_ponte: str = SEM_PONTE) -> dict:
    return {"lugares": [{"id": "L1", "nome": "Esquerda"}],
            "aparelhos": [_o_controle_da_tarde(ponte, sem_ponte)], "evitados": [],
            "canais_medidos": {"L1": True}, "vizinhos": [], "wifi": [], "portas": [],
            "procurando": a08.PROCURAR_DESLIGADO}


def test_o_controle_sem_ponte_ocupa_a_vaga_a_espera_e_diz_por_que():
    cena = _a_cena_da_tarde(None)
    lugar = a08.html_do_lugar(cena["lugares"][0], cena)
    assert re.search(r'<i class="aguarda" style="--p:#7eb8d4">', lugar), \
        "o controle à espera do jogo pinta a vaga dele, tracejada, na cor dele"
    assert "jogo" not in a08.fala_da_lotacao(cena["lugares"][0], cena), \
        "a dica da lotação não fala de jogo quando não há jogo"
    assert re.search(r'class="coluna som off aguarda"[^>]*title="[^"]*Nada tocando neste controle agora', lugar), \
        "a coluna do som diz por que está apagada"
    assert "ar-ponte" not in a08.html_dos_canais(cena), \
        "a espera da ponte mora na vaga e nas colunas, não em ícones no mapa do ar"


FRASE_DO_CABECALHO = re.compile(
    r"Leva \d+ com som e vibração|Quem pesa aqui|à espera do jogo|Entrada \d|Dentro da máquina"
    r"|porta-do-lugar|class=\"leva|onda-detalhe")


def _topos(html: str) -> list[str]:
    return re.findall(r'<div class="lugar-topo".*?(?=<div class="aparelhos")', html, re.S)


def test_o_cabecalho_do_adaptador_fica_sem_texto_nem_detalhe():
    from hefesto_dualsense4unix.interface import aba08

    desenho = aba08.CENA_DO_RADIO
    assert any(lug.get("entrada") for lug in desenho["lugares"]), "o desenho tem adaptador com entrada"
    assert desenho.get("storm"), "o desenho tem um adaptador em que algo pesa"
    cenas = (_a_cena_da_tarde(None), desenho)
    topos = [t for c in cenas for t in _topos(a08.html_da_sala(c))]
    assert len(topos) == sum(len(c["lugares"]) for c in cenas)
    for topo in topos:
        assert not FRASE_DO_CABECALHO.search(topo), f"o cabeçalho do adaptador ganhou texto: {topo[:300]}"
        assert 'class="lugar-nome' in topo and 'class="lotacao' in topo, "o nome e as vagas ficam"
    for lug in desenho["lugares"]:
        assert "jogo" not in a08.fala_da_lotacao(lug, desenho), f"a dica de {lug['id']} fala de jogo"
    if not PAGINA.exists():
        pytest.skip("a página 08 não foi gerada")
    pagina = PAGINA.read_text(encoding="utf-8")
    assert _topos(pagina), "a página da aba tem cabeçalhos de adaptador"
    for topo in _topos(pagina):
        assert not FRASE_DO_CABECALHO.search(topo), "o texto do cabeçalho voltou à página da aba"
    assert ".leva" not in pagina and "porta-do-lugar" not in pagina, "sobrou estilo ou gesto do cabeçalho"


def test_o_porque_da_ponte_sai_escapado_no_titulo_da_coluna_e_do_mapa():
    cena = _a_cena_da_tarde(None, '"><img src=x onerror=alert(1)>')
    lugar = a08.html_do_lugar(cena["lugares"][0], cena)
    mapa = a08.html_dos_canais(cena)
    assert "<img" not in lugar and "<img" not in mapa
    assert lugar.count("&quot;&gt;&lt;img src=x onerror=alert(1)&gt;") == 2, \
        "o porquê chega às colunas do som e da vibração, escapado"


def test_a_ponte_que_espera_o_ar_do_adaptador_nao_diz_nada_na_coluna():
    cena = _a_cena_da_tarde(None, "")
    cena["aparelhos"][0]["sem_ar"] = True
    lugar = a08.html_do_lugar(cena["lugares"][0], cena)
    for coluna, rotulo in (("som", "Som"), ("vibra", "Vibração")):
        achado = re.search(rf'class="coluna {coluna} off aguarda"[^>]*title="([^"]*)"', lugar)
        assert achado, f"a coluna {coluna} deixou de mostrar que espera"
        assert achado.group(1) == rotulo, f"a coluna {coluna} explica a espera: {achado.group(1)!r}"
    assert "Nada tocando" not in lugar and "já tem" not in lugar
    assert "pergunta-molde" not in a08.html_da_sala(cena), "a espera do ar virou pergunta"


def test_com_a_ponte_de_pe_as_colunas_acendem_e_o_mapa_do_ar_fica_sem_icones():
    cena = _a_cena_da_tarde("som")
    lugar = a08.html_do_lugar(cena["lugares"][0], cena)
    assert "ar-ponte" not in a08.html_dos_canais(cena)
    assert '<i class="aguarda"' not in lugar and 'class="coluna som"' in lugar


def test_a_vaga_parada_diz_zero_e_nada_tocando_e_a_de_pe_mostra_os_quadros_por_segundo():
    from hefesto_dualsense4unix.daemon.subsystems.alto_falante import AltoFalanteSubsystem

    motivo = AltoFalanteSubsystem._motivo_da_ponte_ociosa("aa:bb:cc:00:00:c1", object(), False)
    assert motivo == SEM_PONTE and "jogo" not in motivo
    assert a08.por_que_sem_ponte({}) == "Nada tocando neste controle agora", \
        "sem o motivo do serviço, a reserva da tela diz o mesmo"
    parada = _a_cena_da_tarde(None, motivo)
    campos = a08.campos_da_secao(parada)
    assert (campos["hz-som"], campos["hz-vibra"]) == (["0 Hz"], ["0 Hz"]), \
        "parada, a vaga do som e a da vibração dizem 0 Hz, como as outras colunas"
    lugar = a08.html_do_lugar(parada["lugares"][0], parada, com_hz=True)
    for coluna in ("som", "vibra"):
        assert re.search(rf'class="coluna {coluna} off aguarda"[^>]*'
                         rf'title="[^"]*: Nada tocando neste controle agora"[^>]*>.*?'
                         rf'<span class="hz"[^>]*>0 Hz</span>', lugar), coluna
    de_pe = _a_cena_da_tarde("som")
    de_pe["aparelhos"][0].update(hz_ponte=77.6, ponte_cedendo=False)
    campos = a08.campos_da_secao(de_pe)
    assert (campos["hz-som"], campos["hz-vibra"]) == (["78 Hz"], ["78 Hz"]), \
        "com a ponte de pé, a vaga mostra os quadros por segundo que passam"


def test_nenhuma_regra_do_radio_pinta_de_vermelho():
    from hefesto_dualsense4unix.interface import aba08

    vermelhas = [r for r in re.findall(r"\.radio[^{}]*\{[^{}]*\}", aba08.CSS_DA_SECAO_DO_RADIO)
                 if "var(--red)" in r]
    assert vermelhas == [], "o engasga e o resto do rádio usam a cor de aviso"


APLICAR = r"""(function(campos){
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
})"""

SEIS_DE_PERTO = (("Relógio da sala", "pulseira"), ("Balança", "balanca"), ("Lâmpada", "luz"),
                 ("Notebook", "computador"), ("Medidor", "saude"), ("Sem nome", "outro"))

O_PAINEL_COM_A_LISTA = r"""(function(){
  document.getElementById('rd-b-conectar').click();
  var p = document.getElementById('rd-painel'), m = document.querySelector('.miolo');
  var lista = p.querySelector('.achados');
  var procurar = p.querySelector('.procura .cadeado'), segure = p.querySelector('.procura .espera');
  var meio = function(e){ var r = e.getBoundingClientRect(); return r.top + r.height / 2; };
  var antes = lista.scrollTop; lista.scrollTop = 10000;
  return JSON.stringify({lista_pede: lista.scrollHeight, lista_tem: lista.clientHeight,
    rolou: lista.scrollTop > antes, rola: getComputedStyle(lista).overflowY,
    achados: lista.querySelectorAll('.achado').length,
    painel_pede: p.scrollHeight, painel_tem: p.clientHeight,
    cabe: p.getBoundingClientRect().bottom <= m.getBoundingClientRect().bottom + 1,
    lado_a_lado: !!procurar && !!segure && Math.abs(meio(procurar) - meio(segure)) < 4
      && segure.getBoundingClientRect().left > procurar.getBoundingClientRect().right,
    no_cabecalho: p.querySelectorAll('.painel-cab .cadeado').length});
})()"""


def cena_procurando_com_seis(adaptadores: int) -> dict:
    from hefesto_dualsense4unix.interface import aba08

    base = aba08.CENA_CRUA_DO_RADIO
    lugares = [{**base["lugares"][0], "id": f"L{i + 1}", "lugar": f"L{i + 1}"} for i in range(adaptadores)]
    lugares[0]["conectando"] = True
    perto = [{"id": f"aa:bb:cc:00:01:{i:02x}", "adaptador": "L1", "nome": nome, "tipo": "outro",
              "desenho": desenho, "forca": -50 - 5 * i, "conhecido": False}
             for i, (nome, desenho) in enumerate(SEIS_DE_PERTO)]
    return {**base, "lugares": lugares, "aparelhos": [], "proposta": None, "enlaces": {},
            "evitados": [], "canais_medidos": {lug["id"]: True for lug in lugares}, "perto": perto,
            "procurando": a08.PROCURAR_LIGADO, "aberto": "L1", "destino_do_conectar": "L1"}


@pytest.mark.parametrize("vista", [VISTA, (950, 809)], ids=["1212", "950"])
@pytest.mark.parametrize("adaptadores", [1, 2, 3])
def test_com_o_conectar_aberto_so_a_lista_rola_e_o_procurar_fica_ao_lado_do_segure(adaptadores, vista):
    if not PAGINA.exists():
        pytest.skip("a 08 não foi gerada")
    campos = {k: v for k, v in a08.campos_da_secao(cena_procurando_com_seis(adaptadores)).items()
              if isinstance(v, (str, list))}
    passo = f"(function(){{ ({APLICAR})({json.dumps(campos)}); return {O_PAINEL_COM_A_LISTA}; }})()"
    lido = _no_webkit(PAGINA, vista, [passo])[0]
    lido = json.loads(lido) if isinstance(lido, str) else lido
    assert lido["achados"] == 6 and lido["rola"] == "auto", lido
    assert lido["lista_pede"] > lido["lista_tem"] and lido["rolou"], \
        "com seis aparelhos a lista rola dentro dela"
    assert lido["painel_pede"] <= lido["painel_tem"] + 1 and lido["cabe"], \
        "o painel não rola nem passa da janela: só a lista rola"
    assert lido["lado_a_lado"] and lido["no_cabecalho"] == 0, lido


OS_QUATRO_BOTOES = r"""(function(){
  document.getElementById('rd-b-conectar').click();
  var p = document.getElementById('rd-painel'), caixa = p.querySelector('.conectar').getBoundingClientRect();
  var bs = Array.prototype.slice.call(p.querySelectorAll('.escolha-lugar .op, .procura .cadeado, .procura .espera'));
  return JSON.stringify(bs.map(function(b){ var r = b.getBoundingClientRect();
    return {texto: b.textContent.trim(), topo: r.top, meio: r.top + r.height / 2, esquerda: r.left,
            direita: r.right, dentro: r.left >= caixa.left - 0.5 && r.right <= caixa.right + 0.5,
            inteiro: b.scrollWidth <= b.clientWidth + 1}; }));
})()"""


@pytest.mark.parametrize("vista", [VISTA, (950, 809)], ids=["1212", "950"])
def test_os_quatro_botoes_do_procurar_cabem_numa_linha_so(vista):
    if not PAGINA.exists():
        pytest.skip("a 08 não foi gerada")
    campos = {k: v for k, v in a08.campos_da_secao(cena_procurando_com_seis(2)).items()
              if isinstance(v, (str, list))}
    passo = f"(function(){{ ({APLICAR})({json.dumps(campos)}); return {OS_QUATRO_BOTOES}; }})()"
    lido = _no_webkit(PAGINA, vista, [passo])[0]
    botoes = json.loads(lido) if isinstance(lido, str) else lido
    assert len(botoes) == 4, botoes
    assert max(b["meio"] for b in botoes) - min(b["meio"] for b in botoes) < 4, \
        "os dois adaptadores, o Procurar e o Segure ficam numa linha só"
    assert all(b["dentro"] and b["inteiro"] for b in botoes), \
        "nenhum dos quatro passa da borda do painel nem corta o texto"
    assert [b["esquerda"] for b in botoes] == sorted(b["esquerda"] for b in botoes), botoes


def _a_linha_do_wifi(mhz: int, largura: int) -> str:
    cena = cena_procurando_com_seis(1)
    cena["wifi"] = [{"no": "", "mhz": mhz, "largura": largura, "chave": "pci:0000:03:00.0"}]
    canais = a08.html_dos_canais(cena)
    pedacos = [p for p in canais.split('<div class="ar-linha"') if p.startswith(' data-id="wifi-pci-0000-03-00-0"')]
    assert len(pedacos) == 1, "a rede conectada tem uma linha só no mapa do ar"
    return pedacos[0]


def test_na_rede_de_5_ghz_a_linha_do_wifi_pinta_a_rede_na_faixa_dela():
    linha = _a_linha_do_wifi(5180, 80)
    faixa = linha.split('<div class="ar-faixa')[1].split("</div>")[0]
    assert faixa.startswith(' banda" data-banda="5 GHz"'), faixa[:80]
    pintadas = re.findall(r'<i class="b" title="([^"]*)"', faixa)
    assert len(pintadas) == 8 and all(t.startswith("5 GHz · canal 36 · ") for t in pintadas), pintadas
    assert pintadas[0].endswith("5170 MHz") and pintadas[-1].endswith("5240 MHz")
    assert faixa.count("<i ") == a08.CANAIS_DO_BT
    assert f'<p class="od-banda">{a08.fala_fora_do_2_4("5 GHz")}</p>' in linha


def test_na_rede_de_2_4_ghz_a_linha_do_wifi_pinta_so_a_rede_no_ar_do_controle():
    linha = _a_linha_do_wifi(2437, 20)
    faixa = linha.split('<div class="ar-faixa')[1].split("</div>")[0]
    assert 'data-banda' not in faixa and "od-banda" not in linha
    assert len(re.findall(r'<i class="b"', faixa)) == 21, "o canal 6 cobre 21 canais do Bluetooth"


def test_a_linha_do_wifi_nao_pinta_rede_vizinha():
    from hefesto_dualsense4unix.integrations import faixa_do_wifi

    assert "vizinhas" not in {f.name for f in dataclasses.fields(faixa_do_wifi.RedeSemFio)}
    cena = cena_procurando_com_seis(1)
    cena["wifi"] = [{"no": "", "mhz": 5180, "largura": 80, "chave": "pci:0000:03:00.0",
                     "vizinhas": [{"mhz": 2412, "largura": 20}]}]
    linha = a08.html_dos_canais(cena)
    assert '<i class="v"' not in linha and "vizinha" not in linha


def _o_diario_com_quedas(instantes: list[float]) -> str:
    nasceu = "usb 1-6: New USB device found, idVendor=2357, idProduct=012d, bcdDevice= 2.10"
    linhas = [f"[    1.000000] nucleo kernel: {nasceu}"]
    for t in instantes:
        linhas.append(f"[{t:12.6f}] nucleo kernel: usb 1-6: USB disconnect, device number 5")
        linhas.append(f"[{t + 2:12.6f}] nucleo kernel: {nasceu}")
    return "\n".join(linhas)


def test_o_wifi_caindo_olha_as_ultimas_24_horas_e_diz_a_ultima():
    from hefesto_dualsense4unix.integrations import dicas_da_conexao, queda_do_wifi

    hora, chave = 3600.0, "usb:2357:012d"
    agora = 40 * hora
    de_ontem = [hora + 70.0 * i for i in range(24)]
    assert queda_do_wifi.quedas_do_diario(_o_diario_com_quedas(de_ontem), agora) == {}, \
        "24 quedas de mais de um dia atrás, com a rede firme desde então, não são «caindo»"
    de_hoje = [agora - 5 * hora, agora - 3 * hora, agora - hora]
    contadas = queda_do_wifi.quedas_do_diario(_o_diario_com_quedas(de_ontem + de_hoje), agora)[chave]
    assert (contadas.n, contadas.ultima_min) == (3, 60), contadas
    cena = cena_procurando_com_seis(1)
    cena["wifi"] = a08._o_wifi_com_as_quedas(
        [{"no": "", "mhz": 5180, "largura": 80, "chave": chave}], {chave: contadas})
    dica, = a08._a_dica_do_wifi(cena)
    assert dica.titulo == "Wi-Fi caindo" and dica.nivel == dicas_da_conexao.AJUSTE
    assert dica.detalhe.startswith("caiu 3") and dica.detalhe.endswith("em 24 h · última há 1 h"), \
        dica.detalhe
    ha_pouco = queda_do_wifi.quedas_do_diario(_o_diario_com_quedas([agora - 1500.0]), agora)[chave]
    assert queda_do_wifi.em_palavras(ha_pouco).endswith("em 24 h · última há 25 min")
    assert queda_do_wifi.nivel(ha_pouco) == "apertada"


O_AGORA_DA_EXTENSAO = [("Modo imersão", {"conexoes": [], "aparelhos": [
    {"id": "jogador-1", "nome": "Starlight Blue · BT", "ligado": True},
    {"id": "jogador-2", "nome": "Nova Pink · USB", "ligado": False},
    {"id": "aparelho-1", "nome": "Lâmpada de mentira", "ligado": True}]})]


def test_o_controle_da_extensao_sai_da_faixa_e_vira_o_selo_da_haptica_no_cartao():
    faixa = a08.html_do_agora_das_extensoes(O_AGORA_DA_EXTENSAO)
    assert "Starlight Blue" not in faixa and "Nova Pink" not in faixa, \
        "o controle não ganha faixa própria sob os cartões"
    assert "Lâmpada de mentira" in faixa, "o aparelho que não é controle segue na faixa"
    hapticas = a08.hapticas_por_jogador(O_AGORA_DA_EXTENSAO)
    assert hapticas == {1: True, 2: False}
    c, eu = {"transport": "bt", "battery_pct": 80}, {"jogador": 1}
    selos = {n: a08.selos_do_cartao(c, eu, {}, None, haptica=hapticas.get(n)) for n in (1, 2, 3)}
    assert re.search(r'<span class="gc-selo on"[^>]*data-dica="Háptica: ligada"><svg[^>]*>'
                     r'<use href="#rd-vibra"/>', selos[1]), selos[1]
    assert "Háptica" not in selos[2], "com a háptica desligada, o cartão não ganha o selo"
    assert "Háptica" not in selos[3], "sem extensão que diga, o cartão não ganha o selo"
    assert re.search(r'data-dica="Pelo [^"]+"', selos[1]), "o transporte segue na fila de ícones"


def test_a_haptica_ligada_no_produto_acende_o_selo_de_cada_controle_em_todo_transporte():
    eu = {"jogador": 3}
    for via in ("usb", "bt"):
        ligada = {"transport": via, "battery_pct": 80, "haptica_pct": 100, "haptica_alcanca": True}
        assert re.search(r'<span class="gc-selo on"[^>]*data-dica="Háptica: ligada"><svg[^>]*>'
                         r'<use href="#rd-vibra"/>', a08.selos_do_cartao(ligada, eu, {}, None)), via
        for apagada in ({**ligada, "haptica_pct": 0}, {**ligada, "haptica_alcanca": False},
                        {"transport": via, "battery_pct": 80}):
            assert "Háptica" not in a08.selos_do_cartao(apagada, eu, {}, None), (via, apagada)


ALTURA_MINIMA_DO_CONECTAR_PX = 300

O_CONECTAR_ABERTO = r"""(function(){
  var corpo = document.querySelector('#rd-secao > .quadro-corpo'), painel = document.getElementById('rd-painel');
  Array.prototype.forEach.call(corpo.children, function(f){
    if (!f.contains(painel)) { f.style.display = 'none'; }
  });
  var antes = corpo.getBoundingClientRect().height;
  painel.setAttribute('data-tipo', 'conectar'); painel.classList.add('aberto');
  return JSON.stringify({antes: antes, depois: corpo.getBoundingClientRect().height,
    rola: document.documentElement.scrollHeight > window.innerHeight + 1});
})()"""


def test_o_painel_conectar_tem_altura_minima_mesmo_com_a_sala_vazia():
    if not PAGINA.exists():
        pytest.skip("a 08 não foi gerada")
    lido = _no_webkit(PAGINA, VISTA, [O_CONECTAR_ABERTO])[0]
    medida = json.loads(lido) if isinstance(lido, str) else lido
    assert medida["antes"] < ALTURA_MINIMA_DO_CONECTAR_PX, ("a cena de prova é a sala baixa", medida)
    assert medida["depois"] >= ALTURA_MINIMA_DO_CONECTAR_PX - 0.5, medida
    assert not medida["rola"], ("a janela não ganha rolagem vertical", medida)


A_BATERIA_NO_CARTAO = r"""(function(selos){
  var itens = Array.prototype.slice.call(document.querySelectorAll('.gc-item:not(.off)'));
  return JSON.stringify(itens.map(function(it){
    var antes = it.getBoundingClientRect().height;
    it.querySelector('.gc-nome').innerHTML = selos;
    var caixa = it.getBoundingClientRect(), borda = parseFloat(getComputedStyle(it).paddingRight) || 0;
    var todos = Array.prototype.slice.call(it.querySelectorAll('.gc-selo'));
    var pct = it.querySelector('.gc-pct'), dono = pct && pct.parentElement;
    var r = pct && pct.getBoundingClientRect(), rd = dono && dono.getBoundingClientRect();
    var ultimo = todos[todos.length - 1].getBoundingClientRect();
    var meio = function(x){ var q = x.getBoundingClientRect(); return (q.top + q.bottom) / 2; };
    return {selos: todos.length, ao_lado_do_numero: Math.abs(meio(it.querySelector('.gc-num'))
              - meio(it.querySelector('.gc-nome'))) < 4, linhas: new Set(todos.map(function(x){
              return Math.round(x.getBoundingClientRect().top); })).size,
            cabe: ultimo.right <= caixa.right - borda + 0.5
              && ultimo.right <= it.querySelector('.gc-nome').getBoundingClientRect().right + 0.5,
            texto: pct ? pct.textContent : '', visivel: !!r && r.width > 0 && r.height > 0,
            inteiro: !!r && r.left >= rd.left - 0.5 && r.right <= rd.right + 0.5,
            cor: pct ? getComputedStyle(pct).color : '',
            cor_do_icone: dono ? getComputedStyle(dono.querySelector('.gi')).color : '',
            altura: [antes, caixa.height]};
  }));
})"""


def test_o_selo_da_bateria_mostra_o_numero_da_mesma_fonte_e_sem_leitura_so_o_icone():
    from hefesto_dualsense4unix.interface import aba08

    eu = {"jogador": 1}
    for via in ("usb", "bt"):
        lido = a08.selos_do_cartao({"transport": via, "battery_pct": 65}, eu, {}, None)
        assert re.search(r'<span class="gc-selo on com-numero"[^>]*data-dica="Bateria: 65%"><svg'
                         r'.*?</svg><span class="gc-pct">65%</span></span>', lido), lido
        sem = a08.selos_do_cartao({"transport": via, "battery_pct": None}, eu, {}, None)
        assert 'gc-pct' not in sem and a08.TRAVESSAO_DA_LINHA not in sem, sem
        assert 'class="gc-selo" role="img" aria-label="Bateria: sem leitura"' in sem, sem
    for c in aba08.MESA:
        if c.get("conectado", True):
            bat = aba08.DA_CONTROLES[c["pref"]]["bat"]
            assert f'<span class="gc-pct">{bat}%</span>' in aba08._selos_da_cena(c), \
                "a cena sai da mesma fonte que o pacote ao vivo"


def test_o_desenho_da_bateria_enche_na_proporcao_do_valor_e_avisa_quando_esta_baixa():
    eu = {"jogador": 1}
    larguras = {}
    for carga in (15, 19, 20, 65, 100):
        lido = a08.selos_do_cartao({"transport": "bt", "battery_pct": carga}, eu, {}, None)
        selo = re.search(r'<span class="(gc-selo[^"]*)"[^>]*data-dica="Bateria: [^"]*">(.*?)</svg>', lido)
        assert selo, lido
        miolo = re.search(r'<rect class="gc-carga"[^>]* width="([\d.]+)"', selo.group(2))
        assert miolo, ("a bateria lida tem miolo", lido)
        larguras[carga] = float(miolo.group(1))
        assert (" baixa" in selo.group(1)) == (carga < a08.BATERIA_BAIXA), (carga, selo.group(1))
    for carga, largura in larguras.items():
        assert abs(largura - a08.MIOLO_DA_BATERIA * carga / 100) < 0.06, (carga, largura)
    assert larguras[15] < larguras[65] < larguras[100], larguras
    sem = a08.selos_do_cartao({"transport": "bt", "battery_pct": None}, eu, {}, None)
    assert "gc-carga" not in sem and " baixa" not in sem, "sem leitura, a bateria fica vazia e sem aviso"
    visto = re.search(r'data-dica="Visto como: [^"]*">(.*?)</svg>', sem).group(1)
    assert '<rect x="3" y="4.5" width="18" height="12"' in visto, "o «Visto como» é um monitor, não um controle"


@pytest.mark.parametrize("vista", [VISTA, (950, 809)], ids=["1212", "950"])
def test_o_numero_da_bateria_cabe_no_cartao_numa_linha_so_com_a_cor_do_icone(vista):
    if not PAGINA.exists():
        pytest.skip("a 08 não foi gerada")
    pior = a08.selos_do_cartao({"transport": "bt", "battery_pct": 100}, {"jogador": 1}, {}, None,
                               haptica=True)
    lido = _no_webkit(PAGINA, vista, [f"({A_BATERIA_NO_CARTAO})({json.dumps(pior)})"])[0]
    cartoes = json.loads(lido) if isinstance(lido, str) else lido
    assert cartoes, "a cena tem cartão conectado"
    for c in cartoes:
        assert c["selos"] == 6 and c["linhas"] == 1 and c["cabe"] and c["ao_lado_do_numero"], c
        assert c["texto"] == "100%" and c["visivel"] and c["inteiro"], c
        assert c["cor"] == c["cor_do_icone"], c
        assert abs(c["altura"][0] - c["altura"][1]) < 0.5, "o cartão não muda de altura"


A_LEGENDA_NA_FILA = r"""(function(){
  var linha = document.querySelector('.radio .pistas .ar-linha[data-legenda="controle"]');
  linha.dispatchEvent(new MouseEvent('mouseover', {bubbles: true}));
  var fila = document.querySelector('#rd-secao > .quadro-topo .direita');
  var chip = document.querySelector('.radio .ar-legenda button.a-vista');
  var eq = document.getElementById('rd-b-equilibrar'), cx = document.getElementById('rd-b-conectar');
  var caixa = function(e){ var r = e.getBoundingClientRect();
    return {x: r.left, d: r.right, y: r.top, l: r.width, a: r.height}; };
  var antes = chip ? chip.getAttribute('aria-pressed') : null;
  if(chip) chip.click();
  return JSON.stringify({na_fila: !!chip && fila.contains(chip), chip: chip && caixa(chip),
    eq: caixa(eq), cx: caixa(cx), linhas_da_legenda: document.querySelectorAll('.espectro-cab').length,
    antes: antes, depois: chip && chip.getAttribute('aria-pressed')});
})()"""


@pytest.mark.parametrize("vista", [VISTA, (950, 809)], ids=["1212", "950"])
def test_a_legenda_do_mapa_fica_a_esquerda_do_equilibrar_do_tamanho_dele(vista):
    if not PAGINA.exists():
        pytest.skip("a 08 não foi gerada")
    lido = _no_webkit(PAGINA, vista, [A_LEGENDA_NA_FILA])[0]
    lido = json.loads(lido) if isinstance(lido, str) else lido
    assert lido["na_fila"] and lido["linhas_da_legenda"] == 0, lido
    chip, eq, cx = lido["chip"], lido["eq"], lido["cx"]
    assert chip["d"] <= eq["x"] and abs(chip["y"] - eq["y"]) < 1, lido
    assert abs(chip["a"] - eq["a"]) < 1 and abs(chip["l"] - eq["l"]) < 1 and abs(eq["l"] - cx["l"]) < 1, lido
    assert (lido["antes"], lido["depois"]) == ("false", "true"), "o chip segue acendendo o tipo"


O_LETREIRO = r"""(function(){
  var l = document.querySelector('.dicas .letreiro'), d = l.closest('.dicas');
  var r = l.getBoundingClientRect(), botoes = l.querySelectorAll('.cd-botao');
  var dentro = Array.prototype.every.call(botoes, function(b){
    var q = b.getBoundingClientRect(); return q.top >= r.top && q.bottom <= r.bottom; });
  return JSON.stringify({altura: r.height, vao: parseFloat(getComputedStyle(d).marginBottom),
    botoes: botoes.length, dentro: dentro, borda: getComputedStyle(l).borderTopColor});
})()"""


@pytest.mark.parametrize("vista", [VISTA, (950, 809)], ids=["1212", "950"])
def test_o_letreiro_do_pedido_e_baixo_e_os_botoes_cabem_nele(vista):
    if not PAGINA.exists():
        pytest.skip("a 08 não foi gerada")
    lido = _no_webkit(PAGINA, vista, [O_LETREIRO])[0]
    lido = json.loads(lido) if isinstance(lido, str) else lido
    assert lido["botoes"] >= 1 and lido["dentro"], lido
    assert lido["altura"] <= 32 and lido["vao"] <= 8, \
        f"o letreiro custa perto de 30 + 8 px (era 46 + 12, pedido de 14/12): {lido}"


A_LISTA_ABERTA = r"""(function(){
  var m = document.querySelector('.miolo'), l = document.querySelector('.radio .sala .lugar.aberto > .aparelhos');
  var linha = l.querySelector('.linha'), r = l.getBoundingClientRect(), q = linha.getBoundingClientRect();
  return JSON.stringify({miolo_pede: m.scrollHeight, miolo_tem: m.clientHeight,
    lista_pede: l.scrollHeight, lista_tem: l.clientHeight, barra: l.offsetWidth - l.clientWidth,
    linhas: l.querySelectorAll('.linha').length, letreiro: !!document.querySelector('.dicas .letreiro'),
    primeira_inteira: q.top >= r.top - 1 && q.bottom <= r.bottom + 1});
})()"""


def cena_com_quatro_no_aberto() -> dict:
    from hefesto_dualsense4unix.interface import aba08

    base = aba08.CENA_CRUA_DO_RADIO
    molde = next(a for a in base["aparelhos"] if a["id"] == "P1")
    lugares = [{**base["lugares"][0], "id": f"L{i + 1}", "lugar": f"L{i + 1}", "varrendo": False,
                "nao_conectou": False, "conectando": False} for i in range(2)]
    controles = [{**molde, "id": f"aa:bb:cc:00:02:{i:02x}", "lugar": "L2", "nome": f"Controle {i}",
                  "rotulo": f"Player {i + 1}", "ponte": None, "esperando": False}
                 for i in range(4)]
    return {**base, "lugares": lugares, "aparelhos": controles, "proposta": None, "enlaces": {},
            "evitados": [], "canais_medidos": {"L1": True, "L2": True}, "perto": [],
            "vizinhos": [], "wifi": [], "portas": [],
            "aberto": None, "destino_da_central": "L1", "destino_do_conectar": "L1"}


@pytest.mark.parametrize("teto, conta", [(1, "1 controle"), (2, "2 controles")])
def test_a_pergunta_do_adaptador_cheio_conta_os_controles_como_o_governador(teto, conta):
    from hefesto_dualsense4unix.integrations.radio_da_mesa import quantos_com_som
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as cx

    cena = {**cena_com_quatro_no_aberto(), "teto_publicado": {"L1": teto, "L2": teto}}
    pedido = {"uniq": cena["aparelhos"][0]["id"], "lugar": "L2", "tipo": "som"}
    frase = f"{conta} com som ou vibração"
    assert quantos_com_som(teto) == frase
    com_vaga = cx._moldes_de_pergunta({**cena, "pedido": {**pedido, "vagas": ["L1"]}})
    sem_vaga = cx._moldes_de_pergunta({**cena, "pedido": {**pedido, "vagas": []}})
    assert f"já tem {frase}.<br>Mover" in com_vaga, com_vaga[-400:]
    assert f"Todas as entradas já têm {frase}.<br>Ligar" in sem_vaga, sem_vaga[-400:]


def test_com_o_letreiro_e_o_adaptador_cheio_so_a_lista_dele_rola_e_o_miolo_cabe():
    if not PAGINA.exists():
        pytest.skip("a 08 não foi gerada")
    campos = {k: v for k, v in a08.campos_da_secao(cena_com_quatro_no_aberto()).items()
              if isinstance(v, (str, list))}
    passo = f"(function(){{ ({APLICAR})({json.dumps(campos)}); return 1; }})()"
    lido = _no_webkit(PAGINA, VISTA, [passo, "1", A_LISTA_ABERTA])[-1]
    lido = json.loads(lido) if isinstance(lido, str) else lido
    assert lido["letreiro"] and lido["linhas"] == 4, lido
    assert lido["miolo_pede"] <= lido["miolo_tem"] + 1, \
        f"o miolo não rola: a lista do adaptador aberto encolhe até caber: {lido}"
    assert lido["lista_pede"] > lido["lista_tem"] and lido["primeira_inteira"], lido
    assert 0 < lido["barra"] <= 8, "a barra fina aparece na lista que não cabe"


FOLGA_DA_FILA_PX = 2
TAMANHO_DO_SELO_PX = 20

A_FILA_NA_LARGURA = r"""(function(selos){
  var itens = Array.prototype.slice.call(document.querySelectorAll('.gc-item'));
  var antes = itens.map(function(it){ return it.getBoundingClientRect().height; });
  var teto = document.querySelector('.gc-item:not(.off) .ds-mini').getBoundingClientRect().height;
  return JSON.stringify(itens.map(function(it, i){
    it.classList.remove('off');
    it.querySelector('.gc-nome').innerHTML = selos;
    var caixa = it.getBoundingClientRect(), estilo = getComputedStyle(it);
    var borda = caixa.right - parseFloat(estilo.paddingRight) - parseFloat(estilo.borderRightWidth);
    var todos = Array.prototype.slice.call(it.querySelectorAll('.gc-selo'));
    var icones = todos.map(function(s){ return s.querySelector('.gi').getBoundingClientRect(); });
    var pct = it.querySelector('.gc-pct'), rp = pct && pct.getBoundingClientRect();
    var ib = pct && pct.parentElement.querySelector('.gi').getBoundingClientRect();
    return {selos: todos.length, num: it.querySelector('.gc-num').getBoundingClientRect().right,
      primeiro: todos[0].getBoundingClientRect().left, ultimo: todos[todos.length - 1].getBoundingClientRect().right,
      borda: borda, icone: Math.min.apply(null, icones.map(function(r){ return r.width; })),
      teto: teto,
      linhas: new Set(icones.map(function(r){ return Math.round(r.top); })).size,
      pct: pct ? parseFloat(getComputedStyle(pct).fontSize) : 0,
      pct_ao_lado: !!rp && rp.left >= ib.right && rp.right <= borda + 0.5,
      altura: [antes[i], caixa.height]};
  }));
})"""


@pytest.mark.parametrize("vista", [VISTA, (950, 809)], ids=["1212", "950"])
@pytest.mark.parametrize("haptica", [True, None], ids=["seis", "cinco"])
def test_os_icones_do_cartao_ocupam_a_largura_da_linha_sem_mudar_a_altura(vista, haptica):
    if not PAGINA.exists():
        pytest.skip("a 08 não foi gerada")
    for bateria in (100, None):
        selos = a08.selos_do_cartao({"transport": "bt", "battery_pct": bateria}, {"jogador": 1}, {}, None,
                                    haptica=haptica)
        lido = _no_webkit(PAGINA, vista, [f"({A_FILA_NA_LARGURA})({json.dumps(selos)})"])[0]
        cartoes = json.loads(lido) if isinstance(lido, str) else lido
        assert len(cartoes) == 4, "os quatro lugares da mesa"
        for c in cartoes:
            assert c["selos"] == (6 if haptica else 5) and c["linhas"] == 1, c
            assert 0 <= c["primeiro"] - c["num"] <= 6 + FOLGA_DA_FILA_PX, ("a fila nasce ao lado do número", c)
            assert abs(c["borda"] - c["ultimo"]) <= FOLGA_DA_FILA_PX, ("a fila vai até a borda do cartão", c)
            assert 15 <= c["icone"] <= TAMANHO_DO_SELO_PX + 0.5, ("o selo não passa do tamanho escolhido", c)
            if not haptica and not bateria:
                assert abs(c["icone"] - TAMANHO_DO_SELO_PX) < 0.5, ("com folga na linha, o tamanho é o escolhido", c)
            assert abs(c["altura"][0] - c["altura"][1]) < 0.5, ("o cartão não muda de altura", c)
            if bateria:
                assert c["pct_ao_lado"] and abs(c["pct"] / c["icone"] - 2 / 3) < 0.05, \
                    ("o número da bateria cresce com o ícone, ao lado dele", c)
