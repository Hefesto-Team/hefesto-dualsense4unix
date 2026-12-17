import re
import subprocess
from pathlib import Path

import pytest
from packaging.version import Version

tomllib = pytest.importorskip("tomllib")

RAIZ = Path(__file__).resolve().parents[2]
LIB = RAIZ / "scripts" / "lib" / "saude_da_venv.sh"
INSTALL = RAIZ / "install.sh"
LINHA = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;]+)")
PEDIDO = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:>=\s*([^\s;,]+))?")


def _canonico(nome: str) -> str:
    return re.sub(r"[-_.]+", "-", nome).lower()


def _trava() -> dict[str, list[str]]:
    achadas: dict[str, list[str]] = {}
    for linha in (RAIZ / "travas-python.txt").read_text(encoding="utf-8").splitlines():
        casou = LINHA.match(linha.strip())
        if casou:
            achadas.setdefault(_canonico(casou.group(1)), []).append(casou.group(2))
    return achadas


def _pedidos() -> list[str]:
    projeto = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    extras = projeto["optional-dependencies"]
    return [*projeto["dependencies"], *extras["emulation"], *extras["cosmic"]]


def _nome(pedido: str) -> str:
    casou = PEDIDO.match(pedido)
    assert casou, pedido
    return _canonico(casou.group(1))


def test_toda_dependencia_de_execucao_esta_travada() -> None:
    trava = _trava()
    faltam = [p for p in _pedidos() if _nome(p) not in trava]
    assert faltam == []


def test_toda_linha_da_trava_e_nome_igual_a_versao() -> None:
    linhas = [
        linha.strip()
        for linha in (RAIZ / "travas-python.txt").read_text(encoding="utf-8").splitlines()
        if linha.strip() and not linha.lstrip().startswith("#")
    ]
    assert linhas
    assert [linha for linha in linhas if not LINHA.match(linha)] == []


def test_a_trava_nao_fica_abaixo_de_nenhum_piso() -> None:
    trava = _trava()
    pisos = [
        linha.strip()
        for linha in (RAIZ / "constraints.txt").read_text(encoding="utf-8").splitlines()
        if linha.strip() and not linha.startswith("#")
    ]
    for pedido in [*pisos, *_pedidos()]:
        casou = PEDIDO.match(pedido)
        assert casou, pedido
        if not casou.group(2):
            continue
        for versao in trava.get(_canonico(casou.group(1)), []):
            assert Version(versao) >= Version(casou.group(2)), pedido


def _rodar(tmp_path: Path, nasceu: str) -> str:
    chamadas = tmp_path / "chamadas.txt"
    pip = tmp_path / "pip"
    pip.write_text(f'#!/usr/bin/env bash\nprintf "%s\\n" "$*" >> "{chamadas}"\n', encoding="utf-8")
    pip.chmod(0o755)
    travas = tmp_path / "travas.txt"
    travas.write_text("rich==15.0.0\n", encoding="utf-8")
    subprocess.run(
        ["bash", "-c", f'source "{LIB}"; instalar_as_travas "{pip}" "{travas}" {nasceu} '
                       f'"{tmp_path / "registro.log"}"'],
        check=True, timeout=30)
    return chamadas.read_text(encoding="utf-8") if chamadas.exists() else ""


def test_a_venv_que_nasceu_recebe_a_trava_sem_resolver_de_novo(tmp_path: Path) -> None:
    chamada = _rodar(tmp_path, "1")
    assert "--no-deps -r" in chamada and "travas.txt" in chamada


def test_a_venv_que_ja_existia_nao_e_rebaixada(tmp_path: Path) -> None:
    assert _rodar(tmp_path, "0") == ""


def _trecho(comeca: str, acaba: str, inclui_o_fim: bool) -> str:
    linhas = INSTALL.read_text(encoding="utf-8").splitlines()
    inicio = next(i for i, linha in enumerate(linhas) if linha.startswith(comeca))
    fim = next(i for i in range(inicio + 1, len(linhas)) if linhas[i].startswith(acaba))
    return "\n".join(linhas[inicio:fim + (1 if inclui_o_fim else 0)])


def _instalar(pasta: Path, ensaio: str, venv: str) -> tuple[str, str]:
    raiz = pasta / "raiz"
    raiz.mkdir(parents=True)
    (raiz / "travas-python.txt").write_text("rich==15.0.0\n", encoding="utf-8")
    da_venv = pasta / "venv"
    chamadas = pasta / "chamadas.txt"
    molde = f'#!/usr/bin/env bash\nprintf "%s\\n" "$*" >> "{chamadas}"\n'
    python = pasta / "python"
    python.write_text(
        f'#!/usr/bin/env bash\n[[ "$2" == venv ]] || exit 0\nmkdir -p "$4/bin"\n'
        f"cat > \"$4/bin/pip\" <<'FIM'\n{molde}FIM\nchmod +x \"$4/bin/pip\"\n", encoding="utf-8")
    python.chmod(0o755)
    if venv != "ausente":
        (da_venv / "bin").mkdir(parents=True)
        (da_venv / "bin" / "pip").write_text(molde, encoding="utf-8")
        (da_venv / "bin" / "pip").chmod(0o755)
    doente = "printf 'doente\\n'; return 0" if venv == "doente" else "return 1"
    roteiro = "\n".join([
        "set -euo pipefail",
        f'source "{LIB}"',
        f"venv_doente() {{ {doente}; }}",
        "venv_fora_do_sistema() { return 1; }",
        '_faria() { printf "FARIA %s\\n" "$*"; }',
        'warn() { printf "AVISO %s\\n" "$*"; }',
        "die() { exit 9; }",
        "run_pkg() { return 0; }",
        f'DRY_RUN={ensaio} ROOT_DIR="{raiz}" VENV_DIR="{da_venv}" _VENV_PYTHON="{python}"',
        f'_ESTADO_DO_INSTALL="{pasta}"',
        _trecho("_VENV_NASCEU=0", 'if [[ "${DRY_RUN:-0}" -ne 1 && -f', False),
        _trecho('if [[ "${_VENV_NASCEU}" -eq 1', "fi", True),
    ])
    feito = subprocess.run(["bash", "-c", roteiro], check=True, timeout=30, capture_output=True, text=True)
    return feito.stdout, chamadas.read_text(encoding="utf-8") if chamadas.exists() else ""


@pytest.mark.parametrize(("venv", "trava"), [("ausente", True), ("doente", True), ("sadia", False)])
def test_o_install_so_trava_a_venv_que_nasce(tmp_path: Path, venv: str, trava: bool) -> None:
    dito, chamada = _instalar(tmp_path / "ensaio", "1", venv)
    assert ("as versões travadas" in dito) is trava
    assert chamada == ""
    _, chamada = _instalar(tmp_path / "de-verdade", "0", venv)
    assert ("--no-deps -r" in chamada) is trava


REGISTROS = RAIZ / "tests" / "fixtures" / "registro_do_pip"


@pytest.mark.parametrize(("registro", "causa"), [
    ("rede_nas_dependencias_de_construcao.txt", "rede"),
    ("rede_com_o_endereco_do_objeto.txt", "rede"),
    ("falta_o_compilador.txt", "compilacao"),
    ("rede_que_volta_e_falta_o_compilador.txt", "compilacao"),
    ("conflito.txt", "conflito"),
])
def test_a_causa_do_pip_e_a_do_registro(registro: str, causa: str) -> None:
    roteiro = f'{_trecho("_pip_a_causa() {", "}", True)}\n_pip_a_causa "{REGISTROS / registro}"'
    feito = subprocess.run(["bash", "-c", roteiro], check=True, timeout=30, capture_output=True, text=True)
    assert feito.stdout.strip() == causa
