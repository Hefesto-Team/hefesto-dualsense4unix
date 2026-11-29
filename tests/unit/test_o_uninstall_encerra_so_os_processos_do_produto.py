"""O uninstall e o prerm do .deb encerram só os processos que o produto gravou.

O `pkill -f hefesto_dualsense4unix` do uninstall casava com qualquer processo da conta que tivesse
o texto na linha de comando (um editor aberto num arquivo do código, um pytest), e o `-KILL` não
deixava o editor salvar; o `prerm` do .deb procurava um script que a janela já não roda. Agora os
dois leem o PID que o serviço, a janela e a bandeja gravam na pasta de execução, conferem no `/proc`
e na trava que o dono segura, e só então sinalizam.

O uninstall roda de verdade no lar de mentira da casa, com `pkill` de dublê que só anota; os
processos são do próprio teste.

Prova D-2911-O-UNINSTALL-ENCERRA-SO-OS-PROCESSOS-DO-PRODUTO.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.unit.test_o_uninstall_nao_deixa_rastro import (
    UNINSTALL,
    _casa_de_mentira,
    _desinstalar,
)

RAIZ = Path(__file__).resolve().parents[2]
PRERM = RAIZ / "packaging" / "debian" / "prerm"

DONO_DA_TRAVA = r"""
import fcntl, os, signal, struct, sys, time
caminho, tipo = sys.argv[1], sys.argv[2]
if tipo == "ignora-o-term":
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
fd = os.open(caminho, os.O_RDWR | os.O_CREAT, 0o600)
if tipo == "ofd":
    trava = struct.pack("hhqqi4x", fcntl.F_WRLCK, os.SEEK_SET, 0, 0, 0)
    fcntl.fcntl(fd, fcntl.F_OFD_SETLK, trava)
else:
    fcntl.flock(fd, fcntl.LOCK_EX)
os.ftruncate(fd, 0)
os.write(fd, ("%d\n" % os.getpid()).encode())
time.sleep(120)
"""

SEM_DONO = "import time; time.sleep(120)"

Casa = tuple[Any, Path, list[subprocess.Popen[bytes]]]


def _pasta_de_execucao(r: Any) -> Path:
    pasta: Path = r.execucao / "hefesto-dualsense4unix"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def _dono(vivos: list[subprocess.Popen[bytes]], arquivo: Path, tipo: str, marca: str) -> int:
    p = subprocess.Popen(
        [sys.executable, "-c", DONO_DA_TRAVA, str(arquivo), tipo, marca],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True)
    vivos.append(p)
    fim = time.monotonic() + 15
    while time.monotonic() < fim:
        if arquivo.exists() and arquivo.read_text(encoding="ascii").strip() == str(p.pid):
            return p.pid
        time.sleep(0.02)
    raise AssertionError("o dono da trava de mentira não subiu")


def _intruso(vivos: list[subprocess.Popen[bytes]], marca: str) -> subprocess.Popen[bytes]:
    p = subprocess.Popen(
        [sys.executable, "-c", SEM_DONO, marca],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True)
    vivos.append(p)
    return p


def _saiu(p: subprocess.Popen[bytes], prazo: float = 10.0) -> bool:
    try:
        p.wait(timeout=prazo)
    except subprocess.TimeoutExpired:
        return False
    return True


@pytest.fixture
def casa(tmp_path: Path) -> Iterator[Casa]:
    r, repo = _casa_de_mentira(tmp_path, xdg_fora=False)
    vivos: list[subprocess.Popen[bytes]] = []
    try:
        yield r, repo, vivos
    finally:
        for p in vivos:
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGKILL)
            p.wait()


def _desinstalar_de_mentira(
    casa: Casa, tmp_path: Path, texto: str | None = None
) -> tuple[str, str]:
    r, repo, _vivos = casa
    saiu, diario = _desinstalar(
        tmp_path, r, repo, texto if texto is not None else UNINSTALL.read_text(encoding="utf-8"),
        xdg_fora=False, flags="--yes")
    assert saiu.returncode == 0, saiu.stdout[-3000:] + saiu.stderr[-3000:]
    assert "RECUSADO" not in diario, diario
    return saiu.stdout, diario


@pytest.mark.parametrize(
    ("arquivo", "tipo"),
    [("daemon.pid", "flock"), ("gui-wayland-1.pid", "flock"), ("bandeja.vez", "ofd")],
    ids=["serviço", "janela", "bandeja"],
)
def test_o_processo_com_o_pid_gravado_sai(
    tmp_path: Path, casa: Casa, arquivo: str, tipo: str
) -> None:
    """D-2911-O-UNINSTALL-ENCERRA-SO-OS-PROCESSOS-DO-PRODUTO."""
    pasta = _pasta_de_execucao(casa[0])
    pid = _dono(casa[2], pasta / arquivo, tipo, "hefesto-dualsense4unix-gui")
    saida, _diario = _desinstalar_de_mentira(casa, tmp_path)
    assert _saiu(casa[2][0]), "o processo que gravou o PID seguia de pé depois do uninstall"
    assert f"processo {pid}" in saida


def test_o_que_ignora_o_term_sai_pelo_kill(tmp_path: Path, casa: Casa) -> None:
    pasta = _pasta_de_execucao(casa[0])
    _dono(casa[2], pasta / "gui-wayland-1.pid", "ignora-o-term", "hefesto-dualsense4unix-gui")
    saida, _diario = _desinstalar_de_mentira(casa, tmp_path)
    assert _saiu(casa[2][0]), "o TERM ignorado deixou a janela de pé: o KILL não alcançou o PID"
    assert "mandando o fim" in saida


def test_programa_de_fora_com_o_nome_na_linha_de_comando_sobrevive(
    tmp_path: Path, casa: Casa
) -> None:
    pasta = _pasta_de_execucao(casa[0])
    _dono(casa[2], pasta / "gui-wayland-1.pid", "flock", "hefesto-dualsense4unix-gui")
    editor = _intruso(casa[2], "src/hefesto_dualsense4unix/daemon/lifecycle.py")
    flatpak_de_outro = _intruso(casa[2], "io.github.hefesto_team.hefesto_dualsense4unix")
    _saida, diario = _desinstalar_de_mentira(casa, tmp_path)
    assert _saiu(casa[2][0])
    assert editor.poll() is None, "o uninstall encerrou um programa que não é do Hefesto"
    assert flatpak_de_outro.poll() is None
    assert "pkill" not in diario, "o uninstall voltou a matar por padrão na linha de comando"


def test_pid_velho_reciclado_em_outro_processo_nao_e_sinalizado(
    tmp_path: Path, casa: Casa
) -> None:
    """O arquivo ficou da saída da janela e o número caiu num programa que cita o nome."""
    pasta = _pasta_de_execucao(casa[0])
    outro = _intruso(casa[2], "src/hefesto_dualsense4unix/interface/abrir.py")
    (pasta / "gui-wayland-1.pid").write_text(f"{outro.pid}\n", encoding="ascii")
    _desinstalar_de_mentira(casa, tmp_path)
    assert outro.poll() is None, "o PID velho sem trava foi tratado como o da janela"


def test_o_pkill_largo_devolvido_ao_uninstall_reprova(tmp_path: Path, casa: Casa) -> None:
    """Mordida: o laço de `pkill -f` de antes aparece no diário do dublê."""
    pasta = _pasta_de_execucao(casa[0])
    _dono(casa[2], pasta / "gui-wayland-1.pid", "flock", "hefesto-dualsense4unix-gui")
    texto = UNINSTALL.read_text(encoding="utf-8")
    ancora = "parar_os_processos_do_produto\n\n_PY_DAS_MODIFICACOES"
    assert ancora in texto
    de_antes = texto.replace(
        ancora,
        "pkill -TERM -f 'hefesto_dualsense4unix' 2>/dev/null || true\n\n_PY_DAS_MODIFICACOES", 1)
    _saida, diario = _desinstalar_de_mentira(casa, tmp_path, de_antes)
    assert "pkill" in diario


def _rodar_o_prerm(raiz_do_run: Path, tmp_path: Path) -> subprocess.CompletedProcess[str]:
    texto = PRERM.read_text(encoding="utf-8").replace("/run/user/*", f"{raiz_do_run}/*")
    script = tmp_path / "prerm"
    script.write_text(texto, encoding="utf-8")
    return subprocess.run(
        ["bash", str(script), "upgrade"], capture_output=True, text=True, timeout=60, check=False,
        env={"PATH": os.environ["PATH"], "HOME": str(tmp_path)})


def test_o_prerm_fecha_a_janela_do_gui_e_poupa_o_resto(tmp_path: Path, casa: Casa) -> None:
    uid_run = tmp_path / "run-user"
    pasta = uid_run / "1000" / "hefesto-dualsense4unix"
    pasta.mkdir(parents=True)
    janela = _dono(casa[2], pasta / "gui-wayland-1.pid", "flock", "hefesto-dualsense4unix-gui")
    servico = _dono(casa[2], pasta / "daemon.pid", "flock", "hefesto-dualsense4unix daemon start")
    editor = _intruso(casa[2], "src/hefesto_dualsense4unix/daemon/lifecycle.py")
    velho = _intruso(casa[2], "hefesto_dualsense4unix/interface/abrir.py")
    (pasta / "bandeja.vez").write_text(f"{velho.pid}\n", encoding="ascii")
    proc = _rodar_o_prerm(uid_run, tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert _saiu(casa[2][0]) and _saiu(casa[2][1]), (janela, servico)
    assert editor.poll() is None, "o prerm encerrou um programa que não é do Hefesto"
    assert velho.poll() is None, "o prerm sinalizou um PID velho sem trava"


def test_o_prerm_nao_procura_mais_o_script_que_a_janela_nao_roda() -> None:
    texto = PRERM.read_text(encoding="utf-8")
    assert "abrir_interface" not in texto
    assert "pkill" not in texto
