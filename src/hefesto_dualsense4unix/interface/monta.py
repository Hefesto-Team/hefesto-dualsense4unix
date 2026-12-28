import base64, csv, functools, hashlib, html, pathlib, re
from collections.abc import Sequence
from html.parser import HTMLParser
from typing import Any

import onde
from hefesto_dualsense4unix.utils import i18n
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.repo_files import encontrar_glifo, ler_arquivo_do_repo

R = pathlib.Path(__file__).resolve().parent
_F = pathlib.Path(__file__).resolve().parent
TOPO = (_F / "topo.html").read_text()
FIM  = (_F / "fim.html").read_text()
DS   = (_F / "ds_limpo.svg").read_text()

BASE_CSS = (_F / "base-comum.css").read_text(encoding="utf-8")
BASE_JS = i18n.com_as_linguas((_F / "base-comum.js").read_text(encoding="utf-8"))
ESMAECIDO_PELO_JOGO = "{" + BASE_CSS.split(".governado-pelo-jogo{", 1)[1].split("}", 1)[0] + "}"

FIM_DA_ABA = '<script id="base-comum">'


ID_DA_CSP = "csp-da-pagina"

_CHARSET = re.compile(r"""<meta charset=(["']?)[^"'>]*\1\s*/?>""")
_CABECA = re.compile(r"<head[^>]*>")


class _Manipuladores(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.valores: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.valores += [v for k, v in attrs if k.startswith("on") and v]


def manipuladores_da_pagina(doc: str) -> list[str]:
    leitor = _Manipuladores()
    leitor.feed(doc)
    leitor.close()
    return list(dict.fromkeys(leitor.valores))


def hash_da_csp(texto: str) -> str:
    return "'sha256-" + base64.b64encode(hashlib.sha256(texto.encode("utf-8")).digest()).decode() + "'"


def csp_da_pagina(doc: str) -> str:
    from hefesto_dualsense4unix.interface.desenho_da_experimental import MANIPULADORES_DA_PINTURA
    hashes = [hash_da_csp(m) for m in dict.fromkeys(
        [*manipuladores_da_pagina(doc), *MANIPULADORES_DA_PINTURA])]
    atributos = "'unsafe-hashes' " + " ".join(hashes) if hashes else "'none'"
    return ("default-src 'none'; script-src 'unsafe-inline'; "
            f"script-src-attr {atributos}; style-src 'unsafe-inline'; img-src data:; "
            "font-src data: file:; connect-src 'none'; frame-src about:; object-src 'none'; "
            "form-action 'none'; base-uri about:")


def com_a_csp(doc: str) -> str:
    if f'id="{ID_DA_CSP}"' in doc:
        raise SystemExit("ERRO: a CSP já está nesta página; a CSP entra uma vez só")
    achou = _CHARSET.search(doc) or _CABECA.search(doc)
    if achou is None:
        raise SystemExit("ERRO: a página não tem `<meta charset=...>` nem `<head>` para a CSP vir depois")
    meta = (f'\n<meta id="{ID_DA_CSP}" http-equiv="Content-Security-Policy" '
            f'content="{csp_da_pagina(doc)}">')
    return doc[:achou.end()] + meta + doc[achou.end():]


def com_a_base(doc: str) -> str:
    if 'id="base-comum"' in doc:
        raise SystemExit("ERRO: a base comum já está nesta página; a base entra uma vez só")
    if doc.count("</head>") != 1 or doc.count("</body>") != 1:
        raise SystemExit("ERRO: a página não tem um `</head>` e um `</body>` para a base comum")
    doc = doc.replace("</head>", f'<style id="base-comum">\n{BASE_CSS}</style>\n</head>', 1)
    doc = doc.replace("</body>", f"{FIM_DA_ABA}\n{BASE_JS}</script>\n</body>", 1)
    return com_a_csp(doc)

LOGO = (R / "assets/hefesto-logo.svg").read_text()

MARCA_DA_LOGO = '<div class="logo"><!--LOGO--></div>'


def _logo_em_linha(x: str) -> str:
    x = re.sub(r"<\?xml[^>]*\?>\s*", "", x).strip()
    return re.sub(r'<svg width="\d+" height="\d+"', '<svg width="40" height="40"',
                  x, count=1)


if TOPO.count(MARCA_DA_LOGO) != 1:
    raise SystemExit(f"ERRO: a âncora da logo aparece {TOPO.count(MARCA_DA_LOGO)}× "
                     f"no topo.html (tem de ser 1) —\n  {MARCA_DA_LOGO}")
TOPO = TOPO.replace(MARCA_DA_LOGO,
                    f'<div class="logo">{_logo_em_linha(LOGO)}</div>', 1)

ABAS = [("Jogar","01-jogar"),("Gatilhos","03-gatilhos"),
        ("Iluminação","04-iluminacao"),("Vibração","05-vibracao"),("Navegação","06-navegacao"),
        ("Conexões","08-conexoes"),("Sistema","09-sistema"),("Perfis","10-perfis"),
        ("Experimental","07-lancadores")]

FORA_DA_TIRA = ("02-controles",)

PAGINAS_QUE_SAIRAM: dict[str, str] = {"02-controles.html": "01-jogar.html"}


def as_abas_do_produto() -> list[str]:
    return sorted(f"{a}.html" for _, a in ABAS)

from hefesto_dualsense4unix.core.led_control import (  # noqa: E402
    player_led_pattern,
)

from hefesto_dualsense4unix.core.led_control import (  # noqa: E402, F401
    player_slot_color,
)
from hefesto_dualsense4unix.core.sysfs_leds import norm_mac  # noqa: E402
from hefesto_dualsense4unix.utils.nome_do_controle import nome_sem_dono  # noqa: E402

PADRAO_JOGADOR = {
    n: "".join(str(i + 1) for i, on in enumerate(player_led_pattern(n)) if on)
    for n in range(1, 9)
}

DADOS_DO_REPO = onde.RAIZ / "docs/data"


@functools.cache
def _nomes_das_pecas() -> dict[str, str]:
    linhas = [x for x in (ler_arquivo_do_repo("docs/data/pecas-do-dualsense.csv") or "").splitlines()
              if not x.startswith("#")]
    return {p["glifo"]: p["nome"] for p in csv.DictReader(linhas) if p["glifo"] != "-"}


def nome_do_glifo(nome: str) -> str:
    nomes = _nomes_das_pecas()
    if nome not in nomes:
        raise SystemExit(
            f"ERRO em glifo({nome!r}): a peça não tem linha em "
            f"docs/data/pecas-do-dualsense.csv — o nome em português da peça não se "
            f"inventa aqui, escreva a linha lá")
    return nomes[nome]

from hefesto_dualsense4unix.core.modos import nomes_do_cartao  # noqa: E402
from hefesto_dualsense4unix.integrations.virtual_pad import MODOS as _MODOS_DO_PAD  # noqa: E402

MASCARAS = tuple(nomes_do_cartao(_MODOS_DO_PAD).values())

MESA = [
    {"pref": "p1", "jogador": 1, "cor": "cosmic-red",     "nome": "Cosmic Red",
     "via": "USB", "transporte": "usb",
     "alvo": True,  "mascara": "DualSense",    "conectado": True},
    {"pref": "p2", "jogador": 2, "cor": "starlight-blue", "nome": "Starlight Blue",
     "via": "BT",  "transporte": "bt",
     "alvo": False, "mascara": "Xbox",         "conectado": True},
    {"pref": "p3", "jogador": 3, "cor": "galactic-purple", "nome": "Galactic Purple",
     "via": "BT",  "transporte": "bt",
     "alvo": False, "mascara": "DualSense",    "conectado": False},
    {"pref": "p4", "jogador": 4, "cor": "white",          "nome": "White",
     "via": "USB", "transporte": "usb",
     "alvo": False, "mascara": "Nintendo Pro", "conectado": False},
]

CONECTADOS = [c for c in MESA if c.get("conectado", True)]


SEPARADOR = ' <span class="pt">•</span> '

TRAVESSAO = "—"


def numero_do_jogador(n: Any) -> str:
    return f'<span data-campo="jogador" data-hef-alvo="html">{n}</span>'


def dono_na_linha(nomes: dict[str, str], uniq: str, jogador: Any, plastico: str | None = None,
                  *, em_html: bool = False) -> str:
    nome = nomes.get(str(norm_mac(str(uniq or "")) or "").upper(), "") or (
        "" if plastico is None else nome_sem_dono(plastico))
    if nome:
        return html.escape(nome) if em_html else nome
    if isinstance(jogador, int) and not isinstance(jogador, bool):
        return f"P{numero_do_jogador(jogador)}" if em_html else f"P{jogador}"
    return ""


def quem_joga_com_o_numero(nomes: dict[str, str], uniq: str, jogador: Any) -> str:
    quem = dono_na_linha(nomes, uniq, jogador, em_html=True)
    numero = dono_na_linha({}, uniq, jogador, em_html=True)
    if quem in ("", numero):
        return quem
    return (f'<span class="quem-nome" data-dica="{quem}">{quem}</span>'
            f'<span class="quem-num">{SEPARADOR}{numero}</span>')


def partes_do_modelo(c: dict[str, Any]) -> list[str]:
    return [p for p in (f'P{c["jogador"]}', str(c.get("dono") or ""), c["nome"], c["via"]) if p]


def rotulo(c: dict[str, Any], forma: str = "completa") -> str:
    def texto(*partes: Any) -> list[str]:
        return [html.escape(str(p), quote=False) for p in partes if p]

    if forma == "modelo":
        return SEPARADOR.join(html.escape(p) for p in partes_do_modelo(c))
    if forma == "curta":
        return SEPARADOR.join(texto(f'P{c["jogador"]}', c["nome"], c["via"]))
    if forma == "peca":
        campos = c.get("campos") or {}

        def parte(chave: str) -> str:
            escrito = html.escape(str(c[chave]), quote=False)
            campo = campos.get(chave)
            return f'<span data-campo="{campo}">{escrito}</span>' if campo else escrito

        corpo = SEPARADOR.join(parte(chave) for chave in ("nome", "via"))
        quem = c.get("quem")
        return f'<span class="so-aberto">{quem}{SEPARADOR}</span>{corpo}' if quem else corpo
    return SEPARADOR.join(html.escape(str(p), quote=False) for p in (
        "Sony", f'Player {c["jogador"]}', c["nome"], c["via"]))


TOM_DA_CASA = {
    "#0000FF": "#7EB8D4",
    "#FF0000": "#FF5555",
    "#00FF00": "#50FA7B",
    "#FF0080": "#FF79C6",
    "#FFFF00": "#F1FA8C",
    "#00FFFF": "#8BE9FD",
    "#FF8000": "#FFB86C",
    "#8000FF": "#BD93F9",
    "#80FF00": "#B8F976",
    "#00FF80": "#76F9B8",
    "#0080FF": "#76B8F9",
    "#FF00FF": "#F976F9",
    "#FFFFFF": "#F8F8F2",
    "#000000": "#44475A",
}


def tom_da_casa(hexa: str) -> str:
    return TOM_DA_CASA.get(hexa.upper(), hexa)


def cor_da_zona(colorway: str, zona: str = "casca-solida") -> str:
    m = re.search(rf'svg\[data-colorway="{re.escape(colorway)}"\]\{{([^}}]*)\}}', DS)
    if not m:
        raise SystemExit(f"ERRO: colorway '{colorway}' não existe no SVG gerado. "
                         f"Rode scripts/gerar_cores_do_dualsense.py")
    for par in m.group(1).split(";"):
        k, _, v = par.partition(":")
        if k.strip() == f"--z-{zona}":
            return v.strip()
    raise SystemExit(f"ERRO: zona '{zona}' não existe em '{colorway}'")


def o_desenho_conhece(colorway: str) -> bool:
    return bool(re.search(rf'svg\[data-colorway="{re.escape(colorway)}"\]', DS))


def cor_de_css(colorway: str, zona: str = "casca-solida") -> str:
    try:
        valor = str(cor_da_zona(colorway, zona)).strip()
    except BaseException:
        return ""
    return valor if valor.startswith("#") else ""


MAIOR_ROTULO = {
    "03-gatilhos": 77,
    "04-iluminacao": 73,
    "05-vibracao": 126,
}

RESPIRO_DO_ROTULO = 12


def larg_rotulos(aba: str, com_glifo: bool = False) -> int:
    if aba not in MAIOR_ROTULO:
        raise SystemExit(f"ERRO: não sei o maior rótulo de {aba!r}. Meça antes de "
                         f"usar: um número chutado aqui corta ou quebra a palavra.")
    extra = (GLIFO_DA_SECAO + VAO_DO_GLIFO) if com_glifo else 0
    return extra + MAIOR_ROTULO[aba] + RESPIRO_DO_ROTULO


GAP_DAS_COLUNAS = 16

GLIFO_DA_SECAO = 36
VAO_DO_GLIFO = 10


def cabe_o_todos(mesa: Sequence[Any] | None = None) -> bool:
    return len(CONECTADOS if mesa is None else mesa) > 1


def escolha_da_fita(ativo: str,
                    mesa: list[dict[str, Any]] | None = None) -> tuple[bool, str]:
    lista = CONECTADOS if mesa is None else mesa
    if cabe_o_todos(lista):
        return True, ativo
    if lista:
        return False, str(lista[0]["pref"])
    return False, ativo


def acesos_da_fita(ativo: str, mesa: list[dict[str, Any]] | None = None, *,
                   escolhe: bool = True) -> frozenset[str]:
    lista = CONECTADOS if mesa is None else mesa
    prefs = frozenset(str(c["pref"]) for c in lista)
    mostra_todos, ativo = escolha_da_fita(ativo, lista)
    todos = frozenset({"todos"}) if mostra_todos else frozenset()
    if not escolhe or ativo == "todos":
        return prefs | todos
    return frozenset({ativo})


ABAS_QUE_ESCOLHEM: frozenset[str] = frozenset({
    "01-jogar", "02-controles", "08-conexoes"})


def a_fita_escolhe(pagina: str) -> bool:
    nome = pagina[:-5] if pagina.endswith(".html") else pagina
    conhecidas = {a for _, a in ABAS} | set(FORA_DA_TIRA)
    if nome not in conhecidas:
        prefixo = nome.split("-", 1)[0]
        if prefixo in {a.split("-", 1)[0] for a in conhecidas}:
            raise SystemExit(
                f"ERRO: {pagina!r} não é uma das abas, e o número {prefixo} "
                f"é de uma das abas — isto é erro de digitação. Quem responde "
                f"'esta aba escolhe controle?' é `monta.ABAS_QUE_ESCOLHEM`, e "
                f"ele só conhece as de `monta.ABAS` e `monta.FORA_DA_TIRA`.")
        return False
    return nome in ABAS_QUE_ESCOLHEM


GESTO_DA_FITA = "escolher-na-fita"

ABAS_SEM_A_FITA: frozenset[str] = frozenset(a for _, a in ABAS) | frozenset(FORA_DA_TIRA)


def _endereco_do_chip(pref: str) -> str:
    return (f' data-gesto="{GESTO_DA_FITA}" data-pref="{pref}"'
            f' data-controle=""')


MODO_AUTOMATICO = "automatico"
MODO_PERSONALIZADO = "personalizado"
ROTULO_DO_MODO = {MODO_AUTOMATICO: "Modo automático",
                  MODO_PERSONALIZADO: "Modo personalizado"}


DICA_DO_MODO_AUTO = "O jogo decide; o estilo do perfil ajusta o resto"


def modo_auto(gesto: str, ligado: bool = False, governa: str = "",
              dica: str = DICA_DO_MODO_AUTO) -> str:
    pedido = MODO_PERSONALIZADO if ligado else MODO_AUTOMATICO
    alvo = f' data-governa="{html.escape(governa, quote=True)}"' if governa else ""
    return (f'<button class="modo-auto" type="button" data-gesto="{gesto}"'
            f' data-modo="{pedido}" data-campo="{gesto}-{MODO_AUTOMATICO}"'
            f' data-hef-alvo="classe" data-hef-classe="ligado"'
            f' data-hef-atributo="aria-pressed" aria-pressed="{str(ligado).lower()}"'
            f' data-dica="{html.escape(dica, quote=True)}"{alvo}>'
            f'<span class="p"></span>{ROTULO_DO_MODO[MODO_AUTOMATICO]}</button>')


CAMPO_DA_EXTENSAO = "ext"

CSS_DO_MODO_DA_EXTENSAO = (
    ".vaga-da-extensao{display:contents}"
    ".modo-ext{display:inline-flex;align-items:center;gap:9px;height:34px;padding:0 16px 0 12px;"
    "border-radius:999px;border:1px solid var(--border-forte,#44475a);"
    "background:transparent;color:var(--texto-suave,#c8ccda);"
    "font:600 var(--letra-2)/1 'Space Grotesk',system-ui,sans-serif;cursor:pointer;white-space:nowrap;"
    "transition:background .15s,border-color .15s,color .15s,box-shadow .15s}"
    ".modo-ext .p{width:11px;height:11px;border-radius:50%;"
    "border:2px solid var(--texto-mudo,#9a9eb8);background:transparent;transition:all .15s}"
    ".modo-ext:hover{border-color:#5fd3e6;color:#fff}"
    '.modo-ext[aria-pressed="true"]{background:#0e7c8c;border-color:#5fd3e6;color:#fff;'
    "box-shadow:0 0 0 3px rgba(95,211,230,.18)}"
    '.modo-ext[aria-pressed="true"] .p{border-color:#fff;background:#fff;box-shadow:0 0 8px #fff}'
    ".modo-ext:focus-visible{outline:2px solid var(--cyan,#8be9fd);outline-offset:2px}"
)


def vaga_da_extensao(gesto: str, governa: str = "") -> str:
    campo = f"{gesto}-{CAMPO_DA_EXTENSAO}"
    esmaece = (
        f'body:has([data-campo="{campo}"] .modo-ext[aria-pressed="true"]) :is({governa})'
        f"{ESMAECIDO_PELO_JOGO}" if governa else "")
    return (f"<style>{CSS_DO_MODO_DA_EXTENSAO}{esmaece}</style>"
            f'<span class="vaga-da-extensao" data-campo="{campo}" data-hef-alvo="html"></span>')


def modos_da_aba(aba: str) -> tuple[dict[str, Any], ...]:
    from hefesto_dualsense4unix.mods.manifesto import modos_pedidos

    return tuple(m for m in modos_pedidos() if aba in m["abas"])


def modo_na_tela(modo: str, aba: str) -> str:
    from hefesto_dualsense4unix.profiles.schema import extensao_do_modo

    if extensao_do_modo(modo) is None:
        return modo
    return modo if any(m["valor"] == modo for m in modos_da_aba(aba)) else MODO_PERSONALIZADO


def pedido_da_aba(pedido: str, aba: str) -> bool:
    return pedido in (MODO_AUTOMATICO, MODO_PERSONALIZADO) or any(
        m["valor"] == pedido for m in modos_da_aba(aba))


def rotulo_do_modo(pedido: str, aba: str) -> str:
    for m in modos_da_aba(aba):
        if m["valor"] == pedido:
            return str(m["rotulo"])
    return ROTULO_DO_MODO.get(pedido, pedido)


def modos_da_extensao(gesto: str, aba: str, modo: str) -> str:
    botoes = []
    for m in modos_da_aba(aba):
        aceso = m["valor"] == modo
        pedido = MODO_PERSONALIZADO if aceso else m["valor"]
        botoes.append(
            f'<button class="modo-ext" type="button" data-gesto="{gesto}"'
            f' data-modo="{html.escape(pedido, quote=True)}"'
            f' aria-pressed="{str(aceso).lower()}"'
            f' data-dica="{html.escape(str(m["dica"]), quote=True)}">'
            f'<span class="p"></span>{html.escape(str(m["rotulo"]))}</button>')
    return "".join(botoes)


def campo_da_extensao(gesto: str, aba: str, modo: str) -> dict[str, str]:
    return {f"{gesto}-{CAMPO_DA_EXTENSAO}": modos_da_extensao(gesto, aba, modo)}


GLIFOS_QUE_FALTARAM: set[str] = set()


def _glifo_vazio(titulo: str, tam: int) -> str:
    return (f'<svg class="gl" width="{tam}" height="{tam}" viewBox="0 0 32 32" '
            f'aria-hidden="true"><title>{html.escape(titulo)}</title></svg>')


def glifo(nome: str, tam: int = 24) -> str:
    titulo = nome_do_glifo(nome)
    arquivo = f"{nome}.svg"
    arq = encontrar_glifo(arquivo)
    if arq is None:
        if arquivo not in GLIFOS_QUE_FALTARAM:
            GLIFOS_QUE_FALTARAM.add(arquivo)
            get_logger(__name__).warning("glifo_ausente_da_instalacao", arquivo=arquivo)
        return _glifo_vazio(titulo, tam)
    x = arq.read_text()
    x = re.sub(r'<\?xml[^>]*\?>\s*', '', x)
    x = re.sub(r'<!--.*?-->', '', x, flags=re.S)
    x = x.replace('stroke="#f8f8f2"', 'stroke="currentColor"')
    x = x.replace('fill="#f8f8f2"', 'fill="currentColor"')
    x = x.replace('<svg ', f'<svg class="gl" width="{tam}" height="{tam}" ', 1)
    x = re.sub(r'\s+width="32"\s+height="32"', '', x).strip()
    i = x.index(">", x.index("<svg "))
    return f'{x[:i + 1]}<title>{html.escape(titulo)}</title>{x[i + 1:]}'

def deslizante_da_casa(alvo: str) -> str:
    nos = alvo.split(",")
    def de(sufixo: str) -> str:
        return ",".join(a + sufixo for a in nos)
    return f"""  {alvo}{{appearance:none;-webkit-appearance:none;margin:0;padding:0;border:0;overflow:hidden;
    background:linear-gradient(var(--sel-bg),var(--sel-bg)) center/100% 9px no-repeat;border-radius:5px;cursor:grab}}
  {de("::-webkit-slider-runnable-track")}{{height:17px;background:transparent}}
  {de("::-webkit-slider-thumb")}{{appearance:none;-webkit-appearance:none;box-sizing:border-box;width:17px;height:17px;
    border-radius:50%;background:var(--pink);border:2px solid var(--panel)}}
  {de(":focus-visible")}{{outline:2px solid var(--purple);outline-offset:2px}}
"""


CSS_GLIFO = """  .gl{display:inline-block;vertical-align:-6px;flex:0 0 auto}
  .gls{display:inline-flex;align-items:center;gap:5px}
  .gls .mais{color:var(--fg);font-size:var(--letra-1);margin:0 1px}
"""

CSS_LUZINHAS = """  .luzinhas{display:flex;align-items:center}
  .luzinhas .gl{display:block;vertical-align:0;overflow:visible}
  .luzinhas rect{fill:var(--led-apagado)}
  .luzinhas rect.on{fill:var(--led-aceso)}
"""

CSS_DAS_TIRAS_DE_LUZ = """  .aceso{border-radius:8px;background:var(--app-bg);
         display:flex;align-items:center;justify-content:center;gap:16px;
         flex:0 0 34px}
  .tira-luz{flex:0 0 6px;width:6px;height:20px;border-radius:3px}
  .tira-luz.esq{box-shadow:-3px 0 12px 1px currentColor}
  .tira-luz.dir{box-shadow:3px 0 12px 1px currentColor}
  .tira-luz.incerta{border:1px dashed var(--comment)}
"""


def recortado(svg: str, caixa: str, largura: float | str, altura: float | str) -> str:
    svg = re.sub(r'viewBox="[^"]*"', f'viewBox="{caixa}"', svg, count=1)
    return re.sub(r'(<svg\b[^>]*?)\swidth="[^"]*"\s+height="[^"]*"',
                  rf'\1 width="{largura}" height="{altura}"', svg, count=1)


def _da_esquerda_para_a_direita(svg: str, tag: str) -> list[re.Match[str]]:
    return sorted(re.finditer(rf'<{tag}\b[^>]*?\s{"cx" if tag == "circle" else "x"}="([\d.]+)"[^>]*/>', svg),
                  key=lambda m: float(m.group(1)))


ALTURA_DO_DESENHO = 92
ALTURA_DO_DESENHO_BAIXA = 54
CSS_DO_NOME_DO_CONTROLE = """  .nome-do-controle{display:block;width:100%;height:100%;box-sizing:border-box;padding:0 4px;
    border:1px solid var(--linha);border-radius:7px;line-height:28px;
    white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  [data-conectado="nao"] .nome-do-controle{border:1px dashed var(--border-sutil);line-height:28px}
"""


def nome_do_controle(miolo: str) -> str:
    return f'<span class="nome-do-controle">{miolo}</span>'


CAIXA_DAS_LUZINHAS = "0.5 14.5 31 3"
LARGURA_DAS_LUZINHAS = 62


def _led_aceso(jogador: int, acesas: str | None = None) -> str:
    if acesas is None:
        acesas = "" if jogador == 0 else PADRAO_JOGADOR[jogador]
    x = glifo("led-jogador", tam=LARGURA_DAS_LUZINHAS)
    lampadas = _da_esquerda_para_a_direita(x, "rect")
    if lampadas and len(lampadas) != 5:
        raise SystemExit("ERRO: o glifo led-jogador.svg não tem mais as cinco lâmpadas")
    for n, m in sorted(zip("12345", lampadas, strict=False), key=lambda par: -par[1].start()):
        if n in acesas:
            x = x[:m.start()] + m.group(0).replace("<rect ", '<rect class="on" ', 1) + x[m.end():]
    return x


def lampadas_do_jogador(jogador: int) -> str:
    return "".join(re.findall(r"<rect\b[^>]*/>", _led_aceso(jogador)))


def luzinhas(jogador: int, extra: str = "", acesas: str | None = None) -> str:
    x = _led_aceso(jogador, acesas)
    altura = round(LARGURA_DAS_LUZINHAS * 3 / 31, 2)
    return (f'<span class="luzinhas{extra}">'
            f"{recortado(x, CAIXA_DAS_LUZINHAS, LARGURA_DAS_LUZINHAS, altura)}</span>")


PONTOS_DO_TOUCHPAD = ("esquerda", "meio", "direita")
REGIAO_DO_CLIQUE_DO_TOUCHPAD = dict(zip(
    ("touchpad_left_press", "touchpad_middle_press", "touchpad_right_press"), PONTOS_DO_TOUCHPAD,
    strict=True))


def _pontos_do_touchpad(svg: str) -> list[re.Match[str]]:
    pontos = _da_esquerda_para_a_direita(svg, "circle")
    if pontos and len(pontos) != len(PONTOS_DO_TOUCHPAD):
        raise SystemExit("ERRO: o glifo touchpad.svg não tem mais os três pontos dos cliques")
    return pontos


def so_o_ponto(svg: str, regiao: str) -> str:
    pontos = _pontos_do_touchpad(svg)
    if not pontos:
        return svg
    fica = PONTOS_DO_TOUCHPAD.index(regiao)
    for i, m in sorted(enumerate(pontos), key=lambda par: -par[1].start()):
        if i != fica:
            svg = svg[:m.start()] + svg[m.end():]
    return svg


def pontos_com_regiao(svg: str) -> str:
    for regiao, m in sorted(zip(PONTOS_DO_TOUCHPAD, _pontos_do_touchpad(svg), strict=False),
                            key=lambda par: -par[1].start()):
        svg = (svg[:m.start()] + m.group(0).replace("<circle ", f'<circle data-regiao="{regiao}" ', 1)
               + svg[m.end():])
    return svg


CSS_POPUP = """  .tela-nova{display:none;position:fixed;inset:0;z-index:60;
             background:rgba(9,10,15,.72);align-items:center;justify-content:center}
  .tela-nova:target{display:flex}
  .tn-cx{width:660px;max-width:94vw;background:var(--panel);border-radius:11px;
         border:1px solid var(--border-forte);box-shadow:0 26px 70px rgba(0,0,0,.62);
         display:flex;flex-direction:column;max-height:min(717px,calc(100vh - 40px))}
  .tn-topo{display:flex;align-items:center;gap:9px;padding:14px 18px 0;flex:none}
  .tn-tit{font-size:var(--letra-3);font-weight:600;color:var(--purple)}
  .tn-x{margin-left:auto;width:26px;height:26px;border-radius:6px;text-decoration:none;
        border:1px solid var(--border-forte);color:var(--fg);font-size:var(--letra-3);
        display:flex;align-items:center;justify-content:center}
  .tn-x:hover{border-color:var(--texto-suave)}
  .tn-corpo{padding:11px 18px 16px;display:flex;flex-direction:column;min-height:0}
  .tn-corpo > .moldura{overflow-y:auto;min-height:0;scrollbar-gutter:stable}
  .tn-corpo > .moldura{scrollbar-width:thin;
                       scrollbar-color:var(--border-forte) var(--panel-2, #21222c)}
  .moldura::-webkit-scrollbar{width:9px}
  .moldura::-webkit-scrollbar-track{background:var(--panel-2, #21222c);border-radius:5px}
  .moldura::-webkit-scrollbar-thumb{background:var(--border-forte);border-radius:5px}
  .tn-frase{font-size:var(--letra-1);color:var(--fg);line-height:1.55;margin-bottom:11px}
  .tn-rod{display:flex;gap:var(--gap);padding:0 18px 16px;flex:none}
  .tn-rod .btn{flex:1;text-decoration:none}
  .tn-rod .confirma{left:18px;right:18px}
  .tn-cx .tab td{height:23px}
  .tn-cx .campo-linha{height:22px}
  .tn-cx .dica{left:auto;right:22px}
"""

CSS_FOLHA = """  [data-controle][data-conectado="nao"]:not(.vazia) button,
  [data-controle][data-conectado="nao"]:not(.vazia) input,
  [data-controle][data-conectado="nao"]:not(.vazia) select,
  [data-controle][data-conectado="nao"]:not(.vazia) textarea,
  [data-controle][data-conectado="nao"]:not(.vazia) [contenteditable]{
    display:none !important}
  [data-controle][data-conectado="nao"]:not(.vazia){border-color:var(--border-forte)}

  [data-controle][data-conectado="nao"]:not(.vazia) .ds-svg{
    visibility:hidden !important}

  .btn.apagado,.seg button.apagado{
    border-color:var(--border-sutil);color:var(--fg);opacity:.45;cursor:not-allowed}
  .btn.apagado:hover,.seg button.apagado:hover{
    border-color:var(--border-sutil);color:var(--fg)}
  .lampada.apagado,.soltar.apagado{opacity:.45}

  .ressalva{font-size:var(--letra-1);line-height:1.5;color:var(--fg);margin-top:5px}
  .ressalva:empty{display:none}
  .ressalva:has(.nada){display:none}

  .fita:not(.inerte) label.chip{cursor:pointer}
"""

NADA_A_DIZER = '<i class="nada"></i>'


def botao_cinza(rotulo: str, campo: str, tom: str = "", razao: str = "",
                extra: str = "") -> str:
    if not campo:
        raise SystemExit(
            f"ERRO em botao_cinza({rotulo!r}): sem `campo` não há endereço, e "
            f"sem endereço o piloto não tem onde acender o cinza nem onde "
            f"escrever a razão — o botão nasceria congelado no desenho.")
    classes = " ".join(x for x in ("btn", tom, "apagado" if razao else "") if x)
    dica = f' data-dica="{html.escape(razao, quote=True)}"' if razao else ""
    return (f'<button class="{classes}" data-campo="{campo}"'
            f' data-hef-alvo="classe" data-hef-classe="apagado"'
            f' data-hef-atributo="aria-disabled" data-hef-razao="sim"{dica}'
            f'{" " + extra if extra else ""}>{rotulo}</button>')


def ressalva(campo: str, texto: str = "") -> str:
    if not campo:
        raise SystemExit(
            f"ERRO em ressalva({texto!r}): sem `campo` a linha nasce congelada "
            f"no desenho — e ressalva congelada é a que já mentiu na aba 08.")
    return (f'<div class="ressalva" data-campo="{campo}" data-hef-alvo="html">'
            f'{texto or NADA_A_DIZER}</div>')


_FOLHA = re.compile(r'<style id="cores-do-dualsense-folha">(.*?)</style>', re.S)


def folha_das_cores() -> str:
    m = _FOLHA.search(DS)
    if not m:
        raise SystemExit(
            "ERRO em folha_das_cores(): o `<style id=\"cores-do-dualsense-folha\">` "
            "sumiu do ds_limpo.svg — rode scripts/gerar_cores_do_dualsense.py")
    return str(m.group(0))


def _so_o_colorway(x: str, colorway: str) -> str:
    def _corta(m: Any) -> str:
        dentro = m.group(1)
        fica = [l for l in dentro.splitlines()
                if f'data-colorway="{colorway}"' in l or "/*" in l or "*/" in l
                or not l.strip().startswith("svg[")]
        return str(m.group(0)).replace(dentro, "\n".join(fica))
    return re.sub(r'<style id="cores-do-dualsense-folha">(.*?)</style>', _corta, x, flags=re.S)


def _tira_grupo(x: str, gid: str, quem: str) -> str:
    alvo = f'<g id="{gid}"'
    if alvo not in x:
        raise SystemExit(f"ERRO em {quem}: o grupo <g id=\"{gid}\"> sumiu do "
                         f"desenho — não há o que tirar")
    i = x.index(alvo)
    n, j = 0, i
    while True:
        a = x.find("<g", j + 1)
        f = x.find("</g>", j + 1)
        if f < 0:
            raise SystemExit(f"ERRO em {quem}: <g id=\"{gid}\"> não fecha")
        if 0 <= a < f:
            n, j = n + 1, a
            continue
        if n == 0:
            return x[:i] + x[f + len("</g>"):]
        n, j = n - 1, f


CSS_DA_BARRA_DE_LUZ = '[id$="-lightbar"] .peca{fill:var(--luz,var(--border-forte))}'

_SUBPATH_EXTERNO = _F / "subpath-externo.json"
EXTERNO: dict[str, int] = (
    __import__("json").loads(_SUBPATH_EXTERNO.read_text()) if _SUBPATH_EXTERNO.exists() else {})


def subpath_externo(d: str, pid: str | None = None, k: int = 0) -> str:
    partes = [p for p in re.split(r"(?<=Z)\s*(?=M)|\s(?=M\s)", d.strip()) if p.strip()]
    if len(partes) < 2:
        return d
    q = EXTERNO.get(f"{pid}|{k}", 0)
    return partes[q] if q < len(partes) else partes[0]


def _fim_do_g(x: str, ini: int) -> int:
    fundo, j = 0, ini
    while (m := re.compile(r"<g\b|</g>").search(x, j)) is not None:
        j = m.end()
        fundo += 1 if m.group(0) == "<g" else -1
        if fundo == 0:
            return j
    raise SystemExit(f"ERRO: o <g> da posição {ini} do desenho não fecha")


_PECA_DE_ZONA = re.compile(r'<g\b[^>]*?\bid="([^"]+)"[^>]*?\bclass="[^"]*\bz-[a-z_]+\b[^"]*"[^>]*>')
_ANEL = re.compile(r'<path\b[^>]*?\bclass="(?:peca|corpo)"[^>]*?/?>')
_SO_POSICAO = ("transform-origin", "transform-box", "transform")


def _forro(anel: str, pid: str, k: int) -> str:
    d = re.search(r'\sd="([^"]*)"', anel)
    if not d or 'fill-rule="evenodd"' not in anel:
        return ""
    fora = subpath_externo(d.group(1), pid, k)
    if fora == d.group(1):
        return ""
    tr = re.search(r'\stransform="[^"]*"', anel)
    st = re.search(r'\sstyle="([^"]*)"', anel)
    posicao = [p.strip() for p in (st.group(1).split(";") if st else []) if p.strip().startswith(_SO_POSICAO)]
    estilo = f' style="{"; ".join(posicao)}"' if posicao else ""
    return f'<path class="forro" d="{fora}"{tr.group(0) if tr else ""}{estilo}/>'


def vestido(x: str) -> str:
    forro_do_corpo = ""
    for m in reversed(list(_PECA_DE_ZONA.finditer(x))):
        pid, ini = m.group(1), m.start()
        fim = _fim_do_g(x, ini)
        abre = re.sub(r"filter:\s*url\([^)]*\);?\s*", "", m.group(0))
        k = [-1]
        forros: list[str] = []

        def com_forro(mm: "re.Match[str]", pid: str = pid, k: list[int] = k,
                      forros: list[str] = forros) -> str:
            k[0] += 1
            f = _forro(mm.group(0), pid, k[0])
            if pid == "corpo":
                forros.append(f)
                return mm.group(0)
            return f + mm.group(0)

        x = x[:ini] + abre + _ANEL.sub(com_forro, x[m.end():fim]) + x[fim:]
        if pid == "corpo":
            forro_do_corpo = "".join(forros)
    if forro_do_corpo:
        alvo = '<g id="grupo-face"'
        if alvo not in x:
            raise SystemExit("ERRO em vestido(): o grupo-face sumiu do desenho")
        x = x.replace(alvo, f'<g class="z-casca forro-do-corpo">{forro_do_corpo}</g>\n  {alvo}', 1)
    return x


DS_VESTIDO = vestido(DS)


def css_do_desenho_em_contorno(escopo: str) -> str:
    regras = re.findall(r"^  (?:\[[^{]*\]\s*)?\.ds-svg[^{]*\{[^}]*\}", TOPO, flags=re.M)
    if not regras:
        raise SystemExit("ERRO em css_do_desenho_em_contorno: o topo.html perdeu as regras .ds-svg")
    return "\n".join(regras) + f"\n  {escopo} {CSS_DA_BARRA_DE_LUZ}\n"


@functools.lru_cache(maxsize=256)
def svg(pref: str, colorway: str, classes: str = "ds-svg",
        acesos: tuple[str, ...] = (), jogador: int | None = None,
        luz: str | None = None, apertados: tuple[str, ...] = (),
        lampadas: bool = True, folha: bool = True, todos_os_modelos: bool = False) -> str:
    if jogador and not lampadas:
        raise SystemExit(f"ERRO em svg({pref!r}): jogador={jogador} acende as "
                         f"lâmpadas e lampadas=False as arranca — escolha um.")
    x = (_FOLHA.sub("", DS_VESTIDO, count=1) if not folha
         else DS_VESTIDO if todos_os_modelos else _so_o_colorway(DS_VESTIDO, colorway))
    for i in sorted(set(re.findall(r'id="([^"]+)"', x)), key=len, reverse=True):
        x = (x.replace(f'id="{i}"', f'id="{pref}-{i}"').replace(f'url(#{i})', f'url(#{pref}-{i})')
             .replace(f'url(&quot;#{i}&quot;)', f'url(&quot;#{pref}-{i}&quot;)')
             .replace(f'#{i} ', f'#{pref}-{i} '))
    x = re.sub(r'<svg ([^>]*?)data-colorway="[^"]*"', r'<svg \1', x, count=1)
    x = x.replace('<svg ', f'<svg data-colorway="{colorway}" class="{classes}" ', 1)
    if not lampadas:
        x = _tira_grupo(x, f"{pref}-led-jogador", f"svg({pref!r})")
    for a in acesos:
        x = x.replace(f'id="{pref}-{a}" class="oculta"', f'id="{pref}-{a}" class="oculta acesa"')
    if jogador:
        for n in PADRAO_JOGADOR[jogador]:
            alvo = f'id="{pref}-led-jogador-{n}"'
            if alvo not in x:
                raise SystemExit(f"ERRO em svg({pref!r}): a lâmpada {n} sumiu do "
                                 f"desenho — âncora {alvo}")
            i = x.index(alvo)
            fim = x.index(">", i)
            ini = x.rindex("<", 0, i)
            tag = x[ini:fim]
            m = re.search(r'\sclass="([^"]*)"', tag)
            nova = (tag.replace(m.group(0), f' class="{m.group(1)} led-on"', 1)
                    if m else tag.replace(alvo, f'{alvo} class="led-on"', 1))
            x = x[:ini] + nova + x[fim:]
    for a in apertados:
        alvo = f'id="{pref}-{a}"'
        i = x.find(alvo)
        if i < 0 or not x[x.rindex("<", 0, i):i].startswith("<g "):
            raise SystemExit(f"ERRO em svg({pref!r}): a peça {a!r} não é um "
                             f"<g> deste desenho — âncora <g {alvo}")
        ini, fim = x.rindex("<", 0, i), x.index(">", i)
        tag = x[ini:fim]
        m = re.search(r'\sclass="([^"]*)"', tag)
        nova = (tag.replace(m.group(0), f' class="{m.group(1)} marcada"', 1)
                if m else tag.replace(alvo, f'{alvo} class="marcada"', 1))
        x = x[:ini] + nova + x[fim:]
    if luz:
        x = x.replace(f'<g id="{pref}-lightbar"', f'<g id="{pref}-lightbar" style="--luz:{luz}"', 1)
    return x

def troca(t: str, arq: str, de: str, para: str) -> str:
    if de not in t:
        raise SystemExit(f"ERRO em {arq}: a âncora sumiu do topo.html —\n  {de}")
    return t.replace(de, para, 1)

PLASTICOS_DO_ESQUELETO = {
    "cosmic-red": "cosmic-red",
    "nova-pink": "nova-pink",
    "starlight-blue": "starlight-blue",
    "galactic-purple": "galactic-purple",
    "midnight-black": "midnight-black",
}

MARCA_DA_FITA = '    <div class="fita'


CSS_DO_NATIVO = """
  body.nativo.por-controle :is([data-gesto],[data-modo],[data-hef-gesto],[data-papel],[data-forca],[data-player],[data-sensor],[data-rota],[data-mudo],[data-mic-modo],[data-v]):not(:is([data-gesto=cadeado],[data-gesto=hefesto],[data-gesto=modo-nativo],[data-gesto=modo-steam],[data-gesto=modo-navegacao],[data-gesto=reconectar],.menu-hefesto *)){
    pointer-events:none;cursor:default}
  body.nativo.por-controle :is([data-gesto],[data-modo],[data-hef-gesto],[data-papel],[data-forca],[data-player],[data-sensor],[data-rota],[data-mudo],[data-mic-modo],[data-v]):not(:is([data-gesto=cadeado],[data-gesto=hefesto],[data-gesto=modo-nativo],[data-gesto=modo-steam],[data-gesto=modo-navegacao],[data-gesto=reconectar],.menu-hefesto *,input[type=range],.tom)){
    -webkit-appearance:none;appearance:none;
    background:transparent!important;border-color:var(--border-sutil)!important;
    color:var(--fg)!important;font-weight:400!important;box-shadow:none!important}
  body.nativo.por-controle .nativo-nao{pointer-events:none;cursor:default;
    background:transparent!important;border-color:var(--border-sutil)!important;
    color:var(--fg)!important;font-weight:400!important;box-shadow:none!important}
  body.nativo.por-controle :is([data-gesto=cadeado],[data-gesto=hefesto],[data-gesto=modo-nativo],[data-gesto=modo-steam],[data-gesto=modo-navegacao],[data-gesto=reconectar]){pointer-events:auto}
  body.nativo.por-controle .guardar,body.nativo.por-controle .par-modo,
  body.nativo.por-controle .modo-auto,
  body.nativo.por-controle .r-aplicar,body.nativo.por-controle .r-salvar,
  body.nativo.por-controle .r-importar{visibility:hidden}
"""


def corpo_da_pagina(arq: str) -> str:
    from hefesto_dualsense4unix.interface.pacotes.camada import ABAS_POR_CONTROLE
    classe = "por-controle" if f"{arq}.html" in ABAS_POR_CONTROLE else ""
    marca = f' class="{classe}"' if classe else ""
    return (f'<body{marca} data-campo="nativo" data-hef-alvo="classe" '
            'data-hef-classe="nativo" data-hef-quando="sim">')


def monta(arq: str, titulo_aba: str, miolo: str, css_extra: str = "",
          legenda: str = "") -> int:
    t = TOPO
    t = t.replace("<title>Hefesto — aba JOGAR</title>",
                  f"<title>Hefesto — aba {titulo_aba.upper()}</title>")
    t = troca(t, arq, "</style>", CSS_FOLHA + "\n</style>")
    if css_extra:
        t = t.replace("</style>", css_extra + "\n</style>", 1)
    if '<body class="por-controle"' in corpo_da_pagina(arq):
        t = t.replace("</style>", CSS_DO_NATIVO + "</style>", 1)
    for nome, colorway in PLASTICOS_DO_ESQUELETO.items():
        t = re.sub(rf"--{nome}:#[0-9a-fA-F]{{6}}",
                   f"--{nome}:{cor_da_zona(colorway)}", t, count=1)

    t, sem_contador = re.subn(r'\n *<div class="conectado">.*?</div>', "", t, count=1)
    if sem_contador != 1:
        raise SystemExit("ERRO: o contador do cabeçalho mudou de forma no topo.html")
    t = t.replace("</style>", "  .fita-linha .perfil-ativo{margin-left:auto}\n</style>", 1)

    t = t.replace('<span class="pa-nome">',
                  '<span class="pa-nome" data-campo="perfil">', 1)

    i = t.index(MARCA_DA_FITA)
    j = t.index("</div>", t.index('class="fita', i)) + len("</div>")
    t = t[:i] + t[j + 1:]
    tira = ['  <div class="tira">']
    for nome, a in ABAS:
        atv = ' ativa' if a == arq else ''
        tira.append(f'    <a class="aba{atv}" href="{a}.html">{nome}</a>')
    tira.append('  </div>')
    i = t.index('  <div class="tira">'); j = t.index('\n', t.index('</div>', t.index('class="aba', i)))
    j = t.index('  </div>\n', i) + len('  </div>\n')
    t = t[:i] + "\n".join(tira) + "\n" + t[j:]

    fim = FIM
    if legenda:
        k = fim.index("</body>")
        fim = fim[:k] + legenda + "\n\n" + fim[k:]
    t = t.replace("<body>", corpo_da_pagina(arq), 1)
    doc = com_a_base(t + '  <div class="miolo">\n' + miolo + '\n  </div>\n\n' + fim)
    abertas, fechadas = doc.count("<div"), doc.count("</div>")
    if abertas != fechadas:
        raise SystemExit(
            f"ERRO em {arq}: <div>={abertas} </div>={fechadas} — desbalanceado")
    onde.gravar(f"{arq}.html", doc)
    return abertas
