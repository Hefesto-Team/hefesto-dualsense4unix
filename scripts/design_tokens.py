#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

INTERFACE = Path("src/hefesto_dualsense4unix/interface")
TOPO = INTERFACE / "topo.html"
DADOS_DO_MAPA = INTERFACE / "dados_do_mapa.py"
FOLHA_DA_CASA = INTERFACE / "folha_da_casa.py"
GERAR = INTERFACE / "gerar.py"
FERRAMENTAS = frozenset({"hefesto_vivo.py", "olhar.py", "regua_do_mockup.py"})
SUFIXOS = frozenset({".py", ".html", ".css", ".js"})
PASTA = "variaveis"
COMPLETO = "hefesto.tokens.json"
MODOS = ("escuro", "claro")
MOD_DO_TEMA = "hefesto-mod-tema"
FOLHA_DO_CLARO = "tema.css"
VAR_DO_CLARO = "HEFESTO_MOD_TEMA"
AUTOMATICA, A_MAO = "automática", "a mão"
REM = 16.0
URL_DO_FIGMA = "https://help.figma.com/hc/en-us/articles/15343816063383-Modes-for-variables"
URL_DO_TOKENS_STUDIO = "https://docs.tokens.studio/manage-settings/token-format"

GRUPO_DA_CASA = {
    **dict.fromkeys(("app-bg", "panel", "elevated", "fundo-da-pagina"), "superfície"),
    **dict.fromkeys(("border-sutil", "border-forte", "linha", "rot-linha"), "borda"),
    **dict.fromkeys(("fg", "texto-suave", "texto-mudo", "comment", "rot-campo"), "texto"),
    **dict.fromkeys(("cyan", "green", "orange", "pink", "purple", "red", "yellow"), "acento"),
    "sel-bg": "seleção",
    **dict.fromkeys(("logo-fundo", "logo-aro"), "logo"),
    **dict.fromkeys(("cosmic-red", "nova-pink", "starlight-blue", "galactic-purple", "midnight-black"),
                    "plástico"),
}
TIPO_NO_FIGMA = {"color": "color", "dimension": "dimension", "duration": "duration",
                 "fontFamily": "fontFamily", "fontWeight": "number", "shadow": "string",
                 "cubicBezier": "string", "string": "string"}

_HEX = re.compile(r"#([0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3})")
_RGB = re.compile(r"rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*(?:,\s*(\d*\.?\d+)\s*)?\)")
_COR_SOLTA = re.compile(r"(?<![\w&])#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3})(?![\w-])"
                        r"|(?<![\w-])rgba?\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}\s*"
                        r"(?:,\s*\d*\.?\d+\s*)?\)")
_DECLARACAO = re.compile(r"(?<![\w-])(--[a-zA-Z][\w-]*)\s*:\s*([^;{}\n]*)")
_FALLBACK = re.compile(r"var\(\s*(--[a-zA-Z][\w-]*)\s*,\s*")
_APELIDO = re.compile(r"var\(\s*--([a-zA-Z][\w-]*)\s*\)")
_DIM = re.compile(r"(-?\d*\.?\d+)(px|rem)?")
_DUR = re.compile(r"(\d*\.?\d+)(ms|s)")
_CURVA = re.compile(r"cubic-bezier\(([^)]*)\)")
_PROPRIEDADE = re.compile(
    r"(?<![\w-])(font-size|font-weight|border(?:-(?:top|bottom)-(?:left|right))?-radius"
    r"|padding(?:-(?:top|right|bottom|left))?|margin(?:-(?:top|right|bottom|left))?"
    r"|gap|row-gap|column-gap|box-shadow|transition(?:-duration)?|animation(?:-duration)?)"
    r"\s*:\s*([^;{}\n\"']*)")
_PX = re.compile(r"(?<![\w.#-])(-?\d*\.?\d+)px(?![\w%])")
_SEGUNDOS = re.compile(r"(?<![\w.#-])(\d*\.?\d+)(ms|s)(?![\w%])")
_DESENHO = re.compile(r"<svg\b.*?</svg>", re.S)
_PESO = re.compile(r"^\s*([1-9]00)\s*(?:!important)?\s*$")
_FAMILIA = re.compile(r"font-family\s*:\s*'([^']+)'")
_ESCALAS = (
    (("font-size",), "tipo/tamanho", "dimension"),
    (("border-radius", "border-top-left-radius", "border-top-right-radius",
      "border-bottom-left-radius", "border-bottom-right-radius"), "raio", "dimension"),
    (("padding", "padding-top", "padding-right", "padding-bottom", "padding-left", "margin",
      "margin-top", "margin-right", "margin-bottom", "margin-left", "gap", "row-gap",
      "column-gap"), "espaço", "dimension"),
)
_CONSTANTES = (
    ("medida/janela-largura", r"VISTA_DO_DESENHO\s*=\s*\((\d+)\s*,\s*\d+\)",
     "A largura da janela no desenho"),
    ("medida/janela-altura", r"VISTA_DO_DESENHO\s*=\s*\(\d+\s*,\s*(\d+)\)",
     "A altura da janela no desenho"),
    ("medida/letra-mínima", r"LETRA_MINIMA_PX\s*=\s*(\d+)", "A menor letra que a régua aceita"),
    ("medida/alvo-mínimo", r"ALVO_MINIMO_PX\s*=\s*(\d+)", "O menor alvo de clique que a régua aceita"),
)


class VoltaRecusadaError(ValueError):
    pass


@dataclass
class Token:
    caminho: tuple[str, ...]
    tipo: str
    escuro: str
    claro: str | None = None
    especie: str = "declaração"
    css: str = ""
    volta: str = AUTOMATICA
    lugares: list[tuple[str, int, int]] = field(default_factory=list)
    lugar_claro: tuple[int, int] | None = None
    descricao: str = ""


@dataclass
class Catalogo:
    tokens: dict[tuple[str, ...], Token]
    claro: Path | None
    texto_do_claro: str
    achados: list[str]
    repetidas: dict[tuple[str, ...], list[str]]
    literais: list[tuple[str, int, str]] = field(default_factory=list)


def _num(v: float) -> str:
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def _folha(nome: str) -> str:
    return _num(float(nome)).replace("-", "menos-").replace(".", "-")


def cor(texto: str) -> tuple[int, int, int, float] | None:
    t = texto.strip().lower()
    if t == "transparent":
        return (0, 0, 0, 0.0)
    m = _HEX.fullmatch(t)
    if m:
        h = m.group(1)
        h = "".join(c * 2 for c in h) if len(h) == 3 else h
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16),
                round(int(h[6:8], 16) / 255, 3) if len(h) == 8 else 1.0)
    m = _RGB.fullmatch(t)
    if m and max(int(m.group(i)) for i in (1, 2, 3)) <= 255:
        alfa = float(m.group(4)) if m.group(4) is not None else 1.0
        return (int(m.group(1)), int(m.group(2)), int(m.group(3)), round(alfa, 3))
    return None


def _css_da_cor(c: tuple[int, int, int, float], original: str = "") -> str:
    if c[3] >= 0.999:
        return "#{:02x}{:02x}{:02x}".format(*c[:3])
    if c[3] == 0 and original.strip().lower() == "transparent":
        return "transparent"
    alfa = _num(c[3])
    if re.search(r",\s*\.\d", original):
        alfa = alfa.removeprefix("0")
    return f"rgba({c[0]},{c[1]},{c[2]},{alfa})"


def _dtcg_da_cor(c: tuple[int, int, int, float]) -> dict[str, Any]:
    return {"colorSpace": "srgb", "components": [round(x / 255, 4) for x in c[:3]],
            "alpha": c[3], "hex": "#{:02x}{:02x}{:02x}".format(*c[:3])}


def _dimensao(texto: str) -> tuple[float, str] | None:
    m = _DIM.fullmatch(texto.strip())
    if m is None or (m.group(2) is None and float(m.group(1)) != 0):
        return None
    return float(m.group(1)), m.group(2) or "px"


def _duracao(texto: str) -> tuple[float, str] | None:
    m = _DUR.fullmatch(texto.strip())
    return (float(m.group(1)), m.group(2)) if m else None


def _virgulas(texto: str) -> list[str]:
    partes, nivel, inicio = [], 0, 0
    for i, c in enumerate(texto):
        nivel += (c == "(") - (c == ")")
        if c == "," and nivel == 0:
            partes.append(texto[inicio:i])
            inicio = i + 1
    partes.append(texto[inicio:])
    return [p.strip() for p in partes]


def _familias(texto: str) -> tuple[str, ...]:
    return tuple(p.strip().strip("'\"") for p in _virgulas(texto) if p.strip())


def _e_familia(texto: str) -> bool:
    return bool(re.fullmatch(r"[\w\s\"',-]+", texto)) and "," in texto and bool(
        re.search(r"sans-serif|monospace|serif|system-ui", texto))


def _sombra(texto: str) -> tuple[tuple[Any, ...], ...] | None:
    t = re.sub(r"\s*!important\s*$", "", texto.strip())
    camadas = []
    for camada in _virgulas(t):
        partes = re.findall(r"rgba?\([^)]*\)|\S+", camada)
        inset = "inset" in partes
        partes = [p for p in partes if p != "inset"]
        cores = [cor(p) for p in partes if cor(p) is not None]
        medidas = [_dimensao(p) for p in partes if cor(p) is None]
        if len(cores) != 1 or not 2 <= len(medidas) <= 4 or None in medidas:
            return None
        px = [round(m[0] * (REM if m[1] == "rem" else 1), 4) for m in medidas if m]
        camadas.append((inset, *(px + [0.0] * (4 - len(px))), cores[0]))
    return tuple(camadas)


def _css_da_sombra(forma: tuple[tuple[Any, ...], ...]) -> str:
    camadas = []
    for inset, x, y, borrao, espalha, c in forma:
        medidas = [x, y, borrao] + ([espalha] if espalha else [])
        texto = " ".join(f"{_num(m)}px" if m else "0" for m in medidas)
        camadas.append(("inset " if inset else "") + f"{texto} {_css_da_cor(c)}")
    return ",".join(camadas)


def _dtcg_da_sombra(forma: tuple[tuple[Any, ...], ...]) -> Any:
    def um(camada: tuple[Any, ...]) -> dict[str, Any]:
        inset, x, y, borrao, espalha, c = camada
        item = {"color": _dtcg_da_cor(c), **{k: {"value": v, "unit": "px"} for k, v in (
            ("offsetX", x), ("offsetY", y), ("blur", borrao), ("spread", espalha))}}
        return {**item, "inset": True} if inset else item
    lista = [um(c) for c in forma]
    return lista[0] if len(lista) == 1 else lista


def forma_do_css(tipo: str, css: str) -> Any:
    t = css.strip()
    m = _APELIDO.fullmatch(t)
    if m:
        return ("apelido", "--" + m.group(1))
    if tipo == "color":
        return cor(t)
    if tipo == "dimension":
        d = _dimensao(t)
        return round(d[0] * (REM if d[1] == "rem" else 1), 4) if d else None
    if tipo == "duration":
        d = _duracao(t)
        return round(d[0] / (1000 if d[1] == "ms" else 1), 6) if d else None
    if tipo == "cubicBezier":
        c = _CURVA.fullmatch(t)
        return tuple(round(float(x), 4) for x in c.group(1).split(",")) if c else None
    if tipo == "fontFamily":
        return _familias(t)
    if tipo == "fontWeight":
        return int(t) if t.isdigit() else None
    if tipo == "shadow":
        return _sombra(t)
    return t


def css_da_forma(tipo: str, forma: Any, original: str) -> str:
    if tipo == "color":
        return _css_da_cor(forma, original)
    if tipo == "dimension":
        d = _dimensao(original)
        if d and d[1] == "rem":
            texto = f"{_num(forma / REM)}rem"
            return texto.removeprefix("0") if original.strip().startswith(".") else texto
        return f"{_num(forma)}px" if forma else ("0" if original.strip() == "0" else "0px")
    if tipo == "duration":
        d = _duracao(original)
        if d and d[1] == "ms":
            return f"{_num(forma * 1000)}ms"
        texto = f"{_num(forma)}s"
        return texto.removeprefix("0") if original.strip().startswith(".") else texto
    if tipo == "cubicBezier":
        return "cubic-bezier(" + ",".join(_num(x) for x in forma) + ")"
    if tipo == "fontFamily":
        aspas = '"' if '"' in original else "'"
        genericas = {"sans-serif", "serif", "monospace", "system-ui", "ui-monospace",
                     "ui-sans-serif", "cursive", "fantasy"}
        return ",".join(f if f in genericas or not re.search(r"\s", f) else f"{aspas}{f}{aspas}"
                        for f in forma)
    if tipo == "fontWeight":
        return str(forma)
    if tipo == "shadow":
        texto = _css_da_sombra(forma)
        return re.sub(r",0\.(\d)", r",.\1", texto) if re.search(r",\s*\.\d", original) else texto
    return str(forma)


def forma_importada(tipo: str, valor: Any) -> Any:
    if isinstance(valor, str):
        m = re.fullmatch(r"\{([^{}]+)\}", valor.strip())
        if m:
            return ("caminho", tuple(m.group(1).split(".")))
    if tipo == "color":
        if isinstance(valor, dict):
            alfa = round(float(valor.get("alpha", 1.0)), 3)
            h = cor(str(valor.get("hex", "")))
            if h is not None:
                return (*h[:3], alfa)
            comp = valor.get("components")
            if isinstance(comp, list) and len(comp) == 3:
                return (*(round(float(x) * 255) for x in comp), alfa)
            return None
        return cor(str(valor))
    if tipo == "dimension":
        if isinstance(valor, (int, float)):
            return round(float(valor), 4)
        if isinstance(valor, dict):
            return round(float(valor["value"]) * (REM if valor.get("unit") == "rem" else 1), 4)
        return forma_do_css(tipo, str(valor))
    if tipo == "duration":
        if isinstance(valor, (int, float)):
            return round(float(valor), 6)
        if isinstance(valor, dict):
            return round(float(valor["value"]) / (1000 if valor.get("unit") == "ms" else 1), 6)
        return forma_do_css(tipo, str(valor))
    if tipo == "cubicBezier" and isinstance(valor, list):
        return tuple(round(float(x), 4) for x in valor)
    if tipo == "fontFamily" and isinstance(valor, list):
        return tuple(str(x) for x in valor)
    if tipo == "fontWeight" and isinstance(valor, (int, float)):
        return int(valor)
    if tipo == "shadow" and not isinstance(valor, str):
        camadas = valor if isinstance(valor, list) else [valor]
        forma = []
        for c in camadas:
            medidas = [forma_importada("dimension", c.get(k, 0)) for k in
                       ("offsetX", "offsetY", "blur", "spread")]
            forma.append((bool(c.get("inset", False)), *medidas, forma_importada("color", c["color"])))
        return tuple(forma)
    return forma_do_css(tipo, str(valor))


def _ler(caminho: Path) -> str:
    return caminho.read_bytes().decode("utf-8")


def _paginas_geradas(raiz: Path) -> set[str]:
    texto = _ler(raiz / GERAR) if (raiz / GERAR).is_file() else ""
    geradas = set(re.findall(r"\"([\w-]+\.html)\"", texto))
    for f in (raiz / INTERFACE).glob("*.py"):
        geradas |= set(re.findall(r"^NOME\s*=\s*\"([\w-]+\.html)\"", _ler(f), re.M))
    return geradas


def arquivos_lidos(raiz: Path) -> list[Path]:
    geradas = _paginas_geradas(raiz)
    pasta = raiz / INTERFACE
    saida = []
    for f in sorted(pasta.rglob("*")):
        rel = f.relative_to(pasta)
        if (not f.is_file() or f.suffix not in SUFIXOS or "__pycache__" in rel.parts
                or f.name in FERRAMENTAS or (rel.parts[0] == "paginas" and f.name in geradas)):
            continue
        saida.append(f)
    return saida


def _fim_do_parentese(texto: str, inicio: int) -> int:
    nivel = 1
    for i in range(inicio, len(texto)):
        nivel += (texto[i] == "(") - (texto[i] == ")")
        if nivel == 0:
            return i
    return len(texto)


def _aparado(texto: str, a: int, b: int) -> tuple[int, int]:
    while a < b and texto[a].isspace():
        a += 1
    while b > a and texto[b - 1].isspace():
        b -= 1
    m = re.search(r"\s*!important\s*$", texto[a:b])
    return (a, a + m.start()) if m else (a, b)


def _tipo_do_valor(nome: str, valor: str) -> str | None:
    if nome == "--logo-fundo":
        return "string"
    if cor(valor) is not None:
        return "color"
    if _dimensao(valor) is not None:
        return "dimension"
    if _duracao(valor) is not None:
        return "duration"
    if _CURVA.fullmatch(valor):
        return "cubicBezier"
    if _e_familia(valor):
        return "fontFamily"
    return None


def _caminho_da_declaracao(nome: str, tipo: str) -> tuple[str, ...]:
    curto = nome[2:]
    if tipo in ("color", "string"):
        if curto in GRUPO_DA_CASA:
            return ("cor", GRUPO_DA_CASA[curto], curto)
        if curto.startswith("c-"):
            return ("cor", "categoria", curto[2:])
        if curto.startswith("sala-"):
            return ("cor", "sala", curto[5:])
        return ("cor", "outra", curto)
    grupo = {"dimension": ("medida",), "duration": ("duração",), "cubicBezier": ("curva",),
             "fontFamily": ("tipo", "pilha")}[tipo]
    return (*grupo, curto)


def _lugares_curtos(lugares: list[tuple[str, int, int]]) -> str:
    nomes = list(dict.fromkeys(Path(r).name for r, _a, _b in lugares))
    resto = f" e mais {len(nomes) - 4}" if len(nomes) > 4 else ""
    return ", ".join(nomes[:4]) + resto


def folha_do_claro(raiz: Path) -> Path | None:
    candidatos = []
    if os.environ.get(VAR_DO_CLARO):
        candidatos.append(Path(os.environ[VAR_DO_CLARO]))
    candidatos += [p / MOD_DO_TEMA for p in list(raiz.resolve().parents)[:3]]
    dados = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    candidatos.append(dados / "hefesto-dualsense4unix/mods/gerenciador-de-tema")
    for c in candidatos:
        if (c / FOLHA_DO_CLARO).is_file():
            return c / FOLHA_DO_CLARO
    return None


def _claro_instalado(caminho: Path) -> bool:
    dados = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share").resolve()
    return dados in caminho.resolve().parents


def catalogo(raiz: Path) -> Catalogo:
    raiz = Path(raiz)
    textos = {str(f.relative_to(raiz)): _ler(f) for f in arquivos_lidos(raiz)}
    achados: list[str] = []
    reservado: dict[str, list[tuple[int, int]]] = defaultdict(list)
    declaracoes: dict[str, list[tuple[str, int, int, str]]] = defaultdict(list)
    fallbacks: dict[str, list[tuple[str, int, int, str]]] = defaultdict(list)
    desenhos: dict[str, list[tuple[int, int]]] = {
        rel: [m.span() for m in _DESENHO.finditer(texto)] for rel, texto in textos.items()}
    for rel, texto in textos.items():
        for m in _DECLARACAO.finditer(texto):
            a, b = _aparado(texto, m.start(2), m.end(2))
            declaracoes[m.group(1)].append((rel, a, b, texto[a:b]))
            reservado[rel].append((a, b))
        for m in _FALLBACK.finditer(texto):
            fim = _fim_do_parentese(texto, m.end())
            a, b = _aparado(texto, m.end(), fim)
            fallbacks[m.group(1)].append((rel, a, b, texto[a:b]))
            reservado[rel].append((a, b))
    tokens: dict[tuple[str, ...], Token] = {}
    topo = str(TOPO)
    for nome in sorted(declaracoes, key=lambda n: (not any(d[0] == topo for d in declaracoes[n]), n)):
        lista = declaracoes[nome]
        do_topo = [d for d in lista if d[0] == topo]
        literais = [d for d in lista if _tipo_do_valor(nome, d[3])
                    or (do_topo and _APELIDO.fullmatch(d[3]))]
        if not literais:
            continue
        contagem = Counter(d[3].lower() for d in literais)
        canonico = do_topo[0][3] if do_topo else max(
            literais, key=lambda d: (contagem[d[3].lower()], -literais.index(d)))[3]
        tipo = _tipo_do_valor(nome, canonico)
        if tipo is None:
            alvo = _APELIDO.fullmatch(canonico)
            alvos = declaracoes.get("--" + alvo.group(1), []) if alvo else []
            tipo = next((_tipo_do_valor("--" + alvo.group(1), d[3]) for d in alvos
                         if _tipo_do_valor("--" + alvo.group(1), d[3])), None) if alvo else None
        if tipo is None:
            continue
        forma = forma_do_css(tipo, canonico)
        iguais = [d for d in literais if forma_do_css(tipo, d[3]) == forma]
        outras = sorted({f"{Path(d[0]).name}: {d[3]}" for d in literais if d not in iguais})
        if outras:
            achados.append(f"{nome} vale {canonico} na maior parte e diverge em " + "; ".join(outras))
        lugares = [(d[0], d[1], d[2]) for d in iguais]
        velhas = []
        for f in fallbacks.get(nome, []):
            if forma_do_css(tipo, f[3]) == forma:
                lugares.append((f[0], f[1], f[2]))
            elif tipo == "color" and cor(f[3]) is not None:
                velhas.append(f"{Path(f[0]).name}: {f[3]}")
        if velhas:
            achados.append(f"o reserva de var({nome}, …) diverge do token {canonico} em "
                           + "; ".join(sorted(set(velhas))))
        caminho = _caminho_da_declaracao(nome, tipo)
        tokens[caminho] = Token(caminho, tipo, canonico, css=nome, lugares=lugares,
                                descricao=f"{nome} · {len(lugares)} lugares: {_lugares_curtos(lugares)}")
    _dicionarios(raiz, tokens, reservado)
    _constantes(raiz, tokens)
    _familias_da_casa(raiz, tokens)
    sombras = _escalas(textos, tokens, reservado, desenhos)
    literais: list[tuple[str, int, str]] = []
    repetidas = _soltas(textos, tokens, reservado, sombras, desenhos, literais)
    claro = folha_do_claro(raiz)
    texto_do_claro = _ler(claro) if claro else ""
    _o_claro(tokens, texto_do_claro, achados)
    if claro is None:
        achados.append("o tema claro não foi achado: aponte HEFESTO_MOD_TEMA para o checkout de "
                       "hefesto-mod-tema; o modo claro sai igual ao escuro")
    for caminho, onde in sorted(repetidas.items()):
        achados.append(f"{tokens[caminho].css or '/'.join(caminho)} ({tokens[caminho].escuro}) se "
                       f"repete como literal em {len(onde)} lugares: {', '.join(sorted(set(onde)))}")
    return Catalogo(tokens, claro, texto_do_claro, achados, repetidas, literais)


def _dicionarios(raiz: Path, tokens: dict[tuple[str, ...], Token],
                 reservado: dict[str, list[tuple[int, int]]]) -> None:
    rel = str(DADOS_DO_MAPA)
    if not (raiz / DADOS_DO_MAPA).is_file():
        return
    texto = _ler(raiz / DADOS_DO_MAPA)
    constantes = dict(re.findall(r"^([A-Z_]+)\s*=\s*\"([\w-]+)\"", texto, re.M))
    for dicionario, grupo, prefixo in (("COR_NA_REGUA", "categoria", "--c-"),
                                       ("COR_NA_SALA", "sala", "--sala-")):
        m = re.search(rf"^{dicionario}\s*:[^=]*=\s*\{{(.*?)\n\}}", texto, re.M | re.S)
        if m is None:
            continue
        for e in re.finditer(r"(?:\"([\w-]+)\"|([A-Z_]+))\s*:\s*\"(#[0-9a-fA-F]{3,8})\"", m.group(1)):
            chave = e.group(1) or constantes.get(e.group(2), "")
            if not chave:
                continue
            a, b = m.start(1) + e.start(3), m.start(1) + e.end(3)
            reservado[rel].append((a, b))
            caminho = ("cor", grupo, chave)
            antes = tokens.get(caminho)
            lugares = [(rel, a, b)] + ([lug for lug in antes.lugares
                                        if forma_do_css("color", antes.escuro) == cor(e.group(3))] if antes else [])
            tokens[caminho] = Token(caminho, "color", e.group(3), especie="dicionário",
                                    css=prefixo + chave, lugares=lugares,
                                    descricao=f"{prefixo}{chave} · {dicionario} em dados_do_mapa.py")


def _constantes(raiz: Path, tokens: dict[tuple[str, ...], Token]) -> None:
    rel = str(FOLHA_DA_CASA)
    if not (raiz / FOLHA_DA_CASA).is_file():
        return
    texto = _ler(raiz / FOLHA_DA_CASA)
    for nome, padrao, descricao in _CONSTANTES:
        m = re.search(padrao, texto)
        if m:
            caminho = tuple(nome.split("/"))
            tokens[caminho] = Token(caminho, "dimension", m.group(1) + "px", especie="constante",
                                    lugares=[(rel, m.start(1), m.end(1))],
                                    descricao=f"{descricao} · folha_da_casa.py")


def _familias_da_casa(raiz: Path, tokens: dict[tuple[str, ...], Token]) -> None:
    texto = _ler(raiz / TOPO) if (raiz / TOPO).is_file() else ""
    nomes = list(dict.fromkeys(_FAMILIA.findall(texto)))
    for papel, nome in zip(("corpo", "dado"), nomes, strict=False):
        caminho = ("tipo", "família", papel)
        tokens[caminho] = Token(caminho, "fontFamily", f"'{nome}'", especie="família", volta=A_MAO,
                                descricao=f"A fonte do {papel} · @font-face de topo.html e "
                                          "assets/fontes; a troca vem com o arquivo da fonte")


def _dentro(pos: int, faixas: list[tuple[int, int]]) -> bool:
    return any(a <= pos < b for a, b in faixas)


def _escalas(textos: dict[str, str], tokens: dict[tuple[str, ...], Token],
             reservado: dict[str, list[tuple[int, int]]],
             desenhos: dict[str, list[tuple[int, int]]]) -> dict[str, list[tuple[int, int]]]:
    juntas: dict[tuple[str, ...], tuple[str, str, list[tuple[str, int, int]]]] = {}
    sombras: dict[str, list[tuple[int, int]]] = defaultdict(list)

    def guardar(caminho: tuple[str, ...], tipo: str, css: str, rel: str, a: int, b: int) -> None:
        _t, _c, lugares = juntas.setdefault(caminho, (tipo, css, []))
        lugares.append((rel, a, b))

    for rel, texto in textos.items():
        for m in _PROPRIEDADE.finditer(texto):
            prop, a0 = m.group(1), m.start(2)
            valor = m.group(2)
            if _dentro(a0, reservado[rel]) or _dentro(a0, desenhos[rel]):
                continue
            if prop == "box-shadow":
                a, b = _aparado(texto, a0, m.end(2))
                forma = _sombra(texto[a:b])
                if forma:
                    chave = re.sub(r"[^0-9a-z]+", "-", _css_da_sombra(forma).lower()).strip("-")
                    guardar(("sombra", chave), "shadow", texto[a:b], rel, a, b)
                    sombras[rel].append((a, b))
                continue
            if prop == "font-weight":
                p = _PESO.match(valor)
                if p:
                    guardar(("tipo", "peso", p.group(1)), "fontWeight", p.group(1), rel,
                            a0 + p.start(1), a0 + p.end(1))
                continue
            if prop.startswith(("transition", "animation")):
                for d in _SEGUNDOS.finditer(valor):
                    ms = float(d.group(1)) * (1 if d.group(2) == "ms" else 1000)
                    guardar(("duração", f"{_num(ms)}ms"), "duration", d.group(0), rel,
                            a0 + d.start(), a0 + d.end())
                continue
            grupo = next(g for props, g, _t in _ESCALAS if prop in props)
            for d in _PX.finditer(valor):
                if float(d.group(1)) == 0 or _dentro(a0 + d.start(), reservado[rel]):
                    continue
                guardar((*grupo.split("/"), _folha(d.group(1))), "dimension", d.group(0), rel,
                        a0 + d.start(), a0 + d.end())
    for caminho, (tipo, css, lugares) in juntas.items():
        if caminho in tokens:
            caminho = (*caminho[:-1], caminho[-1] + "-literal")
        tokens[caminho] = Token(caminho, tipo, css, especie="escala", lugares=lugares,
                                descricao=f"literal em {len(lugares)} lugares: {_lugares_curtos(lugares)}")
    return sombras


def _soltas(textos: dict[str, str], tokens: dict[tuple[str, ...], Token],
            reservado: dict[str, list[tuple[int, int]]], sombras: dict[str, list[tuple[int, int]]],
            desenhos: dict[str, list[tuple[int, int]]],
            literais: list[tuple[str, int, str]]) -> dict[tuple[str, ...], list[str]]:
    por_cor: dict[object, tuple[str, ...]] = {}
    for t in tokens.values():
        da_paleta = t.especie == "dicionário" or any(r == str(TOPO) for r, _a, _b in t.lugares)
        if da_paleta and t.tipo == "color" and cor(t.escuro) is not None:
            por_cor.setdefault(cor(t.escuro), t.caminho)
    juntas: dict[tuple[int, int, int, float], list[tuple[str, int, int, str]]] = defaultdict(list)
    repetidas: dict[tuple[str, ...], list[str]] = defaultdict(list)
    for rel, texto in textos.items():
        for m in _COR_SOLTA.finditer(texto):
            if _dentro(m.start(), reservado[rel]) or _dentro(m.start(), sombras[rel]):
                continue
            c = cor(m.group(0))
            if c is None or _dentro(m.start(), desenhos[rel]):
                continue
            if c in por_cor:
                repetidas[por_cor[c]].append(Path(rel).name)
                literais.append((rel, texto.count("\n", 0, m.start()) + 1,
                                 tokens[por_cor[c]].css or "/".join(por_cor[c])))
                continue
            if texto[m.start() - 1:m.start()] not in ("'", '"', ">"):
                juntas[c].append((rel, m.start(), m.end(), m.group(0)))
    for c, lugares in juntas.items():
        nome = "{:02x}{:02x}{:02x}".format(*c[:3]) + ("" if c[3] >= 0.999 else f"{round(c[3] * 255):02x}")
        caminho = ("cor", "solta", nome)
        tokens[caminho] = Token(caminho, "color", lugares[0][3], especie="solta",
                                lugares=[(r, a, b) for r, a, b, _v in lugares],
                                descricao=f"cor literal, sem token · {len(lugares)} lugares: "
                                          f"{_lugares_curtos([(r, a, b) for r, a, b, _v in lugares])}")
    return repetidas


def _o_claro(tokens: dict[tuple[str, ...], Token], texto: str, achados: list[str]) -> None:
    por_css = {t.css: t for t in tokens.values() if t.css and t.especie in ("declaração", "dicionário")}
    raiz = re.search(r":root\s*\{([^{}]*)\}", texto)
    if raiz is None:
        return
    for m in _DECLARACAO.finditer(raiz.group(1)):
        a, b = _aparado(texto, raiz.start(1) + m.start(2), raiz.start(1) + m.end(2))
        token = por_css.get(m.group(1))
        if token is None:
            achados.append(f"o tema claro troca {m.group(1)}, que o escuro não declara")
            continue
        token.claro = texto[a:b]
        token.lugar_claro = (a, b)


def _valor_no_modo(cat: Catalogo, token: Token, modo: str, visto: frozenset[str] = frozenset()) -> Any:
    css = token.claro if modo == "claro" and token.claro is not None else token.escuro
    forma = forma_do_css(token.tipo, css)
    if isinstance(forma, tuple) and forma[:1] == ("apelido",) and forma[1] not in visto:
        alvo = _por_css(cat).get(forma[1])
        return _valor_no_modo(cat, alvo, modo, visto | {forma[1]}) if alvo else None
    return forma


def _por_css(cat: Catalogo) -> dict[str, Token]:
    return {t.css: t for t in cat.tokens.values() if t.css and t.especie != "escala"}


def _valor_exportado(cat: Catalogo, token: Token, modo: str, figma: bool) -> Any:
    css = token.claro if modo == "claro" and token.claro is not None else token.escuro
    forma = forma_do_css(token.tipo, css)
    if isinstance(forma, tuple) and forma[:1] == ("apelido",):
        alvo = _por_css(cat).get(forma[1])
        if alvo is not None:
            return "{" + ".".join(alvo.caminho) + "}"
        forma = _valor_no_modo(cat, token, modo)
    tipo = token.tipo
    if tipo == "color":
        return _dtcg_da_cor(forma)
    if tipo == "dimension":
        d = _dimensao(css) or (forma, "px")
        return {"value": forma, "unit": "px"} if figma or d[1] == "px" else {"value": d[0], "unit": "rem"}
    if tipo == "duration":
        e = _duracao(css)
        return {"value": forma, "unit": "s"} if figma or not e or e[1] == "s" else {
            "value": e[0], "unit": "ms"}
    if tipo == "fontFamily":
        if len(forma) == 1:
            return forma[0]
        return css.strip() if figma else list(forma)
    if tipo == "fontWeight":
        return forma
    if tipo == "shadow":
        return _css_da_sombra(forma) if figma else _dtcg_da_sombra(forma)
    if tipo == "cubicBezier":
        return css.strip() if figma else list(forma)
    return css.strip()


def _tipo_exportado(token: Token, figma: bool) -> str:
    if not figma:
        return token.tipo
    if token.tipo == "fontFamily" and len(forma_do_css("fontFamily", token.escuro)) > 1:
        return "string"
    return TIPO_NO_FIGMA[token.tipo]


def _arvore(cat: Catalogo, modo: str, figma: bool) -> dict[str, Any]:
    arvore: dict[str, Any] = {}
    for caminho in sorted(cat.tokens):
        token = cat.tokens[caminho]
        no = arvore
        for parte in caminho[:-1]:
            no = no.setdefault(parte, {})
        folha: dict[str, Any] = {"$type": _tipo_exportado(token, figma),
                                 "$value": _valor_exportado(cat, token, modo, figma),
                                 "$description": token.descricao}
        if not figma:
            folha["$extensions"] = {"com.hefesto": {
                "css": token.css, "volta": token.volta, "especie": token.especie,
                "lugares": len(token.lugares), "claro": "próprio" if token.claro is not None
                else "segue o escuro"}}
        no[caminho[-1]] = folha
    return arvore


def _escrever_json(caminho: Path, dado: Any) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(dado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def exportar(raiz: Path, destino: Path) -> list[dict[str, str]]:
    cat = catalogo(Path(raiz))
    pasta = Path(destino) / PASTA
    origem_do_claro = f"{MOD_DO_TEMA}/{FOLHA_DO_CLARO}"
    for modo in MODOS:
        _escrever_json(pasta / f"{modo}.tokens.json", _arvore(cat, modo, figma=True))
    _escrever_json(pasta / COMPLETO, {
        "$description": "As variáveis de desenho do Hefesto nos modos escuro (o padrão) e claro, "
                        "no formato W3C DTCG. Os grupos de topo são os modos.",
        **{modo: _arvore(cat, modo, figma=False) for modo in MODOS}})
    nativo = (f"Nativo: no painel Variables, crie uma coleção e arraste escuro.tokens.json e "
              f"claro.tokens.json juntos; cada arquivo vira um modo ({URL_DO_FIGMA}). A volta: "
              f"botão direito no modo, Export mode, com o mesmo nome de arquivo")
    return [
        {"caminho": f"{PASTA}/escuro.tokens.json", "tipo": "variáveis do modo escuro (DTCG)",
         "origem": str(TOPO), "figma": nativo},
        {"caminho": f"{PASTA}/claro.tokens.json", "tipo": "variáveis do modo claro (DTCG)",
         "origem": origem_do_claro if cat.claro else str(TOPO), "figma": nativo},
        {"caminho": f"{PASTA}/{COMPLETO}", "tipo": "variáveis completas, dois modos (DTCG)",
         "origem": f"{TOPO} e {origem_do_claro}",
         "figma": (f"Plugin Tokens Studio com o formato W3C DTCG ligado nas configurações "
                   f"({URL_DO_TOKENS_STUDIO}); traz também sombra e curva, que as variáveis "
                   f"nativas do Figma não aceitam")},
    ]


def _folhas_importadas(dado: Any) -> dict[tuple[str, ...], Any]:
    saida: dict[tuple[str, ...], Any] = {}

    def andar(no: Any, caminho: tuple[str, ...]) -> None:
        if not isinstance(no, dict):
            return
        if "$value" in no:
            saida[caminho] = no["$value"]
            return
        for chave, filho in no.items():
            if not chave.startswith("$"):
                andar(filho, (*caminho, *[p for p in chave.split("/") if p]))
    andar(dado, ())
    return saida


def _achar(folhas: dict[tuple[str, ...], Any], caminho: tuple[str, ...]) -> tuple[bool, Any]:
    if caminho in folhas:
        return True, folhas[caminho]
    sufixos = [v for k, v in folhas.items() if k[-len(caminho):] == caminho]
    return (True, sufixos[0]) if len(sufixos) == 1 else (False, None)


def _modos_do_pacote(pacote: Path) -> dict[str, list[tuple[str, dict[tuple[str, ...], Any]]]]:
    pasta = Path(pacote) / PASTA
    modos: dict[str, list[tuple[str, dict[tuple[str, ...], Any]]]] = {m: [] for m in MODOS}
    if not pasta.is_dir():
        return modos
    for arquivo in sorted(pasta.glob("*.json")):
        try:
            dado = json.loads(arquivo.read_text(encoding="utf-8"))
        except (OSError, ValueError) as erro:
            raise VoltaRecusadaError(f"{arquivo.name} não é um JSON legível: {erro}") from erro
        nome = arquivo.name.lower()
        if isinstance(dado, dict) and all(m in dado for m in MODOS):
            for m in MODOS:
                modos[m].append((arquivo.name, _folhas_importadas(dado[m])))
        elif "escuro" in nome or "dark" in nome:
            modos["escuro"].append((arquivo.name, _folhas_importadas(dado)))
        elif "claro" in nome or "light" in nome:
            modos["claro"].append((arquivo.name, _folhas_importadas(dado)))
    return modos


def _por_caminho(cat: Catalogo, caminho: tuple[str, ...]) -> Token | None:
    if caminho in cat.tokens:
        return cat.tokens[caminho]
    por_fora = [k for k in cat.tokens if caminho[-len(k):] == k]
    if por_fora:
        return cat.tokens[max(por_fora, key=len)]
    achados = [t for k, t in cat.tokens.items() if k[-len(caminho):] == caminho]
    return achados[0] if len(achados) == 1 else None


def _nova_forma(cat: Catalogo, token: Token, modo: str, valor: Any) -> Any:
    forma = forma_importada(token.tipo, valor)
    if isinstance(forma, tuple) and forma[:1] == ("caminho",):
        alvo = _por_caminho(cat, forma[1])
        if alvo is None:
            raise VoltaRecusadaError(f"{'/'.join(token.caminho)} aponta para {valor}, que não existe")
        return ("apelido", alvo.css) if alvo.css else _valor_no_modo(cat, alvo, modo)
    return forma


def _mudou(cat: Catalogo, token: Token, modo: str, nova: Any) -> bool:
    css = token.claro if modo == "claro" and token.claro is not None else token.escuro
    atual = forma_do_css(token.tipo, css)
    if nova == atual:
        return False
    if isinstance(nova, tuple) and nova[:1] == ("apelido",):
        return True
    return bool(nova != _valor_no_modo(cat, token, modo))


def _css_novo(cat: Catalogo, token: Token, modo: str, nova: Any, novas: dict[Any, Any],
              apelido_vale: bool) -> str:
    original = token.claro if modo == "claro" and token.claro is not None else token.escuro
    if isinstance(nova, tuple) and nova[:1] == ("apelido",):
        if apelido_vale:
            return f"var({nova[1]})"
        alvo = _por_css(cat)[nova[1]]
        resolvida = novas.get((alvo.caminho, modo), _valor_no_modo(cat, alvo, modo))
        return _css_novo(cat, alvo, modo, resolvida, novas, apelido_vale)
    return css_da_forma(token.tipo, nova, original)


def _regua(cat: Catalogo, raiz: Path, novas_do_topo: str, novo_claro: str | None) -> list[str]:
    try:
        from hefesto_dualsense4unix.mods import tema as regua
    except ImportError:
        sys.path.insert(0, str(Path(raiz) / "src"))
        from hefesto_dualsense4unix.mods import tema as regua
    casa = regua.tokens_do_root(novas_do_topo)
    apelidos = regua.apelidos_do_root(novas_do_topo)
    recusas = []
    folhas = [("escuro", regua.folha_de_tokens({k: v for k, v in casa.items()
                                                if regua.token_permitido(k)}))]
    if novo_claro is not None:
        folhas.append(("claro", novo_claro))
    for modo, folha in folhas:
        try:
            regua.validar(folha, casa=casa, apelidos=apelidos)
        except regua.TemaRecusadoError as erro:
            recusas.append(f"recusado · {modo} · {erro.frase}")
    return recusas


def _aplicar_trechos(texto: str, trechos: list[tuple[int, int, str]]) -> str:
    anterior = None
    for a, b, novo in sorted(set(trechos), reverse=True):
        if anterior is not None and b > anterior:
            raise VoltaRecusadaError("duas variáveis disputam o mesmo trecho do código")
        texto = texto[:a] + novo + texto[b:]
        anterior = a
    return texto


def importar(raiz: Path, pacote: Path, aplicar: bool) -> list[str]:
    raiz = Path(raiz)
    cat = catalogo(raiz)
    modos = _modos_do_pacote(Path(pacote))
    linhas: list[str] = []
    novas: dict[tuple[tuple[str, ...], str], Any] = {}
    for modo in MODOS:
        caminhos_vistos: set[tuple[str, ...]] = set()
        for nome, folhas in modos[modo]:
            for caminho in folhas:
                if _por_caminho(cat, caminho) is None and caminho not in caminhos_vistos:
                    caminhos_vistos.add(caminho)
                    linhas.append(f"a mão · {modo} · {'/'.join(caminho)} é variável nova em {nome}: "
                                  "o código não a conhece")
        for caminho, token in sorted(cat.tokens.items()):
            propostas = {}
            for nome, folhas in modos[modo]:
                tem, valor = _achar(folhas, caminho)
                if not tem:
                    continue
                forma = _nova_forma(cat, token, modo, valor)
                if forma is None:
                    raise VoltaRecusadaError(f"{nome}: {'/'.join(caminho)} tem o valor ilegível {valor!r}")
                if _mudou(cat, token, modo, forma):
                    propostas[nome] = forma
            if len({repr(f) for f in propostas.values()}) > 1:
                raise VoltaRecusadaError(f"{'/'.join(caminho)} no modo {modo} muda diferente em "
                                         + " e ".join(sorted(propostas)))
            if propostas:
                novas[(caminho, modo)] = next(iter(propostas.values()))
    por_arquivo: dict[str, list[tuple[int, int, str]]] = defaultdict(list)
    trechos_do_claro: list[tuple[int, int, str]] = []
    anexos_do_claro: list[str] = []
    for (caminho, modo), nova in sorted(novas.items(), key=lambda kv: (kv[0][1] != "escuro", kv[0][0])):
        token = cat.tokens[caminho]
        nome = "/".join(caminho)
        if modo == "escuro":
            if token.volta == A_MAO or not token.lugares:
                linhas.append(f"a mão · escuro · {nome} · {token.escuro} → "
                              f"{_css_novo(cat, token, modo, nova, novas, True)}: {token.descricao}")
                continue
            apelido_vale = token.especie == "declaração"
            novo = _css_novo(cat, token, modo, nova, novas, apelido_vale)
            for rel, a, b in token.lugares:
                por_arquivo[rel].append((a, b, novo))
            linhas.append(f"escuro · {nome} · {token.css or 'literal'} {token.escuro} → {novo} "
                          f"({len(token.lugares)} lugares)")
            for onde in sorted(set(cat.repetidas.get(caminho, []))):
                linhas.append(f"a mão · escuro · {nome} · {onde} repete {token.escuro} como literal")
            continue
        novo = _css_novo(cat, token, modo, nova, novas, False)
        if cat.claro is None or _claro_instalado(cat.claro):
            linhas.append(f"a mão · claro · {nome} → {novo}: o tema claro mora em "
                          f"{MOD_DO_TEMA}/{FOLHA_DO_CLARO}; aponte {VAR_DO_CLARO} para o checkout")
        elif token.lugar_claro is not None:
            trechos_do_claro.append((*token.lugar_claro, novo))
            linhas.append(f"claro · {nome} · {token.css} {token.claro} → {novo} ({FOLHA_DO_CLARO})")
        elif token.especie in ("declaração", "dicionário") and token.css and _o_tema_troca(raiz, token.css):
            anexos_do_claro.append(f"{token.css}:{novo}")
            linhas.append(f"claro · {nome} · {token.css} passa a valer {novo} no claro ({FOLHA_DO_CLARO})")
        else:
            linhas.append(f"a mão · claro · {nome} → {novo}: o tema claro só troca as cores da "
                          "interface; esta variável é a mesma nos dois modos")
    novo_claro = None
    if cat.claro is not None and (trechos_do_claro or anexos_do_claro):
        novo_claro = _aplicar_trechos(cat.texto_do_claro, trechos_do_claro)
        if anexos_do_claro:
            fecha = novo_claro.rindex("}")
            corpo = novo_claro[:fecha].rstrip()
            junta = "" if corpo.endswith((";", "{")) else ";"
            novo_claro = (corpo + junta + "".join(f"\n  {d};" for d in anexos_do_claro)[:-1]
                          + "\n" + novo_claro[fecha:])
    novos = {rel: _aplicar_trechos(_ler(raiz / rel), t) for rel, t in por_arquivo.items()}
    if novos or novo_claro is not None:
        topo = novos.get(str(TOPO), _ler(raiz / TOPO))
        recusas = _regua(cat, raiz, topo, novo_claro)
        if recusas:
            return linhas + recusas
    if aplicar:
        for rel, texto in novos.items():
            (raiz / rel).write_bytes(texto.encode("utf-8"))
        if novo_claro is not None and cat.claro is not None:
            cat.claro.write_bytes(novo_claro.encode("utf-8"))
    return linhas


def _o_tema_troca(raiz: Path, css: str) -> bool:
    try:
        from hefesto_dualsense4unix.mods import tema as regua
    except ImportError:
        sys.path.insert(0, str(Path(raiz) / "src"))
        from hefesto_dualsense4unix.mods import tema as regua
    return bool(regua.token_permitido(css)) and css not in regua.PLASTICOS


def main(argv: list[str]) -> int:
    raiz = Path(__file__).resolve().parent.parent
    if len(argv) >= 2 and argv[0] == "exportar":
        for item in exportar(raiz, Path(argv[1])):
            print(item["caminho"])
        return 0
    if len(argv) >= 2 and argv[0] == "importar":
        try:
            linhas = importar(raiz, Path(argv[1]), "--aplicar" in argv)
        except VoltaRecusadaError as erro:
            print(f"recusado · {erro}", file=sys.stderr)
            return 1
        print("\n".join(linhas) or "nada mudou")
        return 0
    if argv[:1] == ["achados"]:
        print("\n".join(catalogo(raiz).achados))
        return 0
    print("uso: design_tokens.py exportar <pasta> | importar <pacote> [--aplicar] | achados",
          file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
