from __future__ import annotations

import asyncio
import errno
import socket
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from pydualsense.enums import ConnectionType
from pydualsense.pydualsense import DSAudio, DSBattery, DSLight, DSState, DSTrigger

from hefesto_dualsense4unix.core import backend_pydualsense as bp
from hefesto_dualsense4unix.core import evdev_reader
from hefesto_dualsense4unix.core import relogio_da_conexao as rel
from hefesto_dualsense4unix.core import saida_presa
from hefesto_dualsense4unix.core.backend_pydualsense import PyDualSenseController
from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.daemon import connection as conn

MESAS = {
    "um-cabo": ("usb",),
    "um-radio": ("bt",),
    "quatro-misturados": ("usb", "bt", "bt", "usb"),
}


class _Handle:
    def __init__(self, path: bytes, transporte: str) -> None:
        self._pinned_path = path
        self.closed = False
        self.conType = SimpleNamespace(name=transporte.upper())
        self.state = SimpleNamespace()
        self.connected = True

    def close(self) -> None:
        self.closed = True


@pytest.fixture(autouse=True)
def _ambiente(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(evdev_reader, "discover_gamepads", lambda **_k: [])
    monkeypatch.setattr(bp, "TETO_DA_ABERTURA_NA_VOLTA_SEC", 0.5)
    rel.RELOGIO.limpar()
    saida_presa.limpar()
    yield
    rel.RELOGIO.limpar()
    saida_presa.limpar()


def _mesa(de_pe: tuple[str, ...]) -> tuple[PyDualSenseController, list[_Handle]]:
    chaves = [
        (f"aa:bb:cc:00:00:0{n + 1}", f"/ensaio/hidraw{n}".encode(), False)
        for n in range(len(de_pe))
    ]
    transportes = {path: t for (_m, path, _e), t in zip(chaves, de_pe, strict=True)}
    abertos: list[_Handle] = []
    ctl = PyDualSenseController()
    ctl._enumerate_device_keys = lambda: chaves  # type: ignore[method-assign]

    def abrir(path: bytes, *, is_edge: bool) -> _Handle:
        del is_edge
        handle = _Handle(path, transportes[path])
        abertos.append(handle)
        return handle

    ctl._open_one = abrir  # type: ignore[method-assign]
    return ctl, abertos


@pytest.mark.parametrize("mesa", sorted(MESAS))
def test_o_handle_morto_se_troca_e_os_vizinhos_ficam(mesa: str) -> None:
    ctl, abertos = _mesa(MESAS[mesa])
    ctl.connect()
    assert ctl.is_connected()

    for chave in sorted(ctl._handles):
        antes = dict(ctl._handles)
        morto = antes[chave]
        morto.connected = False

        ctl.connect()

        assert morto.closed
        novo = ctl._handles[chave]
        assert novo is not morto and novo.connected
        assert novo._pinned_path == morto._pinned_path
        assert {k: h for k, h in ctl._handles.items() if k != chave} == {
            k: h for k, h in antes.items() if k != chave
        }
        assert ctl.is_connected()
        assert set(ctl.alvos_conectados()) == set(antes)
    assert len(abertos) == 2 * len(MESAS[mesa])


@pytest.mark.parametrize("mesa", sorted(MESAS))
def test_o_evdev_do_primario_se_liga_com_a_trava_do_backend_solta(mesa: str) -> None:
    ctl, _abertos = _mesa(MESAS[mesa])
    visto: list[tuple[str, bool]] = []

    def espiar(nome: str) -> None:
        de_verdade = getattr(ctl._evdev, nome)

        def espiao(*a: Any, **k: Any) -> Any:
            livre: list[bool] = []

            def tentar() -> None:
                livre.append(ctl._io_lock.acquire(timeout=0.2))
                if livre[0]:
                    ctl._io_lock.release()

            fio = threading.Thread(target=tentar)
            fio.start()
            fio.join()
            visto.append((nome, livre[0]))
            return de_verdade(*a, **k)

        setattr(ctl._evdev, nome, espiao)

    espiar("retarget")
    espiar("refresh_device")
    gestos = {
        "a volta": ctl.connect,
        "a carta": ctl.seguir_a_carta,
        "o número pedido": lambda: ctl.seguir_o_numero_pedido(sorted(ctl._handles)),
        "a vaga": ctl._ds_depois_da_vaga,
    }
    for nome, gesto in gestos.items():
        if ctl._handles:
            ctl._posto_vago_de = ctl._primary_key
            ctl._primary_key = None
        visto.clear()

        gesto()

        assert ctl._primary_key is not None, nome
        assert [n for n, _ in visto] == ["retarget", "refresh_device"], (nome, visto)
        assert all(livre for _, livre in visto), (
            f"{nome}: o nó do evdev foi procurado com a trava do backend na mão"
        )


def test_o_handle_que_esta_fechando_nao_se_troca() -> None:
    ctl, abertos = _mesa(MESAS["um-cabo"])
    ctl.connect()
    handle = next(iter(ctl._handles.values()))
    handle.connected = False
    handle._fechando = True  # type: ignore[attr-defined]

    ctl.connect()

    assert ctl._handles[next(iter(ctl._handles))] is handle
    assert len(abertos) == 1


class _Diario:
    def __init__(self) -> None:
        self.linhas: list[tuple[str, dict[str, Any]]] = []

    def _guardar(self, evento: str, **campos: Any) -> None:
        self.linhas.append((evento, campos))

    debug = info = warning = error = _guardar

    def eventos(self, nome: str) -> list[dict[str, Any]]:
        return [campos for evento, campos in self.linhas if evento == nome]


class _NoQueTropeca(bp._DispositivoPorFd):
    def __init__(self, fd: int) -> None:
        super().__init__(fd)
        self.tropecou = threading.Event()

    def write(self, data: bytes) -> int:
        if not self.tropecou.is_set():
            self.tropecou.set()
            raise OSError(errno.EPROTO, "Protocol error")
        return super().write(data)


@pytest.fixture
def no_do_disco(tmp_path: Path) -> Iterator[tuple[bytes, socket.socket, int]]:
    caminho = tmp_path / "hidraw7"
    caminho.write_bytes(b"")
    nosso, do_kernel = socket.socketpair()
    yield str(caminho).encode(), do_kernel, nosso.detach()
    do_kernel.close()


def _handle(path: bytes, dispositivo: bp._DispositivoPorFd) -> bp._PinnedPyDualSense:
    h = bp._PinnedPyDualSense(path, is_edge=False, dispositivo=dispositivo)
    h.device = dispositivo
    h.is_edge = False
    h.light = DSLight()
    h.audio = DSAudio()
    h.triggerL = DSTrigger()
    h.triggerR = DSTrigger()
    h.state = DSState()
    h.battery = DSBattery()
    h.conType = ConnectionType.USB
    h.input_report_length = 64
    h.output_report_length = 48
    h.ds_thread = True
    h.connected = True
    h._throttle_sec = 0.002
    return h


def _girar(h: bp._PinnedPyDualSense) -> threading.Thread:
    fio = threading.Thread(target=h.sendReport, daemon=True, name="volta")
    h.report_thread = fio
    fio.start()
    return fio


def test_o_tropeco_no_hidraw_vai_ao_diario(
    monkeypatch: pytest.MonkeyPatch, no_do_disco: tuple[bytes, socket.socket, int]
) -> None:
    diario = _Diario()
    monkeypatch.setattr(bp, "logger", diario)
    caminho, _kernel, fd = no_do_disco
    dispositivo = _NoQueTropeca(fd)
    h = _handle(caminho, dispositivo)

    _girar(h).join(timeout=5.0)

    assert dispositivo.tropecou.is_set()
    assert h.connected is False
    assert diario.eventos("report_thread_saiu") == [
        {"path": caminho, "tipo": "OSError", "errno": errno.EPROTO}
    ]


def test_o_fecho_e_o_no_que_saiu_ficam_calados(
    monkeypatch: pytest.MonkeyPatch, no_do_disco: tuple[bytes, socket.socket, int],
    tmp_path: Path,
) -> None:
    diario = _Diario()
    monkeypatch.setattr(bp, "logger", diario)
    caminho, _kernel, fd = no_do_disco
    h = _handle(caminho, bp._DispositivoPorFd(fd))
    montar = h.prepareReport

    def fechar_no_meio_da_volta() -> Any:
        h._baixar_o_sinal()
        return montar()

    h.prepareReport = fechar_no_meio_da_volta  # type: ignore[method-assign]
    _girar(h).join(timeout=5.0)
    h.close()

    nosso, do_kernel = socket.socketpair()
    saiu = _handle(str(tmp_path / "hidraw8").encode(), bp._DispositivoPorFd(nosso.detach()))
    do_kernel.close()
    _girar(saiu).join(timeout=5.0)

    assert saiu.connected is False
    assert diario.eventos("report_thread_saiu") == []


def test_a_leitura_que_tropeca_avisa_a_queda_uma_vez_e_o_fecho_nao(
    monkeypatch: pytest.MonkeyPatch, no_do_disco: tuple[bytes, socket.socket, int],
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(bp, "logger", _Diario())
    caminho, _kernel, fd = no_do_disco
    quedas: list[str] = []
    h = _handle(caminho, _NoQueTropeca(fd))
    h._ao_cair = lambda: quedas.append("tropeço")

    _girar(h).join(timeout=5.0)

    assert h.connected is False
    assert quedas == ["tropeço"]

    nosso, do_kernel = socket.socketpair()
    fechado = _handle(str(tmp_path / "hidraw9").encode(), bp._DispositivoPorFd(nosso.detach()))
    fechado._ao_cair = lambda: quedas.append("fecho")
    montar = fechado.prepareReport

    def fechar_no_meio_da_volta() -> Any:
        fechado._baixar_o_sinal()
        return montar()

    fechado.prepareReport = fechar_no_meio_da_volta  # type: ignore[method-assign]
    _girar(fechado).join(timeout=5.0)
    fechado.close()
    do_kernel.close()

    assert quedas == ["tropeço"]


@pytest.mark.parametrize("mesa", sorted(MESAS))
def test_todo_handle_da_mesa_avisa_a_queda_ao_controlador(mesa: str) -> None:
    ctl, _abertos = _mesa(MESAS[mesa])
    quedas: list[int] = []
    ctl.ouvir_as_quedas(lambda: quedas.append(1))
    ctl.connect()

    for n, handle in enumerate(sorted(ctl._handles.values(), key=lambda h: h._pinned_path)):
        handle.connected = False
        handle._ao_cair()
        assert len(quedas) == n + 1


def test_o_handle_que_ja_chega_morto_avisa_a_queda_na_hora() -> None:
    ctl, _abertos = _mesa(MESAS["quatro-misturados"])
    quedas: list[int] = []
    ctl.ouvir_as_quedas(lambda: quedas.append(1))
    abrir = ctl._open_one

    def abrir_morto(path: bytes, *, is_edge: bool) -> Any:
        handle = abrir(path, is_edge=is_edge)
        if path.endswith(b"hidraw2"):
            handle.connected = False
        return handle

    ctl._open_one = abrir_morto  # type: ignore[method-assign]
    ctl.connect()

    assert quedas == [1]


class _MesaDeQuatro:
    def __init__(self) -> None:
        self.connects: list[float] = []
        self.primary_uniq = None
        self.ouvinte: Any = None

    def connect(self) -> None:
        self.connects.append(time.monotonic())

    def is_connected(self) -> bool:
        return True

    def get_transport(self) -> str:
        return "usb"

    def ouvir_as_quedas(self, ouvinte: Any) -> None:
        self.ouvinte = ouvinte


PRAZO_DA_VOLTA_DEPOIS_DA_QUEDA_S = 1.0


def test_com_os_outros_de_pe_a_queda_de_um_acorda_a_volta_na_hora() -> None:
    async def _ensaio() -> float:
        mesa = _MesaDeQuatro()
        fios = ThreadPoolExecutor(2)
        parar = asyncio.Event()

        async def _bloqueante(funcao: Any, *args: Any) -> Any:
            return await asyncio.get_running_loop().run_in_executor(fios, funcao, *args)

        daemon = SimpleNamespace(
            controller=mesa,
            bus=EventBus(),
            store=None,
            _stop_event=parar,
            _is_stopping=parar.is_set,
            _run_blocking=_bloqueante,
            _arm_input_grace=lambda: None,
            is_native_mode=lambda: False,
            _tasks=[],
        )
        watch = SimpleNamespace(poll=lambda: False)
        tarefa = asyncio.create_task(conn.reconnect_loop(daemon, input_watch=watch))  # type: ignore[arg-type]
        try:
            fim = time.monotonic() + 5.0
            while mesa.ouvinte is None or not mesa.connects:
                assert time.monotonic() < fim, "a volta não armou o ouvido das quedas"
                await asyncio.sleep(0.01)
            await asyncio.sleep(0.3)
            antes = len(mesa.connects)
            comeco = time.monotonic()
            await asyncio.to_thread(mesa.ouvinte)
            while len(mesa.connects) == antes and time.monotonic() - comeco < 3.0:
                await asyncio.sleep(0.01)
            return time.monotonic() - comeco
        finally:
            parar.set()
            tarefa.cancel()
            await asyncio.gather(tarefa, return_exceptions=True)
            fios.shutdown(wait=False)

    gasto = asyncio.run(_ensaio())
    assert gasto < PRAZO_DA_VOLTA_DEPOIS_DA_QUEDA_S, (
        f"a leitura de um controle caiu com os outros de pé e a volta levou {gasto:.2f} s"
    )


class _NoDeSaida:
    def __init__(self) -> None:
        self.escritas = 0
        self.vence = False

    def write(self, dados: bytes) -> int:
        self.escritas += 1
        if self.vence:
            raise TimeoutError(errno.ETIMEDOUT, "a saída não aceitou o relatório no prazo")
        return len(dados)


def _handle_de_saida(path: bytes, transporte: str) -> tuple[bp._PinnedPyDualSense, _NoDeSaida]:
    no = _NoDeSaida()
    handle = bp._PinnedPyDualSense(path, is_edge=False)
    handle.device = no
    handle.conType = ConnectionType[transporte]
    return handle, no


def _o_recuo_acabou(chave: str, recuo: float | None = None) -> None:
    passo = saida_presa._presas[chave][1] if recuo is None else recuo
    saida_presa._presas[chave] = (time.monotonic() - 0.001, passo)


_QUADRO = [0x02] + [0] * 47


@pytest.mark.parametrize("transporte", ["USB", "BT"])
def test_a_escrita_que_vence_cala_o_no_e_o_vizinho_segue(transporte: str) -> None:
    preso, no = _handle_de_saida(b"/ensaio/hidraw7", transporte)
    vizinho, no_do_vizinho = _handle_de_saida(b"/ensaio/hidraw8", transporte)
    chave = preso._chave_da_saida
    no.vence = True

    with pytest.raises(TimeoutError):
        preso.writeReport(list(_QUADRO))
    assert no.escritas == 1
    assert saida_presa._presas[chave][1] == saida_presa.RECUO_INICIAL_S

    assert preso.writeReport(list(_QUADRO)) == 0
    assert preso._a_saida_espera_a_entrada(time.monotonic()) is True
    reaberto, no_reaberto = _handle_de_saida(b"/ensaio/hidraw7", transporte)
    assert reaberto.writeReport(list(_QUADRO)) == 0
    assert (no.escritas, no_reaberto.escritas) == (1, 0), "no recuo, nada chega ao nó preso"

    assert vizinho.writeReport(list(_QUADRO)) == len(_QUADRO)
    assert vizinho._a_saida_espera_a_entrada(time.monotonic()) is False
    assert no_do_vizinho.escritas == 1, "o recuo é do nó que venceu, não da mesa"

    for esperado in (2 * saida_presa.RECUO_INICIAL_S, 4 * saida_presa.RECUO_INICIAL_S):
        _o_recuo_acabou(chave)
        with pytest.raises(TimeoutError):
            preso.writeReport(list(_QUADRO))
        assert saida_presa._presas[chave][1] == esperado
    _o_recuo_acabou(chave, saida_presa.RECUO_MAX_S)
    with pytest.raises(TimeoutError):
        preso.writeReport(list(_QUADRO))
    assert saida_presa._presas[chave][1] == saida_presa.RECUO_MAX_S

    _o_recuo_acabou(chave)
    no.vence = False
    assert preso.writeReport(list(_QUADRO)) == len(_QUADRO)
    assert chave not in saida_presa._presas, "a escrita que sai encerra o recuo"
    assert preso._a_saida_espera_a_entrada(time.monotonic()) is False


@pytest.mark.parametrize("transporte", ["USB", "BT"])
def test_a_saida_espera_a_entrada_muda_em_todo_transporte(transporte: str) -> None:
    handle, _no = _handle_de_saida(b"/ensaio/hidraw7", transporte)
    agora = time.monotonic()

    assert handle._a_saida_espera_a_entrada(agora) is False
    handle._leitura_vazia_desde = agora - bp.LEITURA_VAZIA_AVISO_SEC / 2
    assert handle._a_saida_espera_a_entrada(agora) is False
    handle._leitura_vazia_desde = agora - 2 * bp.LEITURA_VAZIA_AVISO_SEC
    assert handle._a_saida_espera_a_entrada(agora) is True
