from __future__ import annotations

import unicodedata

from hefesto_dualsense4unix.core.numeros_da_sony import (
    PID_DUALSENSE_TEXTO,
    PIDS_DUALSENSE_TEXTO,
    VID_SONY_TEXTO,
)
from hefesto_dualsense4unix.utils.nome_do_controle import nome_guardado

VID_SONY = VID_SONY_TEXTO
PID_DUALSENSE = PID_DUALSENSE_TEXTO

NOME_USB_DA_SONY = "DualSense Wireless Controller"
FABRICANTE_USB = "Sony Interactive Entertainment"

TETO_DO_NOME_NO_WINE = 62

TETO_DO_NOME_DADO = 14

SEPARADOR = " - "

CONTROLE = "Controle"

_SUFIXO = f" ({NOME_USB_DA_SONY})"


def com_o_nome_da_sony(rotulo: str) -> str:
    base = sem_o_nome_da_sony(rotulo)
    if not base:
        return ""
    vestido = f"{base}{_SUFIXO}"
    return vestido if len(vestido) <= TETO_DO_NOME_NO_WINE else base


def nome_que_o_som_aceita(nome: str) -> str:
    letras = unicodedata.normalize("NFKD", str(nome or ""))
    limpo = "".join(ch if ch.isalnum() or ch in " -_.+" else " "
                    for ch in letras if ch.isascii())
    return " ".join(limpo.split())[:TETO_DO_NOME_DADO].rstrip()


def rotulo_da_peca(
    peca: str, uniq: str, numero: int | None, *, com_a_sony: bool = False
) -> str:
    veste = com_o_nome_da_sony if com_a_sony else sem_o_nome_da_sony
    if isinstance(numero, bool) or not isinstance(numero, int) or numero <= 0:
        return veste(f"{peca}{SEPARADOR}{CONTROLE}")
    dado = nome_que_o_som_aceita(nome_guardado(uniq)) if uniq else ""
    return veste(f"{peca}{SEPARADOR}{dado or CONTROLE} {numero}")


def dono_do_rotulo(rotulo: str) -> str:
    limpo = sem_o_nome_da_sony(rotulo)
    _peca, separou, dono = limpo.partition(SEPARADOR)
    return dono.strip() if separou else limpo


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
    "CONTROLE",
    "FABRICANTE_USB",
    "NOME_USB_DA_SONY",
    "PID_DUALSENSE",
    "SEPARADOR",
    "TETO_DO_NOME_DADO",
    "TETO_DO_NOME_NO_WINE",
    "VID_SONY",
    "campos_da_identidade",
    "campos_do_nome",
    "com_o_nome_da_sony",
    "dono_do_rotulo",
    "nome_que_o_som_aceita",
    "rotulo_da_peca",
    "sem_o_nome_da_sony",
]
