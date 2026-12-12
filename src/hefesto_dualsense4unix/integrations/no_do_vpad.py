from __future__ import annotations

import os
from typing import Any

from hefesto_dualsense4unix.integrations.uhid_gamepad import VPAD_HID_PHYS

RAIZ_CLASS_INPUT = "/sys/class/input"

RAIZ_DEV_INPUT = "/dev/input"
RAIZ_DEV = "/dev"

NO_DESCONHECIDO: dict[str, Any] = {
    "evdev": None,
    "hidraw": None,
    "ino": None,
    "hidraw_ino": None,
}


def _texto_do_sysfs(caminho: str) -> str:
    try:
        with open(caminho, encoding="utf-8", errors="replace") as arquivo:
            return arquivo.read().strip()
    except OSError:
        return ""


def _campos_do_uevent(texto: str) -> dict[str, str]:
    return dict(
        linha.split("=", 1) for linha in texto.splitlines() if "=" in linha
    )


def _numero_do_evento(entrada: str) -> int:
    try:
        return int(entrada[len("event") :])
    except ValueError:
        return 1 << 30


def _candidatos(
    *, uniq: str, nome: str, raiz_class_input: str
) -> list[tuple[int, str, str]]:
    achados: list[tuple[int, str, str]] = []
    try:
        entradas = os.listdir(raiz_class_input)
    except OSError:
        return achados
    for entrada in entradas:
        if not entrada.startswith("event"):
            continue
        base = os.path.join(raiz_class_input, entrada, "device")
        if uniq:
            if _texto_do_sysfs(os.path.join(base, "uniq")).casefold() != uniq:
                continue
            nome_do_no = _texto_do_sysfs(os.path.join(base, "name"))
        else:
            nome_do_no = _texto_do_sysfs(os.path.join(base, "name"))
            if not nome or nome_do_no != nome:
                continue
        achados.append((_numero_do_evento(entrada), entrada, nome_do_no))
    return sorted(achados)


def _escolher(candidatos: list[tuple[int, str, str]], nome: str) -> str | None:
    if not candidatos:
        return None
    if nome:
        for _numero, entrada, nome_do_no in candidatos:
            if nome_do_no == nome:
                return entrada
    return candidatos[0][1]


def _hidraw_do_no(
    *, entrada: str, uniq: str, raiz_class_input: str
) -> str | None:
    dir_do_no = os.path.join(raiz_class_input, entrada, "device")
    try:
        alvo = os.path.realpath(dir_do_no)
    except OSError:
        return None
    pai = os.path.dirname(alvo)
    if os.path.basename(pai) != "input":
        return None
    dir_hid = os.path.dirname(pai)
    campos = _campos_do_uevent(_texto_do_sysfs(os.path.join(dir_hid, "uevent")))
    if not campos:
        return None
    hid_uniq = campos.get("HID_UNIQ", "").strip().casefold()
    hid_phys = campos.get("HID_PHYS", "").strip().casefold()
    confirmado = hid_phys.startswith(VPAD_HID_PHYS) or (
        bool(uniq) and hid_uniq == uniq
    )
    if not confirmado:
        return None
    try:
        nos = sorted(os.listdir(os.path.join(dir_hid, "hidraw")))
    except OSError:
        return None
    for no in nos:
        if no.startswith("hidraw"):
            return no
    return None


def _inode(caminho: str) -> int | None:
    try:
        return os.stat(caminho).st_ino
    except OSError:
        return None


def resolver_no_do_vpad(
    *,
    uniq: str | None,
    nome: str | None,
    raiz_class_input: str | None = None,
    raiz_dev_input: str | None = None,
    raiz_dev: str | None = None,
) -> dict[str, Any]:
    raiz_class_input = (
        RAIZ_CLASS_INPUT if raiz_class_input is None else raiz_class_input
    )
    raiz_dev_input = RAIZ_DEV_INPUT if raiz_dev_input is None else raiz_dev_input
    raiz_dev = RAIZ_DEV if raiz_dev is None else raiz_dev
    uniq_norm = (uniq or "").strip().casefold()
    nome_norm = (nome or "").strip()
    if not uniq_norm and not nome_norm:
        return dict(NO_DESCONHECIDO)
    candidatos = _candidatos(
        uniq=uniq_norm, nome=nome_norm, raiz_class_input=raiz_class_input
    )
    if not uniq_norm and len(candidatos) > 1:
        return dict(NO_DESCONHECIDO)
    entrada = _escolher(candidatos, nome_norm)
    if entrada is None:
        return dict(NO_DESCONHECIDO)
    evdev = os.path.join(raiz_dev_input, entrada)
    hidraw_no = _hidraw_do_no(
        entrada=entrada, uniq=uniq_norm, raiz_class_input=raiz_class_input
    )
    hidraw = os.path.join(raiz_dev, hidraw_no) if hidraw_no else None
    return {
        "evdev": evdev,
        "hidraw": hidraw,
        "ino": _inode(evdev),
        "hidraw_ino": _inode(hidraw) if hidraw else None,
    }


def no_ainda_vale(no: dict[str, Any]) -> bool:
    evdev = no.get("evdev")
    if not isinstance(evdev, str) or not evdev:
        return True
    if _inode(evdev) != no.get("ino"):
        return False
    hidraw = no.get("hidraw")
    if isinstance(hidraw, str) and hidraw:
        return _inode(hidraw) == no.get("hidraw_ino")
    return True


__all__ = [
    "NO_DESCONHECIDO",
    "RAIZ_CLASS_INPUT",
    "RAIZ_DEV",
    "RAIZ_DEV_INPUT",
    "no_ainda_vale",
    "resolver_no_do_vpad",
]
