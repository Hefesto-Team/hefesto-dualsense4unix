"""A-TELA-PROMETE-PAREAR-01 — a frase que oferecia o que o produto não faz."""

from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
MOLDE = RAIZ / "mockup" / "moldes" / "mapa-das-portas.html"
ENSAIO = RAIZ / "mockup" / "mapa-das-portas.html"
PUBLICADO = (
    RAIZ
    / "src"
    / "hefesto_dualsense4unix"
    / "interface"
    / "paginas"  # (noqa-acento)
    / "mapa-das-portas.html"
)

PROMESSA = "pareia de novo no adaptador certo — sem terminal"


def test_a_promessa_saiu_do_ensaio_e_do_publicado() -> None:
    for arquivo in (MOLDE, ENSAIO, PUBLICADO):
        texto = arquivo.read_text(encoding="utf-8")
        assert PROMESSA not in texto, (
            f"{arquivo.name} ainda oferece parear sem terminal — e o botão não "
            "existe. Rode o gerador e publique."
        )


LISTA_DE_MOVER = "no adaptador errado"


def test_o_texto_novo_diz_o_que_ha_hoje() -> None:
    """Onde a página propõe mover um controle, a página diz o caminho de hoje."""
    for arquivo in (ENSAIO, PUBLICADO):
        texto = re.sub(r"\s+", " ", arquivo.read_text(encoding="utf-8"))
        if LISTA_DE_MOVER not in texto:
            continue
        assert "gesto de terminal" in texto, (
            f"{arquivo.name}: a promessa saiu mas nada entrou no lugar — a "
            "pessoa fica sem saber como mover o controle."
        )
        assert "bluetooth-varios-adaptadores" in texto, (
            f"{arquivo.name}: o texto novo não diz ONDE está o passo a passo. "
            "Tirar a promessa e não apontar o caminho troca um defeito por outro."
        )


def test_a_correcao_esta_no_molde_e_nao_so_no_html() -> None:
    assert PROMESSA not in MOLDE.read_text(encoding="utf-8"), (
        "a promessa voltou ao molde — a próxima geração do mapa-das-portas a devolve."
    )


def test_a_tela_so_promete_o_que_tem_chamador() -> None:
    ponte_ligada = bool(
        list((RAIZ / "src").rglob("*.py"))
        and [
            p
            for p in (RAIZ / "src").rglob("*.py")
            if "bt_ponte_privilegiada" in p.read_text(encoding="utf-8", errors="ignore")
        ]
    )
    texto = PUBLICADO.read_text(encoding="utf-8")
    if ponte_ligada:
        return
    assert PROMESSA not in texto, (
        "a tela promete parear e NENHUM Python chama a ponte "
        "(`bt_ponte_privilegiada` não aparece em src/). Ver PONTE-SEM-CHAMADOR-01."
    )
