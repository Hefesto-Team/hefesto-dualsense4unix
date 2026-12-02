"""A TABELA DOS SEIS MODOS DA BARRA da aba Jogar: o dono único de cada palavra, cor e giro.

Cada modo guarda a chave do chip na tela, a palavra do serviço (o gesto e a lightbar), a fileira do
interruptor, o rótulo do chip, o do cartão, a dica, a cor e o desenho do chip. A ordem da tupla é a
ordem da barra: o Ligado da esquerda para a direita, depois o Desligado. O PS + R3 gira a barra
inteira nessa ordem (:func:`seguinte_no_giro`); o PS + L3 não tem ação de fábrica
(`core.acoes_do_gesto.PADRAO`).

Quem precisa de uma lista de modos a deriva daqui; `scripts/check_modos_de_um_dono.py` reprova a
lista literal fora deste arquivo. Só a biblioteca padrão: o desenho, o serviço e a tela o importam.
"""
from __future__ import annotations

from dataclasses import dataclass

LIGADO = "ligado"
DESLIGADO = "desligado"

NO_SERVICO_DUALSENSE = "dualsense"
NO_SERVICO_XBOX = "xbox"
NO_SERVICO_NAVEGACAO = "mouse_teclado"
NO_SERVICO_NATIVO = "nativo"
NO_SERVICO_STEAM_INPUT = "steam_input"
NO_SERVICO_NINTENDO = "nintendo"


@dataclass(frozen=True)
class Modo:
    """Um chip da barra: a chave da tela, a palavra do serviço e o que a tela mostra."""

    chave: str
    no_servico: str
    fileira: str
    rotulo: str
    rotulo_do_cartao: str
    dica: str
    cor: tuple[int, int, int]
    silhueta: tuple[str, str]
    no_giro_do_r3: bool = True


MODOS: tuple[Modo, ...] = (
    Modo("dualsense", NO_SERVICO_DUALSENSE, LIGADO, "Sony DualSense", "DualSense",
         "Pelo canal próprio do DualSense", (255, 121, 198), ("Sony-dualsense.svg", "contorno")),
    Modo("xbox", NO_SERVICO_XBOX, LIGADO, "Xbox", "Xbox",
         "Pelo canal comum, igual ao controle de Xbox", (80, 250, 123), ("xbox.svg", "traco")),
    Modo("navegacao", NO_SERVICO_NAVEGACAO, LIGADO, "Navegação", "Navegação",
         "Navegação", (255, 184, 108), ("teclado-e-mouse.svg", "traco")),
    Modo("nativo", NO_SERVICO_NATIVO, DESLIGADO, "Nativo", "Nativo",
         "Nativo", (248, 248, 242), ("dualsense-edge.svg", "traco")),
    Modo("steam", NO_SERVICO_STEAM_INPUT, DESLIGADO, "Steam Input", "Steam Input",
         "Steam Input", (139, 233, 253), ("steam.svg", "traco")),
    Modo("nintendo", NO_SERVICO_NINTENDO, DESLIGADO, "Nintendo Pro", "Nintendo Pro",
         "Pelo canal do Pro Controller", (189, 147, 249), ("Nintendo-pro_controller.svg", "")),
)

POR_CHAVE: dict[str, Modo] = {m.chave: m for m in MODOS}
POR_SERVICO: dict[str, Modo] = {m.no_servico: m for m in MODOS}


def da_fileira(fileira: str) -> tuple[Modo, ...]:
    """Os modos de uma metade do interruptor, na ordem da barra."""
    return tuple(m for m in MODOS if m.fileira == fileira)


def giro_do_r3() -> tuple[str, ...]:
    """As palavras do serviço que o PS + R3 percorre, na ordem da barra."""
    return tuple(m.no_servico for m in MODOS if m.no_giro_do_r3)


def seguinte_no_giro(atual: str) -> str:
    """O modo à direita de ``atual`` no giro do PS + R3; do último volta ao primeiro.

    ``atual`` é a palavra do serviço. Desconhecida, o giro recomeça do primeiro.
    """
    giro = giro_do_r3()
    if atual not in giro:
        return giro[0]
    return giro[(giro.index(atual) + 1) % len(giro)]


def cores_do_servico() -> dict[str, tuple[int, int, int]]:
    """A cor da lightbar de cada modo, pela palavra do serviço."""
    return {m.no_servico: m.cor for m in MODOS}


def rotulo_do_cartao(no_servico: str) -> str:
    """A palavra do cartão para a palavra do serviço, ou ``""`` sem modo conhecido."""
    modo = POR_SERVICO.get(no_servico)
    return modo.rotulo_do_cartao if modo is not None else ""


def nomes_do_cartao(chaves: tuple[str, ...]) -> dict[str, str]:
    """``{palavra do serviço: palavra do cartão}`` das ``chaves``, na ordem de ``chaves``."""
    return {chave: rotulo_do_cartao(chave) for chave in chaves}
