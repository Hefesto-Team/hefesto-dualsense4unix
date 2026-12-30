from __future__ import annotations

import ast
import csv
import re
from pathlib import Path
import pytest
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from types import SimpleNamespace


RAIZ = Path(__file__).resolve().parents[2]


REGRAS = RAIZ / "docs" / "REGRAS.md"


VITRINES = ("README.md", ".github/CONTRIBUTING.md")


def _titulos_do_adr() -> list[str]:
    achados = re.findall(r"^### (\d+)\. (.+)$", REGRAS.read_text(encoding="utf-8"), re.M)
    assert [int(n) for n, _ in achados] == list(range(1, len(achados) + 1))
    return [t.strip() for _, t in achados]


def _titulos_da_vitrine(caminho: str) -> list[str]:
    texto = (RAIZ / caminho).read_text(encoding="utf-8")
    secao = re.search(r"^## (?:<img[^>]*>)?As dez regras\n(.*?)(?=^## |\Z)", texto, re.M | re.S)
    assert secao
    return [t.strip() for t in re.findall(r"^\d+\. (.+)$", secao.group(1), re.M)]


def test_as_regras_sao_dez() -> None:
    assert len(_titulos_do_adr()) == 10


@pytest.mark.parametrize("caminho", VITRINES)
def test_a_vitrine_repete_os_titulos_do_adr(caminho: str) -> None:
    assert _titulos_da_vitrine(caminho) == _titulos_do_adr()


@pytest.mark.parametrize("caminho", VITRINES)
def test_a_vitrine_aponta_o_adr(caminho: str) -> None:
    alvos = re.findall(r"\]\(([^)]*REGRAS\.md)\)", (RAIZ / caminho).read_text(encoding="utf-8"))
    assert alvos and all((RAIZ / caminho).parent.joinpath(a).resolve() == REGRAS for a in alvos)


def test_toda_regra_diz_como_se_confere_e_a_regua_citada_existe() -> None:
    texto = REGRAS.read_text(encoding="utf-8")
    blocos = re.split(r"^### \d+\. .+$", texto.split("## Consequências")[0], flags=re.M)[1:]
    assert all("**Como se confere:**" in b for b in blocos)
    citados = re.findall(r"`((?:tests|scripts|docs)/[^` ]+)`", texto)
    assert citados and not [c for c in citados if not (RAIZ / c).exists()]
    portoes = (RAIZ / "scripts" / "portoes.sh").read_text(encoding="utf-8")
    listas = re.findall(r"port(?:ão|ões)\s+((?:`[^`]+`(?:,\s+|\s+e\s+)?)+)", texto)
    nomes = [n for lista in listas for n in re.findall(r"`([^`]+)`", lista) if "/" not in n]
    assert len(nomes) >= 5 and not [n for n in nomes if f'"{n}|' not in portoes]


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
    ("a.sh", "# Do Fulano (MIT), ver NOTICE\n# e mudado aqui\n\n# sai\nls\n", "# Do Fulano (MIT), ver NOTICE\n# e mudado aqui\n\nls\n"),
    ("a.py", '"""Do X (MIT)."""\n# Copyright 2020 X\n# O texto.\nx = 1  # sai\n', '"""Do X (MIT)."""\n# Copyright 2020 X\n# O texto.\nx = 1\n'),
    ("a.js", "/* Modified by X */\n/* (c) 2020 X */\n// GPL-2.0\n\n// sai\nlet a;\n", "/* Modified by X */\n/* (c) 2020 X */\n// GPL-2.0\n\nlet a;\n"),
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
        assert not ok or r.returncode == 0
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
    shutil.copy(RAIZ / ".gitattributes", ".")
    Path("assets/dkms").mkdir(parents=True)
    Path("assets/dkms/v.c").write_text("// fica\nint v;\n")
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
    assert "// fica" in repo("show", "HEAD:assets/dkms/v.c")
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
    de_fora = ("visitante", "1234+visitante@users.noreply.github.com")
    assert autoria._identidades_do_commit(*de_fora, *github, casa) == []
    assert autoria._identidades_do_commit(*de_fora, *de_fora, casa)
    assert autoria._identidades_do_commit("visitante", "visitante@example.org", *github, casa)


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
    assert linha
    return re.findall(r"<b>(\d+)</b>", linha.group(1))


def _total(html: str, numero: str) -> str:
    total = re.search(rf'<b data-total="{numero}"[^>]*>(?:<span data-abertas>)?([\d.]+)<', html)
    assert total
    return total.group(1)


def _area(html: str, area: str) -> str:
    linha = re.search(rf'<div class="ar" data-area="{area}">.*?<span class="mono">([\d.]+)</span>', html)
    assert linha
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


RAIZ_grandes = Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix"


TETO_DOS_QUE_PASSAM_DE_2000 = 29


TETO_DOS_QUE_PASSAM_DE_1000 = 66


TETO_DOS_QUE_GRAVAM_SOLTO = 39


def _textos() -> dict[str, str]:
    return {
        str(arquivo.relative_to(RAIZ_grandes)): arquivo.read_text(encoding="utf-8", errors="replace")
        for arquivo in RAIZ_grandes.rglob("*.py")
    }


def _maiores_que(linhas: int) -> list[str]:
    return sorted(
        f"{nome} ({len(texto.splitlines())})"
        for nome, texto in _textos().items()
        if len(texto.splitlines()) > linhas
    )


@pytest.mark.regra_da_casa
def test_nenhum_arquivo_novo_passa_de_2000_linhas():
    achados = _maiores_que(2000)
    assert len(achados) == TETO_DOS_QUE_PASSAM_DE_2000, f"{len(achados)}: o teto é catraca, iguale-o"


@pytest.mark.regra_da_casa
def test_nenhum_arquivo_novo_passa_de_1000_linhas():
    achados = _maiores_que(1000)
    assert len(achados) == TETO_DOS_QUE_PASSAM_DE_1000, f"{len(achados)}: o teto é catraca, iguale-o"


@pytest.mark.regra_da_casa
def test_nenhum_modulo_novo_grava_com_write_text():
    achados = sorted(nome for nome, texto in _textos().items() if ".write_text(" in texto)
    assert len(achados) == TETO_DOS_QUE_GRAVAM_SOLTO, f"{len(achados)}: o teto é catraca, iguale-o"


CATRACA_DOS_PROCESSOS = RAIZ / "docs" / "data" / "catraca-dos-processos.csv"
_O_QUE_ABRE = {"subprocess": {"run", "Popen", "check_output", "call", "check_call", "getoutput", "getstatusoutput"},
               "os": {"system", "popen", "execv", "execve", "execvp", "execvpe", "execl", "execlp", "spawnv",
                      "spawnvp", "posix_spawn", "posix_spawnp"},
               "asyncio": {"create_subprocess_exec", "create_subprocess_shell"}, "threading": {"Thread"}}
_O_QUE_ABRE["asyncio.subprocess"] = _O_QUE_ABRE["asyncio"]
_PORTAS_DO_SYSTEMCTL = {"systemctl_do_usuario", "invoke_systemctl"}


def _o_que_faz(no: ast.AST, nomes: dict[str, str]) -> str:
    if isinstance(no, ast.Constant):
        return "systemctl" if isinstance(no.value, str) and no.value.rsplit("/", 1)[-1] == "systemctl" else ""
    if isinstance(no, ast.Call):
        func = no.func
        return "systemctl" if (func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")) in (
            _PORTAS_DO_SYSTEMCTL) else ""
    partes = []
    while isinstance(no, ast.Attribute):
        partes.insert(0, no.attr)
        no = no.value
    if not isinstance(no, ast.Name):
        return ""
    modulo, _, nome = ".".join([nomes.get(no.id, "?"), *partes]).rpartition(".")
    return ("fio" if modulo == "threading" else "processo") if nome in _O_QUE_ABRE.get(modulo, ()) else ""


def _quem_abre() -> set[tuple[str, str, str]]:
    achados = set()
    for arquivo in sorted(RAIZ_grandes.rglob("*.py")):
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        nomes = {}
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                nomes.update({n.asname or n.name.split(".")[0]: n.name if n.asname else n.name.split(".")[0]
                              for n in no.names})
            elif isinstance(no, ast.ImportFrom) and no.module:
                nomes.update({n.asname or n.name: f"{no.module}.{n.name}" for n in no.names})
        relativo = str(arquivo.relative_to(RAIZ))
        pilha: list[tuple[ast.AST, str]] = [(arvore, "")]
        while pilha:
            no, dono = pilha.pop()
            for filho in ast.iter_child_nodes(no):
                if filho in (getattr(no, "annotation", None), getattr(no, "returns", None)):
                    continue
                if o_que := _o_que_faz(filho, nomes):
                    achados.add((o_que, relativo, dono or "<módulo>"))
                nome = getattr(filho, "name", "") if isinstance(
                    filho, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) else ""
                pilha.append((filho, f"{dono}.{nome}" if dono and nome else nome or dono))
    return achados


def _a_catraca() -> set[tuple[str, str, str]]:
    with CATRACA_DOS_PROCESSOS.open(encoding="utf-8", newline="") as arquivo:
        return {(linha["o_que"], linha["arquivo"], linha["dono"]) for linha in csv.DictReader(arquivo)}


def test_processo_systemctl_e_fio_novos_so_nascem_com_dono_na_catraca():
    assert sorted(_quem_abre() - _a_catraca()) == []


def test_a_catraca_dos_processos_so_desce():
    assert sorted(_a_catraca() - _quem_abre()) == []


SIMBOLICO = RAIZ / "assets" / "simbolico" / "hefesto-dualsense4unix-symbolic.svg"


@pytest.fixture(scope="module")
def svg() -> str:
    return SIMBOLICO.read_text(encoding="utf-8")


def _tray_com_tema(monkeypatch: pytest.MonkeyPatch, instalados: set[str]):
    import hefesto_dualsense4unix.app.tray as apptray_mod

    tema = SimpleNamespace(has_icon=lambda nome: nome in instalados)
    monkeypatch.setattr(
        apptray_mod,
        "Gtk",
        SimpleNamespace(IconTheme=SimpleNamespace(get_default=lambda: tema)),
    )
    return apptray_mod


def test_preferred_icon_pede_o_simbolico_quando_ele_existe(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "COSMIC")
    monkeypatch.delenv("XDG_SESSION_DESKTOP", raising=False)
    mod = _tray_com_tema(
        monkeypatch, {"hefesto-dualsense4unix-symbolic", "hefesto-dualsense4unix"}
    )
    assert mod.AppTray._preferred_icon() == "hefesto-dualsense4unix-symbolic"


def test_preferred_icon_pede_o_colorido_no_gnome(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "pop:GNOME")
    monkeypatch.delenv("XDG_SESSION_DESKTOP", raising=False)
    mod = _tray_com_tema(
        monkeypatch, {"hefesto-dualsense4unix-symbolic", "hefesto-dualsense4unix"}
    )
    assert mod.AppTray._preferred_icon() == "hefesto-dualsense4unix"


def test_preferred_icon_na_duvida_mantem_o_simbolico(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.delenv("XDG_CURRENT_DESKTOP", raising=False)
    monkeypatch.delenv("XDG_SESSION_DESKTOP", raising=False)
    mod = _tray_com_tema(
        monkeypatch, {"hefesto-dualsense4unix-symbolic", "hefesto-dualsense4unix"}
    )
    assert mod.AppTray._preferred_icon() == "hefesto-dualsense4unix-symbolic"


def test_preferred_icon_cai_no_colorido_em_instalacao_antiga(
    monkeypatch: pytest.MonkeyPatch,
):
    mod = _tray_com_tema(monkeypatch, {"hefesto-dualsense4unix"})
    assert mod.AppTray._preferred_icon() == "hefesto-dualsense4unix"


def test_preferred_icon_cai_no_generico_sem_nada_instalado(
    monkeypatch: pytest.MonkeyPatch,
):
    mod = _tray_com_tema(monkeypatch, set())
    assert mod.AppTray._preferred_icon() == "input-gaming"


def test_preferred_icon_sem_tema_nenhum(monkeypatch: pytest.MonkeyPatch):
    import hefesto_dualsense4unix.app.tray as apptray_mod

    monkeypatch.setattr(
        apptray_mod,
        "Gtk",
        SimpleNamespace(IconTheme=SimpleNamespace(get_default=lambda: None)),
    )
    assert apptray_mod.AppTray._preferred_icon() == "input-gaming"


WIKI_GERAR = RAIZ / "scripts/wiki/gerar.py"
QUEM_GERA_A_WIKI = ("scripts/wiki/gerar.py", "scripts/wiki/filtros_de_publicacao.py", ".github/workflows/wiki.yml")
CONHECIDO_DE_FUNDO = ":".join(("02", "fe", "9d", "5e", "7d", "01"))
FONTES_UNICAS_DA_WIKI = ("README.md", ".github/CONTRIBUTING.md", "docs/REGRAS.md", "docs/data/mapa-controles.csv",
                         "pyproject.toml")
LISTAS_DE_MENTIRA = {"AUTORIA_VEDADOS": "1 termo-de-mentira-da-wiki",
                     "HEFESTO_VOCABULARIO_VEDADO": "palavra-de-mentira-da-wiki",
                     "WIKI_ENDERECOS_CONHECIDOS": CONHECIDO_DE_FUNDO}


def _anuncios_da_wiki(raiz: Path) -> list[str]:
    achados = []
    repositorio = raiz / ".github/repositorio.yml"
    if repositorio.is_file() and re.search(r"^  wiki:\n    ligada: true\b", repositorio.read_text(encoding="utf-8"), re.M):
        achados.append(".github/repositorio.yml")
    pagina = raiz / "scripts/github/montar_pagina.py"
    if pagina.is_file() and "wiki/Home/" in pagina.read_text(encoding="utf-8"):
        achados.append("scripts/github/montar_pagina.py")
    return achados


def _a_wiki_sem_par(raiz: Path) -> list[str]:
    anuncios = _anuncios_da_wiki(raiz)
    faltam = [c for c in QUEM_GERA_A_WIKI if not (raiz / c).is_file()]
    if anuncios and faltam:
        return [f"{a} anuncia a Wiki e falta {f}" for a in anuncios for f in faltam]
    if not anuncios and len(faltam) < len(QUEM_GERA_A_WIKI):
        return ["a Wiki é gerada e nada a anuncia"]
    workflow = raiz / ".github/workflows/wiki.yml"
    texto = workflow.read_text(encoding="utf-8") if workflow.is_file() else ""
    if workflow.is_file() and "scripts/wiki/gerar.py --saida" not in texto:
        return [".github/workflows/wiki.yml não roda o gerador"]
    if "--previa" in texto:
        return [".github/workflows/wiki.yml publica a prévia"]
    vigiadas = set(re.findall(r"^ +- (\S+)$", texto, re.M))
    lidas = [c for c in FONTES_UNICAS_DA_WIKI if (raiz / c).is_file() and c not in vigiadas]
    if workflow.is_file() and lidas:
        return [f".github/workflows/wiki.yml não vigia {c}" for c in lidas]
    return [f".github/workflows/wiki.yml não passa {v}" for v in LISTAS_DE_MENTIRA
            if workflow.is_file() and f"{v}: ${{{{ secrets.{v} }}}}" not in texto]


def _gerador_da_wiki():
    assert WIKI_GERAR.is_file(), "a Wiki é anunciada e scripts/wiki/gerar.py não existe"
    spec = importlib.util.spec_from_file_location("_wiki_gerar_para_o_teste", WIKI_GERAR)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def listas_de_mentira(monkeypatch: pytest.MonkeyPatch) -> None:
    for chave, valor in LISTAS_DE_MENTIRA.items():
        monkeypatch.setenv(chave, valor)
    monkeypatch.delenv("WIKI_REPO", raising=False)


def test_a_wiki_anunciada_tem_quem_a_gere(tmp_path: Path) -> None:
    """A-WIKI-VOLTA-A-NASCER-DO-REPOSITORIO-01: o anúncio e o gerador andam juntos, nos dois sentidos.

    A-WIKI-ABRE-PELO-QUE-QUEM-CHEGA-PROCURA-01: o CI vigia toda fonte que o gerador lê e nunca publica a prévia.
    """
    assert _anuncios_da_wiki(RAIZ) and _a_wiki_sem_par(RAIZ) == []
    (tmp_path / ".github").mkdir()
    shutil.copy(RAIZ / ".github/repositorio.yml", tmp_path / ".github/repositorio.yml")
    assert "anuncia a Wiki e falta scripts/wiki/gerar.py" in " ".join(_a_wiki_sem_par(tmp_path))
    for caminho in QUEM_GERA_A_WIKI:
        (tmp_path / caminho).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(RAIZ / caminho, tmp_path / caminho)
    assert _a_wiki_sem_par(tmp_path) == []
    workflow = tmp_path / ".github/workflows/wiki.yml"
    texto = workflow.read_text(encoding="utf-8")
    workflow.write_text(re.sub(r"^ *WIKI_ENDERECOS_CONHECIDOS:.*\n", "", texto, flags=re.M), encoding="utf-8")
    assert _a_wiki_sem_par(tmp_path) == [".github/workflows/wiki.yml não passa WIKI_ENDERECOS_CONHECIDOS"]
    workflow.write_text(texto.replace('--saida "$RUNNER_TEMP/wiki"', '--saida "$RUNNER_TEMP/wiki" --previa'), encoding="utf-8")
    assert _a_wiki_sem_par(tmp_path) == [".github/workflows/wiki.yml publica a prévia"]
    (tmp_path / ".github/CONTRIBUTING.md").write_text("# Contribuindo\n", encoding="utf-8")
    workflow.write_text(texto.replace("      - .github/CONTRIBUTING.md\n", ""), encoding="utf-8")
    assert _a_wiki_sem_par(tmp_path) == [".github/workflows/wiki.yml não vigia .github/CONTRIBUTING.md"]
    workflow.write_text(texto, encoding="utf-8")
    (tmp_path / ".github/repositorio.yml").write_text("funções:\n  wiki:\n    ligada: false\n", encoding="utf-8")
    assert _a_wiki_sem_par(tmp_path) == ["a Wiki é gerada e nada a anuncia"]


def test_a_wiki_de_hoje_gera_os_mesmos_bytes_com_a_fonte_e_link_que_resolve(
        tmp_path: Path, listas_de_mentira: None, capsys: pytest.CaptureFixture[str]) -> None:
    """A-WIKI-VOLTA-A-NASCER-DO-REPOSITORIO-01: a Wiki de hoje gera os mesmos bytes, com a fonte e link que resolve.

    D-2112-A-WIKI-APONTA-O-MAIN: o link da Wiki para o repositório vai ao main, como o da página pública.
    """
    gerar = _gerador_da_wiki()
    r = gerar.gerar(RAIZ)
    assert r.nao_medido == [] and r.seguradas == {} and r.wiki.avisos == []
    assert gerar.paginas_sem_fonte(r.wiki) == [] and gerar.links_que_nao_resolvem(r.wiki, RAIZ) == []
    fontes = {f"{p}/{a.name}" for p in ("docs/usage", "docs/protocol") for a in (RAIZ / p).glob("*.md")}
    assert fontes | {"README.md", ".github/CONTRIBUTING.md", "docs/REGRAS.md"} <= {p.fonte for p in r.wiki.paginas.values()}
    assert {"Home", "Mapa-dos-controles", "Mapa-som", "Guia-de-uso", "Mapa-da-Wiki", "Regras", "Contribuir", "_Sidebar",
            "_Footer"} <= set(r.wiki.paginas)
    inicio = r.wiki.paginas["Home"].corpo
    for alvo in ("(Usar-instalacao)", "(Usar-bluetooth)", "(Usar-troubleshooting)", "(Guia-de-uso)", "(Regras)",
                 "(Contribuir)", "/scripts/painel.py)", "/scripts/lista_do_que_o_produto_usa.py)"):
        assert alvo in inicio, alvo
    assert f"[{gerar.titulo_do(REGRAS.read_text(encoding='utf-8'), '')}](Regras)" in r.wiki.paginas["Leia-me"].corpo
    saida = tmp_path / "wiki"
    assert gerar.principal(["--saida", str(saida)]) == 0
    primeira = gerar.do_disco(saida)
    assert gerar.principal(["--saida", str(saida)]) == 0 and gerar.do_disco(saida) == primeira
    assert gerar.principal(["--saida", str(saida), "--conferir"]) == 0
    (saida / "Home.md").write_text("escrito à mão\n", encoding="utf-8")
    assert gerar.principal(["--saida", str(saida), "--conferir"]) == 1 and "muda Home.md" in capsys.readouterr().out
    assert gerar.principal(["--saida", str(RAIZ / "docs")]) == 2


def _fonte_de_mentira(raiz: Path, linha: str) -> Path:
    (raiz / "docs/usage").mkdir(parents=True)
    (raiz / ".github").mkdir()
    (raiz / ".github/repositorio.yml").write_text('about:\n  descrição: "Um produto."\n', encoding="utf-8")
    (raiz / "README.md").write_text("# Produto\n\nVeja [o uso](docs/usage/a.md).\n", encoding="utf-8")
    (raiz / "docs/usage/a.md").write_text(f"# Usar A\n\n{linha}\n", encoding="utf-8")
    (raiz / "docs/usage/b.md").write_text("# Usar B\n\nNada aqui.\n", encoding="utf-8")
    return raiz


FORJADO = ":".join(("aa", "bb", "cc", "12", "34", "01"))


@pytest.mark.parametrize(("linha", "conhecidos"), [
    (f"O controle {FORJADO} pareou.", [FORJADO]),
    (f"O nó {FORJADO.replace(':', '').upper()} ficou.", [FORJADO]),
    (f"Sobrou {FORJADO[6:].replace(':', '-')} no diário.", [FORJADO]),
    ("O controle " + ":".join(("5a", "11", "22", "33", "44", "55")) + " pareou.", []),
], ids=["dois-pontos", "colado", "pedaco-com-hifen", "sem-conhecido"])
def test_o_endereco_na_fonte_segura_a_pagina_e_so_ela(
        tmp_path: Path, listas_de_mentira: None, monkeypatch: pytest.MonkeyPatch, linha: str,
        conhecidos: list[str]) -> None:
    """A-WIKI-VOLTA-A-NASCER-DO-REPOSITORIO-01: endereço em qualquer forma segura a página, e a saída é 1.

    D-2112-A-WIKI-SO-SOBE-MEDIDA-E-INTEIRA.
    """
    gerar = _gerador_da_wiki()
    raiz = _fonte_de_mentira(tmp_path / "arvore", linha)
    r = gerar.gerar(raiz, conhecidos=conhecidos)
    assert list(r.seguradas) == ["Usar-a"] and "Usar-a" not in r.wiki.paginas and "Usar-b" in r.wiki.paginas
    assert all(FORJADO not in m and "5a:11" not in m for ms in r.seguradas.values() for m in ms)
    assert "(Usar-a)" not in r.wiki.paginas["Leia-me"].corpo
    assert gerar.links_que_nao_resolvem(r.wiki, raiz) == []
    monkeypatch.setenv("WIKI_ENDERECOS_CONHECIDOS", ",".join(conhecidos or [CONHECIDO_DE_FUNDO]))
    assert gerar.principal(["--saida", str(tmp_path / "wiki"), "--raiz", str(raiz)]) == 1
    assert sorted(p.name for p in (tmp_path / "wiki").glob("Usar-*")) == ["Usar-b.md"]
    assert gerar.gerar(_fonte_de_mentira(tmp_path / "limpa", "Sem endereço."), conhecidos=conhecidos).seguradas == {}


@pytest.mark.parametrize(("lista", "valor"), [
    ("AUTORIA_VEDADOS", None), ("HEFESTO_VOCABULARIO_VEDADO", None),
    ("AUTORIA_VEDADOS", "# só comentário"), ("HEFESTO_VOCABULARIO_VEDADO", "# só comentário\n!docs/*"),
    ("WIKI_ENDERECOS_CONHECIDOS", None), ("WIKI_ENDERECOS_CONHECIDOS", " , ;"),
    ("WIKI_ENDERECOS_CONHECIDOS", f"{CONHECIDO_DE_FUNDO},02:fe:9d"),
], ids=["autoria-sem-lista", "vocabulario-sem-lista", "autoria-sem-termo", "vocabulario-sem-termo",
        "enderecos-sem-lista", "enderecos-vazia", "enderecos-ilegivel"])
def test_o_filtro_que_nao_mede_reprova_e_nada_sobe(tmp_path: Path, listas_de_mentira: None,
                                                    monkeypatch: pytest.MonkeyPatch, lista: str,
                                                    valor: str | None) -> None:
    """A-WIKI-VOLTA-A-NASCER-DO-REPOSITORIO-01: lista que não chega ou chega sem termo sai 3 e nada se escreve.

    A-WIKI-SO-PUBLICA-IMAGEM-RASTREADA-E-MEDE-OS-ENDERECOS-01: a lista de endereços conhecidos também.
    D-2112-A-WIKI-SO-SOBE-MEDIDA-E-INTEIRA.
    """
    gerar = _gerador_da_wiki()
    raiz = _fonte_de_mentira(tmp_path / "arvore", "Sem endereço.")
    saida = tmp_path / "wiki"
    if valor is None:
        monkeypatch.delenv(lista)
    else:
        monkeypatch.setenv(lista, valor)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
    monkeypatch.chdir(tmp_path)
    assert gerar.principal(["--saida", str(saida), "--raiz", str(raiz)]) == 3
    assert not saida.exists()


def _arvore_com_imagem(raiz: Path, fora: Path, caso: str) -> str:
    _fonte_de_mentira(raiz, "Sem endereço.")
    (raiz / "docs/usage/assets").mkdir()
    (raiz / "docs/usage/assets/limpa.png").write_bytes(b"\x89PNG limpa")
    fora.mkdir()
    (fora / "segredo.png").write_bytes(b"\x89PNG segredo de fora")
    rastrear = ["README.md", "docs/usage/a.md", "docs/usage/b.md", "docs/usage/assets/limpa.png"]
    if caso == "link-para-fora":
        (raiz / "docs/usage/assets/foto.png").symlink_to(fora / "segredo.png")
        alvo = "assets/foto.png"
        rastrear.append("docs/usage/assets/foto.png")
    elif caso == "link-para-dentro":
        (raiz / "docs/usage/assets/atalho.png").symlink_to("limpa.png")
        alvo = "assets/atalho.png"
        rastrear.append("docs/usage/assets/atalho.png")
    elif caso == "pasta-por-link":
        (raiz / "docs/usage/fora").symlink_to(fora, target_is_directory=True)
        alvo = "fora/segredo.png"
        rastrear.append("docs/usage/fora")
    elif caso == "absoluto":
        alvo = str(fora / "segredo.png")
    elif caso == "ponto-ponto":
        alvo = os.path.relpath(fora / "segredo.png", raiz / "docs/usage")
    elif caso == "nao-rastreada":
        (raiz / "docs/usage/assets/solta.png").write_bytes(b"\x89PNG segredo de fora")
        alvo = "assets/solta.png"
    else:
        proibido = {"svg-com-termo": "palavra-de-mentira-da-wiki", "svg-com-endereco": FORJADO}[caso]
        (raiz / "docs/usage/assets/desenho.svg").write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg"><text>{proibido}</text></svg>\n', encoding="utf-8")
        alvo = "assets/desenho.svg"
        rastrear.append("docs/usage/assets/desenho.svg")
    (raiz / "docs/usage/a.md").write_text(
        f"# Usar A\n\n![limpa](assets/limpa.png) ![proibida]({alvo})\n<img src=\"{alvo}\">\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(raiz)], check=True)
    subprocess.run(["git", "-C", str(raiz), "add", *rastrear], check=True)
    return alvo


@pytest.mark.parametrize("caso", ["link-para-fora", "link-para-dentro", "pasta-por-link", "absoluto", "ponto-ponto", "nao-rastreada",
                                  "svg-com-termo", "svg-com-endereco"])
def test_a_wiki_so_publica_imagem_rastreada_de_dentro_e_medida(
        tmp_path: Path, listas_de_mentira: None, monkeypatch: pytest.MonkeyPatch, caso: str) -> None:
    """A-WIKI-SO-PUBLICA-IMAGEM-RASTREADA-E-MEDE-OS-ENDERECOS-01: imagem de fora, por link simbólico, solta ou
    com texto proibido não sobe, e o link dela some; a imagem limpa e rastreada segue publicada."""
    gerar = _gerador_da_wiki()
    raiz = tmp_path / "arvore"
    alvo = _arvore_com_imagem(raiz, tmp_path / "fora", caso)
    monkeypatch.setenv("WIKI_ENDERECOS_CONHECIDOS", FORJADO)
    r = gerar.gerar(raiz)
    assert r.nao_medido == [] and set(r.wiki.imagens) == {"images/limpa.png"}
    pagina = r.wiki.paginas["Usar-a"].corpo
    assert "(images/limpa.png)" in pagina and alvo not in pagina and "proibida" in pagina
    if caso.startswith("svg"):
        assert list(r.seguradas) == ["images/desenho.svg"] and r.wiki.avisos == []
    else:
        assert r.seguradas == {} and len(r.wiki.avisos) == 2 and all(alvo in a or "segredo" in a for a in r.wiki.avisos)
    assert gerar.links_que_nao_resolvem(r.wiki, raiz) == []
    saida = tmp_path / "wiki"
    assert gerar.principal(["--saida", str(saida), "--raiz", str(raiz)]) == (1 if caso.startswith("svg") else 0)
    publicados = gerar.do_disco(saida)
    assert sorted(n for n in publicados if n.startswith("images/")) == ["images/limpa.png"]
    assert not any(b"segredo de fora" in d or b"<svg" in d for d in publicados.values())


def _arvore_de_quem_chega(raiz: Path) -> Path:
    for pasta in ("docs/usage", "docs/protocol", "docs/data", "docs/process", ".github", "examples", "tests/unit"):
        (raiz / pasta).mkdir(parents=True)
    escrever = {
        ".github/repositorio.yml": 'about:\n  descrição: "Um produto."\n',
        "pyproject.toml": 'version = "1.2.3"\n',
        "README.md": ("# Produto\n\nComece por [troubleshooting.md](docs/usage/troubleshooting.md), depois "
                      "[`instalacao.md`](docs/usage/instalacao.md#pacotes) e [bluetooth.md](docs/usage/bluetooth.md). "
                      "Há um [exemplo](examples/), o [CONTRIBUTING.md](.github/CONTRIBUTING.md#onde-está-cada-coisa) "
                      "e o [udp-schema.md](docs/protocol/udp-schema.md).\n"),
        ".github/CONTRIBUTING.md": ("# Contribuindo\n\nLeia as [REGRAS.md](../docs/REGRAS.md) e as "
                                    "[métricas](../docs/usage/metrics.md).\n\n## Onde está cada coisa\n\nAqui.\n"),
        "docs/REGRAS.md": "# As regras\n\nDez regras.\n",
        "docs/usage/troubleshooting.md": "# Solução de problemas\n\nQuando algo falha. Depois, o resto.\n",
        "docs/usage/instalacao.md": "# Instalação\n\nComo instalar.\n\n## Pacotes\n\nOs pacotes.\n",
        "docs/usage/bluetooth.md": "# Bluetooth\n\nComo parear.\n",
        "docs/usage/metrics.md": "# Métricas\n\nAs métricas do serviço.\n",
        "docs/usage/zeta.md": "# Alfa por último\n\nUma página a mais.\n",
        "docs/usage/beta.md": ("# Zebra primeiro\n\nOutra página. <!-- ref-externa: método de mentira -->\n\n"
                               "Veja [beta.md](beta.md#seção-três) e o [processo](../process/nota.md).\n\n"
                               + "".join(f"## Seção {n}\n\nTexto {n}.\n\n" for n in ("um", "dois", "três", "quatro", "cinco"))
                               + "## Seção um\n\nDe novo.\n"),
        "docs/process/nota.md": "# Nota\n",
        "docs/protocol/udp-schema.md": "# UDP\n\nO UDP.\n",
        "docs/protocol/dualsense-referencia-canonica.md": "# A referência\n\nOs bytes.\n",
        "examples/um.py": "print(1)\n",
        "tests/unit/test_luz.py": "def test_luz():\n    assert 'luz.barra'\n",
        "docs/data/mapa-controles.csv": (
            "chave,controle,rotulo,ponte_alcanca,cabo_aciona,radio_aciona,prova\n"
            "luz.barra,dualsense,A barra,gamepad/dualsense,sim,parcial,tests/unit/test_luz.py\n"
            "luz.barra,pro,A barra,,não,desconhecido,a-provar\n"),
    }
    for caminho, texto in escrever.items():
        (raiz / caminho).write_text(texto, encoding="utf-8")
    ambiente = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
    for comando in (["init", "-q"], ["add", "."], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "--no-gpg-sign", "-qm", "x"]):
        subprocess.run(["git", "-C", str(raiz), *comando], check=True, env=ambiente)
    return raiz


def test_a_wiki_abre_pelo_que_quem_chega_procura(tmp_path: Path, listas_de_mentira: None) -> None:
    """A-WIKI-ABRE-PELO-QUE-QUEM-CHEGA-PROCURA-01: Home e barra levam a instalar, parear e resolver; o Guia de uso
    segue a ordem do README; nenhum link mostra nome de arquivo; o mapa tem a chave, a prova e a legenda de todo valor;
    o Mapa tem uma linha por página; a página longa ganha sumário com âncoras vivas."""
    gerar = _gerador_da_wiki()
    assert set(FONTES_UNICAS_DA_WIKI) == {f for f, _ in gerar.UNICAS} | {gerar.MAPA, gerar.PROJETO}
    raiz = _arvore_de_quem_chega(tmp_path / "arvore")
    r = gerar.gerar(raiz)
    paginas = {n: p.corpo for n, p in r.wiki.paginas.items()}
    assert r.wiki.avisos == ["docs/usage/beta.md: link que vira texto, o caminho não se publica: docs/process/nota.md"]
    assert gerar.links_que_nao_resolvem(r.wiki, raiz) == []
    for nome in ("Home", "_Sidebar"):
        uso = [paginas[nome].index(f"]({p})") for p in ("Usar-instalacao", "Usar-bluetooth", "Usar-troubleshooting")]
        assert uso == sorted(uso) and paginas[nome].index("](Leia-me)") > uso[-1], nome
        assert "](Contribuir)" in paginas[nome] and "](Regras)" in paginas[nome] and "](Mapa-da-Wiki)" in paginas[nome]
    guia = paginas["Guia-de-uso"]
    ordem = [guia.index(f"]({p})") for p in ("Usar-troubleshooting", "Usar-instalacao", "Usar-bluetooth")]
    assert ordem == sorted(ordem) and "(Usar-troubleshooting): Quando algo falha.\n" in guia
    dev, mais = guia.index("## Para quem desenvolve"), guia.index("## Mais")
    assert ordem[-1] < dev < guia.index("(Usar-metrics)") < mais < guia.index("(Usar-zeta)") < guia.index("(Usar-beta)")
    assert paginas["O-protocolo"].index("(Protocolo-dualsense-referencia-canonica)") < paginas["O-protocolo"].index(
        "(Protocolo-udp-schema)")
    link_com_arquivo = re.compile(r"\[`?[^\]\[`]*\.md`?\]\((?!https?:)")
    assert [n for n, t in paginas.items() if link_com_arquivo.search(t)] == []
    assert "[Instalação](Usar-instalacao#pacotes)" in paginas["Leia-me"]
    assert "[Contribuindo](Contribuir#onde-está-cada-coisa)" in paginas["Leia-me"]
    assert "[exemplo](https://github.com/Hefesto-Team/hefesto-dualsense4unix/tree/main/examples)" in paginas["Leia-me"]
    assert "[As regras](Regras)" in paginas["Contribuir"]
    assert "ref-externa" not in paginas["Usar-beta"] and paginas["Usar-beta"].startswith("<!-- gerado por")
    sumario = paginas["Usar-beta"].split("**Nesta página:**")[1].split("\n## ")[0]
    assert "[Seção um](#seção-um)" in sumario and "[Seção um](#seção-um-1)" in sumario
    assert "Nesta página" not in paginas["Usar-instalacao"]
    assert all("corrija lá" not in t and t.count("Esta página nasce de") <= 1 for t in paginas.values())
    mapa = paginas["Mapa-luz"]
    assert "| Recurso | Controle | Cabo | Rádio | Prova |" in mapa
    assert "| A barra `luz.barra` · pelo modo DualSense | DualSense | sim | parcial | [test_luz.py](https://github.com/" \
           "Hefesto-Team/hefesto-dualsense4unix/blob/main/tests/unit/test_luz.py) |" in mapa
    assert "| A barra `luz.barra` | Nintendo Pro | não | desconhecido | a provar |" in mapa
    legenda = paginas["Mapa-dos-controles"]
    assert all(f"- **{v}**" in legenda for v in ("sim", "parcial", "não", "desconhecido", "pelo modo DualSense"))
    commit = subprocess.run(["git", "-C", str(raiz), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True,
                            check=True).stdout.strip()
    indice = paginas["Mapa-da-Wiki"]
    assert f"commit `{commit}`, versão 1.2.3" in indice and f"commit `{commit}`, versão 1.2.3" in paginas["_Footer"]
    linhas = re.findall(r"^\| \[([^\]]+)\]\(\1\) \|", indice, re.M)
    assert sorted(linhas) == sorted(n for n in paginas if not n.startswith("_") and n != "Mapa-da-Wiki")
    assert "| [Usar-troubleshooting](Usar-troubleshooting) | Solução de problemas | Quando algo falha. | " \
           "`docs/usage/troubleshooting.md` |" in indice
    (raiz / "docs/usage/zeta.md").write_text("# Alfa\n\n[ali](beta.md#sem-par) e [lá](#nada).\n", encoding="utf-8")
    (raiz / "docs/data/mapa-controles.csv").write_text(
        "chave,controle,rotulo,ponte_alcanca,cabo_aciona,radio_aciona,prova\nluz.barra,dualsense,A barra,,talvez,sim,\n",
        encoding="utf-8")
    (raiz / "docs/usage/bluetooth.md").write_text("# Bluetooth\n\nComece por:\n\n- parear.\n", encoding="utf-8")
    quebrada = gerar.gerar(raiz)
    assert gerar.links_que_nao_resolvem(quebrada.wiki, raiz) == ["Usar-zeta: Usar-beta#sem-par", "Usar-zeta: #nada"]
    assert "docs/data/mapa-controles.csv: valor sem legenda: talvez" in quebrada.wiki.avisos
    assert "docs/usage/bluetooth.md: a primeira frase não diz o que a página é: Comece por:" in quebrada.wiki.avisos


def test_a_previa_monta_sem_as_listas_e_nao_afrouxa_o_que_mede(tmp_path: Path, listas_de_mentira: None,
                                                               monkeypatch: pytest.MonkeyPatch) -> None:
    """A-WIKI-ABRE-PELO-QUE-QUEM-CHEGA-PROCURA-01: sem as listas do CI a prévia escreve, fora da árvore, com cada
    página marcada; o endereço que se lê sem lista segue segurando a página.

    D-2112-A-PREVIA-DA-WIKI-NAO-AFROUXA-OS-FILTROS.
    """
    gerar = _gerador_da_wiki()
    raiz = _fonte_de_mentira(tmp_path / "arvore", "O controle " + ":".join(("5a", "11", "22", "33", "44", "55")) + " pareou.")
    for lista in LISTAS_DE_MENTIRA:
        monkeypatch.delenv(lista)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
    monkeypatch.chdir(tmp_path)
    saida = tmp_path / "previa"
    assert gerar.principal(["--saida", str(saida), "--raiz", str(raiz)]) == 3 and not saida.exists()
    assert gerar.principal(["--saida", str(saida), "--raiz", str(raiz), "--previa"]) == 1
    escritas = gerar.do_disco(saida)
    assert "Usar-a.md" not in escritas and "Usar-b.md" in escritas
    assert all(b"Pr\xc3\xa9via, n\xc3\xa3o public\xc3\xa1vel" in d for n, d in escritas.items() if n.endswith(".md"))
    assert gerar.principal(["--saida", str(raiz / "docs"), "--raiz", str(raiz), "--previa"]) == 2


CITACAO_DE_LINHA = re.compile(
    r"(?<![\w/.-])([\w./-]+\.(py|conf|sh|c|h|rules|toml|json|yml|service|md))(?::|#L)(\d+)(?:-(\d+))?"
)
ID_DE_DECISAO = re.compile(r"\bD-\d{4}-[A-Z]")
FALA_DE_UMA_BANCADA = re.compile(r"\bnesta máquina\b|\bdos agentes\b|\ba usuária\b", re.I)


def _o_que_os_documentos_publicos_citam_sem_valer(raiz: Path) -> list[str]:
    rastreados = subprocess.run(
        ["git", "-C", str(raiz), "ls-files"], capture_output=True, text=True, check=True
    ).stdout.splitlines()
    nossos = [f for f in rastreados if not f.startswith("tests/fixtures/")]
    documentos = [f for f in rastreados if (f.startswith(("docs/usage/", "docs/protocol/")) and f.endswith(".md"))
                  or f in ("README.md", ".github/CONTRIBUTING.md", "docs/REGRAS.md")]
    linhas: dict[str, int] = {}
    achados = []
    for doc in documentos:
        texto = (raiz / doc).read_text(encoding="utf-8")
        achados += [f"{doc}: fala de uma bancada só: {m.group(0)}" for m in FALA_DE_UMA_BANCADA.finditer(
            " ".join(texto.split()))]
        for n, linha in enumerate(texto.splitlines(), 1):
            achados += [f"{doc}:{n}: ID de decisão {m.group(0)}…" for m in ID_DE_DECISAO.finditer(linha)]
            for m in CITACAO_DE_LINHA.finditer(linha):
                caminho, ext = m.group(1).lstrip("./"), m.group(2)
                if "/" not in caminho and ext not in ("py", "conf", "sh"):
                    continue
                alvos = [f for f in nossos if f == caminho or f.endswith("/" + caminho)]
                if not alvos:
                    continue
                if ext in ("py", "conf", "sh"):
                    achados.append(f"{doc}:{n}: número de linha de arquivo nosso: {m.group(0)}")
                fim = int(m.group(4) or m.group(3))
                for alvo in alvos:
                    if alvo not in linhas:
                        linhas[alvo] = (raiz / alvo).read_bytes().count(b"\n")
                if all(fim > linhas[a] for a in alvos):
                    achados.append(f"{doc}:{n}: linha além do fim de {alvos[0]} ({linhas[alvos[0]]}): {m.group(0)}")
    return achados


def test_os_documentos_publicos_citam_o_codigo_pelo_nome_e_a_regra_em_prosa():
    """AS-REFERENCIAS-DO-PROTOCOLO-SO-DIZEM-O-QUE-VALE-01: as páginas que a Wiki publica citam o código pelo nome.

    Sem ID de decisão, sem número de linha de arquivo nosso, sem linha além do fim e sem a fala de uma bancada só,
    também quando a frase quebra de linha.
    """
    assert _o_que_os_documentos_publicos_citam_sem_valer(RAIZ) == []


def _montador_do_site():
    pytest.importorskip("markdown_it")
    spec = importlib.util.spec_from_file_location("montar_pagina", RAIZ / "scripts/github/montar_pagina.py")
    mp = importlib.util.module_from_spec(spec)
    sys.modules["montar_pagina"] = mp
    spec.loader.exec_module(mp)
    return mp


def _md5_da_pasta(pasta: Path) -> str:
    import hashlib

    return hashlib.md5(b"".join(p.relative_to(pasta).as_posix().encode() + p.read_bytes()
                                for p in sorted(pasta.rglob("*")) if p.is_file())).hexdigest()


SEGREDO_DE_PUBLICACAO_DEPOIS_DO_PIP: dict[tuple[str, str, str], str] = {}


def _segredo_depois_do_pip(raiz: Path) -> list[str]:
    import yaml

    segredo = re.compile(r"\bsecrets\s*[.\[]|\(\s*secrets\s*\)|github\.token")
    pip_install, script = re.compile(r"\bpip3?\s+install\b"), re.compile(r"\bpython3?\s+(?:-\S+\s+)*(scripts/\S+\.py)")
    ruins = []
    for arquivo in sorted((raiz / ".github/workflows").glob("*.y*ml")):
        dados = yaml.safe_load(arquivo.read_text(encoding="utf-8"))
        for nome, job in dados["jobs"].items():
            passos = job.get("steps", [])
            pip = next((i for i, s in enumerate(passos) if pip_install.search(str(s.get("run", "")))), len(passos))
            if pip < len(passos) and segredo.search(str(dados.get("env", "")) + str(job.get("env", ""))):
                ruins.append(f"{arquivo.name}: {nome}: env do job")
            ruins += [f"{arquivo.name}: {nome}: {s.get('name', f'passo {i + 1}')}" for i, s in enumerate(passos[pip:], pip)
                      if segredo.search(str(s))
                      and (arquivo.name, nome, s.get("name", "")) not in SEGREDO_DE_PUBLICACAO_DEPOIS_DO_PIP]
            for s in passos[:pip] if pip < len(passos) else []:
                for caminho in script.findall(str(s.get("run", ""))) if segredo.search(str(s)) else []:
                    ruins += [f"{arquivo.name}: {nome}: {fora}" for fora in _de_fora_da_biblioteca_padrao(raiz, raiz / caminho)]
    return ruins


def _de_fora_da_biblioteca_padrao(raiz: Path, script: Path, vistos: set[Path] | None = None) -> list[str]:
    import ast

    vistos = set() if vistos is None else vistos
    vistos.add(script)
    fora = []
    for n in ast.walk(ast.parse(script.read_text(encoding="utf-8"))):
        nomes = [a.name for a in n.names] if isinstance(n, ast.Import) else (
            ["." * n.level + (n.module or "")] if isinstance(n, ast.ImportFrom) else [])
        for m in nomes:
            vizinho = script.parent / f"{m}.py"
            if vizinho.is_file():
                fora += [] if vizinho in vistos else _de_fora_da_biblioteca_padrao(raiz, vizinho, vistos)
            elif m.split(".")[0] not in sys.stdlib_module_names:
                fora.append(f"{script.relative_to(raiz).as_posix()} importa {m}")
    return fora


DO_KIT_FECHADO = re.compile(r"SCE_[A-Z]|sce(?:Pad|Audio)|isteamdualsense|rlabrecque", re.I)


def _corrido(caminho: str) -> str:
    return " ".join((RAIZ / caminho).read_text(encoding="utf-8").split())


def test_o_aviso_das_marcas_e_um_texto_so_e_nenhum_nome_soa_oficial() -> None:
    import yaml

    aviso = " ".join((RAIZ / "README.md").read_text(encoding="utf-8").split(">Marcas\n\n")[1].split("\n\n")[0].split())
    assert "projeto independente" in aviso and "não patrocinam" in aviso and "registrad" not in aviso
    notice, metainfo = _corrido("NOTICE"), _corrido(METAINFO)
    assert aviso in notice and f"<p>{aviso}</p>" in metainfo
    assert '<p xml:lang="en">Hefesto is an independent project.' in metainfo
    assert "não dá direito sobre as marcas citadas" in notice and "nomes de fabricante que o controle virtual" in notice
    autores = [" ".join(filter(None, (a["given-names"], a.get("family-names"))))
               for a in yaml.safe_load((RAIZ / "CITATION.cff").read_text(encoding="utf-8"))["authors"]]
    time = re.search("<developer_name>(.+?)</developer_name>", metainfo).group(1)
    assert time == f"{', '.join(autores[:-1])} e {autores[-1]}"
    textos = [METAINFO, "packaging/debian/control", "src/hefesto_dualsense4unix/cli/app.py", *(
        p.relative_to(RAIZ).as_posix() for d in ("assets/appimage", "flatpak", "packaging") for p in (RAIZ / d).glob("*.desktop"))]
    assert len(textos) >= 6 and not [c for c in textos if "Gerenciador DualSense" in _corrido(c)]


def test_o_notice_conta_todo_patch_e_o_aviso_de_quem_fez() -> None:
    texto = (RAIZ / "NOTICE").read_text(encoding="utf-8")
    for pasta in sorted((RAIZ / "assets/dkms").glob("*/patch")):
        modulo = texto.split(f"  - assets/dkms/{pasta.parent.name}/: ")[1].split("\n\n")[0]
        patches = [p for p in pasta.glob("*.patch") if "say-that-the-file-was-changed" not in p.name]
        assert modulo.count("\n      - ") == len(patches), pasta.parent.name
    for pasta in (RAIZ / "assets").glob("*-backport"):
        assert f"assets/{pasta.name}/" in texto
    manifesto = (RAIZ / "flatpak/io.github.hefesto_team.hefesto_dualsense4unix.yml").read_text(encoding="utf-8")
    assert f"hidapi {re.search(r'hidapi-([0-9.]+[0-9])[.]tar', manifesto).group(1)}" in texto
    assert "Copyright (c) 2013-2023 Cole Bemis" in texto and "desenho do próprio projeto" not in texto


def test_o_texto_publico_so_anuncia_a_extensao_que_abre_e_nao_copia_o_kit_fechado() -> None:
    documentos = [RAIZ / "README.md", *(p for d in ("docs/usage", "docs/protocol") for p in (RAIZ / d).rglob("*.md"))]
    for caminho in documentos:
        texto = caminho.read_text(encoding="utf-8")
        assert set(re.findall(r"github[.]com/Hefesto-Team/hefesto-mod-([a-z0-9-]+)", texto)) <= {"imersao", "tema"}, caminho
        assert not DO_KIT_FECHADO.search(texto), caminho


def test_quem_chega_le_o_risco_a_licenca_e_a_privacidade() -> None:
    assert "sem garantia" in _corrido("README.md") and "vem sem garantia" in _corrido("install.sh")
    guia = _corrido(".github/CONTRIBUTING.md")
    assert "GPL-3.0-or-later" in guia and "públicos para sempre" in guia
    formularios = [p for p in (RAIZ / ".github/ISSUE_TEMPLATE").glob("*.yml") if p.name != "config.yml"]
    assert len(formularios) >= 3 and all("Esta issue é pública. Não cole" in p.read_text(encoding="utf-8") for p in formularios)
    privacidade = _corrido("docs/usage/privacidade.md")
    buscados = {d for p in (RAIZ / "src").rglob("*.py") for d in re.findall(
        r"https://((?:api[.])?github[.]com|raw[.]githubusercontent[.]com|www[.]kernel[.]org|gitlab[.]freedesktop[.]org)",
        p.read_text(encoding="utf-8"))}
    assert len(buscados) >= 3 and not [d for d in buscados if f"`{d}`" not in privacidade]


def test_a_wiki_sai_no_site_com_mapa_e_o_buscador_acha(tmp_path: Path, listas_de_mentira: None,
                                                       monkeypatch: pytest.MonkeyPatch) -> None:
    """A-WIKI-TAMBEM-SAI-NO-SITE-E-O-BUSCADOR-ACHA-01: toda página da Wiki no site e no sitemap, link que resolve,
    os mesmos bytes no mesmo commit, as marcas do buscador e da rede social, e nenhuma imagem acima de 300 KB."""
    monkeypatch.setitem(sys.modules, "gerar", type(sys)("gerar"))
    mp = _montador_do_site()
    nome = "google0123456789abcdef.html"
    assert mp.montar(RAIZ, tmp_path / "um", nome) == [] and mp.montar(RAIZ, tmp_path / "dois", nome) == []
    assert _md5_da_pasta(tmp_path / "um") == _md5_da_pasta(tmp_path / "dois")
    monkeypatch.chdir(tmp_path)
    assert mp.links_quebrados(Path("um")) == []
    site = tmp_path / "um"
    assert not re.findall(rf'<img src="{re.escape(mp.REPO)}/[^"]*"', (site / "index.html").read_text(encoding="utf-8"))
    assert (site / nome).read_text(encoding="utf-8") == f"google-site-verification: {nome}"
    for ruim in ("", "../google0123456789abcdef.html", "index.html", "google0123456789abcdef.html.js"):
        assert mp.arquivo_do_google(tmp_path, ruim) is None
    endereco = mp.site_do(RAIZ)
    mapa = (site / "sitemap.xml").read_text(encoding="utf-8")
    assert f"Sitemap: {endereco}sitemap.xml" in (site / "robots.txt").read_text(encoding="utf-8")
    wiki = mp.gerar_a_wiki(RAIZ, tmp_path / "wiki")
    assert len(wiki) > 40 and "Leia-me" in wiki
    assert mp.montar(RAIZ, tmp_path / "pronta", nome, tmp_path / "wiki") == []
    assert _md5_da_pasta(tmp_path / "pronta") == _md5_da_pasta(site)
    for pagina in wiki:
        caminho = mp.caminho_da_pagina(pagina)
        assert f"<loc>{endereco}{caminho}</loc>" in mapa, pagina
        texto = (site / caminho / "index.html").read_text(encoding="utf-8")
        assert f'<link rel="canonical" href="{endereco}{caminho}">' in texto, pagina
        assert re.search(r'<meta name="description" content="[^"*`]{12,}">', texto), pagina
        assert f'<meta property="og:url" content="{endereco}{caminho}">' in texto, pagina
    antigas = {site / mp.caminho_da_pagina(a) / "index.html": n for a, n in mp.MUDARAM_DE_ENDERECO.items()}
    assert [mp.hashlib.sha256(a.encode()).hexdigest()[:16] for a in mp.MUDARAM_DE_ENDERECO] == ["bf20df7107ae5320"]
    for antiga, novo in antigas.items():
        texto = antiga.read_text(encoding="utf-8")
        assert f'<link rel="canonical" href="{endereco}wiki/{novo}/">' in texto and antiga.parent.name not in texto + mapa
        assert f'http-equiv="refresh" content="0; url=../{novo}/"' in texto
    paginas_do_site = [p for p in site.rglob("index.html") if p not in antigas]
    assert mapa.count("<loc>") == len(paginas_do_site) == len(wiki)
    titulos = [t for p in paginas_do_site for t in re.findall(r"<title>(.*?)</title>", p.read_text(encoding="utf-8"))]
    assert max(map(len, titulos)) <= mp.TETO_DO_TITULO and len(set(titulos)) == len(titulos) == len(wiki)
    assert set(mp.TITULO_NA_BUSCA) <= set(wiki)
    assert len(mp.titulo_na_busca("Nova", "palavra " * 20, "Hefesto")) <= mp.TETO_DO_TITULO
    inicio = (site / "index.html").read_text(encoding="utf-8")
    import json

    dados = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', inicio).group(1))
    assert dados["@type"] == "SoftwareApplication" and dados["operatingSystem"] == "Linux"
    assert dados["softwareVersion"] == re.search(r'^version = "(.+)"', (RAIZ / "pyproject.toml").read_text(
        encoding="utf-8"), re.M).group(1)
    trilha = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', (
        site / "wiki/Usar-abas/index.html").read_text(encoding="utf-8")).group(1))
    assert [d["item"] for d in trilha["itemListElement"]] == [endereco + c for c in ("", "wiki/Home/", "wiki/Usar-abas/")]
    aviso = json.loads((site / "indexnow.json").read_text(encoding="utf-8"))
    assert (site / aviso["keyLocation"].removeprefix(endereco)).read_text(encoding="utf-8") == aviso["key"]
    assert aviso["urlList"] == re.findall(r"<loc>(.*?)</loc>", mapa)
    for marca in ('og:image" content="', 'twitter:card" content="summary_large_image', 'rel="icon"'):
        assert marca in inicio, marca
    aviso_das_marcas = mp._gerar().aviso_das_marcas(RAIZ)
    assert len(aviso_das_marcas) > 100
    for pagina in paginas_do_site:
        texto = " ".join(pagina.read_text(encoding="utf-8").split())
        assert aviso_das_marcas in texto and "/Usar-privacidade/" in texto, pagina
        assert not DO_KIT_FECHADO.search(texto), pagina
    assert mp.imagens_pesadas(site) == [] and mp.links_quebrados(site) == []
    (site / "wiki/Home/index.html").write_text('<a href="../Nenhuma/">x</a>', encoding="utf-8")
    assert mp.links_quebrados(site) == ["wiki/Home/index.html: ../Nenhuma/"]
    paginas = (RAIZ / ".github/workflows/paginas.yml").read_text(encoding="utf-8")
    vigiadas = set(re.findall(r"^ +- (\S+)$", paginas, re.M))
    wiki_yml = (RAIZ / ".github/workflows/wiki.yml").read_text(encoding="utf-8")
    assert set(re.findall(r"^ +- (\S+)$", wiki_yml, re.M)) - {".github/workflows/wiki.yml"} <= vigiadas
    assert "GOOGLE_SITE_VERIFICATION: ${{ vars.GOOGLE_SITE_VERIFICATION }}" in paginas
    assert all(f"{v}: ${{{{ secrets.{v} }}}}" in paginas for v in LISTAS_DE_MENTIRA)


def test_os_segredos_do_ci_nao_passam_pelo_que_o_pip_baixou(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert _segredo_depois_do_pip(RAIZ) == []
    pasta = tmp_path / ".github/workflows"
    pasta.mkdir(parents=True)
    (pasta / "a.yml").write_text("jobs:\n  j:\n    env:\n      A: ${{ secrets.A }}\n    steps:\n      - run: pip install x\n",
                                 encoding="utf-8")
    (pasta / "b.yml").write_text("jobs:\n  k:\n    steps:\n      - run: python3 -m pip install x\n      - name: Publicar\n"
                                 "        env:\n          T: ${{ github.token }}\n        run: y\n", encoding="utf-8")
    (pasta / "c.yml").write_text("env:\n  B: ${{ secrets['B'] }}\njobs:\n  m:\n    steps:\n      - run: pip3 install x\n",
                                 encoding="utf-8")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts/le.py").write_text("import os\nfrom yaml import safe_load\nfrom . import vizinho\n",
                                            encoding="utf-8")
    (pasta / "d.yml").write_text("jobs:\n  n:\n    steps:\n      - env:\n          C: ${{ secrets.C }}\n"
                                 "        run: python3 -I scripts/le.py\n      - run: pip install x\n", encoding="utf-8")
    assert _segredo_depois_do_pip(tmp_path) == ["a.yml: j: env do job", "b.yml: k: Publicar", "c.yml: m: env do job",
                                                "d.yml: n: scripts/le.py importa yaml", "d.yml: n: scripts/le.py importa ."]
    monkeypatch.setitem(SEGREDO_DE_PUBLICACAO_DEPOIS_DO_PIP, ("b.yml", "k", "Publicar"), "o passo que publica")
    assert "b.yml: k: Publicar" not in _segredo_depois_do_pip(tmp_path)


def _o_credito_diverge(raiz: Path) -> list[str]:
    import yaml

    citacao = yaml.safe_load((raiz / "CITATION.cff").read_text(encoding="utf-8"))
    versao = re.search(r'^version = "(.+)"', (raiz / "pyproject.toml").read_text(encoding="utf-8"), re.M).group(1)
    data = re.search(rf"^## \[{re.escape(versao)}\] — (\S+)$", (raiz / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
    leiame = (raiz / "README.md").read_text(encoding="utf-8")
    quem = re.search(r"^## (?:<img[^>]*>)?Quem faz\n(.*?)(?=^## )", leiame, re.M | re.S).group(1)
    perfis = [a.get("website", "") for a in citacao["authors"]]
    ruins = [f"{campo}: {achado!r} != {esperado!r}" for campo, achado, esperado in (
        ("cff-version", citacao.get("cff-version"), "1.2.0"), ("version", citacao.get("version"), versao),
        ("date-released", str(citacao.get("date-released")), data and data.group(1)),
        ("license", citacao.get("license"), "GPL-3.0-or-later"), ("autores", len(perfis), 4),
        ("ordem no README", re.findall(r"\((https://github\.com/[^)]+)\)", quem), perfis))
        if achado != esperado]
    return ruins + [f"e-mail no crédito: {e}" for e in re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", quem + str(citacao))]


def test_o_readme_e_o_citation_dao_o_mesmo_credito(tmp_path: Path) -> None:
    """O-README-E-O-CITATION-DAO-O-CREDITO-01: a versão e a data do CITATION.cff são as do pyproject.toml e do
    CHANGELOG, os quatro autores na ordem do «Quem faz», sem e-mail, e o site os leva no JSON-LD."""
    pytest.importorskip("yaml")
    assert _o_credito_diverge(RAIZ) == []
    nomes = [a["nome"] for a in _montador_do_site().autores(RAIZ)]
    assert nomes == ["Vitória Maria", "André Farias", "Johnathan", "João V. Farias"]
    for arquivo in ("CITATION.cff", "README.md", "pyproject.toml", "CHANGELOG.md", ".github/repositorio.yml",
                    "scripts/check_version_consistency.py", "scripts/release/_comum.py", "scripts/release/versao.py"):
        (tmp_path / arquivo).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(RAIZ / arquivo, tmp_path / arquivo)
    nova = re.search(r'(?m)^  serie: "(.+)"$', (tmp_path / ".github/repositorio.yml").read_text(encoding="utf-8"))[1] + ".99"
    mudas = tmp_path / "CHANGELOG.md"
    mudas.write_text(f"## [{nova}] — 2027-01-02\n\n" + mudas.read_text(encoding="utf-8"), encoding="utf-8")
    r = subprocess.run([sys.executable, str(tmp_path / "scripts/release/versao.py"), "--raiz", str(tmp_path), "gravar",
                        nova, "--data", "2027-01-02"], capture_output=True, text=True, check=False, timeout=60)
    assert r.returncode == 0 and _o_credito_diverge(tmp_path) == [], r.stdout + r.stderr
    citacao = tmp_path / "CITATION.cff"
    citacao.write_text(citacao.read_text(encoding="utf-8").replace('version: "', 'version: "9.', 1), encoding="utf-8")
    assert [r.split(":")[0] for r in _o_credito_diverge(tmp_path)] == ["version"]


FATOS_DO_INSTALAR = ("--canal dev", "sudoers.d", "DKMS", "Secure Boot", "--dry-run", "hefesto-desinstalar")
METAINFO = "flatpak/io.github.hefesto_team.hefesto_dualsense4unix.metainfo.xml"


def _o_readme_passa_de_um_minuto(raiz: Path) -> list[str]:
    texto = re.sub(r"\[!\[[^\]]*\]\([^)]*\)\]\([^)]*\)", " ", (raiz / "README.md").read_text(encoding="utf-8"))
    lidas = [p for p in re.sub(r"!\[[^\]]*\]\([^)]*\)|<[^>]+>", " ", texto).replace("|", " ").split() if re.search(r"\w", p)]
    ruins = [f"{len(lidas)} palavras"] if len(lidas) > 700 else []
    blocos: list[list[str]] = [[]]
    for linha, prosa in _gerador_da_wiki()._fora_do_codigo(texto):
        if not prosa and not linha.startswith("```") and len(linha) > 80:
            ruins.append(f"linha de código com {len(linha)} colunas: {linha[:30]}")
        if not prosa or not linha.strip() or linha.startswith(("- ", "|", "#", "<")) or re.match(r"\d+\. ", linha):
            blocos.append([])
        if prosa and linha.strip() and not linha.startswith(("|", "#", "<")):
            blocos[-1].append(linha)
    ruins += [f"parágrafo com {len(' '.join(b).split())} palavras: {b[0][:30]}" for b in blocos
              if len(" ".join(b).split()) > 50]
    instalar = (raiz / "docs/usage/instalacao.md").read_text(encoding="utf-8")
    metainfo = (raiz / METAINFO).read_text(encoding="utf-8")
    site = re.search(r'^\s*site: "([^"]+)"', (raiz / ".github/repositorio.yml").read_text(encoding="utf-8"), re.M)
    foto = re.search(r"!\[[^\]]*\]\((docs/usage/assets/[^)]+)\)", texto)
    return ruins + [f"instalacao.md sem {f}" for f in FATOS_DO_INSTALAR if f not in instalar] + [
        f"metainfo sem {u}" for u in (f'<url type="homepage">{site.group(1)}</url>',
                                      '<url type="vcs-browser">https://github.com/Hefesto-Team/hefesto-dualsense4unix<',
                                      f"/{foto.group(1) if foto else 'a foto do README'}", "nove abas")
        if u not in metainfo]


@pytest.mark.regra_da_casa
def test_o_readme_se_le_em_um_minuto(tmp_path: Path) -> None:
    """O-README-SE-LE-EM-UM-MINUTO-01: até 700 palavras, parágrafo até 50, código até 80 colunas, o que saiu mora
    no guia de instalação, e o metainfo aponta o site, o repositório e a foto do README."""
    assert _o_readme_passa_de_um_minuto(RAIZ) == []
    for caminho in ("README.md", "docs/usage/instalacao.md", METAINFO, ".github/repositorio.yml"):
        (tmp_path / caminho).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(RAIZ / caminho, tmp_path / caminho)
    leiame = tmp_path / "README.md"
    leiame.write_text(leiame.read_text(encoding="utf-8").replace("\n## ", "\n" + "longo " * 51 + "\n\n## ", 1),
                      encoding="utf-8")
    assert "parágrafo com 51 palavras" in [r.split(":")[0] for r in _o_readme_passa_de_um_minuto(tmp_path)]


@pytest.mark.regra_da_casa
def test_a_conta_dos_sem_uso_e_dos_corpos_iguais_e_o_teto_do_portao():
    medido = enxuto.sem_uso(RAIZ)
    assert (len(medido["sem_uso"]), len(medido["iguais"])) == (enxuto.TETO_DOS_SEM_USO, enxuto.TETO_DOS_CORPOS_IGUAIS)
    portoes = (RAIZ / "scripts" / "portoes.sh").read_text(encoding="utf-8")
    assert '"sem-uso|$PY scripts/enxuto.py sem-uso"' in portoes


def test_o_sem_uso_acha_a_funcao_sem_chamador_e_poupa_o_que_um_registro_chama(tmp_path: Path) -> None:
    pacote = tmp_path / "src" / "hefesto_dualsense4unix"
    pacote.mkdir(parents=True)
    corpo = "    a = 1\n    b = a + 1\n    c = b * 2\n    return c\n"
    (pacote / "um.py").write_text(
        "from html.parser import HTMLParser\n"
        "from .pacotes import gesto\n\n\n"
        "def esquecida():\n    return 1\n\n\n"
        "@gesto('x')\ndef chamada_pelo_registro():\n    return 2\n\n\n"
        "class Leitor(HTMLParser):\n"
        "    def handle_starttag(self, tag, attrs):\n        return tag\n\n"
        "    @property\n    def propriedade_esquecida(self):\n        return 3\n\n\n"
        f"def primeira_igual():\n{corpo}\n\ndef segunda_igual():\n{corpo}\n\n"
        "def usada():\n    return Leitor, primeira_igual, segunda_igual\n",
        encoding="utf-8",
    )
    (tmp_path / "run.sh").write_text("python3 -c 'from um import usada; usada()'\n", encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_um.py").write_text("from um import esquecida\n", encoding="utf-8")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "da-casa.sh").write_text("echo propriedade_esquecida\n", encoding="utf-8")
    (tmp_path / "scripts" / "bancada" / "cenarios").mkdir(parents=True)
    (tmp_path / "scripts" / "bancada" / "cenarios" / "um.json").write_text('{"de": "def esquecida():"}\n', encoding="utf-8")
    (tmp_path / ".gitignore").write_text("scripts/da-casa.sh\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    medido = enxuto.sem_uso(tmp_path)
    achados = {a[2]: a[4] for a in medido["sem_uso"]}
    assert achados == {"esquecida": "teste", "propriedade_esquecida": "nada"}
    assert [[g[2] for g in grupo] for grupo in medido["iguais"]] == [["primeira_igual", "segunda_igual"]]


def test_o_texto_que_sai_nao_leva_termo_da_lista_de_fora(monkeypatch: pytest.MonkeyPatch) -> None:
    """O-NOME-DO-APLICATIVO-DE-FORA-SAI-DO-REPOSITORIO-01: o termo mora fora do repositório, e sem a lista nada passa."""
    monkeypatch.syspath_prepend(str(RAIZ / "scripts/release"))
    publico = _carregar("release/publico")
    monkeypatch.setenv("HEFESTO_VOCABULARIO_VEDADO", r"\bmodelo-de-mentira\s+[3-9]\b")
    for texto, passa in (("Feito com o Modelo-de-mentira 4.", False), ("O codec modelo-de-mentira segue.", True)):
        assert (publico.erros_de_texto(texto, RAIZ, autoria=False) == []) is passa
        bloco = {"titulo": "Um título", "tipo": "corrigido", "muda": texto, "pronto": "Pronto."}
        assert (publico.validar(bloco, RAIZ, autoria=False) == []) is passa
    monkeypatch.setenv("HEFESTO_VOCABULARIO_VEDADO", "# nada")
    assert "não chegou" in publico.passa_pelo_vocabulario(RAIZ, "Um texto.")


conferir = _carregar("conferir")


def test_a_tabela_da_conferencia_tem_registro_mensagem_e_todo_portao(monkeypatch: pytest.MonkeyPatch) -> None:
    assert conferir.o_registro() == []
    linhas = conferir.tabela("conferencia.csv")
    assert {linha["comando"] for linha in linhas} >= {"portao:anonimato", "testes:mudou", "testes:tudo"}
    casos = (
        ([linha for linha in linhas if linha["id"] != "anonimato"], "anonimato: o portão"),
        ([{**linha, "adr": "sem-registro"} if linha["id"] == "ruff" else linha for linha in linhas], "ruff: falta o registro"),
        ([{**linha, "destino": "trava"} if linha["id"] == "mypy" else linha for linha in linhas], "mypy: só trava"),
        ([{**linha, "conserto": ""} if linha["id"] == "glifos" else linha for linha in linhas], "glifos: o destino é «conserta»"),
    )
    for mexidas, esperado in casos:
        monkeypatch.setattr(conferir, "tabela", lambda nome, mexidas=mexidas: mexidas)
        assert [r for r in conferir.o_registro() if r.startswith(esperado)], esperado


def test_a_conferencia_escolhe_so_o_teste_que_cita_o_que_mudou(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pacote = tmp_path / "src" / conferir.PACOTE
    (pacote / "som").mkdir(parents=True)
    (tmp_path / "tests" / "unit").mkdir(parents=True)
    (tmp_path / "scripts").mkdir()
    for nome in ("__init__.py", "luz.py", "som/__init__.py", "som/volume.py"):
        (pacote / nome).write_text("X = 1\n", encoding="utf-8")
    (tmp_path / "scripts" / "roteiro_longo.py").write_text("X = 1\n", encoding="utf-8")
    (tmp_path / "tests" / "unit" / "test_area.py").write_text(
        f"from pathlib import Path\nfrom {conferir.PACOTE} import luz\n\n\n"
        f"def _ajuda():\n    from {conferir.PACOTE}.som import volume\n    return volume.X\n\n\n"
        "def test_da_luz():\n    assert luz.X\n\n\n"
        "def test_do_som():\n    assert _ajuda()\n\n\n"
        'def test_do_roteiro():\n    assert Path("scripts/roteiro_longo.py")\n\n\n'
        "def test_de_nada():\n    assert True\n", encoding="utf-8")
    monkeypatch.setattr(conferir, "RAIZ", tmp_path)
    arquivo = "tests/unit/test_area.py"
    for mudou, esperado in (
        (f"src/{conferir.PACOTE}/luz.py", {"test_da_luz"}),
        (f"src/{conferir.PACOTE}/som/volume.py", {"test_do_som"}),
        ("scripts/roteiro_longo.py", {"test_do_roteiro"}),
    ):
        assert set(conferir.escolher([mudou], "").get(arquivo, {})) == esperado
    assert conferir.escolher(["README.md"], "") == {}
    assert set(conferir.escolher([arquivo], "")[arquivo]) == {"test_da_luz", "test_do_som", "test_do_roteiro", "test_de_nada"}


def test_o_filtro_da_conferencia_aguenta_a_mudanca_que_alcanca_milhares_de_testes() -> None:
    from _pytest.mark.expression import Expression

    nomes = {f"test_{n}_" for n in range(5000)}
    filtro = Expression.compile(conferir.o_filtro(nomes))
    for nome in ("test_0_", "test_4999_"):
        assert filtro.evaluate(lambda pedido, nome=nome, **_: pedido == nome)
    assert not filtro.evaluate(lambda pedido, **_: pedido == "test_de_fora")


def test_o_recibo_da_conferencia_cai_quando_o_arquivo_muda(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(conferir, "_pasta_dos_recibos", lambda: tmp_path / "recibos")
    linha = {"id": "shellcheck", "caminhos": "*.sh", "precisa": ""}
    volta = conferir.Volta("pr", sys.executable, estado={"install.sh": "a1", "README.md": "b1"})
    chave = conferir.chave_da_linha(linha, "comando", volta)
    assert not conferir.tem_recibo(chave, volta)
    conferir.dar_recibo([chave])
    assert conferir.tem_recibo(chave, volta)
    volta.estado["README.md"] = "b2"
    assert conferir.chave_da_linha(linha, "comando", volta) == chave
    volta.estado["install.sh"] = "a2"
    assert conferir.chave_da_linha(linha, "comando", volta) != chave
    volta.estado["install.sh"] = "a1"
    volta.sem_recibo = True
    assert not conferir.tem_recibo(chave, volta)


def test_a_conferencia_so_trava_pelo_destino_e_nao_mede_sem_a_ferramenta(monkeypatch: pytest.MonkeyPatch) -> None:
    falas = conferir.as_falas()
    volta = conferir.Volta("pr", sys.executable, tronco="abc", mudados=["a.sh"], sem_recibo=True)
    base = {"id": "x", "na_entrada": "", "momento": "pr", "caminhos": "", "precisa": "", "regra": "", "comando": "false"}
    assert conferir.conferir_uma({**base, "destino": "avisa"}, volta, falas).estado == "aviso"
    assert conferir.conferir_uma({**base, "destino": "trava"}, volta, falas).estado == "trava"
    assert conferir.conferir_uma({**base, "destino": "avisa", "caminhos": "*.py"}, volta, falas) is None
    sem = conferir.conferir_uma({**base, "destino": "trava", "precisa": "bin:ferramenta-que-nao-existe"}, volta, falas)
    assert sem.estado == "nao-medido" and "ferramenta-que-nao-existe" in sem.nota
    monkeypatch.delenv("LISTA_DE_MENTIRA", raising=False)
    assert conferir.conferir_uma({**base, "destino": "trava", "precisa": "env:LISTA_DE_MENTIRA"}, volta, falas).estado == "nao-medido"
    volta.estrito = True
    assert conferir.conferir_uma({**base, "destino": "avisa"}, volta, falas).estado == "trava"


def test_no_conteiner_o_git_aceita_a_pasta_de_outro_dono_antes_de_clonar(monkeypatch: pytest.MonkeyPatch) -> None:
    rodados: list[list[str]] = []
    monkeypatch.setattr(conferir.shutil, "which", lambda nome: f"/usr/bin/{nome}")
    monkeypatch.setattr(conferir, "a_base", lambda pedida: ("dev", "abc123"))
    monkeypatch.setattr(conferir.subprocess, "run", lambda c, **_k: rodados.append(c) or SimpleNamespace(returncode=0))
    assert conferir.no_conteiner([]) == 0
    passos = rodados[0][-1]
    ordem = [passos.index(p) for p in ("install -y -qq git", "safe.directory", "git clone -q /fonte", "--base abc123")]
    assert ordem == sorted(ordem) and "set -e" in passos.split("apt-get")[0]


@pytest.mark.parametrize(("roteiro", "antes", "depois"), [
    ("validar-acentuacao", 'NAO_MEXE = "a funcao nao roda"\n', 'NAO_MEXE = "a função não roda"\n'),
    ("validar-glifos", "Pronto " + chr(0x1F680) + " feito\n", "Pronto feito\n"),
])
def test_acento_e_emoji_se_consertam_sozinhos(tmp_path: Path, roteiro: str, antes: str, depois: str) -> None:
    alvo = tmp_path / ("a.py" if "acent" in roteiro else "a.md")
    alvo.write_text(antes, encoding="utf-8")
    comando = [sys.executable, str(RAIZ / "scripts" / f"{roteiro}.py")]
    assert subprocess.run([*comando, str(alvo)], cwd=tmp_path, capture_output=True, check=False).returncode != 0
    assert alvo.read_text(encoding="utf-8") == antes
    assert subprocess.run([*comando, "--gravar", str(alvo)], cwd=tmp_path, capture_output=True, check=False).returncode == 0
    assert alvo.read_text(encoding="utf-8") == depois
    if "acent" in roteiro:
        fluxo = tmp_path / "a.yml"
        fluxo.write_text("# a funcao\nname: a funcao\npath: extensao\nrun: cd extensao  # a funcao\n", encoding="utf-8")
        assert subprocess.run([*comando, "--gravar", str(fluxo)], cwd=tmp_path, capture_output=True, check=False).returncode == 1
        assert fluxo.read_text(encoding="utf-8") == "# a função\nname: a função\npath: extensao\nrun: cd extensao  # a função\n"


def test_a_regra_da_casa_vira_aviso_so_para_quem_chega(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    apoio = next(m for m in list(sys.modules.values()) if getattr(m, "__file__", None) == str(RAIZ / "tests" / "conftest.py"))
    avisos = tmp_path / "avisos.txt"

    def tentativa(marcado: bool):
        item = SimpleNamespace(location=("tests/unit/test_x.py", 3, "test_teto"), path=tmp_path / "test_x.py",
                               get_closest_marker=lambda nome: object() if marcado else None)
        relatorio = SimpleNamespace(outcome="failed", longrepr=SimpleNamespace(reprcrash="AssertionError: 67 != 66"))
        return apoio._regra_da_casa_vira_aviso(item, relatorio), relatorio.outcome

    monkeypatch.delenv("HEFESTO_REGRAS_DA_CASA", raising=False)
    assert tentativa(True) == (False, "failed")
    monkeypatch.setenv("HEFESTO_REGRAS_DA_CASA", "avisa")
    monkeypatch.setenv("HEFESTO_AVISOS", str(avisos))
    assert tentativa(False) == (False, "failed")
    assert tentativa(True) == (True, "skipped")
    assert avisos.read_text(encoding="utf-8") == "tests/unit/test_x.py::test_teto: AssertionError: 67 != 66\n"


def _repo_de_ganchos(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    (tmp_path / "scripts" / "hooks").mkdir(parents=True)
    shutil.copy(RAIZ / "scripts/hooks/pre-push", tmp_path / "scripts/hooks/pre-push")
    shutil.copy(RAIZ / "scripts/hooks/pre-commit", tmp_path / "scripts/hooks/pre-commit")
    (tmp_path / "scripts/conferir.py").write_text(
        "import sys\nopen('conferiu', 'a').write(' '.join(sys.argv[1:]) + '\\n')\n", encoding="utf-8")
    (tmp_path / "scripts/check_autoria.py").write_text(
        "import sys\nopen('guarda', 'w').write(sys.stdin.read())\n", encoding="utf-8")
    (tmp_path / "global").write_text("", encoding="utf-8")
    ambiente = {k: v for k, v in os.environ.items() if k != "AUTORIA_VEDADOS" and not k.startswith("GIT_")}
    ambiente |= {"GIT_CONFIG_GLOBAL": str(tmp_path / "global"), "GIT_CONFIG_NOSYSTEM": "1"}
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, env=ambiente)
    return tmp_path, ambiente


def test_os_ganchos_chamam_o_comando_unico_e_a_guarda_da_casa_so_roda_com_a_lista(tmp_path: Path) -> None:
    raiz, ambiente = _repo_de_ganchos(tmp_path)

    def envio(**mais: str) -> str:
        (raiz / "conferiu").unlink(missing_ok=True)
        feito = subprocess.run(["bash", "scripts/hooks/pre-push", "origin", "url"], cwd=raiz, input="a b c d\n",
                               text=True, env={**ambiente, **mais}, capture_output=True, check=False)
        assert feito.returncode == 0, feito.stderr
        return (raiz / "conferiu").read_text(encoding="utf-8").strip()

    assert envio() == "--momento pr --envio"
    assert not (raiz / "guarda").exists()
    assert envio(AUTORIA_VEDADOS="lista") == "--momento pr --envio"
    assert (raiz / "guarda").read_text(encoding="utf-8") == "a b c d\n"
    subprocess.run(["git", "config", "hefesto.envio", "sem-testes"], cwd=raiz, check=True, env=ambiente)
    assert envio() == "--momento pr --envio --sem-testes"
    assert subprocess.run(["bash", "scripts/hooks/pre-commit"], cwd=raiz, env=ambiente, check=False).returncode == 0
    assert (raiz / "conferiu").read_text(encoding="utf-8").splitlines()[-1] == "--momento commit"
    ganchos = (RAIZ / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    assert "entry: bash scripts/hooks/pre-commit" in ganchos and "scripts/conferir.py --momento pr --envio" in ganchos


def test_a_preparacao_liga_os_ganchos_sem_trocar_os_que_a_maquina_ja_tem(tmp_path: Path) -> None:
    raiz, ambiente = _repo_de_ganchos(tmp_path)
    bloco = re.search(r'^if git -C "\$RAIZ" rev-parse.*?^fi$', (RAIZ / "scripts/dev_bootstrap.sh").read_text(encoding="utf-8"),
                      re.M | re.S)
    assert bloco

    def ligado() -> str:
        subprocess.run(["bash", "-c", bloco.group(0)], cwd=raiz, env={**ambiente, "RAIZ": str(raiz)}, check=True,
                       capture_output=True)
        return subprocess.run(["git", "config", "--local", "--get", "core.hooksPath"], cwd=raiz, env=ambiente,
                              capture_output=True, text=True, check=False).stdout.strip()

    (raiz / "global").write_text("[core]\n\thooksPath = /os/da/maquina\n", encoding="utf-8")
    assert ligado() == ""
    (raiz / "global").write_text("", encoding="utf-8")
    assert ligado() == "scripts/hooks"


robo = _carregar("ci/robo")


def _conserto(tmp_path: Path, caminho: str = "a.py", dados: bytes = b"x = 1\n") -> tuple[Path, list[dict]]:
    alvo = tmp_path / "arquivos" / caminho
    alvo.parent.mkdir(parents=True, exist_ok=True)
    alvo.write_bytes(dados)
    return tmp_path, [{"caminho": caminho, "sha256": robo.hashlib.sha256(dados).hexdigest()}]


def test_o_robo_so_grava_arquivo_do_pull_request_ou_gerado_e_nunca_fluxo(tmp_path: Path) -> None:
    pasta, manifesto = _conserto(tmp_path)
    assert robo.validar_manifesto(manifesto, pasta, {"a.py"}, {}) == {"a.py": b"x = 1\n"}
    assert robo.validar_manifesto([{"caminho": "a.py", "apagar": True}], pasta, {"a.py"}, {}) == {"a.py": None}
    _conserto(tmp_path, "docs/data/mapa-da-suite.csv")
    _conserto(tmp_path, ".github/workflows/pr.yml")
    (tmp_path / "arquivos" / "elo.py").symlink_to(tmp_path / "arquivos" / "a.py")
    resumo = manifesto[0]["sha256"]
    recusados = (
        ([{"caminho": "a.py", "sha256": resumo}], set(), {}),
        ([{"caminho": "a.py", "sha256": "0" * 64}], {"a.py"}, {}),
        ([{"caminho": "../a.py", "sha256": resumo}], {"../a.py"}, {}),
        ([{"caminho": "/etc/passwd", "sha256": resumo}], {"/etc/passwd"}, {}),
        ([{"caminho": ".github/workflows/pr.yml", "sha256": resumo}], {".github/workflows/pr.yml"}, {}),
        ([{"caminho": "elo.py", "sha256": resumo}], {"elo.py"}, {}),
        ([{"caminho": "a.py", "sha256": resumo}], {"a.py"}, {"a.py": "120000"}),
        ([{"caminho": "docs/data/mapa-da-suite.csv", "apagar": True}], set(), {}),
        ([{"caminho": "a.py", "sha256": resumo}] * (robo.TETO_DE_ARQUIVOS + 1), {"a.py"}, {}),
        ({"caminho": "a.py"}, {"a.py"}, {}),
    )
    for ruim, do_pr, modos in recusados:
        with pytest.raises(robo.Recusa):
            robo.validar_manifesto(ruim, pasta, do_pr, modos)
    gerado = [{"caminho": "docs/data/mapa-da-suite.csv", "sha256": resumo}]
    assert list(robo.validar_manifesto(gerado, pasta, set(), {})) == ["docs/data/mapa-da-suite.csv"]
    fora = tmp_path / "fora"
    (fora / "conserto").mkdir(parents=True)
    (fora / "conserto" / "arquivos").symlink_to(tmp_path / "arquivos")
    with pytest.raises(robo.Recusa):
        robo.validar_manifesto(manifesto, fora / "conserto", {"a.py"}, {})


def test_o_robo_grava_so_no_ramo_do_pull_request_mesmo_com_nome_de_ramo_torto(monkeypatch: pytest.MonkeyPatch) -> None:
    pedidos = []

    def api(metodo, caminho, corpo=None, token=None, **_):
        pedidos.append((metodo, caminho, corpo))
        return {"sha": "f" * 40}

    monkeypatch.setattr(robo, "api", api)
    robo.gravar("fora/projeto", "dev#x?y&z%2F..", "a" * 40, {"a.py": b"x = 1\n"}, {}, "t")
    metodo, caminho, corpo = pedidos[-1]
    assert (metodo, caminho) == ("PATCH", "/repos/fora/projeto/git/refs/heads/dev%23x%3Fy%26z%252F..")
    assert corpo == {"sha": "f" * 40, "force": False}
    assert [c for m, c, _ in pedidos if m == "POST"][-1] == "/repos/fora/projeto/git/commits"
    assert pedidos[-2][2]["parents"] == ["a" * 40]


def test_a_atualizacao_pequena_se_reconhece_pelos_dados_do_github_e_nao_pelo_titulo() -> None:
    def commit(quem: str = robo.DEPENDABOT, assinado: bool = True, tipo: str = "minor",
               gravou: str = robo.GRAVADO_PELO_GITHUB, email: str = "noreply@github.com") -> dict:
        return {"author": {"login": quem}, "committer": {"login": gravou},
                "commit": {"verification": {"verified": assinado}, "committer": {"email": email},
                "message": f"build: sobe uma biblioteca\n\nupdated-dependencies:\n- dependency-name: x\n"
                           f"  update-type: version-update:semver-{tipo}\n"}}

    pr = {"user": {"login": robo.DEPENDABOT, "type": "Bot"}, "title": "qualquer"}
    arquivos = ["pyproject.toml", "constraints.txt"]
    assert robo.pequeno_do_dependabot(pr, [commit(), commit(tipo="patch")], arquivos)
    assert not robo.pequeno_do_dependabot(pr, [commit()], [*arquivos, ".github/workflows/ci.yml"])
    assert not robo.pequeno_do_dependabot(pr, [commit(), commit(tipo="major")], arquivos)
    assert not robo.pequeno_do_dependabot(pr, [commit(), commit(quem="visitante")], arquivos)
    assert not robo.pequeno_do_dependabot(pr, [commit(assinado=False)], arquivos)
    assert not robo.pequeno_do_dependabot(pr, [commit(), commit(gravou="visitante")], arquivos)
    assert not robo.pequeno_do_dependabot(pr, [commit(email="visitante@users.noreply.github.com")], arquivos)
    assert not robo.pequeno_do_dependabot(pr, [commit()], [*arquivos, "src/a.py"])
    assert not robo.pequeno_do_dependabot(pr, [], arquivos)
    de_gente = {"user": {"login": "visitante", "type": "User"}, "title": "build(deps): bump x from 1.0 to 1.1"}
    assert not robo.pequeno_do_dependabot(de_gente, [commit()], arquivos)
    mensagem = commit()
    mensagem["commit"]["message"] = "sobe"
    assert not robo.pequeno_do_dependabot(pr, [mensagem], arquivos)


def test_o_comentario_do_robo_sai_da_tabela_e_nao_repete_marcacao_de_quem_enviou() -> None:
    falas = robo.as_falas()
    relato = {"itens": [
        {"id": "testes-do-que-mudou", "estado": "trava", "detalhe": ["FAILED `x` @equipe <!-- " + robo.MARCA + " -->"]},
        {"id": "acentuacao", "estado": "consertado", "detalhe": ["a.py"]},
        {"id": "inventado", "estado": "trava", "detalhe": ["texto livre de quem enviou"]},
        {"id": "regra-8", "estado": "lembrete", "detalhe": []},
        {"id": "mypy", "estado": "estado-inventado"},
    ]}
    corpo = robo.compor(relato, falas, "fork", "visitante <1+visitante@users.noreply.github.com>")
    assert corpo.count(robo.MARCA) == 1 and corpo.startswith(robo.MARCA)
    assert "@equipe" not in corpo and "texto livre" not in corpo and "mypy" not in corpo
    assert falas["robo.falta"] in corpo and falas["robo.conserte"] in corpo and falas["robo.revisao"] in corpo
    assert falas["robo.verde"] not in corpo and "1+visitante@users.noreply.github.com" in corpo
    verde = robo.compor({"itens": [relato["itens"][1]]}, falas, "gravado")
    assert falas["robo.verde"] in verde and falas["robo.consertei"] in verde
    assert falas["robo.verde"] not in robo.compor({"itens": [relato["itens"][1]]}, falas, "fork")
    assert falas["robo.falta"] in robo.compor({"itens": []}, falas, "", listas="vermelho")
    isca = "\n\n[clique aqui](https://exemplo.invalid) <img src=x> <!<!---- " + robo.MARCA + " -->"
    torto = robo.compor({"itens": [
        {"id": "autoria", "estado": "nao-medido", "nota": "nota" + isca},
        {"id": "mypy", "estado": "aviso", "detalhe": ["linha" + isca, 7, None]},
        {"id": "mypy", "estado": "aviso", "detalhe": ["repetido"]}, "solto", 3]}, falas, "")
    assert torto.count(robo.MARCA) == 1 and "<img" not in torto and "<!--" not in torto.replace(robo.MARCA, "")
    assert "repetido" not in torto and falas["autoria"] in torto
    for linha in torto.splitlines():
        assert "exemplo.invalid" not in linha or linha.startswith("  ")
    for relato in ([], "texto", {"itens": "texto"}, {"itens": [[]]}, None):
        assert robo.compor(relato, falas, "").startswith(robo.MARCA) and robo.os_itens(relato) == []


def test_o_robo_acha_o_pull_request_pela_cabeca_da_corrida(monkeypatch: pytest.MonkeyPatch) -> None:
    abertos = [{"number": 7, "head": {"sha": "velho", "repo": {"full_name": "fora/projeto"}}},
               {"number": 8, "head": {"sha": "novo", "repo": {"full_name": "outro/projeto"}}},
               {"number": 9, "head": {"sha": "novo", "repo": {"full_name": "fora/projeto"}}}]
    pedidos = []
    monkeypatch.setattr(robo, "api", lambda metodo, caminho, *a, **k: pedidos.append(caminho) or abertos)
    corrida = {"head_sha": "novo", "head_branch": "ramo", "head_repository": {"full_name": "fora/projeto"}}
    assert robo.achar_o_pr("casa/projeto", corrida)["number"] == 9
    assert "head=fora:ramo" in pedidos[0]
    assert robo.achar_o_pr("casa/projeto", {**corrida, "head_sha": "sumiu"}) is None
    assert robo.achar_o_pr("casa/projeto", {**corrida, "head_repository": None}) is None
    assert robo.achar_o_pr("casa/projeto", {**corrida, "head_branch": "ramo&state=closed#x"})["number"] == 9
    assert "head=fora:ramo%26state%3Dclosed%23x&per_page=100" in pedidos[-1]


class _PullRequestDeMentira:
    def __init__(self, pasta: Path, monkeypatch: pytest.MonkeyPatch, *, do_fork: bool = True, conclusao: str = "success",
                 app: str = "", conserto: bool = False, revisoes: tuple = (), resposta: str = "", itens: tuple = (),
                 autor: str = "visitante", arquivos: tuple = ({"filename": "a.py", "patch": "+x"},), commits: tuple = ()):
        dono = "fora/projeto" if do_fork else "casa/projeto"
        self.pr = {"number": 5, "node_id": "n", "labels": [], "draft": False, "author_association": "NONE",
                   "user": {"login": "visitante", "id": 1, "type": "User"},
                   "head": {"sha": "s" * 40, "ref": "ramo", "repo": {"full_name": dono}}}
        self.pr["user"].update(login=autor, type="Bot" if autor == robo.DEPENDABOT else "User")
        self.arquivos, self.commits = list(arquivos), list(commits) or [{"author": {"login": "visitante"}}]
        self.revisoes, self.resposta = list(revisoes), resposta
        self.escritas: list[tuple[str, str, object, str]] = []
        self.entrada = pasta / "entrada"
        self.entrada.mkdir(parents=True)
        if conclusao != "action_required":
            (self.entrada / "relato.json").write_text(json.dumps({"itens": list(itens)}), encoding="utf-8")
        if conserto:
            _, manifesto = _conserto(self.entrada / "conserto")
            (self.entrada / "conserto/manifesto.json").write_text(json.dumps(manifesto), encoding="utf-8")
        evento = pasta / "evento.json"
        evento.write_text(json.dumps({"repository": {"full_name": "casa/projeto"}, "workflow_run": {
            "head_sha": "s" * 40, "head_branch": "ramo", "head_repository": {"full_name": dono},
            "conclusion": conclusao}}), encoding="utf-8")
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(evento))
        monkeypatch.setenv("GH_TOKEN", "do-fluxo")
        monkeypatch.setenv("APP_TOKEN", app)
        monkeypatch.delenv("AUTORIA_VEDADOS", raising=False)
        monkeypatch.setattr(robo, "api", self.api)

    def api(self, metodo, caminho, corpo=None, token=None, **_):
        if metodo != "GET":
            self.escritas.append((metodo, caminho, corpo, token or "do-fluxo"))
            if caminho == "/graphql":
                return {"errors": [{"message": self.resposta}]} if self.resposta else {"data": {}}
            return {"sha": "f" * 40}
        for fim, valor in (("/files", self.arquivos), ("/reviews", self.revisoes),
                           ("/commits", self.commits), ("/comments", [])):
            if caminho.split("?")[0].endswith(fim):
                return valor
        return {"tree": [{"path": "a.py", "mode": "100644"}]} if "/git/trees/" in caminho else [self.pr]

    def rodar(self) -> tuple[str, list[str]]:
        assert robo.aplicar(self.entrada) == 0
        comentario = [corpo["body"] for _, caminho, corpo, _ in self.escritas if caminho.endswith("/comments")]
        assert len(comentario) == 1
        return comentario[0], [caminho.removeprefix("/repos/") for _, caminho, _, _ in self.escritas]


def test_sem_o_aplicativo_o_robo_so_comenta_e_nunca_diz_verde_do_que_nao_fechou(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    falas = robo.as_falas()
    consertado = ({"id": "ruff", "estado": "consertado", "detalhe": ["a.py"]},)
    casos = (
        ({"conserto": True, "itens": consertado}, "robo.conserte", False, True),
        ({"conserto": True, "itens": consertado, "do_fork": False}, "robo.consertei-espera", True, False),
        ({"conserto": True, "itens": consertado, "app": "do-app"}, "robo.consertei", True, False),
        ({}, "robo.verde", False, True),
        ({"conclusao": "failure"}, "robo.inacabada", False, False),
        ({"conclusao": "cancelled"}, "robo.inacabada", False, False),
        ({"conclusao": "failure", "itens": ({"id": "sintaxe", "estado": "trava"},)}, "sintaxe", False, False),
        ({"conclusao": "action_required"}, "robo.espera", False, False),
    )
    for n, (como, fala, grava, liga) in enumerate(casos):
        github = _PullRequestDeMentira(tmp_path / str(n), monkeypatch, **como)
        corpo, caminhos = github.rodar()
        assert falas[fala] in corpo, como
        assert (falas["robo.verde"] in corpo) == (como.get("conclusao") is None and fala != "robo.conserte"), como
        assert (falas["robo.inacabada"] in corpo) == (fala == "robo.inacabada"), como
        assert any("/git/refs/heads/" in c for c in caminhos) == grava and ("/graphql" in caminhos) == liga, como
        com_o_app = {c for _, c, _, chave in github.escritas if chave == "do-app"}
        assert bool(com_o_app) == ("app" in como) and not any("/comments" in c for c in com_o_app)
    semana = (RAIZ / ".github/workflows/semana.yml").read_text(encoding="utf-8")
    passo = re.search(r"- id: app\n((?:        .*\n)+)", semana)
    assert passo and re.search(r"^        if: .+\n        continue-on-error: true$", passo[1], re.M)
    assert "if: steps.app.outputs.token != ''\n" in semana and "github.token" not in semana


def test_o_que_nao_veio_na_resposta_do_github_se_diz_nao_conferido_e_nunca_aprova(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    falas = robo.as_falas()
    monkeypatch.setattr(robo, "PAGINAS", 1)
    commit = {"sha": "c" * 40, "author": {"login": robo.DEPENDABOT}, "committer": {"login": robo.GRAVADO_PELO_GITHUB},
              "commit": {"verification": {"verified": True}, "committer": {"email": "noreply@github.com"},
                         "message": "updated-dependencies:\n- dependency-name: x\n  update-type: version-update:semver-minor\n"}}
    lib = {"filename": "pyproject.toml", "patch": "+x"}
    do_robo = {"autor": robo.DEPENDABOT, "arquivos": (lib,)}
    casos = (
        ({}, ""),
        ({"arquivos": ({"filename": "a.py", "status": "modified"},)}, "a.py: o trecho mudado"),
        ({"arquivos": ({"filename": "a.py", "status": "removed"},)}, ""),
        ({"arquivos": ({"filename": "a.py", "status": "renamed", "changes": 0},)}, ""),
        ({"arquivos": ({"filename": "a.py", "status": "added", "changes": 0, "sha": robo.ARQUIVO_VAZIO},)}, ""),
        ({"arquivos": ({"filename": "a.png", "status": "added", "changes": 0, "sha": "f" * 40},)}, "a.png: o trecho mudado"),
        ({"arquivos": ({"filename": "a.py", "status": "renamed", "changes": 3},)}, "a.py: o trecho mudado"),
        ({"arquivos": ({"filename": "a.py", "patch": "+x"},) * robo.POR_PAGINA}, "o resto da lista de arquivos"),
        ({**do_robo, "commits": (commit,)}, ""),
        ({**do_robo, "commits": ({**commit, "committer": None},)}, "cccccccccc: quem gravou"),
        ({**do_robo, "commits": ({**commit, "commit": {**commit["commit"], "verification": None}},)}, "cccccccccc: a assinatura"),
    )
    for n, (como, falta) in enumerate(casos):
        github = _PullRequestDeMentira(tmp_path / str(n), monkeypatch, **como)
        monkeypatch.setenv("AUTORIA_VEDADOS", LISTAS_DE_MENTIRA["AUTORIA_VEDADOS"])
        corpo, caminhos = github.rodar()
        assert (falas["robo.nao-conferido"] in corpo) == bool(falta) and falta in corpo, como
        assert (falas["robo.verde"] in corpo) == ("/graphql" in caminhos) == (not falta), como
        estado = [dado["state"] for _, caminho, dado, _ in github.escritas if "/statuses/" in caminho]
        assert estado == ["error" if falta and "commits" not in como else "success"], como


def test_a_aprovacao_que_chega_antes_do_verde_nao_deixa_o_pull_request_parado(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def revisao(quem="ana", estado="APPROVED", papel="MEMBER", sha="s" * 40):
        return {"user": {"login": quem}, "state": estado, "author_association": papel, "commit_id": sha}

    pronto = "Pull request Pull request is in clean status"
    casos = (
        ((revisao(),), pronto, True),
        ((revisao(estado="CHANGES_REQUESTED"), revisao()), pronto, True),
        ((revisao(), revisao(estado="COMMENTED")), pronto, True),
        ((), pronto, False),
        ((revisao(papel="NONE"),), pronto, False),
        ((revisao(quem="visitante"),), pronto, False),
        ((revisao(sha="velho"),), pronto, False),
        ((revisao(), revisao(estado="DISMISSED")), pronto, False),
        ((revisao(), revisao(quem="bia", estado="CHANGES_REQUESTED")), pronto, False),
        ((revisao(),), "Auto merge is not allowed for this repository", False),
    )
    for n, (revisoes, resposta, entra) in enumerate(casos):
        github = _PullRequestDeMentira(tmp_path / str(n), monkeypatch, app="do-app", revisoes=revisoes, resposta=resposta)
        github.rodar()
        entradas = [(corpo, chave) for _, caminho, corpo, chave in github.escritas if caminho.endswith("/pulls/5/merge")]
        assert entradas == ([({"merge_method": "squash", "sha": "s" * 40}, "do-fluxo")] if entra else []), casos[n]


def test_o_aviso_mostra_o_que_e_de_quem_mudou_e_so_conta_o_resto(monkeypatch: pytest.MonkeyPatch) -> None:
    falas = conferir.as_falas()
    outros = [f"SEM-USO\tsrc/velho.py:{n}\tresto" for n in range(60)]
    saida = "\n".join(["cabeçalho", "SEM-USO\tsrc/novo.py:7\tmeu", *outros, "71 sem uso"])
    monkeypatch.setattr(conferir, "rodar", lambda *_a, **_k: (1, saida))
    base = dict.fromkeys(conferir.tabela("conferencia.csv")[0], "") | {"id": "sem-uso", "momento": "pr", "comando": "x"}

    def detalhe(mudado: str, destino: str = "avisa") -> list[str]:
        volta = conferir.Volta("pr", sys.executable, tronco="abc", mudados=[mudado], sem_recibo=True)
        return conferir.conferir_uma({**base, "destino": destino}, volta, falas).detalhe

    assert detalhe("src/novo.py") == ["cabeçalho", "SEM-USO\tsrc/novo.py:7\tmeu", "71 sem uso",
                                      conferir.fala(falas, "fala.de-outros", n=60)]
    assert detalhe("src/outro.py") == saida.splitlines()[-25:] == detalhe("src/novo.py", "trava")


def test_a_mordida_fora_da_lista_que_o_provador_le_reprova_com_a_ficha_e_o_numero(tmp_path: Path) -> None:
    mordida = {"o_que": "a cura", "arquivo": "src/a.py", "de": "a = 1", "para": ""}
    dispensa = {"arquivo": "tests/unit/test_velho.py", "porque": "saiu"}
    pasta = tmp_path / "tests/mordidas"
    pasta.mkdir(parents=True)

    def conferida(ficha: object) -> tuple[int, str]:
        (pasta / "area.json").write_text(ficha if isinstance(ficha, str) else json.dumps(ficha), encoding="utf-8")
        feito = subprocess.run([sys.executable, str(RAIZ / "scripts/troca_de_area.py"), "fichas", "--raiz", str(tmp_path)],
                               capture_output=True, text=True, check=False)
        return feito.returncode, feito.stdout

    vazia = tmp_path / "vazia"
    vazia.mkdir()
    sem_nada = subprocess.run([sys.executable, str(RAIZ / "scripts/troca_de_area.py"), "fichas", "--raiz", str(vazia)],
                              capture_output=True, text=True, check=False)
    assert sem_nada.returncode == 1 and "nenhuma ficha a ler" in sem_nada.stdout, sem_nada.stdout
    certa = {"mordidas": [mordida], "nao_mordem": [dispensa], "teto_de_letras": {"valor": 1, "porque": "x"}}
    assert conferida(certa) == (0, "fichas: 1 lidas, 0 erradas\n")
    erradas = (
        ({**certa, "nao_mordem": [dispensa, {**mordida, "porque": "x"}]}, "nao_mordem #1: a mordida está fora"),
        ({**certa, "outra": [{"para": ""}]}, "outra #0: a mordida está fora"),
        ({**certa, "nao_mordem": [{"arquivo": "tests/unit/test_velho.py"}]}, "nao_mordem #0: a dispensa não diz"),
        ({**certa, "mordidas": [mordida, {"arquivo": "src/a.py", "de": "a"}]}, "mordidas #1: a mordida não traz para"),
        ([], "a ficha não é um mapa"),
        ("{", "a ficha não se lê"),
    )
    for ficha, dito in erradas:
        codigo, saida = conferida(ficha)
        assert codigo == 1 and saida.startswith("FICHA ERRADA tests/mordidas/area.json") and dito in saida, saida


FLUXOS = sorted((RAIZ / ".github" / "workflows").glob("*.yml"))


def test_toda_acao_de_fora_vem_presa_por_sha_e_o_lado_com_chave_nao_baixa_o_pull_request() -> None:
    soltas = [f"{f.name}: {m}" for f in FLUXOS for m in re.findall(r"^\s*(?:- )?uses:\s*(\S+)", f.read_text(encoding="utf-8"), re.M)
              if not m.startswith("./") and not re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", m)]
    assert not soltas
    chegada = (RAIZ / ".github/workflows/chegada.yml").read_text(encoding="utf-8")
    assert "permissions: {}" in chegada and "persist-credentials: false" in chegada
    assert "head.sha" not in chegada and "head.ref" not in chegada and "pull_request.head" not in chegada
    ambientes = {a["nome"]: a for a in configurar.carregar(RAIZ / ".github/repositorio.yml")["ambientes"]}
    assert ambientes["conserto"].get("ramos") == ["dev"] and not ambientes["conserto"].get("tags")
    for fluxo in FLUXOS:
        texto = fluxo.read_text(encoding="utf-8")
        assert "secrets: inherit" not in texto, fluxo.name
        for tarefa in re.split(r"\n  (?=[\w-]+:\n)", texto.split("\njobs:\n", 1)[-1]):
            assert "secrets.CONSERTO_CHAVE" not in tarefa or "\n    environment: conserto\n" in tarefa, fluxo.name
        for linha in texto.splitlines():
            if not re.search(r"\b(curl|wget)\b", linha):
                continue
            assert not re.search(r"\|\s*(sudo\s+)?(ba|z)?sh\b|\|\s*python", linha), f"{fluxo.name}: {linha.strip()}"
            if "raw.githubusercontent.com" in linha:
                assert re.search(r"/[0-9a-f]{40}/", linha) and "sha256sum -c" in texto, fluxo.name
    enxuto = (RAIZ / ".github/workflows/enxuto.yml").read_text(encoding="utf-8")
    assert 'git show "$BASE:scripts/enxuto.py"' in enxuto and "\npermissions:\n  contents: read\n" in enxuto
    assert enxuto.index("sha256sum -c") < enxuto.index('python3 "$RUNNER_TEMP/enxuto.py"')
    assert re.search(r'"repos/Hefesto-Team/hefesto-dualsense4unix/git/blobs/\$ENXUTO_BLOB" > "\$RUNNER_TEMP/enxuto.py"\n +echo '
                     r'"\$ENXUTO_SOMA  \$RUNNER_TEMP/enxuto.py" \| sha256sum -c - \|\| \{ [^\n]+; exit 1; \}\n', enxuto)


def test_o_pull_request_no_github_roda_so_o_enxuto_e_nenhuma_fila_de_merge() -> None:
    import yaml

    fluxos = {f.name: yaml.safe_load(f.read_text(encoding="utf-8")) for f in FLUXOS}
    por_gatilho: dict[str, set[str]] = {}
    for nome, fluxo in fluxos.items():
        gatilhos = fluxo.get("on", fluxo.get(True))
        for gatilho in [gatilhos] if isinstance(gatilhos, str) else gatilhos:
            por_gatilho.setdefault(gatilho, set()).add(nome)
    assert por_gatilho["pull_request"] == {"enxuto.yml"} and por_gatilho["pull_request_target"] == {"chegada.yml"}
    assert not por_gatilho.keys() & {"merge_group", "workflow_run", "pull_request_review", "issue_comment"}
    for nome in ("enxuto.yml", "chegada.yml"):
        for tarefa in fluxos[nome]["jobs"].values():
            passos = "\n".join(f"{p.get('uses', '')} {p.get('run', '')}" for p in tarefa["steps"])
            assert "uses" not in tarefa, nome
            assert not re.search(r"conferir\.py|portoes\.sh|rodar-a-suite|pytest|dependency-review", passos), nome
    dados = configurar.carregar(RAIZ / ".github/repositorio.yml")
    do_enxuto = [tarefa["name"] for tarefa in fluxos["enxuto.yml"]["jobs"].values()]
    regras = [*dados["rulesets"], *(r for e in dados["etapas"] for r in e.get("rulesets", {}).values())]
    assert [r["checks"] for r in regras if "checks" in r] == [do_enxuto] * 2
    assert not any("fila" in r for r in regras)


def test_o_conserto_do_commit_por_caminho_chega_aos_dois_indices(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    chamadas = []
    (tmp_path / "index.lock").write_text("", encoding="utf-8")
    monkeypatch.setattr(conferir, "git", lambda *a, **k: str(tmp_path))
    monkeypatch.setattr(conferir.subprocess, "run", lambda comando, **k: chamadas.append((comando, k.get("env", {}).get("GIT_INDEX_FILE"))))
    monkeypatch.setenv("GIT_INDEX_FILE", str(tmp_path / "next-index-1.lock"))
    conferir.no_indice(["a.py"])
    assert chamadas == [(["git", "add", "--", "a.py"], None), (["git", "add", "--", "a.py"], str(tmp_path / "index.lock"))]
    chamadas.clear()
    monkeypatch.delenv("GIT_INDEX_FILE")
    conferir.no_indice(["a.py"])
    conferir.no_indice([])
    assert len(chamadas) == 1


creditos = _carregar("ci/creditos")
configurar = _carregar("github/aplicar")


def test_o_credito_lista_gente_por_ordem_alfabetica_sem_robo_sem_endereco_e_sem_quem_ja_esta_no_leiame():
    def pr(numero, nome, tipo="User", entrou="2026-12-20T10:00:00Z"):
        return {"number": numero, "merged_at": entrou, "user": {"login": nome, "type": tipo, "email": "a@b.cc"}}

    prs = [pr(9, "zeta"), pr(7, "Ana"), pr(3, "zeta"), pr(4, "dependabot[bot]", "Bot"), pr(5, "hefesto-conserto[bot]"),
           pr(6, "fechado", entrou=None), pr(8, "DaCasa"), pr(2, "antiga", entrou="2026-11-01T00:00:00Z")]
    gente = creditos.humanos(prs, fora={"dacasa"})
    assert list(gente) == ["Ana", "antiga", "zeta"] and gente["zeta"] == [3, 9]
    assert list(creditos.humanos(prs, "2026-12-01T00:00:00Z", fora={"dacasa"})) == ["Ana", "zeta"]
    assert list(creditos.humanos(prs, '{"message":"Not Found"}', fora={"dacasa"})) == ["Ana", "antiga", "zeta"]
    falas = robo.as_falas()
    texto = creditos.o_arquivo("dono/projeto", gente, falas)
    assert "- [zeta](https://github.com/zeta): [#3](https://github.com/dono/projeto/pull/3), [#9](" in texto
    assert "@" not in texto and "bot" not in texto and "DaCasa" not in texto
    assert creditos.as_notas("dono/projeto", {}, falas) == ""
    assert falas["robo.creditos-na-versao"] in creditos.as_notas("dono/projeto", gente, falas)
    assert (RAIZ / creditos.ARQUIVO).read_text(encoding="utf-8").startswith(f"# {falas['robo.creditos-titulo']}\n")
    assert creditos.ARQUIVO in robo.GERADOS and creditos.ARQUIVO in (RAIZ / "README.md").read_text(encoding="utf-8")


class _GitHubDeMentira:
    def __init__(self):
        self.escritas = []

    def ler(self, caminho, aceita=(200,)):
        return 200, {"default_branch": "dev", "allow_squash_merge": True, "login": "ninguém"}

    def escrever(self, metodo, caminho, corpo=None):
        self.escritas.append((metodo, caminho))


def _com_a_fila() -> dict:
    dados = configurar.carregar(RAIZ / ".github/repositorio.yml")
    do_dev, do_main = (r["nome"] for r in dados["rulesets"] if "checks" in r)
    dados["etapas"] = [
        {"nome": "outra", "depois_de": "x", "rulesets": {
            do_dev: {"checks": ["Outra"], "revisão": {"metodos": ["squash"]}}, do_main: {"checks": ["Outra"]}}},
        {"nome": "fila", "depois_de": "x", "com": ["outra"], "rulesets": {do_dev: {"fila": {"metodo": "squash"}}}},
        {"nome": "passe", "depois_de": "x", "com": ["outra"], "rulesets": {do_dev: {"excecao_do_aplicativo": "x"}}}]
    return dados


def test_a_configuracao_do_github_so_mostra_por_padrao_e_exigencia_nova_so_entra_pela_etapa_pedida():
    dados = configurar.carregar(RAIZ / ".github/repositorio.yml")
    do_dev = "O que entra no dev passa pelos checks e pela revisão"
    regra = {r["nome"]: r for r in dados["rulesets"]}
    assert regra[do_dev]["checks"] == ["Conserta o que pesa e informa o resto"] and "fila" not in regra[do_dev]
    assert all("excecao_do_aplicativo" not in r for r in dados["rulesets"])
    com = {r["nome"]: r for r in configurar.com_as_etapas(_com_a_fila(), ["fila"])["rulesets"]}
    assert regra[do_dev]["checks"] == ["Conserta o que pesa e informa o resto"]
    assert com[do_dev]["checks"] == ["Outra"]
    corpo = {r["type"]: r.get("parameters") for r in configurar.corpo_do_ruleset(com[do_dev])["rules"]}
    assert corpo["merge_queue"]["merge_method"] == "SQUASH" and corpo["pull_request"]["allowed_merge_methods"] == ["squash"]
    assert corpo["pull_request"]["required_approving_review_count"] == 1 and corpo["pull_request"]["require_last_push_approval"]
    assinada = {r["nome"]: r for r in configurar.com_as_etapas(dados, ["assinatura-pelo-aplicativo"])["rulesets"]}
    passe = configurar.corpo_do_ruleset(assinada["A história do dev vem assinada"], 77)["bypass_actors"]
    assert passe == [{"actor_id": 77, "actor_type": "Integration", "bypass_mode": "pull_request"}]
    assert configurar.corpo_do_ruleset(regra["A história do dev vem assinada"])["bypass_actors"] == []
    with pytest.raises(SystemExit):
        configurar.com_as_etapas(dados, ["etapa-que-não-existe"])
    assert dados["ações"] == {"permissao_do_fluxo": "leitura", "fluxo_aprova_pr": False, "aprovacao_de_fork": "todos_de_fora"}
    mentira = _GitHubDeMentira()
    assert configurar.principal(["--repo", "Hefesto-Team/x", "--so", "configuração", "--detalhe", os.devnull], gh=mentira) == 1
    assert mentira.escritas == []
    assert configurar.principal(["--repo", "Hefesto-Team/x", "--so", "configuração", "--valer", "--detalhe", os.devnull],
                                gh=mentira) == 2 and mentira.escritas == []


class _RulesetsDeMentira:
    def __init__(self, etapas: list[str]):
        dados = configurar.com_as_etapas(_com_a_fila(), etapas)
        self.reais = {n: configurar.corpo_do_ruleset(r, 77 if r.get("excecao_do_aplicativo") else None)
                      for n, r in enumerate(dados["rulesets"], 1)}
        self.escritas = []

    def ler(self, caminho, aceita=(200,)):
        if caminho.endswith("/rulesets?includes_parents=false"):
            return 200, [{"name": r["name"], "id": n} for n, r in self.reais.items()]
        if "/rulesets/" in caminho:
            return 200, self.reais[int(caminho.rsplit("/", 1)[1])]
        return 200, {"id": 77, "login": configurar.CONTA_DA_CASA}

    def escrever(self, metodo, caminho, corpo=None):
        self.escritas.append((metodo, caminho))
        self.reais[int(caminho.rsplit("/", 1)[1])] = corpo


def test_a_etapa_que_o_github_ja_tem_nao_se_desfaz_calada_e_a_configuracao_se_repete_e_volta_atras(tmp_path: Path):
    arquivo = tmp_path / "repositorio.yml"
    arquivo.write_text(json.dumps(_com_a_fila()), encoding="utf-8")
    base = ["--repo", "Hefesto-Team/x", "--so", "rulesets", "--detalhe", str(tmp_path / "detalhe"),
            "--arquivo", str(arquivo), "--tags-de", str(RAIZ)]
    gh = _RulesetsDeMentira(["fila"])
    assert configurar.principal(base, gh=gh) == 1
    assert "etapa ligada no GitHub e fora deste comando: fila" in (tmp_path / "detalhe").read_text(encoding="utf-8")
    assert configurar.principal([*base, "--valer"], gh=gh) == 2 and gh.escritas == []
    assert configurar.principal([*base, "--valer", "--etapa", "fila"], gh=gh) == 0 and gh.escritas == []
    assert configurar.principal([*base, "--valer", "--desligar", "fila"], gh=gh) == 0 and len(gh.escritas) == 2
    assert configurar.principal([*base, "--valer"], gh=gh) == 0 and len(gh.escritas) == 2
    assert configurar.principal(base, gh=gh) == 0
    assert configurar.principal([*base, "--valer", "--etapa", "outra"], gh=gh) == 0 and len(gh.escritas) == 4
    assert configurar.principal([*base, "--valer", "--etapa", "outra"], gh=gh) == 0 and len(gh.escritas) == 4
    duas = _RulesetsDeMentira(["fila", "passe"])
    contexto = configurar.Contexto(duas, "Hefesto-Team/x", _com_a_fila())
    assert configurar.etapas_ligadas(contexto, contexto.dados, ["fila"]) == ["passe"]
    assert configurar.etapas_ligadas(contexto, contexto.dados, ["fila", "passe"]) == []


def test_a_extensao_nasce_com_o_fluxo_do_projeto_e_a_que_ja_existe_o_recebe_por_roteiro(tmp_path: Path):
    kit = RAIZ / "src/hefesto_dualsense4unix/mods/kit"
    levar = _carregar("ci/extensao")
    pasta = tmp_path / "hefesto-mod-prova"
    pasta.mkdir()
    assert levar.principal([str(pasta)]) == 1
    (pasta / "hefesto-mod.json").write_text("{}", encoding="utf-8")
    assert levar.principal([str(pasta)]) == 0 and not (pasta / ".github").exists()
    assert levar.principal(["--valer", str(pasta)]) == 0 and levar.o_que_muda(pasta) == []
    assert not (pasta / "hefesto_mod.py").exists()
    (pasta / "hefesto_mod.py").write_text("VERSAO_DO_KIT = 1\n", encoding="utf-8")
    assert levar.principal(["--valer", str(pasta)]) == 0
    assert (pasta / "hefesto_mod.py").read_bytes() == (kit / "hefesto_mod.py").read_bytes()
    fluxo = (pasta / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert fluxo == (kit / "molde/ci.yml.molde").read_text(encoding="utf-8") and not levar.fluxo_proprio(pasta)
    (pasta / ".github/workflows/ci.yml").write_text("name: da extensão\n", encoding="utf-8")
    assert levar.fluxo_proprio(pasta) and levar.principal(["--valer", str(pasta)]) == 0
    assert (pasta / ".github/workflows/ci.yml").read_text(encoding="utf-8") == "name: da extensão\n"
    assert "schedule:" in fluxo and "workflow_dispatch:" in fluxo
    assert "uses: Hefesto-Team/hefesto-dualsense4unix/.github/workflows/extensao.yml@" in fluxo
    assert "contents: read" in fluxo and "write" not in fluxo and "secrets" not in fluxo
    do_projeto = (RAIZ / ".github/workflows/extensao.yml").read_text(encoding="utf-8")
    assert "workflow_call" in do_projeto and "python -m pytest" in do_projeto
    assert "unprivileged_userns=0 || true" in do_projeto
    assert 0 < do_projeto.find("run: python -m hefesto_dualsense4unix.interface.gerar") < do_projeto.find("-m pytest\n")
    assert "-- libhidapi-hidraw0 bubblewrap $" in do_projeto and " typer evdev pydualsense $" in do_projeto
    assert not re.search(r"secrets\.|github\.token|write|curl|wget", do_projeto)
    assert "repository: Hefesto-Team/hefesto-dualsense4unix" in do_projeto and "HEFESTO_DO_MINIMO=" in do_projeto
    assert "PYTHONPATH: ${{ github.workspace }}/hefesto/src" in do_projeto
    assert "hefesto/scripts/conferir_as_extensoes.py mod\n" in do_projeto and "path: mod\n" in do_projeto
    assert do_projeto.count("working-directory: mod\n") == 2 and 'open("mod/hefesto-mod.json"' in do_projeto
    assert "continue-on-error: ${{ !inputs.conferidor-trava }}" in do_projeto
    assert not re.search(r"run:[^\n]*\$\{\{|^\s+(sudo|python3?|git|printf) [^\n]*\$\{\{", do_projeto, re.M)


@pytest.mark.parametrize(("titulo", "corpo", "lingua"), [
    ("fix(som): corrige el volumen", "Este cambio arregla el volumen cuando el mando se conecta por cable. También añade una prueba.", "es"),
    ("Fix the volume", "The volume was wrong when the controller is on cable.", "en"),
    ("Corrige le volume", "Cette modification corrige le volume quand la manette est dans le port. Les tests sont verts.", "en"),
    ("修复音量", "这个更改修复了控制器的音量", "en"),
    ("Korjaa volyymi", "Tämä muutos korjaa volyymin kun ohjain liitetään kaapelilla. Lisäsin myös testin joka varmistaa sen "
     "arvo pysyy samana vaikka ohjain irrotetaan ja kytketään uudelleen toiseen porttiin koneen ollessa käynnissä", "en"),
    ("Conserta o volume", "O volume estava errado quando o controle entra pelo cabo.", "pt"),
    ("typo", None, "pt"),
])
def test_o_robo_fala_primeiro_a_lingua_de_quem_enviou(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, titulo: str, corpo: str | None, lingua: str) -> None:
    modelo = (RAIZ / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8").replace("- [ ]", "- [x]")
    github = _PullRequestDeMentira(tmp_path, monkeypatch, conclusao="action_required")
    for escrito in (corpo, f"{modelo}\n{corpo or ''}"):
        github.pr.update(title=titulo, body=escrito)
        github.escritas.clear()
        dito = github.rodar()[0]
        na_frente, *recolhidas = dito.split("<details>")
        assert robo.as_falas(lingua)["robo.espera"] in na_frente and dito.count(robo.MARCA) == 1
        assert len(recolhidas) == 2 and all(
            robo.as_falas(outra)["robo.espera"] in "".join(recolhidas) for outra in {"pt", "en", "es"} - {lingua})
    monkeypatch.setattr(robo, "TETO_DO_COMENTARIO", 10)
    github.escritas.clear()
    assert github.rodar()[0] == na_frente.strip()
    chegada = (RAIZ / ".github/workflows/chegada.yml").read_text(encoding="utf-8")
    assert "\n            .github/PULL_REQUEST_TEMPLATE.md\n" in chegada


def test_o_robo_so_fala_a_lingua_que_tem_coluna_de_mensagem(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lista = tmp_path / "docs/data/linguas.toml"
    lista.parent.mkdir(parents=True)
    lista.write_text((RAIZ / "docs/data/linguas.toml").read_text(encoding="utf-8")
                     + '\n[[lingua]]\nsigla = "fr"\nnome = "Français"\n', encoding="utf-8")
    monkeypatch.setattr(robo, "RAIZ", tmp_path)
    assert list(robo.as_linguas()) == ["pt", "en", "es"]


def test_a_linha_das_linguas_nao_vira_a_descricao_da_pagina() -> None:
    texto = "[Português](A.md) · [English](A.en.md) · [Español](A.es.md)\n\n# A\n\nO que a página diz.\n"
    assert _gerador_da_wiki().primeira_frase(texto) == "O que a página diz."


def test_o_robo_carrega_no_python_que_nao_tem_o_tomllib(monkeypatch: pytest.MonkeyPatch) -> None:
    de_fora = SimpleNamespace(loads=lambda texto: {})
    monkeypatch.setitem(sys.modules, "tomllib", None)
    monkeypatch.setitem(sys.modules, "tomli", de_fora)
    spec = importlib.util.spec_from_file_location("robo_sem_o_tomllib", RAIZ / "scripts/ci/robo.py")
    modulo = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "robo_sem_o_tomllib", modulo)
    spec.loader.exec_module(modulo)
    assert modulo.tomllib is de_fora
