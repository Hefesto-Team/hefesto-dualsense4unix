"""O `/dev/uhid` de mentira: o `os` troca só o que toca o descritor falso.

Não é arquivo de teste. O `os` é o do processo inteiro: um `os.open` trocado que devolve um número
qualquer, em qualquer caminho, entrega ao `rmtree` do teardown um descritor que não existe, e o
`fstat` seguinte cai em EBADF. Aqui o `open` só devolve o descritor falso para `/dev/uhid`, e
`close`, `read`, `write` e `set_blocking` só o tratam quando é o falso; o resto segue o `os`
de verdade.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import uhid_gamepad

FD_FALSO = 4242


def trocar_o_os_do_uhid(
    monkeypatch: pytest.MonkeyPatch,
    *,
    ao_escrever: Callable[[bytes], int],
    ao_ler: Callable[[], bytes],
    fd: int = FD_FALSO,
) -> None:
    """Põe no `os` um dublê que só age no descritor `fd`."""
    de_verdade = {nome: getattr(os, nome)
                  for nome in ("open", "close", "set_blocking", "write", "read")}

    def abrir(caminho: Any, *args: Any, **kwargs: Any) -> int:
        try:
            alvo = os.fsdecode(caminho)
        except (TypeError, ValueError):
            alvo = ""
        if alvo == uhid_gamepad.UHID_NODE:
            return fd
        return int(de_verdade["open"](caminho, *args, **kwargs))

    def fechar(descritor: int) -> None:
        if descritor != fd:
            de_verdade["close"](descritor)

    def bloquear(descritor: int, bloqueia: bool) -> None:
        if descritor != fd:
            de_verdade["set_blocking"](descritor, bloqueia)

    def escrever(descritor: int, dados: bytes) -> int:
        if descritor == fd:
            return ao_escrever(dados)
        return int(de_verdade["write"](descritor, dados))

    def ler(descritor: int, tamanho: int) -> bytes:
        if descritor == fd:
            return ao_ler()
        return bytes(de_verdade["read"](descritor, tamanho))

    for nome, troca in (("open", abrir), ("close", fechar), ("set_blocking", bloquear),
                        ("write", escrever), ("read", ler)):
        monkeypatch.setattr(os, nome, troca)
