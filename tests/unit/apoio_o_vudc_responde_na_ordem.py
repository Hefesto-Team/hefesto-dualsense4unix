from __future__ import annotations

import contextlib
import socket
import struct
import threading


def vudc_que_responde(servidor: socket.socket, sobra: bytes = b"", muda: bool = False) -> None:
    def _laco() -> None:
        with servidor, contextlib.suppress(OSError):
            servidor.sendall(sobra)
            while pedido := servidor.recv(48, socket.MSG_WAITALL):
                comando, seqnum = struct.unpack(">2I", pedido[:8])
                assert comando == 2
                if not muda:
                    servidor.sendall(struct.pack(">6I24x", 4, seqnum, 0, 0, 0, 0))

    threading.Thread(target=_laco, daemon=True).start()
