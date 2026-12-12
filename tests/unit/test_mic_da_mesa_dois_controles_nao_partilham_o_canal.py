from __future__ import annotations

from hefesto_dualsense4unix.integrations.dualsense_bt_audio import NoDualSenseBT


def _no(uniq: str, caminho: str) -> NoDualSenseBT:
    return NoDualSenseBT(caminho=caminho, uniq=uniq, produto=0x0CE6)


def test_dois_controles_com_o_rabo_igual_nao_podem_gerar_o_mesmo_nome() -> None:
    a = _no("aa:bb:cc:00:00:01", "/dev/hidraw3")
    b = _no("02:fe:00:00:00:01", "/dev/hidraw4")

    assert a.uniq != b.uniq, "são dois controles diferentes"
    assert a.nome_curto != b.nome_curto, (
        "mesmo nome de source e mesmo fifo — a segunda ponte apaga a primeira"
    )

