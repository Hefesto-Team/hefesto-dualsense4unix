#!/usr/bin/env python3
from __future__ import annotations

import ast
import copy
import hashlib
import io
import json
import math
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

from lxml import etree
from PIL import Image, ImageChops

SVG = "http://www.w3.org/2000/svg"
BX = "https://boxy-svg.com"
XML_ESPACO = "{http://www.w3.org/XML/1998/namespace}space"

LOGO = "src/hefesto_dualsense4unix/interface/assets/hefesto-logo.svg"
SIMBOLICO = "assets/simbolico/hefesto-dualsense4unix-symbolic.svg"
ICONE = "assets/appimage/Hefesto-Dualsense4Unix.png"
GLIFOS = "assets/glyphs"
CONTROLES = "assets/control-svg"
MODOS = "src/hefesto_dualsense4unix/core/modos.py"
CONEXOES = "src/hefesto_dualsense4unix/interface/aba08.py"
PAPEL_DE_CADA_TABELA = {"_ARTE_DO_ACIONADOR": "arte do acionador, na Conexões",
                        "ARTE_DOS_EXTERNOS": "ícone do aparelho de fora, na lista da Conexões"}
LEIA_DOS_CONTROLES = "marca/controles/LEIA.md"
TEXTO_DOS_CONTROLES = """# Os desenhos dos controles

Cada desenho tem o seu papel nas telas. Dois nomes parecidos são dois papéis, não uma cópia: mude cada um no seu
arquivo, sem trocar um pelo outro.

| arquivo | papel |
| --- | --- |
"""
DS_LIMPO = "src/hefesto_dualsense4unix/interface/ds_limpo.svg"
TINTA = "src/hefesto_dualsense4unix/interface/centro-da-tinta.json"
POSICAO = "src/hefesto_dualsense4unix/interface/posicao-dos-glifos.json"
FONTES = ("assets/fontes", "src/hefesto_dualsense4unix/interface/assets/fontes")
TAMANHOS = (16, 22, 24, 32, 48, 64, 96, 128, 192, 256, 512)
EXT_FONTE = (".ttf", ".otf", ".woff", ".woff2")

APRESENTACAO = frozenset(["alignment-baseline", "baseline-shift", "clip", "clip-path", "clip-rule", "color", "color-interpolation", "color-interpolation-filters", "color-rendering", "cursor", "direction", "display", "dominant-baseline", "fill", "fill-opacity", "fill-rule", "filter", "flood-color", "flood-opacity", "font-family", "font-size", "font-size-adjust", "font-stretch", "font-style", "font-variant", "font-weight", "image-rendering", "letter-spacing", "lighting-color", "marker-end", "marker-mid", "marker-start", "mask", "opacity", "overflow", "paint-order", "pointer-events", "shape-rendering", "stop-color", "stop-opacity", "stroke", "stroke-dasharray", "stroke-dashoffset", "stroke-linecap", "stroke-linejoin", "stroke-miterlimit", "stroke-opacity", "stroke-width", "text-anchor", "text-decoration", "text-rendering", "unicode-bidi", "vector-effect", "visibility", "word-spacing", "writing-mode"])
HERDADOS = ("font-family", "font-size", "font-weight", "font-style", "font-stretch", "font-variant",
            "letter-spacing", "word-spacing", "text-anchor", "dominant-baseline", "writing-mode", "direction")
CORES = {"fill": "fill-opacity", "stroke": "stroke-opacity", "stop-color": "stop-opacity",
         "flood-color": "flood-opacity", "lighting-color": None, "color": None}
PINTURA = ("fill", "stroke", "stroke-width", "stroke-linejoin", "stroke-linecap")
FORMAS = frozenset({"path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text", "use", "image"})
SEM_DESENHO = frozenset({"title", "desc", "defs", "style", "metadata"})

FIGMA_SVG = "Arraste o .svg para o Figma (ou Arquivo > Importar): abre como vetor editável."
FIGMA_PNG = "Arraste o .png para o Figma como referência; muda-se pelo SVG, não por aqui."
FIGMA_FONTE = "Instale a fonte no sistema antes de abrir o Figma (o Figma lê as fontes locais)."
FIGMA_TEXTO = "Leia ao lado; não se abre no Figma."
FIGMA_GLIFO = FIGMA_SVG + " Mantenha a prancheta 32×32: o código centra o glifo por ela."
FIGMA_LOGO = (FIGMA_SVG + " Os contornos e a sombra interna são filtros que o Figma não edita; "
              "redesenhe-os como traço ou efeito.")
FIGMA_GANCHOS = (FIGMA_SVG + " Mantenha o nome das camadas e o tamanho da prancheta: o código acha as peças "
                 "pelo nome (id) e pelas coordenadas.")


def _local(el) -> str:
    return etree.QName(el).localname if isinstance(el.tag, str) else ""


def _ler(texto: str | bytes):
    dado = texto.encode("utf-8") if isinstance(texto, str) else texto
    return etree.fromstring(dado, etree.XMLParser(remove_comments=True, huge_tree=True))


def _escrever(raiz) -> str:
    etree.cleanup_namespaces(raiz)
    corpo = etree.tostring(raiz, encoding="unicode")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + corpo + "\n"


def _declaracoes(texto: str) -> list[tuple[str, str, bool]]:
    saida = []
    for parte in re.split(r";(?![^(]*\))", texto or ""):
        if ":" not in parte:
            continue
        nome, valor = parte.split(":", 1)
        valor = valor.strip()
        importante = bool(re.search(r"!\s*important\s*$", valor))
        valor = re.sub(r"\s*!\s*important\s*$", "", valor)
        if nome.strip() and valor:
            saida.append((nome.strip().lower(), valor, importante))
    return saida


def _passo(ch: str, abre: str, fecha: str) -> int:
    return 1 if ch in abre else (-1 if ch in fecha else 0)


def _dividir(texto: str, separador: str) -> list[str]:
    partes, atual, fundo = [], "", 0
    for ch in texto:
        fundo += _passo(ch, "([", ")]")
        if ch == separador and fundo == 0:
            partes.append(atual)
            atual = ""
        else:
            atual += ch
    return [p.strip() for p in [*partes, atual] if p.strip()]


def _lista(texto: str) -> list:
    return [_complexo(p) for p in _dividir(texto, ",")]


def _complexo(texto: str) -> list:
    cadeia, atual, combinador, fundo = [], "", " ", 0
    for ch in texto.strip() + " ":
        fundo += _passo(ch, "([", ")]")
        if fundo == 0 and (ch.isspace() or ch == ">"):
            if atual:
                cadeia.append((combinador, _composto(atual)))
                atual, combinador = "", " "
            if ch == ">":
                combinador = ">"
            continue
        atual += ch
    return cadeia


def _fecha(texto: str, inicio: int) -> int:
    fundo = 0
    for i in range(inicio, len(texto)):
        fundo += _passo(texto[i], "(", ")")
        if fundo == 0:
            return i
    return len(texto) - 1


def _composto(texto: str) -> list:
    testes, i = [], 0
    while i < len(texto):
        ch = texto[i]
        if ch == "*":
            i += 1
        elif ch.isalpha():
            nome = re.match(r"[\w-]+", texto[i:]).group(0)
            testes.append(("tag", nome))
            i += len(nome)
        elif ch in ".#":
            nome = re.match(r"[\w-]+", texto[i + 1:]).group(0)
            testes.append(("class" if ch == "." else "id", nome))
            i += 1 + len(nome)
        elif ch == "[":
            fim = texto.index("]", i)
            m = re.fullmatch(r'\s*([\w:-]+)\s*(?:([~|^$*]?=)\s*["\']?(.*?)["\']?)?\s*', texto[i + 1:fim])
            testes.append(("attr", m.group(1), m.group(2), m.group(3)))
            i = fim + 1
        elif ch == ":":
            nome = re.match(r":{1,2}([\w-]+)", texto[i:])
            i += len(nome.group(0))
            argumento = ""
            if i < len(texto) and texto[i] == "(":
                fim = _fecha(texto, i)
                argumento, i = texto[i + 1:fim], fim + 1
            if nome.group(1) in ("is", "where", "matches"):
                testes.append(("is", _lista(argumento), nome.group(1) == "where"))
            elif nome.group(1) == "not":
                testes.append(("not", _lista(argumento)))
            else:
                testes.append(("nunca",))
        else:
            i += 1
    return testes


def _casa_teste(el, teste) -> bool:
    tipo = teste[0]
    if tipo == "tag":
        return _local(el) == teste[1]
    if tipo == "class":
        return teste[1] in (el.get("class") or "").split()
    if tipo == "id":
        return el.get("id") == teste[1]
    if tipo == "attr":
        _, nome, op, alvo = teste
        valor = el.get(nome)
        if valor is None:
            return False
        return {None: True, "=": valor == alvo, "$=": valor.endswith(alvo or "\0"),
                "^=": valor.startswith(alvo or "\0"), "*=": bool(alvo) and alvo in valor,
                "~=": alvo in valor.split(), "|=": valor == alvo or valor.startswith(f"{alvo}-")}[op]
    if tipo == "is":
        return any(_casa(el, c) for c in teste[1])
    if tipo == "not":
        return not any(_casa(el, c) for c in teste[1])
    return False


def _casa(el, cadeia) -> bool:
    if not isinstance(el.tag, str) or not cadeia:
        return False
    combinador, testes = cadeia[-1]
    if not all(_casa_teste(el, t) for t in testes):
        return False
    if len(cadeia) == 1:
        return True
    pai = el.getparent()
    if combinador == ">":
        return pai is not None and _casa(pai, cadeia[:-1])
    while pai is not None:
        if _casa(pai, cadeia[:-1]):
            return True
        pai = pai.getparent()
    return False


def _peso(cadeia) -> tuple[int, int, int]:
    a = b = c = 0
    for _, testes in cadeia:
        for teste in testes:
            if teste[0] == "id":
                a += 1
            elif teste[0] in ("class", "attr", "nunca"):
                b += 1
            elif teste[0] == "tag":
                c += 1
            elif teste[0] == "not" or (teste[0] == "is" and not teste[2]):
                x, y, z = max((_peso(s) for s in teste[1]), default=(0, 0, 0))
                a, b, c = a + x, b + y, c + z
    return a, b, c


def _regras(raiz) -> list:
    regras = []
    for estilo in raiz.iter(f"{{{SVG}}}style"):
        css = re.sub(r"/\*.*?\*/", "", estilo.text or "", flags=re.S)
        for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
            seletor = m.group(1).strip()
            if seletor.startswith("@"):
                continue
            decl = _declaracoes(m.group(2))
            for cadeia in _lista(seletor):
                regras.append((cadeia, _peso(cadeia), len(regras), decl))
    return regras


def _cascata(raiz) -> dict:
    regras = _regras(raiz)
    saida = {}
    for el in raiz.iter():
        if not isinstance(el.tag, str) or _local(el) == "style":
            continue
        vence: dict[str, tuple] = {}
        for cadeia, peso, ordem, decl in regras:
            if _casa(el, cadeia):
                for nome, valor, importante in decl:
                    grau = (3 if importante else 1, peso, ordem)
                    if nome not in vence or grau >= vence[nome][0]:
                        vence[nome] = (grau, valor)
        for nome, valor, importante in _declaracoes(el.get("style", "")):
            grau = (4 if importante else 2, (0, 0, 0), 0)
            if nome not in vence or grau >= vence[nome][0]:
                vence[nome] = (grau, valor)
        if vence:
            saida[el] = {nome: valor for nome, (_, valor) in vence.items()}
    return saida


def _var(valor: str, el, proprias: dict) -> str | None:
    for _ in range(32):
        i = valor.find("var(")
        if i < 0:
            return valor
        fim = _fecha(valor, i + 3)
        partes = _dividir(valor[i + 4:fim], ",")
        nome, reserva = partes[0], (", ".join(partes[1:]) if len(partes) > 1 else None)
        achado = None
        no = el
        while no is not None and achado is None:
            achado = proprias.get(no, {}).get(nome)
            no = no.getparent()
        troca = achado if achado is not None else reserva
        if troca is None:
            return None
        valor = valor[:i] + troca.strip() + valor[fim + 1:]
    return None


def _hex(r: float, g: float, b: float) -> str:
    texto = "".join(f"{max(0, min(255, round(v))):02x}" for v in (r, g, b))
    if all(texto[i] == texto[i + 1] for i in (0, 2, 4)):
        return "#" + texto[0] + texto[2] + texto[4]
    return "#" + texto


def _cor(valor: str) -> tuple[str, float]:
    v = valor.strip()
    if v.lower() == "transparent":
        return "none", 0.0
    m = re.fullmatch(r"#([0-9a-fA-F]{3,8})", v)
    if m:
        h = m.group(1)
        if len(h) in (3, 4):
            h = "".join(c * 2 for c in h)
        if len(h) not in (6, 8):
            return v, 1.0
        alfa = int(h[6:8], 16) / 255 if len(h) == 8 else 1.0
        return _hex(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)), alfa
    m = re.fullmatch(r"rgba?\(\s*([^)]*)\)", v, re.I)
    if m:
        nums = [x for x in re.split(r"[\s,/]+", m.group(1).strip()) if x]
        if len(nums) < 3:
            return v, 1.0

        def canal(x: str) -> float:
            return float(x[:-1]) * 2.55 if x.endswith("%") else float(x)

        alfa = 1.0
        if len(nums) > 3:
            alfa = float(nums[3][:-1]) / 100 if nums[3].endswith("%") else float(nums[3])
        return _hex(*(canal(x) for x in nums[:3])), alfa
    return v, 1.0


def _numero(texto: str) -> str:
    return f"{texto:.6f}".rstrip("0").rstrip(".") if isinstance(texto, float) else texto


def _valor(nome: str, valor: str) -> str:
    valor = re.sub(r'url\(\s*["\']?([^"\')]+)["\']?\s*\)', r"url(\1)", valor.strip())
    m = re.fullmatch(r"(-?[\d.]+(?:e-?\d+)?)px", valor)
    if m and nome not in ("font-size", "letter-spacing", "word-spacing"):
        return m.group(1)
    return valor


def _aplicar_cor(el, nome: str, valor: str) -> None:
    hexa, alfa = _cor(valor)
    if hexa == "none" and nome not in ("fill", "stroke"):
        hexa = "#000"
    el.set(nome, hexa)
    opacidade = CORES.get(nome)
    if opacidade and alfa < 1.0:
        antes = float(el.get(opacidade, "1") or 1)
        el.set(opacidade, _numero(round(antes * alfa, 6)))


def _matriz(texto: str) -> tuple[float, ...]:
    m = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    for nome, args in re.findall(r"(matrix|translate|scale|rotate|skewX|skewY)\s*\(([^)]*)\)", texto or ""):
        n = [float(x) for x in re.split(r"[\s,]+", args.strip()) if x]
        if nome == "matrix":
            t = tuple(n[:6])
        elif nome == "translate":
            t = (1, 0, 0, 1, n[0], n[1] if len(n) > 1 else 0)
        elif nome == "scale":
            t = (n[0], 0, 0, n[1] if len(n) > 1 else n[0], 0, 0)
        elif nome == "rotate":
            a = math.radians(n[0])
            cx, cy = (n[1], n[2]) if len(n) > 2 else (0, 0)
            c, s = math.cos(a), math.sin(a)
            t = (c, s, -s, c, cx - c * cx + s * cy, cy - s * cx - c * cy)
        elif nome == "skewX":
            t = (1, 0, math.tan(math.radians(n[0])), 1, 0, 0)
        else:
            t = (1, math.tan(math.radians(n[0])), 0, 1, 0, 0)
        m = _compor(m, t)
    return m


def _compor(p: tuple, q: tuple) -> tuple[float, ...]:
    a, b, c, d, e, f = p
    A, B, C, D, E, F = q
    return (a * A + c * B, b * A + d * B, a * C + c * D, b * C + d * D, a * E + c * F + e, b * E + d * F + f)


def _rsvg():
    import gi

    gi.require_version("Rsvg", "2.0")
    from gi.repository import Rsvg

    return Rsvg


def _caixa_exata(el) -> tuple[float, float, float, float] | None:
    d = el.get("d") or ""
    if _local(el) != "path" or not re.fullmatch(r"[MCLZ\d\s.,eE+-]+", d):
        return None
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from assar_transforms_svg import bbox_do_path

    x0, y0, x1, y1 = bbox_do_path(d)
    return x0, y0, x1 - x0, y1 - y0


def _caixa_de_preenchimento(el) -> tuple[float, float, float, float]:
    exata = _caixa_exata(el)
    if exata:
        return exata
    herdado = {}
    for pai in reversed(list(el.iterancestors())):
        for nome in HERDADOS:
            if pai.get(nome) is not None:
                herdado[nome] = pai.get(nome)
    clone = copy.deepcopy(el)
    clone.attrib.pop("transform", None)
    for parte in clone.iter():
        for nome in ("filter", "mask", "clip-path"):
            parte.attrib.pop(nome, None)
    clone.set("id", "__caixa__")
    raiz = etree.Element(f"{{{SVG}}}svg", nsmap={None: SVG})
    raiz.set("viewBox", "-50000 -50000 100000 100000")
    raiz.set("width", "100000")
    raiz.set("height", "100000")
    grupo = etree.SubElement(raiz, f"{{{SVG}}}g", {k: v for k, v in herdado.items()})
    grupo.append(clone)
    Rsvg = _rsvg()
    alca = Rsvg.Handle.new_from_data(etree.tostring(raiz))
    janela = Rsvg.Rectangle()
    janela.x, janela.y, janela.width, janela.height = 0, 0, 100000, 100000
    ok, _, logico = alca.get_geometry_for_layer("#__caixa__", janela)
    if not ok:
        raise ValueError(f"sem caixa para <{_local(el)}>")
    return logico.x - 50000, logico.y - 50000, logico.width, logico.height


def _origem(texto: str, caixa: tuple[float, float, float, float]) -> tuple[float, float]:
    palavras = {"left": "0%", "top": "0%", "center": "50%", "right": "100%", "bottom": "100%"}
    partes = [palavras.get(p, p) for p in texto.split()][:2]
    if len(partes) == 1:
        partes.append("50%")
    x, y, w, h = caixa

    def resolve(p: str, base: float, lado: float) -> float:
        if p.endswith("%"):
            return base + float(p[:-1]) / 100 * lado
        return base + float(re.sub(r"px$", "", p))

    return resolve(partes[0], x, w), resolve(partes[1], y, h)


def _assar(raiz, el, origem: str, caixa_tipo: str) -> None:
    transform = el.get("transform")
    if not transform:
        return
    if caixa_tipo == "fill-box":
        caixa = _caixa_de_preenchimento(el)
    else:
        caixa = (0.0, 0.0, *_tamanho_da_vista(raiz))
    ox, oy = _origem(origem, caixa)
    a, b, c, d, e, f = _compor(_compor((1, 0, 0, 1, ox, oy), _matriz(transform)), (1, 0, 0, 1, -ox, -oy))
    el.set("transform", "matrix(" + ", ".join(_numero(float(round(v, 6))) for v in (a, b, c, d, e, f)) + ")")


def _tamanho_da_vista(raiz) -> tuple[float, float]:
    vista = raiz.get("viewBox")
    if vista:
        n = [float(x) for x in re.split(r"[\s,]+", vista.strip())]
        return n[2], n[3]
    return float(re.sub(r"[a-z%]+$", "", raiz.get("width", "300"))), float(re.sub(r"[a-z%]+$", "", raiz.get("height", "150")))


def _sem_boxy(raiz) -> None:
    for el in list(raiz.iter()):
        if isinstance(el.tag, str) and etree.QName(el).namespace == BX:
            el.getparent().remove(el)
            continue
        for nome in [n for n in el.attrib if etree.QName(n).namespace == BX]:
            del el.attrib[nome]


def _sem_cor_corrente(el, cor: str, herdado: dict) -> None:
    if not isinstance(el.tag, str):
        return
    propria = el.get("color")
    if propria and propria.lower() != "currentcolor":
        cor = _cor(propria)[0]
    novo = dict(herdado)
    for nome in ("fill", "stroke", "stop-color", "flood-color", "lighting-color"):
        valor = el.get(nome)
        if valor is not None:
            novo[nome] = valor.strip().lower() == "currentcolor"
            if novo[nome]:
                el.set(nome, cor)
        elif herdado.get(nome) and propria and nome in ("fill", "stroke"):
            el.set(nome, cor)
    for filho in el:
        _sem_cor_corrente(filho, cor, novo)


def limpar(texto: str | bytes, lado: int | None = None) -> str:
    raiz = _ler(texto)
    _sem_boxy(raiz)
    calculado = _cascata(raiz)
    proprias = {el: {n: v for n, v in props.items() if n.startswith("--")} for el, props in calculado.items()}
    for estilo in list(raiz.iter(f"{{{SVG}}}style")):
        estilo.getparent().remove(estilo)
    assar = []
    for el, props in calculado.items():
        resto = []
        for nome, valor in props.items():
            if nome.startswith("--") or nome in ("transform-origin", "transform-box"):
                continue
            valor = _var(valor, el, proprias)
            if valor is None:
                continue
            if nome == "white-space":
                if valor in ("pre", "pre-wrap", "break-spaces"):
                    el.set(XML_ESPACO, "preserve")
                continue
            if nome in APRESENTACAO:
                valor = _valor(nome, valor)
                if nome in CORES and valor.lower() != "currentcolor":
                    _aplicar_cor(el, nome, valor)
                else:
                    el.set(nome, valor)
            else:
                resto.append(f"{nome}: {valor}")
        if resto:
            el.set("style", "; ".join(resto))
        else:
            el.attrib.pop("style", None)
        if "transform-origin" in props:
            assar.append((el, props["transform-origin"], props.get("transform-box", "view-box")))
    for el in raiz.iter():
        if not isinstance(el.tag, str):
            continue
        for nome in [n for n in el.attrib if n in CORES]:
            if el.get(nome).strip().lower().startswith(("rgb", "#", "transparent")):
                _aplicar_cor(el, nome, el.get(nome))
    _sem_cor_corrente(raiz, "#000", {})
    for el, origem, caixa in assar:
        _assar(raiz, el, origem, caixa)
    if not raiz.get("viewBox"):
        w, h = _tamanho_da_vista(raiz)
        raiz.set("viewBox", f"0 0 {_numero(w)} {_numero(h)}")
    if not raiz.get("width") or not raiz.get("height"):
        n = [float(x) for x in re.split(r"[\s,]+", raiz.get("viewBox").strip())]
        escala = lado / max(n[2], n[3]) if lado else 1.0
        raiz.set("width", _numero(round(n[2] * escala, 3)))
        raiz.set("height", _numero(round(n[3] * escala, 3)))
    return _escrever(raiz)


def so_assar(texto: str | bytes) -> str:
    raiz = _ler(texto)
    for el in list(raiz.iter()):
        if not isinstance(el.tag, str):
            continue
        props = {n: v for n, v, _ in _declaracoes(el.get("style", ""))}
        if "transform-origin" not in props:
            continue
        _assar(raiz, el, props["transform-origin"], props.get("transform-box", "view-box"))
        resto = [f"{n}: {v}" for n, v, imp in _declaracoes(el.get("style", ""))
                 if n not in ("transform-origin", "transform-box")]
        if resto:
            el.set("style", "; ".join(resto))
        else:
            el.attrib.pop("style", None)
    return _escrever(raiz)


def _expandir(seletor: str) -> list[str]:
    m = re.search(r":(?:is|where|matches)\(", seletor)
    if not m:
        return [seletor]
    fim = _fecha(seletor, m.end() - 1)
    antes, depois = seletor[:m.start()], seletor[fim + 1:]
    corte = max(antes.rfind(" "), antes.rfind(">")) + 1
    prefixo, composto = antes[:corte], antes[corte:]
    saida = []
    for arg in _dividir(seletor[m.end():fim], ","):
        tag = re.match(r"[a-zA-Z][\w-]*|\*", arg)
        novo = tag.group(0) + composto + arg[tag.end():] if tag and composto else composto + arg
        saida += _expandir(prefixo + novo + depois)
    return saida


def para_o_rsvg(texto: str | bytes) -> str:
    raiz = _ler(texto)
    estilos = list(raiz.iter(f"{{{SVG}}}style"))
    if not estilos:
        return so_assar(texto)
    proprias = {n: v for n, v, _ in _declaracoes(raiz.get("style", "")) if n.startswith("--")}
    for cadeia, _, _, decl in _regras(raiz):
        if _casa(raiz, cadeia):
            proprias.update({n: v for n, v, _ in decl if n.startswith("--")})
    for estilo in estilos:
        css = re.sub(r"/\*.*?\*/", "", estilo.text or "", flags=re.S)
        saida = []
        for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
            seletor = m.group(1).strip()
            if seletor.startswith("@"):
                continue
            corpo = []
            for nome, valor, importante in _declaracoes(m.group(2)):
                valor = None if nome.startswith("--") else _var(valor, raiz, {raiz: proprias})
                if valor is not None:
                    corpo.append(f"{nome}:{valor}{' !important' if importante else ''}")
            if not corpo:
                continue
            for parte in _dividir(seletor, ","):
                for simples in _expandir(parte):
                    saida.append(f"{simples}{{{';'.join(corpo)}}}")
        estilo.text = "\n".join(saida)
    return so_assar(_escrever(raiz))


def desenhar(texto: str | bytes, largura: int = 512, altura: int | None = None) -> Image.Image:
    dado = texto.encode("utf-8") if isinstance(texto, str) else texto
    args = ["rsvg-convert", "-w", str(largura)] + (["-h", str(altura)] if altura else []) + ["-"]
    saida = subprocess.run(args, input=dado, capture_output=True, check=True).stdout
    return Image.open(io.BytesIO(saida)).convert("RGBA")


def diferenca(a: str | bytes, b: str | bytes, largura: int = 512) -> float:
    ia, ib = desenhar(a, largura), desenhar(b, largura)
    if ia.size != ib.size:
        ib = desenhar(b, ia.size[0], ia.size[1])
    if ia.size != ib.size:
        return 1.0
    canais = ImageChops.difference(ia, ib).split()
    pior = canais[0]
    for canal in canais[1:]:
        pior = ImageChops.lighter(pior, canal)
    fora = sum(pior.point(lambda v: 255 if v > 24 else 0).histogram()[255:])
    return fora / (ia.size[0] * ia.size[1])


def mesma_figura(a: str | bytes, b: str | bytes) -> bool:
    return diferenca(para_o_rsvg(a), para_o_rsvg(b)) <= 0.001


def _ganchos(raiz) -> tuple[set, Counter, Counter, list]:
    ids, classes, dados = set(), Counter(), Counter()
    for el in raiz.iter():
        if not isinstance(el.tag, str):
            continue
        if el.get("id"):
            ids.add(el.get("id"))
        if el.get("class"):
            classes[el.get("class")] += 1
        for nome, valor in el.attrib.items():
            if nome.startswith("data-"):
                dados[f"{nome}={valor}"] += 1
    estilos = [e.text or "" for e in raiz.iter(f"{{{SVG}}}style")]
    return ids, classes, dados, estilos


def _estrutural(raiz) -> bool:
    _, classes, dados, estilos = _ganchos(raiz)
    return bool(classes or dados or estilos)


def _copiar_ganchos(de, para) -> None:
    ordem = list(de.attrib.keys())
    for nome, valor in de.attrib.items():
        if nome == "class" or nome.startswith("data-"):
            para.set(nome, valor)
    atual = dict(para.attrib)
    para.attrib.clear()
    for nome in sorted(atual, key=lambda n: (0, ordem.index(n)) if n in ordem else (1, 0)):
        para.set(nome, atual[nome])


def _filhos_de_desenho(el) -> list:
    return [c for c in el if isinstance(c.tag, str) and _local(c) not in SEM_DESENHO and not c.get("id")]


def sem_o_filtro(texto: str | bytes) -> str:
    raiz = _ler(texto)
    for el in list(raiz.iter(f"{{{SVG}}}filter")):
        pai = el.getparent()
        pai.remove(el)
        if _local(pai) == "defs" and not len(pai):
            pai.getparent().remove(pai)
    for el in raiz.iter():
        if isinstance(el.tag, str):
            el.attrib.pop("filter", None)
    return _escrever(raiz)


def _devolver_os_filtros(original: str | bytes, para) -> None:
    de = _ler(limpar(original))
    por_id = {el.get("id"): el for el in de.iter() if isinstance(el.tag, str) and el.get("id")}
    for el in para.iter():
        if not isinstance(el.tag, str) or el.get("id") not in por_id:
            continue
        origem = por_id[el.get("id")]
        pares = [(origem, el)]
        filhos_o, filhos_n = _filhos_de_desenho(origem), _filhos_de_desenho(el)
        if len(filhos_o) == len(filhos_n):
            pares += list(zip(filhos_o, filhos_n, strict=True))
        for a, b in pares:
            if a.get("filter") and not b.get("filter"):
                b.set("filter", a.get("filter"))
    ja = {el.get("id") for el in para.iter(f"{{{SVG}}}filter")}
    faltam = [el for el in de.iter(f"{{{SVG}}}filter") if el.get("id") not in ja]
    if faltam:
        defs = etree.Element(f"{{{SVG}}}defs")
        for el in faltam:
            defs.append(copy.deepcopy(el))
        para.insert(0, defs)


def transplantar(original: str | bytes, devolvido: str | bytes) -> tuple[str, list[str]]:
    o = _ler(original)
    n = _ler(limpar(devolvido))
    _copiar_ganchos(o, n)
    por_id = {el.get("id"): el for el in o.iter() if isinstance(el.tag, str) and el.get("id")}
    for el in list(n.iter()):
        if not isinstance(el.tag, str) or el.get("id") not in por_id:
            continue
        de = por_id[el.get("id")]
        _copiar_ganchos(de, el)
        filhos_o, filhos_n = _filhos_de_desenho(de), _filhos_de_desenho(el)
        if len(filhos_o) == len(filhos_n):
            for a, b in zip(filhos_o, filhos_n, strict=True):
                _copiar_ganchos(a, b)
    _devolver_os_filtros(original, n)
    ja = {e.text or "" for e in n.iter(f"{{{SVG}}}style")}
    for i, estilo in enumerate(o.iter(f"{{{SVG}}}style")):
        if (estilo.text or "") not in ja:
            novo = etree.Element(f"{{{SVG}}}style")
            novo.text = estilo.text
            n.insert(i, novo)
    ids_o, classes_o, dados_o, _ = _ganchos(o)
    ids_n, classes_n, dados_n, _ = _ganchos(n)
    falta = sorted(f"id {i}" for i in ids_o - ids_n)
    falta += sorted(f"class {c}" for c in (classes_o - classes_n))
    falta += sorted(d for d in (dados_o - dados_n))
    return _escrever(n), falta


def subir_a_pintura(texto: str) -> str:
    raiz = _ler(texto)
    formas = [el for el in raiz.iter() if isinstance(el.tag, str) and _local(el) in FORMAS]
    if not formas:
        return texto
    for nome in PINTURA:
        valores = {el.get(nome) for el in formas}
        if len(valores) == 1 and None not in valores:
            raiz.set(nome, valores.pop())
            for el in formas:
                del el.attrib[nome]
    return _escrever(raiz)


def _rel(raiz: Path, caminho: Path) -> str:
    return str(caminho.relative_to(raiz))


def _item(caminho: str, tipo: str, origem: str, figma: str) -> dict:
    return {"caminho": caminho, "tipo": tipo, "origem": origem, "figma": figma}


def _controles(raiz: Path) -> list[tuple[Path, str]]:
    itens = [(p, f"marca/controles/{p.name}") for p in sorted((raiz / CONTROLES).glob("*.svg"))]
    return [*itens, (raiz / DS_LIMPO, "marca/controles/mapa/ds_limpo.svg")]


def papeis_dos_controles(raiz: Path) -> dict[str, list[str]]:
    papeis: dict[str, list[str]] = {}
    for no in ast.parse((raiz / CONEXOES).read_text(encoding="utf-8")).body:
        alvo = getattr(no.targets[0], "id", "") if isinstance(no, ast.Assign) else ""
        if alvo in PAPEL_DE_CADA_TABELA:
            for arquivo in ast.literal_eval(no.value).values():
                papeis.setdefault(arquivo, []).append(PAPEL_DE_CADA_TABELA[alvo])
    for modo in runpy.run_path(str(raiz / MODOS))["MODOS"]:
        papeis.setdefault(modo.silhueta[0], []).append(f"silhueta do modo {modo.rotulo}, na Jogar")
    return papeis


def _leia_dos_controles(raiz: Path) -> str:
    papeis = papeis_dos_controles(raiz)
    nomes = sorted(p.name for p in (raiz / CONTROLES).glob("*.svg"))
    if sem_dono := [nome for nome in nomes if nome not in papeis]:
        raise LookupError(f"desenho de controle que nenhuma tela usa: {', '.join(sem_dono)}")
    linhas = [f"| `{nome}` | {'; '.join(papeis[nome])} |" for nome in nomes]
    linhas.append(f"| `mapa/{Path(DS_LIMPO).name}` | o DualSense das telas, com o nome de cada peça |")
    return TEXTO_DOS_CONTROLES + "\n".join(linhas) + "\n"


def _exportar_svg(raiz: Path, destino: Path, origem: Path, caminho: str, tipo: str, falhas: list[str]) -> dict:
    texto = origem.read_text(encoding="utf-8")
    limpo = limpar(texto, 512)
    if not mesma_figura(texto, limpo):
        falhas.append(f"{_rel(raiz, origem)}: o SVG limpo não desenha igual ao original")
    if tipo == "controle":
        limpo = sem_o_filtro(limpo)
    alvo = destino / caminho
    alvo.parent.mkdir(parents=True, exist_ok=True)
    alvo.write_text(limpo, encoding="utf-8")
    figma = {"glifo": FIGMA_GLIFO, "logo": FIGMA_LOGO}.get(tipo, FIGMA_SVG)
    if tipo == "controle" and _estrutural(_ler(texto)):
        figma = FIGMA_GANCHOS
    return _item(caminho, tipo, _rel(raiz, origem), figma)


def _copiar(raiz: Path, destino: Path, origem: Path, caminho: str, tipo: str, figma: str) -> dict:
    alvo = destino / caminho
    alvo.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(origem, alvo)
    return _item(caminho, tipo, _rel(raiz, origem), figma)


def exportar(raiz: Path, destino: Path) -> list[dict]:
    raiz, destino = Path(raiz).resolve(), Path(destino).resolve()
    itens: list[dict] = []
    falhas: list[str] = []
    logo = raiz / LOGO
    itens.append(_exportar_svg(raiz, destino, logo, "marca/logo/hefesto-logo.svg", "logo", falhas))
    assado = so_assar(logo.read_text(encoding="utf-8"))
    for lado in TAMANHOS:
        caminho = f"marca/logo/png/hefesto-logo-{lado}.png"
        (destino / caminho).parent.mkdir(parents=True, exist_ok=True)
        desenhar(assado, lado, lado).save(destino / caminho)
        itens.append(_item(caminho, "logo-png", LOGO, FIGMA_PNG))
    itens.append(_copiar(raiz, destino, raiz / ICONE, f"marca/icones/{Path(ICONE).name}", "ícone-png", FIGMA_PNG))
    itens.append(_exportar_svg(raiz, destino, raiz / SIMBOLICO, f"marca/icones/{Path(SIMBOLICO).name}",
                               "ícone-simbólico", falhas))
    for glifo in sorted((raiz / GLIFOS).glob("*.svg")):
        itens.append(_exportar_svg(raiz, destino, glifo, f"marca/glifos/{glifo.name}", "glifo", falhas))
    for dado in (TINTA, POSICAO):
        itens.append(_copiar(raiz, destino, raiz / dado, f"marca/glifos/{Path(dado).name}", "dado", FIGMA_TEXTO))
    for origem, caminho in _controles(raiz):
        itens.append(_exportar_svg(raiz, destino, origem, caminho, "controle", falhas))
    (destino / LEIA_DOS_CONTROLES).write_text(_leia_dos_controles(raiz), encoding="utf-8")
    itens.append(_item(LEIA_DOS_CONTROLES, "guia", CONTROLES, FIGMA_TEXTO))
    pasta = raiz / FONTES[0]
    for arquivo in sorted(pasta.iterdir()):
        if arquivo.suffix.lower() in EXT_FONTE:
            itens.append(_copiar(raiz, destino, arquivo, f"marca/fontes/{arquivo.name}", "fonte", FIGMA_FONTE))
        elif arquivo.is_file():
            itens.append(_copiar(raiz, destino, arquivo, f"marca/fontes/{arquivo.name}", "licença", FIGMA_TEXTO))
    if falhas:
        raise RuntimeError("a exportação da marca não confere:\n  " + "\n  ".join(falhas))
    return itens


def _achar_marca(pacote: Path) -> Path | None:
    for candidato in (pacote / "marca", *sorted(p for p in pacote.glob("*/marca") if p.parent.name != "volta")):
        if candidato.is_dir():
            return candidato
    return None


def _centro_da_tinta(texto: str) -> tuple[float, float] | None:
    imagem = desenhar(texto, 256, 256).getchannel("A")
    caixa = imagem.point(lambda a: 255 if a > 0 else 0).getbbox()
    if not caixa:
        return None
    return round((caixa[0] + caixa[2]) / 16, 2), round((caixa[1] + caixa[3]) / 16, 2)


def _ler_devolvido(arquivo: Path, linhas: list[str]) -> str | None:
    try:
        texto = arquivo.read_text(encoding="utf-8")
        desenhar(limpar(texto), 64)
        return texto
    except (etree.XMLSyntaxError, UnicodeDecodeError, ValueError, subprocess.CalledProcessError) as erro:
        motivo = str(erro).splitlines()[0][:120] if str(erro) else type(erro).__name__
        linhas.append(f"marca: revisar: {arquivo.name} não abre como SVG ({motivo}); não aplicado")
        return None


def _gravar(alvo: Path, texto: str, aplicar: bool) -> None:
    if aplicar:
        alvo.write_text(texto, encoding="utf-8")


def _importar_glifos(raiz: Path, marca: Path, aplicar: bool, linhas: list[str]) -> None:
    tinta_arq = raiz / TINTA
    tinta = json.loads(tinta_arq.read_text(encoding="utf-8"))
    mudou_tinta = False
    for devolvido in sorted((marca / "glifos").glob("*.svg")):
        alvo = raiz / GLIFOS / devolvido.name
        novo = _ler_devolvido(devolvido, linhas)
        if novo is None:
            continue
        if not alvo.is_file():
            linhas.append(f"marca: revisar: o glifo novo {devolvido.name} não tem lugar no código; não aplicado")
            continue
        antigo = alvo.read_text(encoding="utf-8")
        if mesma_figura(antigo, novo):
            continue
        limpo = limpar(novo)
        vista = re.split(r"[\s,]+", (_ler(limpo).get("viewBox") or "").strip())
        if [float(x) for x in vista] != [0, 0, 32, 32]:
            linhas.append(f"marca: revisar: o glifo {devolvido.name} saiu da caixa 32×32; não aplicado")
            continue
        linhas.append(f"marca: o glifo {devolvido.name} muda ({GLIFOS}/{devolvido.name})")
        _gravar(alvo, limpo, aplicar)
        nome = devolvido.stem
        if nome in tinta:
            velho = _centro_da_tinta(antigo)
            if velho and all(abs(a - b) <= 0.1 for a, b in zip(velho, tinta[nome], strict=False)):
                centro = _centro_da_tinta(limpo)
                if centro and list(centro) != list(tinta[nome]):
                    linhas.append(f"marca: o centro da tinta de {nome} vai a {list(centro)} ({TINTA})")
                    tinta[nome] = [int(v) if float(v).is_integer() else v for v in centro]
                    mudou_tinta = True
            else:
                linhas.append(f"marca: revisar: o centro da tinta de {nome} foi ajustado à mão ({TINTA})")
    if mudou_tinta and aplicar:
        tinta_arq.write_text(json.dumps(tinta, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def _vista(texto: str) -> tuple[float, ...]:
    vista = _ler(texto).get("viewBox") or ""
    return tuple(round(float(x), 3) for x in re.split(r"[\s,]+", vista.strip()) if x)


def _importar_controles(raiz: Path, marca: Path, aplicar: bool, linhas: list[str]) -> None:
    for alvo, caminho in _controles(raiz):
        devolvido = marca.parent / caminho
        if not devolvido.is_file():
            continue
        novo = _ler_devolvido(devolvido, linhas)
        if novo is None:
            continue
        antigo = alvo.read_text(encoding="utf-8")
        if mesma_figura(sem_o_filtro(limpar(antigo, 512)), novo):
            continue
        rel = _rel(raiz, alvo)
        if _estrutural(_ler(antigo)):
            vista_velha, vista_nova = _vista(antigo), _vista(limpar(novo))
            if vista_velha != vista_nova:
                linhas.append(f"marca: revisar: {devolvido.name} voltou noutra caixa (viewBox {vista_nova}; o código "
                              f"usa {vista_velha}); não aplicado")
                continue
            texto, falta = transplantar(antigo, novo)
            if falta:
                amostra = ", ".join(falta[:5]) + (f" e mais {len(falta) - 5}" if len(falta) > 5 else "")
                linhas.append(f"marca: revisar: {devolvido.name} perdeu ganchos do código ({amostra}); não aplicado")
                continue
        else:
            texto = subir_a_pintura(limpar(novo))
        linhas.append(f"marca: o desenho {devolvido.name} muda ({rel}); confira com scripts/gerar_as_paginas.py")
        _gravar(alvo, texto, aplicar)
    conhecidos = {Path(c).name for _, c in _controles(raiz)}
    for devolvido in sorted((marca / "controles").rglob("*.svg")):
        if devolvido.name not in conhecidos:
            linhas.append(f"marca: revisar: o desenho novo {devolvido.name} não tem lugar no código; não aplicado")


def _importar_simbolico(raiz: Path, marca: Path, aplicar: bool, linhas: list[str]) -> None:
    devolvido = marca / "icones" / Path(SIMBOLICO).name
    if not devolvido.is_file():
        return
    novo = _ler_devolvido(devolvido, linhas)
    if novo is None or mesma_figura((raiz / SIMBOLICO).read_text(encoding="utf-8"), novo):
        return
    linhas.append(f"marca: o ícone da bandeja muda ({SIMBOLICO})")
    _gravar(raiz / SIMBOLICO, limpar(novo), aplicar)


def _logo_no_lugar(texto: str) -> str:
    raiz = _ler(limpar(texto))
    lado = {n: str(round(float(re.sub(r"[a-z%]+$", "", raiz.get(n) or "512")))) for n in ("width", "height")}
    resto = [(k, v) for k, v in raiz.attrib.items() if k not in ("width", "height")]
    raiz.attrib.clear()
    raiz.set("width", lado["width"])
    raiz.set("height", lado["height"])
    for k, v in resto:
        raiz.set(k, v)
    texto = _escrever(raiz)
    abre = re.search(r"<svg\b[^>]*>", texto)
    if abre is None:
        return texto
    marca_ns = f' xmlns="{SVG}"'
    tag = abre.group(0).replace(marca_ns, "", 1)
    tag = re.sub(r'(<svg width="\d+" height="\d+")', rf"\1{marca_ns}", tag, count=1)
    return texto[:abre.start()] + tag + texto[abre.end():]


def _importar_logo(raiz: Path, marca: Path, aplicar: bool, linhas: list[str]) -> None:
    devolvido = marca / "logo" / Path(LOGO).name
    if not devolvido.is_file():
        return
    novo = _ler_devolvido(devolvido, linhas)
    if novo is None or mesma_figura((raiz / LOGO).read_text(encoding="utf-8"), novo):
        return
    linhas.append(f"marca: o logo muda ({LOGO}) e os ícones saem dele de novo ({ICONE})")
    if not aplicar:
        return
    gerador = raiz / "scripts" / "gerar_icones.sh"
    antes = subprocess.run(["bash", str(gerador), "--check"], cwd=raiz, capture_output=True, text=True)
    if antes.returncode != 0:
        linhas.append("marca: revisar: os ícones já não refletiam o logo antes da volta")
    (raiz / LOGO).write_text(_logo_no_lugar(novo), encoding="utf-8")
    feito = subprocess.run(["bash", str(gerador)], cwd=raiz, capture_output=True, text=True)
    if feito.returncode != 0:
        raise RuntimeError(f"gerar_icones.sh falhou:\n{feito.stdout}{feito.stderr}")


def _importar_fontes(raiz: Path, marca: Path, aplicar: bool, linhas: list[str]) -> None:
    pasta = marca / "fontes"
    if not pasta.is_dir():
        return
    for devolvido in sorted(pasta.iterdir()):
        if devolvido.suffix.lower() not in EXT_FONTE:
            continue
        alvos = [raiz / p / devolvido.name for p in FONTES]
        if not alvos[0].is_file():
            linhas.append(f"marca: revisar: a fonte nova {devolvido.name} pede licença e @font-face no "
                          "topo.html; não aplicada")
            continue
        dado = devolvido.read_bytes()
        if all(a.is_file() and a.read_bytes() == dado for a in alvos):
            continue
        linhas.append(f"marca: a fonte {devolvido.name} muda ({', '.join(FONTES)})")
        if not aplicar:
            continue
        soma_velha = hashlib.sha256(alvos[0].read_bytes()).hexdigest()
        soma_nova = hashlib.sha256(dado).hexdigest()
        for alvo in alvos:
            alvo.write_bytes(dado)
            origem = alvo.parent / "ORIGEM.md"
            if origem.is_file() and soma_velha in origem.read_text(encoding="utf-8"):
                origem.write_text(origem.read_text(encoding="utf-8").replace(soma_velha, soma_nova), encoding="utf-8")


def importar(raiz: Path, pacote: Path, aplicar: bool) -> list[str]:
    raiz, pacote = Path(raiz).resolve(), Path(pacote).resolve()
    if pacote.is_file() and zipfile.is_zipfile(pacote):
        with tempfile.TemporaryDirectory(prefix="design-marca-") as pasta:
            with zipfile.ZipFile(pacote) as arquivo:
                arquivo.extractall(pasta)
            return importar(raiz, Path(pasta), aplicar)
    marca = _achar_marca(pacote)
    if marca is None:
        return []
    linhas: list[str] = []
    _importar_glifos(raiz, marca, aplicar, linhas)
    _importar_controles(raiz, marca, aplicar, linhas)
    _importar_simbolico(raiz, marca, aplicar, linhas)
    _importar_fontes(raiz, marca, aplicar, linhas)
    _importar_logo(raiz, marca, aplicar, linhas)
    return linhas


def main(argv: list[str]) -> int:
    raiz = Path(__file__).resolve().parents[1]
    if len(argv) >= 3 and argv[1] == "exportar":
        for item in exportar(raiz, Path(argv[2])):
            print(item["caminho"])
        return 0
    if len(argv) >= 3 and argv[1] == "importar":
        linhas = importar(raiz, Path(argv[2]), "--aplicar" in argv)
        print("\n".join(linhas) if linhas else "marca: nada muda")
        return 0
    print("uso: design_marca.py exportar PASTA | importar PACOTE [--aplicar]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
