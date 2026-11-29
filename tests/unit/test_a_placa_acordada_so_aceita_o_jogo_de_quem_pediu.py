"""A placa acordada só aceita o jogo de quem pediu.

D-2811-O-PEDIDO-DA-PLACA-VALE-PELO-INICIO-E-PELO-DONO.

A-PLACA-ACORDADA-SO-ACEITA-O-JOGO-DE-QUEM-PEDIU-01: o pedido de ``acordar`` guarda o início do
processo (campo 22 de ``/proc/PID/stat``) e o uid dele, e só vale para processo do uid de quem
chamou o ``sudo`` (``SUDO_UID``). A poda compara o início: o PID reciclado deixa de segurar a
placa. ``devolver`` só tira o pedido de quem o fez, e um teto de idade devolve a placa mesmo com o
pedido preso. Vale para as três placas. Fora do root o script lê ``HEFESTO_PLACA_SUDO_UID`` (o
``SUDO_UID`` de mentira) e ``HEFESTO_PLACA_TETO_S``; processos de verdade (``sleep``), sem sudo.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "hefesto_placa_acordada.sh"
OUTRO_UID = "54321"


def _inicio(pid: int) -> str:
    return Path(f"/proc/{pid}/stat").read_text(encoding="ascii").rpartition(") ")[2].split()[19]


class Lar:
    def __init__(self, base: Path) -> None:
        self.base = base
        self.estado = base / "run"
        self.sys = base / "sys"
        self.chamadas = base / "nvsmi.log"
        self.nvsmi = base / "nvidia-smi"
        self.nvsmi.write_text(
            "#!/bin/sh\n"
            f'echo "$*" >> "{self.chamadas}"\n'
            'case "$*" in *--query-gpu*) echo "0, 3105";; esac\n',
            encoding="utf-8")
        self.nvsmi.chmod(0o755)

    def placa(self, n: int, vendor: str) -> Path:
        cartao = self.sys / "class" / "drm" / f"card{n}"
        (cartao / "device").mkdir(parents=True)
        (cartao / "device" / "vendor").write_text(vendor + "\n", encoding="utf-8")
        return cartao

    def rodar(
        self, *args: str, pid: int | str | None = None, **ambiente: str
    ) -> subprocess.CompletedProcess[str]:
        env = {
            "PATH": "/usr/bin:/bin",
            "HEFESTO_PLACA_ESTADO": str(self.estado),
            "HEFESTO_PLACA_SYS": str(self.sys),
            "HEFESTO_PLACA_NVSMI": str(self.nvsmi),
            **ambiente,
        }
        entrada = f"{pid}\n" if pid is not None else ""
        return subprocess.run(["bash", str(SCRIPT), *args], input=entrada, env=env,
                              capture_output=True, text=True, timeout=30, check=False)

    def nv(self) -> list[str]:
        try:
            return self.chamadas.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return []

    def estado_de(self, **ambiente: str) -> str:
        return self.rodar("estado", **ambiente).stdout.strip()

    def pedido(self, pid: int) -> Path:
        return self.estado / "pedidos" / str(pid)


@pytest.fixture
def lar(tmp_path: Path) -> Lar:
    if os.geteuid() == 0:
        pytest.skip("a régua roda fora do root: como root o script ignora o lar de mentira")
    return Lar(tmp_path)


@pytest.fixture
def jogo() -> subprocess.Popen[bytes]:
    proc = subprocess.Popen(["sleep", "60"])
    yield proc
    proc.kill()
    proc.wait()


def test_o_pedido_guarda_o_inicio_e_o_uid_do_processo(
    lar: Lar, jogo: subprocess.Popen[bytes]
) -> None:
    lar.placa(1, "0x10de")
    assert lar.rodar("acordar", pid=jogo.pid).returncode == 0
    assert lar.pedido(jogo.pid).read_text(encoding="ascii").split() == [
        _inicio(jogo.pid), str(os.getuid())]


def test_o_nome_do_processo_com_parenteses_e_espaco_nao_desloca_o_inicio(
    lar: Lar, tmp_path: Path
) -> None:
    lar.placa(1, "0x10de")
    torto = tmp_path / "a) b c (d"
    shutil.copy("/usr/bin/sleep", torto)
    proc = subprocess.Popen([str(torto), "60"])
    try:
        assert lar.rodar("acordar", pid=proc.pid).returncode == 0
        assert lar.pedido(proc.pid).read_text(encoding="ascii").split()[0] == _inicio(proc.pid)
        assert lar.estado_de() == f"acordada {proc.pid}"
    finally:
        proc.kill()
        proc.wait()


def test_acordar_com_o_pid_1_sai_2_e_nao_acorda(lar: Lar) -> None:
    dono_do_1 = next(
        (ln.split()[1] for ln in Path("/proc/1/status").read_text(encoding="ascii").splitlines()
         if ln.startswith("Uid:")), "")
    if dono_do_1 == str(os.getuid()):
        pytest.skip("o PID 1 desta ilha de processos é da própria conta")
    lar.placa(1, "0x10de")
    saida = lar.rodar("acordar", pid=1)
    assert saida.returncode == 2, saida.stderr
    assert "não é de quem pediu" in saida.stderr
    assert lar.nv() == []
    assert not lar.pedido(1).exists()


def test_acordar_com_processo_de_outro_uid_sai_2(lar: Lar, jogo: subprocess.Popen[bytes]) -> None:
    lar.placa(1, "0x10de")
    saida = lar.rodar("acordar", pid=jogo.pid, HEFESTO_PLACA_SUDO_UID=OUTRO_UID)
    assert saida.returncode == 2, saida.stderr
    assert lar.nv() == []
    assert not lar.pedido(jogo.pid).exists()


@pytest.mark.parametrize("uid", ["abc", "1 2", "-1"])
def test_o_uid_de_quem_pediu_torto_e_recusado(
    lar: Lar, jogo: subprocess.Popen[bytes], uid: str
) -> None:
    lar.placa(1, "0x10de")
    saida = lar.rodar("acordar", pid=jogo.pid, HEFESTO_PLACA_SUDO_UID=uid)
    assert saida.returncode == 2, saida.stderr
    assert lar.nv() == []


def test_o_pid_reciclado_perde_o_pedido_e_a_placa_volta(
    lar: Lar, jogo: subprocess.Popen[bytes]
) -> None:
    lar.placa(1, "0x10de")
    lar.rodar("acordar", pid=jogo.pid)
    assert lar.estado_de() == f"acordada {jogo.pid}"
    lar.pedido(jogo.pid).write_text(f"{int(_inicio(jogo.pid)) + 1} {os.getuid()}\n",
                                    encoding="ascii")
    assert lar.estado_de() == "livre"
    assert lar.nv()[-1] == "-i 0 -rgc"
    assert not lar.pedido(jogo.pid).exists()


@pytest.mark.parametrize("vendor", ["0x10de", "0x1002", "0x8086"], ids=["nvidia", "amd", "intel"])
def test_nas_tres_placas_o_pedido_de_inicio_trocado_devolve_o_que_era(
    lar: Lar, jogo: subprocess.Popen[bytes], vendor: str
) -> None:
    cartao = lar.placa(0, vendor)
    arquivo: Path | None = None
    if vendor == "0x1002":
        arquivo = cartao / "device" / "power_dpm_force_performance_level"
        arquivo.write_text("auto\n", encoding="utf-8")
    if vendor == "0x8086":
        arquivo = cartao / "gt_min_freq_mhz"
        arquivo.write_text("300\n", encoding="utf-8")
        (cartao / "gt_RP0_freq_mhz").write_text("1500\n", encoding="utf-8")
    lar.rodar("acordar", pid=jogo.pid)
    if arquivo is not None:
        assert arquivo.read_text(encoding="utf-8").strip() in {"high", "1000"}
    lar.pedido(jogo.pid).write_text(f"1 {os.getuid()}\n", encoding="ascii")
    assert lar.estado_de() == "livre"
    if arquivo is None:
        assert lar.nv()[-1] == "-i 0 -rgc"
    else:
        assert arquivo.read_text(encoding="utf-8").strip() in {"auto", "300"}


def test_o_pedido_novo_poda_o_de_pid_reciclado_e_a_placa_nao_acorda_de_novo(
    lar: Lar, jogo: subprocess.Popen[bytes]
) -> None:
    lar.placa(1, "0x10de")
    outro = subprocess.Popen(["sleep", "60"])
    try:
        lar.rodar("acordar", pid=jogo.pid)
        lar.pedido(jogo.pid).write_text(f"1 {os.getuid()}\n", encoding="ascii")
        lar.rodar("acordar", pid=outro.pid)
        assert not lar.pedido(jogo.pid).exists()
        assert lar.estado_de() == f"acordada {outro.pid}"
        assert sum("-lgc" in c for c in lar.nv()) == 1
        assert not any("-rgc" in c for c in lar.nv())
    finally:
        outro.kill()
        outro.wait()


def test_devolver_de_pid_alheio_nao_tira_o_pedido(
    lar: Lar, jogo: subprocess.Popen[bytes]
) -> None:
    lar.placa(1, "0x10de")
    lar.rodar("acordar", pid=jogo.pid)
    saida = lar.rodar("devolver", pid=jogo.pid, HEFESTO_PLACA_SUDO_UID=OUTRO_UID)
    assert saida.returncode == 0, saida.stderr
    assert lar.pedido(jogo.pid).exists()
    assert not any("-rgc" in c for c in lar.nv())
    assert lar.estado_de() == f"acordada {jogo.pid}"


def test_devolver_de_quem_pediu_tira_o_pedido_mesmo_com_o_processo_morto(lar: Lar) -> None:
    lar.placa(1, "0x10de")
    efemero = subprocess.Popen(["sleep", "60"])
    lar.rodar("acordar", pid=efemero.pid)
    efemero.kill()
    efemero.wait()
    assert lar.rodar("devolver", pid=efemero.pid).returncode == 0
    assert lar.nv()[-1] == "-i 0 -rgc"
    assert lar.estado_de() == "livre"


def test_o_pedido_preso_alem_do_teto_devolve_a_placa(
    lar: Lar, jogo: subprocess.Popen[bytes]
) -> None:
    lar.placa(1, "0x10de")
    lar.rodar("acordar", pid=jogo.pid, HEFESTO_PLACA_TETO_S="3600")
    assert lar.estado_de(HEFESTO_PLACA_TETO_S="3600") == f"acordada {jogo.pid}"
    velho = time.time() - 3601
    os.utime(lar.pedido(jogo.pid), (velho, velho))
    assert lar.estado_de(HEFESTO_PLACA_TETO_S="3600") == "livre"
    assert lar.nv()[-1] == "-i 0 -rgc"


def test_o_pedido_dentro_do_teto_segue_valendo(lar: Lar, jogo: subprocess.Popen[bytes]) -> None:
    lar.placa(1, "0x10de")
    lar.rodar("acordar", pid=jogo.pid, HEFESTO_PLACA_TETO_S="3600")
    recente = time.time() - 3000
    os.utime(lar.pedido(jogo.pid), (recente, recente))
    assert lar.estado_de(HEFESTO_PLACA_TETO_S="3600") == f"acordada {jogo.pid}"
    assert not any("-rgc" in c for c in lar.nv())


def test_o_pedido_vazio_de_antes_do_conserto_vale_ate_o_teto(
    lar: Lar, jogo: subprocess.Popen[bytes]
) -> None:
    lar.placa(1, "0x10de")
    lar.rodar("acordar", pid=jogo.pid, HEFESTO_PLACA_TETO_S="3600")
    lar.pedido(jogo.pid).write_text("", encoding="ascii")
    assert lar.estado_de(HEFESTO_PLACA_TETO_S="3600") == f"acordada {jogo.pid}"
    velho = time.time() - 3601
    os.utime(lar.pedido(jogo.pid), (velho, velho))
    assert lar.estado_de(HEFESTO_PLACA_TETO_S="3600") == "livre"


def test_devolver_de_pid_zero_sem_pedido_ainda_devolve_a_placa_acordada(lar: Lar) -> None:
    lar.placa(1, "0x10de")
    efemero = subprocess.Popen(["sleep", "60"])
    lar.rodar("acordar", pid=efemero.pid)
    efemero.kill()
    efemero.wait()
    assert lar.rodar("devolver", pid=0).returncode == 0
    assert lar.nv()[-1] == "-i 0 -rgc"
