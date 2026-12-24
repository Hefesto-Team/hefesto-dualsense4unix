from __future__ import annotations

import contextlib
from collections.abc import Callable, Iterable
from typing import Any


class FilaDaSubida:
    _auto_output_provider: Any
    _key_to_uniq: Callable[[str], str | None]
    _na_subida: frozenset[str] | None = None
    _ja_ditos: frozenset[str] = frozenset()

    def _dizer_a_fila(self, na_mesa: Iterable[str], por_abrir: list[str]) -> None:
        presentes = frozenset(na_mesa)
        self._ja_ditos &= presentes
        if self._na_subida is not None:
            self._na_subida &= presentes
        elif por_abrir:
            self._na_subida = frozenset(por_abrir)
        if len(por_abrir) < 2:
            return
        for key in por_abrir:
            if key not in self._ja_ditos:
                self._dizer_que_chegou(key)
        self._ja_ditos |= frozenset(por_abrir)

    def _dizer_quem_chegou(self, new_handles: Iterable[tuple[str, Any]]) -> None:
        for key, handle in new_handles:
            if getattr(handle, "connected", True):
                self._dizer_que_chegou(key)

    def _dizer_que_chegou(self, key: str) -> None:
        chegou = getattr(self._auto_output_provider, "chegou", None)
        uniq = self._key_to_uniq(key)
        if callable(chegou) and uniq is not None:
            with contextlib.suppress(Exception):
                chegou(uniq)

    def _os_da_subida_que_abriram(self, mesa: frozenset[str]) -> frozenset[str]:
        esperados = self._na_subida or frozenset()
        self._na_subida = esperados - mesa
        return esperados & mesa


def chegada_ao_computador(no_do_sys: list[str]) -> tuple[bool, int]:
    _aparelho, ponto, sufixo = no_do_sys[-1].rpartition(".")
    try:
        return (False, int(sufixo, 16)) if ponto else (True, 0)
    except ValueError:
        return (True, 0)
