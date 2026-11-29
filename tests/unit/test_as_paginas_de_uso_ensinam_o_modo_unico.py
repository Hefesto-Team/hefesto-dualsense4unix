"""As páginas de uso ensinam o modo único (D-2710-O-MODO-E-UM-SO-PARA-TODOS-OS-CONTROLES).

O modo vale para todos os controles, cabo e rádio, do jogador 1 ao 4. O README e as páginas de
`docs/usage` listam os seis modos que a aba Jogar mostra, dizem o PS + R3 e o PS + L3 como o
código os anda, e não ensinam mais a máscara de cada controle.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from hefesto_dualsense4unix.daemon.subsystems import hotkey

RAIZ = Path(__file__).resolve().parents[2]
JOGAR = RAIZ / "src/hefesto_dualsense4unix/interface/paginas/01-jogar.html"  # (noqa-acento)
NAVEGACAO = JOGAR.with_name("06-navegacao.html")
MOUSE = RAIZ / "src/hefesto_dualsense4unix/daemon/subsystems/mouse.py"
README = RAIZ / "README.md"
MODOS = RAIZ / "docs" / "usage" / "modos.md"
HOTKEYS = RAIZ / "docs" / "usage" / "hotkeys.md"

NOME_DO_MODO = {
    "dualsense": "Sony DualSense",
    "xbox": "Xbox",
    "nintendo": "Nintendo Pro",
    "nativo": "Nativo",
    "steam": "Steam Input",
    "navegacao": "Navegação",
}
NOME_NA_PONTE = {"dualsense": "Sony DualSense", "xbox": "Xbox", "mouse_teclado": "Navegação"}
NOME_NA_MASCARA = {"dualsense": "Sony DualSense", "xbox": "Xbox", "nintendo": "Nintendo Pro"}

FRASES_DO_TEMPO_DA_MASCARA = (
    re.compile(r"máscara de cada controle", re.IGNORECASE),
    re.compile(r"troca a máscara do (?:jogador|controle)", re.IGNORECASE),
    re.compile(r"Aceita[^.]*`mascara`", re.IGNORECASE),
    re.compile(r"Analógico Virtual"),
)


def _paginas_de_uso() -> list[Path]:
    return [README, *sorted((RAIZ / "docs" / "usage").glob("*.md"))]


def _modos_da_aba_jogar() -> set[str]:
    return set(re.findall(r'data-gesto="modo-([a-z]+)"', JOGAR.read_text(encoding="utf-8")))


def _paragrafo_do_modo(texto: str) -> str:
    achados = [p for p in texto.split("\n\n") if "**Modo**" in p]
    assert achados, "o README não explica mais o Modo da aba Jogar"
    return achados[0]


def _linha_do_gesto(texto: str, gesto: str) -> str:
    achadas = [ln for ln in texto.splitlines() if ln.startswith(f"| {gesto} |")]
    assert achadas, f"a tabela de gestos não tem a linha do {gesto}"
    return achadas[0]


def _na_ordem(linha: str, nomes: list[str]) -> bool:
    posicoes = [linha.find(n) for n in nomes]
    return all(p >= 0 for p in posicoes) and posicoes == sorted(posicoes)


def test_a_aba_jogar_so_tem_os_modos_que_a_tabela_conhece() -> None:
    """Um sétimo modo na tela reprova aqui até as páginas o nomearem."""
    assert _modos_da_aba_jogar() == set(NOME_DO_MODO), _modos_da_aba_jogar()


def test_o_readme_lista_os_seis_modos_da_aba_jogar() -> None:
    paragrafo = _paragrafo_do_modo(README.read_text(encoding="utf-8"))
    modos = _modos_da_aba_jogar()
    faltam = [n for g, n in NOME_DO_MODO.items() if g in modos and n not in paragrafo]
    assert not faltam, f"o README não cita o modo {faltam} que a aba Jogar mostra"


def test_o_modos_md_lista_os_seis_modos_da_aba_jogar() -> None:
    texto = MODOS.read_text(encoding="utf-8")
    faltam = [n for g, n in NOME_DO_MODO.items() if g in _modos_da_aba_jogar()
              and f"| **{n}** |" not in texto]
    assert not faltam, f"a tabela de modos de modos.md não tem {faltam}"


def test_o_ps_l3_e_o_ps_r3_andam_como_o_codigo_anda() -> None:
    texto = HOTKEYS.read_text(encoding="utf-8")
    ciclo_l3 = [NOME_NA_MASCARA[m] for m in hotkey.CICLO_DE_MASCARAS]
    ciclo_r3 = [NOME_NA_PONTE[p] for p in hotkey.CICLO_DE_PONTES]
    assert _na_ordem(_linha_do_gesto(texto, "PS + L3"), ciclo_l3), (
        f"o PS + L3 anda {ciclo_l3} em todos os controles; a linha do hotkeys.md diz outra coisa")
    assert _na_ordem(_linha_do_gesto(texto, "PS + R3"), ciclo_r3), (
        f"o PS + R3 anda {ciclo_r3} em todos os controles; a linha do hotkeys.md diz outra coisa")
    assert "todos os controles" in _linha_do_gesto(texto, "PS + L3")
    assert "todos os controles" in _linha_do_gesto(texto, "PS + R3")


@pytest.mark.parametrize("arquivo", _paginas_de_uso(), ids=lambda p: p.name)
def test_nenhuma_pagina_ensina_a_mascara_de_cada_controle(arquivo: Path) -> None:
    texto = arquivo.read_text(encoding="utf-8")
    achadas = [f.pattern for f in FRASES_DO_TEMPO_DA_MASCARA if f.search(texto)]
    assert not achadas, f"{arquivo.name} ainda ensina o que o modo único tirou: {achadas}"


def test_a_pagina_de_perfis_diz_o_que_vira_a_mascara_de_um_perfil_antigo() -> None:
    texto = (RAIZ / "docs" / "usage" / "creating-profiles.md").read_text(encoding="utf-8")
    assert re.search(r"perfil antigo[^.]*`mascara`[^.]*modo de todos os controles", texto), (
        "a página não diz que a `mascara` de um perfil antigo carrega e vale como o modo de todos")


def test_o_hotkeys_md_diz_quem_move_o_cursor_como_o_codigo_e_a_tela() -> None:
    """Na Navegação o clique e o cursor seguem só do P1 (`mouse.py`), as teclas de todos, e a
    página não cita rótulo que a aba Navegação perdeu."""
    codigo = re.sub(r"\s+", " ", MOUSE.read_text(encoding="utf-8"))
    assert "O clique, o cursor e os botões que o ajuste prende ao cursor seguem só do P1" in codigo
    texto = re.sub(r"\s+", " ", HOTKEYS.read_text(encoding="utf-8"))
    assert "ele e o clique andam pelo controle do jogador 1" in texto
    assert "as teclas da aba Navegação valem em todos os controles" in texto
    navegacao = re.sub(r"<[^>]+>", " ", NAVEGACAO.read_text(encoding="utf-8"))
    for rotulo in re.findall(r"«([^»]+)» na aba\s+Navegação", texto):
        assert rotulo in navegacao, f"o hotkeys.md cita «{rotulo}», que a aba Navegação não mostra"
    assert "Navega o PC" in navegacao or "Navega o PC" not in texto, (
        "o hotkeys.md cita «Navega o PC», e a aba Navegação não tem mais esse rótulo")
