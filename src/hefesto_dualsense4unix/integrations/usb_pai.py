from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Mapping

from hefesto_dualsense4unix.utils.texto_do_sysfs import ler_texto

RAIZ_SYSFS = "/sys"

RAIZ_HIDRAW = "/sys/class/hidraw"


def dispositivo_usb_pai(
    caminho: str,
    *,
    existe: Callable[[str], bool] = os.path.exists,
    real: Callable[[str], str] = os.path.realpath,
) -> str:
    if not caminho:
        return ""
    atual = real(caminho)
    while atual and atual != "/":
        if existe(os.path.join(atual, "busnum")) and existe(
            os.path.join(atual, "devnum")
        ):
            return atual
        pai = os.path.dirname(atual)
        if pai == atual:
            break
        atual = pai
    return ""


def usb_pai_por_no(
    sysfs_por_no: Mapping[str, str],
    *,
    raiz: str = RAIZ_SYSFS,
    existe: Callable[[str], bool] = os.path.exists,
    real: Callable[[str], str] = os.path.realpath,
) -> dict[str, str]:
    saida: dict[str, str] = {}
    for nome, relativo in sysfs_por_no.items():
        if not relativo:
            saida[nome] = ""
            continue
        absoluto = os.path.join(raiz, relativo.lstrip("/"))
        saida[nome] = dispositivo_usb_pai(absoluto, existe=existe, real=real)
    return saida


def usb_pai_por_uniq(
    uniqs: Iterable[str],
    *,
    raiz: str = RAIZ_HIDRAW,
    listar: Callable[[str], list[str]] = os.listdir,
    ler: Callable[[str], str] | None = None,
    existe: Callable[[str], bool] = os.path.exists,
    real: Callable[[str], str] = os.path.realpath,
) -> dict[str, str]:
    procurados = {_so_hex(u): u for u in uniqs if u}
    saida: dict[str, str] = {alvo: "" for alvo in procurados.values()}
    if not procurados:
        return saida
    try:
        nos = sorted(listar(raiz))
    except OSError:
        return saida
    from hefesto_dualsense4unix.integrations import pad_usb

    leitor = ler if ler is not None else ler_texto
    for no in nos:
        dispositivo = os.path.join(raiz, no, "device")
        campos = pad_usb.campos_do_uevent(leitor(os.path.join(dispositivo, "uevent")))
        hex_uniq = _so_hex(campos.get("HID_UNIQ", ""))
        if not hex_uniq:
            continue
        original = procurados.get(hex_uniq)
        if original is None or saida[original]:
            continue
        if pad_usb.e_pad_nosso(
            real(dispositivo),
            phys=campos.get("HID_PHYS", ""),
            uniq=campos.get("HID_UNIQ", ""),
            bus=pad_usb.bus_do_hid_id(campos.get("HID_ID", "")),
            ler=leitor,
        ):
            continue
        saida[original] = dispositivo_usb_pai(dispositivo, existe=existe, real=real)
    return saida


def _so_hex(valor: str) -> str:
    return "".join(ch for ch in valor.lower() if ch in "0123456789abcdef")


__all__ = [
    "RAIZ_HIDRAW",
    "RAIZ_SYSFS",
    "dispositivo_usb_pai",
    "usb_pai_por_no",
    "usb_pai_por_uniq",
]
