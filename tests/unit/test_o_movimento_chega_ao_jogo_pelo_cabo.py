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


def _relato(
    transporte: str, n: int, *, toque: bool = False, mic: bool = False,
    bateria: int = 0x08, fone: int = 0x01,
) -> bytes:
    cru = bytearray(_report(transporte, n, _GIRO_A if n % 2 else _GIRO_B, 4000 + n * 1250))
    base = 1 if transporte == "cabo" else 2
    cru[base + BUTTONS2_OFFSET] = (0x02 if toque else 0) | (0x04 if mic else 0)
    cru[base + 52], cru[base + 53] = bateria, fone
    if transporte != "cabo":
        cru[-4:] = bt_crc32(bytes(cru[:-4]), seed=BT_INPUT_CRC_SEED).to_bytes(4, "little")
    return bytes(cru)


class _PadDoLote:
    game_open = True

    def __init__(self, jogador: int = 1) -> None:
        self.player = jogador
        self.toques: list[bool] = []
        self.mics: list[bool] = []
        self.baterias: list[Any] = []
        self.fones: list[int] = []
        self.janelas: list[bytes] = []
        self.streaming: list[bool] = []

    def set_motion_streaming(self, on: bool) -> None:
        self.streaming.append(bool(on))

    def forward_motion(self, janela: bytes) -> None:
        self.janelas.append(bytes(janela))

    def forward_touchpad_click(self, pressed: bool) -> None:
        self.toques.append(pressed)

    def forward_mic_button(self, pressed: bool) -> None:
        self.mics.append(pressed)

    def forward_battery(self, percentual: Any, *, charging: bool, from_reader: bool) -> None:
        self.baterias.append(percentual)

    def forward_jack(self, status: int) -> None:
        self.fones.append(status)


class _Abridor:
    def __init__(self) -> None:
        self.aberturas = 0
        self.vivos: list[int] = []

    def __call__(self, _caminho: str) -> int:
        import socket

        leitura, escrita = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.aberturas += 1
        self.vivos.append(escrita.detach())
        return leitura.detach()

    def escrever(self, relato: bytes) -> None:
        for fd in list(self.vivos):
            try:
                os.write(fd, relato)
            except OSError:
                self.vivos.remove(fd)
                with contextlib.suppress(OSError):
                    os.close(fd)

    def fechar(self) -> None:
        for fd in self.vivos:
            with contextlib.suppress(OSError):
                os.close(fd)
        self.vivos.clear()


class _Controle:
    def __init__(
        self, caminho: str, transporte: str = "cabo", *, jogador: int = 1,
        com_hidapi: bool = False, pad: Any = None,
    ) -> None:
        import socket

        from hefesto_dualsense4unix.core import backend_pydualsense as bk

        self.transporte = transporte
        self.caminho = caminho
        lado, self._escrita = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self._escrita.setblocking(False)
        lado.setblocking(False)
        self._lado = lado
        dispositivo: Any = (
            _HidapiDeMentira(lado) if com_hidapi else bk._DispositivoPorFd(lado.detach())
        )
        self.handle = bk._PinnedPyDualSense(caminho.encode(), is_edge=False, dispositivo=dispositivo)
        tipo = bk.ConnectionType.USB if transporte == "cabo" else bk.ConnectionType.BT
        self.handle.determineConnectionType = lambda: self.handle._fixar_o_transporte(tipo)
        self.handle.init()
        self.abridor = _Abridor()
        self.jogo = [False]
        self.pad = pad if pad is not None else _PadDoLote(jogador)
        self.contadores: list[int] = []
        self.leitor = PhysicalReportReader(
            lambda: self.caminho, self.pad, opener=self.abridor,
            jogo_aberto=lambda: self.jogo[0],
        )
        observar = self.leitor._observe_contador

        def contar(report: bytes, base: int) -> None:
            inicio = base + CONTADOR_DE_REPORT_OFFSET
            self.contadores.append(int.from_bytes(report[inicio : inicio + 4], "little"))
            observar(report, base)

        self.leitor._observe_contador = contar  # type: ignore[method-assign]

    def chega(self, relato: bytes) -> None:
        self._escrita.send(relato)
        self.abridor.escrever(relato)

    def ligar(self) -> None:
        from hefesto_dualsense4unix.core.physical_report_reader import fonte_do_lote

        assert _ate(lambda: getattr(fonte_do_lote(self.caminho), "voltas", 0) > 0)
        self.leitor.start()

    def fechar(self) -> None:
        self.leitor.stop()
        self.handle.close()
        self.abridor.fechar()
        self._escrita.close()
        with contextlib.suppress(OSError):
            self._lado.close()


class _HidapiDeMentira:
    def __init__(self, lado: Any) -> None:
        self._lado = lado

    def read(self, length: int, timeout_ms: int = 0) -> bytes | None:
        try:
            return bytes(self._lado.recv(length))
        except BlockingIOError:
            return None

    def write(self, data: Any) -> int:
        return len(bytes(data))

    def close(self) -> None:
        self._lado.close()


@pytest.fixture
def controles(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[_Controle]]:
    from hefesto_dualsense4unix.core import backend_pydualsense as bk

    real = bk._ler_sem_espera

    def sem_espera(dispositivo: Any) -> None:
        if isinstance(dispositivo, _HidapiDeMentira):
            return
        real(dispositivo)

    monkeypatch.setattr(bk, "_ler_sem_espera", sem_espera)
    feitos: list[_Controle] = []
    yield feitos
    for controle in feitos:
        controle.fechar()


@pytest.mark.parametrize("com_hidapi", [False, True], ids=["fd_do_broker", "hidapi"])
@pytest.mark.parametrize("transporte", ["cabo", "radio"])
def test_sem_jogo_o_lote_entrega_todo_relato_e_o_clique_curto_nao_se_perde(
    controles: list[_Controle], transporte: str, com_hidapi: bool,
) -> None:
    from hefesto_dualsense4unix.core.physical_report_reader import fonte_do_lote

    controle = _Controle(f"/dev/mentira-lote-{transporte}-{com_hidapi}", transporte,
                         com_hidapi=com_hidapi)
    controles.append(controle)
    controle.ligar()
    assert _ate(lambda: controle.leitor.no_lote)
    for n in range(1, 65):
        controle.chega(_relato(transporte, n, toque=n == 10, mic=n == 20,
                               bateria=0x08 if n < 40 else 0x05, fone=0x01 if n < 50 else 0x00))
    assert _ate(lambda: controle.contadores[-1:] == [64])
    assert controle.contadores == list(range(1, 65))
    assert controle.pad.toques == [False, True, False]
    assert controle.pad.mics == [False, True, False]
    assert controle.pad.baterias == [85, 55]
    assert controle.pad.fones == [0x01, 0x00]
    assert controle.pad.janelas == []
    assert controle.abridor.aberturas == 0
    fonte = fonte_do_lote(controle.caminho)
    assert fonte is not None and fonte.assinantes == 1
    controle.handle.close()
    assert _ate(lambda: controle.abridor.aberturas == 1, prazo=0.25)
    assert fonte_do_lote(controle.caminho) is None


@pytest.mark.parametrize("transporte", ["cabo", "radio"])
def test_a_virada_do_jogo_nao_perde_nem_repete_relato_e_o_movimento_chega_no_primeiro_do_fd(
    controles: list[_Controle], transporte: str,
) -> None:
    import threading
    import time

    from hefesto_dualsense4unix.core.physical_report_reader import avisar_que_o_jogo_mudou

    controle = _Controle(f"/dev/mentira-virada-{transporte}", transporte)
    controles.append(controle)
    controle.ligar()
    assert _ate(lambda: controle.leitor.no_lote)
    parar = threading.Event()
    escritos: list[float] = []

    def alimentar() -> None:
        n = 0
        while not parar.is_set():
            n += 1
            controle.chega(_relato(transporte, n, toque=bool(n % 2)))
            escritos.append(time.monotonic())
            time.sleep(0.002)

    fio = threading.Thread(target=alimentar, daemon=True)
    fio.start()
    try:
        for jogo in (True, False, True, False):
            time.sleep(0.15)
            controle.jogo[0] = jogo
            avisar_que_o_jogo_mudou()
            if jogo:
                assert _ate(lambda: controle.abridor.vivos != [] and controle.pad.janelas != [])
            else:
                assert _ate(lambda: controle.leitor.no_lote)
        time.sleep(0.1)
    finally:
        parar.set()
        fio.join()
    total = len(escritos)
    assert _ate(lambda: controle.contadores[-1:] == [total]), controle.contadores[-3:]
    assert controle.contadores == list(range(1, total + 1))
    assert controle.abridor.aberturas == 2
    assert controle.abridor.vivos == []
    carimbos = [int.from_bytes(j[12:16], "little") for j in controle.pad.janelas]
    assert carimbos == sorted(set(carimbos))
    assert controle.pad.streaming == [False, True, False, True, False]
    alternou = [a != b for a, b in zip(controle.pad.toques, controle.pad.toques[1:], strict=False)]
    assert all(alternou)


class _PadXbox:
    backend = "uinput"
    player = 1

    def forward_analog(self, **_eixos: int) -> None:
        return None

    def forward_buttons(self, _apertados: frozenset[str]) -> None:
        return None


def test_no_modo_xbox_o_lote_segue_o_mudo_e_sem_pad_virtual_ninguem_assina(
    controles: list[_Controle],
) -> None:
    from hefesto_dualsense4unix.core.physical_report_reader import fonte_do_lote
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import start_motion_reader

    sem_pad = _Controle("/dev/mentira-sem-pad", "radio")
    controles.append(sem_pad)
    daemon = SimpleNamespace(controller=SimpleNamespace(hidraw_path=lambda: sem_pad.caminho),
                             _motion_reader=None)
    start_motion_reader(daemon, None)
    assert daemon._motion_reader is None
    fonte = fonte_do_lote(sem_pad.caminho)
    assert fonte is not None
    assert _ate(lambda: fonte.voltas > 3)
    assert fonte.assinantes == 0
    xbox = _Controle("/dev/mentira-xbox", "cabo", pad=_PadXbox())
    controles.append(xbox)
    xbox.ligar()
    assert _ate(lambda: xbox.leitor.no_lote)
    for n in range(1, 11):
        xbox.chega(_relato("cabo", n, toque=n == 5, mic=n == 6))
    assert _ate(lambda: xbox.contadores[-1:] == [10])
    assert _ate(lambda: xbox.leitor.mudo, prazo=2.0)
    assert xbox.leitor.no_lote
    xbox.chega(_relato("cabo", 11))
    assert _ate(lambda: not xbox.leitor.mudo)
    xbox.jogo[0] = True
    assert _ate(lambda: xbox.abridor.vivos != [])
    xbox.chega(_relato("cabo", 12))
    assert _ate(lambda: xbox.contadores[-1:] == [12])
    assert xbox.contadores == list(range(1, 13))
    assert xbox.leitor.quedas_do_lote == 0


class _FonteNaMao:
    def __init__(self, caminho: str) -> None:
        import threading

        from hefesto_dualsense4unix.core.physical_report_reader import FonteDoLote

        self._acordou = threading.Event()
        self.fonte = FonteDoLote(caminho, self._acordou.set).publicar()
        self.fila: list[bytes] = []
        self.andando = threading.Event()
        self.andando.set()
        self._parar = threading.Event()
        self._fio = threading.Thread(target=self._girar, daemon=True)
        self._fio.start()

    def _girar(self) -> None:
        import time

        while not self._parar.is_set():
            if self.andando.is_set():
                comecou = time.monotonic()
                lote, self.fila = self.fila, []
                self.fonte.entregar(lote, comecou)
            self._acordou.wait(0.008)
            self._acordou.clear()

    def entregue(self) -> bool:
        if self.fila:
            return False
        volta = self.fonte.voltas
        return _ate(lambda: self.fonte.voltas >= volta + 2, prazo=0.5)

    def parar(self) -> None:
        self._parar.set()
        self._fio.join()
        self.fonte.encerrar()


def test_o_fio_do_controle_parado_ou_morto_devolve_o_leitor_ao_proprio_descritor_com_fato_no_log(
) -> None:
    import structlog

    mao = _FonteNaMao("/dev/mentira-rede")
    abridor = _Abridor()
    pad = _PadDoLote()
    leitor = PhysicalReportReader(lambda: "/dev/mentira-rede", pad, opener=abridor,
                                  jogo_aberto=lambda: False)
    try:
        with structlog.testing.capture_logs() as registros:
            leitor.start()
            assert _ate(lambda: leitor.no_lote)
            mao.fila.append(_relato("radio", 1, toque=True))
            assert _ate(lambda: pad.toques == [True])
            mao.andando.clear()
            assert _ate(lambda: abridor.vivos != [], prazo=2.0)
            assert leitor.quedas_do_lote == 1
            abridor.escrever(_relato("radio", 2, toque=False, mic=True))
            assert _ate(lambda: pad.toques == [True, False] and pad.mics[-1:] == [True])
            mao.andando.set()
            assert _ate(lambda: leitor.no_lote)
            assert _ate(lambda: _sem_par(abridor))
            mao.parar()
            assert _ate(lambda: abridor.aberturas == 2 and not leitor.no_lote, prazo=0.25)
        eventos = [r["event"] for r in registros]
        assert "motion_reader_lote_parou" in eventos
        assert "motion_reader_lote_caiu" in eventos
    finally:
        leitor.stop()
        abridor.fechar()
        mao.parar()


def _sem_par(abridor: _Abridor) -> bool:
    abridor.escrever(b"")
    return abridor.vivos == []


@pytest.mark.parametrize("ordem", [(1, 2, 3, 4), (4, 2, 1, 3)])
def test_p1_a_p4_no_cabo_e_no_radio_fecham_o_descritor_sem_jogo_reabrem_com_jogo_e_seguem_noutra_porta(
    ordem: tuple[int, ...],
) -> None:
    from hefesto_dualsense4unix.core.physical_report_reader import avisar_que_o_jogo_mudou

    antes = _descritores()
    transporte = {1: "cabo", 2: "radio", 3: "radio", 4: "cabo"}
    portas = {j: [f"/dev/mentira-p{j}-porta-1"] for j in ordem}
    maos = {j: _FonteNaMao(portas[j][-1]) for j in ordem}
    abridores = {j: _Abridor() for j in ordem}
    pads = {j: _PadDoLote(j) for j in ordem}
    jogo = [False]
    leitores = {
        j: PhysicalReportReader(lambda _j=j: portas[_j][-1], pads[j], opener=abridores[j],
                                jogo_aberto=lambda: jogo[0])
        for j in ordem
    }
    try:
        for leitor in leitores.values():
            leitor.start()
        assert _ate(lambda: all(lt.no_lote for lt in leitores.values()))
        sem_jogo = _descritores()
        assert all(a.aberturas == 0 for a in abridores.values())
        for j in ordem:
            maos[j].fila.append(_relato(transporte[j], 1, toque=True))
        assert _ate(lambda: all(p.toques == [True] for p in pads.values()))
        jogo[0] = True
        avisar_que_o_jogo_mudou()
        assert _ate(lambda: all(len(a.vivos) == 1 for a in abridores.values()))
        assert _descritores() == sem_jogo + 2 * len(ordem)
        for j in ordem:
            abridores[j].escrever(_relato(transporte[j], 2))
        assert _ate(lambda: all(len(p.janelas) == 1 for p in pads.values()))
        jogo[0] = False
        avisar_que_o_jogo_mudou()
        for j in ordem:
            abridores[j].escrever(_relato(transporte[j], 3))
        assert _ate(lambda: all(lt.no_lote for lt in leitores.values()))
        assert _ate(lambda: all(_sem_par(a) for a in abridores.values()))
        assert _descritores() == sem_jogo
        volta = ordem[1]
        velha = maos[volta]
        maos[volta] = _FonteNaMao(f"/dev/mentira-p{volta}-porta-2")
        portas[volta].append(maos[volta].fonte.caminho)
        velha.parar()
        assert _ate(lambda: maos[volta].fonte.assinantes == 1)
        assert velha.fonte.assinantes == 0
        assert _ate(lambda: leitores[volta].no_lote)
        assert abridores[volta].aberturas == 1
        maos[volta].fila.append(_relato("radio" if transporte[volta] == "cabo" else "cabo", 4))
        assert _ate(maos[volta].entregue)
        assert pads[volta].toques[-1:] == [False]
        jogo[0] = True
        avisar_que_o_jogo_mudou()
        assert _ate(lambda: len(abridores[volta].vivos) == 1)
        abridores[volta].escrever(_relato("radio" if transporte[volta] == "cabo" else "cabo", 5))
        assert _ate(lambda: len(pads[volta].janelas) == 2)
        assert all(p.janelas[0][:12] in (_GIRO_A, _GIRO_B) for p in pads.values())
    finally:
        for leitor in leitores.values():
            leitor.stop()
        for abridor in abridores.values():
            abridor.fechar()
        for mao in maos.values():
            mao.parar()
    assert _descritores() == antes


def test_a_borda_do_sinal_de_jogo_acorda_o_leitor_do_lote_na_hora() -> None:
    from hefesto_dualsense4unix.daemon.subsystems.game_signal import GameSignal

    sinal = GameSignal()
    mao = _FonteNaMao("/dev/mentira-borda")
    abridor = _Abridor()
    leitor = PhysicalReportReader(lambda: "/dev/mentira-borda", _PadDoLote(), opener=abridor,
                                  jogo_aberto=lambda: sinal.authority == "game")
    try:
        leitor.start()
        assert _ate(lambda: leitor.no_lote)
        mao.andando.clear()
        sinal.evaluate("game", session_open=True)
        assert _ate(lambda: abridor.aberturas == 1, prazo=0.2)
    finally:
        leitor.stop()
        abridor.fechar()
        mao.parar()


def _carimbo(janela: bytes) -> int:
    return int.from_bytes(janela[12:16], "little")


@pytest.mark.parametrize("abertura", ["rapida", "com_uma_volta_no_meio"])
def test_o_relato_que_chega_enquanto_o_descritor_reabre_e_o_primeiro_movimento_pelo_lote(
    abertura: str,
) -> None:
    from hefesto_dualsense4unix.core.physical_report_reader import avisar_que_o_jogo_mudou

    caminho = f"/dev/mentira-reabre-{abertura}"
    mao = _FonteNaMao(caminho)
    abridor = _Abridor()
    pad = _PadDoLote()
    jogo = [False]

    def abrir(c: str) -> int:
        mao.fila.append(_relato("radio", 5))
        if abertura == "com_uma_volta_no_meio":
            assert _ate(mao.entregue, prazo=1.0)
        return abridor(c)

    leitor = PhysicalReportReader(lambda: caminho, pad, opener=abrir, jogo_aberto=lambda: jogo[0])
    try:
        leitor.start()
        assert _ate(lambda: leitor.no_lote)
        mao.fila.append(_relato("radio", 4, toque=True))
        assert _ate(lambda: pad.toques == [True])
        jogo[0] = True
        avisar_que_o_jogo_mudou()
        assert _ate(lambda: len(pad.janelas) == 1)
        assert _carimbo(pad.janelas[0]) == _carimbo(_relato("radio", 5)[2 + 15:])
        assert _ate(lambda: mao.fonte.assinantes == 0 and abridor.vivos != [])
        for n in (3, 5, 6):
            abridor.escrever(_relato("radio", n))
        assert _ate(lambda: len(pad.janelas) == 2)
        assert [_carimbo(j) for j in pad.janelas] == [
            _carimbo(_relato("radio", n)[2 + 15:]) for n in (5, 6)
        ]
        assert pad.toques == [True, False]
    finally:
        leitor.stop()
        abridor.fechar()
        mao.parar()


def test_o_controle_que_volta_com_o_contador_do_comeco_nao_fica_mudo() -> None:
    caminho = "/dev/mentira-contador-do-comeco"
    mao = _FonteNaMao(caminho)
    abridor = _Abridor()
    pad = _PadDoLote()
    leitor = PhysicalReportReader(lambda: caminho, pad, opener=abridor, jogo_aberto=lambda: False)
    nova: _FonteNaMao | None = None
    try:
        leitor.start()
        assert _ate(lambda: leitor.no_lote)
        mao.fila.append(_relato("radio", 1_000_000, toque=True))
        assert _ate(lambda: pad.toques == [True])
        mao.parar()
        assert _ate(lambda: abridor.vivos != [])
        abridor.escrever(_relato("cabo", 1, mic=True))
        assert _ate(lambda: pad.toques == [True, False] and pad.mics[-1:] == [True])
        nova = _FonteNaMao(caminho)
        assert _ate(lambda: leitor.no_lote and nova is not None and nova.fonte.assinantes == 1)
        nova.fila.append(_relato("cabo", 2, toque=True))
        assert _ate(lambda: pad.toques == [True, False, True] and pad.mics[-1:] == [False])
    finally:
        leitor.stop()
        abridor.fechar()
        mao.parar()
        if nova is not None:
            nova.parar()


_NOMES_DO_RITMO = {
    "REPORT_THREAD_THROTTLE_SEC",
    "REPORT_THREAD_THROTTLE_MAX_SEC",
    "LIMITE_DO_LOTE_S",
    "PRAZO_DA_VIRADA_S",
}
_FUNCOES_DO_RITMO = {
    "FonteDoLote",
    "_girar_a_volta",
    "_dormir_a_volta",
    "_esvaziar_a_fila",
    "_fonte_que_serve",
    "_seguir_pelo_lote",
    "_receber_o_lote",
    "_alcancar_o_lote",
    "_mudar_para_o_lote",
}


def _ritmos_medidos(volta: str | None) -> list[float]:
    import subprocess
    import sys
    import textwrap

    import hefesto_dualsense4unix

    roteiro = textwrap.dedent(f"""
        import importlib.util, re, sys
        from pathlib import Path
        import hefesto_dualsense4unix.core as core
        arquivo = Path(core.__file__).parent / "ritmo_do_fio.py"
        texto = arquivo.read_text(encoding="utf-8")
        if {volta is not None!r}:
            texto, trocas = re.subn(
                r"(?m)^(VOLTA_DO_LEITOR_S: Final\\[float\\] = )[0-9.]+", r"\\g<1>{volta}", texto)
            assert trocas == 1
        nome = "hefesto_dualsense4unix.core.ritmo_do_fio"
        modulo = importlib.util.module_from_spec(importlib.util.spec_from_loader(nome, None))
        exec(compile(texto, str(arquivo), "exec"), modulo.__dict__)
        sys.modules[nome] = modulo
        from hefesto_dualsense4unix.core import backend_pydualsense as bk
        from hefesto_dualsense4unix.core import physical_report_reader as prr
        print(modulo.VOLTA_DO_LEITOR_S, bk.REPORT_THREAD_THROTTLE_SEC,
              bk.REPORT_THREAD_THROTTLE_MAX_SEC, prr.LIMITE_DO_LOTE_S, prr.PRAZO_DA_VIRADA_S)
    """)
    ambiente = {
        k: v for k, v in os.environ.items() if k != "HEFESTO_DUALSENSE4UNIX_REPORT_THROTTLE_SEC"
    }
    ambiente["PYTHONPATH"] = str(Path(hefesto_dualsense4unix.__file__).resolve().parents[1])
    saida = subprocess.run(
        [sys.executable, "-c", roteiro], env=ambiente, capture_output=True, text=True,
        timeout=60, check=False,
    )
    assert saida.returncode == 0, saida.stderr[-2000:]
    return [float(x) for x in saida.stdout.split()[-5:]]


def test_o_ritmo_do_fio_da_saida_e_do_lote_do_movimento_sai_de_uma_constante_so() -> None:
    import hefesto_dualsense4unix.core.backend_pydualsense as bk
    import hefesto_dualsense4unix.core.physical_report_reader as prr

    hoje = _ritmos_medidos(None)
    trocado = _ritmos_medidos("0.011")
    escala = trocado[0] / hoje[0]
    assert escala != 1.0
    for antes, depois in zip(hoje[1:], trocado[1:], strict=True):
        assert depois == pytest.approx(antes * escala)
    for modulo in (bk, prr):
        arvore = ast.parse(Path(str(modulo.__file__)).read_text(encoding="utf-8"))
        for no in ast.walk(arvore):
            alvo = None
            if isinstance(no, ast.Assign | ast.AnnAssign):
                alvos = no.targets if isinstance(no, ast.Assign) else [no.target]
                nomes = {a.id for a in alvos if isinstance(a, ast.Name)}
                alvo = nomes & _NOMES_DO_RITMO
            elif isinstance(no, ast.FunctionDef | ast.ClassDef) and no.name in _FUNCOES_DO_RITMO:
                alvo = {no.name}
            if not alvo:
                continue
            soltos = [
                c.value for c in ast.walk(no)
                if isinstance(c, ast.Constant) and isinstance(c.value, float) and c.value
            ]
            assert soltos == [], (modulo.__name__, alvo, soltos)


def test_o_lote_sai_depois_da_escrita_da_volta_e_nao_atrasa_luz_vibracao_nem_gatilho(
    controles: list[_Controle],
) -> None:
    from hefesto_dualsense4unix.core.physical_report_reader import fonte_do_lote

    controle = _Controle("/dev/mentira-ordem-da-volta", "cabo")
    controles.append(controle)
    handle = controle.handle
    eventos: list[tuple[int, str]] = []
    volta = [0]
    esvaziar = handle._esvaziar_a_fila

    def contar_a_volta() -> list[Any]:
        volta[0] += 1
        return esvaziar()

    def preparar() -> list[int]:
        return [0x02, volta[0] & 0xFF] + [0] * 46

    def escrever(_quadro: list[int], geracao: int | None = None) -> int:
        eventos.append((volta[0], "escrita"))
        return 48

    handle._esvaziar_a_fila = contar_a_volta
    handle.prepareReport = preparar
    handle.writeReport = escrever
    fonte = fonte_do_lote(controle.caminho)
    assert fonte is not None
    fonte.assinar(lambda _relatos, _comecou: eventos.append((volta[0], "lote")))
    assert _ate(lambda: sum(1 for _v, e in eventos if e == "lote") >= 6)
    voltas = sorted({v for v, _e in eventos})[1:-1]
    assert voltas
    for v in voltas:
        assert [e for w, e in eventos if w == v] == ["escrita", "lote"], (v, eventos)
