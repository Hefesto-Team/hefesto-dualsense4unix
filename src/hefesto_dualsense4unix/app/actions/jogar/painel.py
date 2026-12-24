from __future__ import annotations

from collections.abc import Callable
from typing import Any, NamedTuple

from hefesto_dualsense4unix.app.actions import home_actions
from hefesto_dualsense4unix.app.actions.mode_transition import (
    MODE_DESKTOP,
    MODE_GAMEPAD,
    MODE_NATIVE,
    mode_of_state,
    plan_mode_transition,
)
from hefesto_dualsense4unix.core import modos
from hefesto_dualsense4unix.integrations import ponte_escada
from hefesto_dualsense4unix.integrations.virtual_pad import (
    CAMINHO_DUALSENSE,
    CAMINHO_XBOX,
    MODO_NINTENDO,
    modo_do_par,
    normalizar_caminho,
)
from hefesto_dualsense4unix.integrations.virtual_pad import (
    MODOS as MODOS_UNICOS,
)

SEM_LEITOR = "—"

SEM_ALGARISMO = "\N{EN DASH}"


class Modo(NamedTuple):
    chave: str
    rotulo: str
    lido_como: str | None
    porque_nao: str = ""

    @property
    def tem_leitor(self) -> bool:
        return self.lido_como is not None


_ROTULO_DO_MODO: dict[str, str] = dict(home_actions._MODE_ITEMS)

MODO_DA_SECAO_CONTROLES = "automatico"

MODOS_DA_TELA: tuple[Modo, ...] = (
    Modo(MODE_GAMEPAD, _ROTULO_DO_MODO[MODE_GAMEPAD], MODE_GAMEPAD),
    Modo(MODE_NATIVE, _ROTULO_DO_MODO[MODE_NATIVE], MODE_NATIVE),
    Modo(MODE_DESKTOP, _ROTULO_DO_MODO[MODE_DESKTOP], MODE_DESKTOP),
    Modo(MODO_DA_SECAO_CONTROLES, "Modo automático", None),
)

MODOS_LIGADOS: tuple[str, ...] = (MODE_GAMEPAD, MODE_DESKTOP)

NO_DESLIGADO: frozenset[str] = frozenset(
    m.chave for m in modos.da_fileira(modos.DESLIGADO) if m.chave in MODOS_UNICOS
)


def modo_vivo(state: dict[str, Any] | None) -> str | None:
    return mode_of_state(state)


def ligado_por_modo(chave: str | None) -> bool | None:
    if not chave:
        return None
    return chave in MODOS_LIGADOS


def hefesto_ligado(state: dict[str, Any] | None) -> bool | None:
    modo = modo_vivo(state)
    if modo == MODE_GAMEPAD and modo_unico_vivo(state) in NO_DESLIGADO:
        return False
    return ligado_por_modo(modo)


def caminho_vivo(state: dict[str, Any] | None) -> str | None:
    if not isinstance(state, dict):
        return None
    gamepad = state.get("gamepad_emulation")
    if not isinstance(gamepad, dict):
        return None
    publicado = normalizar_caminho(gamepad.get("caminho"))
    if publicado is not None:
        return publicado
    if gamepad.get("backend") == "uhid":
        return CAMINHO_DUALSENSE
    return None


def modo_unico_vivo(state: dict[str, Any] | None) -> str | None:
    caminho = caminho_vivo(state)
    if caminho is None or not isinstance(state, dict):
        return None
    gamepad = state.get("gamepad_emulation")
    flavor = gamepad.get("flavor") if isinstance(gamepad, dict) else None
    return modo_do_par(caminho, flavor)


ESCRITOR_DOS_MODOS: dict[str, str] = {
    MODE_DESKTOP: "`mode_transition.plan_mode_transition('desktop')` — dois IPCs em ordem "
    "(`gamepad.emulation.set` off e `desktop.arranjo.apply`, que também sai "
    "do Modo Nativo), os dois com `origin='manual'`. O desligar do "
    "gamepad com origem manual é o que GRAVA o `gamepad_disabled.flag` "
    "(`utils/session.save_gamepad_emulation`), e é por isso que a escolha de quem usa "
    "sobrevive a reiniciar o daemon e a máquina.",
    MODE_GAMEPAD: "`mode_transition.plan_mode_transition('gamepad')` — um IPC só, "
    "`gamepad.emulation.set` on com `origin='manual'`, que também sai do "
    "Modo Nativo. O ligar APAGA o `gamepad_disabled.flag`, que é o que devolve "
    "à automação o direito de ligar sozinha com dois controles na mesa.",
    MODE_NATIVE: "`mode_transition.plan_mode_transition('native')` — `native.mode.set` "
    "com `origin='manual'`. Ele NÃO mexe no `gamepad_disabled.flag`: o opt-out "
    "do gamepad é outro eixo, e o daemon guarda os dois separados.",
}


ESCRITOR_POR_OUTRO_GESTO: dict[str, str] = {
    MODO_DA_SECAO_CONTROLES: "o gesto `modo-dos-controles` da seção Controles "
    "(`interface/pacotes/a02_controles.modo_dos_controles`), que grava o "
    "`controles_modo` no perfil ativo (`save_profile`). Ele não troca o modo do "
    "Hefesto, e por isso não tem plano de IPC aqui.",
}


def escritor_do_modo(chave: str) -> str:
    escritor = ESCRITOR_DOS_MODOS.get(chave) or ESCRITOR_POR_OUTRO_GESTO.get(chave)
    if escritor is not None:
        return escritor
    for modo in MODOS_DA_TELA:
        if modo.chave == chave:
            return (
                "NINGUÉM APLICA este botão. " + modo.porque_nao
                if modo.porque_nao
                else "NINGUÉM APLICA este botão, e o motivo não está declarado."
            )
    return (
        "SEM LINHA na fileira de modos — este gesto chegou de um endereço que o "
        "gerador não escreve. Nada foi aplicado."
    )


def porque_nao_aplica(chave: str) -> str:
    if chave in ESCRITOR_DOS_MODOS or chave in ESCRITOR_POR_OUTRO_GESTO:
        return ""
    return escritor_do_modo(chave)


def plano_do_modo(
    chave: str, mascara: str | None = None, caminho: str | None = None
) -> list[tuple[str, dict[str, Any]]] | None:
    if chave not in ESCRITOR_DOS_MODOS:
        return None
    return plan_mode_transition(chave, mascara, caminho)


def plano_do_interruptor(
    ligado: bool, state: dict[str, Any] | None
) -> list[tuple[str, dict[str, Any]]] | None:
    agora = hefesto_ligado(state)
    modo = modo_vivo(state)
    unico = modo_unico_vivo(state)
    if ligado:
        if agora and modo == MODE_DESKTOP:
            return plano_do_modo(MODE_DESKTOP)
        if unico in NO_DESLIGADO:
            return plano_do_modo(MODE_GAMEPAD, caminho=CAMINHO_DUALSENSE)
        return plano_do_modo(MODE_GAMEPAD)
    if agora is False and modo == MODE_GAMEPAD and unico in NO_DESLIGADO:
        return plano_do_modo(MODE_GAMEPAD, unico)
    return plano_do_modo(MODE_NATIVE)


class Chip(NamedTuple):
    chave: str
    rotulo: str
    ponte: ponte_escada.Ponte | None
    modo: str | None = None
    caminho: str | None = None

    @property
    def indice(self) -> int:
        if self.ponte is None:
            return -1
        return ponte_escada.indice_do_degrau(self.ponte)

    @property
    def algarismo(self) -> str:
        indice = self.indice
        return SEM_ALGARISMO if indice < 0 else str(indice + 1)


_ROTULO: dict[str, str] = {m.chave: m.rotulo for m in modos.MODOS}

CHIPS_DA_ESCADA: tuple[Chip, ...] = (
    Chip(
        "dualsense",
        _ROTULO["dualsense"],
        ponte_escada.Ponte(ponte_escada.KIND_GAMEPAD, ponte_escada.MASCARA_DUALSENSE),
        caminho=CAMINHO_DUALSENSE,
    ),
    Chip(
        "xbox",
        _ROTULO["xbox"],
        ponte_escada.Ponte(ponte_escada.KIND_GAMEPAD, ponte_escada.MASCARA_XBOX),
        caminho=CAMINHO_XBOX,
    ),
    Chip(MODO_NINTENDO, _ROTULO[MODO_NINTENDO], None, modo=MODE_GAMEPAD),
    Chip(
        "steam",
        _ROTULO["steam"],
        ponte_escada.Ponte(
            ponte_escada.KIND_GAMEPAD,
            ponte_escada.MASCARA_DUALSENSE,
            steam_input=True,
        ),
    ),
    Chip(
        "navegacao",
        _ROTULO["navegacao"],
        ponte_escada.Ponte(ponte_escada.KIND_DESKTOP),
        modo=MODE_DESKTOP,
    ),
)


class Aviso(NamedTuple):
    selo: str
    fonte: Callable[[dict[str, Any] | None], str | None]
    nome: str


FRASE_DO_MODO_NATIVO = "«Status» em «Desligado» com {quantos} controles ligados."

SELO_DA_PAUSA = "PAUSA"
SELO_DO_ERRO = "ERRO"
SELO_DO_GAMEPAD = "GAMEPAD"
SELO_DO_MODO = "MODO"
SELO_DO_JOGO = "JOGO"
SELO_DO_RADIO = "RÁDIO"
SELO_DO_PERFIL = "PERFIL"
ORDEM_DA_GRAVIDADE: tuple[str, ...] = (
    SELO_DA_PAUSA, SELO_DO_ERRO, SELO_DO_GAMEPAD, SELO_DO_MODO, SELO_DO_JOGO, SELO_DO_RADIO,
    SELO_DO_PERFIL,
)


def aviso_do_modo_nativo(state: dict[str, Any] | None) -> str | None:
    if not isinstance(state, dict) or state.get("native_mode") is not True:
        return None
    entradas = state.get("controllers")
    if not isinstance(entradas, list):
        return None
    quantos = sum(
        1 for e in entradas if isinstance(e, dict) and e.get("connected") is True
    )
    if quantos < 2:
        return None
    return FRASE_DO_MODO_NATIVO.format(quantos=quantos)


def aviso_do_grab_dobrado(state: dict[str, Any] | None) -> str | None:
    if not isinstance(state, dict):
        return None
    gamepad = state.get("gamepad_emulation")
    gamepad_on = bool(gamepad.get("enabled")) if isinstance(gamepad, dict) else False
    entradas = state.get("controllers")
    if not isinstance(entradas, list):
        return None
    primario = any(
        isinstance(e, dict) and e.get("connected") is True and bool(e.get("is_primary"))
        for e in entradas
    )
    aviso = home_actions.aviso_de_grab(
        state.get("primary_grab_state"), is_primary=primario, gamepad_on=gamepad_on
    )
    if aviso is None:
        return None
    linha, porque = aviso
    return f"{linha}. {porque}"


FRASE_DA_ORIGEM_DO_MODO = "Quem pôs o Hefesto em «{modo}» foi o perfil ativo, e não um gesto seu."

SEPARADOR_DA_ORIGEM = " · "

ROTULO_DO_NATIVO_NA_ORIGEM = "Desligado"


def _rotulo_do_gamepad(state: dict[str, Any]) -> str:
    unico = modo_unico_vivo(state)
    return next((c.rotulo for c in CHIPS_DA_ESCADA if unico and c.chave == unico), "Ligado")


def aviso_da_origem_do_modo(state: dict[str, Any] | None) -> str | None:
    if not isinstance(state, dict):
        return None
    partes: list[str] = []
    if state.get("native_mode") and state.get("native_mode_origin") == "profile":
        partes.append(FRASE_DA_ORIGEM_DO_MODO.format(modo=ROTULO_DO_NATIVO_NA_ORIGEM))
    if state.get("mode_from_profile") == "gamepad":
        partes.append(FRASE_DA_ORIGEM_DO_MODO.format(modo=_rotulo_do_gamepad(state)))
    return SEPARADOR_DA_ORIGEM.join(partes) if partes else None


RECONECTAR_SEM_SERVICO = (
    "Não consegui falar com o serviço para reconectar os controles — o Hefesto "
    "pode estar desligado."
)


def recibo_do_reconectar(jogadores: object, resultado: object) -> str:
    return _na_lingua_da_tela(resultado)


_NAO_CONFERIU = "Não consegui conferir a numeração dos controles."
_NAO_COMPACTOU = "Não consegui ajustar a numeração dos controles."


_VOLTARAM_PELO_RADIO = "{quantos} controle(s) voltaram pelo rádio."
_ESPERAM_O_PS = (
    "Aperte PS em {quantos} controle(s): o rádio dizia que estavam aqui e o "
    "sistema não os via, e eu derrubei esse elo morto."
)


def recado_do_radio(voltaram: int, esperam_o_ps: int) -> str:
    partes = []
    if voltaram > 0:
        partes.append(_VOLTARAM_PELO_RADIO.format(quantos=voltaram))
    if esperam_o_ps > 0:
        partes.append(_ESPERAM_O_PS.format(quantos=esperam_o_ps))
    return " ".join(partes)


def _na_lingua_da_tela(resultado: object) -> str:
    if _sem_noticia(resultado):
        return ""
    if not isinstance(resultado, dict):
        return _NAO_CONFERIU
    return _NAO_COMPACTOU


def _sem_noticia(resultado: object) -> bool:
    if not isinstance(resultado, dict):
        return False
    if not resultado.get("ok"):
        return resultado.get("reason") == "sessao_de_jogo_aberta"
    return True


AVISOS_DA_TELA: tuple[Aviso, ...] = (
    Aviso(SELO_DA_PAUSA, home_actions.texto_da_pausa, "home_actions.texto_da_pausa"),
    Aviso(SELO_DO_GAMEPAD, home_actions.vpad_degradation_text,
          "home_actions.vpad_degradation_text"),
    Aviso(SELO_DO_RADIO, home_actions.texto_do_radio_fragil, "home_actions.texto_do_radio_fragil"),
    Aviso(SELO_DO_JOGO, home_actions.aviso_do_wrapper, "home_actions.aviso_do_wrapper"),
    Aviso(SELO_DO_PERFIL, home_actions.autoswitch_lock_text, "home_actions.autoswitch_lock_text"),
    Aviso(SELO_DO_PERFIL, home_actions.texto_do_cadeado_cego, "home_actions.texto_do_cadeado_cego"),
    Aviso(SELO_DO_MODO, aviso_do_modo_nativo, "painel.aviso_do_modo_nativo"),
    Aviso(SELO_DO_MODO, home_actions.texto_do_desktop_sem_emulacao,
          "home_actions.texto_do_desktop_sem_emulacao"),
    Aviso(SELO_DO_GAMEPAD, aviso_do_grab_dobrado, "painel.aviso_do_grab_dobrado"),
    Aviso(SELO_DO_JOGO, home_actions._reconciliar_gate_text,
          "home_actions._reconciliar_gate_text"),
    Aviso(SELO_DO_PERFIL, aviso_da_origem_do_modo, "painel.aviso_da_origem_do_modo"),
)


def avisos_do_estado(state: dict[str, Any] | None) -> list[dict[str, str]]:
    fora: list[dict[str, str]] = []
    for aviso in AVISOS_DA_TELA:
        try:
            texto = aviso.fonte(state)
        except Exception as erro:
            fora.append(
                {
                    "selo": SELO_DO_ERRO,
                    "texto": f"{aviso.nome} não respondeu ({type(erro).__name__}).",
                    "fonte": aviso.nome,
                }
            )
            continue
        if texto:
            fora.append({"selo": aviso.selo, "texto": str(texto), "fonte": aviso.nome})
    return fora


__all__ = [
    "AVISOS_DA_TELA",
    "CHIPS_DA_ESCADA",
    "ESCRITOR_DOS_MODOS",
    "ESCRITOR_POR_OUTRO_GESTO",
    "FRASE_DA_ORIGEM_DO_MODO",
    "FRASE_DO_MODO_NATIVO",
    "MODOS_DA_TELA",
    "MODOS_LIGADOS",
    "MODO_DA_SECAO_CONTROLES",
    "NO_DESLIGADO",
    "ORDEM_DA_GRAVIDADE",
    "RECONECTAR_SEM_SERVICO",
    "SELO_DA_PAUSA",
    "SELO_DO_ERRO",
    "SELO_DO_GAMEPAD",
    "SELO_DO_JOGO",
    "SELO_DO_MODO",
    "SELO_DO_PERFIL",
    "SELO_DO_RADIO",
    "SEM_ALGARISMO",
    "SEM_LEITOR",
    "SEPARADOR_DA_ORIGEM",
    "Aviso",
    "Chip",
    "Modo",
    "aviso_da_origem_do_modo",
    "aviso_do_grab_dobrado",
    "aviso_do_modo_nativo",
    "avisos_do_estado",
    "caminho_vivo",
    "escritor_do_modo",
    "hefesto_ligado",
    "ligado_por_modo",
    "modo_vivo",
    "plano_do_interruptor",
    "plano_do_modo",
    "porque_nao_aplica",
    "recibo_do_reconectar",
]
