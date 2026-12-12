from __future__ import annotations

import re
from typing import Any

from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

from . import em_fundo, perfil

NOMES_DE_FABRICA = ("DualSense", "Wireless Controller")

ALIAS_QUE_E_ENDERECO = re.compile(r"[0-9A-Fa-f]{2}([-:_][0-9A-Fa-f]{2}){5}")


def mac(valor: object) -> str:
    return str(norm_mac(str(valor or "")) or "").upper()


def nome_dado(nome: str) -> str:
    nome = str(nome or "").strip()
    return nome[:1].upper() + nome[1:]


def e_nome_de_fabrica(nome: str) -> bool:
    return any(nome.startswith(f) for f in NOMES_DE_FABRICA)


def e_nome_do_usuario(nome: str) -> bool:
    return bool(nome) and not e_nome_de_fabrica(nome) and not ALIAS_QUE_E_ENDERECO.fullmatch(nome)


def nomes_por_endereco(aparelhos_bz: tuple[Any, ...]) -> dict[str, str]:
    nomes: dict[str, str] = {}
    for a in sorted(aparelhos_bz, key=lambda a: getattr(a, "conectado", None) is not True):
        nome = str(getattr(a, "nome", "") or "").strip()
        endereco = mac(getattr(a, "endereco", ""))
        if endereco and e_nome_do_usuario(nome) and endereco not in nomes:
            nomes[endereco] = nome_dado(nome) if em_fundo.e_controle_do_bluez(a) else nome
    return nomes


_DA_MAQUINA: tuple[tuple[str, int | None, int | None], dict[str, str]] | None = None


def nomes_da_maquina() -> dict[str, str]:
    global _DA_MAQUINA
    try:
        perfil._com_o_src()
        from hefesto_dualsense4unix.utils import maquina

        caminho = maquina.caminho_da_maquina()
        try:
            estado = caminho.stat()
            marca: tuple[str, int | None, int | None] = (
                str(caminho), estado.st_mtime_ns, estado.st_size)
        except FileNotFoundError:
            marca = (str(caminho), None, None)
        if _DA_MAQUINA is not None and _DA_MAQUINA[0] == marca:
            return dict(_DA_MAQUINA[1])
        nomes = {mac(chave): nome_dado(nome)
                 for chave, nome in maquina.nomes_dos_controles(maquina.carregar_maquina()).items()
                 if mac(chave) and nome_dado(nome)}
        _DA_MAQUINA = (marca, nomes)
        return dict(nomes)
    except Exception:
        return {}


def nomes_dos_aparelhos(aparelhos_bz: tuple[Any, ...]) -> dict[str, str]:
    return {**nomes_por_endereco(aparelhos_bz), **nomes_da_maquina()}


def nomes_dos_donos() -> dict[str, str]:
    bluez = em_fundo.em_fundo("bluez", em_fundo.ler_o_bluez, 3.0)
    return nomes_dos_aparelhos(bluez[1] if bluez else ())


def o_nome_de(nomes: dict[str, str], uniq: object) -> str:
    return nomes.get(mac(uniq), "")
