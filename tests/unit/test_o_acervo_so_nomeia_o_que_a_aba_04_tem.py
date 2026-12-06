"""Toda célula do acervo que fala da aba Iluminação só nomeia o que a página da aba tem hoje.

A linha «Opções» e o botão «Desligar» saíram (a lista «Efeito» e o trilho «Brilho» em 0% tomaram o
lugar), e o interruptor «Cores automáticas por controle» virou o botão «Modo automático». A régua
lê as linhas e os textos de `paginas/04-iluminacao.html`: os dois O-COMO, célula por célula, e o
`html_faz` das linhas da 04 na paridade não citam nome que saiu, toda «linha» citada ao lado da
aba é uma linha da página, e a lista das linhas é a da página, na ordem.
"""
from __future__ import annotations

import csv
import pathlib
import re

RAIZ = pathlib.Path(__file__).resolve().parents[2]
PAGINA = RAIZ / "src/hefesto_dualsense4unix/interface/paginas/04-iluminacao.html"
O_COMO = (
    RAIZ / "docs/method/2026-09-07-O-COMO-DO-MAPA-o-gesto-das-178-celulas.md",
    RAIZ / "docs/method/2026-09-07-O-COMO-DAS-21-o-gesto-exato-de-cada-linha.md",
)
PARIDADE = RAIZ / "docs/data/paridade-gtk-html.csv"
SAIRAM = {
    "Opções": "a linha das ações; a última linha é «Efeito» desde 14/10/2026",
    "Desligar": "o botão da barra; a barra apaga com o trilho «Brilho» em 0%",
    "Cores automáticas por controle": "o interruptor; hoje é o botão «Modo automático»",
    "Modo [Pp]ersonalizado": "o par virou um botão só, «Modo automático», que se aperta e solta",
}
DO_MENU = re.compile(r"botão direito")
LISTA = r"«?Controle»?, «?Modelo»?(?:, «?[\wÀ-ú]+»?)* e «?[\wÀ-ú]+»?"


def _texto_visivel() -> str:
    """A página sem `<script>` e `<style>` (o menu do botão direito tem o «Desligar» do serviço)."""
    pagina = PAGINA.read_text(encoding="utf-8")
    pagina = re.sub(r"<(script|style)\b.*?</\1>", " ", pagina, flags=re.S)
    return re.sub(r"<[^>]+>", " ", pagina)


def _as_linhas() -> list[str]:
    return re.findall(r'class="sec-rot"[^>]*>([^<]+)<', PAGINA.read_text(encoding="utf-8"))


def _as_frases_da_aba() -> list[tuple[str, str, bool]]:
    """(onde, frase, cita a aba): as células do O-COMO da Iluminação e o `html_faz` da 04."""
    frases = []
    for arquivo in O_COMO:
        for celula in arquivo.read_text(encoding="utf-8").split("\n## "):
            if "Iluminação" in celula:
                onde = f"{arquivo.name}: {celula[:50]}"
                frases += [(onde, f, "Iluminação" in f)
                           for f in re.split(r"(?<=\.)\s|\n", celula) if f.strip()]
    with PARIDADE.open(encoding="utf-8") as linhas:
        for linha in csv.DictReader(linhas):
            if linha["aba"] == "04-iluminacao":
                onde = f"{PARIDADE.name}: {linha['feature'][:50]}"
                frases.append((onde, linha["html_faz"], True))
    return frases


def test_os_nomes_que_sairam_nao_estao_na_pagina_de_hoje() -> None:
    """A lista não guarda nome vivo: se um voltar à página, a régua cai aqui e se reescreve."""
    visivel = _texto_visivel()
    vivos = [nome for nome in SAIRAM if re.search(rf"\b{nome}\b", visivel)]
    assert not vivos, vivos
    assert _as_linhas()[-1] == "Efeito", _as_linhas()


def test_nenhuma_celula_da_aba_04_nomeia_controle_que_saiu() -> None:
    erros = [f"{onde} → «{m[1]}» ({porque}): {frase[:120]}"
             for onde, frase, _cita in _as_frases_da_aba() if not DO_MENU.search(frase)
             for nome, porque in SAIRAM.items()
             for m in re.finditer(rf"«[^»]*?\b({nome})\b[^»]*»", frase)]
    assert not erros, "\n".join(erros)


def test_toda_linha_citada_ao_lado_da_aba_e_uma_linha_da_pagina() -> None:
    linhas = set(_as_linhas())
    erros = [f"{onde} → linha «{nome}»: {trecho[:120]}"
             for onde, frase, cita in _as_frases_da_aba() if cita
             for trecho in frase.split(";") if "Iluminação" in trecho
             for nome in re.findall(r"\blinhas? «([^»]+)»", trecho) if nome not in linhas]
    assert not erros, "\n".join(erros)


def test_a_lista_das_linhas_da_aba_e_a_da_pagina_na_ordem() -> None:
    linhas = _as_linhas()
    achadas = [re.findall(r"«?([A-ZÀ-Ú][\wÀ-ú]*)»?", m[0])
               for _onde, frase, _cita in _as_frases_da_aba()
               for m in re.finditer(LISTA, frase)]
    assert achadas, "o acervo perdeu a lista das linhas da aba Iluminação"
    erros = [lista for lista in achadas if lista != linhas]
    assert not erros, (linhas, erros)
