from __future__ import annotations

import re

PASSOS_DA_FORMA = 16
SEGUNDOS_DO_PASSO = 10.0


def forma_valida(nome: object, passos: object) -> bool:
    if not isinstance(nome, str) or not 1 <= len(nome) <= 20:
        return False
    if not isinstance(passos, list) or len(passos) > PASSOS_DA_FORMA:
        return False
    for passo in passos:
        if not (isinstance(passo, (list, tuple)) and len(passo) == 2
                and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in passo)):
            return False
        if not (0.0 <= passo[0] <= 1.0 and 0.0 < passo[1] <= SEGUNDOS_DO_PASSO):
            return False
    return True


_NOME_DE_HOST = re.compile(r"^(?=.{1,253}\Z)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
                           r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*\Z")


def endereco_valido(texto: str) -> tuple[str, int] | None:
    import ipaddress

    host, separador, porta = texto.strip().rpartition(":")
    if not separador or not (porta.isascii() and porta.isdigit()) or not 1 <= int(porta) <= 65535:
        return None
    colchetes = host.startswith("[") and host.endswith("]")
    if colchetes or host.replace(".", "").isdigit():
        try:
            ip: ipaddress.IPv4Address | ipaddress.IPv6Address | None = ipaddress.ip_address(
                host[1:-1] if colchetes else host)
        except ValueError:
            ip = None
        valido = ip is not None and ip.version == (6 if colchetes else 4)
        return (host, int(porta)) if valido else None
    return (host, int(porta)) if _NOME_DE_HOST.match(host) else None


PREFIXO_DO_JOGO = "jogo:"
LOJA_DA_STEAM = "steam"
CHAVE_DE_JOGO = re.compile(
    r"^(?:steam_app_[0-9]{1,12}"
    r"|jogo:(?P<mod>[a-z0-9][a-z0-9_-]{0,31}):[A-Za-z0-9][A-Za-z0-9._-]{0,119})\Z")


def chave_do_jogo(mod_id: str, chave: str) -> str:
    alvo = f"{PREFIXO_DO_JOGO}{mod_id}:{chave}"
    achado = CHAVE_DE_JOGO.match(alvo)
    return alvo if achado and achado.group("mod") == mod_id else ""


def loja_da_chave(chave: str | None) -> str | None:
    achado = CHAVE_DE_JOGO.match(chave) if isinstance(chave, str) else None
    if achado is None:
        return None
    return achado.group("mod") or LOJA_DA_STEAM
