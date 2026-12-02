"""Os números da Sony, num lugar só: o fabricante, os produtos e o pad que é nosso.

Quem precisa do VID/PID do DualSense, do Xbox 360 ou do Nintendo Pro, em número ou em texto
(o hex de quatro dígitos do sysfs, do modalias e da linha do kernel), e do prefixo do ``uniq`` e
do ``phys`` do pad nosso importa daqui; `scripts/check_numeros_da_sony.py` conta o literal que
ainda sobra fora (só desce). Os avulsos (o broker e seis módulos que o instalador roda como
script) não importam o pacote: a cópia deles é presa a este dono por teste. O pad virtual veste
uma ROUPA (o Edge, o padrão ou o DualSense de linha) e divide o PID com um físico: quem separa os
dois é a posse, em `pad_usb.e_pad_nosso`.
"""

from __future__ import annotations

VENDOR_SONY = 0x054C

PID_DUALSENSE = 0x0CE6

PID_DUALSENSE_EDGE = 0x0DF2

PIDS_DUALSENSE = frozenset({PID_DUALSENSE, PID_DUALSENSE_EDGE})

PID_DO_PAD_VIRTUAL = PID_DUALSENSE_EDGE

ROUPA_EDGE = PID_DUALSENSE_EDGE

ROUPA_COMUM = PID_DUALSENSE

ROUPAS_DO_PAD = frozenset({ROUPA_EDGE, ROUPA_COMUM})

ROUPA_PADRAO = ROUPA_EDGE

BOTOES2_DA_ROUPA = {ROUPA_EDGE: 0xFF, ROUPA_COMUM: 0x0F}

PAR_DUALSENSE_FISICO = (VENDOR_SONY, PID_DUALSENSE)

HID_PHYS_DO_PAD = "hefesto-vpad"

PREFIXO_DO_UNIQ_DO_PAD = "02fe"

PREFIXO_DO_MAC_DO_PAD = f"{PREFIXO_DO_UNIQ_DO_PAD[:2]}:{PREFIXO_DO_UNIQ_DO_PAD[2:]}"

VENDOR_MICROSOFT = 0x045E

PID_XBOX360 = 0x028E

PAR_XBOX360 = (VENDOR_MICROSOFT, PID_XBOX360)

VENDOR_NINTENDO = 0x057E

PID_NINTENDO_PRO = 0x2009

PAR_NINTENDO_PRO = (VENDOR_NINTENDO, PID_NINTENDO_PRO)


def hex4(numero: int) -> str:
    """O número como o sysfs o escreve: quatro dígitos hexadecimais minúsculos."""
    return f"{numero:04x}"


VID_SONY_TEXTO = hex4(VENDOR_SONY)

PID_DUALSENSE_TEXTO = hex4(PID_DUALSENSE)

PID_DUALSENSE_EDGE_TEXTO = hex4(PID_DUALSENSE_EDGE)

PIDS_DUALSENSE_TEXTO = frozenset({PID_DUALSENSE_TEXTO, PID_DUALSENSE_EDGE_TEXTO})

PIDS_DUALSHOCK_4_TEXTO = frozenset({"05c4", "09cc"})

PIDS_DE_CONTROLE_DA_SONY_TEXTO = PIDS_DUALSENSE_TEXTO | PIDS_DUALSHOCK_4_TEXTO

VID_MICROSOFT_TEXTO = hex4(VENDOR_MICROSOFT)

VID_NINTENDO_TEXTO = hex4(VENDOR_NINTENDO)

PAR_DUALSENSE_TEXTO = f"{VID_SONY_TEXTO}:{PID_DUALSENSE_TEXTO}"

PAR_DUALSENSE_EDGE_TEXTO = f"{VID_SONY_TEXTO}:{PID_DUALSENSE_EDGE_TEXTO}"

PAR_XBOX360_TEXTO = f"{VID_MICROSOFT_TEXTO}:{hex4(PID_XBOX360)}"

PAR_NINTENDO_PRO_TEXTO = f"{VID_NINTENDO_TEXTO}:{hex4(PID_NINTENDO_PRO)}"


def roupa_normalizada(roupa: object) -> int:
    """A roupa pedida, se for uma que o pad sabe vestir; qualquer outra coisa veste a padrão."""
    if isinstance(roupa, int) and not isinstance(roupa, bool) and roupa in ROUPAS_DO_PAD:
        return roupa
    return ROUPA_PADRAO


__all__ = [
    "BOTOES2_DA_ROUPA",
    "HID_PHYS_DO_PAD",
    "PAR_DUALSENSE_EDGE_TEXTO",
    "PAR_DUALSENSE_FISICO",
    "PAR_DUALSENSE_TEXTO",
    "PAR_NINTENDO_PRO",
    "PAR_NINTENDO_PRO_TEXTO",
    "PAR_XBOX360",
    "PAR_XBOX360_TEXTO",
    "PIDS_DE_CONTROLE_DA_SONY_TEXTO",
    "PIDS_DUALSENSE",
    "PIDS_DUALSENSE_TEXTO",
    "PIDS_DUALSHOCK_4_TEXTO",
    "PID_DO_PAD_VIRTUAL",
    "PID_DUALSENSE",
    "PID_DUALSENSE_EDGE",
    "PID_DUALSENSE_EDGE_TEXTO",
    "PID_DUALSENSE_TEXTO",
    "PID_NINTENDO_PRO",
    "PID_XBOX360",
    "PREFIXO_DO_MAC_DO_PAD",
    "PREFIXO_DO_UNIQ_DO_PAD",
    "ROUPAS_DO_PAD",
    "ROUPA_COMUM",
    "ROUPA_EDGE",
    "ROUPA_PADRAO",
    "VENDOR_MICROSOFT",
    "VENDOR_NINTENDO",
    "VENDOR_SONY",
    "VID_MICROSOFT_TEXTO",
    "VID_NINTENDO_TEXTO",
    "VID_SONY_TEXTO",
    "hex4",
    "roupa_normalizada",
]
