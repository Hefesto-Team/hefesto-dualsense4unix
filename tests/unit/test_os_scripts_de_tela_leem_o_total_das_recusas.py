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
import types

from tests.conftest import exigir_gi_real

exigir_gi_real("os scripts de tela que leem o total das recusas")

from hefesto_dualsense4unix.interface.janela import ListaComTeto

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


def _dono_direto(expr: ast.AST) -> bool:
    """`self.gestos` ou `janela.gestos`: a lista do próprio arquivo, nunca `self.piloto.gestos`."""
    return isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name)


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
        plana = nome in planos and _dono_direto(no.args[0])
        if nome in nomes and not plana:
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
    do_piloto = plano + "\n    def g(self):\n        return len(self.piloto.gestos)"
    assert len_sobre_lista_com_teto(do_piloto, nomes), "a lista plana não absolve a do piloto"


def _relato_das_conexoes() -> types.FunctionType:
    script = RAIZ / "scripts/tela/conexoes_vivas.py"
    for no in ast.walk(ast.parse(script.read_text(encoding="utf-8"))):
        if isinstance(no, ast.FunctionDef) and no.name == "relato":
            espaco: dict[str, object] = {"TIQUE_MS": 100}
            exec(compile(ast.Module([no], []), str(script), "exec"), espaco)
            return espaco["relato"]  # type: ignore[return-value]
    raise AssertionError("o relato sumiu de scripts/tela/conexoes_vivas.py")


def test_o_relato_das_conexoes_conta_todas_as_recusas_passado_o_teto() -> None:
    """Com 7 recusas numa lista de teto 3, o relato diz 7, não as 3 que a lista guarda."""
    recusas = ListaComTeto(3)
    for i in range(7):
        recusas.append(f"gesto-{i}")
    janela = types.SimpleNamespace(
        voltas=1, gestos=[], custos=[], rss=[], ponte=types.SimpleNamespace(recusas=recusas))
    linhas = _relato_das_conexoes()(janela).splitlines()
    assert "gestos RECUSADOS pela ponte: 7" in linhas, linhas
