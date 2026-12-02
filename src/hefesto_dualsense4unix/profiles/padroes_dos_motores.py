"""O catálogo dos padrões dos motores: as chaves que o perfil guarda em ``efeito_imersao``.

O perfil, a aba Vibração, o IPC e o daemon leem a mesma lista daqui. Os passos de cada padrão
moram em ``daemon.subsystems.padroes_de_vibracao``, que confere na importação ter um padrão por
chave e nenhum a mais.
"""
from __future__ import annotations

from hefesto_dualsense4unix.profiles import sem_efeito as _sem_efeito

DO_ESTILO = "do_estilo"
CHAVES: tuple[str, ...] = (
    "tranco", "batida", "onda", "coice", "pancada_do_lado", "ressoar", "ricochete")
ESCOLHAS: tuple[str, ...] = (_sem_efeito.VALOR, DO_ESTILO, *CHAVES)
