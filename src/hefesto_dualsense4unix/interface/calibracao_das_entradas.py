from __future__ import annotations

from dataclasses import dataclass

from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.rotulo_da_entrada import (
    PALAVRA_DA_ENTRADA as PALAVRA_DA_ENTRADA,
)

logger = get_logger(__name__)


FACE_FRENTE = "Frente do gabinete"
FACE_ATRAS = "Atrás do gabinete"
FACE_HUB = "Num hub ou extensão"
FACE_MESA = "Na escrivaninha"

FACES = (FACE_FRENTE, FACE_ATRAS, FACE_HUB, FACE_MESA)

FACE_QUE_E_PERTO = FACE_FRENTE

FACE_QUE_E_ALTO = FACE_HUB

TITULO_DA_JANELA = "Mapear entrada a entrada"
PERGUNTA_SENTADA = "Onde fica esta entrada?"
SEM_SAIR_DA_CADEIRA = "sem sair da cadeira"

ROTULO_JA_CHEGA = "Já chega por hoje"
ROTULO_NAO_SEI = "Não sei onde fica"

ROTULO_NAO_ALCANCO = "Não alcanço"

FIM_DA_FASE_SENTADA = "Acabou a parte sem levantar."

CONVITE_EM_PE = (
    "Falta o que está vazio, e essa parte eu não consigo adivinhar. O sistema "
    "me lista mais entradas do que existem no seu gabinete — as que sobram são "
    "conectores internos que ninguém alcança. Se você me mostrar quais existem "
    "de verdade, eu paro de contar as que não existem."
)
ROTULO_VOU_MOSTRAR = "Vou mostrar agora"
ROTULO_DEIXAR_PARA_DEPOIS = "Deixar para quando eu precisar"

CONVITE_DO_ENCAIXE = (
    "Pegue o DualSense e o cabo e encaixe numa entrada vazia. Qualquer "
    "aparelho que o computador reconheça serve — o DualSense é o melhor porque "
    "ele avisa na sua mão. Eu aviso quando achar."
)

PROCURANDO = "Procurando"


SEGUNDOS_ATE_O_NO = 3.4
SEGUNDOS_ATE_A_VIBRACAO = (10.3, 15.6)

def _virgula(numero: float) -> str:
    return f"{numero:.1f}".replace(".", ",")


OS_DOIS_RELOGIOS = (
    f"A entrada aparece para mim em ~{_virgula(SEGUNDOS_ATE_O_NO)} s. O "
    f"controle só consegue vibrar por volta de "
    f"{_virgula(SEGUNDOS_ATE_A_VIBRACAO[0])} a "
    f"{_virgula(SEGUNDOS_ATE_A_VIBRACAO[1])} s — e essa demora é uma correção "
    "que o próprio Hefesto instala para ele não falhar. Não é você, e não é o "
    "seu cabo."
)


@dataclass(frozen=True)
class Pergunta:
    caminho: str
    rotulo: str
    pendentes: tuple[str, ...]
    e_hub: bool = False


__all__ = [
    "FACES",
    "FACE_ATRAS",
    "FACE_FRENTE",
    "FACE_HUB",
    "FACE_MESA",
    "Pergunta",
]

