import ast
import importlib.util
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from hefesto_dualsense4unix.core import modos
from hefesto_dualsense4unix.core.nomes_dos_botoes import PECA_DO_BOTAO

OS_DESENHOS_NASCEM_NOSSOS = "D-2112-OS-DESENHOS-DOS-CONTROLES-NASCEM-NOSSOS"

RAIZ = Path(__file__).resolve().parents[2]
PASTA = RAIZ / "assets" / "control-svg"
SVG = "{http://www.w3.org/2000/svg}"
if str(RAIZ / "scripts") not in sys.path:
    sys.path.insert(0, str(RAIZ / "scripts"))
_MOLDE = importlib.util.spec_from_file_location("design_marca", RAIZ / "scripts" / "design_marca.py")
MARCA = importlib.util.module_from_spec(_MOLDE)
_MOLDE.loader.exec_module(MARCA)

PROIBIDOS = ("mask", "clipPath", "foreignObject", "image", "script", "linearGradient", "radialGradient",
             "pattern", "text", "tspan")
A_LETRA_SO_EM_CURVA = "D-2112-A-LETRA-DO-DESENHO-SO-EM-CURVA"
O_8BITDO_SEM_ZL_E_ZR_DESENHADOS = {("8bitdo", "zl"), ("8bitdo", "zr")}
DIRECIONAL = ("dpad_up", "dpad_right", "dpad_down", "dpad_left")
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


def test_o_acionador_acha_a_peca_de_cada_botao_pelo_id() -> None:
    from hefesto_dualsense4unix.interface.pacotes.a08_conexoes import ENTRADAS_DO_MODELO, O_DPAD_INTEIRO

    arquivos = {"pro": "nintendo-pro.svg", "8bitdo": "8bitdo-sn30-pro.svg"}
    for modelo, arquivo in arquivos.items():
        raiz = ET.fromstring((PASTA / arquivo).read_bytes())
        por_id = {el.get("id"): el for el in raiz.iter() if el.get("id")}
        for entrada, _ in ENTRADAS_DO_MODELO[modelo].values():
            alvo = O_DPAD_INTEIRO.get(modelo, entrada) if entrada.startswith("dpad") else entrada
            assert alvo in por_id, (modelo, alvo)
            if (modelo, alvo) in O_8BITDO_SEM_ZL_E_ZR_DESENHADOS:
                assert not len(por_id[alvo]) > 1, f"{alvo} ganhou desenho: saia da lista"
                continue
            assert any("peca" in (f.get("class") or "").split() for f in por_id[alvo]), (modelo, alvo)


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


def test_a_silhueta_da_jogar_tem_so_o_traco_na_cor_do_texto() -> None:
    from hefesto_dualsense4unix.interface import aba01

    for modo in modos.MODOS:
        chip = aba01.silhueta(modo.chave)
        assert "currentColor" in chip, modo.chave
        assert re.findall(r'(?:fill|stroke)="#[0-9a-fA-F]+', chip) == [], modo.chave
        assert re.findall(r"\sid=|filter|<text|<title|opacity=\"0\"", chip) == [], modo.chave
