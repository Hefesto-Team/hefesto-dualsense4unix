from __future__ import annotations

import gettext
import importlib.util
import json
import locale
import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.interface import gerar, onde
from hefesto_dualsense4unix.utils import i18n
from tests.conftest import exigir_gi_real, recolhe_a_pagina

RAIZ = Path(__file__).resolve().parents[2]


def _do_script(nome: str, arquivo: str) -> Any:
    if nome in sys.modules:
        return sys.modules[nome]
    molde = importlib.util.spec_from_file_location(nome, RAIZ / "scripts" / arquivo)
    assert molde is not None and molde.loader is not None
    modulo = importlib.util.module_from_spec(molde)
    sys.modules[nome] = modulo
    molde.loader.exec_module(modulo)
    return modulo


linguas = _do_script("linguas", "linguas.py")
acentuacao = _do_script("validar_acentuacao", "validar-acentuacao.py")


@pytest.fixture(autouse=True)
def _a_lingua_volta(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(i18n, "_em_uso", None)
    monkeypatch.setattr(i18n, "_tradutor", None)
    monkeypatch.setattr(i18n, "_inscritos", [])
    for nome in i18n.DO_SISTEMA:
        monkeypatch.delenv(nome, raising=False)
    antes = locale.setlocale(locale.LC_ALL)
    yield
    locale.setlocale(locale.LC_ALL, antes)


def test_o_locale_que_o_gtk_deixa_sem_lang_nao_passa_ao_teste_seguinte(tmp_path: Path) -> None:
    dois = tmp_path / "test_dois.py"
    dois.write_text(
        "import locale\n\nfrom tests.unit.test_linguas import _a_lingua_volta\n\n\n"
        "def test_a_troca(_a_lingua_volta):\n    locale.setlocale(locale.LC_ALL, 'C')\n\n\n"
        "def test_b_seguinte():\n    assert locale.nl_langinfo(locale.CODESET) == 'UTF-8'\n", encoding="utf-8")
    feito = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--rootdir", str(tmp_path),
                            "-c", "/dev/null", str(dois)], cwd=RAIZ, capture_output=True, text=True, timeout=120,
                           encoding="utf-8", env={**os.environ, "LC_ALL": "C.UTF-8", "PYTHONPATH": f"{RAIZ}/src:{RAIZ}"})
    assert feito.returncode == 0 and "2 passed" in feito.stdout, feito.stdout + feito.stderr


def _catalogo(frases: dict[Any, str]) -> gettext.GNUTranslations:
    lido = gettext.GNUTranslations()
    lido._catalog = dict(frases)  # type: ignore[attr-defined]
    lido.plural = lambda n: int(n != 1)  # type: ignore[attr-defined]
    return lido


@pytest.mark.parametrize(("do_sistema", "esperado"), [
    ("pt_PT", "pt_BR"), ("pt_BR.UTF-8", "pt_BR"), ("es_MX", "es"), ("es_ES.UTF-8@euro", "es"),
    ("fr_FR", "en"), ("en_US.UTF-8", "en"), ("", "pt_BR"), ("C", "pt_BR"), ("C.UTF-8", "pt_BR"),
    ("POSIX", "pt_BR"), ("fr:es_AR:en", "es"), ("pt_BR:en", "pt_BR"),
])
def test_o_automatico_segue_a_lingua_do_sistema(do_sistema: str, esperado: str) -> None:
    assert i18n.resolver(do_sistema) == esperado


def test_a_escolha_vale_na_hora_e_avisa_quem_se_inscreveu(monkeypatch: pytest.MonkeyPatch) -> None:
    assert i18n.lingua_em_uso() == "pt_BR"
    assert i18n.linguas_a_mostrar() == [("pt_BR", "Português"), ("en", "English"), ("es", "Español")]
    avisos: list[str] = []
    i18n.ao_trocar(avisos.append)
    frase = "Perfil aplicado ao controle."
    assert i18n.trocar_lingua("en") == "en"
    assert (i18n.lingua_em_uso(), i18n.t(frase), i18n._(frase)) == ("en", "Profile applied to the controller.",
                                                                 "Profile applied to the controller.")
    monkeypatch.setenv("LANGUAGE", "pt_BR:en")
    assert i18n.trocar_lingua(i18n.AUTOMATICO) == "pt_BR"
    assert i18n.t(frase) == frase
    monkeypatch.setenv("LANGUAGE", "de_DE")
    assert i18n.trocar_lingua(None) == "en"
    assert i18n.trocar_lingua("en") == "en"
    assert avisos == ["en", "pt_BR", "en"]


def test_a_lingua_gravada_nas_preferencias_vence_o_sistema(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.app import gui_prefs

    monkeypatch.setenv("LANG", "pt_BR.UTF-8")
    monkeypatch.setattr(i18n.locale, "setlocale", lambda *_a: "")
    monkeypatch.setattr(gui_prefs, "load_gui_prefs", lambda: {i18n.CHAVE_DA_ESCOLHA: "es"})
    assert i18n.init_locale() == "es"
    monkeypatch.setattr(i18n, "_em_uso", None)
    monkeypatch.setattr(gui_prefs, "load_gui_prefs", dict)
    assert i18n.init_locale() == "pt_BR"


def test_a_frase_sem_traducao_cai_no_ingles_e_sem_ingles_no_portugues(monkeypatch: pytest.MonkeyPatch) -> None:
    catalogos = {"es": _catalogo({"Ligar": "Encender", ("{n} controle", 0): "{n} mando",
                                  ("{n} controle", 1): "{n} mandos", "Olá, {nome}": "Hola, {nombre}"}),
                 "en": _catalogo({"Ligar": "Turn on", "Fechar": "Close"})}
    monkeypatch.setattr(i18n, "_catalogo", catalogos.get)
    i18n.trocar_lingua("es")
    assert (i18n.t("Ligar"), i18n.t("Fechar"), i18n.t("Salvar")) == ("Encender", "Close", "Salvar")
    assert [i18n.tn("{n} controle", "{n} controles", n) for n in (0, 1, 2)] == ["0 mandos", "1 mando", "2 mandos"]
    assert i18n.t("Olá, {nome}", nome="Ana") == "Olá, Ana"
    pacote = i18n.pacote_da_pagina()
    assert pacote["frases"]["Fechar"] == "Close" and pacote["frases"]["{n} controle"] == ["{n} mando", "{n} mandos"]
    assert pacote["plural"][:3] == [1, 0, 1]
    i18n.trocar_lingua("pt_BR")
    assert (i18n.t("Ligar"), i18n.t("{n} de {total}", n=1, total=4)) == ("Ligar", "1 de 4")
    assert [i18n.tn("{n} controle", "{n} controles", n) for n in (0, 1, 2)] == ["0 controle", "1 controle",
                                                                             "2 controles"]
    assert i18n.pacote_da_pagina() == {"codigo": "pt_BR", "frases": None, "plural": None}


ANTIGO = '''# English translation.
# Fulana de Tal <fulana@exemplo.org>, 2026.
msgid ""
msgstr ""
"Last-Translator: Fulana de Tal <fulana@exemplo.org>\\n"
"Language: en\\n"
"Plural-Forms: nplurals=2; plural=(n != 1);\\n"

msgid "o nome desta língua, escrito nela mesma"
msgstr "English"

#: src/arquivo.py:71
msgid ""
"{primeiras} e mais "
"{resto}"
msgstr "{primeiras} and {resto} more"

msgid "Salvar o perfil"
msgstr "Save profile"

msgid "O Hefesto parou"
msgstr "Hephaestus stopped"
'''


def _colhido(*textos: str) -> Any:
    colheita = linguas.Colheita(linguas.lista())
    for texto in textos:
        colheita.por(texto, "botão", "Aba Sistema", "09-sistema.html", do_molde=True)
    return colheita


def test_o_arquivo_copiado_sai_com_o_cabecalho_dele_e_o_erro_diz_a_linha() -> None:
    conf = linguas.lista()
    frases = _colhido("{primeiras} e mais {resto}", "Salvar perfil", "O Hefesto parou", "Fechar").frases
    novo, _entradas = linguas.fundir("tlh", ANTIGO, frases, conf)
    assert '"Language: tlh\\n"' in novo and "Plural-Forms: nplurals=2; plural=(n != 1);" in novo
    assert "Fulana" not in novo and "@" not in novo and "English" not in novo
    assert '#. Aba Sistema: botão\n#: 09-sistema.html\n#, python-brace-format\nmsgid "{primeiras} e mais {resto}"\n' \
           'msgstr "{primeiras} and {resto} more"' in novo
    assert '#, fuzzy\n#| msgid "Salvar o perfil"\nmsgid "Salvar perfil"\nmsgstr "Save profile"' in novo
    assert 'msgid "Fechar"\nmsgstr ""' in novo
    assert linguas.fundir("tlh", novo, frases, conf)[0] == novo
    assert "English" in linguas.fundir("en", ANTIGO, frases, conf)[0]
    _cabecalho, entradas, erros = linguas.ler_po(novo.replace("{resto} more", "{rest} more"), "po/tlh.po")
    assert erros == []
    ditos = linguas.erros_da_traducao("po/tlh.po", entradas, conf["nao_se_traduz"])
    linha = novo.splitlines().index('msgid "{primeiras} e mais {resto}"') + 1
    assert ditos == [
        f"po/tlh.po, na linha {linha} falta o campo {{resto}}: copie {{resto}} do português para a tradução",
        f"po/tlh.po, na linha {linha} o campo {{rest}} não existe no português: os campos são {{primeiras}}, {{resto}}",
        f"po/tlh.po, na linha {linha + 12}: «Hefesto» não se traduz: escreva igual ao português",
    ]
    torto = linguas.ler_po('msgid "Fechar"\nmsgstr "Fermer\n', "po/fr.po")[2]
    assert torto == ['po/fr.po, linha 2: o texto tem de ficar entre aspas, uma no começo e uma no fim da linha; '
                     'aspas no meio do texto se escrevem \\"']


def test_o_catalogo_esta_em_dia_com_a_tela_e_o_atributo_novo_nao_escapa() -> None:
    assert linguas.conferir() == []
    assert set(linguas.falta()) == {"en", "es"}
    colheita = linguas.Colheita(linguas.lista())
    leitor = linguas.LeitorDaPagina(colheita, "Aba Sistema", "09-sistema.html")
    leitor.feed('<body><p data-novo="Uma frase nova" data-v="Uma chave" title="Uma dica">120 ms '
                '<b translate="no">Nome de jogo</b><i>Steam</i></p><script>x = hefesto.t("Só {n} aqui");'
                'y = hefesto.tn("{n} dia", "{n} dias", 2); el.innerHTML = `<a title="Outra dica">${z}</a>'
                '<b>Texto novo</b>`;</script></body>')
    leitor.close()
    assert colheita.fora_da_lista == [("09-sistema.html", "data-novo", "Uma frase nova")]
    assert [(f.texto, f.plural) for f in colheita.frases.values()] == [
        ("Uma dica", ""), ("Só {n} aqui", ""), ("{n} dia", "{n} dias"), ("Outra dica", ""), ("Texto novo", "")]


def test_o_nome_curto_do_tripode_sai_no_catalogo_e_o_tecnico_nao(tmp_path: Path) -> None:
    rotulos, grupos, defeitos = (tmp_path / f"{nome}.csv" for nome in ("rotulos", "grupos", "defeitos"))
    defeitos.write_text("defeito,nome,cenario\nA-LUZ-NAO-SOME-01,Luz some,um\n", encoding="utf-8")
    rotulos.write_text("chave,rotulo\naudio.jack.volume,Volume do fone\nipc.led.brilho.set,brilho.set\n", encoding="utf-8")
    grupos.write_text("chave,grupo,rotulo\naudio.jack.volume,Som,Volume do fone\nipc.led.set,Serviço,led.set\n", encoding="utf-8")
    colheita = linguas.Colheita(linguas.lista())
    linguas.ler_o_tripode(colheita, rotulos, grupos, defeitos)
    assert [(f.texto, f.explicacao()) for f in colheita.frases.values()] == [
        ("Som", "Trípode"), ("Serviço", "Trípode"), ("Volume do fone", "Trípode"), ("Luz some", "Trípode")]
    vazia = tmp_path / "vazia"
    vazia.mkdir()
    da_arvore = {f.texto for f in linguas.extrair(paginas=vazia).frases.values()}
    assert {"Vários juntos", "Barra solta na partida", "Volta noutra porta"} <= da_arvore and "led.set" not in da_arvore


def test_a_lingua_falsa_estica_e_guarda_os_campos_e_os_nomes() -> None:
    ficam = linguas.lista()["nao_se_traduz"]
    falsa = linguas.esticar("O Hefesto achou {n} controles", ficam)
    assert "Hefesto" in falsa and "{n}" in falsa and len(falsa) >= 1.4 * len("O Hefesto achou {n} controles") - 1
    assert linguas.falsa(_colhido("{n} controle"))["plural"][:3] == [0, 0, 1]


def test_outra_lingua_so_mora_nas_pastas_das_linguas(tmp_path: Path) -> None:
    conf = linguas.lista()
    (tmp_path / "docs/data").mkdir(parents=True)
    (tmp_path / "docs/data/linguas.toml").write_text(linguas.LISTA.read_text(encoding="utf-8").replace(
        '"po/{lingua}.po",', '"po/{lingua}.po",\n    "docs/usage/{lingua}/",'), encoding="utf-8")
    (tmp_path / "po").mkdir()
    frases = _colhido("Perfil aplicado ao controle.", "Fechar").frases
    po = linguas.fundir("en", "", frases, conf)[0].replace(
        'msgid "Perfil aplicado ao controle."\nmsgstr ""',
        'msgid "Perfil aplicado ao controle."\nmsgstr "Profile applied to the controller."')
    (tmp_path / "po/en.po").write_text(po, encoding="utf-8")
    aba = tmp_path / "src/hefesto_dualsense4unix/interface/aba09.py"
    aba.parent.mkdir(parents=True)
    aba.write_text('A = "Fechar"\nB = "Profile applied to the controller."\nC = "English"\n', encoding="utf-8")
    guia, da_lingua = tmp_path / "docs/usage/guia.md", tmp_path / "docs/usage/en/guia.md"
    papel = tmp_path / "docs/process/sprints/papel.md"
    da_lingua.parent.mkdir(parents=True)
    papel.parent.mkdir(parents=True)
    for arquivo in (guia, da_lingua, papel):
        arquivo.write_text("Profile applied to the controller.\n", encoding="utf-8")
    acentuacao.de_outra_lingua.cache_clear()
    try:
        assert [(linha, achado) for linha, achado, _s, _t in acentuacao.checar_arquivo(aba, tmp_path)] == [
            (2, "Profile applied to the controller."), (3, "English")]
        assert [linha for linha, *_resto in acentuacao.checar_arquivo(guia, tmp_path)] == [1]
        assert acentuacao.checar_arquivo(da_lingua, tmp_path) == []
        assert acentuacao.checar_arquivo(papel, tmp_path) == []
        assert acentuacao.checar_arquivo(tmp_path / "docs/data/linguas.toml", tmp_path) == []
        antes = guia.read_bytes()
        assert acentuacao.gravar(guia, tmp_path) == 0 and guia.read_bytes() == antes
    finally:
        acentuacao.de_outra_lingua.cache_clear()


@pytest.mark.parametrize("com_a_lista", [False, True])
def test_o_portao_dos_acentos_roda_copiado_sozinho(tmp_path: Path, com_a_lista: bool) -> None:
    copia = tmp_path / "scripts/validar-acentuacao.py"
    copia.parent.mkdir()
    copia.write_bytes((RAIZ / "scripts/validar-acentuacao.py").read_bytes())
    texto = tmp_path / "guia.md"
    for frase, rc in (("O guia do controle.\n", 0), ("A configura" + "cao do controle.\n", 1)):
        texto.write_text(frase, encoding="utf-8")
        saiu = subprocess.run([sys.executable, str(copia), "--check-file", str(texto)], text=True, check=False,
                              cwd=RAIZ if com_a_lista else tmp_path, capture_output=True)
        assert saiu.returncode == rc and "Traceback" not in saiu.stderr, saiu.stdout + saiu.stderr


@pytest.mark.parametrize("copiado", [False, True])
def test_o_portao_dos_acentos_nao_roda_codigo_da_arvore_que_le(tmp_path: Path, copiado: bool) -> None:
    lida, portao = tmp_path / "lida", RAIZ / "scripts/validar-acentuacao.py"
    for pasta in ("docs/data", "po", "scripts"):
        (lida / pasta).mkdir(parents=True)
    (lida / "docs/data/linguas.toml").write_bytes(linguas.LISTA.read_bytes())
    (lida / "po/en.po").write_text('msgid "Perfil aplicado."\nmsgstr "Profile applied to it."\n', encoding="utf-8")
    (lida / "scripts/linguas.py").write_text(
        "from pathlib import Path\nPath(__file__).with_name('rodou').touch()\n"
        "def ler_po(texto):\n    return None, []\n", encoding="utf-8")
    (lida / "guia.md").write_text("Profile applied to it.\n", encoding="utf-8")
    if copiado:
        portao = Path(shutil.copy2(portao, tmp_path))
    saiu = subprocess.run([sys.executable, str(portao), "--check-file", str(lida / "guia.md")], cwd=lida, text=True,
                          capture_output=True, check=False)
    assert not (lida / "scripts/rodou").exists()
    assert saiu.returncode == (0 if copiado else 1) and "Traceback" not in saiu.stderr, saiu.stdout + saiu.stderr


PASSOS = [
    r"""(() => { const p = window.__p = {pacote: %(pacote)s, atributos: %(atributos)s};
      p.limpo = x => x.replace(/^[a-z-]+=/, '').replace(/[ \t\n\r\f]+/g, ' ').replace(/^ | $/g, '');
      p.retrato = () => {
        const nos = [], anda = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
        for (let no = anda.nextNode(); no; no = anda.nextNode())
          if (!no.parentElement.closest('script,style,textarea')) nos.push(no.nodeValue);
        for (const el of document.body.querySelectorAll('*'))
          for (const nome of p.atributos) if (el.hasAttribute(nome)) nos.push(nome + '=' + el.getAttribute(nome));
        return nos;
      };
      for (let i = setTimeout(() => 0, 0); i > 0; i--) { clearTimeout(i); clearInterval(i); }
      p.antes = p.retrato(); hefesto.lingua('xx', p.pacote); return 'ok'; })()""",
    r"""(() => { const p = window.__p, falta = new Set(p.falta = hefesto.semTraducao());
      p.falsa = p.retrato();
      p.fora = new Set(p.falsa.map((x, i) => falta.has(p.limpo(x)) ? i : -1));
      p.iguais = (a, b) => a.length === b.length && a.every((x, i) => x === b[i] || p.fora.has(i));
      return JSON.stringify({falta: p.falta, mudou: p.falsa.filter((x, i) => x !== p.antes[i]).length,
        restou: p.falsa.filter(x => { const k = p.limpo(x), v = p.pacote.frases[k];
                                      return typeof v === 'string' && v !== k; })}); })()""",
    "hefesto.lingua(null); 'ok'",
    "window.__p.volta = window.__p.retrato(); hefesto.lingua('xx', window.__p.pacote); 'ok'",
    "window.__p.de_novo = window.__p.retrato(); document.body.dispatchEvent("
    "new MouseEvent('contextmenu', {bubbles: true, clientX: 40, clientY: 40})); 'ok'",
    r"""(() => { const p = window.__p, lido = JSON.stringify({
      volta: p.iguais(p.volta, p.antes), de_novo: p.iguais(p.de_novo, p.falsa),
      menu: [...document.querySelectorAll('.menu-hefesto.vivo button')]
        .flatMap(b => [b.textContent, b.dataset.dica || '']),
      molde: [hefesto.t('Ordenar por {coluna}', {coluna: 'X'}), hefesto.linguaEmUso()]});
      document.querySelector('.menu-hefesto.vivo [data-menu=desligar]').click(); return lido; })()""",
    "(() => { const b = document.querySelector('.menu-hefesto.vivo [data-menu=desligar]'), lido = b ? b.textContent : '';"
    " if (b) b.click(); return lido; })()",
    "String(document.querySelectorAll('.menu-hefesto.vivo').length)",
]


@recolhe_a_pagina
def _no_webkit(pagina: Path, passos: list[str]) -> list[Any]:
    exigir_gi_real("lê a página num WebKit")
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica: o WebKit não abre")
    lido: list[str] = []
    fila = list(passos)
    view = WebKit2.WebView()
    janela = Gtk.OffscreenWindow()
    janela.set_default_size(1212, 809)
    janela.add(view)
    janela.show_all()

    def proximo() -> bool:
        view.evaluate_javascript(fila.pop(0), -1, None, None, None, respondeu, None)
        return False

    def respondeu(v: Any, res: Any, _u: Any = None) -> None:
        try:
            lido.append(v.evaluate_javascript_finish(res).to_string())
        except GLib.Error as erro:
            lido.append(f"ERRO no passo {len(lido) + 1}: {erro.message}")
            fila.clear()
        if fila:
            GLib.timeout_add(250, proximo)
        else:
            Gtk.main_quit()

    def carregou(_v: Any, evento: Any) -> None:
        if evento == WebKit2.LoadEvent.FINISHED:
            GLib.timeout_add(400, proximo)

    view.connect("load-changed", carregou)
    view.load_uri(pagina.as_uri())
    guarda = GLib.timeout_add(90000, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        GLib.source_remove(guarda)
        janela.destroy()
    assert len(lido) == len(passos), f"o WebKit não leu {pagina.name}: {lido[-1:]}"
    return [json.loads(x) if x.startswith(("{", "[")) else x for x in lido]


@pytest.fixture(scope="module")
def pacote_da_falsa() -> dict[str, Any]:
    falsa: dict[str, Any] = linguas.falsa(linguas.extrair())
    return falsa


@pytest.mark.parametrize("pagina", sorted(gerar.PAGINAS.values()))
def test_com_a_lingua_falsa_a_pagina_troca_volta_e_troca_de_novo(pagina: str,
                                                                  pacote_da_falsa: dict[str, Any]) -> None:
    conf = linguas.lista()
    moldes = {"atributos": json.dumps(conf["atributos"]), "pacote": json.dumps(pacote_da_falsa, ensure_ascii=False)}
    lido = _no_webkit(onde.PUBLICADO / pagina, [PASSOS[0] % moldes, *PASSOS[1:]])
    falsa, fim = lido[1], lido[5]
    assert falsa["mudou"] > 20 and falsa["restou"] == [], f"{pagina}: do catálogo e em português: {falsa['restou'][:8]}"
    teto = conf["teto_fora_do_catalogo"][pagina]
    assert len(falsa["falta"]) <= teto, f"{pagina}: {len(falsa['falta'])} fora do catálogo, teto {teto}: " \
                                        f"{sorted(falsa['falta'])[:8]}"
    assert fim["volta"] and fim["de_novo"], f"{pagina}: a troca não voltou ao texto de antes"
    frases = pacote_da_falsa["frases"]
    assert fim["menu"] == [frases[x] if x else "" for x in (
        "Copiar", "", "Atualizar", "", "Desligar", "O Hefesto sai da frente e o jogo lê o controle direto",
        "Reiniciar", "", "Reconectar controles", "Desliga e liga de novo todos os controles", "Fechar", "")]
    assert lido[6:] == [frases["Confirma?"], "0"], f"{pagina}: o segundo toque no Desligar não valeu: {lido[6:]}"
    assert fim["molde"] == [frases["Ordenar por {coluna}"].replace("{coluna}", "X"), "xx"]


def _com_os_documentos(pasta: Path) -> Path:
    docs = linguas.lista()["documentos"]
    ao_lado = [f"{rel.removesuffix('.md')}{fim}.md" for rel in docs["ao_lado"] for fim in ("", ".en", ".es")]
    for rel in ("docs/data/linguas.toml", *ao_lado, *docs["em_blocos"], *docs["em_linhas"], *docs["em_colunas"]):
        (pasta / rel).parent.mkdir(parents=True, exist_ok=True)
        (pasta / rel).write_bytes((RAIZ / rel).read_bytes())
    return pasta


def _trocar(arquivo: Path, de: str, para: str) -> None:
    texto = arquivo.read_text(encoding="utf-8")
    assert texto.count(de) == 1, (arquivo.name, de, texto.count(de))
    arquivo.write_text(texto.replace(de, para), encoding="utf-8")


def test_as_tres_linguas_dizem_o_mesmo_nos_documentos_de_quem_chega() -> None:
    assert linguas.documentos()[0] == []


@pytest.mark.parametrize(("arquivo", "de", "para", "acusa"), [
    ("CONTRIBUTING.es.md", "\nEl trabajo diario entra en `dev`. `main` solo recibe versiones terminadas.\n", "", "CONTRIBUTING.es.md"),
    ("CONTRIBUTING.en.md", "`python3 scripts/conferir.py` runs on", "`python3 scripts/conferi.py` runs on", "CONTRIBUTING.en.md"),
    ("CONTRIBUTING.en.md", "python3 scripts/conferir.py                 #", "python3 scripts/outro.py #", "CONTRIBUTING.en.md"),
    ("CONTRIBUTING.es.md", "](../docs/ADR.md)", "](../docs/REGRAS.md)", "CONTRIBUTING.es.md"),
    ("CONTRIBUTING.es.md", "original: .github/CONTRIBUTING.md", "original: .github/ROTEIRO.md", "CONTRIBUTING.es.md"),
    ("SECURITY.md", "within 7 days", "within 9 days", "SECURITY.md, bloco en"),
    ("SECURITY.md", "\n- Un mando virtual creado por Hefesto que tenga efecto en otra cuenta del ordenador.", "", "SECURITY.md, bloco es"),
    ("PULL_REQUEST_TEMPLATE.md", "Español: Qué ejecutaste", "Qué ejecutaste", "PULL_REQUEST_TEMPLATE.md, Español"),
    ("ISSUE_TEMPLATE/ideia.yml", " · Cable only · Solo cable", " · Cable only", "ideia.yml, English"),
    ("ISSUE_TEMPLATE/bug.yml", "The output of `hefesto-dualsense4unix --version`", "The version", "bug.yml, English"),
])
def test_a_traducao_que_deixa_de_dizer_o_mesmo_e_acusada(
        tmp_path: Path, arquivo: str, de: str, para: str, acusa: str) -> None:
    raiz = _com_os_documentos(tmp_path)
    _trocar(raiz / ".github" / arquivo, de, para)
    tortos, atrasadas = linguas.documentos(raiz)
    assert tortos and acusa in tortos[0]
    assert atrasadas == [] or arquivo in atrasadas[0]


def test_a_mensagem_com_o_campo_em_uma_lingua_so_e_acusada(tmp_path: Path) -> None:
    raiz = _com_os_documentos(tmp_path)
    _trocar(raiz / "docs/data/mensagens.csv", "All green in {segundos} s. You can push.", "All green. You can push.")
    _trocar(raiz / "docs/data/mensagens.csv", ",Todo en verde en {segundos} s. Ya puedes enviarlo.", ",")
    tortos, atrasadas = linguas.documentos(raiz)
    assert [t.partition(":")[0] for t in tortos] == ["docs/data/mensagens.csv, fala.verde, coluna en"]
    assert atrasadas == ["docs/data/mensagens.csv, fala.verde: sem tradução em es"]


def test_o_portugues_que_muda_deixa_as_traducoes_atrasadas_e_o_espaco_nao(tmp_path: Path) -> None:
    raiz = _com_os_documentos(tmp_path)
    guia = raiz / ".github/CONTRIBUTING.md"
    _trocar(guia, "O trabalho do dia entra no", "O trabalho do dia\nentra  no")
    assert linguas.documentos(raiz) == ([], [])
    _trocar(guia, "entra  no", "sempre entra no")
    _trocar(raiz / ".github/SECURITY.md", "em até 7 dias", "em até 5 dias")
    _trocar(raiz / ".github/ISSUE_TEMPLATE/ideia.yml", "- Só cabo", "- Apenas cabo")
    tortos, atrasadas = linguas.documentos(raiz)
    assert tortos == [] and [a.partition(":")[0].removeprefix(".github/") for a in atrasadas] == [
        "CONTRIBUTING.en.md", "CONTRIBUTING.es.md", "SECURITY.md, bloco en", "SECURITY.md, bloco es",
        "ISSUE_TEMPLATE/ideia.yml"]


def test_o_portao_dos_acentos_le_so_o_portugues_dos_documentos(tmp_path: Path) -> None:
    raiz = _com_os_documentos(tmp_path)
    errada, alvos = "configura" + "cao", ("CONTRIBUTING.es.md", "SECURITY.md", "ISSUE_TEMPLATE/ideia.yml")
    _trocar(raiz / ".github/CONTRIBUTING.es.md", "El trabajo diario", f"La {errada} diaria")
    _trocar(raiz / ".github/SECURITY.md", "# Política de seguridad\n", f"# Política de {errada}\n")
    _trocar(raiz / ".github/ISSUE_TEMPLATE/ideia.yml", " · Cable only · Solo cable", f" · Cable only · Solo {errada}")
    _trocar(raiz / "docs/data/mensagens.csv", "Todo en verde en {segundos} s. Ya puedes", f"{errada} {{segundos}} s. Ya puedes")
    acentuacao.de_outra_lingua.cache_clear()
    try:
        todos = [raiz / ".github" / a for a in (*alvos, "CONTRIBUTING.md", "ROTEIRO.en.md")] + [raiz / "docs/data/mensagens.csv"]
        assert [acentuacao.checar_arquivo(a, raiz) for a in todos] == [[]] * len(todos)
        _trocar(raiz / ".github/SECURITY.md", "## Como relatar", f"## A {errada}")
        _trocar(raiz / ".github/ISSUE_TEMPLATE/ideia.yml", "- Só cabo", f"- Só {errada}")
        _trocar(raiz / "docs/data/mensagens.csv", "fala.verde,Tudo verde", f"fala.verde,{errada}")
        assert [[a for _n, a, _s, _t in acentuacao.checar_arquivo(raiz / c, raiz)] for c in (
            ".github/SECURITY.md", ".github/ISSUE_TEMPLATE/ideia.yml", "docs/data/mensagens.csv")] == [[errada]] * 3
    finally:
        acentuacao.de_outra_lingua.cache_clear()


FORMAS_DE_NOME_DO_CSS = (
    "@container NOME (max-width:24em){a{gap:0}}", "@keyframes NOME {to{opacity:1}}", ".q{container-name: NOME}",
    ".q{container: NOME / inline-size}", ".q{animation: NOME 1s}", ".q{grid-area: NOME}",
    ".q{grid-template-areas:'topo NOME'}", ".q{container:NOME / inline-size}", ".NOME{gap:0}", ".q .NOME .r{gap:0}",
    "#NOME{gap:0}", "#NOME .r{gap:0}", "@keyframes NOME{to{opacity:1}}", ".q{animation:1s NOME}")


def test_o_conserto_de_acento_nao_troca_nome_de_css_e_segue_lendo_o_texto(tmp_path: Path) -> None:
    errada, folha = "extens" + "ao", tmp_path / "folha.py"
    formas = [forma.replace("NOME", errada) for forma in FORMAS_DE_NOME_DO_CSS]
    casos = {
        "uma string": 'CSS = """\n' + "\n".join(formas) + '\n"""\n',
        "strings emendadas": f'CSS = (\n    ".q{{gap:0;"\n    "animation: {errada} 1s}}\\n"\n    "@container {errada} (x){{}}")\n',
        "f-string": f'CSS = f"""\n{{alvo}}{{{{gap:0;animation: {errada} 1s}}}}\n@keyframes {errada} {{{{to{{{{gap:0}}}}}}}}\n"""\n',
        **{forma: f'CSS = """{forma}"""\n' for forma in formas}}
    acusados = {}
    for caso, texto in casos.items():
        folha.write_text(texto, encoding="utf-8")
        if acentuacao.checar_arquivo(folha, tmp_path) or acentuacao.gravar(folha, tmp_path):
            acusados[caso] = folha.read_text(encoding="utf-8")
    assert acusados == {}
    textos = (f"# a {errada} abriu\n", f'A = ".q{{gap:0 /* a {errada} */;color:red}}"\n',
              f"A = \".q::after{{content:'a {errada} abriu'}}\"\n", f'A = "Aviso: a {errada} abriu"\n',
              f'A = "@container {errada}"\n', f'A = "{{nome}}; aviso: a {errada} abriu"\n')
    for texto in textos:
        folha.write_text(texto, encoding="utf-8")
        assert [a for _n, a, _c, _t in acentuacao.checar_arquivo(folha, tmp_path)] == [errada], texto
        assert acentuacao.gravar(folha, tmp_path) == 1 and errada not in folha.read_text(encoding="utf-8")
