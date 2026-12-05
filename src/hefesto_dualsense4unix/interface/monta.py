"""Monta uma aba a partir do esqueleto VALIDADO da Jogar + o miolo dado."""
import base64, csv, functools, hashlib, html, pathlib, re
from collections.abc import Sequence
from html.parser import HTMLParser
from typing import Any

import onde
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.repo_files import encontrar_glifo, ler_arquivo_do_repo

R = pathlib.Path(__file__).resolve().parent
_F = pathlib.Path(__file__).resolve().parent
TOPO = (_F / "topo.html").read_text()
FIM  = (_F / "fim.html").read_text()
DS   = (_F / "ds_limpo.svg").read_text()

BASE_CSS = (_F / "base-comum.css").read_text(encoding="utf-8")
BASE_JS = (_F / "base-comum.js").read_text(encoding="utf-8")

FIM_DA_ABA = '<script id="base-comum">'


ID_DA_CSP = "csp-da-pagina"

_CHARSET = re.compile(r"""<meta charset=(["']?)[^"'>]*\1\s*/?>""")
_CABECA = re.compile(r"<head[^>]*>")


class _Manipuladores(HTMLParser):
    """Os atributos ``on…`` de cada marca da página, já sem as entidades."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.valores: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.valores += [v for k, v in attrs if k.startswith("on") and v]


def manipuladores_da_pagina(doc: str) -> list[str]:
    """Os textos dos atributos ``on…`` que a página traz, sem repetir, na ordem em que vêm."""
    leitor = _Manipuladores()
    leitor.feed(doc)
    leitor.close()
    return list(dict.fromkeys(leitor.valores))


def hash_da_csp(texto: str) -> str:
    return "'sha256-" + base64.b64encode(hashlib.sha256(texto.encode("utf-8")).digest()).decode() + "'"


def csp_da_pagina(doc: str) -> str:
    """A CSP da página publicada: sem rede (``default-src`` e ``connect-src`` fechados), imagem só
    ``data:``, fonte do disco, e o ``script-src-attr`` fechado a não ser pelos textos dos
    manipuladores que a página mesma traz, por hash (o ``<img onerror>`` que um bloco pinta
    não bate com hash nenhum). O ``script-src`` fica ``'unsafe-inline'`` de propósito: o ``srcdoc``
    da página da extensão herda a política do documento de cima, e um ``script-src`` por hash ou
    nonce calaria o roteiro da própria extensão (medido em 28/11/2026 no WebKit 2.52)."""
    from hefesto_dualsense4unix.interface.desenho_da_experimental import MANIPULADORES_DA_PINTURA
    hashes = [hash_da_csp(m) for m in dict.fromkeys(
        [*manipuladores_da_pagina(doc), *MANIPULADORES_DA_PINTURA])]
    atributos = "'unsafe-hashes' " + " ".join(hashes) if hashes else "'none'"
    return ("default-src 'none'; script-src 'unsafe-inline'; "
            f"script-src-attr {atributos}; style-src 'unsafe-inline'; img-src data:; "
            "font-src data: file:; connect-src 'none'; frame-src about:; object-src 'none'; "
            "form-action 'none'; base-uri about:")


def com_a_csp(doc: str) -> str:
    """O documento com a CSP numa ``<meta>`` logo depois do ``charset`` (a política só vale para o
    que vem depois da marca), ou do ``<head>`` se o ``charset`` faltar; levanta se já houver uma
    ou faltar o ``<head>``."""
    if f'id="{ID_DA_CSP}"' in doc:
        raise SystemExit("ERRO: a CSP já está nesta página; a CSP entra uma vez só")
    achou = _CHARSET.search(doc) or _CABECA.search(doc)
    if achou is None:
        raise SystemExit("ERRO: a página não tem `<meta charset=...>` nem `<head>` para a CSP vir depois")
    meta = (f'\n<meta id="{ID_DA_CSP}" http-equiv="Content-Security-Policy" '
            f'content="{csp_da_pagina(doc)}">')
    return doc[:achou.end()] + meta + doc[achou.end():]


def com_a_base(doc: str) -> str:
    """O documento com a base comum e a CSP, postas UMA vez; levanta se a base já estiver lá ou
    faltar âncora."""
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
    """O SVG da marca, pronto para viver dentro do HTML."""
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
    """As páginas que o produto abre, em ordem de nome: as de `ABAS`, e nunca o que a pasta tem."""
    return sorted(f"{a}.html" for _, a in ABAS)

from hefesto_dualsense4unix.core.led_control import (  # noqa: E402
    player_led_pattern,
)

from hefesto_dualsense4unix.core.led_control import (  # noqa: E402, F401
    player_slot_color,
)
from hefesto_dualsense4unix.core.sysfs_leds import norm_mac  # noqa: E402

PADRAO_JOGADOR = {
    n: "".join(str(i + 1) for i, on in enumerate(player_led_pattern(n)) if on)
    for n in range(1, 9)
}

DADOS_DO_REPO = onde.RAIZ / "docs/data"


@functools.cache
def _nomes_das_pecas() -> dict[str, str]:
    """Os nomes das peças do `pecas-do-dualsense.csv`, lidos na primeira consulta."""
    linhas = [x for x in (ler_arquivo_do_repo("docs/data/pecas-do-dualsense.csv") or "").splitlines()
              if not x.startswith("#")]
    return {p["glifo"]: p["nome"] for p in csv.DictReader(linhas) if p["glifo"] != "-"}


def nome_do_glifo(nome: str) -> str:
    """Como a peça se chama na tela, e RECUSA o glifo que o CSV não conhece."""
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
    """O número do jogador COM ENDEREÇO: o `<span>` que o tique repinta com o do daemon.

    Um lugar só: a 02 (cabeçalho e tira), a 06 (`.nav-rot`) e a Calibrar o chamam, e o endereço
    não ganha uma segunda grafia. O alvo é `html` de propósito: com `texto`, o molde do lugar
    vazio cairia no travessão e a tira diria «P— • — • —».
    """
    return f'<span data-campo="jogador" data-hef-alvo="html">{n}</span>'


def dono_na_linha(nomes: dict[str, str], uniq: str, jogador: Any, plastico: str | None = None,
                  *, em_html: bool = False) -> str:
    """Quem joga com o controle: o nome que o usuário deu a ele, ou o que a linha ainda não diz.

    A REGRA É UMA SÓ, e mora aqui (D-2909-O-CARTAO-DIZ-QUEM-JOGA): sem nome, a 08 passa a cor
    `plastico` da mesa e diz a cor ou o modelo (D-2610-O-CONTROLE-SEM-NOME-SE-CHAMA-PELA-COR); a 02
    e a Calibrar, que já dizem a cor, não a passam e dizem «P N». `nomes` vem do `Alias` do BlueZ.
    Com `em_html`, o nome sai ESCAPADO (é texto de quem usa) e o número leva o `numero_do_jogador`.
    """
    nome = nomes.get(str(norm_mac(str(uniq or "")) or "").upper(), "") or nome_sem_dono(plastico)
    if nome:
        return html.escape(nome) if em_html else nome
    if isinstance(jogador, int) and not isinstance(jogador, bool):
        return f"P{numero_do_jogador(jogador)}" if em_html else f"P{jogador}"
    return ""


def quem_joga_com_o_numero(nomes: dict[str, str], uniq: str, jogador: Any) -> str:
    """Para quem não tem lâmpadas (a Calibrar): `<nome> • P<n>`, ou só `P<n>` sem nome.

    Sai da MESMA regra de `dono_na_linha`; aqui o número fica ao lado do nome, e não no lugar dele.
    O nome e o número vão em dois `span` colados (`quem-nome` e `quem-num`): o cartão da Calibrar
    é de uma linha só, e quem ganha a reticência é o NOME, com ele inteiro no `title`; o «• P<n>»
    não encolhe. Num texto só, o corte comia o número já com um nome de 13 letras.
    """
    quem = dono_na_linha(nomes, uniq, jogador, em_html=True)
    numero = dono_na_linha({}, uniq, jogador, em_html=True)
    if quem in ("", numero):
        return quem
    return (f'<span class="quem-nome" title="{quem}">{quem}</span>'
            f'<span class="quem-num">{SEPARADOR}{numero}</span>')


def partes_do_modelo(c: dict[str, Any]) -> list[str]:
    """As partes TEXTO da linha «Modelo» (04 e 05): `Pn`, o nome que o usuário deu, o modelo e a via.

    A ordem é UMA e mora aqui: o gerador a junta com o `SEPARADOR`, e os pacotes das duas abas a
    juntam com « • » no que o piloto pinta. Sem nome (`dono` vazio ou ausente) a parte some, e a
    linha fica como era: nunca «P1 • P1».
    """
    return [p for p in (f'P{c["jogador"]}', str(c.get("dono") or ""), c["nome"], c["via"]) if p]


def rotulo(c: dict[str, Any], forma: str = "completa") -> str:
    """O rótulo de um controle, e ele tem UMA ordem só.

    Todo texto sai escapado (o nome é livre: quem usa o escreve); marcação é só o separador e, na
    forma «peca», o `quem` que o gerador monta e o endereço que `campos` pede para o nome e a via.
    """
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
    """O hex cru do produto, no tom da casa. Desconhecido volta como veio."""
    return TOM_DA_CASA.get(hexa.upper(), hexa)


def cor_da_zona(colorway: str, zona: str = "casca-solida") -> str:
    """A cor de uma zona daquele modelo, LIDA do que o gerador escreveu no SVG."""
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
    """A folha das cores tem regra para este modelo?"""
    return bool(re.search(rf'svg\[data-colorway="{re.escape(colorway)}"\]', DS))


def cor_de_css(colorway: str, zona: str = "casca-solida") -> str:
    """A cor daquele modelo QUE UM CAMPO DE COR CSS ACEITA — ou `""`.

    O DEFEITO QUE A FUNÇÃO CURA, achado pelos DOIS auditores da leva de 03/09/2026 e
    medido no WebKit desta máquina: **oito dos vinte e oito modelos do mapa**
    (Grey Camouflage, Chroma Teal, Chroma Indigo, Chroma Pearl, Ghost of Yōtei,
    Marathon, Genshin Impact e 007 First Light) não têm hexa amostrado, e
    :func:`cor_da_zona` devolve para eles ``url(#hachura-sem-hex)`` — uma
    referência a `<pattern>`, que pinta um `fill` de SVG e **não é uma cor**.

    Esse valor viajava até a PELE do cartão, onde o alvo `cor` do piloto faz
    ``el.style.color = v``. O CSSOM **recusa em silêncio** o que não é cor, e o
    que ficava na tela era o que já estava lá: o ``#ae335a`` do MOCKUP, cravado
    no HTML congelado. Resultado: com um Grey Camouflage na mesa, o desenho
    dizia `grey-camouflage` e a pele três centímetros ao lado dizia Cosmic Red.

    **É a queixa de uso literal, com os donos trocados** — *"os svgs mudam de
    acordo com o controle identificado (…) isso tá errado"* —, e é pior do que
    não pintar: não pintar é uma lacuna, pintar OUTRO MODELO é uma afirmação
    falsa. São 8 de 28, 29% do mapa.

    O `""` É A REGRA DE PRODUTO, e não zelo: *campo sem informação não mostra nada*. O
    alvo `cor` com valor vazio APAGA a declaração em linha, e a pele cai no
    neutro da folha — um controle sem cor de plástico, que é o honesto quando a
    amostragem não existe. O DESENHO continua certo: o `data-colorway` recebe o
    slug pelo alvo `atributo`, e o `<pattern>` pinta a hachura no SVG, que é o
    contexto em que ele VALE.

    NÃO HÁ TABELA NOVA AQUI: a lista dos oito não se digita. O discriminador é
    a FORMA do valor — quem não começa por `#` não é cor —, e por isso ele
    continua certo no dia em que o mapa amostrar mais um modelo ou em que nascer
    um gradiente novo.
    """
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
    """A largura da coluna de rótulos daquela aba."""
    if aba not in MAIOR_ROTULO:
        raise SystemExit(f"ERRO: não sei o maior rótulo de {aba!r}. Meça antes de "
                         f"usar: um número chutado aqui corta ou quebra a palavra.")
    extra = (GLIFO_DA_SECAO + VAO_DO_GLIFO) if com_glifo else 0
    return extra + MAIOR_ROTULO[aba] + RESPIRO_DO_ROTULO


GAP_DAS_COLUNAS = 16

GLIFO_DA_SECAO = 36
VAO_DO_GLIFO = 10


ROTULO_DA_FITA = "Selecionar:"


def cabe_o_todos(mesa: Sequence[Any] | None = None) -> bool:
    """Se o chip `Todos` entra na fita: só com MAIS DE UM controle na mesa.

    `None` cai nos `CONECTADOS` do desenho, que é o mesmo padrão de `fita()`.

    O TIPO É `Sequence`, E NÃO `list[dict]`, porque a regra é sobre a CONTAGEM e
    só sobre a contagem. Quem pergunta nem sempre tem itens de mesa à mão — o
    `jogar_vivo._indice_na_fita` tem as CHAVES de remontagem, uma por controle —
    e obrigá-lo a forjar dicionários vazios só para caber na anotação seria a
    régua mentindo sobre o que precisa.
    """
    return len(CONECTADOS if mesa is None else mesa) > 1


def escolha_da_fita(ativo: str,
                    mesa: list[dict[str, Any]] | None = None) -> tuple[bool, str]:
    """Se o `Todos` entra, e QUEM fica marcado. Devolve `(mostra, ativo)`."""
    lista = CONECTADOS if mesa is None else mesa
    if cabe_o_todos(lista):
        return True, ativo
    if lista:
        return False, str(lista[0]["pref"])
    return False, ativo


def acesos_da_fita(ativo: str, mesa: list[dict[str, Any]] | None = None, *,
                   escolhe: bool = True) -> frozenset[str]:
    """Os chips que acendem na fita: o `pref` de cada um, e `"todos"` quando o `Todos` acende.

    O chip aceso é quem está ESCOLHIDO (O-SELECIONAR-ACENDE-QUEM-ESTA-ESCOLHIDO-01,
    pedido de 29/09/2026): um controle escolhido acende só ele; o `Todos` escolhe
    os quatro e acende os quatro com ele; numa aba que não escolhe (`escolhe=False`),
    o ajuste vale para todos, e todos nascem acesos, qualquer que seja o `ativo` que o
    piloto mande. Com um controle só não há `Todos`, e o único acende.

    É a ÚNICA pergunta: o `fita()` e os escritores das abas 06 e 09 a fazem, e nenhum
    escreve `on` por conta própria.
    """
    lista = CONECTADOS if mesa is None else mesa
    prefs = frozenset(str(c["pref"]) for c in lista)
    mostra_todos, ativo = escolha_da_fita(ativo, lista)
    todos = frozenset({"todos"}) if mostra_todos else frozenset()
    if not escolhe or ativo == "todos":
        return prefs | todos
    return frozenset({ativo})


TAG_DO_CHIP = "label"

CAMPO_DA_FITA = "fita-chips"


ABAS_QUE_ESCOLHEM: frozenset[str] = frozenset({
    "01-jogar", "02-controles", "08-conexoes"})


def a_fita_escolhe(pagina: str) -> bool:
    """Se a fita daquela aba ESCOLHE controle, ou é só leitura."""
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


def _endereco_do_chip(pref: str, inerte: bool) -> str:
    """O que faz o chip CLICAR — e o vazio que o mantém honesto quando não deve."""
    if inerte:
        return ""
    return (f' data-gesto="{GESTO_DA_FITA}" data-pref="{pref}"'
            f' data-controle=""')


MODO_AUTOMATICO = "automatico"  # (noqa-acento)
MODO_PERSONALIZADO = "personalizado"
ROTULO_DO_MODO = {MODO_AUTOMATICO: "Modo automático",
                  MODO_PERSONALIZADO: "Modo personalizado"}

CSS_DO_PAR_DE_MODOS = """
  .par-modo{margin-left:auto;display:inline-grid;grid-template-columns:1fr 1fr;gap:6px}
  .par-modo button{height:22px;padding:0 10px;border-radius:6px;font-family:inherit;
    font-size:11.5px;cursor:pointer;border:1px solid var(--linha);background:transparent;
    color:var(--texto-suave);white-space:nowrap}
  .par-modo button:hover:not(.on){border-color:var(--comment);color:var(--fg)}
  .par-modo button.on{border-color:var(--purple);background:var(--sel-bg);color:var(--fg);
    font-weight:600;cursor:default}
"""


def par_de_modos(gesto: str, modo: str) -> str:
    """Os dois botões do modo da aba, com o `modo` aceso (o gesto leva o `data-modo`)."""
    botoes = []
    for chave, rot in ROTULO_DO_MODO.items():
        aceso = chave == modo
        classe = ' class="on"' if aceso else ""
        botoes.append(
            f'<button{classe} data-gesto="{gesto}" data-modo="{chave}"'
            f' data-campo="{gesto}-{chave}" data-hef-alvo="classe"'
            f' data-hef-atributo="aria-pressed"'
            f' aria-pressed="{str(aceso).lower()}">{rot}</button>')
    return ('<span class="par-modo" role="group" aria-label="Modo da aba">'
            + "".join(botoes) + "</span>")


DICA_DO_MODO_AUTO = "O jogo decide; o estilo do perfil ajusta o resto"


def modo_auto(gesto: str, ligado: bool = False, governa: str = "",
              dica: str = DICA_DO_MODO_AUTO) -> str:
    """O Modo automático como UM botão (A-BASE-COMUM-DAS-ABAS-01, 13/10/2026).

    Ligado (`aria-pressed="true"`), o botão fica ciano e a área que o `governa` (um seletor
    CSS) esmaece e para de aceitar clique — a base comum faz isso pelo `aria-pressed`, no desenho
    e no produto. O clique alterna os dois modos no MESMO gesto de hoje (`data-modo` leva o
    que o clique PEDE, e a base o mantém no sentido contrário do estado).
    O campo é o do botão «automático» do par antigo, e o piloto o pinta pelo `aria-pressed`.
    """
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
    "font:600 13.5px/1 'Space Grotesk',system-ui,sans-serif;cursor:pointer;white-space:nowrap;"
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
    """A vaga do modo que uma extensão traz, irmã do Modo automático: vazia (nenhum botão no DOM)
    até o pacote a encher com o botão de uma extensão ligada que o pede. Aceso, esmaece a mesma
    área que o automático governa."""
    campo = f"{gesto}-{CAMPO_DA_EXTENSAO}"
    esmaece = (
        f'body:has([data-campo="{campo}"] .modo-ext[aria-pressed="true"]) :is({governa})'
        "{opacity:.42;pointer-events:none;filter:saturate(.6)}" if governa else "")
    return (f"<style>{CSS_DO_MODO_DA_EXTENSAO}{esmaece}</style>"
            f'<span class="vaga-da-extensao" data-campo="{campo}" data-hef-alvo="html"></span>')


def modos_da_aba(aba: str) -> tuple[dict[str, Any], ...]:
    """Os modos que as extensões ligadas trazem para a aba ``aba`` (``"02"``…``"10"``)."""
    from hefesto_dualsense4unix.mods.manifesto import modos_pedidos

    return tuple(m for m in modos_pedidos() if aba in m["abas"])


def modo_na_tela(modo: str, aba: str) -> str:
    """O modo que a aba pinta: o de uma extensão que não está ligada (ou não pede esta aba) vale
    como o Personalizado, sem apagar a escolha do perfil."""
    from hefesto_dualsense4unix.profiles.schema import extensao_do_modo

    if extensao_do_modo(modo) is None:
        return modo
    return modo if any(m["valor"] == modo for m in modos_da_aba(aba)) else MODO_PERSONALIZADO


def pedido_da_aba(pedido: str, aba: str) -> bool:
    """O ``data-modo`` do clique é um dos modos da aba agora."""
    return pedido in (MODO_AUTOMATICO, MODO_PERSONALIZADO) or any(
        m["valor"] == pedido for m in modos_da_aba(aba))


def rotulo_do_modo(pedido: str, aba: str) -> str:
    """O nome do modo pedido, para o recado do gesto."""
    for m in modos_da_aba(aba):
        if m["valor"] == pedido:
            return str(m["rotulo"])
    return ROTULO_DO_MODO.get(pedido, pedido)


def modos_da_extensao(gesto: str, aba: str, modo: str) -> str:
    """O botão de cada modo que uma extensão ligada traz para a aba, com o `modo` da seção aceso.
    O clique pede o modo apagado e, aceso, o Personalizado (os dois botões apagados)."""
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
    """O campo que enche a vaga da extensão: vazio sem extensão ligada que peça a aba."""
    return {f"{gesto}-{CAMPO_DA_EXTENSAO}": modos_da_extensao(gesto, aba, modo)}


def rotulo_do_chip(c: dict[str, Any]) -> str:
    """O rótulo curto com a VIA marcada, para o chip da fita."""
    texto = rotulo(c, "curta")
    via = html.escape(str(c.get("via") or ""), quote=False)
    if via and texto.endswith(via):
        return f'{texto[:-len(via)]}<span class="via">{via}</span>'
    return texto


CAMADA_DA_FITA_NO_NATIVO = '<span class="so-no-nativo"></span>'


def fita(ativo: str = "todos", inerte: bool = False,
         mesa: list[dict[str, Any]] | None = None) -> str:
    """Os chips da fita, um por controle da mesa, gerados.

    ANTES ELES ERAM DOIS, DIGITADOS NO `topo.html` — dois `<span>` com o texto e
    a cor escritos à mão (`c-red`, `c-blue`), e uma classe de cor por modelo. Com
    quatro na mesa isso vira quatro classes; com os 28 do CSV, vinte e oito. A
    cor sai do desenho, e o chip sai da mesa.

    `ativo`: "todos" ou o `pref` de um controle. `inerte`: a aba não ajusta por
    controle e vale para todos, então todos os chips nascem acesos e a fita não
    tem balão (`acesos_da_fita`).

    `mesa`: OS CONTROLES DE VERDADE, quando quem chama os tem. O padrão `None`
    usa os `CONECTADOS` do mockup, e é por isso que as dez páginas geradas saem
    byte a byte iguais ao que o usuário aprovou — o desenho não mudou.

    ELE PRECISOU EXISTIR, e o defeito estava na tela em 01/09/2026: com UM
    controle no cabo, o piloto pintava o card certo (`Starlight Blue · USB`) e o
    topo certo (`1 controle: 1 USB · 0 BT`), mas a fita continuava mostrando
    `P1 · Cosmic Red · USB` e `P2 · Starlight Blue · BT` — os dois do mockup. O
    controle do usuário aparecia na fita como P2 NO RÁDIO enquanto estava no cabo.

    É a quarta vez que este defeito aparece nesta casa, e sempre com a mesma
    forma: **uma frase que nomeia um controle que não está na mesa**. As outras
    três foram o botão de jogador da Iluminação, o primário da Navegação e o
    censo da Conexões.

    **E ELE VOLTOU EM 02/09/2026, por defeitos que moram AQUI.** A queixa foi
    que o controle identificado estava errado em todas as abas. Medido
    com os dois controles do usuário na mesa (um `usb`, um `bt`), o daemon
    respondendo em 1 ms:

        identidade_de()  →  "White"  ·  "BT"     ← certo, e o card já mostrava
        a FITA mostrava  →  "P1 • Cosmic Red • USB"  ·  "P2 • Starlight Blue • BT"

    Os dois defeitos de CONTEÚDO, e os dois são desta função (o terceiro, que é
    de REPINTURA, está na nota do `return` lá embaixo):

    1. **O NOME VINHA DE `c["nome"]`**, que na mesa viva é o nome do PLÁSTICO
       (`mesa_viva.mesa_do_estado`) — e vale `"Não sei"` quando a cor não foi
       lida. Quem sabe nomear um controle é `pacotes.identidade_de`, e a ordem
       dele é *o que O usuário nomeou > o modelo decodificado > o transporte só*,
       NUNCA a posição. Agora é ele quem responde.
    2. **A COR NÃO LIDA DERRUBAVA A FITA INTEIRA.** `cor_da_zona("")` levanta
       `SystemExit` — e no rádio a cor do plástico NUNCA chega (o mapa diz:
       `identidade.cor_do_aparelho`, `radio_aciona = não`). Com um controle no
       BT, a fita viva morria a cada tique e a tela ficava com os dois chips do
       mockup para sempre. Sem cor lida o chip perde a borda colorida — é a
       regra de produto: se não está mostrando agora, não há informação para mostrar no
       produto. (O `title` que dizia por quê saiu em 13/09/2026: ver o laço.)

    O TEXTO DO CHIP SAI DE `rotulo(c, "curta")`, e não de um f-string próprio:
    a gramática do rótulo já tinha dono, e ter uma segunda cópia aqui é
    exatamente a cicatriz das *"cinco gramáticas na mesma janela"* que aquela
    função nasceu para fechar.
    """
    balao = ("" if inerte else
             ' title="O que você mudar nesta aba vai para o controle escolhido aqui."')
    lista = CONECTADOS if mesa is None else mesa
    mostra_todos, _ = escolha_da_fita(ativo, lista)
    acesos = acesos_da_fita(ativo, lista, escolhe=not inerte)
    chips: list[str] = []
    if mostra_todos:
        chips.append(f'<label class="chip{" on" if "todos" in acesos else ""}"'
                     + _endereco_do_chip("todos", inerte) + ">Todos</label>")
    for c in lista:
        on = " on" if str(c["pref"]) in acesos else ""
        nome = c["nome"] if mesa is None else identidade_do_chip(c, mesa)
        if mesa is not None and nome in (_degrau_do_transporte(c), c["via"],
                                         TRAVESSAO):
            nome = ""
        slug = str(c.get("cor") or "")
        pintado = f' style="--plastico:{cor_da_zona(slug)}"' if slug else ""
        porque = "a borda é a cor do plástico" if slug else ""
        dica = " — ".join(str(x) for x in (nome, porque) if x)
        com_dica = f' title="{html.escape(dica, quote=True)}"' if dica else ""
        chips.append(
            f'<label class="chip{" plastico" if slug else ""}{on}" data-campo="fita-chip"'
            + _endereco_do_chip(str(c["pref"]), inerte)
            + f'{pintado}{com_dica}>'
            + rotulo_do_chip({**c, "nome": nome}) + "</label>")
    rotulo = f"<span>{ROTULO_DA_FITA}</span>" if lista else ""
    return (f'<div class="fita{" inerte" if inerte else ""}"{balao}>\n'
            f"      {rotulo}\n      " + "\n      ".join(chips)
            + f'\n      {CAMADA_DA_FITA_NO_NATIVO}\n    </div>')


def identidade_do_chip(c: dict[str, Any], mesa: list[dict[str, Any]]) -> str:
    """Como este controle se chama no chip — pelo DONO, nunca por leitura nova.

    Delega a `pacotes.identidade_de`, que é o dono desde a ROTA-A (02/09/2026) e
    já acerta: *o que O usuário nomeou > o modelo decodificado > o transporte só*, e
    NUNCA a posição — a posição foi o que fez o mesmo controle mudar de nome
    quando o segundo entrou na mesa.

    **A TRADUÇÃO DE UMA CHAVE, a única lógica daqui:** `identidade_de`
    lê `transport` (o nome CRU do daemon) e o item da mesa guarda o mesmo fato
    como `transporte` (`mesa_viva.mesa_do_estado:328`). Sem esta linha o último
    degrau da ordem — «o transporte sozinho» — cai no travessão, e o controle
    do rádio aparece como `P2 • — • BT` quando podia dizer `P2 • BT • BT`.
    O certo é `identidade_de` aprender as duas grafias, ou a mesa publicar a do
    daemon; enquanto isso não acontece, a tradução mora aqui, à vista.

    O IMPORT É TARDIO de propósito: `pacotes/a04_iluminacao.py` importa `monta`,
    e um import no topo fecharia o ciclo. Ele só acontece quando há mesa VIVA —
    os dez geradores passam `mesa=None` e nunca chegam aqui.
    """
    from hefesto_dualsense4unix.interface.pacotes import identidade_de

    return identidade_de({**c, "transport": c.get("transporte", "")}, mesa)


def _degrau_do_transporte(c: dict[str, object]) -> str:
    """O último degrau de `identidade_de`: o transporte sozinho, na palavra dele.

    Existe para que a fita **pergunte** em vez de digitar. É a mesma leitura que
    `pacotes/a02_controles.py:1353` faz para o cabeçalho do card.
    """
    from hefesto_dualsense4unix.interface.pacotes import identidade_de

    return str(identidade_de({"transport": c.get("transporte", "")}) or "")


GLIFOS_QUE_FALTARAM: set[str] = set()


def _glifo_vazio(titulo: str, tam: int) -> str:
    """O glifo sem desenho, com o título: ocupa o mesmo lugar e a página segue de pé."""
    return (f'<svg class="gl" width="{tam}" height="{tam}" viewBox="0 0 32 32" '
            f'aria-hidden="true"><title>{html.escape(titulo)}</title></svg>')


def glifo(nome: str, ativo: bool = False, tam: int = 24) -> str:
    """Os mesmos SVGs de glifo que a aba Status usa — 27 peças, com versão acesa.

    O SVG que a instalação não trouxe não derruba a página: sai o glifo vazio, com o título, e o
    diário da interface diz qual arquivo faltou, uma vez por arquivo.
    """
    titulo = nome_do_glifo(nome)
    arquivo = f"{nome}{'_active' if ativo else ''}.svg"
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
    x = x.replace('stroke="#bd93f9"', 'stroke="currentColor"')
    x = x.replace('fill="#bd93f9"', 'fill="currentColor"')
    x = x.replace('<svg ', f'<svg class="gl" width="{tam}" height="{tam}" ', 1)
    x = re.sub(r'\s+width="32"\s+height="32"', '', x).strip()
    i = x.index(">", x.index("<svg "))
    return f'{x[:i + 1]}<title>{html.escape(titulo)}</title>{x[i + 1:]}'

CSS_GLIFO = """  .gl{display:inline-block;vertical-align:-6px;flex:0 0 auto}
  .gls{display:inline-flex;align-items:center;gap:5px}
  .gls .mais{color:var(--fg);font-size:11px;margin:0 1px}
"""

CSS_LUZINHAS = """  .luzinhas{--led-apagado:#4a4f5c; --led-aceso:#e8ecf5;
            display:flex;gap:3px;align-items:center}
  .luzinhas i{width:6px;height:6px;border-radius:2px;background:var(--led-apagado);display:block}
  .luzinhas i.on{background:var(--led-aceso);box-shadow:0 0 6px rgba(255,255,255,.85)}
  .luzinhas .vao{width:4px;background:none;box-shadow:none}
"""


def luzinhas(jogador: int, extra: str = "") -> str:
    """As cinco lâmpadas do indicador, no padrão CANÔNICO do produto."""
    acesas = "" if jogador == 0 else PADRAO_JOGADOR[jogador]
    saida = []
    for n in "12345":
        if n in "25":
            saida.append('<span class="vao"></span>')
        saida.append('<i class="on"></i>' if n in acesas else "<i></i>")
    return f'<span class="luzinhas{extra}">' + "".join(saida) + "</span>"


CSS_POPUP = """  .tela-nova{display:none;position:fixed;inset:0;z-index:60;
             background:rgba(9,10,15,.72);align-items:center;justify-content:center}
  .tela-nova:target{display:flex}
  .tn-cx{width:660px;max-width:94vw;background:var(--panel);border-radius:11px;
         border:1px solid var(--border-forte);box-shadow:0 26px 70px rgba(0,0,0,.62);
         display:flex;flex-direction:column;max-height:min(717px,calc(100vh - 40px))}
  .tn-topo{display:flex;align-items:center;gap:9px;padding:14px 18px 0;flex:none}
  .tn-tit{font-size:14.5px;font-weight:600;color:var(--purple)}
  .tn-x{margin-left:auto;width:26px;height:26px;border-radius:6px;text-decoration:none;
        border:1px solid var(--border-forte);color:var(--fg);font-size:14px;
        display:flex;align-items:center;justify-content:center}
  .tn-x:hover{border-color:var(--red);color:var(--red)}
  .tn-corpo{padding:11px 18px 16px;display:flex;flex-direction:column;min-height:0}
  .tn-corpo > .moldura{overflow-y:auto;min-height:0;scrollbar-gutter:stable}
  .tn-corpo > .moldura{scrollbar-width:thin;
                       scrollbar-color:var(--border-forte) var(--panel-2, #21222c)}
  .moldura::-webkit-scrollbar{width:9px}
  .moldura::-webkit-scrollbar-track{background:var(--panel-2, #21222c);border-radius:5px}
  .moldura::-webkit-scrollbar-thumb{background:var(--border-forte);border-radius:5px}
  .tn-frase{font-size:11.5px;color:var(--fg);line-height:1.55;margin-bottom:11px}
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

  .ressalva{font-size:11.5px;line-height:1.5;color:var(--fg);margin-top:5px}
  .ressalva:empty{display:none}
  .ressalva:has(.nada){display:none}

  .fita:not(.inerte) label.chip{cursor:pointer}
"""

NADA_A_DIZER = '<i class="nada"></i>'


def botao_cinza(rotulo: str, campo: str, tom: str = "", razao: str = "",
                extra: str = "") -> str:
    """O botão que a tela JÁ SABE que vai recusar: cinza, com a razão na dica dele.

    A RAZÃO É O `data-dica` DO PRÓPRIO BOTÃO (13/10/2026, A-BASE-COMUM-DAS-ABAS-01): o «?» ao
    lado saiu das dez abas, e a dica da casa abre ao passar o mouse ou focar. O mesmo `campo` que
    acende o cinza escreve a razão (`data-hef-razao` avisa o piloto), e sem razão o botão não
    leva `data-dica` nenhum: o `title` dele volta a falar.
    """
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
    """A linha curta que explica um valor estranho — e só quando existe (D-02)."""
    if not campo:
        raise SystemExit(
            f"ERRO em ressalva({texto!r}): sem `campo` a linha nasce congelada "
            f"no desenho — e ressalva congelada é a que já mentiu na aba 08.")
    return (f'<div class="ressalva" data-campo="{campo}" data-hef-alvo="html">'
            f'{texto or NADA_A_DIZER}</div>')


_FOLHA = re.compile(r'<style id="cores-do-dualsense-folha">(.*?)</style>', re.S)


def folha_das_cores() -> str:
    """A folha dos **28 modelos inteira**, para quem põe mais de um desenho na"""
    m = _FOLHA.search(DS)
    if not m:
        raise SystemExit(
            "ERRO em folha_das_cores(): o `<style id=\"cores-do-dualsense-folha\">` "
            "sumiu do ds_limpo.svg — rode scripts/gerar_cores_do_dualsense.py")
    return str(m.group(0))


REALCE_PADRAO = "#ff79c6"


def folha_de_realce(var: str = "--realce", padrao: str = REALCE_PADRAO) -> str:
    """A regra CSS que faltava para `apertados=` — a peça inteira acesa."""
    alvo = ":is(path,rect,circle,ellipse,polygon,line,polyline)"
    return (
        f"svg[data-colorway] g.marcada.marcada {alvo}"
        f"{{fill:var({var},{padrao}) !important;"
        f"stroke:var({var},{padrao}) !important}}\n"
        f"svg[data-colorway] g.marcada.marcada"
        f"{{color:var({var},{padrao}) !important}}\n"
        f"svg[data-colorway] g.marcada.marcada .sem-tinta"
        f"{{fill:none !important;stroke:none !important}}"
    )


def _so_o_colorway(x: str, colorway: str) -> str:
    """Do `<style>` gerado, guarda só as regras DESTE modelo."""
    def _corta(m: Any) -> str:
        dentro = m.group(1)
        fica = [l for l in dentro.splitlines()
                if f'data-colorway="{colorway}"' in l or "/*" in l or "*/" in l
                or not l.strip().startswith("svg[")]
        return str(m.group(0)).replace(dentro, "\n".join(fica))
    return re.sub(r'<style id="cores-do-dualsense-folha">(.*?)</style>', _corta, x, flags=re.S)


def _tira_grupo(x: str, gid: str, quem: str) -> str:
    """Arranca o `<g id="{gid}">…</g>` inteiro, e RECUSA se a âncora sumiu."""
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
    """De um path de vários subpaths, o que CONTÉM os outros."""
    partes = [p for p in re.split(r"(?<=Z)\s*(?=M)|\s(?=M\s)", d.strip()) if p.strip()]
    if len(partes) < 2:
        return d
    q = EXTERNO.get(f"{pid}|{k}", 0)
    return partes[q] if q < len(partes) else partes[0]


def _fim_do_g(x: str, ini: int) -> int:
    """O índice logo depois do `</g>` que fecha o `<g>` que abre em `ini`."""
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
    """O contorno de fora do anel `anel`, cheio, na mesma posição; `""` quando o path não é anel."""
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
    """O desenho vestido: cada peça de zona ganha o forro (o contorno de fora do anel, cheio, por
    baixo do anel), que a folha das cores pinta no tom da zona, e nenhuma traz contorno de cor própria.

    O forro do corpo vai por baixo de todas as peças, num grupo da zona da casca antes da face,
    porque o corpo vem depois das peças no desenho e o forro do corpo cobriria as peças.
    """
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
    """A pintura dos cartões da Gestão (`.ds-svg` do `topo.html` e a barra de luz) sob `escopo`."""
    regras = re.findall(r"^  (?:\[[^{]*\]\s*)?\.ds-svg[^{]*\{[^}]*\}", TOPO, flags=re.M)
    if not regras:
        raise SystemExit("ERRO em css_do_desenho_em_contorno: o topo.html perdeu as regras .ds-svg")
    return "\n".join(regras) + f"\n  {escopo} {CSS_DA_BARRA_DE_LUZ}\n"


@functools.lru_cache(maxsize=256)
def svg(pref: str, colorway: str, classes: str = "ds-svg",
        acesos: tuple[str, ...] = (), jogador: int | None = None,
        luz: str | None = None, apertados: tuple[str, ...] = (),
        lampadas: bool = True, folha: bool = True, todos_os_modelos: bool = False) -> str:
    """O DualSense, na cor pedida.

    `lampadas=False` arranca as cinco lâmpadas do jogador; `todos_os_modelos=True` não poda a folha.

    `folha=False` arranca o `<style>` das cores do desenho, e é para quem já
    publicou :func:`folha_das_cores` uma vez na página — ver a docstring de lá.
    O `data-colorway` continua sendo escrito, que é o que faz a folha de cima
    alcançar este desenho.

    POR QUE ISSO É UM PARÂMETRO, e não uma regra de CSS. Decisão, 28/08:
    **as lâmpadas do jogador SOMEM dos desenhos pequenos; ficam só nos grandes,
    da Iluminação.** As lâmpadas medem 1,15 de 60 unidades do desenho — num cartão de
    62px isso dá **1,06 × 0,36 px**, e na Navegação, com 111px, **1,90 × 0,64 px**.
    Abaixo de um pixel de altura não há contraste que resolva: não é lâmpada
    apagada, é lâmpada que não cabe.

    E APAGAR NÃO ERA TIRAR. Foi o que a volta anterior fez na Jogar — deixou as
    vinte no DOM, pintadas de `--border-forte`, e escreveu que as lâmpadas
    continuavam apagadas, citando uma medição de 1,064 × 0,356 como razão para ficar.
    O número era a razão para SAIR. Quem herda um desenho com o grupo lá dentro
    volta a acendê-lo no dia em que precisar do número do jogador; o grupo fora
    é o que não volta sozinho.

    Quem PASSA `jogador=` está pedindo as lâmpadas acesas — pedir isso com
    `lampadas=False` é contradição, e a função para a geração aqui em vez de deixar
    a aba mentir.
    """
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
    """Substitui UMA vez e reprova se a âncora não existir mais."""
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

RECUO_DA_FITA = "    "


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
    """A abertura do `<body>`. O ENDEREÇO `nativo` mora nas dez (o cabeçalho
    comum, `pacotes.topo`, o escreve), e a classe `por-controle` só nas cinco
    abas de `camada.ABAS_POR_CONTROLE` (a mesma lista que a recusa usa): é essa classe
    que o CSS do Nativo usa para travar o que a aba grava. Quem pinta `body.nativo` é o piloto, a cada tique."""
    from hefesto_dualsense4unix.interface.pacotes.camada import ABAS_POR_CONTROLE
    classe = "por-controle" if f"{arq}.html" in ABAS_POR_CONTROLE else ""
    marca = f' class="{classe}"' if classe else ""
    return (f'<body{marca} data-campo="nativo" data-hef-alvo="classe" '
            'data-hef-classe="nativo" data-hef-quando="sim">')


def monta(arq: str, titulo_aba: str, miolo: str, css_extra: str = "",
          legenda: str = "") -> int:
    """Grava a página. A `legenda` é só o que a página precisa trazer ao fim (o
    que o produto endereça); a nota de revisão do desenho NÃO entra: a página que
    se aprova é a que o produto instala, e a nota vai para a sessão dos desenhos
    (a fonte é a constante `LEGENDA` do gerador de cada aba)."""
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

    viva = a_fita_escolhe(arq)
    i = t.index(MARCA_DA_FITA)
    j = t.index("</div>", t.index('class="fita', i)) + len("</div>")
    if arq in ABAS_SEM_A_FITA:
        t = t[:i] + t[j + 1:]
    else:
        t = (t[:i] + RECUO_DA_FITA
             + fita(ativo=("p1" if viva else "todos"), inerte=not viva) + t[j:])
    tira = ['  <div class="tira">']
    for nome, a in ABAS:
        existe = onde.pagina(f"{a}.html").exists() or a == arq
        atv = ' ativa' if a == arq else ''
        tira.append(f'    <a class="aba{atv}" href="{a}.html">{nome}</a>' if existe
                    else f'    <span class="aba falta" title="ainda não desenhada">{nome}</span>')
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


def nome_sem_dono(plastico: str | None) -> str:
    """O nome do controle sem nome dado: a cor do plástico, ou o modelo sem a cor; sem a linha, nada."""
    if plastico is None:
        return ""
    from hefesto_dualsense4unix.integrations.cor_do_plastico import MODELO_GENERICO
    from hefesto_dualsense4unix.interface.mesa_viva import COR_DESCONHECIDA

    plastico = str(plastico or "").strip()
    return plastico if plastico and plastico != COR_DESCONHECIDA else MODELO_GENERICO
