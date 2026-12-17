from __future__ import annotations

import ast
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import filho_de_som
from hefesto_dualsense4unix.integrations.filho_de_som import lancar_filho

RAIZ = Path(__file__).resolve().parents[2]
FONTE = RAIZ / "src" / "hefesto_dualsense4unix"

PREEXEC_PERMITIDO = {
    "integrations/filho_de_som.py",
    "mods/supervisor.py",
    "utils/tela_de_mentira.py",
}


def _vivo(pid: int) -> bool:
    try:
        estado = Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[0]
    except OSError:
        return False
    return estado != "Z"


def test_o_filho_lancado_de_um_fio_curto_sobrevive_ao_fim_do_fio() -> None:
    caixa: list[subprocess.Popen[bytes]] = []
    fio = threading.Thread(
        target=lambda: caixa.append(lancar_filho(["sleep", "30"])),
        name="hefesto-mudo-dos-canais")
    fio.start()
    fio.join(5.0)
    filho = caixa[0]
    try:
        time.sleep(0.4)
        assert filho.poll() is None, f"o filho morreu com o fio: código {filho.returncode}"
    finally:
        filho.kill()
        filho.wait(5.0)


def test_o_filho_ainda_morre_com_o_processo_do_servico(tmp_path: Path) -> None:
    roteiro = (
        "import sys, threading\n"
        f"sys.path.insert(0, {str(RAIZ / 'src')!r})\n"
        "from hefesto_dualsense4unix.integrations.filho_de_som import lancar_filho\n"
        "caixa = []\n"
        "f = threading.Thread(target=lambda: caixa.append(lancar_filho(['sleep', '30'])))\n"
        "f.start(); f.join()\n"
        "print(caixa[0].pid, flush=True)\n"
    )
    saida = subprocess.run([sys.executable, "-c", roteiro], capture_output=True,
                           text=True, timeout=30, check=True)
    pid = int(saida.stdout.strip())
    prazo = time.monotonic() + 5.0
    while _vivo(pid) and time.monotonic() < prazo:
        time.sleep(0.05)
    assert not _vivo(pid), "o filho sobreviveu ao serviço que o lançou"


def test_so_o_filho_de_som_arma_o_preexec_dos_filhos() -> None:
    fora: list[str] = []
    for arquivo in sorted(FONTE.rglob("*.py")):
        relativo = arquivo.relative_to(FONTE).as_posix()
        if relativo in PREEXEC_PERMITIDO:
            continue
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        for no in ast.walk(arvore):
            if isinstance(no, ast.keyword) and no.arg == "preexec_fn":
                fora.append(f"{relativo}:{no.value.lineno}")
    assert not fora, f"lance o filho por filho_de_som.lancar_filho: {fora}"


def _o_nascimento(monkeypatch: pytest.MonkeyPatch) -> tuple[list[str], dict[str, Any]]:
    visto: list[tuple[list[str], dict[str, Any]]] = []
    monkeypatch.setattr(
        filho_de_som.subprocess, "Popen", lambda argv, **kw: visto.append((list(argv), kw)))
    filho_de_som._Lancador._abrir(["sleep", "30"], {"stdout": subprocess.DEVNULL})
    return visto[0]


def test_o_filho_nasce_sem_copiar_a_memoria_do_servico(monkeypatch: pytest.MonkeyPatch) -> None:
    argv, kw = _o_nascimento(monkeypatch)
    assert "preexec_fn" not in kw, "com `preexec_fn` o Python cria o filho por `fork`"
    assert argv[1:3] == ["--pdeathsig", "KILL"]
    assert argv[5:7] == [filho_de_som._CONFERE_O_PAI, str(os.getpid())]
    assert Path(argv[7]).name == "sleep" and argv[8:] == ["30"]


def test_sem_o_involucro_o_filho_nasce_pelo_caminho_de_antes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(filho_de_som, "_o_involucro", lambda: None)
    argv, kw = _o_nascimento(monkeypatch)
    assert argv == ["sleep", "30"] and callable(kw["preexec_fn"])


def test_o_programa_que_nao_existe_segue_dando_o_erro_de_sempre() -> None:
    with pytest.raises(FileNotFoundError):
        lancar_filho(["hefesto-programa-que-nao-existe"])


def test_o_filho_cujo_pai_ja_nao_e_o_servico_nao_roda() -> None:
    setpriv, sh = filho_de_som._o_involucro() or ("", "")
    if not setpriv:
        pytest.skip("sem `setpriv` nesta máquina")
    feito = subprocess.run(
        [setpriv, "--pdeathsig", "KILL", sh, "-c", filho_de_som._CONFERE_O_PAI, "1", "true"],
        timeout=10, check=False)
    assert feito.returncode == 1
