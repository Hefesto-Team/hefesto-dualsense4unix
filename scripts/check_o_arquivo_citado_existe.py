#!/usr/bin/env python3
from __future__ import annotations

import csv
import io
import os
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
RAIZES_CITAVEIS = ("src/", "tests/", "scripts/", "docs/", "assets/", "packaging/", ".github/", "flatpak/")
ENTRE_CRASES = re.compile(r"`([^`\s]+)`")
LIGACAO = re.compile(r"\]\(([^)\s#]+)(?:#[^)]*)?\)")
TESTE_CITADO = re.compile(r"\btest_[a-z0-9_]{6,}\b")
SEM_NOME_FIXO = re.compile(r"[*<>{}…$]")
DE_FORA = "<!-- ref-externa"
NOTA_DO_COMMIT = "ficaram no commit"
GUARDADOS_NO_COMMIT = ("docs/data/ensaios.csv", "scripts/ensaios", "scripts/ensaio_")
ELO_AO_COMMIT = "/c0d5ee7b0f/"
MAPA = ".github/CONTRIBUTING.md"
PACOTE = re.compile(r"^src/hefesto_dualsense4unix/([a-z_]+)/.+\.py$")
MAPA_DOS_CONTROLES = "docs/data/mapa-controles.csv"
A_PROVAR = "a-provar"
TETO_A_PROVAR = 7
FONTES_CITADAS_EM = ("src/", "docs/protocol/")
TEXTO_QUE_CITA = (".py", ".md", ".json", ".js", ".css")
FONTE_EXTERNA = re.compile(
    r"(?:(?:raw\.githubusercontent|(?:api\.|gist\.|www\.)?github)\.com/(?:repos/)?([\w-]+/[\w.-]+)"
    r"|\bgitlab(?:\.[\w-]+)+/(?!api/)([\w-]+/[\w.-]+)"
    r"|(?<![\w./-])([\w-]+/[\w.-]+)@[0-9a-f]{7,40}\b|\b([\w-]+\.fandom\.com)/)")
DA_CASA = "Hefesto-Team/"
AGRADECIMENTO = re.compile(r"^## (?:<img[^>]*>)?Quem abriu o caminho\n(.*?)(?=^## |\Z)", re.MULTILINE | re.DOTALL)
CREDITOS = re.compile(r"^CRÉDITOS: .*?(?=^MATERIAL )", re.MULTILINE | re.DOTALL)
ITEM = re.compile(r"^ *- (.*?)(?=^ *- |^\s*$|\Z)", re.MULTILINE | re.DOTALL)
SELO = re.compile(r"\[!\[([^\]]+)\]\([^)]*\)\]\(([^)]+)\)")
ENTRE_NOMES = re.compile(r"[(),]|\s+e\s+|\.\s*$")
LICENCA = re.compile(r"\b(?:[AL]?GPL|MPL|MIT|BSD|Apache|Zlib|CC BY|Unlicense)|licença")
PROVA_DE_TESTE = re.compile(r"^tests/(?:[^/]+/)*test_[^/]+\.py$")


def caminho_citado(cru: str) -> str | None:
    limpo = re.sub(r":[\d,\-]+$", "", cru.rstrip(".,;:"))
    if not limpo.startswith(RAIZES_CITAVEIS) or SEM_NOME_FIXO.search(limpo):
        return None
    return limpo.rstrip("/")


def achados(textos: dict[str, str], existentes: frozenset[str], testes: str) -> list[str]:
    pastas = {str(pai) for nome in existentes for pai in Path(nome).parents}
    ruins: list[str] = []
    for nome, texto in sorted(textos.items()):
        guardados = GUARDADOS_NO_COMMIT if NOTA_DO_COMMIT in texto else ()
        for n, linha in enumerate(texto.splitlines(), 1):
            if DE_FORA in linha:
                continue
            alvos = [c for c in map(caminho_citado, ENTRE_CRASES.findall(linha)) if c]
            alvos += [os.path.normpath(str(Path(nome).parent / alvo))
                      for alvo in LIGACAO.findall(linha) if not re.match(r"[a-z]+:", alvo)]
            ruins += [f"{nome}:{n}: {alvo} não existe no repositório"
                      for alvo in alvos if alvo not in existentes and alvo not in pastas
                      and not alvo.startswith(guardados)]
            ruins += [f"{nome}:{n}: o teste {teste} não existe em tests/"
                      for teste in TESTE_CITADO.findall(linha)
                      if f"def {teste}(" not in testes and f"tests/unit/{teste}.py" not in existentes
                      and not any(f"/{teste}.py" in alvo for alvo in alvos)
                      and ELO_AO_COMMIT not in linha]
    return ruins


def fora_do_mapa(mapa: str, existentes: frozenset[str]) -> list[str]:
    pacotes = sorted({m.group(1) for m in map(PACOTE.match, existentes) if m})
    return [f"{MAPA}: o pacote {pacote}/ não está no mapa" for pacote in pacotes if f"`{pacote}/" not in mapa]


def fontes_sem_credito(textos: dict[str, str], creditos: str) -> list[str]:
    ruins: list[str] = []
    for nome, texto in sorted(textos.items()):
        for n, linha in enumerate(texto.splitlines(), 1):
            fontes = dict.fromkeys(next(filter(None, achado)).removesuffix(".git").rstrip(".")
                                   for achado in FONTE_EXTERNA.findall(linha))
            ruins += [f"{nome}:{n}: a fonte {fonte} não está nos créditos do NOTICE"
                      for fonte in fontes if not fonte.startswith(DA_CASA)
                      and not re.search(rf"(?<![\w-]){re.escape(fonte)}(?![\w-])", creditos, re.IGNORECASE)]
    return ruins


def nomes_do_readme_sem_credito(readme: str, notice: str) -> list[str]:
    agradecimento, creditos = AGRADECIMENTO.search(re.sub(r"(?s)<!--.*?--!?>", "", readme)), CREDITOS.search(notice)
    if agradecimento is None or creditos is None:
        return ["README.md: falta «Quem abriu o caminho», ou faltam os créditos do NOTICE"]
    completos = [re.sub(r"https://\S+", "", item) for item in (" ".join(i.split()) for i in ITEM.findall(creditos.group(0)))
                 if "https://" in item and LICENCA.search(item)]
    nomes = [re.sub(r"^[ao] ", "", nome.strip()) for item in ITEM.findall(agradecimento.group(1))
             for nome in ENTRE_NOMES.split(re.sub(r"^[^:]*: ", "", " ".join(item.split()))) if nome.strip()]
    selos = SELO.findall(agradecimento.group(1))
    nomes += [re.sub(r"^(?:de|[ao]) ", "", nome.strip()) for rotulo, _ in selos for nome in ENTRE_NOMES.split(rotulo) if nome.strip()]
    enderecos = set(re.findall(r"https://[^\s,)]+", creditos.group(0)))
    return [f"README.md: {nome} não está no NOTICE com endereço e licença" for nome in dict.fromkeys(nomes)
            if not any(re.search(rf"(?<!\w){re.escape(nome)}(?!\w)", item, re.IGNORECASE) for item in completos)] + [
        f"README.md: o selo de {rotulo} leva a {url}, que não está no NOTICE" for rotulo, url in selos if url not in enderecos]


def paridade_sem_prova(texto_do_csv: str, existentes: frozenset[str],
                       ler: Callable[[str], str] = lambda nome: (RAIZ / nome).read_text(encoding="utf-8"),
                       teto: int | None = None) -> list[str]:
    teto = TETO_A_PROVAR if teto is None else teto
    ruins: list[str] = []
    a_provar = 0
    for linha in csv.DictReader(io.StringIO(texto_do_csv)):
        chave, controle = (linha.get("chave") or "").strip(), (linha.get("controle") or "").strip()
        prova = (linha.get("prova") or "").strip()
        afirma = "sim" in ((linha.get("cabo_aciona") or "").strip(), (linha.get("radio_aciona") or "").strip())
        if prova == A_PROVAR:
            a_provar += 1
            if not afirma:
                ruins.append(f"{MAPA_DOS_CONTROLES}: `{chave}` (`{controle}`) é `{A_PROVAR}` sem afirmar `sim`")
        elif not prova:
            ruins += [f"{MAPA_DOS_CONTROLES}: `{chave}` (`{controle}`) afirma `sim` sem prova"] if afirma else []
        elif prova not in existentes:
            ruins.append(f"{MAPA_DOS_CONTROLES}: a prova `{prova}` não existe")
        elif not PROVA_DE_TESTE.match(prova):
            ruins.append(f"{MAPA_DOS_CONTROLES}: a prova `{prova}` não é um teste de tests/")
        elif not re.search(rf"(?<![\w.]){re.escape(chave)}(?!\.?\w)", ler(prova)):
            ruins.append(f"{MAPA_DOS_CONTROLES}: a prova `{prova}` não fala de `{chave}`")
    if a_provar > teto:
        ruins.append(f"{MAPA_DOS_CONTROLES}: {a_provar} células `{A_PROVAR}`, acima do teto {teto}")
    elif a_provar < teto:
        ruins.append(f"{MAPA_DOS_CONTROLES}: {a_provar} células `{A_PROVAR}`; baixe o TETO_A_PROVAR de {teto} "
                     f"para {a_provar}")
    return ruins


def main() -> int:
    saida = subprocess.run(["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True, check=True)
    existentes = frozenset(saida.stdout.splitlines())
    textos = {nome: (RAIZ / nome).read_text(encoding="utf-8")
              for nome in existentes if nome.endswith(".md") and (RAIZ / nome).is_file()}
    testes = "\n".join((RAIZ / nome).read_text(encoding="utf-8")
                       for nome in existentes if nome.startswith("tests/") and nome.endswith(".py"))
    ruins = achados(textos, existentes, testes)
    citam = {nome: (RAIZ / nome).read_text(encoding="utf-8") for nome in existentes
             if nome.startswith(FONTES_CITADAS_EM) and nome.endswith(TEXTO_QUE_CITA) and (RAIZ / nome).is_file()}
    notice = (RAIZ / "NOTICE").read_text(encoding="utf-8")
    ruins += fontes_sem_credito(citam, notice)
    ruins += nomes_do_readme_sem_credito((RAIZ / "README.md").read_text(encoding="utf-8"), notice)
    ruins += fora_do_mapa(textos.get(MAPA, ""), existentes)
    ruins += paridade_sem_prova((RAIZ / MAPA_DOS_CONTROLES).read_text(encoding="utf-8"), existentes)
    print("\n".join(ruins))
    return 1 if ruins else 0


if __name__ == "__main__":
    sys.exit(main())
