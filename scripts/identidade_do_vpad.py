#!/usr/bin/env python3
from __future__ import annotations

import os
import re
from collections.abc import Iterable, Mapping

VPAD_HID_PHYS = "hefesto-vpad"

VPAD_UNIQ_PREFIXO = "02:fe:"

VPAD_MARCA_NO_NOME = "(Hefesto P"

_PHYS_DO_NO_NAO_SERVE = True


def campos_do_uevent(texto: str) -> dict[str, str]:
    return dict(
        linha.split("=", 1) for linha in texto.splitlines() if "=" in linha
    )


def ler_uevent(caminho: str) -> dict[str, str]:
    try:
        with open(caminho, encoding="utf-8", errors="replace") as arquivo:
            return campos_do_uevent(arquivo.read())
    except OSError:
        return {}


def e_vpad_do_hefesto(
    campos: Mapping[str, str],
    *,
    uniq_do_no: str = "",
    nome: str = "",
) -> bool:
    if campos.get("HID_PHYS", "").strip().lower().startswith(VPAD_HID_PHYS):
        return True
    if campos.get("HID_UNIQ", "").strip().lower().startswith(VPAD_UNIQ_PREFIXO):
        return True
    if uniq_do_no.strip().lower().startswith(VPAD_UNIQ_PREFIXO):
        return True
    return VPAD_MARCA_NO_NOME in (nome or campos.get("HID_NAME", ""))


_MORADA_DO_UINPUT = re.compile(r"/devices/virtual/input/input\d+/?$")


def nomes_do_pad_uinput() -> frozenset[str]:
    try:
        from hefesto_dualsense4unix.integrations.uinput_gamepad import FLAVORS
    except Exception:
        return frozenset()
    return frozenset(str(dados["name"]) for dados in FLAVORS.values())


def e_pad_uinput_do_hefesto(
    nome: str, dir_device: str, nomes: Iterable[str] | None = None
) -> bool:
    permitidos = nomes_do_pad_uinput() if nomes is None else frozenset(nomes)
    if not nome or nome not in permitidos:
        return False
    try:
        real = os.path.realpath(dir_device)
    except OSError:
        return False
    return bool(_MORADA_DO_UINPUT.search(real))


def uniq_do_no_de_entrada(dir_device: str) -> str:
    try:
        with open(
            os.path.join(dir_device, "uniq"), encoding="utf-8", errors="replace"
        ) as arquivo:
            return arquivo.read().strip()
    except OSError:
        return ""
