from __future__ import annotations

import ast
import contextlib
import os
import struct
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core.ds_output_report import BT_INPUT_CRC_SEED, bt_crc32
from hefesto_dualsense4unix.core.physical_report_reader import (
    BUTTONS2_OFFSET,
    CONTADOR_DE_REPORT_OFFSET,
    INPUT_REPORT_BT_SIZE,
    MOTION_WINDOW_LEN,
    PhysicalReportReader,
)
from hefesto_dualsense4unix.daemon.subsystems.gamepad import read_primary_calibration
from hefesto_dualsense4unix.integrations import uhid_gamepad as uhid

_PRODUTOS = {"dualsense": 0x0CE6, "edge": 0x0DF2}
_GIRO_E_ACELEROMETRO = slice(1 + 15, 1 + 15 + 12)
_CARIMBO = slice(1 + 15 + 12, 1 + 15 + 16)
_CALIBRACAO_DO_FISICO = bytes([0x05]) + bytes(range(0xA0, 0xA0 + 40))
_CALIBRACAO_CANONICA = bytes([0x05]) + bytes(range(40))


class _Relogio:
    def __init__(self) -> None:
        self.agora = 100.0

    def __call__(self) -> float:
        return self.agora


def _report(
    transporte: str, contador: int, giro_e_acel: bytes, carimbo: int, clique: bool = False
) -> bytes:
    janela = bytearray(MOTION_WINDOW_LEN)
    janela[0:12] = giro_e_acel
    janela[12:16] = carimbo.to_bytes(4, "little")
    if transporte == "cabo":
        cru = bytearray(64)
        cru[0], base = 0x01, 1
        cru[53] = 0x29
    else:
        cru = bytearray(INPUT_REPORT_BT_SIZE)
        cru[0], cru[1], base = 0x31, 0x01, 2
    cru[base : base + 6] = bytes([0x80, 0x80, 0x80, 0x80, 0, 0])
    inicio = base + CONTADOR_DE_REPORT_OFFSET
    cru[inicio : inicio + 4] = contador.to_bytes(4, "little")
    cru[base + 15 : base + 15 + MOTION_WINDOW_LEN] = janela
    cru[base + BUTTONS2_OFFSET] = 0x02 if clique else 0
    if transporte != "cabo":
        cru[-4:] = bt_crc32(cru[:-4], seed=BT_INPUT_CRC_SEED).to_bytes(4, "little")
    return bytes(cru)


class _Fio:
    def __init__(self, produto: int, calibracao: bytes | None = None, jogador: int = 1) -> None:
        self.relogio = _Relogio()
        self._leitura, self._escrita = os.pipe()
        os.set_blocking(self._leitura, False)
        os.set_blocking(self._escrita, False)
        self.pad = uhid.UhidDualSense(
            player=jogador,
            product=produto,
            calibration_0x05=calibracao,
            time_fn=self.relogio,
            sleep_fn=lambda _s: None,
        )
        self.pad._fd = self._escrita
        self.pad.set_motion_streaming(True)
        self.pad._game_open = True
        self.jogo = True
        self.leitor = PhysicalReportReader(
            lambda: None, self.pad, time_fn=self.relogio, jogo_aberto=lambda: self.jogo
        )

    def chega(self, report: bytes) -> None:
        self.relogio.agora += 0.004
        self.leitor._processar(report, self.relogio.agora)

    def o_jogo_leu(self) -> list[bytes]:
        return [r for r in self.tudo_que_o_jogo_leu() if any(r[_CARIMBO])]

    def tudo_que_o_jogo_leu(self) -> list[bytes]:
        lidos: list[bytes] = []
        with contextlib.suppress(BlockingIOError):
            pedaco = os.read(self._leitura, 65536)
            i = 0
            while i + 6 <= len(pedaco):
                tipo, tamanho = struct.unpack_from("<IH", pedaco, i)
                assert tipo == uhid.UHID_INPUT2
                lidos.append(pedaco[i + 6 : i + 6 + tamanho])
                i += 6 + tamanho
        return lidos

    def fechar(self) -> None:
        self.pad._fd = None
        for fd in (self._leitura, self._escrita):
            with contextlib.suppress(OSError):
                os.close(fd)


@pytest.fixture
def abrir() -> Iterator[type[_Fio]]:
    abertos: list[_Fio] = []

    class _Aberto(_Fio):
        def __init__(
            self, produto: int, calibracao: bytes | None = None, jogador: int = 1,
        ) -> None:
            super().__init__(produto, calibracao, jogador)
            abertos.append(self)

    yield _Aberto
    for fio in abertos:
        fio.fechar()


_GIRO_A = bytes([0x10, 0x01, 0x20, 0x02, 0x30, 0x03, 0x40, 0x04, 0x50, 0x05, 0x60, 0x06])
_GIRO_B = bytes([0x11, 0x81, 0x21, 0x82, 0x31, 0x83, 0x41, 0x84, 0x51, 0x85, 0x61, 0x86])


@pytest.mark.parametrize("jogador", [1, 2, 3, 4])
@pytest.mark.parametrize("produto", sorted(_PRODUTOS))
@pytest.mark.parametrize("transporte", ["cabo", "radio"])
def test_o_giro_e_o_acelerometro_do_fisico_chegam_ao_jogo_e_andam(
    abrir: type[_Fio], produto: str, transporte: str, jogador: int,
) -> None:
    fio = abrir(_PRODUTOS[produto], jogador=jogador)
    fio.chega(_report(transporte, 1, bytes(12), 4000))
    fio.o_jogo_leu()
    fio.chega(_report(transporte, 2, _GIRO_A, 5250))
    fio.chega(_report(transporte, 3, _GIRO_B, 6500))
    lidos = fio.o_jogo_leu()
    assert [r[_GIRO_E_ACELEROMETRO] for r in lidos] == [_GIRO_A, _GIRO_B]
    assert _GIRO_A != _GIRO_B


def _o_giro_chegou(lidos: list[bytes]) -> bool:
    return any(r[_GIRO_E_ACELEROMETRO] in (_GIRO_A, _GIRO_B) for r in lidos)


@pytest.mark.parametrize("jogador", [1, 2, 3, 4])
@pytest.mark.parametrize("transporte", ["cabo", "radio"])
def test_sem_jogo_aberto_o_movimento_nao_vai_ao_pad_e_os_botoes_vao(
    abrir: type[_Fio], transporte: str, jogador: int,
) -> None:
    fio = abrir(_PRODUTOS["dualsense"], jogador=jogador)
    fio.jogo = False
    for n in range(1, 201):
        fio.chega(_report(transporte, n, _GIRO_A if n % 2 else _GIRO_B, 4000 + n * 1250))
    assert not _o_giro_chegou(fio.tudo_que_o_jogo_leu())
    assert fio.pad.motion_forward_count == 0
    assert fio.pad.motion_streaming is False
    fio.pad.forward_buttons(frozenset({"cross"}))
    fio.chega(_report(transporte, 201, _GIRO_A, 300000, clique=True))
    lidos = fio.tudo_que_o_jogo_leu()
    assert any(r[1 + 7] & 0x20 for r in lidos)
    assert any(r[1 + BUTTONS2_OFFSET] & 0x02 for r in lidos)
    assert not _o_giro_chegou(lidos)


@pytest.mark.parametrize("transporte", ["cabo", "radio"])
def test_o_repasse_do_movimento_vira_com_o_jogo_no_primeiro_relato(
    abrir: type[_Fio], transporte: str,
) -> None:
    fio = abrir(_PRODUTOS["dualsense"])
    fio.jogo = False
    fio.chega(_report(transporte, 1, _GIRO_A, 4000))
    fio.chega(_report(transporte, 2, _GIRO_B, 5250))
    assert not _o_giro_chegou(fio.tudo_que_o_jogo_leu())
    fio.jogo = True
    fio.chega(_report(transporte, 3, _GIRO_A, 6500))
    assert [r[_GIRO_E_ACELEROMETRO] for r in fio.o_jogo_leu()] == [_GIRO_A]
    fio.chega(_report(transporte, 4, _GIRO_B, 7750))
    assert [r[_GIRO_E_ACELEROMETRO] for r in fio.o_jogo_leu()] == [_GIRO_B]
    fio.jogo = False
    fio.chega(_report(transporte, 5, _GIRO_A, 9000))
    fio.chega(_report(transporte, 6, _GIRO_B, 10250))
    assert not _o_giro_chegou(fio.tudo_que_o_jogo_leu())
    assert fio.pad.motion_streaming is False


def test_todo_leitor_do_servico_pergunta_o_jogo_ao_sinal_de_jogo() -> None:
    raiz = Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix"
    achados: dict[str, str] = {}
    for arquivo in sorted(raiz.rglob("*.py")):
        for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
            if not (isinstance(no, ast.Call) and getattr(no.func, "id", getattr(no.func, "attr", "")) == "PhysicalReportReader"):
                continue
            jogo = next((k.value for k in no.keywords if k.arg == "jogo_aberto"), None)
            corpo = jogo.body if isinstance(jogo, ast.Lambda) else None
            chama = corpo.func.id if isinstance(corpo, ast.Call) and isinstance(corpo.func, ast.Name) else ""
            achados[f"{arquivo.relative_to(raiz)}:{no.lineno}"] = chama
    assert len(achados) >= 2
    assert {lugar: chama for lugar, chama in achados.items() if chama != "_autoridade_do_jogo"} == {}


class _PadQueConta:
    player = 1
    game_open = True

    def __init__(self) -> None:
        self.streaming: list[bool] = []
        self.janelas: list[bytes] = []

    def set_motion_streaming(self, on: bool) -> None:
        self.streaming.append(bool(on))

    def forward_motion(self, janela: bytes) -> None:
        self.janelas.append(bytes(janela))


def _ate(condicao: Any, prazo: float = 3.0) -> bool:
    import time

    fim = time.monotonic() + prazo
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.005)
    return bool(condicao())


def _descritores() -> int:
    return len(os.listdir("/proc/self/fd"))


def test_o_controle_que_sai_e_volta_noutra_porta_segue_o_jogo_sem_descritor_preso() -> None:
    pad = _PadQueConta()
    jogo = [True]
    portas: list[str] = ["/dev/mentira-porta-1"]
    escritas: list[int] = []

    def abrir(_caminho: str) -> int:
        leitura, escrita = os.pipe()
        escritas.append(escrita)
        return leitura

    antes = _descritores()
    leitor = PhysicalReportReader(
        lambda: portas[-1], pad, opener=abrir, jogo_aberto=lambda: jogo[0]
    )
    leitor.start()
    try:
        assert _ate(lambda: pad.streaming == [True]), pad.streaming
        os.write(escritas[-1], _report("cabo", 1, _GIRO_A, 4000))
        assert _ate(lambda: len(pad.janelas) == 1)
        portas.append("/dev/mentira-porta-2")
        os.close(escritas[-1])
        assert _ate(lambda: pad.streaming == [True, False, True]), pad.streaming
        os.write(escritas[-1], _report("radio", 2, _GIRO_B, 5250))
        assert _ate(lambda: len(pad.janelas) == 2)
        assert pad.janelas[-1][:12] == _GIRO_B
        jogo[0] = False
        portas.append("/dev/mentira-porta-3")
        os.close(escritas[-1])
        assert _ate(lambda: len(escritas) == 3 and pad.streaming[-1] is False)
        os.write(escritas[-1], _report("cabo", 3, _GIRO_A, 6500))
        assert _ate(lambda: leitor._reports_seen == 3)
        assert len(pad.janelas) == 2
        assert pad.streaming == [True, False, True, False, False]
    finally:
        leitor.stop()
        with contextlib.suppress(OSError):
            os.close(escritas[-1])
    assert pad.streaming[-1] is False
    assert _descritores() == antes


def _doctor_do_movimento(jogo: str, tmp_path: Path) -> str:
    import subprocess

    doctor = Path(__file__).resolve().parents[2] / "scripts" / "doctor.sh"
    res = subprocess.run(
        ["bash", "-c",
         f'set --; source "{doctor}"; '
         "_vpad_motion_event_nodes() { printf 'event4242\\n'; }; "
         "_a_emulacao_do_daemon() { printf 'enabled=True\\nflavor=dualsense\\nbackend=uhid\\n"
         f"jogo={jogo}\\n'; }}; "
         "_motion_node_sample() { printf 'silencio\\n'; }; "
         "check_vpad_motion"],
        capture_output=True, text=True, timeout=60, check=False,
        env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "XDG_RUNTIME_DIR": str(tmp_path)},
    )
    assert res.returncode == 0, res.stderr
    return res.stdout


def test_o_doctor_sem_jogo_nao_acusa_o_giroscopio_parado_e_com_jogo_amostra(
    tmp_path: Path,
) -> None:
    sem_jogo = _doctor_do_movimento("daemon", tmp_path)
    assert "[WARN]" not in sem_jogo, sem_jogo
    assert "sem jogo aberto" in sem_jogo
    com_jogo = _doctor_do_movimento("game", tmp_path)
    assert "event4242" in com_jogo and "[WARN]" in com_jogo, com_jogo


def _blueprint() -> dict[str, Any]:
    return {
        "descriptor": bytes([0x05, 0x01, 0x09, 0x05, 0xA1, 0x01]),
        "features": {
            0x05: _CALIBRACAO_CANONICA,
            0x09: bytes([0x09]) + bytes.fromhex("aabbcc000001") + bytes(13),
            0x20: bytes([0x20]) + bytes(63),
        },
    }


def _daemon_com_o_fisico(calibracao: bytes | None) -> Any:
    controle = SimpleNamespace(read_calibration=lambda: calibracao)
    return SimpleNamespace(controller=controle)


@pytest.mark.parametrize("produto", sorted(_PRODUTOS))
def test_a_calibracao_que_o_jogo_le_e_a_do_fisico_lida_pelo_daemon(produto: str) -> None:
    lida = read_primary_calibration(_daemon_com_o_fisico(_CALIBRACAO_DO_FISICO))
    pad = uhid.UhidDualSense(
        player=1, product=_PRODUTOS[produto], blueprint=_blueprint(), calibration_0x05=lida,
    )
    assert pad._features_com_mac_proprio()[0x05] == _CALIBRACAO_DO_FISICO


def test_o_fisico_sem_calibracao_deixa_o_jogo_com_a_canonica() -> None:
    lida = read_primary_calibration(_daemon_com_o_fisico(None))
    pad = uhid.UhidDualSense(player=1, blueprint=_blueprint(), calibration_0x05=lida)
    assert pad._features_com_mac_proprio()[0x05] == _CALIBRACAO_CANONICA
