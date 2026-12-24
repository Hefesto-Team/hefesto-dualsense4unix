from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.utils.nome_do_controle import (
    e_nome_do_usuario,
    nome_dado,
    nome_sem_dono,
    nomes_guardados,
)

from . import em_fundo


def mac(valor: object) -> str:
    return str(norm_mac(str(valor or "")) or "").upper()


def nomes_por_endereco(aparelhos_bz: tuple[Any, ...]) -> dict[str, str]:
    nomes: dict[str, str] = {}
    for a in sorted(aparelhos_bz, key=lambda a: getattr(a, "conectado", None) is not True):
        nome = str(getattr(a, "nome", "") or "").strip()
        endereco = mac(getattr(a, "endereco", ""))
        if endereco and e_nome_do_usuario(nome) and endereco not in nomes:
            nomes[endereco] = nome_dado(nome) if em_fundo.e_controle_do_bluez(a) else nome
    return nomes


def nomes_da_maquina() -> dict[str, str]:
    try:
        return {mac(chave): nome for chave, nome in (nomes_guardados() or {}).items() if mac(chave)}
    except Exception:
        return {}


def nomes_dos_aparelhos(aparelhos_bz: tuple[Any, ...]) -> dict[str, str]:
    return {**nomes_por_endereco(aparelhos_bz), **nomes_da_maquina()}


def nomes_dos_donos() -> dict[str, str]:
    bluez = em_fundo.em_fundo("bluez", em_fundo.ler_o_bluez, 3.0)
    return nomes_dos_aparelhos(bluez[1] if bluez else ())


def o_nome_de(nomes: dict[str, str], uniq: object) -> str:
    return nomes.get(mac(uniq), "")


def como_se_chama(uniq: object, plastico: object = "") -> str:
    return o_nome_de(nomes_dos_donos(), uniq) or nome_sem_dono(plastico)


def mesa_com_o_nome(mesa: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    nomes = nomes_dos_donos()
    return [{**m, "nome": o_nome_de(nomes, m.get("uniq")) or nome_sem_dono(m.get("nome"))}
            for m in mesa]
