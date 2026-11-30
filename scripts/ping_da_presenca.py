#!/usr/bin/env python3
"""O ping da presença sem o pacote: uma linha JSON no soquete do broker, e fecha.

A unit de presença o chama quando o Hefesto não sobe. Só biblioteca padrão, para
rodar com o Python do sistema (`python3 -I`) mesmo com a venv quebrada por uma
atualização da distribuição: sem ele o broker nunca conta a graça da entrega e o
controle físico fica fechado, sem dono. O contrato é o de
`integrations/hidraw_broker_client.HidrawBrokerClient.ping`: o mesmo soquete, o
mesmo ambiente de troca e o mesmo comando; um teste compara os dois.

Sai 0 se o broker respondeu `ok`, 1 se não.
"""
from __future__ import annotations

import json
import os
import socket
import sys

DEFAULT_SOCKET_PATH = "/run/hefesto-hidraw-broker/broker.sock"
SOCKET_PATH_ENV = "HEFESTO_BROKER_SOCKET"
COMANDO = {"cmd": "ping"}
PRAZO_S = 2.0
_LIMITE_DA_RESPOSTA = 65536


def caminho_do_soquete() -> str:
    """O soquete do broker: o ambiente de troca, ou o padrão."""
    return os.environ.get(SOCKET_PATH_ENV, DEFAULT_SOCKET_PATH)


def pingar(caminho: str | None = None, prazo_s: float = PRAZO_S) -> bool:
    """Conecta, manda o ping, lê a linha da resposta e fecha. False em qualquer falha."""
    alvo = caminho if caminho is not None else caminho_do_soquete()
    linha = (json.dumps(COMANDO) + "\n").encode("utf-8")
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(prazo_s)
            sock.connect(alvo)
            sock.sendall(linha)
            lido = bytearray()
            while b"\n" not in lido:
                if len(lido) > _LIMITE_DA_RESPOSTA:
                    return False
                dados = sock.recv(4096)
                if not dados:
                    return False
                lido.extend(dados)
    except OSError:
        return False
    try:
        resposta = json.loads(bytes(lido[: lido.find(b"\n")]).decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return False
    return isinstance(resposta, dict) and bool(resposta.get("ok"))


def main() -> int:
    return 0 if pingar() else 1


if __name__ == "__main__":
    sys.exit(main())
