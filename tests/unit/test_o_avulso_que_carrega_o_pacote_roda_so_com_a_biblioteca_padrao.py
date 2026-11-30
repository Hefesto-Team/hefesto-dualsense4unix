"""O avulso que carrega o pacote roda no ``python3`` do sistema, só com a biblioteca padrão.

O ``cura_por_estrada.py``, o ``steam_launch_options.py`` e os outros avulsos põem ``src/`` no
``sys.path`` e carregam módulos de ``integrations`` como pacote; o ``doctor.sh`` faz o mesmo por
``python3 -c`` e ``python3 -``. O modo do ``logger_do_avulso`` é do processo, e não do
``__package__`` do módulo: carregado como pacote dentro de um processo avulso, ele segue sem o
``structlog``. Dentro do produto (o ``pytest`` aqui), o logger é o do dono.
"""

from __future__ import annotations

import ast
import shutil
import subprocess
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import logger_do_avulso
from tests.unit.test_o_uninstall_nao_deixa_rastro import SISTEMA

INTEGRACOES = Path(logger_do_avulso.__file__).resolve().parent
SRC = INTEGRACOES.parents[1]

_RECUSA = (
    "import os, runpy, sys\n"
    "PASTA = {pasta!r}\n"
    "class _Recusa:\n"
    "    def find_spec(self, nome, path=None, target=None):\n"
    "        topo = nome.partition('.')[0]\n"
    "        if (topo in sys.stdlib_module_names or topo.startswith('_')\n"
    "                or topo == 'hefesto_dualsense4unix'\n"
    "                or os.path.isfile(os.path.join(PASTA, topo + '.py'))):\n"
    "            return None\n"
    "        sys.stderr.write(f'recusado: {{nome}}\\n')\n"
    "        raise ImportError(f'fora da biblioteca padrão: {{nome}}')\n"
    "sys.meta_path.insert(0, _Recusa())\n"
)


def _avulsos_que_carregam_o_pacote() -> list[str]:
    """Os módulos de ``integrations`` que rodam como script e põem ``src/`` no ``sys.path``."""
    achados: list[str] = []
    for arquivo in sorted(INTEGRACOES.glob("*.py")):
        fonte = arquivo.read_text(encoding="utf-8")
        if 'if __name__ == "__main__"' in fonte and "sys.path.insert" in fonte:
            achados.append(arquivo.stem)
    return achados


def _pedem_o_logger_ao_adaptador() -> list[str]:
    """Os módulos de ``integrations`` que importam o ``get_logger`` do ``logger_do_avulso``."""
    achados: list[str] = []
    for arquivo in sorted(INTEGRACOES.glob("*.py")):
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        if any(
            isinstance(no, ast.ImportFrom) and no.module == "logger_do_avulso"
            for no in ast.walk(arvore)
        ):
            achados.append(arquivo.stem)
    return achados


AVULSOS = _avulsos_que_carregam_o_pacote()
DO_ADAPTADOR = _pedem_o_logger_ao_adaptador()


def _python_do_sistema() -> str:
    py = shutil.which("python3", path=SISTEMA)
    if py is None:
        pytest.skip("sem python3 no sistema")
    return py


def _ambiente(lar: Path) -> dict[str, str]:
    return {"HOME": str(lar), "XDG_CONFIG_HOME": str(lar / ".config"),
            "XDG_STATE_HOME": str(lar / ".local/state"),
            "XDG_DATA_HOME": str(lar / ".local/share"), "PATH": SISTEMA,
            "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1"}


def test_as_listas_saem_do_codigo() -> None:
    assert {"cura_por_estrada", "steam_launch_options", "opcoes_por_jogo",
            "steam_input_ponte", "proton_pin"} <= set(AVULSOS)
    assert {"steam_em_caixa", "api_de_entrada", "ficha_declarada",
            "a_roupa_do_jogo"} <= set(DO_ADAPTADOR)


@pytest.mark.parametrize("por_atalho", [False, True], ids=["caminho-real", "por-atalho"])
@pytest.mark.parametrize("avulso", AVULSOS)
def test_o_avulso_sobe_como_script_so_com_a_biblioteca_padrao(
    avulso: str, por_atalho: bool, tmp_path: Path
) -> None:
    """Pelo caminho real ou por atalho até o ``src/``, o script nunca pede o ``structlog``."""
    pasta = _atalho_ate_o_src(tmp_path) if por_atalho else INTEGRACOES
    script = pasta / f"{avulso}.py"
    recusa = tmp_path / "recusa.py"
    recusa.write_text(
        _RECUSA.format(pasta=str(INTEGRACOES))
        + "sys.argv = [sys.argv[1], '--help']\n"
        + "sys.path.insert(0, os.path.dirname(sys.argv[0]))\n"
        + "runpy.run_path(sys.argv[0], run_name='__main__')\n",
        encoding="utf-8",
    )
    r = subprocess.run(
        [_python_do_sistema(), "-I", str(recusa), str(script)], env=_ambiente(tmp_path),
        capture_output=True, text=True, timeout=60, check=False, cwd=str(tmp_path))
    assert "Traceback" not in r.stderr, r.stderr
    assert "recusado: structlog" not in r.stderr, r.stderr
    assert r.returncode == 0, r.stdout + r.stderr


def _atalho_ate_o_src(tmp_path: Path) -> Path:
    atalho = tmp_path / "atalho"
    atalho.symlink_to(SRC, target_is_directory=True)
    return atalho / INTEGRACOES.relative_to(SRC)


def test_o_desfazer_por_atalho_nao_pede_o_structlog(tmp_path: Path) -> None:
    """O ``--desfazer`` por atalho carrega o pacote pelo caminho real e segue sem ``structlog``."""
    lar = tmp_path / "lar"
    lar.mkdir()
    recusa = tmp_path / "recusa.py"
    recusa.write_text(
        _RECUSA.format(pasta=str(INTEGRACOES))
        + "sys.argv = sys.argv[1:]\n"
        + "sys.path.insert(0, os.path.dirname(sys.argv[0]))\n"
        + "runpy.run_path(sys.argv[0], run_name='__main__')\n",
        encoding="utf-8",
    )
    script = _atalho_ate_o_src(tmp_path) / "cura_por_estrada.py"
    r = subprocess.run(
        [_python_do_sistema(), "-I", str(recusa), str(script), "--desfazer", "--lar", str(lar)],
        env=_ambiente(tmp_path), capture_output=True, text=True, timeout=60, check=False,
        cwd=str(tmp_path))
    assert "recusado: structlog" not in r.stderr, r.stderr
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.parametrize("por_atalho", [False, True], ids=["sem-arquivo", "script-por-atalho"])
@pytest.mark.parametrize("o_modulo", sorted({*AVULSOS, *DO_ADAPTADOR}))
def test_o_modulo_carregado_como_pacote_num_processo_avulso_nao_pede_o_structlog(
    o_modulo: str, por_atalho: bool, tmp_path: Path
) -> None:
    """MORDIDA: o modo pelo ``__package__`` do módulo traz o ``structlog`` ao avulso e reprova."""
    principal = ""
    if por_atalho:
        avulso = _atalho_ate_o_src(tmp_path) / "cura_por_estrada.py"
        principal = f"sys.modules['__main__'].__file__ = {str(avulso)!r}\n"
    codigo = (
        _RECUSA.format(pasta="")
        + principal
        + f"sys.path.insert(0, {str(SRC)!r})\n"
        + f"import hefesto_dualsense4unix.integrations.{o_modulo}\n"
        + "assert 'structlog' not in sys.modules\n"
    )
    r = subprocess.run(
        [_python_do_sistema(), "-I", "-c", codigo], env=_ambiente(tmp_path),
        capture_output=True, text=True, timeout=60, check=False, cwd=str(tmp_path))
    assert r.returncode == 0, r.stdout + r.stderr


def test_o_pytest_e_o_produto() -> None:
    """Dentro do produto o modo não é avulso: o logger dos módulos do vigia é o do dono."""
    assert logger_do_avulso.o_processo_e_avulso() is False
    assert not isinstance(logger_do_avulso.get_logger("x"), logger_do_avulso.LoggerDoAvulso)


def test_o_codigo_sem_arquivo_e_avulso_e_o_arquivo_de_fora_e_o_produto(tmp_path: Path) -> None:
    """O ``python3 -c`` do ``doctor.sh`` é avulso; o comando instalado, de fora do pacote, não."""
    codigo = (
        f"import sys\nsys.path.insert(0, {str(SRC)!r})\n"
        "from hefesto_dualsense4unix.integrations import logger_do_avulso as la\n"
        "print(la.o_processo_e_avulso())\n"
    )
    sem_arquivo = subprocess.run(
        [_python_do_sistema(), "-I", "-c", codigo], env=_ambiente(tmp_path),
        capture_output=True, text=True, timeout=60, check=False, cwd=str(tmp_path))
    assert sem_arquivo.stdout.strip() == "True", sem_arquivo.stderr
    de_fora = tmp_path / "de_fora.py"
    de_fora.write_text(codigo, encoding="utf-8")
    fora = subprocess.run(
        [_python_do_sistema(), "-I", str(de_fora)], env=_ambiente(tmp_path),
        capture_output=True, text=True, timeout=60, check=False, cwd=str(tmp_path))
    assert fora.stdout.strip() == "False", fora.stderr
