#!/usr/bin/env python3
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
    return os.environ.get(SOCKET_PATH_ENV, DEFAULT_SOCKET_PATH)


def pingar(caminho: str | None = None, prazo_s: float = PRAZO_S) -> bool:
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
