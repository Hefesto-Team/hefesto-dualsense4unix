from __future__ import annotations

import fcntl
import os
from types import SimpleNamespace
from typing import Any

import pytest
from pydualsense.event_system import Event

from hefesto_dualsense4unix.core.backend_pydualsense import PyDualSenseController
from hefesto_dualsense4unix.core.ds_output_report import bt_crc32

STARLIGHT_BLUE = "AA:BB:CC:00:00:01"
WHITE = "AA:BB:CC:00:00:02"
_HIDIOCSFEATURE_47 = (3 << 30) | (47 << 16) | (ord("H") << 8) | 0x06


class _Handle:

    def __init__(self, path: bytes, *, radio: bool = True) -> None:
        self._pinned_path = path
        self.conType = SimpleNamespace(name="BT" if radio else "USB")
        self.ps_pressed = Event()
        self.dpad_up = Event()
        self.r2_changed = Event()


def _backend() -> PyDualSenseController:
    from hefesto_dualsense4unix.core.evdev_reader import EvdevReader

    reader = EvdevReader(device_path=None)
    reader._device_path = None
    return PyDualSenseController(evdev_reader=reader)


def _mesa(**handles: _Handle) -> PyDualSenseController:
    inst = _backend()
    inst._handles = dict(handles)
    inst._primary_key = next(iter(handles))
    return inst


def _uniq(key: str) -> str:
    uniq = PyDualSenseController._key_to_uniq(key)
    assert uniq is not None
    return str(uniq)


class _Hidraw:
    def __init__(self) -> None:
        self.escritas: list[tuple[str, int, bytes]] = []
        self._caminhos: dict[int, str] = {}
        self.dono_do_caminho: dict[str, str] = {}

    def abrir(self, caminho: str) -> int:
        fd = os.open(os.devnull, os.O_RDONLY)
        self._caminhos[fd] = caminho
        return fd

    def ioctl(self, fd: int, pedido: int, buf: Any, mutavel: bool = False) -> int:
        if pedido & 0xFF == 0x08 and pedido >> 30 == 2:
            nome = self.dono_do_caminho.get(self._caminhos[fd], "").encode() + b"\0"
            buf[: len(nome)] = nome
            return len(nome)
        self.escritas.append((self._caminhos[fd], pedido, bytes(buf)))
        return len(buf)


@pytest.fixture()
def hidraw(monkeypatch: pytest.MonkeyPatch) -> _Hidraw:
    dubl = _Hidraw()
    monkeypatch.setattr(fcntl, "ioctl", dubl.ioctl)
    return dubl


def _mesa_no_hidraw(hidraw: _Hidraw, **handles: _Handle) -> PyDualSenseController:
    inst = _mesa(**handles)
    for key, handle in handles.items():
        hidraw.dono_do_caminho[os.fsdecode(handle._pinned_path)] = key
    inst.set_feature_opener(hidraw.abrir)
    return inst


def test_o_verbo_escreve_o_0x08_so_no_controle_pedido(hidraw: _Hidraw) -> None:
    azul, branco = _Handle(b"/dev/hidraw-falso-3"), _Handle(b"/dev/hidraw-falso-5")
    inst = _mesa_no_hidraw(hidraw, **{STARLIGHT_BLUE: azul, WHITE: branco})

    assert inst.desligar_o_controle(_uniq(WHITE)) is True

    assert [(caminho, pedido) for caminho, pedido, _ in hidraw.escritas] == [
        ("/dev/hidraw-falso-5", _HIDIOCSFEATURE_47)
    ]


def test_o_pedido_e_o_0x08_com_valor_2_assinado_com_a_semente_de_escrita(
    hidraw: _Hidraw,
) -> None:
    inst = _mesa_no_hidraw(hidraw, **{WHITE: _Handle(b"/dev/hidraw-falso-5")})

    inst.desligar_o_controle(_uniq(WHITE))

    ((_, _, dados),) = hidraw.escritas
    assert len(dados) == 47
    assert dados[0] == 0x08 and dados[1] == 0x02
    assert dados[2:43] == bytes(41)
    assert int.from_bytes(dados[43:], "little") == bt_crc32(dados[:43], seed=0x53)
    assert int.from_bytes(dados[43:], "little") != bt_crc32(dados[:43], seed=0xA3), (
        "a semente da LEITURA (0xA3) o firmware recusa"
    )


def test_no_cabo_o_verbo_recusa_sem_escrever(hidraw: _Hidraw) -> None:
    inst = _mesa_no_hidraw(hidraw, **{STARLIGHT_BLUE: _Handle(b"/dev/hidraw-falso-3", radio=False)})

    assert inst.desligar_o_controle(_uniq(STARLIGHT_BLUE)) is False
    assert hidraw.escritas == []


def test_endereco_que_nao_esta_na_mesa_nao_escreve(hidraw: _Hidraw) -> None:
    inst = _mesa_no_hidraw(hidraw, **{STARLIGHT_BLUE: _Handle(b"/dev/hidraw-falso-3")})

    assert inst.desligar_o_controle(_uniq(WHITE)) is False
    assert hidraw.escritas == []


def test_o_hidraw_que_recusa_devolve_falso(
    hidraw: _Hidraw, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _recusa(*_a: Any, **_k: Any) -> int:
        raise OSError(32, "Broken pipe")

    monkeypatch.setattr(fcntl, "ioctl", _recusa)
    inst = _mesa_no_hidraw(hidraw, **{WHITE: _Handle(b"/dev/hidraw-falso-5")})

    assert inst.desligar_o_controle(_uniq(WHITE)) is False


def _connect(
    inst: PyDualSenseController, monkeypatch: pytest.MonkeyPatch, handles: dict[str, _Handle]
) -> None:
    chaves = list(handles)

    def _enumerar() -> list[tuple[str, str, bool]]:
        return [(k, f"/dev/hidraw-falso-{i}", False) for i, k in enumerate(chaves)]

    def _abrir(path: str, *, is_edge: bool = False) -> _Handle:
        return handles[chaves[int(path.rsplit("-", 1)[1])]]

    monkeypatch.setattr(inst, "_enumerate_device_keys", _enumerar)
    monkeypatch.setattr(inst, "_open_one", _abrir)
    monkeypatch.setattr(inst, "_refresh_sysfs_leds", lambda: None)
    monkeypatch.setattr(inst, "_conhecer_o_firmware", lambda key, handle: None)
    monkeypatch.setattr(inst, "assumir_volume_padrao_na_adocao", lambda key, handle: None)
    monkeypatch.setattr(inst, "_reapply_desired", lambda key, handle: None)
    monkeypatch.setattr(inst, "reassert_resolved_outputs", lambda: None)
    monkeypatch.setattr(inst, "_recompute_primary", lambda: None)
    inst.connect()


def test_o_servico_nao_fica_na_borda_do_ps_de_handle_nenhum(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mesa = {
        STARLIGHT_BLUE: _Handle(b"/dev/hidraw-falso-3"),
        WHITE: _Handle(b"/dev/hidraw-falso-5"),
        "AA:BB:CC:00:00:03": _Handle(b"/dev/hidraw-falso-7", radio=False),
        "AA:BB:CC:00:00:04": _Handle(b"/dev/hidraw-falso-9", radio=False),
    }
    inst = _backend()
    _connect(inst, monkeypatch, mesa)

    assert set(inst._handles) == set(mesa)
    for handle in mesa.values():
        assert handle.ps_pressed.available
        assert handle.ps_pressed._event_handler == []
        assert handle.dpad_up._event_handler == []
        assert handle.r2_changed._event_handler == []
