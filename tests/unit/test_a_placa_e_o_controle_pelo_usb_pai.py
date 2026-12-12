from __future__ import annotations

import pytest

from hefesto_dualsense4unix.app import mic_monitor as mm
from hefesto_dualsense4unix.app.mic_monitor import (
    CasamentoUSB,
    escolher_fonte,
    escolher_sink,
    sinks_dualsense,
)
from hefesto_dualsense4unix.integrations import porta_do_som
from hefesto_dualsense4unix.integrations.usb_pai import (
    dispositivo_usb_pai,
    usb_pai_por_no,
    usb_pai_por_uniq,
)
from tests.unit import pactl_json_de_mentira as pj


_CABO_A = "aa:bb:cc:00:00:ab"
_CABO_B = "aa:bb:cc:00:00:03"
_RADIO_A = "aa:bb:cc:00:00:d8"
_RADIO_B = "aa:bb:cc:00:00:f0"

_RAIZ = "/sys/devices/pci0000:00/0000:00:08.1/0000:0c:00.3/usb3"
_USB_DO_CABO_A = f"{_RAIZ}/3-2"
_USB_DO_CABO_B = f"{_RAIZ}/3-3"

_SINK_A = (
    "alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Wireless_"
    "Controller-00.analog-surround-40"
)
_SINK_B = (
    "alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Wireless_"
    "Controller-00.2.analog-surround-40"
)

_SINKS_CURTO = (
    f"19595\talsa_output.pci-0000_0c_00.4.iec958-stereo\tPipeWire"
    f"\ts32le 2ch 48000Hz\tSUSPENDED\n"
    f"29553\t{_SINK_A}\tPipeWire\ts16le 4ch 48000Hz\tSUSPENDED\n"
    f"29574\t{_SINK_B}\tPipeWire\ts16le 4ch 48000Hz\tSUSPENDED\n"
    f"33286\talsa_output.pci-0000_0a_00.1.hdmi-stereo\tPipeWire"
    f"\ts16le 2ch 48000Hz\tSUSPENDED\n"
)

_SINKS_LONGO = f"""Sink #19595
\tState: SUSPENDED
\tName: alsa_output.pci-0000_0c_00.4.iec958-stereo
\tDescription: Starship/Matisse HD Audio Controller Estéreo digital (IEC958)
\tProperties:
\t\tsysfs.path = "/devices/pci0000:00/0000:00:08.1/0000:0c:00.4/sound/card1"
Sink #29553
\tState: SUSPENDED
\tName: {_SINK_A}
\tDescription: DualSense wireless controller (PS5) Surround analógico 4.0
\tProperties:
\t\talsa.card = "3"
\t\tsysfs.path = "{_RAIZ.removeprefix("/sys")}/3-2/3-2:1.0/sound/card3"
\tPorts:
\t\tanalog-output: Analog Output (type: Analog, priority: 9900)
Sink #29574
\tState: SUSPENDED
\tName: {_SINK_B}
\tDescription: DualSense wireless controller (PS5) Surround analógico 4.0
\tProperties:
\t\talsa.card = "2"
\t\tsysfs.path = "{_RAIZ.removeprefix("/sys")}/3-3/3-3:1.0/sound/card2"
"""


def _casamento(uniqs: dict[str, str], nos: dict[str, str]) -> CasamentoUSB:
    return CasamentoUSB(por_uniq=dict(uniqs), por_no=dict(nos))


_USB_POR_UNIQ = {
    _CABO_A: _USB_DO_CABO_A,
    _CABO_B: _USB_DO_CABO_B,
    _RADIO_A: "",
    _RADIO_B: "",
}
_USB_POR_SINK = {
    _SINK_A: _USB_DO_CABO_A,
    _SINK_B: _USB_DO_CABO_B,
    "alsa_output.pci-0000_0c_00.4.iec958-stereo": "",
}


def test_cada_placa_vai_para_o_seu_controle_e_nao_para_o_vizinho() -> None:
    usb = _casamento(_USB_POR_UNIQ, _USB_POR_SINK)
    sinks = sinks_dualsense(_SINKS_CURTO)
    todos = [_CABO_A, _CABO_B, _RADIO_A, _RADIO_B]

    assert escolher_sink(sinks, _CABO_A, todos, usb) == _SINK_A
    assert escolher_sink(sinks, _CABO_B, todos, usb) == _SINK_B
    assert escolher_sink(sinks, _RADIO_A, todos, usb) is None
    assert escolher_sink(sinks, _RADIO_B, todos, usb) is None


def test_sem_o_casamento_por_usb_os_quatro_ficam_sem_placa() -> None:
    sinks = sinks_dualsense(_SINKS_CURTO)
    todos = [_CABO_A, _CABO_B, _RADIO_A, _RADIO_B]
    for uniq in todos:
        assert escolher_sink(sinks, uniq, todos, None) is None


def test_o_nome_nao_serve_de_prova_o_par_e_cruzado() -> None:
    usb = _casamento(_USB_POR_UNIQ, _USB_POR_SINK)
    sinks = sinks_dualsense(_SINKS_CURTO)
    todos = [_CABO_A, _CABO_B]
    assert escolher_sink(sinks, _CABO_A, todos, usb) == _SINK_A
    assert escolher_sink(sinks, _CABO_B, todos, usb) != _SINK_A


def test_um_controle_no_radio_sozinho_nao_herda_a_placa_de_outro_aparelho() -> None:
    usb = _casamento({_RADIO_A: ""}, {_SINK_A: _USB_DO_CABO_A})
    assert escolher_sink([_SINK_A], _RADIO_A, [_RADIO_A], usb) is None
    no_cabo = _casamento({_RADIO_A: _USB_DO_CABO_A}, {_SINK_A: _USB_DO_CABO_A})
    assert escolher_sink([_SINK_A], _RADIO_A, [_RADIO_A], no_cabo) == _SINK_A


def test_no_virtual_nao_veta_a_ponte_de_mic_por_bluetooth_continua_valendo() -> None:
    ponte = "hefesto_dualsense_bt_0000d8"
    usb = _casamento({_RADIO_A: ""}, {ponte: ""})
    assert escolher_fonte([ponte], _RADIO_A, [_RADIO_A], usb) == ponte


def test_a_mesma_resposta_com_um_dois_e_quatro_controles() -> None:
    usb = _casamento(_USB_POR_UNIQ, _USB_POR_SINK)
    sinks = sinks_dualsense(_SINKS_CURTO)
    for mesa in ([_CABO_A], [_CABO_A, _RADIO_A], [_CABO_A, _CABO_B, _RADIO_A, _RADIO_B]):
        assert escolher_sink(sinks, _CABO_A, list(mesa), usb) == _SINK_A


_FALSO_SYSFS = {
    f"{_USB_DO_CABO_A}/busnum",
    f"{_USB_DO_CABO_A}/devnum",
    f"{_USB_DO_CABO_B}/busnum",
    f"{_USB_DO_CABO_B}/devnum",
}


def _existe(caminho: str) -> bool:
    return caminho in _FALSO_SYSFS


def test_a_subida_para_no_dispositivo_e_nao_na_interface_nem_no_barramento() -> None:
    hid = f"{_USB_DO_CABO_A}/3-2:1.3/0003:054C:0CE6.0022"
    som = f"{_USB_DO_CABO_A}/3-2:1.0/sound/card3"
    achado_hid = dispositivo_usb_pai(hid, existe=_existe, real=lambda c: c)
    achado_som = dispositivo_usb_pai(som, existe=_existe, real=lambda c: c)
    assert achado_hid == _USB_DO_CABO_A
    assert achado_som == _USB_DO_CABO_A
    outro = dispositivo_usb_pai(
        f"{_USB_DO_CABO_B}/3-3:1.0/sound/card2", existe=_existe, real=lambda c: c
    )
    assert outro != achado_som


def test_o_radio_nao_tem_dispositivo_usb_e_isso_e_uma_resposta() -> None:
    virtual = "/sys/devices/virtual/misc/uhid/0005:054C:0CE6.0020"
    assert dispositivo_usb_pai(virtual, existe=_existe, real=lambda c: c) == ""


def _servidor_de_som(argv: list[str]) -> str | None:
    if pj.e_lista_json(argv, "sinks"):
        return pj.json_do_longo(_SINKS_LONGO)
    return None


def test_a_porta_acha_o_sysfs_de_cada_no() -> None:
    mapa = porta_do_som.sysfs_por_no("sinks", _servidor_de_som)
    assert mapa is not None
    assert mapa[_SINK_A].endswith("/3-2/3-2:1.0/sound/card3")
    assert mapa[_SINK_B].endswith("/3-3/3-3:1.0/sound/card2")
    assert "alsa_output.pci-0000_0c_00.4.iec958-stereo" in mapa


def test_a_porta_atravessa_o_servidor_ate_o_dispositivo_usb() -> None:
    mapa = porta_do_som.sysfs_por_no("sinks", _servidor_de_som)
    assert mapa is not None
    por_no = usb_pai_por_no(mapa, existe=_existe, real=lambda c: c)
    assert por_no[_SINK_A] == _USB_DO_CABO_A
    assert por_no[_SINK_B] == _USB_DO_CABO_B
    assert por_no["alsa_output.pci-0000_0c_00.4.iec958-stereo"] == ""


def test_o_uniq_do_kernel_leva_ao_dispositivo_usb_sem_olhar_ordem() -> None:
    uevents = {
        "/sys/class/hidraw/hidraw10/device/uevent": (
            f"HID_NAME=DualSense Wireless Controller\nHID_UNIQ={_CABO_B.upper()}\n"
        ),
        "/sys/class/hidraw/hidraw8/device/uevent": (
            f"HID_NAME=DualSense Wireless Controller\nHID_UNIQ={_CABO_A}\n"
        ),
        "/sys/class/hidraw/hidraw5/device/uevent": (
            f"HID_NAME=DualSense Wireless Controller\nHID_UNIQ={_RADIO_A}\n"
        ),
        "/sys/class/hidraw/hidraw0/device/uevent": "HID_NAME=CX 2.4G Wireless Receiver\n",
    }
    reais = {
        "/sys/class/hidraw/hidraw10/device": f"{_USB_DO_CABO_B}/3-3:1.3/0003:054C:0CE6",
        "/sys/class/hidraw/hidraw8/device": f"{_USB_DO_CABO_A}/3-2:1.3/0003:054C:0CE6",
        "/sys/class/hidraw/hidraw5/device": "/sys/devices/virtual/misc/uhid/0005:054C",
        "/sys/class/hidraw/hidraw0/device": "/sys/devices/virtual/misc/uhid/0003:AAAA",
    }
    achado = usb_pai_por_uniq(
        [_CABO_A, _CABO_B, _RADIO_A],
        listar=lambda _raiz: ["hidraw0", "hidraw10", "hidraw5", "hidraw8"],
        ler=lambda caminho: uevents.get(caminho, ""),
        existe=_existe,
        real=lambda c: reais.get(c, c),
    )
    assert achado == {
        _CABO_A: _USB_DO_CABO_A,
        _CABO_B: _USB_DO_CABO_B,
        _RADIO_A: "",
    }


def _monitor_do_ensaio(
    monkeypatch: pytest.MonkeyPatch,
    registro: list[list[str]] | None = None,
    *,
    com_json: bool = True,
) -> mm.MicMonitor:

    def _runner(cmd: list[str]) -> str:
        if registro is not None:
            registro.append(list(cmd))
        if cmd[:4] == ["pactl", "list", "sinks", "short"]:
            return _SINKS_CURTO
        if com_json and pj.e_lista_json(cmd, "sinks"):
            return pj.json_do_longo(_SINKS_LONGO)
        if cmd[:2] == ["pactl", "get-sink-mute"]:
            return "Mute: yes" if cmd[2] == _SINK_A else "Mute: no"
        return ""

    monkeypatch.setattr(mm, "usb_pai_por_uniq", lambda _uniqs: dict(_USB_POR_UNIQ))
    monkeypatch.setattr(
        mm,
        "usb_pai_por_no",
        lambda mapa, **_kw: {nome: _USB_POR_SINK.get(nome, "") for nome in mapa},
    )
    monitor = mm.MicMonitor(
        runner=_runner, capturador=lambda *a, **k: None, auto_supervisao=False
    )
    monitor.set_ativo(True)
    monitor.set_controles((_CABO_A, _CABO_B, _RADIO_A, _RADIO_B))
    return monitor


@pytest.fixture
def monitor_do_ensaio(monkeypatch: pytest.MonkeyPatch) -> mm.MicMonitor:
    return _monitor_do_ensaio(monkeypatch)


def test_o_selo_da_saida_muda_acende_no_card_certo(
    monitor_do_ensaio: mm.MicMonitor,
) -> None:
    monitor_do_ensaio.reconciliar()
    leitura = monitor_do_ensaio.leitura(_CABO_A)
    assert leitura is not None
    assert leitura.saida_muda is True
    assert leitura.sink == _SINK_A
    assert monitor_do_ensaio.leitura(_CABO_B) is None
    assert monitor_do_ensaio.leitura(_RADIO_A) is None


def test_o_monitor_so_pergunta_o_sysfs_pela_porta_do_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registro: list[list[str]] = []
    monitor = _monitor_do_ensaio(monkeypatch, registro)

    monitor.reconciliar()

    longas = [a for a in registro if a[:2] == ["pactl", "list"] and "short" not in a]
    assert longas == [], longas
    assert any(pj.e_lista_json(a, "sinks") for a in registro)
    leitura = monitor.leitura(_CABO_A)
    assert leitura is not None
    assert leitura.sink == _SINK_A


def test_o_casamento_do_monitor_sai_igual_ao_do_texto_longo_da_mesmo_ensaio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monitor = _monitor_do_ensaio(monkeypatch)
    monkeypatch.setattr(
        mm, "usb_pai_por_no", lambda mapa: usb_pai_por_no(mapa, existe=_existe, real=lambda c: c)
    )

    casamento = monitor._casar_por_usb(
        "sinks", sinks_dualsense(_SINKS_CURTO), dict(_USB_POR_UNIQ)
    )

    assert casamento is not None
    assert casamento.por_no == {
        _SINK_A: _USB_DO_CABO_A,
        _SINK_B: _USB_DO_CABO_B,
        "alsa_output.pci-0000_0c_00.4.iec958-stereo": "",
    }
    assert casamento.por_uniq == _USB_POR_UNIQ


def test_sem_a_porta_do_json_o_casamento_vale_none_e_nao_chuta(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monitor = _monitor_do_ensaio(monkeypatch, com_json=False)

    assert monitor._casar_por_usb(
        "sinks", sinks_dualsense(_SINKS_CURTO), dict(_USB_POR_UNIQ)
    ) is None
    monitor.reconciliar()
    assert monitor.leitura(_CABO_A) is None
    assert monitor.leitura(_CABO_B) is None
