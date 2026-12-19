from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from hefesto_dualsense4unix.integrations.exame_da_mesa import (
    ESTADO_ATENCAO,
    ESTADO_CERTO,
    ESTADO_NAO_SEI,
    ESTADO_PROBLEMA,
    Item,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

TITULO = "Está tudo certo?"

ESCOPO = (
    "Este exame olha o que está ligado: portas, energia e rádio. O estado do "
    "Hefesto e do som fica na aba Sistema."
)

DICA: str | None = (
    "O mesmo exame que o Hefesto já sabe fazer pelo terminal, agora com "
    f"resposta em uma linha. Só lê — não muda nada na máquina. {ESCOPO}"
)


FRASE_DO_SELO = {
    ESTADO_CERTO: "Pronto para jogar",
    ESTADO_ATENCAO: "Dá para jogar, mas vale um ajuste",
    ESTADO_PROBLEMA: "Há algo atrapalhando o jogo",
    ESTADO_NAO_SEI: "Não deu para conferir tudo",
}


PREFIXO_DA_CURA = "O que fazer: "


ESCADA_DE_GRAVIDADE = (
    ESTADO_PROBLEMA,
    ESTADO_ATENCAO,
    ESTADO_NAO_SEI,
    ESTADO_CERTO,
)

COLUNAS = 2


def _escapar(texto: str) -> str:
    return texto.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def o_mais_grave(primeiro: str, segundo: str) -> str:
    for estado in ESCADA_DE_GRAVIDADE:
        if segundo == estado:
            return segundo
        if primeiro == estado:
            return primeiro
    return segundo


def contagens_do_cabecalho(itens: Sequence[Item]) -> tuple[int, int]:
    conferencias = [item for item in itens if item.ordem is None]
    sem_resposta = sum(
        1 for item in conferencias if item.estado == ESTADO_NAO_SEI
    )
    return len(conferencias) - sem_resposta, sem_resposta


def leitura_das_ordens(maquina: Any) -> Any:
    from hefesto_dualsense4unix.integrations import (
        bateria_do_computador,
        censo_do_barramento,
        entrada_a_entrada,
        entradas_do_gabinete,
        mapa_das_portas,
        ordens_da_mesa,
    )
    from hefesto_dualsense4unix.utils.maquina import entradas_do_mapa

    censo = censo_do_barramento.ler_o_barramento()
    mapa = maquina.mapa
    radios = maquina.mesa.radios
    return ordens_da_mesa.Leitura(
        censo=censo,
        entradas=entradas_do_gabinete.listar_entradas(),
        vizinhas=mapa_das_portas.vizinhas_de_verdade(mapa, censo),
        ocupante_da_entrada={
            numero: mapa_das_portas.ocupante_de(mapa, numero, censo)
            for numero in mapa.portas
        },
        entradas_livres_declaradas=mapa_das_portas.portas_livres(mapa, censo),
        nomes_declarados={
            chave: radio.apelido
            for chave, radio in radios.items()
            if radio.apelido
        },
        tipos_declarados={
            chave: radio.tipo for chave, radio in radios.items() if radio.tipo
        },
        nomes_das_entradas={
            numero: nome
            for numero in entradas_do_mapa(mapa)
            if (nome := entrada_a_entrada.nome_da_entrada(numero, maquina=maquina))
        },
        entradas_esticadas=tuple(
            numero for numero in mapa.portas if mapa_das_portas.esticada(mapa, numero)
        ),
        bateria=bateria_do_computador.tem_bateria(),
    )


