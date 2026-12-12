from __future__ import annotations

from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.repo_files import como_atualizar_esta_instalacao

logger = get_logger(__name__)


BLOQUEIO_DO_MOUSE_EM_PORTUGUES: dict[str, str] = {
    "desligada": "a emulação de mouse está desligada no Hefesto",
    "sem_device": "o mouse virtual não subiu — {gesto}",
    "modo_jogo": "o modo jogo está suspendendo mouse e teclado",
    "uso_geral_apagado": "o Uso geral está apagado em «Permitir navegação»",
}

RECUSA_SEM_MOTIVO = (
    "O Hefesto recusou o pedido e não disse por quê. O mouse emulado não foi "
    "alterado."
)


def frase_da_recusa_do_mouse(resposta: object) -> str:
    bloqueio = resposta.get("bloqueio") if isinstance(resposta, dict) else None
    if not isinstance(bloqueio, str) or not bloqueio:
        return RECUSA_SEM_MOTIVO
    motivo = BLOQUEIO_DO_MOUSE_EM_PORTUGUES.get(bloqueio)
    if motivo is None:
        return (
            f"O Hefesto recusou o pedido (motivo: {bloqueio}). O mouse emulado "
            "não foi alterado."
        )
    motivo = motivo.replace("{gesto}", como_atualizar_esta_instalacao())
    return f"O Hefesto recusou: {motivo}. O mouse emulado não foi alterado."


__all__ = [
    "BLOQUEIO_DO_MOUSE_EM_PORTUGUES",
    "RECUSA_SEM_MOTIVO",
    "frase_da_recusa_do_mouse",
]

