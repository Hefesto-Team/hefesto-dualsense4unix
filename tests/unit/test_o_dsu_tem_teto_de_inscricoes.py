"""O servidor DSU tem teto de inscrições por cliente e só inscreve endereço de slot publicado.

Sem teto, um processo local com milhares de pedidos por endereços distintos, abaixo do teto de
taxa, deixava milhares de inscrições vivas e levava a thread a metade de um núcleo, segurando o
GIL do processo que entrega a entrada dos controles. Aqui o servidor roda SEM socket de verdade:
o `sendto` é um dublê que anota, o relógio é de mentira, e os pacotes de pedido são montados com
`struct` e `zlib`, sem o codec do produto.
"""

from __future__ import annotations

import socket
import struct
import zlib
from typing import Any

from hefesto_dualsense4unix.daemon.udp_server import RateLimiter
from hefesto_dualsense4unix.daemon.servidor_dsu import (
    MAXIMO_DE_INSCRICOES_POR_CLIENTE,
    ServidorDsu,
    SlotDsu,
)

TIPO_DADOS = 0x100002
TIPO_VERSAO = 0x100000
MACS = [bytes([0xAA, 0xBB, 0xCC, 0x00, 0x00, n]) for n in range(1, 5)]
ATACANTE = ("127.0.0.1", 40001)
LEGITIMO = ("127.0.0.1", 40002)


def _pedido(tipo: int, corpo: bytes) -> bytes:
    pacote = bytearray(b"DSUC")
    pacote += struct.pack("<HHII", 1001, 4 + len(corpo), 0, 7)
    pacote += struct.pack("<I", tipo) + corpo
    struct.pack_into("<I", pacote, 8, zlib.crc32(bytes(pacote)) & 0xFFFFFFFF)
    return bytes(pacote)


def _pede_dados(slot: int | None = None, mac: bytes | None = None) -> bytes:
    flags = (1 if slot is not None else 0) | (2 if mac is not None else 0)
    return _pedido(TIPO_DADOS, bytes([flags, slot or 0]) + (mac or b"\0" * 6))


class Contador:
    def __init__(self) -> None:
        self.valores: dict[str, int] = {}

    def bump(self, nome: str, delta: int = 1) -> None:
        self.valores[nome] = self.valores.get(nome, 0) + delta


class SemLimite(RateLimiter):
    def allow(self, ip: str, *, now: float | None = None) -> bool:
        return True


class Hub:
    def segurar_o_dedo(self, uniq: str) -> None:
        return None

    def amostra_do_dsu(self, uniq: str) -> None:
        return None

    def __getattr__(self, nome: str) -> Any:
        return lambda *a, **k: None


class SocketDeMentira:
    def __init__(self) -> None:
        self.enviados: list[tuple[bytes, tuple[str, int]]] = []
        self.roteiro: list[tuple[bytes, tuple[str, int]]] = []
        self.servidor: ServidorDsu | None = None

    def sendto(self, dados: bytes, endereco: tuple[str, int]) -> int:
        self.enviados.append((dados, endereco))
        return len(dados)

    def settimeout(self, _s: float) -> None:
        return None

    def recvfrom(self, _n: int) -> tuple[bytes, tuple[str, int]]:
        if self.roteiro:
            return self.roteiro.pop(0)
        assert self.servidor is not None
        self.servidor._parar.set()
        raise TimeoutError


class Relogio:
    def __init__(self) -> None:
        self.agora = 100.0

    def __call__(self) -> float:
        return self.agora


def _servidor(publicados: int = 1) -> tuple[ServidorDsu, Contador, Relogio, Any]:
    contador = Contador()
    relogio = Relogio()
    servidor = ServidorDsu(
        porta=0, store=contador, relogio=relogio, limitador=SemLimite(), id_do_servidor=1,
        esperar=lambda sock, _despertador, _prazo: [sock],
    )
    tabela = {
        n: SlotDsu(
            uniq=f"aa:bb:cc:00:00:0{n + 1}",
            mac=f"aa:bb:cc:00:00:0{n + 1}",
            transport="usb",
        )
        for n in range(publicados)
    }
    servidor.publicar(tabela, Hub())
    sock: Any = SocketDeMentira()
    sock.servidor = servidor
    servidor._sock = sock
    return servidor, contador, relogio, sock


def _inscricoes(servidor: ServidorDsu, endereco: tuple[str, int]) -> int:
    cliente = servidor._clientes.get(endereco)
    return len(cliente.inscricoes) if cliente is not None else 0


def test_cinco_mil_enderecos_distintos_de_um_cliente_nao_ficam_inscritos() -> None:
    servidor, contador, relogio, sock = _servidor()
    for n in range(5000):
        mac = struct.pack(">Q", n + 100)[2:]
        servidor._atender(sock, _pede_dados(mac=mac), ATACANTE, relogio.agora)
    assert _inscricoes(servidor, ATACANTE) <= MAXIMO_DE_INSCRICOES_POR_CLIENTE
    assert _inscricoes(servidor, ATACANTE) == 0
    assert contador.valores.get("dsu.recusado") == 5000


def test_o_endereco_publicado_segue_recebendo_dados_no_meio_do_ataque() -> None:
    servidor, _contador, relogio, sock = _servidor()
    for n in range(2000):
        mac = struct.pack(">Q", n + 100)[2:]
        servidor._atender(sock, _pede_dados(mac=mac), ATACANTE, relogio.agora)
    assert servidor._atender(sock, _pede_dados(mac=MACS[0]), LEGITIMO, relogio.agora)
    assert _inscricoes(servidor, LEGITIMO) == 1
    servidor._tique(sock, relogio.agora)
    assert any(endereco == LEGITIMO for _dados, endereco in sock.enviados)
    assert not any(endereco == ATACANTE for _dados, endereco in sock.enviados)


def test_o_pedido_por_slot_e_pelo_todos_segue_valendo() -> None:
    servidor, _contador, relogio, sock = _servidor()
    assert servidor._atender(sock, _pede_dados(), LEGITIMO, relogio.agora)
    assert servidor._atender(sock, _pede_dados(slot=0), LEGITIMO, relogio.agora)
    assert _inscricoes(servidor, LEGITIMO) == 2


def _tabela(base: int) -> dict[int, SlotDsu]:
    return {
        n: SlotDsu(uniq=_mac_texto(base, n), mac=_mac_texto(base, n), transport="usb")
        for n in range(4)
    }


def _mac_texto(base: int, n: int) -> str:
    return ":".join(f"{b:02x}" for b in _mac(base, n))


def _mac(base: int, n: int) -> bytes:
    return bytes([0xAA, 0xBB, 0xCC, 0x00, base, n + 1])


def _todas_as_chaves(base: int) -> list[bytes]:
    chaves = [_pede_dados()]
    chaves += [_pede_dados(slot=s) for s in range(4)]
    chaves += [_pede_dados(mac=_mac(base, n)) for n in range(4)]
    chaves += [_pede_dados(slot=s, mac=_mac(base, s)) for s in range(4)]
    return chaves


def test_um_cliente_nunca_guarda_mais_que_as_chaves_que_existem() -> None:
    servidor, contador, relogio, sock = _servidor(publicados=4)
    servidor.publicar(_tabela(1), Hub())
    for pacote in _todas_as_chaves(1):
        assert servidor._atender(sock, pacote, ATACANTE, relogio.agora)
    assert _inscricoes(servidor, ATACANTE) == MAXIMO_DE_INSCRICOES_POR_CLIENTE
    for base in range(2, 40):
        servidor.publicar(_tabela(base), Hub())
        for pacote in _todas_as_chaves(base):
            servidor._atender(sock, pacote, ATACANTE, relogio.agora)
    assert _inscricoes(servidor, ATACANTE) == MAXIMO_DE_INSCRICOES_POR_CLIENTE
    assert contador.valores.get("dsu.recusado", 0) > 0


def test_renovar_uma_chave_que_ja_existe_no_teto_nao_e_recusado() -> None:
    servidor, contador, relogio, sock = _servidor(publicados=4)
    servidor.publicar(_tabela(1), Hub())
    for pacote in _todas_as_chaves(1):
        servidor._atender(sock, pacote, LEGITIMO, relogio.agora)
    assert _inscricoes(servidor, LEGITIMO) == MAXIMO_DE_INSCRICOES_POR_CLIENTE
    antes = dict(contador.valores)
    relogio.agora += 1.0
    assert servidor._atender(sock, _pede_dados(slot=0), LEGITIMO, relogio.agora)
    assert contador.valores == antes


def test_a_inscricao_vencida_libera_lugar_no_teto() -> None:
    servidor, _contador, relogio, sock = _servidor(publicados=4)
    servidor.publicar(_tabela(1), Hub())
    for pacote in _todas_as_chaves(1):
        servidor._atender(sock, pacote, LEGITIMO, relogio.agora)
    servidor.publicar(_tabela(2), Hub())
    assert not servidor._atender(sock, _pede_dados(mac=_mac(2, 0)), LEGITIMO, relogio.agora)
    relogio.agora += 6.0
    assert servidor._atender(sock, _pede_dados(mac=_mac(2, 0)), LEGITIMO, relogio.agora)
    assert _inscricoes(servidor, LEGITIMO) == 1


def test_o_laco_nao_roda_o_tique_a_cada_datagrama_recusado(monkeypatch: Any) -> None:
    servidor, _contador, _relogio, sock = _servidor()
    tiques: list[float] = []
    original = servidor._tique

    def contado(s: socket.socket, agora: float) -> None:
        tiques.append(agora)
        original(s, agora)

    monkeypatch.setattr(servidor, "_tique", contado)
    sock.roteiro.append((_pedido(TIPO_VERSAO, b""), LEGITIMO))
    sock.roteiro += [(b"lixo", ATACANTE)] * 200
    sock.roteiro += [
        (_pede_dados(mac=bytes([9, 9, 9, 9, 9, n % 250])), ATACANTE) for n in range(200)
    ]
    servidor._laco()
    assert len(tiques) == 2, (
        "o tique rodou depois de datagrama recusado, sem o ritmo da espera passar"
    )
