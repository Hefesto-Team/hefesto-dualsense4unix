"""O estilo de jogo que uma extensão de mentira traz, para os casos que precisam de um estilo
fora do catálogo (D-0612-O-ESTILO-PEDIDO-VEM-DA-EXTENSAO-QUE-O-TRAZ).

``DECLARADO`` é o bloco de ``estilos`` do manifesto; ``trazido`` põe o estilo e o molde no
catálogo como a extensão instalada põe, e devolve o catálogo como estava ao sair (o catálogo é
de módulo e vazaria para o caso seguinte).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from hefesto_dualsense4unix.mods import manifesto
from hefesto_dualsense4unix.profiles import estilos_de_jogo, loader

CHAVE = "sereno"
ROTULO = "Sereno"
COR = (250, 128, 114)

DECLARADO: dict[str, Any] = {
    "chave": CHAVE, "rotulo": ROTULO, "cor": list(COR), "brilho": 1.0, "gatilho": "Off",
    "vibracao": "max", "porque": "o gatilho é do jogo; a vibração sobe e a luz fica parada",
    "sem_timbre": True, "pulso": True,
    "botoes": {"cross": "BTN_LEFT", "circle": "BTN_RIGHT", "square": "KEY_LEFTCTRL",
               "triangle": "KEY_ESC", "l3_direcao": "__CURSOR__", "r3_direcao": "__ROLAGEM__"},
}


def esquecer() -> None:
    """O catálogo volta a ser só o de fábrica, e a próxima leitura dos pedidos relê o disco."""
    estilos_de_jogo.trazer(())
    loader.trazer_moldes(())
    manifesto._PEDIDOS["marca"] = None


@contextmanager
def trazidos(*declarados: dict[str, Any]) -> Iterator[list[estilos_de_jogo.Estilo]]:
    """Os estilos ``declarados`` (o de mentira, sem argumento) no catálogo enquanto o bloco dura."""
    blocos = [manifesto.EstiloDeclarado.model_validate(d) for d in declarados or (DECLARADO,)]
    esquecer()
    estilos_de_jogo.trazer([b.estilo() for b in blocos])
    loader.trazer_moldes([m for b in blocos if (m := b.molde()) is not None])
    try:
        yield [estilos_de_jogo.POR_CHAVE[b.chave] for b in blocos]
    finally:
        esquecer()


@contextmanager
def trazido(declarado: dict[str, Any] | None = None) -> Iterator[estilos_de_jogo.Estilo]:
    """Um estilo só, como :func:`trazidos`."""
    with trazidos(declarado or DECLARADO) as (estilo,):
        yield estilo
