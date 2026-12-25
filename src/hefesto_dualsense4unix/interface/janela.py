from __future__ import annotations

import atexit
import json
import pathlib
import re
import secrets
import signal
import sys
import time
import weakref
from collections.abc import Callable
from typing import Any
from urllib.parse import unquote, urlsplit

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("WebKit2", "4.1")

from gi.repository import Gdk, Gio, GLib, Gtk, WebKit2  # noqa: E402

from hefesto_dualsense4unix.interface import tema_da_sessao as tema  # noqa: E402
from hefesto_dualsense4unix.interface.folha_da_casa import (  # noqa: E402
    CLASSE_DA_ESPERA,
    CLASSE_DO_MOVIMENTO,
    CLASSE_SEM_RESPOSTA,
    FOLHA_DA_CASA,
    MENOR_QUE_CEDE,
    VISTA_DO_DESENHO,
    caminho_do_tamanho,
    escala_na_tela,
    tamanho_guardado,
    tamanho_que_cabe,
    vista_da_pagina,
    vista_na_tela,
)
from hefesto_dualsense4unix.interface.movimento_da_casa import (  # noqa: E402
    ATRASO_DO_GIRO_MS,
    DESCIDA_DO_CENTRO_PX,
    DIRECAO_DA_CASA,
    DIRECOES,
    TAMANHO_DO_GIRO_PX,
)
from hefesto_dualsense4unix.mods import meu_css as _meu_css  # noqa: E402
from hefesto_dualsense4unix.mods import tema as _tema_das_mods  # noqa: E402
from hefesto_dualsense4unix.utils import area_de_transferencia as _area  # noqa: E402
from hefesto_dualsense4unix.utils import identidade as _identidade  # noqa: E402
from hefesto_dualsense4unix.utils import xdg_paths as _xdg_paths  # noqa: E402

_CASA = _identidade.atual()


class _TemaLigado(str):
    ...


TEMA_LIGADO = _TemaLigado("")


_DITO: dict[str, tuple[str, ...]] = {}


def _dizer_uma_vez(quem: str, frases: tuple[str, ...]) -> None:
    novas = tuple(frase for frase in frases if frase)
    if _DITO.get(quem, ()) == novas:
        return
    _DITO[quem] = novas
    for frase in novas:
        print(f"[tema] {frase}", file=sys.stderr)


CONTORNAR_DE_NOVO = "window.__hefContorno && window.__hefContorno()"


def folha_do_tema() -> str:
    casa = _tema_das_mods.tema_da_casa()
    _dizer_uma_vez("tema", (casa.recusa, *casa.avisos))
    return casa.folha


def css_de_quem_usa() -> str:
    casa = _tema_das_mods.tema_da_casa()
    _dizer_uma_vez("css", (casa.recusa_do_css,))
    return casa.css


def lado_dos_botoes() -> str:
    return _tema_das_mods.tema_da_casa().botoes or tema.lado_do_sistema()


def _a_folha_do_tema(pedido: str | None) -> str:
    if pedido is None:
        return ""
    return folha_do_tema() if isinstance(pedido, _TemaLigado) else pedido


MS_ANTES_DE_RECARREGAR = 250

PERGUNTA_DA_PAGINA = (
    "JSON.stringify({titulo: document.title, caminho: location.protocol === 'file:' ? "
    "decodeURIComponent(location.pathname) : '', "
    "da_casa: !!document.querySelector('[data-campo],[data-gesto]')})"
)


def e_pagina_da_casa(resposta: str | None, pasta: pathlib.Path) -> tuple[bool, str]:
    try:
        lida = json.loads(resposta or "")
    except ValueError:
        return False, ""
    if not isinstance(lida, dict):
        return False, ""
    titulo = str(lida.get("titulo") or "")
    caminho = pathlib.Path(str(lida.get("caminho") or ""))
    mora_aqui = (caminho.is_absolute() and caminho.is_file()
                 and caminho.resolve().parent == pasta.resolve())
    return bool(mora_aqui and lida.get("da_casa") is True), titulo

DESTINOS_SEM_ARQUIVO = frozenset({"about:srcdoc", "about:blank"})


def destino_da_janela(uri: str | None, pasta: pathlib.Path) -> bool:
    if not uri:
        return False
    if uri in DESTINOS_SEM_ARQUIVO:
        return True
    partes = urlsplit(uri)
    if partes.scheme != "file" or partes.netloc not in ("", "localhost"):
        return False
    try:
        caminho = pathlib.Path(unquote(partes.path)).resolve()
        return caminho.parent == pasta.resolve()
    except (OSError, RuntimeError, ValueError):
        return False


def decidir_a_politica(decisao: Any, tipo: Any, pasta: pathlib.Path) -> bool:
    tipos = WebKit2.PolicyDecisionType
    if tipo in (tipos.NAVIGATION_ACTION, tipos.NEW_WINDOW_ACTION):
        uri = decisao.get_navigation_action().get_request().get_uri()
        if destino_da_janela(uri, pasta):
            return False
    elif tipo == tipos.RESPONSE:
        principal = getattr(decisao, "is_main_frame_main_resource", None)
        if principal is None or principal() or decisao.get_request().get_uri() in (
                DESTINOS_SEM_ARQUIVO):
            return False
    else:
        return False
    decisao.ignore()
    return True


RECARGAS_SEGUIDAS = 3

TETO_DO_RELATO = 500


class ListaComTeto(list):  # type: ignore[type-arg]

    def __init__(self, teto: int | None = TETO_DO_RELATO, itens: Any = ()) -> None:
        super().__init__(itens)
        self.teto = teto
        self.total = len(self)
        self.maior: Any = max((i for i in self if isinstance(i, int)), default=None)

    def append(self, item: Any) -> None:
        super().append(item)
        self.total += 1
        if isinstance(item, int) and (self.maior is None or item > self.maior):
            self.maior = item
        if self.teto is not None and len(self) > self.teto:
            del self[0]

    def clear(self) -> None:
        super().clear()
        self.total = 0
        self.maior = None

SEGUNDOS_PARA_ESQUECER_O_CRASH = 60.0

CANAL_PADRAO = "hefesto"

PRAZO_DA_ESPERA_MS = 3000

ROTEIRO_DA_ESPERA = (
    "(function(){var h=document.documentElement;if(!h)return;"
    f"h.classList.add('{CLASSE_DA_ESPERA}');h.classList.add('{CLASSE_DO_MOVIMENTO}');"
    "function armar(){"
    f"setTimeout(function(){{if(h.classList.contains('{CLASSE_DA_ESPERA}'))"
    f"h.classList.add('{CLASSE_SEM_RESPOSTA}');}},{PRAZO_DA_ESPERA_MS});}}"
    "if(document.readyState==='complete')armar();"
    "else window.addEventListener('load',armar,{once:true});})();"
)

ROTEIRO_DO_SELO = (
    "(function(){{var m=window.webkit&&window.webkit.messageHandlers;"
    "var h=m&&m[{canal}];if(!h)return;var cru=h.postMessage;"
    "Object.defineProperty(window,Symbol(),{{value:h}});"
    "Object.defineProperty(h,'postMessage',{{value:function(x){{"
    "return cru.call(h,{selo}+String(x));}}}});}})();"
)


def padrao_da_pasta(pasta: pathlib.Path) -> list[str]:
    return [pasta.as_uri().rstrip("/") + "/*"]


def roteiro_do_selo(canal: str, selo: str) -> str:
    return ROTEIRO_DO_SELO.format(canal=json.dumps(canal), selo=json.dumps(selo))


LARGURA_DO_DESENHO, PISO_DA_VISTA = VISTA_DO_DESENHO

ALTURA_DO_DESENHO = PISO_DA_VISTA

CSS_DA_BARRA = """
headerbar {
  min-height: 39px;
  padding-top: 0;
  padding-bottom: 0;
}
button {
  min-height: 24px;
  min-width: 24px;
  padding: 4px;
  margin: 0;
  border: none;
  border-radius: 6px;
  box-shadow: none;
  background: none;
}
button:hover {
  background-color: alpha(currentColor, 0.12);
}
button:active {
  background-color: alpha(currentColor, 0.2);
}
"""


_VAR = re.compile(r"var\(\s*(--[\w-]+)\s*(?:,\s*([^()]*))?\)")

_DICA_DA_CASA = re.compile(r"#hef-dica\.da-base\s*\{([^}]*)\}")


def _a_dica_da_casa(cores: dict[str, str]) -> dict[str, str]:
    try:
        folha = pathlib.Path(__file__).with_name("base-comum.css").read_text(encoding="utf-8")
    except OSError:
        return {}
    achada = _DICA_DA_CASA.search(folha)
    if achada is None:
        return {}
    saida = {}
    for declaracao in achada.group(1).split(";"):
        nome, _, valor = declaracao.partition(":")
        if nome.strip() in ("background", "color", "border"):
            saida[nome.strip()] = _VAR.sub(
                lambda m: cores.get(m.group(1)) or (m.group(2) or "").strip(), valor.strip())
    return saida


def css_das_pecas_gtk(folha_do_tema: str) -> dict[str, str]:
    tokens = _tema_das_mods.tokens_da_folha(folha_do_tema) if folha_do_tema else {}
    casa = _tokens_da_casa_ou_nada()
    fundo = tokens.get("--panel") or casa.get("--panel")
    letra = tokens.get("--fg") or casa.get("--fg")
    if not (fundo and letra):
        return {"barra": "", "tela": ""}
    fora = tokens.get("--texto-mudo") or (
        f"alpha({letra}, 0.6)" if "--fg" in tokens else casa.get("--texto-mudo")) or letra
    selecao = tokens.get("--sel-bg") or casa.get("--sel-bg") or fundo
    borda = tokens.get("--border-forte") or casa.get("--border-forte") or letra
    barra = (f"headerbar {{ background: {fundo}; color: {letra}; }}\n"
             f"button {{ color: {letra}; }}\n"
             f"button.titlebutton:backdrop {{ color: {fora}; }}\n")
    tela = (f"webkitwebview treeview.view {{ background-color: {fundo}; color: {letra}; }}\n"
            f"webkitwebview treeview.view:selected {{ background-color: {selecao}; "
            f"color: {letra}; }}\n"
            f"webkitwebview scrolledwindow.frame {{ background-color: {fundo}; "
            f"border-color: {borda}; }}\n")
    dica = _a_dica_da_casa({**casa, **tokens})
    if dica.get("background") and dica.get("color"):
        tela += (f"tooltip, tooltip.background {{ background-color: {dica['background']}; "
                 f"color: {dica['color']}; border: {dica.get('border') or 'none'}; "
                 "border-radius: 8px; }\n"
                 f"tooltip * {{ color: {dica['color']}; }}\n")
    return {"barra": barra, "tela": tela}


_PECAS_DA_TELA: list[Any] = []


def vestir_as_pecas_gtk(cor_da_barra: Any, folha_do_tema: str) -> dict[str, str]:
    css = css_das_pecas_gtk(folha_do_tema)
    cor_da_barra.load_from_data(css["barra"].encode("utf-8"))
    tela = Gdk.Screen.get_default()
    if tela is not None:
        if not _PECAS_DA_TELA:
            _PECAS_DA_TELA.append(Gtk.CssProvider())
            Gtk.StyleContext.add_provider_for_screen(
                tela, _PECAS_DA_TELA[0], Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        _PECAS_DA_TELA[0].load_from_data(css["tela"].encode("utf-8"))
    return css


def _cores_para_a_barra(folha_do_tema: str) -> dict[str, str]:
    casa = _tokens_da_casa_ou_nada()
    try:
        apelidos = _tema_das_mods.apelidos_da_casa()
    except OSError:
        apelidos = {}
    tokens = _tema_das_mods.tokens_da_folha(folha_do_tema) if folha_do_tema else {}
    return _tema_das_mods.valores_pintados(casa, tokens, apelidos)


def css_da_barra_de_quem_usa(meu_css: str, folha_do_tema: str = "") -> str:
    regras = _meu_css.regras_da_janela(meu_css)
    if not regras:
        _dizer_uma_vez("barra", ())
        return ""
    cores = _cores_para_a_barra(folha_do_tema)
    aceitas: list[str] = []
    recusadas: list[str] = []
    for seletor, declaracao in regras:
        texto = _VAR.sub(lambda m: cores.get(m.group(1)) or (m.group(2) or "").strip(),
                         declaracao)
        regra = f"{seletor} {{ {texto}; }}"
        try:
            Gtk.CssProvider().load_from_data(regra.encode("utf-8"))
        except GLib.Error as erro:
            recusadas.append(f"A barra da janela não aplica «{declaracao}»: {erro.message}")
            continue
        aceitas.append(regra)
    _dizer_uma_vez("barra", tuple(recusadas))
    return "\n".join(aceitas)


def vestir_a_barra_de_quem_usa(provedor: Any, meu_css: str, folha_do_tema: str = "") -> str:
    texto = css_da_barra_de_quem_usa(meu_css, folha_do_tema)
    provedor.load_from_data(texto.encode("utf-8"))
    return texto


def _tokens_da_casa_ou_nada() -> dict[str, str]:
    try:
        return _tema_das_mods.tokens_da_casa()
    except (OSError, _tema_das_mods.TemaRecusadoError) as erro:
        print(f"[tema] as cores da casa não abriram: {erro}", file=sys.stderr)
        return {}


_O_ESCURO_TROCADO: list[tuple[str, str]] = []


def o_par_claro(nome: str) -> str:
    if not nome.endswith("-dark"):
        return ""
    base = nome.removesuffix("-dark")
    pastas = [pathlib.Path(GLib.get_user_data_dir()) / "themes", pathlib.Path.home() / ".themes",
              *(pathlib.Path(d) / "themes" for d in GLib.get_system_data_dirs())]
    if base == "Adwaita" or any((p / base / "gtk-3.0" / "gtk.css").is_file() for p in pastas):
        return base
    return ""


def pedir_a_variante(folha_do_tema: str) -> bool:
    escura = _tema_das_mods.e_escuro(_tema_das_mods.tokens_da_folha(folha_do_tema),
                                     _tokens_da_casa_ou_nada())
    ajustes = Gtk.Settings.get_default()
    if escura:
        if _O_ESCURO_TROCADO and ajustes is not None:
            escuro, claro = _O_ESCURO_TROCADO.pop()
            if ajustes.get_property("gtk-theme-name") == claro:
                ajustes.set_property("gtk-theme-name", escuro)
        tema.pedir_a_variante_escura()
        return True
    if ajustes is not None:
        tema.devolver_o_tema_trocado_pelo_escuro()
        nome = str(ajustes.get_property("gtk-theme-name") or "")
        claro = o_par_claro(nome)
        if claro:
            _O_ESCURO_TROCADO[:] = [(nome, claro)]
            ajustes.set_property("gtk-theme-name", claro)
        ajustes.set_property("gtk-application-prefer-dark-theme", False)
    return False


APARENCIA_DO_MAXIMIZAR: dict[bool, tuple[str, str]] = {
    False: ("window-maximize-symbolic", "Maximizar"),
    True: ("window-restore-symbolic", "Restaurar"),
}

BOTOES_DA_BARRA = (
    ("window-close-symbolic", "fechar", "Fechar"),
    (APARENCIA_DO_MAXIMIZAR[False][0], "maximizar", APARENCIA_DO_MAXIMIZAR[False][1]),
    ("window-minimize-symbolic", "minimizar", "Minimizar"),
)

ORDEM_DA_DIREITA = tuple(reversed(BOTOES_DA_BARRA))

LADO_DO_GLIFO = 16

ESPESSURA_DO_GLIFO = 2

PONTA_REDONDA = 1

GLIFOS: dict[str, tuple[tuple[tuple[float, float], ...], ...]] = {
    "window-close-symbolic": (((4, 4), (12, 12)), ((12, 4), (4, 12))),
    "window-maximize-symbolic": (((4, 4), (12, 4), (12, 12), (4, 12), (4, 4)),),
    "window-restore-symbolic": (
        ((3, 6), (10, 6), (10, 13), (3, 13), (3, 6)),
        ((6, 6), (6, 3), (13, 3), (13, 10), (10, 10)),
    ),
    "window-minimize-symbolic": (((4, 11), (12, 11)),),
}


class GlifoDaBarra(Gtk.Image):  # type: ignore[misc]

    def do_draw(self, cr: Any) -> bool:
        tracos = GLIFOS.get(str(self.get_icon_name()[0] or ""))
        if tracos is None:
            return bool(Gtk.Image.do_draw(self, cr))
        ctx = self.get_style_context()
        cor = ctx.get_color(ctx.get_state())
        cr.translate((self.get_allocated_width() - LADO_DO_GLIFO) / 2,
                     (self.get_allocated_height() - LADO_DO_GLIFO) / 2)
        cr.set_source_rgba(cor.red, cor.green, cor.blue, cor.alpha)
        cr.set_line_width(ESPESSURA_DO_GLIFO)
        cr.set_line_cap(PONTA_REDONDA)
        cr.set_line_join(PONTA_REDONDA)
        for traco in tracos:
            cr.move_to(*traco[0])
            for ponto in traco[1:]:
                cr.line_to(*ponto)
            if traco[0] == traco[-1]:
                cr.close_path()
        cr.stroke()
        return False


def glifo_da_barra(nome_do_icone: str) -> GlifoDaBarra:
    glifo = GlifoDaBarra()
    glifo.set_from_icon_name(nome_do_icone, Gtk.IconSize.MENU)
    glifo.set_pixel_size(LADO_DO_GLIFO)
    return glifo


def botoes_na_ordem(lado: str) -> tuple[tuple[str, str, str], ...]:
    return BOTOES_DA_BARRA if lado == tema.ESQUERDA else ORDEM_DA_DIREITA


def por_os_botoes_no_lado(barra: Any, botoes: dict[str, Any], lado: str) -> None:
    ordem = [gesto for _icone, gesto, _dica in botoes_na_ordem(lado)]
    for botao in botoes.values():
        if botao.get_parent() is barra:
            barra.remove(botao)
    if lado == tema.ESQUERDA:
        for gesto in ordem:
            barra.pack_start(botoes[gesto])
    else:
        for gesto in reversed(ordem):
            barra.pack_end(botoes[gesto])
    barra.show_all()


TAMANHO_OCULTA = (LARGURA_DO_DESENHO, PISO_DA_VISTA)


def area_util(janela: Any = None, tela: Any = None) -> tuple[int, int] | None:
    tela = tela or Gdk.Display.get_default()
    if tela is None:
        return None
    gdk = janela.get_window() if janela is not None else None
    monitor = (tela.get_monitor_at_window(gdk) if gdk is not None else None) or (
        tela.get_primary_monitor() or tela.get_monitor(0))
    if monitor is None:
        return None
    area = monitor.get_workarea()
    return int(area.width), int(area.height)


def tamanho_da_janela(barra: Any, area: tuple[int, int] | None,
                      pedido: tuple[int, int] | None = None) -> dict[str, tuple[int, int]]:
    altura_da_barra = int(barra.get_preferred_height()[1])
    desenho = vista_na_tela(LARGURA_DO_DESENHO, PISO_DA_VISTA)
    largura, altura = pedido or (desenho[0], desenho[1] + altura_da_barra)
    menor = vista_na_tela(LARGURA_DO_DESENHO * MENOR_QUE_CEDE // 100,
                          PISO_DA_VISTA * MENOR_QUE_CEDE // 100)
    piso = (menor[0], menor[1] + altura_da_barra)
    if area is not None and pedido is None:
        largura, altura = min(largura, area[0]), min(altura, area[1] - altura_da_barra)
        piso = (min(piso[0], area[0]), min(piso[1], area[1]))
    return {"vista": (largura, altura), "piso": piso}


def vestir_a_janela_na_tela(janela: Any, barra: Any, area: tuple[int, int] | None,
                            pedido: tuple[int, int] | None = None,
                            de_quem_usa: Any = None) -> dict[str, tuple[int, int]]:
    if de_quem_usa is not None:
        Gtk.StyleContext.add_provider_for_screen(
            barra.get_screen(), de_quem_usa, Gtk.STYLE_PROVIDER_PRIORITY_USER)
    janela.set_titlebar(barra)
    medida = tamanho_da_janela(barra, area, pedido)
    janela.set_default_size(*medida["vista"])
    janela.set_size_request(*medida["piso"])
    return medida


SEM_JANELA_NA_TELA = "HEFESTO_SEM_JANELA"

SEGUNDOS_ENTRE_LINHAS_DE_TAMANHO = 1.0

SINAIS_DE_FIM = (signal.SIGTERM, signal.SIGHUP)


def nome_do_estado(estado: int) -> str:
    marcas = (
        (Gdk.WindowState.FULLSCREEN, "tela cheia"),
        (Gdk.WindowState.MAXIMIZED, "maximizada"),
        (Gdk.WindowState.ICONIFIED, "minimizada"),
        (Gdk.WindowState.TILED, "ladrilhada"),
    )
    for marca, nome in marcas:
        if estado & int(marca):
            return nome
    return "normal"


def janela_proibida_na_tela() -> bool:
    import os

    return bool(os.environ.get(SEM_JANELA_NA_TELA, "").strip())


def literal_js(valor: object) -> str:
    return json.dumps(valor)


def por_na_area_de_transferencia(texto: str) -> bool:
    def _agora() -> bool:
        area = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        area.set_text(texto, -1)
        area.store()
        return False

    GLib.idle_add(_agora)
    return True


def vestir_o_nome_acessivel(botao: Any, dica: str) -> None:
    acessivel = botao.get_accessible()
    if acessivel is not None:
        acessivel.set_name(dica)


TAMANHO_PADRAO = 100

ROTEIRO_DO_TAMANHO_EM_USO = (
    "(function(escolhido,uso){document.querySelectorAll("
    "'[data-id=\"tamanho-da-interface\"] button[data-v]').forEach(function(b){"
    "if(!b.hasAttribute('data-dica-do-desenho'))"
    "b.setAttribute('data-dica-do-desenho',b.getAttribute('data-dica')||'');"
    "var base=b.getAttribute('data-dica-do-desenho');"
    "b.setAttribute('data-dica',(Number(b.getAttribute('data-v'))===escolhido&&uso!==escolhido)"
    "?(base?base+'. ':'')+'Em uso: '+uso+' %, o que cabe na janela':base);});})"
)


def tamanho_da_interface() -> int:
    try:
        return int(tamanho_guardado())
    except Exception as erro:
        print(
            f"[janela] tamanho da interface: não li o arquivo ({erro!r}); fico em "
            f"{TAMANHO_PADRAO} %",
            file=sys.stderr,
        )
        return TAMANHO_PADRAO


def arquivo_do_tamanho() -> pathlib.Path | None:
    try:
        return pathlib.Path(caminho_do_tamanho())
    except Exception as erro:
        print(f"[janela] tamanho da interface: sem arquivo para vigiar ({erro!r})", file=sys.stderr)
        return None


def montar_a_barra(
    titulo: str,
    subtitulo: str,
    ao_gesto: Callable[..., None],
    cor: Any = None,
    lado: str | None = None,
) -> tuple[Any, dict[str, Any]]:
    barra = Gtk.HeaderBar()
    barra.set_show_close_button(False)
    estilo = Gtk.CssProvider()
    estilo.load_from_data(CSS_DA_BARRA.encode("utf-8"))
    provedores = [(estilo, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)]
    if cor is not None:
        provedores.append((cor, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1))
    for provedor, prioridade in provedores:
        barra.get_style_context().add_provider(provedor, prioridade)
    botoes: dict[str, Any] = {}
    for nome_do_icone, gesto, dica in BOTOES_DA_BARRA:
        botao = Gtk.Button()
        for provedor, prioridade in provedores:
            botao.get_style_context().add_provider(provedor, prioridade)
        botao.set_valign(Gtk.Align.CENTER)
        botao.set_image(glifo_da_barra(nome_do_icone))
        botao.set_relief(Gtk.ReliefStyle.NONE)
        botao.set_tooltip_text(dica)
        botao.get_style_context().add_class("titlebutton")
        botao.get_style_context().add_class(gesto)
        vestir_o_nome_acessivel(botao, dica)
        botao.connect("clicked", ao_gesto, gesto)
        botoes[gesto] = botao
    por_os_botoes_no_lado(barra, botoes, lado or tema.lado_do_sistema())
    barra.set_title(titulo)
    if subtitulo:
        barra.set_subtitle(subtitulo)
    return barra, botoes


_CACHE_LIMPO: list[bool] = []


def limpar_o_cache_uma_vez(view: Any) -> None:
    if _CACHE_LIMPO:
        return
    _CACHE_LIMPO.append(True)
    tipos = WebKit2.WebsiteDataTypes
    view.get_context().get_website_data_manager().clear(
        tipos.DISK_CACHE | tipos.MEMORY_CACHE | tipos.OFFLINE_APPLICATION_CACHE, 0, None,
        _ao_limpar_o_cache)


def _ao_limpar_o_cache(gerente: Any, resultado: Any) -> None:
    try:
        gerente.clear_finish(resultado)
    except GLib.Error as erro:
        print(f"[cache] não limpou o cache das páginas: {erro.message}", file=sys.stderr)


def vestir_a_cara_do_maximizar(botoes: dict[str, Any], maximizada: bool) -> bool:
    botao = botoes.get("maximizar")
    if botao is None:
        return False
    nome_do_icone, dica = APARENCIA_DO_MAXIMIZAR[bool(maximizada)]
    imagem = botao.get_image()
    if imagem is None:
        return False
    imagem.set_from_icon_name(nome_do_icone, Gtk.IconSize.MENU)
    botao.set_tooltip_text(dica)
    vestir_o_nome_acessivel(botao, dica)
    return True


class PonteDaTela:
    def __init__(
        self,
        *,
        canal: str = CANAL_PADRAO,
        ao_receber: Callable[[dict[str, Any]], None] | None = None,
        ao_recusar: Callable[[str, str], None] | None = None,
        folha: str | None = FOLHA_DA_CASA,
        esperar_a_pintura: bool = False,
        tema_de_cores: str | None = TEMA_LIGADO,
        meu_css: str | None = None,
        pasta: pathlib.Path | None = None,
    ) -> None:
        self.canal = canal
        self._so_na_pasta = padrao_da_pasta(pasta) if pasta is not None else None
        self._ao_receber = ao_receber
        self._ao_recusar = ao_recusar
        self.recusas: ListaComTeto = ListaComTeto()
        self.chamadas = 0

        ucm = WebKit2.UserContentManager()
        ucm.register_script_message_handler(canal)
        ucm.connect(f"script-message-received::{canal}", self._da_tela)
        self.selo = secrets.token_hex(16)
        ucm.add_script(
            WebKit2.UserScript(
                roteiro_do_selo(canal, self.selo),
                WebKit2.UserContentInjectedFrames.TOP_FRAME,
                WebKit2.UserScriptInjectionTime.START,
                self._so_na_pasta,
                None,
            )
        )
        self.folha_da_casa = folha or ""
        self.tema_de_cores = _a_folha_do_tema(tema_de_cores)
        self.meu_css = (css_de_quem_usa() if meu_css is None and isinstance(
            tema_de_cores, _TemaLigado) else meu_css or "")
        self.ucm = ucm
        self._por_as_folhas()
        if esperar_a_pintura:
            ucm.add_script(
                WebKit2.UserScript(
                    ROTEIRO_DA_ESPERA,
                    WebKit2.UserContentInjectedFrames.TOP_FRAME,
                    WebKit2.UserScriptInjectionTime.START,
                    self._so_na_pasta,
                    None,
                )
            )
        self.view = WebKit2.WebView.new_with_user_content_manager(ucm)
        limpar_o_cache_uma_vez(self.view)
        self.view.connect("context-menu", self._calar_o_menu_do_webkit)

    def _por_as_folhas(self) -> None:
        for estilo in (self.folha_da_casa, self.tema_de_cores, self.meu_css):
            if not estilo:
                continue
            self.ucm.add_style_sheet(
                WebKit2.UserStyleSheet(
                    estilo,
                    WebKit2.UserContentInjectedFrames.TOP_FRAME,
                    WebKit2.UserStyleLevel.USER,
                    None,
                    None,
                )
            )

    def trocar_o_tema(self, folha_do_tema: str, meu_css: str | None = None) -> None:
        self.ucm.remove_all_style_sheets()
        self.tema_de_cores = folha_do_tema
        if meu_css is not None:
            self.meu_css = meu_css
        self._por_as_folhas()
        self.rodar(CONTORNAR_DE_NOVO)

    @staticmethod
    def _calar_o_menu_do_webkit(_view: Any, _menu: Any, _evento: Any, _resultado: Any) -> bool:
        return True

    def dizer(self, funcao: str, *argumentos: object) -> None:
        crus = ", ".join(literal_js(a) for a in argumentos)
        self.rodar(f"{funcao}({crus})")

    def rodar(self, script: str) -> None:
        self.chamadas += 1
        self.view.evaluate_javascript(script, -1, None, None, None, None, None)

    def perguntar(
        self,
        js: str,
        resposta: Callable[[str | None, Exception | None], None],
    ) -> None:
        self.chamadas += 1

        def terminou(view: Any, res: Any, _u: Any = None) -> None:
            try:
                valor = view.evaluate_javascript_finish(res)
            except Exception as erro:
                resposta(None, erro)
                return
            resposta(None if valor is None else valor.to_string(), None)

        self.view.evaluate_javascript(js, -1, None, None, None, terminou, None)

    def _da_tela(self, _ucm: Any, resultado: Any) -> None:
        valor = resultado.get_js_value() if hasattr(resultado, "get_js_value") else resultado
        try:
            bruto = valor.to_string()
        except Exception as erro:
            self._recusar("a mensagem não virou texto", repr(erro))
            return
        if not bruto.startswith(self.selo):
            self._recusar("a mensagem não veio do quadro de cima", bruto)
            return
        self.receber_texto(bruto[len(self.selo):])

    def receber_texto(self, bruto: str) -> None:
        try:
            objeto = json.loads(bruto)
        except (TypeError, ValueError) as erro:
            self._recusar(f"não é JSON ({erro})", str(bruto))
            return
        if not isinstance(objeto, dict):
            self._recusar(f"JSON válido, mas não é objeto (veio {type(objeto).__name__})", bruto)
            return
        if self._ao_receber is not None:
            self._ao_receber(objeto)

    def _recusar(self, motivo: str, bruto: str) -> None:
        self.recusas.append((motivo, bruto[:200]))
        if self._ao_recusar is not None:
            self._ao_recusar(motivo, bruto)
        else:
            print(f"ponte: gesto RECUSADO — {motivo}: {bruto[:200]!r}", file=sys.stderr)


class GiroDaEspera:
    def __init__(self, view: Any, chave: str = DIRECAO_DA_CASA) -> None:
        from gi.repository import GdkPixbuf

        self._view = view
        carregador = GdkPixbuf.PixbufLoader.new_with_type("svg")
        carregador.set_size(TAMANHO_DO_GIRO_PX * 4, TAMANHO_DO_GIRO_PX * 4)
        carregador.write(DIRECOES[chave].giro.encode("utf-8"))
        carregador.close()
        self._imagem = Gtk.Image.new_from_gicon(carregador.get_pixbuf(), Gtk.IconSize.DIALOG)
        self._imagem.set_halign(Gtk.Align.CENTER)
        self._imagem.set_valign(Gtk.Align.CENTER)
        self._imagem.set_no_show_all(True)
        volta = Gtk.CssProvider()
        volta.load_from_data(
            ("@keyframes hef-gira{to{-gtk-icon-transform:rotate(1turn);}}"
             f"image{{animation:hef-gira {DIRECOES[chave].giro_ms}ms linear infinite;}}").encode())
        self._imagem.get_style_context().add_provider(
            volta, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.camada = Gtk.Overlay()
        self.camada.add(view)
        self.camada.add_overlay(self._imagem)
        self.camada.set_overlay_pass_through(self._imagem, True)
        self._armado = 0
        self._tique = 0

    def armar(self) -> None:
        self.soltar()
        self._armado = GLib.timeout_add(ATRASO_DO_GIRO_MS, self._mostrar)

    def soltar(self) -> None:
        if self._armado:
            GLib.source_remove(self._armado)
            self._armado = 0
        if self._tique:
            self._view.remove_tick_callback(self._tique)
            self._tique = 0
        if self.visivel:
            self._imagem.hide()
            self._view.queue_draw()

    @property
    def visivel(self) -> bool:
        return bool(self._imagem.get_visible())

    def _mostrar(self) -> bool:
        self._armado = 0
        self._por_no_lugar()
        self._imagem.show()
        self._view.queue_draw()
        if not self._tique:
            self._tique = self._view.add_tick_callback(self._a_cada_quadro)
        return False

    def _medida(self) -> tuple[int, int]:
        zoom = escala_na_tela(self._view)
        return round(TAMANHO_DO_GIRO_PX * zoom), round(DESCIDA_DO_CENTRO_PX * zoom)

    def _por_no_lugar(self) -> None:
        lado, descida = self._medida()
        self._imagem.set_pixel_size(lado)
        self._imagem.set_margin_top(2 * descida)

    @staticmethod
    def _gira() -> bool:
        ajustes = Gtk.Settings.get_default()
        return bool(ajustes is None or ajustes.get_property("gtk-enable-animations"))

    def _a_cada_quadro(self, view: Any, _relogio: Any) -> bool:
        self._por_no_lugar()
        if self._gira():
            view.queue_draw()
        return True


_PAGINAS_NO_AR: weakref.WeakSet[JanelaDaAba] = weakref.WeakSet()


def _encerrar_as_paginas() -> None:
    for tela in list(_PAGINAS_NO_AR):
        tela.encerrar_a_pagina()


atexit.register(_encerrar_as_paginas)


class JanelaDaAba:
    def __init__(
        self,
        *,
        arquivo: pathlib.Path,
        titulo_esperado: str | None,
        ao_carregar: Callable[[], None],
        ao_receber: Callable[[dict[str, Any]], None] | None = None,
        ao_recusar: Callable[[str, str], None] | None = None,
        ao_sair_da_aba: Callable[[str], None] | None = None,
        ao_falhar: Callable[[str], None] | None = None,
        ao_morrer_a_pagina: Callable[[str], None] | None = None,
        oculta: bool = False,
        titulo: str = _CASA.nome_longo,
        subtitulo: str = "",
        canal: str = CANAL_PADRAO,
        folha: str | None = FOLHA_DA_CASA,
        tamanho: tuple[int, int] | None = None,
        esperar_a_pintura: bool = False,
        tema_de_cores: str | None = TEMA_LIGADO,
    ) -> None:
        self.arquivo = arquivo
        self.titulo_esperado = titulo_esperado
        self._ao_carregar = ao_carregar
        self._ao_sair_da_aba = ao_sair_da_aba
        self._ao_falhar = ao_falhar
        self._ao_morrer_a_pagina = ao_morrer_a_pagina
        self.morreu: str | None = None
        self.oculta = oculta
        self.primeira_carga = True
        self.na_aba = False
        self.mortes: list[str] = []
        self.recargas = 0
        self._viva_desde = time.monotonic()
        self._nasceu = time.monotonic()
        self._fim_dito = False
        self._saindo = False
        self._motivo_pedido: str | None = None
        self._sinal_recebido = False
        self.mudancas_de_tamanho = 0
        self._tamanho_visto: tuple[int, int, str, int, str] | None = None
        self._tamanho_por_dizer: tuple[int, int, str, int, str] | None = None
        self._tamanho_dito_em = float("-inf")
        self._tamanho_agendado = False

        _xdg_paths.fechar_as_pastas_do_produto()
        self.ponte = PonteDaTela(
            canal=canal, ao_receber=ao_receber, ao_recusar=ao_recusar, folha=folha,
            esperar_a_pintura=esperar_a_pintura, tema_de_cores=tema_de_cores,
            pasta=arquivo.parent,
        )
        self.view = self.ponte.view
        _area.receber(por_na_area_de_transferencia)
        self._lado = (lado_dos_botoes() if isinstance(tema_de_cores, _TemaLigado)
                      else tema.lado_do_sistema())
        self._barra: Any = None
        self._vigias_das_opcoes: list[Any] = []
        self._vigia_do_tema = (self._vigiar_o_tema()
                               if isinstance(tema_de_cores, _TemaLigado) else None)
        if self._vigia_do_tema is not None:
            self._vigiar_as_opcoes_dos_temas()
        self._cor_da_barra = Gtk.CssProvider()
        vestir_as_pecas_gtk(self._cor_da_barra, self.ponte.tema_de_cores)
        self._barra_de_quem_usa = Gtk.CssProvider()
        self.tamanho_aplicado: int | None = None
        self.tamanho_escolhido = TAMANHO_PADRAO
        self._dica_cedida: tuple[int, int] | None = None
        self._pagina_no_ar = False
        self._vigia_do_tamanho = self._vigiar_o_tamanho()
        self._vigiar_o_texto_do_sistema()
        self.view.connect("load-changed", self._carregou)
        self.view.connect("size-allocate", self._a_vista_mudou)
        self.view.connect("web-process-terminated", self._morreu_a_pagina)
        self.view.connect("decide-policy", self._decidir_a_politica)
        _PAGINAS_NO_AR.add(self)

        if not oculta and janela_proibida_na_tela():
            print(
                f"[janela] {SEM_JANELA_NA_TELA} está no ambiente: abrindo "
                f"OCULTA em vez de na tela ({titulo}).",
                file=sys.stderr,
            )
            oculta = True
            self.oculta = True

        tema.adotar_o_tema_da_sessao()
        pedir_a_variante(self.ponte.tema_de_cores)
        tema.adotar_a_barra_da_sessao()

        self._botoes_da_barra: dict[str, Any] = {}

        if oculta:
            self.janela: Any = Gtk.OffscreenWindow()
            self.janela.set_default_size(*(tamanho or TAMANHO_OCULTA))
            self._vista_pedida = tamanho or TAMANHO_OCULTA
        else:
            self.janela = Gtk.Window(title=f"{titulo} — {subtitulo}" if subtitulo else titulo)
            barra, self._botoes_da_barra = montar_a_barra(
                titulo, subtitulo or "", self._gesto_da_barra, cor=self._cor_da_barra,
                lado=self._lado,
            )
            self._barra = barra
            vestir_a_barra_de_quem_usa(self._barra_de_quem_usa, self.ponte.meu_css,
                                       self.ponte.tema_de_cores)
            self._vista_pedida = vestir_a_janela_na_tela(
                self.janela, barra, area_util(), tamanho, self._barra_de_quem_usa)["vista"]
            self.janela.connect("window-state-event", self._a_barra_se_refaz)
            self.janela.connect("window-state-event", self._o_tamanho_mudou)
            self.janela.connect("configure-event", self._o_tamanho_mudou)
            self.janela.connect("destroy", self._ao_destruir)
        self.aplicar_o_tamanho_guardado()
        self.giro = GiroDaEspera(self.view) if esperar_a_pintura else None
        self.janela.add(self.giro.camada if self.giro is not None else self.view)
        self.janela.show_all()
        if self.giro is not None:
            self.giro.armar()
        self.view.load_uri(arquivo.as_uri())

    def vista(self) -> tuple[int, int]:
        largura, altura = self.view.get_allocated_width(), self.view.get_allocated_height()
        if largura > 1 and altura > 1:
            return largura, altura
        return self._vista_pedida

    def aplicar_o_tamanho_guardado(self) -> bool:
        self.tamanho_escolhido = tamanho_da_interface()
        return self.aplicar_o_tamanho()

    def aplicar_o_tamanho(self) -> bool:
        largura, altura = self.vista()
        em_uso = tamanho_que_cabe(self.tamanho_escolhido, *vista_da_pagina(largura, altura))
        mudou = em_uso != self.tamanho_aplicado
        if mudou:
            self.view.set_zoom_level(em_uso / 100)
            antes, self.tamanho_aplicado = self.tamanho_aplicado, em_uso
            if antes is not None or em_uso != self.tamanho_escolhido:
                cede = (f" (escolhido {self.tamanho_escolhido} %; a vista de {largura}x{altura} "
                        "não comporta mais)" if em_uso != self.tamanho_escolhido else "")
                de = f"{antes} % -> " if antes is not None else ""
                print(f"[janela] tamanho da interface: {de}{em_uso} %{cede}", file=sys.stderr)
        self._dizer_o_tamanho_em_uso()
        return mudou

    def _dizer_o_tamanho_em_uso(self, *, pagina_nova: bool = False) -> None:
        if pagina_nova:
            self._pagina_no_ar, self._dica_cedida = True, None
        if self.tamanho_aplicado is None or not self._pagina_no_ar:
            return
        par = (self.tamanho_escolhido, self.tamanho_aplicado)
        cede = par[0] != par[1]
        if (par if cede else None) == self._dica_cedida:
            return
        self._dica_cedida = par if cede else None
        self.ponte.rodar(f"{ROTEIRO_DO_TAMANHO_EM_USO}({par[0]},{par[1]})")

    def _a_vista_mudou(self, *_args: Any) -> None:
        self.aplicar_o_tamanho()

    def _o_texto_do_sistema_mudou(self, *_args: Any) -> None:
        if self._barra is not None:
            medida = tamanho_da_janela(self._barra, area_util(self.janela))
            self.janela.set_size_request(*medida["piso"])
        self.aplicar_o_tamanho()

    def _vigiar_o_texto_do_sistema(self) -> None:
        tela = Gdk.Screen.get_default()
        if tela is None:
            return
        vigia = tela.connect("notify::resolution", self._o_texto_do_sistema_mudou)

        def soltar(_view: Any) -> None:
            if tela.handler_is_connected(vigia):
                tela.disconnect(vigia)

        self.view.connect("destroy", soltar)

    def _vigiar_o_tamanho(self) -> Any:
        arquivo = arquivo_do_tamanho()
        if arquivo is None:
            return None
        try:
            monitor = Gio.File.new_for_path(str(arquivo)).monitor_file(
                Gio.FileMonitorFlags.WATCH_MOVES, None
            )
        except GLib.Error as erro:
            print(f"[janela] tamanho da interface: não consegui vigiar {arquivo} ({erro})",
                  file=sys.stderr)
            return None
        monitor.connect("changed", self._o_arquivo_do_tamanho_mudou)
        return monitor

    def _o_arquivo_do_tamanho_mudou(self, *_args: Any) -> None:
        self.aplicar_o_tamanho_guardado()

    def _vigiar_o_tema(self) -> Any:
        from hefesto_dualsense4unix.mods.instalador import Lugares

        registro = Lugares.do_xdg().registro
        try:
            monitor = Gio.File.new_for_path(str(registro)).monitor_file(
                Gio.FileMonitorFlags.WATCH_MOVES, None
            )
        except GLib.Error as erro:
            print(f"[janela] tema: não consegui vigiar {registro} ({erro})", file=sys.stderr)
            return None
        monitor.connect("changed", self._o_registro_das_extensoes_mudou)
        monitor.connect("changed", self._o_lado_dos_botoes_pode_ter_mudado)
        monitor.connect("changed", self._vigiar_as_opcoes_dos_temas)
        return monitor

    def _vigiar_as_opcoes_dos_temas(self, *_args: Any) -> None:
        for antigo in self._vigias_das_opcoes:
            antigo.cancel()
        self._vigias_das_opcoes = []
        for arquivo in _tema_das_mods.arquivos_de_opcoes_dos_temas():
            pai = arquivo.parent
            existente = pai
            while not existente.exists() and existente != existente.parent:
                existente = existente.parent
            try:
                if existente == pai:
                    monitor = Gio.File.new_for_path(str(arquivo)).monitor_file(
                        Gio.FileMonitorFlags.WATCH_MOVES, None)
                    monitor.connect("changed", self._o_registro_das_extensoes_mudou)
                    monitor.connect("changed", self._o_lado_dos_botoes_pode_ter_mudado)
                else:
                    monitor = Gio.File.new_for_path(str(existente)).monitor_directory(
                        Gio.FileMonitorFlags.WATCH_MOVES, None)
                    monitor.connect("changed", self._o_nivel_de_baixo_nasceu)
            except GLib.Error as erro:
                print(f"[janela] tema: não consegui vigiar {arquivo} ({erro})", file=sys.stderr)
                continue
            self._vigias_das_opcoes.append(monitor)

    def _o_nivel_de_baixo_nasceu(self, _monitor: Any, _arquivo: Any, _outro: Any,
                                 evento: Any) -> None:
        nasceu = (Gio.FileMonitorEvent.CREATED, Gio.FileMonitorEvent.MOVED_IN,
                  Gio.FileMonitorEvent.RENAMED)
        if evento not in nasceu:
            return
        self._vigiar_as_opcoes_dos_temas()
        self._o_registro_das_extensoes_mudou()
        self._o_lado_dos_botoes_pode_ter_mudado()

    def _o_registro_das_extensoes_mudou(self, *_args: Any) -> None:
        folha, meu = folha_do_tema(), css_de_quem_usa()
        if folha != self.ponte.tema_de_cores or meu != self.ponte.meu_css:
            self.trocar_o_tema(folha, meu)

    def _o_lado_dos_botoes_pode_ter_mudado(self, *_args: Any) -> None:
        self.trocar_o_lado(lado_dos_botoes())

    def trocar_o_lado(self, lado: str) -> bool:
        if lado == self._lado:
            return False
        self._lado = lado
        if self._barra is not None:
            por_os_botoes_no_lado(self._barra, self._botoes_da_barra, lado)
        print(f"[janela] botões: {lado}", file=sys.stderr)
        return True

    def trocar_o_tema(self, folha_do_tema: str, meu_css: str | None = None) -> None:
        self.ponte.trocar_o_tema(folha_do_tema, meu_css)
        vestir_as_pecas_gtk(self._cor_da_barra, folha_do_tema)
        vestir_a_barra_de_quem_usa(self._barra_de_quem_usa, self.ponte.meu_css, folha_do_tema)
        escura = pedir_a_variante(folha_do_tema)
        print(f"[janela] tema: {'ligado' if folha_do_tema else 'desligado'}, variante "
              f"{'escura' if escura else 'clara'}, css de quem usa "
              f"{'ligado' if self.ponte.meu_css else 'desligado'}", file=sys.stderr)

    ATRASOS_DO_REDESENHO_MS = (60, 300)

    def _a_barra_se_refaz(self, _janela: Any, evento: Any) -> bool:
        mudou = int(getattr(evento, "changed_mask", 0) or 0)
        estado = int(getattr(evento, "new_window_state", 0) or 0)

        vestir_a_cara_do_maximizar(
            self._botoes_da_barra, bool(estado & int(Gdk.WindowState.MAXIMIZED))
        )

        if not (mudou & ~int(Gdk.WindowState.FOCUSED)):
            return False

        for atraso in self.ATRASOS_DO_REDESENHO_MS:
            GLib.timeout_add(atraso, self._repintar_a_decoracao)
        return False

    def anotar_o_fim(self, motivo: str) -> bool:
        if self._fim_dito:
            return False
        self._fim_dito = True
        aberta = time.monotonic() - self._nasceu
        print(f"[janela] fechou: {motivo} · aberta há {aberta:.0f} s", file=sys.stderr)
        return True

    def _ao_destruir(self, _janela: Any) -> None:
        self.anotar_o_fim(
            self._motivo_pedido
            or "destroy sem pedido da própria janela (Alt+F4, compositor ou sistema)"
        )
        self.encerrar_a_pagina()
        Gtk.main_quit()

    def encerrar_a_pagina(self) -> None:
        if self._saindo:
            return
        self._saindo = True
        self.view.terminate_web_process()

    def fechar_por_sinal(self, sinais: tuple[signal.Signals, ...] = SINAIS_DE_FIM) -> list[int]:
        return [
            GLib.unix_signal_add(GLib.PRIORITY_HIGH, int(sinal), self._chegou_o_sinal, int(sinal))
            for sinal in sinais
            if signal.getsignal(sinal) is not signal.SIG_IGN
        ]

    def _chegou_o_sinal(self, numero: int) -> bool:
        if not self._sinal_recebido:
            self._sinal_recebido = True
            self.fechar(f"sinal {signal.Signals(numero).name}")
        return True

    def _o_tamanho_mudou(self, *_args: Any) -> bool:
        largura, altura = self.janela.get_size()
        self.anotar_o_tamanho(largura, altura)
        return False

    def _o_monitor(self) -> str:
        gdk = self.janela.get_window()
        tela = Gdk.Display.get_default()
        if gdk is None or tela is None:
            return "?"
        atual = tela.get_monitor_at_window(gdk)
        for n in range(tela.get_n_monitors()):
            if tela.get_monitor(n) == atual:
                return str(n)
        return "?"

    def anotar_o_tamanho(self, largura: int, altura: int) -> bool:
        gdk = self.janela.get_window()
        estado = nome_do_estado(int(gdk.get_state())) if gdk is not None else "normal"
        visto = (largura, altura, self._o_monitor(), int(self.janela.get_scale_factor()), estado)
        if visto == self._tamanho_visto:
            return False
        self._tamanho_visto = visto
        self._tamanho_por_dizer = visto
        self.mudancas_de_tamanho += 1
        espera = self._tamanho_dito_em + SEGUNDOS_ENTRE_LINHAS_DE_TAMANHO - time.monotonic()
        if espera <= 0:
            self._dizer_o_tamanho()
        elif not self._tamanho_agendado:
            self._tamanho_agendado = True
            GLib.timeout_add(int(espera * 1000) + 1, self._dizer_o_tamanho_adiado)
        return True

    def _dizer_o_tamanho_adiado(self) -> bool:
        self._tamanho_agendado = False
        self._dizer_o_tamanho()
        return False

    def _dizer_o_tamanho(self) -> None:
        visto = self._tamanho_por_dizer
        if visto is None:
            return
        self._tamanho_por_dizer = None
        self._tamanho_dito_em = time.monotonic()
        largura, altura, monitor, escala, estado = visto
        print(
            f"[janela] tamanho: {largura}x{altura} · monitor {monitor} · escala {escala}"
            f" · estado {estado}",
            file=sys.stderr,
        )

    def fechar(self, motivo: str = "Fechar da barra ou do menu do botão direito") -> None:
        if self.oculta:
            self.anotar_o_fim(motivo)
            self.encerrar_a_pagina()
            self.janela.destroy()
            Gtk.main_quit()
        else:
            self._motivo_pedido = motivo
            self.janela.close()

    def _gesto_da_barra(self, _botao: Any, gesto: str) -> None:
        if gesto == "fechar":
            self.fechar()
        elif gesto == "minimizar":
            self.janela.iconify()
        elif gesto == "maximizar":
            if self.janela.is_maximized():
                self.janela.unmaximize()
            else:
                self.janela.maximize()

    def _repintar_a_decoracao(self) -> bool:
        self.janela.queue_resize()
        barra = self.janela.get_titlebar()
        if barra is not None:
            barra.hide()
            barra.show_all()
            barra.queue_resize()
        gdk = self.janela.get_window()
        if gdk is not None:
            gdk.invalidate_rect(None, True)
        self.janela.queue_draw()
        return False

    def pintou(self) -> None:
        if self.giro is not None:
            self.giro.soltar()

    def _carregou(self, _view: Any, evento: Any) -> None:
        if evento == WebKit2.LoadEvent.STARTED and self.giro is not None:
            self.giro.armar()
        if evento != WebKit2.LoadEvent.FINISHED:
            return
        self._dizer_o_tamanho_em_uso(pagina_nova=True)
        self._confirmar_a_pagina()

    def _confirmar_a_pagina(self) -> None:
        def respondeu(resposta: str | None, erro: Exception | None) -> None:
            if erro is not None:
                self._morrer(f"a página não respondeu: {erro}")
                return
            titulo: str | None
            if self.titulo_esperado is None:
                reconhecida, titulo = e_pagina_da_casa(resposta, self.arquivo.parent)
            else:
                titulo = resposta
                reconhecida = self.titulo_esperado in (titulo or "")
            if not reconhecida:
                if self.primeira_carga:
                    self._morrer(f"carregou OUTRA página: título {titulo!r}")
                else:
                    self._saiu_da_aba(titulo or "(sem título)")
                return
            self.primeira_carga = False
            self.na_aba = True
            self._viva_desde = time.monotonic()
            self._ao_carregar()

        pergunta = "document.title" if self.titulo_esperado is not None else PERGUNTA_DA_PAGINA
        self.ponte.perguntar(pergunta, respondeu)

    def _decidir_a_politica(self, _view: Any, decisao: Any, tipo: Any) -> bool:
        return decidir_a_politica(decisao, tipo, self.arquivo.parent)

    def _morreu_a_pagina(self, _view: Any, motivo: Any) -> None:
        if self._saindo:
            return
        nome = getattr(motivo, "value_nick", None) or str(motivo)
        self.mortes.append(str(nome))
        self.na_aba = False
        print(f"[página morreu] o processo web do WebKit terminou ({nome})",
              file=sys.stderr)
        if self._ao_morrer_a_pagina is not None:
            self._ao_morrer_a_pagina(str(nome))
        if time.monotonic() - self._viva_desde >= SEGUNDOS_PARA_ESQUECER_O_CRASH:
            self.recargas = 0
        if self.recargas >= RECARGAS_SEGUIDAS:
            print(f"[página morreu] {self.recargas} recargas seguidas sem a "
                  f"página parar de pé — não recarrego de novo.", file=sys.stderr)
            print(
                f"[janela] sem recarga: o processo web terminou ({nome}) · aberta há "
                f"{time.monotonic() - self._nasceu:.0f} s",
                file=sys.stderr,
            )
            return
        self.recargas += 1
        self._viva_desde = time.monotonic()
        GLib.timeout_add(MS_ANTES_DE_RECARREGAR, self._recarregar)

    def _recarregar(self) -> bool:
        print(f"[página morreu] recarregando ({self.recargas}/{RECARGAS_SEGUIDAS})",
              file=sys.stderr)
        if self.primeira_carga:
            self.view.load_uri(self.arquivo.as_uri())
        else:
            self.view.reload()
        return False

    def _saiu_da_aba(self, titulo: str) -> None:
        if not self.na_aba:
            return
        self.na_aba = False
        if self._ao_sair_da_aba is not None:
            self._ao_sair_da_aba(titulo)
        else:
            print(f"[fora da aba] {titulo} — o mockup estático; a pintura pausou.")

    def _morrer(self, motivo: str) -> None:
        self.morreu = motivo
        if self._ao_falhar is not None:
            self._ao_falhar(motivo)
            return
        print(f"ERRO DE CARGA: {motivo}", file=sys.stderr)
        self.fechar(f"a carga falhou ({motivo})")


    def fotografar(self, destino: str) -> bool:
        if not isinstance(self.janela, Gtk.OffscreenWindow):
            print("foto: só a janela OCULTA se fotografa (use --oculta)", file=sys.stderr)
            return False
        pix = self.janela.get_pixbuf()
        if pix is None:
            print("foto: a janela oculta ainda não tem pixbuf", file=sys.stderr)
            return False
        pix.savev(destino, "png", [], [])
        print(f"foto: {destino}")
        return True
