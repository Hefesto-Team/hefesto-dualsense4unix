from __future__ import annotations

import array
import errno
import os
from functools import partial
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import cor_do_plastico as produto
from hefesto_dualsense4unix.integrations.cor_do_plastico import (
    PedidoRecusadoError,
    conferir_pedido,
    ler_pelo_cabo,
    montar_pedido,
)
from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
    PORTA_BROKER,
    PORTA_DIRETA,
    NoAberto,
    PortaFechadaError,
    abrir_hidraw,
)

SERIAL_FORJADO = "ZZ9Y02Q0000000000"


UNIQ = "aa:bb:cc:00:00:01"

HID_ID_DUALSENSE_NO_CABO = "0003:0000054C:00000CE6"


def sysfs_de_mentira(no: str = "hidraw9") -> dict[str, Any]:
    uevent = (
        f"HID_ID={HID_ID_DUALSENSE_NO_CABO}\n"
        "HID_NAME=Sony Interactive Entertainment DualSense Wireless Controller\n"
        "HID_PHYS=usb-0000:00:00.0-1/input3\n"
        f"HID_UNIQ={UNIQ}\n"
    )
    return {
        "raiz": "/sys/class/hidraw",
        "listar": lambda _raiz: [no],
        "ler": lambda _caminho: uevent,
    }


class BrokerDeMentira:
    def __init__(self, arquivo: Path | None) -> None:
        self._arquivo = arquivo
        self.pedidos: list[str] = []
        self.servidos: list[int] = []
        self.fechado = False

    def abrir_no(self, node: str) -> tuple[int | None, str]:
        self.pedidos.append(node)
        if self._arquivo is None:
            return None, "o broker recusou: reject_not_physical_dualsense"
        fd = os.open(self._arquivo, os.O_RDWR)
        self.servidos.append(fd)
        return fd, "o broker serviu o fd (nó hidden) por /run/de/mentira.sock"

    def close(self) -> None:
        self.fechado = True


class AparelhoDeMentira:
    def __init__(self, *, fds_aceitos: Any, serial: str = SERIAL_FORJADO) -> None:
        self.fds_aceitos = fds_aceitos
        self.serial = serial
        self.escritas: list[bytes] = []
        self.fds_vistos: list[int] = []

    def __call__(self, fd: int, request: int, buffer: Any, mutate: bool) -> int:
        self.fds_vistos.append(fd)
        if fd not in self.fds_aceitos:
            raise OSError(errno.EACCES, "Permission denied")
        nr = request & 0xFF
        if nr == 0x06:
            pedido = bytes(buffer)
            conferir_pedido(pedido)
            self.escritas.append(pedido)
            return len(pedido)
        resposta = bytes([0x81, 1, 19, 2]) + self.serial.encode("ascii")
        buffer[: len(resposta)] = array.array("B", resposta)
        return len(resposta)


def porta_do_broker(arquivo: Path) -> tuple[Any, BrokerDeMentira, AparelhoDeMentira]:
    broker = BrokerDeMentira(arquivo)
    aparelho = AparelhoDeMentira(fds_aceitos=_ConjuntoVivo(broker.servidos))
    abrir = partial(abrir_hidraw, cliente=broker)

    def perguntar(caminho: str, pedido: bytes) -> bytes | None:
        return produto._perguntar_ao_hidraw(
            caminho, pedido, abrir=abrir, ioctl=aparelho
        )

    return perguntar, broker, aparelho


class _ConjuntoVivo:
    def __init__(self, fonte: list[int]) -> None:
        self._fonte = fonte

    def __contains__(self, valor: object) -> bool:
        return valor in self._fonte


def test_mordida_1_com_o_no_escondido_a_cor_chega_pela_porta_do_broker(
    tmp_path: Path,
) -> None:
    arquivo = tmp_path / "hidraw9"
    arquivo.write_bytes(b"")
    perguntar, broker, aparelho = porta_do_broker(arquivo)

    cor = ler_pelo_cabo(UNIQ, **sysfs_de_mentira(), perguntar=perguntar)

    assert cor is not None, (
        "a cor voltou None com o broker de pé — é o 'Não sei' do card. "
        "A porta é `abrir_hidraw` (integrations/hidraw_broker_client.py:400), "
        "a mesma que o ensaio usa (scripts/ensaios/comum.py:346)."
    )
    assert cor.codigo == "02"
    assert cor.nome == "Cosmic Red"
    assert broker.pedidos == ["/dev/hidraw9"], (
        "o produto tem de PEDIR o nó ao broker — ele pediu " + repr(broker.pedidos)
    )
    assert len(aparelho.escritas) == 1, "um SET_FEATURE, nem zero nem dois"


def test_mordida_1_sem_broker_a_porta_direta_continua_servindo(
    tmp_path: Path,
) -> None:
    arquivo = tmp_path / "hidraw9"
    arquivo.write_bytes(b"")
    broker = BrokerDeMentira(None)
    fds_diretos: list[int] = []

    class AbridorDireto:
        def __contains__(self, valor: object) -> bool:
            return valor in fds_diretos

    aparelho = AparelhoDeMentira(fds_aceitos=AbridorDireto())
    abrir_real = os.open

    def abrir_espiao(caminho: str, flags: int, *resto: int) -> int:
        fd = abrir_real(caminho, flags, *resto)
        if str(caminho).endswith("hidraw9"):
            fds_diretos.append(fd)
        return fd

    def perguntar(caminho: str, pedido: bytes) -> bytes | None:
        return produto._perguntar_ao_hidraw(
            str(arquivo),
            pedido,
            abrir=partial(abrir_hidraw, cliente=broker),
            ioctl=aparelho,
        )

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(os, "open", abrir_espiao)
        cor = ler_pelo_cabo(UNIQ, **sysfs_de_mentira(), perguntar=perguntar)

    assert cor is not None and cor.nome == "Cosmic Red", (
        "sem broker a leitura tem de cair para o open() direto — a queda é a "
        "que `abrir_hidraw` já implementa, e a queda não pode ser trocada por uma "
        "exigência de broker."
    )


def test_mordida_1_as_duas_portas_fechadas_viram_nao_sei_e_nunca_levantam() -> None:
    def abrir_que_fecha(no: str, **_: Any) -> NoAberto:
        raise PortaFechadaError(
            errno.EACCES,
            f"{no}: as duas portas falharam. "
            f"{PORTA_BROKER}: o broker não respondeu. "
            f"{PORTA_DIRETA}: Permission denied.",
        )

    def perguntar(caminho: str, pedido: bytes) -> bytes | None:
        return produto._perguntar_ao_hidraw(caminho, pedido, abrir=abrir_que_fecha)

    cor = ler_pelo_cabo(UNIQ, **sysfs_de_mentira(), perguntar=perguntar)
    assert cor is None, "porta fechada é 'Não sei', não exceção na cara de quem usa"


def test_mordida_2_o_ioctl_usa_o_descritor_que_veio_do_broker(tmp_path: Path) -> None:
    arquivo = tmp_path / "hidraw9"
    arquivo.write_bytes(b"")
    perguntar, broker, aparelho = porta_do_broker(arquivo)

    ler_pelo_cabo(UNIQ, **sysfs_de_mentira(), perguntar=perguntar)

    assert broker.servidos, "o broker não chegou a servir fd nenhum"
    assert aparelho.fds_vistos, "o ioctl não rodou"
    assert set(aparelho.fds_vistos) <= set(broker.servidos), (
        "o ioctl saiu num descritor que o broker não serviu: "
        f"vistos={aparelho.fds_vistos} servidos={broker.servidos}"
    )


def test_mordida_2_o_descritor_do_broker_e_fechado_ao_fim(tmp_path: Path) -> None:
    arquivo = tmp_path / "hidraw9"
    arquivo.write_bytes(b"")
    perguntar, broker, _aparelho = porta_do_broker(arquivo)
    fechados: list[int] = []
    close_real = os.close

    def close_espiao(fd: int) -> None:
        fechados.append(fd)
        close_real(fd)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(os, "close", close_espiao)
        ler_pelo_cabo(UNIQ, **sysfs_de_mentira(), perguntar=perguntar)

    assert broker.servidos, "o broker não chegou a servir fd nenhum"
    assert set(broker.servidos) <= set(fechados), (
        "descritor servido pelo broker e NÃO fechado: "
        f"{set(broker.servidos) - set(fechados)}"
    )


def test_mordida_3_o_par_que_reseta_nao_chega_nem_a_pedir_fd(tmp_path: Path) -> None:
    arquivo = tmp_path / "hidraw9"
    arquivo.write_bytes(b"")
    broker = BrokerDeMentira(arquivo)
    aparelho = AparelhoDeMentira(fds_aceitos=_ConjuntoVivo(broker.servidos))

    pedido_que_destroi = bytearray(montar_pedido())
    pedido_que_destroi[1] = 1
    pedido_que_destroi[2] = 1

    with pytest.raises(PedidoRecusadoError):
        produto._perguntar_ao_hidraw(
            "/dev/hidraw9",
            bytes(pedido_que_destroi),
            abrir=partial(abrir_hidraw, cliente=broker),
            ioctl=aparelho,
        )

    assert broker.pedidos == [], (
        "a trava mordeu DEPOIS de abrir a porta — a trava tem de morder antes: "
        f"o broker chegou a ser consultado {broker.pedidos}"
    )
    assert aparelho.escritas == [], "nenhum byte pode ter saído"


def test_mordida_3_a_recusa_da_trava_ainda_vira_nao_sei_na_tela() -> None:
    def perguntar(_caminho: str, _pedido: bytes) -> bytes | None:
        raise PedidoRecusadoError("o par (1, 1) RESETA o controle")

    cor = ler_pelo_cabo(UNIQ, **sysfs_de_mentira(), perguntar=perguntar)
    assert cor is None

