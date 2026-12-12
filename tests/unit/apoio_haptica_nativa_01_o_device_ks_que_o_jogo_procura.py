from __future__ import annotations

import json
import shutil
import socket
import threading
from pathlib import Path



RAIZ = Path(__file__).resolve().parents[2]


class _DaemonQueResponde:
    def __init__(self, caminho: Path) -> None:
        self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._sock.bind(str(caminho))
        self._sock.listen(2)
        self._parar = threading.Event()
        self._fio = threading.Thread(target=self._servir, daemon=True)
        self._fio.start()

    def _servir(self) -> None:
        while not self._parar.is_set():
            try:
                self._sock.settimeout(0.2)
                conexao, _ = self._sock.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            with conexao:
                try:
                    conexao.settimeout(1.0)
                    pedido = json.loads(conexao.recv(4096).decode("utf-8"))
                    resposta = {"jsonrpc": "2.0", "id": pedido.get("id"), "result": {}}
                    conexao.sendall(json.dumps(resposta).encode("utf-8") + b"\n")
                except (OSError, ValueError):
                    pass

    def parar(self) -> None:
        self._parar.set()
        self._sock.close()
        self._fio.join(timeout=2)


def _path_minimo(pasta: Path) -> str:
    pasta.mkdir()
    for ferramenta in ("sh", "python3", "env", "date", "mkdir", "mv", "grep", "timeout"):
        real = shutil.which(ferramenta)
        assert real is not None, f"ferramenta de teste ausente: {ferramenta}"
        (pasta / ferramenta).symlink_to(real)
    return str(pasta)


