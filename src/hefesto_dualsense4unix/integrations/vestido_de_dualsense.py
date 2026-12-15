from __future__ import annotations

from hefesto_dualsense4unix.core.numeros_da_sony import (
    PID_DUALSENSE_TEXTO,
    PIDS_DUALSENSE_TEXTO,
    VID_SONY_TEXTO,
)

VID_SONY = VID_SONY_TEXTO
PID_DUALSENSE = PID_DUALSENSE_TEXTO

NOME_USB_DA_SONY = "DualSense Wireless Controller"
FABRICANTE_USB = "Sony Interactive Entertainment"

TETO_DO_NOME_NO_WINE = 62

_SUFIXO = f" ({NOME_USB_DA_SONY})"


def com_o_nome_da_sony(rotulo: str) -> str:
    base = sem_o_nome_da_sony(rotulo)
    if not base:
        return ""
    vestido = f"{base}{_SUFIXO}"
    return vestido if len(vestido) <= TETO_DO_NOME_NO_WINE else base


def sem_o_nome_da_sony(rotulo: str) -> str:
    texto = str(rotulo or "").strip()
    if texto.endswith(_SUFIXO):
        return texto[: -len(_SUFIXO)].rstrip()
    return texto


def campos_do_nome() -> tuple[str, ...]:
    return (
        f"device.vendor.name='{FABRICANTE_USB}'",
        f"device.product.name='{NOME_USB_DA_SONY}'",
        f"node.nick='{NOME_USB_DA_SONY}'",
    )


def campos_da_identidade(sysfs_declarado: str, produto: str = "") -> tuple[str, ...]:
    caminho = str(sysfs_declarado or "").strip()
    if not caminho:
        return ()
    modelo = str(produto or "").strip().lower()
    return (
        "device.bus=usb",
        f"device.vendor.id={VID_SONY}",
        f"device.product.id={modelo if modelo in PIDS_DUALSENSE_TEXTO else PID_DUALSENSE}",
        f"sysfs.path={caminho}",
    )


__all__ = [
    "FABRICANTE_USB",
    "NOME_USB_DA_SONY",
    "PID_DUALSENSE",
    "TETO_DO_NOME_NO_WINE",
    "VID_SONY",
    "campos_da_identidade",
    "campos_do_nome",
    "com_o_nome_da_sony",
    "sem_o_nome_da_sony",
]
