from __future__ import annotations

from pathlib import Path
from typing import Any

from evdev import AbsInfo, ecodes

from hefesto_dualsense4unix.core.evdev_reader import (
    EvdevReader,
    EvdevSnapshot,
    normalizar_eixo,
    posicoes_de_eixo,
)

def _abs_dualsense(valor: int) -> AbsInfo:
    return AbsInfo(value=valor, min=0, max=255, fuzz=0, flat=0, resolution=0)


def _abs_pro(valor: int) -> AbsInfo:
    return AbsInfo(value=valor, min=-32767, max=32767, fuzz=250, flat=500, resolution=0)


_ABS_HAT = AbsInfo(value=0, min=-1, max=1, fuzz=0, flat=0, resolution=0)


class _DevFalso:
    def __init__(self, caps: Any) -> None:
        self._caps = caps

    def capabilities(self) -> Any:
        return self._caps


class _DevIlegivel:
    def capabilities(self) -> Any:
        raise OSError(19, "No such device")


def _caps_dualsense(
    *,
    lx: int = 127,
    ly: int = 124,
    rx: int = 130,
    ry: int = 129,
    l2: int = 0,
    r2: int = 0,
) -> dict[int, Any]:
    return {
        ecodes.EV_KEY: [ecodes.BTN_SOUTH, ecodes.BTN_TL2, ecodes.BTN_TR2],
        ecodes.EV_ABS: [
            (ecodes.ABS_X, _abs_dualsense(lx)),
            (ecodes.ABS_Y, _abs_dualsense(ly)),
            (ecodes.ABS_Z, _abs_dualsense(l2)),
            (ecodes.ABS_RX, _abs_dualsense(rx)),
            (ecodes.ABS_RY, _abs_dualsense(ry)),
            (ecodes.ABS_RZ, _abs_dualsense(r2)),
            (ecodes.ABS_HAT0X, _ABS_HAT),
            (ecodes.ABS_HAT0Y, _ABS_HAT),
        ],
    }


def _reader_aberto_em(caps: Any) -> EvdevReader:
    reader = EvdevReader(device_path=Path("/dev/input/event999"))
    reader._on_device_opened(_DevFalso(caps))
    return reader


def test_o_eixo_parado_chega_com_a_posicao_real_e_nao_com_128() -> None:
    reader = _reader_aberto_em(_caps_dualsense())
    snap = reader.snapshot()
    assert snap.ly == 124, (
        "o eixo que não emitiu EV_ABS nenhum desde o open chegou como "
        f"{snap.ly}, e o kernel dizia 124 no MESMO instante (EVIOCGABS do nó, "
        "15/08/2026 22h12). Sem semear o snapshot com o `absinfo.value`, todo "
        "eixo parado vira centro perfeito e o desvio real some sem log — foi "
        f"assim que o vpad publicou 128 para um stick em 124. Default do "
        f"dataclass: {EvdevSnapshot().ly}"
    )


def test_os_quatro_eixos_do_stick_chegam_com_a_medida_do_ensaio() -> None:
    reader = _reader_aberto_em(_caps_dualsense())
    snap = reader.snapshot()
    assert (snap.lx, snap.ly, snap.rx, snap.ry) == (127, 124, 130, 129), (
        "o centro de repouso medido daquela unidade é (127, 124, 130, 129) e o "
        f"produto publicou ({snap.lx}, {snap.ly}, {snap.rx}, {snap.ry}). "
        "Nenhuma das quatro unidades da mesa de 15/08 tem os quatro sticks em "
        "128: semear com um 'centro' fixo seria trocar um erro por outro"
    )


def test_a_semente_e_o_mesmo_numero_que_o_primeiro_evento_produziria() -> None:
    reader = _reader_aberto_em(_caps_dualsense(ly=124))
    semeado = reader.snapshot().ly
    reader._handle_abs(ecodes.ABS_Y, 124, ecodes)
    assert reader.snapshot().ly == semeado, (
        "o valor semeado no open divergiu do que o mesmo valor CRU produz pelo "
        "caminho de evento: o eixo daria um salto assim que o kernel repetisse "
        "a posição"
    )


def test_gatilho_solto_no_open_continua_solto() -> None:
    reader = _reader_aberto_em(_caps_dualsense(l2=0, r2=0))
    snap = reader.snapshot()
    assert (snap.l2_raw, snap.r2_raw) == (0, 0), (
        f"gatilho em repouso chegou como ({snap.l2_raw}, {snap.r2_raw}). O "
        "repouso do gatilho é 0, não o centro do stick: qualquer semeadura por "
        "'centro' em vez de pelo `absinfo.value` do PRÓPRIO eixo trocaria o "
        "defeito do stick por um gatilho meio-apertado sozinho"
    )


def test_gatilho_ja_apertado_no_open_chega_apertado() -> None:
    reader = _reader_aberto_em(_caps_dualsense(l2=200, r2=37))
    snap = reader.snapshot()
    assert (snap.l2_raw, snap.r2_raw) == (200, 37), (
        f"gatilho apertado no instante do open chegou como ({snap.l2_raw}, "
        f"{snap.r2_raw}) em vez de (200, 37): o kernel já tinha o valor no "
        "`absinfo` e o produto o descartou"
    )


def test_gatilho_sintetizado_do_pro_nao_e_afetado() -> None:
    caps = {
        ecodes.EV_KEY: [ecodes.BTN_TL2, ecodes.BTN_TR2],
        ecodes.EV_ABS: [
            (ecodes.ABS_X, _abs_pro(0)),
            (ecodes.ABS_Y, _abs_pro(0)),
            (ecodes.ABS_RX, _abs_pro(0)),
            (ecodes.ABS_RY, _abs_pro(0)),
            (ecodes.ABS_HAT0X, _ABS_HAT),
            (ecodes.ABS_HAT0Y, _ABS_HAT),
        ],
    }
    reader = _reader_aberto_em(caps)
    assert reader._sintetizar_l2 is True
    assert reader.snapshot().l2_raw == 0
    reader._handle_key(ecodes.BTN_TL2, 1, ecodes)
    assert reader.snapshot().l2_raw == 255, (
        "a semeadura pisou na síntese digital do gatilho do Pro: o ZL dele é "
        "botão, não eixo, e sem a síntese o gatilho fica 0 para sempre"
    )


def test_stick_no_minimo_declarado_nao_e_semeado() -> None:
    reader = _reader_aberto_em(_caps_dualsense(lx=0, ly=0, rx=0, ry=0))
    snap = reader.snapshot()
    assert (snap.lx, snap.ly, snap.rx, snap.ry) == (128, 128, 128, 128), (
        f"os sticks foram semeados com ({snap.lx}, {snap.ly}, {snap.rx}, "
        f"{snap.ry}) a partir de um `absinfo.value` igual ao MÍNIMO da faixa — "
        "que é o valor de um nó que ainda não recebeu report nenhum. Publicar "
        "isso é um talo FANTASMA que só some quando quem usa tocar o stick"
    )


def test_gatilho_no_minimo_e_semeado_porque_ali_o_minimo_e_o_repouso() -> None:
    reader = _reader_aberto_em(_caps_dualsense(l2=0))
    assert reader.snapshot().l2_raw == 0


def test_stick_do_pro_no_zero_continua_no_centro() -> None:
    caps = {
        ecodes.EV_KEY: [ecodes.BTN_SOUTH],
        ecodes.EV_ABS: [
            (ecodes.ABS_X, _abs_pro(0)),
            (ecodes.ABS_Y, _abs_pro(0)),
            (ecodes.ABS_RX, _abs_pro(0)),
            (ecodes.ABS_RY, _abs_pro(0)),
        ],
    }
    reader = _reader_aberto_em(caps)
    snap = reader.snapshot()
    assert (snap.lx, snap.ly, snap.rx, snap.ry) == (128, 128, 128, 128)


def test_stick_do_pro_fora_do_centro_chega_convertido() -> None:
    caps = {
        ecodes.EV_KEY: [ecodes.BTN_SOUTH],
        ecodes.EV_ABS: [(ecodes.ABS_Y, _abs_pro(-16384))],
    }
    reader = _reader_aberto_em(caps)
    esperado = normalizar_eixo(-16384, reader._eixos[ecodes.ABS_Y])
    assert reader.snapshot().ly == esperado
    assert esperado != 128, "o caso perdeu a força: -16384 tem de sair do centro"


def test_node_ilegivel_nao_semeia_nada() -> None:
    reader = EvdevReader(device_path=Path("/dev/input/event999"))
    reader._on_device_opened(_DevIlegivel())
    snap = reader.snapshot()
    assert (snap.lx, snap.ly, snap.rx, snap.ry) == (128, 128, 128, 128)
    assert (snap.l2_raw, snap.r2_raw) == (0, 0)


def test_eixo_listado_sem_absinfo_nao_semeia() -> None:
    caps = {ecodes.EV_KEY: [ecodes.BTN_SOUTH], ecodes.EV_ABS: [ecodes.ABS_Y]}
    reader = _reader_aberto_em(caps)
    assert reader.snapshot().ly == 128
    assert posicoes_de_eixo(caps, ecodes.EV_ABS) == {}


def test_o_hat_do_dpad_nao_vira_stick_na_semeadura() -> None:
    reader = _reader_aberto_em(_caps_dualsense())
    assert reader.snapshot().buttons_pressed == frozenset()


def test_a_semeadura_e_refeita_a_cada_reabertura() -> None:
    reader = _reader_aberto_em(_caps_dualsense(ly=124))
    assert reader.snapshot().ly == 124
    reader._reset_on_disconnect()
    reader._on_device_opened(_DevFalso(_caps_dualsense(ly=201)))
    assert reader.snapshot().ly == 201, (
        "a reabertura não releu a posição: o eixo ficaria no valor da conexão "
        "anterior até o controle novo emitir um EV_ABS que pode nunca vir"
    )
