from __future__ import annotations

from collections.abc import Callable, Iterable

from hefesto_dualsense4unix.integrations.dualsense_bt_audio import marca_do_aparelho
from hefesto_dualsense4unix.integrations.laco_de_audio import LATENCIA_MS, Lacos

__all__ = [
    "LATENCIA_MS",
    "ROTA_NO_CONTROLE",
    "desligar",
    "desligar_todos",
    "destino_da_rota",
    "destino_de",
    "esta_ligado",
    "ligados",
    "ligar",
    "seguir",
]

_LACOS = Lacos("retorno-do-mic")


def esta_ligado(uniq: str) -> bool:
    return _LACOS.esta_ligado(marca_do_aparelho(uniq))


def ligados() -> tuple[str, ...]:
    return _LACOS.ligados()


def ligar(uniq: str, fonte: str, *, destino: str = "") -> bool:
    marca = marca_do_aparelho(uniq)
    if not marca or not fonte:
        return False
    return _LACOS.ligar(
        marca, captura=fonte, destino=destino, canais=1, mapa="[ MONO ]")


def desligar(uniq: str) -> bool:
    return _LACOS.desligar(marca_do_aparelho(uniq))


def desligar_todos() -> int:
    return _LACOS.desligar_todos()


ROTA_NO_CONTROLE = "pc"


def destino_da_rota(
    rota: str,
    *,
    sink_do_controle: str,
    sink_padrao: str,
    anterior: str,
    saidas_medidas: Iterable[str],
    e_de_controle: Callable[[str], bool],
) -> str:
    if rota == ROTA_NO_CONTROLE and sink_do_controle:
        return sink_do_controle
    for candidato in (sink_padrao, anterior):
        if candidato and not e_de_controle(candidato):
            return candidato
    for sink in saidas_medidas:
        if sink and not sink.startswith("hefesto") and not e_de_controle(sink):
            return sink
    return ""


def destino_de(uniq: str) -> str | None:
    return _LACOS.destino_de(marca_do_aparelho(uniq))


def seguir(uniq: str, destino: str) -> bool:
    return _LACOS.seguir(marca_do_aparelho(uniq), destino)
