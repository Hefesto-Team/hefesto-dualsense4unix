"""D-1911-A-MUDANCA-FEITA-A-MAO-SOBE-EM-MINUTOS: cada régua roda uma vez no gancho do commit."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

RAIZ = Path(__file__).resolve().parents[2]
GANCHO = RAIZ / "scripts" / "hooks" / "pre-commit"
CONFIG = RAIZ / ".pre-commit-config.yaml"
REGUAS = {
    "mapa-de-canais-publicado": "gerar-mapa.py",
    "contrato-ipc-publicado": "gerar-contrato-ipc.py",
    "citacoes-de-linha-abrem": "validar-citacoes-de-linha.py",
}
ESPIA = (
    "import os, sys\n"
    "open(os.environ['LOG_DO_GANCHO'], 'a').write(os.path.basename(sys.argv[0]) + '\\n')\n"
    "sys.exit(int(os.environ.get('FALHA_' + os.path.basename(sys.argv[0]), '0')))\n"
)


def _pre_commit() -> str:
    achado = shutil.which("pre-commit") or str(Path(sys.executable).parent / "pre-commit")
    if not Path(achado).is_file():
        pytest.skip("o framework pre-commit não está nesta máquina")
    return achado


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=repo,
                   check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Um repositório com as três réguas trocadas por espiãs, no gancho e no framework."""
    raiz = tmp_path / "r"
    (raiz / "scripts/hooks").mkdir(parents=True)
    (raiz / "docs").mkdir()
    shutil.copy2(GANCHO, raiz / "scripts/hooks/pre-commit")
    (raiz / "docs/specs.html").write_text("<html></html>\n", encoding="utf-8")
    (raiz / "scripts/check_paridade_transporte.py").write_text(
        'SPECS_RELATIVO = "docs/specs.html"\n', encoding="utf-8")
    ganchos = []
    for id_, script in REGUAS.items():
        (raiz / "scripts" / script).write_text(ESPIA, encoding="utf-8")
        ganchos.append({"id": id_, "name": id_, "entry": f"python3 scripts/{script} --check",
                        "language": "system", "pass_filenames": False, "always_run": True})
    (raiz / ".pre-commit-config.yaml").write_text(
        yaml.safe_dump({"repos": [{"repo": "local", "hooks": ganchos}]}), encoding="utf-8")
    subprocess.run(["git", "init", "-q", "-b", "dev"], cwd=raiz, check=True)
    _git(raiz, "add", "-A")
    _git(raiz, "commit", "-q", "-m", "base", "--no-verify")
    return raiz


def _gancho(repo: Path, tmp_path: Path, **ambiente: str) -> tuple[int, list[str]]:
    log = tmp_path / "chamadas.log"
    log.write_text("", encoding="utf-8")
    env = {
        **os.environ, "LOG_DO_GANCHO": str(log), "HEFESTO_PRE_COMMIT": _pre_commit(),
        "PRE_COMMIT_HOME": str(tmp_path / "pc"), "SKIP": "", **ambiente,
    }
    feito = subprocess.run(["bash", str(repo / "scripts/hooks/pre-commit")], cwd=repo, env=env,
                           capture_output=True, text=True, check=False)
    return feito.returncode, sorted(log.read_text(encoding="utf-8").split())


def test_cada_regua_aparece_uma_vez(repo: Path, tmp_path: Path) -> None:
    rc, chamadas = _gancho(repo, tmp_path)
    assert rc == 0
    assert chamadas == sorted(REGUAS.values())


def test_o_gancho_sem_o_skip_chama_cada_regua_duas_vezes(repo: Path, tmp_path: Path) -> None:
    texto = (repo / "scripts/hooks/pre-commit").read_text(encoding="utf-8")
    (repo / "scripts/hooks/pre-commit").write_text(
        texto.replace('SKIP="${SKIP:+$SKIP,}$pulados" ', ""), encoding="utf-8")
    rc, chamadas = _gancho(repo, tmp_path)
    assert rc == 0
    assert chamadas == sorted(2 * list(REGUAS.values()))


@pytest.mark.parametrize("script", ["validar-citacoes-de-linha.py", "gerar-contrato-ipc.py"])
def test_a_regua_que_reprova_ainda_barra_o_commit(repo: Path, tmp_path: Path, script: str) -> None:
    rc, chamadas = _gancho(repo, tmp_path, **{f"FALHA_{script}": "1"})
    assert rc == 1
    assert chamadas.count(script) == 1


def test_o_mapa_que_nao_fecha_depois_da_cura_barra_o_commit(repo: Path, tmp_path: Path) -> None:
    rc, chamadas = _gancho(repo, tmp_path, **{"FALHA_gerar-mapa.py": "1"})
    assert rc == 1
    assert chamadas.count("gerar-mapa.py") == 3


def test_o_gancho_liga_o_anonimato_do_indice_so_para_o_framework() -> None:
    texto = GANCHO.read_text(encoding="utf-8")
    assert 'HEFESTO_ANONIMATO_DO_INDICE=1 SKIP="${SKIP:+$SKIP,}$pulados" "$PRE_COMMIT" run' in texto
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    ganchos = {h["id"]: h for r in config["repos"] for h in r["hooks"]}
    assert ganchos["anonimato"]["pass_filenames"] is False


MORDIDAS_DE_ENTRADA_ESTREITA = (
    "quatro-respostas-morde", "docstring-longa-morde", "texto-enxuto-morde",
    "portoes-lentos-rapidos",
)
AMPLAS = ("src/**", "tests/**", "scripts/**", "docs/data/**")


def _entradas_da_tabela() -> dict[str, list[str]]:
    texto = (RAIZ / "scripts" / "portoes.sh").read_text(encoding="utf-8")
    corpo = texto[texto.index("cat <<'TABELA'"):texto.index("\nTABELA\n")]
    campos = (linha.split("|") for linha in corpo.splitlines() if linha.startswith("rapido|"))
    return {c[1]: c[4].split() for c in campos if len(c) > 4}


@pytest.mark.parametrize("id_", MORDIDAS_DE_ENTRADA_ESTREITA)
def test_a_mordida_so_se_repete_pelo_que_le(id_: str) -> None:
    entradas = _entradas_da_tabela()[id_]
    assert not [e for e in entradas if e in AMPLAS], (
        f"{id_}: a quinta coluna lê a árvore inteira; as asserções sobre a árvore de verdade moram "
        "no portão irmão, e a mordida declara só o script, o teste e o que lê"
    )
