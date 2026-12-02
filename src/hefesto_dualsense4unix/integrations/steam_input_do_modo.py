"""A metade Steam Input de cada modo da barra: o jogo da vez entra ou sai da lista, e o vdf segue.

O chip da aba Jogar e o PS + R3 passam por aqui. O modo Steam Input põe o jogo da vez na lista do
Steam Input e todo outro modo o tira. A vontade é uma linha no arquivo nosso
(:func:`a_vontade`); a ponte reescreve o `localconfig.vdf` pelo dono (`steam_input_ponte`), que
adia com a Steam aberta, e o guarda do vdf completa quando a Steam fechar (:func:`a_ponte`).
"""
from __future__ import annotations

from typing import Any

NOTA_DA_ESCOLHA = "escolhido na aba Jogar: usar os controles da própria Steam"

FALHAS_DA_VONTADE: frozenset[str] = frozenset({"appid_invalido", "erro"})

NADA_MUDOU = "nao_estava"


def a_vontade(alvo: str, ligar: bool) -> str:
    """Põe (``ligar``) ou tira o appid ``alvo`` da lista do Steam Input; devolve o status."""
    from hefesto_dualsense4unix.integrations import steam_launch_options as slo

    if ligar:
        return str(slo.add_appid_to_steam_input_allowlist(alvo, nota=NOTA_DA_ESCOLHA))
    return str(slo.remove_appid_from_steam_input_allowlist(alvo))


def os_que_ficam(alvo: str) -> list[str]:
    """Os appids que o desligar preserva: todo jogo configurado por jogo, menos o ``alvo``."""
    from hefesto_dualsense4unix.integrations import steam_input_ponte as ponte
    from hefesto_dualsense4unix.integrations import steam_launch_options as slo

    todos: set[str] = set()
    for vdf in slo.discover_vdfs(None):
        if slo.is_sandboxed_layout(vdf):
            continue
        pasta = ponte.pasta_das_configs_por_jogo(vdf)
        if pasta is None:
            continue
        configurados = ponte.configuracao_por_jogo(pasta)
        if configurados:
            todos |= configurados
    return sorted(todos - {alvo})


def a_ponte(alvo: str, ligar: bool, fica: list[str] | None = None) -> Any:
    """Faz o vdf concordar com a vontade: liga o ``alvo``, ou desliga quem não está em ``fica``."""
    from hefesto_dualsense4unix.integrations import steam_input_ponte as ponte

    if ligar:
        return ponte.garantir_ponte(allowlist=[alvo])
    return ponte.garantir_fora_da_lista_desligado(
        allowlist=os_que_ficam(alvo) if fica is None else fica)
