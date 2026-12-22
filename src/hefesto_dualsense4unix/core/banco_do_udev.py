from __future__ import annotations

import ctypes
import os
import threading
from typing import Any

__all__ = ["propriedade_do_devnum", "propriedade_do_syspath"]

_TRAVA = threading.Lock()
_BIBLIOTECA: Any = None


def _biblioteca() -> Any:
    global _BIBLIOTECA
    with _TRAVA:
        if _BIBLIOTECA is None:
            try:
                lib = ctypes.PyDLL("libudev.so.1", use_errno=True)
                lib.udev_new.restype = ctypes.c_void_p
                lib.udev_new.argtypes = []
                lib.udev_unref.restype = ctypes.c_void_p
                lib.udev_unref.argtypes = [ctypes.c_void_p]
                lib.udev_device_new_from_devnum.restype = ctypes.c_void_p
                lib.udev_device_new_from_devnum.argtypes = [
                    ctypes.c_void_p, ctypes.c_char, ctypes.c_ulong]
                lib.udev_device_new_from_syspath.restype = ctypes.c_void_p
                lib.udev_device_new_from_syspath.argtypes = [
                    ctypes.c_void_p, ctypes.c_char_p]
                lib.udev_device_get_property_value.restype = ctypes.c_char_p
                lib.udev_device_get_property_value.argtypes = [
                    ctypes.c_void_p, ctypes.c_char_p]
                lib.udev_device_unref.restype = ctypes.c_void_p
                lib.udev_device_unref.argtypes = [ctypes.c_void_p]
                _BIBLIOTECA = lib
            except (OSError, AttributeError):
                _BIBLIOTECA = False
        return _BIBLIOTECA or None


def _propriedade(abrir: str, argumento: tuple[Any, ...], nome: str) -> str | None:
    lib = _biblioteca()
    if lib is None:
        return None
    contexto = lib.udev_new()
    if not contexto:
        return None
    try:
        dispositivo = getattr(lib, abrir)(contexto, *argumento)
        if not dispositivo:
            return None
        try:
            valor = lib.udev_device_get_property_value(dispositivo, nome.encode("ascii"))
        finally:
            lib.udev_device_unref(dispositivo)
        return None if valor is None else valor.decode("utf-8", errors="replace")
    finally:
        lib.udev_unref(contexto)


def _nome_valido(nome: str) -> bool:
    return isinstance(nome, str) and bool(nome) and nome.isascii() and "\0" not in nome


def propriedade_do_devnum(tipo: str, devnum: int, nome: str) -> str | None:
    if tipo not in ("c", "b") or not _nome_valido(nome):
        return None
    if isinstance(devnum, bool) or not isinstance(devnum, int) or devnum < 0:
        return None
    return _propriedade("udev_device_new_from_devnum", (tipo.encode("ascii"), devnum), nome)


def propriedade_do_syspath(syspath: str | os.PathLike[str], nome: str) -> str | None:
    if not _nome_valido(nome):
        return None
    caminho = os.fsencode(syspath)
    if not caminho or b"\0" in caminho:
        return None
    return _propriedade("udev_device_new_from_syspath", (caminho,), nome)
