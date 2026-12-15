from __future__ import annotations

import ast
import types
from pathlib import Path

import hidapi
import pytest

from hefesto_dualsense4unix.core import backend_pydualsense as bp


class _HidDevice:
    def __init__(self) -> None:
        self.bloqueante = True


def _trocar_o_modo(dev: _HidDevice, nonblock: int) -> int:
    dev.bloqueante = not nonblock
    return 0


@pytest.fixture(autouse=True)
def _o_c_do_hidapi(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        hidapi, "hidapi", types.SimpleNamespace(hid_set_nonblocking=_trocar_o_modo)
    )


class _DevComFila:
    def __init__(self) -> None:
        self._device = _HidDevice()

    def read(self, _n: int) -> bytes:
        return bytes(_n)


def test_throttle_default_positivo() -> None:
    assert bp.REPORT_THREAD_THROTTLE_SEC > 0


def test_pinned_override_de_sendreport() -> None:
    import pydualsense

    assert (
        bp._PinnedPyDualSense.sendReport is not pydualsense.pydualsense.sendReport
    )


def _make_inst() -> bp._PinnedPyDualSense:
    inst = bp._PinnedPyDualSense.__new__(bp._PinnedPyDualSense)
    inst.input_report_length = 64
    inst.connected = True
    inst.ds_thread = True
    inst._throttle_sec = bp.REPORT_THREAD_THROTTLE_SEC
    inst._last_out_report = None
    inst._last_write_at = 0.0
    inst._last_change_at = float("-inf")
    inst._output_muted = False
    inst._rumble_active = False
    inst._rumble_stop_pending = False
    return inst


def test_sendreport_throttla_e_escreve_so_quando_muda(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inst = _make_inst()

    calls = {"read": 0, "write": 0, "sleep": 0}
    reports = [[0] * 64, [0] * 64, [1] + [0] * 63]

    class _FakeDev(_DevComFila):
        def read(self, _n: int) -> bytes:
            calls["read"] += 1
            return bytes(_n)

    inst.device = _FakeDev()

    def _count_write(_r: object, **_geracao: object) -> None:
        calls["write"] += 1

    monkeypatch.setattr(inst, "readInput", lambda _r: None)
    monkeypatch.setattr(inst, "prepareReport", lambda: reports[min(calls["sleep"], 2)])
    monkeypatch.setattr(inst, "writeReport", _count_write)

    def _fake_sleep(secs: float) -> None:
        assert secs == bp.REPORT_THREAD_THROTTLE_SEC
        calls["sleep"] += 1
        if calls["sleep"] >= 3:
            inst.ds_thread = False

    monkeypatch.setattr(bp.time, "sleep", _fake_sleep)

    inst.sendReport()

    assert calls["sleep"] == 3
    assert calls["read"] >= 3
    assert calls["write"] == 2


def test_sendreport_keepalive_reescreve_report_identico(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inst = _make_inst()

    calls = {"write": 0, "sleep": 0}
    now = {"t": 100.0}

    inst.device = _DevComFila()
    monkeypatch.setattr(inst, "readInput", lambda _r: None)
    monkeypatch.setattr(inst, "prepareReport", lambda: [0] * 64)
    def _count_write(_r: object, **_geracao: object) -> None:
        calls["write"] += 1

    monkeypatch.setattr(inst, "writeReport", _count_write)
    monkeypatch.setattr(bp.time, "monotonic", lambda: now["t"])

    def _fake_sleep(_secs: float) -> None:
        calls["sleep"] += 1
        now["t"] += bp.OUT_REPORT_KEEPALIVE_SEC + 0.01
        if calls["sleep"] >= 3:
            inst.ds_thread = False

    monkeypatch.setattr(bp.time, "sleep", _fake_sleep)

    inst.sendReport()

    assert calls["write"] == 3


def test_sendreport_mutado_nao_escreve_nem_keepalive(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inst = _make_inst()
    inst._output_muted = True

    calls = {"write": 0, "sleep": 0}
    now = {"t": 100.0}

    inst.device = _DevComFila()
    monkeypatch.setattr(inst, "readInput", lambda _r: None)
    monkeypatch.setattr(inst, "prepareReport", lambda: [0] * 64)

    def _count_write(_r: object, **_geracao: object) -> None:
        calls["write"] += 1

    monkeypatch.setattr(inst, "writeReport", _count_write)
    monkeypatch.setattr(bp.time, "monotonic", lambda: now["t"])

    def _fake_sleep(_secs: float) -> None:
        calls["sleep"] += 1
        now["t"] += bp.OUT_REPORT_KEEPALIVE_SEC + 0.01
        if calls["sleep"] >= 3:
            inst.ds_thread = False

    monkeypatch.setattr(bp.time, "sleep", _fake_sleep)

    inst.sendReport()

    assert calls["write"] == 0
    assert calls["sleep"] == 3


def test_set_output_mute_propaga_e_forca_reassert_ao_desmutar() -> None:
    ctl = bp.PyDualSenseController()

    class _FakeHandle:
        def __init__(self) -> None:
            self._output_muted = False
            self._last_out_report: list[int] | None = [1, 2, 3]

    h1, h2 = _FakeHandle(), _FakeHandle()
    ctl._handles = {"aa": h1, "bb": h2}  # type: ignore[dict-item]

    ctl.set_output_mute(True)
    assert h1._output_muted and h2._output_muted
    assert h1._last_out_report == [1, 2, 3]

    ctl.set_output_mute(False)
    assert not h1._output_muted and not h2._output_muted
    assert h1._last_out_report is None
    assert h2._last_out_report is None


def test_sendreport_encerra_em_oserror(monkeypatch: pytest.MonkeyPatch) -> None:
    inst = bp._PinnedPyDualSense.__new__(bp._PinnedPyDualSense)
    inst.input_report_length = 64
    inst.connected = True
    inst.ds_thread = True

    class _BoomDev(_DevComFila):
        def read(self, _n: int) -> bytes:
            raise OSError("device foi embora")

    inst.device = _BoomDev()
    inst.sendReport()

    assert inst.connected is False
    assert inst.device._device.bloqueante is False, "saiu antes de chegar ao `read`"


def test_o_ritmo_da_leitura_conta_so_quem_divide_o_adaptador(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.integrations import radio_da_mesa

    chaves = [f"02fe0000000{n}" for n in range(1, 5)]
    transportes = dict(zip(chaves, ("usb", "bt", "bt", "bt"), strict=True))
    adaptadores = dict(zip(chaves, ("", "hci0", "hci1", "hci1"), strict=True))
    fios = {
        chave: types.SimpleNamespace(
            transporte=transportes[chave], _throttle_sec=0.0, _piso_de_escrita_sec=0.0)
        for chave in chaves
    }
    controlador = bp.PyDualSenseController
    monkeypatch.setattr(controlador, "_detect_transport", staticmethod(lambda fio: fio.transporte))
    monkeypatch.setattr(controlador, "_key_to_uniq", staticmethod(lambda chave: chave))
    monkeypatch.setattr(
        radio_da_mesa, "adaptador_por_uniq", lambda uniqs: {u: adaptadores[u] for u in uniqs}
    )
    backend = controlador.__new__(controlador)
    backend._handles = fios
    backend._aplicar_os_pisos_de_escrita_locked()
    um = bp.REPORT_THREAD_THROTTLE_SEC
    assert [fios[chave]._throttle_sec for chave in chaves] == [um, um, um * 2, um * 2]
    arvore = ast.parse(Path(str(bp.__file__)).read_text(encoding="utf-8"))
    quem_grava = {
        funcao.name
        for funcao in ast.walk(arvore)
        if isinstance(funcao, ast.FunctionDef)
        for no in ast.walk(funcao)
        if isinstance(no, ast.Assign | ast.AugAssign | ast.AnnAssign)
        for alvo in (no.targets if isinstance(no, ast.Assign) else [no.target])
        if isinstance(alvo, ast.Attribute) and alvo.attr == "_throttle_sec"
    }
    assert quem_grava == {"__init__", "_aplicar_os_pisos_de_escrita_locked"}, quem_grava
