#!/usr/bin/env python3
"""Toda lista suspensa do produto fica no tema escuro: a caixa fechada e a lista aberta.

A caixa fechada de um ``<select>`` no WebKit, com a folha da casa (``FOLHA_DA_CASA``), tem fundo
escuro e ``appearance: none`` em toda página publicada, também nas janelas por cima (Testar o
controle, Trocar botões). A lista aberta é um menu do GTK fora da página: segue o tema GTK do
processo, e um nome de tema que o disco não tem fazia o GTK cair no Adwaita claro e ignorar o
pedido da variante escura (a lista nascia branca); um tema claro sem ``gtk-dark.css`` também a pinta
branca. Sem tema que pinte escuro, o processo fica no Adwaita, e o tema claro volta ao da sessão.
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))

PUBLICADAS = RAIZ / "src" / "hefesto_dualsense4unix" / "interface" / "paginas"  # (noqa-acento)
ABERTURA_DE_SELECT = re.compile(r'<select\s+class="([^"]+)"')
PAGINAS = tuple(sorted(p.name for p in PUBLICADAS.glob("*.html") if ABERTURA_DE_SELECT.search(
    p.read_text(encoding="utf-8"))))
LUMINANCIA_MAXIMA = 90
FUNDO_DO_PAINEL = (33, 34, 44)

LER_AS_LISTAS = """
(function(){
  for (const cls of CLASSES_AQUI) {
    if (document.querySelector('select.' + cls.split(' ')[0])) continue;
    const campo = document.createElement('label'); campo.className = 'campo';
    const lugar = document.createElement('span'); lugar.className = 'sel';
    const sonda = document.createElement('select'); sonda.className = cls;
    lugar.appendChild(sonda); campo.appendChild(lugar);
    (document.querySelector('.painel-unico') || document.body).appendChild(campo);
  }
  return JSON.stringify(Array.from(document.querySelectorAll('select')).map(s => {
    const c = getComputedStyle(s);
    return {quem: (s.getAttribute('data-gesto') || s.getAttribute('data-campo')
                   || s.className || s.id || 'sem nome'),
            fundo: c.backgroundColor, aparencia: c.appearance};
  }));
})()
"""


def _luminancia(cor: str) -> float:
    numeros = [float(x) for x in re.findall(r"[\d.]+", cor)]
    alfa = numeros[3] if len(numeros) > 3 else 1.0
    r, g, b = (n * alfa + f * (1 - alfa) for n, f in zip(numeros[:3], FUNDO_DO_PAINEL, strict=True))
    return 0.299 * r + 0.587 * g + 0.114 * b


def _medir(pagina: pathlib.Path) -> list[dict]:
    gi = pytest.importorskip("gi", reason="a GUI precisa do PyGObject do sistema")
    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2

    from hefesto_dualsense4unix.interface.folha_da_casa import FOLHA_DA_CASA

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica — o WebKit não abre")
    saiu: list[str] = []
    classes = sorted(set(ABERTURA_DE_SELECT.findall(pagina.read_text(encoding="utf-8"))))
    roteiro = LER_AS_LISTAS.replace("CLASSES_AQUI", json.dumps(classes))
    ucm = WebKit2.UserContentManager()
    ucm.add_style_sheet(WebKit2.UserStyleSheet(
        FOLHA_DA_CASA, WebKit2.UserContentInjectedFrames.ALL_FRAMES,
        WebKit2.UserStyleLevel.USER, None, None))
    janela = Gtk.OffscreenWindow()
    view = WebKit2.WebView.new_with_user_content_manager(ucm)
    view.set_size_request(1212, 809)
    janela.add(view)
    janela.show_all()

    def guardou(v: object, res: object) -> None:
        try:
            saiu.append(v.evaluate_javascript_finish(res).to_string())
        except Exception as e:  # pragma: no cover
            saiu.append(f"ERRO {e}")
        Gtk.main_quit()

    def carregou(v: object, evento: object) -> None:
        if evento == WebKit2.LoadEvent.FINISHED:
            v.evaluate_javascript(roteiro, -1, None, None, None, guardou)

    view.connect("load-changed", carregou)
    view.load_uri(pagina.as_uri())
    guarda = GLib.timeout_add(30000, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        GLib.source_remove(guarda)
        janela.destroy()
    assert saiu, f"o WebKit não respondeu em 30 s em {pagina.name}"
    assert not saiu[0].startswith("ERRO"), saiu[0]
    return list(json.loads(saiu[0]))


@pytest.mark.parametrize("nome", PAGINAS)
def test_toda_caixa_de_lista_tem_fundo_escuro_no_produto(nome: str) -> None:
    listas = _medir(PUBLICADAS / nome)
    assert listas, f"{nome}: sem lista suspensa, a régua passaria com qualquer página"
    claras = [(x["quem"], x["fundo"], x["aparencia"]) for x in listas
              if x["aparencia"] != "none" or _luminancia(x["fundo"]) > LUMINANCIA_MAXIMA]
    assert not claras, (
        f"{nome}: caixa de lista com fundo claro ou desenhada pelo tema do sistema: {claras}")


@pytest.fixture
def gtk():
    gi = pytest.importorskip("gi", reason="a GUI precisa do PyGObject do sistema")
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica — o GTK não abre")
    ajustes = Gtk.Settings.get_default()
    if ajustes is None:
        pytest.skip("sem Gtk.Settings")
    guardado = (ajustes.get_property("gtk-theme-name"),
                ajustes.get_property("gtk-application-prefer-dark-theme"))
    yield ajustes
    ajustes.set_property("gtk-theme-name", guardado[0])
    ajustes.set_property("gtk-application-prefer-dark-theme", guardado[1])


@pytest.fixture
def pastas_de_temas(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> pathlib.Path:
    from gi.repository import GLib

    vazia = tmp_path / "sem-temas"
    vazia.mkdir()
    monkeypatch.setattr(GLib, "get_user_data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(GLib, "get_system_data_dirs", lambda: [str(vazia)])
    monkeypatch.setattr(pathlib.Path, "home", classmethod(lambda cls: vazia))
    return tmp_path / "themes"


def test_o_tema_que_o_disco_nao_tem_cai_no_que_obedece_a_variante_escura(
        gtk, pastas_de_temas) -> None:
    from hefesto_dualsense4unix.interface import tema_da_sessao as sessao

    gtk.set_property("gtk-theme-name", "Fantasma-dark")
    assert sessao.pedir_a_variante_escura() is True
    assert gtk.get_property("gtk-theme-name") == "Adwaita", (
        "o nome de um tema que o disco não tem ficou no GTK: ele cai no Adwaita claro, ignora a "
        "variante escura e a lista aberta de um select nasce branca")
    assert gtk.get_property("gtk-application-prefer-dark-theme") is True


def test_o_tema_que_o_disco_tem_fica_como_esta(gtk, pastas_de_temas) -> None:
    from hefesto_dualsense4unix.interface import tema_da_sessao as sessao

    (pastas_de_temas / "Presente-dark" / "gtk-3.0").mkdir(parents=True)
    (pastas_de_temas / "Presente-dark" / "gtk-3.0" / "gtk.css").write_text("", encoding="utf-8")
    gtk.set_property("gtk-theme-name", "Presente-dark")
    assert sessao.pedir_a_variante_escura() is True
    assert gtk.get_property("gtk-theme-name") == "Presente-dark"


def _tema(raiz: pathlib.Path, nome: str, folhas: dict[str, str],
          pasta_da_versao: str = "gtk-3.0") -> None:
    pasta = raiz / nome / pasta_da_versao
    pasta.mkdir(parents=True)
    for arquivo, fundo in folhas.items():
        (pasta / arquivo).write_text(f"treeview.view {{ background-color: {fundo}; }}\n",
                                     encoding="utf-8")


@pytest.mark.parametrize(("nome", "folhas", "pasta_da_versao", "esperado"), [
    ("Adwaita", {}, "", "Adwaita"),
    ("HighContrast", {}, "", "HighContrast"),
    ("Fantasma-dark", {}, "", "Adwaita"),
    ("Claro", {"gtk.css": "#ffffff"}, "gtk-3.0", "Adwaita"),
    ("Claro", {"gtk.css": "#ffffff", "gtk-dark.css": "#102030"}, "gtk-3.0", "Claro"),
    ("Claro", {"gtk.css": "#ffffff", "gtk-dark.css": "#102030"}, "gtk-3.20", "Claro"),
    ("Breeze-Dark", {"gtk.css": "#102030"}, "gtk-3.0", "Breeze-Dark"),
    ("Chaves", {"gtk-keys.css": ""}, "gtk-3.0", "Adwaita"),
])
def test_o_tema_que_pinta_escuro(pastas_de_temas, nome, folhas, pasta_da_versao, esperado) -> None:
    from hefesto_dualsense4unix.interface import tema_da_sessao as sessao

    if pasta_da_versao:
        _tema(pastas_de_temas, nome, folhas, pasta_da_versao)
    assert sessao.tema_que_pinta_escuro(nome) == esperado


_SONDA_DA_LISTA = r"""
import json, sys
from hefesto_dualsense4unix.utils.tela_de_mentira import garantir_tela_de_mentira
garantir_tela_de_mentira(anunciar=False)
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
from hefesto_dualsense4unix.interface.janela import pedir_a_variante

CLARO = sys.argv[1]
ajustes = Gtk.Settings.get_default()

def fundo_da_lista():
    janela = Gtk.OffscreenWindow()
    janela.add(Gtk.TreeView())
    janela.set_default_size(40, 40)
    janela.show_all()
    while Gtk.events_pending():
        Gtk.main_iteration()
    foto = janela.get_pixbuf()
    i = 20 * foto.get_rowstride() + 20 * foto.get_n_channels()
    cor = list(foto.get_pixels()[i:i + 3])
    janela.destroy()
    return cor

saida = {}
for nome in sys.argv[2:]:
    ajustes.set_property("gtk-theme-name", nome)
    saida[nome] = []
    for folha in ("", CLARO, ""):
        pedir_a_variante(folha)
        saida[nome].append([ajustes.get_property("gtk-theme-name"), fundo_da_lista()])
print(json.dumps(saida))
"""

CLARO = ":root{--app-bg:#eef0f5 !important;--panel:#ffffff !important;--fg:#1c1e29 !important;}"


def test_a_lista_aberta_sai_escura_com_todo_tema_e_o_claro_volta_ao_da_sessao(
        tmp_path: pathlib.Path) -> None:
    """Mede o fundo que o GTK pinta (o da lista aberta de um select) na casa escura, no tema claro
    e de volta na casa, com o tema da sessão sem a variante escura, com a variante numa pasta
    ``gtk-3.20``, ausente do disco e escuro pelo nome."""
    import os
    import subprocess

    from tests.conftest import a_sonda_do_webkit_subiu

    temas = tmp_path / "themes"
    _tema(temas, "claro-sem-variante", {"gtk.css": "#ffffff"})
    _tema(temas, "claro-versionado", {"gtk.css": "#ffffff", "gtk-dark.css": "#102030"}, "gtk-3.20")
    _tema(temas, "so-escuro-dark", {"gtk.css": "#102030"})
    nomes = ["claro-sem-variante", "claro-versionado", "so-escuro-dark", "fantasma-dark"]
    ambiente = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", XDG_DATA_HOME=str(tmp_path))
    filho = subprocess.run([sys.executable, "-c", _SONDA_DA_LISTA, CLARO, *nomes], env=ambiente,
                           capture_output=True, text=True, timeout=120)
    a_sonda_do_webkit_subiu(filho)
    lido = json.loads(filho.stdout.strip().splitlines()[-1])

    def escuro(cor: list[int]) -> bool:
        return 0.299 * cor[0] + 0.587 * cor[1] + 0.114 * cor[2] <= LUMINANCIA_MAXIMA

    for nome in nomes:
        (_, casa), (_, claro), (_, de_novo) = lido[nome]
        assert escuro(casa) and escuro(de_novo), f"{nome}: a lista da casa saiu clara: {lido[nome]}"
        if nome != "so-escuro-dark":
            assert not escuro(claro), f"{nome}: a lista do tema claro saiu escura: {lido[nome]}"
    assert lido["claro-versionado"][0] == ["claro-versionado", [16, 32, 48]], lido
    assert lido["so-escuro-dark"][0] == ["so-escuro-dark", [16, 32, 48]], lido
    assert lido["claro-sem-variante"][1][0] == "claro-sem-variante", (
        "o tema claro não voltou ao tema da sessão que a casa escura trocou", lido)
