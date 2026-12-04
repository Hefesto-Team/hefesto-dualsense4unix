"""O censo do gabinete do install roda no Python da ``.venv`` e só diz «gravado» quando gravou.

O ``censo_do_gabinete`` chega ao ``structlog``; no ``python3`` do sistema sem ele, o passo
«3e-quater» caía e o ``gabinete.json`` de antes o fazia dizer «gravado». A função de verdade,
recortada da ``camada_de_maquina.sh``, roda num lar de mentira com um ``python3 -S`` no PATH e
a ``.venv`` no Python do produto. O que o instalador ainda roda por ``python3 - <<'PYEOF'`` só
pode pedir módulo que carrega sem o ``structlog``.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.unit.fonte_do_instalador import RAIZ, texto_da_camada_de_maquina, texto_do_instalador

_SISTEMA = "/usr/bin:/bin"
_FERRAMENTAS = ("bash", "mktemp", "rm", "cat")


def _python_do_sistema() -> str:
    achado = shutil.which("python3", path=_SISTEMA)
    if achado is None:
        pytest.skip("sem python3 no sistema")
    return achado


def _recorte() -> str:
    texto = texto_da_camada_de_maquina()
    inicio = texto.index("install_censo_do_gabinete_host() {")
    return texto[inicio:texto.index("\n}\n", inicio) + 3]


def _executavel(caminho: Path, corpo: str) -> None:
    caminho.write_text(f"#!{shutil.which('bash')}\n{corpo}", encoding="utf-8")
    caminho.chmod(0o755)


def _rodar(base: Path, python_da_venv: str) -> subprocess.CompletedProcess[str]:
    casa = base / "casa"
    assert not str(casa).startswith("/home/"), "o lar de mentira caiu numa casa de verdade"
    bin_ = base / "bin"
    venv = base / "venv"
    for pasta in (casa, bin_, venv / "bin", base / "tmp"):
        pasta.mkdir(parents=True, exist_ok=True)
    for nome in _FERRAMENTAS:
        achada = shutil.which(nome, path=_SISTEMA)
        assert achada, f"falta {nome} na máquina"
        (bin_ / nome).symlink_to(achada)
    _executavel(bin_ / "python3", f'exec "{_python_do_sistema()}" -S "$@"\n')
    _executavel(venv / "bin" / "python", python_da_venv)
    roteiro = (
        "set -u\n"
        'warn() { printf "AVISO %s\\n" "$*"; }\n'
        + _recorte()
        + "install_censo_do_gabinete_host\n"
    )
    ambiente = {
        "HOME": str(casa), "PATH": str(bin_), "TMPDIR": str(base / "tmp"),
        "ROOT_DIR": str(RAIZ), "VENV_DIR": str(venv), "LC_ALL": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    return subprocess.run(
        [str(bin_ / "bash"), "-c", roteiro], env=ambiente, capture_output=True, text=True,
        timeout=120, check=False, cwd=str(base),
    )


def _alvo(base: Path) -> Path:
    return base / "casa" / ".local" / "state" / "hefesto-dualsense4unix" / "gabinete.json"


def test_sem_structlog_no_sistema_o_censo_se_grava_pela_venv(tmp_path: Path) -> None:
    """MORDIDA: com o ``python3 -`` de antes, o censo cai no ``structlog`` e nada se grava."""
    feito = _rodar(tmp_path, f'exec "{sys.executable}" "$@"\n')
    assert "Traceback" not in feito.stderr, feito.stderr
    assert feito.returncode == 0, feito.stdout + feito.stderr
    assert _alvo(tmp_path).is_file() and _alvo(tmp_path).stat().st_size > 0, feito.stdout
    assert "censo do gabinete gravado" in feito.stdout


def test_o_censo_que_parou_nao_se_diz_gravado(tmp_path: Path) -> None:
    """MORDIDA: com o veredito pelo arquivo que já existia, o censo que parou se dizia gravado."""
    alvo = _alvo(tmp_path)
    alvo.parent.mkdir(parents=True)
    alvo.write_text('{"de": "um install anterior"}\n', encoding="utf-8")
    feito = _rodar(tmp_path, "exit 1\n")
    assert "censo do gabinete gravado" not in feito.stdout, feito.stdout
    assert "fica o de antes" in feito.stdout, feito.stdout
    assert alvo.read_text(encoding="utf-8") == '{"de": "um install anterior"}\n'


def _importacoes_no_python_do_sistema() -> list[str]:
    importacoes: list[str] = []
    for corpo in re.findall(
        r"\bpython3 - [^\n]*<<'(\w+)'\n(.*?)\n\1\n", texto_do_instalador(), flags=re.S
    ):
        importacoes += re.findall(r"^from hefesto_dualsense4unix\.[\w.]+ import [\w ,]+", corpo[1],
                                  flags=re.M)
    return sorted(set(importacoes))


def test_o_pacote_no_python3_do_sistema_so_pede_a_biblioteca_padrao() -> None:
    """MORDIDA: o ``python3 -`` de volta no censo traz o ``censo_do_gabinete`` à lista, e ele
    pede o ``structlog``."""
    importacoes = _importacoes_no_python_do_sistema()
    assert any("kernel_cmdline" in linha for linha in importacoes), importacoes
    for linha in importacoes:
        feito = subprocess.run(
            [_python_do_sistema(), "-I", "-S", "-c",
             f"import sys; sys.path.insert(0, {str(RAIZ / 'src')!r})\n{linha}"],
            capture_output=True, text=True, timeout=60, check=False,
        )
        assert feito.returncode == 0, f"{linha}: {feito.stderr}"
