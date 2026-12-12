from __future__ import annotations

import contextlib
import re
from collections.abc import Sequence
from typing import Any, Final

from hefesto_dualsense4unix.app.actions.mode_transition import (
    MODE_DESKTOP,
    MODE_GAMEPAD,
    mode_of_state,
)
from hefesto_dualsense4unix.integrations.steam_launch_options import juntar_rotulos
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)


_MODE_ITEMS = [
    ("desktop", "Navegação"),
    ("gamepad", "Ligado"),
    ("native", "Desligado"),
]

_FLAVOR_ITEMS = [
    ("xbox", "Xbox"),
    ("dualsense", "DualSense (botões PlayStation)"),
    ("nintendo", "Nintendo Pro (botões da Nintendo)"),
]


TEXTO_EM_PAUSA: Final[str] = (
    "O Hefesto está em pausa: nada disto está acontecendo agora — sem luzes, "
    "sem vibração e sem os seus ajustes. O controle segue funcionando nos "
    "jogos como um controle comum. Para voltar, use o atalho do controle "
    "(PS + Options) ou o botão “Retomar”, na aba Sistema."
)


def texto_da_pausa(state: dict[str, Any] | None) -> str | None:
    if not isinstance(state, dict):
        return None
    return TEXTO_EM_PAUSA if state.get("paused") is True else None


def autoswitch_lock_text(state: dict[str, Any] | None) -> str:
    if not state or not state.get("freestyle_ligado"):
        return ""
    from hefesto_dualsense4unix.app.actions.profiles_actions import (
        perfil_que_esta_valendo,
    )

    ativo = perfil_que_esta_valendo(state).nome
    alvo = f" — vale o perfil “{ativo}”" if ativo else ""
    return f"Modo Freestyle ligado: o perfil não troca sozinho, nem no jogo{alvo}."


TEXTO_DETECTOR_CEGO: Final[str] = (
    "O Hefesto não está conseguindo ver qual programa está na frente, então o "
    "perfil não vai trocar sozinho de qualquer jeito — isto não é escolha sua. "
    "A aba Sistema diz por quê."
)


def texto_do_cadeado_cego(state: dict[str, Any] | None) -> str:
    if not isinstance(state, dict) or "window_detect_seeing" not in state:
        return ""
    return "" if state.get("window_detect_seeing") else TEXTO_DETECTOR_CEGO


def _flavor_label(flavor_id: object) -> str:
    return dict(_FLAVOR_ITEMS).get(str(flavor_id), str(flavor_id))


VPAD_DEGRADED_TEXT = (
    "O gamepad virtual subiu no modo simples: a vibração e a separação do "
    "controle físico não estão garantidas. Reinicie o Hefesto na aba Sistema."
)

VPAD_COOP_DEGRADED_TEXT = (
    "O gamepad virtual de um dos jogadores do co-op subiu no modo simples: "
    "aquele jogador pode ficar sem vibração — e sem controle, se o jogo foi "
    "aberto com a desduplicação ligada. Reinicie o Hefesto na aba Sistema."
)

_COOP_DEGRADED_UM = (
    "O gamepad virtual do Jogador {quem} subiu no modo simples: esse jogador "
    "pode ficar sem vibração — e sem controle, se o jogo foi aberto com a "
    "desduplicação ligada. Reinicie o Hefesto na aba Sistema."
)
_COOP_DEGRADED_VARIOS = (
    "Os gamepads virtuais dos Jogadores {quem} subiram no modo simples: esses "
    "jogadores podem ficar sem vibração — e sem controle, se o jogo foi aberto "
    "com a desduplicação ligada. Reinicie o Hefesto na aba Sistema."
)

_JOGADOR_DEGRADADO_RE = re.compile(r"\bjogador_(\d+)_uinput\b")


def jogadores_degradados(motivo: object) -> list[int]:
    if not isinstance(motivo, str):
        return []
    vistos: set[int] = set()
    for achado in _JOGADOR_DEGRADADO_RE.finditer(motivo):
        vistos.add(int(achado.group(1)))
    return sorted(vistos)


def texto_coop_degradado(jogadores: Sequence[int]) -> str:
    numeros = [n for n in jogadores if isinstance(n, int) and not isinstance(n, bool)]
    if not numeros:
        return VPAD_COOP_DEGRADED_TEXT
    quem = juntar_rotulos([str(n) for n in numeros])
    molde = _COOP_DEGRADED_UM if len(numeros) == 1 else _COOP_DEGRADED_VARIOS
    return molde.format(quem=quem)


NATIVE_BT_FRAGIL_TEXT = (
    "Modo Nativo com o controle em Bluetooth: alguns jogos não enxergam o "
    "DualSense por BT (limite do SDL). Se o jogo não vir o controle, use o "
    "cabo USB ou volte para a emulação de gamepad."
)

_NATIVE_BT_FRAGIL_UM = (
    "Modo Nativo com o Controle {quem} em Bluetooth: alguns jogos não o "
    "enxergam (limite do SDL). Se o jogo não vir esse controle, ligue-o no "
    "cabo USB ou volte para a emulação de gamepad."
)
_NATIVE_BT_FRAGIL_VARIOS = (
    "Modo Nativo com os Controles {quem} em Bluetooth: alguns jogos não os "
    "enxergam (limite do SDL). Se o jogo não vir esses controles, ligue-os no "
    "cabo USB ou volte para a emulação de gamepad."
)


def controles_bt_frageis(state: dict[str, Any] | None) -> list[int]:
    if not isinstance(state, dict):
        return []
    numeros = state.get("native_bt_fragil_controles")
    if not isinstance(numeros, list):
        return []
    return sorted(n for n in numeros if isinstance(n, int) and not isinstance(n, bool))


def texto_native_bt_fragil(numeros: Sequence[int]) -> str:
    validos = [n for n in numeros if isinstance(n, int) and not isinstance(n, bool)]
    if not validos:
        return NATIVE_BT_FRAGIL_TEXT
    quem = juntar_rotulos([str(n) for n in validos])
    molde = _NATIVE_BT_FRAGIL_UM if len(validos) == 1 else _NATIVE_BT_FRAGIL_VARIOS
    return molde.format(quem=quem)


WRAPPER_MISSING_TEXT = (
    "O jogo está rodando sem o atalho de inicialização — controles podem "
    "duplicar. Reponho o atalho no próximo Aplicar ou Salvar perfil, com a "
    "Steam fechada."
)


def wrapper_banner_text(state: dict[str, Any] | None) -> str | None:
    if not isinstance(state, dict):
        return None
    gamepad = state.get("gamepad_emulation")
    if not isinstance(gamepad, dict):
        return None
    if gamepad.get("wrapper_used") is False:
        return WRAPPER_MISSING_TEXT
    return None


def appid_do_jogo_em_foco(state: dict[str, Any] | None) -> str:
    if not isinstance(state, dict):
        return ""
    from hefesto_dualsense4unix.app.actions import launch_wrapper_dialog as _lwd

    classe = state.get("window_detect_current_class") or state.get(
        "window_detect_last_class"
    )
    return _lwd.extract_steam_appid(classe) or ""


def o_usuario_ja_respondeu_sobre(appid: str) -> bool:
    if not appid:
        return False
    from hefesto_dualsense4unix.app.actions import launch_wrapper_dialog as _lwd
    from hefesto_dualsense4unix.integrations import steam_launch_options as _slo

    alvo = str(appid)
    with contextlib.suppress(Exception):
        if alvo in {str(a) for a in _lwd.load_dismissed_appids()}:
            return True
    with contextlib.suppress(Exception):
        if alvo in {str(a) for a in _slo.ler_jogos_sem_wrapper()}:
            return True
    return False


def aviso_do_wrapper(state: dict[str, Any] | None) -> str | None:
    texto = wrapper_banner_text(state)
    if texto is None:
        return None
    if o_usuario_ja_respondeu_sobre(appid_do_jogo_em_foco(state)):
        return None
    return texto


def texto_do_radio_fragil(state: dict[str, Any] | None) -> str | None:
    if not isinstance(state, dict):
        return None
    frageis = controles_bt_frageis(state)
    if frageis or state.get("native_bt_fragil") is True:
        return texto_native_bt_fragil(frageis)
    return None


def vpad_degradation_text(state: dict[str, Any] | None) -> str | None:
    if not isinstance(state, dict):
        return None
    do_radio = texto_do_radio_fragil(state)
    if do_radio is not None:
        return do_radio
    if mode_of_state(state) != MODE_GAMEPAD:
        return None
    gamepad = state.get("gamepad_emulation")
    if not isinstance(gamepad, dict):
        return None
    if gamepad.get("flavor") != "dualsense":
        return None
    if gamepad.get("degraded") is True:
        return VPAD_DEGRADED_TEXT
    motivo = gamepad.get("dedup_motivo")
    if (
        gamepad.get("dedup_ok") is False
        and isinstance(motivo, str)
        and "jogador" in motivo
    ):
        return texto_coop_degradado(jogadores_degradados(motivo))
    return None


RECONCILIAR_JOGO_ABERTO_TEXT = (
    "Com o jogo aberto os jogadores voltam, mas a numeração não muda — "
    "evita repintar o controle em uso no meio da partida."
)


def jogo_com_autoridade(state: dict[str, Any] | None) -> bool:
    if not isinstance(state, dict):
        return False
    game_signal = state.get("game_signal")
    if not isinstance(game_signal, dict):
        return False
    return bool(game_signal.get("authority") == "game")


def _reconciliar_gate_text(state: dict[str, Any] | None) -> str | None:
    if not isinstance(state, dict):
        return None
    return RECONCILIAR_JOGO_ABERTO_TEXT if jogo_com_autoridade(state) else None


_NO_DESKTOP: Final[str] = "no «Point and click» e na «Navegação» o controle"

TEXTO_DESKTOP_SEM_MOUSE: Final[str] = (
    f"Mouse emulado desligado: {_NO_DESKTOP} não move o cursor. "
    "Escolha o modo de novo na aba Jogar."
)

TEXTO_DESKTOP_SEM_TECLADO: Final[str] = (
    f"Teclado emulado desligado: {_NO_DESKTOP} não digita. "
    "Mude a «Função do teclado» na aba Navegação."
)

TEXTO_DESKTOP_SEM_MOUSE_NEM_TECLADO: Final[str] = (
    f"Mouse e teclado emulados desligados: {_NO_DESKTOP} não move o cursor nem digita. "
    "Escolha o modo de novo na aba Jogar e mude a «Função do teclado» na aba Navegação."
)


def texto_do_desktop_sem_emulacao(
    state: dict[str, Any] | None,
    *,
    modo_exibido: object = None,
    modo_mudou_agora: bool = False,
) -> str | None:
    if not isinstance(state, dict):
        return None
    if modo_mudou_agora:
        return None
    if mode_of_state(state) != MODE_DESKTOP:
        return None
    if modo_exibido is not None and modo_exibido != MODE_DESKTOP:
        return None
    mouse = state.get("mouse_emulation")
    teclado = state.get("keyboard_emulation")
    mouse_off = isinstance(mouse, dict) and mouse.get("enabled") is False
    teclado_off = isinstance(teclado, dict) and teclado.get("enabled") is False
    if mouse_off and teclado_off:
        return TEXTO_DESKTOP_SEM_MOUSE_NEM_TECLADO
    if mouse_off:
        return TEXTO_DESKTOP_SEM_MOUSE
    if teclado_off:
        return TEXTO_DESKTOP_SEM_TECLADO
    return None


_COR_AVISO = "#ffb86c"

DIVERGENCIA_PREFIXO = "Sua escolha: "


def _escapar(texto: object) -> str:
    return (
        str(texto)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def mascara_viva(state: dict[str, Any] | None) -> str | None:
    if not isinstance(state, dict):
        return None
    gamepad = state.get("gamepad_emulation")
    if not isinstance(gamepad, dict):
        return None
    for chave in ("flavor_vivo", "live_flavor", "flavor_ativo"):
        valor = gamepad.get(chave)
        if isinstance(valor, str) and valor:
            return valor
    if gamepad.get("backend") == "uhid":
        return "dualsense"
    return None


def mascara_do_aparelho(state: dict[str, Any] | None) -> str | None:
    viva = mascara_viva(state)
    if viva:
        return viva
    if not isinstance(state, dict):
        return None
    gamepad = state.get("gamepad_emulation")
    if not isinstance(gamepad, dict):
        return None
    valor = gamepad.get("flavor")
    return valor if isinstance(valor, str) and valor else None


FONTE_GESTO_DO_USUARIO: Final[str] = "gesto"
FONTE_PERFIL: Final[str] = "perfil"

DIVERGENCIA_DO_PERFIL_PREFIXO: Final[str] = "O perfil ativo: "


def mascara_divergente_do_daemon(
    state: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if not isinstance(state, dict):
        return None
    gamepad = state.get("gamepad_emulation")
    if not isinstance(gamepad, dict):
        return None
    alarme = gamepad.get("mascara_divergente")
    return alarme if isinstance(alarme, dict) and alarme else None


def texto_da_divergencia(
    escolhida: object,
    no_aparelho: object,
    *,
    jogo_aberto: bool,
    fonte: object = FONTE_GESTO_DO_USUARIO,
    perfil: object = None,
) -> str | None:
    if not isinstance(escolhida, str) or not escolhida:
        return None
    if not isinstance(no_aparelho, str) or not no_aparelho:
        return None
    if escolhida == no_aparelho:
        return None
    quero = _escapar(_flavor_label(escolhida))
    tenho = _escapar(_flavor_label(no_aparelho))
    if fonte == FONTE_PERFIL:
        nome = _escapar(perfil) if isinstance(perfil, str) and perfil else None
        quem = f"o perfil “{nome}” pede" if nome else "o perfil ativo pede"
        prefixo = DIVERGENCIA_DO_PERFIL_PREFIXO
    else:
        quem = "você escolheu"
        prefixo = DIVERGENCIA_PREFIXO
    if jogo_aberto:
        return (
            prefixo
            + f'<span foreground="{_COR_AVISO}">ainda não chegou ao '
            f"aparelho</span> — {quem} {quero}; o jogo aberto ainda vê "
            f"{tenho}. Trocar agora arrancaria o controle do jogo no meio da "
            "partida, então a escolha vale quando o jogo fechar e abrir "
            "de novo."
        )
    return (
        prefixo
        + f'<span foreground="{_COR_AVISO}">não chegou ao aparelho</span> — '
        f"{quem} {quero}; o Hefesto está com {tenho}. Escolha de novo."
    )


_PALAVRA_DO_TRANSPORTE: Final[dict[str, str]] = {
    "usb": "USB",
    "cabo": "USB",
    "bt": "BT",
    "bluetooth": "BT",
    "radio": "BT",
    "rádio": "BT",
}

PALAVRA_DE_TRANSPORTE_DESCONHECIDO: Final[str] = "não sei por onde"


def palavra_do_transporte(transporte: object) -> str:
    if transporte is None or transporte == "":
        return PALAVRA_DE_TRANSPORTE_DESCONHECIDO
    bruto = str(transporte).strip()
    return _PALAVRA_DO_TRANSPORTE.get(bruto.lower(), bruto)


AVISO_DE_GRAB_LINHA: Final[str] = "O jogo pode receber cada botão duas vezes"

AVISO_DE_GRAB_PORQUE: Final[str] = (
    "Outro programa pegou este controle antes e não solta, então o Hefesto não "
    "conseguiu ficar com ele só para si. Enquanto isso durar, o jogo pode "
    "enxergar o controle físico E o do Hefesto ao mesmo tempo. O Hefesto tenta "
    "de novo sozinho a cada 2 segundos; se o aviso não sair, feche os outros "
    "programas que usam controle e ligue o Hefesto de novo."
)


def aviso_de_grab(
    grab_state: object, *, is_primary: bool, gamepad_on: bool
) -> tuple[str, str] | None:
    if not is_primary or not gamepad_on:
        return None
    if grab_state != "failed":
        return None
    return AVISO_DE_GRAB_LINHA, AVISO_DE_GRAB_PORQUE


def _format_external_title(entry: dict[str, Any]) -> str:
    from hefesto_dualsense4unix.app.actions.external_controllers import (
        brand_of,
        slot_label,
        slot_of,
    )

    return f"Controle {slot_label(slot_of(entry, 0, 0))} — {brand_of(entry)}"


def _format_external_subtitle(entry: dict[str, Any]) -> str:
    bus = entry.get("bus")
    return "  ·  ".join([palavra_do_transporte(bus), "o Hefesto só vê"])


def externos_na_mesa(
    state: dict[str, Any] | None, cache: Sequence[dict[str, Any]] = ()
) -> list[dict[str, Any]]:
    from hefesto_dualsense4unix.app.actions.external_controllers import slot_of

    lista = cache or ()
    if isinstance(state, dict) and isinstance(state.get("external"), list):
        lista = state["external"]
    return [e for e in lista if isinstance(e, dict) and slot_of(e, 0, 0) is not None]


def reconciliar_pendente(janela: Any) -> dict[str, str]:
    pendente = dict(getattr(janela, "_escolha_pendente", None) or {})
    if "modo" in pendente and pendente["modo"] == getattr(
        janela, "_modo_vigente_do_daemon", None
    ):
        pendente.pop("modo")
    if "caminho" in pendente and pendente["caminho"] == getattr(
        janela, "_caminho_vigente_do_daemon", None
    ):
        pendente.pop("caminho")
    if "mascara" in pendente and pendente["mascara"] == getattr(
        janela, "_mascara_vigente_do_daemon", None
    ):
        pendente.pop("mascara")
    janela._escolha_pendente = pendente or None
    return pendente


__all__ = [
    "DIVERGENCIA_DO_PERFIL_PREFIXO",
    "DIVERGENCIA_PREFIXO",
    "FONTE_GESTO_DO_USUARIO",
    "FONTE_PERFIL",
    "PALAVRA_DE_TRANSPORTE_DESCONHECIDO",
    "RECONCILIAR_JOGO_ABERTO_TEXT",
    "TEXTO_DESKTOP_SEM_MOUSE",
    "TEXTO_DESKTOP_SEM_MOUSE_NEM_TECLADO",
    "TEXTO_DESKTOP_SEM_TECLADO",
    "TEXTO_DETECTOR_CEGO",
    "TEXTO_EM_PAUSA",
    "VPAD_DEGRADED_TEXT",
    "WRAPPER_MISSING_TEXT",
    "appid_do_jogo_em_foco",
    "aviso_do_wrapper",
    "controles_bt_frageis",
    "externos_na_mesa",
    "jogadores_degradados",
    "jogo_com_autoridade",
    "mascara_divergente_do_daemon",
    "mascara_do_aparelho",
    "mascara_viva",
    "o_usuario_ja_respondeu_sobre",
    "palavra_do_transporte",
    "texto_coop_degradado",
    "texto_da_divergencia",
    "texto_da_pausa",
    "texto_do_cadeado_cego",
    "texto_do_desktop_sem_emulacao",
    "texto_do_radio_fragil",
    "texto_native_bt_fragil",
    "vpad_degradation_text",
    "wrapper_banner_text",
]


