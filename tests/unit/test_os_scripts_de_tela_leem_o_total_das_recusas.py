"""Os scripts de tela leem o `.total` das listas de relato, nunca o `len` que para no teto.

A `ListaComTeto` (`interface/janela.py`) guarda só as últimas 500 entradas e conta todas em
`.total`: depois de 500 recusas, `len(ponte.recusas)` relata 500 para sempre. A régua varre
`scripts/tela/` e `src/` atrás de `len(` sobre um atributo que o produto declara como
`ListaComTeto` (descoberto na própria árvore, sem lista escrita à mão) e reprova.

MORDIDA: volte `scripts/tela/conexoes_vivas.py` para `len(self.ponte.recusas)`.
"""

from __future__ import annotations

import ast
import pathlib

RAIZ = pathlib.Path(__file__).resolve().parents[2]
PASTAS = ("scripts/tela", "src")
CONHECIDAS = {"recusas", "gestos", "aplicados", "recusados", "pinturas"}


def _arquivos() -> list[pathlib.Path]:
    achados: list[pathlib.Path] = []
    for pasta in PASTAS:
        achados += sorted((RAIZ / pasta).rglob("*.py"))
    return achados


def _atributo_do_self(alvo: ast.AST) -> str | None:
    dono = getattr(alvo, "value", None)
    if isinstance(alvo, ast.Attribute) and isinstance(dono, ast.Name) and dono.id == "self":
        return alvo.attr
    return None


def _alvo(no: ast.AST) -> str | None:
    if isinstance(no, ast.AnnAssign):
        return _atributo_do_self(no.target)
    if isinstance(no, ast.Assign) and len(no.targets) == 1:
        return _atributo_do_self(no.targets[0])
    return None


def _declara_lista_com_teto(no: ast.AST) -> bool:
    valor = getattr(no, "value", None)
    anotacao = getattr(no, "annotation", None)
    textos = [ast.unparse(x) for x in (valor, anotacao) if x is not None]
    return any("ListaComTeto" in t for t in textos)


def nomes_com_teto(fontes: list[pathlib.Path]) -> set[str]:
    nomes: set[str] = set()
    for arq in fontes:
        for no in ast.walk(ast.parse(arq.read_text(encoding="utf-8"))):
            alvo = _alvo(no)
            if alvo and _declara_lista_com_teto(no):
                nomes.add(alvo)
    return nomes


def _declarados_planos(arvore: ast.Module, nomes: set[str]) -> set[str]:
    planos: set[str] = set()
    for no in ast.walk(arvore):
        alvo = _alvo(no)
        if alvo in nomes and not _declara_lista_com_teto(no):
            planos.add(alvo)
    return planos


def _atributo_final(expr: ast.AST) -> str | None:
    while isinstance(expr, ast.Subscript):
        expr = expr.value
    return expr.attr if isinstance(expr, ast.Attribute) else None


def len_sobre_lista_com_teto(codigo: str, nomes: set[str]) -> list[tuple[int, str]]:
    """Cada `len(<x>.<nome>)` em que `<nome>` é lista com teto e o arquivo não a faz plana."""
    arvore = ast.parse(codigo)
    planos = _declarados_planos(arvore, nomes)
    achados: list[tuple[int, str]] = []
    for no in ast.walk(arvore):
        if not isinstance(no, ast.Call) or getattr(no.func, "id", None) != "len":
            continue
        if len(no.args) != 1:
            continue
        nome = _atributo_final(no.args[0])
        if nome in nomes and nome not in planos:
            achados.append((no.lineno, ast.unparse(no)))
    return achados


def test_a_regua_enxerga_as_listas_com_teto_do_produto() -> None:
    """A descoberta acha as cinco listas que a tela relata, para a régua não ficar cega."""
    achadas = nomes_com_teto(_arquivos())
    assert achadas >= CONHECIDAS, f"a régua não vê {sorted(CONHECIDAS - achadas)}"


def test_nenhum_script_nem_modulo_conta_lista_com_teto_por_len() -> None:
    nomes = nomes_com_teto(_arquivos())
    culpados = []
    for arq in _arquivos():
        for linha, texto in len_sobre_lista_com_teto(arq.read_text(encoding="utf-8"), nomes):
            culpados.append(f"{arq.relative_to(RAIZ)}:{linha}: {texto}")
    assert not culpados, "len() para no teto do relato; leia `.total`:\n" + "\n".join(culpados)


def test_a_regua_reprova_o_len_das_recusas_e_passa_com_o_total() -> None:
    nomes = nomes_com_teto(_arquivos())
    assert len_sobre_lista_com_teto("n = len(self.ponte.recusas)", nomes)
    assert len_sobre_lista_com_teto("n = len(piloto.recusados)", nomes)
    assert len_sobre_lista_com_teto("n = len(self.pinturas[p])", nomes)
    assert not len_sobre_lista_com_teto("n = self.ponte.recusas.total", nomes)
    plano = (
        "class J:\n    def __init__(self):\n        self.gestos: list[dict] = []\n"
        "    def f(self):\n        return len(self.gestos)"
    )
    assert not len_sobre_lista_com_teto(plano, nomes), "lista plana do script não é culpada"


def test_o_script_das_conexoes_le_o_total_das_recusas() -> None:
    codigo = (RAIZ / "scripts/tela/conexoes_vivas.py").read_text(encoding="utf-8")
    assert "self.ponte.recusas.total" in codigo
