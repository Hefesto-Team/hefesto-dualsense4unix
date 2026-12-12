from __future__ import annotations

from typing import Any, Final

from hefesto_dualsense4unix.core.controller import chave_da_conexao_no_ipc
from hefesto_dualsense4unix.integrations import virtual_pad

NATIVO: Final = "nativo"
PELO_HEFESTO: Final = "pelo_hefesto"
NAO_CHEGA: Final = "nao_chega"

FORMAS: Final[dict[str, str]] = {"dualsense": "dualsense", "xbox": "xbox360", "nintendo": "pro"}

FUNCOES: Final[tuple[str, ...]] = (
    "botoes", "analogicos", "gatilho_analogico", "gatilho_adaptativo", "vibracao", "haptica",
    "luz", "luz_de_jogador", "giroscopio", "touchpad", "microfone", "alto_falante",
)

_TABELA: Final[dict[str, dict[str, str]]] = {
    "dualsense": dict.fromkeys(FUNCOES, NATIVO),
    "xbox360": {
        "botoes": NATIVO, "analogicos": NATIVO, "gatilho_analogico": NATIVO,
        "gatilho_adaptativo": PELO_HEFESTO, "vibracao": NATIVO, "haptica": PELO_HEFESTO,
        "luz": PELO_HEFESTO, "luz_de_jogador": PELO_HEFESTO,
        "microfone": PELO_HEFESTO, "alto_falante": PELO_HEFESTO,
    },
    "pro": {
        "botoes": NATIVO, "analogicos": NATIVO, "gatilho_analogico": NAO_CHEGA,
        "gatilho_adaptativo": PELO_HEFESTO, "vibracao": NATIVO, "haptica": PELO_HEFESTO,
        "luz": PELO_HEFESTO, "luz_de_jogador": NAO_CHEGA,
        "microfone": PELO_HEFESTO, "alto_falante": PELO_HEFESTO,
    },
}


def _texto(valor: object) -> str | None:
    return valor if isinstance(valor, str) and valor else None


def _o_giro(forma: str, movimento: object, *, giro_ligado: bool) -> str:
    mira = bool(getattr(movimento, "ligado", False)) and giro_ligado
    if forma == "dualsense":
        if mira:
            return PELO_HEFESTO
        return NATIVO if giro_ligado else NAO_CHEGA
    return PELO_HEFESTO if mira else NAO_CHEGA


def _o_toque(forma: str, movimento: object, *, toque_ligado: bool) -> str:
    if not toque_ligado:
        return NAO_CHEGA
    if forma == "dualsense" and not getattr(movimento, "toca", False):
        return NATIVO
    return PELO_HEFESTO


def _a_porta(vpad: object) -> str | None:
    motivo = getattr(vpad, "porta_motivo", None)
    return motivo if isinstance(motivo, str) and motivo else None


def o_que_o_jogo_ve(
    vpad: object,
    movimento: object = None,
    *,
    transporte: object = None,
    giro_ligado: bool = True,
    toque_ligado: bool = True,
) -> dict[str, Any] | None:
    mascara = _texto(getattr(vpad, "flavor", None))
    canal = _texto(getattr(vpad, "backend", None))
    if mascara not in FORMAS or canal not in ("uhid", "uinput"):
        return None
    degradado = virtual_pad.motivo_da_degradacao(vpad)
    aparelho = virtual_pad.mascara_no_jogo(
        virtual_pad.caminho_do_vpad(vpad), mascara, sem_canal=degradado is not None
    )
    forma = FORMAS.get(aparelho)
    if forma is None:
        return None
    funcoes = dict(_TABELA[forma])
    funcoes["giroscopio"] = _o_giro(
        forma, movimento, giro_ligado=giro_ligado
    )
    funcoes["touchpad"] = _o_toque(forma, movimento, toque_ligado=toque_ligado)
    porta = _a_porta(vpad) if forma == "dualsense" else None
    if porta is not None:
        funcoes["haptica"] = PELO_HEFESTO
    return {
        "forma": forma,
        "canal": canal,
        "conexao": chave_da_conexao_no_ipc(transporte),
        "troca_motivo": _texto(getattr(vpad, "troca_motivo", None)),
        "degradado_motivo": degradado,
        "porta_motivo": porta,
        "funcoes": {nome: funcoes[nome] for nome in FUNCOES},
    }


__all__ = [
    "FORMAS",
    "FUNCOES",
    "NAO_CHEGA",
    "NATIVO",
    "PELO_HEFESTO",
    "o_que_o_jogo_ve",
]
