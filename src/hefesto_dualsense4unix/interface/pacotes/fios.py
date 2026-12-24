from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

from hefesto_dualsense4unix.interface import registro_dos_fios as registro_dos_fios


def soltar(nome: str, alvo: Callable[..., Any], *args: Any) -> threading.Thread:
    if not nome:
        raise ValueError("fio sem nome: diga o que ele faz")
    fio = registro_dos_fios.registrar(
        threading.Thread(target=alvo, args=args, name=nome, daemon=True))
    fio.start()
    return fio


def ao_mesmo_tempo(nome: str, *leituras: Callable[[], Any]) -> tuple[Any, ...]:
    resultados: list[Any] = [None] * len(leituras)
    erros: list[BaseException | None] = [None] * len(leituras)

    def ler(i: int) -> None:
        try:
            resultados[i] = leituras[i]()
        except BaseException as erro:
            erros[i] = erro

    outros = [registro_dos_fios.registrar(
        threading.Thread(target=ler, args=(i,), name=f"{nome}-{i}", daemon=True))
        for i in range(1, len(leituras))]
    for fio in outros:
        fio.start()
    if leituras:
        ler(0)
    for fio in outros:
        fio.join()
    for erro in erros:
        if erro is not None:
            raise erro
    return tuple(resultados)


def vivos() -> list[threading.Thread]:
    return registro_dos_fios.vivos()


class AindaNaoChegou(BaseException):
    ...


_NA_JANELA = [False]


_QUEM_ESPERA: list[Callable[[], Any] | None] = [None]


def ligar_a_janela(ligada: bool = True) -> None:
    _NA_JANELA[0] = ligada
    if not ligada:
        _QUEM_ESPERA[0] = None


def quem_espera(avisar: Callable[[], Any]) -> None:
    _QUEM_ESPERA[0] = avisar


def ha_quem_espere() -> bool:
    return _NA_JANELA[0] and _QUEM_ESPERA[0] is not None


def chegou() -> None:
    avisar = _QUEM_ESPERA[0]
    if avisar is not None:
        avisar()


def no_fio_da_janela() -> bool:
    return _NA_JANELA[0] and threading.current_thread() is threading.main_thread()
