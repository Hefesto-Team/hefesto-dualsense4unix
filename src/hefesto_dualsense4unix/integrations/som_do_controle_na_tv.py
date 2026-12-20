from __future__ import annotations

from hefesto_dualsense4unix.integrations.alto_falante_bt import nome_do_sink
from hefesto_dualsense4unix.integrations.dualsense_bt_audio import marca_do_aparelho
from hefesto_dualsense4unix.integrations.laco_de_audio import Lacos

__all__ = ["desligar", "desligar_todos", "esta_ligado", "ligados", "ligar"]

_LACOS = Lacos("som-do-controle-na-tv")


def esta_ligado(uniq: str) -> bool:
    return _LACOS.esta_ligado(marca_do_aparelho(uniq))


def ligados() -> tuple[str, ...]:
    return _LACOS.ligados()


def ligar(uniq: str, *, destino: str = "") -> bool:
    sink = nome_do_sink(uniq)
    if not sink:
        return False
    return _LACOS.ligar(
        marca_do_aparelho(uniq), captura=sink, destino=destino,
        canais=2, mapa="[ FL FR ]", do_monitor=True)


def desligar(uniq: str) -> bool:
    return _LACOS.desligar(marca_do_aparelho(uniq))


def desligar_todos() -> int:
    return _LACOS.desligar_todos()
