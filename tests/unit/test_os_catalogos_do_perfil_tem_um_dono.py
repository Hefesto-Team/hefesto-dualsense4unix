"""Os catálogos do perfil têm um dono, e as telas e o daemon derivam dele (01/12/2026).

O perfil guarda escolhas de um catálogo fechado (alvos, momentos, bases da luz, padrões dos motores,
estilos sem opinião, faixas da ativação e do mouse). Cada tela e cada motor que reescreve a lista à
mão envelhece calado: o validador que não reconhece a chave devolve `None`, e a escolha some do
perfil ao reler. Aqui cada lista que a tela ou o motor usa é comparada com a do dono.
"""
from __future__ import annotations

from typing import get_args

from hefesto_dualsense4unix.profiles import schema


def test_os_alvos_e_os_momentos_da_tela_sao_os_do_schema() -> None:
    from hefesto_dualsense4unix.interface import aba10
    from hefesto_dualsense4unix.interface.pacotes import a10_perfis

    alvos = get_args(schema.AlvoDoPerfil)
    momentos = get_args(schema.EventoDoPerfil)
    assert alvos == a10_perfis.ALVOS_DO_PERFIL
    assert momentos == a10_perfis.EVENTOS_DO_PERFIL
    assert set(a10_perfis.ROTULO_DO_ALVO) == set(alvos)
    assert set(a10_perfis.ROTULO_DO_MOMENTO) == set(momentos)
    assert [a[0] for a in aba10.ALVOS_DO_DESENHO] == list(alvos)
    assert [m[0] for _, grupo in aba10.MOMENTOS_DO_DESENHO for m in grupo] == list(momentos)
