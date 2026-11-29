"""A docstring fica no contrato em tests/ e scripts/.

A-DOCSTRING-FICA-NO-CONTRATO-EM-SRC-SCRIPTS-E-TESTES-01, 29/11/2026.

D-1310-A-DOCSTRING-ACIMA-DE-DEZ-LINHAS-SO-DESCE vale para src, tests e scripts: a catraca tem um
piso por pasta, o gancho do texto enxuto reprova a docstring nova acima de 10 linhas em qualquer
uma, e o ``scripts/cortar-docstring.py`` leva a antiga ao contrato sem mudar a AST.

MORDIDAS: tirar tests/ ou scripts/ de ``MEDIDAS`` aprova a docstring de 30 linhas; voltar o
``startswith(PACOTE)`` ao ``examinar`` do ``o-texto-enxuto.py`` deixa passar a de teste.
"""

from __future__ import annotations

import ast
import importlib.util
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

RAIZ = Path(__file__).resolve().parents[2]
SCRIPTS = RAIZ / "scripts"
PACOTE = "src/hefesto_dualsense4unix"
DECISAO = "D-1310-A-DOCSTRING-ACIMA-DE-DEZ-LINHAS-SO-DESCE"
SPRINT = "A-DOCSTRING-FICA-NO-CONTRATO-EM-SRC-SCRIPTS-E-TESTES-01"


def _carregar(arquivo: str) -> ModuleType:
    sys.path.insert(0, str(SCRIPTS))
    nome = "_q29_" + arquivo.replace("-", "_").removesuffix(".py")
    spec = importlib.util.spec_from_file_location(nome, SCRIPTS / arquivo)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


def _docstring(linhas: int, recuo: str = "") -> str:
    corpo = "\n".join(f"{recuo}linha {i}" for i in range(linhas - 2))
    return f'{recuo}"""Resumo.\n{corpo}\n{recuo}"""\n'


def _escreve(raiz: Path, rel: str, texto: str) -> Path:
    destino = raiz / rel
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(texto, encoding="utf-8")
    return destino


@pytest.fixture
def arvore(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    """Uma árvore de mentira com src, tests e scripts curtos e os três pisos gravados."""
    _escreve(tmp_path, f"{PACOTE}/um.py", "x = 1\n")
    _escreve(tmp_path, "tests/unit/test_um.py", "x = 1\n")
    _escreve(tmp_path, "scripts/um.py", "x = 1\n")
    portao = _carregar("check_docstring_longa.py")
    assert portao.main(["--raiz", str(tmp_path), "--aceitar", "--razao", "piso do ensaio"]) == 0
    capsys.readouterr()
    return tmp_path


@pytest.mark.parametrize(("rel", "medida"), [
    ("tests/unit/test_dois.py", "docstring-longa-testes"),
    ("scripts/dois.py", "docstring-longa-scripts"),
])
def test_a_docstring_de_trinta_linhas_reprova_em_tests_e_em_scripts(
    arvore: Path, capsys: pytest.CaptureFixture[str], rel: str, medida: str
) -> None:
    _escreve(arvore, rel, _docstring(30) + "x = 2\n")
    rc = _carregar("check_docstring_longa.py").main(["--raiz", str(arvore)])
    saida = capsys.readouterr().out
    assert rc == 1, saida
    assert medida in saida and Path(rel).name in saida


def test_cada_pasta_tem_o_seu_piso() -> None:
    nomes = [m.nome for m in _carregar("check_docstring_longa.py").MEDIDAS]
    assert nomes == ["docstring-longa", "docstring-longa-testes", "docstring-longa-scripts"]


@pytest.mark.parametrize("rel", ["tests/unit/test_novo.py", "scripts/novo.py", f"{PACOTE}/novo.py"])
def test_o_gancho_aponta_a_docstring_nova_acima_do_limite(tmp_path: Path, rel: str) -> None:
    enxuto = _carregar("o-texto-enxuto.py")
    texto = _docstring(30) + "x = 1\n"
    _, achados = enxuto.examinar(tmp_path, rel, texto, False)
    assert [a for a in achados if a.regua == "docstring"], achados


def _corte(rel: str, fonte: str) -> tuple[str, list[Any], list[Any]]:
    cortar = _carregar("cortar-docstring.py")
    resultado: tuple[str, list[Any], list[Any]] = cortar.reescrever(rel, fonte)
    return resultado


def test_o_modulo_de_teste_fica_com_a_primeira_frase_e_o_id_que_o_corte_levaria() -> None:
    fonte = (
        f'"""A régua morde o texto de teste ({SPRINT}).\n\n'
        f"Medido em 19/11/2026: o teto pesava e a cura saiu junto com {DECISAO}.\n"
        + "\n".join(f"Linha de história {i}." for i in range(20))
        + '\n"""\n\n\ndef test_a() -> None:\n    assert True\n'
    )
    novo, cortes, sobras = _corte("tests/unit/test_x.py", fonte)
    docstring = ast.get_docstring(ast.parse(novo), clean=False) or ""
    assert not sobras and len(cortes) == 1
    assert docstring.splitlines()[0].startswith("A régua morde o texto de teste")
    assert DECISAO in docstring and SPRINT in docstring
    assert len(docstring.splitlines()) <= 10
    assert "Linha de história" not in novo


def test_a_docstring_de_src_fica_com_os_paragrafos_inteiros_que_cabem() -> None:
    primeiro = "O contrato.\nEm duas linhas."
    segundo = "\n".join(f"Mais contrato {i}." for i in range(4))
    terceiro = "\n".join(f"História {i}." for i in range(8))
    fonte = f'"""{primeiro}\n\n{segundo}\n\n{terceiro}\n"""\n\nx = 1\n'
    novo, cortes, _ = _corte(f"{PACOTE}/m.py", fonte)
    docstring = ast.get_docstring(ast.parse(novo), clean=False) or ""
    assert len(cortes) == 1
    assert "Mais contrato 3." in docstring and "História" not in docstring
    assert len(docstring.splitlines()) <= 10


def test_a_docstring_de_funcao_recuada_corta_e_a_linha_de_origem_leva_o_recuo() -> None:
    fonte = (
        "def f() -> int:\n"
        f'    """Faz a conta.\n\n    {DECISAO} manda.\n'
        + "\n".join(f"    História {i}." for i in range(14))
        + '\n    """\n    return 1\n'
    )
    novo, cortes, sobras = _corte(f"{PACOTE}/m.py", fonte)
    assert len(cortes) == 1 and not sobras
    ast.parse(novo)
    assert novo.endswith('    """\n    return 1\n')


def test_o_corte_nao_muda_o_codigo_e_rodar_de_novo_nao_muda_nada() -> None:
    fonte = _docstring(30) + "\n\ndef f() -> int:\n" + _docstring(15, "    ") + "    return 1\n"
    novo, cortes, _ = _corte(f"{PACOTE}/m.py", fonte)
    assert len(cortes) == 2
    enxuto = _carregar("o-texto-enxuto.py")
    assert enxuto.mesmo_codigo(fonte, novo)
    de_novo, outros, _ = _corte(f"{PACOTE}/m.py", novo)
    assert de_novo == novo and not outros


def test_o_arquivo_que_le_o_doc_nao_corta_e_vai_para_a_lista() -> None:
    fonte = _docstring(30) + "\nprint(__doc__)\n"
    novo, cortes, sobras = _corte(f"{PACOTE}/m.py", fonte)
    assert novo == fonte and not cortes
    assert [s.motivo for s in sobras] == ["o arquivo lê __doc__"]


def test_o_arquivo_que_so_le_a_primeira_linha_do_doc_corta() -> None:
    fonte = _docstring(30) + "\nDESCRICAO = (__doc__ or '').splitlines()[0]\n"
    novo, cortes, sobras = _corte("scripts/m.py", fonte)
    assert len(cortes) == 1 and not sobras
    assert novo.splitlines()[0] == fonte.splitlines()[0]


def test_o_arquivo_gerado_nao_corta_e_vai_para_a_lista() -> None:
    corpo = "\n".join(f"Linha {i}." for i in range(20))
    fonte = f'"""fatos.py: GERADO por scripts/gerar.py.\n{corpo}\n"""\n'
    novo, cortes, sobras = _corte(f"{PACOTE}/fatos.py", fonte)
    assert novo == fonte and not cortes
    assert [s.motivo for s in sobras] == ["arquivo gerado"]


def test_a_linha_de_origem_cabe_na_largura_do_ruff_com_o_recuo() -> None:
    ids = ", ".join(f"BUG-ALGO-MUITO-LONGO-{i:02d}-X-01" for i in range(12))
    fonte = (
        "class C:\n    def f(self) -> int:\n"
        f'        """Faz a conta.\n\n        Origem: {ids}.\n'
        + "\n".join(f"        História {i}." for i in range(14))
        + '\n        """\n        return 1\n'
    )
    novo, cortes, _ = _corte(f"{PACOTE}/m.py", fonte)
    assert len(cortes) == 1
    assert max(len(linha) for linha in novo.splitlines()) <= 100
    assert "BUG-ALGO-MUITO-LONGO-11-X-01" in novo


def test_a_docstring_sem_paragrafo_nem_frase_que_caiba_fica_e_vai_para_a_lista() -> None:
    corpo = "\n".join(f"palavra {i} sem fim de frase" for i in range(20))
    fonte = f'"""{corpo}\n"""\n'
    novo, cortes, sobras = _corte(f"{PACOTE}/m.py", fonte)
    assert novo == fonte and not cortes and len(sobras) == 1


def test_a_ast_que_mudaria_nao_grava(monkeypatch: pytest.MonkeyPatch) -> None:
    cortar = _carregar("cortar-docstring.py")

    class _Torto:
        @staticmethod
        def mesmo_codigo(antes: str, depois: str) -> bool:
            return False

    monkeypatch.setattr(cortar, "_o_texto_enxuto", lambda: _Torto)
    fonte = _docstring(30) + "x = 1\n"
    novo, cortes, sobras = cortar.reescrever(f"{PACOTE}/m.py", fonte)
    assert novo == fonte and not cortes
    assert {s.motivo for s in sobras} == {"a AST mudaria"}


def test_o_aplicar_grava_o_corte_e_a_linha_datada_e_o_padrao_so_conta(tmp_path: Path) -> None:
    cortar = _carregar("cortar-docstring.py")
    arquivo = _escreve(tmp_path, "tests/unit/test_y.py", _docstring(30) + "x = 1\n")
    historia = _escreve(tmp_path, "docs/research/o-porque-dos-modulos.md", "# O porquê\n")
    original = arquivo.read_text(encoding="utf-8")
    assert cortar.main(["--raiz", str(tmp_path), "tests"]) == 0
    assert arquivo.read_text(encoding="utf-8") == original
    assert cortar.main(["--raiz", str(tmp_path), "--aplicar", "tests"]) == 0
    assert arquivo.read_text(encoding="utf-8") != original
    linhas = historia.read_text(encoding="utf-8")
    assert "## Cortes de docstring" in linhas and "`tests/unit/test_y.py`" in linhas


def test_o_arquivo_que_o_git_ignora_fica_como_esta(tmp_path: Path) -> None:
    cortar = _carregar("cortar-docstring.py")
    subprocess.run(["git", "-C", str(tmp_path), "init", "-q"], check=True)
    _escreve(tmp_path, ".gitignore", "scripts/solto.py\n")
    solto = _escreve(tmp_path, "scripts/solto.py", _docstring(30) + "x = 1\n")
    guardado = _escreve(tmp_path, "scripts/guardado.py", _docstring(30) + "x = 1\n")
    original = solto.read_text(encoding="utf-8")
    assert cortar.main(["--raiz", str(tmp_path), "--aplicar", "--sem-historia", "scripts"]) == 0
    assert solto.read_text(encoding="utf-8") == original
    assert guardado.read_text(encoding="utf-8") != original


def test_o_corte_da_arvore_real_nao_muda_o_codigo_de_um_punhado_de_arquivos() -> None:
    portao = _carregar("check_docstring_longa.py")
    cortar = _carregar("cortar-docstring.py")
    enxuto = _carregar("o-texto-enxuto.py")
    escolhidos: list[str] = []
    for pasta in (PACOTE, "tests/unit", "scripts"):
        achados = [
            p.relative_to(RAIZ).as_posix()
            for p in sorted((RAIZ / pasta).rglob("*.py"))
            if portao.docstrings_longas(p.read_text(encoding="utf-8"))
        ]
        escolhidos += achados[:8]
    assert len(escolhidos) >= 12
    for rel in escolhidos:
        fonte = (RAIZ / rel).read_text(encoding="utf-8")
        novo, cortes, _ = cortar.reescrever(rel, fonte)
        assert enxuto.mesmo_codigo(fonte, novo), rel
        antes, depois = portao.docstrings_longas(fonte), portao.docstrings_longas(novo)
        assert sum(n for _, n in depois) <= sum(n for _, n in antes)
        assert len(depois) == len(antes) - len(cortes), rel


def test_o_arquivo_que_le_o_primeiro_paragrafo_do_doc_nao_perde_o_paragrafo() -> None:
    paragrafo = "\n".join(f"Frase {i} do uso." for i in range(14))
    fonte = f'"""{paragrafo}\n\nResto.\n"""\n\nDESCRICAO = __doc__.split("\\n\\n")[0]\n'
    novo, cortes, sobras = _corte("scripts/m.py", fonte)
    assert novo == fonte and not cortes
    assert [s.motivo for s in sobras] == ["o arquivo lê o começo de __doc__"]


def test_a_catraca_nao_conta_o_arquivo_que_o_git_ignora(tmp_path: Path) -> None:
    portao = _carregar("check_docstring_longa.py")
    subprocess.run(["git", "-C", str(tmp_path), "init", "-q"], check=True)
    _escreve(tmp_path, ".gitignore", "scripts/solto.py\n")
    _escreve(tmp_path, "scripts/solto.py", _docstring(30) + "x = 1\n")
    _escreve(tmp_path, "scripts/guardado.py", _docstring(12) + "x = 1\n")
    censo = portao.censo_das_docstrings(tmp_path, Path("scripts"))
    assert list(censo.por_item) == ["guardado.py"] and censo.universo == 1


def test_a_docstring_que_um_teste_le_fica_e_vai_para_a_lista(tmp_path: Path) -> None:
    cortar = _carregar("cortar-docstring.py")
    lida_por_nome = "def lida() -> int:\n" + _docstring(15, "    ") + "    return 1\n"
    solta = "\n\ndef solta() -> int:\n" + _docstring(15, "    ") + "    return 1\n"
    modulo = _escreve(tmp_path, "src/pacote/radio.py", _docstring(30) + lida_por_nome + solta)
    _escreve(tmp_path, "tests/unit/test_le.py", (
        "from pacote import radio\nfrom pacote.radio import lida\n\n\n"
        "def test_le() -> None:\n    assert radio.__doc__ and lida.__doc__\n"
    ))
    lista = tmp_path / "sobras.tsv"
    argumentos = ["--raiz", str(tmp_path), "--aplicar", "--sem-historia", "--lista", str(lista)]
    assert cortar.main([*argumentos, "src"]) == 0
    docs = {getattr(n, "name", "<módulo>"): ast.get_docstring(n, clean=False) or ""
            for n in ast.walk(ast.parse(modulo.read_text(encoding="utf-8")))
            if isinstance(n, ast.Module | ast.FunctionDef)}
    assert len(docs["<módulo>"].splitlines()) > 10 and len(docs["lida"].splitlines()) > 10
    assert len(docs["solta"].splitlines()) <= 10
    colunas = [linha.split("\t") for linha in lista.read_text(encoding="utf-8").splitlines()]
    lida = "um teste lê esta docstring"
    assert {c[1]: c[3] for c in colunas} == {"<módulo>": lida, "lida": lida}
