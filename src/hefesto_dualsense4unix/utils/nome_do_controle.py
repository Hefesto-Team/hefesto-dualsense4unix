from __future__ import annotations

import re

from hefesto_dualsense4unix.utils import maquina

SEM_NOME = "Controle"

MODELO = "DualSense"

COR_SEM_LEITURA = "Não sei"

NOMES_DE_FABRICA = (MODELO, "Wireless Controller")

ALIAS_QUE_E_ENDERECO = re.compile(r"[0-9A-Fa-f]{2}([-:_][0-9A-Fa-f]{2}){5}")

_Marca = tuple[str, int | None, int | None]

_LIDO: tuple[_Marca, dict[str, str]] | None = None


def nome_dado(nome: object) -> str:
    limpo = str(nome or "").strip()
    return limpo[:1].upper() + limpo[1:]


def e_nome_de_fabrica(nome: str) -> bool:
    return any(nome.startswith(f) for f in NOMES_DE_FABRICA)


def e_nome_do_usuario(nome: str) -> bool:
    return bool(nome) and not e_nome_de_fabrica(nome) and not ALIAS_QUE_E_ENDERECO.fullmatch(nome)


def nomes_guardados() -> dict[str, str] | None:
    global _LIDO
    caminho = maquina.caminho_da_maquina()
    lido = _LIDO if _LIDO is not None and _LIDO[0][0] == str(caminho) else None
    try:
        estado = caminho.stat()
    except FileNotFoundError:
        return None if lido is not None and lido[1] else {}
    except OSError:
        return None
    marca: _Marca = (str(caminho), estado.st_mtime_ns, estado.st_size)
    if lido is not None and lido[0] == marca:
        return dict(lido[1])
    if not maquina.a_maquina_se_le():
        return None
    nomes = {chave: nome_dado(nome) for chave, nome
             in maquina.nomes_dos_controles(maquina.carregar_maquina()).items()}
    _LIDO = (marca, nomes)
    return dict(nomes)


def nome_guardado(endereco: object) -> str:
    chave = maquina.chave_do_controle(endereco)
    return (nomes_guardados() or {}).get(chave, "") if chave is not None else ""


def como_se_chama(endereco: object, plastico: object = "") -> str:
    return nome_guardado(endereco) or nome_sem_dono(plastico or MODELO)


def nome_sem_dono(plastico: object) -> str:
    cor = str(plastico or "").strip()
    return cor if cor not in ("", COR_SEM_LEITURA) else SEM_NOME
