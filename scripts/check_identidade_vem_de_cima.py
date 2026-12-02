#!/usr/bin/env python3
"""check_identidade_vem_de_cima.py — a identidade do controle vem da FITA, nunca do mockup.

A LEI (03/09/2026)
------------------
Se o topo mostra o controle White como Player 1, cada aba usa os controles lá
de cima e não mistura com a informação dos mockups. Cada feature se refere ao
controle conectado, e o mapa é a variável de identificação.

A fita do topo lê do aparelho. Toda aba abaixo da fita tem de usar AQUELE controle.
Um nome de cor ou um `--plastico` escrito à mão dentro da página é o mockup
mandando na tela do produto — e o resultado é o que o usuário viu em 03/09: a fita
dizendo `P1 · White · USB` com o card logo abaixo dizendo `Cosmic Red`.

POR QUE ESTA RÉGUA EXISTE ALÉM DA QUE JÁ HAVIA
-----------------------------------------------
A `interface/regua_do_mockup.py` mede muito bem — mas só enumera elementos
que JÁ TÊM endereço: `ATRIBUTOS_DE_CAMPO = ("data-campo", "data-papel",
"data-hef")`. Um valor congelado sem endereço nenhum **não é um campo para
a régua**, e por isso não aparece nem como `MOCKUP` nem como `INDECIDÍVEL` — ele
simplesmente não é contado.

Medido em 03/09/2026: a régua velha dizia `283 PRODUTO · 53 MOCKUP · 0
INDECIDÍVEL` enquanto havia **129 nomes de cor e 48 `--plastico` congelados**
fora do seu alcance. As duas réguas não se sobrepõem: uma mede o que tem
endereço, esta acha o que não tem.

É a regra desta casa, e já foi paga três vezes: **duas réguas independentes
é o que revela.** Uma régua que só olha onde já se olhou não descobre nada.

O QUE A RÉGUA REPROVA
---------------------
Numa página PUBLICADA (`interface/paginas/NN-*.html`), qualquer um destes:

1. `--plastico:#hex` escrito à mão num elemento sem endereço que permita ao
   produto reescrevê-lo;
2. um nome de colorway do `docs/data/cores-do-dualsense.csv` no texto que a
   TELA mostra, num elemento sem endereço.

Comentário não conta — `<!-- ... -->` e `/* ... */` são prosa, e contá-los
inflaria o número. Número inflado é a coisa que esta casa mais derruba.

O que a régua NÃO reprova, de propósito: `P1`, `P2`, `P3`, `P4`. O número do
jogador é ESTRUTURA — é a posição na mesa, não a identidade do aparelho. A decisão
de produto é explícita: o P1 ou o P2 reflete o player do jogador.

AS ISENÇÕES
-----------
Um valor congelado legítimo (a legenda de uma ajuda, um exemplo dentro de um
texto explicativo) se declara em `ISENCOES`, com a razão. Isenção sem razão não
é isenção — é ponto cego com nome bonito.

    scripts/check_identidade_vem_de_cima.py            # reprova, listando
    scripts/check_identidade_vem_de_cima.py --censo    # só o retrato, rc=0
"""

from __future__ import annotations

import argparse
import ast
import csv
import pathlib
import re
import sys
from html.parser import HTMLParser

RAIZ = pathlib.Path(__file__).resolve().parents[1]
PAGINAS = RAIZ / "src/hefesto_dualsense4unix/interface/paginas"
CORES_CSV = RAIZ / "docs/data/cores-do-dualsense.csv"

ENDERECOS = ("data-campo", "data-papel", "data-hef")

COMENTARIO = re.compile(r"<!--.*?-->|/\*.*?\*/", re.S)
PLASTICO = re.compile(r"--plastico\s*:\s*(#[0-9a-fA-F]{3,8}|var\([^)]*\))")

ISENCOES: dict[tuple[str, str], str] = {}

INTERFACE = RAIZ / "src/hefesto_dualsense4unix/interface"
DONO_DA_MESA = "monta.py"

ISENCOES_DOS_GERADORES: dict[tuple[str, str], str] = {
    ("aba02.py", "»</b>: o do cabeçalho liga, o de baixo escolhe"): "nota de novidades da 02: exemplo dentro de texto explicativo",
    ("aba07.py", ". É o que vai num `data-colorway` ou numa classe"): "mensagem de erro do gerador: explica a regra, não desenha controle",
    ("aba10.py", "<div class=\"nota\">"): "nota de novidades da 10: exemplo dentro de texto explicativo",
    ("a08_conexoes.py", "Cosmic Red"): "valor do gesto de teste «externo-cor»: a cor que o gesto declara, não um controle do desenho",
    ("a10_perfis.py", "Cosmic Red"): "as cores de plástico que um lugar vazio pode ganhar, do produto, não o exemplo do desenho",
    ("a10_perfis.py", "Starlight Blue"): "idem: a lista de cores do lugar vazio",
    ("a10_perfis.py", "Galactic Purple"): "idem: a lista de cores do lugar vazio",
    ("a10_perfis.py", "White"): "idem: a lista de cores do lugar vazio",
}


def nomes_de_colorway() -> list[str]:
    """Os nomes de cor, lidos do CSV que é dono deles."""
    linhas = [
        linha
        for linha in CORES_CSV.read_text(encoding="utf-8").splitlines()
        if linha.strip() and not linha.lstrip().startswith("#")
    ]
    nomes = {
        (linha.get("nome") or "").strip()
        for linha in csv.DictReader(linhas)
    }
    return sorted((n for n in nomes if len(n) >= 4), key=len, reverse=True)


class _Varredor(HTMLParser):
    """Percorre a página guardando a PILHA de ancestrais de cada posição."""

    def __init__(self, nomes: list[str]) -> None:
        super().__init__(convert_charrefs=True)
        self.nomes = nomes
        self.pilha: list[bool] = []
        self.achados: list[tuple[int, str, str]] = []

    VAZIAS = frozenset(
        ["area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"]
    )

    def _coberto(self) -> bool:
        return any(self.pilha)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        dicio = {k: (v or "") for k, v in attrs}
        tem = any(a in dicio for a in ENDERECOS)
        linha = self.getpos()[0]

        estilo = dicio.get("style", "")
        if not tem:
            for m in PLASTICO.finditer(estilo):
                self._registrar(linha, "--plastico cravado", m.group(0))

        for atributo in ("title", "aria-label"):
            if atributo in dicio and not (tem or self._coberto()):
                self._nomes_em(linha, dicio[atributo], f"no {atributo}")

        if tag not in self.VAZIAS:
            self.pilha.append(tem)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in self.VAZIAS and self.pilha:
            self.pilha.pop()

    def handle_endtag(self, tag: str) -> None:
        if tag not in self.VAZIAS and self.pilha:
            self.pilha.pop()

    def handle_data(self, data: str) -> None:
        if self._coberto():
            return
        self._nomes_em(self.getpos()[0], data, "no texto")

    def _nomes_em(self, linha: int, texto: str, onde: str) -> None:
        for nome in self.nomes:
            if nome in texto:
                self._registrar(linha, f"nome de cor congelado {onde} ({nome})", nome)
                return

    def _registrar(self, linha: int, o_que: str, trecho: str) -> None:
        self.achados.append((linha, o_que, " ".join(trecho.split())[:90]))


def congelados_de(caminho: pathlib.Path, nomes: list[str]) -> list[tuple[int, str, str]]:
    """Os valores de identidade congelados nesta página."""
    bruto = caminho.read_text(encoding="utf-8", errors="replace")
    limpo = COMENTARIO.sub(
        lambda m: "".join(c if c == "\n" else " " for c in m.group(0)), bruto
    )
    varredor = _Varredor(nomes)
    varredor.feed(limpo)
    achados = [
        (linha, o_que, trecho)
        for linha, o_que, trecho in varredor.achados
        if (caminho.name, trecho) not in ISENCOES
    ]
    return sorted(set(achados))


def _docstrings(arvore: ast.AST) -> set[int]:
    achadas: set[int] = set()
    for no in ast.walk(arvore):
        if isinstance(no, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            primeiro = no.body[0] if no.body else None
            if isinstance(primeiro, ast.Expr) and isinstance(primeiro.value, ast.Constant):
                achadas.add(id(primeiro.value))
    return achadas


def congelados_no_gerador(caminho: pathlib.Path, nomes: list[str]) -> list[tuple[int, str, str]]:
    """Os nomes de colorway digitados como texto num gerador (`monta.MESA` é o dono), fora das isenções."""
    arvore = ast.parse(caminho.read_text(encoding="utf-8"))
    docs = _docstrings(arvore)
    achados: list[tuple[int, str, str]] = []
    for no in ast.walk(arvore):
        if not (isinstance(no, ast.Constant) and isinstance(no.value, str)) or id(no) in docs:
            continue
        nome = next((n for n in nomes if n in no.value), None)
        if nome is None:
            continue
        isento = any(
            arquivo == caminho.name and (no.value == trecho or no.value.startswith(trecho))
            for arquivo, trecho in ISENCOES_DOS_GERADORES)
        if not isento:
            achados.append((no.lineno, f"nome de cor digitado no gerador ({nome})",
                            " ".join(no.value.split())[:90]))
    return sorted(set(achados))


def geradores() -> list[pathlib.Path]:
    return [p for p in sorted(INTERFACE.glob("*.py")) + sorted((INTERFACE / "pacotes").glob("*.py"))
            if p.name != DONO_DA_MESA]


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--censo", action="store_true",
                   help="só o retrato de hoje, sem reprovar")
    p.add_argument("--ensaio", action="store_true",
                   help="mede `mockup/` em vez das páginas publicadas")
    p.add_argument("--aba", default="", help="só esta aba (ex.: 04)")
    p.add_argument("--sem-geradores", action="store_true",
                   help="não olha os geradores (`interface/*.py`), só as páginas")
    args = p.parse_args()

    alvo = (RAIZ / "mockup") if args.ensaio else PAGINAS
    if not alvo.is_dir():
        print(f"não achei as páginas em {alvo}", file=sys.stderr)
        return 2

    nomes = nomes_de_colorway()
    total = 0
    print(f"{'desenho' if args.ensaio else 'publicado':<26} {'congelados':>11}")
    print("-" * 40)
    detalhe: list[str] = []
    padrao = f"{args.aba}-*.html" if args.aba else "[0-9][0-9]-*.html"
    for caminho in sorted(alvo.glob(padrao)):
        achados = congelados_de(caminho, nomes)
        total += len(achados)
        if achados:
            print(f"{caminho.name:<26} {len(achados):>11}")
            for linha, o_que, trecho in achados[:6]:
                detalhe.append(f"  {caminho.name}:{linha}  {o_que}  ->  {trecho}")
            if len(achados) > 6:
                detalhe.append(f"  {caminho.name}: … e mais {len(achados) - 6}")
    if not args.sem_geradores and not args.aba:
        for caminho in geradores():
            achados = congelados_no_gerador(caminho, nomes)
            total += len(achados)
            if achados:
                print(f"{caminho.name:<26} {len(achados):>11}")
                for linha, o_que, trecho in achados[:6]:
                    detalhe.append(f"  {caminho.name}:{linha}  {o_que}  ->  {trecho}")
    print("-" * 40)
    print(f"{'TOTAL':<26} {total:>11}")

    if detalhe:
        print()
        print("\n".join(detalhe))

    if args.censo:
        return 0
    if total:
        print()
        print("A identidade do controle vem da FITA DO TOPO, que lê do aparelho —")
        print("nunca do mockup. Cada valor acima é o desenho mandando na tela do")
        print("produto: a fita diz `P1 · White · USB` e a aba abaixo diz outra coisa.")
        print()
        print("O conserto é dar ENDEREÇO ao elemento (`data-campo` + `data-hef-alvo`)")
        print("e o pacote da aba passar a escrevê-lo com o que leu do daemon.")
        print("Se o valor NÃO for identidade de aparelho, declare em `ISENCOES`")
        print("com a razão — isenção sem razão é ponto cego com nome bonito.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
