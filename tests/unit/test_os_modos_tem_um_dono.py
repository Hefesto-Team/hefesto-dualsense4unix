"""Os modos da barra têm um dono (`core/modos.py`), e o portão que o guarda morde.

O portão `scripts/check_modos_de_um_dono.py` reprova a lista de modos escrita à mão fora do dono
(acima do piso de cada arquivo) e a cópia de um conceito `modo.*` de `docs/data/donos.csv`. A
propriedade: o PS + R3 gira a barra inteira do desenho, na ordem da barra, e o PS + L3 não tem ação
de fábrica.
"""
from __future__ import annotations

import importlib.util
import re
import shutil
from pathlib import Path
from types import ModuleType

import pytest

from hefesto_dualsense4unix.core import acoes_do_gesto as ag
from hefesto_dualsense4unix.core import modos
from hefesto_dualsense4unix.daemon.subsystems import hotkey

RAIZ = Path(__file__).resolve().parents[2]
DESENHO = RAIZ / "mockup" / "01-jogar.html"


def _portao() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "check_modos_de_um_dono", RAIZ / "scripts" / "check_modos_de_um_dono.py")
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


@pytest.fixture
def arvore(tmp_path: Path) -> Path:
    portao = _portao()
    dono = tmp_path / portao.DONO
    dono.parent.mkdir(parents=True)
    shutil.copy(RAIZ / portao.DONO, dono)
    (tmp_path / "docs" / "data").mkdir(parents=True)
    shutil.copy(RAIZ / portao.REGISTRO, tmp_path / portao.REGISTRO)
    (tmp_path / portao.PISO).write_text("arquivo,listas\n", encoding="utf-8")
    return tmp_path


def _escrever(arvore: Path, nome: str, texto: str) -> None:
    arquivo = arvore / "src" / "hefesto_dualsense4unix" / nome
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(texto, encoding="utf-8")


def test_a_arvore_de_hoje_passa() -> None:
    assert _portao().main(["--raiz", str(RAIZ)]) == 0


def test_a_lista_de_modos_escrita_a_mao_reprova(arvore: Path) -> None:
    portao = _portao()
    _escrever(arvore, "daemon/ciclo.py", 'GIRO = ("dualsense", "xbox", "nintendo")\n')
    assert portao.main(["--raiz", str(arvore)]) == 1
    _escrever(arvore, "daemon/ciclo.py", 'GIRO = modos.giro_do_r3()\n')
    assert portao.main(["--raiz", str(arvore)]) == 0


def test_o_ciclo_literal_e_a_etiqueta_velha_reprovam(arvore: Path) -> None:
    portao = _portao()
    _escrever(arvore, "daemon/ciclo.py", "CICLO_DE_PONTES: tuple[str, ...] = (DUALSENSE, XBOX)\n")
    assert portao.main(["--raiz", str(arvore)]) == 1
    _escrever(arvore, "daemon/ciclo.py", 'NOMES = {"xbox": "Xbox 360"}\n')
    assert portao.main(["--raiz", str(arvore)]) == 1


def test_o_piso_so_desce(arvore: Path) -> None:
    portao = _portao()
    _escrever(arvore, "velho.py", 'A = ("dualsense", "xbox")\n')
    (arvore / portao.PISO).write_text(
        "arquivo,listas\nsrc/hefesto_dualsense4unix/velho.py,1\n", encoding="utf-8")
    assert portao.main(["--raiz", str(arvore)]) == 0
    _escrever(arvore, "velho.py", "A = ()\n")
    assert portao.main(["--raiz", str(arvore)]) == 1, "o piso que ficou alto não pediu para descer"


def test_o_giro_do_r3_e_a_barra_do_desenho_na_ordem() -> None:
    doc = DESENHO.read_text(encoding="utf-8")
    chips = re.findall(r'<span class="degrau[^"]*"[^>]*?data-hef-quando="([a-z_]+)"', doc, re.S)
    assert len(chips) == len(modos.MODOS), chips
    assert tuple(modos.POR_CHAVE[c].no_servico for c in chips) == hotkey.CICLO_DE_PONTES
    assert {hotkey.MODO_NATIVO, hotkey.MODO_STEAM_INPUT} <= set(hotkey.CICLO_DE_PONTES)


def test_o_giro_volta_do_ultimo_ao_primeiro() -> None:
    giro = hotkey.CICLO_DE_PONTES
    visto = [giro[0]]
    for _ in giro:
        visto.append(hotkey.proxima_ponte(visto[-1]))
    assert visto[:-1] == list(giro) and visto[-1] == giro[0]


def test_o_ps_l3_nao_tem_acao_de_fabrica() -> None:
    assert ag.PADRAO["ps_l3"] == ag.NADA
