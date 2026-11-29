"""O DualShock 4 ganha controle virtual, pelo caminho dos externos.

D-3010-OS-EXTERNOS-GANHAM-CONTROLE-VIRTUAL, estendida ao DualShock 4 (29/11/2026): a marca
Sony com o PID ``05c4`` ou ``09cc``, no cabo e no rádio, entra no co-op como o Pro e o 8BitDo,
depois de o broker esconder o hidraw dele. A separação é pela marca do ``brand_of`` (o
endereço vence o VID): o 8BitDo no modo PS4 se apresenta com o mesmo par e segue o caminho
dele. O Access controller (``054c:0e5f``) segue de fora até ser medido num aparelho.

Nenhum endereço real: faixa forjada ``aa:bb:cc`` com os octetos 4 e 5 zerados.

A MORDIDA: sem o ramo da marca Sony em ``ganha_controle_virtual``, o DualShock 4 não nasce.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.app.actions import external_controllers as ec
from hefesto_dualsense4unix.core.evdev_reader import ESPECIE_EXTERNAL, GamepadDescoberto
from hefesto_dualsense4unix.daemon.subsystems import coop as coop_mod
from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager
from hefesto_dualsense4unix.interface.pacotes.a08_conexoes import (
    SIMBOLO_GENERICO,
    simbolo_do_externo,
)
from tests.unit.test_o_acionador_entrega_a_um_controle_de_fora import (  # noqa: F401
    P1,
    P2,
    _Broker,
    _daemon,
    mesa,
)
from tests.unit.test_o_jogo_espera_a_carta_do_lugar_guardado import config_isolado  # noqa: F401

DECISAO = "D-3010-OS-EXTERNOS-GANHAM-CONTROLE-VIRTUAL"

DS4_CABO = "aabbcc000011"
DS4_RADIO = "aabbcc000012"
DS4_NOVO_RADIO = "aabbcc000013"
OITO_PS4 = "aabbcc000014"
OUI_DO_CLONE = next(iter(ec._BRAND_BY_OUI))


def _mac(identidade: str) -> str:
    return ":".join(identidade[i : i + 2] for i in range(0, 12, 2))


def _ficha(identidade: str, pid: str, bus: str, **mudancas: Any) -> dict[str, Any]:
    return {
        "name": "Wireless Controller",
        "vid": "054c",
        "pid": pid,
        "bus": bus,
        "uniq": _mac(identidade),
        "driver": "playstation",
        "evdev_path": "/dev/input/event40",
        "hidraw": "/dev/hidraw40",
        **mudancas,
    }


def _visto(identidade: str, pid: str, bus: str, no: str, hidraw: str | None,
           uniq: str | None = None, vid: str = "054c") -> GamepadDescoberto:
    return GamepadDescoberto(
        especie=ESPECIE_EXTERNAL,
        identidade=identidade,
        evdev_path=no,
        name="Wireless Controller",
        vid=vid,
        pid=pid,
        bus=bus,
        uniq=_mac(identidade) if uniq is None else uniq,
        driver="playstation",
        hidraw=hidraw,
    )


@pytest.mark.parametrize("pid", ["05c4", "09cc"])
@pytest.mark.parametrize("bus", ["usb", "bluetooth"])
def test_o_dualshock_4_ganha_controle_virtual_no_cabo_e_no_radio(pid: str, bus: str) -> None:
    ficha = _ficha(DS4_CABO, pid, bus)
    assert ec.brand_of(ficha) == ec.MARCA_SONY
    assert ec.ganha_controle_virtual(ficha), f"{DECISAO}: o DualShock 4 ({pid}, {bus}) fica cru"


def test_o_pid_em_maiusculas_tambem_e_dualshock_4() -> None:
    assert ec.ganha_controle_virtual(_ficha(DS4_CABO, "09CC", "usb"))


def test_o_8bitdo_em_modo_ps4_segue_o_caminho_dele_com_o_mesmo_par() -> None:
    uniq = ":".join((OUI_DO_CLONE[0:2], OUI_DO_CLONE[2:4], OUI_DO_CLONE[4:6], "00", "00", "14"))
    clone = _ficha(OITO_PS4, "05c4", "bluetooth", uniq=uniq)
    assert ec.brand_of(clone) == ec.MARCA_8BITDO
    assert ec.ganha_controle_virtual(clone)


def test_o_access_controller_fica_de_fora_ate_ser_medido() -> None:
    assert not ec.ganha_controle_virtual(_ficha(DS4_CABO, "0e5f", "usb"))


def test_so_a_marca_sony_com_o_pid_do_dualshock_4_entra() -> None:
    assert not ec.ganha_controle_virtual({"vid": "045e", "pid": "05c4", "bus": "usb"})
    assert not ec.ganha_controle_virtual({"vid": "abcd", "pid": "09cc", "bus": "usb"})
    assert not ec.ganha_controle_virtual({"vid": "054c", "bus": "usb"})


def test_o_desenho_da_linha_do_dualshock_4_segue_o_contorno_generico() -> None:
    assert simbolo_do_externo(_ficha(DS4_CABO, "05c4", "usb")) == SIMBOLO_GENERICO


def test_a_mesa_mista_do_co_op_escolhe_so_quem_tem_endereco_e_a_marca() -> None:
    vistos = [
        _visto(DS4_CABO, "05c4", "usb", "/dev/input/event41", "/dev/hidraw41"),
        _visto(DS4_RADIO, "09cc", "bluetooth", "/dev/input/event42", "/dev/hidraw42"),
        _visto("aabbcc000015", "0e5f", "usb", "/dev/input/event43", "/dev/hidraw43"),
    ]
    assert coop_mod.os_que_ganham_virtual(vistos) == {
        DS4_CABO: ("/dev/input/event41", "/dev/hidraw41", (0x054C, 0x05C4)),
        DS4_RADIO: ("/dev/input/event42", "/dev/hidraw42", (0x054C, 0x09CC)),
    }


def test_o_dualshock_4_sem_endereco_segue_nativo_e_guarda_o_par_dos_outros() -> None:
    vistos = [
        _visto(DS4_CABO, "05c4", "usb", "/dev/input/event41", "/dev/hidraw41"),
        _visto("path:/dev/input/event44", "05c4", "usb", "/dev/input/event44", None, uniq=""),
    ]
    assert coop_mod.os_que_ganham_virtual(vistos) == {
        DS4_CABO: ("/dev/input/event41", "/dev/hidraw41", None),
    }


def test_o_dualshock_4_senta_a_mesa_depois_do_esconderijo(
    mesa: list[str], monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    vistos = [
        _visto(DS4_CABO, "05c4", "usb", "/dev/input/event41", "/dev/hidraw41"),
        _visto(DS4_RADIO, "09cc", "bluetooth", "/dev/input/event42", "/dev/hidraw42"),
    ]
    monkeypatch.setattr(
        coop_mod, "externos_que_ganham_virtual", lambda: coop_mod.os_que_ganham_virtual(vistos)
    )
    broker = _Broker()
    mgr = CoopManager(_daemon(broker))
    mgr.sync()
    mgr.sync(force=True)

    assert {"/dev/hidraw41", "/dev/hidraw42"} <= set(broker.escondidos)
    for identidade, no in ((DS4_CABO, "/dev/input/event41"), (DS4_RADIO, "/dev/input/event42")):
        assert identidade in mesa, f"{DECISAO}: o DualShock 4 {identidade} não ganhou o pad"
        jogador = mgr._players[identidade]
        assert jogador.externo and jogador.evdev_path == no
        assert jogador.player_index >= 2
    assert P2 in mesa and not mgr._players[P2].externo
    assert P1 not in mgr._players


def test_o_dualshock_4_que_chega_depois_entra_sem_derrubar_quem_ja_estava(
    mesa: list[str], monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    ja = _visto(DS4_CABO, "05c4", "usb", "/dev/input/event41", "/dev/hidraw41")
    novo = _visto(DS4_NOVO_RADIO, "09cc", "bluetooth", "/dev/input/event45", "/dev/hidraw45")
    em_cena = [ja]
    monkeypatch.setattr(
        coop_mod, "externos_que_ganham_virtual", lambda: coop_mod.os_que_ganham_virtual(em_cena)
    )
    broker = _Broker()
    mgr = CoopManager(_daemon(broker))
    mgr.sync()
    mgr.sync(force=True)
    assert DS4_CABO in mgr._players

    em_cena.append(novo)
    mgr.sync(force=True)

    assert {DS4_CABO, DS4_NOVO_RADIO} <= set(mgr._players)
    assert "/dev/hidraw45" in broker.escondidos


@pytest.mark.parametrize(
    "hid_id",
    ["0003:0000054C:000005C4", "0005:0000054C:000005C4",
     "0003:0000054C:000009CC", "0005:0000054C:000009CC"],
)
def test_o_broker_esconde_o_hidraw_do_dualshock_4_no_cabo_e_no_radio(
    tmp_path: Path, hid_id: str
) -> None:
    from tests.unit.test_o_broker_esconde_o_hidraw_do_controle_de_fora import _arvore, _valida

    no, raizes = _arvore(tmp_path, hid_id=hid_id)
    assert _valida(no, raizes) == "hidraw3", f"{DECISAO}: o broker não esconde o {hid_id}"
