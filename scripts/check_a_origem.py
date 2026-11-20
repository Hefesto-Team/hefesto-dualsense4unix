#!/usr/bin/env python3
"""A catraca da origem: três números que só descem (A-CATRACA-DA-ORIGEM-01).

A origem de um defeito mora no dono do eixo (conexão, modo, máscara, número do
jogador, modelo do controle), e a cura vale para todos. O que esta catraca
impede é o caminho inverso: um caso especial escrito longe do dono, um remendo
de sintoma, um projeto que só cresce.

1. ``casos-especiais-fora-do-dono``: ramo (``if``, expressão condicional,
   ``match``) que decide por um eixo e mora FORA dos donos declarados em
   ``docs/data/donos-de-comportamento.csv`` (linhas de veredito ``EIXO``).
2. ``remendos-de-sintoma``: ``sleep`` com constante, laço de nova tentativa,
   prazo (``timeout=``) por constante e ``except`` que só engole (e o seu gêmeo,
   ``with suppress(Exception)``). O teto é POR
   ARQUIVO: um remendo novo não se esconde atrás de um velho que saiu noutro.
3. o peso em tokens do repositório inteiro, que é de ``scripts/o-peso.py``: este portão o chama
   no fim, e o piso e o orçamento da leva moram em ``docs/data/o-peso.json``.

Medido por AST, nunca por palavra no texto: comentário e string não contam.
O teto mora em ``docs/data/a-catraca-da-origem.json`` e DESCE sozinho (o motor o regrava menor;
nunca maior; ``--conferir`` só mede). Para subir de propósito, ``--forcar-piso``.
"""

from __future__ import annotations

import argparse
import ast
import csv
import importlib.util
import re
import sys
from collections.abc import Iterable
from pathlib import Path
from types import ModuleType

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

from catraca import (
    Catraca,
    CatracaTorta,
    Censo,
    Medida,
    VERDE,
    Veredito,
    executar,
    montar_argumentos,
)

PACOTE = Path("src") / "hefesto_dualsense4unix"
CADERNO = Path("docs/data/a-catraca-da-origem.json")
DONOS = Path("docs/data/donos-de-comportamento.csv")

VEREDITO_DE_EIXO = "EIXO"
CASOS = "casos-especiais-fora-do-dono"
REMENDOS = "remendos-de-sintoma"

_NOMES = {
    "transporte": r"_*(transporte|transport|via)",
    "modo": r"_*(modo|modo_atual|mode)",
    "mascara": r"_*(mascara|mascara_no_jogo|mask)",
    "jogador": r"_*(jogador|player|player_index|slot|numero_do_jogador)",
    "modelo": r"_*(vid|pid|vendor_id|product_id|modelo)",
}
_VOCABULARIO: dict[str, frozenset[str | int]] = {
    "transporte": frozenset({"usb", "bt", "bluetooth", "cabo", "radio", "rádio"}),
    "modo": frozenset({"xbox", "xbox360", "nativo", "nativa", "native", "steam",
                       "steam_input", "desligado", "controlar_pc", "passthrough"}),
    "mascara": frozenset({"dualsense", "xbox360", "xbox 360", "xbox_360",
                          "nintendo", "nintendo_pro", "steam_input"}),
    "jogador": frozenset({0, 1, 2, 3, 4}),
    "modelo": frozenset({0x054C, 0x0CE6, 0x0DF2, 0x045E, 0x028E, 0x057E}),
}
_SEM_NOME = {
    "transporte": frozenset({"usb", "bt", "bluetooth"}),
    "modelo": frozenset({0x054C, 0x0CE6, 0x0DF2, 0x045E, 0x028E, 0x057E}),
}
_NOME_RX = {eixo: re.compile(rx + "$", re.I) for eixo, rx in _NOMES.items()}


def _nome_do_lado(no: ast.AST) -> str | None:
    """O nome que o código dá ao valor: variável, atributo, ``["x"]`` ou ``.get("x")``."""
    if isinstance(no, ast.Name):
        return no.id
    if isinstance(no, ast.Attribute):
        return no.attr
    if isinstance(no, ast.Subscript) and isinstance(no.slice, ast.Constant):
        return str(no.slice.value)
    if (isinstance(no, ast.Call) and isinstance(no.func, ast.Attribute)
            and no.func.attr == "get" and no.args
            and isinstance(no.args[0], ast.Constant)):
        return str(no.args[0].value)
    return None


def _constantes_do_modulo(arvore: ast.AST) -> dict[str, str | int]:
    """``NOME = "literal"`` no topo do módulo: a constante não deixa de ser constante com nome."""
    nomeadas: dict[str, str | int] = {}
    for inst in getattr(arvore, "body", []):
        alvo = valor = None
        if isinstance(inst, ast.Assign) and len(inst.targets) == 1:
            alvo, valor = inst.targets[0], inst.value
        elif isinstance(inst, ast.AnnAssign):
            alvo, valor = inst.target, inst.value
        if isinstance(alvo, ast.Name) and isinstance(valor, ast.Constant) \
                and isinstance(valor.value, (str, int)) and not isinstance(valor.value, bool):
            nomeadas[alvo.id] = valor.value
    return nomeadas


def _constantes(no: ast.AST, nomeadas: dict[str, str | int] | None = None) -> list[str | int] | None:
    """As constantes de um lado da comparação, ou ``None`` se há algo que não é constante."""
    if isinstance(no, ast.Name) and nomeadas and no.id in nomeadas:
        no = ast.Constant(nomeadas[no.id])
    if isinstance(no, ast.Constant) and isinstance(no.value, (str, int)) \
            and not isinstance(no.value, bool):
        valor = no.value
        return [valor.lower() if isinstance(valor, str) else valor]
    if isinstance(no, (ast.Tuple, ast.List, ast.Set)) and no.elts:
        todas: list[str | int] = []
        for elt in no.elts:
            sub = _constantes(elt, nomeadas)
            if sub is None:
                return None
            todas.extend(sub)
        return todas
    return None


def _eixos_da_comparacao(comp: ast.Compare,
                         nomeadas: dict[str, str | int] | None = None) -> set[str]:
    if not all(isinstance(op, (ast.Eq, ast.NotEq, ast.In, ast.NotIn)) for op in comp.ops):
        return set()
    lados = [comp.left, *comp.comparators]
    achados: set[str] = set()
    for i, lado in enumerate(lados):
        nome = _nome_do_lado(lado)
        outros = [_constantes(x, nomeadas) for j, x in enumerate(lados) if j != i]
        if any(c is None for c in outros):
            continue
        consts = [v for c in outros if c for v in c]
        for eixo in _NOMES:
            vocabulario = _VOCABULARIO[eixo]
            pelo_nome = nome is not None and _NOME_RX[eixo].match(nome) is not None \
                and any(v in vocabulario for v in consts)
            if pelo_nome or any(v in _SEM_NOME.get(eixo, frozenset()) for v in consts):
                achados.add(eixo)
    return achados


def _testes_de_ramo(arvore: ast.AST) -> Iterable[ast.expr]:
    for no in ast.walk(arvore):
        if isinstance(no, (ast.If, ast.IfExp, ast.While)):
            yield no.test
        elif isinstance(no, ast.comprehension):
            yield from no.ifs
        elif isinstance(no, ast.Match):
            yield no.subject


def ramos_de_eixo(fonte: str) -> list[tuple[int, str]]:
    """Cada ramo que decide por um eixo: ``(linha, eixo)``."""
    try:
        arvore = ast.parse(fonte)
    except SyntaxError:
        return []
    achados: list[tuple[int, str]] = []
    vistos: set[tuple[int, str]] = set()
    nomeadas = _constantes_do_modulo(arvore)
    for teste in _testes_de_ramo(arvore):
        for no in ast.walk(teste):
            if isinstance(no, ast.Compare):
                for eixo in _eixos_da_comparacao(no, nomeadas):
                    chave = (no.lineno, eixo)
                    if chave not in vistos:
                        vistos.add(chave)
                        achados.append(chave)
    return sorted(achados)


_PRAZOS = frozenset({"timeout", "prazo", "deadline", "timeout_s", "timeout_sec"})


def _e_sleep(no: ast.Call) -> bool:
    f = no.func
    nome = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
    return nome == "sleep"


def _e_constante_numerica(no: ast.AST) -> bool:
    if isinstance(no, ast.UnaryOp):
        no = no.operand
    return isinstance(no, ast.Constant) and isinstance(no.value, (int, float)) \
        and not isinstance(no.value, bool)


def _so_engole(corpo: list[ast.stmt]) -> bool:
    """O corpo do ``except`` não faz nada: ``pass``, ``continue``, ``return`` ou ``return None``."""
    for inst in corpo:
        if isinstance(inst, (ast.Pass, ast.Continue)):
            continue
        if isinstance(inst, ast.Expr) and isinstance(inst.value, ast.Constant):
            continue
        if isinstance(inst, ast.Return) and (
                inst.value is None
                or (isinstance(inst.value, ast.Constant) and inst.value.value is None)):
            continue
        return False
    return True


_ENGOLE_TUDO = frozenset({"Exception", "BaseException"})


def _suppress_que_so_engole(item: ast.withitem) -> bool:
    """``suppress(Exception)``: o ``except Exception: pass`` escrito como ``with``.

    Vale ``contextlib.suppress`` e o ``suppress`` importado. Uma exceção nomeada
    (``suppress(OSError)``) não conta, embora o ``except OSError: pass`` conte:
    trocar um pelo outro ainda baixa a conta.
    """
    chamada = item.context_expr
    if not isinstance(chamada, ast.Call):
        return False
    f = chamada.func
    if (f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")) != "suppress":
        return False
    return any((a.attr if isinstance(a, ast.Attribute) else getattr(a, "id", "")) in _ENGOLE_TUDO
               for a in chamada.args)


def remendos(fonte: str) -> list[tuple[int, str]]:
    """Cada remendo: ``(linha, categoria)``, por AST."""
    try:
        arvore = ast.parse(fonte)
    except SyntaxError:
        return []
    achados: list[tuple[int, str]] = []
    for no in ast.walk(arvore):
        if isinstance(no, ast.Call):
            if _e_sleep(no) and no.args and _e_constante_numerica(no.args[0]):
                achados.append((no.lineno, "sleep-com-constante"))
            for kw in no.keywords:
                if kw.arg in _PRAZOS and _e_constante_numerica(kw.value):
                    achados.append((no.lineno, "prazo-por-constante"))
        elif isinstance(no, ast.ExceptHandler) and _so_engole(no.body):
            achados.append((no.lineno, "except-que-so-engole"))
        elif isinstance(no, (ast.With, ast.AsyncWith)):
            achados.extend((item.context_expr.lineno, "except-que-so-engole")
                           for item in no.items if _suppress_que_so_engole(item))
        elif isinstance(no, (ast.For, ast.While)):
            corpo = ast.Module(body=no.body, type_ignores=[])
            tem_try = any(isinstance(x, ast.Try) for x in ast.walk(corpo))
            tem_sleep = any(isinstance(x, ast.Call) and _e_sleep(x) for x in ast.walk(corpo))
            if tem_try and tem_sleep:
                achados.append((no.lineno, "laco-de-nova-tentativa"))
    return sorted(achados)


def donos_dos_eixos(raiz: Path) -> dict[str, set[str]]:
    """``eixo -> arquivos dono`` (relativos ao pacote), das linhas ``EIXO`` do CSV."""
    caminho = raiz / DONOS
    if not caminho.exists():
        raise CatracaTorta(f"{DONOS} não existe: sem dono declarado, todo ramo seria 'fora'.")
    donos: dict[str, set[str]] = {}
    with caminho.open(encoding="utf-8", newline="") as fh:
        for linha in csv.DictReader(fh):
            if linha["veredito"] != VEREDITO_DE_EIXO:
                continue
            eixo = linha["comportamento"].split(".", 1)[-1].split("/", 1)[0]
            arquivo = linha["dono"].rpartition(":")[0]
            donos.setdefault(eixo, set()).add(arquivo)
    faltam = sorted(set(_NOMES) - set(donos))
    if faltam:
        raise CatracaTorta(
            f"eixo sem dono em {DONOS}: {', '.join(faltam)}. Sem dono declarado, "
            "o eixo inteiro contaria como 'fora' e o teto nasceria sem sentido.")
    return donos


def _arquivos_do_pacote(raiz: Path) -> list[Path]:
    base = raiz / PACOTE
    return sorted(
        p for p in base.rglob("*.py")
        if not {"paginas", "__pycache__"} & set(p.relative_to(base).parts))  # (noqa-acento)


def censo_dos_casos(raiz: Path) -> Censo:
    donos = donos_dos_eixos(raiz)
    base = raiz / PACOTE
    arquivos = _arquivos_do_pacote(raiz)
    por_item: dict[str, int] = {}
    for p in arquivos:
        rel = p.relative_to(base).as_posix()
        for _linha, eixo in ramos_de_eixo(p.read_text(encoding="utf-8")):
            if rel in donos[eixo]:
                continue
            por_item[f"{rel}::{eixo}"] = por_item.get(f"{rel}::{eixo}", 0) + 1
    return Censo(
        numero=sum(por_item.values()), universo=len(arquivos), por_item=por_item,
        nota="ramos por eixo, fora dos arquivos dono de cada eixo")


def _contagem_por_arquivo(raiz: Path) -> tuple[dict[str, int], int]:
    base = raiz / PACOTE
    arquivos = _arquivos_do_pacote(raiz)
    por_item: dict[str, int] = {}
    for p in arquivos:
        quantos = len(remendos(p.read_text(encoding="utf-8")))
        if quantos:
            por_item[p.relative_to(base).as_posix()] = quantos
    return por_item, len(arquivos)


def censo_dos_remendos(raiz: Path) -> Censo:
    """O total de remendos; a contagem por arquivo vai em ``por_item`` e é o teto de cada um."""
    hoje, universo = _contagem_por_arquivo(raiz)
    return Censo(numero=sum(hoje.values()), universo=universo, por_item=hoje,
                 nota="remendos de sintoma por arquivo")


class CatracaDaOrigem(Catraca):
    """O motor, com uma regra a mais: o teto dos remendos é POR ARQUIVO."""

    def desceu(self, v: Veredito) -> bool:
        return super().desceu(v) or (
            v.estado == VERDE and v.numero is not None and v.piso.numero is not None
            and v.medida.nome == REMENDOS and v.censo.por_item != v.piso.por_item)

    def _comparar_uma(self, medida: Medida) -> Veredito:
        v = super()._comparar_uma(medida)
        if medida.nome != REMENDOS or v.estado != VERDE:
            return v
        subiram = tuple(
            f"{arq}: {v.piso.por_item.get(arq, 0)} -> {n}"
            for arq, n in sorted(v.censo.por_item.items())
            if n > v.piso.por_item.get(arq, 0))
        if not subiram:
            return v
        return Veredito(
            medida, "VERMELHO", v.numero, v.piso, v.censo,
            queixas=(f"«{medida.nome}»: o total não subiu, mas há remendo NOVO em "
                     "arquivo que não tinha esse teto — um remendo novo não se esconde "
                     "atrás de um velho que saiu noutro lugar.",),
            entrou=subiram)


MEDIDAS = (
    Medida(CASOS, "ramos que decidem por eixo, escritos fora do dono do eixo",
           censo_dos_casos, "ramos"),
    Medida(REMENDOS, "remendos de sintoma acima do teto de cada arquivo",
           censo_dos_remendos, "remendos"),
)

def _o_peso() -> ModuleType:
    spec = importlib.util.spec_from_file_location("_o_peso", Path(__file__).with_name("o-peso.py"))
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["_o_peso"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


def main(argv: list[str] | None = None) -> int:
    p = montar_argumentos((__doc__ or "").split("\n", 1)[0])
    p.add_argument("--conferir", action="store_true", help="só mede: nenhum piso é regravado")
    p.add_argument("--base", default=None, help=argparse.SUPPRESS)
    a = p.parse_args(argv)
    raiz = Path(a.raiz) if a.raiz else RAIZ
    catraca = CatracaDaOrigem(raiz / CADERNO, MEDIDAS, raiz)
    catraca.DESCE_SOZINHA = not a.conferir
    if a.aceitar is not None or a.forcar_piso or a.json:
        return executar(catraca, a, "A catraca da origem")
    try:
        vereditos = catraca.comparar()
        peso = _o_peso()
        catraca_do_peso = peso.CatracaDoPeso(raiz / peso.CADERNO, peso.MEDIDAS, raiz)
        catraca_do_peso.DESCE_SOZINHA = not a.conferir
    except CatracaTorta as erro:
        print(f"RECUSADO: {erro}", file=sys.stderr)
        return 2
    rc = 0
    for v in vereditos:
        agora = "—" if v.numero is None else v.numero
        piso = "(sem piso)" if not v.piso.existe else v.piso.numero
        print(f"  [{v.estado:<10}] {v.medida.nome:<30} hoje={agora} piso={piso}")
        if not v.passa:
            rc = 1
            for q in v.queixas:
                print(f"      {q}")
            for linha in v.entrou[:30]:
                print(f"      {linha}")
    if rc == 0 and catraca.DESCE_SOZINHA:
        for nome in catraca.desce_sozinha(vereditos):
            print(f"  o teto de «{nome}» desceu e foi regravado")
    try:
        rc_do_peso = peso.conferir(catraca_do_peso)
    except CatracaTorta as erro:
        print(f"RECUSADO: {erro}", file=sys.stderr)
        return 2
    if rc:
        print("\nA catraca da origem REPROVOU: a cura mora no dono do eixo, não ao lado dele.")
    return rc or rc_do_peso


if __name__ == "__main__":
    raise SystemExit(main())
