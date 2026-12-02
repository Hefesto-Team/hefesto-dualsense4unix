"""O portão dos limiares de um dono morde (01/12/2026).

`scripts/check_limiares_de_um_dono.py` reprova (1) o mesmo nome `LIMIAR_*`/`GRAVIDADE_*` no topo de
dois módulos e (2) a forma de cópia que `docs/data/donos.csv` declara para cada conceito. Aqui, a
mordida numa árvore de mentira e a conta do registro de verdade.
"""
from __future__ import annotations

import csv
import importlib.util
import sys
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "check_limiares_de_um_dono.py"


def _carregar() -> Any:
    spec = importlib.util.spec_from_file_location("check_limiares_de_um_dono", SCRIPT)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


portao = _carregar()

CABECALHO = "conceito,dono,padrao_de_copia\n"
DONO = "src/hefesto_dualsense4unix/core/dono.py"


def _arvore(tmp_path: Path, registro: str, **modulos: str) -> Path:
    pacote = tmp_path / "src" / "hefesto_dualsense4unix"
    (pacote / "core").mkdir(parents=True)
    (pacote / "core" / "dono.py").write_text("LIMIAR_DO_X = 30\n", encoding="utf-8")
    for nome, texto in modulos.items():
        (pacote / f"{nome}.py").write_text(texto, encoding="utf-8")
    (tmp_path / "docs" / "data").mkdir(parents=True)
    (tmp_path / "docs" / "data" / "donos.csv").write_text(registro, encoding="utf-8")
    return tmp_path


def _registro(padrao: str = "^LIMIAR_DO_X\\b", dono: str = f"{DONO}:LIMIAR_DO_X") -> str:
    return CABECALHO + f'x.limiar,{dono},"{padrao}"\n'


def test_a_arvore_limpa_passa(tmp_path: Path) -> None:
    raiz = _arvore(tmp_path, _registro(), leitor="from x import LIMIAR_DO_X\n")
    assert portao.main(["--raiz", str(raiz)]) == 0


def test_o_mesmo_nome_em_dois_modulos_reprova(tmp_path: Path, capsys: Any) -> None:
    raiz = _arvore(tmp_path, _registro(), a="LIMIAR_DO_Y = 1\n", b="LIMIAR_DO_Y: int = 2\n")
    assert portao.main(["--raiz", str(raiz)]) == 1
    assert "LIMIAR_DO_Y definido em 2 módulos" in capsys.readouterr().out


def test_a_gravidade_com_o_mesmo_nome_reprova(tmp_path: Path) -> None:
    raiz = _arvore(tmp_path, _registro(), a="GRAVIDADE_MINIMA_G = 0.2\n",
                   b="GRAVIDADE_MINIMA_G = 0.3\n")
    assert portao.main(["--raiz", str(raiz)]) == 1


def test_nome_diferente_com_o_mesmo_valor_passa(tmp_path: Path) -> None:
    raiz = _arvore(tmp_path, _registro(), a="LIMIAR_BRUTO = 64\n", b="LIMIAR_NORMAL = 0.5\n")
    assert portao.main(["--raiz", str(raiz)]) == 0


def test_a_copia_que_casa_o_padrao_de_copia_reprova(tmp_path: Path, capsys: Any) -> None:
    raiz = _arvore(tmp_path, _registro(), copia="LIMIAR_DO_X = 0.35\n")
    assert portao.main(["--raiz", str(raiz)]) == 1
    assert "copia.py:1" in capsys.readouterr().out


def test_o_dono_some_ou_perde_o_simbolo_reprova(tmp_path: Path) -> None:
    sem_arquivo = _arvore(tmp_path / "a", _registro(dono="src/nao_existe.py:LIMIAR_DO_X"))
    assert portao.main(["--raiz", str(sem_arquivo)]) == 1
    sem_simbolo = _arvore(tmp_path / "b", _registro(dono=f"{DONO}:LIMIAR_QUE_SAIU"))
    assert portao.main(["--raiz", str(sem_simbolo)]) == 1


def test_o_dono_que_nao_e_python_define_pelo_texto_e_cada_nome_da_lista_conta(
    tmp_path: Path,
) -> None:
    folha = "src/hefesto_dualsense4unix/topo.html"
    raiz = _arvore(tmp_path / "a", _registro("--x *: *#[0-9]", f"{folha}:--x/--y"))
    (raiz / folha).write_text(":root{--x:#111;--y:#222}\n", encoding="utf-8")
    assert portao.main(["--raiz", str(raiz)]) == 0
    (raiz / folha).write_text(":root{--x:#111}\n", encoding="utf-8")
    assert portao.main(["--raiz", str(raiz)]) == 1
    sem_o_segundo = _arvore(tmp_path / "b", _registro(dono=f"{DONO}:LIMIAR_DO_X/LIMIAR_QUE_SAIU"))
    assert portao.main(["--raiz", str(sem_o_segundo)]) == 1


def test_sem_registro_ou_com_outro_cabecalho_nao_e_verde(tmp_path: Path) -> None:
    raiz = _arvore(tmp_path / "a", _registro())
    (raiz / "docs" / "data" / "donos.csv").unlink()
    assert portao.main(["--raiz", str(raiz)]) == 1
    errado = _arvore(tmp_path / "b", "conceito,dono\nx,y\n")
    assert portao.main(["--raiz", str(errado)]) == 1


def test_o_registro_de_verdade_guarda_os_conceitos_deste_bloco() -> None:
    with (RAIZ / "docs/data/donos.csv").open(encoding="utf-8", newline="") as arq:
        linhas = list(csv.DictReader(arq))
    conceitos = {linha["conceito"] for linha in linhas}
    assert {
        "gatilho.limiar_apertado", "movimento.gravidade_minima", "bateria.limiar_baixa",
        "usbcore.quirk_do_pad", "laco.taxa_do_poll",
    } <= conceitos
    assert portao.main([]) == 0
