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
    return tuple(m for m in MODOS if m.fileira == fileira)


def giro_do_r3() -> tuple[str, ...]:
    return tuple(m.no_servico for m in MODOS if m.no_giro_do_r3)


def seguinte_no_giro(atual: str) -> str:
    giro = giro_do_r3()
    if atual not in giro:
        return giro[0]
    return giro[(giro.index(atual) + 1) % len(giro)]


def cores_do_servico() -> dict[str, tuple[int, int, int]]:
    return {m.no_servico: m.cor for m in MODOS}


def rotulo_do_cartao(no_servico: str) -> str:
    modo = POR_SERVICO.get(no_servico)
    return modo.rotulo_do_cartao if modo is not None else ""


def nomes_do_cartao(chaves: tuple[str, ...]) -> dict[str, str]:
    return {chave: rotulo_do_cartao(chave) for chave in chaves}
