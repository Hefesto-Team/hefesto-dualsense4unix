from __future__ import annotations

from typing import Any, Final, NamedTuple

from hefesto_dualsense4unix.core.ativacao_de_botao import LIMIAR_DO_GATILHO
from hefesto_dualsense4unix.interface.sensores import (
    posicao_normalizada,
)

RGB = tuple[int, int, int]


GRID_BOTOES: Final[list[list[str]]] = [
    ["cross",   "circle",    "square",    "triangle"],
    ["dpad_up", "dpad_down", "dpad_left", "dpad_right"],
    ["l1",      "r1",        "l2",        "r2"],
    ["share",   "options",   "ps",        "touchpad"],
]

ALL_BUTTONS: Final[list[str]] = [b for linha in GRID_BOTOES for b in linha]

TEXTO_BOTAO_MIC_ATIVAR: Final[str] = "Ativar"
TEXTO_BOTAO_MIC_SILENCIAR: Final[str] = "Silenciar"
TEXTO_BOTAO_MIC_DEVOLVER: Final[str] = "Liberar"
TEXTO_BOTAO_MIC_SEM_LEITURA: Final[str] = "Silenciar"

DICA_MIC_SEM_LEITURA: Final[str] = "Sem leitura do microfone"


TEXTO_MIC_ALVO_NAO_HONRADO: Final[str] = (
    "O volume foi para o microfone de OUTRO controle: o Hefesto não conseguiu "
    "mirar este, e o pedido caiu no controle PRIMÁRIO. O perfil deste controle "
    "não mudou."
)


CANAL_SONS_DO_JOGO: Final[str] = "jogo"
CANAL_TODO_O_PC: Final[str] = "tudo"

CANAL_NADA_NO_CONTROLE: Final[str] = "nada"


ROTA_DO_CANAL: Final[dict[str, int]] = {
    CANAL_SONS_DO_JOGO: 2,
    CANAL_TODO_O_PC: 3,
    CANAL_NADA_NO_CONTROLE: 0,
}

DICA_AUDIO_SEM_ENDERECO: Final[str] = (
    "Este controle não publicou endereço, e sem ele todo comando de som iria "
    "para o controle PRIMÁRIO — outro controle, com o título deste na frente. "
    "O som volta sozinho quando o endereço aparecer."
)

TEXTO_SELO_SAIDA_MUDA: Final[str] = "Saída muda"


_XY_MARKUP: Final[str] = "X:{x:>3}\nY:{y:>3}"


def _markup_xy(x: int, y: int) -> str:
    return _XY_MARKUP.format(x=x, y=y)


def _rgb3(valor: Any) -> RGB | None:
    if isinstance(valor, (list, tuple)) and len(valor) == 3:
        try:
            r, g, b = (max(0, min(255, int(c))) for c in valor)
        except (TypeError, ValueError):
            return None
        return (r, g, b)
    return None


def _int_ou_none(valor: Any) -> int | None:
    if isinstance(valor, int) and not isinstance(valor, bool):
        return valor
    return None


DICA_TITULO_SEM_VPAD: Final[str] = (
    "Este controle ainda não alimenta gamepad virtual nenhum."
)


def dica_do_titulo(entry: dict[str, Any], state_global: dict[str, Any]) -> str | None:
    uniq = uniq_do_entry(entry)
    if uniq is None:
        return None
    coop = state_global.get("coop")
    mesa = coop.get("mesa") if isinstance(coop, dict) else None
    if not isinstance(mesa, list):
        return None
    for item in mesa:
        if not isinstance(item, dict) or item.get("uniq") != uniq:
            continue
        backend = item.get("vpad_backend")
        if not isinstance(backend, str) or not backend:
            return DICA_TITULO_SEM_VPAD
        numero = _int_ou_none(item.get("player"))
        alvo = f"do Jogador {numero}" if numero else "deste jogador"
        vpad_uniq = item.get("vpad_uniq")
        detalhe = (
            f"{backend} · {vpad_uniq}"
            if isinstance(vpad_uniq, str) and vpad_uniq
            else backend
        )
        frase = f"Alimenta o gamepad virtual {alvo} ({detalhe})."
        nome = item.get("vpad_nome")
        if item.get("nome_divergente") and isinstance(nome, str) and nome:
            frase += f" No sistema ele se chama “{nome}”."
        return frase
    return None


ROTULO_LIGHTBAR_SEGURADA = "A Steam tem este controle aberto"


def rotulo_lightbar(
    entry: dict[str, Any], state_global: dict[str, Any]
) -> tuple[str | None, RGB | None]:
    rgb = _rgb3(entry.get("lightbar_rgb"))
    if bool(entry.get("lightbar_disputada")):
        return (ROTULO_LIGHTBAR_SEGURADA, rgb)
    fonte = str(entry.get("lightbar_source") or "desconhecida")
    if fonte == "desconhecida" or rgb is None:
        return ("Lightbar: cor desconhecida", None)
    if not bool(entry.get("lightbar_on")) or rgb == (0, 0, 0):
        return ("Lightbar: apagada", None)
    return (None, rgb)


ATIVIDADE_FRESCA_S: Final[float] = 3.0


def _item_do_vpad(
    entry: dict[str, Any], state_global: dict[str, Any]
) -> dict[str, Any] | None:
    uniq = uniq_do_entry(entry)
    rumble_ff = state_global.get("rumble_ff")
    per_vpad = rumble_ff.get("per_vpad") if isinstance(rumble_ff, dict) else None
    if uniq is None or not isinstance(per_vpad, list):
        return None
    for item in per_vpad:
        if isinstance(item, dict) and item.get("uniq") == uniq:
            return item
    return None


def motores_no_fisico(item: Any) -> tuple[int, int] | None:
    if not isinstance(item, dict):
        return None
    idade = item.get("rumble_no_fisico_ha_s")
    if isinstance(idade, bool) or not isinstance(idade, (int, float)):
        return None
    if idade > ATIVIDADE_FRESCA_S:
        return None
    par = item.get("rumble_no_fisico")
    if not isinstance(par, (list, tuple)) or len(par) != 2:
        return None
    if not all(isinstance(v, int) and not isinstance(v, bool) for v in par):
        return None
    if par[0] == 0 and par[1] == 0:
        return None
    return (int(par[0]), int(par[1]))


def gyro_do_inputs(inputs: Any) -> tuple[float, float, float] | None:
    if not isinstance(inputs, dict):
        return None
    bloco = inputs.get("gyro")
    if not isinstance(bloco, dict):
        return None
    try:
        return (
            float(bloco["x"]),
            float(bloco["y"]),
            float(bloco["z"]),
        )
    except (KeyError, TypeError, ValueError):
        return None


def accel_do_inputs(inputs: Any) -> tuple[float, float, float] | None:
    if not isinstance(inputs, dict):
        return None
    bloco = inputs.get("accel")
    if not isinstance(bloco, dict):
        return None
    try:
        return (
            float(bloco["x"]),
            float(bloco["y"]),
            float(bloco["z"]),
        )
    except (KeyError, TypeError, ValueError):
        return None


def touchpad_do_inputs(inputs: Any) -> tuple[bool, float, float] | None:
    if not isinstance(inputs, dict):
        return None
    bloco = inputs.get("touchpad")
    if not isinstance(bloco, dict):
        return None
    try:
        fx, fy = posicao_normalizada(
            int(bloco["x"]),
            int(bloco["y"]),
            int(bloco.get("width", 1920)),
            int(bloco.get("height", 1080)),
        )
    except (KeyError, TypeError, ValueError):
        return None
    return (bool(bloco.get("touching")), fx, fy)


def dedos_do_inputs(inputs: Any) -> tuple[tuple[float, float], ...] | None:
    if not isinstance(inputs, dict):
        return None
    bloco = inputs.get("touchpad")
    if not isinstance(bloco, dict):
        return None
    largura = int(bloco.get("width", 1920) or 1920)
    altura = int(bloco.get("height", 1080) or 1080)
    pontos = bloco.get("pontos")
    if isinstance(pontos, list):
        saida: list[tuple[float, float]] = []
        for ponto in pontos:
            if not isinstance(ponto, dict):
                continue
            try:
                saida.append(
                    posicao_normalizada(
                        int(ponto["x"]), int(ponto["y"]), largura, altura
                    )
                )
            except (KeyError, TypeError, ValueError):
                continue
        return tuple(saida)
    lido = touchpad_do_inputs(inputs)
    if lido is None:
        return None
    return ((lido[1], lido[2]),) if lido[0] else ()


def speaker_do_entry(entry: Any) -> tuple[int, bool | None] | None:
    bloco: Any = None
    if isinstance(entry, dict):
        bloco = entry.get("speaker")
        if not isinstance(bloco, dict):
            inputs = entry.get("inputs")
            bloco = inputs.get("speaker") if isinstance(inputs, dict) else None
    if not isinstance(bloco, dict):
        return None
    volume = bloco.get("volume")
    if isinstance(volume, bool) or not isinstance(volume, (int, float)):
        return None
    muted = bloco.get("muted")
    return (
        max(0, min(255, round(volume))),
        muted if isinstance(muted, bool) else None,
    )


class AcaoMic(NamedTuple):
    rotulo: str
    valor: bool | None
    sensivel: bool
    dica: str


def acao_mic(entry: Any) -> AcaoMic:
    audio = entry.get("audio") if isinstance(entry, dict) else None
    if not isinstance(audio, dict):
        return AcaoMic(TEXTO_BOTAO_MIC_SEM_LEITURA, None, False, DICA_MIC_SEM_LEITURA)
    mudo = audio.get("mic_mudo")
    if not isinstance(mudo, bool):
        return AcaoMic(TEXTO_BOTAO_MIC_SEM_LEITURA, None, False, DICA_MIC_SEM_LEITURA)
    if mudo:
        return AcaoMic(TEXTO_BOTAO_MIC_ATIVAR, False, True, "")
    if isinstance(audio.get("mic_mudo_desejado"), bool):
        return AcaoMic(TEXTO_BOTAO_MIC_DEVOLVER, None, True, "")
    return AcaoMic(TEXTO_BOTAO_MIC_SILENCIAR, True, True, "")


def saida_muda_do_entry(entry: Any, mic: Any = None) -> bool | None:
    inputs = entry.get("inputs") if isinstance(entry, dict) else None
    for dono in (entry, inputs):
        if not isinstance(dono, dict):
            continue
        for bloco_nome in ("speaker", "audio"):
            bloco = dono.get(bloco_nome)
            if isinstance(bloco, dict):
                valor = bloco.get("saida_muda")
                if isinstance(valor, bool):
                    return valor
    valor = getattr(mic, "saida_muda", None)
    return valor if isinstance(valor, bool) else None


def uniq_do_entry(entry: Any) -> str | None:
    uniq = entry.get("uniq") if isinstance(entry, dict) else None
    if isinstance(uniq, str) and uniq.strip():
        return uniq
    return None


def frase_do_alvo_do_mic(honrado: bool | None) -> str:
    return TEXTO_MIC_ALVO_NAO_HONRADO if honrado is False else ""


def cor_do_swatch(entry: Any) -> RGB | None:
    return _rgb3(entry.get("lightbar_rgb") if isinstance(entry, dict) else None)


__all__ = [
    "ALL_BUTTONS",
    "DICA_AUDIO_SEM_ENDERECO",
    "DICA_MIC_SEM_LEITURA",
    "DICA_TITULO_SEM_VPAD",
    "GRID_BOTOES",
    "LIMIAR_DO_GATILHO",
    "ROTULO_LIGHTBAR_SEGURADA",
    "TEXTO_BOTAO_MIC_ATIVAR",
    "TEXTO_BOTAO_MIC_DEVOLVER",
    "TEXTO_BOTAO_MIC_SEM_LEITURA",
    "TEXTO_BOTAO_MIC_SILENCIAR",
    "TEXTO_MIC_ALVO_NAO_HONRADO",
    "TEXTO_SELO_SAIDA_MUDA",
    "AcaoMic",
    "acao_mic",
    "accel_do_inputs",
    "cor_do_swatch",
    "dedos_do_inputs",
    "dica_do_titulo",
    "frase_do_alvo_do_mic",
    "gyro_do_inputs",
    "rotulo_lightbar",
    "saida_muda_do_entry",
    "speaker_do_entry",
    "touchpad_do_inputs",
    "uniq_do_entry",
]
