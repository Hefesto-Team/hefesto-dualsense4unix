"""A aba Conexões e o Mapa cabem na tela, sem repetir e sem texto demais.

A-CONEXOES-CABE-NA-TELA-SEM-REPETIR-E-SEM-TEXTO-DEMAIS-01 (05/10/2026), o desenho aprovado
(``docs/process/estudos/2026-10-05-a-conexoes-enxuta/DESENHO-APROVADO.md``). A régua do desenho era
o ``medir_ajustado.py`` (21 vistas num Chrome); esta é a do produto: as mesmas vistas no WebKit,
na página que o produto renderiza depois do ``--publicar`` e, enquanto ele não roda, no ensaio.

TUDO É DE MENTIRA: as páginas num WebKit fora da tela, com o pintor do piloto; nada chega a daemon.

AS MORDIDAS (feitas na sprint, uma de cada vez, com a cura devolvida e o md5 conferido):
devolver o ⓘ (``.cd-info``) ao cartão reprova a régua do porquê no título; devolver o «Mais N» (o
corte do ``html_das_dicas``) reprova a dos quatro cartões; ``LINHAS_NUMA_COLUNA`` sem limite (uma
coluna só) reprova a das linhas do ar; tirar o ``_nao_e_sem_fio`` reprova a da webcam; devolver o
``emTitulo`` ao fim da pintura do Mapa reprova a das frases; devolver a bandeja esticada
(``align-self:start`` fora) reprova a rolagem das Sugestões a 1272 e 1512 px; devolver o nome do
aparelho a uma segunda linha da cadeia (o ``.bandeja .chip .txt`` em flex fora) reprova a rolagem
das Sugestões nas três larguras (16/10/2026).
"""

from __future__ import annotations

import gc
import json
import re
import sys
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import exigir_gi_real, skip_sem_gi_real


from hefesto_dualsense4unix.integrations import dicas_da_conexao as dicas
from hefesto_dualsense4unix.integrations import faixas_do_ar
from hefesto_dualsense4unix.interface import onde, pagina_do_mapa
from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08

RAIZ = Path(__file__).resolve().parents[2]
CONJUNTO = "Conexões 3"
MAPA_NO_ENSAIO = False
_PUBLICADA_08 = onde.pagina("08-conexoes.html", publicado=True)
A_08_NO_ENSAIO = any(marca not in _PUBLICADA_08.read_text(encoding="utf-8")
                      for marca in ('class="ar-do"', "data-dica-id=", 'class="lotacao'))
LARGURAS = {1272: 860, 1512: 860, 1900: 1000}
VISTAS_DO_RADIO = ("radio", "adaptador")


def _dica(chave: str, nivel: str = dicas.AJUSTE) -> dicas.Dica:
    return dicas.Dica(chave=chave, icone=dicas.ICONE_AJUDA, titulo=chave, nivel=nivel,
                      acao=dicas.Acao(dicas.MAPA, dicas.ROTULO_VER_NO_MAPA,
                                      href=dicas.PAGINA_DO_MAPA), porque="Uma frase.")


def test_quatro_cartoes_numa_fileira_sem_mais_n_e_sem_a_linha_dos_certos() -> None:
    from hefesto_dualsense4unix.interface.conexoes import html_das_dicas

    painel = dicas.montar([_dica(f"d{i}") for i in range(6)], certos=("Energia do rádio",))
    html = html_das_dicas(painel)
    assert html.count('<section class="cartao-dica') == 4 == dicas.CARTOES_VISIVEIS
    assert "mais-dicas" not in html and "Mais " not in html, "voltou o «Mais N»"
    assert "dicas-certas" not in html and "✓ Energia" not in html, "voltou a linha dos ✓"
    assert html_das_dicas(dicas.montar([])) == "", "sem aviso, o letreiro some"


def test_o_gesto_do_cartao_tem_ate_duas_palavras() -> None:
    m = dicas.Movimento(controle="ap", jogador=2, nome_do_controle="Galactic Purple", de_id="L1",
                        de_nome="Meio", para_id="L2", para_nome="Direita", controles_no_de=4)
    rotulos = [dicas.dica_do_movimento(m).acao.rotulo, dicas.ROTULO_VER_NO_MAPA,
               dicas.ROTULO_IGNORAR, dicas.ROTULO_VOLTAR_A_MOSTRAR, dicas.ROTULO_PAREAR,
               dicas.dica_do_wifi("caiu 2\u00d7", False, "", dicas.AJUSTE).acao.rotulo,
               dicas.dica_do_receptor("teclado", "3 teclas presas", "em 1 h").acao.rotulo]
    miudas = {"a", "o", "e", "de", "da", "do", "no", "na"}
    for rotulo in rotulos:
        palavras = [w for w in rotulo.split() if w.lower() not in miudas]
        assert len(palavras) <= dicas.PALAVRAS_NO_GESTO, rotulo
    assert rotulos[0] == dicas.ROTULO_MOVER == "Mover", "o controle vem pela cor, no título"


def _cena_do_ar() -> dict[str, Any]:
    """Um adaptador com cinco aparelhos, outro vazio, o Wi-Fi em 5 GHz, um receptor e a webcam."""
    lugares = [{"id": "L1", "nome": "Meio"}, {"id": "L2", "nome": "Direita"}]
    aparelhos = [{"id": f"aa:bb:cc:00:00:0{i}", "tipo": "controle", "lugar": "L1", "cor": "#ff5555",
                  "nome": f"C{i}", "conectado": True} for i in range(1, 6)]
    vizinhos = [
        {"id": "25a7:fa07", "tipo": "", "sugestao": "Teclado", "sugestao_tipo": "teclado",
         "lido": "Teclado", "receptor": True, "banda": None, "saude": None},
        {"id": "046d:0825", "tipo": "", "sugestao": "Webcam", "sugestao_tipo": "webcam",
         "lido": "Câmera", "receptor": False, "banda": None, "saude": None},
    ]
    return {"lugares": lugares, "aparelhos": aparelhos, "evitados": [],
            "canais_medidos": {"L1": True, "L2": True}, "vizinhos": vizinhos,
            "wifi": [{"mhz": 5805, "ssid": "casa"}], "portas": []}


def test_cada_linha_do_ar_e_icone_faixa_e_ponto_e_so_o_que_fala_pelo_ar() -> None:
    """Um receptor é uma linha; a webcam não ganha linha; o Wi-Fi de 5 GHz, que não tira canal, não
    ganha linha (decisão de 04/12/2026, no lugar do trilho de 06/10/2026); sem a frase do grupo."""
    html = a08.html_dos_canais(_cena_do_ar())
    linhas = re.findall(r'<div class="ar-linha" data-id="([^"]+)"', html)
    assert linhas.count("25a7:fa07") == 1, linhas
    assert "046d:0825" not in linhas, "a webcam não é rádio"
    wifi = [x for x in linhas if x.startswith("wifi")]
    assert not wifi and "5 GHz" not in html, "a rede de 5 GHz voltou a ganhar linha no mapa"
    assert '<div class="ar-do outros">' in html, "os outros rádios perderam o bloco deles"
    for titulo in ("Outros dispositivos sem fio", "Os outros rádios da casa", "ar-no-titulo"):
        assert titulo not in html, f"o título dos outros rádios voltou: {titulo}"
    assert "dividem o tempo" not in html and "nenhum aparelho no ar" not in html
    assert 'data-grupo="L2"' not in html, "o adaptador sem ninguém no ar ganhou linha"
    assert html.count('class="ar-duas"') == 1, "cinco aparelhos numa entrada vão em duas colunas"
    for nome in ("C1", "Teclado"):
        assert f">{nome}<" not in html, f"o nome {nome} voltou a ser texto da linha"
    assert "ar-regua" not in html and "MHz</span>" not in html
    pontos = re.findall(r'class="ar-selo ([^"]*)"[^>]*title="([^"]*)"', html)
    assert pontos and all(t for _c, t in pontos), pontos
    receptor = re.search(r'data-id="25a7:fa07".*?</div></div>', html, re.S)
    assert receptor and 'data-gesto="receptor-descobrir"' in receptor.group(0)
    assert a08.FAIXA_NAO_DESCOBERTA in receptor.group(0)


def test_o_ponto_verde_diz_tudo_certo_e_o_vermelho_diz_o_problema_so_no_tooltip() -> None:
    bom = faixas_do_ar.Linha(id="x", tipo="controle", nome="X",
                             selo=faixas_do_ar.Selo("boa", "boa 70/79"))
    ruim = faixas_do_ar.Linha(id="y", tipo="wifi", nome="Y", nota="em 24 min",
                              selo=faixas_do_ar.Selo("sofrendo", "caiu 12\u00d7"))
    verde = a08._o_ponto(bom)
    assert 'class="ar-selo boa"' in verde and 'title="Tudo certo"' in verde
    assert 'title="Caiu 12\u00d7 em 24 min"' in a08._o_ponto(ruim)
    assert "></span>" in a08._o_ponto(ruim), "o texto do problema virou letra na linha"


def test_o_mapa_fala_em_frase_e_sem_primeira_pessoa() -> None:
    """O Mapa do ensaio não põe Maiúscula Em Toda Palavra no fim da pintura, e as frases que o
    desenho aprovado reescreveu estão lá (o que o ``emTitulo`` desfaria na tela)."""
    pagina = pagina_do_mapa.pagina()
    assert 'emTitulo(document.querySelector(".pagina"))' not in pagina, (
        "a pintura voltou a pôr maiúscula em toda palavra")
    for frase in ("Leitura de exemplo", "A cadeia", "Já mudei", "Desfazer"):
        assert frase in pagina, frase
    for velha in ("Atualmente Conectado", "Conectado agora", "Não achei", "Eu acho"):
        assert f">{velha}" not in pagina, velha


def _medir() -> str:
    return r"""(function(){
  const r = [];
  for (const e of document.querySelectorAll('*')) {
    const cs = getComputedStyle(e);
    if (/auto|scroll/.test(cs.overflowY) && e.scrollHeight > e.clientHeight + 2
        && e.clientHeight > 80)
      r.push((String(e.className).split(' ')[0] || e.tagName) + ': '
             + (e.scrollHeight - e.clientHeight));
  }
  const d = document.documentElement;
  if (d.scrollHeight > innerHeight + 2) r.push('página: ' + (d.scrollHeight - innerHeight));
  function inteiroNaDica(e) {
    const dono = e.closest('[data-dica],[data-hef-dica],[title]');
    const dica = dono ? (dono.getAttribute('data-dica') || dono.getAttribute('data-hef-dica')
                         || dono.getAttribute('title') || '') : '';
    return dica.includes(e.textContent.trim());
  }
  const corta = [...document.querySelectorAll('button,span,b,label,a,h3,h4,p')].filter(e =>
    e.offsetParent && e.scrollWidth > e.clientWidth + 1
    && getComputedStyle(e).overflow !== 'visible'
    && e.children.length === 0 && e.textContent.trim()
    // a reticência vale quando a dica de quem a contém traz o texto inteiro (16/10, o chip do mapa)
    && !inteiroNaDica(e)).map(e => e.textContent.trim().slice(0, 30));
  const alturas = [...document.querySelectorAll('.cartao-dica')].map(
    c => Math.round(c.getBoundingClientRect().height));
  // o porquê mora no título (a dica da casa no hover), nunca num ⓘ que abre por baixo do cartão
  const semInfo = !document.querySelector('.cartao-dica .cd-info, .cartao-dica .cd-porque');
  const dicaNoTitulo = [...document.querySelectorAll('.cartao-dica h4')].filter(
    h => h.hasAttribute('data-dica') || h.hasAttribute('data-hef-dica')
      || h.hasAttribute('title')).length;
  const aberta = [...document.querySelectorAll('.radio .sala .lugar.aberto')].length;
  return JSON.stringify({rola: r, corta: corta, alturas: alturas, semInfo: semInfo,
                         dicaNoTitulo: dicaNoTitulo,
                         aberta: aberta});
})()"""


def _clicar(seletor: str, n: int = 0) -> str:
    alvo = json.dumps(seletor)
    return (f"(function(){{const b=document.querySelectorAll({alvo})[{n}];"
            f"if(!b){{return 'sem ' + {alvo};}} b.click(); return 'clicou';}})()")


def _pairar(seletor: str, n: int = 0) -> str:
    alvo = json.dumps(seletor)
    return (f"(function(){{const b=document.querySelectorAll({alvo})[{n}];"
            f"if(!b){{return 'sem ' + {alvo};}} const r=b.getBoundingClientRect();"
            f"b.dispatchEvent(new MouseEvent('mousemove', {{bubbles: true, "
            f"clientX: r.left + r.width / 2, clientY: r.top + r.height / 2}}));"
            f"return 'pairou';}})()")


def _sair(seletor: str, n: int = 0) -> str:
    alvo = json.dumps(seletor)
    return (f"(function(){{const b=document.querySelectorAll({alvo})[{n}];"
            f"if(!b){{return 'sem ' + {alvo};}} b.dispatchEvent(new MouseEvent('mouseout', "
            f"{{bubbles: true, relatedTarget: null}})); return 'saiu';}})()")


def _pintar_as_dicas(html: str) -> str:
    return f"String(window.__hef.pintar({json.dumps({'mesa': {'dicas': html}})}))"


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
    """O módulo abre UM WebView por tamanho e carrega nele cada página: o processo de renderização
    nasce uma vez, não uma por caso (~1 s cada). Quem importa só `_no_webkit` não reusa."""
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
    """O WebView e a janela fora da tela deste tamanho; o terceiro valor diz se é para destruir."""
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
        """Chama `seguir` quando o DOM aquietou; no teto, encerra dizendo. Sem espera, na folga."""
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


_PAGINA_DA_ESPERA = (
    '<!doctype html><meta charset="utf-8"><body><div id="e" '
    'style="width:10px;height:10px;background:#888"></div></body>')
_MEXE_O_DOM = ("(function(){let n=1; document.body.dataset.n=n; "
               "const id=setInterval(function(){document.body.dataset.n=++n; "
               "if(n===10){clearInterval(id);}},30); return 'mexeu';})()")
_LE_O_DOM = "document.body.dataset.n"
_ANIMA = ("(function(){const e=document.getElementById('e'); e.style.transition='width 300ms'; "
          "void e.offsetWidth; e.style.width='200px'; return 'anima';})()")
_LE_A_LARGURA = "getComputedStyle(document.getElementById('e')).width"


def _a_pagina_da_espera(tmp_path: Path) -> Path:
    pagina = tmp_path / "espera.html"
    pagina.write_text(_PAGINA_DA_ESPERA, encoding="utf-8")
    return pagina


@pytest.mark.parametrize(("mexe", "le", "chegou"), [(_MEXE_O_DOM, _LE_O_DOM, "10"),
                                                    (_ANIMA, _LE_A_LARGURA, "200px")],
                         ids=("dom-que-muda", "transicao"))
def test_a_espera_por_condicao_so_solta_o_passo_com_o_dom_quieto(
        tmp_path: Path, mexe: str, le: str, chegou: str) -> None:
    """Prova da D-1610-A-REGUA-DE-TELA-ESPERA-PELO-DOM-QUIETO."""
    lidas = _no_webkit(_a_pagina_da_espera(tmp_path), (400, 300), [mexe, le])
    assert lidas[1] == chegou, f"o passo seguinte leu {lidas[1]!r} no meio do movimento"


@pytest.mark.parametrize(("mexe", "le", "chegou"), [(_MEXE_O_DOM, _LE_O_DOM, "10"),
                                                    (_ANIMA, _LE_A_LARGURA, "200px")],
                         ids=("dom-que-muda", "transicao"))
def test_mordida_sem_a_espera_o_passo_seguinte_le_no_meio_do_movimento(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mexe: str, le: str, chegou: str) -> None:
    """Arrancada a espera, a leitura sai na primeira folga e vê o meio: a régua de cima morde."""
    monkeypatch.setattr(sys.modules[__name__], "ESPERA_POR_CONDICAO", False)
    lidas = _no_webkit(_a_pagina_da_espera(tmp_path), (400, 300), [mexe, le])
    assert lidas[1] != chegou, "a mordida não mordeu: sem a espera a leitura já chegava ao fim"


def test_o_modulo_reusa_o_mesmo_webview_para_cada_pagina_do_mesmo_tamanho(tmp_path: Path) -> None:
    pagina = _a_pagina_da_espera(tmp_path)
    assert _REUSANDO[0], "a fixture de módulo não ligou o reuso"
    _no_webkit(pagina, (410, 310), ["'um'"])
    primeiro = _ABERTOS[(410, 310)]
    _no_webkit(pagina, (410, 310), ["'dois'"])
    assert _ABERTOS[(410, 310)] is primeiro and len(_ABERTOS) >= 1
    _no_webkit(pagina, (420, 310), ["'três'"])
    assert _ABERTOS[(410, 310)] is primeiro, "um tamanho novo não tira o que já estava aberto"
    assert (420, 310) in _ABERTOS


def test_o_processo_web_que_morre_no_meio_recarrega_a_pagina_uma_vez(tmp_path: Path) -> None:
    """A-REGUA-DA-CONEXOES-ESPERA-PELO-PROGRESSO-01. MORDIDA: sem ouvir o `web-process-terminated`,
    a régua espera até o `SEM_PROGRESSO_S` e reprova com «sem progresso»."""
    from gi.repository import WebKit2

    tamanho = (430, 310)
    view, _janela, _destruir = _a_view_de(tamanho)
    matou: list[int] = []

    def matar(v: Any, evento: Any) -> None:
        if evento == WebKit2.LoadEvent.FINISHED and not matou:
            matou.append(1)
            v.terminate_web_process()

    ligacao = view.connect("load-changed", matar)
    try:
        lidas = _no_webkit(_a_pagina_da_espera(tmp_path), tamanho, [_MEXE_O_DOM, _LE_O_DOM])
    finally:
        view.disconnect(ligacao)
    assert matou, "o processo web não foi morto: a prova não provou nada"
    assert lidas == ["mexeu", "10"], lidas


def test_o_dom_que_nunca_aquieta_reprova_dizendo_e_nao_mede_no_meio(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """MORDIDA: devolver o teto que solta o passo calado faz esta régua não reprovar."""
    monkeypatch.setattr(sys.modules[__name__], "TETO_DA_ESPERA_S", 1.0)
    pagina = tmp_path / "inquieta.html"
    pagina.write_text(_PAGINA_DA_ESPERA.replace(
        "</body>", "<script>setInterval(function(){document.body.dataset.t=Date.now();},10);"
                   "</script></body>"), encoding="utf-8")
    with pytest.raises(AssertionError, match="o DOM não aquietou em 1 s"):
        _no_webkit(pagina, (440, 310), [_LE_O_DOM])


_VISTAS: dict[int, dict[str, Any]] = {}


def _vistas(largura: int) -> dict[str, Any]:
    """As sete vistas de uma largura: Gestão, o título pairado, Tudo certo, Rádio, adaptador
    aberto, Mapa, Sugestões e Adicionar."""
    if largura not in _VISTAS:
        from hefesto_dualsense4unix.interface.conexoes import html_das_dicas

        tamanho = (largura, LARGURAS[largura])
        a08_pagina = onde.pagina("08-conexoes.html", publicado=not A_08_NO_ENSAIO)
        lidas = _no_webkit(a08_pagina, tamanho, [
            _medir(), _pairar(".cartao-dica h4", 1), _medir(),
            _sair(".cartao-dica h4", 1), _pintar_as_dicas(html_das_dicas(dicas.montar([]))),
            _medir(), _clicar('label[for="cx8-3"]'), _medir(),
            "(function(){const l=[...document.querySelectorAll('.lugar .abre-lugar')];"
            "if(!l.length) return 'sem caixa'; l[l.length-1].click(); return 'clicou';})()",
            _medir()])
        mapa_pagina = onde.pagina(pagina_do_mapa.DESTINO.name, publicado=not MAPA_NO_ENSAIO)
        mapa = _no_webkit(mapa_pagina, tamanho, [
            _medir(), _clicar('.modo[data-vista="ideal"]'), _medir(),
            _clicar('.modo[data-vista="mao"]'), _medir()])
        _VISTAS[largura] = {"gestao": lidas[0], "porque": lidas[2], "certo": lidas[5],
                            "radio": lidas[7], "adaptador": lidas[9], "mapa": mapa[0],
                            "sugestoes": mapa[2], "adicionar": mapa[4]}
    return _VISTAS[largura]


@pytest.mark.parametrize("largura", sorted(LARGURAS))
def test_nenhuma_vista_rola_na_vertical_nem_corta_texto(largura: int) -> None:
    """As 21 vistas (sete por largura e o título pairado), sem corte e sem rolagem da página.

    D-2111-A-FALA-DA-FALTA-DA-PONTE-CABE-EM-TODA-LARGURA: a frase da ponte cabe a 1272 px.
    O desenho 2A de 02/12/2026 abre todas as caixas, uma embaixo da outra: com os três
    adaptadores da cena, a seção do Rádio rola no miolo, e só nele; nenhuma outra vista rola.
    """
    vistas = _vistas(largura)
    caixas = vistas["radio"]["aberta"]
    assert caixas >= 2, "as caixas não nasceram abertas: o desenho 2A as quer todas abertas"
    assert vistas["adaptador"]["aberta"] == caixas - 1, "a seta não fechou só a própria caixa"
    rolam = {nome: [r for r in v["rola"]
                    if not (nome in VISTAS_DO_RADIO and r.startswith("miolo: "))]
             for nome, v in vistas.items()}
    rolam = {nome: r for nome, r in rolam.items() if r}
    assert not rolam, f"a {largura} px rolam: {rolam}"
    cortam = {nome: v["corta"] for nome, v in vistas.items() if v["corta"]}
    assert not cortam, f"a {largura} px cortam texto: {cortam}"


APELIDO_DE_38_LETRAS = "Adaptador da sala de estar perto da TV"
PERTO, LONGE = "aa:bb:cc:00:00:0a", "aa:bb:cc:00:00:0b"


def _a_sala_com_o_apelido_longo() -> str:
    """Três controles num adaptador e o segundo adaptador com o apelido de 38 letras: a linha
    que sobra ouve «Cabe em <apelido>»."""
    linhas = [{"id": f"aabbcc0000{n:02x}", "tipo": "controle", "lugar": PERTO,
               "pede_ponte": True, "ponte": None, "rotulo": f"Player {n}", "nome": "",
               "esperando": False, "hz_mov": 150.0, "sinal": -40, "mic": False}
              for n in range(3)]
    cena = {"aparelhos": linhas,
            "lugares": [{"id": e, "nome": nome, "entrada": "Entrada", "lugar": e, "hub": False}
                        for e, nome in ((PERTO, ""), (LONGE, APELIDO_DE_38_LETRAS))]}
    return a08.campos_da_secao(cena)["radio-sala"]


_ABRIR_A_CAIXA_FECHADA = (
    "(function(){const l=document.querySelector('.radio .sala .lugar');"
    "if(!l){return 'sem caixa';} if(!l.classList.contains('aberto')){"
    "l.querySelector('.abre-lugar').click();} return 'aberta';})()")

_LER_AS_FRASES_DA_FALTA = r"""JSON.stringify([...document.querySelectorAll('.radio .linha .falta')]
  .filter(e => e.offsetParent).map(e => {
    const dono = e.closest('[data-dica],[data-hef-dica],[title]');
    const cs = getComputedStyle(e);
    return {texto: e.textContent.trim(), corta: e.scrollWidth > e.clientWidth + 1,
            reticencia: cs.textOverflow === 'ellipsis' && cs.overflowX === 'hidden'
                        && cs.whiteSpace === 'nowrap',
            dica: dono ? (dono.getAttribute('data-dica') || dono.getAttribute('data-hef-dica')
                          || dono.getAttribute('title') || '') : ''};
  }))"""


@pytest.mark.parametrize("largura", sorted(LARGURAS))
def test_a_frase_da_ponte_cortada_traz_o_apelido_inteiro_na_dica(
    monkeypatch: pytest.MonkeyPatch, largura: int,
) -> None:
    """D-2111-A-FRASE-DA-PONTE-CORTADA-GUARDA-O-NOME-NA-DICA: no WebKit, a frase «Cabe em
    <apelido de 38 letras>» só corta com reticência, e em toda largura a dica da frase abre com
    a frase inteira. Na linha de cinco colunas de 02/12/2026 a frase cabe inteira a 1272 px."""
    monkeypatch.setattr(a08, "OPCAO_DA_FALTA", "a")
    monkeypatch.setattr(a08, "PONTES_POR_ADAPTADOR", 2)
    sala = _a_sala_com_o_apelido_longo()
    lidas = _no_webkit(onde.pagina("08-conexoes.html"), (largura, LARGURAS[largura]), [
        f"String(window.__hef.pintar({json.dumps({'mesa': {'radio-sala': sala}})}))",
        _clicar('label[for="cx8-3"]'), _ABRIR_A_CAIXA_FECHADA, _LER_AS_FRASES_DA_FALTA])
    assert lidas[1:3] == ["clicou", "aberta"], lidas[1:3]
    frases = [f for f in json.loads(lidas[3]) if f["texto"].endswith(APELIDO_DE_38_LETRAS)]
    assert len(frases) == 1, f"a {largura} px a frase do apelido não aparece: {lidas[3]}"
    [frase] = frases
    assert frase["reticencia"], (
        f"a {largura} px a frase que não couber some sem reticência: {frase}")
    assert frase["dica"].startswith(f"{frase['texto']}. "), (
        f"a {largura} px a frase cortada perde o nome do lugar: a dica é {frase['dica']!r}")


@pytest.mark.parametrize("largura", sorted(LARGURAS))
def test_os_cartoes_tem_a_mesma_altura_e_o_porque_nao_estica_os_vizinhos(largura: int) -> None:
    vistas = _vistas(largura)
    antes, depois = vistas["gestao"]["alturas"], vistas["porque"]["alturas"]
    assert antes and len(set(antes)) == 1, f"os cartões nascem de alturas diferentes: {antes}"
    assert antes == depois, f"pairar no título mudou a altura dos cartões: {antes} → {depois}"
    assert vistas["porque"]["semInfo"], "o cartão voltou a ter o ⓘ: o porquê é a dica do título"
    assert vistas["porque"]["dicaNoTitulo"] >= 1, "nenhum título de cartão leva o porquê no hover"
    assert vistas["certo"]["alturas"] == [], "o «Tudo certo» ainda tem cartão"


TETO_DE_EXTERNOS = 4
ALTURA_DA_LINHA_DO_EXTERNO = 30


def _medir_os_externos() -> str:
    return r"""(function(){
  const r = [];
  for (const e of document.querySelectorAll('*')) {
    const cs = getComputedStyle(e);
    if (/auto|scroll/.test(cs.overflowY) && e.scrollHeight > e.clientHeight + 2
        && e.clientHeight > 80)
      r.push((String(e.className).split(' ')[0] || e.tagName) + ': '
             + (e.scrollHeight - e.clientHeight));
  }
  const d = document.documentElement;
  if (d.scrollHeight > innerHeight + 2) r.push('página: ' + (d.scrollHeight - innerHeight));
  const linhas = [...document.querySelectorAll('.ext-linha')];
  const alturas = linhas.map(x => Math.round(x.getBoundingClientRect().height));
  // o que passa da borda direita da linha (a lista da cor que escapa para fora do cartão)
  const sobra = linhas.map(x => { const b = x.getBoundingClientRect(); let m = 0;
    for (const c of x.children)
      m = Math.max(m, Math.round(c.getBoundingClientRect().right - b.right));
    return m; });
  const largas = linhas.filter(x => x.hasAttribute('data-larga')).length;
  return JSON.stringify({rola: r, alturas: alturas, sobra: sobra, largas: largas});
})()"""


def _os_externos(quantos: int, com_aviso: int = 0) -> list[dict[str, Any]]:
    """Controles externos de mentira (faixa forjada `aa:bb:cc`); os primeiros `com_aviso` são
    Nintendo pelo rádio, que é o único que traz a frase longa do `hid-nintendo`."""
    nomes = ["Pro Controller", "Xbox 360 Controller", "8BitDo Pro 2", "Controle genérico"]
    saida = []
    for i in range(quantos):
        nintendo = i < com_aviso
        saida.append({"name": nomes[i], "vid": "057e" if nintendo else "2dc8",
                      "pid": "2009" if nintendo else "6003", "bus": "bluetooth",
                      "uniq": f"aa:bb:cc:00:00:{0x31 + i:02x}", "driver": "hid-generic",
                      "player_slot": 3 + i})
    return saida


_VISTAS_DOS_EXTERNOS: dict[int, dict[str, Any]] = {}


def _vistas_dos_externos(largura: int) -> dict[str, Any]:
    """Duas, quatro e quatro-com-aviso externos, TODOS com cor, botões e chave declarados (o pior
    caso: a linha ganha o desenho dos botões). A linha vem da saída do gerador, nunca de HTML
    escrito no teste."""
    if largura not in _VISTAS_DOS_EXTERNOS:
        from unittest import mock

        from hefesto_dualsense4unix.interface import mesa_viva
        from hefesto_dualsense4unix.interface.pacotes import Contexto
        from hefesto_dualsense4unix.utils.maquina import MaquinaConfig

        declarados = MaquinaConfig.model_validate({"controles": {
            f"aabbcc0000{0x31 + i:02x}": {"modo": "xinput", "botoes": "nintendo",
                                          "cor": "Cosmic Red"}
            for i in range(TETO_DE_EXTERNOS)}})

        def _pintar(quantos: int, com_aviso: int = 0) -> str:
            ctx = Contexto(state={"connected": True}, mesa=[], conectados=[],
                           externos=_os_externos(quantos, com_aviso))
            html = a08._html_dos_externos(ctx)
            return f"String(window.__hef.pintar({json.dumps({'mesa': {'externos-lista': html}})}))"

        with mock.patch.object(mesa_viva, "_declaracao_do_disco", lambda: declarados):
            passos = [_pintar(2), _medir_os_externos(), _pintar(TETO_DE_EXTERNOS),
                      _medir_os_externos(), _pintar(TETO_DE_EXTERNOS, 2), _medir_os_externos()]
        lidas = _no_webkit(onde.pagina("08-conexoes.html"), (largura, LARGURAS[largura]), passos)
        _VISTAS_DOS_EXTERNOS[largura] = {"dois": lidas[1], "quatro": lidas[3],
                                         "quatro_com_aviso": lidas[5]}
    return _VISTAS_DOS_EXTERNOS[largura]


@pytest.mark.parametrize("largura", sorted(LARGURAS))
def test_com_externos_a_conexoes_nao_rola_e_a_linha_nao_passa_de_30_px(largura: int) -> None:
    """O teto de externos cabe sem rolagem vertical, a linha do externo fica em até 30 px e nada da
    linha escapa pela direita (a 1272 px a fileira de dois divide só 589 px)."""
    for nome, vista in _vistas_dos_externos(largura).items():
        esperados = {"dois": 2, "quatro": TETO_DE_EXTERNOS,
                     "quatro_com_aviso": TETO_DE_EXTERNOS}[nome]
        assert len(vista["alturas"]) == esperados, f"{nome}: o gerador não desenhou os externos"
        assert not vista["rola"], f"a {largura} px, com {nome} externos, rola: {vista['rola']}"
        assert max(vista["alturas"]) <= ALTURA_DA_LINHA_DO_EXTERNO, (
            f"a linha do externo passou de {ALTURA_DA_LINHA_DO_EXTERNO} px: {vista['alturas']}")
        assert not any(vista["sobra"]), (
            f"a {largura} px a linha vaza pela direita: {vista['sobra']}")


@skip_sem_gi_real
@pytest.mark.parametrize("largura", sorted(LARGURAS))
def test_so_o_externo_com_o_aviso_do_nintendo_pede_a_fileira_inteira(largura: int) -> None:
    """A frase longa do `hid-nintendo` (Nintendo pelo rádio) atravessa as quatro colunas; os outros
    dividem a fileira com um vizinho."""
    vistas = _vistas_dos_externos(largura)
    assert vistas["quatro"]["largas"] == 0, "sem aviso nenhuma linha pede a fileira inteira"
    assert vistas["quatro_com_aviso"]["largas"] == 2, "só os dois Nintendo pelo rádio atravessam"


_AS_CINCO_MEDIDAS = r"""JSON.stringify([...document.querySelectorAll(
    '.radio .aparelhos .linha')].filter(l => l.querySelector(':scope > .features:not(.solta)')
    && l.querySelector(':scope > .menu-da-linha') && l.offsetParent).map(l => {
  const cols = [...l.querySelectorAll(':scope > .features > *')].slice(0, 5)
    .map(c => c.getBoundingClientRect());
  const x = l.querySelector(':scope > .menu-da-linha').getBoundingClientRect();
  return {larguras: cols.map(c => Math.round(c.width)),
          sobra: Math.round(x.left - cols[cols.length - 1].right)};
}))"""


def test_as_cinco_medidas_dividem_a_largura_ate_o_x() -> None:
    """As cinco medidas de cada controle dividem a largura da linha até o X, iguais entre si
    (AS-CINCO-MEDIDAS-DE-CADA-CONTROLE-OCUPAM-A-LARGURA-DA-LINHA-01, proposta A de 04/12/2026).

    MORDIDA (04/12/2026, md5 conferido): com o ``repeat(5,minmax(70px,100px)) minmax(0,1fr)`` de
    antes no desenho que o ``aba08.py`` gera, sobra espaço entre a última medida e o X: reprova."""
    linhas = json.loads(_no_webkit(RAIZ / "mockup" / "08-conexoes.html", (1900, LARGURAS[1900]),
                                   [_clicar('label[for="cx8-3"]'), _AS_CINCO_MEDIDAS])[1])
    assert linhas, "nenhuma linha de controle com as cinco medidas no Rádio"
    for linha in linhas:
        assert max(linha["larguras"]) - min(linha["larguras"]) <= 2, linha
        assert linha["sobra"] <= 30, f"as medidas ficam presas à esquerda: {linha}"
