#!/usr/bin/env python3
"""O peso do repositório em tokens: só sobe por orçamento decidido, e desce sozinho.

A medida é o texto versionado inteiro (código, testes, documento, mockup, texto de ``assets/``,
raiz), em tokens (bytes ÷ 4), por área. O piso e o orçamento da leva moram em
``docs/data/o-peso.json`` e o motor é o de ``scripts/catraca.py``: acima do piso, passa o que cabe
no orçamento da leva (mais a folga); acima disso reprova e nomeia a área que subiu. O piso só sobe
por ``--forcar-piso peso «razão»``, com o id de uma decisão ``D-AAAA-…-ORCAMENTO`` do registro na
razão. O orçamento é por leva porque a abertura de cada uma sobe o piso ao número do dia por esse
gesto (``«abertura da leva NOME, D-…-ORCAMENTO»``); sem ele, o orçamento de uma leva vale por todas
as seguintes. ``--tag NOME`` grava o peso por área daquela versão na série do caderno.
"""

from __future__ import annotations

import csv
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

from catraca import (
    VERDE,
    VERMELHO,
    Catraca,
    CatracaTorta,
    Censo,
    Medida,
    Veredito,
    executar,
    montar_argumentos,
    relatar,
)

CADERNO = Path("docs/data/o-peso.json")
DECISOES = Path("docs/data/decisoes-de-produto.csv")
GERADOS = frozenset({
    CADERNO,
    Path("docs/data/a-catraca-da-origem.json"),
    Path("docs/data/tempos-da-suite.csv"),
    Path("docs/data/tempos-da-casa.json"),
})
NOME = "peso"
TITULO = "O peso do repositório (tokens)"
AREAS = ("src", "tests", "scripts", "docs", "mockup", "assets")
RAIZ_DO_REPOSITORIO = "raiz"
OUTRAS = "outros"
BYTES_POR_TOKEN = 4
SONDA = 8192
BINARIOS = frozenset({
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".ico", ".icns",
    ".woff", ".woff2", ".ttf", ".otf", ".mo", ".pdf", ".zip", ".gz", ".xz", ".bz2", ".whl",
    ".so", ".pyc", ".mp3", ".ogg", ".wav", ".flac", ".mp4", ".webm", ".AppImage",
})
_ID_DE_ORCAMENTO = re.compile(r"D-\d{4}-[A-Z0-9-]*ORCAMENTO[A-Z0-9-]*")


def _versionados(raiz: Path) -> list[Path]:
    if (raiz / ".git").exists():
        saida = subprocess.run(
            ["git", "ls-files", "-z"], cwd=raiz, capture_output=True, check=False)
        if saida.returncode == 0:
            return [raiz / p for p in saida.stdout.decode().split("\0") if p]
    return sorted(p for p in raiz.rglob("*") if p.is_file() and ".git" not in p.relative_to(raiz).parts)


def _area(rel: Path) -> str:
    if len(rel.parts) == 1:
        return RAIZ_DO_REPOSITORIO
    return rel.parts[0] if rel.parts[0] in AREAS else OUTRAS


def _bytes_de_texto(p: Path) -> int | None:
    if p.suffix.lower() in BINARIOS or not p.is_file() or p.is_symlink():
        return None
    try:
        with p.open("rb") as fh:
            if b"\0" in fh.read(SONDA):
                return None
        return p.stat().st_size
    except OSError:
        return None


def censo_do_peso(raiz: Path) -> Censo:
    """Os tokens do texto versionado; ``por_item`` é o de cada área."""
    por_area: dict[str, int] = {}
    arquivos = 0
    for p in _versionados(raiz):
        rel = p.relative_to(raiz)
        if rel in GERADOS:
            continue
        tamanho = _bytes_de_texto(p)
        if tamanho is None:
            continue
        arquivos += 1
        por_area[_area(rel)] = por_area.get(_area(rel), 0) + tamanho
    return Censo(
        numero=sum(por_area.values()) // BYTES_POR_TOKEN,
        universo=arquivos,
        por_item={a: b // BYTES_POR_TOKEN for a, b in sorted(por_area.items())},
        nota=f"tokens (bytes ÷ {BYTES_POR_TOKEN}) do texto versionado, por área",
    )


MEDIDAS = (Medida(NOME, "tokens do texto versionado, por área", censo_do_peso, "tokens"),)


def ids_de_decisao(raiz: Path) -> set[str]:
    caminho = raiz / DECISOES
    if not caminho.exists():
        return set()
    with caminho.open(encoding="utf-8", newline="") as fh:
        return {linha[0].strip() for linha in csv.reader(fh) if linha}


class CatracaDoPeso(Catraca):
    """O motor, com o orçamento da leva: o piso é o da abertura, e o que cresce cabe nele."""

    def __init__(self, caderno: Path, medidas: tuple[Medida, ...], raiz: Path) -> None:
        super().__init__(caderno, medidas, raiz)
        self.uso: tuple[int, int] | None = None

    def orcamento(self) -> tuple[int, int, str]:
        """``(tokens por leva, folga em porcento, id da decisão)``; sem declaração, zero."""
        bruto = self._ler_caderno().get("orcamento", {})
        tokens, folga = bruto.get("tokens_por_leva", 0), bruto.get("folga_pct", 0)
        for valor in (tokens, folga):
            if isinstance(valor, bool) or not isinstance(valor, int) or valor < 0:
                raise CatracaTorta(f"o orçamento do caderno não é inteiro não negativo: {bruto!r}")
        return tokens, folga, str(bruto.get("id", ""))

    def _comparar_uma(self, medida: Medida) -> Veredito:
        v = super()._comparar_uma(medida)
        if v.estado != VERMELHO or v.numero is None or v.piso.numero is None or v.piso.pendente:
            return v
        tokens, folga, _ = self.orcamento()
        margem = tokens * (100 + folga) // 100
        gasto = v.numero - v.piso.numero
        if gasto > margem:
            return Veredito(
                medida, VERMELHO, v.numero, v.piso, v.censo,
                queixas=(
                    f"«{medida.nome}» passou do orçamento da leva: +{gasto} tokens, e o orçamento "
                    f"(com a folga de {folga}%) é de {margem}. O piso é de {v.piso.data}. "
                    "Tire o que sobra, ou suba o piso com `--forcar-piso peso «razão»` citando a "
                    "decisão do orçamento.",),
                entrou=v.entrou)
        self.uso = (gasto, margem)
        return Veredito(medida, VERDE, v.numero, v.piso, v.censo)

    def forcar_piso(self, nome: str, razao: str) -> str:
        citados = _ID_DE_ORCAMENTO.findall(razao)
        validos = ids_de_decisao(self.raiz)
        if not any(c in validos for c in citados):
            raise CatracaTorta(
                "o piso do peso só sobe com o id de uma decisão `D-AAAA-…-ORCAMENTO` do registro "
                f"({DECISOES}) na razão; a razão dada não cita nenhuma que exista.")
        return super().forcar_piso(nome, razao)

    def gravar_serie(self, tag: str) -> str:
        """Grava o peso por área da versão ``tag``. A série só cresce: a mesma tag não se regrava."""
        caderno = self._ler_caderno()
        serie = caderno.setdefault("serie", {})
        if tag in serie:
            raise CatracaTorta(f"a versão {tag} já está na série ({serie[tag]['tokens']} tokens)")
        censo = self.medir(NOME)
        assert censo.numero is not None
        serie[tag] = {"data": date.today().isoformat(), "tokens": censo.numero,
                      "por_item": dict(censo.por_item)}
        self._gravar(caderno)
        return f"{tag}: {censo.numero} tokens"


def conferir(catraca: CatracaDoPeso) -> int:
    """A corrida do portão: o relato, o uso do orçamento e a descida do piso."""
    catraca.uso = None
    vereditos = catraca.comparar()
    rc = relatar(vereditos, TITULO)
    if rc != 0:
        return rc
    if catraca.uso is not None:
        gasto, margem = catraca.uso
        _, _, decisao = catraca.orcamento()
        print(f"  orçamento da leva: +{gasto} de {margem} tokens ({decisao or 'sem decisão gravada'})")
    if catraca.DESCE_SOZINHA:
        for nome in catraca.desce_sozinha(vereditos):
            print(f"  o piso de «{nome}» desceu e foi regravado")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = montar_argumentos((__doc__ or "").split("\n", 1)[0])
    p.add_argument("--tag", metavar="NOME", help="grava o peso por área desta versão na série do caderno")
    p.add_argument("--conferir", action="store_true", help="só mede: nenhum piso é regravado")
    a = p.parse_args(argv)
    raiz = Path(a.raiz).resolve() if a.raiz else RAIZ
    catraca = CatracaDoPeso(raiz / CADERNO, MEDIDAS, raiz)
    catraca.DESCE_SOZINHA = not a.conferir
    try:
        if a.tag:
            print(catraca.gravar_serie(a.tag))
            return 0
        if a.aceitar is not None or a.forcar_piso or a.json:
            return executar(catraca, a, TITULO)
        return conferir(catraca)
    except CatracaTorta as erro:
        print(f"RECUSADO: {erro}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
