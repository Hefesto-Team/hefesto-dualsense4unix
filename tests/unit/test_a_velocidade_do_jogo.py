"""O estudo da velocidade do jogo guarda os três caminhos; sem medida, não há ajuste."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
ESTUDO = RAIZ / "docs" / "research" / "a-velocidade-do-jogo.md"
CAMINHOS = ("Emulador", "Proton", "Nativo")
AJUSTE = re.compile(
    r"game[_-]?speed|ritmo[_-]do[_-]jogo|desacelerar|velocidade_do_relogio", re.IGNORECASE
)


def secoes(texto: str) -> dict[str, str]:
    partes = re.split(r"^## ", texto, flags=re.MULTILINE)[1:]
    return {p.split("\n", 1)[0].strip(): p for p in partes}


def medidas_do_estudo(texto: str) -> dict[str, str]:
    """Devolve a medida de cada caminho; levanta AssertionError se falta caminho ou medida."""
    achadas = secoes(texto)
    medidas: dict[str, str] = {}
    for caminho in CAMINHOS:
        assert caminho in achadas, f"o estudo não tem a seção do caminho {caminho}"
        achou = re.search(r"^Medida: (medido|a-medir)\b", achadas[caminho], flags=re.MULTILINE)
        assert achou, f"o caminho {caminho} não diz «Medida: medido» nem «Medida: a-medir»"
        medidas[caminho] = achou.group(1)
        if medidas[caminho] == "a-medir":
            assert re.search(r"^- Roteiro: ", achadas[caminho], flags=re.MULTILINE), (
                f"o caminho {caminho} a medir não traz o roteiro"
            )
    return medidas


def arquivos_do_produto() -> list[Path]:
    achados = list((RAIZ / "src").rglob("*.py")) + list((RAIZ / "mockup").glob("*.html"))
    return [a for a in achados if "__pycache__" not in a.parts]


def tem_ajuste_no_produto() -> list[str]:
    return [
        str(a.relative_to(RAIZ))
        for a in arquivos_do_produto()
        if AJUSTE.search(a.read_text(encoding="utf-8"))
    ]


def test_o_estudo_tem_os_tres_caminhos_cada_um_com_a_sua_medida() -> None:
    medidas = medidas_do_estudo(ESTUDO.read_text(encoding="utf-8"))
    assert set(medidas) == set(CAMINHOS)


def test_sem_caminho_medido_o_produto_nao_ganha_ajuste() -> None:
    medidas = medidas_do_estudo(ESTUDO.read_text(encoding="utf-8"))
    if "medido" not in medidas.values():
        assert tem_ajuste_no_produto() == []


def test_o_estudo_sem_um_caminho_ou_sem_a_medida_reprova() -> None:
    texto = ESTUDO.read_text(encoding="utf-8")
    sem_proton = re.sub(r"^## Proton\n.*?(?=^## )", "", texto, flags=re.MULTILINE | re.DOTALL)
    with pytest.raises(AssertionError, match="Proton"):
        medidas_do_estudo(sem_proton)
    sem_medida = texto.replace("Medida: a-medir", "Medida: talvez", 1)
    with pytest.raises(AssertionError, match="Emulador"):
        medidas_do_estudo(sem_medida)
    marcas = re.MULTILINE | re.DOTALL
    sem_roteiro = re.sub(r"^- Roteiro: .*?(?=^## )", "", texto, count=1, flags=marcas)
    with pytest.raises(AssertionError, match="roteiro"):
        medidas_do_estudo(sem_roteiro)


def test_o_casador_do_ajuste_morde_no_produto(tmp_path: Path) -> None:
    assert AJUSTE.search("self.game_speed = 0.5")
    assert AJUSTE.search("def desacelerar_jogo():")
    assert not AJUSTE.search("ROTULO_VELOCIDADE = 'Velocidade do jogo'")
