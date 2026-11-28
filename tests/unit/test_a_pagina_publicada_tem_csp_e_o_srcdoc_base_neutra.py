"""A página publicada tem CSP e o ``srcdoc`` da extensão tem base neutra
(A-PAGINA-PUBLICADA-TEM-CSP-E-O-SRCDOC-BASE-NEUTRA-01).

Medido em 28/11/2026 no WebKit2 4.1 (2.52), ``xvfb-run``, lar de mentira:

- ``document.baseURI`` dentro do ``srcdoc`` da extensão devolvia o ``file://`` da página de cima;
  com ``<base href="about:srcdoc">`` antes da CSP devolve ``about:srcdoc``, e o ``base-uri 'none'``
  da CSP fecha o ``<base>`` que a extensão tentar pôr depois;
- um ``<img onerror>`` pintado por ``innerHTML`` numa página sem CSP manda gesto à ponte (o selo do
  quadro de cima o deixa passar); com a CSP da página ele não manda;
- um ``script-src`` por hash ou nonce calava também o roteiro da extensão (o ``srcdoc`` herda a
  política do documento de cima): por isso o ``script-src`` fica ``'unsafe-inline'`` e quem fecha
  o atributo é o ``script-src-attr``, que só deixa passar, por hash, os textos dos manipuladores
  que a página traz (e os que a janela pinta depois);
- o ``javascript:`` num ``<a>`` pintado segue passando (precisa de clique, e o ``script-src``
  precisa do ``'unsafe-inline'``); fica dito em vez de fingido.

Decisão pelo padrão: D-2811-A-CSP-DA-PAGINA-FECHA-O-ATRIBUTO-E-DEIXA-O-QUADRO-DA-EXTENSAO
(a extensão que a pessoa usa continua funcionando; o que a janela pinta não manda gesto por
atributo de evento).

MORDIDAS (28/11/2026, executadas sobre a cura e devolvidas, md5 conferido):

- sem o ``<base>`` do ``documento_da_pagina``: ``test_o_srcdoc_diz_about_srcdoc``;
- o ``com_a_csp`` devolvendo o documento sem a ``<meta>``:
  ``test_o_img_onerror_pintado_nao_manda_gesto``;
- sem o ``com_a_csp`` no ``com_a_base``: ``test_a_csp_da_pagina_tem_a_forma``;
- ``base-uri 'none'`` no lugar de ``base-uri about:``: ``test_o_srcdoc_diz_about_srcdoc``;
- o ``script-src-attr`` sem os hashes dos manipuladores:
  ``test_o_manipulador_da_pagina_segue_valendo``;
- sem a lista de permissão nos roteiros: ``test_o_selo_so_vale_na_pasta_das_paginas``.

AS-PAGINAS-DO-MAPA-TEM-CSP-E-A-PORTA-DIZ-A-HERANCA-01 (28/11/2026, mesmas condições):

- o ``pagina_com_a_csp`` sem o ``com_a_csp``:
  ``test_o_mapa_das_portas_do_mockup_sai_do_gerador_com_a_csp``;
- a ``<meta>`` da CSP fora de ``mockup/mapa-do-radio.html`` ou de ``mockup/mapa-das-portas.html``:
  ``test_a_pagina_gerada_traz_a_csp_com_todos_os_manipuladores`` da página;
- a frase da herança fora de ``porta-das-modificacoes.md``: ``test_a_porta_diz_a_heranca_da_csp``.
- o ``script-src`` de cima com ``'strict-dynamic'`` e nonce (o roteiro da extensão calado):
  ``test_o_evento_ligado_pelo_script_da_extensao_roda_sob_a_csp``.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.conftest import exigir_gi_real

exigir_gi_real("A-PAGINA-PUBLICADA-TEM-CSP-E-O-SRCDOC-BASE-NEUTRA-01")

from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from hefesto_dualsense4unix.interface import janela as jn
from hefesto_dualsense4unix.interface.folha_da_casa import CLASSE_DA_ESPERA

RAIZ = Path(__file__).resolve().parents[2]
INTERFACE = RAIZ / "src/hefesto_dualsense4unix/interface"
if str(INTERFACE) not in sys.path:
    sys.path.insert(0, str(INTERFACE))
import monta

PAGINAS = sorted(p.name for p in (RAIZ / "mockup").glob("*.html")
                 if p.name[:2].isdigit() or p.name in ("calibrar-sensores.html",
                                                       "mapa-do-controle.html",
                                                       "mapa-das-portas.html",
                                                       "mapa-do-radio.html"))

_CSP = re.compile(r'<meta id="csp-da-pagina" http-equiv="Content-Security-Policy" '
                  r'content="([^"]*)">')

pytestmark = pytest.mark.skipif(
    shutil.which("xvfb-run") is None,
    reason="sem `xvfb-run` a janela nasceria na tela de quem roda",
)

_FILHO = textwrap.dedent(
    r"""
    import json, pathlib, sys
    from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
    from hefesto_dualsense4unix.interface import janela as jn
    from hefesto_dualsense4unix.interface import monta
    from gi.repository import GLib, Gtk, WebKit2

    pasta, modo = pathlib.Path(sys.argv[1]), sys.argv[2]
    relato = []
    recusas = []

    EXT = {
        "base": "<script>hefesto.enviar({baseURI: document.baseURI})</script>",
        "base-da-extensao": "<base href='http://127.0.0.1:9/x/'><script>"
                            "hefesto.enviar({baseURI: document.baseURI})</script>",
        "ancora": "<a id=a href='#aqui'>x</a><script>document.getElementById('a').click();"
                  "hefesto.enviar({baseURI: document.baseURI, hash: location.hash})</script>",
        "fala": "<script>hefesto.enviar({oi: 1})</script>",
        "manipulador": "<button id=b onclick=\"hefesto.enviar({clicou: 1})\">x</button>"
                       "<script>document.getElementById('b').click()</script>",
        "por-script": "<button id=b>x</button><button id=c>y</button><script>"
                      "document.getElementById('b').addEventListener('click',"
                      "function(){hefesto.enviar({ouvinte: 1})});"
                      "document.getElementById('c').onclick="
                      "function(){hefesto.enviar({propriedade: 1})};"
                      "document.getElementById('b').click();"
                      "document.getElementById('c').click()</script>",
    }

    def da_pagina(m):
        relato.append((m.get("gesto"), m))

    def abrir(alvo, pasta_da_ponte, esperar=2500, **kw):
        ponte = jn.PonteDaTela(ao_receber=da_pagina, ao_recusar=lambda a, b: recusas.append(a),
                               folha=None, tema_de_cores=None, meu_css="",
                               pasta=pasta_da_ponte, **kw)
        ponte.ucm.add_script(WebKit2.UserScript(
            "window.__viol=[];document.addEventListener('securitypolicyviolation',"
            "function(e){window.__viol.push(e.violatedDirective+'|'+e.blockedURI)});",
            WebKit2.UserContentInjectedFrames.TOP_FRAME,
            WebKit2.UserScriptInjectionTime.START, None, None))
        janela = Gtk.OffscreenWindow()
        janela.add(ponte.view)
        janela.set_default_size(1280, 800)
        janela.show_all()
        ponte.view.load_uri(alvo.as_uri())
        return ponte

    def esperar(ms, parar=None):
        laco = GLib.MainLoop()
        fontes = [GLib.timeout_add(ms, lambda: laco.quit() or False)]
        if parar is not None:
            parar.append(lambda depois=0: fontes.append(
                GLib.timeout_add(depois or 1, lambda: laco.quit() or False)))
        laco.run()
        for f in fontes:
            GLib.source_remove(f) if GLib.MainContext.default().find_source_by_id(f) else None

    def perguntar(ponte, js):
        saida = []
        laco = GLib.MainLoop()
        ponte.perguntar(js, lambda r, e: (saida.append(r), laco.quit()))
        fonte = GLib.timeout_add(8000, lambda: laco.quit() or False)
        laco.run()
        if GLib.MainContext.default().find_source_by_id(fonte):
            GLib.source_remove(fonte)
        return saida[0] if saida else None

    def falar(js):
        return ("window.webkit.messageHandlers.hefesto.postMessage(JSON.stringify(" + js + "));")

    def documento_de_prova(corpo, com_csp=True):
        doc = ("<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'><title>Prova</title>"
               "</head><body>" + corpo + "</body></html>")
        if com_csp:
            doc = monta.com_a_csp(doc)
        return doc

    if modo.startswith("ext-"):
        area = exp.pagina_html("toque", exp.PaginaDaJanela(EXT[modo[4:]], "Prova", 120))
        alvo = pasta / "07-lancadores.html"
        alvo.write_text(documento_de_prova(
            f"<div id='mod-janela'>{area}</div><script>{exp.SCRIPT_DA_PAGINA}</script>"),
            encoding="utf-8")
        abrir(alvo, pasta)
        esperar(3000)
        print("FIM " + json.dumps(relato), flush=True)
    elif modo in ("pintada", "pintada-sem-csp"):
        post = "window.webkit.messageHandlers.hefesto.postMessage"
        marcado = (
            "<img src='data:image/png;base64,AAAA' onerror=\"" + post
            + "(JSON.stringify({gesto:'injetado'}))\">"
            "<a id=ja href=\"javascript:" + post
            + "(JSON.stringify({gesto:'javascript-url'}))\">x</a>"
            "<div class=t><input id=i type=range min=0 max=100 value=7 oninput=\""
            + exp.NUMERO_DO_LIVRE + "\"><output id=o>7</output></div>")
        pinta = (
            "var alvo=document.getElementById('alvo');alvo.innerHTML=" + json.dumps(marcado) + ";"
            "var i=document.getElementById('i');i.value=42;"
            "i.dispatchEvent(new Event('input',{bubbles:true}));"
            "document.getElementById('ja').click();"
        )
        relata = falar("{gesto:'relato', saida: document.getElementById('o').textContent, "
                       "viol: window.__viol}")
        doc = documento_de_prova(
            "<div id=alvo></div><script>" + pinta + "</script><script>setTimeout(function(){"
            + relata + "},800)</script>", com_csp=(modo == "pintada"))
        alvo = pasta / "07-lancadores.html"
        alvo.write_text(doc, encoding="utf-8")
        abrir(alvo, pasta)
        esperar(3000)
        print("FIM " + json.dumps(relato), flush=True)
    elif modo == "tabs":
        achados = {}
        for nome in sys.argv[3:]:
            origem = pasta / nome
            ponte = abrir(origem, origem.parent)
            parar = []
            ponte.view.connect("load-changed", lambda v, ev: ev == WebKit2.LoadEvent.FINISHED
                               and parar[0](1200))
            esperar(25000, parar)
            achados[nome] = perguntar(ponte, "JSON.stringify({v: window.__viol, "
                                      "t: document.title, j: !!window.hefesto === false})")
            ponte.view.destroy()
        print("FIM " + json.dumps(achados), flush=True)
    elif modo == "selo":
        dentro = pasta / "Páginas do Hefesto"
        dentro.mkdir()
        fora = pasta / "fora"
        fora.mkdir()
        for p in (dentro, fora):
            (p / "a.html").write_text(
                "<!doctype html><title>a</title><body><script>" +
                falar("{gesto:'oi', onde: location.pathname.split('/').slice(-2)[0]}") +
                "</script></body>", encoding="utf-8")
        resultado = {}
        for nome, p in (("dentro", dentro), ("fora", fora)):
            relato.clear(); recusas.clear()
            ponte = abrir(p / "a.html", dentro, esperar_a_pintura=True)
            esperar(1500)
            classe = perguntar(ponte, "document.documentElement.className")
            resultado[nome] = {"gestos": [r[0] for r in relato], "recusas": len(recusas),
                               "classe": classe}
            ponte.view.destroy()
        print("FIM " + json.dumps(resultado), flush=True)
    """
)


@pytest.fixture
def lar() -> Iterator[Path]:
    pasta = Path(tempfile.mkdtemp(prefix="csp-"))
    yield pasta
    shutil.rmtree(pasta, ignore_errors=True)


def _ambiente_do_lar(lar: Path) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items()
           if k not in {"DISPLAY", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "PULSE_SERVER",
                        "PIPEWIRE_REMOTE", "HEFESTO_SEM_JANELA", "HEFESTO_NA_TELA",
                        "http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"}}
    env.update(
        HOME=str(lar), XDG_CONFIG_HOME=str(lar / "c"), XDG_DATA_HOME=str(lar / "d"),
        XDG_STATE_HOME=str(lar / "s"), XDG_CACHE_HOME=str(lar / "k"),
        XDG_RUNTIME_DIR=str(lar / "r"), GDK_BACKEND="x11", no_proxy="*",
        DBUS_SYSTEM_BUS_ADDRESS=f"unix:path={lar / 'r' / 'sem-barramento'}",
        HEFESTO_BROKER_SOCKET=str(lar / "r" / "sem-broker.sock"),
        PYTHONPATH=f"{RAIZ / 'src'}:{INTERFACE}", PYTHONDONTWRITEBYTECODE="1",
        PYTHONUNBUFFERED="1",
    )
    for pasta in ("c", "d", "s", "k", "r", "telas"):
        (lar / pasta).mkdir(exist_ok=True)
    (lar / "r").chmod(0o700)
    return env


def _abrir(lar: Path, modo: str, *extra: str, pasta: Path | None = None) -> object:
    script = lar / "filho.py"
    script.write_text(_FILHO, encoding="utf-8")
    feito = subprocess.run(
        ["xvfb-run", "-a", "-s", "-screen 0 1280x800x24", sys.executable, str(script),
         str(pasta or lar / "telas"), modo, *extra],
        env=_ambiente_do_lar(lar), capture_output=True, text=True, timeout=240, check=False)
    linhas = [x for x in feito.stdout.splitlines() if x.startswith("FIM ")]
    assert linhas, f"o filho não terminou: rc {feito.returncode}\n{feito.stderr[-2000:]}"
    return json.loads(linhas[-1][4:])


def _dados(relato: object) -> list[dict[str, object]]:
    assert isinstance(relato, list)
    saida = []
    for gesto, m in relato:
        if gesto == exp.GESTO_DA_PAGINA:
            saida.append(json.loads(m["valor"])["dados"])
    return saida


def test_o_srcdoc_diz_about_srcdoc(lar: Path) -> None:
    dados = _dados(_abrir(lar, "ext-base"))
    assert dados == [{"baseURI": "about:srcdoc"}], dados


def test_o_base_da_extensao_nao_muda_a_base(lar: Path) -> None:
    dados = _dados(_abrir(lar, "ext-base-da-extensao"))
    assert dados == [{"baseURI": "about:srcdoc"}], dados


def test_a_ancora_do_proprio_documento_segue_valendo(lar: Path) -> None:
    dados = _dados(_abrir(lar, "ext-ancora"))
    assert dados == [{"baseURI": "about:srcdoc", "hash": "#aqui"}], dados


def test_a_extensao_segue_falando_sob_a_csp_da_pagina(lar: Path) -> None:
    assert _dados(_abrir(lar, "ext-fala")) == [{"oi": 1}]


def test_o_manipulador_de_atributo_da_extensao_herda_o_fechamento(lar: Path) -> None:
    """O custo medido: o ``srcdoc`` herda o ``script-src-attr`` do documento de cima, e o
    ``onclick`` escrito no HTML da extensão não roda (``addEventListener`` e ``.onclick =``
    rodam). Se um dia o WebKit parar de herdar, este teste acusa e a decisão se revê.

    D-2811-A-PAGINA-DA-EXTENSAO-LIGA-EVENTO-POR-SCRIPT: a CSP de cima fica, e a porta diz à
    extensão que a página liga os eventos pelo script (``test_a_porta_diz_a_heranca_da_csp``)."""
    dados = _dados(_abrir(lar, "ext-manipulador"))
    assert dados == [], f"o manipulador da extensão passou a valer: {dados}"


def test_o_evento_ligado_pelo_script_da_extensao_roda_sob_a_csp(lar: Path) -> None:
    """D-2811-A-PAGINA-DA-EXTENSAO-LIGA-EVENTO-POR-SCRIPT: o caminho que a porta manda seguir
    vale no ``srcdoc`` sob a CSP de cima: ``addEventListener`` e ``elemento.onclick = …``."""
    dados = _dados(_abrir(lar, "ext-por-script"))
    assert dados == [{"ouvinte": 1}, {"propriedade": 1}], dados


def test_o_img_onerror_pintado_nao_manda_gesto(lar: Path) -> None:
    relato = _abrir(lar, "pintada")
    assert isinstance(relato, list)
    gestos = [g for g, _v in relato]
    assert "injetado" not in gestos, relato
    assert "relato" in gestos, relato


def test_o_manipulador_da_pagina_segue_valendo(lar: Path) -> None:
    relato = _abrir(lar, "pintada")
    assert isinstance(relato, list)
    dito = next(m for g, m in relato if g == "relato")
    assert dito["saida"] == "42", dito
    assert any(x.startswith("script-src-attr") for x in dito["viol"]), dito


def test_o_instrumento_morde_sem_a_csp_o_img_onerror_manda_gesto(lar: Path) -> None:
    relato = _abrir(lar, "pintada-sem-csp")
    assert isinstance(relato, list)
    assert "injetado" in [g for g, _v in relato], relato


def test_o_javascript_pintado_segue_passando_e_fica_dito(lar: Path) -> None:
    relato = _abrir(lar, "pintada")
    assert isinstance(relato, list)
    assert "javascript-url" in [g for g, _v in relato], relato


def test_o_selo_so_vale_na_pasta_das_paginas(lar: Path) -> None:
    fim = _abrir(lar, "selo")
    assert isinstance(fim, dict)
    assert fim["dentro"]["gestos"] == ["oi"] and fim["dentro"]["recusas"] == 0, fim
    assert CLASSE_DA_ESPERA in fim["dentro"]["classe"], fim
    assert fim["fora"]["gestos"] == [] and fim["fora"]["recusas"] == 1, fim
    assert CLASSE_DA_ESPERA not in fim["fora"]["classe"], fim


def test_as_paginas_publicaveis_abrem_sem_violar_a_csp(lar: Path) -> None:
    achados = _abrir(lar, "tabs", *PAGINAS, pasta=RAIZ / "mockup")
    assert isinstance(achados, dict) and set(achados) == set(PAGINAS), achados
    sem_titulo = [n for n, v in achados.items() if not json.loads(v)["t"]]
    assert sem_titulo == [], f"a página nem carregou: {sem_titulo}"
    violacoes = {n: json.loads(v)["v"] for n, v in achados.items() if json.loads(v)["v"]}
    assert violacoes == {}, violacoes


def test_o_padrao_da_pasta(tmp_path: Path) -> None:
    pasta = tmp_path / "Páginas do Hefesto" / "a*b?"
    assert jn.padrao_da_pasta(pasta) == [pasta.as_uri() + "/*"]
    assert "%20" in jn.padrao_da_pasta(pasta)[0] and "%2A" in jn.padrao_da_pasta(pasta)[0]
    assert jn.padrao_da_pasta(Path("/a/b/")) == ["file:///a/b/*"]


def test_o_documento_da_pagina_poe_a_base_antes_da_csp() -> None:
    doc = exp.documento_da_pagina("<!doctype html><p>oi</p>")
    assert exp.BASE_DA_PAGINA == '<base href="about:srcdoc">'
    assert doc.index(exp.BASE_DA_PAGINA) < doc.index("Content-Security-Policy")
    assert "base-uri 'none'" in exp.CSP_DA_PAGINA, "a CSP da extensão segue fechando o <base>"


def test_a_csp_da_pagina_tem_a_forma(tmp_path: Path) -> None:
    base = ('<!doctype html><html><head><meta charset="utf-8"><title>t</title></head>'
            "<body>{}</body></html>")
    sem = monta.com_a_base(base.format("<p>oi</p>"))
    com = monta.com_a_base(base.format('<input oninput="a()"><b onclick="b()">x</b>'))
    csp_sem, csp_com = (_CSP.search(d).group(1) for d in (sem, com))  # type: ignore[union-attr]
    for csp in (csp_sem, csp_com):
        for parte in ("default-src 'none'", "script-src 'unsafe-inline'", "img-src data:",
                      "connect-src 'none'", "frame-src about:", "object-src 'none'",
                      "form-action 'none'", "base-uri about:"):
            assert parte in csp, (parte, csp)
    assert monta.hash_da_csp("a()") in csp_com and monta.hash_da_csp("b()") in csp_com
    assert "'unsafe-hashes'" in csp_com
    for pintado in exp.MANIPULADORES_DA_PINTURA:
        assert monta.hash_da_csp(pintado) in csp_sem
    assert sem.index('id="csp-da-pagina"') > sem.index('<meta charset="utf-8">')
    assert sem.index('id="csp-da-pagina"') < sem.index("<title>")
    with pytest.raises(SystemExit, match="CSP"):
        monta.com_a_csp(sem)


def test_o_manipulador_com_entidade_entra_pelo_texto_que_o_webkit_roda() -> None:
    doc = ('<p onclick="a&amp;&amp;b(&quot;x&quot;)">x</p>'
           '<script>var s=\'<i onclick="z()">\'</script>')
    assert monta.manipuladores_da_pagina(doc) == ['a&&b("x")']


@pytest.mark.parametrize("nome", PAGINAS)
def test_a_pagina_gerada_traz_a_csp_com_todos_os_manipuladores(nome: str) -> None:
    doc = (RAIZ / "mockup" / nome).read_text(encoding="utf-8")
    achou = _CSP.findall(doc)
    assert len(achou) == 1, f"{nome}: a CSP tem de entrar uma vez só ({len(achou)})"
    for manipulador in monta.manipuladores_da_pagina(doc):
        assert monta.hash_da_csp(manipulador) in achou[0], (nome, manipulador[:80])
    assert doc.index('id="csp-da-pagina"') < doc.index("<style")
    assert "<script" not in doc[:doc.index('id="csp-da-pagina"')]


def test_o_mapa_das_portas_do_mockup_sai_do_gerador_com_a_csp() -> None:
    """O ``mockup/mapa-das-portas.html`` é a saída do ``pagina_do_mapa`` com a CSP, e o gerador a
    põe pelo ``monta.com_a_csp`` (AS-PAGINAS-DO-MAPA-TEM-CSP-E-A-PORTA-DIZ-A-HERANCA-01)."""
    from hefesto_dualsense4unix.interface import pagina_do_mapa
    doc = (RAIZ / "mockup" / "mapa-das-portas.html").read_text(encoding="utf-8")
    assert pagina_do_mapa.pagina_com_a_csp() == doc
    assert len(_CSP.findall(doc)) == 1
    assert 'id="csp-da-pagina"' not in pagina_do_mapa.pagina()


def test_a_porta_diz_a_heranca_da_csp() -> None:
    """D-2811-A-PAGINA-DA-EXTENSAO-LIGA-EVENTO-POR-SCRIPT: o documento da porta diz que o atributo
    ``on…`` não roda no ``srcdoc`` e que o script liga o evento; a CSP que ele cita é a que o
    produto entrega à página (``CSP_DA_PAGINA``)."""
    doc = (RAIZ / "docs/protocol/porta-das-modificacoes.md").read_text(encoding="utf-8")
    texto = " ".join(doc.split())
    assert exp.CSP_DA_PAGINA in texto
    for frase in ("herda também a CSP do documento de cima", "não roda",
                  "A página liga os eventos pelo script", "`addEventListener`"):
        assert frase in texto, frase


def test_todo_manipulador_que_a_janela_pinta_esta_nas_constantes() -> None:
    fonte = (INTERFACE / "desenho_da_experimental.py").read_text(encoding="utf-8")
    achados = re.findall(
        r"(?<![.\w])on(?:input|click|change|error|load|focus|blur|key[a-z]+|mouse[a-z]+|"
        r"pointer[a-z]+|submit|toggle|dblclick|select)=\\?[\"']?\{?(\w*)", fonte)
    achados = [a for a in achados if a]
    assert achados and set(achados) <= {"_NUMERO_AO_ARRASTAR", "NUMERO_DO_LIVRE"}, (
        f"a janela pinta um manipulador de atributo que a CSP não conhece: {sorted(set(achados))}")
    assert len(exp.MANIPULADORES_DA_PINTURA) == 2
