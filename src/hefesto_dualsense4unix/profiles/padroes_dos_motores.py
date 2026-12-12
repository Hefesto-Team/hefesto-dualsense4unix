from __future__ import annotations

from hefesto_dualsense4unix.profiles import sem_efeito as _sem_efeito

DO_ESTILO = "do_estilo"
CHAVES: tuple[str, ...] = (
    "tranco", "batida", "onda", "coice", "pancada_do_lado", "ressoar", "ricochete")
ESCOLHAS: tuple[str, ...] = (_sem_efeito.VALOR, DO_ESTILO, *CHAVES)
