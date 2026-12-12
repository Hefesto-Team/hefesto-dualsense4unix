from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from hefesto_dualsense4unix.integrations.virtual_pad import par_da_secao_do_gamepad
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)


MASCARA_DUALSENSE = "dualsense"
MASCARA_XBOX = "xbox"

KIND_GAMEPAD = "gamepad"
KIND_NATIVE = "native"
KIND_DESKTOP = "desktop"

POR_GESTO = "gesto"
POR_SILENCIO = "silencio"
POR_ESCOLHA_DO_USUARIO = "escolha_do_usuario"
CONFIRMACOES = frozenset({POR_GESTO, POR_SILENCIO, POR_ESCOLHA_DO_USUARIO})

SUBIR_AGORA = "agora"
SUBIR_SO_COM_GESTO = "so_com_gesto"
SUBIR_REABRINDO_O_JOGO = "reabrindo_o_jogo"
SUBIR_FECHANDO_A_STEAM = "fechando_a_steam"

SILENCIO_CONFIRMA_SEC = 180.0


@dataclass(frozen=True)
class Ponte:
    kind: str
    mascara: str | None = None
    steam_input: bool = False

    @property
    def chave(self) -> str:
        alvo = self.mascara or "-"
        return f"{self.kind}/{alvo}{'+steam_input' if self.steam_input else ''}"


@dataclass(frozen=True)
class Degrau:
    ponte: Ponte
    porque: str
    recria_vpad: bool
    exige_reabrir_jogo: bool
    exige_fechar_steam: bool

    @property
    def ao_vivo(self) -> bool:
        return not self.exige_reabrir_jogo and not self.exige_fechar_steam


ESCADA: tuple[Degrau, ...] = (
    Degrau(
        ponte=Ponte(KIND_GAMEPAD, MASCARA_DUALSENSE),
        porque=(
            "Dez linhas do mapa-controles.csv só chegam ao jogo por `uhid` — "
            "giroscópio, acelerômetro, os dois pontos do touchpad, o clique, o "
            "rumble por FF e o roteado, a réplica do output, o jack e a "
            "bateria. Errar aqui custa um aperto de botão; errar para Xbox "
            "custa as dez, e custa em silêncio."
        ),
        recria_vpad=True,
        exige_reabrir_jogo=False,
        exige_fechar_steam=False,
    ),
    Degrau(
        ponte=Ponte(KIND_GAMEPAD, MASCARA_XBOX),
        porque=(
            "A máscara `045e:028e` é o piso mais largo que existe: sete eixos, "
            "um nó de entrada, rumble por evdev que funciona em tudo "
            "(pilha-steam-input-xpad-sdl.md §1.5). Não carrega nenhuma das dez "
            "linhas `uhid`, e é por isso que essa ponte é o segundo degrau e não o "
            "primeiro."
        ),
        recria_vpad=True,
        exige_reabrir_jogo=False,
        exige_fechar_steam=False,
    ),
    Degrau(
        ponte=Ponte(KIND_NATIVE),
        porque=(
            "Sem vpad: o jogo fala com o DualSense físico. É a ponte dos jogos "
            "que escrevem no hidraw direto (medido em 06/08) e "
            "recusam um intermediário. Só vale no próximo lançamento — com o "
            "jogo aberto, o IGNORE congelado na env esconde o físico e o "
            "resultado é ZERO controles (`launch_env._nativos_fora_da_"
            "antecipacao`)."
        ),
        recria_vpad=True,
        exige_reabrir_jogo=True,
        exige_fechar_steam=False,
    ),
    Degrau(
        ponte=Ponte(KIND_GAMEPAD, MASCARA_DUALSENSE, steam_input=True),
        porque=(
            "A Steam entrega a ENTRADA e o Hefesto fica inteiro na SAÍDA — os "
            "ajustes do usuário vencem o jogo (CONTROLE-SONY-MEDIDO-01, A INVERSÃO). "
            "É a única ponte da classe 'só aceita Steam Input', medida em "
            "18→19/08. Fica por último por ser a mais cara de "
            "tentar: exige fechar a Steam, reabrir a Steam e reabrir o jogo."
        ),
        recria_vpad=False,
        exige_reabrir_jogo=True,
        exige_fechar_steam=True,
    ),
)


def indice_do_degrau(ponte: Ponte) -> int:
    for indice, degrau in enumerate(ESCADA):
        if degrau.ponte == ponte:
            return indice
    return -1


def ponte_do_perfil(profile: Any, *, na_allowlist: bool) -> Ponte | None:
    mode = getattr(profile, "mode", None)
    if mode is None:
        return None
    kind = getattr(mode, "kind", None)
    if kind not in (KIND_GAMEPAD, KIND_NATIVE, KIND_DESKTOP):
        return None
    mascara = (
        par_da_secao_do_gamepad(
            getattr(mode, "caminho", None), getattr(mode, "gamepad_flavor", None)
        )[0]
        if kind == KIND_GAMEPAD
        else None
    )
    return Ponte(kind=str(kind), mascara=mascara, steam_input=bool(na_allowlist))


def ponte_do_carimbo(carimbo: Any) -> Ponte | None:
    if carimbo is None:
        return None
    kind = getattr(carimbo, "kind", None)
    if kind not in (KIND_GAMEPAD, KIND_NATIVE, KIND_DESKTOP):
        return None
    mascara = getattr(carimbo, "gamepad_flavor", None) if kind == KIND_GAMEPAD else None
    return Ponte(
        kind=str(kind),
        mascara=str(mascara) if mascara is not None else None,
        steam_input=bool(getattr(carimbo, "steam_input", False)),
    )


def caminho_do_perfil(profile: Any) -> str | None:
    mode = getattr(profile, "mode", None)
    if mode is None or getattr(mode, "kind", None) != KIND_GAMEPAD:
        return None
    caminho = getattr(mode, "caminho", None)
    if caminho in (MASCARA_DUALSENSE, MASCARA_XBOX):
        return str(caminho)
    return None


def divergencia_com_o_carimbo(
    profile: Any, carimbo: Ponte | None, *, na_allowlist: bool
) -> tuple[str, str, str] | None:
    if carimbo is None:
        return None
    perfil = ponte_do_perfil(profile, na_allowlist=na_allowlist)
    if perfil is None:
        return None
    if perfil.kind != carimbo.kind:
        return ("kind", perfil.kind, carimbo.kind)
    if perfil.steam_input != carimbo.steam_input:
        return (
            "steam_input",
            "sim" if perfil.steam_input else "não",
            "sim" if carimbo.steam_input else "não",
        )
    do_perfil = caminho_do_perfil(profile)
    if do_perfil is not None and carimbo.mascara and do_perfil != carimbo.mascara:
        return ("caminho", do_perfil, str(carimbo.mascara))
    return None


def proximo_degrau(
    *, ponte_atual: Ponte | None, confirmada: Ponte | None = None
) -> Degrau | None:
    if confirmada is not None:
        return None
    if ponte_atual is None:
        return ESCADA[0]
    posicao = indice_do_degrau(ponte_atual)
    if posicao < 0:
        return None
    proxima = posicao + 1
    if proxima >= len(ESCADA):
        return None
    return ESCADA[proxima]


def como_subir(degrau: Degrau, *, jogo_vivo: bool) -> str:
    if degrau.exige_fechar_steam:
        return SUBIR_FECHANDO_A_STEAM
    if jogo_vivo and degrau.exige_reabrir_jogo:
        return SUBIR_REABRINDO_O_JOGO
    if jogo_vivo:
        return SUBIR_SO_COM_GESTO
    return SUBIR_AGORA


def confirmacao_por_silencio(
    *,
    ponte_atual: Ponte | None,
    ultimo_gesto: float,
    agora: float,
    jogo_vivo: bool,
    confirmada: Ponte | None = None,
    gestos: int = 0,
) -> Ponte | None:
    if ponte_atual is None:
        return None
    if confirmada is not None and not (gestos > 0 and ponte_atual != confirmada):
        return None
    if not jogo_vivo:
        return None
    if (agora - ultimo_gesto) < SILENCIO_CONFIRMA_SEC:
        return None
    return ponte_atual


def por_que_confirmou(gestos: int) -> str:
    return POR_GESTO if gestos > 0 else POR_SILENCIO


__all__ = [
    "CONFIRMACOES",
    "ESCADA",
    "KIND_DESKTOP",
    "KIND_GAMEPAD",
    "KIND_NATIVE",
    "MASCARA_DUALSENSE",
    "MASCARA_XBOX",
    "POR_ESCOLHA_DO_USUARIO",
    "POR_GESTO",
    "POR_SILENCIO",
    "SILENCIO_CONFIRMA_SEC",
    "SUBIR_AGORA",
    "SUBIR_FECHANDO_A_STEAM",
    "SUBIR_REABRINDO_O_JOGO",
    "SUBIR_SO_COM_GESTO",
    "Degrau",
    "Ponte",
    "como_subir",
    "confirmacao_por_silencio",
    "indice_do_degrau",
    "ponte_do_carimbo",
    "ponte_do_perfil",
    "por_que_confirmou",
    "proximo_degrau",
]
