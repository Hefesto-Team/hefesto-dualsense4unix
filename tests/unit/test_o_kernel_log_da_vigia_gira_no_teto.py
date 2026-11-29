"""O kernel.log da vigia gira no teto (O-KERNEL-LOG-DA-VIGIA-GIRA-NO-TETO-01).

A vigia só anexava: o arquivo cresceu a 7 MiB e um trecho de bytes nulos de um desligamento sujo
fez o ``grep`` tratá-lo como binário. Agora a vigia gira o arquivo por tamanho (``kernel.log.1``,
na partida e a cada bloco escrito), tira os nulos do que herdou, e os leitores (o ``doctor.sh`` e o
``exame_da_mesa``) leem o girado e o atual, nessa ordem, tolerando nulo. Tudo roda em ``tmp_path``.
"""

from __future__ import annotations

import datetime
import fcntl
import os
import shutil
import subprocess
import textwrap
import time
from pathlib import Path

from hefesto_dualsense4unix.integrations.exame_da_mesa import (
    linhas_do_kernel_watch,
    log_do_kernel_watch,
    storm_por_porta,
)

RAIZ = Path(__file__).resolve().parents[2]
VIGIA = RAIZ / "scripts" / "storm_watch.sh"
DOCTOR = RAIZ / "scripts" / "doctor.sh"
BASH = shutil.which("bash") or "/bin/bash"
ESTADO = ".local/state/hefesto-dualsense4unix"


def _vigia(
    args: list[str], *, entrada: str = "", **ambiente: str
) -> subprocess.CompletedProcess[str]:
    env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", **ambiente}
    return subprocess.run(
        [BASH, str(VIGIA), *args],
        input=entrada,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        env=env,
    )


def _dia(dias_atras: int) -> str:
    return (datetime.date.today() - datetime.timedelta(days=dias_atras)).isoformat()


class TestOGiroDaVigia:
    def test_acima_do_teto_nasce_o_ponto_um_e_o_atual_recomeca(self, tmp_path: Path) -> None:
        log = tmp_path / "kernel.log"
        log.write_text("a" * 900 + "\n", encoding="utf-8")
        r = _vigia(["--test-girar", str(log), "500"])
        assert r.returncode == 0, r.stderr
        assert (tmp_path / "kernel.log.1").read_text(encoding="utf-8") == "a" * 900 + "\n"
        assert log.read_text(encoding="utf-8") == "", "o atual não renasceu vazio depois do giro"

    def test_abaixo_do_teto_nada_muda(self, tmp_path: Path) -> None:
        log = tmp_path / "kernel.log"
        log.write_text("curto\n", encoding="utf-8")
        r = _vigia(["--test-girar", str(log), "500"])
        assert r.returncode == 0, r.stderr
        assert log.read_text(encoding="utf-8") == "curto\n"
        assert not (tmp_path / "kernel.log.1").exists()

    def test_o_ponto_um_velho_e_trocado_pelo_novo(self, tmp_path: Path) -> None:
        log = tmp_path / "kernel.log"
        (tmp_path / "kernel.log.1").write_text("velhissimo\n", encoding="utf-8")
        log.write_text("b" * 900 + "\n", encoding="utf-8")
        _vigia(["--test-girar", str(log), "500"])
        assert (tmp_path / "kernel.log.1").read_text(encoding="utf-8") == "b" * 900 + "\n"

    def test_o_giro_que_esperou_a_trava_reconfere_o_teto_e_poupa_o_ponto_um(
        self, tmp_path: Path
    ) -> None:
        log = tmp_path / "kernel.log"
        girado = tmp_path / "kernel.log.1"
        log.write_text("c" * 900 + "\n", encoding="utf-8")
        fd = os.open(tmp_path, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            proc = subprocess.Popen(
                [BASH, str(VIGIA), "--test-girar", str(log), "500"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"},
            )
            time.sleep(1.0)
            assert proc.poll() is None, "o giro não esperou a trava de quem já girava"
            os.replace(log, girado)
            log.write_text("linha nova\n", encoding="utf-8")
            fcntl.flock(fd, fcntl.LOCK_UN)
            assert proc.wait(timeout=30) == 0
        finally:
            os.close(fd)
        assert girado.read_text(encoding="utf-8") == "c" * 900 + "\n", "o .1 virou o atual curto"
        assert log.read_text(encoding="utf-8") == "linha nova\n"

    def test_o_teto_padrao_e_o_do_servico_log(self) -> None:
        texto = VIGIA.read_text(encoding="utf-8")
        assert "HEFESTO_KERNELWATCH_TETO_BYTES:-4194304" in texto

    def test_a_escrita_gira_a_cada_bloco_e_nao_perde_linha(self, tmp_path: Path) -> None:
        log = tmp_path / "kernel.log"
        linhas = [
            f"2026-11-29T10:00:{i % 60:02d}-03:00 [USB-71] linha {i:04d} " + "x" * 60
            for i in range(197)
        ]
        r = _vigia(
            ["--test-gravar", str(log)],
            entrada="\n".join(linhas) + "\n",
            HEFESTO_KERNELWATCH_TETO_BYTES="2000",
            HEFESTO_KERNELWATCH_BLOCO_DO_GIRO="5",
        )
        assert r.returncode == 0, r.stderr
        girado = tmp_path / "kernel.log.1"
        assert girado.is_file(), "a escrita nunca girou o arquivo"
        assert log.stat().st_size <= 2000 + 5 * 140, "o atual passou do teto por mais de um bloco"
        atual = log.read_text(encoding="utf-8").splitlines()
        anterior = girado.read_text(encoding="utf-8").splitlines()
        assert atual
        assert anterior[-1] != atual[0]
        assert (anterior + atual)[-len(atual) :] == linhas[-len(atual) :]
        assert linhas[-1] in atual

    def test_a_partida_gira_o_que_passou_do_teto_e_tira_os_nulos(self, tmp_path: Path) -> None:
        estado = tmp_path / ESTADO
        estado.mkdir(parents=True)
        (estado / "kernel.log").write_bytes(
            b"2026-09-24T10:00:00-03:00 [USB-71] velho\n"
            + b"\0" * 300
            + b"\n"
            + b"y" * 3000
            + b"\n"
        )
        (estado / "kernel.log.1").write_bytes(b"antigo\n\0\0\0\nresto\n")
        falso = tmp_path / "bin"
        falso.mkdir()
        for nome in ("journalctl", "hciconfig"):
            (falso / nome).write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            (falso / nome).chmod(0o755)
        runtime = tmp_path / "run"
        runtime.mkdir()
        r = subprocess.run(
            [BASH, str(VIGIA)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=60,
            check=False,
            env={
                "PATH": f"{falso}:/usr/bin:/bin",
                "HOME": str(tmp_path),
                "XDG_STATE_HOME": str(tmp_path / ".local/state"),
                "XDG_RUNTIME_DIR": str(runtime),
                "HEFESTO_KERNELWATCH_TETO_BYTES": "1000",
                "HEFESTO_KERNELWATCH_BT_INTERVAL": "1",
                "HEFESTO_KERNELWATCH_PYTHON": "/nonexistent",
            },
        )
        assert r.returncode == 1
        girado = (estado / "kernel.log.1").read_bytes()
        assert b"[USB-71] velho" in girado, "o log herdado acima do teto não foi para o .1"
        assert b"\0" not in girado
        atual = (estado / "kernel.log").read_bytes()
        assert b"kernel-watch iniciado" in atual
        assert b"\0" not in atual

    def test_sem_nulos_o_arquivo_nao_e_reescrito(self, tmp_path: Path) -> None:
        log = tmp_path / "kernel.log"
        log.write_text("limpo\n", encoding="utf-8")
        antes = log.stat().st_ino
        _vigia(["--test-nulos", str(log)])
        assert log.stat().st_ino == antes
        assert log.read_text(encoding="utf-8") == "limpo\n"

    def test_com_nulos_so_os_nulos_saem(self, tmp_path: Path) -> None:
        log = tmp_path / "kernel.log"
        log.write_bytes(b"um\n\0\0\0dois\ntres\n")
        _vigia(["--test-nulos", str(log)])
        assert log.read_bytes() == b"um\ndois\ntres\n"
        assert not (tmp_path / "kernel.log.sem-nulos").exists()


class TestOsLeitoresLeemOGiradoETolerandoNulo:
    def test_o_exame_enxerga_a_linha_que_ficou_no_ponto_um(self, tmp_path: Path) -> None:
        log = tmp_path / "kernel.log"
        (tmp_path / "kernel.log.1").write_text("do-giro\n", encoding="utf-8")
        log.write_text("do-atual\n", encoding="utf-8")
        assert linhas_do_kernel_watch(log) == ["do-giro", "do-atual"]

    def test_o_exame_tira_os_nulos_e_aceita_so_o_ponto_um(self, tmp_path: Path) -> None:
        log = tmp_path / "kernel.log"
        (tmp_path / "kernel.log.1").write_bytes(b"a\0\0b\n")
        assert linhas_do_kernel_watch(log) == ["ab"]

    def test_o_storm_por_porta_conta_o_giro_e_o_atual(self, tmp_path: Path) -> None:
        dia = _dia(1)
        log = tmp_path / "kernel.log"
        (tmp_path / "kernel.log.1").write_text(
            f"{dia}T12:00:00-03:00 [USB-71] usb 3-4.1.3: device descriptor read/all, error -71\n",
            encoding="utf-8",
        )
        log.write_text(
            f"{dia}T13:00:00-03:00 [USB-71] usb 1-2: device descriptor read/all, error -71\n",
            encoding="utf-8",
        )
        laudo = storm_por_porta(log=log, raiz_usb=tmp_path / "usb", nomear=lambda _: None)
        assert sorted(p.porta for p in laudo.portas) == ["1-2", "3-4.1.3"]

    def test_o_log_que_acabou_de_girar_ainda_e_achado(self, tmp_path: Path) -> None:
        estado = tmp_path / ESTADO
        estado.mkdir(parents=True)
        (estado / "kernel.log.1").write_text("histórico\n", encoding="utf-8")
        assert log_do_kernel_watch(tmp_path) == estado / "kernel.log"


_PREAMBULO = textwrap.dedent(
    """
    set -uo pipefail
    HOME="$TMPHOME"
    warn() { printf 'WARN %s\\n' "$*"; }
    info() { printf 'INFO %s\\n' "$*"; }
    pass() { :; }
    conselho_de_instalacao() { :; }
    so_no_checkout() { :; }
    _o_endereco_do_storm() { :; }
    """
)


def _bloco_do_kernel_watch() -> str:
    fonte = DOCTOR.read_text(encoding="utf-8")
    i = fonte.index('    local log="${HOME}/.local/state/hefesto-dualsense4unix/kernel.log"')
    j = fonte.index("\n}\n", i)
    return fonte[i:j]


def _doctor(tmp_path: Path, atual: bytes | None, girado: bytes | None = None) -> str:
    estado = tmp_path / ESTADO
    estado.mkdir(parents=True)
    if atual is not None:
        (estado / "kernel.log").write_bytes(atual)
    if girado is not None:
        (estado / "kernel.log.1").write_bytes(girado)
    roteiro = _PREAMBULO + "\n_bloco() {\n" + _bloco_do_kernel_watch() + "\n}\n_bloco\n"
    r = subprocess.run(
        [BASH, "-c", roteiro],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        cwd=str(RAIZ),
        env=dict(os.environ, TMPHOME=str(tmp_path), HEFESTO_DOCTOR_JANELA_DIAS="7"),
    )
    return r.stdout + r.stderr


def _ddmm(dias_atras: int) -> str:
    d = datetime.date.today() - datetime.timedelta(days=dias_atras)
    return f"{d.day:02d}/{d.month:02d}"


class TestODoctor:
    def test_o_doctor_conta_e_data_o_que_ficou_no_ponto_um(self, tmp_path: Path) -> None:
        girado = f"{_dia(2)} 12:00:00 [USB-71] usb 3-4: error -71\n".encode()
        atual = b"# 2026-11-29 kernel-watch iniciado\n"
        saida = _doctor(tmp_path, atual, girado)
        assert "USB-71=1" in saida, saida
        assert f"a última em {_ddmm(2)}" in saida, saida

    def test_so_com_o_ponto_um_o_doctor_le_o_historico(self, tmp_path: Path) -> None:
        girado = f"{_dia(3)} 08:00:00 [USB-71] usb 3-4: error -71\n".encode()
        saida = _doctor(tmp_path, None, girado)
        assert "sem log do kernel-watch" not in saida, saida
        assert "USB-71=1" in saida, saida
        assert f"a última em {_ddmm(3)}" in saida, saida

    def test_um_trecho_de_nulos_no_meio_nao_esconde_a_ultima_ocorrencia(
        self, tmp_path: Path
    ) -> None:
        velho = f"{_dia(40)} 09:00:00 [USB-71] usb 3-4: error -71\n".encode()
        novo = f"{_dia(1)} 05:39:13 [USB-71] usb 3-4: error -71\n".encode()
        atual = b"# 2026-07-20 kernel-watch iniciado\n" + velho + b"\0" * 300 + b"\n" + novo
        saida = _doctor(tmp_path, atual)
        assert "USB-71=2" in saida, saida
        assert f"a última em {_ddmm(1)}" in saida, saida
        assert _ddmm(40) not in saida.split("a última em ")[1][:6], saida

    def test_o_doctor_nao_le_o_log_sem_o_dash_a(self) -> None:
        bloco = _bloco_do_kernel_watch()
        assert 'grep -ahF "[$1]"' in bloco
        assert "grep -acF '[BT-SEM-CONTADOR]'" in bloco
        assert '"${logs[@]}"' in bloco
