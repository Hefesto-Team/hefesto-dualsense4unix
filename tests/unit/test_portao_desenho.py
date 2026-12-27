import base64
import csv
import hashlib
import io
import importlib.util
import json
import math
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import unicodedata
import zipfile
from collections import defaultdict
from contextlib import contextmanager
from itertools import pairwise
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET

import pytest

from tests.conftest import exigir_gi_real, recolhe_a_pagina
from tests.unit.apoio_a_conexoes_cabe_na_tela import LER_O_VERMELHO
from hefesto_dualsense4unix.core import modos
from hefesto_dualsense4unix.core.nomes_dos_botoes import PECA_DO_BOTAO
from hefesto_dualsense4unix.integrations import cor_do_plastico
from hefesto_dualsense4unix.interface import (
    aba01,
    aba08,
    caixa_da_janela,
    controle_vivo,
    folha_da_casa,
    gerar,
    onde,
    pagina_do_mapa,
    tokens_do_topo,
    desenho_da_experimental,
)
from hefesto_dualsense4unix.interface.pacotes import a06_navegacao, a08_conexoes
from hefesto_dualsense4unix.mods import tema as temas
from hefesto_dualsense4unix.utils.color_contrast import razao_contraste

RAIZ = Path(__file__).resolve().parents[2]


def _do_script(nome, registrar=False):
    molde = importlib.util.spec_from_file_location(nome, RAIZ / "scripts" / f"{nome}.py")
    modulo = importlib.util.module_from_spec(molde)
    if registrar:
        sys.modules.setdefault(nome, modulo)
    molde.loader.exec_module(modulo)
    return modulo


PACOTE = _do_script("pacote_de_design")
if str(RAIZ / "scripts") not in sys.path:
    sys.path.insert(0, str(RAIZ / "scripts"))
MARCA, TELAS = _do_script("design_marca"), _do_script("design_telas")
TOKENS_DO_DESENHO = _do_script("design_tokens", registrar=True)
SEM_MOTOR = not TELAS._navegador() or shutil.which("pdftocairo") is None

CSS = ":root {\n  --fundo: #101010;\n  --texto: #eeeeee;\n}\nbody { color: var(--texto); }\n"
LOGO = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 8 8"><rect width="8" height="8" fill="#101010"/></svg>\n'
VARIAVEIS = "variaveis/cores.escuro.json"


def _trocar(arquivo, de, para):
    arquivo.write_text(arquivo.read_text(encoding="utf-8").replace(de, para), encoding="utf-8")


class TokensDeMentira:
    __name__ = "tokens_de_mentira"

    @staticmethod
    def exportar(raiz, destino):
        cores = dict(re.findall(r"--([\w-]+):\s*([^;]+);", (raiz / "src/estilo.css").read_text(encoding="utf-8")))
        (destino / "variaveis").mkdir(parents=True, exist_ok=True)
        corpo = {"cor": {nome: {"$type": "color", "$value": valor} for nome, valor in cores.items()}}
        (destino / VARIAVEIS).write_text(json.dumps(corpo, indent=2) + "\n", encoding="utf-8")
        return [{"caminho": VARIAVEIS, "tipo": "variaveis", "origem": "src/estilo.css", "figma": "importar variáveis"}]

    @staticmethod
    def importar(raiz, pacote, aplicar):
        folha = raiz / "src/estilo.css"
        texto = folha.read_text(encoding="utf-8")
        mudancas = []
        for nome, token in json.loads((pacote / VARIAVEIS).read_text(encoding="utf-8"))["cor"].items():
            atual = re.search(rf"--{nome}:\s*([^;]+);", texto).group(1)
            if atual != token["$value"]:
                mudancas.append(f"--{nome}: {atual} -> {token['$value']}")
                texto = re.sub(rf"(--{nome}:\s*)[^;]+;", rf"\g<1>{token['$value']};", texto)
        if aplicar and mudancas:
            folha.write_text(texto, encoding="utf-8")
        return mudancas


class MarcaDeMentira:
    __name__ = "marca_de_mentira"

    @staticmethod
    def exportar(raiz, destino):
        (destino / "marca/logo").mkdir(parents=True, exist_ok=True)
        (destino / "marca/logo/hefesto-logo.svg").write_bytes((raiz / "assets/logo.svg").read_bytes())
        return [{"caminho": "marca/logo/hefesto-logo.svg", "tipo": "logo", "origem": "assets/logo.svg",
                 "figma": "arrastar o SVG"}]

    @staticmethod
    def importar(raiz, pacote, aplicar):
        novo = (pacote / "marca/logo/hefesto-logo.svg").read_bytes()
        if novo == (raiz / "assets/logo.svg").read_bytes():
            return []
        if aplicar:
            (raiz / "assets/logo.svg").write_bytes(novo)
        return ["logo: assets/logo.svg"]


class RecusaDeMentira:
    __name__ = "recusa_de_mentira"

    @staticmethod
    def importar(raiz, pacote, aplicar):
        return ["recusado · claro · o texto ficaria ilegível"]


class QuebraDeMentira(MarcaDeMentira):
    __name__ = "quebra_de_mentira"

    @staticmethod
    def importar(raiz, pacote, aplicar):
        raise ValueError("JSON ilegível")


PARTES = [(TokensDeMentira, "variaveis/"), (MarcaDeMentira, "marca/")]


def _arvore(tmp_path):
    raiz = tmp_path / "arvore"
    for pasta in ("src", "assets", "docs/design"):
        (raiz / pasta).mkdir(parents=True)
    (raiz / "pyproject.toml").write_text('[tool.x]\nversion = "0"\n[project]\nversion = "1.2.3"\n', encoding="utf-8")
    (raiz / "docs/design/PARA-QUEM-DESENHA.md").write_text("# Para quem desenha\n", encoding="utf-8")
    (raiz / "src/estilo.css").write_text(CSS, encoding="utf-8")
    (raiz / "assets/logo.svg").write_text(LOGO, encoding="utf-8")
    return raiz


def _retrato(raiz):
    return {p.relative_to(raiz).as_posix(): p.read_bytes() for p in sorted(raiz.rglob("*")) if p.is_file()}


def _aberto(tmp_path):
    raiz = _arvore(tmp_path)
    arquivo_zip = PACOTE.exportar(raiz, tmp_path / "saida", partes=PARTES)
    with zipfile.ZipFile(arquivo_zip) as aberto:
        aberto.extractall(tmp_path / "aberto")
    return raiz, arquivo_zip, tmp_path / "aberto/hefesto-design-1.2.3"


def _fechar(pasta, extras=()):
    arquivo_zip = pasta.parents[1] / "devolvido.zip"
    with zipfile.ZipFile(arquivo_zip, "w") as fechado:
        for arquivo in sorted(p for p in pasta.rglob("*") if p.is_file()):
            fechado.write(arquivo, f"{pasta.name}/{arquivo.relative_to(pasta).as_posix()}")
        for nome, corpo in extras:
            fechado.writestr(nome, corpo)
    return arquivo_zip


def test_o_manifesto_traz_o_sha256_de_cada_arquivo_do_pacote(tmp_path):
    _, arquivo_zip, _ = _aberto(tmp_path)
    assert arquivo_zip.name == "hefesto-design-1.2.3.zip"
    with zipfile.ZipFile(arquivo_zip) as aberto:
        corpos = {nome.removeprefix("hefesto-design-1.2.3/"): aberto.read(nome) for nome in aberto.namelist()}
    manifesto = json.loads(corpos.pop("manifesto.json"))
    assert manifesto["versao"] == "1.2.3"
    itens = {item["caminho"]: item for item in manifesto["itens"]}
    assert set(itens) == set(corpos) == {VARIAVEIS, "marca/logo/hefesto-logo.svg", "LEIA-PRIMEIRO.md", "volta/LEIA.md"}
    for caminho, corpo in corpos.items():
        assert itens[caminho]["sha256"] == hashlib.sha256(corpo).hexdigest(), caminho
        assert set(PACOTE.CHAVES_DO_ITEM) <= set(itens[caminho])
    assert corpos["LEIA-PRIMEIRO.md"] == b"# Para quem desenha\n"


def test_a_ida_e_volta_sem_mudanca_nao_muda_nenhum_byte(tmp_path):
    raiz, arquivo_zip, pasta = _aberto(tmp_path)
    antes = _retrato(raiz)
    assert PACOTE.importar(raiz, arquivo_zip, aplicar=True, partes=PARTES) == ([], [])
    assert PACOTE.importar(raiz, pasta, aplicar=True, partes=PARTES) == ([], [])
    assert _retrato(raiz) == antes


def test_a_cor_trocada_no_json_muda_so_aquele_token(tmp_path):
    raiz, _, pasta = _aberto(tmp_path)
    _trocar(pasta / VARIAVEIS, "#101010", "#202a3b")
    devolvido = _fechar(pasta, [("__MACOSX/._x", b"x")])
    antes = _retrato(raiz)
    no_pacote, mudancas = PACOTE.importar(raiz, devolvido, aplicar=True, partes=PARTES)
    assert no_pacote == [f"mudou no pacote: {VARIAVEIS}"]
    assert mudancas == ["--fundo: #101010 -> #202a3b"]
    depois = _retrato(raiz)
    assert {k for k in antes if antes[k] != depois[k]} == {"src/estilo.css"}
    assert depois["src/estilo.css"].decode() == CSS.replace("--fundo: #101010", "--fundo: #202a3b")


@pytest.mark.parametrize(("nome", "recusa"), [
    ("hefesto-design-1.2.3/../../fora.json", "fora do pacote"),
    ("hefesto-design-1.2.3/variaveis/../../../fora.json", "fora do pacote"),
    ("/ABS/fora.json", "fora do pacote"),
    ("hefesto-design-1.2.3/variaveis\\..\\..\\fora.json", "fora do pacote"),
    ("hefesto-design-1.2.3/marca/solta.svg", "fora do layout"),
    ("hefesto-design-1.2.3/rodar.sh", "fora do layout"),
    ("hefesto-design-1.2.3/variaveis", "fora do layout"),
])
def test_o_arquivo_fora_do_pacote_ou_do_layout_e_recusado(tmp_path, nome, recusa):
    raiz, _, pasta = _aberto(tmp_path)
    devolvido = _fechar(pasta, [(nome.replace("/ABS", str(tmp_path)), b"{}")])
    antes = _retrato(raiz)
    with pytest.raises(PACOTE.PacoteRecusado, match=recusa):
        PACOTE.importar(raiz, devolvido, aplicar=True, partes=PARTES)
    assert _retrato(raiz) == antes
    assert not list(tmp_path.rglob("fora.json"))


def test_o_atalho_no_pacote_e_recusado(tmp_path):
    raiz, _, pasta = _aberto(tmp_path)
    devolvido = _fechar(pasta)
    with zipfile.ZipFile(devolvido, "a") as fechado:
        info = zipfile.ZipInfo("hefesto-design-1.2.3/marca/logo/atalho.svg")
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        fechado.writestr(info, str(raiz / "assets/logo.svg"))
    with pytest.raises(PACOTE.PacoteRecusado, match="atalho"):
        PACOTE.importar(raiz, devolvido, aplicar=True, partes=PARTES)
    (pasta / "marca/logo/atalho.svg").symlink_to(raiz / "assets/logo.svg")
    with pytest.raises(PACOTE.PacoteRecusado, match="atalho"):
        PACOTE.importar(raiz, pasta, aplicar=True, partes=PARTES)


def test_sem_aplicar_ou_com_uma_parte_recusada_nada_se_escreve(tmp_path, monkeypatch, capsys):
    raiz, _, pasta = _aberto(tmp_path)
    _trocar(pasta / VARIAVEIS, "#eeeeee", "#fafafa")
    (pasta / "marca/logo/hefesto-logo.svg").write_text(LOGO.replace("8", "9"), encoding="utf-8")
    devolvido = _fechar(pasta)
    antes = _retrato(raiz)
    for partes in ([(MarcaDeMentira, "marca/"), (RecusaDeMentira, "variaveis/")],
                   [(MarcaDeMentira, "marca/"), (QuebraDeMentira, "variaveis/")]):
        with pytest.raises(PACOTE.PacoteRecusado):
            PACOTE.importar(raiz, devolvido, aplicar=True, partes=partes)
        monkeypatch.setattr(PACOTE, "carregar_partes", lambda sem_telas=False, p=partes: p)
        assert PACOTE._principal(["--raiz", str(raiz), "importar", str(devolvido), "--aplicar"]) == 2
        assert "recusado" in capsys.readouterr().err
    assert _retrato(raiz) == antes
    monkeypatch.setattr(PACOTE, "carregar_partes", lambda sem_telas=False: PARTES)
    assert PACOTE._principal(["--raiz", str(raiz), "importar", str(devolvido)]) == 0
    saida = capsys.readouterr().out
    assert "--texto: #eeeeee -> #fafafa" in saida and "logo: assets/logo.svg" in saida and "--aplicar" in saida
    assert _retrato(raiz) == antes
    assert PACOTE._principal(["--raiz", str(raiz), "importar", str(devolvido), "--aplicar"]) == 0
    assert _retrato(raiz) != antes


def test_o_pacote_nao_nasce_dentro_da_arvore_nem_com_item_fora_do_layout(tmp_path):
    raiz = _arvore(tmp_path)
    with pytest.raises(PACOTE.PacoteRecusado, match="fora da árvore"):
        PACOTE.exportar(raiz, raiz / "saida", partes=PARTES)
    assert not (raiz / "saida").exists()

    class Torta(MarcaDeMentira):
        @staticmethod
        def exportar(raiz, destino):
            (destino / "marca").mkdir(parents=True, exist_ok=True)
            (destino / "marca/logo.svg").write_text(LOGO, encoding="utf-8")
            return [{"caminho": "marca/logo.svg", "tipo": "logo", "origem": "assets/logo.svg", "figma": "x"}]

    with pytest.raises(PACOTE.PacoteRecusado, match="fora do layout"):
        PACOTE.exportar(raiz, tmp_path / "saida", partes=[(Torta, "marca/")])


def _primeira_cor(no):
    if not isinstance(no, dict):
        return None
    if no.get("$type") == "color" and "$value" in no:
        return no
    return next((achada for filho in no.values() if (achada := _primeira_cor(filho)) is not None), None)


OS_DESENHOS_NASCEM_NOSSOS = "D-2112-OS-DESENHOS-DOS-CONTROLES-NASCEM-NOSSOS"
PASTA = RAIZ / "assets" / "control-svg"
SVG = "{http://www.w3.org/2000/svg}"
PROIBIDOS = ("mask", "clipPath", "foreignObject", "image", "script", "linearGradient", "radialGradient",
             "pattern", "text", "tspan")
A_LETRA_SO_EM_CURVA = "D-2112-A-LETRA-DO-DESENHO-SO-EM-CURVA"
O_8BITDO_SEM_ZL_E_ZR_DESENHADOS = {("8bitdo", "zl"), ("8bitdo", "zr")}
STICKS_E_DIRECIONAL = ("stick_l", "stick_r", "dpad_up", "dpad_right", "dpad_down", "dpad_left")
DO_DUALSENSE = tuple(sorted(set(PECA_DO_BOTAO.values())))
BOTOES_DE_CADA_MAPA = {
    "Sony-dualsense.svg": DO_DUALSENSE,
    "dualsense-edge.svg": (*DO_DUALSENSE, "fn_l", "fn_r", "back_l", "back_r"),
    "xbox.svg": ("a", "b", "x", "y", "lb", "rb", "lt", "rt", "view", "menu", "share", "xbox", *STICKS_E_DIRECIONAL),
    "steam.svg": ("a", "b", "x", "y", "l1", "r1", "l2", "r2", "l4", "l5", "r4", "r5", "view", "menu",
                  "steam", "quick", "trackpad_l", "trackpad_r", *STICKS_E_DIRECIONAL),
    "nintendo-pro.svg": ("a", "b", "x", "y", "l", "r", "zl", "zr", "minus", "plus", "home", "capture",
                         *STICKS_E_DIRECIONAL),
    "generico.svg": ("south", "east", "west", "north", "tl", "tr", "tl2", "tr2", "select", "start",
                     "mode", *STICKS_E_DIRECIONAL),
}


def _desenhos():
    return sorted(PASTA.glob("*.svg"))


def fora_do_contrato(texto):
    raiz = ET.fromstring(texto.encode("utf-8"))
    achados = [] if raiz.get("viewBox") else ["sem viewBox"]
    for el in raiz.iter():
        nome = el.tag.removeprefix(SVG)
        if nome in PROIBIDOS:
            achados.append(f"<{nome}>")
        for atributo, valor in el.attrib.items():
            local = atributo.rsplit("}", 1)[-1]
            if local in ("mask", "clip-path"):
                achados.append(f"{local}=")
            if local == "href" and not valor.startswith("#"):
                achados.append(f"href externo {valor}")
    if "filter" in MARCA.sem_o_filtro(texto):
        achados.append("filtro que o pacote do desenho não tira")
    return achados


def test_todo_desenho_citado_pelo_produto_existe():
    citados = {*MARCA.papeis_dos_controles(RAIZ), *BOTOES_DE_CADA_MAPA}
    assert sorted(n for n in citados if not (PASTA / n).is_file()) == []


def test_todo_desenho_de_controle_do_pacote_tem_dono_numa_tela():
    papeis = MARCA.papeis_dos_controles(RAIZ)
    assert [p.name for p in _desenhos() if p.name not in papeis] == []
    donos = "".join(p.read_text(encoding="utf-8") for p in (RAIZ / "src").rglob("*.py"))
    assert [nome for nome in papeis if f'"{nome}"' not in donos] == []


def test_o_guia_diz_uma_vez_so_quantas_telas_o_pacote_leva():
    guia = (RAIZ / PACOTE.GUIA).read_text(encoding="utf-8")
    telas = TELAS.telas_do_pacote(RAIZ)
    assert re.findall(r"\b(\d+) telas\b", guia) == [str(len(telas))]
    assert sorted(re.findall(r"^\| `([\w-]+\.html)` \|", guia, re.M)) == list(telas)


AS_LETRAS_FICAM_NO_CENTRO = "AS-LETRAS-DOS-BOTOES-FICAM-NO-CENTRO-01"
FOLGA_DO_CENTRO = 0.12
AS_LETRAS_DO_DUALSENSE_FICAM_NO_CENTRO = "AS-LETRAS-DO-DUALSENSE-FICAM-NO-CENTRO-01"
LETRAS_DE_CADA_DESENHO = {"xbox.svg": 4, "nintendo-pro.svg": 6, "steam.svg": 6, "Sony-dualsense.svg": 6,
                          "dualsense-edge.svg": 6}
O_XBOX_TEM_ICONE_NOS_BOTOES_DE_SISTEMA = "O-XBOX-GANHA-ICONE-SIMPLES-NOS-BOTOES-DE-SISTEMA"
OS_BOTOES_DE_SISTEMA_DO_XBOX = ("xbox", "view", "menu", "share")
_TRANSFORMACAO = re.compile(r"(\w+)\s*\(([^)]*)\)")
_PASSO = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def _arco(x1, y1, rx, ry, giro, grande, horario, x2, y2):
    cos, sen = math.cos(math.radians(giro)), math.sin(math.radians(giro))
    mx, my = (x1 - x2) / 2, (y1 - y2) / 2
    px, py = cos * mx + sen * my, -sen * mx + cos * my
    rx, ry = abs(rx), abs(ry)
    escala = max(1.0, (px**2 / rx**2 + py**2 / ry**2) ** 0.5)
    rx, ry = rx * escala, ry * escala
    acima = rx * rx * ry * ry - rx * rx * py * py - ry * ry * px * px
    k = (max(acima, 0) / (rx * rx * py * py + ry * ry * px * px)) ** 0.5 * (-1 if grande == horario else 1)
    qx, qy = k * rx * py / ry, -k * ry * px / rx
    cx, cy = cos * qx - sen * qy + (x1 + x2) / 2, sen * qx + cos * qy + (y1 + y2) / 2
    inicio = math.atan2((py - qy) / ry, (px - qx) / rx)
    volta = (math.atan2((-py - qy) / ry, (-px - qx) / rx) - inicio) % (2 * math.pi)
    if not horario:
        volta -= 2 * math.pi
    angulos = [inicio + volta * i / 720 for i in range(721)]
    return [(cx + rx * math.cos(t) * cos - ry * math.sin(t) * sen, cy + rx * math.cos(t) * sen + ry * math.sin(t) * cos)
            for t in angulos]


def _contornos(d):
    passos = _PASSO.findall(d)
    contornos = [[(0.0, 0.0)]]
    x = y = inicio_x = inicio_y = 0.0
    i, cmd = 0, "M"
    while i < len(passos):
        if passos[i].isalpha():
            cmd = passos[i]
            i += 1
            if cmd in "Zz":
                x, y = inicio_x, inicio_y
                contornos.append([(x, y)])
                continue
        rel, nome = cmd.islower(), cmd.upper()
        n = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "Q": 4, "A": 7}[nome]
        v = [float(p) for p in passos[i:i + n]]
        i += n
        if nome == "H":
            v = [v[0] + x * rel, y]
        elif nome == "V":
            v = [x, v[0] + y * rel]
        elif nome == "A":
            v[5:] = [v[5] + x * rel, v[6] + y * rel]
        else:
            v = [p + (x if k % 2 == 0 else y) * rel for k, p in enumerate(v)]
        if nome == "M":
            x, y = inicio_x, inicio_y = v
            contornos.append([(x, y)])
            cmd = "l" if rel else "L"
            continue
        if nome in "LHV":
            pontos = [(v[0], v[1])]
        elif nome == "A":
            pontos = _arco(x, y, *v[:5], *v[5:])
        else:
            if nome == "Q":
                v = [x + 2 / 3 * (v[0] - x), y + 2 / 3 * (v[1] - y), v[2] + 2 / 3 * (v[0] - v[2]),
                     v[3] + 2 / 3 * (v[1] - v[3]), *v[2:]]
            c1, c2, fim = v[:2], v[2:4], v[4:]
            pontos = [((1 - t) ** 3 * x + 3 * (1 - t) ** 2 * t * c1[0] + 3 * (1 - t) * t * t * c2[0] + t**3 * fim[0],
                       (1 - t) ** 3 * y + 3 * (1 - t) ** 2 * t * c1[1] + 3 * (1 - t) * t * t * c2[1] + t**3 * fim[1])
                      for t in (k / 32 for k in range(1, 33))]
        contornos[-1] += pontos
        x, y = v[-2:]
    return [c for c in contornos if len(c) > 1]


def _vezes(a, b):
    return (a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1], a[0] * b[2] + a[2] * b[3],
            a[1] * b[2] + a[3] * b[3], a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5])


def _matriz(texto):
    m = (1, 0, 0, 1, 0, 0)
    for nome, args in _TRANSFORMACAO.findall(texto or ""):
        v = [float(n) for n in _PASSO.findall(args)]
        if nome == "translate":
            passo = (1, 0, 0, 1, v[0], [*v, 0][1])
        elif nome == "scale":
            passo = (v[0], 0, 0, v[-1], 0, 0)
        else:
            assert nome == "matrix", nome
            passo = tuple(v)
        m = _vezes(m, passo)
    return m


_FORMAS = {f"{SVG}{nome}" for nome in ("path", "circle", "ellipse", "rect", "polygon")}
_FORA_DA_TELA = {f"{SVG}{nome}" for nome in ("defs", "clipPath", "mask", "symbol", "pattern", "marker", "filter")}


def _contornos_da_forma(el):
    nome = el.tag[len(SVG):]

    def n(atributo):
        return float(el.get(atributo) or 0)

    if nome == "path":
        return _contornos(el.get("d") or "")
    if nome in ("circle", "ellipse"):
        rx, ry = (n("r"), n("r")) if nome == "circle" else (n("rx"), n("ry"))
        return [[(n("cx") + rx * math.cos(k * math.pi / 32), n("cy") + ry * math.sin(k * math.pi / 32)) for k in range(64)]]
    if nome == "rect":
        x, y, w, h = n("x"), n("y"), n("width"), n("height")
        return [[(x, y), (x + w, y), (x + w, y + h), (x, y + h)]]
    v = [float(p) for p in _PASSO.findall(el.get("points") or "")]
    return [list(zip(v[::2], v[1::2], strict=False))]


def _caixa(contornos):
    xs, ys = [x for c in contornos for x, _ in c], [y for c in contornos for _, y in c]
    return min(xs), min(ys), max(xs), max(ys)


def _arestas(contornos, y0, y1):
    return [(xa, ya, xb, yb) for c in contornos for (xa, ya), (xb, yb) in zip(c, c[1:] + c[:1], strict=True)
            if max(ya, yb) >= y0 and min(ya, yb) <= y1]


def _cortes(arestas, y):
    return [(xa + (y - ya) * (xb - xa) / (yb - ya), 1 if yb > ya else -1) for xa, ya, xb, yb in arestas
            if (ya <= y) != (yb <= y)]


def _dentro(cortes, x, par):
    antes = [sinal for corte, sinal in cortes if corte < x]
    return len(antes) % 2 == 1 if par else sum(antes) != 0


def _letras_nos_botoes(arquivo):
    raiz = ET.fromstring(arquivo.read_bytes())
    pai = {filho: no for no in raiz.iter() for filho in no}
    ordem = {el: k for k, el in enumerate(raiz.iter())}

    def subindo(el):
        while el is not None:
            yield el
            el = pai.get(el)

    def herdado(el, nome, padrao):
        for no in subindo(el):
            estilo = re.search(rf"(?:^|;)\s*{nome}\s*:\s*([^;]+)", no.get("style") or "")
            if estilo or no.get(nome):
                return (estilo.group(1) if estilo else no.get(nome)).strip()
        return padrao

    def matriz_de(el):
        m = (1, 0, 0, 1, 0, 0)
        for no in subindo(el):
            m = _vezes(_matriz(no.get("transform")), m)
        return m

    def levar(m, pontos):
        return [(m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]) for x, y in pontos]

    def no_desenho(el):
        return [levar(matriz_de(el), c) for c in _contornos_da_forma(el)]

    def centro(caixa):
        return (caixa[0] + caixa[2]) / 2, (caixa[1] + caixa[3]) / 2

    def pinta(el):
        return (el.tag in _FORMAS and el.get("class") != "letra" and herdado(el, "fill", "#000") != "none"
                and not any(no.tag in _FORA_DA_TELA for no in subindo(el)))

    def janela(peca, m):
        contornos = no_desenho(peca)
        x0, y0, x1, y1 = _caixa(contornos)
        cobre = []
        for el in raiz.iter():
            if ordem[el] > ordem[peca] and pinta(el) and (outro := no_desenho(el)):
                ox0, oy0, ox1, oy1 = _caixa(outro)
                if ox0 <= x1 and ox1 >= x0 and oy0 <= y1 and oy1 >= y0:
                    cobre.append((_arestas(outro, y0, y1), herdado(el, "fill-rule", "nonzero") == "evenodd"))
        cada = [_arestas([c], y0, y1) for c in contornos]
        tudo, par = _arestas(contornos, y0, y1), herdado(peca, "fill-rule", "nonzero") == "evenodd"
        livres = []
        linhas = max(1, round((y1 - y0) / 0.02))
        for k in range(linhas):
            y = y0 + (k + 0.5) * (y1 - y0) / linhas
            fora, cheia = [_cortes(a, y) for a in cada], _cortes(tudo, y)
            por_cima = [(_cortes(a, y), p) for a, p in cobre]
            bordas = sorted({corte for lista in (*fora, cheia, *(c for c, _ in por_cima)) for corte, _ in lista})
            for a, b in pairwise(bordas):
                meio = (a + b) / 2
                if (any(_dentro(f, meio, True) for f in fora) and not _dentro(cheia, meio, par)
                        and not any(_dentro(c, meio, p) for c, p in por_cima)):
                    livres += [(a, y), (b, y)]
        if not livres:
            return centro((x0, y0, x1, y1))
        det = m[0] * m[3] - m[1] * m[2]
        volta = (m[3] / det, -m[1] / det, -m[2] / det, m[0] / det, 0, 0)
        return levar((*m[:4], 0, 0), [centro(_caixa([levar(volta, livres)]))])[0]

    botoes = [(g.get("id"), p, _caixa(no_desenho(p))) for g in raiz.iter(f"{SVG}g") if g.get("data-entrada")
              for p in g if p.tag == f"{SVG}path" and "peca" in (p.get("class") or "").split()]
    medidas, sem_botao = [], []
    for indice, letra in enumerate(p for p in raiz.iter(f"{SVG}path") if p.get("class") == "letra"):
        m = matriz_de(letra)
        lx, ly = levar(m, [centro(_caixa(_contornos_da_forma(letra)))])[0]
        dentro = sorted(((c[2] - c[0], ident, peca) for ident, peca, c in botoes
                         if c[0] <= lx <= c[2] and c[1] <= ly <= c[3]), key=lambda b: b[:2])
        if not dentro:
            sem_botao.append(indice)
            continue
        _, ident, peca = dentro[0]
        cx, cy = janela(peca, m)
        medidas.append((ident, math.hypot(lx - cx, ly - cy)))
    return medidas, sem_botao


@pytest.mark.parametrize("arquivo", _desenhos(), ids=lambda p: p.name)
def test_todo_desenho_cumpre_o_contrato_tem_cada_peca_e_a_letra_no_centro_da_tinta(arquivo):
    assert fora_do_contrato(arquivo.read_text(encoding="utf-8")) == []
    pecas = {el.get("data-entrada"): el for el in ET.fromstring(arquivo.read_bytes()).iter() if el.get("data-entrada")}
    botoes = BOTOES_DE_CADA_MAPA.get(arquivo.name, ())
    assert sorted(set(botoes) - set(pecas)) == []
    for entrada in botoes:
        assert any("peca" in (filho.get("class") or "").split() for filho in pecas[entrada]), entrada
    medidas, sem_botao = _letras_nos_botoes(arquivo)
    assert sem_botao == []
    assert len(medidas) >= LETRAS_DE_CADA_DESENHO.get(arquivo.name, 0)
    assert [(ident, round(desvio, 3)) for ident, desvio in medidas if desvio > FOLGA_DO_CENTRO] == []
    sistema = OS_BOTOES_DE_SISTEMA_DO_XBOX if arquivo.name == "xbox.svg" else ()
    assert {botao: [i for i, _ in medidas].count(botao) for botao in sistema} == dict.fromkeys(sistema, 1)


def test_o_acionador_acha_a_peca_de_cada_botao_pelo_id():
    for modelo in ("pro", "8bitdo"):
        raiz = ET.fromstring(aba08._desenho_do_modelo(modelo).encode("utf-8"))
        por_id = {el.get("id"): el for el in raiz.iter() if el.get("id")}
        for entrada, _ in a08_conexoes.ENTRADAS_DO_MODELO[modelo].values():
            alvo = a08_conexoes.O_DPAD_INTEIRO.get(modelo, entrada) if entrada.startswith("dpad") else entrada
            peca = por_id.get(a08_conexoes.PREFIXO_DA_PECA[modelo] + alvo)
            assert peca is not None, (modelo, alvo)
            if alvo == entrada:
                assert peca.get("data-gesto") == "acionador-botao", (modelo, alvo)
            if (modelo, alvo) in O_8BITDO_SEM_ZL_E_ZR_DESENHADOS:
                assert not len(peca) > 1, f"{alvo} ganhou desenho: saia da lista"
                continue
            assert any("peca" in (f.get("class") or "").split() for f in peca), (modelo, alvo)


O_ICONE_E_O_DESENHO_REDUZIDO = "D-2112-O-ICONE-DA-LISTA-E-O-DESENHO-REDUZIDO"
AINDA_SAO_O_MAPA_INTEIRO = {"ext-xbox", "ext-generico"}
O_ICONE_SAI_REDUZIDO_DO_DESENHO = "O-ICONE-DA-LISTA-DA-CONEXOES-SAI-REDUZIDO-DO-DESENHO-01"


def test_o_icone_da_lista_da_conexoes_e_o_desenho_reduzido_sem_id_repetido():
    for ident in aba08.ARTE_DOS_EXTERNOS:
        simbolo = re.search(rf'<symbol id="{ident}".*?</symbol>', aba08.SPRITE_DOS_EXTERNOS, re.S).group(0)
        sobra = re.findall(r'\sid="[^"]+"|class="(?:miolo|letra)"', simbolo)[1:]
        if ident in AINDA_SAO_O_MAPA_INTEIRO:
            assert sobra, f"{ident} saiu reduzido: saia da lista"
            continue
        assert sobra == [], ident


def test_o_pacote_do_desenho_sai_sem_filtro_e_o_filtro_volta_na_importacao(tmp_path):
    com_filtro = [p for p in _desenhos() if "<filter" in p.read_text(encoding="utf-8")]
    assert com_filtro
    for origem in com_filtro:
        falhas = []
        item = MARCA._exportar_svg(RAIZ, tmp_path, origem, f"marca/controles/{origem.name}", "controle", falhas)
        exportado = (tmp_path / item["caminho"]).read_text(encoding="utf-8")
        assert falhas == []
        assert "filter" not in exportado, origem.name
        original = origem.read_text(encoding="utf-8")
        volta, falta = MARCA.transplantar(original, exportado)
        assert falta == []
        assert volta.count("<filter ") == original.count("<filter ")
        assert len(re.findall(r'\sfilter="url', volta)) == len(re.findall(r'\sfilter="url', original))


A_SILHUETA_DO_MODO_TEM_A_COR_DO_TEXTO = "D-2112-A-SILHUETA-DO-MODO-TEM-A-COR-DO-TEXTO"


def test_a_silhueta_da_jogar_tem_so_o_traco_na_cor_do_texto():
    for modo in modos.MODOS:
        chip = aba01.silhueta(modo.chave)
        assert "currentColor" in chip, modo.chave
        assert re.findall(r'(?:fill|stroke)="#[0-9a-fA-F]+', chip) == [], modo.chave
        assert re.findall(r"\sid=|filter|<text|<title|opacity=\"0\"", chip) == [], modo.chave
        letras = re.findall(r'<path class="letra"[^>]*\sd="([^"]+)"', (PASTA / modo.silhueta[0]).read_text(encoding="utf-8"))
        assert [d for d in letras if d in chip] == [], modo.chave


def test_as_partes_da_arvore_vao_e_voltam_sem_mudar_nada(tmp_path):
    partes = PACOTE.carregar_partes(sem_telas=True)
    for modulo, _ in partes:
        assert callable(modulo.exportar) and callable(modulo.importar), modulo.__name__
    arquivo_zip = PACOTE.exportar(RAIZ, tmp_path / "saida", partes=partes)
    assert PACOTE.importar(RAIZ, arquivo_zip, aplicar=False, partes=partes) == ([], [])
    pasta = tmp_path / "saida" / arquivo_zip.stem
    papeis = dict(re.findall(r"^\| `([^`]+\.svg)` \| (.+) \|$", (pasta / MARCA.LEIA_DOS_CONTROLES).read_text(encoding="utf-8"), re.M))
    controles = pasta / "marca/controles"
    assert sorted(papeis) == sorted(p.relative_to(controles).as_posix() for p in controles.rglob("*.svg"))
    assert papeis["8bitdo.svg"] != papeis["8bitdo-sn30-pro.svg"]
    for arquivo in sorted((pasta / "variaveis").rglob("*.json")):
        corpo = json.loads(arquivo.read_text(encoding="utf-8"))
        token = _primeira_cor(corpo)
        if token is not None:
            if isinstance(token["$value"], dict):
                token["$value"] = {**token["$value"], "hex": "#123457", "components": [0.0706, 0.2039, 0.3412]}
            else:
                token["$value"] = "#123457" if token["$value"].lower() != "#123457" else "#654321"
            arquivo.write_text(json.dumps(corpo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            break
    else:
        pytest.fail("nenhuma variável de cor no pacote")
    no_pacote, mudancas = PACOTE.importar(RAIZ, pasta, aplicar=False, partes=partes)
    assert no_pacote == [f"mudou no pacote: {arquivo.relative_to(pasta).as_posix()}"]
    assert len(mudancas) == 1, mudancas


@pytest.mark.skipif(shutil.which("rsvg-convert") is None, reason="sem rsvg-convert")
def test_o_gerador_de_icones_nao_deixa_nada_na_pasta_temporaria(tmp_path):
    pasta = tmp_path / "tmp"
    pasta.mkdir()
    subprocess.run(["bash", str(RAIZ / "scripts" / "gerar_icones.sh"), "--check"],
                   env={**os.environ, "TMPDIR": str(pasta)}, capture_output=True, timeout=120)
    assert sorted(p.name for p in pasta.iterdir()) == []


def test_nenhum_svg_versionado_e_copia_de_outro_nem_com_outra_cor():
    grupos = defaultdict(list)
    for nome in subprocess.run(["git", "ls-files", "*.svg"], cwd=RAIZ, capture_output=True, text=True,
                               check=True).stdout.split():
        if (RAIZ / nome).is_file():
            grupos[re.sub(r"#[0-9a-fA-F]{3,8}\b", "#cor", (RAIZ / nome).read_text(encoding="utf-8"))].append(nome)
    assert [grupo for grupo in grupos.values() if len(grupo) > 1] == []


def test_todo_job_do_ci_que_roda_a_suite_tem_o_rsvg_convert_que_o_desenho_chama():
    import yaml

    jobs = yaml.safe_load((RAIZ / ".github/workflows/ci.yml").read_text(encoding="utf-8"))["jobs"]
    roda = {nome: " ".join(str(p.get("run", "")) for p in job.get("steps", [])) for nome, job in jobs.items()}
    sem = [nome for nome, run in roda.items() if "rodar-a-suite.sh" in run and "librsvg2-bin" not in run]
    assert sem == [], f"o scripts/design_marca.py chama o rsvg-convert, do librsvg2-bin: {sem}"


def _cinza_em_png():
    from PIL import Image

    saida = io.BytesIO()
    Image.new("L", (2, 2), 128).save(saida, "PNG")
    return "data:image/png;base64," + base64.b64encode(saida.getvalue()).decode("ascii")


def _como_o_cairo_escreve():
    cheio = 'x="0%" y="0%" width="100%" height="100%"'
    cores = "".join(
        f'<filter id="filter-{nome}" {cheio}>\n<feColorMatrix color-interpolation-filters="sRGB" '
        f'values="0 0 0 0 1 0 0 0 0 1 0 0 0 0 1 {fim}"{fecho}\n</filter>\n'
        for nome, fim, fecho in (("remove-color", "0 0 0 1 0", " />"), ("color-to-alpha", "0.2126 0.7152 0.0722 0 0", "/>"),
                                 ("remove-color-and-invert-alpha", "0 0 0 -1 1", "/>")))
    grupo = '<feImage xlink:href="#compositing-group-{}" result="{}" x="0" y="0" width="11" height="8"/>\n'
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="9" height="6" viewBox="0 0 9 6">
<defs>
{cores}<filter id="filter-0" {cheio}>
{grupo.format(1, "source")}{grupo.format(2, "destination")}<feComposite in="source" in2="destination" operator="arithmetic" k1="0" k2="1" k3="1" k4="0" color-interpolation-filters="sRGB"/>
</filter>
<image id="source-5" x="0" y="0" width="2" height="2" xlink:href="{_cinza_em_png()}"/>
<g id="compositing-group-0"><rect width="3" height="6" fill="rgb(100%, 100%, 100%)"/></g>
<mask id="mask-0">
<use xlink:href="#compositing-group-0"/>
</mask>
<mask id="mask-1">
<use xlink:href="#compositing-group-0" filter="url(#filter-remove-color-and-invert-alpha)"/>
</mask>
<mask id="mask-2">
<g filter="url(#filter-remove-color)">
<use xlink:href="#source-5" filter="url(#filter-color-to-alpha)" transform="matrix(1, 0, 0, 1, 0, 0)"/>
</g>
</mask>
<g id="compositing-group-1" mask="url(#mask-0)"><rect width="9" height="6" fill="rgb(0%, 50%, 0%)"/></g>
<g id="compositing-group-2" mask="url(#mask-1)"><rect width="9" height="6" fill="rgb(90%, 90%, 90%)"/></g>
</defs>
<g mask="url(#mask-2)"><rect width="2" height="2" fill="rgb(100%, 0%, 0%)"/></g>
<g filter="url(#filter-0)" transform="translate(-1, -1)">
<rect x="0" y="0" width="11" height="8" fill="rgb(0%, 0%, 0%)" fill-opacity="1"/>
</g>
</svg>
'''


def test_o_svg_da_tela_sai_sem_o_filtro_que_o_figma_perde_e_pinta_de_preto():
    from lxml import etree
    from PIL import Image

    texto = TELAS.svg_para_o_figma(_como_o_cairo_escreve(), 12, 8)
    etree.fromstring(texto.encode("utf-8"))
    assert "filter" not in texto and "feImage" not in texto, texto
    assert re.search(r'<svg[^>]* width="12" height="8" viewBox="0 0 9 6"', texto)
    assert '<use xlink:href="#compositing-group-2"/><use xlink:href="#compositing-group-1"/>' in texto
    assert '<g id="compositing-group-2">' in texto and 'id="mask-1"' not in texto
    assert texto.count("<mask ") == texto.count('mask-type:alpha') == 2
    alfa = re.search(r'<image id="source-5-alfa"[^>]* xlink:href="data:image/png;base64,([^"]+)"', texto)
    assert alfa and '<use xlink:href="#source-5-alfa"' in texto
    imagem = Image.open(io.BytesIO(base64.b64decode(alfa.group(1)))).convert("RGBA")
    assert imagem.getpixel((0, 0)) == (255, 255, 255, 128)
    with pytest.raises(ValueError, match="filtro"):
        TELAS.svg_para_o_figma(_como_o_cairo_escreve().replace('<g mask="url(#mask-2)">', '<g filter="url(#filter-9)">'), 12, 8)


def _pagina_gerada(tmp_path, modulo):
    (tmp_path / "assets").symlink_to(RAIZ / TELAS.INTERFACE / "assets")
    return gerar._rodar(modulo, tmp_path / "paginas")


@contextmanager
def _no_chrome(pagina, largura=1212, altura=809):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        nav = pw.chromium.launch(executable_path=TELAS._navegador(), args=["--no-sandbox"])
        pg = nav.new_page(viewport={"width": largura, "height": altura})
        pg.goto(pagina.as_uri())
        pg.wait_for_function(TELAS.ESPERA_DOIS_QUADROS)
        yield pg
        nav.close()


@pytest.mark.skipif(SEM_MOTOR, reason="sem Chrome ou sem pdftocairo: o SVG da tela não tem motor")
def test_a_tela_que_saia_preta_no_figma_entra_inteira_e_igual_a_foto(tmp_path):
    from PIL import Image, ImageChops, ImageStat

    with _no_chrome(_pagina_gerada(tmp_path, "aba08")) as pg:
        pg.screenshot(path=str(tmp_path / "foto.png"))
        svg = tmp_path / "tela.svg"
        svg.write_text(re.sub(r'\sfilter="url\([^)]*\)"', "", TELAS._svg_da_vista(pg, tmp_path, 1212, 809)),
                       encoding="utf-8")
        pg.goto(svg.as_uri())
        pg.screenshot(path=str(tmp_path / "no-figma.png"))
    no_figma = Image.open(tmp_path / "no-figma.png").convert("RGB")
    pixels = list(no_figma.convert("L").getdata())
    assert sum(1 for p in pixels if p < 6) / len(pixels) < 0.05
    diferenca = ImageChops.difference(Image.open(tmp_path / "foto.png").convert("RGB"), no_figma)
    assert ImageStat.Stat(diferenca.convert("L")).mean[0] < 8


@pytest.mark.skipif(SEM_MOTOR, reason="sem Chrome ou sem pdftocairo: o SVG da tela não tem motor")
def test_a_jogar_do_pacote_sai_acesa_pela_carga_e_todo_png_tem_o_svg_irmao_a_pendente_inclusive(tmp_path, monkeypatch):
    from hefesto_dualsense4unix.interface.folha_da_casa import VISTA_DO_DESENHO as VISTA

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "estado"))
    carga = TELAS.carga_de_exemplo()
    assert carga["mesa"]["primeiros-passos"] == "PRONTO"
    pagina, destino = _pagina_gerada(tmp_path, "aba01"), tmp_path / "pacote"
    item = {"nome": pagina.stem, "arquivo": pagina.name, "origem": "aba01.py", "rola": {}, "png": {},
            "svg": {}, "html": {}}
    with _no_chrome(pagina, *VISTA) as pg:
        espera = pg.evaluate(TELAS.APAGADOS, [TELAS.OPACIDADE_ACESA, TELAS.FATIA_DA_JANELA])
        saida = TELAS._retratar_a_pendente(pg, item, destino, "claro", 1, VISTA, tmp_path)
        acesa = TELAS.acender(pg, TELAS._pintor(RAIZ), carga)
        saida += TELAS._retratar_a_tela(pg, item, destino, "claro", 1, VISTA, {}, tmp_path)
        pg.add_style_tag(content=".quadro{opacity:.38}")
        luz = TELAS.acender(pg, "0", carga)
    assert ("à espera" in str(espera), acesa, "0.38" in str(luz)) == (True, [], True)
    pendente = item[TELAS.PENDENTE]
    assert pendente["png"]["claro"] and "tela-pendente-svg" in {e["tipo"] for e in saida}
    feitos = {e["caminho"] for e in saida if e["tipo"].endswith("-svg")}
    faltam = []
    for no in (item, pendente):
        for modo, pngs in no["png"].items():
            for png in (p for p in pngs if "@" not in p):
                svg = f"{TELAS.PASTA}/{TELAS.SVG}/{modo}/{Path(png).stem}.svg"
                if svg not in no.get("svg", {}).get(modo, []) or svg not in feitos or not (destino / svg).is_file():
                    faltam.append(png)
    assert faltam == []


def test_a_volta_reconhece_a_jogar_dos_primeiros_passos_pelo_nome(tmp_path):
    telas = tmp_path / TELAS.PASTA
    volta = tmp_path / TELAS.VOLTA
    for pasta in (telas, volta):
        pasta.mkdir(parents=True)
    (telas / TELAS.INDICE).write_text(json.dumps({"telas": [
        {"nome": "01-jogar", TELAS.PENDENTE: {"nome": f"01-jogar-{TELAS.PENDENTE}"}}]}), encoding="utf-8")
    (volta / f"01-jogar-{TELAS.PENDENTE}-claro.pdf").write_bytes(b"%PDF-1.4\n")
    (linha,) = TELAS.importar(RAIZ, tmp_path, aplicar=False)
    assert linha.endswith(f"para a tela 01-jogar-{TELAS.PENDENTE}; fica no pacote, a tela muda pelo mockup escolhido")


def test_a_tela_volta_por_um_lugar_so_e_a_pasta_que_saiu_e_recusada(tmp_path):
    raiz, _, pasta = _aberto(tmp_path)
    partes = [*PARTES, (TELAS, "telas/")]
    (pasta / "volta/telas").mkdir()
    (pasta / "volta/telas/01-jogar-claro.pdf").write_bytes(b"%PDF-1.4\n")
    _, (linha,) = PACOTE.importar(raiz, _fechar(pasta), partes=partes)
    assert linha.startswith("volta/telas/01-jogar-claro.pdf: PDF")
    (pasta / "telas/volta").mkdir(parents=True)
    (pasta / "telas/volta/01-jogar-claro.pdf").write_bytes(b"%PDF-1.4\n")
    with pytest.raises(PACOTE.PacoteRecusado, match="volta/telas/, ao lado das notas"):
        PACOTE.importar(raiz, _fechar(pasta), partes=partes)


def test_o_que_volta_na_pasta_volta_se_le_e_nunca_se_aplica(tmp_path, monkeypatch):
    raiz, _, pasta = _aberto(tmp_path)
    for parte in ("variaveis", "marca"):
        shutil.move(pasta / parte, pasta / "volta" / parte)
    chamadas = []
    espias = [(SimpleNamespace(__name__=p, importar=lambda *_, p=p: chamadas.append(p) or [p]), p) for _, p in PACOTE.PARTES]
    antes = _retrato(raiz)
    no_pacote, mudancas = PACOTE.importar(raiz, _fechar(pasta), aplicar=True, partes=espias)
    assert (chamadas, mudancas, _retrato(raiz)) == ([], [], antes)
    assert "novo no pacote: volta/marca/logo/hefesto-logo.svg" in no_pacote
    monkeypatch.setattr(MARCA, "_importar_glifos", lambda _raiz, marca, *_: chamadas.append(marca))
    for nome in ("controles", "simbolico", "fontes", "logo"):
        monkeypatch.setattr(MARCA, f"_importar_{nome}", lambda *_: None)
    MARCA.importar(raiz, pasta, True)
    assert chamadas == []
    shutil.move(pasta / "volta/marca", pasta / "marca")
    MARCA.importar(raiz, pasta.parent, True)
    assert chamadas == [pasta / "marca"]


@pytest.mark.skipif(SEM_MOTOR, reason="sem Chrome ou sem pdftocairo: o SVG da tela não tem motor")
def test_o_pacote_com_as_telas_sai_com_uma_volta_so(tmp_path, monkeypatch):
    trabalho = tmp_path / "trabalho"
    (trabalho / TELAS.LAR).mkdir(parents=True)
    (trabalho / "claro.css").write_text(CLARO_DO_MAPA, encoding="utf-8")
    monkeypatch.setenv("HOME", str(trabalho / TELAS.LAR))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "estado"))
    monkeypatch.setattr(TELAS, "ESCALAS", (1,))
    monkeypatch.setattr(TELAS, "MODOS", ("escuro",))
    monkeypatch.setattr(TELAS, "_paginas", lambda raiz, pasta: {gerar._rodar("aba01", pasta).name: "aba01.py"})
    parte = SimpleNamespace(__name__="telas", exportar=lambda _raiz, destino: TELAS.retratar(RAIZ, destino, trabalho))
    pasta = PACOTE.exportar(_arvore(tmp_path), tmp_path / "saida", partes=[(parte, "telas/")]).with_suffix("")
    assert (pasta / "telas/indice.json").is_file()
    assert [p.relative_to(pasta).as_posix() for p in pasta.rglob("volta")] == ["volta"]
    assert [p.name for p in (pasta / "volta").iterdir()] == ["LEIA.md"]


DONOS_DAS_CORES = (
    "moldes/mapa-das-portas.html", "dados_do_mapa.py", "mapa.py", "desenho_da_experimental.py",
    "experimental/experimental.css", "calibrar.py", "a_chegada.py", "pacotes/a02_controles.py",
    "pacotes/a08_conexoes.py", "paginas/mapa-do-radio.html",
)
HEX_PELO_NOME = frozenset({"TINTA_CLARA", "CORES_DO_DESENHO"})
CLARO_DO_MAPA = (
    ":root{--app-bg:#eef0f5;--panel:#ffffff;--elevated:#f5f6fa;--border-sutil:#e1e4ec;"
    "--border-forte:#c5c9d6;--fg:#1c1e29;--texto-suave:#383c4c;--texto-mudo:#545a70;--comment:#4a5486;"
    "--green:#1d7a3c;--cyan:#006d85;--purple:#6a3dc2;--orange:#a35200;--pink:#ad2f6c;--red:#c01f2e;"
    "--yellow:#7a6400;--c-vazio:#f2f3f7;--fundo-da-pagina:#dde1ea}"
)
O_BRANCO_DO_MAPA = "D-2112-O-BRANCO-DO-MAPA-VIRA-VARIAVEL-DO-TEMA"
A_COR_QUE_NAO_E_DO_TEMA = "D-2112-A-COR-QUE-NAO-E-DO-TEMA-FICA-EM-HEX"
O_VAZIO_SEGUE_O_TEMA = "D-2112-O-VAZIO-DO-ESPECTRO-SEGUE-O-TEMA"
A_DICA_SE_LE_EM_TODO_TEMA = "D-2112-A-DICA-FLUTUANTE-E-ESCURA-EM-TODO-TEMA"
LER = r"""(function(q){ return JSON.stringify(Object.fromEntries(Object.entries(q).map(function(p){
  return [p[0], getComputedStyle(document.querySelector(p[1][0])).getPropertyValue(p[1][1]).trim()]; }))); })"""


def _claro_como_o_produto_aplica():
    from hefesto_dualsense4unix.interface import tokens_do_topo

    topo = tokens_do_topo.TOPO.read_text(encoding="utf-8")
    return temas.validar(CLARO_DO_MAPA, casa=temas.tokens_do_root(topo), apelidos=temas.apelidos_do_root(topo)).folha


def test_nenhuma_cor_dos_donos_repete_a_variavel_do_tema_como_literal():
    cat = TOKENS_DO_DESENHO.catalogo(RAIZ)
    donos = tuple(f"interface/{d}" for d in DONOS_DAS_CORES)
    soltas = []
    for rel, numero, nome in cat.literais:
        if not rel.endswith(donos) or nome in temas.PLASTICOS:
            continue
        for linha in reversed((RAIZ / rel).read_text(encoding="utf-8").splitlines()[:numero]):
            if linha and not linha[0].isspace():
                break
        else:
            linha = ""
        if re.split(r"[\s:=]", linha, maxsplit=1)[0] not in HEX_PELO_NOME:
            soltas.append(f"{rel}:{numero} {nome}")
    assert soltas == [], f"cor escrita à mão onde a variável do tema existe ({A_COR_QUE_NAO_E_DO_TEMA}): {soltas}"
    assert [a for a in cat.achados if a.startswith("o reserva de var(")] == []


@recolhe_a_pagina
def _no_webkit(pagina, passos, tema="escuro", letra_da_gtk=None, largura=1212):
    exigir_gi_real("lê a página num WebKit")
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica: o WebKit não abre")
    pagina = onde.PUBLICADO / pagina if isinstance(pagina, str) else pagina
    ajustes = Gtk.Settings.get_default()
    letra_de_antes = ajustes.get_property("gtk-font-name")
    ajustes.set_property("gtk-font-name", letra_da_gtk or letra_de_antes)
    lido, fila, ucm = [], list(passos), WebKit2.UserContentManager()
    if tema == "claro":
        ucm.add_style_sheet(WebKit2.UserStyleSheet(_claro_como_o_produto_aplica(), WebKit2.UserContentInjectedFrames.TOP_FRAME,
                                                   WebKit2.UserStyleLevel.USER, None, None))
    view = WebKit2.WebView.new_with_user_content_manager(ucm)
    janela = Gtk.OffscreenWindow()
    janela.set_default_size(largura, 809)
    janela.add(view)
    janela.show_all()

    def proximo():
        view.evaluate_javascript(fila.pop(0), -1, None, None, None, respondeu, None)
        return False

    def respondeu(v, res, _u=None):
        lido.append(v.evaluate_javascript_finish(res).to_string())
        if fila:
            GLib.timeout_add(600, proximo)
        else:
            Gtk.main_quit()

    def carregou(_v, evento):
        if evento == WebKit2.LoadEvent.FINISHED:
            GLib.timeout_add(300, proximo)

    view.connect("load-changed", carregou)
    view.load_uri(pagina.as_uri())
    guarda = GLib.timeout_add(90000, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        GLib.source_remove(guarda)
        janela.destroy()
        ajustes.set_property("gtk-font-name", letra_de_antes)
    assert len(lido) == len(passos), f"o WebKit não leu {pagina.name}"
    return [json.loads(x) for x in lido]


AS_LETRAS_EM_CURVA = "AS-LETRAS-DOS-DESENHOS-VIRAM-CURVA-01"
DESENHO_DA_TELA = RAIZ / "src/hefesto_dualsense4unix/interface/ds_limpo.svg"
TINTA_DA_LETRA = """(function(){
  document.documentElement.insertAdjacentHTML('beforeend', '<style>*{transition:none!important;animation:none!important}</style>');
  var s = [...document.querySelectorAll('.luz-grade .ds-svg')].find(function(x){return x.querySelector('[id$="glifo-l1"] .letra')});
  function tinta(){return [...s.querySelectorAll('.letra')].map(function(p){
    var c = getComputedStyle(p); return [p.closest('g').id.split('glifo-')[1], c.fill, c.stroke, getComputedStyle(p.closest('g')).color]})}
  s.setAttribute('data-colorway', 'white'); var claro = tinta();
  s.setAttribute('data-colorway', 'the-last-of-us'); var miolo = tinta();
  s.closest('.ctrl').setAttribute('data-conectado', 'nao');
  return JSON.stringify([claro, miolo, tinta()])})()"""


def test_nenhum_desenho_do_produto_pede_letra_ao_sistema():
    desenhos = [DESENHO_DA_TELA, *_desenhos(), *sorted((RAIZ / "assets/glyphs").glob("*.svg"))]
    pedem = {d.name: achados for d in desenhos
             if (achados := re.findall(r"<(?:text|tspan)\b[^>]*|font-family", d.read_text(encoding="utf-8")))}
    assert pedem == {}, f"letra que cada computador desenha de um jeito ({AS_LETRAS_EM_CURVA})"
    assert DESENHO_DA_TELA.read_text(encoding="utf-8").count('<path class="letra"') == 6


def test_a_letra_dos_gatilhos_sobe_no_controle_ao_vivo_e_a_do_analogico_fica():
    molde = controle_vivo.molde_svg()
    sobe = {pid: re.findall(r"translate\(0 (-?[\d.]+)\)", re.search(rf'id="mp-glifo-{pid}".*?</g>', molde, re.S).group(0))
            for pid in ("l1", "r1", "l2", "r2", "stick_l", "stick_r")}
    assert sobe == {"l1": ["-2.2"], "r1": ["-2.2"], "l2": ["-1.962"], "r2": ["-1.962"], "stick_l": [], "stick_r": []}


def test_a_letra_em_curva_segue_a_cor_do_modelo_e_apaga_sem_engrossar():
    claro, miolo, apagado = _no_webkit("04-iluminacao.html", [TINTA_DA_LETRA])[0]
    assert len(claro) == 6
    dos_gatilhos = {nome: (cheio, cor) for nome, cheio, _, cor in claro if "stick" not in nome}
    dos_analogicos = {nome: (cheio, cor) for nome, cheio, _, cor in miolo if "stick" in nome}
    assert [n for n, (cheio, cor) in {**dos_gatilhos, **dos_analogicos}.items() if cheio != cor] == []
    assert {cheio for cheio, _ in dos_gatilhos.values()} != {cheio for cheio, _ in dos_analogicos.values()}
    assert {traco for _, _, traco, _ in claro + miolo + apagado} == {"none"}
    assert len({cheio for _, cheio, _, _ in apagado}) == 1
    assert {cheio for _, cheio, _, _ in apagado}.isdisjoint(cheio for _, cheio, _, _ in claro + miolo)


def _so_o_corpo(estilo, corpo):
    return f"<!doctype html><html><head><style>{estilo}</style></head><body>{corpo}</body></html>"


VOLTAR = 'header.topo > a[href="08-conexoes.html"]'
LIDOS_NOS_DOIS_TEMAS = {
    O_BRANCO_DO_MAPA: (
        pagina_do_mapa.pagina,
        {"letra": (VOLTAR, "color"), "fundo": (VOLTAR, "background-color"),
         "suave": (".pagina", "--texto-suave"), "mudo": (".pagina", "--texto-mudo")},
        {"suave": "#f8f8f2", "mudo": "#f8f8f2"}, {"suave": "#1c1e29", "mudo": "#1c1e29"}),
    O_VAZIO_SEGUE_O_TEMA: (
        lambda: _so_o_corpo(aba08.CSS_DA_SECAO_DO_RADIO,
                            '<div class="radio"><div class="espectro"><div class="ar-faixa"><i id="no-radio"></i></div></div></div>'
                            '<div class="df-fim"><div class="ar-faixa"><i id="no-fim"></i></div></div>'),
        {"no-radio": ("#no-radio", "background-color"), "no-fim": ("#no-fim", "background-color")},
        dict.fromkeys(("no-radio", "no-fim"), "rgb(27, 28, 36)"), dict.fromkeys(("no-radio", "no-fim"), "rgb(242, 243, 247)")),
    A_DICA_SE_LE_EM_TODO_TEMA: (
        lambda: _so_o_corpo((RAIZ / "src/hefesto_dualsense4unix/interface/base-comum.css").read_text(encoding="utf-8"),
                            '<div id="hef-dica" class="da-base visivel" role="tooltip">Volta para a aba Conexões</div>'),
        {"letra": ("#hef-dica", "color"), "fundo": ("#hef-dica", "background-color")},
        {"letra": "rgb(200, 204, 218)", "fundo": "rgb(27, 28, 37)"}, {}),
}


@pytest.mark.parametrize("decisao", LIDOS_NOS_DOIS_TEMAS)
def test_a_letra_e_o_vazio_se_leem_no_claro_e_no_escuro(tmp_path, decisao):
    pagina, pedidos, escuro, claro = LIDOS_NOS_DOIS_TEMAS[decisao]
    (tmp_path / "pagina.html").write_text(pagina(), encoding="utf-8")
    no_escuro, no_claro = (_no_webkit(tmp_path / "pagina.html", [LER + f"({json.dumps(pedidos)})"], t)[0]
                           for t in ("escuro", "claro"))
    assert {k: no_escuro[k] for k in escuro} == escuro, no_escuro
    assert {k: no_claro[k] for k in claro} == claro, no_claro
    if "letra" in no_claro:
        razao = temas.contraste(no_claro["letra"], no_claro["fundo"])
        assert razao >= 4.5, f"a letra no Claro tem {razao:.2f}:1 ({decisao}): {no_claro}"


CAMADAS = r"""  var camadas = function(e){ var c = []; for(; e; e = e.parentElement){ c.push(getComputedStyle(e).backgroundColor); } return c; };
"""
A_BORDA_DO_PLASTICO_APARECE = "A-BORDA-DO-PLASTICO-APARECE-NO-TEMA-CLARO-01"
TELAS_DO_PLASTICO = {**dict.fromkeys(("01-jogar.html", "calibrar-sensores.html", "mapa-do-controle.html", "03-gatilhos.html",
                                      "04-iluminacao.html", "05-vibracao.html"), ""),
                     "06-navegacao.html": "location.hash = '#acessibilidade';"}
MEDIR_AS_BORDAS = r"""(function(cores){
"""+CAMADAS+r"""  var LADOS = [['Top', 't'], ['Right', 'r'], ['Bottom', 'b'], ['Left', 'l']];
  var raizes = Array.prototype.filter.call(document.querySelectorAll('body *'), function(e){
    var p = getComputedStyle(e).getPropertyValue('--plastico').trim();
    return p && p !== getComputedStyle(e.parentElement).getPropertyValue('--plastico').trim(); });
  var onde = function(e){ return e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + '.' + Array.prototype.join.call(e.classList, '.'); };
  var ler = function(){
    var achados = [];
    Array.prototype.forEach.call(document.querySelectorAll('body *:not(svg *, svg, script, style)'), function(e){
      var s = getComputedStyle(e), p = s.getPropertyValue('--plastico').trim();
      if(!p || !e.getClientRects().length) return;
      var lados = LADOS.filter(function(l){ return parseFloat(s['border' + l[0] + 'Width']) > 0 && s['border' + l[0] + 'Style'] !== 'none'; })
        .map(function(l){ return [l[1], s['border' + l[0] + 'Color']]; });
      var letra = !e.childElementCount && e.textContent.trim() ? s.color : '';
      if(!lados.length && !letra) return;
      var dono = e.closest('[data-controle]');
      achados.push({onde: onde(e), dono: dono ? dono.getAttribute('data-controle') : '', plastico: p,
        forte: s.getPropertyValue('--border-forte').trim(), lados: lados, letra: letra, fundo: camadas(e.parentElement),
        marca: e.getAttribute('data-contorno'), sombra: s.boxShadow, sombra_da_letra: s.textShadow});
    });
    return achados;
  };
  var pintar = function(cor){
    document.documentElement.style.setProperty('--plastico', cor);
    raizes.forEach(function(e){ e.style.setProperty('--plastico', cor); });
  };
  if(cores === null) return JSON.stringify({por_cor: {vivo: ler()}, raizes: raizes.length});
  var por_cor = {};
  Object.keys(cores).forEach(function(id){ pintar(cores[id]); window.__hefContorno(); por_cor[id] = ler(); });
  return JSON.stringify({por_cor: por_cor, raizes: raizes.length});
})"""


def _cor_css(css):
    m = (re.match(r"rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?\)", css)
         or re.match(r"color\(srgb ([\d.]+) ([\d.]+) ([\d.]+)(?: / ([\d.]+))?\)", css))
    if not m:
        return None
    k = 255 if css.startswith("color") else 1
    alfa = 1.0 if m.group(4) is None else float(m.group(4))
    return tuple(round(float(m.group(i)) * k) for i in (1, 2, 3)), alfa


def _hex_rgb(v):
    return tuple(bytes.fromhex(v.strip().lstrip("#")[:6]))


def _fundo_composto(camadas):
    pilha = []
    for c in camadas:
        lida = _cor_css(c)
        if lida and lida[1] > 0:
            pilha.append(lida)
            if lida[1] >= 1:
                break
    base = (255.0, 255.0, 255.0)
    for rgb, alfa in reversed(pilha):
        base = tuple(rgb[i] * alfa + base[i] * (1 - alfa) for i in range(3))
    return tuple(round(v) for v in base)


O_MENU_SE_LE_NO_CLARO = "O-MENU-DO-IMPORTAR-E-DO-EXPORTAR-SE-LE-NO-CLARO-01"
OS_CLIQUES_DO_MENU = {
    "importar": "document.querySelector('.rodape .r-importar').click();",
    "exportar": "document.querySelector('.rodape .r-exportar').click();",
    "direito": "document.body.dispatchEvent(new MouseEvent('contextmenu', {bubbles: true, cancelable: true, clientX: 700, clientY: 300}));",
}
LER_O_MENU = r"""(function(){
  document.documentElement.insertAdjacentHTML('beforeend', '<style>*{transition:none!important;animation:none!important}</style>');
  var menu = document.querySelector('.menu-hefesto.vivo'), sob = [];
  if(!menu) return 'null';
  var andar = function(regras){ [...regras].forEach(function(r){
    if(r.selectorText && r.selectorText.includes('.menu-hefesto button:hover')) sob.push(r.style.cssText);
    else if(r.cssRules && r.cssRules.length) andar(r.cssRules); }); };
  [...document.styleSheets].forEach(function(f){ andar(f.cssRules); });
  var ler = function(b){ var s = getComputedStyle(b);
    return {letra: s.color, fundo: s.backgroundColor, opacidade: parseFloat(s.opacity)}; };
  var botoes = [...menu.querySelectorAll('button')].map(function(b){
    b.disabled = false; var estados = {parado: ler(b)}, antes = b.style.cssText;
    b.style.cssText = antes + ';' + sob.join(';'); estados.sob_o_mouse = ler(b); b.style.cssText = antes;
    b.disabled = true; estados.desligado = ler(b);
    return [b.textContent.trim(), estados]; });
  return JSON.stringify({menu: getComputedStyle(menu).backgroundColor, regras_do_mouse: sob.length, botoes: botoes,
    riscos: [...menu.querySelectorAll('hr')].map(function(h){ return getComputedStyle(h).borderTopColor; })});
})()"""


def _razao_no_menu(estado, menu):
    fundo = _fundo_composto([estado["fundo"], menu])
    base, alfa = _fundo_composto([menu]), estado["opacidade"]
    letra, fundo = (tuple(round(c * alfa + b * (1 - alfa)) for c, b in zip(cor, base, strict=True))
                    for cor in (_cor_css(estado["letra"])[0], fundo))
    return razao_contraste(letra, fundo)


@pytest.mark.parametrize("tema", ["escuro", "claro"])
@pytest.mark.parametrize(("tela", "menus"), [("10-perfis.html", ("importar", "exportar", "direito")),
                                             ("mapa-do-radio.html", ("direito",))])
def test_o_menu_se_le_parado_sob_o_mouse_e_desligado_nos_dois_temas(tela, menus, tema):
    passos = [p for m in menus for p in ("(function(){" + OS_CLIQUES_DO_MENU[m] + "return 'null'})()", LER_O_MENU)]
    fracos = []
    for nome, lido in zip(menus, _no_webkit(tela, passos, tema)[1::2], strict=True):
        assert lido and lido["botoes"] and lido["regras_do_mouse"], f"{tela}: o clique não abriu o menu {nome}: {lido}"
        fracos += [f"{nome} «{texto}» {estado}: {razao:.2f}:1" for texto, estados in lido["botoes"]
                   for estado, cores in estados.items() if (razao := _razao_no_menu(cores, lido["menu"])) < 4.5]
        fracos += [f"{nome} risco {cor}" for cor in lido["riscos"] if cor != "rgb(52, 55, 70)"]
        assert bool(lido["riscos"]) == (nome == "direito"), lido
    assert fracos == [], f"{tela}: o menu some no {tema} ({O_MENU_SE_LE_NO_CLARO}): {fracos}"


def _perto(a, b):
    return all(abs(x - y) <= 1 for x, y in zip(a, b, strict=True))


def _cores_da_sombra(sombra):
    achadas = re.findall(r"rgba?\([^)]*\)|color\(srgb [^)]*\)", sombra or "")
    return [lida[0] for c in achadas if (lida := _cor_css(c)) and lida[1] > 0]


def _o_contorno_errado(cores, fundo, sombra, contornado, falta=()):
    if min(razao_contraste(c, fundo) for c in cores) >= cor_do_plastico.RAZAO_DA_BORDA:
        return "ganhou contorno sem precisar" if contornado else ""
    if falta or not any(razao_contraste(c, fundo) >= 4.5 for c in sombra):
        return f"falta {falta or 'a cor do contorno que se leia'}"
    return ""


def _o_que_some(achados):
    somem, contornados = [], 0
    for a in achados:
        if not a["plastico"].startswith("#") or a["plastico"].lower() == a["forte"].lower():
            continue
        plastico, fundo = _hex_rgb(a["plastico"]), _fundo_composto(a["fundo"])
        lados = [lado for lado, cor in a["lados"] if (c := _cor_css(cor)) and _perto(c[0], plastico)]
        letra = bool(a["letra"]) and not lados and (c := _cor_css(a["letra"])) is not None and _perto(c[0], plastico)
        if not (lados or letra):
            continue
        marca = (a["marca"] or "").split()
        contornados += bool(marca)
        sombra = _cores_da_sombra(a["sombra_da_letra"] if letra else a["sombra"])
        falta = ["letra"] if letra and marca != ["letra"] else [lado for lado in lados if lado not in marca]
        if erro := _o_contorno_errado([plastico], fundo, sombra, marca, falta):
            somem.append(f"{a['onde']} {a['plastico']} sobre {fundo}: {erro}")
    return somem, contornados


O_NOME_CABE_NA_PILULA = "O-NOME-DO-CONTROLE-CABE-NA-PILULA-01"
MEDIR_AS_PILULAS = """(function(casos){
  var j = document.getElementById('mod-janela'); j.parentNode.style.display = 'flex';
  return JSON.stringify(casos.map(function(html){
    j.innerHTML = '<div class="ja-corpo"><div class="ja-agora"><div class="cv-controle">' + html + '</div></div><div></div></div>';
    return [...j.querySelectorAll('.cv-pl')].map(function(p){
      var letras = document.createRange(), nome = p.querySelector('.cv-pl-nome') || p; letras.selectNodeContents(p);
      var caixa = p.getBoundingClientRect(), tinta = letras.getBoundingClientRect(), corte = nome === p ? caixa : nome.getBoundingClientRect();
      return {nome: p.textContent, dica: p.dataset.dica, esquerda: tinta.left - caixa.left, direita: caixa.right - Math.min(tinta.right, corte.right),
              cortado: tinta.right > corte.right + .5, reticencias: nome !== p && getComputedStyle(nome).textOverflow === 'ellipsis',
              largura: caixa.width}})}))})"""


@pytest.mark.parametrize("largura", [1212, 1000])
@pytest.mark.parametrize("tema", ["escuro", "claro"])
def test_o_nome_do_controle_nunca_encosta_na_borda_da_pilula(tema, largura):
    with open(cor_do_plastico.TABELA_DAS_CORES, encoding="utf-8") as f:
        nomes = sorted({linha["nome"] for linha in csv.DictReader(f)}, key=len)
    mesa = [nomes[-1], "Galactic Purple", "White", nomes[-2]]
    casos = [controle_vivo.chips_html(controle_vivo.Vivo(tuple(controle_vivo.ControleDoVivo(i, n, "", "#8866aa")
                                                               for i, n in enumerate(mesa[:k], 1)), 0), "gesto", "mod")
             for k in (1, 2, 3, 4)]
    lido = _no_webkit("07-lancadores.html", [f"{MEDIR_AS_PILULAS}({json.dumps(casos)})"], tema, largura=largura)[0]
    assert [len(c) for c in lido] == [0, 2, 3, 4] and all(p["largura"] > 60 for c in lido for p in c), lido
    pilulas = [p for c in lido for p in c]
    assert any(p["cortado"] for p in pilulas) and not all(p["cortado"] for p in pilulas), pilulas
    erradas = [p for p in pilulas if min(p["esquerda"], p["direita"]) < 9 or p["dica"] != p["nome"]
               or (p["cortado"] and not p["reticencias"])]
    assert erradas == [], f"o nome encosta ou corta sem dizer ({O_NOME_CABE_NA_PILULA}): {erradas}"


def _tons_das_31_cores():
    tons = {}
    with open(cor_do_plastico.TABELA_DAS_CORES, encoding="utf-8") as f:
        for linha in csv.DictReader(f):
            if linha["zona"] == "casca_esq" or linha["id"] not in tons:
                tons[linha["id"]] = cor_do_plastico.tom_para_a_borda(linha["hex"])
    assert len(tons) == 31, sorted(tons)
    return tons


@pytest.mark.parametrize("tema", ["escuro", "claro"])
@pytest.mark.parametrize("tela", TELAS_DO_PLASTICO)
def test_a_borda_do_plastico_de_toda_cor_aparece_nos_dois_temas(tela, tema):
    cores = {i: c for i, c in _tons_das_31_cores().items() if c}
    assert {"white", "astro-bot", "sterling-silver", "starlight-blue", "cosmic-red"} <= set(cores), sorted(cores)
    lido = _no_webkit(tela, [TELAS_DO_PLASTICO[tela] + MEDIR_AS_BORDAS + f"({json.dumps(cores)})"], tema)[0]
    assert lido["raizes"] > 0, f"{tela} não pinta `--plastico` em nada: a régua mediria o vazio"
    somem, brancos = [], 0
    for cor, achados in lido["por_cor"].items():
        assert achados, f"{tela} sem nenhuma borda nem letra na cor do plástico {cor}"
        falta, contornados = _o_que_some(achados)
        somem += [f"{cor}: {f}" for f in falta]
        brancos += contornados if cor == "white" else 0
    assert somem == [], f"a borda do plástico some ({A_BORDA_DO_PLASTICO_APARECE}): {somem[:12]}"
    assert (brancos > 0) == (tema == "claro"), f"o White no {tema} em {tela}: {brancos} contornos"


def test_o_controle_branco_que_chega_ao_jogar_ganha_o_contorno_sem_ninguem_pedir():
    branco = _tons_das_31_cores()["white"]
    trocar = r"""(function(cor){
      var f = document.querySelector('style[data-campo="plastico-css"]');
      f.innerHTML = f.innerHTML.replace(/(data-controle="p1"\]\{--plastico:)[^;]+/, '$1' + cor);
      return JSON.stringify({trocou: f.innerHTML.indexOf(cor) >= 0});
    })(""" + json.dumps(branco) + ")"
    glifos = r"""JSON.stringify(Array.prototype.map.call(
      document.querySelectorAll('[data-controle="p1"] .unico > .desenho > .gl, [data-controle="p1"] .stick > .clique > .gl'),
      function(g){ return getComputedStyle(g).filter; }))"""
    antes, trocou, depois, filtros = _no_webkit(
        "01-jogar.html", [MEDIR_AS_BORDAS + "(null)", trocar, MEDIR_AS_BORDAS + "(null)", glifos], "claro")
    assert trocou["trocou"]

    def marcados(lido):
        return [a["onde"] for a in lido["por_cor"]["vivo"] if a["marca"] and a["dono"] == "p1"]

    assert marcados(antes) == [], marcados(antes)
    vazios = [a["onde"] for lido in (antes, depois) for a in lido["por_cor"]["vivo"]
              if a["marca"] and a["plastico"].lower() == a["forte"].lower()]
    assert vazios == [], f"o lugar vazio, na borda do tema, ganhou contorno: {vazios}"
    somem, contornados = _o_que_some(depois["por_cor"]["vivo"])
    assert somem == [] and contornados >= 4, (somem, marcados(depois))
    assert any(o.startswith("label.aba-ctl") for o in marcados(depois)), marcados(depois)
    assert any(o.startswith("div.stick") for o in marcados(depois)), marcados(depois)
    assert len(filtros) == 3 and all(f.count("drop-shadow") >= 4 for f in filtros), filtros


@pytest.mark.parametrize("tema", ["escuro", "claro"])
@pytest.mark.parametrize(("tela", "vaga", "molde"), [
    ("01-jogar.html", "externos",
     '<div class="ext-cartao"{}><input class="radio-mesa" type="radio" name="mesa" id="c-x1" checked>'
     '<div class="ext-nome">Externo</div></div>'),
    ("08-conexoes.html", "externos-lista", '<div class="ext-linha"{}><span class="ext-nome">Externo</span></div>'),
], ids=["jogar", "conexoes"])
def test_a_borda_do_externo_de_cor_declarada_sai_do_plastico_e_aparece(monkeypatch, tela, vaga, molde, tema):
    branco = a08_conexoes._hex_do_plastico("white")
    assert branco, "o White não tem tom no mapa"
    monkeypatch.setattr(a08_conexoes, "a_declaracao_do_externo",
                        lambda *_a, **_k: {"cor": branco, "cor_nome": "White", "botoes": ""})
    da_borda, _ = a08_conexoes.marcas_do_externo({}, "div")
    assert f"--plastico:{cor_do_plastico.tom_para_a_borda(branco)}" in da_borda, da_borda
    por = r"""(function(html){
      document.querySelector('[data-campo=""" + json.dumps(vaga) + r"""]').innerHTML = html;
      return JSON.stringify({pos: true});
    })(""" + json.dumps(molde.format(da_borda)) + ")"
    _, lido = _no_webkit(tela, [por, MEDIR_AS_BORDAS + "(null)"], tema)
    cartao = [a for a in lido["por_cor"]["vivo"] if a["onde"].startswith(("div.ext-cartao", "div.ext-linha"))]
    assert cartao, f"o cartão do externo de {tela} não pinta a borda com `--plastico`"
    somem, contornados = _o_que_some(cartao)
    assert somem == [], f"a borda do externo some ({A_BORDA_DO_PLASTICO_APARECE}): {somem}"
    assert contornados == (tema == "claro"), (tema, cartao)


A_LINHA_DO_DONO_APARECE = "A-LINHA-DO-DONO-DO-TOM-APARECE-NO-TEMA-CLARO-01"
MEDIR_A_LINHA_DO_DONO = r"""(function(tintas){
"""+CAMADAS+r"""  var tons = Array.prototype.filter.call(document.querySelectorAll('.guia .tom.com-dono'), function(e){ return e.getClientRects().length; });
  var ler = function(){ return tons.map(function(e){ var a = getComputedStyle(e, '::before');
    return {cores: [a.backgroundColor].concat(a.backgroundImage.match(/rgba?\([^)]*\)|color\([^)]*\)/g) || []),
      fundo: camadas(e.parentElement), sombra: a.boxShadow}; }); };
  var por = {};
  Object.keys(tintas).forEach(function(id){
    tons.forEach(function(e){ e.style.setProperty('--dono', tintas[id]); });
    window.__hefContorno(); por[id] = ler(); });
  return JSON.stringify({tons: tons.length, por: por});
})"""


def _a_linha_que_some(lidos):
    somem, contornadas = [], 0
    for t in lidos:
        cores = [c[0] for x in t["cores"] if (c := _cor_css(x)) and c[1] > 0]
        fundo, sombra = _fundo_composto(t["fundo"]), _cores_da_sombra(t["sombra"])
        assert cores, f"a linha do dono não pinta cor nenhuma: {t}"
        contornadas += bool(sombra)
        if erro := _o_contorno_errado(cores, fundo, sombra, sombra):
            somem.append(f"{cores} sobre {fundo}: {erro}")
    return somem, contornadas


@pytest.mark.parametrize("tema", ["escuro", "claro"])
def test_a_linha_do_dono_do_tom_de_toda_cor_aparece_nos_dois_temas(tema):
    from hefesto_dualsense4unix.interface.pacotes.a04_iluminacao import tinta_da_linha

    cores = _tons_das_31_cores()
    nomes = sorted(cores)
    tintas = {}
    for i, nome in enumerate(nomes):
        par = nomes[(i + 1) % len(nomes)]
        tintas[nome] = tinta_da_linha([{"plastico": cores[nome]}])
        tintas[f"{nome}+{par}"] = tinta_da_linha([{"plastico": cores[nome]}, {"plastico": cores[par]}])
    lido = _no_webkit("04-iluminacao.html", [MEDIR_A_LINHA_DO_DONO + f"({json.dumps(tintas)})"], tema)[0]
    assert lido["tons"] > 0, "a Iluminação não mostra tom com dono: a régua mediria o vazio"
    somem, por_cor = [], {}
    for chave, lidos in lido["por"].items():
        falta, por_cor[chave] = _a_linha_que_some(lidos)
        somem += [f"{chave}: {f}" for f in falta]
    assert somem == [], f"a linha do dono do tom some ({A_LINHA_DO_DONO_APARECE}): {somem[:12]}"
    assert por_cor["white"] == lido["tons"] if tema == "claro" else sum(por_cor.values()) == 0, por_cor


O_LED_DO_JOGADOR_SE_LE_EM_TODO_TEMA = "S5-O-LED-DO-JOGADOR-SEGUE-O-TEMA-22-12"
LIMIAR_DO_LED = 3.0
LER_O_LED_E_A_BARRA = r"""(function(){
"""+CAMADAS+r"""  var HEX_DA_BARRA = /#[0-9a-f]{6}/i;
  var leds = Array.prototype.filter.call(document.querySelectorAll('.luzinhas'), function(l){
    return l.getClientRects().length && l.querySelector('rect.on') && l.querySelector('rect:not(.on)'); });
  var barras = Array.prototype.filter.call(document.querySelectorAll('.barra-luz[data-campo="luz-cor"]'), function(b){
    return b.getClientRects().length && HEX_DA_BARRA.test(b.getAttribute('style')); });
  return JSON.stringify({
    leds: leds.map(function(l){ return {aceso: getComputedStyle(l.querySelector('rect.on')).fill,
      apagado: getComputedStyle(l.querySelector('rect:not(.on)')).fill, fundo: camadas(l)}; }),
    barras: barras.map(function(b){ return {cor: getComputedStyle(b).color,
      hex: HEX_DA_BARRA.exec(b.getAttribute('style'))[0]}; })});
})()"""


@pytest.mark.parametrize("tema", ["escuro", "claro"])
@pytest.mark.parametrize("tela", ["01-jogar.html", "04-iluminacao.html"])
def test_o_led_do_jogador_se_le_no_tema_e_a_barra_de_luz_segue_a_propria_cor(tela, tema):
    lido = _no_webkit(tela, [LER_O_LED_E_A_BARRA], tema)[0]
    assert lido["leds"], f"{tela} sem LED do jogador aceso e apagado: a régua mediria o vazio"
    fracos = []
    for led in lido["leds"]:
        aceso, apagado = _cor_css(led["aceso"]), _cor_css(led["apagado"])
        assert aceso and apagado, led
        fundo = _fundo_composto(led["fundo"])
        contra_o_fundo, contra_o_apagado = razao_contraste(aceso[0], fundo), razao_contraste(aceso[0], apagado[0])
        if min(contra_o_fundo, contra_o_apagado) < LIMIAR_DO_LED:
            fracos.append(f"aceso {aceso[0]} apagado {apagado[0]} fundo {fundo}: "
                          f"{contra_o_fundo:.2f}:1 e {contra_o_apagado:.2f}:1")
    assert fracos == [], f"o LED do jogador some no {tema} ({O_LED_DO_JOGADOR_SE_LE_EM_TODO_TEMA}): {fracos}"
    if tela == "01-jogar.html":
        assert lido["barras"], "o Jogar sem a barra de luz com a própria cor"
        for barra in lido["barras"]:
            cor = _cor_css(barra["cor"])[0]
            assert _perto(cor, _hex_rgb(barra["hex"])), (
                f"a barra de luz deixou a própria cor ({barra['hex']}) e pinta {cor}: o LED e a barra são peças diferentes")


@pytest.mark.parametrize("tema", ["escuro", "claro"])
@pytest.mark.parametrize("tela", sorted(p.name for p in onde.PUBLICADO.glob("*.html")))
def test_nenhum_botao_de_nenhuma_aba_e_vermelho(tela, tema):
    lido = _no_webkit(tela, [LER_O_VERMELHO], tema)[0]
    assert lido["botoes"] and not lido["vermelhos"], f"{tela} no {tema}: {lido}"


O_MAPA_LEVA_A_LETRA_DA_CASA = "O-MAPA-DO-CONTROLE-LEVA-A-LETRA-DA-CASA-01"
FACE = re.compile(r"@font-face\s*\{[^{}]*\}")


@pytest.mark.parametrize("tela", sorted(gerar.PAGINAS.values()))
def test_toda_pagina_leva_as_faces_e_as_pilhas_da_casa(tela):
    doc = (onde.PUBLICADO / tela).read_text(encoding="utf-8")
    assert FACE.findall(doc) == FACE.findall(caixa_da_janela.letra_da_casa()), (
        f"{tela} não leva as faces da casa ({O_MAPA_LEVA_A_LETRA_DA_CASA})")
    finos = [face for face in FACE.findall(doc) if "simbolos.ttf" in face and "font-weight:400 500;" not in face]
    assert finos == [], f"{tela} afina o símbolo do texto em negrito ({OS_SIMBOLOS_VEM_COM_O_PRODUTO}): {finos}"
    pilhas = re.findall(r"--(?:f|m|font-[\w-]+):\s*([^;}]+)", "".join(re.findall(r"<style[^>]*>(.*?)</style>", doc, re.S)))
    fora = [p for p in pilhas if not p.startswith(tuple(f"'{nome}'" for nome in caixa_da_janela.LETRAS_DA_CASA))]
    assert fora == [], f"{tela} pede outra letra antes da casa ({O_MAPA_LEVA_A_LETRA_DA_CASA}): {fora}"


OS_BOTOES_HERDAM_A_LETRA = "OS-BOTOES-DA-PAGINA-HERDAM-A-LETRA-DA-CASA-01"
LER_AS_PILHAS = r"""(function(){ var pilhas = {};
  var anota = function(estilo, texto, el){ var p = pilhas[estilo.fontFamily] = pilhas[estilo.fontFamily] || [{}, el.tagName + '.' + el.className];
    Array.from(texto).forEach(function(c){ p[0][c] = 1; }); };
  var andar = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), no;
  while ((no = andar.nextNode())) if (/\S/.test(no.nodeValue) && !no.parentElement.closest('script,style,template,svg'))
    anota(getComputedStyle(no.parentElement), no.nodeValue, no.parentElement);
  document.querySelectorAll('body *:not(script,style,template,svg,svg *)').forEach(function(el){
    if (el.matches('input,select,textarea')) anota(getComputedStyle(el), el.value + (el.placeholder || ''), el);
    ['::before', '::after'].forEach(function(qual){ var estilo = getComputedStyle(el, qual), entre = /^"(.*)"$/.exec(estilo.content);
      if (entre) anota(estilo, entre[1], el); }); });
  return JSON.stringify(Object.keys(pilhas).map(function(k){ return [k, Object.keys(pilhas[k][0]).join(''), pilhas[k][1]]; })); })()"""


def test_o_retratista_acha_o_navegador_de_qualquer_computador(tmp_path, monkeypatch):
    from hefesto_dualsense4unix.interface import olhar

    assert olhar.NAVEGADORES == TELAS.NAVEGADORES
    monkeypatch.setenv("PATH", str(tmp_path))
    pw = SimpleNamespace(chromium=SimpleNamespace(launch=lambda **pedido: pedido["executable_path"]))
    with pytest.raises(SystemExit, match=", ".join(olhar.NAVEGADORES)):
        olhar._navegador(pw)
    (tmp_path / "chromium").touch(0o755)
    assert olhar._navegador(pw) == str(tmp_path / "chromium")


OS_SIMBOLOS_VEM_COM_O_PRODUTO = "OS-SIMBOLOS-DA-TELA-VEM-COM-O-PRODUTO-01"


def _pontos_da_ttf(dados):
    def le(formato, lugar):
        return struct.unpack_from(">" + formato, dados, lugar)

    cmap = next(le("I", 20 + 16 * i)[0] for i in range(le("H", 4)[0]) if dados[12 + 16 * i:16 + 16 * i] == b"cmap")
    pontos = set()
    for i in range(le("H", cmap + 2)[0]):
        sub = cmap + le("I", cmap + 8 + 8 * i)[0]
        if le("H", sub)[0] == 12:
            for k in range(le("I", sub + 12)[0]):
                de, ate, glifo = le("III", sub + 16 + 12 * k)
                pontos.update(c for c in range(de, ate + 1) if glifo + c - de)
        elif le("H", sub)[0] == 4:
            n = le("H", sub + 6)[0] // 2
            for s in range(n):
                ate, de, delta, desvio = (le("H", sub + coluna + 2 * s)[0] for coluna in (14, 16 + 2 * n, 16 + 4 * n, 16 + 6 * n))
                for c in range(de, min(ate, 0xFFFE) + 1):
                    glifo = le("H", sub + 16 + 6 * n + 2 * s + desvio + 2 * (c - de))[0] if desvio else c
                    if glifo and (glifo + delta) & 0xFFFF:
                        pontos.add(c)
    return pontos


def _o_que_cada_letra_da_casa_desenha():
    desenha = defaultdict(set)
    for face in FACE.findall(caixa_da_janela.letra_da_casa()):
        pontos = _pontos_da_ttf((onde.PUBLICADO / re.search(r"url\('([^']+)'", face).group(1)).read_bytes())
        faixa = re.search(r"unicode-range:([^;}]+)", face)
        if faixa:
            pontos &= {int(ponto, 16) for ponto in re.findall(r"U\+(\w+)", faixa.group(1))}
        desenha[re.search(r"font-family:'([^']+)'", face).group(1)] |= pontos
    return desenha


A_LETRA_SEGUE_A_ESCALA = "A-LETRA-DA-TELA-SEGUE-UMA-ESCALA-01"
INTERFACE = RAIZ / "src/hefesto_dualsense4unix/interface"
DEGRAUS = {nome: tokens_do_topo.token_do_topo(nome) for nome in folha_da_casa.ESCALA_DA_LETRA}
COM_O_CANTO = {"aba08.py", "paginas/mapa-do-radio.html", "08-conexoes.html", "mapa-do-radio.html"}
TAMANHO_DE_LETRA = re.compile(r"""font-size\s*:\s*([^;}"'\n]+)|(?<![\w-])font\s*:\s*(?:(?:normal|bold|italic|\d00)\s+)*([^\s;}"'/]+)""")
SEM_NUMERO = re.compile(r"0|inherit")
LER_OS_TAMANHOS = r"""(function(){ var lidos = {};
  document.querySelectorAll('body *:not(script,style,template,option,svg,svg *)').forEach(function(el){
    if (el.matches('input,select,textarea') || [...el.childNodes].some(function(n){ return n.nodeType === 3 && n.nodeValue.trim(); }))
      lidos[getComputedStyle(el).fontSize] = el.tagName + '.' + el.className; });
  return JSON.stringify(lidos); })()"""


def _letras_fora_da_escala(nome, texto):
    fora = []
    for achado in TAMANHO_DE_LETRA.finditer(texto):
        valor = (achado.group(1) or achado.group(2)).removesuffix("!important").strip()
        degrau = re.fullmatch(r"var\(--([\w-]+)\)", valor)
        if degrau and degrau.group(1) in DEGRAUS and (degrau.group(1) != "letra-canto" or nome in COM_O_CANTO):
            continue
        if not SEM_NUMERO.fullmatch(valor):
            fora.append(f"{nome}:{texto.count(chr(10), 0, achado.start()) + 1} {valor}")
    return fora


def test_toda_letra_da_tela_sai_da_escala_do_tema():
    assert [float(v.removesuffix("px")) for v in DEGRAUS.values()] == [11, 12, 13, 15, 18, 24, 28]
    assert float(DEGRAUS["letra-1"].removesuffix("px")) == folha_da_casa.LETRA_MINIMA_PX
    avulsas = [onde.PUBLICADO / tela for tela in gerar.PAGINAS.values()]
    fontes = [f for f in sorted(INTERFACE.rglob("*")) if f.suffix in {".py", ".css", ".js", ".html"} and f not in avulsas]
    fora = [letra for f in fontes
            for letra in _letras_fora_da_escala(f.relative_to(INTERFACE).as_posix(), f.read_text(encoding="utf-8"))]
    docs = {tela: (onde.PUBLICADO / tela).read_text(encoding="utf-8")
            for tela in {*gerar.PAGINAS.values(), "mapa-do-radio.html"}}
    for tela, doc in {**docs, "a página da extensão": desenho_da_experimental.documento_da_pagina("")}.items():
        fora += _letras_fora_da_escala(tela, doc)
        fora += [f"{tela} sem o --{nome}" for nome, valor in DEGRAUS.items() if f"--{nome}:{valor};" not in doc]
    assert fora == [], f"letra fora da escala do tema ({A_LETRA_SEGUE_A_ESCALA}): {fora}"


@pytest.mark.parametrize("tela", sorted(gerar.PAGINAS.values()))
def test_todo_texto_de_toda_pagina_se_desenha_com_as_fontes_da_casa(tela):
    desenha = _o_que_cada_letra_da_casa_desenha()
    lido, tamanhos = _no_webkit(tela, [LER_AS_PILHAS, LER_OS_TAMANHOS], letra_da_gtk="Noto Serif 14")
    escala = {valor for nome, valor in DEGRAUS.items() if nome != "letra-canto" or tela in COM_O_CANTO}
    soltos = {px: quem for px, quem in tamanhos.items() if px not in {*escala, "0px"}}
    assert tamanhos and soltos == {}, f"{tela} desenha letra fora da escala ({A_LETRA_SEGUE_A_ESCALA}): {soltos}"
    fora, sem_desenho = [], []
    for pilha, letras, quem in lido:
        nomes = [nome.strip(" '\"") for nome in pilha.split(",")]
        tem = set().union(*(desenha.get(nome, ()) for nome in nomes))
        falta = "".join(sorted(c for c in letras if unicodedata.category(c)[0] not in "ZC" and (ord(c) not in tem or ord(c) >= 0x1F000)))
        if nomes[0] not in desenha:
            fora.append(f"{quem} [{pilha}]")
        elif falta:
            sem_desenho.append(f"{quem} [{pilha}] {falta}")
    assert lido and fora == [], f"{tela} tem texto na letra do sistema ({OS_BOTOES_HERDAM_A_LETRA}): {fora}"
    assert sem_desenho == [], f"{tela} mostra símbolo que nenhuma fonte embarcada desenha ({OS_SIMBOLOS_VEM_COM_O_PRODUTO}): {sem_desenho}"


AS_DICAS_NA_CAIXA_DA_CASA = "AS-DICAS-DA-TELA-SAEM-NA-CAIXA-DA-CASA-01"
DICA_DO_SISTEMA = re.compile(r"""(?<![\w-])title=\\?["']|data-hef-atributo=["']title|(?<!\bdocument)\.title\s*=(?!=)""")
LER_AS_DICAS = r"""(function(){
  var quem = function(el){ return el.outerHTML.replace(/\s+/g, ' ').slice(0, 160); }, nome = function(el){
    var de = document.getElementById(el.getAttribute('aria-labelledby')), rotulos = [...(el.labels || [])];
    return [el, de].concat(rotulos).map(function(x){ return x ? x.textContent : ''; }).join(' ') + (el.getAttribute('aria-label') || '') + (el.placeholder || ''); };
  return JSON.stringify({
    preta: [...document.querySelectorAll('[title]:not(svg *, option)')].map(quem),
    muda: [...document.querySelectorAll('a[href],button,input:not([type=hidden]),select,textarea,summary,[tabindex],[role=button]')]
      .filter(function(el){ return !el.closest('[hidden],[aria-hidden=true]') && getComputedStyle(el).display !== 'none' && !/[\p{L}\p{N}+\u2212]/u.test(nome(el)); }).map(quem)}); })()"""


def test_nenhum_gerador_escreve_a_dica_do_sistema():
    fontes = [f for f in sorted(INTERFACE.rglob("*")) if f.suffix in {".py", ".js", ".html"}
              and f not in [onde.PUBLICADO / tela for tela in gerar.PAGINAS.values()]]
    fora = [f"{f.relative_to(INTERFACE)}:{texto.count(chr(10), 0, a.start()) + 1}" for f in fontes
            for texto in [f.read_text(encoding="utf-8")] for a in DICA_DO_SISTEMA.finditer(texto)
            if not texto.startswith("<option", texto.rfind("<", 0, a.start()))]
    assert fora == [], f"dica fora da caixa da casa ({AS_DICAS_NA_CAIXA_DA_CASA}): {fora}"


@pytest.mark.parametrize("tela", sorted({*gerar.PAGINAS.values(), "mapa-do-radio.html"}))
def test_toda_dica_sai_na_caixa_da_casa_e_todo_botao_tem_nome(tela):
    from hefesto_dualsense4unix.interface import hefesto_vivo

    caixa = "(function(){ %s; return JSON.stringify(getComputedStyle(document.getElementById('hef-dica')).fontFamily); })()"
    lido, letra = _no_webkit(tela, [LER_AS_DICAS, caixa.replace("%s", hefesto_vivo.DICA_DA_CASA)], letra_da_gtk="Noto Serif 14")
    assert lido == {"preta": [], "muda": []}, f"{tela} ({AS_DICAS_NA_CAIXA_DA_CASA}): {lido}"
    assert "Space Grotesk" in letra, f"{tela} ({AS_DICAS_NA_CAIXA_DA_CASA}): a caixa da dica sai em {letra}"


def test_a_dica_dentro_do_que_se_clica_segue_o_dono():
    chips = a06_navegacao.chips_de_quem_navega([{"nome": f"Controle {n}", "pref": f"p{n}"} for n in range(1, 5)])
    por = f"document.querySelector('.ac-chips').innerHTML = {json.dumps(chips)}; '0'"
    ler = """(function(){ return JSON.stringify([...document.querySelectorAll('.ac-chips .nm[data-dica], label[for] .carga[data-dica]')].map(function(el){
      return [getComputedStyle(el).cursor === getComputedStyle(el.parentElement).cursor, el.closest('.chip') ? [el.tabIndex, el.closest('.chip').tabIndex] : null]; })); })()"""
    assert _no_webkit("06-navegacao.html", [por, ler])[1] == [[True, [-1, 0]]] * 4, AS_DICAS_NA_CAIXA_DA_CASA
    cargas = _no_webkit("01-jogar.html", [ler])[0]
    assert cargas and all(segue for segue, _ in cargas), (AS_DICAS_NA_CAIXA_DA_CASA, cargas)
    sem = "(function(){ var e = document.querySelector('label[for] .carga[data-dica]'); window.carga = e; var antes = e.tabIndex; e.removeAttribute('data-dica'); return String(antes); })()"
    assert _no_webkit("01-jogar.html", [sem, "String(window.carga.tabIndex)"]) == [0, -1], AS_DICAS_NA_CAIXA_DA_CASA


O_ESPECTRO_DIZ_O_CANAL = r"""(function(){ %s;
  var faixa = document.querySelector('.ar-linha[data-tipo=controle] .ar-faixa[data-mhz]'), casa = window.__hefDica, lido = [];
  faixa.children[29].dispatchEvent(new MouseEvent('mouseover', {bubbles: true}));
  lido.push(faixa.dataset.dica, document.querySelectorAll('.ar-faixa i[data-dica], .ar-faixa i[title]').length);
  ['ArrowRight', 'ArrowLeft', 'ArrowLeft'].forEach(function(tecla){ faixa.dispatchEvent(new KeyboardEvent('keydown', {key: tecla, bubbles: true})); lido.push(faixa.dataset.dica, casa.texto()); });
  return JSON.stringify(lido); })()"""


def test_o_espectro_tem_uma_dica_so_que_segue_o_ponteiro_e_as_setas():
    from hefesto_dualsense4unix.interface import hefesto_vivo

    canal, sem_atributo, *pelas_setas = _no_webkit("08-conexoes.html", [O_ESPECTRO_DIZ_O_CANAL.replace("%s", hefesto_vivo.DICA_DA_CASA)])[0]
    assert canal.startswith("Canal 29 · 2431 MHz · ") and sem_atributo == 0
    ditos = [dica.split(" · ")[0] for dica in pelas_setas]
    assert ditos == [f"Canal {n}" for n in (30, 30, 29, 29, 28, 28)], (AS_DICAS_NA_CAIXA_DA_CASA, pelas_setas)
