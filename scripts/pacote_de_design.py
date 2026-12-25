#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from types import ModuleType
from typing import Any

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
GUIA = "docs/design/PARA-QUEM-DESENHA.md"
MANIFESTO = "manifesto.json"
LEIA = "LEIA-PRIMEIRO.md"
LEIA_DA_VOLTA = "volta/LEIA.md"
CHAVES_DO_ITEM = ("caminho", "tipo", "origem", "figma")
ARQUIVOS_DA_RAIZ = (LEIA, MANIFESTO)
PASTAS_DO_PACOTE = (
    "variaveis/", "telas/", "marca/logo/", "marca/icones/", "marca/glifos/", "marca/controles/", "marca/fontes/",
    "volta/",
)
TELAS = "telas/"
PARTES = (("design_tokens", "variaveis/"), ("design_telas", TELAS), ("design_marca", "marca/"))
LIXO_DE_SISTEMA = ("__MACOSX",)
ARQUIVOS_DE_SISTEMA = (".DS_Store", "Thumbs.db", "desktop.ini")
DATA_FIXA = (1980, 1, 1, 0, 0, 0)
RECUSA = "recusado"

TEXTO_DA_VOLTA = """# Como devolver o trabalho

O pacote volta no mesmo formato em que saiu. A volta lê as mesmas pastas e os mesmos nomes de arquivo.

## No pacote

1. Edite dentro das pastas, sem renomear nem mover: `variaveis/`, `marca/logo/`, `marca/icones/`,
   `marca/glifos/`, `marca/controles/` e `marca/fontes/`.
2. As variáveis voltam em JSON no formato DTCG, com os mesmos nomes de arquivo, de coleção, de modo e de variável.
   Variável nova pode entrar e volta como proposta; a que some do arquivo fica como está no código.
3. Os vetores voltam em SVG, com o nome do arquivo que substituem e o mesmo nome das camadas. Arquivo novo entra na
   pasta do seu tipo e volta como proposta.
4. O resto volta por esta pasta `volta/`, que se lê e não se aplica: as notas, as referências e os comentários aqui
   mesmo, e as telas redesenhadas em `volta/telas/` (crie a pasta), em PNG ou PDF, com o nome da tela no começo do
   arquivo, por exemplo `01-jogar-claro.png`. A tela do Hefesto muda pelo mockup escolhido, nunca direto da imagem.
5. Arquivo fora destas pastas é recusado na volta. Arquivos de sistema (`__MACOSX`, `.DS_Store`, `Thumbs.db`)
   são ignorados.
6. Feche num `.zip` a pasta inteira (com o `manifesto.json`) e devolva.

## No código

```
python3 scripts/pacote_de_design.py importar hefesto-design-<versão>.zip
python3 scripts/pacote_de_design.py importar hefesto-design-<versão>.zip --aplicar
```

O primeiro só mostra o que mudaria, uma linha por mudança, sem escrever nada. O segundo aplica na árvore em que roda;
a volta se aplica numa worktree, passa pelos portões do desenho e a tela muda só com o mockup escolhido. Linhas que
começam por «a mão» ou trazem «revisar» são avisos: não se aplicam sozinhas. Se a régua de contraste recusar um
modo, nada se escreve.
"""


class PacoteRecusado(Exception):
    pass


def versao(raiz: Path) -> str:
    texto = (raiz / "pyproject.toml").read_text(encoding="utf-8")
    projeto = texto.split("[project]", 1)[-1]
    achado = re.search(r'^version\s*=\s*"([^"]+)"', projeto, re.MULTILINE)
    if not achado:
        raise PacoteRecusado("o pyproject.toml não diz a versão do projeto")
    return achado.group(1)


def carregar_partes(sem_telas: bool = False) -> list[tuple[ModuleType, str]]:
    if str(AQUI) not in sys.path:
        sys.path.insert(0, str(AQUI))
    carregadas = []
    for nome, pasta in PARTES:
        if sem_telas and nome == "design_telas":
            continue
        arquivo = AQUI / f"{nome}.py"
        if not arquivo.is_file():
            raise PacoteRecusado(f"falta a parte {arquivo.relative_to(RAIZ)}")
        molde = importlib.util.spec_from_file_location(nome, arquivo)
        assert molde and molde.loader
        modulo = importlib.util.module_from_spec(molde)
        sys.modules[nome] = modulo
        molde.loader.exec_module(modulo)
        carregadas.append((modulo, pasta))
    return carregadas


def resumo(arquivo: Path) -> str:
    return hashlib.sha256(arquivo.read_bytes()).hexdigest()


def no_layout(caminho: str) -> bool:
    if caminho in ARQUIVOS_DA_RAIZ:
        return True
    return any(caminho.startswith(pasta) and len(caminho) > len(pasta) for pasta in PASTAS_DO_PACOTE)


def de_sistema(caminho: str) -> bool:
    partes = PurePosixPath(caminho).parts
    return bool(partes) and (partes[0] in LIXO_DE_SISTEMA or partes[-1] in ARQUIVOS_DE_SISTEMA)


def caminho_seguro(nome: str) -> str:
    if "\\" in nome or nome.startswith("/") or re.match(r"^[A-Za-z]:", nome) or "\x00" in nome:
        raise PacoteRecusado(f"caminho fora do pacote: {nome}")
    partes = PurePosixPath(nome).parts
    if any(parte in ("..", ".") for parte in partes) or not partes:
        raise PacoteRecusado(f"caminho fora do pacote: {nome}")
    return PurePosixPath(*partes).as_posix()


def _fora_da_arvore(raiz: Path, destino: Path) -> None:
    alvo, casa = destino.resolve(), raiz.resolve()
    if alvo == casa or casa in alvo.parents:
        raise PacoteRecusado(f"o pacote se gera fora da árvore, não em {destino}")


def _conferir_itens(pasta: Path, itens: list[dict[str, Any]], parte: str) -> None:
    for item in itens:
        faltam = [chave for chave in CHAVES_DO_ITEM if chave not in item]
        if faltam:
            raise PacoteRecusado(f"a parte {parte} deu item sem {faltam}: {item}")
        caminho = caminho_seguro(item["caminho"])
        if not no_layout(caminho):
            raise PacoteRecusado(f"a parte {parte} pôs {caminho} fora do layout do pacote")
        if not (pasta / caminho).is_file():
            raise PacoteRecusado(f"a parte {parte} listou {caminho}, que não está no pacote")


def _fechar(pasta: Path, arquivo_zip: Path) -> None:
    arquivo_zip.unlink(missing_ok=True)
    with zipfile.ZipFile(arquivo_zip, "w", zipfile.ZIP_DEFLATED) as fechado:
        for arquivo in sorted(p for p in pasta.rglob("*") if p.is_file()):
            info = zipfile.ZipInfo(f"{pasta.name}/{arquivo.relative_to(pasta).as_posix()}", DATA_FIXA)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            fechado.writestr(info, arquivo.read_bytes())


def _da_parte(modulo: Any, verbo: str, *args: Any) -> Any:
    try:
        return getattr(modulo, verbo)(*args)
    except (ValueError, LookupError, OSError, RuntimeError, subprocess.SubprocessError) as erro:
        nome = getattr(modulo, "__name__", "?")
        raise PacoteRecusado(f"a parte {nome} recusou: {erro}") from erro


def exportar(raiz: Path, destino: Path, sem_telas: bool = False,
             partes: list[tuple[Any, str]] | None = None) -> Path:
    _fora_da_arvore(raiz, destino)
    guia = raiz / GUIA
    if not guia.is_file():
        raise PacoteRecusado(f"falta o guia {GUIA}")
    if partes is None:
        partes = carregar_partes(sem_telas)
    nome = f"hefesto-design-{versao(raiz)}"
    pasta = destino / nome
    if pasta.exists():
        shutil.rmtree(pasta)
    pasta.mkdir(parents=True)
    itens: list[dict[str, Any]] = []
    for modulo, _ in partes:
        dados = list(_da_parte(modulo, "exportar", raiz, pasta))
        _conferir_itens(pasta, dados, getattr(modulo, "__name__", "?"))
        itens.extend(dados)
    shutil.copyfile(guia, pasta / LEIA)
    (pasta / LEIA_DA_VOLTA).parent.mkdir(parents=True, exist_ok=True)
    (pasta / LEIA_DA_VOLTA).write_text(TEXTO_DA_VOLTA, encoding="utf-8")
    itens.append({"caminho": LEIA, "tipo": "guia", "origem": GUIA, "figma": "ler antes de abrir o resto"})
    itens.append({"caminho": LEIA_DA_VOLTA, "tipo": "guia", "origem": "scripts/pacote_de_design.py",
                  "figma": "ler antes de devolver"})
    for item in itens:
        item["sha256"] = resumo(pasta / item["caminho"])
    listados = {item["caminho"] for item in itens}
    soltos = sorted(p.relative_to(pasta).as_posix() for p in pasta.rglob("*")
                    if p.is_file() and p.relative_to(pasta).as_posix() not in listados)
    fora = [caminho for caminho in soltos if not no_layout(caminho)]
    if fora:
        raise PacoteRecusado(f"arquivo fora do layout do pacote: {fora}")
    for caminho in soltos:
        itens.append({"caminho": caminho, "tipo": "apoio", "origem": "", "figma": "apoio do item da mesma pasta",
                      "sha256": resumo(pasta / caminho)})
    manifesto = {"pacote": nome, "versao": versao(raiz), "pastas": list(PASTAS_DO_PACOTE),
                 "itens": sorted(itens, key=lambda item: item["caminho"])}
    (pasta / MANIFESTO).write_text(json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    arquivo_zip = destino / f"{nome}.zip"
    _fechar(pasta, arquivo_zip)
    return arquivo_zip


def _prefixo(nomes: list[str]) -> str:
    if MANIFESTO in nomes:
        return ""
    candidatos = {nome[: -len(MANIFESTO)] for nome in nomes
                  if nome.endswith("/" + MANIFESTO) and nome.count("/") == 1}
    if len(candidatos) == 1:
        prefixo = candidatos.pop()
        if all(nome.startswith(prefixo) for nome in nomes):
            return prefixo
    raise PacoteRecusado(f"o pacote não tem {MANIFESTO} na raiz nem numa pasta só")


def _abrir_zip(arquivo_zip: Path, pasta: Path) -> Path:
    with zipfile.ZipFile(arquivo_zip) as aberto:
        membros = []
        for info in aberto.infolist():
            nome = caminho_seguro(info.filename)
            if stat.S_ISLNK(info.external_attr >> 16):
                raise PacoteRecusado(f"atalho no pacote: {info.filename}")
            if info.is_dir() or de_sistema(nome):
                continue
            membros.append((nome, info))
        prefixo = _prefixo([nome for nome, _ in membros])
        conferidos = []
        for nome, info in membros:
            relativo = nome[len(prefixo):]
            if not no_layout(relativo):
                raise PacoteRecusado(f"arquivo fora do layout do pacote: {relativo}")
            conferidos.append((relativo, info))
        for relativo, info in conferidos:
            alvo = (pasta / relativo).resolve()
            if pasta.resolve() not in alvo.parents:
                raise PacoteRecusado(f"caminho fora do pacote: {info.filename}")
            alvo.parent.mkdir(parents=True, exist_ok=True)
            alvo.write_bytes(aberto.read(info))
    return pasta


def _conferir_pasta(pasta: Path) -> Path:
    arquivos = [p for p in pasta.rglob("*") if p.is_file() or p.is_symlink()]
    nomes = [p.relative_to(pasta).as_posix() for p in arquivos if not de_sistema(p.relative_to(pasta).as_posix())]
    prefixo = _prefixo(nomes)
    base = pasta / prefixo if prefixo else pasta
    for arquivo in arquivos:
        relativo = arquivo.relative_to(pasta).as_posix()
        if de_sistema(relativo):
            continue
        if arquivo.is_symlink() or base.resolve() not in arquivo.resolve().parents:
            raise PacoteRecusado(f"atalho no pacote: {relativo}")
        if not no_layout(relativo[len(prefixo):]):
            raise PacoteRecusado(f"arquivo fora do layout do pacote: {relativo[len(prefixo):]}")
    return base


def _mudados_no_pacote(base: Path) -> list[str]:
    try:
        manifesto = json.loads((base / MANIFESTO).read_text(encoding="utf-8"))
        antes = {item["caminho"]: item.get("sha256") for item in manifesto.get("itens", [])}
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as erro:
        raise PacoteRecusado(f"o {MANIFESTO} não se lê: {erro}") from erro
    agora = {p.relative_to(base).as_posix(): p for p in base.rglob("*")
             if p.is_file() and not de_sistema(p.relative_to(base).as_posix())}
    linhas = []
    for caminho in sorted(set(antes) | set(agora)):
        if caminho in ARQUIVOS_DA_RAIZ:
            continue
        if caminho not in agora:
            linhas.append(f"saiu do pacote: {caminho}")
        elif caminho not in antes:
            linhas.append(f"novo no pacote: {caminho}")
        elif resumo(agora[caminho]) != antes[caminho]:
            linhas.append(f"mudou no pacote: {caminho}")
    return linhas


def _voltou(base: Path, pasta: str) -> bool:
    return (base / pasta).is_dir() or (pasta == TELAS and (base / "volta" / TELAS).is_dir())


def importar(raiz: Path, pacote: Path, aplicar: bool = False,
             partes: list[tuple[Any, str]] | None = None) -> tuple[list[str], list[str]]:
    with tempfile.TemporaryDirectory(prefix="pacote-de-design-") as temporaria:
        if pacote.is_file():
            base = _abrir_zip(pacote, Path(temporaria))
        elif pacote.is_dir():
            base = _conferir_pasta(pacote)
        else:
            raise PacoteRecusado(f"o pacote não existe: {pacote}")
        no_pacote = _mudados_no_pacote(base)
        if partes is None:
            partes = carregar_partes(not _voltou(base, TELAS))
        presentes = [modulo for modulo, pasta in partes if _voltou(base, pasta)]
        mudancas = [linha for modulo in presentes for linha in _da_parte(modulo, "importar", raiz, base, False)]
        recusas = [linha for linha in mudancas if linha.startswith(RECUSA)]
        if recusas:
            raise PacoteRecusado("nada se escreveu:\n" + "\n".join(recusas))
        if aplicar and mudancas:
            mudancas = [linha for modulo in presentes for linha in _da_parte(modulo, "importar", raiz, base, True)]
        return no_pacote, mudancas


def _principal(argv: list[str] | None = None) -> int:
    leitor = argparse.ArgumentParser(description="O desenho vai ao Figma e volta dele.")
    leitor.add_argument("--raiz", type=Path, default=RAIZ)
    verbos = leitor.add_subparsers(dest="verbo", required=True)
    ida = verbos.add_parser("exportar", help="monta o pacote fora da árvore e o fecha num .zip")
    ida.add_argument("pasta", type=Path)
    ida.add_argument("--sem-telas", action="store_true")
    volta = verbos.add_parser("importar", help="traz o trabalho de volta; sem --aplicar só mostra")
    volta.add_argument("pacote", type=Path)
    volta.add_argument("--aplicar", action="store_true")
    pedido = leitor.parse_args(argv)
    try:
        if pedido.verbo == "exportar":
            arquivo_zip = exportar(pedido.raiz, pedido.pasta, pedido.sem_telas)
            print(f"pacote: {arquivo_zip}")
            return 0
        no_pacote, mudancas = importar(pedido.raiz, pedido.pacote, pedido.aplicar)
    except PacoteRecusado as erro:
        print(f"recusado: {erro}", file=sys.stderr)
        return 2
    for linha in no_pacote:
        print(linha)
    for linha in mudancas:
        print(linha)
    if not mudancas:
        print("nada muda na árvore")
    elif not pedido.aplicar:
        print(f"{len(mudancas)} mudança(s); nada se escreveu: rode com --aplicar para aplicar")
    else:
        print(f"{len(mudancas)} mudança(s) aplicada(s)")
    return 0


if __name__ == "__main__":
    sys.exit(_principal())
