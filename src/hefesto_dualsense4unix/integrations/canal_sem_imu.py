from __future__ import annotations

import csv
import pathlib

from hefesto_dualsense4unix.integrations.ponte_escada import ESCADA
from hefesto_dualsense4unix.integrations.virtual_pad import (
    CAMINHO_XBOX,
    caminho_resolvido,
)
from hefesto_dualsense4unix.utils.repo_files import encontrar_arquivo_do_repo

EVENTO = "canal_sem_imu"

MASCARA_QUE_PROMETE = ESCADA[0].ponte.mascara

PONTE_DAS_DEZ = ESCADA[0].ponte.chave

CAMINHO_DO_MAPA = "docs/data/mapa-controles.csv"
MAPA = (
    encontrar_arquivo_do_repo(CAMINHO_DO_MAPA)
    or pathlib.Path(__file__).resolve().parents[3] / CAMINHO_DO_MAPA
)

DEZ_LINHAS_CONGELADAS: tuple[str, ...] = (
    "audio.jack.deteccao",
    "energia.bateria.jogo",
    "luz.replica_output_jogo",
    "movimento.acelerometro.jogo",
    "movimento.giroscopio.jogo",
    "movimento.giroscopio.taxa",
    "toque.touchpad",
    "toque.touchpad.clique",
    "vibracao.rumble.ff",
    "vibracao.rumble.passthrough",
)


def linhas_do_mapa() -> tuple[str, ...]:
    try:
        with MAPA.open(encoding="utf-8", newline="") as arq:
            return tuple(
                sorted(
                    (linha.get("chave") or "").strip()
                    for linha in csv.DictReader(arq)
                    if (linha.get("controle") or "").strip() == "dualsense"
                    and (linha.get("ponte_alcanca") or "").strip() == PONTE_DAS_DEZ
                )
            )
    except (OSError, csv.Error, UnicodeDecodeError):
        return ()


def chaves_fora_do_ar() -> tuple[str, ...]:
    return _DO_DISCO or DEZ_LINHAS_CONGELADAS


_DO_DISCO: tuple[str, ...] = linhas_do_mapa()


def canal_sem_imu(*, mascara: object, caminho: object, backend: object) -> bool:
    if str(mascara or "") != MASCARA_QUE_PROMETE:
        return False
    if str(backend or "") != "uinput":
        return False
    return caminho_resolvido(caminho, mascara) == CAMINHO_XBOX


def canal_sem_imu_do_vpad(vpad: object) -> bool:
    from hefesto_dualsense4unix.integrations.virtual_pad import caminho_do_vpad

    if vpad is None:
        return False
    try:
        return canal_sem_imu(
            mascara=getattr(vpad, "flavor", None),
            caminho=caminho_do_vpad(vpad),
            backend=getattr(vpad, "backend", None),
        )
    except Exception:
        return False


__all__ = [
    "DEZ_LINHAS_CONGELADAS",
    "EVENTO",
    "MAPA",
    "MASCARA_QUE_PROMETE",
    "PONTE_DAS_DEZ",
    "canal_sem_imu",
    "canal_sem_imu_do_vpad",
    "chaves_fora_do_ar",
    "linhas_do_mapa",
]
