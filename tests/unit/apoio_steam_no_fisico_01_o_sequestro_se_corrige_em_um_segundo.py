from __future__ import annotations

from types import SimpleNamespace
from typing import Any


from hefesto_dualsense4unix.core import escritor_cru as ec

JOGO = 5151


class _Mesa:
    def __init__(self) -> None:
        self.evento = False
        self.donos: dict[str, list[int]] = {}
        self.abertos: set[str] = set()
        self.vivos: set[int] = set()
        self.sondas = 0
        self.falhar = False
        self.firmas: dict[str, tuple[int, int]] = {}

    def sonda(self, nos: Any) -> dict[str, list[int]]:
        self.sondas += 1
        if self.falhar:
            raise OSError("varredura interrompida")
        return {n: list(p) for n, p in self.donos.items() if n in set(nos) and p}

    def alcancavel(self, no: str) -> bool:
        return no in self.abertos

    def vivo(self, pid: int) -> bool:
        return pid in self.vivos

    def firma(self, no: str) -> tuple[int, int]:
        return self.firmas.setdefault(no, (int(no.rsplit("hidraw", 1)[-1]), 0))

    def mexer(self, no: str) -> None:
        ino, ctime = self.firma(no)
        self.firmas[no] = (ino, ctime + 1)

    def segurar(self, no: str, pid: int) -> None:
        self.donos.setdefault(no, []).append(pid)
        self.vivos.add(pid)
        self.evento = True

    def soltar(self, no: str, pid: int) -> None:
        self.donos[no] = [p for p in self.donos.get(no, []) if p != pid]
        self.evento = True

    def mexeram(self, _alvos: dict[int, str]) -> bool:
        mexeu, self.evento = self.evento, False
        return mexeu


def _vigia(mesa: _Mesa) -> ec.VigiaDoSequestro:
    return ec.VigiaDoSequestro(
        sonda=mesa.sonda, alcancavel=mesa.alcancavel, vivo=mesa.vivo, firma=mesa.firma,
        vigia=mesa,
    )


class _Controle:
    def __init__(self, nos: dict[str, str]) -> None:
        self.nos = nos
        self.reescritos: list[list[str]] = []

    def nos_hidraw_por_uniq(self) -> dict[str, str]:
        return dict(self.nos)

    def reafirmar_barra_e_numero(self, uniqs: list[str]) -> dict[str, bool]:
        self.reescritos.append(list(uniqs))
        return dict.fromkeys(uniqs, True)


def _daemon(controle: _Controle, mesa: _Mesa, *, nativo: bool = False) -> SimpleNamespace:
    async def _run_blocking(fn: Any, *args: Any) -> Any:
        return fn(*args)

    daemon = SimpleNamespace(
        controller=controle,
        _run_blocking=_run_blocking,
        is_native_mode=lambda: nativo,
        _is_stopping=lambda: False,
        _stop_event=None,
    )
    daemon._vigia_do_sequestro = _vigia(mesa)
    return daemon


