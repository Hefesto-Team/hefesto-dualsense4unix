from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
FONTE = RAIZ / "scripts" / "enxuto.py"


def _carregar(nome: str):
    spec = importlib.util.spec_from_file_location(nome, RAIZ / "scripts" / f"{nome}.py")
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[nome] = modulo
    spec.loader.exec_module(modulo)
    return modulo


enxuto = _carregar("enxuto")

CASOS = [
    ("a.py", 'def f():\n    """Diz."""\n    return "# fica"  # sai\n', 'def f():\n    return "# fica"\n'),
    ("a.py", 'class E(Exception):\n    """Só isto."""\n', "class E(Exception):\n    ...\n"),
    ("a.py", "import x  # noqa: F401\n", None),
    ("a.py", '"""A ajuda."""\nprint(__doc__)\n', None),
    ("a.py", "# /// script\n# dependencies = []\n# ///\nx = 1\n", None),
    ("a.sh", "#!/bin/sh\n# sai\ncat <<F\n# fica\nF\necho \"#\" ok # sai\n", '#!/bin/sh\ncat <<F\n# fica\nF\necho "#" ok\n'),
    ("a.sh", "# sai\nawk '{ print substr($0, 2) }' x\n", "awk '{ print substr($0, 2) }' x\n"),
    ("a.py", "x = 1\n\n# sai\n", "x = 1\n"),
    ("a.gd", 'var a = "#fff" # sai\n', 'var a = "#fff"\n'),
    ("a.cs", 'var u = $"http://{a["//"]}"; // sai\nvar p = @"c:\\"; /* sai */ var z = 1;\n',
     'var u = $"http://{a["//"]}";\nvar p = @"c:\\";   var z = 1;\n'),
    ("a.js", "const r = /[/*]/; // sai\nconst t = `//${'`'}`;\n", "const r = /[/*]/;\nconst t = `//${'`'}`;\n"),
    ("a.css", "/* sai */\na { b: url(//x) }\n", "a { b: url(//x) }\n"),
    ("a.md", "# Título\n", None),
]


@pytest.mark.parametrize(("nome", "antes", "depois"), CASOS)
def test_tira_o_comentario_e_deixa_o_que_o_programa_le(nome, antes, depois):
    limpo = enxuto.limpar(nome, antes)
    assert limpo == (antes if depois is None else depois)
    assert enxuto.limpar(nome, limpo) == limpo


def test_o_que_nao_se_prova_fica_como_esta():
    for nome, texto in (("a.py", "def (:  # x\n"), ("a.sh", "# x\nif\n"), ("a.sh", '# ajuda\nsed -n 1p "$0"\n'),
                        ("a.cs", 'var a = "sem fecho; // x\n')):
        with pytest.raises(enxuto.NaoProvou):
            enxuto.limpar(nome, texto)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    for chave in [c for c in os.environ if c.startswith(("GIT_", "GITHUB_"))]:
        monkeypatch.delenv(chave)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
    monkeypatch.chdir(tmp_path)

    def git(*a, ok=True):
        r = subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.org", *a], capture_output=True, text=True)
        assert not ok or r.returncode == 0, r.stderr
        return r.stdout + ("" if ok else r.stderr)
    git("init", "-q", "-b", "dev")
    Path("a.py").write_text("x = 1\n")
    Path("b.py").write_text("y = 1\n")
    git("add", "a.py", "b.py")
    git("commit", "-qm", "base")
    assert subprocess.run([sys.executable, FONTE, "ligar", "."]).returncode == 0
    return git


def test_o_gancho_conserta_o_commit_e_nao_leva_o_que_nao_foi_escolhido(repo):
    Path("a.py").write_text("# sai\nx = 2\n")
    repo("add", "a.py")
    Path("a.py").write_text("# sai\nx = 2\nz = 3\n")
    repo("commit", "-qm", "parcial")
    assert repo("show", "HEAD:a.py") == "x = 2\n"
    assert Path("a.py").read_text() == "x = 2\nz = 3\n"
    Path("b.py").write_text("# sai\ny = 2\n")
    repo("commit", "-qm", "por caminho", "--", "b.py")
    assert repo("show", "HEAD:b.py") == "y = 2\n"
    assert repo("status", "--short", "b.py") == ""


def test_o_lixo_sai_do_commit_e_fica_na_pasta(repo):
    Path("a.py.orig").write_text("x\n")
    Path("c.py").write_text("c = 1\n")
    repo("add", "a.py.orig", "c.py")
    repo("commit", "-qm", "lixo")
    assert "a.py.orig" not in repo("ls-files")
    assert Path("a.py.orig").is_file()


def test_o_arquivo_intocavel_e_o_que_so_gente_decide(repo):
    Path(".gitattributes").write_text("v.py ia-literal\n")
    Path("v.py").write_text("# fica\nv = 1\n")
    Path("third_party").mkdir()
    Path("third_party/t.py").write_text("# fica\nt = 1\n")
    Path("c1.txt").write_text("repetido " * 40)
    shutil.copy("c1.txt", "c2.txt")
    Path("test_t.py").write_text(
        "from pathlib import Path\nimport produto\n\n\ndef test_texto():\n    assert 'x' in Path('a.py').read_text()\n\n\n"
        "def test_faz():\n    assert produto.x(Path('a.py').read_text()) == 1\n")
    repo("add", ".")
    repo("commit", "-qm", "avisos")
    saida = subprocess.run([sys.executable, FONTE, "pr", "HEAD~1"], capture_output=True, text=True).stdout
    assert "# fica" in repo("show", "HEAD:v.py")
    assert "# fica" in repo("show", "HEAD:third_party/t.py")
    assert "igual a c2.txt" in saida
    assert "test_texto só confere texto" in saida
    assert "test_faz" not in saida
    Path("c1.txt").write_text("outro " * 60)
    shutil.copy("c1.txt", "c2.txt")
    repo("add", ".")
    repo("commit", "-qm", "o par de antes muda junto")
    assert "igual a" not in subprocess.run([sys.executable, FONTE, "pr", "HEAD~1"], capture_output=True, text=True).stdout


def test_o_robo_do_conserto_assina_e_outro_robo_nao():
    autoria = _carregar("check_autoria")
    casa = (frozenset({"Ana"}), frozenset({"ana@example.org"}))
    robo = (autoria.ROBO_NOME, autoria.ROBO_ENDERECO)
    github = (autoria.GITHUB_NOME, autoria.GITHUB_ENDERECO)
    assert autoria._identidades_do_commit(*robo, *github, casa) == []
    assert autoria._identidades_do_commit(*robo, *robo, casa) == []
    assert autoria._identidades_do_commit("outro[bot]", "outro[bot]@users.noreply.github.com", *github, casa)
    assert autoria._identidades_do_commit(*robo, "Beto", "beto@example.org", casa)


def test_ligar_convive_com_o_gancho_que_ja_existe(repo):
    gancho = Path(".git/hooks/pre-commit")
    gancho.write_text("#!/usr/bin/env bash\ntouch rodou\n")
    for _ in range(2):
        assert subprocess.run([sys.executable, FONTE, "ligar", "."]).returncode == 0
    assert gancho.read_text().count("commit || exit 1") == 1
    Path("a.py").write_text("# sai\nx = 5\n")
    repo("commit", "-qam", "os dois")
    assert repo("show", "HEAD:a.py") == "x = 5\n"
    assert Path("rodou").is_file()
