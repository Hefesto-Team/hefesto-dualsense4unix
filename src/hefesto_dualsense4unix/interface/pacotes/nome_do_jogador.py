"""O nome que o usuário deu ao controle, com UM leitor e o filtro dele junto.

O nome mora no ``maquina.json``, por endereço, e vale no cabo, no rádio e sem Bluetooth; o
``Alias`` do BlueZ é o espelho e a herança (o nome que só existe lá continua valendo). A 04, a 05
e a 08 o leem POR AQUI: o filtro mora ao lado do leitor, porque sem ele o ``Alias`` de fábrica
(«DualSense Wireless Controller») ou o próprio endereço viraria «nome do jogador».

A leitura em fundo do BlueZ (validade de 3 s) é do ``em_fundo``, que a divide com a seção do
rádio e o sino; este módulo e a 08 o importam, e nenhum dos dois é importado por ele.
"""
from __future__ import annotations

import re
from typing import Any

from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

from . import em_fundo, perfil

NOMES_DE_FABRICA = ("DualSense", "Wireless Controller")

ALIAS_QUE_E_ENDERECO = re.compile(r"[0-9A-Fa-f]{2}([-:_][0-9A-Fa-f]{2}){5}")


def mac(valor: object) -> str:
    """O endereço na forma única da casa (``AA:BB:CC:DD:EE:FF``), ou vazio."""
    return str(norm_mac(str(valor or "")) or "").upper()


def nome_dado(nome: str) -> str:
    """O nome que o usuário deu (controle ou adaptador), com a primeira letra maiúscula.

    Ordem de 05/10/2026, 13h: o nome posto no controle, mesmo escrito em minúscula, sai com a
    primeira letra maiúscula. Só a primeira letra; o resto
    fica como o usuário escreveu. Vale ao gravar e ao ler o que já estava gravado em minúscula.

    """
    nome = str(nome or "").strip()
    return nome[:1].upper() + nome[1:]


def e_nome_de_fabrica(nome: str) -> bool:
    return any(nome.startswith(f) for f in NOMES_DE_FABRICA)


def e_nome_do_usuario(nome: str) -> bool:
    """Um ``Alias`` que o usuário pode ter dado: nem o de fábrica, nem o endereço."""
    return bool(nome) and not e_nome_de_fabrica(nome) and not ALIAS_QUE_E_ENDERECO.fullmatch(nome)


def nomes_por_endereco(aparelhos_bz: tuple[Any, ...]) -> dict[str, str]:
    """O nome que o usuário deu a cada controle, pelo ENDEREÇO — um só por aparelho.

    Só o controle ganha a primeira letra maiúscula, o adaptador fica como veio.
    """
    nomes: dict[str, str] = {}
    for a in sorted(aparelhos_bz, key=lambda a: getattr(a, "conectado", None) is not True):
        nome = str(getattr(a, "nome", "") or "").strip()
        endereco = mac(getattr(a, "endereco", ""))
        if endereco and e_nome_do_usuario(nome) and endereco not in nomes:
            nomes[endereco] = nome_dado(nome) if em_fundo.e_controle_do_bluez(a) else nome
    return nomes


_DA_MAQUINA: tuple[tuple[str, int | None, int | None], dict[str, str]] | None = None


def nomes_da_maquina() -> dict[str, str]:
    """``{endereço: nome}`` do ``maquina.json``, relido só quando o arquivo muda; nunca levanta."""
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
    """O ``Alias`` herdado de cada controle do BlueZ, e por cima o nome do ``maquina.json``."""
    return {**nomes_por_endereco(aparelhos_bz), **nomes_da_maquina()}


def nomes_dos_donos() -> dict[str, str]:
    """``{endereço: nome}``: o ``maquina.json`` primeiro e o ``Alias`` do BlueZ como herança."""
    bluez = em_fundo.em_fundo("bluez", em_fundo.ler_o_bluez, 3.0)
    return nomes_dos_aparelhos(bluez[1] if bluez else ())


def o_nome_de(nomes: dict[str, str], uniq: object) -> str:
    """O nome que o usuário deu ao controle `uniq`, ou vazio (o número «P N» é da linha)."""
    return nomes.get(mac(uniq), "")
