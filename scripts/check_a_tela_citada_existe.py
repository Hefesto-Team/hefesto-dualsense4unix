#!/usr/bin/env python3
from __future__ import annotations

import ast
import html
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
INTERFACE = "src/hefesto_dualsense4unix/interface"
GUIA_DAS_ABAS = "docs/usage/abas.md"
GUIA_DOS_EMULADORES = "docs/usage/emuladores-pelo-dsu.md"
GUIAS_DA_TELA = frozenset({GUIA_DAS_ABAS, "README.md", GUIA_DOS_EMULADORES})
GESTOS_QUE_O_GUIA_CITA = (
    (GUIA_DAS_ABAS, "desenho_da_experimental.py", "ROTULO_DO_MOVIMENTO"),
    (GUIA_DOS_EMULADORES, "desenho_da_experimental.py", "ROTULO_DO_MOVIMENTO"),
)
ABA_NA_BARRA = re.compile(r'class="aba(?: ativa)?" href="[^"]+">([^<]+)<')
ABA_CITADA = re.compile(r"\baba ([A-ZÁÉÍÓÚÂÊÔ][a-záéíóúâêôãõç]+)")
NEGRITO = re.compile(r"\*\*([^*]{2,60})\*\*")
ENTRE_ASPAS = re.compile(r"«([A-ZÁÉÍÓÚÂÊÔ][^»{}%`_.]{1,50})»")
DE_OUTRO_PROGRAMA = frozenset({"Unknown Controller Support", "Device Not Supported", "Área de status"})


def textos_do_python(arquivo: Path) -> list[tuple[int, str]]:
    try:
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
    except SyntaxError:
        return []
    return [(no.lineno, no.value) for no in ast.walk(arvore)
            if isinstance(no, ast.Constant) and isinstance(no.value, str)]


def linhas_de(arquivo: Path) -> list[tuple[int, str]]:
    if arquivo.suffix == ".py":
        return textos_do_python(arquivo)
    return list(enumerate(arquivo.read_text(encoding="utf-8").splitlines(), 1))


def vocabulario(raiz: Path) -> tuple[str, frozenset[str]]:
    paginas = sorted((raiz / INTERFACE / "paginas").glob("*.html"))
    cru = " ".join(p.read_text(encoding="utf-8") for p in paginas)
    abas = frozenset(nome.strip() for nome in ABA_NA_BARRA.findall(cru))
    do_codigo = " ".join(texto for arquivo in sorted((raiz / INTERFACE).rglob("*.py"))
                         for _, texto in textos_do_python(arquivo))
    return re.sub(r"\s+", " ", html.unescape(cru + " " + do_codigo)), abas


def pedacos(termo: str) -> list[str]:
    return [p.strip(" .:,…") for p in re.split(r" · | / ", termo) if p.strip(" .:,…")]


def achados(raiz: Path, nomes: list[str]) -> list[str]:
    tela, abas = vocabulario(raiz)
    ruins: list[str] = []
    for nome in nomes:
        da_interface = nome.startswith(INTERFACE + "/")
        for n, texto in linhas_de(raiz / nome):
            ruins += [f"{nome}:{n}: aba «{aba}» não está na barra"
                      for aba in ABA_CITADA.findall(texto) if aba not in abas]
            if nome in GUIAS_DA_TELA:
                citados = NEGRITO.findall(texto)
            elif nome.endswith(".py") and not da_interface:
                citados = ENTRE_ASPAS.findall(texto)
            else:
                citados = []
            ruins += [f"{nome}:{n}: «{pedaco}» não está na tela"
                      for termo in citados for pedaco in pedacos(termo)
                      if pedaco not in tela and pedaco not in DE_OUTRO_PROGRAMA]
    return ruins


def rotulo_da_tela(arquivo: Path, constante: str) -> str:
    for no in ast.parse(arquivo.read_text(encoding="utf-8")).body:
        if (isinstance(no, ast.Assign) and isinstance(no.value, ast.Constant)
                and constante in {alvo.id for alvo in no.targets if isinstance(alvo, ast.Name)}):
            return str(no.value.value)
    return ""


def gestos_sem_guia(raiz: Path) -> list[str]:
    ruins: list[str] = []
    for guia, arquivo, constante in GESTOS_QUE_O_GUIA_CITA:
        rotulo = rotulo_da_tela(raiz / INTERFACE / arquivo, constante)
        texto = (raiz / guia).read_text(encoding="utf-8")
        if not rotulo:
            ruins.append(f"{INTERFACE}/{arquivo}: falta o rótulo {constante}, que {guia} tem de citar")
        elif rotulo not in re.sub(r"\s+", " ", texto):
            ruins.append(f"{guia}: falta citar «{rotulo}», que a tela tem")
    return ruins


def do_repositorio(raiz: Path) -> list[str]:
    saida = subprocess.run(["git", "ls-files", "README.md", "docs/usage", "docs/protocol", "src"], cwd=raiz,
                           capture_output=True, text=True, check=True)
    return [nome for nome in saida.stdout.splitlines() if nome.endswith((".md", ".py"))]


def main() -> int:
    sys.path.insert(0, str(RAIZ / "src"))
    from hefesto_dualsense4unix.interface import gerar

    gerar.garantir(em_dia=True)
    ruins = achados(RAIZ, do_repositorio(RAIZ)) + gestos_sem_guia(RAIZ)
    print("\n".join(ruins))
    return 1 if ruins else 0


if __name__ == "__main__":
    sys.exit(main())
