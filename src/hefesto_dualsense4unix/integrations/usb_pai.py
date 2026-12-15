from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Iterator, Mapping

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
    for original, dispositivo, _bus in _hids_dos_procurados(procurados, raiz, nos, ler, real):
        if not saida[original]:
            saida[original] = dispositivo_usb_pai(dispositivo, existe=existe, real=real)
    return saida


def _hids_dos_procurados(
    procurados: Mapping[str, str],
    raiz: str,
    nos: Iterable[str],
    ler: Callable[[str], str] | None,
    real: Callable[[str], str],
) -> Iterator[tuple[str, str, int | None]]:
    from hefesto_dualsense4unix.integrations import pad_usb

    leitor = ler if ler is not None else ler_texto
    for no in nos:
        dispositivo = os.path.join(raiz, no, "device")
        campos = pad_usb.campos_do_uevent(leitor(os.path.join(dispositivo, "uevent")))
        hex_uniq = _so_hex(campos.get("HID_UNIQ", ""))
        original = procurados.get(hex_uniq) if hex_uniq else None
        if not original:
            continue
        bus = pad_usb.bus_do_hid_id(campos.get("HID_ID", ""))
        if pad_usb.e_pad_nosso(
            real(dispositivo),
            phys=campos.get("HID_PHYS", ""),
            uniq=campos.get("HID_UNIQ", ""),
            bus=bus,
            ler=leitor,
        ):
            continue
        yield original, dispositivo, bus


def hid_usb_do_cabo(
    uniq: str,
    *,
    raiz: str | None = None,
    listar: Callable[[str], list[str]] = os.listdir,
    ler: Callable[[str], str] | None = None,
    existe: Callable[[str], bool] = os.path.exists,
    real: Callable[[str], str] = os.path.realpath,
) -> tuple[str, str]:
    from hefesto_dualsense4unix.integrations import pad_usb

    alvo = _so_hex(uniq or "")
    raiz = RAIZ_HIDRAW if raiz is None else raiz
    if not alvo:
        return "", ""
    try:
        nos = sorted(listar(raiz))
    except OSError:
        return "", ""
    leitor = ler if ler is not None else ler_texto
    sysfs = real(os.path.dirname(os.path.dirname(raiz)))
    for _u, dispositivo, bus in _hids_dos_procurados({alvo: alvo}, raiz, nos, ler, real):
        caminho = real(dispositivo)
        usb = dispositivo_usb_pai(caminho, existe=existe, real=real)
        if bus != pad_usb.BUS_USB or not usb or pad_usb.sob_o_vhci(usb):
            continue
        filho = os.path.relpath(caminho, usb).split(os.sep, 1)[0]
        if not filho or filho.startswith(".") or not usb.startswith(sysfs + os.sep):
            continue
        produto = leitor(os.path.join(usb, "idProduct")).strip().lower()
        return os.path.join(usb[len(sysfs):], filho), produto
    return "", ""


def _so_hex(valor: str) -> str:
    return "".join(ch for ch in valor.lower() if ch in "0123456789abcdef")


__all__ = [
    "RAIZ_HIDRAW",
    "RAIZ_SYSFS",
    "dispositivo_usb_pai",
    "hid_usb_do_cabo",
    "usb_pai_por_no",
    "usb_pai_por_uniq",
]
