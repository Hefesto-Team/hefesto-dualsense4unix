"""Todo gesto registrado tem um elemento que o manda.

Nasceu de A-INTERFACE-SO-GUARDA-GESTO-QUE-A-TELA-MANDA-01.

Gesto sem elemento é código morto com camada, prova e linha de mapa. A régua cruza os gestos
registrados em `pacotes.GESTOS` com os atributos (`data-gesto`, `data-hef-gesto`, `data-papel`) e os
nomes entre aspas das páginas publicadas, do desenho e dos montadores de HTML fora de `pacotes/`.
O que só o pacote monta em tempo de execução, ou ainda não tem elemento achado, fica declarado
abaixo com a razão, e a lista só encolhe: o gesto que a régua passa a achar sai da declaração.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

import hefesto_dualsense4unix

INTERFACE = Path(hefesto_dualsense4unix.__file__).parent / "interface"
RAIZ = INTERFACE.parents[2]

MONTADOS_PELO_PACOTE: dict[tuple[str, str], str] = {
    ("08-conexoes.html", "externo-modo"):
        "o cartão do aparelho de fora nasce em `GESTOS_DO_EXTERNO`, no pacote da 08",
    ("08-conexoes.html", "externo-botoes"):
        "o cartão do aparelho de fora nasce em `GESTOS_DO_EXTERNO`, no pacote da 08",
    ("mapa-do-controle.html", "mapa-usar-em"):
        "o chip «mais» do jogo é montado pelo pacote do mapa do controle",
}

SEM_ELEMENTO_ACHADO: dict[tuple[str, str], str] = {
    ("*", "pecas-do-grupo"):
        "o registro existe e nenhum montador de HTML o nomeia; a sprint de retirar fecha a conta",
}


def _pacotes() -> Any:
    if str(INTERFACE) not in sys.path:
        sys.path.insert(0, str(INTERFACE))
    import pacotes

    pacotes._carregar_tudo()
    return pacotes


def _texto_da_tela() -> str:
    partes: list[str] = []
    for arquivo in INTERFACE.rglob("*"):
        if not arquivo.is_file() or arquivo.suffix not in (".py", ".html", ".js", ".css"):
            continue
        if "pacotes" in arquivo.relative_to(INTERFACE).parts:
            continue
        partes.append(arquivo.read_text(encoding="utf-8", errors="ignore"))
    for arquivo in (RAIZ / "mockup").glob("*.html"):
        partes.append(arquivo.read_text(encoding="utf-8"))
    return "\n".join(partes)


def _tem_elemento(nome: str, texto: str) -> bool:
    alvo = re.escape(nome)
    return re.search(
        rf"""["']{alvo}["']|data-(?:hef-)?gesto=\\?["']{alvo}|data-papel=\\?["']{alvo}""",
        texto) is not None


def gestos_sem_elemento(registrados: Any) -> list[tuple[str, str]]:
    texto = _texto_da_tela()
    return sorted(chave for chave in registrados if not _tem_elemento(chave[1], texto))


def test_todo_gesto_registrado_tem_elemento_ou_esta_declarado() -> None:
    sem = set(gestos_sem_elemento(_pacotes().GESTOS))
    declarados = set(MONTADOS_PELO_PACOTE) | set(SEM_ELEMENTO_ACHADO)
    novos = sorted(sem - declarados)
    assert not novos, (
        f"gesto registrado sem elemento em página, desenho ou montador: {novos}. "
        f"Tire o gesto, a linha da camada e a prova, ou declare-o com a razão.")


def test_a_declaracao_so_encolhe() -> None:
    sem = set(gestos_sem_elemento(_pacotes().GESTOS))
    velhos = sorted((set(MONTADOS_PELO_PACOTE) | set(SEM_ELEMENTO_ACHADO)) - sem)
    assert not velhos, (
        f"declarado sem elemento, mas a régua o achou (ou o gesto saiu): {velhos}. "
        f"Tire-o da declaração.")


def test_os_tres_gestos_da_sprint_nao_voltam() -> None:
    registrados = set(_pacotes().GESTOS)
    assert ("04-iluminacao.html", "apagar") not in registrados
    assert ("03-gatilhos.html", "modo") not in registrados
    assert ("*", "criar-efeito") not in registrados


def test_a_regua_morde_gesto_sem_elemento() -> None:
    """MORDIDA: um gesto que nenhuma página nomeia aparece na lista."""
    registrados = dict(_pacotes().GESTOS)
    registrados[("04-iluminacao.html", "gesto-fantasma-sem-botao")] = lambda *a: None
    assert ("04-iluminacao.html", "gesto-fantasma-sem-botao") in gestos_sem_elemento(registrados)


def test_sem_o_piloto_o_lancador_diz_a_falha_e_nao_abre_outra_tela(monkeypatch: Any) -> None:
    from hefesto_dualsense4unix.interface import abrir

    assert abrir.CANDIDATOS_DO_PILOTO == ("hefesto_dualsense4unix.interface.hefesto_vivo",)
    assert abrir.achar_o_piloto() == abrir.CANDIDATOS_DO_PILOTO[0]
    monkeypatch.setattr(abrir.importlib.util, "find_spec", lambda nome: None)
    assert abrir.achar_o_piloto() is None
