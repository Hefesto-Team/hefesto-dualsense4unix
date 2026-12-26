from __future__ import annotations

import zlib

USB_REPORT_ID = 0x02
BT_REPORT_ID = 0x31

COMMON_LEN = 47

USB_REPORT_LEN = 64
BT_REPORT_LEN = 78

BT_TAG = 0x10
BT_SEM_ETIQUETA = 0x02

AUDIO_OUTPUT_REPORT_ID = 0x32
AUDIO_OUTPUT_REPORT_LEN = 142

BT_CRC_SEED = 0xA2

BT_INPUT_CRC_SEED = 0xA1
BT_FEATURE_CRC_SEED = 0xA3

VALID_FLAG0_COMPATIBLE_VIBRATION = 0x01
VALID_FLAG0_HAPTICS_SELECT = 0x02
VALID_FLAG0_RIGHT_TRIGGER_FFB = 0x04
VALID_FLAG0_LEFT_TRIGGER_FFB = 0x08
VALID_FLAG0_HEADPHONE_VOLUME = 0x10
VALID_FLAG0_SPEAKER_VOLUME = 0x20
VALID_FLAG0_MIC_VOLUME = 0x40
VALID_FLAG0_AUDIO_PATH = 0x80

VALID_FLAG0_AUDIO_MASK = (
    VALID_FLAG0_HEADPHONE_VOLUME
    | VALID_FLAG0_SPEAKER_VOLUME
    | VALID_FLAG0_MIC_VOLUME
    | VALID_FLAG0_AUDIO_PATH
)

COMMON_HEADPHONE_VOLUME = 4
COMMON_SPEAKER_VOLUME = 5
COMMON_MIC_VOLUME = 6
COMMON_AUDIO_PATH = 7
COMMON_AUDIO_CONTROL2 = 37

SAIDA_ESTEREO_NO_FONE = 0
SAIDA_L_FONE_R_ALTO_FALANTE = 2
SAIDA_SO_NO_ALTO_FALANTE = 3

OUTPUT_PATH_SEL_SHIFT = 4
OUTPUT_PATH_SEL_MASK = 0x30

AUDIO_CONTROL_FORCE_INTERNAL_MIC = 0x01
AUDIO_CONTROL_ECHO_CANCEL = 0x04
AUDIO_CONTROL_NOISE_CANCEL = 0x08
AUDIO_CONTROL_BASE_SEGURA = (
    AUDIO_CONTROL_FORCE_INTERNAL_MIC
    | AUDIO_CONTROL_ECHO_CANCEL
    | AUDIO_CONTROL_NOISE_CANCEL
)

SP_PREAMP_GAIN_MASK = 0x07
SP_PREAMP_GAIN_PADRAO = 0x02

TETO_HEADPHONE_VOLUME = 0x7F
TETO_MIC_VOLUME = 0x40
TETO_SPEAKER_VOLUME = 0xFF

POWER_SAVE_MIC_MUTE = 0x10

VALID_FLAG1_MIC_MUTE_LED_CONTROL_ENABLE = 0x01
VALID_FLAG1_POWER_SAVE_CONTROL_ENABLE = 0x02
VALID_FLAG1_LIGHTBAR_CONTROL_ENABLE = 0x04
VALID_FLAG1_RELEASE_LEDS = 0x08
VALID_FLAG1_PLAYER_INDICATOR_CONTROL_ENABLE = 0x10
VALID_FLAG1_MOTOR_POWER = 0x40
VALID_FLAG1_AUDIO_CONTROL2_ENABLE = 0x80

VALID_FLAG2_LED_BRIGHTNESS_CONTROL_ENABLE = 0x01
VALID_FLAG2_LIGHTBAR_SETUP_CONTROL_ENABLE = 0x02
VALID_FLAG2_COMPATIBLE_VIBRATION2 = 0x04

COMMON_VALID_FLAG2 = 38


def bt_crc32(data: bytes | bytearray, *, seed: int = BT_CRC_SEED) -> int:
    return zlib.crc32(bytes([seed & 0xFF]) + bytes(data)) & 0xFFFFFFFF


def _check_common(common: bytes | bytearray) -> bytes:
    out = bytes(common)
    if len(out) != COMMON_LEN:
        raise ValueError(f"common deve ter {COMMON_LEN} bytes, veio {len(out)}")
    return out


def build_usb_report(common: bytes | bytearray) -> bytearray:
    buf = bytearray(USB_REPORT_LEN)
    buf[0] = USB_REPORT_ID
    buf[1 : 1 + COMMON_LEN] = _check_common(common)
    return buf


def build_bt_report(common: bytes | bytearray, *, seq: int = 0) -> bytearray:
    buf = bytearray(BT_REPORT_LEN)
    buf[0] = BT_REPORT_ID
    buf[1] = (int(seq) & 0x0F) << 4
    buf[2] = BT_TAG
    buf[3 : 3 + COMMON_LEN] = _check_common(common)
    crc = bt_crc32(buf[: BT_REPORT_LEN - 4])
    buf[BT_REPORT_LEN - 4 :] = crc.to_bytes(4, "little")
    return buf


def do_radio_para_o_cabo(report: bytes) -> bytes:
    if len(report) != BT_REPORT_LEN or report[0] != BT_REPORT_ID:
        return report
    if report[1] & BT_SEM_ETIQUETA:
        comeco = 2
    elif report[2] & BT_TAG:
        comeco = 3
    else:
        return report
    fim = BT_REPORT_LEN - 4
    if bt_crc32(report[:fim]) != int.from_bytes(report[fim:], "little"):
        return report
    return bytes((USB_REPORT_ID, *report[comeco : comeco + COMMON_LEN]))


def stamp_bt_seq(report: bytearray | list[int], seq: int) -> None:
    if len(report) != BT_REPORT_LEN or report[0] != BT_REPORT_ID:
        raise ValueError("stamp_bt_seq espera um report 0x31 completo (78 bytes)")
    report[1] = (int(seq) & 0x0F) << 4
    crc = bt_crc32(bytes(report[: BT_REPORT_LEN - 4]))
    crc_bytes = crc.to_bytes(4, "little")
    for i in range(4):
        report[BT_REPORT_LEN - 4 + i] = crc_bytes[i]


__all__ = [
    "BT_CRC_SEED",
    "BT_FEATURE_CRC_SEED",
    "BT_INPUT_CRC_SEED",
    "BT_REPORT_ID",
    "BT_REPORT_LEN",
    "BT_TAG",
    "COMMON_AUDIO_PATH",
    "COMMON_HEADPHONE_VOLUME",
    "COMMON_LEN",
    "COMMON_MIC_VOLUME",
    "COMMON_SPEAKER_VOLUME",
    "COMMON_VALID_FLAG2",
    "POWER_SAVE_MIC_MUTE",
    "USB_REPORT_ID",
    "USB_REPORT_LEN",
    "VALID_FLAG0_AUDIO_MASK",
    "VALID_FLAG0_AUDIO_PATH",
    "VALID_FLAG0_COMPATIBLE_VIBRATION",
    "VALID_FLAG0_HAPTICS_SELECT",
    "VALID_FLAG0_HEADPHONE_VOLUME",
    "VALID_FLAG0_LEFT_TRIGGER_FFB",
    "VALID_FLAG0_MIC_VOLUME",
    "VALID_FLAG0_RIGHT_TRIGGER_FFB",
    "VALID_FLAG0_SPEAKER_VOLUME",
    "VALID_FLAG1_LIGHTBAR_CONTROL_ENABLE",
    "VALID_FLAG1_MIC_MUTE_LED_CONTROL_ENABLE",
    "VALID_FLAG1_MOTOR_POWER",
    "VALID_FLAG1_PLAYER_INDICATOR_CONTROL_ENABLE",
    "VALID_FLAG1_POWER_SAVE_CONTROL_ENABLE",
    "VALID_FLAG1_RELEASE_LEDS",
    "VALID_FLAG2_COMPATIBLE_VIBRATION2",
    "VALID_FLAG2_LED_BRIGHTNESS_CONTROL_ENABLE",
    "VALID_FLAG2_LIGHTBAR_SETUP_CONTROL_ENABLE",
    "bt_crc32",
    "build_bt_report",
    "build_usb_report",
    "stamp_bt_seq",
]


COMMON_REDUCE_MOTOR_POWER = 36
REDUCAO_DA_VIBRACAO_MASK = 0x07
REDUCAO_DO_GATILHO_SHIFT = 4
REDUCAO_DO_GATILHO_MASK = 0x70
PASSOS_DO_FIRMWARE = 8
REDUCAO_MAXIMA = 7

_MODO_FEEDBACK = 0x21
_MODO_ARCO = 0x22
_MODO_ARMA = 0x25
_MODO_VIBRACAO = 0x26
_MODO_METRALHADORA = 0x27
_MODO_DESLIGADO = 0x05
_ZONAS = 10
_FORCA_MAXIMA = 8


def _escala_limpa(escala: float) -> float:
    try:
        valor = float(escala)
    except (TypeError, ValueError):
        return 1.0
    if valor != valor or valor in (float("inf"), float("-inf")):
        return 1.0
    return max(0.0, valor)


def passos_de_reducao(escala: float) -> int:
    valor = _escala_limpa(escala)
    if valor >= 1.0:
        return 0
    return max(0, min(REDUCAO_MAXIMA, int(round((1.0 - valor) * PASSOS_DO_FIRMWARE, 9))))


def fracao_do_firmware(passos: int) -> float:
    return 1.0 - max(0, min(REDUCAO_MAXIMA, int(passos))) / PASSOS_DO_FIRMWARE


def resto_do_software(escala: float) -> float:
    valor = _escala_limpa(escala)
    return valor / fracao_do_firmware(passos_de_reducao(valor))


def byte_de_reducao(escala_da_vibracao: float, escala_do_gatilho: float) -> int:
    return (passos_de_reducao(escala_da_vibracao) & REDUCAO_DA_VIBRACAO_MASK) | (
        (passos_de_reducao(escala_do_gatilho) << REDUCAO_DO_GATILHO_SHIFT)
        & REDUCAO_DO_GATILHO_MASK
    )


def _escalar_forca(forca: int, fator: float) -> int:
    return min(_FORCA_MAXIMA, int(forca * fator + 0.5))


def _desligado() -> bytes:
    bloco = bytearray(11)
    bloco[0] = _MODO_DESLIGADO
    return bytes(bloco)


def _zonas_com_forca(bloco: bytes, fator: float) -> bytes | None:
    mascara = bloco[1] | (bloco[2] << 8)
    empacotado = int.from_bytes(bloco[3:7], "little")
    dentro = 0
    for zona in range(_ZONAS):
        if mascara & (1 << zona):
            dentro |= 0x07 << (3 * zona)
    if not mascara or mascara >> _ZONAS or empacotado & ~dentro:
        return None
    nova_mascara = 0
    novo = 0
    for zona in range(_ZONAS):
        if not mascara & (1 << zona):
            continue
        forca = _escalar_forca(((empacotado >> (3 * zona)) & 0x07) + 1, fator)
        if forca > 0:
            nova_mascara |= 1 << zona
            novo |= (forca - 1) << (3 * zona)
    if not nova_mascara:
        return _desligado()
    fora = bytearray(bloco)
    fora[1], fora[2] = nova_mascara & 0xFF, (nova_mascara >> 8) & 0xFF
    fora[3:7] = novo.to_bytes(4, "little")
    return bytes(fora)


def _duas_pontas(bloco: bytes) -> bool:
    mascara = bloco[1] | (bloco[2] << 8)
    return not mascara >> _ZONAS and bin(mascara).count("1") == 2


def _forcas_de_tres_bits(bloco: bytes, fator: float, *, quantas: int, bits: int,
                        resto_zerado: bool) -> bytes | None:
    if not _duas_pontas(bloco) or bloco[3] >> bits or (resto_zerado and any(bloco[4:7])):
        return None
    novas = [_escalar_forca(((bloco[3] >> (3 * i)) & 0x07) + 1, fator) for i in range(quantas)]
    if all(f <= 0 for f in novas):
        return _desligado()
    fora = bytearray(bloco)
    for indice, forca in enumerate(novas):
        fora[3] = (fora[3] & ~(0x07 << (3 * indice)) & 0xFF) | ((max(1, forca) - 1) << (3 * indice))
    return bytes(fora)


def escalar_o_bloco_do_gatilho(bloco: bytes | bytearray, fator: float) -> bytes:
    cru = bytes(bloco)
    valor = _escala_limpa(fator)
    if len(cru) != 11 or abs(valor - 1.0) < 1e-9:
        return cru
    modo = cru[0]
    novo: bytes | None = None
    if modo in (_MODO_FEEDBACK, _MODO_VIBRACAO):
        novo = _zonas_com_forca(cru, valor)
    elif modo == _MODO_ARMA:
        novo = _forcas_de_tres_bits(cru, valor, quantas=1, bits=3, resto_zerado=True)
    elif modo == _MODO_ARCO:
        novo = _forcas_de_tres_bits(cru, valor, quantas=1, bits=6, resto_zerado=True)
    elif modo == _MODO_METRALHADORA:
        novo = _forcas_de_tres_bits(cru, valor, quantas=2, bits=6, resto_zerado=False)
    return cru if novo is None else novo


__all__ += [
    "COMMON_REDUCE_MOTOR_POWER",
    "PASSOS_DO_FIRMWARE",
    "REDUCAO_DA_VIBRACAO_MASK",
    "REDUCAO_DO_GATILHO_MASK",
    "REDUCAO_DO_GATILHO_SHIFT",
    "REDUCAO_MAXIMA",
    "byte_de_reducao",
    "escalar_o_bloco_do_gatilho",
    "fracao_do_firmware",
    "passos_de_reducao",
    "resto_do_software",
]
