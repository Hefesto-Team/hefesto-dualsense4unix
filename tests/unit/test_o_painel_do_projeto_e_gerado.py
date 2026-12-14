from __future__ import annotations

import importlib.util
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]


def _painel():
    spec = importlib.util.spec_from_file_location("_painel_para_o_teste", RAIZ / "scripts/painel.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _sprint(raiz: Path, ident: str, estado: str) -> None:
    pasta = raiz / "docs/process/sprints"
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / f"2026-12-14-{ident}.md").write_text(
        f"---\nsprint: {ident}\nestado: {estado}\nposse: {{}}\n---\n\n# O título de {ident}\n", encoding="utf-8")


def _pacote(raiz: Path, nome: str, corpo: str = "") -> None:
    pasta = raiz / "src/hefesto_dualsense4unix" / nome
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "__init__.py").write_text(corpo, encoding="utf-8")


def _linha(html: str, frente: str) -> list[str]:
    linha = re.search(rf'<div class="fr" data-frente="{frente}">.*?<span class="mono">(.*?)</span>', html)
    assert linha, html
    return re.findall(r"<b>(\d+)</b>", linha.group(1))


def _total(html: str, numero: str) -> str:
    total = re.search(rf'<b data-total="{numero}"[^>]*>(?:<span data-abertas>)?([\d.]+)<', html)
    assert total, html
    return total.group(1)


def _area(html: str, area: str) -> str:
    linha = re.search(rf'<div class="ar" data-area="{area}">.*?<span class="mono">([\d.]+)</span>', html)
    assert linha, html
    return linha.group(1)


def test_a_sprint_a_mais_muda_a_contagem_e_o_pacote_a_mais_aparece_no_mapa(tmp_path: Path) -> None:
    painel = _painel()
    saida = tmp_path / "fora/painel.html"
    frentes = tmp_path / "frentes.tsv"
    frentes.write_text("som\taberta\tUM-01\tx\nsom\tfeita\tDOIS-01\tx\npeso\taberta\tTRES-01\tx\n", encoding="utf-8")
    _sprint(tmp_path, "UM-01", "aberta")
    _sprint(tmp_path, "DOIS-01", "feita")
    _sprint(tmp_path, "TRES-01", "aberta")
    _pacote(tmp_path, "core")
    _pacote(tmp_path, "daemon", "from hefesto_dualsense4unix.core import x\n")

    antes = painel.gerar(tmp_path, saida, frentes)
    mapa_antes = painel.gerar_mapa(tmp_path, saida)
    assert _linha(antes, "som") == ["1", "1", "0"]
    assert 'href="painel-mapa.html"' in antes
    assert 'data-de="daemon" data-para="core"' in mapa_antes
    assert 'data-pacote="mentira"' not in mapa_antes
    tokens = (RAIZ / "src/hefesto_dualsense4unix/interface/topo.html").read_text(encoding="utf-8")
    fundo = re.search(r"--app-bg:\s*([^;]+);", tokens)
    assert fundo and f"--app-bg:{fundo.group(1)};" in antes.replace(" ", "")

    _sprint(tmp_path, "QUATRO-01", "aberta")
    _sprint(tmp_path, "CINCO-01", "espera-teste-no-aparelho")
    frentes.write_text(frentes.read_text(encoding="utf-8") + "som\taberta\tQUATRO-01\tx\nsom\tespera\tCINCO-01\tx\n",
                       encoding="utf-8")
    _pacote(tmp_path, "mentira", "from ..daemon import y\n")

    depois = painel.gerar(tmp_path, saida, frentes)
    mapa_depois = painel.gerar_mapa(tmp_path, saida)
    assert _linha(depois, "som") == ["1", "2", "1"]
    assert _total(depois, "sprints") == "3"
    assert "1 em outros estados · 1 feitas" in depois
    assert 'data-pacote="mentira"' in mapa_depois
    assert 'data-de="mentira" data-para="daemon"' in mapa_depois


def test_sem_a_pasta_das_sprints_a_secao_some_sem_erro(tmp_path: Path) -> None:
    painel = _painel()
    _pacote(tmp_path, "core")
    html = painel.gerar(tmp_path, tmp_path / "painel.html")
    assert 'id="sp"' not in html and 'data-total="sprints"' not in html
    assert 'href="painel-mapa.html"' in html
    assert painel.gerar_mapa(tmp_path / "vazia", tmp_path / "painel.html") is None
    _sprint(tmp_path, "UM-01", "aberta")
    assert _linha(painel.gerar(tmp_path, tmp_path / "painel.html"), "aberta") == ["1"]


def test_os_portoes_a_suite_o_tamanho_e_os_documentos_saem_da_fonte(tmp_path: Path) -> None:
    painel = _painel()
    saida = tmp_path / "fora/painel.html"
    portoes = tmp_path / "scripts/portoes.sh"
    portoes.parent.mkdir()
    portoes.write_text("echo 'um|true'\n", encoding="utf-8")
    (tmp_path / "tests/unit").mkdir(parents=True)
    (tmp_path / "tests/unit/test_um.py").write_text("", encoding="utf-8")
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github/CONTRIBUTING.md").write_text("| o aparelho | `core/` |\n", encoding="utf-8")
    _pacote(tmp_path, "core", "a = 1\n")

    antes = painel.gerar(tmp_path, saida)
    assert [_total(antes, s) for s in ("portoes", "suite", "tamanho")] == ["1", "1", "1"]
    assert _area(antes, "core") == "1"
    assert antes.count('href="../.github/CONTRIBUTING.md"') == 2
    assert "@font-face" in antes and "file://" not in antes and str(tmp_path) not in antes

    portoes.write_text("echo 'um|true'\necho 'dois|false'\n", encoding="utf-8")
    (tmp_path / "tests/fixtures").mkdir()
    (tmp_path / "tests/fixtures/test_de_mentira.py").write_text("", encoding="utf-8")
    (tmp_path / "tests/unit/test_dois.py").write_text("", encoding="utf-8")
    _pacote(tmp_path, "solto", "b = 2\nc = 3\n")

    depois = painel.gerar(tmp_path, saida)
    assert [_total(depois, s) for s in ("portoes", "suite", "tamanho")] == ["2", "2", "3"]
    assert '<span class="chip">dois</span>' in depois
    assert _area(depois, "o resto") == "2"
