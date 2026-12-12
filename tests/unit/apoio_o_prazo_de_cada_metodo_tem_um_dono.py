from __future__ import annotations

import contextlib
import json
import socket
import threading
import time
from pathlib import Path





class _ServicoLento:
    def __init__(self, caminho: Path, demora_s: float | None) -> None:
        self.caminho = caminho
        self.demora_s = demora_s
        self.pedidos: list[str] = []
        self._parar = threading.Event()
        self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._sock.bind(str(caminho))
        self._sock.listen(4)
        self._sock.settimeout(0.1)
        self._fio = threading.Thread(target=self._servir, daemon=True)
        self._fio.start()

    def _servir(self) -> None:
        while not self._parar.is_set():
            try:
                conexao, _ = self._sock.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            with conexao:
                self._atender(conexao)

    def _atender(self, conexao: socket.socket) -> None:
        bruto = b""
        while not bruto.endswith(b"\n"):
            pedaco = conexao.recv(4096)
            if not pedaco:
                return
            bruto += pedaco
        pedido = json.loads(bruto)
        self.pedidos.append(pedido["method"])
        if self.demora_s is None:
            self._parar.wait(10.0)
            return
        time.sleep(self.demora_s)
        resposta = {"jsonrpc": "2.0", "id": pedido["id"],
                    "result": {"active_profile": pedido["params"].get("name")}}
        with contextlib.suppress(OSError):
            conexao.sendall(json.dumps(resposta).encode("utf-8") + b"\n")

    def parar(self) -> None:
        self._parar.set()
        self._sock.close()
        self._fio.join(timeout=12.0)


