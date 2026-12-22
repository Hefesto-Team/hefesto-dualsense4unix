import ast
import hashlib
import importlib.util
import json
import math
import os
import re
import shutil
import stat
import subprocess
import sys
import zipfile
from collections import defaultdict
from itertools import pairwise
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from tests.conftest import recolhe_a_pagina
from hefesto_dualsense4unix.core import modos
from hefesto_dualsense4unix.core.nomes_dos_botoes import PECA_DO_BOTAO

RAIZ = Path(__file__).resolve().parents[2]
_MOLDE = importlib.util.spec_from_file_location("pacote_de_design", RAIZ / "scripts" / "pacote_de_design.py")
PACOTE = importlib.util.module_from_spec(_MOLDE)
_MOLDE.loader.exec_module(PACOTE)

CSS = ":root {\n  --fundo: #101010;\n  --texto: #eeeeee;\n}\nbody { color: var(--texto); }\n"
LOGO = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 8 8"><rect width="8" height="8" fill="#101010"/></svg>\n'
VARIAVEIS = "variaveis/cores.escuro.json"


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


def _exportado(tmp_path):
    raiz = _arvore(tmp_path)
    return raiz, PACOTE.exportar(raiz, tmp_path / "saida", partes=PARTES)


def _abrir(arquivo_zip, pasta):
    with zipfile.ZipFile(arquivo_zip) as aberto:
        aberto.extractall(pasta)
    return pasta / "hefesto-design-1.2.3"


def _fechar(pasta, arquivo_zip, extras=()):
    with zipfile.ZipFile(arquivo_zip, "w") as fechado:
        for arquivo in sorted(p for p in pasta.rglob("*") if p.is_file()):
            fechado.write(arquivo, f"{pasta.name}/{arquivo.relative_to(pasta).as_posix()}")
        for nome, corpo in extras:
            fechado.writestr(nome, corpo)
    return arquivo_zip


def test_o_manifesto_traz_o_sha256_de_cada_arquivo_do_pacote(tmp_path):
    _, arquivo_zip = _exportado(tmp_path)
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
    raiz, arquivo_zip = _exportado(tmp_path)
    antes = _retrato(raiz)
    assert PACOTE.importar(raiz, arquivo_zip, aplicar=True, partes=PARTES) == ([], [])
    assert PACOTE.importar(raiz, _abrir(arquivo_zip, tmp_path / "aberto"), aplicar=True, partes=PARTES) == ([], [])
    assert _retrato(raiz) == antes


def test_a_cor_trocada_no_json_muda_so_aquele_token(tmp_path):
    raiz, arquivo_zip = _exportado(tmp_path)
    pasta = _abrir(arquivo_zip, tmp_path / "aberto")
    variaveis = pasta / VARIAVEIS
    variaveis.write_text(variaveis.read_text(encoding="utf-8").replace("#101010", "#202a3b"), encoding="utf-8")
    devolvido = _fechar(pasta, tmp_path / "devolvido.zip", extras=[("__MACOSX/._x", b"x")])
    antes = _retrato(raiz)
    no_pacote, mudancas = PACOTE.importar(raiz, devolvido, aplicar=True, partes=PARTES)
    assert no_pacote == [f"mudou no pacote: {VARIAVEIS}"]
    assert mudancas == ["--fundo: #101010 -> #202a3b"]
    depois = _retrato(raiz)
    assert {k for k in antes if antes[k] != depois[k]} == {"src/estilo.css"}
    assert depois["src/estilo.css"].decode() == CSS.replace("--fundo: #101010", "--fundo: #202a3b")


@pytest.mark.parametrize("nome", [
    "hefesto-design-1.2.3/../../fora.json",
    "hefesto-design-1.2.3/variaveis/../../../fora.json",
    "/ABS/fora.json",
    "hefesto-design-1.2.3/variaveis\\..\\..\\fora.json",
])
def test_o_caminho_que_sai_do_pacote_e_recusado(tmp_path, nome):
    raiz, arquivo_zip = _exportado(tmp_path)
    pasta = _abrir(arquivo_zip, tmp_path / "aberto")
    devolvido = _fechar(pasta, tmp_path / "devolvido.zip", extras=[(nome.replace("/ABS", str(tmp_path)), b"{}")])
    with pytest.raises(PACOTE.PacoteRecusado, match="fora do pacote"):
        PACOTE.importar(raiz, devolvido, aplicar=True, partes=PARTES)
    assert not list(tmp_path.rglob("fora.json"))


def test_o_atalho_no_pacote_e_recusado(tmp_path):
    raiz, arquivo_zip = _exportado(tmp_path)
    pasta = _abrir(arquivo_zip, tmp_path / "aberto")
    devolvido = _fechar(pasta, tmp_path / "devolvido.zip")
    with zipfile.ZipFile(devolvido, "a") as fechado:
        info = zipfile.ZipInfo("hefesto-design-1.2.3/marca/logo/atalho.svg")
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        fechado.writestr(info, str(raiz / "assets/logo.svg"))
    with pytest.raises(PACOTE.PacoteRecusado, match="atalho"):
        PACOTE.importar(raiz, devolvido, aplicar=True, partes=PARTES)
    (pasta / "marca/logo/atalho.svg").symlink_to(raiz / "assets/logo.svg")
    with pytest.raises(PACOTE.PacoteRecusado, match="atalho"):
        PACOTE.importar(raiz, pasta, aplicar=True, partes=PARTES)


@pytest.mark.parametrize("nome", ["marca/solta.svg", "rodar.sh", "variaveis"])
def test_o_arquivo_fora_do_layout_e_recusado(tmp_path, nome):
    raiz, arquivo_zip = _exportado(tmp_path)
    pasta = _abrir(arquivo_zip, tmp_path / "aberto")
    devolvido = _fechar(pasta, tmp_path / "devolvido.zip", extras=[(f"hefesto-design-1.2.3/{nome}", b"x")])
    antes = _retrato(raiz)
    with pytest.raises(PACOTE.PacoteRecusado, match="fora do layout"):
        PACOTE.importar(raiz, devolvido, aplicar=True, partes=PARTES)
    assert _retrato(raiz) == antes


def test_sem_aplicar_nada_se_escreve(tmp_path, monkeypatch, capsys):
    raiz, arquivo_zip = _exportado(tmp_path)
    pasta = _abrir(arquivo_zip, tmp_path / "aberto")
    variaveis = pasta / VARIAVEIS
    variaveis.write_text(variaveis.read_text(encoding="utf-8").replace("#eeeeee", "#fafafa"), encoding="utf-8")
    (pasta / "marca/logo/hefesto-logo.svg").write_text(LOGO.replace("8", "9"), encoding="utf-8")
    devolvido = _fechar(pasta, tmp_path / "devolvido.zip")
    monkeypatch.setattr(PACOTE, "carregar_partes", lambda sem_telas=False: PARTES)
    antes = _retrato(raiz)
    assert PACOTE._principal(["--raiz", str(raiz), "importar", str(devolvido)]) == 0
    saida = capsys.readouterr().out
    assert "--texto: #eeeeee -> #fafafa" in saida and "logo: assets/logo.svg" in saida and "--aplicar" in saida
    assert _retrato(raiz) == antes
    assert PACOTE._principal(["--raiz", str(raiz), "importar", str(devolvido), "--aplicar"]) == 0
    assert _retrato(raiz) != antes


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


def test_a_recusa_de_uma_parte_nao_deixa_nenhuma_outra_escrever(tmp_path, monkeypatch, capsys):
    raiz, arquivo_zip = _exportado(tmp_path)
    pasta = _abrir(arquivo_zip, tmp_path / "aberto")
    (pasta / "marca/logo/hefesto-logo.svg").write_text(LOGO.replace("8", "9"), encoding="utf-8")
    devolvido = _fechar(pasta, tmp_path / "devolvido.zip")
    antes = _retrato(raiz)
    for partes in ([(MarcaDeMentira, "marca/"), (RecusaDeMentira, "variaveis/")],
                   [(MarcaDeMentira, "marca/"), (QuebraDeMentira, "variaveis/")]):
        with pytest.raises(PACOTE.PacoteRecusado):
            PACOTE.importar(raiz, devolvido, aplicar=True, partes=partes)
        monkeypatch.setattr(PACOTE, "carregar_partes", lambda sem_telas=False, p=partes: p)
        assert PACOTE._principal(["--raiz", str(raiz), "importar", str(devolvido), "--aplicar"]) == 2
        assert "recusado" in capsys.readouterr().err
    assert _retrato(raiz) == antes


def test_o_pacote_nao_nasce_dentro_da_arvore(tmp_path):
    raiz = _arvore(tmp_path)
    with pytest.raises(PACOTE.PacoteRecusado, match="fora da árvore"):
        PACOTE.exportar(raiz, raiz / "saida", partes=PARTES)
    assert not (raiz / "saida").exists()


def test_o_item_que_a_parte_poe_fora_do_layout_e_recusado(tmp_path):
    raiz = _arvore(tmp_path)

    class Torta(MarcaDeMentira):
        @staticmethod
        def exportar(raiz, destino):
            (destino / "marca").mkdir(parents=True, exist_ok=True)
            (destino / "marca/logo.svg").write_text(LOGO, encoding="utf-8")
            return [{"caminho": "marca/logo.svg", "tipo": "logo", "origem": "assets/logo.svg", "figma": "x"}]

    with pytest.raises(PACOTE.PacoteRecusado, match="fora do layout"):
        PACOTE.exportar(raiz, tmp_path / "saida", partes=[(Torta, "marca/")])


def _primeira_cor(no):
    if isinstance(no, dict):
        if no.get("$type") == "color" and "$value" in no:
            return no
        for filho in no.values():
            achada = _primeira_cor(filho)
            if achada is not None:
                return achada
    return None


OS_DESENHOS_NASCEM_NOSSOS = "D-2112-OS-DESENHOS-DOS-CONTROLES-NASCEM-NOSSOS"
PASTA = RAIZ / "assets" / "control-svg"
SVG = "{http://www.w3.org/2000/svg}"
if str(RAIZ / "scripts") not in sys.path:
    sys.path.insert(0, str(RAIZ / "scripts"))
_MOLDE_DA_MARCA = importlib.util.spec_from_file_location("design_marca", RAIZ / "scripts" / "design_marca.py")
MARCA = importlib.util.module_from_spec(_MOLDE_DA_MARCA)
_MOLDE_DA_MARCA.loader.exec_module(MARCA)

PROIBIDOS = ("mask", "clipPath", "foreignObject", "image", "script", "linearGradient", "radialGradient",
             "pattern", "text", "tspan")
A_LETRA_SO_EM_CURVA = "D-2112-A-LETRA-DO-DESENHO-SO-EM-CURVA"
O_8BITDO_SEM_ZL_E_ZR_DESENHADOS = {("8bitdo", "zl"), ("8bitdo", "zr")}
DIRECIONAL = ("dpad_up", "dpad_right", "dpad_down", "dpad_left")
modos = importlib.import_module("hefesto_dualsense4unix.core.modos")
PECA_DO_BOTAO = importlib.import_module("hefesto_dualsense4unix.core.nomes_dos_botoes").PECA_DO_BOTAO
DO_DUALSENSE = tuple(sorted(set(PECA_DO_BOTAO.values())))
BOTOES_DE_CADA_MAPA = {
    "Sony-dualsense.svg": DO_DUALSENSE,
    "dualsense-edge.svg": (*DO_DUALSENSE, "fn_l", "fn_r", "back_l", "back_r"),
    "xbox.svg": ("a", "b", "x", "y", "lb", "rb", "lt", "rt", "view", "menu", "share", "xbox",
                 "stick_l", "stick_r", *DIRECIONAL),
    "steam.svg": ("a", "b", "x", "y", "l1", "r1", "l2", "r2", "l4", "l5", "r4", "r5", "view", "menu",
                  "steam", "quick", "trackpad_l", "trackpad_r", "stick_l", "stick_r", *DIRECIONAL),
    "nintendo-pro.svg": ("a", "b", "x", "y", "l", "r", "zl", "zr", "minus", "plus", "home", "capture",
                         "stick_l", "stick_r", *DIRECIONAL),
    "generico.svg": ("south", "east", "west", "north", "tl", "tr", "tl2", "tr2", "select", "start",
                     "mode", "stick_l", "stick_r", *DIRECIONAL),
}


def _desenhos() -> list[Path]:
    return sorted(PASTA.glob("*.svg"))


def fora_do_contrato(texto: str) -> list[str]:
    raiz = ET.fromstring(texto.encode("utf-8"))
    achados = []
    if not raiz.get("viewBox"):
        achados.append("sem viewBox")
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


def _citados_na_aba08() -> set[str]:
    arvore = ast.parse((RAIZ / "src/hefesto_dualsense4unix/interface/aba08.py").read_text(encoding="utf-8"))
    nomes = set()
    for no in arvore.body:
        alvo = no.targets[0] if isinstance(no, ast.Assign) else getattr(no, "target", None)
        if getattr(alvo, "id", "") in ("ARTE_DOS_EXTERNOS", "_ARTE_DO_ACIONADOR"):
            nomes |= set(ast.literal_eval(no.value).values())
    return nomes


@pytest.mark.parametrize("arquivo", _desenhos(), ids=lambda p: p.name)
def test_todo_desenho_cumpre_o_contrato(arquivo: Path) -> None:
    assert fora_do_contrato(arquivo.read_text(encoding="utf-8")) == []


def test_todo_desenho_citado_pelo_produto_existe() -> None:
    citados = {m.silhueta[0] for m in modos.MODOS} | _citados_na_aba08()
    assert len(citados) >= 8
    assert sorted(n for n in citados if not (PASTA / n).is_file()) == []


@pytest.mark.parametrize("arquivo", sorted(BOTOES_DE_CADA_MAPA))
def test_cada_controle_do_mapa_tem_uma_peca_por_botao(arquivo: str) -> None:
    raiz = ET.fromstring((PASTA / arquivo).read_bytes())
    pecas = {el.get("data-entrada"): el for el in raiz.iter() if el.get("data-entrada")}
    assert sorted(set(BOTOES_DE_CADA_MAPA[arquivo]) - set(pecas)) == []
    for entrada in BOTOES_DE_CADA_MAPA[arquivo]:
        assert any("peca" in (filho.get("class") or "").split() for filho in pecas[entrada]), entrada


AS_LETRAS_FICAM_NO_CENTRO = "AS-LETRAS-DOS-BOTOES-FICAM-NO-CENTRO-01"
FOLGA_DO_CENTRO = 0.12
AS_LETRAS_DO_DUALSENSE_FICAM_NO_CENTRO = "AS-LETRAS-DO-DUALSENSE-FICAM-NO-CENTRO-01"
LETRAS_DE_CADA_DESENHO = {"xbox.svg": 4, "nintendo-pro.svg": 6, "steam.svg": 6, "Sony-dualsense.svg": 6,
                          "dualsense-edge.svg": 6}
_TRANSFORMACAO = re.compile(r"(\w+)\s*\(([^)]*)\)")
_PASSO = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def _arco(x1, y1, rx, ry, giro, grande, horario, x2, y2) -> list[tuple[float, float]]:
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


def _contornos(d: str) -> list[list[tuple[float, float]]]:
    passos = _PASSO.findall(d)
    contornos: list[list[tuple[float, float]]] = [[(0.0, 0.0)]]
    x = y = inicio_x = inicio_y = 0.0
    alca = None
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
        n = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7}[nome]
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
            cmd, alca = ("l" if rel else "L"), None
            continue
        if nome in "LHV":
            pontos = [(v[0], v[1])]
            alca = None
        elif nome == "A":
            pontos = _arco(x, y, *v[:5], *v[5:])
            alca = None
        else:
            if nome in "CS":
                c1 = v[:2] if nome == "C" else ([2 * x - alca[0], 2 * y - alca[1]] if alca else [x, y])
                c2, fim = v[-4:-2], v[-2:]
            else:
                q = v[:2] if nome == "Q" else ([2 * x - alca[0], 2 * y - alca[1]] if alca else [x, y])
                fim = v[-2:]
                c1 = [x + 2 / 3 * (q[0] - x), y + 2 / 3 * (q[1] - y)]
                c2 = [fim[0] + 2 / 3 * (q[0] - fim[0]), fim[1] + 2 / 3 * (q[1] - fim[1])]
            pontos = [((1 - t) ** 3 * x + 3 * (1 - t) ** 2 * t * c1[0] + 3 * (1 - t) * t * t * c2[0] + t**3 * fim[0],
                       (1 - t) ** 3 * y + 3 * (1 - t) ** 2 * t * c1[1] + 3 * (1 - t) * t * t * c2[1] + t**3 * fim[1])
                      for t in (k / 32 for k in range(1, 33))]
            alca = c2 if nome in "CS" else q
        contornos[-1] += pontos
        x, y = v[-2:]
    return [c for c in contornos if len(c) > 1]


def _vezes(a: tuple, b: tuple) -> tuple:
    return (a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1], a[0] * b[2] + a[2] * b[3],
            a[1] * b[2] + a[3] * b[3], a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5])


def _matriz(texto: str | None) -> tuple:
    m = (1, 0, 0, 1, 0, 0)
    for nome, args in _TRANSFORMACAO.findall(texto or ""):
        v = [float(n) for n in _PASSO.findall(args)]
        if nome == "rotate":
            cos, sen = math.cos(math.radians(v[0])), math.sin(math.radians(v[0]))
            x, y = [*v[1:], 0, 0][:2]
            passo = (cos, sen, -sen, cos, x - cos * x + sen * y, y - sen * x - cos * y)
        elif nome == "translate":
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


def _contornos_da_forma(el) -> list[list[tuple[float, float]]]:
    nome = el.tag[len(SVG):]

    def n(atributo: str) -> float:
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


def _caixa(contornos) -> tuple[float, float, float, float]:
    xs, ys = [x for c in contornos for x, _ in c], [y for c in contornos for _, y in c]
    return min(xs), min(ys), max(xs), max(ys)


def _arestas(contornos, y0: float, y1: float) -> list[tuple[float, float, float, float]]:
    return [(xa, ya, xb, yb) for c in contornos for (xa, ya), (xb, yb) in zip(c, c[1:] + c[:1], strict=True)
            if max(ya, yb) >= y0 and min(ya, yb) <= y1]


def _cortes(arestas, y: float) -> list[tuple[float, int]]:
    return [(xa + (y - ya) * (xb - xa) / (yb - ya), 1 if yb > ya else -1) for xa, ya, xb, yb in arestas
            if (ya <= y) != (yb <= y)]


def _dentro(cortes, x: float, par: bool) -> bool:
    antes = [sinal for corte, sinal in cortes if corte < x]
    return len(antes) % 2 == 1 if par else sum(antes) != 0


def _letras_nos_botoes(arquivo: Path) -> tuple[list[tuple[str, float]], list[int]]:
    raiz = ET.fromstring(arquivo.read_bytes())
    pai = {filho: no for no in raiz.iter() for filho in no}
    ordem = {el: k for k, el in enumerate(raiz.iter())}

    def subindo(el):
        while el is not None:
            yield el
            el = pai.get(el)

    def herdado(el, nome: str, padrao: str) -> str:
        for no in subindo(el):
            estilo = re.search(rf"(?:^|;)\s*{nome}\s*:\s*([^;]+)", no.get("style") or "")
            if estilo or no.get(nome):
                return (estilo.group(1) if estilo else no.get(nome)).strip()
        return padrao

    def matriz_de(el) -> tuple:
        m = (1, 0, 0, 1, 0, 0)
        for no in subindo(el):
            m = _vezes(_matriz(no.get("transform")), m)
        return m

    def levar(m, pontos) -> list[tuple[float, float]]:
        return [(m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]) for x, y in pontos]

    def no_desenho(el) -> list[list[tuple[float, float]]]:
        return [levar(matriz_de(el), c) for c in _contornos_da_forma(el)]

    def centro(caixa) -> tuple[float, float]:
        return (caixa[0] + caixa[2]) / 2, (caixa[1] + caixa[3]) / 2

    def pinta(el) -> bool:
        return (el.tag in _FORMAS and el.get("class") != "letra" and herdado(el, "fill", "#000") != "none"
                and not any(no.tag in _FORA_DA_TELA for no in subindo(el)))

    def janela(peca, m) -> tuple[float, float]:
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
def test_a_letra_de_cada_botao_fica_no_centro_da_tinta(arquivo: Path) -> None:
    medidas, sem_botao = _letras_nos_botoes(arquivo)
    assert sem_botao == []
    assert len(medidas) >= LETRAS_DE_CADA_DESENHO.get(arquivo.name, 0)
    assert [(ident, round(desvio, 3)) for ident, desvio in medidas if desvio > FOLGA_DO_CENTRO] == []


O_XBOX_TEM_ICONE_NOS_BOTOES_DE_SISTEMA = "O-XBOX-GANHA-ICONE-SIMPLES-NOS-BOTOES-DE-SISTEMA"
OS_BOTOES_DE_SISTEMA_DO_XBOX = ("xbox", "view", "menu", "share")


def test_cada_botao_de_sistema_do_xbox_tem_um_icone_no_centro_da_tinta() -> None:
    medidas, sem_botao = _letras_nos_botoes(PASTA / "xbox.svg")
    assert sem_botao == []
    assert {botao: [i for i, _ in medidas].count(botao) for botao in OS_BOTOES_DE_SISTEMA_DO_XBOX} == dict.fromkeys(
        OS_BOTOES_DE_SISTEMA_DO_XBOX, 1)
    assert [(i, round(d, 3)) for i, d in medidas if i in OS_BOTOES_DE_SISTEMA_DO_XBOX and d > FOLGA_DO_CENTRO] == []


def test_o_acionador_acha_a_peca_de_cada_botao_pelo_id() -> None:
    from hefesto_dualsense4unix.interface import aba08
    from hefesto_dualsense4unix.interface.pacotes.a08_conexoes import (
        ENTRADAS_DO_MODELO,
        O_DPAD_INTEIRO,
        PREFIXO_DA_PECA,
    )

    for modelo in ("pro", "8bitdo"):
        raiz = ET.fromstring(aba08._desenho_do_modelo(modelo).encode("utf-8"))
        por_id = {el.get("id"): el for el in raiz.iter() if el.get("id")}
        for entrada, _ in ENTRADAS_DO_MODELO[modelo].values():
            alvo = O_DPAD_INTEIRO.get(modelo, entrada) if entrada.startswith("dpad") else entrada
            peca = por_id.get(PREFIXO_DA_PECA[modelo] + alvo)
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


def test_o_icone_da_lista_da_conexoes_e_o_desenho_reduzido_sem_id_repetido() -> None:
    from hefesto_dualsense4unix.interface import aba08

    for ident in aba08.ARTE_DOS_EXTERNOS:
        simbolo = re.search(rf'<symbol id="{ident}".*?</symbol>', aba08.SPRITE_DOS_EXTERNOS, re.S).group(0)
        sobra = re.findall(r'\sid="[^"]+"|class="(?:miolo|letra)"', simbolo)[1:]
        if ident in AINDA_SAO_O_MAPA_INTEIRO:
            assert sobra, f"{ident} saiu reduzido: saia da lista"
            continue
        assert sobra == [], ident


def test_o_pacote_do_desenho_sai_sem_filtro_e_o_filtro_volta_na_importacao(tmp_path: Path) -> None:
    com_filtro = [p for p in _desenhos() if "<filter" in p.read_text(encoding="utf-8")]
    assert com_filtro
    for origem in com_filtro:
        falhas: list[str] = []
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


def test_a_silhueta_da_jogar_tem_so_o_traco_na_cor_do_texto() -> None:
    from hefesto_dualsense4unix.interface import aba01

    for modo in modos.MODOS:
        chip = aba01.silhueta(modo.chave)
        assert "currentColor" in chip, modo.chave
        assert re.findall(r'(?:fill|stroke)="#[0-9a-fA-F]+', chip) == [], modo.chave
        assert re.findall(r"\sid=|filter|<text|<title|opacity=\"0\"", chip) == [], modo.chave
        letras = re.findall(r'<path class="letra"[^>]*\sd="([^"]+)"', (PASTA / modo.silhueta[0]).read_text(encoding="utf-8"))
        assert [d for d in letras if d in chip] == [], modo.chave

def _trocar_a_cor(token):
    if isinstance(token["$value"], dict):
        token["$value"] = {**token["$value"], "hex": "#123457", "components": [0.0706, 0.2039, 0.3412]}
    else:
        token["$value"] = "#123457" if token["$value"].lower() != "#123457" else "#654321"


def test_as_partes_da_arvore_vao_e_voltam_sem_mudar_nada(tmp_path):
    partes = PACOTE.carregar_partes(sem_telas=True)
    for modulo, _ in partes:
        assert callable(modulo.exportar) and callable(modulo.importar), modulo.__name__
    arquivo_zip = PACOTE.exportar(RAIZ, tmp_path / "saida", partes=partes)
    assert PACOTE.importar(RAIZ, arquivo_zip, aplicar=False, partes=partes) == ([], [])
    pasta = tmp_path / "saida" / arquivo_zip.stem
    for arquivo in sorted((pasta / "variaveis").rglob("*.json")):
        corpo = json.loads(arquivo.read_text(encoding="utf-8"))
        token = _primeira_cor(corpo)
        if token is not None:
            _trocar_a_cor(token)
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
    subprocess.run(
        ["bash", str(RAIZ / "scripts" / "gerar_icones.sh"), "--check"],
        env={**os.environ, "TMPDIR": str(pasta)},
        capture_output=True,
        timeout=120,
    )
    assert sorted(p.name for p in pasta.iterdir()) == []


def _svgs_versionados() -> list[Path]:
    nomes = subprocess.run(
        ["git", "ls-files", "*.svg"], cwd=RAIZ, capture_output=True, text=True, check=True
    ).stdout.split()
    return [RAIZ / nome for nome in nomes if (RAIZ / nome).is_file()]


def _repetidos(resumo) -> list[list[str]]:
    grupos = defaultdict(list)
    for arquivo in _svgs_versionados():
        grupos[hashlib.md5(resumo(arquivo)).hexdigest()].append(arquivo.relative_to(RAIZ).as_posix())
    return [grupo for grupo in grupos.values() if len(grupo) > 1]


def test_nenhum_svg_versionado_tem_copia():
    copias = _repetidos(lambda arquivo: arquivo.read_bytes())
    assert not copias, f"desenho repetido: {copias}"


def test_nenhum_svg_versionado_e_copia_com_outra_cor():
    copias = _repetidos(
        lambda arquivo: re.sub(r"#[0-9a-fA-F]{3,8}\b", "#cor", arquivo.read_text(encoding="utf-8")).encode())
    assert not copias, f"desenho repetido com outra cor: {copias}"


def test_todo_job_do_ci_que_roda_a_suite_tem_o_rsvg_convert_que_o_desenho_chama() -> None:
    import yaml

    jobs = yaml.safe_load((RAIZ / ".github/workflows/ci.yml").read_text(encoding="utf-8"))["jobs"]
    sem = [
        nome for nome, job in jobs.items()
        if any("rodar-a-suite.sh" in str(p.get("run", "")) for p in job.get("steps", []))
        and not any("librsvg2-bin" in str(p.get("run", "")) for p in job.get("steps", []))
    ]
    assert sem == [], f"o scripts/design_marca.py chama o rsvg-convert, do librsvg2-bin: {sem}"


_MOLDE_DAS_TELAS = importlib.util.spec_from_file_location("design_telas", RAIZ / "scripts" / "design_telas.py")
TELAS = importlib.util.module_from_spec(_MOLDE_DAS_TELAS)
_MOLDE_DAS_TELAS.loader.exec_module(TELAS)
SEM_MOTOR = not TELAS._navegador() or shutil.which("pdftocairo") is None


def _cinza_em_png() -> str:
    import base64
    import io

    from PIL import Image

    saida = io.BytesIO()
    Image.new("L", (2, 2), 128).save(saida, "PNG")
    return "data:image/png;base64," + base64.b64encode(saida.getvalue()).decode("ascii")


def _como_o_cairo_escreve() -> str:
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="9" height="6" viewBox="0 0 9 6">
<defs>
<filter id="filter-remove-color" x="0%" y="0%" width="100%" height="100%">
<feColorMatrix color-interpolation-filters="sRGB" values="0 0 0 0 1 0 0 0 0 1 0 0 0 0 1 0 0 0 1 0" />
</filter>
<filter id="filter-color-to-alpha" x="0%" y="0%" width="100%" height="100%">
<feColorMatrix color-interpolation-filters="sRGB" values="0 0 0 0 1 0 0 0 0 1 0 0 0 0 1 0.2126 0.7152 0.0722 0 0"/>
</filter>
<filter id="filter-remove-color-and-invert-alpha" x="0%" y="0%" width="100%" height="100%">
<feColorMatrix color-interpolation-filters="sRGB" values="0 0 0 0 1 0 0 0 0 1 0 0 0 0 1 0 0 0 -1 1"/>
</filter>
<filter id="filter-0" x="0%" y="0%" width="100%" height="100%">
<feImage xlink:href="#compositing-group-1" result="source" x="0" y="0" width="11" height="8"/>
<feImage xlink:href="#compositing-group-2" result="destination" x="0" y="0" width="11" height="8"/>
<feComposite in="source" in2="destination" operator="arithmetic" k1="0" k2="1" k3="1" k4="0" color-interpolation-filters="sRGB"/>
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
    import base64
    import io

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


def test_o_filtro_que_o_svg_da_tela_nao_sabe_traduzir_e_recusado():
    estranho = _como_o_cairo_escreve().replace('<g mask="url(#mask-2)">', '<g filter="url(#filter-9)">')
    with pytest.raises(ValueError, match="filtro"):
        TELAS.svg_para_o_figma(estranho, 12, 8)


def _pagina_gerada(tmp_path, modulo):
    from hefesto_dualsense4unix.interface import gerar

    (tmp_path / "assets").symlink_to(RAIZ / TELAS.INTERFACE / "assets")
    return gerar._rodar(modulo, tmp_path / "paginas")


def _como_o_figma_le(texto):
    return re.sub(r'\sfilter="url\([^)]*\)"', "", texto)


def _escuro(png):
    from PIL import Image

    pixels = list(Image.open(png).convert("L").getdata())
    return sum(1 for p in pixels if p < 6) / len(pixels)


@pytest.mark.skipif(SEM_MOTOR, reason="sem Chrome ou sem pdftocairo: o SVG da tela não tem motor")
def test_a_tela_que_saia_preta_no_figma_entra_inteira_e_igual_a_foto(tmp_path):
    from PIL import Image, ImageChops, ImageStat
    from playwright.sync_api import sync_playwright

    pagina = _pagina_gerada(tmp_path, "aba08")
    with sync_playwright() as pw:
        nav = pw.chromium.launch(executable_path=TELAS._navegador(), args=["--no-sandbox"])
        pg = nav.new_page(viewport={"width": 1212, "height": 809})
        pg.goto(pagina.as_uri())
        pg.wait_for_function(TELAS.ESPERA_DOIS_QUADROS)
        pg.screenshot(path=str(tmp_path / "foto.png"))
        svg = tmp_path / "tela.svg"
        svg.write_text(_como_o_figma_le(TELAS._svg_da_vista(pg, tmp_path, 1212, 809)), encoding="utf-8")
        pg.goto(svg.as_uri())
        pg.screenshot(path=str(tmp_path / "no-figma.png"))
        nav.close()
    assert _escuro(tmp_path / "no-figma.png") < 0.05
    diferenca = ImageChops.difference(Image.open(tmp_path / "foto.png").convert("RGB"),
                                      Image.open(tmp_path / "no-figma.png").convert("RGB"))
    assert ImageStat.Stat(diferenca.convert("L")).mean[0] < 8


@pytest.mark.skipif(not TELAS._navegador(), reason="sem Chrome: a régua do apagado não tem motor")
def test_a_jogar_do_pacote_sai_acesa_pela_carga_do_produto(tmp_path, monkeypatch):
    from playwright.sync_api import sync_playwright

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "estado"))
    carga = TELAS.carga_de_exemplo()
    assert carga["mesa"]["primeiros-passos"] == "PRONTO"
    pagina = _pagina_gerada(tmp_path, "aba01")
    with sync_playwright() as pw:
        nav = pw.chromium.launch(executable_path=TELAS._navegador(), args=["--no-sandbox"])
        pg = nav.new_page(viewport={"width": 1212, "height": 809})
        pg.goto(pagina.as_uri())
        pg.wait_for_function(TELAS.ESPERA_DOIS_QUADROS)
        pendente = pg.evaluate(TELAS.APAGADOS, [TELAS.OPACIDADE_ACESA, TELAS.FATIA_DA_JANELA])
        acesa = TELAS.acender(pg, TELAS._pintor(RAIZ), carga)
        nav.close()
    assert any("quadro" in item and "0.38" in item for item in pendente), pendente
    assert acesa == []


def _png_sem_svg_irmao(destino, nos, saida):
    no_manifesto = {e["caminho"] for e in saida if e["tipo"].endswith("-svg")}
    faltam = []
    for no in nos:
        for modo, pngs in no["png"].items():
            for png in (p for p in pngs if "@" not in Path(p).name):
                svg = f"{TELAS.PASTA}/{TELAS.SVG}/{modo}/{Path(png).stem}.svg"
                if svg not in no.get("svg", {}).get(modo, []) or svg not in no_manifesto or not (
                        destino / svg).is_file():
                    faltam.append(png)
    return faltam


@pytest.mark.skipif(SEM_MOTOR, reason="sem Chrome ou sem pdftocairo: o SVG da tela não tem motor")
def test_todo_png_de_tela_tem_o_svg_irmao_a_jogar_dos_primeiros_passos_inclusive(tmp_path, monkeypatch):
    from playwright.sync_api import sync_playwright

    from hefesto_dualsense4unix.interface.folha_da_casa import VISTA_DO_DESENHO

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "estado"))
    pagina, destino = _pagina_gerada(tmp_path, "aba01"), tmp_path / "pacote"
    item = {"nome": pagina.stem, "arquivo": pagina.name, "origem": "aba01.py", "rola": {}, "png": {},
            "svg": {}, "html": {}}
    with sync_playwright() as pw:
        nav = pw.chromium.launch(executable_path=TELAS._navegador(), args=["--no-sandbox"])
        largura, altura = VISTA_DO_DESENHO
        pg = nav.new_page(viewport={"width": largura, "height": altura})
        pg.goto(pagina.as_uri())
        pg.wait_for_function(TELAS.ESPERA_DOIS_QUADROS)
        saida = TELAS._retratar_a_pendente(pg, item, destino, "claro", 1, VISTA_DO_DESENHO, tmp_path)
        TELAS.acender(pg, TELAS._pintor(RAIZ), TELAS.carga_de_exemplo())
        saida += TELAS._retratar_a_tela(pg, item, destino, "claro", 1, VISTA_DO_DESENHO, {}, tmp_path)
        nav.close()
    pendente = item[TELAS.PENDENTE]
    assert pendente["png"]["claro"] and "tela-pendente-svg" in {e["tipo"] for e in saida}, saida
    assert _png_sem_svg_irmao(destino, [item, pendente], saida) == []


def test_a_volta_reconhece_a_jogar_dos_primeiros_passos_pelo_nome(tmp_path):
    telas = tmp_path / TELAS.PASTA
    (telas / TELAS.VOLTA).mkdir(parents=True)
    (telas / TELAS.INDICE).write_text(json.dumps({"telas": [
        {"nome": "01-jogar", TELAS.PENDENTE: {"nome": f"01-jogar-{TELAS.PENDENTE}"}}]}), encoding="utf-8")
    (telas / TELAS.VOLTA / f"01-jogar-{TELAS.PENDENTE}-claro.pdf").write_bytes(b"%PDF-1.4\n")
    (linha,) = TELAS.importar(RAIZ, tmp_path, aplicar=False)
    assert linha.endswith(f"para a tela 01-jogar-{TELAS.PENDENTE}; fica no pacote, a tela muda pelo mockup escolhido")


_MOLDE_DAS_VARIAVEIS = importlib.util.spec_from_file_location("design_tokens", RAIZ / "scripts" / "design_tokens.py")
TOKENS_DO_DESENHO = importlib.util.module_from_spec(_MOLDE_DAS_VARIAVEIS)
sys.modules.setdefault("design_tokens", TOKENS_DO_DESENHO)
_MOLDE_DAS_VARIAVEIS.loader.exec_module(TOKENS_DO_DESENHO)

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
LER_O_VAZIO = r"""JSON.stringify(Object.fromEntries(['no-radio', 'no-fim'].map(function(id){
  return [id, getComputedStyle(document.getElementById(id)).backgroundColor];
})))"""
LER_O_VOLTAR = r"""(function(){
  var e = getComputedStyle(document.querySelector('header.topo > a[href="08-conexoes.html"]'));
  var p = getComputedStyle(document.querySelector('.pagina'));
  return JSON.stringify({letra: e.color, fundo: e.backgroundColor,
    suave: p.getPropertyValue('--texto-suave').trim(), mudo: p.getPropertyValue('--texto-mudo').trim()});
})()"""


def _claro_como_o_produto_aplica() -> str:
    from hefesto_dualsense4unix.interface import tokens_do_topo
    from hefesto_dualsense4unix.mods import tema

    topo = tokens_do_topo.TOPO.read_text(encoding="utf-8")
    aceito = tema.validar(CLARO_DO_MAPA, casa=tema.tokens_do_root(topo), apelidos=tema.apelidos_do_root(topo))
    return aceito.folha


def _nome_da_atribuicao(linhas: list[str], numero: int) -> str:
    for linha in reversed(linhas[:numero]):
        if linha and not linha[0].isspace():
            return re.split(r"[\s:=]", linha, maxsplit=1)[0]
    return ""


def test_nenhuma_cor_dos_donos_repete_a_variavel_do_tema_como_literal():
    from hefesto_dualsense4unix.mods import tema

    cat = TOKENS_DO_DESENHO.catalogo(RAIZ)
    donos = tuple(f"interface/{d}" for d in DONOS_DAS_CORES)
    soltas = []
    for rel, numero, nome in cat.literais:
        if not rel.endswith(donos) or nome in tema.PLASTICOS:
            continue
        if _nome_da_atribuicao((RAIZ / rel).read_text(encoding="utf-8").splitlines(), numero) in HEX_PELO_NOME:
            continue
        soltas.append(f"{rel}:{numero} {nome}")
    assert soltas == [], f"cor escrita à mão onde a variável do tema existe ({A_COR_QUE_NAO_E_DO_TEMA}): {soltas}"
    nomes = tuple(Path(d).name for d in DONOS_DAS_CORES)
    divergem = [a for a in cat.achados if a.startswith("o reserva de var(") and any(n in a for n in nomes)]
    assert divergem == [], divergem


@recolhe_a_pagina
def _ler_no_webkit(pagina: Path, roteiro: str, folha_do_tema: str = "") -> dict[str, str]:
    from tests.conftest import exigir_gi_real

    exigir_gi_real("abre o mapa das portas num WebKit")
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica: o WebKit não abre")
    lido: list[str] = []
    ucm = WebKit2.UserContentManager()
    if folha_do_tema:
        ucm.add_style_sheet(WebKit2.UserStyleSheet(
            folha_do_tema, WebKit2.UserContentInjectedFrames.TOP_FRAME, WebKit2.UserStyleLevel.USER,
            None, None))
    view = WebKit2.WebView.new_with_user_content_manager(ucm)
    janela = Gtk.OffscreenWindow()
    janela.set_default_size(1212, 809)
    janela.add(view)
    janela.show_all()

    def respondeu(v, res, _u=None):
        lido.append(v.evaluate_javascript_finish(res).to_string())
        Gtk.main_quit()

    def carregou(_v, evento):
        if evento == WebKit2.LoadEvent.FINISHED:
            view.evaluate_javascript(roteiro, -1, None, None, None, respondeu, None)

    view.connect("load-changed", carregou)
    view.load_uri(pagina.as_uri())
    guarda = GLib.timeout_add(30000, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        GLib.source_remove(guarda)
        janela.destroy()
    assert lido, f"o WebKit não leu {pagina.name}"
    return json.loads(lido[0])


def test_o_voltar_do_mapa_das_portas_se_le_no_claro_e_o_escuro_segue_branco(tmp_path):
    from hefesto_dualsense4unix.interface import pagina_do_mapa
    from hefesto_dualsense4unix.mods import tema

    pagina = tmp_path / "mapa-das-portas.html"
    pagina.write_text(pagina_do_mapa.pagina(), encoding="utf-8")
    claro = _claro_como_o_produto_aplica()
    no_escuro, no_claro = _ler_no_webkit(pagina, LER_O_VOLTAR), _ler_no_webkit(pagina, LER_O_VOLTAR, claro)
    assert (no_escuro["suave"], no_escuro["mudo"]) == ("#f8f8f2", "#f8f8f2"), no_escuro
    razao = tema.contraste(no_claro["letra"], no_claro["fundo"])
    assert razao >= 4.5, f"o Voltar no Claro tem {razao:.2f}:1 ({O_BRANCO_DO_MAPA}): {no_claro}"
    assert (no_claro["suave"], no_claro["mudo"]) == ("#1c1e29", "#1c1e29"), no_claro


def test_o_vazio_do_espectro_le_a_variavel_que_o_tema_troca(tmp_path):
    from hefesto_dualsense4unix.interface import aba08

    pagina = tmp_path / "radio.html"
    pagina.write_text(
        f"<!doctype html><html><head><style>{aba08.CSS_DA_SECAO_DO_RADIO}</style></head><body>"
        '<div class="radio"><div class="espectro"><div class="ar-faixa"><i id="no-radio"></i></div></div></div>'
        '<div class="df-fim"><div class="ar-faixa"><i id="no-fim"></i></div></div></body></html>',
        encoding="utf-8")
    claro = _claro_como_o_produto_aplica()
    no_escuro, no_claro = _ler_no_webkit(pagina, LER_O_VAZIO), _ler_no_webkit(pagina, LER_O_VAZIO, claro)
    assert no_escuro == {"no-radio": "rgb(27, 28, 36)", "no-fim": "rgb(27, 28, 36)"}, no_escuro
    assert no_claro == {"no-radio": "rgb(242, 243, 247)", "no-fim": "rgb(242, 243, 247)"}, (
        f"a faixa livre não segue o tema ({O_VAZIO_SEGUE_O_TEMA}): {no_claro}")


A_DICA_SE_LE_EM_TODO_TEMA = "D-2112-A-DICA-FLUTUANTE-E-ESCURA-EM-TODO-TEMA"
LER_A_DICA = r"""(function(){
  var s = getComputedStyle(document.getElementById('hef-dica'));
  return JSON.stringify({letra: s.color, fundo: s.backgroundColor});
})()"""


def test_a_dica_flutuante_se_le_no_claro_e_no_escuro(tmp_path):
    from hefesto_dualsense4unix.mods import tema

    base = (RAIZ / "src/hefesto_dualsense4unix/interface/base-comum.css").read_text(encoding="utf-8")
    pagina = tmp_path / "dica.html"
    pagina.write_text(
        f"<!doctype html><html><head><style>{base}</style></head><body>"
        '<div id="hef-dica" class="da-base visivel" role="tooltip">Volta para a aba Conexões</div></body></html>',
        encoding="utf-8")
    no_escuro = _ler_no_webkit(pagina, LER_A_DICA)
    no_claro = _ler_no_webkit(pagina, LER_A_DICA, _claro_como_o_produto_aplica())
    assert no_escuro == {"letra": "rgb(200, 204, 218)", "fundo": "rgb(27, 28, 37)"}, no_escuro
    razao = tema.contraste(no_claro["letra"], no_claro["fundo"])
    assert razao >= 4.5, f"a dica no Claro tem {razao:.2f}:1 ({A_DICA_SE_LE_EM_TODO_TEMA}): {no_claro}"
if str(RAIZ / "scripts") not in sys.path:
    sys.path.insert(0, str(RAIZ / "scripts"))




A_BORDA_DO_PLASTICO_APARECE = "A-BORDA-DO-PLASTICO-APARECE-NO-TEMA-CLARO-01"
TELAS_DO_PLASTICO = {"01-jogar.html": "", "calibrar-sensores.html": "", "mapa-do-controle.html": "",
                     "03-gatilhos.html": "", "04-iluminacao.html": "", "05-vibracao.html": "",
                     "06-navegacao.html": "location.hash = '#acessibilidade';"}
MEDIR_AS_BORDAS = r"""(function(cores){
  var LADOS = [['Top', 't'], ['Right', 'r'], ['Bottom', 'b'], ['Left', 'l']];
  var raizes = Array.prototype.filter.call(document.querySelectorAll('body *'), function(e){
    var p = getComputedStyle(e).getPropertyValue('--plastico').trim();
    return p && p !== getComputedStyle(e.parentElement).getPropertyValue('--plastico').trim(); });
  var onde = function(e){ return e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + '.' + Array.prototype.join.call(e.classList, '.'); };
  var camadas = function(e){ var c = []; for(e = e.parentElement; e; e = e.parentElement){ c.push(getComputedStyle(e).backgroundColor); } return c; };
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
        forte: s.getPropertyValue('--border-forte').trim(), lados: lados, letra: letra, fundo: camadas(e),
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


def _cor_css(css: str) -> tuple[tuple[int, int, int], float] | None:
    m = (re.match(r"rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?\)", css)
         or re.match(r"color\(srgb ([\d.]+) ([\d.]+) ([\d.]+)(?: / ([\d.]+))?\)", css))
    if not m:
        return None
    k = 255 if css.startswith("color") else 1
    alfa = 1.0 if m.group(4) is None else float(m.group(4))
    return tuple(round(float(m.group(i)) * k) for i in (1, 2, 3)), alfa


def _hex_rgb(v: str) -> tuple[int, int, int]:
    h = v.strip().lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _fundo_composto(camadas: list[str]) -> tuple[int, int, int]:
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


def _perto(a, b) -> bool:
    return all(abs(x - y) <= 1 for x, y in zip(a, b, strict=True))


def _cores_da_sombra(sombra: str) -> list[tuple[int, int, int]]:
    achadas = re.findall(r"rgba?\([^)]*\)|color\(srgb [^)]*\)", sombra or "")
    return [lida[0] for c in achadas if (lida := _cor_css(c)) and lida[1] > 0]


def _o_que_some(achados: list[dict]) -> tuple[list[str], int]:
    from hefesto_dualsense4unix.integrations.cor_do_plastico import RAZAO_DA_BORDA
    from hefesto_dualsense4unix.utils.color_contrast import razao_contraste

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
        if razao_contraste(plastico, fundo) >= RAZAO_DA_BORDA:
            if marca:
                somem.append(f"{a['onde']} ganhou contorno sem precisar")
            continue
        sombra = _cores_da_sombra(a["sombra_da_letra"] if letra else a["sombra"])
        falta = ["letra"] if letra and marca != ["letra"] else [lado for lado in lados if lado not in marca]
        if falta or not any(razao_contraste(c, fundo) >= 4.5 for c in sombra):
            somem.append(f"{a['onde']} {a['plastico']} sobre {fundo}: falta {falta or 'a cor do contorno'}")
    return somem, contornados


@recolhe_a_pagina
def _medir_no_webkit(pagina: Path, passos: list[str], folha_do_tema: str, espera_ms: int = 600) -> list[dict]:
    from tests.conftest import exigir_gi_real

    exigir_gi_real("mede a borda do plástico num WebKit")
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica: o WebKit não abre")
    lido: list[str] = []
    ucm = WebKit2.UserContentManager()
    if folha_do_tema:
        ucm.add_style_sheet(WebKit2.UserStyleSheet(
            folha_do_tema, WebKit2.UserContentInjectedFrames.TOP_FRAME, WebKit2.UserStyleLevel.USER, None, None))
    view = WebKit2.WebView.new_with_user_content_manager(ucm)
    janela = Gtk.OffscreenWindow()
    janela.set_default_size(1212, 809)
    janela.add(view)
    janela.show_all()
    fila = list(passos)

    def proximo() -> bool:
        view.evaluate_javascript(fila.pop(0), -1, None, None, None, respondeu, None)
        return False

    def respondeu(v, res, _u=None):
        lido.append(v.evaluate_javascript_finish(res).to_string())
        if fila:
            GLib.timeout_add(espera_ms, proximo)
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
    assert len(lido) == len(passos), f"o WebKit não leu {pagina.name}"
    return [json.loads(x) for x in lido]


def _tons_das_31_cores() -> dict[str, str]:
    import csv

    from hefesto_dualsense4unix.integrations import cor_do_plastico

    tons: dict[str, str] = {}
    with open(cor_do_plastico.TABELA_DAS_CORES, encoding="utf-8") as f:
        for linha in csv.DictReader(f):
            if linha["zona"] == "casca_esq" or linha["id"] not in tons:
                tons[linha["id"]] = cor_do_plastico.tom_para_a_borda(linha["hex"])
    assert len(tons) == 31, sorted(tons)
    return tons


def _plasticos_do_csv() -> dict[str, str]:
    return {i: c for i, c in _tons_das_31_cores().items() if c}


@pytest.mark.parametrize("tema", ["escuro", "claro"])
@pytest.mark.parametrize("tela", TELAS_DO_PLASTICO)
def test_a_borda_do_plastico_de_toda_cor_aparece_nos_dois_temas(tela, tema) -> None:
    from hefesto_dualsense4unix.interface import onde

    cores = _plasticos_do_csv()
    assert {"white", "astro-bot", "sterling-silver", "starlight-blue", "cosmic-red"} <= set(cores), sorted(cores)
    folha = _claro_como_o_produto_aplica() if tema == "claro" else ""
    passo = TELAS_DO_PLASTICO[tela] + MEDIR_AS_BORDAS + f"({json.dumps(cores)})"
    lido = _medir_no_webkit(onde.PUBLICADO / tela, [passo], folha)[0]
    assert lido["raizes"] > 0, f"{tela} não pinta `--plastico` em nada: a régua mediria o vazio"
    somem, brancos = [], 0
    for cor, achados in lido["por_cor"].items():
        assert achados, f"{tela} sem nenhuma borda nem letra na cor do plástico {cor}"
        falta, contornados = _o_que_some(achados)
        somem += [f"{cor}: {f}" for f in falta]
        brancos += contornados if cor == "white" else 0
    assert somem == [], f"a borda do plástico some ({A_BORDA_DO_PLASTICO_APARECE}): {somem[:12]}"
    if tema == "claro":
        assert brancos > 0, f"o White não ganhou contorno no Claro em {tela}"
    else:
        assert brancos == 0, f"o White ganhou contorno no Escuro em {tela}"


def test_o_controle_branco_que_chega_ao_jogar_ganha_o_contorno_sem_ninguem_pedir() -> None:
    from hefesto_dualsense4unix.interface import onde

    branco = _plasticos_do_csv()["white"]
    trocar = r"""(function(cor){
      var f = document.querySelector('style[data-campo="plastico-css"]');
      f.innerHTML = f.innerHTML.replace(/(data-controle="p1"\]\{--plastico:)[^;]+/, '$1' + cor);
      return JSON.stringify({trocou: f.innerHTML.indexOf(cor) >= 0});
    })(""" + json.dumps(branco) + ")"
    glifos = r"""JSON.stringify(Array.prototype.map.call(
      document.querySelectorAll('[data-controle="p1"] .unico > .desenho > .gl, [data-controle="p1"] .stick > .clique > .gl'),
      function(g){ return getComputedStyle(g).filter; }))"""
    antes, trocou, depois, filtros = _medir_no_webkit(
        onde.PUBLICADO / "01-jogar.html",
        [MEDIR_AS_BORDAS + "(null)", trocar, MEDIR_AS_BORDAS + "(null)", glifos],
        _claro_como_o_produto_aplica())
    assert trocou["trocou"]

    def marcados(lido: dict) -> list[str]:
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
def test_a_borda_do_externo_de_cor_declarada_sai_do_plastico_e_aparece(monkeypatch, tela, vaga, molde, tema) -> None:
    from hefesto_dualsense4unix.integrations.cor_do_plastico import tom_para_a_borda
    from hefesto_dualsense4unix.interface import onde
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes

    branco = a08_conexoes._hex_do_plastico("white")
    assert branco, "o White não tem tom no mapa"
    monkeypatch.setattr(a08_conexoes, "a_declaracao_do_externo",
                        lambda *_a, **_k: {"cor": branco, "cor_nome": "White", "botoes": ""})
    da_borda, _ = a08_conexoes.marcas_do_externo({}, "div")
    assert f"--plastico:{tom_para_a_borda(branco)}" in da_borda, da_borda
    por = r"""(function(html){
      document.querySelector('[data-campo=""" + json.dumps(vaga) + r"""]').innerHTML = html;
      return JSON.stringify({pos: true});
    })(""" + json.dumps(molde.format(da_borda)) + ")"
    folha = _claro_como_o_produto_aplica() if tema == "claro" else ""
    _, lido = _medir_no_webkit(onde.PUBLICADO / tela, [por, MEDIR_AS_BORDAS + "(null)"], folha)
    cartao = [a for a in lido["por_cor"]["vivo"] if a["onde"].startswith(("div.ext-cartao", "div.ext-linha"))]
    assert cartao, f"o cartão do externo de {tela} não pinta a borda com `--plastico`"
    somem, contornados = _o_que_some(cartao)
    assert somem == [], f"a borda do externo some ({A_BORDA_DO_PLASTICO_APARECE}): {somem}"
    assert contornados == (tema == "claro"), (tema, cartao)


A_LINHA_DO_DONO_APARECE = "A-LINHA-DO-DONO-DO-TOM-APARECE-NO-TEMA-CLARO-01"
MEDIR_A_LINHA_DO_DONO = r"""(function(tintas){
  var tons = Array.prototype.filter.call(document.querySelectorAll('.guia .tom.com-dono'), function(e){ return e.getClientRects().length; });
  var camadas = function(e){ var c = []; for(e = e.parentElement; e; e = e.parentElement){ c.push(getComputedStyle(e).backgroundColor); } return c; };
  var ler = function(){ return tons.map(function(e){ var a = getComputedStyle(e, '::before');
    return {cores: [a.backgroundColor].concat(a.backgroundImage.match(/rgba?\([^)]*\)|color\([^)]*\)/g) || []),
      fundo: camadas(e), sombra: a.boxShadow}; }); };
  var por = {};
  Object.keys(tintas).forEach(function(id){
    tons.forEach(function(e){ e.style.setProperty('--dono', tintas[id]); });
    window.__hefContorno(); por[id] = ler(); });
  return JSON.stringify({tons: tons.length, por: por});
})"""


def _a_linha_que_some(lidos: list[dict]) -> tuple[list[str], int]:
    from hefesto_dualsense4unix.integrations.cor_do_plastico import RAZAO_DA_BORDA
    from hefesto_dualsense4unix.utils.color_contrast import razao_contraste

    somem, contornadas = [], 0
    for t in lidos:
        cores = [c[0] for x in t["cores"] if (c := _cor_css(x)) and c[1] > 0]
        fundo, sombra = _fundo_composto(t["fundo"]), _cores_da_sombra(t["sombra"])
        assert cores, f"a linha do dono não pinta cor nenhuma: {t}"
        contornadas += bool(sombra)
        if min(razao_contraste(c, fundo) for c in cores) >= RAZAO_DA_BORDA:
            if sombra:
                somem.append(f"{cores} sobre {fundo} ganhou contorno sem precisar")
        elif not any(razao_contraste(c, fundo) >= 4.5 for c in sombra):
            somem.append(f"{cores} sobre {fundo}: sem contorno que se leia")
    return somem, contornadas


@pytest.mark.parametrize("tema", ["escuro", "claro"])
def test_a_linha_do_dono_do_tom_de_toda_cor_aparece_nos_dois_temas(tema) -> None:
    from hefesto_dualsense4unix.interface import onde
    from hefesto_dualsense4unix.interface.pacotes.a04_iluminacao import tinta_da_linha

    cores = _tons_das_31_cores()
    nomes = sorted(cores)
    tintas = {}
    for i, nome in enumerate(nomes):
        par = nomes[(i + 1) % len(nomes)]
        tintas[nome] = tinta_da_linha([{"plastico": cores[nome]}])
        tintas[f"{nome}+{par}"] = tinta_da_linha([{"plastico": cores[nome]}, {"plastico": cores[par]}])
    folha = _claro_como_o_produto_aplica() if tema == "claro" else ""
    lido = _medir_no_webkit(onde.PUBLICADO / "04-iluminacao.html", [MEDIR_A_LINHA_DO_DONO + f"({json.dumps(tintas)})"],
                            folha)[0]
    assert lido["tons"] > 0, "a Iluminação não mostra tom com dono: a régua mediria o vazio"
    somem, por_cor = [], {}
    for chave, lidos in lido["por"].items():
        falta, por_cor[chave] = _a_linha_que_some(lidos)
        somem += [f"{chave}: {f}" for f in falta]
    assert somem == [], f"a linha do dono do tom some ({A_LINHA_DO_DONO_APARECE}): {somem[:12]}"
    if tema == "claro":
        assert por_cor["white"] == lido["tons"], por_cor
    else:
        assert sum(por_cor.values()) == 0, {k: v for k, v in por_cor.items() if v}


O_LED_DO_JOGADOR_SE_LE_EM_TODO_TEMA = "S5-O-LED-DO-JOGADOR-SEGUE-O-TEMA-22-12"
LIMIAR_DO_LED = 3.0
LER_O_LED_E_A_BARRA = r"""(function(){
  var camadas = function(e){ var c = []; for(; e; e = e.parentElement){ c.push(getComputedStyle(e).backgroundColor); } return c; };
  var leds = Array.prototype.filter.call(document.querySelectorAll('.luzinhas'), function(l){
    return l.getClientRects().length && l.querySelector('rect.on') && l.querySelector('rect:not(.on)'); });
  var barras = Array.prototype.filter.call(document.querySelectorAll('.barra-luz[data-campo="luz-cor"]'), function(b){
    var hex = b.closest('.moldura').querySelector('[data-campo="luz-hex"]');
    return b.getClientRects().length && hex && /^#[0-9a-f]{6}$/i.test(hex.textContent.trim()); });
  return JSON.stringify({
    leds: leds.map(function(l){ return {aceso: getComputedStyle(l.querySelector('rect.on')).fill,
      apagado: getComputedStyle(l.querySelector('rect:not(.on)')).fill, fundo: camadas(l)}; }),
    barras: barras.map(function(b){ return {cor: getComputedStyle(b).color,
      hex: b.closest('.moldura').querySelector('[data-campo="luz-hex"]').textContent.trim()}; })});
})()"""


@pytest.mark.parametrize("tema", ["escuro", "claro"])
@pytest.mark.parametrize("tela", ["01-jogar.html", "04-iluminacao.html"])
def test_o_led_do_jogador_se_le_no_tema_e_a_barra_de_luz_segue_a_propria_cor(tela, tema) -> None:
    from hefesto_dualsense4unix.interface import onde
    from hefesto_dualsense4unix.utils.color_contrast import razao_contraste

    folha = _claro_como_o_produto_aplica() if tema == "claro" else ""
    lido = _medir_no_webkit(onde.PUBLICADO / tela, [LER_O_LED_E_A_BARRA], folha)[0]
    assert lido["leds"], f"{tela} sem LED do jogador aceso e apagado: a régua mediria o vazio"
    fracos = []
    for led in lido["leds"]:
        aceso, apagado = _cor_css(led["aceso"]), _cor_css(led["apagado"])
        assert aceso and apagado, led
        fundo = _fundo_composto(led["fundo"])
        contra_o_fundo = razao_contraste(aceso[0], fundo)
        contra_o_apagado = razao_contraste(aceso[0], apagado[0])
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
